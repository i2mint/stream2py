"""``StreamBuffer.stop`` waits for its thread, and each run of the buffer has its own stop.

A source whose ``read`` blocks past the stop must not, after a restart, keep running
and write its late item into the new run's buffer.
"""

import threading
import time

from stream2py import SourceReader
from stream2py import stream_buffer
from stream2py.stream_buffer import StreamBuffer


class _GatedSource(SourceReader):
    """The first thread to read blocks until ``release``; later threads read None."""

    def __init__(self):
        self.release = threading.Event()
        self.first_thread = None
        self.reads_by_first = 0
        self.closes = 0

    def open(self):
        pass

    def close(self):
        self.closes += 1

    def key(self, data):
        return data[0]

    def read(self):
        me = threading.current_thread()
        if self.first_thread is None:
            self.first_thread = me
        if me is self.first_thread:
            self.reads_by_first += 1
            self.release.wait(5)
            return (0, "stale")
        return None


def test_a_slow_source_stops_with_its_own_run(monkeypatch):
    monkeypatch.setattr(stream_buffer, "DFLT_STOP_JOIN_TIMEOUT_S", 0.05, raising=False)
    source = _GatedSource()
    buffer = StreamBuffer(source_reader=source, maxlen=10, sleep_time_on_read_none_s=0.01)
    buffer.start()
    while source.first_thread is None:
        time.sleep(0.01)
    old_thread = source.first_thread
    buffer.start()  # stops the first run (its read is still blocked), starts another
    source.release.set()
    old_thread.join(2)
    assert not old_thread.is_alive()  # it saw its own stop, not the new run's event
    assert source.reads_by_first == 1
    assert len(buffer.source_buffer) == 0  # the late item did not reach the new run
    assert source.closes == 0  # nor did it close the source the new run reopened
    buffer.stop()
    assert source.closes == 1


def test_stop_returns_once_the_thread_has_ended(monkeypatch):
    calls = []
    real_sleep = time.sleep
    monkeypatch.setattr(
        stream_buffer.time, "sleep", lambda s: (calls.append(s), real_sleep(min(s, 0.01)))
    )
    source = _GatedSource()
    source.first_thread = object()  # every thread reads None: a responsive source
    buffer = StreamBuffer(source_reader=source, maxlen=10, sleep_time_on_read_none_s=0.01)
    buffer.start()
    buffer.stop()
    assert not buffer._read_to_buffer_thread.is_alive()
    assert 1 not in calls  # no fixed one-second wait
    calls.clear()
    buffer.__exit__(None, None, None)  # stopping a stopped buffer: nothing to wait for
    assert 1 not in calls

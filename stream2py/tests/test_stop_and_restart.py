"""``StreamBuffer.stop`` waits for its thread, and each run of the buffer has its own stop.

A source whose ``read`` blocks past the stop must not, after a restart, keep running
and write its late item into the new run's buffer.
"""

import threading
import time
from unittest.mock import Mock

import pytest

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
        self.opens = 0

    def open(self):
        self.opens += 1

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
    monkeypatch.setattr(stream_buffer, "DFLT_STOP_JOIN_TIMEOUT_S", 0.05)
    source = _GatedSource()
    buffer = StreamBuffer(
        source_reader=source, maxlen=10, sleep_time_on_read_none_s=0.01
    )
    buffer.start()
    while source.first_thread is None:
        time.sleep(0.01)
    old_thread = source.first_thread
    join = Mock(wraps=old_thread.join)
    monkeypatch.setattr(old_thread, "join", join)
    # its read is still blocked: no reopening of the source under it
    with pytest.raises(RuntimeError, match="still reading"):
        buffer.start()
    join.assert_called_once_with(stream_buffer.DFLT_STOP_JOIN_TIMEOUT_S)
    old_buffer = buffer.source_buffer
    source.release.set()
    old_thread.join(2)
    assert not old_thread.is_alive()  # it saw its own stop
    assert source.reads_by_first == 1 and source.closes == 1
    buffer.start()  # now it can
    assert len(old_buffer) == 1  # the late item stayed with its own run
    assert len(buffer.source_buffer) == 0
    buffer.stop()
    assert source.opens == source.closes == 2


def test_stop_returns_once_the_thread_has_ended(monkeypatch):
    calls = []
    real_sleep = time.sleep
    monkeypatch.setattr(
        time, "sleep", lambda s: (calls.append(s), real_sleep(min(s, 0.01)))
    )
    source = _GatedSource()
    source.first_thread = object()  # every thread reads None: a responsive source
    buffer = StreamBuffer(
        source_reader=source, maxlen=10, sleep_time_on_read_none_s=0.01
    )
    buffer.start()
    buffer.stop()
    assert not buffer._read_to_buffer_thread.is_alive()
    assert 1 not in calls  # no fixed one-second wait
    calls.clear()
    buffer.__exit__(None, None, None)  # stopping a stopped buffer: nothing to wait for
    assert 1 not in calls


def test_stop_wakes_a_long_sleep_on_none():
    class _Nothing(SourceReader):
        def open(self):
            pass

        def read(self):
            return None

        def close(self):
            pass

        def key(self, data):
            return data

    buffer = StreamBuffer(
        source_reader=_Nothing(), maxlen=10, sleep_time_on_read_none_s=30
    )
    buffer.start()
    time.sleep(0.05)
    started = time.monotonic()
    buffer.stop()
    assert time.monotonic() - started < 0.9
    assert not buffer._read_to_buffer_thread.is_alive()


def test_stop_during_thread_startup():
    buffer = StreamBuffer(source_reader=_GatedSource())
    # The thread may have an ident before it is ready to join.
    thread = Mock(spec=threading.Thread, ident=123)
    thread.is_alive.return_value = False
    buffer._read_to_buffer_thread = thread
    buffer.stop()
    thread.join.assert_not_called()


def test_read_cannot_restart_its_own_source():
    attempted = threading.Event()
    errors = []

    class RestartingSource(_GatedSource):
        def read(self):
            if self.opens == 1 and not attempted.is_set():
                try:
                    buffer.start()
                except RuntimeError as exc:
                    errors.append(str(exc))
                finally:
                    attempted.set()
            return None

    source = RestartingSource()
    buffer = StreamBuffer(source_reader=source)
    with buffer:
        assert attempted.wait(2)
    assert source.opens == source.closes == 1
    assert errors and "reading thread" in errors[0]


def test_close_cannot_restart_its_own_source():
    errors = []

    class RestartingSource(_GatedSource):
        def read(self):
            return None

        def close(self):
            super().close()
            try:
                buffer.start()
            except RuntimeError as exc:
                errors.append(str(exc))

    source = RestartingSource()
    buffer = StreamBuffer(source_reader=source)
    with buffer:
        pass
    assert source.opens == source.closes == 1
    assert errors and "reading thread" in errors[0]
    assert not buffer.is_running

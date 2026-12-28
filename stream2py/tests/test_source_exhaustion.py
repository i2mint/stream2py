"""A finite source can finish without an explicit StreamBuffer.stop()."""

import threading
from types import SimpleNamespace

import pytest

from stream2py import BufferReader, SourceReader, StreamBuffer
from stream2py.tests.utils_for_testing import wait_until


class _FiniteSource(SourceReader):
    def __init__(self, items):
        self.items = items
        self.closes = 0

    def open(self):
        self.remaining = iter(self.items)
        self.is_exhausted = False

    def read(self):
        try:
            return next(self.remaining)
        except StopIteration:
            self.is_exhausted = True
            return None

    def close(self):
        self.closes += 1

    def key(self, item):
        return item


@pytest.mark.parametrize("items", [[], [0, None, 1, 2]])
def test_readers_drain_after_exhaustion(items):
    source = _FiniteSource(items)
    with StreamBuffer(source, sleep_time_on_read_none_s=0.001) as buffer:
        first = buffer.mk_reader()
        buffer.join(1)
        assert not buffer.is_running
        expected = [item for item in items if item is not None]
        assert list(first) == expected
        assert list(buffer.mk_reader(blocking=True)) == expected
    assert source.closes == 1


def test_restart_after_exhaustion_uses_a_fresh_reader():
    source = _FiniteSource([1, 2])
    with StreamBuffer(source) as buffer:
        buffer.join(1)
        assert not buffer.is_running
        assert next(buffer) == 1
        buffer.start()
        buffer.join(1)
        assert not buffer.is_running
        assert next(buffer) == 1
    assert source.closes == 2


def test_source_without_exhaustion_flag_keeps_polling():
    items = iter([None, 1])
    source = SimpleNamespace(
        open=lambda: None,
        close=lambda: None,
        read=lambda: next(items, None),
        key=lambda item: item,
        info={},
        sleep_time_on_read_none_s=0.001,
    )
    with StreamBuffer(source) as buffer:
        reader = buffer.mk_reader()
        assert wait_until(lambda: len(buffer.source_buffer) == 1, timeout=1)
        assert next(reader) == 1
        assert next(reader) is None
        assert buffer.is_running


def test_last_item_arriving_between_empty_read_and_stop_check(monkeypatch):
    release = threading.Event()

    def items():
        release.wait(5)
        yield 1

    with StreamBuffer(_FiniteSource(items())) as buffer:
        reader = buffer.mk_reader()
        read = reader.read

        def read_then_finish(**kwargs):
            result = read(**kwargs)
            if not release.is_set():
                assert result is None
                release.set()
                buffer.join(1)
                assert not buffer.is_running
            return result

        monkeypatch.setattr(reader, "read", read_then_finish)
        assert list(reader) == [1]


def test_blocking_read_gives_the_last_item_of_a_source_that_just_ended(monkeypatch):
    release = threading.Event()

    def items():
        release.wait(5)
        yield 1

    with StreamBuffer(_FiniteSource(items())) as buffer:
        reader = buffer.mk_reader()
        read = reader.read

        def read_then_finish(*args, **kwargs):
            result = read(*args, **kwargs)
            if not kwargs.get("blocking") and not release.is_set():
                assert result is None
                release.set()
                buffer.join(1)
                assert not buffer.is_running
            return result

        monkeypatch.setattr(reader, "read", read_then_finish)
        assert reader.read(blocking=True, timeout=5) == 1
        assert reader.read(blocking=True, timeout=5) is None


def test_a_reader_whose_next_gives_none_once_stopped_ends_its_loop():
    class NoneAtTheEnd(BufferReader):
        def __next__(self):
            try:
                return super().__next__()
            except StopIteration:
                return None

    source = _FiniteSource([1, 2])
    source.buffer_reader_class = NoneAtTheEnd
    with StreamBuffer(source) as buffer:
        got = []
        loop = threading.Thread(target=lambda: got.extend(buffer.mk_reader()), daemon=True)
        loop.start()
        loop.join(2)
        assert not loop.is_alive()
        assert got == [1, 2]

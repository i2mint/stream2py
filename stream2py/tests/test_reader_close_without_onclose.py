"""A reader made directly (no stream source to tell) can be closed and used as a
context manager."""

import threading

from stream2py.buffer_reader import BufferReader
from stream2py.utility.locked_sorted_deque import RWLockSortedDeque


def _reader():
    return BufferReader(RWLockSortedDeque(maxlen=10), {}, threading.Event())


def test_close_without_onclose():
    _reader().close()


def test_a_reader_as_a_context_manager_without_onclose():
    with _reader() as reader:
        assert reader.is_stopped is False

"""read() takes the reader's peek as its default, and strict_n accepts exactly n items."""

import threading

from stream2py.buffer_reader import BufferReader
from stream2py.utility.locked_sorted_deque import RWLockSortedDeque


def _reader(items, **kwargs):
    buffer = RWLockSortedDeque(maxlen=100)
    with buffer.writer_lock() as writer:
        for item in items:
            writer.append(item)
    return BufferReader(buffer, {}, threading.Event(), **kwargs)


def test_a_peeking_reader_does_not_advance():
    reader = _reader([1, 2, 3], peek=True)
    assert reader.read() == 1
    assert reader.read() == 1
    assert reader.read(peek=False) == 1 and reader.read() == 2


def test_strict_n_accepts_exactly_n_items():
    reader = _reader([1, 2, 3])
    assert reader.read(3, strict_n=True) == [1, 2, 3]


def test_strict_n_still_refuses_fewer_than_n():
    import pytest

    reader = _reader([1, 2, 3])
    with pytest.raises(ValueError, match="less than n"):
        reader.read(4, strict_n=True)

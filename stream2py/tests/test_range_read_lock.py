"""``range(only_new_items=True)`` takes the buffer's read lock once.

Writers have priority: if the source thread asks for the write lock while a reader
holds the read lock, a second read-lock request by that reader waits for the writer,
which waits for the reader. The setup is thread-free but for the reader and a
short-lived writer.
"""

import threading
import time

from stream2py.stream_buffer import _SourceBuffer


def _buffer_and_reader():
    sb = _SourceBuffer({}, threading.Event(), key=lambda item: item[0])
    for i in range(5):
        sb.append((i, f"item {i}"))
    reader = sb.mk_reader()
    reader.read()  # the cursor is on key 0
    return reader


def test_range_only_new_items_with_a_writer_arriving():
    reader = _buffer_and_reader()
    rwlock = reader._buffer
    real_reader_acquire = rwlock.reader_acquire
    acquired = []

    def writer():
        rwlock.writer_acquire()
        rwlock.writer_release()

    def reader_acquire():
        real_reader_acquire()
        acquired.append(1)
        if len(acquired) == 1:  # range holds the read lock: now a writer arrives
            threading.Thread(target=writer, daemon=True).start()
            time.sleep(0.2)  # long enough for the writer to be waiting

    rwlock.reader_acquire = reader_acquire
    out = []
    runner = threading.Thread(
        target=lambda: out.append(reader.range(0, 4, only_new_items=True)),
        daemon=True,
    )
    runner.start()
    runner.join(3)
    assert not runner.is_alive(), "range waited for ever on its own read lock"
    assert [k for k, _ in out[0]] == [1, 2, 3, 4]


def test_range_only_new_items_answers_as_before():
    reader = _buffer_and_reader()
    assert [k for k, _ in reader.range(0, 2, only_new_items=True)] == [1, 2]
    assert reader.range(0, 2, only_new_items=True, ignore_no_item_found=True) is None

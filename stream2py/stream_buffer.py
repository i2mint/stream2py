"""
A StreamBuffer has 2 jobs: First, it manages the open, read, and close of a SourceReader
and puts read data onto a thread-safe buffer.
Second, it is a factory of BufferReaders instances for multiple consumers.
"""

from __future__ import annotations

__all__ = ["StreamBuffer"]

import logging
import threading
from typing import Optional, Union, Type

from stream2py.protocols import Source
from stream2py import BufferReader
from stream2py.utility.locked_sorted_deque import RWLockSortedDeque
from stream2py.exceptions import StreamNotStartedError

logger = logging.getLogger(__name__)

DFLT_SLEEP_TIME_ON_READ_NONE_S = 0.3
DFLT_MAX_LEN = 10000
# How long stop() and start() wait for the reading thread: a source whose read blocks
# longer is left to stop at its next turn (it has its own stop event), and start()
# refuses to reopen the source until it has
DFLT_STOP_JOIN_TIMEOUT_S = 1.0


def _overridden(source_reader, name):
    """The bound method ``name`` if the source reader really implements it, else None.

    ``SourceReader`` defines ``join_items``/``slice_item`` as raising stubs, so
    presence on the object doesn't mean support."""
    method = getattr(source_reader, name, None)
    if method is None:
        return None
    from stream2py.source_reader import SourceReader

    if getattr(type(source_reader), name, None) is getattr(SourceReader, name, None):
        return None
    return method


class _SourceBuffer:
    def __init__(
        self,
        source_reader_info: dict,
        stop_event: threading.Event,
        *,
        key=None,
        maxlen: int = 10000,
        buffer_reader_class: Type[BufferReader] = BufferReader,
        join_items=None,
        slice_item=None,
    ) -> None:
        """StreamBuffer helper class
        Thread safe buffer for reading and writing data items

        source_name should default to source class name
        source_info should default to args for constructing source class
        an audio source info should have info about sample rates, bit depth, etc.
        reader should get both source_name and source_info
        """
        self._stop_event = stop_event
        self._buffer = RWLockSortedDeque([], key=key, maxlen=maxlen)
        self._source_reader_info = source_reader_info
        self.buffer_reader_class = buffer_reader_class
        self._join_items = join_items
        self._slice_item = slice_item

    def __len__(self) -> int:
        return len(self._buffer)

    @property
    def key(self):
        return self._buffer.key

    @property
    def source_reader_info(self):
        return self._source_reader_info

    def append(self, item) -> None:
        with self._buffer.writer_lock() as writer:
            writer.append(item)

    def drop(self, n=1) -> None:
        with self._buffer.writer_lock() as writer:
            writer.drop(n)

    def mk_reader(self, **read_kwargs):
        reader = self.buffer_reader_class(
            buffer=self._buffer,
            source_reader_info=self._source_reader_info,
            stop_event=self._stop_event,
            **read_kwargs,
        )
        # set after construction so custom buffer_reader_classes need not know about them
        reader._join_items = self._join_items
        reader._slice_item = self._slice_item
        return reader

    def attach_reader(self, reader) -> None:
        reader._buffer = self._buffer
        reader._stop_event = self._stop_event
        reader._join_items = self._join_items
        reader._slice_item = self._slice_item


class StreamBuffer:
    """Handles starting and stopping SourceReader and making BufferReaders

    >>> from stream2py import StreamBuffer
    >>> from stream2py.examples.source_reader import SimpleCounterString
    >>>
    >>> source_reader = SimpleCounterString(start=0, stop=100)
    >>> stream_buffer = StreamBuffer(source_reader=source_reader, maxlen=100)
    >>> stream_buffer.is_running
    False
    >>> print(stream_buffer.source_reader_info)
    None
    >>> stream_buffer.start()
    >>> assert stream_buffer.is_running
    >>> stream_buffer.source_reader_info
    {'start': 0, 'stop': 100, 'open_count': 1}
    >>> open1_reader1 = stream_buffer.mk_reader()
    >>> open1_reader1.next()
    's0'
    >>> open1_reader2 = stream_buffer.mk_reader()
    >>> # readers from the same open instance are the same
    >>> assert open1_reader1.is_same_buffer(open1_reader2) is True
    >>> assert open1_reader1.next() != open1_reader2.next()  # item cursor position is different
    >>> stream_buffer.stop()
    >>>
    >>> with stream_buffer:
    ...     stream_buffer.source_reader_info
    ...     open2_reader1  = stream_buffer.mk_reader()
    ...     open2_reader2  = stream_buffer.mk_reader()
    ...     # readers from the same open instance are the same
    ...     assert open2_reader1.is_same_buffer(open2_reader2) is True
    ...     # readers from the different open instances
    ...     assert open2_reader1.is_same_buffer(open1_reader1) is False
    {'start': 0, 'stop': 100, 'open_count': 2}
    """

    def __init__(
        self,
        source_reader: Source,
        *,
        maxlen: int = 100,
        sleep_time_on_read_none_s: Optional[Union[int, float]] = None,
        auto_drop=True,
    ) -> None:
        """
        TODO: option to auto restart source on read exception

        :param source_reader: instance of a SourceReader subclass
        :param maxlen: max number of read data points to store in buffer before data starts dropping
            off the queue
        :param sleep_time_on_read_none_s: Seconds to sleep when reading None from source_reader.
            None to use defaults.
        :param auto_drop: False to stop reading when buffer is full and use StreamBuffer.drop() to
            manually make space.
        """
        assert isinstance(source_reader, Source), (
            "source_reader is not a subclass of SourceReader"
        )
        self.source_reader = source_reader
        self._maxlen = maxlen
        self.auto_drop = auto_drop
        if isinstance(sleep_time_on_read_none_s, (int, float)):
            self._sleep_time_on_read_none_s = sleep_time_on_read_none_s
        elif isinstance(source_reader.sleep_time_on_read_none_s, (int, float)):
            self._sleep_time_on_read_none_s = source_reader.sleep_time_on_read_none_s
        else:
            self._sleep_time_on_read_none_s = DFLT_SLEEP_TIME_ON_READ_NONE_S  # default

        self._stop_event = None
        self.source_buffer = None
        # start_lock used to lock mk_reader while source is still starting up
        self.start_lock = threading.Lock()
        self._next_reader = None
        self._read_to_buffer_thread = None

    def __iter__(self):
        """Iterate over the items."""
        reader = self.mk_reader()
        yield from iter(reader)

    def __next__(self):
        """The next item."""
        if self._next_reader is None:
            self._next_reader = self.mk_reader()
        return next(self._next_reader)

    def drop(self, n=1) -> None:
        """Manually drop items from buffer when auto_drop is False

        :param n: number of items to drop from the left side
        :return:
        """
        if self.auto_drop is True:
            raise RuntimeError(
                "auto_drop must be False to manually drop items from buffer"
            )
        self.source_buffer.drop(n)

    def start(self) -> None:
        """Open and start reading from source_reader into buffer

        Not to be called by the source itself, from its ``read`` or ``close``: they run
        in the reading thread, whose run has to end before another one can start.

        :raises RuntimeError: if called from the reading thread, or if the previous run
            is still reading from the source
        """
        # Check before taking the lock: another start may be waiting for us.
        if self._read_to_buffer_thread is threading.current_thread():
            raise RuntimeError("Cannot restart the source from its reading thread.")
        with self.start_lock:
            if self._stop_run():
                raise RuntimeError(
                    "The previous run is still reading from the source (its read has "
                    "not returned since stop()); start again once it has ended."
                )
            self._set_read_to_buffer_thread_and_source_buffer()
            self._open()
            self._read_to_buffer_thread.start()

    def stop(self) -> None:
        """Stop reading and close source_reader"""
        self._stop_run()

    def _stop_run(self) -> bool:
        """Request a stop and return whether the reader is still running."""
        if self._stop_event is not None:
            self._stop_event.set()
        thread = self._read_to_buffer_thread
        if thread is not None and thread.is_alive():
            if thread is not threading.current_thread():
                thread.join(DFLT_STOP_JOIN_TIMEOUT_S)
        self._next_reader = None
        return thread is not None and thread.is_alive()

    def mk_reader(self, **read_kwargs) -> BufferReader:
        """Makes a BufferReader instance for the currently running  StreamBuffer.
        Reader must be made after start() to have data from said start.

        :return: BufferReader instance
        :raises StreamNotStartedError: if the StreamBuffer hasn't been started yet
        """
        with self.start_lock:
            if not isinstance(self.source_buffer, _SourceBuffer):
                raise StreamNotStartedError(
                    "StreamBuffer must be started before creating readers. "
                    'Call StreamBuffer.start() or use "with StreamBuffer(...) as buffer:"'
                )
            return self.source_buffer.mk_reader(**read_kwargs)

    def attach_reader(self, reader):
        """Allows a StreamReader instance to read from this buffer.

        :raises StreamNotStartedError: if the StreamBuffer hasn't been started yet
        """
        with self.start_lock:
            if not isinstance(self.source_buffer, _SourceBuffer):
                raise StreamNotStartedError(
                    "StreamBuffer must be started before attaching readers. "
                    'Call StreamBuffer.start() or use "with StreamBuffer(...) as buffer:"'
                )
            return self.source_buffer.attach_reader(reader)

    @property
    def source_reader_info(self) -> Optional[dict]:
        """A dict with important source info set by SourceReader.

        :return: dict or None
        """
        if self.source_buffer:
            return self.source_buffer.source_reader_info
        return None

    @property
    def is_running(self) -> bool:
        """Checks if stop event has been set.

        :return: bool
        """
        with self.start_lock:
            return self._stop_event is not None and not self._stop_event.is_set()

    @property
    def join(self):
        """Join the thread that fills the buffer."""
        return self._read_to_buffer_thread.join

    def __enter__(self):
        """Enter the context (start or open the resource) and return it."""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Leave the context (stop or close the resource)."""
        self.stop()

    enter, exit = __enter__, __exit__

    def _run(self, stop_event: threading.Event, source_buffer: "_SourceBuffer") -> None:
        # this run's own stop event and buffer: a restart makes new ones, so a read that
        # outlives its run's stop neither keeps the thread going nor fills the new buffer
        try:
            while not stop_event.is_set():
                # check if buffer is full and skip read or append
                if self.auto_drop is True or len(source_buffer) < self._maxlen:
                    data = self.source_reader.read()
                    if data is not None:
                        source_buffer.append(data)
                        continue
                    # Only a real read can signal EOF. A full buffer just pauses reads.
                    if getattr(self.source_reader, "is_exhausted", False) is True:
                        break
                stop_event.wait(self._sleep_time_on_read_none_s)
        finally:
            if not stop_event.is_set():
                stop_event.set()
            if stop_event is self._stop_event:  # a later run has reopened the source
                try:
                    self.source_reader.close()
                except Exception as e:
                    logger.error(e)

    def _set_read_to_buffer_thread_and_source_buffer(self) -> None:
        """Initialize source and buffer
        Makes a new run thread, and stop event that is unique to this run session"""
        self.source_buffer = None
        self._read_to_buffer_thread = None  # made by _open, with this run's buffer
        self._stop_event = threading.Event()
        self._next_reader = None  # an exhausted run may have ended without stop()

    def _open(self) -> None:
        """First thing called after start/run
        Calls source_reader.open() and then sets up source_buffer with latest
        source_reader.info"""
        self.source_reader.open()
        self.source_buffer = _SourceBuffer(
            source_reader_info=self.source_reader.info,
            stop_event=self._stop_event,
            key=self.source_reader.key,
            maxlen=self._maxlen,
            buffer_reader_class=getattr(
                self.source_reader, "buffer_reader_class", BufferReader
            ),
            join_items=_overridden(self.source_reader, "join_items"),
            slice_item=_overridden(self.source_reader, "slice_item"),
        )
        self._read_to_buffer_thread = threading.Thread(
            target=self._run, args=(self._stop_event, self.source_buffer), daemon=True
        )

    # def _mk_contextualized_iterator(self):
    #     """Return next item (entering the context beforehand, if not running).
    #     This method is meant to be called under context so that a clean exit is assured.
    #     """
    #     if not self.is_running:
    #         self.__enter__()
    #     return self.__next__()

    def __call__(self):
        """Return next item (entering the context beforehand, if not running).
        This method is meant to be called under context so that a clean exit is assured."""
        return next(self)
        # return self._mk_contextualized_iterator()

    def __del__(self) -> None:
        """Stop the resource when garbage collected, ignoring errors."""
        try:
            self.__exit__(None, None, None)
        except Exception:
            pass

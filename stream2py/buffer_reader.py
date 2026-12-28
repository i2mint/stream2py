"""
A BufferReader gives data access to any number of consumers and provides methods to seek data such
as next(), range(), head(), tail().  Each BufferReader instance has it's own cursor keeping track of
what data was last seen."""

__all__ = ["BufferReader"]

from contextlib import suppress
import threading
import time
from typing import Optional, Callable, Union

from stream2py.utility.locked_sorted_deque import RWLockSortedDeque


def defaulted_values(source_dict, defaults):
    """Returns the values of source_dict where None values are replaced with the
    corresponding `default_dict` values.

    >>> defaults = {'a': 1, 'b': 2, 'c': 3}
    >>> tuple(defaulted_values({'a': None, 'b': 22, 'c': None}, defaults))
    (1, 22, 3)
    >>> tuple(defaulted_values({'a': False, 'b': True, 'c': None}, defaults))
    (False, True, 3)
    """
    return {
        k: v if v is not None else defaults[k] for k, v in source_dict.items()
    }.values()


class BufferReader:
    """Reader that is constructed from StreamBuffer.mk_reader()

    >>> from stream2py import StreamBuffer, BufferReader
    >>> from stream2py.examples.source_reader import SimpleCounterString
    >>>
    >>> source_reader = SimpleCounterString(start=0, stop=100)
    >>> stream_buffer = StreamBuffer(source_reader=source_reader, maxlen=100)
    >>> stream_buffer.start()
    >>>
    >>> buffer_reader = stream_buffer.mk_reader()
    >>> isinstance(buffer_reader, BufferReader)
    True
    >>> buffer_reader.is_stopped
    False
    >>> buffer_reader.last_item == None  # None until value is seen
    True
    >>> buffer_reader.next() # get first item
    's0'
    >>> buffer_reader.last_item # check last_item cursor
    's0'
    >>> # next will not update last_item cursor
    >>> buffer_reader.next(peek=True), buffer_reader.last_item
    ('s1', 's0')
    >>> # same as what was peeked but now cursor is updated
    >>> buffer_reader.next(), buffer_reader.last_item
    ('s1', 's1')
    >>> buffer_reader.range(start=5, stop=10)
    ['s5', 's6', 's7', 's8', 's9', 's10']
    >>> buffer_reader.last_item
    's10'
    >>> buffer_reader.range(start=5, stop=10, step=3), buffer_reader.last_item
    (['s5', 's8'], 's8')
    >>> buffer_reader.range(start=10, stop=15, peek=True)
    ['s10', 's11', 's12', 's13', 's14', 's15']
    >>> buffer_reader.last_item # unchanged with peek
    's8'
    >>> buffer_reader.last_key # key of last_item
    8
    >>> # only 9 is greater than last item key
    >>> buffer_reader.range(start=0, stop=9, only_new_items=True)
    ['s9']
    >>> buffer_reader.head(), buffer_reader.last_item, buffer_reader.last_key
    ('s0', 's0', 0)
    >>> buffer_reader.tail(), buffer_reader.last_item, buffer_reader.last_key
    ('s99', 's99', 99)
    >>>
    >>> stream_buffer.stop()
    >>>
    >>> buffer_reader.is_stopped
    True
    """

    # Set by the stream source that made the reader; a reader made directly has none
    onclose: Optional[Callable] = None
    onopen: Optional[Callable] = None

    def __init__(
        self,
        buffer: RWLockSortedDeque,
        source_reader_info: dict,
        stop_event: threading.Event,
        *,
        blocking=False,
        timeout=None,
        read_size=1,
        peek=False,
        strict_n=False,
        ignore_no_item_found=False,  # TODO: should this be True to be aligned with iter?
    ) -> None:
        """

        The `read_size`, `peek`, `strict_n` and `ignore_no_item_found` parameters
        are used as defaults of the
        `read` method. More importanty -- since the default read is used by
        `__next__` and therefore by `__iter__`, the `read_size` and `peek` these
        parameters define the behavior of

        :param buffer:
        :param source_reader_info:
        :param stop_event: threading.Event for source read loop
        :param blocking: if True, by default ``read`` waits for the next item when
            none is available yet (see ``read``). Iteration is unaffected.
        :param timeout: default ``timeout`` of blocking reads (``None``: no limit)
        :param read_size: number of items to return by default when reading.
            Is also used as the "chunk size" when iterating.
        :param peek: if True, by default, last_item cursor will not be updated during a
            read
        :param ignore_no_item_found: if True, by default return None when no next item
            instead of raising exception during a read
        :param strict_n: if True, by default a ValueError witll be raised if the
            exact number of requested items are not available when reading.
        """
        assert isinstance(buffer, RWLockSortedDeque)
        assert isinstance(stop_event, threading.Event)

        self._source_reader_info = source_reader_info
        self._buffer = buffer
        self._last_item = None
        self._last_key = None
        self._join_items = None  # set by the buffer from the source reader, if offered
        self._slice_item = None
        self._stop_event = stop_event
        self._sleep_time_on_iter_none_s = 0.1
        self.read_size = read_size  # read_size used by __next__
        self.peek = peek
        self.ignore_no_item_found = ignore_no_item_found
        self.strict_n = strict_n
        self.blocking = blocking
        self.timeout = timeout
        # _read_kwargs will be used as the defaults of the read method as well as
        # the kwargs of the __next__ method (with ignore_no_item_found=True forced)
        self._read_kwargs = dict(
            n=self.read_size,
            peek=self.peek,
            ignore_no_item_found=self.ignore_no_item_found,
            strict_n=self.strict_n,
        )
        # The _read_kwargs_for_iter should be the same as the _read_kwargs, but with
        # forced ignore_no_item_found=True so that __iter__ always returns a value, and
        # doesn't throw an error (because iter is blocking)
        self._read_kwargs_for_next = dict(self._read_kwargs, ignore_no_item_found=True)

    def __iter__(self):
        """Iterate over the items."""
        while True:
            stopped = self.is_stopped  # looked at before the read, which drains
            try:
                _next = next(self)
            except StopIteration:
                # Stream is stopped and exhausted
                return

            if _next is not None:
                yield _next
            elif stopped:
                return
            else:
                # Let next() drain any final items before ending the iteration.
                self._stop_event.wait(self._sleep_time_on_iter_none_s)

    def __next__(self):
        """Return the next item from the buffer.

        Raises StopIteration when the stream is stopped and no more data is available.
        Returns None when temporarily no data is available but stream is still running.

        This makes BufferReader compatible with Python's iterator protocol while
        handling the streaming use case where "no data yet" is different from "exhausted".
        """
        # Call read with the args fixed by init
        result = self.read(**self._read_kwargs_for_next)

        if result is None and self.is_stopped:
            # The producer may have appended its last item and stopped between
            # the empty read and the stop check. Check the buffer once more.
            result = self.read(**self._read_kwargs_for_next)
            if result is None:
                raise StopIteration

        return result

    def set_sleep_time_on_iter_none(
        self, sleep_time_s: Union[int, float] = 0.1
    ) -> None:
        """Set the sleep time of the iter yield loop when next data item is not yet available.

        :param sleep_time_s: seconds to sleep
        """
        self._sleep_time_on_iter_none_s = sleep_time_s

    def is_same_buffer(self, other_buffer_reader):
        """Check if reader is looking at the same buffer"""
        return (
            self.__class__ == other_buffer_reader.__class__
            and self._stop_event == other_buffer_reader._stop_event
        )

    @property
    def is_stopped(self) -> bool:
        """Checks if stop event has been set by StreamBuffer.

        :return: bool
        """
        return self._stop_event.is_set()

    @property
    def source_reader_info(self) -> dict:
        """A dict with important source info set by SourceReader.

        :return: dict
        """
        return self._source_reader_info

    @property
    def last_key(self):
        """key to last seen item cursor"""
        return self._last_key

    def _getlast_item(self):
        return self._last_item

    def _setlast_item(self, item) -> None:
        self._last_key = self._buffer.key(item)
        self._last_item = item

    def _dellast_item(self) -> None:
        del self._last_item
        self._last_item = None
        del self._last_key
        self._last_key = None

    last_item = property(
        _getlast_item, _setlast_item, _dellast_item, "last seen item cursor"
    )

    def range(
        self,
        start,
        stop,
        step=None,
        *,
        peek=False,
        ignore_no_item_found=None,
        only_new_items=False,
        start_le=False,
        stop_ge=False,
        join=False,
    ):
        """Enables:
        1. Get last n minutes
        2. Give me data I don't have

        :param start: starting range key of item inclusive
        :param stop: ending range key of item inclusive
        :param step:
        :param peek: if True, last_item cursor will not be updated
        :param ignore_no_item_found: if True, return None when no next item
            instead of raising exception.
        :param only_new_items: if True and no new items, raise ValueError
            or return None if ignore_no_item_found
        :param start_le: if True, increase the search range to find start less than or equal by
            rounding down if start is in between keys,
            i.e. keys=[0, 10, 20], start=9 will include key=0
        :param stop_ge: if True, raise ValueError when there is no key greater than or equal to
            stop in buffer, if ignore_no_item_found is also True, return None instead of ValueError
        :param join: if True, return ONE item instead of a list: the items in range
            trimmed to exactly ``[start, stop]`` and joined, using the source reader's
            ``slice_item`` and ``join_items`` (both must be implemented, otherwise
            NotImplementedError is raised before anything is read). Implies
            ``start_le=True`` so the chunk containing ``start`` is included, and is
            incompatible with ``step``. The ``last_item`` cursor still moves to the
            last *buffer* item, not the trimmed one. With ``only_new_items`` the
            joined item starts after the cursor. When nothing is found the result is
            the same as without ``join`` (``[]``, ``None`` or an exception).
        :return: list of items in range (a single joined item if ``join``)
        """
        if join:
            if step is not None:
                raise ValueError("range(join=True) doesn't support step")
            if self._join_items is None or self._slice_item is None:
                raise NotImplementedError(
                    "range(join=True) needs the source reader to implement both "
                    "join_items(items) and slice_item(item, start, stop)"
                )
            start_le = True
        if ignore_no_item_found is None:
            ignore_no_item_found = self._read_kwargs.get("ignore_no_item_found", False)
        with self._buffer.reader_lock() as reader:
            if only_new_items and self.last_key is not None:
                # from the reader already held: taking the read lock again could wait
                # for ever on a writer that is waiting for this reader
                try:
                    _next_key = reader.key(reader.find_gt(self.last_key))
                except ValueError:  # ValueError: No item found with key above
                    if ignore_no_item_found:
                        return None
                    raise
                _start = start if start > _next_key else _next_key
            else:
                _start = start
            trim_start = (
                _start  # where the joined item must begin, before start_le widens
            )
            if start_le is True:
                with suppress(
                    ValueError
                ):  # ValueError: No item found with key at or below: _start
                    _start = reader.key(reader.find_le(_start))
            if stop_ge is True:
                try:
                    stop = reader.key(reader.find_ge(stop))
                except (
                    ValueError
                ) as e:  # ValueError: No item found with key at or above: stop
                    if ignore_no_item_found:
                        return None
                    raise e

            items = reader.range(_start, stop, step)

        if not peek:
            try:
                self.last_item = items[-1]
            except IndexError as e:  # IndexError: list index out of range
                if ignore_no_item_found:
                    return None
                raise e
        if join and items:
            return self._trim_and_join(items, trim_start, stop)
        return items

    def _trim_and_join(self, items, start, stop):
        """Trim the first and last of ``items`` to ``[start, stop]`` and join them.

        Only the ends can overhang the query (the keys are ordered), and a single
        item is both ends at once."""
        items = list(items)
        items[0] = self._slice_item(items[0], start, None)
        items[-1] = self._slice_item(items[-1], None, stop)
        return self._join_items(items)

    def tail(self, *, peek=False, ignore_no_item_found=False, only_new_items=False):
        """Finds the last item in buffer. Raise ValueError if no item found.

        :param peek: if True, last_item cursor will not be updated
        :param ignore_no_item_found: if True, return None when no next item
            instead of raising exception
        :param only_new_items: if True and no new items, raise ValueError
            or return None if ignore_no_item_found
        :return: tail item
        """
        with self._buffer.reader_lock() as reader:
            if only_new_items:
                try:
                    item = reader.find_last_gt(self.last_key)
                except (
                    ValueError
                ) as e:  # ValueError: No item found with key above: self.last_key
                    if ignore_no_item_found:
                        return None
                    raise e
                except TypeError as e:
                    # TypeError: '>' not supported between instances of type(key) and 'NoneType'
                    if self.last_item is None:  # first time reading a value from buffer
                        item = reader[-1]
                    else:
                        raise e
            else:
                try:
                    item = reader[-1]
                except IndexError as e:  # IndexError: deque index out of range
                    if ignore_no_item_found:
                        return None
                    raise e
        if not peek:
            self.last_item = item
        return item

    def head(self, *, peek=False):
        """The first item in the buffer; with ``peek=True`` the read cursor is not moved."""
        with self._buffer.reader_lock() as reader:
            item = reader[0]
        if not peek:
            self.last_item = item
        return item

    def read(
        self,
        n=None,
        *,
        peek=None,
        ignore_no_item_found=None,
        strict_n=None,
        blocking=None,
        timeout=None,
    ):
        """Finds an item with a key greater than the last returned item.
        Raise ValueError if no item found with key above last item.

        Note: Arguments whose values are not specified will be replaced with
        self.

        :param n: number of items to return
        :param peek: if True, last_item cursor will not be updated
        :param ignore_no_item_found: if True, return None when no next item
            instead of raising exception
        :param strict_n: if True, raise ValueError if n items are not available
        :param blocking: if True, wait to return next item if not yet available.
            Defaults to the reader's ``blocking`` (False unless set at construction).
        :param timeout: only used when ``blocking`` is True. Defaults to the reader's
            ``timeout``. Maximum number of seconds
            to wait; ``None`` (default) waits until an item is available or the stream
            stops. When it runs out, returns None (as when the stream stops).
        :return: next item or list of next items if n > 1
        """
        n, peek, ignore_no_item_found, strict_n = defaulted_values(
            dict(
                n=n,
                peek=peek,
                ignore_no_item_found=ignore_no_item_found,
                strict_n=strict_n,
            ),
            defaults=self._read_kwargs,
        )
        # # Is the following alternative clearer or more efficient?
        # n = n or self._read_kwargs['n']
        # peek = peek or self._read_kwargs['peek']
        # ignore_no_item_found = (
        #         ignore_no_item_found or self._read_kwargs['ignore_no_item_found']
        # )
        # strict_n = strict_n or self._read_kwargs['strict_n']

        if blocking is None:
            blocking = self.blocking
        if timeout is None:
            timeout = self.timeout
        if blocking is True:
            deadline = None if timeout is None else time.monotonic() + timeout
            while True:
                stopped = self.is_stopped  # before the read: no last item is missed
                _read = self.read(
                    n,
                    peek=peek,
                    ignore_no_item_found=True,
                    strict_n=strict_n,
                    blocking=False,
                )
                if _read is not None:
                    return _read
                elif stopped:
                    return None
                elif deadline is None:
                    time.sleep(self._sleep_time_on_iter_none_s)
                else:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    time.sleep(min(self._sleep_time_on_iter_none_s, remaining))

        with self._buffer.reader_lock() as reader:
            try:
                next_item = reader.find_gt(self.last_key)
            except ValueError as e:  # ValueError: No item found with key above:
                # self.last_key
                if ignore_no_item_found:
                    return None
                raise e
            except TypeError as e:
                # TypeError: '<' not supported between instances of 'NoneType' and type(key)
                if self.last_item is None:  # first time reading a value from buffer
                    next_item = reader[0]
                else:
                    raise e
            if n > 1:
                i = reader.index(next_item)
                j = i + n
                if strict_n and j > len(reader):  # fewer than n items from i on
                    raise ValueError(
                        f"Number of items found is less than n: strict_n={strict_n}, n={n}"
                    )

                next_items_list = reader.range_by_index(i, j)
                if not peek:
                    self.last_item = next_items_list[-1]
                return next_items_list
            if not peek:
                self.last_item = next_item
            return next_item

    def next(self, n=1, *, peek=False, ignore_no_item_found=False, strict_n=False):
        """Deprecated alias of :meth:`read`."""
        from warnings import warn

        warn(
            f"Deprecated. next is deprecated. Use read method instead",
            DeprecationWarning,
        )
        return self.read(
            n=n, peek=peek, ignore_no_item_found=ignore_no_item_found, strict_n=strict_n
        )

    def enter(self):
        """Alias of ``__enter__``."""
        return self.open()

    def exit(self):
        """Alias of ``__exit__``."""
        return self.close()

    def open(self):
        """Open the resource."""
        return self

    def close(self) -> None:
        """Close the resource."""
        if self.onclose:
            self.onclose()

    def __enter__(self):
        """Enter the context (start or open the resource) and return it."""
        return self.enter()

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Leave the context (stop or close the resource)."""
        return self.exit()

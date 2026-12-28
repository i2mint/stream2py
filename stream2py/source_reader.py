"""
A SourceReader defines how to get data with the methods: open(), read(), and close(), and also how
the data is ordered with the key() method and an info property describing the instance."""

__all__ = ["SourceReader"]


from abc import ABCMeta, abstractmethod
import time
from typing import Optional, Any, Union, NewType, Iterator

from stream2py.protocols import Source
from stream2py.utility.typing_hints import ComparableType


class SourceReader(Source, metaclass=ABCMeta):
    """(deprecated) Abstract class interface to be used by StreamBuffer.

    A source that can end sets its ``is_exhausted`` attribute to ``True`` (that very
    value) when ``read`` returns ``None`` for "nothing more", rather than for "nothing
    yet". ``StreamBuffer`` then closes the source, and its readers end once they have
    given what is left. ``open`` should set it back to ``False`` if the source can be
    read again. Iterating over the source itself does not look at it.

    >>> from stream2py import SourceReader
    >>>
    >>> class SimpleCounterString(SourceReader):
    ...     '''Count in range returning a string formatted as f"s{count}"'''
    ...     def __init__(self, start, stop):
    ...         assert start < stop
    ...         self.start = start
    ...         self.stop = stop
    ...         self.range_iterator = None
    ...         self.open_count = 0
    ...
    ...     def open(self):
    ...         self.open_count += 1
    ...         self.range_iterator = iter(range(self.start, self.stop))
    ...         self._closed = False
    ...
    ...     def read(self):
    ...         value = next(self.range_iterator, None)
    ...         if value is not None:
    ...             return f's{value}'
    ...         else:
    ...             return None
    ...
    ...     def close(self):
    ...         del self.range_iterator
    ...         self.range_iterator = None
    ...         self._closed = True
    ...
    ...     @property
    ...     def info(self):
    ...         return dict(start=self.start, stop=self.stop, open_count=self.open_count)
    ...
    ...     def key(self, data):
    ...         return int(data[1:])
    ...
    >>> source_reader = SimpleCounterString(start=0, stop=10)
    >>> source_reader.closed
    True
    >>> source_reader.open()
    >>> source_reader.closed
    False
    >>> source_reader.info
    {'start': 0, 'stop': 10, 'open_count': 1}
    >>> source_reader.read()
    's0'
    >>> source_reader.close()
    >>> source_reader.closed
    True
    >>> with source_reader:
    ...     source_reader.info
    ...     source_reader.read()
    ...     source_reader.read()
    ...     source_reader.read()
    {'start': 0, 'stop': 10, 'open_count': 2}
    's0'
    's1'
    's2'
    """

    _sleep_time_on_iter_none_s = 0.001
    _closed = True  # SourceReader starts in closed state
    is_exhausted: bool = False  # see the class docstring

    def __iter__(self):
        """Iterate over the items."""
        while True:
            _next = self.read()
            if _next is not None:
                yield _next
            else:
                time.sleep(self._sleep_time_on_iter_none_s)

    def set_sleep_time_on_iter_none(
        self, sleep_time_s: Union[int, float] = 0.001
    ) -> None:
        """Set the sleep time of the iter yield loop when next data item is not yet available.

        :param sleep_time_s: seconds to sleep
        """
        self._sleep_time_on_iter_none_s = sleep_time_s

    @abstractmethod
    def open(self) -> None:
        """Set up source to be read and set some source info affected by open time like the time of
        open. Will be called in StreamBuffer immediately before first read."""

    @abstractmethod
    def close(self) -> None:
        """Close and clean up source reader.
        Will be called when StreamBuffer stops or if an exception is raised during read and append
        loop.
        """

    @property
    def info(self) -> dict:
        """A dict with important source info. Default can be init_kwargs and open timestamp.

        This info will be available in BufferReader after SourceReader has opened but any changes
        made between open and close are not guaranteed to be visible. Any continuous status updates
        should be included with read data instead.

        :return: dict
        """
        return {}

    @abstractmethod
    def key(self, data: Any) -> ComparableType:
        """
        Converts data into a comparable value to sort by

        :param data: the return value of the 'read' method
        :return: ComparableType
        """
        raise NotImplementedError(
            "Implement the 'key' method to convert data into a comparable value to sort by"
        )

    def join_items(self, items: list) -> Any:
        """(Optional) Join consecutive data items into one data item.

        Implement together with ``slice_item`` to let ``BufferReader.range(...,
        join=True)`` return the exact span asked for, as a single item (e.g. several
        waveform chunks concatenated). Not abstract: sources whose items can't be
        joined just don't override it.

        :param items: non-empty list of data items, in key order
        :return: one data item
        """
        raise NotImplementedError("Implement 'join_items' to support range(join=True)")

    def slice_item(self, item: Any, start=None, stop=None) -> Any:
        """(Optional) The part of ``item`` whose keys fall within ``[start, stop]``.

        ``None`` for a bound means unbounded on that side; an item that needs no
        trimming can be returned as is. See ``join_items``. Must be pure (items in the
        buffer are shared, never mutate them) and keyed on absolute keys: it is applied
        once per bound, so a lone item is sliced twice (``start`` then ``stop``).

        :param item: a data item as returned by ``read``
        :return: a data item of the same kind, possibly shorter
        """
        raise NotImplementedError("Implement 'slice_item' to support range(join=True)")

    @property
    def closed(self) -> bool:
        """True if the source reader is closed, False if it's open.

        Similar to io.IOBase.closed property.

        :return: bool indicating whether the source is closed
        """
        return self._closed

    @property
    def sleep_time_on_read_none_s(self) -> Optional[Union[int, float]]:
        """Sets default sleep time for StreamBuffer when it reads None from SourceReader.
        Useful when you know the period between data points.

        For example if data only comes once every 10 seconds,
        it would be inefficient to try and read again every 0.1 seconds and get None up to 100 times
        but every 10 seconds or even 1 second would be much more reasonable depending on the use
        case. Not necessary if read is a blocking function that always returns a data point.

        Default is None which delegates the sleep time to StreamBuffer's default.

        :return: Optional[Union[int, float]] number of seconds to sleep
        """
        return None

    timestamp_seconds_to_unit_conversion: Union[int, float] = 1e6  # to microseconds

    @classmethod
    def get_timestamp(cls) -> int:
        """Get timestamp of now as int microseconds

        :return: timestamp in UTC microseconds
        """
        return int(time.time() * cls.timestamp_seconds_to_unit_conversion)

    def __enter__(self):
        """Enter the context (start or open the resource) and return it."""
        self.open()
        self._closed = False
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Leave the context (stop or close the resource)."""
        self.close()
        self._closed = True

    enter, exit = __enter__, __exit__

    def stream_buffer(
        self,
        maxlen: int,
        sleep_time_on_read_none_s: Optional[Union[int, float]] = None,
        auto_drop=True,
    ):
        """A :class:`StreamBuffer` fed by this reader, holding up to ``maxlen`` items."""
        from stream2py.stream_buffer import StreamBuffer

        return StreamBuffer(
            self,
            maxlen=maxlen,
            sleep_time_on_read_none_s=sleep_time_on_read_none_s,
            auto_drop=auto_drop,
        )


StreamItem = NewType("StreamItem", Any)


class QuickSourceReader(SourceReader):
    """
    A `SourceReader` with whose only required method is the read method.

    - open just sets an `open_time` attribute and a `read_idx` attribute (to 0)
    - close does nothing
    - info returns a `{`open_time`: ..., `open_instance`: ...}` dict
    - key just returns the data itself
    """

    read_idx = None
    open_time = None
    open_instance = None

    def __iter__(self) -> Iterator[StreamItem]:
        while True:
            _next = self.read()
            if self.is_valid_data(_next):
                yield _next
            else:
                self.when_no_data(_next)

    def is_valid_data(self, data: StreamItem) -> bool:
        """Bool function indicating whether the data should be released in an iteration.

        By default, all non-None data will be considered valid, but some streams
        might indicate "empty data" in a different way.
        In that case, `is_valid_data` can be used to adapt to the situation.

        This filter function is meant to indicate "empty data", or "don't yield this
        data" during iteration, but can also be used simply to filter out data that
        we don't want to release in the iteration.
        """
        return data is not None

    def when_no_data(self, _next=None) -> None:
        """Action taken when data is not valid (not yielded in iteration).
        Usually, the action is to sleep for a fixed amount of seconds to give a
        chance for the source data production to catch up, without hogging resources
        by waiting.
        The `when_no_data` can do much more though, and even use the source_reader
        instance and/or the (non valid) data itself to decide what action to take.

        For example, one may want to have when_no_data do some timing stats to decide
        on the number of seconds to stop, or send an interrupt signal if too many
        "non datas" happen in a row.
        """
        time.sleep(self._sleep_time_on_iter_none_s)

    def open(self) -> None:
        self.read_idx = 0
        self.open_time = self.get_timestamp()
        self.open_instance = self
        self._closed = False

    def close(self) -> None:
        """A dummy close class"""
        self._closed = True

    @property
    def info(self):
        return {
            "open_time": self.open_time,
            "open_instance": str(self.open_instance),
        }

    def key(self, data: StreamItem):
        return data

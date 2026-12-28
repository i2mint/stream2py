"""mk_stream_buffer: a None from read_stream means "no data yet", also when the
data is enumerated."""

import time

from stream2py.simply import mk_stream_buffer
from stream2py.tests.utils_for_testing import wait_until


def test_none_is_not_numbered_into_the_buffer():
    items = iter(["a", None, "b", "c"])
    with mk_stream_buffer(
        read_stream=lambda _: next(items, None),
        maxlen=None,
        sleep_time_on_read_none_seconds=0.01,
    ) as stream_buffer:
        reader = stream_buffer.mk_reader()
        assert wait_until(lambda: len(stream_buffer.source_buffer) >= 3)
        time.sleep(0.2)  # the source now only gives None
        assert len(stream_buffer.source_buffer) == 3
        assert reader.read(3) == [(0, "a"), (1, "b"), (2, "c")]

"""VideoRecorder._decode() on synthetic sensor_msgs/Image messages (issue #8).

Messages are plain namespaces with the Image fields the decoder reads, so
these tests need NumPy and OpenCV but not ROS.
"""

from types import SimpleNamespace

import numpy as np
import pytest

from support.fake_ros import import_video_recorder

VideoRecorder = import_video_recorder().VideoRecorder

HEIGHT, WIDTH = 2, 3


def image(encoding, pixels, step=None, is_bigendian=0):
    """Build an Image-like message from an (H, W[, C]) array of pixels."""
    pixels = np.asarray(pixels)
    height, width = pixels.shape[:2]
    row_bytes = pixels[0].nbytes
    rows = pixels.reshape(height, -1)
    if is_bigendian and pixels.dtype.itemsize > 1:
        rows = rows.astype(pixels.dtype.newbyteorder(">"))
    data = b""
    step = step or row_bytes
    for row in rows:
        data += row.tobytes() + b"\x00" * (step - row_bytes)
    return SimpleNamespace(
        encoding=encoding, height=height, width=width, step=step,
        is_bigendian=is_bigendian, data=data,
    )


def solid(value, channels=None, dtype=np.uint8):
    shape = (HEIGHT, WIDTH) if channels is None else (HEIGHT, WIDTH, channels)
    out = np.empty(shape, dtype=dtype)
    out[...] = value
    return out


def assert_bgr(frame, bgr):
    assert frame.dtype == np.uint8
    assert frame.shape == (HEIGHT, WIDTH, 3)
    assert (frame == np.array(bgr, dtype=np.uint8)).all()


@pytest.mark.parametrize("encoding, pixel, expected_bgr", [
    ("rgb8", (10, 20, 30), (30, 20, 10)),
    ("bgr8", (10, 20, 30), (10, 20, 30)),
    ("rgba8", (10, 20, 30, 255), (30, 20, 10)),
    ("mono8", 77, (77, 77, 77)),
])
def test_8_bit_encodings(encoding, pixel, expected_bgr):
    channels = None if encoding == "mono8" else len(pixel)
    frame = VideoRecorder._decode(image(encoding, solid(pixel, channels)))
    assert_bgr(frame, expected_bgr)


@pytest.mark.parametrize("encoding", ["mono16", "16UC1"])
def test_16_bit_encodings_keep_the_high_byte(encoding):
    frame = VideoRecorder._decode(image(encoding, solid(0x12FF, dtype=np.dtype("<u2"))))
    assert_bgr(frame, (0x12, 0x12, 0x12))


def test_pixel_positions_are_preserved():
    pixels = np.arange(HEIGHT * WIDTH * 3, dtype=np.uint8).reshape(HEIGHT, WIDTH, 3)
    frame = VideoRecorder._decode(image("bgr8", pixels))
    assert (frame == pixels).all()


def test_encoding_is_case_insensitive():
    frame = VideoRecorder._decode(image("RGB8", solid((1, 2, 3), 3)))
    assert_bgr(frame, (3, 2, 1))


@pytest.mark.parametrize("encoding", ["bayer_rggb8", "32FC1", "yuv422", ""])
def test_unsupported_encoding_raises(encoding):
    msg = image("mono8", solid(0))
    msg.encoding = encoding
    with pytest.raises(ValueError, match="Unsupported encoding"):
        VideoRecorder._decode(msg)


@pytest.mark.parametrize("encoding, pixel, channels, dtype, expected_bgr", [
    ("rgb8", (10, 20, 30), 3, np.uint8, (30, 20, 10)),
    ("mono8", 77, None, np.uint8, (77, 77, 77)),
    ("mono16", 0x12FF, None, np.dtype("<u2"), (0x12, 0x12, 0x12)),
])
def test_padded_rows(encoding, pixel, channels, dtype, expected_bgr):
    pixels = solid(pixel, channels, dtype)
    msg = image(encoding, pixels, step=pixels[0].nbytes + 3)
    assert_bgr(VideoRecorder._decode(msg), expected_bgr)


@pytest.mark.parametrize("encoding", ["mono16", "16UC1"])
def test_big_endian_16_bit_matches_little_endian(encoding):
    pixels = solid(0x12FF, dtype=np.dtype("<u2"))
    little = VideoRecorder._decode(image(encoding, pixels, is_bigendian=0))
    big = VideoRecorder._decode(image(encoding, pixels, is_bigendian=1))
    assert (big == little).all()


@pytest.mark.parametrize("is_bigendian", [0, 1])
def test_padded_16_bit_rows_keep_pixel_positions(is_bigendian):
    pixels = np.array([[0x12FF, 0x3401, 0x5602], [0x7803, 0x9A04, 0xBC05]], dtype="<u2")
    msg = image("16UC1", pixels, step=pixels[0].nbytes + 1, is_bigendian=is_bigendian)
    expected = np.repeat((pixels >> 8).astype(np.uint8)[..., None], 3, axis=2)
    np.testing.assert_array_equal(VideoRecorder._decode(msg), expected)


@pytest.mark.parametrize("length_delta", [-1, 1])
def test_buffer_size_must_match_height_times_step(length_delta):
    msg = image("mono8", solid(77), step=WIDTH + 2)
    msg.data = msg.data[:-1] if length_delta < 0 else msg.data + b"\x00"
    with pytest.raises(ValueError, match="buffer size"):
        VideoRecorder._decode(msg)


def test_step_must_fit_one_pixel_row():
    msg = image("bgr8", solid((1, 2, 3), channels=3))
    msg.step -= 1
    with pytest.raises(ValueError, match="step.*row"):
        VideoRecorder._decode(msg)


def test_dimensions_must_be_positive():
    msg = image("mono8", solid(77))
    msg.width = 0
    with pytest.raises(ValueError, match="dimensions"):
        VideoRecorder._decode(msg)

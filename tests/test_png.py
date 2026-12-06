import binascii
import struct
import zlib

import pytest

from sprite_sheet_pack.image import Image
from sprite_sheet_pack.png import (
    PNG_SIGNATURE,
    PngError,
    decode_png,
    encode_png,
)

from .png_helpers import gray_rows, make_png, rgba_pixels, rgba_png

RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)
BLUE = (0, 0, 255, 255)
CLEAR = (0, 0, 0, 0)


def gradient(width, height):
    return [
        [((x * 17) % 256, (y * 29) % 256, (x * y) % 256, 255 - (x * 3) % 256) for x in range(width)]
        for y in range(height)
    ]


@pytest.mark.parametrize("filter_type", [0, 1, 2, 3, 4])
def test_decodes_each_png_filter(filter_type):
    pixels = gradient(5, 4)
    data = rgba_png(5, 4, pixels, filters=[filter_type] * 4)
    image = decode_png(data)
    assert (image.width, image.height) == (5, 4)
    for y in range(4):
        for x in range(5):
            assert image.pixel(x, y) == pixels[y][x]


def test_decodes_mixed_filters_per_row():
    pixels = gradient(3, 5)
    data = rgba_png(3, 5, pixels, filters=[0, 1, 2, 3, 4])
    image = decode_png(data)
    for y in range(5):
        for x in range(3):
            assert image.pixel(x, y) == pixels[y][x]


def test_encode_decode_roundtrip_rgba():
    pixels = gradient(7, 6)
    image = Image.from_rgba(7, 6, pixels)
    decoded = decode_png(encode_png(image))
    assert decoded.data == image.data


@pytest.mark.parametrize("filter_type", [0, 1, 2, 3, 4])
def test_encoder_supports_forced_filters(filter_type):
    image = Image.from_rgba(4, 3, gradient(4, 3))
    encoded = encode_png(image, filter_type=filter_type)
    assert decode_png(encoded).data == image.data


def test_encoder_writes_expected_chunks():
    image = Image.from_rgba(2, 2, rgba_pixels(2, 2))
    data = encode_png(image)
    assert data.startswith(PNG_SIGNATURE)
    position = 8
    types = []
    while position < len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        chunk_type = data[position + 4 : position + 8]
        payload = data[position + 8 : position + 8 + length]
        (crc,) = struct.unpack(">I", data[position + 8 + length : position + 12 + length])
        assert crc == binascii.crc32(chunk_type + payload) & 0xFFFFFFFF
        types.append(chunk_type)
        position += 12 + length
    assert types == [b"IHDR", b"IDAT", b"IEND"]


def test_decodes_grayscale_8bit():
    data = make_png(2, 2, 0, 8, gray_rows([[0, 128], [255, 64]]))
    image = decode_png(data)
    assert image.pixel(0, 0) == (0, 0, 0, 255)
    assert image.pixel(1, 0) == (128, 128, 128, 255)
    assert image.pixel(0, 1) == (255, 255, 255, 255)


def test_decodes_grayscale_1bit():
    data = make_png(8, 1, 0, 1, gray_rows([[1, 0, 1, 0, 0, 1, 1, 0]], bit_depth=1))
    image = decode_png(data)
    assert [image.pixel(x, 0)[0] for x in range(8)] == [255, 0, 255, 0, 0, 255, 255, 0]


def test_decodes_grayscale_4bit():
    data = make_png(2, 1, 0, 4, gray_rows([[0, 15]], bit_depth=4))
    image = decode_png(data)
    assert image.pixel(0, 0)[0] == 0
    assert image.pixel(1, 0)[0] == 255


def test_decodes_gray_alpha():
    rows = [bytes((10, 20, 30, 40))]
    data = make_png(2, 1, 4, 8, rows)
    image = decode_png(data)
    assert image.pixel(0, 0) == (10, 10, 10, 20)
    assert image.pixel(1, 0) == (30, 30, 30, 40)


def test_decodes_indexed_with_palette_and_alpha():
    palette = [(255, 0, 0), (0, 255, 0)]
    rows = [bytes((0, 1))]
    data = make_png(2, 1, 3, 8, rows, palette=palette, trns=bytes((0, 128)))
    image = decode_png(data)
    assert image.pixel(0, 0) == (255, 0, 0, 0)
    assert image.pixel(1, 0) == (0, 255, 0, 128)


def test_decodes_rgb_with_transparency_key():
    rows = [bytes((255, 0, 0, 0, 0, 255))]
    data = make_png(2, 1, 2, 8, rows, trns=struct.pack(">HHH", 255, 0, 0))
    image = decode_png(data)
    assert image.pixel(0, 0) == (255, 0, 0, 0)
    assert image.pixel(1, 0) == (0, 0, 255, 255)


def test_decodes_16bit_rgba_using_high_byte():
    rows = [struct.pack(">HHHH", 0x1234, 0x5678, 0x9ABC, 0xDEF0)]
    data = make_png(1, 1, 6, 16, rows)
    image = decode_png(data)
    assert image.pixel(0, 0) == (0x12, 0x56, 0x9A, 0xDE)


def test_bad_signature_raises():
    with pytest.raises(PngError):
        decode_png(b"not a png at all")


def test_crc_mismatch_raises():
    data = bytearray(rgba_png(1, 1, rgba_pixels(1, 1)))
    data[-5] ^= 0xFF
    with pytest.raises(PngError, match="CRC"):
        decode_png(bytes(data))


def test_truncated_file_raises():
    data = rgba_png(4, 4, rgba_pixels(4, 4))
    with pytest.raises(PngError):
        decode_png(data[:40])


def test_interlaced_png_is_rejected():
    data = make_png(1, 1, 6, 8, [bytes(RED)], interlace=1)
    with pytest.raises(PngError, match="interlaced"):
        decode_png(data)


def test_corrupt_compressed_data_raises():
    data = bytearray(rgba_png(2, 2, rgba_pixels(2, 2)))
    idat = data.index(b"IDAT")
    data[idat + 4] ^= 0xFF
    with pytest.raises(PngError):
        decode_png(bytes(data))


def test_unknown_filter_byte_raises():
    data = bytearray(rgba_png(1, 1, [[RED]]))
    raw = zlib.decompress(bytes(data[data.index(b"IDAT") + 4 : -12]))
    raw = bytes([7]) + raw[1:]
    # rebuild with the broken filter byte
    ihdr = data[8:33]
    broken = bytearray(PNG_SIGNATURE)
    broken += ihdr
    payload = zlib.compress(raw)
    crc = binascii.crc32(b"IDAT" + payload) & 0xFFFFFFFF
    broken += struct.pack(">I", len(payload)) + b"IDAT" + payload + struct.pack(">I", crc)
    broken += b"\x00\x00\x00\x00IEND\xaeB`\x82"
    with pytest.raises(PngError):
        decode_png(bytes(broken))


def test_decodes_indexed_4bit():
    palette = [(1, 2, 3), (4, 5, 6), (7, 8, 9)]
    rows = gray_rows([[0, 1, 2]], bit_depth=4)
    data = make_png(3, 1, 3, 4, rows, palette=palette)
    image = decode_png(data)
    assert image.pixel(0, 0) == (1, 2, 3, 255)
    assert image.pixel(1, 0) == (4, 5, 6, 255)
    assert image.pixel(2, 0) == (7, 8, 9, 255)


def test_decodes_grayscale_16bit():
    rows = gray_rows([[0x1234, 0xFFFF]], bit_depth=16)
    data = make_png(2, 1, 0, 16, rows)
    image = decode_png(data)
    assert image.pixel(0, 0) == (0x12, 0x12, 0x12, 255)
    assert image.pixel(1, 0) == (255, 255, 255, 255)

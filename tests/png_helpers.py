"""Independent PNG writer used to build decoder fixtures.

This deliberately re-implements filtering instead of calling the package, so a
bug in the codec cannot hide behind a matching bug in the fixture builder.
"""

import binascii
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def chunk(chunk_type, payload):
    crc = binascii.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def filter_row(filter_type, row, prior, bpp):
    if filter_type == 0:
        return bytes(row)
    out = bytearray(len(row))
    for i, value in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        up = prior[i] if prior is not None else 0
        up_left = prior[i - bpp] if (prior is not None and i >= bpp) else 0
        if filter_type == 1:
            predictor = left
        elif filter_type == 2:
            predictor = up
        elif filter_type == 3:
            predictor = (left + up) >> 1
        elif filter_type == 4:
            predictor = paeth(left, up, up_left)
        else:
            raise ValueError(filter_type)
        out[i] = (value - predictor) & 0xFF
    return bytes(out)


def make_png(
    width,
    height,
    color_type,
    bit_depth,
    rows,
    filters=None,
    palette=None,
    trns=None,
    interlace=0,
):
    """Build a PNG from already-packed scanline bytes."""
    channels = CHANNELS[color_type]
    stride = (width * channels * bit_depth + 7) // 8
    bpp = max(1, channels * bit_depth // 8)
    if filters is None:
        filters = [0] * height
    assert len(filters) == height
    raw = bytearray()
    prior = None
    for y in range(height):
        row = rows[y]
        assert len(row) == stride, (len(row), stride)
        raw.append(filters[y])
        raw.extend(filter_row(filters[y], row, prior, bpp))
        prior = row
    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, interlace)
    parts = [chunk(b"IHDR", ihdr)]
    if palette is not None:
        parts.append(chunk(b"PLTE", b"".join(bytes(color) for color in palette)))
    if trns is not None:
        parts.append(chunk(b"tRNS", trns))
    parts.append(chunk(b"IDAT", zlib.compress(bytes(raw))))
    parts.append(chunk(b"IEND", b""))
    return SIGNATURE + b"".join(parts)


def rgba_rows(pixel_rows):
    """Pack RGBA tuples into scanline bytes."""
    return [bytes(channel for pixel in row for channel in pixel) for row in pixel_rows]


def rgba_png(width, height, pixel_rows, filters=None):
    return make_png(width, height, 6, 8, rgba_rows(pixel_rows), filters=filters)


def gray_rows(values, bit_depth=8):
    """Pack grayscale sample lists into scanline bytes."""
    if bit_depth == 8:
        return [bytes(row) for row in values]
    if bit_depth == 16:
        return [b"".join(struct.pack(">H", value) for value in row) for row in values]
    per_byte = 8 // bit_depth
    mask = (1 << bit_depth) - 1
    packed = []
    for row in values:
        out = bytearray()
        byte = 0
        count = 0
        for value in row:
            byte = (byte << bit_depth) | (value & mask)
            count += 1
            if count == per_byte:
                out.append(byte)
                byte = 0
                count = 0
        if count:
            byte <<= bit_depth * (per_byte - count)
            out.append(byte)
        packed.append(bytes(out))
    return packed


def rgba_pixels(width, height, color=(255, 0, 0, 255)):
    return [[color for _ in range(width)] for _ in range(height)]


def write_png(path, data):
    with open(path, "wb") as handle:
        handle.write(data)

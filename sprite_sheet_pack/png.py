"""A dependency-free PNG codec.

Decodes non-interlaced PNGs of every standard colour type (grayscale, RGB,
indexed, grayscale+alpha, RGBA) at bit depths 1/2/4/8/16 and normalises them to
8-bit RGBA.  All five PNG scanline filters (0-4) are implemented.  Encoding
always writes 8-bit RGBA with adaptive or forced filtering.
"""

from __future__ import annotations

import binascii
import struct
import zlib

from .image import Image

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

FILTER_NONE = 0
FILTER_SUB = 1
FILTER_UP = 2
FILTER_AVERAGE = 3
FILTER_PAETH = 4
FILTERS = (FILTER_NONE, FILTER_SUB, FILTER_UP, FILTER_AVERAGE, FILTER_PAETH)

_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
_ALLOWED_DEPTHS = {
    0: (1, 2, 4, 8, 16),
    2: (8, 16),
    3: (1, 2, 4, 8),
    4: (8, 16),
    6: (8, 16),
}


class PngError(ValueError):
    """Raised for malformed or unsupported PNG data."""


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _read_chunks(data: bytes):
    if not data.startswith(PNG_SIGNATURE):
        raise PngError("not a PNG file (bad signature)")
    position = len(PNG_SIGNATURE)
    while position + 8 <= len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        chunk_type = data[position + 4 : position + 8]
        start = position + 8
        end = start + length
        if end + 4 > len(data):
            raise PngError(f"truncated {chunk_type!r} chunk")
        payload = data[start:end]
        (expected_crc,) = struct.unpack(">I", data[end : end + 4])
        actual_crc = binascii.crc32(chunk_type + payload) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise PngError(f"CRC mismatch in {chunk_type.decode('latin-1')} chunk")
        yield chunk_type, payload
        position = end + 4
        if chunk_type == b"IEND":
            return
    raise PngError("missing IEND chunk")


def _unfilter(filter_type: int, raw: bytes, prior: bytes | None, bpp: int) -> bytearray:
    if filter_type == FILTER_NONE:
        return bytearray(raw)
    out = bytearray(len(raw))
    if filter_type == FILTER_SUB:
        for i, value in enumerate(raw):
            left = out[i - bpp] if i >= bpp else 0
            out[i] = (value + left) & 0xFF
    elif filter_type == FILTER_UP:
        if prior is None:
            out[:] = raw
        else:
            for i, value in enumerate(raw):
                out[i] = (value + prior[i]) & 0xFF
    elif filter_type == FILTER_AVERAGE:
        for i, value in enumerate(raw):
            left = out[i - bpp] if i >= bpp else 0
            up = prior[i] if prior is not None else 0
            out[i] = (value + ((left + up) >> 1)) & 0xFF
    elif filter_type == FILTER_PAETH:
        for i, value in enumerate(raw):
            left = out[i - bpp] if i >= bpp else 0
            up = prior[i] if prior is not None else 0
            up_left = prior[i - bpp] if (prior is not None and i >= bpp) else 0
            out[i] = (value + _paeth(left, up, up_left)) & 0xFF
    else:
        raise PngError(f"unknown filter type {filter_type}")
    return out


def _unpack_samples(row: bytes, count: int, bit_depth: int) -> list[int]:
    if bit_depth == 8:
        return list(row[:count])
    if bit_depth == 16:
        return [(row[index * 2] << 8) | row[index * 2 + 1] for index in range(count)]
    per_byte = 8 // bit_depth
    mask = (1 << bit_depth) - 1
    values: list[int] = []
    for byte in row:
        for slot in range(per_byte):
            shift = 8 - bit_depth * (slot + 1)
            values.append((byte >> shift) & mask)
            if len(values) == count:
                return values
    return values


def _scale(value: int, bit_depth: int) -> int:
    if bit_depth == 8:
        return value
    if bit_depth == 16:
        return value >> 8
    maximum = (1 << bit_depth) - 1
    return (value * 255 + maximum // 2) // maximum


def decode_png(data: bytes, name: str = "<png>") -> Image:
    """Decode PNG *data* into an RGBA :class:`Image`."""
    header = None
    palette: list[tuple[int, int, int]] = []
    transparency = b""
    idat = bytearray()
    for chunk_type, payload in _read_chunks(data):
        if chunk_type == b"IHDR":
            if len(payload) != 13:
                raise PngError("invalid IHDR length")
            header = struct.unpack(">IIBBBBB", payload)
        elif chunk_type == b"PLTE":
            if len(payload) % 3:
                raise PngError("invalid PLTE length")
            palette = [
                (payload[index], payload[index + 1], payload[index + 2])
                for index in range(0, len(payload), 3)
            ]
        elif chunk_type == b"tRNS":
            transparency = payload
        elif chunk_type == b"IDAT":
            idat.extend(payload)
        elif chunk_type == b"IEND":
            break
        elif chunk_type not in (b"gAMA", b"sRGB", b"iCCP", b"pHYs", b"tEXt", b"zTXt", b"iTXt", b"bKGD", b"cHRM", b"sBIT", b"tIME"):
            # Unknown ancillary chunks are safe to ignore.
            continue

    if header is None:
        raise PngError("missing IHDR chunk")
    width, height, bit_depth, color_type, compression, filter_method, interlace = header
    if width == 0 or height == 0:
        raise PngError("zero-sized PNG")
    if color_type not in _CHANNELS:
        raise PngError(f"unsupported colour type {color_type}")
    if bit_depth not in _ALLOWED_DEPTHS[color_type]:
        raise PngError(f"unsupported bit depth {bit_depth} for colour type {color_type}")
    if compression != 0 or filter_method != 0:
        raise PngError("unsupported compression or filter method")
    if interlace != 0:
        raise PngError("interlaced PNGs are not supported")
    if not idat:
        raise PngError("missing IDAT data")
    if color_type == 3 and not palette:
        raise PngError("indexed PNG without a PLTE chunk")

    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        raise PngError(f"invalid compressed data: {exc}") from exc

    channels = _CHANNELS[color_type]
    bits_per_pixel = channels * bit_depth
    stride = (width * bits_per_pixel + 7) // 8
    bpp = max(1, bits_per_pixel // 8)
    expected = (stride + 1) * height
    if len(raw) < expected:
        raise PngError(f"not enough pixel data: {len(raw)} < {expected}")

    image = Image.blank(width, height)
    prior: bytes | None = None
    position = 0
    transparent_gray = None
    transparent_rgb = None
    if color_type == 0 and len(transparency) >= 2:
        transparent_gray = struct.unpack(">H", transparency[:2])[0]
    elif color_type == 2 and len(transparency) >= 6:
        transparent_rgb = struct.unpack(">HHH", transparency[:6])
    alphas = list(transparency) if color_type == 3 else []

    for y in range(height):
        filter_type = raw[position]
        position += 1
        row = _unfilter(filter_type, raw[position : position + stride], prior, bpp)
        position += stride
        prior = row
        samples = _unpack_samples(row, width * channels, bit_depth)

        for x in range(width):
            base = x * channels
            if color_type == 0:
                gray = samples[base]
                alpha = 0 if transparent_gray is not None and gray == transparent_gray else 255
                value = _scale(gray, bit_depth)
                image.set_pixel(x, y, value, value, value, alpha)
            elif color_type == 2:
                red, green, blue = samples[base], samples[base + 1], samples[base + 2]
                alpha = 255
                if transparent_rgb is not None and (
                    (samples[base], samples[base + 1], samples[base + 2]) == transparent_rgb
                ):
                    alpha = 0
                image.set_pixel(
                    x, y, _scale(red, bit_depth), _scale(green, bit_depth), _scale(blue, bit_depth), alpha
                )
            elif color_type == 3:
                index = samples[base]
                if index >= len(palette):
                    raise PngError(f"palette index {index} out of range")
                red, green, blue = palette[index]
                alpha = alphas[index] if index < len(alphas) else 255
                image.set_pixel(x, y, red, green, blue, alpha)
            elif color_type == 4:
                gray = samples[base]
                alpha = _scale(samples[base + 1], bit_depth)
                value = _scale(gray, bit_depth)
                image.set_pixel(x, y, value, value, value, alpha)
            else:  # colour type 6
                image.set_pixel(
                    x,
                    y,
                    _scale(samples[base], bit_depth),
                    _scale(samples[base + 1], bit_depth),
                    _scale(samples[base + 2], bit_depth),
                    _scale(samples[base + 3], bit_depth),
                )
    return image


def _paeth_filter(row: bytes, prior: bytes | None, bpp: int) -> bytes:
    out = bytearray(len(row))
    for i, value in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        up = prior[i] if prior is not None else 0
        up_left = prior[i - bpp] if (prior is not None and i >= bpp) else 0
        out[i] = (value - _paeth(left, up, up_left)) & 0xFF
    return bytes(out)


def _filter_row(filter_type: int, row: bytes, prior: bytes | None, bpp: int) -> bytes:
    if filter_type == FILTER_NONE:
        return bytes(row)
    out = bytearray(len(row))
    for i, value in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        up = prior[i] if prior is not None else 0
        up_left = prior[i - bpp] if (prior is not None and i >= bpp) else 0
        if filter_type == FILTER_SUB:
            predictor = left
        elif filter_type == FILTER_UP:
            predictor = up
        elif filter_type == FILTER_AVERAGE:
            predictor = (left + up) >> 1
        elif filter_type == FILTER_PAETH:
            predictor = _paeth(left, up, up_left)
        else:
            raise PngError(f"unknown filter type {filter_type}")
        out[i] = (value - predictor) & 0xFF
    return bytes(out)


def _filter_score(row: bytes) -> int:
    return sum(byte if byte < 128 else 256 - byte for byte in row)


def _chunk(chunk_type: bytes, payload: bytes) -> bytes:
    crc = binascii.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)


def encode_png(image: Image, filter_type: int | None = None, level: int = 9) -> bytes:
    """Encode *image* as an 8-bit RGBA PNG.

    With ``filter_type=None`` every row is encoded with all five filters and the
    one with the smallest absolute byte sum is kept (the usual heuristic).
    """
    if filter_type is not None and filter_type not in FILTERS:
        raise PngError(f"filter_type must be 0-4 or None, got {filter_type}")
    if image.width <= 0 or image.height <= 0:
        raise PngError("cannot encode an empty image")

    raw = bytearray()
    prior: bytes | None = None
    stride = image.width * 4
    for y in range(image.height):
        row = bytes(image.data[y * stride : (y + 1) * stride])
        if filter_type is None:
            best_type = FILTER_NONE
            best_row = _filter_row(FILTER_NONE, row, prior, 4)
            best_score = _filter_score(best_row)
            for candidate in FILTERS[1:]:
                filtered = _filter_row(candidate, row, prior, 4)
                score = _filter_score(filtered)
                if score < best_score:
                    best_type, best_row, best_score = candidate, filtered, score
        else:
            best_type = filter_type
            best_row = _filter_row(filter_type, row, prior, 4)
        raw.append(best_type)
        raw.extend(best_row)
        prior = row

    ihdr = struct.pack(">IIBBBBB", image.width, image.height, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw), level)
    return b"".join(
        (
            PNG_SIGNATURE,
            _chunk(b"IHDR", ihdr),
            _chunk(b"IDAT", compressed),
            _chunk(b"IEND", b""),
        )
    )


def read_png(path: str) -> Image:
    with open(path, "rb") as handle:
        return decode_png(handle.read(), name=path)


def write_png(path: str, image: Image, filter_type: int | None = None) -> None:
    with open(path, "wb") as handle:
        handle.write(encode_png(image, filter_type=filter_type))

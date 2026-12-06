"""Minimal RGBA image buffer used by the decoder, packer and atlas builder."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Image:
    """An RGBA image stored as a flat bytearray (row-major, 4 bytes per pixel)."""

    width: int
    height: int
    data: bytearray

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("image dimensions must be positive")
        expected = self.width * self.height * 4
        if len(self.data) != expected:
            raise ValueError(f"expected {expected} bytes, got {len(self.data)}")

    @classmethod
    def blank(cls, width: int, height: int, color: tuple[int, int, int, int] = (0, 0, 0, 0)) -> "Image":
        pixel = bytes(color)
        return cls(width, height, bytearray(pixel * (width * height)))

    @classmethod
    def from_rgba(cls, width: int, height: int, rows: list[list[tuple[int, int, int, int]]]) -> "Image":
        data = bytearray()
        for row in rows:
            if len(row) != width:
                raise ValueError("row width mismatch")
            for pixel in row:
                if len(pixel) != 4:
                    raise ValueError("pixels must be RGBA tuples")
                data.extend(pixel)
        if len(rows) != height:
            raise ValueError("row count mismatch")
        return cls(width, height, data)

    def copy(self) -> "Image":
        return Image(self.width, self.height, bytearray(self.data))

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(f"pixel ({x}, {y}) outside {self.width}x{self.height}")
        offset = (y * self.width + x) * 4
        return tuple(self.data[offset : offset + 4])  # type: ignore[return-value]

    def set_pixel(self, x: int, y: int, r: int, g: int, b: int, a: int = 255) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(f"pixel ({x}, {y}) outside {self.width}x{self.height}")
        offset = (y * self.width + x) * 4
        self.data[offset : offset + 4] = bytes((r & 0xFF, g & 0xFF, b & 0xFF, a & 0xFF))

    def crop(self, left: int, top: int, right: int, bottom: int) -> "Image":
        """Return the region ``[left, right) x [top, bottom)``."""
        if left < 0 or top < 0 or right > self.width or bottom > self.height:
            raise ValueError("crop box outside image")
        if right <= left or bottom <= top:
            raise ValueError("crop box is empty")
        width = right - left
        height = bottom - top
        out = Image.blank(width, height)
        for y in range(height):
            source = ((top + y) * self.width + left) * 4
            target = y * width * 4
            out.data[target : target + width * 4] = self.data[source : source + width * 4]
        return out

    def paste(self, other: "Image", x: int, y: int) -> None:
        """Copy *other* onto this image at (x, y), clipping at the edges."""
        start_x = max(0, -x)
        start_y = max(0, -y)
        end_x = min(other.width, self.width - x)
        end_y = min(other.height, self.height - y)
        if end_x <= start_x or end_y <= start_y:
            return
        for row in range(start_y, end_y):
            source = (row * other.width + start_x) * 4
            target = ((y + row) * self.width + (x + start_x)) * 4
            length = (end_x - start_x) * 4
            self.data[target : target + length] = other.data[source : source + length]

    def fill(self, color: tuple[int, int, int, int]) -> None:
        pixel = bytes(color)
        self.data = bytearray(pixel * (self.width * self.height))

    def alpha_bbox(self, threshold: int = 0) -> tuple[int, int, int, int] | None:
        """Return ``(left, top, right, bottom)`` of non-transparent pixels."""
        stride = self.width * 4
        top = None
        bottom = None
        left = self.width
        right = 0
        for y in range(self.height):
            row_start = y * stride
            row_has_pixel = False
            for x in range(self.width):
                if self.data[row_start + x * 4 + 3] > threshold:
                    row_has_pixel = True
                    if x < left:
                        left = x
                    if x + 1 > right:
                        right = x + 1
            if row_has_pixel:
                if top is None:
                    top = y
                bottom = y + 1
        if top is None or bottom is None:
            return None
        return left, top, right, bottom

    def is_fully_transparent(self, threshold: int = 0) -> bool:
        for index in range(3, len(self.data), 4):
            if self.data[index] > threshold:
                return False
        return True

    def pixel_bytes(self) -> bytes:
        return bytes(self.data)

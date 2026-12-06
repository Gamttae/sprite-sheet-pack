"""Alpha-trimming helpers."""

from __future__ import annotations

from dataclasses import dataclass

from .image import Image


@dataclass
class TrimResult:
    """A (possibly) trimmed image plus the information needed to place it back."""

    image: Image
    offset: tuple[int, int]
    source_size: tuple[int, int]
    trimmed: bool

    @property
    def width(self) -> int:
        return self.image.width

    @property
    def height(self) -> int:
        return self.image.height


def trim_image(image: Image, threshold: int = 0) -> TrimResult:
    """Remove fully transparent borders.

    A completely transparent sprite becomes a 1x1 transparent image so that it
    can still appear in the atlas metadata.
    """
    if not 0 <= threshold <= 255:
        raise ValueError("trim threshold must be between 0 and 255")
    source_size = (image.width, image.height)
    bbox = image.alpha_bbox(threshold)
    if bbox is None:
        return TrimResult(Image.blank(1, 1), (0, 0), source_size, True)
    left, top, right, bottom = bbox
    if (left, top, right, bottom) == (0, 0, image.width, image.height):
        return TrimResult(image, (0, 0), source_size, False)
    return TrimResult(image.crop(left, top, right, bottom), (left, top), source_size, True)

"""Atlas assembly: trimming, deduplication, packing, edge extrusion."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .image import Image
from .packer import pack_boxes
from .trim import TrimResult, trim_image


@dataclass
class Frame:
    """One sprite in the atlas, in top-left atlas coordinates."""

    name: str
    x: int
    y: int
    width: int
    height: int
    source_width: int
    source_height: int
    offset_x: int = 0
    offset_y: int = 0
    trimmed: bool = False
    alias_of: str | None = None

    @property
    def rect(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.width, self.height


@dataclass
class Atlas:
    image: Image
    frames: dict[str, Frame]
    fill_ratio: float
    unique_count: int

    @property
    def width(self) -> int:
        return self.image.width

    @property
    def height(self) -> int:
        return self.image.height


def _digest(image: Image) -> str:
    hasher = hashlib.sha256()
    hasher.update(f"{image.width}x{image.height}:".encode("ascii"))
    hasher.update(image.pixel_bytes())
    return hasher.hexdigest()


def extrude_edges(image: Image, x: int, y: int, width: int, height: int, amount: int) -> None:
    """Copy edge pixels outward by *amount* pixels to stop texture bleeding."""
    if amount <= 0:
        return
    for step in range(1, amount + 1):
        top_row = [image.pixel(x + column, y) for column in range(width)]
        bottom_row = [image.pixel(x + column, y + height - 1) for column in range(width)]
        for column in range(width):
            image.set_pixel(x + column, y - step, *top_row[column])
            image.set_pixel(x + column, y + height - 1 + step, *bottom_row[column])
        for row in range(-step, height + step):
            left = image.pixel(x, y + row)
            right = image.pixel(x + width - 1, y + row)
            image.set_pixel(x - step, y + row, *left)
            image.set_pixel(x + width - 1 + step, y + row, *right)


def build_atlas(
    images: dict[str, Image],
    padding: int = 0,
    extrude: int = 0,
    pot: bool = False,
    algorithm: str = "maxrects",
    trim: bool = False,
    dedupe: bool = False,
    trim_threshold: int = 0,
    max_size: int | None = None,
) -> Atlas:
    """Pack *images* into a new atlas image."""
    if not images:
        raise ValueError("no sprites to pack")
    if padding < 0 or extrude < 0:
        raise ValueError("padding and extrude must be >= 0")
    effective_padding = max(padding, extrude)

    names = sorted(images)
    canonical: dict[str, str] = {}
    by_digest: dict[str, str] = {}
    for name in names:
        if dedupe:
            digest = _digest(images[name])
            if digest in by_digest:
                canonical[name] = by_digest[digest]
                continue
            by_digest[digest] = name
        canonical[name] = name

    unique_names = [name for name in names if canonical[name] == name]
    trims: dict[str, TrimResult] = {}
    for name in unique_names:
        source = images[name]
        trims[name] = trim_image(source, trim_threshold) if trim else TrimResult(
            source, (0, 0), (source.width, source.height), False
        )

    sizes = {name: (trims[name].width, trims[name].height) for name in unique_names}
    packed = pack_boxes(
        sizes,
        algorithm=algorithm,
        padding=effective_padding,
        pot=pot,
        max_size=max_size,
    )

    atlas_image = Image.blank(packed.width, packed.height)
    for name in unique_names:
        x, y, _, _ = packed.placements[name]
        atlas_image.paste(trims[name].image, x, y)
        if extrude:
            extrude_edges(atlas_image, x, y, trims[name].width, trims[name].height, extrude)

    frames: dict[str, Frame] = {}
    for name in names:
        owner = canonical[name]
        trim_result = trims[owner]
        x, y, width, height = packed.placements[owner]
        frames[name] = Frame(
            name=name,
            x=x,
            y=y,
            width=width,
            height=height,
            source_width=trim_result.source_size[0],
            source_height=trim_result.source_size[1],
            offset_x=trim_result.offset[0],
            offset_y=trim_result.offset[1],
            trimmed=trim_result.trimmed,
            alias_of=None if owner == name else owner,
        )

    return Atlas(
        image=atlas_image,
        frames=frames,
        fill_ratio=packed.fill_ratio,
        unique_count=len(unique_names),
    )

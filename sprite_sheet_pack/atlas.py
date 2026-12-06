"""Atlas assembly: trimming, deduplication, packing, edge extrusion."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .image import Image
from .packer import pack_boxes
from .trim import TrimResult, trim_image


@dataclass
class Frame:
    """One sprite in the atlas, in top-left atlas coordinates.

    ``width``/``height`` are the atlas cell, so they are swapped for a frame
    packed with rotation. ``sprite_width``/``sprite_height`` are the trimmed
    sprite in its original orientation, and ``offset_x``/``offset_y`` place
    that trimmed area back inside ``source_width``/``source_height``.
    """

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
    rotated: bool = False
    flip_x: bool = False
    flip_y: bool = False
    sprite_width: int = 0
    sprite_height: int = 0

    def __post_init__(self) -> None:
        if not self.sprite_width:
            self.sprite_width = self.height if self.rotated else self.width
        if not self.sprite_height:
            self.sprite_height = self.width if self.rotated else self.height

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


def rotated_90_clockwise(image: Image) -> Image:
    """Return *image* turned 90 degrees clockwise."""
    out = Image.blank(image.height, image.width)
    for y in range(image.height):
        for x in range(image.width):
            out.set_pixel(image.height - 1 - y, x, *image.pixel(x, y))
    return out


def flipped(image: Image, flip_x: bool, flip_y: bool) -> Image:
    """Return *image* mirrored along the requested axes."""
    out = Image.blank(image.width, image.height)
    for y in range(image.height):
        source_y = image.height - 1 - y if flip_y else y
        for x in range(image.width):
            source_x = image.width - 1 - x if flip_x else x
            out.set_pixel(x, y, *image.pixel(source_x, source_y))
    return out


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
    dedupe_flips: bool = False,
    allow_rotate: bool = False,
) -> Atlas:
    """Pack *images* into a new atlas image.

    ``dedupe_flips`` also merges horizontal, vertical and 180 degree mirrored
    copies of an earlier sprite and records the flip on the alias frame.
    ``allow_rotate`` lets the MaxRects packer turn sprites 90 degrees.
    """
    if not images:
        raise ValueError("no sprites to pack")
    if padding < 0 or extrude < 0:
        raise ValueError("padding and extrude must be >= 0")
    if dedupe_flips:
        dedupe = True
    effective_padding = max(padding, extrude)

    names = sorted(images)
    canonical: dict[str, tuple[str, bool, bool]] = {}
    by_digest: dict[str, tuple[str, bool, bool]] = {}
    for name in names:
        if not dedupe:
            canonical[name] = (name, False, False)
            continue
        image = images[name]
        digest = _digest(image)
        if digest in by_digest:
            canonical[name] = by_digest[digest]
            continue
        match: tuple[str, bool, bool] | None = None
        if dedupe_flips:
            for flip_x, flip_y in ((True, False), (False, True), (True, True)):
                other = by_digest.get(_digest(flipped(image, flip_x, flip_y)))
                if other is not None:
                    owner, owner_x, owner_y = other
                    match = (owner, flip_x ^ owner_x, flip_y ^ owner_y)
                    break
        if match is None:
            match = (name, False, False)
        canonical[name] = match
        by_digest[digest] = match

    unique_names = [name for name in names if canonical[name][0] == name]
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
        allow_rotate=allow_rotate,
    )

    atlas_image = Image.blank(packed.width, packed.height)
    for name in unique_names:
        x, y, width, height = packed.placements[name]
        cell = trims[name].image
        if packed.rotations.get(name):
            cell = rotated_90_clockwise(cell)
        atlas_image.paste(cell, x, y)
        if extrude:
            extrude_edges(atlas_image, x, y, width, height, extrude)

    frames: dict[str, Frame] = {}
    for name in names:
        owner, flip_x, flip_y = canonical[name]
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
            rotated=packed.rotations.get(owner, False),
            flip_x=flip_x,
            flip_y=flip_y,
            sprite_width=trim_result.width,
            sprite_height=trim_result.height,
        )

    return Atlas(
        image=atlas_image,
        frames=frames,
        fill_ratio=packed.fill_ratio,
        unique_count=len(unique_names),
    )

"""Rectangle packers: MaxRects (default) and a simple Shelf algorithm.

Both pack inflated rectangles (sprite + padding on each side) and return the
inner sprite rectangle so callers keep their original pixel sizes.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class PackError(ValueError):
    """Raised when the sprites cannot be packed into the allowed size."""


def next_power_of_two(value: int) -> int:
    if value <= 1:
        return 1
    return 1 << (value - 1).bit_length()


@dataclass
class PackItem:
    key: str
    width: int
    height: int
    x: int = 0
    y: int = 0

    @property
    def inflated_width(self) -> int:
        return self.width + 2 * self.padding

    @property
    def inflated_height(self) -> int:
        return self.height + 2 * self.padding

    padding: int = 0


@dataclass
class PackResult:
    width: int
    height: int
    placements: dict[str, tuple[int, int, int, int]]
    algorithm: str
    fill_ratio: float = 0.0
    bin_width: int = 0
    bin_height: int = 0
    meta: dict[str, int] = field(default_factory=dict)
    rotations: dict[str, bool] = field(default_factory=dict)


@dataclass
class _Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def bottom(self) -> int:
        return self.y + self.h


def _contains(outer: _Rect, inner: _Rect) -> bool:
    return (
        outer.x <= inner.x
        and outer.y <= inner.y
        and outer.right >= inner.right
        and outer.bottom >= inner.bottom
    )


def _intersects(a: _Rect, b: _Rect) -> bool:
    return not (
        b.x >= a.right or b.right <= a.x or b.y >= a.bottom or b.bottom <= a.y
    )


class _MaxRects:
    """MaxRects bin with the short-side-fit heuristic."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.free: list[_Rect] = [_Rect(0, 0, width, height)]

    def find(self, width: int, height: int) -> tuple[_Rect, tuple[int, int]] | None:
        """Return the best free rect (as a node) for *width* x *height*, unplaced."""
        best: _Rect | None = None
        best_score: tuple[int, int] | None = None
        for rect in self.free:
            if rect.w >= width and rect.h >= height:
                leftover_h = rect.w - width
                leftover_v = rect.h - height
                score = (min(leftover_h, leftover_v), max(leftover_h, leftover_v))
                if best_score is None or score < best_score:
                    best_score = score
                    best = rect
        if best is None or best_score is None:
            return None
        return _Rect(best.x, best.y, width, height), best_score

    def place(self, node: _Rect) -> None:
        self._split(node)

    def insert(self, width: int, height: int) -> tuple[int, int] | None:
        found = self.find(width, height)
        if found is None:
            return None
        node, _ = found
        self._split(node)
        return node.x, node.y

    def _split(self, node: _Rect) -> None:
        new_free: list[_Rect] = []
        for free in self.free:
            if not _intersects(free, node):
                new_free.append(free)
                continue
            if node.x > free.x:
                new_free.append(_Rect(free.x, free.y, node.x - free.x, free.h))
            if node.right < free.right:
                new_free.append(_Rect(node.right, free.y, free.right - node.right, free.h))
            if node.y > free.y:
                new_free.append(_Rect(free.x, free.y, free.w, node.y - free.y))
            if node.bottom < free.bottom:
                new_free.append(_Rect(free.x, node.bottom, free.w, free.bottom - node.bottom))
        pruned: list[_Rect] = []
        for index, rect in enumerate(new_free):
            contained = False
            for other_index, other in enumerate(new_free):
                if index != other_index and _contains(other, rect):
                    contained = True
                    break
            if not contained and rect.w > 0 and rect.h > 0:
                pruned.append(rect)
        self.free = pruned


def _shelf_try(items: list[PackItem], width: int, height: int) -> tuple[list[tuple[int, int]], list[bool]] | None:
    shelves: list[tuple[int, int]] = []  # (y, shelf_height)
    positions: list[tuple[int, int]] = []
    for item in items:
        placed = False
        for index, (shelf_y, shelf_height) in enumerate(shelves):
            used_x = sum(
                other.inflated_width
                for other, position in zip(items, positions)
                if position[0] >= 0 and position[1] == shelf_y
            )
            if used_x + item.inflated_width <= width and item.inflated_height <= shelf_height:
                positions.append((used_x, shelf_y))
                placed = True
                break
        if not placed:
            if shelves:
                last_y, last_height = shelves[-1]
                new_y = last_y + last_height
            else:
                new_y = 0
            if new_y + item.inflated_height > height:
                return None
            if item.inflated_width > width:
                return None
            shelves.append((new_y, item.inflated_height))
            positions.append((0, new_y))
    return positions, [False] * len(items)


def _maxrects_try(
    items: list[PackItem], width: int, height: int, allow_rotate: bool = False
) -> tuple[list[tuple[int, int]], list[bool]] | None:
    packer = _MaxRects(width, height)
    positions: list[tuple[int, int]] = []
    rotations: list[bool] = []
    for item in items:
        candidates: list[tuple[tuple[int, int], bool, _Rect]] = []
        orientation = (
            (item.inflated_width, item.inflated_height, False),
            (item.inflated_height, item.inflated_width, True),
        )
        for candidate_width, candidate_height, rotated in orientation:
            if rotated and (not allow_rotate or item.width == item.height):
                continue
            found = packer.find(candidate_width, candidate_height)
            if found is not None:
                node, score = found
                candidates.append((score, rotated, node))
        if not candidates:
            return None
        # Short-side fit first; prefer the unrotated orientation on a tie.
        _, rotated, node = min(candidates, key=lambda candidate: (candidate[0], candidate[1]))
        packer.place(node)
        positions.append((node.x, node.y))
        rotations.append(rotated)
    return positions, rotations


def _candidate_lengths(start: int, total_area: int, limit: int, pot: bool) -> list[int]:
    values: set[int] = set()
    values.add(start)

    def add(value: int) -> None:
        value = max(1, value)
        if pot:
            value = next_power_of_two(value)
        if value <= limit:
            values.add(value)

    add(start)
    root = max(1, int(total_area**0.5))
    add(root)
    add(root - root // 4)
    add(root + root // 4)
    add(root + root // 2)
    value = start
    while value <= limit:
        add(value)
        value *= 2
    return sorted(values)


def pack_boxes(
    sizes: dict[str, tuple[int, int]],
    algorithm: str = "maxrects",
    padding: int = 0,
    pot: bool = False,
    max_size: int | None = None,
    allow_rotate: bool = False,
) -> PackResult:
    """Pack ``{key: (width, height)}`` and return placements in atlas pixels.

    With ``allow_rotate`` the MaxRects packer may turn a sprite 90 degrees so
    its atlas cell is ``height x width``; ``rotations`` reports which sprites
    were turned.
    """
    if padding < 0:
        raise PackError("padding must be >= 0")
    if not sizes:
        raise PackError("nothing to pack")
    if algorithm not in {"maxrects", "shelf"}:
        raise PackError(f"unknown algorithm {algorithm!r}")
    if allow_rotate and algorithm != "maxrects":
        raise PackError("rotation needs --algo maxrects")
    for key, (width, height) in sizes.items():
        if width <= 0 or height <= 0:
            raise PackError(f"sprite {key!r} has an empty size ({width}x{height})")

    items = [PackItem(key=key, width=width, height=height, padding=padding) for key, (width, height) in sizes.items()]
    items.sort(key=lambda item: (-max(item.inflated_width, item.inflated_height), -(item.inflated_width * item.inflated_height), item.key))

    total_area = sum(item.inflated_width * item.inflated_height for item in items)
    max_w = max(item.inflated_width for item in items)
    max_h = max(item.inflated_height for item in items)
    sum_h = sum(item.inflated_height for item in items)
    hard_limit = max_size if max_size is not None else max(total_area, sum_h, max_w, max_h)
    if pot:
        hard_limit = max(hard_limit, next_power_of_two(max(max_w, max_h)))
    if max(max_w, max_h) > hard_limit:
        raise PackError(
            f"a sprite needs {max_w}x{max_h} px including padding, which exceeds --max-size {hard_limit}"
        )

    widths = _candidate_lengths(max_w, total_area, hard_limit, pot)

    best: tuple[tuple[int, int, int, int], int, int, list[tuple[int, int]], list[bool]] | None = None
    for width in widths:
        height = max_h
        if pot:
            height = next_power_of_two(height)
        attempts = 0
        while height <= hard_limit and attempts < 40:
            attempts += 1
            if algorithm == "maxrects":
                trial = _maxrects_try(items, width, height, allow_rotate)
            else:
                trial = _shelf_try(items, width, height)
            if trial is not None:
                positions, rotations = trial
                used_w = max(position[0] + item.inflated_width for position, item in zip(positions, items))
                used_h = max(position[1] + item.inflated_height for position, item in zip(positions, items))
                if allow_rotate:
                    used_w = max(
                        position[0] + (item.inflated_height if rotated else item.inflated_width)
                        for position, item, rotated in zip(positions, items, rotations)
                    )
                    used_h = max(
                        position[1] + (item.inflated_width if rotated else item.inflated_height)
                        for position, item, rotated in zip(positions, items, rotations)
                    )
                if pot:
                    used_w = next_power_of_two(used_w)
                    used_h = next_power_of_two(used_h)
                if used_w > hard_limit or used_h > hard_limit:
                    break
                # Prefer the smaller atlas, then the squarer one, then the
                # fewer rotations: an upright sprite needs no engine support.
                score = (used_w * used_h, abs(used_w - used_h), sum(rotations), used_w)
                if best is None or score < best[0]:
                    best = (score, used_w, used_h, list(positions), list(rotations))
                break
            height = height * 2 if pot else max(height + 1, int(height * 1.5))

    if best is None:
        raise PackError(
            f"could not pack {len(items)} sprite(s) within {hard_limit}px; "
            "raise --max-size or lower --padding/--extrude"
        )

    _, atlas_w, atlas_h, positions, rotations = best
    placements: dict[str, tuple[int, int, int, int]] = {}
    rotation_map: dict[str, bool] = {}
    for item, (x, y), rotated in zip(items, positions, rotations):
        cell_width, cell_height = (item.height, item.width) if rotated else (item.width, item.height)
        placements[item.key] = (x + padding, y + padding, cell_width, cell_height)
        rotation_map[item.key] = rotated

    sprite_area = sum(width * height for width, height in sizes.values())
    fill_ratio = sprite_area / (atlas_w * atlas_h) if atlas_w and atlas_h else 0.0
    return PackResult(
        width=atlas_w,
        height=atlas_h,
        placements=placements,
        algorithm=algorithm,
        fill_ratio=fill_ratio,
        bin_width=atlas_w,
        bin_height=atlas_h,
        rotations=rotation_map,
    )

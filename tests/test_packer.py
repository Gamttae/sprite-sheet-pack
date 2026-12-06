import pytest

from sprite_sheet_pack.packer import PackError, next_power_of_two, pack_boxes


def rects_overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def gap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    horizontal = max(bx - (ax + aw), ax - (bx + bw))
    vertical = max(by - (ay + ah), ay - (by + bh))
    return max(horizontal, vertical)


@pytest.mark.parametrize("algorithm", ["maxrects", "shelf"])
def test_no_overlaps(algorithm):
    sizes = {"a": (10, 10), "b": (20, 6), "c": (7, 13), "d": (5, 5), "e": (16, 16)}
    result = pack_boxes(sizes, algorithm=algorithm, padding=2)
    items = list(result.placements.items())
    for index, (name_a, rect_a) in enumerate(items):
        for name_b, rect_b in items[index + 1 :]:
            assert not rects_overlap(rect_a, rect_b), (name_a, name_b)


@pytest.mark.parametrize("algorithm", ["maxrects", "shelf"])
def test_all_sprites_placed_inside_atlas(algorithm):
    sizes = {"a": (3, 3), "b": (12, 4), "c": (6, 9)}
    result = pack_boxes(sizes, algorithm=algorithm, padding=1)
    assert set(result.placements) == set(sizes)
    for x, y, width, height in result.placements.values():
        assert x >= 1 and y >= 1
        assert x + width <= result.width
        assert y + height <= result.height


def test_padding_is_respected():
    sizes = {"a": (8, 8), "b": (8, 8), "c": (8, 8)}
    result = pack_boxes(sizes, padding=3)
    rects = list(result.placements.values())
    for index, first in enumerate(rects):
        for second in rects[index + 1 :]:
            assert gap(first, second) >= 3


def test_power_of_two_dimensions():
    sizes = {"a": (30, 17), "b": (22, 9), "c": (5, 41)}
    result = pack_boxes(sizes, pot=True, padding=1)
    assert result.width & (result.width - 1) == 0
    assert result.height & (result.height - 1) == 0


def test_pot_dimensions_cover_all_sprites():
    sizes = {"a": (30, 17), "b": (22, 9)}
    result = pack_boxes(sizes, pot=True)
    for x, y, width, height in result.placements.values():
        assert x + width <= result.width
        assert y + height <= result.height


def test_maxrects_is_not_worse_than_shelf_on_dense_set():
    sizes = {f"s{i}": (9, 9) for i in range(16)}
    maxrects = pack_boxes(sizes, algorithm="maxrects")
    shelf = pack_boxes(sizes, algorithm="shelf")
    assert maxrects.width * maxrects.height <= shelf.width * shelf.height


def test_max_size_too_small_raises():
    with pytest.raises(PackError, match="exceeds"):
        pack_boxes({"big": (100, 100)}, max_size=50)


def test_empty_input_raises():
    with pytest.raises(PackError):
        pack_boxes({})


def test_zero_sized_sprite_raises():
    with pytest.raises(PackError):
        pack_boxes({"bad": (0, 5)})


def test_negative_padding_raises():
    with pytest.raises(PackError):
        pack_boxes({"a": (4, 4)}, padding=-1)


def test_unknown_algorithm_raises():
    with pytest.raises(PackError):
        pack_boxes({"a": (4, 4)}, algorithm="guillotine")


def test_deterministic_output():
    sizes = {"a": (11, 7), "b": (3, 19), "c": (8, 8)}
    first = pack_boxes(sizes, padding=1)
    second = pack_boxes(dict(reversed(list(sizes.items()))), padding=1)
    assert first.placements == second.placements
    assert (first.width, first.height) == (second.width, second.height)


def test_next_power_of_two():
    assert next_power_of_two(1) == 1
    assert next_power_of_two(3) == 4
    assert next_power_of_two(32) == 32
    assert next_power_of_two(33) == 64


def test_very_tall_sprite_still_packs():
    result = pack_boxes({"tall": (4, 300), "small": (10, 10)})
    for x, y, width, height in result.placements.values():
        assert y + height <= result.height

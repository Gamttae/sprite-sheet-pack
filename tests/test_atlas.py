import pytest

from sprite_sheet_pack.atlas import build_atlas, extrude_edges
from sprite_sheet_pack.image import Image
from sprite_sheet_pack.png import decode_png, encode_png

RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)
BLUE = (0, 0, 255, 255)
CLEAR = (0, 0, 0, 0)


def solid(width, height, color):
    return Image.blank(width, height, color)


def test_atlas_contains_source_pixels():
    source = Image.from_rgba(2, 2, [[RED, GREEN], [BLUE, CLEAR]])
    atlas = build_atlas({"tile": source})
    frame = atlas.frames["tile"]
    for y in range(2):
        for x in range(2):
            assert atlas.image.pixel(frame.x + x, frame.y + y) == source.pixel(x, y)


def test_atlas_frame_keeps_source_geometry():
    atlas = build_atlas({"tile": solid(3, 5, RED)}, padding=1)
    frame = atlas.frames["tile"]
    assert (frame.width, frame.height) == (3, 5)
    assert (frame.source_width, frame.source_height) == (3, 5)
    assert frame.trimmed is False


def test_trim_removes_transparent_border():
    source = Image.blank(6, 6)
    source.set_pixel(2, 2, *RED)
    source.set_pixel(3, 3, *GREEN)
    atlas = build_atlas({"dot": source}, trim=True)
    frame = atlas.frames["dot"]
    assert (frame.width, frame.height) == (2, 2)
    assert (frame.offset_x, frame.offset_y) == (2, 2)
    assert (frame.source_width, frame.source_height) == (6, 6)
    assert frame.trimmed is True
    assert atlas.image.pixel(frame.x, frame.y) == RED


def test_trim_of_fully_transparent_sprite_becomes_one_pixel():
    atlas = build_atlas({"empty": Image.blank(4, 4)}, trim=True)
    frame = atlas.frames["empty"]
    assert (frame.width, frame.height) == (1, 1)
    assert frame.trimmed is True


def test_dedupe_merges_identical_sprites():
    first = solid(3, 3, RED)
    second = solid(3, 3, RED)
    atlas = build_atlas({"a": first, "b": second}, dedupe=True)
    assert atlas.unique_count == 1
    a = atlas.frames["a"]
    b = atlas.frames["b"]
    assert (a.x, a.y) == (b.x, b.y)
    assert b.alias_of == "a"


def test_dedupe_is_off_by_default():
    atlas = build_atlas({"a": solid(3, 3, RED), "b": solid(3, 3, RED)})
    assert atlas.unique_count == 2
    assert atlas.frames["b"].alias_of is None


def test_dedupe_keeps_different_sprites():
    atlas = build_atlas({"a": solid(3, 3, RED), "b": solid(3, 3, GREEN)}, dedupe=True)
    assert atlas.unique_count == 2


def test_extrude_repeats_edge_pixels():
    source = Image.from_rgba(2, 2, [[RED, GREEN], [BLUE, CLEAR]])
    atlas = build_atlas({"tile": source}, padding=1, extrude=1)
    frame = atlas.frames["tile"]
    x, y = frame.x, frame.y
    # left, right, top, bottom
    assert atlas.image.pixel(x - 1, y) == RED
    assert atlas.image.pixel(x + 2, y) == GREEN
    assert atlas.image.pixel(x, y - 1) == RED
    assert atlas.image.pixel(x, y + 2) == BLUE
    # corners
    assert atlas.image.pixel(x - 1, y - 1) == RED
    assert atlas.image.pixel(x + 2, y + 2) == CLEAR


def test_extrude_grows_atlas_to_make_room():
    atlas = build_atlas({"tile": solid(2, 2, RED)}, padding=0, extrude=2)
    frame = atlas.frames["tile"]
    assert frame.x >= 2 and frame.y >= 2
    assert atlas.image.pixel(frame.x - 2, frame.y) == RED


def test_extrude_edges_standalone():
    image = Image.blank(4, 4)
    image.set_pixel(1, 1, *RED)
    image.set_pixel(2, 1, *GREEN)
    image.set_pixel(1, 2, *BLUE)
    image.set_pixel(2, 2, *RED)
    extrude_edges(image, 1, 1, 2, 2, 1)
    assert image.pixel(0, 0) == RED
    assert image.pixel(3, 3) == RED
    assert image.pixel(0, 2) == BLUE
    assert image.pixel(3, 1) == GREEN


def test_pot_atlas_dimensions():
    atlas = build_atlas(
        {"a": solid(17, 9, RED), "b": solid(5, 23, GREEN)}, pot=True, padding=1
    )
    assert atlas.width & (atlas.width - 1) == 0
    assert atlas.height & (atlas.height - 1) == 0


def test_atlas_is_decodable_png():
    atlas = build_atlas({"a": solid(3, 4, RED)}, padding=1)
    decoded = decode_png(encode_png(atlas.image))
    assert decoded.data == atlas.image.data


def test_empty_input_raises():
    with pytest.raises(ValueError):
        build_atlas({})


def test_negative_padding_raises():
    with pytest.raises(ValueError):
        build_atlas({"a": solid(2, 2, RED)}, padding=-1)


def test_fill_ratio_is_sane():
    atlas = build_atlas({"a": solid(10, 10, RED), "b": solid(10, 10, GREEN)}, padding=1)
    assert 0 < atlas.fill_ratio <= 1


def test_frames_are_sorted_in_metadata_order():
    atlas = build_atlas({"z": solid(2, 2, RED), "a": solid(3, 3, GREEN)})
    assert list(atlas.frames) == ["a", "z"]


def test_padding_area_stays_transparent_without_extrude():
    atlas = build_atlas(
        {"a": solid(2, 2, RED), "b": solid(2, 2, GREEN)}, padding=3
    )
    inside = set()
    for frame in atlas.frames.values():
        for y in range(frame.y, frame.y + frame.height):
            for x in range(frame.x, frame.x + frame.width):
                inside.add((x, y))
    for y in range(atlas.height):
        for x in range(atlas.width):
            if (x, y) not in inside:
                assert atlas.image.pixel(x, y) == CLEAR


def test_trim_and_dedupe_together():
    source = Image.blank(5, 5)
    source.set_pixel(1, 2, *RED)
    source.set_pixel(2, 2, *GREEN)
    atlas = build_atlas({"a": source, "b": source}, trim=True, dedupe=True)
    assert atlas.unique_count == 1
    frame = atlas.frames["b"]
    assert (frame.width, frame.height) == (2, 1)
    assert (frame.offset_x, frame.offset_y) == (1, 2)
    assert atlas.frames["a"].rect == frame.rect

"""Rotation, mirrored dedupe and the metadata that describes them."""

import pytest

from sprite_sheet_pack.atlas import build_atlas, flipped, rotated_90_clockwise
from sprite_sheet_pack.image import Image
from sprite_sheet_pack.meta import build_json, build_unity, render_css, render_godot
from sprite_sheet_pack.packer import pack_boxes

RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)
BLUE = (0, 0, 255, 255)
CLEAR = (0, 0, 0, 0)


def pattern():
    """A 3x2 sprite that is not symmetric under any flip."""
    return Image.from_rgba(
        3,
        2,
        [
            [RED, GREEN, BLUE],
            [BLUE, RED, GREEN],
        ],
    )


def test_rotate_90_clockwise_maps_pixels():
    source = Image.from_rgba(2, 3, [[RED, GREEN], [BLUE, RED], [GREEN, BLUE]])
    turned = rotated_90_clockwise(source)
    assert (turned.width, turned.height) == (3, 2)
    assert turned.pixel(2, 0) == RED
    assert turned.pixel(2, 1) == GREEN
    assert turned.pixel(0, 0) == GREEN
    assert turned.pixel(1, 0) == BLUE


def test_rotate_four_times_is_identity():
    source = pattern()
    turned = source
    for _ in range(4):
        turned = rotated_90_clockwise(turned)
    assert turned.pixel_bytes() == source.pixel_bytes()


def test_flipped_axes():
    source = pattern()
    assert flipped(source, True, False).pixel(0, 0) == source.pixel(2, 0)
    assert flipped(source, False, True).pixel(0, 0) == source.pixel(0, 1)
    assert flipped(source, True, True).pixel(0, 0) == source.pixel(2, 1)


def test_dedupe_flips_merges_horizontal_mirror():
    source = pattern()
    atlas = build_atlas({"a": source, "b": flipped(source, True, False)}, dedupe_flips=True)
    assert atlas.unique_count == 1
    a = atlas.frames["a"]
    b = atlas.frames["b"]
    assert (a.x, a.y, a.width, a.height) == (b.x, b.y, b.width, b.height)
    assert b.alias_of == "a"
    assert b.flip_x is True
    assert b.flip_y is False


def test_dedupe_flips_merges_vertical_mirror():
    source = pattern()
    atlas = build_atlas({"a": source, "b": flipped(source, False, True)}, dedupe_flips=True)
    assert atlas.unique_count == 1
    assert atlas.frames["b"].flip_x is False
    assert atlas.frames["b"].flip_y is True


def test_dedupe_flips_merges_half_turn():
    source = pattern()
    atlas = build_atlas({"a": source, "b": flipped(source, True, True)}, dedupe_flips=True)
    assert atlas.unique_count == 1
    assert atlas.frames["b"].flip_x is True
    assert atlas.frames["b"].flip_y is True


def test_dedupe_flips_composes_through_an_alias():
    source = pattern()
    half_turn = flipped(source, True, True)
    atlas = build_atlas(
        {"a": source, "b": flipped(source, True, False), "c": half_turn},
        dedupe_flips=True,
    )
    assert atlas.unique_count == 1
    assert atlas.frames["c"].alias_of == "a"
    assert atlas.frames["c"].flip_x is True
    assert atlas.frames["c"].flip_y is True


def test_dedupe_flips_is_off_by_default():
    source = pattern()
    atlas = build_atlas({"a": source, "b": flipped(source, True, False)}, dedupe=True)
    assert atlas.unique_count == 2


def test_dedupe_flips_keeps_truly_different_sprites():
    atlas = build_atlas({"a": pattern(), "b": Image.blank(3, 2, GREEN)}, dedupe_flips=True)
    assert atlas.unique_count == 2


def test_pack_boxes_rotation_fits_a_tighter_bin():
    plain = pack_boxes({"a": (4, 2), "b": (2, 4)}, padding=0)
    turned = pack_boxes({"a": (4, 2), "b": (2, 4)}, padding=0, allow_rotate=True)
    assert plain.width * plain.height > turned.width * turned.height
    assert turned.rotations["b"] is True
    assert turned.placements["b"][2:] == (4, 2)


def test_pack_boxes_rotation_prefers_upright_on_ties():
    result = pack_boxes({"a": (4, 2)}, padding=0, allow_rotate=True)
    assert result.rotations["a"] is False
    assert result.placements["a"][2:] == (4, 2)


def test_pack_boxes_rotation_requires_maxrects():
    with pytest.raises(ValueError, match="maxrects"):
        pack_boxes({"a": (4, 2)}, algorithm="shelf", allow_rotate=True)


def test_atlas_stores_rotated_pixels_clockwise():
    tall = Image.from_rgba(2, 4, [[RED, GREEN], [GREEN, RED], [BLUE, BLUE], [RED, GREEN]])
    atlas = build_atlas({"a": Image.blank(4, 2, CLEAR), "b": tall}, allow_rotate=True)
    frame = atlas.frames["b"]
    assert frame.rotated is True
    assert (frame.width, frame.height) == (4, 2)
    assert (frame.sprite_width, frame.sprite_height) == (2, 4)
    expected = rotated_90_clockwise(tall)
    for y in range(2):
        for x in range(4):
            assert atlas.image.pixel(frame.x + x, frame.y + y) == expected.pixel(x, y)


def test_json_describes_rotated_frame():
    tall = Image.from_rgba(2, 4, [[RED, GREEN], [GREEN, RED], [BLUE, BLUE], [RED, GREEN]])
    sheet = build_atlas({"a": Image.blank(4, 2, CLEAR), "b": tall}, allow_rotate=True)
    frame = build_json(sheet, "atlas.png")["frames"]["b"]
    assert frame["rotated"] is True
    assert frame["frame"]["w"] == 4
    assert frame["frame"]["h"] == 2
    assert frame["spriteSourceSize"] == {"x": 0, "y": 0, "w": 2, "h": 4}
    assert frame["sourceSize"] == {"w": 2, "h": 4}


def test_json_records_flip_and_alias():
    source = pattern()
    sheet = build_atlas({"a": source, "b": flipped(source, True, False)}, dedupe_flips=True)
    frame = build_json(sheet, "atlas.png")["frames"]["b"]
    assert frame["flipX"] is True
    assert "flipY" not in frame
    assert frame["aliasOf"] == "a"


def test_unity_reports_rotation_and_flips():
    tall = Image.from_rgba(2, 4, [[RED, GREEN], [GREEN, RED], [BLUE, BLUE], [RED, GREEN]])
    sheet = build_atlas({"a": Image.blank(4, 2, CLEAR), "b": tall}, allow_rotate=True)
    document = build_unity(sheet, "atlas.png")
    sprite = next(item for item in document["sprites"] if item["name"] == "b")
    assert sprite["rotation"] == 90
    assert sprite["rect"]["width"] == 4
    assert sprite["rect"]["height"] == 2
    assert sprite["flipX"] is False


def test_css_and_godot_refuse_rotated_frames():
    tall = Image.from_rgba(2, 4, [[RED, GREEN], [GREEN, RED], [BLUE, BLUE], [RED, GREEN]])
    sheet = build_atlas({"a": Image.blank(4, 2, CLEAR), "b": tall}, allow_rotate=True)
    with pytest.raises(ValueError, match="cannot represent"):
        render_css(sheet, "atlas.png")
    with pytest.raises(ValueError, match="cannot represent"):
        render_godot(sheet, "atlas.png")


def test_css_and_godot_refuse_flipped_aliases():
    source = pattern()
    sheet = build_atlas({"a": source, "b": flipped(source, True, False)}, dedupe_flips=True)
    with pytest.raises(ValueError, match="cannot represent"):
        render_css(sheet, "atlas.png")
    with pytest.raises(ValueError, match="cannot represent"):
        render_godot(sheet, "atlas.png")


def test_css_exposes_trim_offsets_as_custom_properties():
    source = Image.blank(6, 6)
    source.set_pixel(2, 1, *RED)
    sheet = build_atlas({"dot": source}, trim=True)
    css = render_css(sheet, "atlas.png")
    assert "--sprite-offset-x: 2px;" in css
    assert "--sprite-offset-y: 1px;" in css
    assert "--sprite-source-width: 6px;" in css
    assert "--sprite-source-height: 6px;" in css

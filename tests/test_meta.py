import json

import pytest

from sprite_sheet_pack.atlas import build_atlas
from sprite_sheet_pack.image import Image
from sprite_sheet_pack.meta import (
    build_json,
    build_unity,
    css_class_name,
    render,
    render_css,
    render_godot,
    render_json,
    render_unity,
)

RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)


def atlas():
    return build_atlas(
        {"player idle": Image.blank(4, 6, RED), "enemy": Image.blank(3, 3, GREEN)},
        padding=1,
    )


def test_json_has_frames_and_meta():
    document = json.loads(render_json(atlas(), "atlas.png"))
    assert set(document["frames"]) == {"player idle", "enemy"}
    assert document["meta"]["app"] == "sprite-sheet-pack"
    assert document["meta"]["image"] == "atlas.png"
    assert document["meta"]["size"] == {"w": atlas().width, "h": atlas().height}


def test_json_frame_fields():
    sheet = atlas()
    document = build_json(sheet, "atlas.png")
    frame = document["frames"]["player idle"]
    assert frame["frame"]["w"] == 4
    assert frame["frame"]["h"] == 6
    assert frame["rotated"] is False
    assert frame["trimmed"] is False
    assert frame["sourceSize"] == {"w": 4, "h": 6}
    assert frame["spriteSourceSize"] == {"x": 0, "y": 0, "w": 4, "h": 6}
    assert frame["pivot"] == {"x": 0.5, "y": 0.5}


def test_json_records_trim_offsets():
    source = Image.blank(5, 5)
    source.set_pixel(2, 1, *RED)
    sheet = build_atlas({"dot": source}, trim=True)
    frame = build_json(sheet, "atlas.png")["frames"]["dot"]
    assert frame["trimmed"] is True
    assert frame["spriteSourceSize"] == {"x": 2, "y": 1, "w": 1, "h": 1}
    assert frame["sourceSize"] == {"w": 5, "h": 5}


def test_json_pivot_can_be_overridden():
    document = build_json(atlas(), "atlas.png", pivot=(0.5, 1.0))
    assert document["frames"]["enemy"]["pivot"] == {"x": 0.5, "y": 1.0}


def test_json_pivot_is_clamped():
    document = build_json(atlas(), "atlas.png", pivot=(1.5, -2))
    assert document["frames"]["enemy"]["pivot"] == {"x": 1.0, "y": 0.0}


def test_css_class_names_are_sanitised():
    assert css_class_name("player idle") == "sprite-player-idle"
    assert css_class_name("enemy/2") == "sprite-enemy-2"
    assert css_class_name("!!!") == "sprite"


def test_css_positions_and_size():
    sheet = atlas()
    css = render_css(sheet, "atlas.png")
    enemy = sheet.frames["enemy"]
    assert ".sprite-enemy {" in css
    assert f"background-position: -{enemy.x}px -{enemy.y}px;" in css
    assert f"width: {enemy.width}px;" in css
    assert 'background-image: url("atlas.png");' in css


def test_godot_resource_structure():
    sheet = atlas()
    text = render_godot(sheet, "atlas.png")
    assert text.startswith('[gd_resource type="SpriteFrames"')
    assert "[ext_resource" in text
    assert 'path="res://atlas.png"' in text
    assert text.count("[sub_resource type=\"AtlasTexture\"") == 2
    assert '&"player idle"' in text
    assert "animations = [{" in text


def test_godot_regions_match_frames():
    sheet = atlas()
    text = render_godot(sheet, "atlas.png")
    frame = sheet.frames["enemy"]
    assert f"region = Rect2({frame.x}, {frame.y}, {frame.width}, {frame.height})" in text


def test_unity_rect_uses_bottom_left_origin():
    sheet = atlas()
    document = build_unity(sheet, "atlas.png")
    frame = sheet.frames["enemy"]
    sprite = next(item for item in document["sprites"] if item["name"] == "enemy")
    assert sprite["rect"]["x"] == frame.x
    assert sprite["rect"]["y"] == sheet.height - frame.y - frame.height
    assert document["coordinateSystem"] == "bottom-left"
    assert document["pixelsPerUnit"] == 100


def test_unity_pivot():
    document = build_unity(atlas(), "atlas.png", pivot=(0.5, 0.0))
    assert document["sprites"][0]["pivot"] == {"x": 0.5, "y": 0.0}


def test_unity_pixels_per_unit_override():
    assert build_unity(atlas(), "atlas.png", pixels_per_unit=32)["pixelsPerUnit"] == 32


def test_render_dispatch():
    sheet = atlas()
    assert json.loads(render("json", sheet, "atlas.png"))["meta"]["image"] == "atlas.png"
    assert ".sprite-enemy" in render("css", sheet, "atlas.png")
    assert "[gd_resource" in render("godot", sheet, "atlas.png")
    assert json.loads(render("unity", sheet, "atlas.png"))["texture"] == "atlas.png"
    assert render("none", sheet, "atlas.png") == ""


def test_render_unknown_format_raises():
    with pytest.raises(ValueError):
        render("yaml", atlas(), "atlas.png")

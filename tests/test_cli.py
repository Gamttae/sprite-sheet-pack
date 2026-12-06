import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from sprite_sheet_pack.cli import main
from sprite_sheet_pack.png import read_png

from .png_helpers import rgba_pixels, rgba_png, write_png

REPO_ROOT = Path(__file__).resolve().parents[1]
RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)
BLUE = (0, 0, 255, 255)


def run_cli(args, cwd):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "sprite_sheet_pack", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def sprites(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    write_png(assets / "hero.png", rgba_png(4, 6, rgba_pixels(4, 6, RED)))
    write_png(assets / "enemy.png", rgba_png(3, 3, rgba_pixels(3, 3, GREEN)))
    return assets


def test_cli_end_to_end(sprites, tmp_path):
    result = run_cli([str(sprites), "-o", "atlas.png"], tmp_path)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "atlas.png").exists()
    document = json.loads(result.stdout)
    assert set(document["frames"]) == {"enemy", "hero"}
    assert document["meta"]["image"] == "atlas.png"


def test_cli_writes_meta_file(sprites, tmp_path):
    result = run_cli([str(sprites), "-o", "atlas.png", "--meta", "out/atlas.json"], tmp_path)
    assert result.returncode == 0, result.stderr
    document = json.loads((tmp_path / "out" / "atlas.json").read_text())
    assert "hero" in document["frames"]


def test_cli_css_output(sprites, tmp_path):
    result = run_cli([str(sprites), "-o", "atlas.png", "--format", "css"], tmp_path)
    assert result.returncode == 0
    assert ".sprite-hero" in result.stdout


def test_cli_godot_output(sprites, tmp_path):
    result = run_cli([str(sprites), "-o", "atlas.png", "--format", "godot"], tmp_path)
    assert result.returncode == 0
    assert '[gd_resource type="SpriteFrames"' in result.stdout


def test_cli_trim_flag(sprites, tmp_path):
    result = run_cli([str(sprites), "-o", "atlas.png", "--trim"], tmp_path)
    assert result.returncode == 0
    document = json.loads(result.stdout)
    assert document["frames"]["hero"]["trimmed"] is False  # fully opaque, nothing trimmed
    assert document["frames"]["hero"]["sourceSize"] == {"w": 4, "h": 6}


def test_cli_trim_reduces_padded_sprite(tmp_path):
    padded = rgba_pixels(6, 6, (0, 0, 0, 0))
    padded[2][2] = RED
    padded[2][3] = RED
    padded[3][2] = RED
    padded[3][3] = RED
    write_png(tmp_path / "dot.png", rgba_png(6, 6, padded))
    result = run_cli([str(tmp_path / "dot.png"), "-o", "atlas.png", "--trim"], tmp_path)
    assert result.returncode == 0
    frame = json.loads(result.stdout)["frames"]["dot"]
    assert frame["frame"]["w"] == 2
    assert frame["spriteSourceSize"]["x"] == 2
    assert frame["sourceSize"] == {"w": 6, "h": 6}


def test_cli_dedupe(sprites, tmp_path):
    write_png(tmp_path / "hero_copy.png", rgba_png(4, 6, rgba_pixels(4, 6, RED)))
    result = run_cli(
        [str(sprites), str(tmp_path / "hero_copy.png"), "-o", "atlas.png", "--dedupe"], tmp_path
    )
    assert result.returncode == 0, result.stderr
    assert "(2 unique)" in result.stderr
    document = json.loads(result.stdout)
    assert document["frames"]["hero"]["frame"] == document["frames"]["hero_copy"]["frame"]


def test_cli_pot_dimensions(sprites, tmp_path):
    result = run_cli([str(sprites), "-o", "atlas.png", "--pot"], tmp_path)
    assert result.returncode == 0
    image = read_png(str(tmp_path / "atlas.png"))
    assert image.width & (image.width - 1) == 0
    assert image.height & (image.height - 1) == 0


def test_cli_format_none_writes_no_metadata(sprites, tmp_path):
    result = run_cli([str(sprites), "-o", "atlas.png", "--format", "none"], tmp_path)
    assert result.returncode == 0
    assert result.stdout == ""


def test_cli_missing_input_returns_2(tmp_path, capsys):
    assert main([str(tmp_path / "nope.png")]) == 2
    assert "no such file" in capsys.readouterr().err


def test_cli_max_size_too_small_returns_2(sprites, tmp_path, capsys):
    assert main([str(sprites), "-o", str(tmp_path / "a.png"), "--max-size", "2"]) == 2
    assert "max-size" in capsys.readouterr().err


def test_cli_rejects_duplicate_names(tmp_path, capsys):
    for directory in ("one", "two"):
        path = tmp_path / directory
        path.mkdir()
        write_png(path / "hero.png", rgba_png(1, 1, rgba_pixels(1, 1, RED)))
    assert main([str(tmp_path / "one"), str(tmp_path / "two"), "-o", str(tmp_path / "a.png")]) == 2
    assert "duplicate sprite name" in capsys.readouterr().err


def test_cli_version_exits_zero():
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0


def test_cli_stats_on_stderr(sprites, tmp_path, capsys):
    assert main([str(sprites), "-o", str(tmp_path / "atlas.png")]) == 0
    captured = capsys.readouterr()
    assert "sprite(s)" in captured.err
    assert "fill" in captured.err
    assert "sprite-sheet-pack:" not in captured.out


def _mirrored_fixture(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    left = [[RED, GREEN], [BLUE, (0, 0, 0, 0)]]
    right = [[GREEN, RED], [(0, 0, 0, 0), BLUE]]
    write_png(assets / "left.png", rgba_png(2, 2, left))
    write_png(assets / "right.png", rgba_png(2, 2, right))
    return assets


def test_cli_dedupe_flips_reports_alias(tmp_path, capsys):
    assets = _mirrored_fixture(tmp_path)
    assert main([str(assets), "-o", str(tmp_path / "atlas.png"), "--dedupe-flips"]) == 0
    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert document["frames"]["right"]["flipX"] is True
    assert document["frames"]["right"]["aliasOf"] == "left"
    assert "1 unique" in captured.err


def test_cli_dedupe_flips_refuses_css(tmp_path, capsys):
    assets = _mirrored_fixture(tmp_path)
    assert main([str(assets), "-o", str(tmp_path / "atlas.png"), "--dedupe-flips", "--format", "css"]) == 2
    assert "cannot represent" in capsys.readouterr().err
    assert not (tmp_path / "atlas.png").exists()


def test_cli_allow_rotate_uses_json(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    write_png(assets / "wide.png", rgba_png(4, 2, rgba_pixels(4, 2, RED)))
    write_png(assets / "tall.png", rgba_png(2, 4, rgba_pixels(2, 4, GREEN)))
    result = run_cli([str(assets), "-o", "atlas.png", "--allow-rotate"], tmp_path)
    assert result.returncode == 0, result.stderr
    document = json.loads(result.stdout)
    rotated = [name for name, frame in document["frames"].items() if frame["rotated"]]
    assert rotated == ["tall"]
    assert document["frames"]["tall"]["frame"]["w"] == 4
    assert document["frames"]["tall"]["spriteSourceSize"]["w"] == 2


def test_cli_allow_rotate_refuses_godot(tmp_path, capsys):
    assets = tmp_path / "assets"
    assets.mkdir()
    write_png(assets / "wide.png", rgba_png(4, 2, rgba_pixels(4, 2, RED)))
    write_png(assets / "tall.png", rgba_png(2, 4, rgba_pixels(2, 4, GREEN)))
    assert main([str(assets), "-o", str(tmp_path / "atlas.png"), "--allow-rotate", "--format", "godot"]) == 2
    assert "cannot represent" in capsys.readouterr().err
    assert not (tmp_path / "atlas.png").exists()


def test_cli_allow_rotate_requires_maxrects(tmp_path, capsys):
    assets = tmp_path / "assets"
    assets.mkdir()
    write_png(assets / "wide.png", rgba_png(4, 2, rgba_pixels(4, 2, RED)))
    assert main([str(assets), "-o", str(tmp_path / "atlas.png"), "--allow-rotate", "--algo", "shelf"]) == 2
    assert "maxrects" in capsys.readouterr().err

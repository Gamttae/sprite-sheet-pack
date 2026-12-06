# sprite-sheet-pack

**Turn a folder of PNG sprites into one texture atlas plus engine metadata — in one command, with zero dependencies.**

![Example atlas generated from six sprites](https://raw.githubusercontent.com/Gamttae/sprite-sheet-pack/main/examples/atlas.png)

```bash
pip install git+https://github.com/Gamttae/sprite-sheet-pack.git
```

```bash
sprite-sheet-pack assets -o atlas.png --meta atlas.json --trim --dedupe --extrude 1 --pot
```

No Pillow. No numpy. No ImageMagick. PNG decoding and encoding are implemented in pure Python with `zlib` and `struct`, so the tool installs anywhere Python runs.

## Why

Every small game project hits the same wall: hundreds of PNG frames, a 2048px texture budget, and an engine that wants exact sprite rectangles. Texture packers are usually GUI tools that need a desktop session, or libraries that drag in Pillow and numpy just to concatenate images.

`sprite-sheet-pack` is a single CLI you can run in CI, on a headless server, or on a Raspberry Pi:

- reads and writes real PNGs itself (all five filters, indexed/gray/RGB/RGBA input)
- trims transparent borders and remembers the original offsets
- merges exact duplicate tiles into one region (`--dedupe`), and with `--dedupe-flips` also mirrored copies, recording `flipX`/`flipY` on the alias
- extrudes edge pixels so pixel-art filtering never samples the neighbour
- packs with MaxRects or Shelf into a Power-of-Two or minimal atlas, optionally turning sprites 90 degrees (`--allow-rotate`)
- emits JSON, CSS, Godot `SpriteFrames`, or Unity sprite JSON

## What you get

```console
$ sprite-sheet-pack examples/assets -o atlas.png --meta atlas.json \
    --trim --dedupe --padding 2 --extrude 1 --pot
sprite-sheet-pack: 6 sprite(s) (6 unique) -> atlas.png 64x64 (fill 30.1%), metadata: atlas.json
```

`atlas.json` (excerpt):

```json
{
  "frames": {
    "hero_idle": {
      "frame": { "x": 2, "y": 2, "w": 8, "h": 28 },
      "rotated": false,
      "trimmed": true,
      "spriteSourceSize": { "x": 8, "y": 2, "w": 8, "h": 28 },
      "sourceSize": { "w": 24, "h": 32 },
      "pivot": { "x": 0.5, "y": 0.5 }
    }
  },
  "meta": {
    "app": "sprite-sheet-pack",
    "version": "0.1.2",
    "image": "atlas.png",
    "format": "RGBA8888",
    "size": { "w": 64, "h": 64 },
    "scale": "1"
  }
}
```

`frame` is where the pixels live in the atlas. `spriteSourceSize` plus `sourceSize` let you restore the sprite at its original size and position: the hero was 24x32, its visible pixels start at (8, 2), and the trimmed region is 8x28.

The same atlas as CSS:

```css
.sprite-hero_idle {
  --sprite-offset-x: 8px;
  --sprite-offset-y: 2px;
  --sprite-source-width: 24px;
  --sprite-source-height: 32px;
  background-image: url("atlas.png");
  background-repeat: no-repeat;
  background-position: -2px -2px;
  width: 8px;
  height: 28px;
}
```

`background-position` points at the trimmed pixels, so on its own it loses where the sprite sat inside its original canvas. The custom properties keep that: `--sprite-offset-x`/`-y` is the trim offset and `--sprite-source-width`/`-height` the untrimmed size. To place the sprite at its original spot, offset the element by the negative of those values (for example `margin-left: calc(-1 * var(--sprite-offset-x))`), or skip `--trim` when you need plain background-position math and do not care about the transparent border.

As a Godot 4 `SpriteFrames` resource (`--format godot --meta atlas.tres`):

```ini
[gd_resource type="SpriteFrames" load_steps=8 format=3]

[ext_resource type="Texture2D" path="res://atlas.png" id="1_atlas"]

[sub_resource type="AtlasTexture" id="AtlasTexture_1"]
atlas = ExtResource("1_atlas")
region = Rect2(2, 2, 8, 28)
...
```

As Unity sprite JSON (`--format unity`) — rectangles are converted to Unity's **bottom-left** origin and tagged `"coordinateSystem": "bottom-left"` so the values can be fed straight into `SpriteMetaData`:

```json
{
  "texture": "atlas.png",
  "coordinateSystem": "bottom-left",
  "pixelsPerUnit": 100,
  "sprites": [
    { "name": "hero_idle", "rect": { "x": 2, "y": 34, "width": 8, "height": 28 }, "pivot": { "x": 0.5, "y": 0.5 } }
  ]
}
```

## Features

| Feature | Detail |
| --- | --- |
| **Pure-Python PNG** | Decodes colour types 0/2/3/4/6, bit depths 1/2/4/8/16, all filters 0-4; encodes 8-bit RGBA with adaptive or forced filters. |
| **Alpha trim** | `--trim` crops transparent borders; offsets and original size are kept in the metadata. |
| **Dedupe** | `--dedupe` hashes pixels and gives identical sprites one atlas region (duplicates keep their own frame entry). `--dedupe-flips` also matches horizontal, vertical and 180 degree mirrored copies and marks the alias with `flipX`/`flipY`. |
| **Rotation** | `--allow-rotate` lets MaxRects turn a sprite 90 degrees when that packs tighter. The atlas cell and JSON/CSS-style `frame` are swapped, `rotated` is true, and `spriteSourceSize` keeps the original orientation. |
| **Edge extrude** | `--extrude N` repeats the outermost pixels N times into the padding, the standard cure for texture bleeding with bilinear filtering. Padding is automatically raised to at least N. |
| **Packing** | `--algo maxrects` (short-side-fit MaxRects, default) or `shelf`; `--pot` forces power-of-two; `--max-size` guards the texture limit (default 4096). |
| **Padding** | `--padding N` pixels between sprites. |
| **Metadata** | `json` (TexturePacker-compatible field names), `css`, `godot` (`.tres` SpriteFrames), `unity` (bottom-left JSON), or `none`. |
| **Deterministic** | Same inputs and flags produce byte-identical atlases and metadata. |

## Install

```bash
pip install git+https://github.com/Gamttae/sprite-sheet-pack.git
# or from a checkout
pip install .
```

Python 3.9+. No runtime dependencies.

## CLI

```console
sprite-sheet-pack INPUT [INPUT ...] [-o atlas.png]
    [--meta PATH|-] [--format json|css|godot|unity|none]
    [--algo maxrects|shelf] [--padding N] [--extrude N]
    [--trim] [--trim-threshold N] [--dedupe] [--dedupe-flips]
    [--allow-rotate] [--pot] [--max-size N]
    [--pivot X,Y] [--pixels-per-unit N] [--version]
```

`INPUT` may be PNG files, directories (searched recursively for `*.png`), or a mix. Sprite names are file stems, so `assets/hero.png` becomes `hero`.

`--dedupe-flips` implies `--dedupe`. `--allow-rotate` only works with the default MaxRects packer.

Metadata goes to `--meta PATH`; without `--meta` it is printed to stdout, so `--format css > sprites.css` works. The atlas always goes to `-o`.

Exit codes: `0` success, `2` bad input, unreadable PNG, duplicate sprite names, or sprites that cannot fit `--max-size`.

## How trimming and extrusion interact

The example above starts with a 24x32 hero whose visible pixels are 8x28. After `--trim`, only those pixels are packed, and the metadata records `spriteSourceSize: {x: 8, y: 2, w: 8, h: 28}` plus `sourceSize: {w: 24, h: 32}`. A game engine (or your own code) can recreate the original canvas without keeping transparent borders in VRAM.

`--extrude 1` then copies the tile's edge row/column into the padding. With `--padding 2 --extrude 1`, there is still one fully transparent pixel between neighbours, but a sampling filter that reaches one pixel outside the frame gets the sprite's own colour instead of a neighbouring sprite's.

CSS output keeps both numbers (see above): `background-position` for the trimmed pixels and `--sprite-offset-*` / `--sprite-source-*` to reconstruct the original placement.

## PNG support

Decoded to 8-bit RGBA:

- grayscale (1/2/4/8/16-bit)
- RGB (8/16-bit), with `tRNS` transparency key
- indexed (1/2/4/8-bit) with `PLTE` and `tRNS` palette alpha
- grayscale+alpha (8/16-bit)
- RGBA (8/16-bit; 16-bit samples keep the high byte)

Encoded: non-interlaced, 8-bit RGBA, per-row adaptive filtering.

## Tests

```bash
pip install pytest
pytest -q
# 126 passed
```

Coverage includes: decode/encode round-trips for every filter, indexed/gray/RGB/16-bit inputs, CRC and truncation errors, interlaced rejection, trim offsets, extrude pixel accuracy, exact and mirrored dedupe aliases, rotation pixel accuracy and cell swapping, overlap-free packing and padding gaps, POT sizing, max-size errors, all four metadata formats, and subprocess CLI end-to-end runs.

As a development cross-check, atlases produced by the encoder were decoded by `ffmpeg` byte-for-byte identically, and the decoder was verified against a real 1920x945 Chromium screenshot.

## Caveats

- **Rotation and flips are JSON/Unity only, and CSS/Godot exit with 2.** With `--allow-rotate` or `--dedupe-flips`, `--format css` and `--format godot` refuse to write rather than emit metadata that draws the sprite wrong: Godot's `AtlasTexture` stores only a source rectangle, with no orientation field, so a rotated region samples the wrong pixels (mirroring would have to live as `flip_h`/`flip_v` on every sprite node that uses the resource), and the CSS output is one class per frame with `background-position`/`width`/`height`, where `background-position` cannot turn a frame 90° or mirror it, and a per-class `transform` would need offsets re-computed for every element using it.
- **What to use instead.** `--format json` or `--format unity` carry the orientation: JSON says `"rotated": true` with the atlas cell in `frame` and the unrotated size in `spriteSourceSize`; Unity adds `"rotation": 90` and `flipX`/`flipY` for your importer to apply. Otherwise drop the flag and get unrotated, unmirrored frames. Rotation also needs `--algo maxrects`.
- **Dedupe compares whole decoded images.** With `--trim`, two sprites that differ only in their transparent margins are still packed separately, because the digest runs before trimming. Mirrored dedupe follows the same rule: the mirror must match pixel for pixel, including the margins.
- **Interlaced PNGs are rejected** with a clear error. Re-save them non-interlaced.
- **16-bit PNGs are narrowed to 8-bit**, which is what game atlases use anyway.
- **Pure Python is not fast.** Expect roughly 1 s per megapixel to decode and several seconds to encode a 2-megapixel image with adaptive filtering. Sprite sheets are normally far smaller; a 64x64 atlas is instant.
- **One frame per sprite.** There is no animation timeline merging: every input file becomes its own frame, and the Godot output creates one single-frame animation per sprite (adjust `speed`/`loop` afterwards).
- **Global pivot only.** `--pivot` applies to every frame; per-sprite pivots are not parsed from filenames.
- **Unity output is JSON, not a `.meta` importer.** Use it in your own slicing script; `rect` values are already bottom-left.
- **Duplicate names are an error.** Two `hero.png` files in different directories need renaming or separate runs.
- **MaxRects is heuristic.** It is fast and deterministic but not guaranteed optimal; `--algo shelf` is sometimes tighter for uniform tile sets.

## License

MIT © 2026 Gamttae

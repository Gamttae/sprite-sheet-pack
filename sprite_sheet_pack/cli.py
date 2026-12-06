"""Command line interface for sprite-sheet-pack."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .atlas import build_atlas
from .meta import FORMATS, render
from .packer import PackError
from .png import PngError, read_png, write_png


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sprite-sheet-pack",
        description=(
            "Pack PNG sprites into a texture atlas with zero dependencies. "
            "Pure Python PNG decoding/encoding, trimming, dedupe, edge extrusion, "
            "MaxRects/Shelf packing and JSON/CSS/Godot/Unity metadata."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""examples:
  sprite-sheet-pack assets/*.png -o atlas.png --meta atlas.json
  sprite-sheet-pack assets -o atlas.png --trim --dedupe --padding 2 --extrude 1
  sprite-sheet-pack assets -o atlas.png --trim --dedupe --dedupe-flips --meta atlas.json
  sprite-sheet-pack assets -o atlas.png --allow-rotate --pot --meta atlas.json
  sprite-sheet-pack assets -o atlas.png --pot --max-size 1024 --format godot --meta atlas.tres
  sprite-sheet-pack assets -o atlas.png --format css > sprites.css
""",
    )
    parser.add_argument("inputs", nargs="+", help="PNG files and/or directories")
    parser.add_argument("-o", "--output", default="atlas.png", help="atlas PNG path (default: atlas.png)")
    parser.add_argument("--meta", default=None, help="metadata output path, - for stdout (default: stdout)")
    parser.add_argument(
        "--format",
        choices=FORMATS + ("none",),
        default="json",
        help="metadata format (default: json)",
    )
    parser.add_argument("--algo", choices=("maxrects", "shelf"), default="maxrects", help="packing algorithm (default: maxrects)")
    parser.add_argument("--padding", type=int, default=1, help="pixels between sprites (default: 1)")
    parser.add_argument("--extrude", type=int, default=0, help="repeat edge pixels outward by N px (default: 0)")
    parser.add_argument("--trim", action="store_true", help="remove transparent borders")
    parser.add_argument("--trim-threshold", type=int, default=0, help="alpha value treated as transparent (default: 0)")
    parser.add_argument("--dedupe", action="store_true", help="merge identical sprites into one atlas region")
    parser.add_argument(
        "--dedupe-flips",
        action="store_true",
        help="also merge mirrored copies (implies --dedupe; json/unity metadata only)",
    )
    parser.add_argument(
        "--allow-rotate",
        action="store_true",
        help="let MaxRects turn sprites 90 degrees to pack tighter (json/unity metadata only)",
    )
    parser.add_argument("--pot", action="store_true", help="force power-of-two atlas dimensions")
    parser.add_argument("--max-size", type=int, default=4096, help="maximum atlas width/height (default: 4096)")
    parser.add_argument("--pivot", default="0.5,0.5", help="default pivot as x,y (default: 0.5,0.5)")
    parser.add_argument("--pixels-per-unit", type=int, default=100, help="Unity pixels per unit (default: 100)")
    parser.add_argument("--version", action="version", version=f"sprite-sheet-pack {__version__}")
    return parser


def _collect_inputs(inputs: list[str]) -> list[str]:
    paths: list[str] = []
    for item in inputs:
        if os.path.isdir(item):
            found = []
            for current, dirnames, filenames in os.walk(item):
                dirnames.sort()
                for filename in sorted(filenames):
                    if filename.lower().endswith(".png"):
                        found.append(os.path.join(current, filename))
            paths.extend(found)
        elif os.path.isfile(item):
            paths.append(item)
        else:
            raise FileNotFoundError(item)
    return paths


def _parse_pivot(text: str) -> tuple[float, float]:
    parts = text.split(",")
    if len(parts) != 2:
        raise ValueError("pivot must look like 0.5,0.5")
    return float(parts[0]), float(parts[1])


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    def fail(message: str) -> int:
        print(f"sprite-sheet-pack: error: {message}", file=sys.stderr)
        return 2

    if args.padding < 0 or args.extrude < 0:
        return fail("--padding and --extrude must be >= 0")
    if args.max_size < 1:
        return fail("--max-size must be >= 1")
    if args.allow_rotate and args.algo != "maxrects":
        return fail("--allow-rotate requires --algo maxrects")

    try:
        pivot = _parse_pivot(args.pivot)
    except ValueError as exc:
        return fail(str(exc))

    try:
        paths = _collect_inputs(args.inputs)
    except FileNotFoundError as exc:
        return fail(f"no such file or directory: {exc}")
    if not paths:
        return fail("no PNG files found in the given inputs")

    images = {}
    for path in paths:
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            image = read_png(path)
        except (OSError, PngError) as exc:
            return fail(f"{path}: {exc}")
        if name in images:
            return fail(
                f"duplicate sprite name {name!r} ({path}); rename one of the files "
                "or pack the directories separately"
            )
        images[name] = image

    try:
        atlas = build_atlas(
            images,
            padding=args.padding,
            extrude=args.extrude,
            pot=args.pot,
            algorithm=args.algo,
            trim=args.trim,
            dedupe=args.dedupe or args.dedupe_flips,
            trim_threshold=args.trim_threshold,
            max_size=args.max_size,
            dedupe_flips=args.dedupe_flips,
            allow_rotate=args.allow_rotate,
        )
    except (ValueError, PackError) as exc:
        return fail(str(exc))

    image_name = os.path.basename(os.path.abspath(args.output))
    try:
        document = render(
            args.format,
            atlas,
            image_name,
            version=__version__,
            pivot=pivot,
            pixels_per_unit=args.pixels_per_unit,
        )
    except ValueError as exc:
        return fail(str(exc))

    output_path = os.path.abspath(args.output)
    parent = os.path.dirname(output_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    write_png(output_path, atlas.image)
    if args.format != "none" and document:
        if args.meta and args.meta != "-":
            meta_path = os.path.abspath(args.meta)
            meta_parent = os.path.dirname(meta_path)
            if meta_parent:
                os.makedirs(meta_parent, exist_ok=True)
            with open(meta_path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(document)
            destination = args.meta
        else:
            sys.stdout.write(document)
            destination = "stdout"
    else:
        destination = "none"

    print(
        f"sprite-sheet-pack: {len(atlas.frames)} sprite(s) ({atlas.unique_count} unique) -> {args.output} {atlas.width}x{atlas.height} (fill {atlas.fill_ratio * 100:.1f}%), metadata: {destination}",
        file=sys.stderr,
    )
    return 0

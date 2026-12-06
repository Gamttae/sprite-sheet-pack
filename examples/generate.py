"""Regenerate the example sprites in examples/assets.

Run from the repository root:

    python examples/generate.py
    sprite-sheet-pack examples/assets -o examples/atlas.png --meta examples/atlas.json \
        --trim --dedupe --padding 2 --extrude 1 --pot
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sprite_sheet_pack.image import Image  # noqa: E402
from sprite_sheet_pack.png import write_png  # noqa: E402

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def save(name: str, image: Image) -> None:
    write_png(os.path.join(HERE, name + ".png"), image)


def hero() -> Image:
    image = Image.blank(24, 32)
    for y in range(6, 30):
        for x in range(8, 16):
            image.set_pixel(x, y, 60, 120, 220)
    for y in range(2, 6):
        for x in range(10, 14):
            image.set_pixel(x, y, 240, 200, 60)
    return image


def slime() -> Image:
    image = Image.blank(32, 32)
    for y in range(6, 30):
        for x in range(4, 28):
            dx, dy = x - 16, y - 20
            if dx * dx / 144 + dy * dy / 100 <= 1:
                image.set_pixel(x, y, 90, 200, 110)
    image.set_pixel(12, 18, 20, 20, 20)
    image.set_pixel(20, 18, 20, 20, 20)
    return image


def coin() -> Image:
    image = Image.blank(16, 16)
    for y in range(2, 14):
        for x in range(2, 14):
            dx, dy = x - 8, y - 8
            if dx * dx + dy * dy <= 36:
                image.set_pixel(x, y, 245, 200, 40)
    for y in range(6, 10):
        for x in range(6, 10):
            image.set_pixel(x, y, 255, 240, 150)
    return image


def gem() -> Image:
    image = Image.blank(12, 12)
    for y in range(12):
        for x in range(12):
            if abs(x - 6) + abs(y - 6) <= 6:
                image.set_pixel(x, y, 190, 80, 220)
    return image


def sword() -> Image:
    image = Image.blank(14, 22)
    for y in range(20):
        image.set_pixel(6, y, 180, 190, 200)
        image.set_pixel(7, y, 220, 230, 240)
    for x in range(3, 11):
        image.set_pixel(x, 15, 120, 80, 40)
    return image


def heart() -> Image:
    image = Image.blank(10, 10)
    for y in range(10):
        for x in range(10):
            if (x - 3) ** 2 + (y - 4) ** 2 <= 6 or (x - 7) ** 2 + (y - 4) ** 2 <= 6:
                image.set_pixel(x, y, 230, 60, 80)
    for y in range(4, 10):
        for x in range(-y + 4, y + 6):
            if 0 <= x < 10:
                image.set_pixel(x, y, 230, 60, 80)
    return image


def main() -> None:
    os.makedirs(HERE, exist_ok=True)
    save("hero_idle", hero())
    save("slime", slime())
    save("coin", coin())
    save("gem", gem())
    save("sword", sword())
    save("heart", heart())
    print(f"wrote 6 sprites to {HERE}")


if __name__ == "__main__":
    main()

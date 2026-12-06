"""sprite-sheet-pack: dependency-free PNG sprite sheet (texture atlas) packer."""

__version__ = "0.1.1"

from .atlas import Atlas, Frame, build_atlas
from .image import Image
from .packer import PackError, pack_boxes
from .png import PngError, decode_png, encode_png, read_png, write_png

__all__ = [
    "Atlas",
    "Frame",
    "Image",
    "PackError",
    "PngError",
    "__version__",
    "build_atlas",
    "decode_png",
    "encode_png",
    "pack_boxes",
    "read_png",
    "write_png",
]

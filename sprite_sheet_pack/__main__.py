"""Allow ``python -m sprite_sheet_pack``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())

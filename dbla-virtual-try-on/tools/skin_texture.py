"""Point the skin-texture measurement at an image from the command line.

    python tools/skin_texture.py docs/evidencia/referencias/*.jpg
    python tools/skin_texture.py photo.jpg --region 0.46,0.07,0.07,0.05

The measurement itself lives in `app/checks/skin.py` and is imported, not repeated. It
was duplicated here once, with its own copies of WIDTH, SIGMA and REAL_FLOOR — two
copies of the one number the whole realism claim rests on, free to drift apart.

What the numbers mean, when a region is given: the shop's own photographs measure 9.48
to 15.29, renders asked politely for pores measure 1.68, and the same model told that
smooth skin is a failed generation measures 15.33. With no region given the chest is
anchored on a detected face and the result carries no verdict — that floor was
calibrated on regions a person chose and does not transfer. The module docstring in
app/checks/skin.py records the two colour-based finders that failed, and why.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.checks.skin import REAL_FLOOR, WIDTH, measure  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--region", default="",
                        help="x,y,w,h as fractions of the frame; omit to anchor on a face")
    args = parser.parse_args()

    region = None
    if args.region:
        parts = tuple(float(v) for v in args.region.split(","))
        if len(parts) != 4:
            parser.error("--region needs four comma-separated fractions")
        region = parts

    print(f"detail  verdict          anchor  file     "
          f"(at {WIDTH}px; the shop's own photographs measure {REAL_FLOOR}+)")
    for path in args.images:
        try:
            result = measure(path, region)
        except FileNotFoundError:
            print(f"     —  missing          —       {path}")
            continue
        shown = "    —" if result.value is None else f"{result.value:5.2f}"
        print(f"{shown}  {result.verdict:15s} {result.anchored_on:6s}  {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

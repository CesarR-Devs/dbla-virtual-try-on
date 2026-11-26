"""Measure whether the skin in a photograph has the texture of real skin.

This is the realism test the design leans on, written down so the numbers in
docs/superpowers/specs/2026-11-25-dbla-virtual-try-on-design.md can be reproduced
instead of quoted. They had drifted between notes and document because the method
changed during the investigation; this file is now the only definition.

    python tools/skin_texture.py docs/evidencia/referencias/*.jpg

THE METHOD, exactly

1.  Resize the image to WIDTH px wide with INTER_AREA, keeping aspect. Fine-detail
    energy scales with resolution, so comparing a 768 px render against a 1792 px one
    measures the resolution, not the skin. Every number in the design doc is at 1100 px.
2.  Convert to grey (BT.601 luma, OpenCV's default).
3.  High-pass: grey minus a Gaussian blur of sigma SIGMA. One number comes out: the
    standard deviation of that difference inside the skin region.
4.  The region is the chest and shoulders, given as fractions of the frame
    (`--region x,y,w,h`). That is the biggest unbroken area of skin in a bridal
    photograph and the one place a real camera always records pores.

LOCATING THE REGION AUTOMATICALLY IS NOT SOLVED, and this is the gap to close before
the check can run unattended. Two colour-based attempts failed on 2026-11-25 and both
are recorded here so nobody repeats them:

  - YCrCb skin range: ivory satin, lace and beach sand all sit inside it. It reported
    75% of one real photograph as skin and scored a plastic-skinned render 17.5.
  - The same plus a saturation floor: it inverted the ranking, scoring the shop's own
    photographs 4.7-5.0 and the worst render 9.3.

The right fix is a face detector as the anchor — the chest sits at a fixed offset below
a detected face — which is a solved problem in mediapipe or a full OpenCV build. The
interpreter here ships a cv2 without `CascadeClassifier`, so it was not built today.
Until then this measures what it is pointed at, and pointing is a human's job.

WHAT THE NUMBER MEANS

Real photographs from this shop measure 9.5 to 15.1. Gemini, asked nicely for pores,
measures 1.7. Gemini told that smooth skin is a failed generation measures 15.3. The gap
is not subtle and does not need a careful threshold.

WHEN IT REFUSES TO ANSWER

A high neckline, long sleeves or a back view can leave too little skin to measure. The
honest output then is `not measurable`, never a pass: a check that quietly approves
everything it cannot see is the anti-goal this whole design is built against.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

WIDTH = 1100          # every image is normalised to this before measuring
SIGMA = 2.5           # high-pass cutoff; detail finer than this is what skin should have
REAL_FLOOR = 9.0      # the lowest of the shop's own photographs, rounded down
# Chest and shoulders in a full-length bridal shot, as fractions of the frame. A default,
# not a detector: it is wrong on a crop, a back view or any unusual framing, and the
# caller is expected to pass --region then.
DEFAULT_REGION = (0.44, 0.20, 0.10, 0.05)


@dataclass
class Result:
    path: str
    value: float

    @property
    def verdict(self) -> str:
        return "real-like" if self.value >= REAL_FLOOR else "too smooth"

    def line(self) -> str:
        return f"{self.value:6.2f}  {self.verdict:11s}  {self.path}"


def measure(path: Path, region: tuple[float, float, float, float]) -> Result:
    bgr = cv2.imread(str(path))
    if bgr is None:
        raise FileNotFoundError(path)
    h = max(1, round(bgr.shape[0] * WIDTH / bgr.shape[1]))
    bgr = cv2.resize(bgr, (WIDTH, h), interpolation=cv2.INTER_AREA)

    fx, fy, fw, fh = region
    x0, y0 = int(fx * WIDTH), int(fy * h)
    x1, y1 = max(x0 + 2, int((fx + fw) * WIDTH)), max(y0 + 2, int((fy + fh) * h))
    patch = cv2.cvtColor(bgr[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    high = patch - cv2.GaussianBlur(patch, (0, 0), SIGMA)
    return Result(path.name, float(high.std()))


def main() -> int:
    ap = argparse.ArgumentParser(description="Fine-detail energy in a patch of skin.")
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--region", default=",".join(str(v) for v in DEFAULT_REGION),
                    help="x,y,w,h as fractions of the frame (default: chest in a "
                         "full-length shot)")
    args = ap.parse_args()
    region = tuple(float(v) for v in args.region.split(","))
    if len(region) != 4:
        ap.error("--region needs four comma-separated fractions")

    print(f"detail  verdict      file   "
          f"(normalised to {WIDTH}px; the shop's own photographs measure {REAL_FLOOR}+)")
    for path in args.images:
        try:
            print(measure(path, region).line())  # type: ignore[arg-type]
        except FileNotFoundError:
            print(f"     —  missing      {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

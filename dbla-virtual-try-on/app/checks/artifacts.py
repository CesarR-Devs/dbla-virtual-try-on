"""Two defects a person misses in a thumbnail and sees the moment they zoom in.

**A half-erased watermark.** The generator understands it should remove the supplier's
mark, blurs it away, and leaves the outline. That is worse than leaving it whole,
because it survives review and appears when a customer enlarges the photograph.
Measured on the shop's own images: 8.81 in a sky with a ghosted ring, 1.01 in a clean
one. Local contrast makes it obvious; a ring is a large smooth structure, and real sky
has none.

**A gown completed past its frame.** The workshop photograph's train runs off both
edges — nobody knows where it ends. Asked to isolate the gown on grey, Gemini closed
it, with a full scalloped hem. It looks right, which is exactly the danger: an invented
hem that becomes the reference for everything after it.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from app.vision import foreground_of, load

SKY_CLEAN = 2.0
FLAT_SIGMA = 18        # a watermark ring is a structure this broad; grain and leaves are not
FLAT_TILE = 0.12       # of the long side: the window searched for a flat region
EDGE_BAND = 2          # px of the frame border examined for subject contact
EDGE_TOUCH_FRAC = 0.02  # of that border's length before the subject counts as cut


def watermark_ghost(path: Path | str) -> float:
    """Structural energy in the flattest large region — a ring survives, grain does not.

    The flattest region is where a ghost shows: sky, a wall, a plain backdrop. Looking
    at the whole frame would drown the ring in foliage and lace.
    """
    grey = cv2.cvtColor(load(path), cv2.COLOR_BGR2GRAY).astype(np.float32)
    height, width = grey.shape
    tile = max(32, int(min(height, width) * FLAT_TILE))
    step = max(16, tile // 2)

    flattest, best = None, float("inf")
    for y in range(0, height - tile + 1, step):
        for x in range(0, width - tile + 1, step):
            patch = grey[y:y + tile, x:x + tile]
            spread = float(patch.std())
            if spread < best:
                best, flattest = spread, patch
    if flattest is None:
        return 0.0
    high = flattest - cv2.GaussianBlur(flattest, (0, 0), FLAT_SIGMA)
    return float(high.std())


# WHAT IS NOT HERE, AND WHY
#
# "Does the frame cut the gown?" was specified as a layer-1 check and is not
# implemented, because four attempts on 2026-11-25 all failed on the shop's own images:
#
#   - foreground by distance from the border colour: a percentile threshold marks a
#     fixed share of any image as subject, so a cluttered workshop photograph and a
#     gown isolated on grey both measured 45% subject with every edge touched;
#   - grabCut seeded by rect: its inset is forced to background, so the mask can never
#     reach the border and the answer is always no, whatever the photograph shows;
#   - grabCut seeded by mask: almost the whole frame starts as probable foreground and
#     the answer became always yes;
#   - bright low-saturation pixels at the border: a clean beach sky scores 100%.
#
# The spec already puts the decision with the operator (section 6.4). What it assumed
# was that the tool detects the cut first. It does not, and a wrong automatic answer
# here is expensive in both directions: a false yes stalls the queue on reshoots a
# false no delivers an invented hem. A person sees it in one glance, so the window asks
# instead of guessing, and the prompt builder takes the answer as input.

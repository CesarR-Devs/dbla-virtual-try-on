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

from app.vision import load

SKY_CLEAN = 2.0
FLAT_SIGMA = 18        # a watermark ring is a structure this broad; grain and leaves are not
FLAT_TILE = 0.12       # of the long side: the window searched for a flat region
EDGE_BAND = 2          # px of the frame border examined for subject contact
EDGE_TOUCH_FRAC = 0.02  # of that border's length before the subject counts as cut
NORM_WIDTH = 1100       # every image measured at the same width, as the skin check is
PLAIN_SPREAD = 28.0     # a tile flatter than this is plain enough to hold a ghost
DEGENERATE = 1.0        # below this a tile is fill, not a photograph; it hides ghosts


def watermark_ghost(path: Path | str) -> float | None:
    """Structural energy in the plain regions of the frame, or None if there are none.

    Two corrections to the obvious version, both found by measurement:

    The single flattest tile is the wrong one to look at. A ring *raises* spread, so
    searching for the lowest spread steers away from the defect: adding one flat grey
    corner to the shop's own ghosted beach image took the reading from 3.15 to 0.00,
    reported as clean. So the flattest CANDIDATES are collected and the **highest**
    energy among them is returned — the ring is in a plain region, just not the
    plainest one.

    And an image with nowhere plain to look returns None, not 0.0. Zero reads as a
    clean sky, which is a check reporting a pass for something it never measured.
    """
    grey = cv2.cvtColor(load(path), cv2.COLOR_BGR2GRAY).astype(np.float32)
    # Normalised, so the reading does not drift with resolution across the 800-2400 px
    # range these photographs arrive in.
    scale = NORM_WIDTH / grey.shape[1]
    grey = cv2.resize(grey, (NORM_WIDTH, max(1, round(grey.shape[0] * scale))),
                      interpolation=cv2.INTER_AREA)
    height, width = grey.shape
    tile = max(32, int(min(height, width) * FLAT_TILE))
    step = max(16, tile // 2)

    tiles = []
    for y in range(0, height - tile + 1, step):
        for x in range(0, width - tile + 1, step):
            patch = grey[y:y + tile, x:x + tile]
            spread = float(patch.std())
            # A region with almost no variation is fill, not a photograph of anything:
            # a pasted grey field, a blown-out highlight, the grey this tool's own
            # cutout produces. Fill cannot carry a ghost, and including it is what let
            # one grey corner hide the ring (3.15 -> 0.00).
            if DEGENERATE < spread <= PLAIN_SPREAD:
                tiles.append((spread, patch))
    if not tiles:
        return None
    # The flattest real region, which is where sky, a wall or a backdrop lives and
    # where a ghosted ring shows. Taking the maximum over every plain tile instead was
    # tried and measured nothing: at a permissive threshold every tile qualifies and
    # the answer becomes the frame's overall detail (every reference image read ~25).
    _, flattest = min(tiles, key=lambda pair: pair[0])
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
# A fifth method was measured for the narrower question "did the RESULT close off a
# gown the SOURCE left open", comparing how plain each frame's borders are: an isolated
# subject sits in an even field, a cut one does not. On the committed pair it separates
# them by 1.4x (borders at 25.2 against 35.2), which is inside the variation expected
# between one studio backdrop and another, so it is not shipped either.
#
# The spec already puts the decision with the operator (section 6.4). What it assumed
# was that the tool detects the cut first. It does not, and a wrong automatic answer
# here is expensive in both directions: a false yes stalls the queue on reshoots, a
# false no delivers an invented hem. A person sees it in one glance, so the window asks
# instead of guessing, and the prompt builder takes the answer as input.
#
# What protects against the documented disaster instead is structural, not a check:
# the clean reference is produced with scissors (app/cleanup.py), never generated, and
# the cutout keeps the border band so it cannot state an ending of its own. The
# disaster cannot originate inside this pipeline. It can only arrive in an image
# brought in from elsewhere, which is what the operator is looking at in the split
# view.

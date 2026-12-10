"""The one foreground cutout every check and the cleanup share.

Written once because the first attempt did not: the artifact checks grew their own
subject mask from a percentile threshold, which marks a fixed share of any image as
subject by construction and reported both a cluttered workshop photograph and a gown
isolated on grey as 45% subject with every frame edge touched. A percentile cannot
answer "how much of this frame is the gown" — that is the question.

grabCut answers it on both kinds of input: a cluttered workshop with six other gowns
behind, and a single gown on a plain grey field. It is iterative and slow at full
resolution, so the mask is computed small and scaled back up; the checks that use it
ask about areas and edges, never about single pixels.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

MASK_WIDTH = 600       # grabCut runs here, then the mask is scaled back
BORDER_INSET = 0.04    # of each side: the rect grabCut starts from
ITERATIONS = 3
RNG_SEED = 20261125    # any fixed value; the point is that it does not change


def load(path: Path | str) -> np.ndarray:
    image = cv2.imread(str(path))
    if image is None:
        raise FileNotFoundError(path)
    return image


def upright_reference(source: Path, directory: Path) -> Path:
    """Bake the camera orientation into pixels when a reference relies on EXIF."""
    with Image.open(source) as image:
        if image.getexif().get(274, 1) not in range(2, 9):
            return source
        corrected = directory / source.name
        options = {"quality": 96, "subsampling": 0} if image.format == "JPEG" else {}
        ImageOps.exif_transpose(image).save(corrected, format=image.format, **options)
        return corrected


def foreground_mask(image: np.ndarray) -> np.ndarray:
    """Boolean mask of the photographed subject, at the image's own size.

    Rect-initialised, so the outer inset is background by construction. That makes it
    unusable for asking whether the gown reaches the frame edge — see the note in
    app/checks/artifacts.py — and right for everything else, which is cutting the gown
    out of its background.
    """
    height, width = image.shape[:2]
    scale = MASK_WIDTH / width
    small = cv2.resize(image, (MASK_WIDTH, max(1, round(height * scale))),
                       interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]

    inset_x, inset_y = int(sw * BORDER_INSET), int(sh * BORDER_INSET)
    # grabCut seeds its colour models with k-means, which draws from OpenCV's RNG, so
    # two calls on the same photograph return slightly different masks. A cutout that
    # changes between runs cannot be reproduced, compared or argued about; seed it.
    cv2.setRNGSeed(RNG_SEED)
    bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    mask = np.zeros((sh, sw), np.uint8)
    rect = (inset_x, inset_y, sw - 2 * inset_x, sh - 2 * inset_y)
    try:
        cv2.grabCut(small, mask, rect, bg, fg, ITERATIONS, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        return np.zeros((height, width), bool)
    binary = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    return cv2.resize(binary, (width, height), interpolation=cv2.INTER_NEAREST).astype(bool)


def foreground_of(path: Path | str) -> np.ndarray:
    return foreground_mask(load(path))

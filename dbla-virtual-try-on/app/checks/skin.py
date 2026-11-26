"""Does the skin in this photograph have the texture of real skin?

A camera cannot give texture to sand and take it away from skin, so a photograph
accuses itself and no reference image is needed. Measured on the shop's own
photographs: 9.48 to 15.29. Gemini asked politely for pores: 1.68. Gemini told that
smooth skin is a failed generation: 15.33. The gap needs no careful threshold.

THE METHOD

1.  Resize to WIDTH with INTER_AREA. Fine-detail energy scales with resolution, so
    comparing a 768 px render with a 1792 px one measures the resolution.
2.  Grey, then high-pass: grey minus a Gaussian of SIGMA.
3.  The standard deviation of that difference, inside the region.

FINDING THE REGION

Anchored on a detected face: the chest sits at a predictable offset below one, and it
is the largest unbroken area of skin in a bridal photograph.

Not by colour. That was tried twice on 2026-11-25 and failed both times, because ivory
satin, lace and beach sand all sit inside every skin colour range. The first attempt
reported 75% of a real photograph as skin and scored a plastic render 17.5; adding a
saturation floor inverted the ranking entirely. Do not try it a third time.

NO FACE, NO ANSWER

A dress form, a back view or a tight fabric crop has no face to anchor on. The result
is then `not measurable`, which is not a pass. A check that quietly approves what it
could not see is the failure this whole design is built to avoid.

WHAT THIS CHECK WILL AND WILL NOT CLAIM, MEASURED 2026-11-25

Pointed at a region a person chose, it reproduces the documented numbers exactly and
REAL_FLOOR separates real photographs from renders cleanly. Anchored on a face it does
not: the same real photograph that measures 15.29 by hand measures 6.19 anchored, and
the floor calibrated on hand-chosen regions does not transfer to automatically chosen
ones. Haar also found a "face" on a dress form and scored its lace 11.86, which is the
silent pass this design exists to prevent.

So the verdict is only given for a region a person chose. An anchored measurement
returns its number and `measured`, never `real-like`: the operator reads it. Setting a
floor for anchored regions needs many more anchored measurements than eight photographs
provide, and that is the work, not a threshold to pick now.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

WIDTH = 1100
SIGMA = 2.5
REAL_FLOOR = 9.0

# The chest, as multiples of the detected face box: start just below the chin, take a
# band about half a face tall and a little narrower than the face, so the edges of the
# neck and the gown's neckline stay out of it.
CHEST_TOP = 1.25
CHEST_HEIGHT = 0.55
CHEST_INSET = 0.15
# A patch has to actually look like skin before its texture means anything. Used only
# to validate an already-anchored patch, never to go looking for one: as a finder,
# colour fails (see the module docstring).
SKIN_CHROMA_MIN = 8.0
SKIN_CHROMA_MAX = 60.0


@dataclass(frozen=True)
class SkinResult:
    value: float | None
    region: tuple[float, float, float, float] | None
    anchored_on: Literal["face", "given", "none"]

    @property
    def verdict(self) -> str:
        if self.value is None:
            return "not measurable"
        if self.anchored_on != "given":
            # The floor was calibrated on regions a person chose and does not transfer
            # to anchored ones. Report the number; do not pretend to a verdict.
            return "measured"
        return "real-like" if self.value >= REAL_FLOOR else "too smooth"


@lru_cache(maxsize=1)
def _detector() -> cv2.CascadeClassifier:
    path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
    detector = cv2.CascadeClassifier(path)
    if detector.empty():
        raise RuntimeError(
            f"OpenCV shipped no face cascade at {path}. Install opencv-python <5: "
            f"version 5 removed CascadeClassifier and bundles no cascade files.")
    return detector


def _chest_from_face(grey: np.ndarray) -> tuple[float, float, float, float] | None:
    height, width = grey.shape
    faces = _detector().detectMultiScale(
        cv2.equalizeHist(grey), scaleFactor=1.1, minNeighbors=5,
        minSize=(int(width * 0.04), int(width * 0.04)))
    if len(faces) == 0:
        return None
    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
    top = y + fh * CHEST_TOP
    band = fh * CHEST_HEIGHT
    if top + band >= height:
        return None
    inset = fw * CHEST_INSET
    return ((x + inset) / width, top / height,
            (fw - 2 * inset) / width, band / height)


def patch_is_not_skin(patch_bgr: np.ndarray) -> bool:
    """True when the patch's colour rules skin out — ivory lace and grey cloth do."""
    if patch_bgr.size == 0:
        return True
    lab = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    chroma = float(np.hypot(np.median(lab[:, 1]) - 128, np.median(lab[:, 2]) - 128))
    return not (SKIN_CHROMA_MIN <= chroma <= SKIN_CHROMA_MAX)


def measure(path: Path | str,
            region: tuple[float, float, float, float] | None = None) -> SkinResult:
    """Fine-detail energy in a patch of skin, as fractions of the frame."""
    bgr = cv2.imread(str(path))
    if bgr is None:
        raise FileNotFoundError(path)
    height = max(1, round(bgr.shape[0] * WIDTH / bgr.shape[1]))
    bgr = cv2.resize(bgr, (WIDTH, height), interpolation=cv2.INTER_AREA)
    grey = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    anchored: Literal["face", "given", "none"] = "given"
    if region is None:
        region = _chest_from_face(grey)
        anchored = "face" if region is not None else "none"
    if region is None:
        return SkinResult(None, None, "none")

    fx, fy, fw, fh = region
    x0, y0 = int(fx * WIDTH), int(fy * height)
    x1, y1 = max(x0 + 2, int((fx + fw) * WIDTH)), max(y0 + 2, int((fy + fh) * height))
    if patch_is_not_skin(bgr[y0:y1, x0:x1]) and anchored == "face":
        # Haar finds "faces" on dress forms and in lace. An anchored patch that is not
        # skin-coloured is not skin, and its texture is the gown's, not a person's.
        return SkinResult(None, region, "none")
    patch = grey[y0:y1, x0:x1].astype(np.float32)
    if patch.size < 64:
        return SkinResult(None, region, anchored)
    high = patch - cv2.GaussianBlur(patch, (0, 0), SIGMA)
    return SkinResult(float(high.std()), region, anchored)

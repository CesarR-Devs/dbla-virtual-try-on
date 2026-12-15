"""Put the gown on a plain grey field by cutting it out, never by generating it.

The clutter in a workshop photograph genuinely hurts: six other gowns, a rack and a
curtain are what confuse the generator about which garment it is looking at. Removing
them helps.

Asking a model to "isolate the gown on grey" does not remove the clutter, it redraws
the photograph — and on 2026-11-25 it also closed a train that ran off both edges of
the frame, inventing where the gown ends, and cost 37% of the sequin sparkle. The
invention then arrives at the next step looking like a reference photograph, and
nobody can tell any more what was real.

So: a cutout. Subject pixels are copied byte for byte, the background becomes grey, the
frame keeps its size. Whatever the cutout gets wrong is visible as a ragged edge, which
is a failure anyone can see — unlike an invented hem, which is not.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from app.vision import foreground_mask

GREY = 128
BORDER_KEEP = 0.045    # of the short side: wider than vision.BORDER_INSET (0.04)


def isolate_on_grey(src: Path | str, dst: Path | str, grey: int = GREY) -> Path:
    """Copy the subject onto a flat grey field of the same size. Returns `dst`."""
    with Image.open(src) as original:
        oriented = ImageOps.exif_transpose(original).convert("RGB")
    if max(high - low for low, high in oriented.getextrema()) <= 2:
        raise ValueError("The photo has too little contrast to separate the dress from the background.")
    image = np.asarray(oriented)
    mask = foreground_mask(image)
    if not mask.any():
        raise ValueError("No foreground could be separated from the background.")
    # grabCut is seeded from a rect inset on every side, so the outer band is
    # background by construction and a train that runs out of the frame would be
    # painted over with grey — a cutout that states the gown ends at the edge. The
    # border band keeps its original pixels instead: the clutter there survives, which
    # is visible and arguable, where an invented ending is neither.
    band = max(1, int(min(image.shape[:2]) * BORDER_KEEP))
    mask[:band] = True
    mask[-band:] = True
    mask[:, :band] = True
    mask[:, -band:] = True
    out = np.full_like(image, grey)
    out[mask] = image[mask]
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(dst)
    return dst

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.cleanup import GREY, isolate_on_grey
from app.vision import foreground_of

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"
SOURCE = EVIDENCE / "taller-original.jpg"


def test_the_gown_pixels_are_untouched(tmp_path):
    """Scissors, not generation: the subject is copied, never redrawn."""
    out = isolate_on_grey(SOURCE, tmp_path / "out.png")
    src = np.asarray(Image.open(SOURCE).convert("RGB"))
    res = np.asarray(Image.open(out).convert("RGB"))
    kept = foreground_of(SOURCE)
    assert np.array_equal(src[kept], res[kept])


def test_the_frame_is_not_extended(tmp_path):
    out = isolate_on_grey(SOURCE, tmp_path / "out.png")
    assert Image.open(out).size == Image.open(SOURCE).size


def test_the_background_becomes_grey_away_from_the_frame_edge(tmp_path):
    """The outer band keeps its original pixels on purpose — see isolate_on_grey.

    Painting it grey would let the cutout state that the gown ends at the frame, which
    is the invention the whole mechanical approach exists to avoid.
    """
    out = isolate_on_grey(SOURCE, tmp_path / "out.png")
    image = np.asarray(Image.open(out).convert("RGB"))
    band = max(1, int(min(image.shape[:2]) * 0.05))
    interior = image[band:-band, band:-band]
    grey_share = float((interior == GREY).all(axis=2).mean())
    assert grey_share > 0.20, f"only {grey_share:.0%} of the interior became grey"


def test_the_frame_edge_keeps_its_original_pixels(tmp_path):
    out = isolate_on_grey(SOURCE, tmp_path / "out.png")
    src = np.asarray(Image.open(SOURCE).convert("RGB"))
    res = np.asarray(Image.open(out).convert("RGB"))
    band = max(1, int(min(src.shape[:2]) * 0.04))
    assert np.array_equal(src[:band], res[:band])


def test_nothing_is_written_to_the_source(tmp_path):
    before = SOURCE.read_bytes()
    isolate_on_grey(SOURCE, tmp_path / "out.png")
    assert SOURCE.read_bytes() == before


def test_a_flat_photo_is_not_sent_to_segmentation(tmp_path):
    source = tmp_path / "flat.png"
    Image.new("RGB", (70, 120), "ivory").save(source)
    output = tmp_path / "cleaned.png"
    with pytest.raises(ValueError, match="too little contrast"):
        isolate_on_grey(source, output)
    assert not output.exists()

from pathlib import Path

import numpy as np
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


def test_the_background_becomes_grey(tmp_path):
    out = isolate_on_grey(SOURCE, tmp_path / "out.png")
    corner = np.asarray(Image.open(out).convert("RGB"))[:20, :20]
    assert abs(int(corner.mean()) - GREY) < 3


def test_nothing_is_written_to_the_source(tmp_path):
    before = SOURCE.read_bytes()
    isolate_on_grey(SOURCE, tmp_path / "out.png")
    assert SOURCE.read_bytes() == before

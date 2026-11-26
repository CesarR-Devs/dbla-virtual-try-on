from pathlib import Path

from app.checks.artifacts import SKY_CLEAN, watermark_ghost

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"


def test_a_half_erased_watermark_is_found():
    """The supplier's beach image: Gemini blurred a circular logo and left the ring."""
    assert watermark_ghost(EVIDENCE / "gemini-playa.jpg") > SKY_CLEAN


def test_a_clean_sky_measures_clean():
    assert watermark_ghost(EVIDENCE / "gemini-regenerada.jpg") < SKY_CLEAN


def test_the_watermark_check_is_the_only_one_here():
    """Frame-cut detection was specified and is deliberately absent: see the module.

    Four methods were measured and none separated a cut gown from an uncut one on the
    shop's own photographs. The operator answers it in the window instead.
    """
    import app.checks.artifacts as artifacts
    assert not hasattr(artifacts, "touches_frame_edge")
    assert not hasattr(artifacts, "shows_more_than_source")

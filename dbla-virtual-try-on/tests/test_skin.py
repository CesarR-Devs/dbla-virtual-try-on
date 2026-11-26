from pathlib import Path

import pytest

from app.checks.skin import REAL_FLOOR, measure

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"

# The regions are the ones the numbers in the design doc were taken from, as fractions
# of the frame. They exist so the measurement itself can be pinned independently of
# whether the face anchor finds the chest.
REGIONS = {
    "real-espalda.webp": (0.40, 0.30, 0.10, 0.06),
    "real-arbol.webp": (0.60, 0.12, 0.08, 0.06),
    "real-detalle.webp": (0.42, 0.33, 0.12, 0.07),
    "real-jardin.webp": (0.46, 0.07, 0.07, 0.05),
    "gemini-balcon.jpg": (0.44, 0.19, 0.10, 0.05),
    "gemini-playa.jpg": (0.47, 0.16, 0.10, 0.05),
    "flux2.jpg": (0.46, 0.21, 0.09, 0.05),
    "gemini-condicion-fallo.jpg": (0.44, 0.27, 0.08, 0.04),
}
DOCUMENTED = {
    "real-espalda.webp": 10.92, "real-arbol.webp": 10.00,
    "real-detalle.webp": 9.48, "real-jardin.webp": 15.29,
    "gemini-balcon.jpg": 1.68, "gemini-playa.jpg": 1.78,
    "flux2.jpg": 3.34, "gemini-condicion-fallo.jpg": 15.33,
}


@pytest.mark.parametrize("name,expected", sorted(DOCUMENTED.items()))
def test_a_given_region_reproduces_the_documented_number(name, expected):
    assert measure(EVIDENCE / name, REGIONS[name]).value == pytest.approx(expected, abs=0.05)


def test_the_face_anchor_finds_a_chest_and_reports_a_number():
    r = measure(EVIDENCE / "real-jardin.webp")
    assert r.anchored_on == "face" and r.value is not None


def test_an_anchored_measurement_never_claims_a_verdict():
    """The floor was calibrated on regions a person chose and does not transfer.

    Measured on 2026-11-25: the same real photograph scores 15.29 by hand and 6.19
    anchored. Letting the anchored number meet REAL_FLOOR would be a verdict the
    evidence does not support, in either direction.
    """
    assert measure(EVIDENCE / "real-jardin.webp").verdict == "measured"
    assert measure(EVIDENCE / "gemini-condicion-fallo.jpg").verdict == "measured"


def test_a_given_region_does_claim_a_verdict():
    assert measure(EVIDENCE / "real-jardin.webp", REGIONS["real-jardin.webp"]).verdict == "real-like"
    assert measure(EVIDENCE / "gemini-playa.jpg", REGIONS["gemini-playa.jpg"]).verdict == "too smooth"


def test_a_dress_form_is_never_mistaken_for_a_person():
    """Haar finds a "face" on a mannequin and scored its lace 11.86 before the colour
    guard. That is the silent pass this whole design exists to prevent."""
    r = measure(EVIDENCE / "taller-original.jpg")
    assert r.value is None
    assert r.verdict == "not measurable"


def test_a_back_view_with_no_face_is_not_measurable():
    r = measure(EVIDENCE / "real-espalda.webp")
    assert r.value is None and r.verdict == "not measurable"

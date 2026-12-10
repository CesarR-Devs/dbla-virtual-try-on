"""Build the instruction sent to the generator: garment lock, fail conditions, scene.

The fail-condition block is the measured difference between this working and not. The
shop's Gem already asks for "real skin texture (pores, fine hairs, natural tone
variation), no plastic smoothing" — line 44 of its playbook, among twenty other
instructions — and the result measured 1.68 against the shop's own photographs at 9.5
to 15.3. The same model, on the same day, with the same request moved into its own
block, in capitals, phrased as a condition of failure rather than a preference,
measured 15.33.

So FAIL_CONDITIONS below is not reworded per job, and not softened. It is the one part
of this file that was arrived at by measurement rather than by reasoning.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.locksheet import LockSheet
from app.scanner import Job

FAIL_CONDITIONS = """\
SKIN AND HAIR ARE A FAIL CONDITION, NOT A PREFERENCE. Smooth, poreless, airbrushed or \
waxy skin means this generation has failed. Her skin must show visible pores, fine \
vellus hair, uneven tone, a faint shine on the forehead and nose, a small mole, and the \
texture of a real woman in her thirties photographed on a full-frame camera with no \
retouching. Her face is asymmetric: one eyebrow sits slightly higher, the smile is \
off-centre, the eyes are not identical. Her hair is imperfect, with loose strands and \
visible flyaways. No beauty filter, no skin smoothing, no glossy sheen."""

NO_EXTENDING = """\
The gown runs off the edge of this photograph and it must still run off that edge in \
your result. Do not decide where it ends, do not complete it, do not widen the framing \
and do not zoom out."""

CLOSING = """\
Fine film grain across the frame. Use contact shadows only where the ground is
visible in the source. No watermark, no logo, no ring, no text anywhere in the image."""


FRAME_LOCK = """FRAMING TAKES PRIORITY OVER SHOWING THE MODEL, DRESS OR LOCATION.
Match the designated photo's shot size, apparent camera distance, zoom, crop,
camera height and orientation. The visible dress must occupy the same portion of
the frame. Align the same visible straps, neckline, back opening, waist seam and
hem at the same relative positions. Each side of the frame must cut through the
same parts as in the original. Keep full-length views full-length.
A close-up must remain a close-up. For a cropped back bodice, show only the
corresponding parts of the model and gown. Do not zoom out to reveal a head, feet,
full skirt, hem, train or floor that the source crop does not show. Do not add
margin or extend the frame. Apply skin, hair and anatomy instructions only within
that crop. Compare the result with the garment photo before returning it. A full
length view in place of a close-up fails."""

SHOT_INSTRUCTIONS = {
    "detail": "The operator marked this as a close-up. Show only the photographed section at the same close scale.",
    "partial": "The operator marked this as a partial view. Keep exactly the same visible section and crop.",
    "full": "The operator marked this as a full-length view. Match how much of the whole gown and train the source shows.",
}


def photo_dimensions(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        width, height = image.size
        return (height, width) if image.getexif().get(274) in {5, 6, 7, 8} else (width, height)


def frame_format(dimensions: tuple[int, int], shot: str = "") -> str:
    width, height = dimensions
    proportions = f"Match the source's {width}:{height} aspect ratio and orientation. Do not add borders or padding."
    return "\n".join(filter(None, (proportions, SHOT_INSTRUCTIONS.get(shot))))


def aspect_ratio_changed(source: Path, result: Path) -> bool:
    try:
        width, height = photo_dimensions(source)
        out_width, out_height = photo_dimensions(result)
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
    source_ratio, result_ratio = width / height, out_width / out_height
    return abs(source_ratio - result_ratio) > 0.05 * max(source_ratio, result_ratio)


def _view_sentence(view: str) -> str:
    """The result keeps the source's view. Turning a gown round invents the other side."""
    v = view.lower()
    if "back" in v or "espalda" in v:
        return ("Show her from behind, in the same pose and framing as the reference: "
                "a woman seen from behind wearing this gown.")
    if "detail" in v or "close" in v or "detalle" in v:
        return ("Keep the same close-up framing as the reference: the same part of the "
                "gown, at the same scale, now on a real body.")
    if "three-quarter" in v or "side" in v or "lateral" in v:
        return "Keep the reference's three-quarter angle and framing exactly."
    if "front" in v or "frente" in v or "delantero" in v:
        return "Keep the reference's front-facing view and framing exactly."
    # An unrecognised view must not fall through to "front-facing": that is an
    # instruction to show the side nobody photographed, which is the one thing the
    # whole design forbids. Say nothing about direction instead.
    return ("Keep the reference's own view and framing exactly, whatever it shows. Do "
            "not turn her round and do not change the angle.")


def garment_lock(sheet: LockSheet) -> str:
    lock = [
        "THE GOWN IS THE PRODUCT AND MUST NOT CHANGE. Keep every one of these exactly "
        "as photographed, at the same scale, in the same place:",
    ]
    for label, value in (("silhouette", sheet.silhouette), ("neckline", sheet.neckline),
                         ("straps", sheet.straps), ("lace and applique", sheet.lace),
                         ("train and hem", sheet.train), ("finish", sheet.finish),
                         ("colour", sheet.colour_hex)):
        if value:
            lock.append(f"- {label}: {value}")
    if sheet.key_features:
        lock.append("- never obscure: " + ", ".join(sheet.key_features))
    lock.append("Invent no lace, no trim, no sleeves, no straps and no veil.")
    if sheet.unknowns:
        lock.append(
            "These parts of the gown are NOT visible in any reference and are unknown: "
            + ", ".join(sheet.unknowns)
            + ". Do not invent them, do not show them, and do not guess what they look "
              "like.")
    return "\n".join(lock)


def build(job: Job, sheet: LockSheet, scene: str, source_is_cut: bool,
          background_name: str | None = None, library_reference: str | None = None,
          angle_reference: str | None = None, dimensions: tuple[int, int] | None = None,
          cleanup_reference: str | None = None, shot: str = "") -> str:
    """Build a catalog prompt with the original photo as the camera authority."""

    setting = f"Setting: {scene}, soft natural light, no other people."
    if background_name:
        setting = (
            f'BACKGROUND ONLY: "{background_name}" (attachment {len(job.references) + 1}). '
            "Use that image as the location and background. Reproject it to match the "
            "garment photo's camera and crop. Adapt lighting and ground contact where "
            "visible while preserving the dress color. "
            "Keep the gown, pose and framing based on the dress photos. Ignore people, "
            "clothes, mannequins and text in the background image."
        )
    blocks = [
        f"Edit the provided photograph of this gown ({sheet.sku}): replace the dress "
        f"form with a real woman wearing it. {_view_sentence(sheet.view)}",
        FRAME_LOCK + ("\n" + frame_format(dimensions, shot) if dimensions else ""),
        garment_lock(sheet),
        FAIL_CONDITIONS,
        setting,
    ]
    if angle_reference:
        blocks.insert(1, (
            f'PRIMARY DRESS PHOTO: "{angle_reference}" (attachment 1). '
            "Use this original photo as the only camera and framing reference. "
            "Use the other dress images only to verify construction and details visible in this crop."
        ))
    if library_reference:
        blocks.insert(2, (
            f'PRIMARY DRESS REFERENCE: "{library_reference}" (attachment 2). '
            "This saved cutout supplies garment details only. Ignore its viewpoint, scale and framing."
        ))
    if cleanup_reference:
        blocks.insert(2 if not library_reference else 3, (
            f'CLEANED COPY: "{cleanup_reference}" (attachment {len(job.references)}). '
            "Use it only to distinguish the gown from the workshop background. "
            "Use the original to resolve any missing fabric or edges."
        ))
    if source_is_cut:
        blocks.append(NO_EXTENDING)
    blocks.append(CLOSING)
    return "\n\n".join(blocks)

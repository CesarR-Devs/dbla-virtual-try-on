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
Fine film grain across the whole frame, including her skin. Contact shadows where the \
gown meets the ground. No watermark, no logo, no ring, no text anywhere in the image."""


FRAME_LOCK = """FRAMING IS A PASS/FAIL REQUIREMENT. Match the designated garment
photo's shot size, apparent camera distance, zoom, crop, and orientation. Keep the
visible dress at the same scale and position in the frame. Match garment landmarks
(straps, back opening, waist seam, hem) relative to the image edges.
A close-up must remain a close-up. For a cropped back bodice, show only the
corresponding parts of the model and gown. Do not zoom out to reveal a head, feet,
full skirt, hem, train or floor that the source crop does not show. Do not add
margin or extend the frame. Apply skin, hair and anatomy instructions only within
that crop. Compare the result with the garment photo before returning it. A full
length view in place of a close-up fails."""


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


def build(job: Job, sheet: LockSheet, scene: str, source_is_cut: bool,
          background_name: str | None = None, library_reference: str | None = None,
          angle_reference: str | None = None) -> str:
    """The whole instruction, in three blocks: garment lock, fail conditions, scene.

    `source_is_cut` is answered by the operator, not by a check: four ways of detecting
    it automatically were measured on the shop's photographs and none separated a cut
    gown from an uncut one. See app/checks/artifacts.py.
    """
    lock = [
        "THE GOWN IS THE PRODUCT AND MUST NOT CHANGE. Keep every one of these exactly "
        "as photographed, at the same scale, in the same place:",
        f"- silhouette: {sheet.silhouette}",
        f"- neckline: {sheet.neckline}",
        f"- straps: {sheet.straps}",
        f"- lace and applique: {sheet.lace}",
        f"- train and hem: {sheet.train}",
        f"- finish: {sheet.finish}",
        f"- colour: {sheet.colour_hex}",
    ]
    if sheet.key_features:
        lock.append("- never obscure: " + ", ".join(sheet.key_features))
    lock.append("Invent no lace, no trim, no sleeves, no straps and no veil.")
    if sheet.unknowns:
        lock.append(
            "These parts of the gown are NOT visible in any reference and are unknown: "
            + ", ".join(sheet.unknowns)
            + ". Do not invent them, do not show them, and do not guess what they look "
              "like.")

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
        FRAME_LOCK,
        "\n".join(lock),
        FAIL_CONDITIONS,
        setting,
    ]
    if library_reference:
        blocks.insert(1, (
            f'PRIMARY DRESS REFERENCE: "{library_reference}" (attachment 1). '
            "It shows the isolated gown and sets the required viewpoint and framing. "
            "Use the garment photographs that follow only to confirm construction and details. "
            "Preserve the primary reference viewpoint if the supporting photos show other sides."
        ))
    elif angle_reference:
        blocks.insert(1, (
            f'PRIMARY DRESS PHOTO: "{angle_reference}" (attachment 1). '
            "Match this photo's angle, perspective and crop. Use the remaining dress "
            "photos only to verify construction and details visible from this view."
        ))
    if source_is_cut:
        blocks.append(NO_EXTENDING)
    blocks.append(CLOSING)
    return "\n\n".join(blocks)

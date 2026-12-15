"""Collect the angles of one dress and describe a single reference image."""
from pathlib import Path

from PIL import Image

from app.client_sample import image_suffix
from app.scanner import FRONT_HINTS, IMAGE_SUFFIXES, ready_set


def scan_angles(folder: Path) -> tuple[list[Path], list[str]]:
    candidates = sorted(
        (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda path: path.name.casefold(),
    )
    ready = ready_set(candidates) if candidates else set()
    angles = []
    unreadable = []
    for path in candidates:
        try:
            if path not in ready:
                raise ValueError("Image is still syncing")
            image_suffix(path)
        except (OSError, ValueError, Image.DecompressionBombError):
            unreadable.append(path.name)
        else:
            angles.append(path)
    return angles, unreadable


def preferred_angle(angles: list[Path]) -> int:
    return next(
        (index for index, path in enumerate(angles)
         if any(hint in path.stem.casefold() for hint in FRONT_HINTS)),
        0,
    )


def build_prompt(attachment_names: list[str], framing: str = "") -> str:
    viewpoint, *supporting = attachment_names
    other_angles = "\n".join(
        f'- "{name}" (attachment {index})' for index, name in enumerate(supporting, start=2)
    ) or "- No supporting photographs."
    return f"""Create one clean studio reference image of the single wedding dress shown
in the attached photographs.

REQUIRED OUTPUT VIEWPOINT AND FRAMING: "{viewpoint}" (attachment 1).
Match the camera angle, side of the dress, perspective, apparent camera distance,
zoom and crop of "{viewpoint}". Keep the dress at the same scale and preserve where
the original frame cuts through it. {framing}

SUPPORTING REFERENCES ONLY:
{other_angles}
Use these named files only to verify construction and details visible from the
viewpoint of "{viewpoint}". Never substitute their viewpoint or combine viewpoints.

Show the dress by itself against a flat, solid neutral grey (#808080) background.
No person, mannequin, hanger, visible support, scenery, collage, labels or text.
Use soft neutral lighting and realistic fabric drape. Preserve the photographed color,
silhouette, neckline, straps or sleeves, lace pattern, beading, seams, hem and train.
Retain intentional asymmetry. Keep the crop of "{viewpoint}" wherever the dress runs
outside the frame. Do not complete unseen areas, invent details or create a new viewpoint.
Return exactly one image.
"""

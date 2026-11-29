"""Local files and instructions for a private client try-on sample."""
from pathlib import Path

from PIL import Image

IMAGE_SUFFIX = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "TIFF": ".tiff"}

PROMPT = """Create one virtual wedding dress try-on preview from two references.

Image 1 is the client and the base photograph. Image 2 is the dress design reference.
Edit image 1 by replacing the client's visible outfit with the wedding dress in image 2.
Preserve the client's identity, face, skin tone, hair, apparent age, body proportions,
pose, camera angle and framing. Keep the background and lighting of image 1.
Use realistic fabric drape and contact shadows. Keep the skin's natural texture.
Preserve the dress silhouette, neckline, sleeves or straps, color, lace placement,
beading, hem and train wherever visible in the references. Keep the existing coverage
appropriate to a bridal fitting. Do not change the person to match the dress reference.
Do not invent details the dress reference does not show or extend the frame.
Return only the finished photo, with no labels, collage or added text.
"""


def image_suffix(path: Path) -> str:
    """Validate the whole image and use its decoded format for the saved suffix."""
    with Image.open(path) as image:
        suffix = IMAGE_SUFFIX.get(image.format)
        if suffix is None:
            raise ValueError("Formato de imagen no compatible.")
        image.load()
        return suffix

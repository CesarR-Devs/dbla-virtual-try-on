"""Edit the references in a single request to the OpenAI Images API."""
from __future__ import annotations

import base64
import json
import os
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

from app.generators import GenResult

ENDPOINT = "https://api.openai.com/v1/images/edits"
MODEL = "gpt-image-2.6-sunburst"
MAX_REFERENCES = 16
MAX_DATA_URL_LENGTH = 20_971_520


def _reference_url(path: Path) -> str:
    with Image.open(path) as image:
        if image.format in {"JPEG", "PNG", "WEBP"}:
            mime = image.get_format_mimetype()
            content = path.read_bytes()
        else:
            mime = "image/png"
            buffer = BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(buffer, format="PNG")
            content = buffer.getvalue()
    url = f"data:{mime};base64," + base64.b64encode(content).decode("ascii")
    if len(url) > MAX_DATA_URL_LENGTH:
        raise ValueError(f"La referencia {path.name} supera el tamaño permitido por OpenAI.")
    return url


class OpenAIImageGenerator:
    name = "openai"

    def __init__(self, *, key: str | None = None) -> None:
        self.key = key

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        key = self.key if self.key is not None else os.environ.get("OPENAI_API_KEY", "").strip()
        if not key:
            return GenResult(None, error="Configura OPENAI_API_KEY para usar OpenAI.")
        if not 1 <= len(references) <= MAX_REFERENCES:
            return GenResult(None, error=f"OpenAI requiere entre 1 y {MAX_REFERENCES} referencias.")

        try:
            body = {
                "model": MODEL,
                "prompt": prompt,
                "images": [{"image_url": _reference_url(path)} for path in references],
                "quality": "high",
                "size": "auto",
                "output_format": "png",
                "n": 1,
            }
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            return GenResult(None, error=f"No se pudieron preparar las referencias: {error}")

        request = Request(ENDPOINT, data=json.dumps(body).encode("utf-8"), headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        })
        try:
            with urlopen(request, timeout=600) as response:
                payload = json.load(response)
        except HTTPError as error:
            # API error bodies may include fragments of request data or credentials.
            return GenResult(None, error=f"OpenAI rechazó la solicitud (HTTP {error.code}).")
        except (URLError, OSError, ValueError):
            return GenResult(None, error="No se pudo leer la respuesta de OpenAI.")

        try:
            content = base64.b64decode(payload["data"][0]["b64_json"], validate=True)
            with Image.open(BytesIO(content)) as image:
                if image.format != "PNG":
                    raise ValueError("Expected PNG")
                image.load()
        except (IndexError, KeyError, TypeError, ValueError, OSError, Image.DecompressionBombError):
            return GenResult(None, error="OpenAI no devolvió una imagen PNG válida.")

        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(content)
        except OSError:
            return GenResult(None, error="No se pudo guardar el resultado de OpenAI.")
        return GenResult(out)

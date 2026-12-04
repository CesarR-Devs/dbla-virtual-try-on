"""Submit, check and download a direct multi-image reconstruction."""

import base64
import json
import re
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

from app.dress_views import MAX_MODEL_BYTES

ENDPOINT = "https://api.meshy.ai/openapi/v1/multi-image-to-3d"


def _json(key, suffix="", data=None):
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    request = Request(ENDPOINT + suffix, headers=headers, data=json.dumps(data).encode() if data else None)
    try:
        with urlopen(request, timeout=45) as response:
            return json.load(response)
    except HTTPError as exc:
        raise ValueError(f"Meshy rejected the request (HTTP {exc.code}). Check your key and account.") from None
    except (URLError, TimeoutError):
        raise ValueError("Could not reach Meshy. Try again when connected.") from None


def _photo(path):
    with Image.open(path) as image:
        photo = ImageOps.exif_transpose(image).convert("RGB")
        photo.thumbnail((1600, 1600))
        if min(photo.size) < 32:
            raise ValueError("Choose 3D source photos at least 32 pixels wide and tall.")
        buffer = BytesIO()
        photo.save(buffer, format="JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def create(key, paths):
    if not 1 <= len(paths) <= 4:
        raise ValueError("Select one to four original photos for Meshy.")
    task_id = _json(key, data={"image_urls": [_photo(path) for path in paths],
                               "should_texture": True, "target_formats": ["glb"]}).get("result")
    if not isinstance(task_id, str) or not re.fullmatch(r"[0-9a-fA-F-]{36}", task_id):
        raise ValueError("Meshy did not return a usable task ID.")
    return task_id


def check(key, task_id):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", task_id):
        raise ValueError("Invalid Meshy task ID.")
    return _json(key, "/" + task_id)


def download(url, destination):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "assets.meshy.ai":
        raise ValueError("Meshy did not return a supported download address.")
    try:
        with urlopen(url, timeout=60) as response, destination.open("wb") as output:
            size = 0
            while chunk := response.read(256 * 1024):
                size += len(chunk)
                if size > MAX_MODEL_BYTES:
                    raise ValueError("The generated GLB is larger than 64 MB.")
                output.write(chunk)
    except (URLError, TimeoutError):
        raise ValueError("Could not download the model. Check again to retry.") from None

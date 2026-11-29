"""Gemini through the API: a clean context per image.

That is the reason for this adapter, not image quality. The shop's Gem starts
hallucinating after the first photograph in a session because the context accumulates;
one request per image removes the cause rather than working around it.

Unverified as of 2026-11-25: both of the good results so far came through the web app,
and nobody has shown the API produces the same quality. That comparison is blocked on
billing — the free tier reports `limit: 0` for every image model — and it has to happen
before this adapter is trusted in anger. Until then, ManualGenerator is the path.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import urllib.error
import urllib.request
from pathlib import Path

from app.generators import GenResult

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3-pro-image"
# Third-party figures from 2026-11-25, not Google's page: Nano Banana Pro at 1K-2K.
COST_PER_IMAGE_USD = 0.134
TIMEOUT_S = 600


def _post(url: str, body: bytes, key: str) -> dict:
    request = urllib.request.Request(
        url, data=body, headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.load(response)


class GeminiGenerator:
    name = "gemini"

    def __init__(self, model: str = DEFAULT_MODEL, *, key: str | None = None) -> None:
        self.model = model
        self.key = key

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        key = self.key if self.key is not None else os.environ.get("GEMINI_API_KEY", "")
        if not key:
            return GenResult(None, error="GEMINI_API_KEY is not set in this process.")

        parts: list[dict] = []
        for reference in references:
            reference = Path(reference)
            mime = mimetypes.guess_type(reference.name)[0] or "image/jpeg"
            parts.append({"inline_data": {
                "mime_type": mime,
                "data": base64.b64encode(reference.read_bytes()).decode()}})
        parts.append({"text": prompt})
        body = json.dumps({"contents": [{"parts": parts}]}).encode()

        try:
            payload = _post(ENDPOINT.format(model=self.model), body, key)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:400]
            return GenResult(None, error=f"HTTP {error.code}: {detail}")
        except Exception as error:  # network, timeout, and the 429 the free tier gives
            return GenResult(None, error=str(error))

        for part in payload.get("candidates", [{}])[0].get("content", {}).get("parts", []):
            data = part.get("inline_data") or part.get("inlineData")
            if data:
                out = Path(out)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(base64.b64decode(data["data"]))
                return GenResult(out, cost_usd=COST_PER_IMAGE_USD)
        return GenResult(None, error=f"no image in the response: {json.dumps(payload)[:300]}")

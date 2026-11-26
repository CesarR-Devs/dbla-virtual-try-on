"""The adapter for the way this actually works today: a person runs the generation.

Claude supervises from a session rather than being called by the app, and the Gemini
API is behind a billing wall that is not open yet. Both of today's good results came
through the browser, by hand. This adapter is that workflow made orderly: the app
writes the prompt and the references where the operator can find them, the operator
runs it, drops the file back, and the app picks it up and checks it like any other
result.

It is not a placeholder. Until the API path is verified against the web — nobody has
shown they produce the same quality — this is the path that is known to work.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from app.generators import GenResult

RESULT_STEMS = ("result", "resultado")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")


class ManualGenerator:
    name = "manual"

    def __init__(self, staging: Path | str) -> None:
        self.staging = Path(staging)

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        """Stage the job for a person. Returns no image: there is nothing to return yet."""
        self.staging.mkdir(parents=True, exist_ok=True)
        (self.staging / "prompt.txt").write_text(prompt, encoding="utf-8")
        refs = self.staging / "references"
        refs.mkdir(exist_ok=True)
        for reference in references:
            shutil.copy2(reference, refs / Path(reference).name)
        return GenResult(image=None, cost_usd=0.0,
                         error="")

    def collect(self) -> GenResult:
        """Whatever the operator dropped into the staging folder, if anything."""
        for suffix in IMAGE_SUFFIXES:
            for stem in RESULT_STEMS:
                candidate = self.staging / f"{stem}{suffix}"
                if candidate.is_file():
                    return GenResult(image=candidate, cost_usd=0.0)
        return GenResult(image=None, error="nothing dropped in the staging folder yet")

"""The generator is a slot, not a dependency.

Gemini is the engine because it is the only one tested that respects the lace: FLUX.2
gave better skin and redrew the gown into a generic pattern, which fails the first
rule. But the field moves, and the shop should be able to change engine without
changing anything else, so everything upstream speaks to this protocol and nothing
upstream knows which adapter is behind it.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class GenResult:
    image: Path | None
    cost_usd: float = 0.0
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.image is not None


@runtime_checkable
class Generator(Protocol):
    name: str

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        """Never raises for an expected failure. Quota, no key, a refusal: all come
        back as a GenResult with an error, because a batch that dies on the first
        quota message has lost the rest of the queue for no reason."""

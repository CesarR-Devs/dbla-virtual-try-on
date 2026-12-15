"""What this gown is, written once and reused on every later request for it.

Claude writes the content in a session with the operator — that is the judgement the
app does not make. This module is only the record, so the description is not rewritten
from scratch each time and so two requests for the same gown describe the same gown.

`unknowns` is the field that matters most and the easiest to lose. It is what the
photographs do not show — a back nobody photographed, a hem that runs off the frame —
and it becomes an explicit ban in the prompt. A sheet that drops its unknowns turns
"we do not know" into silence, and silence is where a model invents.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from uuid import uuid4

EDITABLE_FIELDS = ("silhouette", "neckline", "straps", "lace", "train", "finish", "colour_hex")


@dataclass(frozen=True)
class LockSheet:
    sku: str
    view: str
    silhouette: str
    neckline: str
    straps: str
    lace: str
    train: str
    finish: str
    colour_hex: str
    key_features: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    written_at: str = ""
    written_from: list[str] = field(default_factory=list)


def path_for(sku: str, directory: Path | str) -> Path:
    return Path(directory) / f"{sku}.locksheet.json"


def save(sheet: LockSheet, directory: Path | str) -> Path:
    target = path_for(sheet.sku, directory)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(f".{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(asdict(sheet), indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def load(sku: str, directory: Path | str) -> LockSheet | None:
    source = path_for(sku, directory)
    if not source.is_file():
        return None
    return LockSheet(**json.loads(source.read_text(encoding="utf-8-sig")))

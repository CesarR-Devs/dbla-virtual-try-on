"""Where everything lives on this machine.

The input folder is read-only, with one exception: the `Aprobadas` subfolder the tool
writes approved images into. `output` is therefore derived from `inbox` rather than
configured beside it, so the two cannot drift apart and the scanner always knows which
subfolder to skip.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

OUTPUT_DIR_NAME = "Aprobadas"
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "settings.yaml"


@dataclass(frozen=True)
class Settings:
    inbox: Path
    output: Path
    work: Path

    @property
    def db(self) -> Path:
        return self.work / "vto.db"


def load_settings(path: Path | None = None) -> Settings:
    path = Path(path) if path is not None else DEFAULT_CONFIG
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} does not exist. Copy config/settings.example.yaml to "
            f"config/settings.yaml and set the inbox path."
        )
    raw = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    inbox = Path(raw["inbox"])
    work = Path(raw.get("work") or Path(os.environ.get("LOCALAPPDATA", Path.home()))
                / "DBLA-VTO")
    return Settings(inbox=inbox, output=inbox / OUTPUT_DIR_NAME, work=work)

"""Configured paths and defaults for the studio."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

OUTPUT_DIR_NAME = "Aprobadas"
GENERATORS = ("manual", "chatgpt_web", "chrome", "gemini", "openai")
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "settings.yaml"


@dataclass(frozen=True)
class Settings:
    inbox: Path
    output: Path
    work: Path
    generator: str = "manual"
    chrome_profile: Path | None = None
    custom_output: bool = False
    default_language: str = "es"
    chatgpt_chrome_profile: Path | None = None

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
    generator = str(raw.get("generator", "manual")).strip().lower()
    if generator not in GENERATORS:
        raise ValueError(
            f"generator: {generator} is not one of {', '.join(GENERATORS)}. A name "
            f"that does not exist would otherwise fall back to manual in silence.")
    profile = raw.get("chrome_profile")
    if generator == "chrome" and not profile:
        raise ValueError(
            "generator: chrome needs chrome_profile, a path to a COPY of the Chrome "
            "profile that is signed in to Gemini. Driving the profile Chrome has open "
            "corrupts it.")
    return Settings(inbox=inbox, output=Path(raw["output"]) if raw.get("output") else inbox / OUTPUT_DIR_NAME, work=work,
                    generator=generator,
                    chrome_profile=Path(profile) if profile else None, custom_output=bool(raw.get("output")),
                    default_language=raw.get("language", "es"),
                    chatgpt_chrome_profile=Path(raw["chatgpt_chrome_profile"]) if raw.get("chatgpt_chrome_profile") else None)

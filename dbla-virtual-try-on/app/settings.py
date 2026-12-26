"""Configured paths and defaults for the studio."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import yaml

OUTPUT_DIR_NAME = "Aprobadas"
GENERATORS = ("manual", "chatgpt_web", "gemini_web", "chrome", "gemini", "openai")
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "settings.yaml"

# Fallback order por defecto (se sobrescribe con settings.yaml)
DEFAULT_FALLBACK_ORDER: Dict[str, List[str]] = {
    "chatgpt_web": ["chrome", "manual"],
    "gemini_web": ["chatgpt_web", "manual"],
    "chrome": ["chatgpt_web", "manual"],
    "gemini": ["chatgpt_web", "chrome", "manual"],
    "openai": ["chatgpt_web", "manual"],
    "manual": [],
}


@dataclass(frozen=True)
class Settings:
    inbox: Path
    output: Path
    work: Path
    generator: str = "manual"
    chrome_profile: Path | None = None
    custom_output: bool = False
    default_language: str = "es"
    generator_fallback_order: Dict[str, List[str]] = None
    chatgpt_chrome_profile: Path | None = None

    @property
    def db(self) -> Path:
        return self.work / "vto.db"

    def __post_init__(self):
        if self.generator_fallback_order is None:
            object.__setattr__(self, "generator_fallback_order", DEFAULT_FALLBACK_ORDER)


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
    generator = str(raw.get("generator", "chatgpt_web")).strip().lower()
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

    # Cargar fallback order desde config
    fallback_order = raw.get("generator_fallback_order", DEFAULT_FALLBACK_ORDER)

    return Settings(inbox=inbox, output=Path(raw["output"]) if raw.get("output") else inbox / OUTPUT_DIR_NAME, work=work,
                    generator=generator,
                    chrome_profile=Path(profile) if profile else None, custom_output=bool(raw.get("output")),
                    default_language=raw.get("language", "es"),
                    generator_fallback_order=fallback_order,
                    # Older installations stored a separate profile automatically.
                    # A stored path alone must not switch away from the signed-in Chrome session.
                    chatgpt_chrome_profile=Path(raw["chatgpt_chrome_profile"])
                    if raw.get("use_dedicated_chrome") is True and raw.get("chatgpt_chrome_profile") else None)

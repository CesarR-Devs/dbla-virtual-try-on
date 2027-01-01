"""User preferences and keys stored separately in Windows Credential Manager."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

VARIABLES = {"openai": "OPENAI_API_KEY", "claude": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY",
             "meshy": "MESHY_API_KEY", "shopify": "DBLA_SHOPIFY_ADMIN_TOKEN", "mail": "DBLA_IMAP_CREDENTIAL"}
SERVICE = "DBLA Virtual Try-On"


def _vault():
    from keyring.backends.Windows import WinVaultKeyring

    return WinVaultKeyring()


class Preferences:
    def __init__(self, directory: Path, default_language: str = "es"):
        self.path = directory / "preferences.json"
        self.default_language = default_language if default_language in ("es", "en") else "es"

    def language(self) -> str:
        try:
            language = json.loads(self.path.read_text(encoding="utf-8"))["language"]
        except (OSError, ValueError, TypeError, KeyError):
            return self.default_language
        return language if language in ("es", "en") else self.default_language

    def folders(self) -> dict:
        raw = self._read()
        return {name: raw[name] for name in ("inbox", "output", "update_folder")
                if isinstance(raw.get(name), str) and raw[name]}

    def set_folders(self, inbox: Path, output: Path) -> None:
        self._update(inbox=str(inbox), output=str(output))

    def set_update_folder(self, folder: Path | None) -> None:
        if folder is None:
            self._remove("update_folder")
        else:
            self._update(update_folder=str(folder))

    def _remove(self, key: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                delete=False) as stream:
            draft = Path(stream.name)
            raw = self._read()
            raw.pop(key, None)
            json.dump(raw, stream, ensure_ascii=False)
        try:
            draft.replace(self.path)
        finally:
            draft.unlink(missing_ok=True)

    def _read(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def set_language(self, language: str) -> None:
        if language not in ("es", "en"):
            raise ValueError("Unsupported language")
        self._update(language=language)

    def tour_seen(self) -> bool:
        return self._read().get("guided_tour_seen") is True

    def mark_tour_seen(self) -> None:
        self._update(guided_tour_seen=True)

    def studio_mail(self) -> dict:
        value = self._read().get("studio_mail")
        return value if isinstance(value, dict) else {}

    def set_studio_mail(self, settings: dict) -> None:
        self._update(studio_mail=settings)

    def _update(self, **changes) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                delete=False) as stream:
            draft = Path(stream.name)
            json.dump({**self._read(), **changes}, stream, ensure_ascii=False)
        try:
            draft.replace(self.path)
        finally:
            draft.unlink(missing_ok=True)

    def key_status(self, provider: str) -> str:
        if self._saved_key(provider):
            return "saved"
        return "environment" if os.environ.get(VARIABLES[provider], "").strip() else "missing"

    def key(self, provider: str) -> str:
        return self._saved_key(provider) or os.environ.get(VARIABLES[provider], "").strip()

    @staticmethod
    def _saved_key(provider: str) -> str:
        try:
            return _vault().get_password(SERVICE, provider) or ""
        except Exception:
            return ""

    @staticmethod
    def save_key(provider: str, secret: str) -> None:
        if provider not in VARIABLES or not secret.strip():
            raise ValueError("Missing provider or key")
        _vault().set_password(SERVICE, provider, secret.strip())

    @staticmethod
    def remove_key(provider: str) -> None:
        if provider not in VARIABLES:
            raise ValueError("Unknown provider")
        vault = _vault()
        if vault.get_password(SERVICE, provider):
            vault.delete_password(SERVICE, provider)

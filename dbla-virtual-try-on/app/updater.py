"""Install the newest DBLA release from the owner's private GitHub repository."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

REPO = "CesarR-Devs/dbla-virtual-try-on"
ASSET = "dbla-studio-windows.zip"
ROOT = Path(__file__).resolve().parent.parent


def version() -> str:
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0.1.0"


def _parts(value: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("Invalid version")
    return tuple(map(int, value.split(".")))


def install_update(config: Path | None = None) -> dict:
    gh = shutil.which("gh.exe")
    if not gh:
        github_cli = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "GitHub CLI" / "gh.exe"
        gh = str(github_cli) if github_cli.is_file() else None
    if not gh:
        return {"error": "Para actualizar desde el repositorio privado, instala GitHub CLI."}
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        release = subprocess.run(
            [gh, "api", f"repos/{REPO}/releases/latest"], capture_output=True, text=True,
            encoding="utf-8", timeout=30, creationflags=creationflags,
        )
        if release.returncode:
            return {"error": "GitHub no dio acceso a la versión. Ejecuta gh auth login con una cuenta que tenga acceso."}
        payload = json.loads(release.stdout)
        tag = payload["tag_name"]
        latest = tag.removeprefix("v")
        if _parts(latest) <= _parts(version()):
            return {"message": f"DBLA ya está actualizado ({version()})."}
        asset = next(item for item in payload["assets"] if item["name"] == ASSET)
        with TemporaryDirectory(prefix="DBLA-update-") as directory:
            root = Path(directory)
            archive = root / ASSET
            subprocess.run([gh, "release", "download", tag, "--repo", REPO, "--pattern", ASSET,
                            "--output", str(archive)], capture_output=True, check=True, timeout=90,
                           creationflags=creationflags)
            digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
            if digest != asset.get("digest"):
                return {"error": "El paquete descargado no coincide con la suma publicada por GitHub."}
            extracted = root / "paquete"
            with ZipFile(archive) as package:
                for item in package.infolist():
                    if not (extracted / item.filename).resolve().is_relative_to(extracted.resolve()):
                        raise ValueError("Invalid archive path")
                package.extractall(extracted)
            if (extracted / "VERSION").read_text(encoding="utf-8").strip() != latest:
                raise ValueError("Version mismatch")
            command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                       str(extracted / "tools" / "install.ps1")]
            if config and config.is_file():
                command.extend(["-ConfigFrom", str(config)])
            subprocess.run(command, capture_output=True, check=True, timeout=900, creationflags=creationflags)
        return {"updated": True, "message": f"DBLA {latest} quedó instalado y se abrió una ventana nueva."}
    except (OSError, ValueError, KeyError, StopIteration, BadZipFile, subprocess.SubprocessError):
        return {"error": "No se pudo completar la actualización. La versión que estás usando sigue abierta."}

"""Install the newest DBLA release from the owner's public GitHub repository."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path, PureWindowsPath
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


def _format_size(size_bytes: int) -> str:
    """Convierte bytes a un formato legible (MB)."""
    mb = size_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.1f} GB"
    return f"{mb:.1f} MB"


def _shared_folder(channel: Path) -> Path | None:
    settings = json.loads(channel.read_text(encoding="utf-8-sig"))
    folder = Path(settings["folder"])
    if folder.is_absolute() and (folder / "latest.json").is_file():
        return folder
    relative = PureWindowsPath(settings.get("drive_relative_path", ""))
    if relative.anchor or not relative.parts or ".." in relative.parts:
        return None
    for drive in getattr(os, "listdrives", lambda: [])():
        candidate = Path(drive).joinpath(*relative.parts)
        if (candidate / "latest.json").is_file():
            return candidate
    return None


def check_update(config: Path | None = None, language: str = "es") -> dict:
    """Comprueba si hay una actualización disponible sin descargar nada.

    Retorna un dict con:
      - update_available: bool
      - current_version: str
      - latest_version: str | None
      - size_mb: float | None
      - size_human: str | None
      - error: str | None
    """
    def message(spanish, english):
        return english if language == "en" else spanish

    channel = config.parent / "update-channel.json" if config else None
    try:
        if channel and channel.is_file():
            shared = _shared_folder(channel)
            if shared is None:
                return {"error": message("No se puede abrir la carpeta de actualizaciones.",
                                         "The shared update folder is unavailable.")}
            release = json.loads((shared / "latest.json").read_text(encoding="utf-8-sig"))
            latest = release["version"]
            current = version()
            if _parts(latest) <= _parts(current):
                return {"update_available": False, "current_version": current,
                        "latest_version": current}
            zip_path = shared / f"dbla-studio-{latest}-windows.zip"
            size_bytes = zip_path.stat().st_size if zip_path.is_file() else 0
            return {"update_available": True, "current_version": current,
                    "latest_version": latest,
                    "size_bytes": size_bytes,
                    "size_mb": round(size_bytes / (1024 * 1024), 1),
                    "size_human": _format_size(size_bytes)}
        return _check_github_update(config, creationflags=0, message=message)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return {"error": message(f"No se pudo comprobar actualizaciones: {e}",
                                 f"Could not check for updates: {e}")}


def _check_github_update(config, creationflags, message) -> dict:
    """Comprueba actualizaciones en GitHub sin descargar."""
    gh = shutil.which("gh.exe")
    if not gh:
        github_cli = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "GitHub CLI" / "gh.exe"
        gh = str(github_cli) if github_cli.is_file() else None
    if not gh:
        return {"error": message("No hay un canal de actualización configurado.",
                                 "Updates have not been set up on this computer.")}
    release = subprocess.run(
            [gh, "api", f"repos/{REPO}/releases/latest"], capture_output=True, text=True,
            encoding="utf-8", timeout=30, creationflags=creationflags,
    )
    if release.returncode:
        return {"error": message("No se pudo consultar GitHub para actualizaciones.",
                                 "Could not consult GitHub for updates.")}
    payload = json.loads(release.stdout)
    tag = payload["tag_name"]
    latest = tag.removeprefix("v")
    current = version()
    if _parts(latest) <= _parts(current):
        return {"update_available": False, "current_version": current,
                "latest_version": current}
    asset = next((item for item in payload["assets"] if item["name"] == ASSET), None)
    size_bytes = asset.get("size", 0) if asset else 0
    return {"update_available": True, "current_version": current,
            "latest_version": latest,
            "size_bytes": size_bytes,
            "size_mb": round(size_bytes / (1024 * 1024), 1),
            "size_human": _format_size(size_bytes)}


def install_update(config: Path | None = None, language: str = "es") -> dict:
    def message(spanish, english):
        return english if language == "en" else spanish

    channel = config.parent / "update-channel.json" if config else None
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        if channel and channel.is_file():
            shared = _shared_folder(channel)
            if shared is None:
                return {"error": message("No se puede abrir la carpeta de actualizaciones.",
                                         "The shared update folder is unavailable. Ask the person who installed DBLA.")}
            release = json.loads((shared / "latest.json").read_text(encoding="utf-8-sig"))
            latest = release["version"]
            if _parts(latest) <= _parts(version()):
                return {"message": message(f"DBLA ya está actualizado ({version()}).",
                                           f"DBLA is up to date ({version()}).")}
            with TemporaryDirectory(prefix="DBLA-update-") as directory:
                archive = Path(directory) / ASSET
                shutil.copyfile(shared / f"dbla-studio-{latest}-windows.zip", archive)
                _install_package(archive, release["digest"], latest, config, creationflags)
            return {"updated": True, "message": message(f"DBLA {latest} quedó instalado.",
                                                         f"DBLA {latest} is installed and will open now.")}
        return _install_github_update(config, creationflags, message)
    except (OSError, ValueError, KeyError, TypeError, StopIteration, BadZipFile, subprocess.SubprocessError):
        return {"error": message("No se pudo completar la actualización. La versión actual sigue abierta.",
                                 "The update could not finish. Your current version is still open.")}


def _install_github_update(config, creationflags, message) -> dict:
    gh = shutil.which("gh.exe")
    if not gh:
        github_cli = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "GitHub CLI" / "gh.exe"
        gh = str(github_cli) if github_cli.is_file() else None
    if not gh:
        return {"error": message("No hay un canal de actualización configurado. Pide al administrador el instalador de tu equipo.",
                                 "Updates have not been set up on this computer. Ask the person who gave you DBLA.")}
    release = subprocess.run(
            [gh, "api", f"repos/{REPO}/releases/latest"], capture_output=True, text=True,
            encoding="utf-8", timeout=30, creationflags=creationflags,
    )
    if release.returncode:
        return {"error": message("Este equipo no tiene acceso al canal de actualización.",
                                 "This computer cannot access updates. Ask the person who installed DBLA.")}
    payload = json.loads(release.stdout)
    tag = payload["tag_name"]
    latest = tag.removeprefix("v")
    if _parts(latest) <= _parts(version()):
        return {"message": message(f"DBLA ya está actualizado ({version()}).", f"DBLA is up to date ({version()}).")}
    asset = next(item for item in payload["assets"] if item["name"] == ASSET)
    with TemporaryDirectory(prefix="DBLA-update-") as directory:
        archive = Path(directory) / ASSET
        subprocess.run([gh, "release", "download", tag, "--repo", REPO, "--pattern", ASSET,
                           "--output", str(archive)], capture_output=True, check=True, timeout=600,
                           creationflags=creationflags)
        _install_package(archive, asset.get("digest"), latest, config, creationflags)
    return {"updated": True, "message": message(f"DBLA {latest} quedó instalado.",
                                                 f"DBLA {latest} is installed and will open now.")}


def _install_package(archive: Path, expected: str, latest: str, config: Path | None,
                     creationflags: int) -> None:
    with archive.open("rb") as stream:
        digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError("Package checksum mismatch")
    extracted = archive.parent / "package"
    with ZipFile(archive) as package:
        for item in package.infolist():
            if not (extracted / item.filename).resolve().is_relative_to(extracted.resolve()):
                raise ValueError("Invalid archive path")
        package.extractall(extracted)
    if (extracted / "VERSION").read_text(encoding="utf-8").strip() != latest:
        raise ValueError("Version mismatch")
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
               str(extracted / "tools" / "install.ps1"), "-PreviousProcessId", str(os.getpid())]
    if config and config.is_file():
        command.extend(["-ConfigFrom", str(config)])
    subprocess.run(command, capture_output=True, check=True, timeout=900, creationflags=creationflags)

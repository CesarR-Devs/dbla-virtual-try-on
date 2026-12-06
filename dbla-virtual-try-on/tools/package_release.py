"""Build the Windows release archive from the DBLA application only."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path, PureWindowsPath
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--runtime", type=Path, required=True, help="Archive produced by build_windows_runtime.py")
    parser.add_argument("--update-folder", type=Path, help="Trusted folder visible at the same path on the operator's PC")
    parser.add_argument("--drive-relative-path", type=PureWindowsPath,
                        help="Find the same trusted update folder on another Windows drive letter")
    args = parser.parse_args()
    target = args.archive.resolve()
    shared = args.update_folder.resolve() if args.update_folder else None
    relative = args.drive_relative_path
    if relative is not None and (shared is None or relative.anchor or ".." in relative.parts or not relative.parts):
        parser.error("--drive-relative-path needs --update-folder and a path without a drive letter")
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    with ZipFile(args.runtime) as runtime:
        if not {"python.exe", "pythonw.exe", "python313._pth", "python313.zip"} <= set(runtime.namelist()):
            parser.error("The bundled runtime is incomplete.")
    target.parent.mkdir(parents=True, exist_ok=True)
    files = [ROOT / name for name in (
        "VERSION", "README.md", "Install-DBLA.cmd", "pyproject.toml", "config/settings.example.yaml",
    )]
    for name in ("app", "web", "tools"):
        files.extend(path for path in (ROOT / name).rglob("*") if path.is_file()
                     and (path.suffix in {".py", ".html", ".js", ".css", ".ps1", ".ico"}
                          or path.name == "model-viewer-LICENSE.txt")
                     and "__pycache__" not in path.parts)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(ROOT).as_posix())
        archive.write(args.runtime, "runtime.zip", compress_type=ZIP_STORED)
        if shared:
            channel = {"folder": str(shared)}
            if relative is not None:
                channel["drive_relative_path"] = str(relative)
            archive.writestr("update-channel.json", json.dumps(channel))
    if shared:
        shared.mkdir(parents=True, exist_ok=True)
        package = shared / f"dbla-studio-{version}-windows.zip"
        token = uuid4().hex
        staging = shared / f".package-{token}"
        manifest = shared / f".manifest-{token}"
        if target != package:
            shutil.copyfile(target, staging)
            staging.replace(package)
        with package.open("rb") as stream:
            digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
        manifest.write_text(json.dumps({"version": version, "digest": digest}), encoding="utf-8")
        manifest.replace(shared / "latest.json")
    print(target)


if __name__ == "__main__":
    main()

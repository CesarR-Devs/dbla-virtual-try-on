"""Build the Windows release archive from the DBLA application only."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--update-folder", type=Path, help="Trusted folder visible at the same path on the operator's PC")
    args = parser.parse_args()
    target = args.archive.resolve()
    shared = args.update_folder.resolve() if args.update_folder else None
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    target.parent.mkdir(parents=True, exist_ok=True)
    files = [ROOT / name for name in (
        "VERSION", "README.md", "Install-DBLA.cmd", "pyproject.toml", "config/settings.example.yaml",
    )]
    for name in ("app", "web", "tools"):
        files.extend(path for path in (ROOT / name).rglob("*") if path.is_file()
                     and path.suffix in {".py", ".html", ".js", ".css", ".ps1"}
                     and "__pycache__" not in path.parts)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(ROOT).as_posix())
        if shared:
            archive.writestr("update-channel.json", json.dumps({"folder": str(shared)}))
    if shared:
        shared.mkdir(parents=True, exist_ok=True)
        package = shared / f"dbla-studio-{version}-windows.zip"
        token = uuid4().hex
        staging = shared / f".package-{token}"
        manifest = shared / f".manifest-{token}"
        if target != package:
            shutil.copyfile(target, staging)
            staging.replace(package)
        digest = "sha256:" + hashlib.sha256(package.read_bytes()).hexdigest()
        manifest.write_text(json.dumps({"version": version, "digest": digest}), encoding="utf-8")
        manifest.replace(shared / "latest.json")
    print(target)


if __name__ == "__main__":
    main()

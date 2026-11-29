"""Build the Windows release archive from the DBLA application only."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    target = parser.parse_args().archive
    target.parent.mkdir(parents=True, exist_ok=True)
    files = [ROOT / name for name in (
        "VERSION", "README.md", "Instalar-DBLA.cmd", "pyproject.toml", "config/settings.example.yaml",
    )]
    for name in ("app", "web", "tools"):
        files.extend(path for path in (ROOT / name).rglob("*") if path.is_file()
                     and path.suffix in {".py", ".html", ".js", ".css", ".ps1"}
                     and "__pycache__" not in path.parts)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(ROOT).as_posix())
    print(target)


if __name__ == "__main__":
    main()

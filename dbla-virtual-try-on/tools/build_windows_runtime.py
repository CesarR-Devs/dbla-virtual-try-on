"""Build DBLA's private Windows x64 Python runtime and packaged dependencies."""

import argparse
import hashlib
import platform
import subprocess
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
PYTHON_URL = "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip"
PYTHON_SHA256 = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    if sys.platform != "win32" or sys.version_info[:2] != (3, 13) or platform.machine().upper() != "AMD64":
        parser.error("Build with 64-bit Python 3.13 on Windows.")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    args.archive.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="DBLA-runtime-") as directory:
        staging = Path(directory)
        with urlopen(PYTHON_URL, timeout=120) as response:
            payload = response.read()
        if hashlib.sha256(payload).hexdigest() != PYTHON_SHA256:
            raise ValueError("Python runtime checksum mismatch.")
        download = staging / "python.zip"
        download.write_bytes(payload)
        runtime = staging / "runtime"
        with ZipFile(download) as bundle:
            bundle.extractall(runtime)
        (runtime / "python313._pth").write_text("python313.zip\n.\n..\npackages\nimport site\n", encoding="ascii")
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-compile",
                        "--target", str(runtime / "packages"), *project["dependencies"],
                        *project["optional-dependencies"]["chrome"]], check=True)
        subprocess.run([str(runtime / "python.exe"), "-c",
                        "import cv2, numpy, PIL, yaml, webview, keyring, playwright.sync_api"], check=True)
        with ZipFile(args.archive, "w", compression=ZIP_DEFLATED, compresslevel=5) as output:
            for path in sorted(runtime.rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    output.write(path, path.relative_to(runtime).as_posix())
    print(args.archive.resolve())


if __name__ == "__main__":
    main()

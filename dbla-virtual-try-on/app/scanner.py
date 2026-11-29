"""Turn the inbox into jobs. Folder depth decides what a job is.

    DBLA-Studio/
      <set>/                  a batch of uploads
        gown-a.jpg            a loose image -> one job, one gown
        <gown>/               a folder      -> ONE job, from all the images inside
          front.jpg  back.jpg  side.jpg
      Aprobadas/              output; never scanned

Identity is the SHA-256 of the primary image's bytes, not its path: Google Drive renames
files on re-download, and a job that changes identity when a file is renamed is a job
that gets generated twice.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from PIL import Image

from app.settings import OUTPUT_DIR_NAME, Settings

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
# Written by Windows and by Google Drive; never photographs.
IGNORED_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}
# A front view is worth more than a detail crop as the primary, and the filename is the
# only hint available before anything is segmented.
# No bare digits: "1" matched back1.jpg, IMG_0401.jpg and E2341.jpg alike.
FRONT_HINTS = ("front", "frente", "delantero")
SETTLE_SECONDS = 2.0


@dataclass
class Job:
    key: str
    primary: Path
    references: list[Path]
    kind: Literal["single", "angles"]
    sha256: str
    warnings: list[str] = field(default_factory=list)


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def ready_set(paths: list[Path], settle_seconds: float = SETTLE_SECONDS) -> set[Path]:
    """Which of these files Drive has finished writing — one wait for the whole set.

    A half-synced JPEG that reaches the pipeline wastes a generation and produces a
    result nobody can explain. Checking each file with its own sleep is correct and
    unusable: at 2 s a file, a folder of two hundred photographs spends seven minutes
    doing nothing. One snapshot, one wait, one re-check costs the same two seconds for
    the whole scan.
    """
    first = {p: _size(p) for p in paths}
    if not any(first.values()):
        return set()
    time.sleep(settle_seconds)
    return {p for p, size in first.items() if size > 0 and _size(p) == size}


def is_ready(path: Path, settle_seconds: float = SETTLE_SECONDS) -> bool:
    """One file, for callers outside a scan."""
    return path in ready_set([path], settle_seconds)


def _is_image(path: Path) -> bool:
    return (path.is_file()
            and path.suffix.lower() in IMAGE_SUFFIXES
            and path.name.lower() not in IGNORED_NAMES)


def _decodes(path: Path) -> bool:
    """Can an image decoder actually read it to the end?

    A size that stopped changing is not a finished file: an interrupted sync leaves a
    truncated JPEG that is stable on disk, and OpenCV decodes it anyway, printing a
    warning nobody reads and returning an array. One decode here is cheaper than the
    generation it would otherwise waste.
    """
    try:
        with Image.open(path) as image:
            image.load()
        return True
    except Exception:
        return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pick_primary(images: list[Path]) -> Path:
    """The view the result will follow: a front hint if there is one, else the biggest.

    The spec wants the largest gown area and the least cropping, which needs
    segmentation that does not exist at scan time. The operator can change it in one
    click, so a cheap hint is enough here.
    """
    named = [p for p in images if any(h in p.stem.lower() for h in FRONT_HINTS)]
    pool = named or images
    return max(pool, key=lambda p: p.stat().st_size)


def _job(images: list[Path], key: str, kind: str, warnings: list[str]) -> Job:
    primary = _pick_primary(images)
    ordered = [primary] + [p for p in sorted(images) if p != primary]
    return Job(key=key, primary=primary, references=ordered, kind=kind,  # type: ignore[arg-type]
               sha256=_sha256(primary), warnings=warnings)


def _looks_like_one_gown(folder: Path, images: list[Path]) -> bool:
    """A folder of a handful of images and no subfolders, sitting where a set should be.

    Judged on the structure, not on the filenames. Requiring two names to say "front"
    or "back" meant a folder of IMG_0401..0403 — three angles of one gown straight off
    a camera — produced three separate jobs with no warning at all.
    """
    return 2 <= len(images) <= 12


def scan(settings: Settings, settle_seconds: float = SETTLE_SECONDS) -> list[Job]:
    inbox = Path(settings.inbox)
    if not inbox.is_dir():
        return []

    # Every candidate in the tree, settled in one wait rather than one wait each.
    out = OUTPUT_DIR_NAME.casefold()
    configured_output = settings.output.resolve()
    candidates = [p for p in inbox.rglob("*")
                  if _is_image(p)
                  and not p.resolve().is_relative_to(configured_output)
                  and out not in {part.casefold() for part in p.relative_to(inbox).parts}]
    ready = {p for p in ready_set(candidates, settle_seconds) if _decodes(p)}

    jobs: list[Job] = []
    for entry in sorted(inbox.iterdir()):
        if entry.name.casefold() == OUTPUT_DIR_NAME.casefold():
            continue
        if _is_image(entry):
            if entry in ready:
                jobs.append(_job([entry], entry.name, "single",
                                 ["This image is not inside a set folder."]))
            continue
        if not entry.is_dir():
            continue
        jobs.extend(_scan_set(entry, inbox, ready))
    return jobs


def _scan_set(set_dir: Path, inbox: Path, ready: set[Path]) -> list[Job]:
    jobs: list[Job] = []
    loose = [p for p in sorted(set_dir.iterdir()) if _is_image(p) and p in ready]
    subfolders = [p for p in sorted(set_dir.iterdir()) if p.is_dir()]

    # A folder of images sitting at depth 1 is ambiguous: depth says "set", but the
    # images may be one gown's angles. Flag it rather than guess, because guessing wrong
    # turns one gown into several jobs or several gowns into one.
    ambiguous = _looks_like_one_gown(set_dir, loose) and not subfolders
    warn_set = (["This folder is at the top level. If these are angles of one gown, "
                 "it should sit inside a set folder."] if ambiguous else [])

    for image in loose:
        jobs.append(_job([image], f"{set_dir.name}/{image.name}", "single", list(warn_set)))

    for gown in subfolders:
        all_images = [p for p in sorted(gown.rglob("*")) if _is_image(p)]
        images = [p for p in all_images if p in ready]
        if not images:
            continue
        deeper = [p for p in images if p.parent != gown]
        warnings = []
        missing = [p.name for p in all_images if p not in ready]
        if missing:
            # Several angles are the best fidelity lever in the design. One that is
            # still syncing must not disappear from the job in silence: the lock sheet
            # would record as unknown a view that was in fact uploaded.
            warnings.append(
                f"{len(missing)} angle(s) are not readable yet ({', '.join(missing)}); "
                f"this gown is incomplete until they finish syncing.")
        if deeper:
            warnings.append(
                f"{len(deeper)} image(s) are nested deeper than set/gown; that layout "
                f"has no defined meaning.")
        key = f"{set_dir.relative_to(inbox).as_posix()}/{gown.name}"
        jobs.append(_job(images, key, "angles", warnings))
    return jobs

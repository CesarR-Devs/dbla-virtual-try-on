"""Copy an approved image into the folder the team pulls from.

`Aprobadas` sits inside the read-only input folder, which is the one exception to that
rule and the reason the scanner skips it by name. Without that guard every delivered
image comes back round as new input on the next scan and is generated again.

Only an APPROVED job is delivered. The state machine already refuses to reach APPROVED
without passing through NEEDS_REVIEW, so this function is the second place the same
idea is enforced: nothing reaches the team that a person has not looked at.
"""
from __future__ import annotations

import shutil
from pathlib import Path, PurePosixPath

from app.settings import Settings
from app.store import State, Store


def delivered_name(key: str, suffix: str) -> str:
    """`set/E2343` -> `set__E2343.png`, so the team can match an image to a gown.

    The suffix is stripped from the last path segment only. Stripping at the last dot
    in the whole flattened key turned `Set 11.6.25/E2343` and `Set 11.6.25/E9999` into
    the same filename, and the team publishes what it finds in this folder: that is one
    gown's photograph on another gown's product page. Set names with dates in them are
    ordinary here.
    """
    parts = PurePosixPath(key.replace("\\", "/")).parts
    stem = PurePosixPath(parts[-1]).stem if "." in parts[-1] else parts[-1]
    return "__".join([*parts[:-1], stem]) + suffix


def deliver(key: str, image: Path | str, settings: Settings, store: Store) -> Path:
    row = store.get(key)
    if row is None:
        raise KeyError(key)
    if row.state is not State.APPROVED:
        raise ValueError(
            f"{key} is {row.state.value}; only an APPROVED job is delivered, because "
            f"the team pulls from this folder and publishes what it finds.")

    image = Path(image)
    relative = PurePosixPath(key.replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Invalid catalog path")
    folder = relative if row.kind == "angles" else relative.parent
    target = settings.output.joinpath(*folder.parts, delivered_name(key, image.suffix))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        destination = target.open("xb")
    except FileExistsError:
        raise FileExistsError(
            f"{target} already exists. Delivering over it would replace a photograph "
            f"the team may already have published; move or rename it first.") from None
    try:
        with destination, image.open("rb") as source:
            shutil.copyfileobj(source, destination)
        shutil.copystat(image, target)
        store.set_state(key, State.DELIVERED, str(target))
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target

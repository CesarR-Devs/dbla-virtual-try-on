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
from pathlib import Path

from app.settings import Settings
from app.store import State, Store


def delivered_name(key: str, suffix: str) -> str:
    """`set/E2343` -> `set__E2343.png`, so the team can match an image to a gown."""
    return key.replace("/", "__").replace("\\", "__").rsplit(".", 1)[0] + suffix


def deliver(key: str, image: Path | str, settings: Settings, store: Store) -> Path:
    row = store.get(key)
    if row is None:
        raise KeyError(key)
    if row.state is not State.APPROVED:
        raise ValueError(
            f"{key} is {row.state.value}; only an APPROVED job is delivered, because "
            f"the team pulls from this folder and publishes what it finds.")

    image = Path(image)
    settings.output.mkdir(parents=True, exist_ok=True)
    target = settings.output / delivered_name(row.key, image.suffix)
    shutil.copy2(image, target)
    store.set_state(key, State.DELIVERED, str(target))
    return target

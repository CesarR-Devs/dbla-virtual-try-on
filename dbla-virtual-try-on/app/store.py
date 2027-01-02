"""What has been done to each photograph, and what may be done next.

Keyed by the SHA-256 of the image, not its path, so a file Drive renames stays the same
job. One rule is enforced here and nowhere else: APPROVED is reachable only from
NEEDS_REVIEW, because the whole design rests on a person having looked.
"""
from __future__ import annotations

import sqlite3
import json
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from app.scanner import Job


class State(str, Enum):
    NEW = "NEW"
    CLEANED = "CLEANED"
    LOCKED = "LOCKED"
    GENERATED = "GENERATED"
    CHECKED = "CHECKED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    APPROVED = "APPROVED"
    DELIVERED = "DELIVERED"
    NEEDS_PHOTO = "NEEDS_PHOTO"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class Row:
    sha256: str
    key: str
    primary: str
    kind: str
    state: State
    note: str


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    sha256  TEXT PRIMARY KEY,
    key     TEXT NOT NULL,
    primary_path TEXT NOT NULL,
    kind    TEXT NOT NULL,
    state   TEXT NOT NULL,
    note    TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS paths (
    sha256 TEXT NOT NULL,
    key    TEXT NOT NULL,
    PRIMARY KEY (sha256, key)
);
CREATE TABLE IF NOT EXISTS history (
    sha256 TEXT NOT NULL,
    state  TEXT NOT NULL,
    note   TEXT NOT NULL DEFAULT '',
    at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS crop_choices (
    sha256 TEXT PRIMARY KEY,
    choice TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS result_angles (
    sha256 TEXT NOT NULL,
    result TEXT NOT NULL,
    angle TEXT NOT NULL,
    PRIMARY KEY (sha256, result)
);
CREATE TABLE IF NOT EXISTS catalog_angle_series (
    key TEXT PRIMARY KEY,
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_selections (
    key TEXT PRIMARY KEY,
    photo TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_framing (
    photo TEXT PRIMARY KEY,
    shot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_visual_references (
    key TEXT PRIMARY KEY,
    photo TEXT NOT NULL
);
"""


class Store:
    def __init__(self, db: Path) -> None:
        self.db = Path(db)
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as conn, conn:
            conn.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        return conn

    def upsert(self, job: Job) -> str:
        """Record the job, or update the path of one already known by its bytes."""
        self.upsert_many((job,))
        return job.sha256

    def upsert_many(self, jobs: Iterable[Job]) -> None:
        with closing(self._conn()) as conn, conn:
            for job in jobs:
                inserted = conn.execute(
                    "INSERT INTO jobs (sha256, key, primary_path, kind, state) "
                    "VALUES (?, ?, ?, ?, ?) ON CONFLICT(sha256) DO NOTHING",
                    (job.sha256, job.key, str(job.primary), job.kind, State.NEW.value)).rowcount
                if inserted:
                    conn.execute("INSERT INTO history (sha256, state, note, at) VALUES (?,?,?,?)",
                                 (job.sha256, State.NEW.value, "", _now()))
                else:
                    conn.execute("UPDATE jobs SET key = ?, primary_path = ? WHERE sha256 = ?",
                                 (job.key, str(job.primary), job.sha256))
                conn.execute("INSERT OR IGNORE INTO paths (sha256, key) VALUES (?, ?)", (job.sha256, job.key))

    def set_state(self, key: str, state: State, note: str = "", *,
                  source_angle: Path | None = None) -> None:
        row = self.get(key)
        if row is None:
            raise KeyError(key)
        if state is State.APPROVED and row.state is not State.NEEDS_REVIEW:
            raise ValueError(
                f"{key} is {row.state.value}; APPROVED is reachable only from "
                f"NEEDS_REVIEW, because approval means a person looked at it.")
        with closing(self._conn()) as conn, conn:
            conn.execute("UPDATE jobs SET state = ?, note = ? WHERE sha256 = ?",
                         (state.value, note, row.sha256))
            conn.execute("INSERT INTO history (sha256, state, note, at) VALUES (?,?,?,?)",
                         (row.sha256, state.value, note, _now()))
            if state is State.GENERATED and source_angle is not None:
                conn.execute("INSERT OR REPLACE INTO result_angles VALUES (?, ?, ?)",
                             (row.sha256, note, str(source_angle)))

    def result_angle(self, sha256: str, result: str) -> Path | None:
        with closing(self._conn()) as conn, conn:
            row = conn.execute("SELECT angle FROM result_angles WHERE sha256 = ? AND result = ?",
                               (sha256, result)).fetchone()
            return Path(row["angle"]) if row else None

    def save_catalog_series(self, key: str, record: dict) -> None:
        with closing(self._conn()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO catalog_angle_series VALUES (?, ?)",
                         (key, json.dumps(record, ensure_ascii=False)))

    def catalog_series_record(self, key: str) -> dict | None:
        with closing(self._conn()) as conn, conn:
            row = conn.execute("SELECT record FROM catalog_angle_series WHERE key = ?", (key,)).fetchone()
        return json.loads(row["record"]) if row else None

    def select_catalog_photo(self, key: str, photo: Path) -> None:
        with closing(self._conn()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO catalog_selections VALUES (?, ?)", (key, str(photo)))

    def catalog_photo(self, key: str) -> Path | None:
        with closing(self._conn()) as conn, conn:
            row = conn.execute("SELECT photo FROM catalog_selections WHERE key = ?", (key,)).fetchone()
        return Path(row["photo"]) if row else None

    def set_visual_reference(self, key: str, photo: Path) -> None:
        """Guarda la foto de referencia visual maestra para un set específico."""
        with closing(self._conn()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO catalog_visual_references VALUES (?, ?)",
                         (key, str(photo)))

    def get_visual_reference(self, key: str) -> Path | None:
        """Obtiene la foto de referencia visual maestra guardada para un set."""
        with closing(self._conn()) as conn, conn:
            row = conn.execute("SELECT photo FROM catalog_visual_references WHERE key = ?", (key,)).fetchone()
        return Path(row["photo"]) if row else None

    def clear_visual_reference(self, key: str) -> None:
        """Elimina la referencia visual maestra de un set."""
        with closing(self._conn()) as conn, conn:
            conn.execute("DELETE FROM catalog_visual_references WHERE key = ?", (key,))

    def get(self, key: str) -> Row | None:
        """By current key, by sha, or by any path these bytes have ever had.

        Two files with identical bytes are one job — that is what identity by content
        means — but both names have to keep resolving. Drive produces duplicates, and
        a job that vanishes because another copy was scanned later is a job the
        operator cannot open.
        """
        with closing(self._conn()) as conn, conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE key = ? OR sha256 = ?", (key, key)).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT j.* FROM jobs j JOIN paths p ON p.sha256 = j.sha256 "
                    "WHERE p.key = ?", (key,)).fetchone()
        return _row(row) if row else None

    def all(self) -> list[Row]:
        with closing(self._conn()) as conn, conn:
            return [_row(r) for r in conn.execute("SELECT * FROM jobs ORDER BY key")]

    def crop_choice(self, sha256: str) -> str | None:
        with closing(self._conn()) as conn, conn:
            row = conn.execute("SELECT choice FROM crop_choices WHERE sha256 = ?",
                               (sha256,)).fetchone()
        return row["choice"] if row else None

    def catalog_shot(self, photo: str) -> str:
        with closing(self._conn()) as conn:
            row = conn.execute("SELECT shot FROM catalog_framing WHERE photo = ?", (photo,)).fetchone()
            return row["shot"] if row else ""

    def save_catalog_shot(self, photo: str, shot: str) -> None:
        with closing(self._conn()) as conn, conn:
            if shot:
                conn.execute("INSERT OR REPLACE INTO catalog_framing VALUES (?, ?)", (photo, shot))
            else:
                conn.execute("DELETE FROM catalog_framing WHERE photo = ?", (photo,))

    def save_crop_choice(self, sha256: str, choice: str) -> None:
        with closing(self._conn()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO crop_choices VALUES (?, ?)",
                         (sha256, choice))

    def attach_result(self, key: str, image: Path) -> None:
        """Records a generated/imported image path for a job."""
        row = self.get(key)
        if row is None:
            raise KeyError(key)
        with closing(self._conn()) as conn, conn:
            conn.execute("UPDATE jobs SET note = ? WHERE sha256 = ?",
                         (str(image), row.sha256))
            conn.execute("INSERT INTO history (sha256, state, note, at) VALUES (?,?,?,?)",
                         (row.sha256, State.GENERATED.value, str(image), _now()))

    def result_path(self, key: str) -> str | None:
        """Returns the stored result image path for a job, if any."""
        row = self.get(key)
        if row is None:
            return None
        with closing(self._conn()) as conn, conn:
            for state, note, _ in conn.execute(
                "SELECT state, note, at FROM history WHERE sha256 = ? ORDER BY rowid DESC",
                (row.sha256,)):
                if state in {State.GENERATED.value, State.DELIVERED.value} and note:
                    path = Path(note)
                    if path.is_file():
                        return str(path)
        return None

    def history(self, key: str) -> list[tuple[State, str, str]]:
        row = self.get(key)
        if row is None:
            return []
        with closing(self._conn()) as conn, conn:
            return [(State(r["state"]), r["note"], r["at"]) for r in conn.execute(
                "SELECT * FROM history WHERE sha256 = ? ORDER BY rowid", (row.sha256,))]

    def reset_state(self, key: str) -> None:
        """Resetea un trabajo al estado NEW como si nunca se hubiera procesado.

        Limpia: estado, historial, crop_choices, result_angles, catalog_selections,
        y la nota de resultado adjunta. Se usa para desbloquear un set que quedó
        en limbo tras un proceso fallido y permitir volver a trabajarlo.
        """
        row = self.get(key)
        if row is None:
            raise KeyError(key)
        with closing(self._conn()) as conn, conn:
            conn.execute("UPDATE jobs SET state = ?, note = '' WHERE sha256 = ?",
                         (State.NEW.value, row.sha256))
            conn.execute("DELETE FROM history WHERE sha256 = ?", (row.sha256,))
            conn.execute("DELETE FROM crop_choices WHERE sha256 = ?", (row.sha256,))
            conn.execute("DELETE FROM result_angles WHERE sha256 = ?", (row.sha256,))
            conn.execute("DELETE FROM catalog_selections WHERE key = ?", (key,))
            conn.execute("DELETE FROM catalog_angle_series WHERE key = ?", (key,))
            conn.execute("INSERT INTO history (sha256, state, note, at) VALUES (?,?,?,?)",
                         (row.sha256, State.NEW.value, "Reset para reprocesar (set desbloqueado)", _now()))


def _row(r: sqlite3.Row) -> Row:
    return Row(sha256=r["sha256"], key=r["key"], primary=r["primary_path"],
               kind=r["kind"], state=State(r["state"]), note=r["note"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

"""Servicio de ingesta: escaneo de inbox, registro SQLite, gestión de jobs."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from app.scanner import IMAGE_SUFFIXES, Job, scan
from app.store import State, Store
from app.settings import Settings


class IngestionService:
    """Escanea el inbox, registra jobs en SQLite y gestiona su ciclo de vida básico."""

    def __init__(self, settings: Settings, store: Store | None = None):
        self.settings = settings
        self.store = store or Store(settings.db)
        self._jobs: Dict[str, Job] = {}

    def scan_inbox(self) -> Dict[str, Job]:
        """Escanea el inbox y actualiza el registro de jobs."""
        jobs = {job.key: job for job in scan(self.settings)}
        self.store.upsert_many(jobs.values())
        self._jobs = jobs
        return jobs

    def rescan(self) -> Dict[str, Job]:
        """Fuerza un re-escaneo del inbox."""
        if not self.settings.inbox.is_dir():
            raise FileNotFoundError(f"Inbox no disponible: {self.settings.inbox}")
        return self.scan_inbox()

    def list_jobs(self) -> List[Dict]:
        """Lista todos los jobs con su estado actual."""
        rows = {r.sha256: r for r in self.store.all()}
        return [
            {
                "key": key,
                "kind": job.kind,
                "state": rows[job.sha256].state.value,
                "warnings": job.warnings,
                "primary": str(job.primary),
                "result": self._result_path(key),
            }
            for key, job in sorted(self._jobs.items())
        ]

    def get_job(self, key: str) -> Job | None:
        """Obtiene un job por su clave."""
        return self._jobs.get(key)

    def get_job_state(self, key: str) -> State | None:
        """Obtiene el estado actual de un job."""
        row = self.store.get(key)
        return row.state if row else None

    def set_job_state(self, key: str, state: State, reason: str = "") -> bool:
        """Cambia el estado de un job."""
        row = self.store.get(key)
        if row is None:
            return False
        self.store.set_state(key, state, reason)
        return True

    def save_crop_choice(self, key: str, choice: str) -> bool:
        """Guarda la elección de recorte para un job."""
        job = self._jobs.get(key)
        if job is None:
            return False
        from app.locksheet import CROP_CHOICES
        if choice not in CROP_CHOICES:
            return False
        self.store.save_crop_choice(job.sha256, choice)
        return True

    def _result_path(self, key: str) -> str | None:
        """Ruta del resultado generado para un job."""
        result = self.store.result_path(key)
        return result
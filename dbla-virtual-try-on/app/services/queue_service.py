"""Cola de generación en background.

Permite apilar varios trabajos de vestido y procesarlos secuencialmente
sin que el operador tenga que estar presente entre cada uno. Cada trabajo
se genera con su propio motor y configuración, y el resultado se deja listo
para revisión (estado CHECKED) sin pasar por aprobación automática.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.generators import AdapterFactory, GenResult
from app.settings import Settings
from app.store import State, Store

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class QueueItem:
    """Un trabajo en la cola."""
    key: str
    engine: str
    scene: str
    created_at: str
    status: str = "pending"  # pending | running | done | failed
    result_path: Optional[str] = None
    error: Optional[str] = None


class QueueService:
    """Gestiona una cola de generación de trabajos."""

    def __init__(self, settings: Settings, store: Store, adapter_factory: AdapterFactory):
        self.settings = settings
        self.store = store
        self.adapter_factory = adapter_factory
        self._queue_file = settings.work / "queue.json"
        self._queue: list[QueueItem] = []
        self._running = False
        self._current: Optional[QueueItem] = None
        self._load()

    # --- Persistencia ---

    def _load(self) -> None:
        if self._queue_file.is_file():
            try:
                data = json.loads(self._queue_file.read_text(encoding="utf-8"))
                self._queue = [QueueItem(**item) for item in data.get("items", [])]
            except (OSError, ValueError, TypeError):
                self._queue = []
        else:
            self._queue = []

    def _save(self) -> None:
        self._queue_file.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "items": [
                {
                    "key": item.key,
                    "engine": item.engine,
                    "scene": item.scene,
                    "created_at": item.created_at,
                    "status": item.status,
                    "result_path": item.result_path,
                    "error": item.error,
                }
                for item in self._queue
            ]
        }
        self._queue_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- API pública ---

    def add(self, key: str, engine: str, scene: str) -> dict:
        """Añade un trabajo a la cola."""
        # Evitar duplicados pendientes
        if any(item.key == key and item.status == "pending" for item in self._queue):
            return {"error": f"{key} ya está en la cola."}

        item = QueueItem(
            key=key,
            engine=engine,
            scene=scene,
            created_at=datetime.now().isoformat(timespec="seconds"),
        )
        self._queue.append(item)
        self._save()
        return {"queued": True, "position": len(self._queue), "key": key}

    def list(self) -> list[dict]:
        """Devuelve la cola completa."""
        return [
            {
                "key": item.key,
                "engine": item.engine,
                "scene": item.scene,
                "created_at": item.created_at,
                "status": item.status,
                "result_path": item.result_path,
                "error": item.error,
            }
            for item in self._queue
        ]

    def remove(self, key: str) -> dict:
        """Elimina un trabajo pendiente de la cola."""
        before = len(self._queue)
        self._queue = [item for item in self._queue if not (item.key == key and item.status == "pending")]
        if len(self._queue) < before:
            self._save()
            return {"removed": True}
        return {"error": "No se encontró el trabajo pendiente o ya se está procesando."}

    def clear(self) -> dict:
        """Elimina todos los trabajos pendientes."""
        self._queue = [item for item in self._queue if item.status != "pending"]
        self._save()
        return {"cleared": True}

    def status(self) -> dict:
        """Estado actual de la cola."""
        pending = [i for i in self._queue if i.status == "pending"]
        running = [i for i in self._queue if i.status == "running"]
        done = [i for i in self._queue if i.status == "done"]
        failed = [i for i in self._queue if i.status == "failed"]
        return {
            "total": len(self._queue),
            "pending": len(pending),
            "running": len(running),
            "done": len(done),
            "failed": len(failed),
            "current": self._current.key if self._current else None,
        }

    # --- Procesamiento ---

    async def process_next(self) -> dict:
        """Procesa el siguiente trabajo pendiente. Llámalo en bucle o desde un timer."""
        if self._running:
            return {"error": "Ya hay un trabajo en proceso."}

        pending = [i for i in self._queue if i.status == "pending"]
        if not pending:
            return {"empty": True}

        item = pending[0]
        item.status = "running"
        self._current = item
        self._running = True
        self._save()

        try:
            from app.window import Api  # import diferido para evitar circular
            # Necesitamos acceso a la tienda y a la generación. Usamos la tienda directa.
            job_row = self.store.get(item.key)
            if job_row is None:
                item.status = "failed"
                item.error = "Trabajo no encontrado en la tienda."
                self._save()
                self._running = False
                self._current = None
                return {"error": item.error}

            # Preparar referencias (usar la imagen limpia si existe)
            from pathlib import Path
            from app.services.cleanup_service import CleanupService
            cleanup = CleanupService(self.settings, self.store)
            cleaned = cleanup.get_cleaned_path(item.key)
            override = Path(cleaned) if cleaned else None

            # Crear el adaptador
            adapter = self.adapter_factory.create_sync(item.engine)

            # Staging manual
            staging = self.settings.work / "queue-staging" / item.key.replace("/", "__")
            staging.mkdir(parents=True, exist_ok=True)
            (staging / "references").mkdir(exist_ok=True)

            # Copiar referencias
            from app.scanner import scan
            jobs = {j.key: j for j in scan(self.settings)}
            job = jobs.get(item.key)
            if job is None:
                item.status = "failed"
                item.error = "Trabajo no encontrado en el escaneo."
                self._save()
                self._running = False
                self._current = None
                return {"error": item.error}

            refs = [override] + [r for r in job.references if r != override] if override else job.references
            for index, ref in enumerate(refs, start=1):
                target = staging / "references" / f"{index:03d}{ref.suffix}"
                target.write_bytes(ref.read_bytes())

            # Prompt
            from app.locksheet import LockSheet, load as load_sheet
            from app.prompt import build as build_prompt_text
            sheet_path = self.settings.work / "locksheets" / f"{item.key}.locksheet.json"
            sheet = load_sheet(sheet_path) if sheet_path.is_file() else None
            if sheet is None:
                from app.dress_reference import preferred_angle
                view_name = job.references[0].name if job.references else "front"
                sheet = LockSheet(
                    sku=item.key.rsplit("/", 1)[-1].rsplit(".", 1)[0],
                    view=view_name,
                    silhouette="not described yet - keep exactly as photographed",
                    neckline="not described yet - keep exactly as photographed",
                    straps="not described yet - keep exactly as photographed",
                    lace="not described yet - keep exactly as photographed",
                    train="not described yet - keep exactly as photographed",
                    finish="not described yet - keep exactly as photographed",
                    colour_hex="as photographed",
                    key_features=[],
                    unknowns=["anything the references do not show"],
                    written_at="",
                    written_from=[p.name for p in job.references],
                )
            prompt = build_prompt_text(
                job=job,
                sheet=sheet,
                scene=item.scene,
                source_is_cut=False,
            )
            (staging / "prompt.txt").write_text(prompt, encoding="utf-8")

            # Generar
            out = staging / f"resultado-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png"
            references = [staging / "references" / p.name for p in sorted((staging / "references").iterdir())]
            result = adapter.generate(prompt, references, out)

            if result.ok:
                item.status = "done"
                item.result_path = str(result.image)
                self.store.attach_result(item.key, result.image)
                self.store.set_state(item.key, State.CHECKED, "Generado por cola automática.")
                log.info(f"Cola: {item.key} generado en {result.image}")
            else:
                item.status = "failed"
                item.error = result.error or "Error desconocido."
                log.warning(f"Cola: {item.key} falló: {item.error}")

        except Exception as exc:  # noqa: BLE001
            item.status = "failed"
            item.error = str(exc)
            log.exception(f"Cola: error procesando {item.key}")
        finally:
            item.status = item.status  # asegurar que se guarde
            self._save()
            self._running = False
            self._current = None

        return {
            "key": item.key,
            "status": item.status,
            "result_path": item.result_path,
            "error": item.error,
        }

    async def process_all(self, max_items: int = 10) -> dict:
        """Procesa hasta max_items trabajos pendientes secuencialmente."""
        results = []
        for _ in range(max_items):
            result = await self.process_next()
            results.append(result)
            if result.get("empty"):
                break
        return {"processed": len(results), "results": results}
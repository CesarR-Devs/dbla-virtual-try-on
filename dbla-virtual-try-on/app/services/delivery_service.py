"""Servicio de entrega: aprobación, rechazo, copia a Aprobadas."""
from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Dict

from app.deliver import deliver, delivery_matches_key
from app.store import State, Store
from app.settings import Settings


class DeliveryService:
    """Gestiona la aprobación, rechazo y entrega de resultados."""

    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store
        self._delivery_lock = Lock()

    def _latest_result(self, key: str) -> str | None:
        """The image the operator reviewed: the latest result, never an older one."""
        for state, note, _ in reversed(self.store.history(key)):
            if state in {State.GENERATED, State.DELIVERED}:
                return note if note and Path(note).is_file() else None
        return None

    def approve(self, key: str) -> Dict:
        """Aprueba un resultado y lo entrega a la carpeta Aprobadas."""
        with self._delivery_lock:
            return self._approve_and_deliver(key)

    def _approve_and_deliver(self, key: str) -> Dict:
        result = self._latest_result(key)
        if not result:
            return {"error": f"{key} has no result to approve"}

        try:
            row = self.store.get(key)
            if row is None:
                return {"error": f"{key} no existe en la base de datos"}

            if row.state is not State.APPROVED:
                self.store.set_state(key, State.APPROVED)

            target = deliver(key, result, self.settings, self.store)
        except (ValueError, KeyError, OSError) as error:
            return {"error": str(error)}

        return {"key": key, "state": State.DELIVERED.value, "delivered": str(target)}

    def reject(self, key: str, reasons: list[str]) -> Dict:
        """Rechaza un resultado en revisión."""
        row = self.store.get(key)
        if row is None or row.state is not State.NEEDS_REVIEW:
            return {"error": "Solo se puede rechazar un resultado en revisión."}

        self.store.set_state(key, State.FAILED, "; ".join(reasons))
        return {"key": key, "state": State.FAILED.value, "reasons": reasons}

    def retry_delivery(self, key: str) -> Dict:
        """Reintenta la entrega de un resultado ya aprobado pero no entregado."""
        row = self.store.get(key)
        if row is None or row.state not in (State.APPROVED, State.DELIVERED):
            return {"error": "Solo se puede reintentar entrega en estado aprobado o por entregar."}

        with self._delivery_lock:
            return self._approve_and_deliver(key)

    def get_delivery_status(self, key: str) -> Dict:
        """Obtiene el estado de entrega de un job."""
        row = self.store.get(key)
        if row is None:
            return {"error": f"{key} no existe"}

        result = self._latest_result(key)

        return {
            "key": key,
            "state": row.state.value,
            "has_result": result is not None,
            "result_path": result,
            "delivered_path": row.delivered_path if hasattr(row, "delivered_path") else None,
        }
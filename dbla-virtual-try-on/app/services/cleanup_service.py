"""Servicio de limpieza con OpenCV: máscara editable para aislar el vestido sobre gris."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.cleanup import GREY, isolate_on_grey
from app.settings import Settings
from app.store import State, Store


class CleanupService:
    """Gestiona máscaras de limpieza por trabajo: máscara editable, previsualización y aceptación."""

    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store
        self._masks: Dict[str, np.ndarray] = {}  # key -> máscara booleana (True = sujeto)
        self._original: Dict[str, Path] = {}      # key -> ruta de la imagen original
        self._cleaned: Dict[str, Path] = {}       # key -> ruta de la imagen limpia aceptada

    # --- Inicialización ---

    def start_cleanup(self, key: str) -> Dict:
        """Genera la máscara inicial para un trabajo y devuelve información de previsualización."""
        job = self._get_job(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}

        original = job.primary
        if not original.is_file():
            return {"error": f"Imagen original no encontrada: {original}"}

        image = cv2.imread(str(original))
        if image is None:
            return {"error": f"No se pudo leer la imagen: {original}"}

        from app.vision import foreground_mask
        mask = foreground_mask(image)

        # Aplicar banda de borde (mismo criterio que isolate_on_grey)
        band = max(1, int(min(image.shape[:2]) * 0.045))
        mask[:band] = True
        mask[-band:] = True
        mask[:, :band] = True
        mask[:, -band:] = True

        self._masks[key] = mask
        self._original[key] = original

        preview_path = self._render_preview(key)
        return {
            "key": key,
            "preview": preview_path,
            "size": {"w": int(image.shape[1]), "h": int(image.shape[0])},
            "masked_pixels": int(mask.sum()),
        }

    def _get_job(self, key: str):
        from app.scanner import scan
        jobs = {job.key: job for job in scan(self.settings)}
        return jobs.get(key)

    def _render_preview(self, key: str) -> str:
        """Renderiza la imagen con la máscara aplicada y devuelve ruta del preview."""
        if key not in self._masks or key not in self._original:
            return ""

        image = cv2.imread(str(self._original[key]))
        mask = self._masks[key]

        out = np.full_like(image, GREY)
        out[mask] = image[mask]

        preview_dir = self.settings.work / "cleanup-previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        preview_path = preview_dir / f"{key.replace('/', '__')}.png"

        cv2.imwrite(str(preview_path), out)
        return str(preview_path)

    # --- Edición de máscara ---

    def apply_stroke(self, key: str, points: List[Tuple[int, int]], mode: str,
                     brush_size: int) -> Dict:
        """Aplica un trazo de pincel o borrador a la máscara.

        mode: "add" (pincel: marcar como sujeto) o "subtract" (borrador: marcar como fondo).
        points: lista de (x, y) en coordenadas de la imagen original.
        brush_size: diámetro en píxeles.
        """
        if key not in self._masks:
            return {"error": "No hay máscara inicializada para este trabajo."}

        mask = self._masks[key]
        h, w = mask.shape
        radius = max(1, int(brush_size // 2))

        for x, y in points:
            if not (0 <= x < w and 0 <= y < h):
                continue
            y0, y1 = max(0, y - radius), min(h, y + radius + 1)
            x0, x1 = max(0, x - radius), min(w, x + radius + 1)
            yy, xx = np.ogrid[y0:y1, x0:x1]
            dist = np.sqrt((xx - x) ** 2 + (yy - y) ** 2)
            if mode == "add":
                mask[y0:y1, x0:x1] |= dist <= radius
            elif mode == "subtract":
                mask[y0:y1, x0:x1] &= dist > radius

        preview_path = self._render_preview(key)
        return {"key": key, "preview": preview_path, "masked_pixels": int(mask.sum())}

    def reset_cleanup(self, key: str) -> Dict:
        """Restablece la máscara a su estado inicial (regenera desde foreground_mask)."""
        if key not in self._original:
            return {"error": "No hay imagen original para restablecer."}

        image = cv2.imread(str(self._original[key]))
        if image is None:
            return {"error": f"No se pudo leer la imagen original: {self._original[key]}"}

        from app.vision import foreground_mask
        mask = foreground_mask(image)
        band = max(1, int(min(image.shape[:2]) * 0.045))
        mask[:band] = True
        mask[-band:] = True
        mask[:, :band] = True
        mask[:, -band:] = True

        self._masks[key] = mask
        preview_path = self._render_preview(key)
        return {"key": key, "preview": preview_path, "masked_pixels": int(mask.sum())}

    # --- Aceptación ---

    def accept_cleanup(self, key: str) -> Dict:
        """Guarda la imagen limpia como imagen de trabajo y marca el trabajo como limpiado."""
        if key not in self._masks or key not in self._original:
            return {"error": "No hay máscara para aceptar."}

        job = self._get_job(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}

        image = cv2.imread(str(self._original[key]))
        mask = self._masks[key]

        out = np.full_like(image, GREY)
        out[mask] = image[mask]

        cleaned_dir = self.settings.work / "cleaned"
        cleaned_dir.mkdir(parents=True, exist_ok=True)
        cleaned_path = cleaned_dir / f"{key.replace('/', '__')}.png"

        if not cv2.imwrite(str(cleaned_path), out):
            return {"error": f"No se pudo guardar la imagen limpia: {cleaned_path}"}

        self._cleaned[key] = cleaned_path

        # Actualizar estado en la tienda
        row = self.store.get(key)
        if row is not None:
            self.store.set_state(key, State.CLEANED, str(cleaned_path))

        return {
            "key": key,
            "cleaned": str(cleaned_path),
            "state": State.CLEANED.value,
        }

    def get_cleaned_path(self, key: str) -> Optional[str]:
        """Devuelve la ruta de la imagen limpia si existe."""
        return self._cleaned.get(key)

    def has_cleanup(self, key: str) -> bool:
        """Indica si el trabajo tiene una máscara inicializada."""
        return key in self._masks

    def get_mask_stats(self, key: str) -> Dict:
        """Devuelve estadísticas de la máscara actual."""
        if key not in self._masks:
            return {"masked_pixels": 0, "total_pixels": 0, "coverage": 0.0}
        mask = self._masks[key]
        total = mask.size
        masked = int(mask.sum())
        return {
            "masked_pixels": masked,
            "total_pixels": int(total),
            "coverage": round(masked / total, 4) if total > 0 else 0.0,
        }
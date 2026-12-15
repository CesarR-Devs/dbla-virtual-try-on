"""Servicio de previsualización: wraps DressViews y añade funcionalidad de catálogo."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from app.dress_views import DressViews
from app.dress_reference import scan_angles, build_prompt as build_reference_prompt
from app.settings import Settings
from app.store import Store


class PreviewService:
    """Proporciona previsualizaciones de imágenes, resultados y referencias."""

    def __init__(self, settings: Settings, store: Store | None = None):
        self.settings = settings
        self.store = store
        self._views = DressViews(settings.work / "dress-views")
        self._catalog_backgrounds: Dict[str, Path] = {}
        self._catalog_use_library: set[str] = set()
        self._reference_folder: Optional[Path] = None
        self._reference_metadata: Dict = {}

    # --- Previsualización básica ---

    def preview(self, key: str) -> Dict:
        """Previsualización principal de un job (original + resultado)."""
        result = self.store.result_path(key) if self.store else None

        return {
            "key": key,
            "original": None,
            "result": result,
        }

    def preview_catalog_angle(self, key: str, angle: str) -> Dict:
        """Previsualiza un ángulo específico del catálogo."""
        views = DressViews(self.settings.work / "dress-views")
        img = views.catalog_angle_path(key, angle)
        return {"key": key, "angle": angle, "image": str(img) if img else None}

    def preview_catalog_background(self, key: str) -> Dict:
        """Previsualiza el fondo seleccionado para el catálogo."""
        bg = self._catalog_backgrounds.get(key)
        return {"key": key, "background": str(bg) if bg else None}

    def preview_catalog_library(self, key: str) -> Dict:
        """Lista referencias guardadas disponibles para el vestido."""
        lib = self._views.catalog_library(key)
        return {"key": key, "library": [str(p) for p in lib]}

    # --- Selección de ángulo y fondo (Catálogo) ---

    def choose_catalog_angle(self, key: str, angle: str) -> Dict:
        """Selecciona el ángulo principal para generación en catálogo."""
        views = DressViews(self.settings.work / "dress-views")
        if not views.catalog_angle_path(key, angle):
            return {"error": f"Ángulo {angle} no encontrado para {key}"}
        return {"key": key, "chosen_angle": angle}

    def choose_catalog_background(self, key: str, background: Path) -> Dict:
        """Selecciona una imagen de fondo para la generación en catálogo."""
        if not background.is_file():
            return {"error": "Fondo no encontrado"}
        self._catalog_backgrounds[key] = background
        return {"key": key, "background": str(background)}

    def clear_catalog_background(self, key: str) -> Dict:
        """Limpia el fondo seleccionado."""
        self._catalog_backgrounds.pop(key, None)
        return {"key": key, "cleared": True}

    def choose_catalog_library(self, key: str, library_image: Path) -> Dict:
        """Usa una imagen de la biblioteca como referencia principal."""
        if not library_image.is_file():
            return {"error": "Imagen de biblioteca no encontrada"}
        self._catalog_use_library.add(key)
        return {"key": key, "library_reference": str(library_image)}

    def _catalog_library_reference(self, key: str) -> Optional[Path]:
        """Obtiene la referencia de biblioteca si está seleccionada."""
        if key in self._catalog_use_library:
            lib = self._views.catalog_library(key)
            return lib[0] if lib else None
        return None

    # --- Referencias de vestido ---

    def open_catalog_reference(self, key: str) -> Dict:
        """Abre la vista de referencias de un vestido."""
        angles = scan_angles(self.settings.work / "dress-views" / "references" / key)
        return {"key": key, "angles": angles}

    def build_reference_prompt(self, key: str) -> str:
        """Construye el prompt para generar referencia de vestido."""
        return build_reference_prompt(key, self.settings)

    # --- Fotos de clienta (muestras) ---

    def set_client_image(self, key: str, image: Path) -> Dict:
        """Establece la foto de la clienta para prueba virtual."""
        from app.client_sample import image_suffix
        target = self._views.client_sample_dir(key) / f"client{image_suffix(image)}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(image.read_bytes())
        return {"key": key, "client_image": str(target)}

    def get_client_sample(self, key: str) -> Dict:
        """Obtiene la muestra de clienta si existe."""
        views = DressViews(self.settings.work / "dress-views")
        sample = views.client_sample_path(key)
        return {"key": key, "sample": str(sample) if sample else None}
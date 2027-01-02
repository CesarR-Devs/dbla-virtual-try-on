"""The review surface: a native window, and the Python it talks to.

`Api` is exposed through the pywebview bridge. The UI requests previews through the
same bridge so it can display images outside the page's local asset directory.
`Api` is written so it can be driven with no window at all, which is how it is tested
and how a session can drive it alongside the operator.
"""
from __future__ import annotations

if __name__ == "__main__":  # Keep existing shortcuts on the lightweight path.
    from app.launcher import main

    raise SystemExit(main())

import json
import base64
from hashlib import sha256
import os
import re
import shutil
import subprocess
import webbrowser
from base64 import b64encode
from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock, Timer
from tempfile import TemporaryDirectory
from uuid import uuid4

from PIL import Image, ImageOps

from app.angle_series import AngleSeries, continuity_prompt
from app.checks import artifacts
from app.checks import skin as skin_check
from app.client_sample import PROMPT as CLIENT_PROMPT, image_suffix
from app.dress_views import DressViews
from app.dress_views_api import DressViewsApi
from app.fit_preview import fit_prompt, fit_report, fit_sheet
from app.hub_api import HubApi
from app.dress_reference import build_prompt as build_reference_prompt, preferred_angle, scan_angles
from app.cleanup import isolate_on_grey
from app.deliver import deliver, delivery_matches_key
from app.generators import AdapterFactory
from app.generators.chatgpt_web import DOWNLOAD_DIR, BROWSER_ENGINES, ChatGPTWebGenerator, fill_chatgpt_draft
from app.locksheet import EDITABLE_FIELDS, LockSheet, load as load_sheet, save as save_sheet
from app.prompt import SHOT_INSTRUCTIONS, aspect_ratio_changed, frame_format, garment_lock, photo_dimensions
from app.prompt import build as build_prompt_text
from app.preferences import Preferences, VARIABLES
from app.scanner import IMAGE_SUFFIXES, Job, scan
from app.settings import GENERATORS, Settings
from app.services import CleanupService, DeliveryService, GenerationService, IngestionService, PreviewService, QualityService
from app.store import State, Store
from app.supervision import review
from app.updater import install_update, version, check_update
from app.vision import upright_reference

DEFAULT_SCENE = "a tropical lawn in soft late-afternoon light"
# What to ask the seamstress for, by the view the photograph shows.
MISSING_SHOT = {
    "front": "a full-length front photograph with the whole train inside the frame",
    "back": "a full-length back photograph with the whole train inside the frame",
    "side": "a full-length side photograph with the whole train inside the frame",
    "detail": "a full-length photograph of this gown with the whole train in frame",
}
CROP_CHOICES = ("not_cut", "same_crop", "needs_photo")
CHECKABLE = {State.GENERATED, State.CHECKED, State.NEEDS_REVIEW}


def view_of(primary: Path) -> str:
    """The view a photograph shows, from its filename. The result keeps this view."""
    name = primary.stem.lower()
    if any(h in name for h in ("back", "espalda", "reverso")):
        return "back"
    if any(h in name for h in ("side", "lateral", "three-quarter", "3-4")):
        return "side"
    if any(h in name for h in ("detail", "detalle", "close", "bodice", "corpino")):
        return "detail"
    return "front"


def _placeholder_sheet(key: str, view: str, job: Job) -> LockSheet:
    """Stands in until a lock sheet is written in a session with the operator.

    Every descriptive field says so instead of guessing, so the prompt still carries
    the fail conditions and the ban on inventing, and carries no invented description
    of a gown nobody has described yet.
    """
    unknown = "not described yet - keep exactly as photographed"
    return LockSheet(
        sku=_sku_of(key), view=view, silhouette=unknown, neckline=unknown,
        straps=unknown, lace=unknown, train=unknown, finish=unknown,
        colour_hex="as photographed", key_features=[],
        unknowns=["anything the references do not show"],
        written_at="", written_from=[p.name for p in job.references])


def _sku_of(key: str) -> str:
    """The gown's name: the last path segment, without any file suffix."""
    last = key.replace("\\", "/").rsplit("/", 1)[-1]
    return last.rsplit(".", 1)[0] if "." in last else last


class Api(DressViewsApi, HubApi):
    """Everything the page can ask for. Each method returns plain JSON-able dicts."""

    def __init__(self, settings: Settings, store: Store | None = None, *, scan_on_start: bool = True) -> None:
        self._base_settings = settings
        self._config_path = settings.work / "config.json"
        self._close_after_update = None
        self._clipboard_panel = None
        self._preferences = Preferences(settings.work, settings.default_language)
        folders = self._preferences.folders()
        self.settings = replace(settings, **{key: Path(value) for key, value in folders.items()},
                                custom_output=settings.custom_output or "output" in folders)
        self.store = store or self._catalog_store(self.settings.inbox)
        self._delivery_lock = Lock()
        self.sheets = settings.work / "locksheets"
        self._pick_image = None
        self._pick_folder = None
        self._pick_glb = None
        self._pick_hub_files = None
        self._views = DressViews(settings.work / "dress-views")
        self._views_lock = Lock()

        # Estado legacy que aún no se ha migrado completamente
        self._chatgpt_catalog_runs: dict[str, Path] = {}
        self._catalog_backgrounds: dict[str, Path] = {}
        self._catalog_use_library: set[str] = set()
        self._pending_catalog_angles: dict[str, Path] = {}
        self._angle_series: dict[str, AngleSeries] = {}
        self._client_images: dict[str, Path] = {}
        self._client_run: Path | None = None
        self._client_image_result: Path | None = None
        self._client_fit_sheet: Path | None = None
        self._reference_folder: Path | None = None
        self._reference_run: Path | None = None
        self._reference_candidate: Path | None = None
        self._saved_reference: Path | None = None
        self._reference_metadata: dict = {}
        self._jobs: dict[str, Job] = {}

        # Servicios extraídos (después de _jobs)
        self.ingestion = IngestionService(self.settings, self.store)
        self.generation = GenerationService(self.settings, self.store, AdapterFactory(
            self.settings.work / "staging", self.settings), self._jobs)
        self.delivery = DeliveryService(self.settings, self.store)
        self.preview_service = PreviewService(self.settings, self.store)
        try:
            self.cleanup_service = CleanupService(self.settings, self.store)
        except Exception:
            self.cleanup_service = None
        try:
            self.quality_service = QualityService(self.settings, self.store)
        except Exception:
            self.quality_service = None
        try:
            self.queue_service = QueueService(self.settings, self.store, AdapterFactory(
                self.settings.work / "staging", self.settings))
        except Exception:
            self.queue_service = None
        try:
            self.templates_service = TemplatesService(self.settings, self.store)
        except Exception:
            self.templates_service = None

        if scan_on_start:
            self._scan_inbox()

    def preview(self, key: str, kind: str) -> str:
        """Previsualización de imagen (delegado a PreviewService)."""
        result = self.preview_service.preview(key)
        if kind == "result":
            return result.get("result", "") or ""
        if kind == "original":
            return result.get("original", "") or ""
        if kind == "thumbnail":
            return result.get("result", "") or ""
        return ""

    # --- Limpieza con OpenCV (F1b) ---

    def cleanup_start(self, key: str) -> dict:
        """Inicializa la máscara de limpieza para un trabajo."""
        if self.cleanup_service is None:
            return {"error": "Servicio de limpieza no disponible."}
        return self.cleanup_service.start_cleanup(key)

    def cleanup_apply_stroke(self, key: str, points: list, mode: str,
                             brush_size: int) -> dict:
        """Aplica un trazo de pincel o borrador a la máscara."""
        if self.cleanup_service is None:
            return {"error": "Servicio de limpieza no disponible."}
        return self.cleanup_service.apply_stroke(key, points, mode, brush_size)

    def cleanup_reset(self, key: str) -> dict:
        """Restablece la máscara a su estado inicial."""
        if self.cleanup_service is None:
            return {"error": "Servicio de limpieza no disponible."}
        return self.cleanup_service.reset_cleanup(key)

    def cleanup_accept(self, key: str) -> dict:
        """Guarda la imagen limpia como imagen de trabajo."""
        if self.cleanup_service is None:
            return {"error": "Servicio de limpieza no disponible."}
        return self.cleanup_service.accept_cleanup(key)

    def cleanup_stats(self, key: str) -> dict:
        """Devuelve estadísticas de la máscara actual."""
        if self.cleanup_service is None:
            return {"masked_pixels": 0, "total_pixels": 0, "coverage": 0.0}
        return self.cleanup_service.get_mask_stats(key)

    def cleanup_has(self, key: str) -> bool:
        """Indica si el trabajo tiene una máscara inicializada."""
        if self.cleanup_service is None:
            return False
        return self.cleanup_service.has_cleanup(key)

    def cleanup_get_cleaned_path(self, key: str) -> str | None:
        """Devuelve la ruta de la imagen limpia aceptada, si existe."""
        if self.cleanup_service is None:
            return None
        return self.cleanup_service.get_cleaned_path(key)

    # --- Cola de generación (F3) ---

    def queue_add(self, key: str, engine: str, scene: str) -> dict:
        """Añade un trabajo a la cola de generación."""
        if self.queue_service is None:
            return {"error": "Servicio de cola no disponible."}
        return self.queue_service.add(key, engine, scene)

    def queue_list(self) -> list[dict]:
        """Devuelve la cola completa."""
        if self.queue_service is None:
            return []
        return self.queue_service.list()

    def queue_remove(self, key: str) -> dict:
        """Elimina un trabajo pendiente de la cola."""
        if self.queue_service is None:
            return {"error": "Servicio de cola no disponible."}
        return self.queue_service.remove(key)

    def queue_clear(self) -> dict:
        """Elimina todos los trabajos pendientes de la cola."""
        if self.queue_service is None:
            return {"error": "Servicio de cola no disponible."}
        return self.queue_service.clear()

    def queue_status(self) -> dict:
        """Estado actual de la cola."""
        if self.queue_service is None:
            return {"total": 0, "pending": 0, "running": 0, "done": 0, "failed": 0, "current": None}
        return self.queue_service.status()

    async def queue_process_next(self) -> dict:
        """Procesa el siguiente trabajo de la cola."""
        if self.queue_service is None:
            return {"error": "Servicio de cola no disponible."}
        return await self.queue_service.process_next()

    async def queue_process_all(self, max_items: int = 10) -> dict:
        """Procesa hasta max_items trabajos pendientes."""
        if self.queue_service is None:
            return {"error": "Servicio de cola no disponible."}
        return await self.queue_service.process_all(max_items)

    # --- Plantillas de plantillas (F3) ---

    def templates_list(self) -> list[dict]:
        """Devuelve todas las plantillas de vestido disponibles."""
        if self.templates_service is None:
            return []
        return self.templates_service.list_templates()

    def templates_apply(self, template_id: str, key: str) -> dict:
        """Aplica una plantilla a un trabajo (crea hoja de bloqueo)."""
        if self.templates_service is None:
            return {"error": "Servicio de plantillas no disponible."}

        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} no está en la bandeja."}

        sheet = self.templates_service.apply_template(template_id, job.key, job.references)
        if sheet is None:
            return {"error": f"Plantilla '{template_id}' no encontrada."}

        # Guardar la hoja de bloqueo
        sheet_path = self.settings.work / "locksheets" / f"{job.key}.locksheet.json"
        sheet_path.parent.mkdir(parents=True, exist_ok=True)
        from dataclasses import asdict
        sheet_path.write_text(json.dumps(asdict(sheet), ensure_ascii=False, indent=2), encoding="utf-8")

        return {
            "key": job.key,
            "template_id": template_id,
            "sheet_path": str(sheet_path),
            "message": f"Plantilla '{template_id.name}' aplicada a {job.key}.",
        }

    # --- Calidad automática (F2) ---

    def quality_score(self, key: str) -> dict:
        """Calcula puntuación de confianza y defectos para el resultado de un trabajo."""
        if self.quality_service is None:
            return {"error": "Servicio de calidad no disponible."}

        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} no está en la bandeja."}

        result_path = self._result_path(key)
        if not result_path:
            return {"error": f"{key} no tiene resultado para evaluar."}

        original = job.primary
        if not Path(original).is_file():
            return {"error": f"Imagen original no encontrada: {original}"}

        return self.quality_service.score(original, result_path)

    def quality_apply_verdict(self, key: str) -> dict:
        """Guarda el veredicto de calidad y actualiza el estado del trabajo."""
        if self.quality_service is None:
            return {"error": "Servicio de calidad no disponible."}

        score_result = self.quality_score(key)
        if "error" in score_result:
            return score_result

        return self.quality_service.apply_verdict(key, score_result)

    def choose_reference_folder(self) -> dict:
        """Escanea una carpeta de referencias de vestido y devuelve sus ángulos."""
        folder = self._pick_folder(self.settings.inbox) if self._pick_folder else None
        if folder is None:
            return {"cancelled": True}
        return self._scan_reference_folder(folder)

    def refresh_reference_folder(self) -> dict:
        if self._reference_folder is None:
            return {"error": "Elige primero la carpeta del vestido."}
        return self._scan_reference_folder(self._reference_folder)

    def preview_reference_angle(self, name: str) -> str:
        if self._reference_folder is None or Path(name).name != name:
            return ""
        return self._preview_path(self._reference_folder / name)

    def generate_dress_reference(self, engine: str, primary: str) -> dict:
        if self._reference_folder is None:
            return {"error": "Elige la carpeta con los ángulos del vestido."}
        if engine not in self.available_generators():
            return {"error": "El generador seleccionado no está disponible."}
        self._reference_run = None
        self._reference_candidate = None
        self._saved_reference = None
        try:
            angles, unreadable = scan_angles(self._reference_folder)
            if unreadable:
                return {"error": "Hay imágenes pendientes o dañadas: " + ", ".join(unreadable)}
            first = next((path for path in angles if path.name == primary), None)
            if first is None:
                return {"error": "La vista principal ya no está disponible. Vuelve a escanear la carpeta."}
            ordered = [first, *(path for path in angles if path != first)]
            run = self.settings.work / "staging-referencias" / uuid4().hex
            generator = self._generator(run, engine)
            with TemporaryDirectory() as directory:
                sources = [upright_reference(first, Path(directory)), *ordered[1:]]
                names = self._attachment_names(generator, sources)
                prompt = build_reference_prompt(names, frame_format(photo_dimensions(first)))
                result = generator.generate(prompt, sources, run / "referencia.png")
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudieron preparar los ángulos del vestido."}
        if result.error:
            return {"error": result.error}
        self._reference_metadata = {
            "folder": str(self._reference_folder),
            "set": self._reference_folder.parent.name,
            "primary": primary,
            "angles": [path.name for path in ordered],
            "engine": engine,
        }
        if result.image is None:
            self._reference_run = run
            return {"staged_in": str(run)}
        return self._set_reference_candidate(result.image)

    def choose_dress_reference_result(self) -> dict:
        if self._reference_run is None:
            return {"error": "Primero prepara los ángulos. / Prepare the angles first."}
        path = self._pick_image(self._reference_run) if self._pick_image else None
        if path is None:
            return {"cancelled": True}
        try:
            return self._set_reference_candidate(self._snapshot(path, self._reference_run))
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudo leer la imagen seleccionada."}

    def save_dress_reference(self) -> dict:
        source = self._reference_candidate
        if source is None or self._reference_folder is None:
            return {"error": "Genera o importa una referencia antes de guardarla."}
        directory = self._reference_library()
        source_folder = self._reference_folder.resolve()
        inbox = self.settings.inbox.resolve()
        if self.settings.custom_output and source_folder.is_relative_to(inbox):
            directory = directory / source_folder.relative_to(inbox)
        name = self._reference_filename_stem(self._reference_folder)
        try:
            suffix = image_suffix(source)
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / (name + suffix)
            with source.open("rb") as original, target.open("xb") as destination:
                try:
                    shutil.copyfileobj(original, destination)
                except OSError:
                    destination.close()
                    target.unlink(missing_ok=True)
                    raise
            metadata = target.with_suffix(".json")
            try:
                with metadata.open("x", encoding="utf-8") as stream:
                    try:
                        json.dump(self._reference_metadata, stream, ensure_ascii=False, indent=2)
                    except OSError:
                        stream.close()
                        metadata.unlink(missing_ok=True)
                        raise
            except OSError:
                target.unlink(missing_ok=True)
                raise
        except FileExistsError:
            return {
                "error": f"Ya existe una referencia para {name} en la biblioteca. / A reference for {name} already exists."
            }
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudo guardar la referencia en la biblioteca local."}
        self._reference_candidate = None
        self._saved_reference = target
        return {"path": str(target)}

    def _catalog_store(self, inbox: Path) -> Store:
        if inbox.resolve() == self._base_settings.inbox.resolve():
            return Store(self._base_settings.db)
        identity = sha256(os.path.normcase(str(inbox.resolve())).encode("utf-8")).hexdigest()[:20]
        return Store(self._base_settings.work / "catalogos" / identity / "vto.db")

    # --- Workspace folders ---

    def choose_workspace_folder(self, field: str) -> dict:
        if field not in {"inbox", "output"} or not self._pick_folder:
            return {"cancelled": True}
        path = self._pick_folder(getattr(self.settings, field))
        return {"path": str(path)} if path else {"cancelled": True}

    def save_workspace_folders(self, inbox: str, output: str) -> dict:
        if not inbox.strip() or not output.strip():
            return {"error": "Elige una carpeta de entrada y una de salida."}
        source, destination = Path(inbox).resolve(), Path(output).resolve()
        if not source.is_dir() or not destination.is_dir():
            return {"error": "Elige dos carpetas existentes."}
        if source.is_relative_to(destination):
            return {"error": "La salida debe ser distinta de la entrada y no puede contenerla."}
        settings = replace(self.settings, inbox=source, output=destination, custom_output=True)
        changed = self.settings.inbox.resolve() != source
        try:
            store = self._catalog_store(source) if changed else self.store
            ingestion = IngestionService(settings, store)
            jobs = ingestion.scan_inbox()
            self._preferences.set_folders(source, destination)
        except OSError:
            return {"error": "No se pudieron guardar o leer las carpetas elegidas."}
        self.settings, self._jobs, self.store = settings, jobs, store
        self.ingestion = ingestion
        self.delivery = DeliveryService(settings, store)
        self.generation.update_jobs(self._jobs)
        if changed:
            for state in (self._chatgpt_catalog_runs, self._catalog_backgrounds, self._catalog_use_library,
                          self._pending_catalog_angles, self._angle_series):
                state.clear()
        return self.preferences()

    def save_update_folder(self, folder: str | None) -> dict:
        """Guarda la carpeta compartida de actualizaciones (ej. carpeta de Google Drive).

        Crea update-channel.json junto al config para que el actualizador pueda
        leer latest.json y descargar el ZIP desde esa carpeta compartida.
        """
        try:
            if folder and folder.strip():
                path = Path(folder.strip()).resolve()
                if not path.is_dir():
                    return {"error": "Elegí una carpeta existente para las actualizaciones."}
                self._preferences.set_update_folder(path)
            else:
                self._preferences.set_update_folder(None)
        except OSError:
            return {"error": "No se pudo guardar la carpeta de actualizaciones."}
        # Escribir update-channel.json para el actualizador
        channel = self._config_path.parent / "update-channel.json"
        try:
            channel.parent.mkdir(parents=True, exist_ok=True)
            uf = self._preferences.folders().get("update_folder")
            if uf:
                channel.write_text(json.dumps({"folder": uf}, ensure_ascii=False), encoding="utf-8")
            elif channel.is_file():
                channel.unlink()
        except OSError:
            return {"error": "No se pudo escribir el canal de actualizaciones."}
        return self.preferences()

    # --- Ingesta ---

    def _scan_inbox(self) -> None:
        self.ingestion.scan_inbox()
        self._jobs = self.ingestion._jobs
        self.generation.update_jobs(self._jobs)

    def rescan(self) -> dict:
        if not self.settings.inbox.is_dir():
            return {"error": "inbox_unavailable"}
        try:
            self._scan_inbox()
        except OSError:
            return {"error": "scan_failed"}
        return {}

    # --- Lectura ---

    def list_jobs(self) -> list[dict]:
        return self.ingestion.list_jobs()

    def open_job(self, key: str) -> dict:
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        row = self.store.get(key)
        saved = self._catalog_library_reference(job)
        result = self._result_path(key)
        result_angle = self.store.result_angle(job.sha256, result) if result else None
        needs_photo = row is not None and row.state is State.NEEDS_PHOTO
        angle = self._catalog_primary_angle(job)
        show_crop_choices = needs_photo or self.store.crop_choice(self._catalog_crop_key(job, angle)) is None
        report = None
        for state, note, _ in reversed(self.store.history(key)):
            if state is State.GENERATED:
                break
            if state is State.CHECKED and note:
                report = json.loads(note)
                break
        return {"key": key,
                "state": row.state.value if row else State.NEW.value,
                "primary": str(job.primary),
                "references": [str(p) for p in job.references],
                "primary_index": job.references.index(angle),
                "cleanup_active": self._catalog_cleaned_photo(key, angle) is not None,
                "shot": self.store.catalog_shot(str(angle)),
                "saved_reference": saved.name if saved else "",
                "visual_reference": self.store.get_visual_reference(key).name if self.store.get_visual_reference(key) else "",
                "has_delivery": self._catalog_delivery(key) is not None,
                "use_saved_reference": bool(saved and key in self._catalog_use_library),
                "background": self._catalog_backgrounds[key].name if key in self._catalog_backgrounds else "",
                "result": result,
                "result_angle": job.references.index(result_angle) if result_angle in job.references else None,
                "framing_changed": bool(result_angle in job.references and aspect_ratio_changed(result_angle, Path(result))),
                "warnings": job.warnings,
                "view": view_of(self._catalog_primary_angle(job)),
                "reasons": row.note.split("; ") if row and row.state is State.FAILED and row.note else [],
                "report": report,
                "ask_for": row.note if needs_photo else "",
                "crop_choice": list(CROP_CHOICES) if show_crop_choices else []}

    def _catalog_delivery(self, key: str) -> Path | None:
        job = self._jobs.get(key)
        if job is None:
            return None
        for state, note, _ in reversed(self.store.history(key)):
            if state is State.DELIVERED and note:
                path = Path(note)
                if delivery_matches_key(path, key, job.kind) and path.is_file():
                    return path
        return None

    def open_catalog_delivery(self, key: str) -> dict:
        path = self._catalog_delivery(key)
        if path is None:
            return {"error": "No se encontró el archivo aprobado. / The approved file was not found."}
        try:
            os.startfile(path.parent)
        except OSError:
            return {"error": "No se pudo abrir la carpeta. / Could not open the folder."}
        return {"path": str(path)}

    def open_catalog_reference(self, key: str) -> dict:
        job = self._jobs.get(key)
        if job is None or job.kind != "angles":
            return {"single": True}
        if self._reference_folder == job.primary.parent:
            return {"current": True}
        return self._scan_reference_folder(job.primary.parent)

    def preview(self, key: str, kind: str) -> str:
        job = self._jobs.get(key)
        if job is None or kind not in {"thumbnail", "original", "result"}:
            return ""
        result = self._result_path(key) if kind == "result" else None
        if kind == "result" and not result:
            return ""
        path = Path(result) if result else job.primary
        return self._preview_path(path, thumbnail=kind == "thumbnail")

    def preview_catalog_angle(self, key: str, index: int, thumbnail: bool = False) -> str:
        job = self._jobs.get(key)
        if job is None or type(index) is not int or not 0 <= index < len(job.references):
            return ""
        return self._preview_path(job.references[index], thumbnail=thumbnail)

    def choose_catalog_angle(self, key: str, index: int) -> dict:
        job = self._jobs.get(key)
        if job is None or type(index) is not int or not 0 <= index < len(job.references):
            return {"error": "Ese ángulo no está disponible. / This angle is unavailable."}
        self.store.select_catalog_photo(key, job.references[index])
        return {}

    def _catalog_primary_angle(self, job: Job) -> Path:
        chosen = self.store.catalog_photo(job.key)
        return chosen if chosen in job.references else job.primary

    @staticmethod
    def _catalog_crop_key(job: Job, angle: Path) -> str:
        return job.sha256 if angle == job.primary else f"{job.sha256}/{job.key}/{angle.name}"

    def _catalog_prep_folder(self, key: str) -> Path:
        identity = f"{os.path.normcase(str(self.settings.inbox.resolve()))}\n{key}"
        return self.settings.work / "catalog-preparation" / sha256(identity.encode("utf-8")).hexdigest()

    def _catalog_sheet(self, key: str) -> LockSheet | None:
        sku = _sku_of(key)
        return load_sheet(sku, self._catalog_prep_folder(key)) or load_sheet(sku, self.sheets)

    def _catalog_cleanup_paths(self, key: str, angle: Path) -> tuple[Path, Path]:
        stat = angle.stat()
        identity = f"{angle.name}\n{stat.st_size}\n{stat.st_mtime_ns}"
        name = sha256(identity.encode("utf-8")).hexdigest()[:20]
        folder = self._catalog_prep_folder(key)
        return folder / f"dbla-cleaned-{name}.png", folder / f"preview-{name}.png"

    def _catalog_cleaned_photo(self, key: str, angle: Path) -> Path | None:
        try:
            applied, _ = self._catalog_cleanup_paths(key, angle)
            return applied if applied.is_file() else None
        except OSError:
            return None

    def catalog_preparation(self, key: str, index: int) -> dict:
        job = self._jobs.get(key)
        if job is None or type(index) is not int or not 0 <= index < len(job.references):
            return {"error": "Selecciona una foto del vestido. / Choose a dress photo."}
        try:
            sheet = self._catalog_sheet(key)
        except (OSError, ValueError, TypeError):
            return {"error": "No se pudo leer la ficha. / Could not read the dress details."}
        return {"fields": {field: getattr(sheet, field, "") for field in EDITABLE_FIELDS},
                "cleaned": self._catalog_cleaned_photo(key, job.references[index]) is not None}

    def save_catalog_dress_details(self, key: str, fields: dict) -> dict:
        job = self._jobs.get(key)
        if job is None or not isinstance(fields, dict):
            return {"error": "Selecciona un vestido. / Choose a dress."}
        values = {field: fields.get(field, "") for field in EDITABLE_FIELDS}
        if any(not isinstance(value, str) or len(value) > 1000 for value in values.values()):
            return {"error": "Usa hasta 1000 caracteres por campo. / Use up to 1,000 characters per field."}
        try:
            sheet = self._catalog_sheet(key) or _placeholder_sheet(key, "", job)
            edited = replace(sheet, **{field: value.strip() for field, value in values.items()},
                             written_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                             written_from=[photo.name for photo in job.references])
            save_sheet(edited, self._catalog_prep_folder(key))
        except (OSError, ValueError, TypeError):
            return {"error": "No se pudo guardar la ficha. / Could not save the dress details."}
        return {}

    def preview_catalog_cleanup(self, key: str, index: int) -> dict:
        job = self._jobs.get(key)
        if job is None or type(index) is not int or not 0 <= index < len(job.references):
            return {"error": "Selecciona una foto del vestido. / Choose a dress photo."}
        angle = job.references[index]
        try:
            _, draft = self._catalog_cleanup_paths(key, angle)
            with TemporaryDirectory(dir=self.settings.work) as directory:
                candidate = isolate_on_grey(angle, Path(directory) / draft.name)
                draft.parent.mkdir(parents=True, exist_ok=True)
                candidate.replace(draft)
            original, cleaned = self._preview_path(angle), self._preview_path(draft)
            if original and cleaned:
                return {"original": original, "cleaned": cleaned}
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
        return {"error": "No se pudo separar el vestido del fondo. Usa la foto original o prueba con una más clara. / "
                         "DBLA could not separate the dress from the background. Use the original or try a clearer photo."}

    def set_catalog_cleanup(self, key: str, index: int, use: bool) -> dict:
        job = self._jobs.get(key)
        if job is None or type(index) is not int or not 0 <= index < len(job.references):
            return {"error": "Selecciona una foto del vestido. / Choose a dress photo."}
        try:
            applied, draft = self._catalog_cleanup_paths(key, job.references[index])
            if use is True:
                draft.replace(applied)
            elif use is False:
                applied.unlink(missing_ok=True)
            else:
                raise ValueError("Invalid cleanup choice")
        except (OSError, ValueError):
            return {"error": "No se pudo aplicar la limpieza. / Could not change photo cleanup."}
        return {"cleaned": use}

    def save_catalog_shot(self, key: str, index: int, shot: str) -> dict:
        job = self._jobs.get(key)
        if (job is None or type(index) is not int or not 0 <= index < len(job.references)
                or not isinstance(shot, str) or (shot and shot not in SHOT_INSTRUCTIONS)):
            return {"error": "Selecciona un encuadre válido. / Choose a valid shot size."}
        self.store.save_catalog_shot(str(job.references[index]), shot)
        return {}

    def preview_catalog_background(self, key: str) -> str:
        path = self._catalog_backgrounds.get(key)
        return self._preview_path(path, thumbnail=True) if path and key in self._jobs else ""

    def preview_catalog_library(self, key: str, thumbnail: bool = False) -> str:
        job = self._jobs.get(key)
        saved = self._catalog_library_reference(job) if job else None
        return self._preview_path(saved, thumbnail=thumbnail) if saved else ""

    def choose_catalog_library(self, key: str, use: bool) -> dict:
        if use:
            job = self._jobs.get(key)
            if job is None or self._catalog_library_reference(job) is None:
                return {"error": "No hay una referencia guardada para ese vestido. / No saved reference for this dress."}
            self._catalog_use_library.add(key)
        else:
            self._catalog_use_library.discard(key)
        return {}

    def _catalog_library_reference(self, job: Job) -> Path | None:
        library = self._reference_library()
        folder = (self.settings.inbox.joinpath(*job.key.split("/")) if job.kind == "angles"
                  else job.primary.parent).resolve()
        if folder == self.settings.inbox.resolve():
            return None
        canonical = library / (self._reference_filename_stem(folder) + ".json")
        legacy = self.settings.work / "referencias-vestidos"
        candidates = [canonical, *(path for path in sorted(library.rglob("*.json"), reverse=True)
                                    if path != canonical)]
        if legacy != library:
            candidates.extend(sorted(legacy.glob("*.json"), reverse=True))
        for record in candidates:
            try:
                metadata = json.loads(record.read_text(encoding="utf-8"))
                if Path(metadata["folder"]).resolve() != folder:
                    continue
                for suffix in sorted(IMAGE_SUFFIXES):
                    image = record.with_suffix(suffix)
                    if image.is_file():
                        return image
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return None

    def choose_catalog_background(self, key: str) -> dict:
        if key not in self._jobs:
            return {"error": "El trabajo ya no está en la bandeja. / This job is no longer in the inbox."}
        path = self._pick_image(None) if self._pick_image else None
        if path is None:
            return {"cancelled": True}
        try:
            image_suffix(path)
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudo leer la foto de ambiente. / Could not read the background photo."}
        self._catalog_backgrounds[key] = path
        return {"name": path.name, "preview": self.preview_catalog_background(key)}

    def clear_catalog_background(self, key: str) -> None:
        self._catalog_backgrounds.pop(key, None)

    @staticmethod
    def _preview_path(path: Path, thumbnail: bool = False) -> str:
        try:
            with Image.open(path) as image:
                if not thumbnail and image.format in {"PNG", "JPEG", "WEBP"}:
                    return f"data:{image.get_format_mimetype()};base64," + b64encode(path.read_bytes()).decode()
                buffer = BytesIO()
                if thumbnail:
                    image.thumbnail((192, 192))
                image.convert("RGBA").save(buffer, format="PNG")
        except (OSError, ValueError, Image.DecompressionBombError):
            return ""
        return "data:image/png;base64," + b64encode(buffer.getvalue()).decode()

    def _result_path(self, key: str) -> str:
        """The generated image, read back from the store so it survives a restart."""
        if self.store.get(key) is None:
            return ""
        for state, note, _ in reversed(self.store.history(key)):
            if state in {State.GENERATED, State.DELIVERED}:
                return note if note and Path(note).is_file() else ""
        return ""

    # --- Preparación y limpieza ---

    def prepare(self, key: str) -> dict:
        """Cut the gown out of its clutter onto grey. Scissors, never generation."""
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        out = self.settings.work / "cleaned" / f"{key.replace('/', '__')}.png"
        isolate_on_grey(job.primary, out)
        self.store.set_state(key, State.CLEANED, str(out))
        return {"key": key, "cleaned": str(out), "state": State.CLEANED.value}

    def build_prompt(self, key: str, scene: str = DEFAULT_SCENE,
                     background_name: str | None = None) -> dict:
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        try:
            angle, saved, cleaned, references = self._catalog_sources(job)
            background = self._catalog_backgrounds.get(key)
            return self._build_catalog_prompt(job, scene, angle, references,
                                              [path.name for path in references], saved, cleaned,
                                              background_name or (background.name if background else None))
        except (OSError, ValueError, TypeError, Image.DecompressionBombError) as error:
            return {"error": str(error)}

    def _catalog_sources(self, job: Job) -> tuple[Path, Path | None, Path | None, list[Path]]:
        angle = self._catalog_primary_angle(job)
        saved = self._catalog_library_reference(job) if job.key in self._catalog_use_library else None
        if job.key in self._catalog_use_library and saved is None:
            raise ValueError("La referencia guardada ya no está disponible. / The saved reference is unavailable.")
        brush = self.cleanup_get_cleaned_path(job.key)
        cleaned = self._catalog_cleaned_photo(job.key, angle) or (Path(brush) if brush else None)
        references = [angle, *(path for path in job.references if path != angle)]
        if saved:
            references.insert(1, saved)
        if cleaned:
            references.append(cleaned)
        return angle, saved, cleaned, references

    def _build_catalog_prompt(self, job: Job, scene: str, angle: Path, references: list[Path],
                              names: list[str], saved: Path | None, cleaned: Path | None,
                              background_name: str | None) -> dict:
        stored = self._catalog_sheet(job.key)
        sheet = stored or _placeholder_sheet(job.key, "", job)
        sheet = replace(sheet, view="preserve the attached viewpoint")
        cut = self.store.crop_choice(self._catalog_crop_key(job, angle)) == "same_crop"
        return {"key": job.key, "scene": scene, "view": sheet.view,
                "has_lock_sheet": stored is not None,
                "prompt": build_prompt_text(replace(job, primary=angle, references=references),
                                            sheet, scene, source_is_cut=cut,
                                            background_name=background_name,
                                            library_reference=names[1] if saved else None,
                                            angle_reference=names[0],
                                            dimensions=photo_dimensions(angle),
                                            shot=self.store.catalog_shot(str(angle)),
                                            cleanup_reference=names[-1] if cleaned else None)}

    @staticmethod
    def _attachment_names(generator, references: list[Path]) -> list[str]:
        return (generator.attachment_names(references) if isinstance(generator, ChatGPTWebGenerator)
                else [path.name for path in references])

    # --- Generación ---

    def generate(self, key: str, scene: str | None = None, engine: str | None = None,
                 extra_instructions: str | None = None,
                 model_reference: str | None = None,
                 visual_reference: str | None = None) -> dict:
        """Build the instruction and stage it with the references for this session."""
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        scene = DEFAULT_SCENE if scene is None else scene
        engine = engine or self.generator_name()
        if engine not in self.available_generators():
            return {"error": "El generador seleccionado no está disponible."}

        self._chatgpt_catalog_runs.pop(key, None)
        try:
            angle, saved, cleaned, references = self._catalog_sources(job)
        except ValueError as error:
            return {"error": str(error)}
        staging = self._staging(key)
        background = self._catalog_backgrounds.get(key)
        if engine in BROWSER_ENGINES:
            staging = staging / "chatgpt-web" / uuid4().hex
        elif engine == "manual" and (saved or cleaned or background):
            staging = staging / ("con-referencia" if saved else "con-limpieza" if cleaned else "con-ambiente") / uuid4().hex
        generator = self._generator(staging, engine)
        output = staging / f"{uuid4().hex}.png"
        try:
            with TemporaryDirectory() as directory:
                sources = references.copy()
                sources[0] = upright_reference(angle, Path(directory))
                if saved and any(photo.name.casefold() == saved.name.casefold() for photo in job.references):
                    copy = Path(directory) / f"dbla-saved-reference-{uuid4().hex[:8]}{saved.suffix}"
                    shutil.copyfile(saved, copy)
                    sources[1] = copy
                if background:
                    prepared = Path(directory) / f"ambiente-{uuid4().hex[:8]}.png"
                    with Image.open(background) as image:
                        ImageOps.exif_transpose(image).convert("RGB").save(prepared)
                    sources.append(prepared)
                # Decodificar referencias adicionales desde base64 (frontend)
                extra_attachments: list[tuple[Path, str]] = []
                if model_reference:
                    model_path = None
                    try:
                        decoded = base64.b64decode(model_reference)
                        model_copy = Path(directory) / f"modelo-referencia{uuid4().hex[:8]}.png"
                        model_copy.write_bytes(decoded)
                        model_path = model_copy
                    except Exception:
                        if Path(model_reference).is_file():
                            model_path = Path(model_reference)
                    if model_path and model_path.is_file():
                        extra_attachments.append((model_path, f"modelo-referencia{model_path.suffix}"))
                # Si no hay visual_reference nueva del frontend, usar la guardada por set
                if not visual_reference:
                    stored_visual = self.store.get_visual_reference(key)
                    if stored_visual and stored_visual.is_file():
                        visual_reference = str(stored_visual)
                if visual_reference:
                    visual_path = None
                    try:
                        decoded = base64.b64decode(visual_reference)
                        visual_copy = Path(directory) / f"referencia-visual{uuid4().hex[:8]}.png"
                        visual_copy.write_bytes(decoded)
                        visual_path = visual_copy
                    except Exception:
                        if Path(visual_reference).is_file():
                            visual_path = Path(visual_reference)
                    if visual_path and visual_path.is_file():
                        extra_attachments.append((visual_path, f"referencia-visual{visual_path.suffix}"))
                # Insertar attachments extra al principio de sources (orden: visual primero, luego modelo)
                # Guardar los nombres originales de las referencias del vestido ANTES de insertar las extra
                original_names = names.copy()
                for path, name in reversed(extra_attachments):
                    sources.insert(0, path)
                    names.insert(0, name)
                # Construir bloques de prompt para referencias extra
                ref_blocks = []
                for path, name in extra_attachments:
                    if "visual" in name.lower():
                        ref_blocks.append(
                            f'VISUAL REFERENCE: "{path.name}" (attachment 0). '
                            "This is a previously approved, perfect rendering of this same gown. "
                            "Use it as the MASTER STYLE REFERENCE for ALL generations in this session. "
                            "Match its lighting quality, skin texture, hair rendering, dress fabric appearance, "
                            "shadow softness, color grading, background ambience, and overall photographic style. "
                            "Every image generated must look like it was shot in the same session, "
                            "with the same camera, same lighting setup, and same post-processing as the reference. "
                            "Do NOT deviate from the reference's visual style even if the framing or angle changes."
                        )
                    elif "modelo" in name.lower() or "model" in name.lower():
                        ref_blocks.append(
                            f'MODEL REFERENCE: "{path.name}" (attachment 0). '
                            "Use this model's face, body shape, and appearance for ALL generations. "
                            "Maintain consistency with previous images of this same model. "
                            "Do not change her appearance between images."
                        )
                names = self._attachment_names(generator, sources)
                built = self._build_catalog_prompt(job, scene, angle, references, original_names[:len(references)],
                                                  saved, cleaned, names[-1] if background else None)
                if extra_instructions and extra_instructions.strip():
                    built["prompt"] = built["prompt"] + "\n\nINSTRUCCIONES ADICIONALES:\n" + extra_instructions.strip()
                if ref_blocks:
                    built["prompt"] = "\n\n".join(ref_blocks) + "\n\n" + built["prompt"]
                result = generator.generate(built["prompt"], sources, output)
        except (OSError, ValueError, TypeError, Image.DecompressionBombError):
            return {"error": "No se pudo preparar el vestido. / Could not prepare this dress."}
        if engine in BROWSER_ENGINES and not result.error:
            self._chatgpt_catalog_runs[key] = staging
        if not result.error:
            self._pending_catalog_angles.pop(key, None)
            if not result.image:
                self._pending_catalog_angles[key] = angle
        if result.image is not None:
            self.attach_result(key, result.image, angle)
        return {"key": key, "staged_in": str(staging), "generator": generator.name,
                "has_lock_sheet": built["has_lock_sheet"],
                "image": str(result.image) if result.image else "",
                "error": result.error} if result.error else {
                "key": key, "staged_in": str(staging), "generator": generator.name,
                "has_lock_sheet": built["has_lock_sheet"],
                "image": str(result.image) if result.image else ""}

    def _staging(self, key: str) -> Path:
        return self.settings.work / "staging" / key.replace("/", "__")

    def catalog_series(self, key: str) -> dict:
        run = self._get_catalog_series(key)
        return run.describe() if run else {}

    def _get_catalog_series(self, key: str) -> AngleSeries | None:
        if key in self._angle_series:
            return self._angle_series[key]
        job = self._jobs.get(key)
        if job is None:
            return None
        record = self.store.catalog_series_record(key)
        if record:
            self._angle_series[key] = AngleSeries.from_record(record)
            return self._angle_series[key]
        directory = self.settings.work / "series-catalogo" / key.replace("/", "__")
        candidates = [path for path in directory.glob("*/resultados") if path.is_dir()]
        for results_folder in sorted(candidates, key=lambda path: path.stat().st_mtime, reverse=True):
            angles = []
            results = []
            for index, image in enumerate(sorted(results_folder.iterdir()), 1):
                prefix = f"{index:03d}-"
                matching = [path for path in job.references if image.stem == prefix + path.stem]
                if not image.is_file() or image.suffix.lower() not in IMAGE_SUFFIXES or len(matching) != 1:
                    break
                angles.append(matching[0])
                results.append(image)
            if results:
                run = AngleSeries(
                    results_folder.parent,
                    [*angles, *(path for path in job.references if path not in angles)],
                    self.generator_name(), None, results=results,
                    confirmed=len(results) > 1, anchor=results[0]
                )
                self._persist_catalog_series(key, run)
                return run
        return None

    def _persist_catalog_series(self, key: str, run: AngleSeries) -> None:
        self.store.save_catalog_series(key, run.record())
        self._angle_series[key] = run

    def start_catalog_series(self, key: str, engine: str, use_current_result: bool = True,
                             continuous: bool = False) -> dict:
        job = self._jobs.get(key)
        if job is None or len(job.references) < 2 or engine not in self.available_generators():
            return {"error": "Selecciona un vestido con al menos dos ángulos y un motor disponible."}
        first = self._catalog_primary_angle(job)
        existing = self._result_path(key) if use_current_result else ""
        if existing:
            recorded = self.store.result_angle(job.sha256, existing)
            if recorded is None:
                row = self.store.get(key)
                if row and row.state is State.DELIVERED:
                    generated = next((note for state, note, _ in reversed(self.store.history(key))
                                      if state is State.GENERATED), "")
                    recorded = self.store.result_angle(job.sha256, generated)
            if recorded in job.references:
                first = recorded
        if self.settings.custom_output:
            folder = self.settings.output.joinpath("Series", *key.split("/"), uuid4().hex)
        else:
            folder = self.settings.work / "series-catalogo" / key.replace("/", "__") / uuid4().hex
        run = AngleSeries(
            folder, [first, *(path for path in job.references if path != first)],
            engine, self._catalog_backgrounds.get(key), confirmed=continuous,
        )
        if existing:
            result = self._import_catalog_series_angle(run, Path(existing))
            if result.get("error"):
                return result
            self._persist_catalog_series(key, run)
            return {**result, "reused_current": True}
        self._persist_catalog_series(key, run)
        return self.next_catalog_series_angle(key)

    def confirm_catalog_series_anchor(self, key: str) -> dict:
        run = self._get_catalog_series(key)
        if not run or len(run.results) != 1 or run.confirmed:
            return {"error": "Primero revisa la primera imagen de la serie."}
        run.confirmed = True
        self._persist_catalog_series(key, run)
        return self.next_catalog_series_angle(key)

    def next_catalog_series_angle(self, key: str) -> dict:
        run = self._get_catalog_series(key)
        if run is None:
            return {"error": "Primero inicia una serie de ángulos."}
        index = len(run.results)
        if run.pending or index >= len(run.angles) or (index and not run.confirmed):
            return {"series": run.describe()}
        return self._generate_catalog_series_angle(key, run, index)

    def regenerate_catalog_series_angle(self, key: str, index: int, engine: str) -> dict:
        run = self._get_catalog_series(key)
        if not run or type(index) is not int or not 0 <= index < len(run.results):
            return {"error": "Elige un ángulo que ya tenga resultado."}
        if run.pending:
            return {"error": "Importa o cancela el ángulo pendiente antes de regenerar."}
        if engine not in self.available_generators():
            return {"error": "El motor seleccionado no está disponible."}
        run.engine = engine
        return self._generate_catalog_series_angle(key, run, index)

    def cancel_catalog_series_pending(self, key: str) -> dict:
        run = self._get_catalog_series(key)
        if not run:
            return {"error": "Esta serie ya no está disponible."}
        if run.pending:
            from app.chrome_bridge import bridge
            bridge.cancel(run.pending)
        run.pending = None
        run.pending_index = None
        self._persist_catalog_series(key, run)
        return {"series": run.describe()}

    def open_catalog_series_results(self, key: str) -> dict:
        run = self._get_catalog_series(key)
        directory = run.folder / "resultados" if run else None
        if directory is None or not directory.is_dir():
            return {"error": "Todavía no hay resultados guardados."}
        try:
            os.startfile(directory)
        except (AttributeError, OSError):
            return {"error": "No se pudo abrir la carpeta de resultados."}
        return {}

    def _generate_catalog_series_angle(self, key: str, run: AngleSeries, index: int) -> dict:
        angle = run.angles[index]
        job = self._jobs[key]
        stage = run.folder / "intentos" / f"{index + 1:03d}-{uuid4().hex[:8]}"
        try:
            generator = self._generator(stage, run.engine)
            dimensions = photo_dimensions(angle)
            shot = self.store.catalog_shot(str(angle))
            cleaned = self._catalog_cleaned_photo(key, angle)
            stored = self._catalog_sheet(key)
            with TemporaryDirectory() as temporary:
                camera_photo = upright_reference(angle, Path(temporary))
                if run.results:
                    sources = [camera_photo, run.anchor or run.results[0]]
                    if cleaned:
                        sources.append(cleaned)
                    names = self._attachment_names(generator, sources)
                    prompt = continuity_prompt(names[0], names[1], *dimensions,
                                               details=garment_lock(stored) if stored else "",
                                               cleanup_reference=names[2] if cleaned else None, shot=shot)
                else:
                    references = [camera_photo, *(photo for photo in run.angles if photo != angle)]
                    if cleaned:
                        references.append(cleaned)
                    sources = references.copy()
                    if run.background:
                        background = Path(temporary) / "dbla-ambiente.png"
                        with Image.open(run.background) as image:
                            ImageOps.exif_transpose(image).convert("RGB").save(background)
                        sources.append(background)
                    names = self._attachment_names(generator, sources)
                    angle_job = replace(job, primary=angle, references=references)
                    sheet = stored or _placeholder_sheet(key, "", angle_job)
                    sheet = replace(sheet, view="preserve the attached viewpoint")
                    prompt = build_prompt_text(angle_job, sheet, DEFAULT_SCENE,
                                               source_is_cut=self.store.crop_choice(
                                                   self._catalog_crop_key(job, angle)) == "same_crop",
                                               background_name=names[-1] if run.background else None,
                                               angle_reference=names[0], dimensions=dimensions, shot=shot,
                                               cleanup_reference=names[len(references) - 1] if cleaned else None)
                result = generator.generate(prompt, sources, stage / "resultado.png")
                if result.image:
                    saved = self._save_catalog_series_angle(run, result.image, index)
                    self._persist_catalog_series(key, run)
                    return saved
        except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError):
            return {"error": "No se pudo preparar o guardar este ángulo.", "series": run.describe()}
        if result.error:
            return {"error": result.error, "series": run.describe()}
        run.pending = stage
        run.pending_index = index
        self._persist_catalog_series(key, run)
        return {"staged_in": str(stage), "series": run.describe()}

    def preview_catalog_series_angle(self, key: str, index: int) -> str:
        run = self._get_catalog_series(key)
        if not run or type(index) is not int or not 0 <= index < len(run.results):
            return ""
        return self._preview_path(run.results[index])

    def use_series_as_main(self, key: str, index: int) -> dict:
        run = self._get_catalog_series(key)
        job = self._jobs.get(key)
        if (not run or not job or run.pending or type(index) is not int or not 0 <= index < len(run.results)
                or run.angles[index] not in job.references or not run.results[index].is_file()):
            return {"error": "Ángulo no disponible. / Angle unavailable."}
        self.store.select_catalog_photo(key, run.angles[index])
        return self.attach_result(key, run.results[index], run.angles[index])

    def catalog_series_framing_changed(self, key: str, index: int) -> bool:
        run = self._get_catalog_series(key)
        return bool(run and type(index) is int and 0 <= index < len(run.results)
                    and aspect_ratio_changed(run.angles[index], run.results[index]))

    def choose_catalog_series_image(self, key: str) -> dict:
        run = self._get_catalog_series(key)
        if not run or not run.pending:
            return {"error": "No hay un ángulo pendiente de importar."}
        path = self._pick_image(run.pending) if self._pick_image else None
        if path is None:
            return {"cancelled": True}
        result = self._import_catalog_series_angle(run, path)
        if not result.get("error"):
            self._persist_catalog_series(key, run)
        return result

    def _import_catalog_series_angle(self, run: AngleSeries, path: Path) -> dict:
        try:
            return self._save_catalog_series_angle(run, path, run.pending_index)
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "La imagen del ángulo todavía no se puede leer."}

    def _save_catalog_series_angle(self, run: AngleSeries, source: Path, index: int | None) -> dict:
        if index is None:
            index = len(run.results)
        replacing = index < len(run.results)
        directory = run.folder / "resultados"
        snapshot = self._snapshot(source, directory)
        version = f"-{uuid4().hex[:8]}" if replacing else ""
        target = directory / f"{index + 1:03d}-{run.angles[index].stem}{version}{snapshot.suffix}"
        if target.exists():
            target = target.with_stem(f"{target.stem}-{uuid4().hex[:8]}")
        snapshot.rename(target)
        if replacing:
            run.results[index] = target
        else:
            run.results.append(target)
        if run.anchor is None:
            run.anchor = target
        run.pending = None
        run.pending_index = None
        return {"series": run.describe(), "replaced": replacing, "saved_index": index}

    def generator_name(self) -> str:
        name = self.settings.generator
        return name if name in self.available_generators() else "manual"

    @staticmethod
    def open_chatgpt() -> bool:
        try:
            return webbrowser.open_new_tab("https://chatgpt.com/")
        except (OSError, webbrowser.Error):
            return False

    def connect_chrome(self) -> dict:
        return self.extension_open_site("gemini" if self.generator_name() == "gemini_web" else "chatgpt")

    def extension_folder(self) -> dict:
        from app.chrome_bridge import EXTENSION, bridge
        if not hasattr(bridge, "server"):
            return {"error": "DBLA Chrome connection unavailable."}
        os.startfile(EXTENSION)
        return {"path": str(EXTENSION)}

    def extension_setup(self) -> dict:
        from time import monotonic
        from app.chrome_bridge import EXTENSION, bridge
        if not hasattr(bridge, "server"):
            return {"error": "DBLA Chrome connection unavailable."}
        now = monotonic()
        connected = any(now - seen <= 10 for seen in bridge.last_seen.values())
        return {"path": str(EXTENSION), "connected": connected,
                "outdated": connected and bridge.seen_build is not None and bridge.seen_build != bridge.build}

    def extension_copy_path(self) -> dict:
        from app.chrome_bridge import EXTENSION
        try:
            self._copy_to_clipboard(str(EXTENSION).encode("utf-8"))
        except (OSError, subprocess.SubprocessError):
            return {"error": "El portapapeles está ocupado. Inténtalo de nuevo. / The clipboard is busy. Try again.", "path": str(EXTENSION)}
        return {"copied": True}

    @staticmethod
    def _open_in_chrome(url: str) -> dict:
        from app.chrome_connection import chrome_path
        chrome = chrome_path()
        if not chrome:
            return {"error": "Chrome no encontrado / Chrome not found."}
        try:
            subprocess.Popen([str(chrome), url])
        except OSError:
            return {"error": "No se pudo abrir Chrome / Could not open Chrome."}
        return {"opened": True}

    def extension_open_chrome(self) -> dict:
        # Chrome ignores chrome:// URLs on the command line, so the user pastes it instead.
        try:
            self._copy_to_clipboard(b"chrome://extensions")
        except (OSError, subprocess.SubprocessError):
            return {**self._open_in_chrome("about:blank"), "copied": False,
                    "error": "El portapapeles está ocupado. Inténtalo de nuevo. / The clipboard is busy. Try again."}
        return {**self._open_in_chrome("about:blank"), "copied": True}

    def extension_open_site(self, site: str) -> dict:
        return self._open_in_chrome("https://gemini.google.com/app" if site == "gemini" else "https://chatgpt.com/")

    def _close_clipboard_panel(self):
        panel, self._clipboard_panel = self._clipboard_panel, None
        if panel:
            panel.destroy()

    def show_clipboard_panel(self, mode: str, key: str | None = None) -> dict:
        import webview
        from app.clipboard_panel import ClipboardPanel

        directory = self._chatgpt_download_folder(mode, key)
        if not directory:
            return {"error": "No active job."}
        self._close_clipboard_panel()
        actions = ClipboardPanel(self, mode, key, directory)
        site = directory.parent / "site.txt"
        gemini = site.is_file() and site.read_text(encoding="utf-8").strip().lower() == "gemini"
        panel = webview.create_window(
            "DBLA · Gemini" if gemini else "DBLA · ChatGPT", str(Path(__file__).resolve().parent.parent / "web" / "clipboard.html"),
            js_api=actions, width=362, height=230, min_size=(340, 220), on_top=True,
            focus=False, background_color="#f7f5f1",
        )
        self._clipboard_panel = panel

        def closed():
            if self._clipboard_panel is panel:
                self._clipboard_panel = None

        panel.events.closed += closed
        return {"opened": True}

    def recover_catalog_chat(self, key: str, url: str) -> dict:
        from app.chrome_bridge import bridge
        match = re.fullmatch(r"https://chatgpt\.com(/c/[a-zA-Z0-9_-]{6,128})/?", url.strip())
        if not match:
            return {"error": "Usa el enlace privado del chat. / Use the original chat URL (https://chatgpt.com/c/…)."}
        run = self._get_catalog_series(key)
        if not run or run.engine != "chatgpt_web" or not run.pending or not bridge.recover(run.pending, match[1]):
            return {"error": "Revisa el ángulo pendiente. / Check the pending angle."}
        result = self._open_in_chrome(url.strip().rstrip("/") + "#dbla-recover")
        if result.get("error"):
            bridge.cancel(run.pending)
        return result

    def prepare_chatgpt_tab(self, mode: str, key: str | None = None, auto_send: bool = False) -> dict:
        directory = self._chatgpt_download_folder(mode, key)
        if directory is None:
            return {"opened": False, "attached": 0, "prepared": False, "step": "files"}
        if mode == "series" and auto_send:
            run = self._get_catalog_series(key)
            if run and run.confirmed and run.pending_index == len(run.results):
                return fill_chatgpt_draft(directory.parent, self.settings.chatgpt_chrome_profile, auto_send=True)
        return fill_chatgpt_draft(directory.parent, self.settings.chatgpt_chrome_profile)

    def _chatgpt_download_folder(self, mode: str, key: str | None) -> Path | None:
        if mode == "catalog" and key in self._jobs:
            staging = self._chatgpt_catalog_runs.get(key)
        elif mode == "client":
            staging = self._client_run
        elif mode == "reference":
            staging = self._reference_run
        elif mode == "series":
            run = self._get_catalog_series(key)
            staging = run.pending if run else None
        else:
            return None
        if staging is not None:
            directory = staging / DOWNLOAD_DIR
            if directory.is_dir():
                return directory
        return None

    def open_chatgpt_download_folder(self, mode: str, key: str | None = None) -> dict:
        directory = self._chatgpt_download_folder(mode, key)
        if directory is None:
            return {"error": "La carpeta de descarga no está disponible. / Download folder is unavailable."}
        try:
            os.startfile(directory)
        except (AttributeError, OSError):
            return {"error": "No se pudo abrir el Explorador. / Could not open File Explorer."}
        return {"path": str(directory)}

    def open_chatgpt_reference_folder(self, mode: str, key: str | None = None) -> dict:
        download = self._chatgpt_download_folder(mode, key)
        directory = download.parent / "references" if download else None
        if directory is None or not directory.is_dir():
            return {"error": "No se encontraron las fotos. / The reference photos were not found."}
        try:
            os.startfile(directory)
        except (AttributeError, OSError):
            return {"error": "No se pudo abrir la carpeta. / Could not open the folder."}
        return {"path": str(directory)}

    def copy_chatgpt_photos(self, mode: str, key: str | None = None) -> dict:
        directory = self._chatgpt_download_folder(mode, key)
        if directory is None:
            return {"error": "No hay trabajo activo. / No active job."}
        try:
            photos = sorted(str(path.resolve()) for path in (directory.parent / "references").iterdir()
                            if path.is_file() and path.suffix.lower() in {".jpg", ".png"})
            if not photos:
                return {"error": "No hay fotos preparadas. / No prepared photos."}
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command",
                 "$ErrorActionPreference = 'Stop'; Add-Type -AssemblyName System.Windows.Forms; "
                 "$files = New-Object System.Collections.Specialized.StringCollection; "
                 "$files.AddRange([string[]](ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd()))); "
                 "[Windows.Forms.Clipboard]::SetFileDropList($files)"],
                input=json.dumps(photos).encode("ascii"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True, timeout=8,
            )
        except (OSError, subprocess.SubprocessError):
            return {"error": "No se pudieron copiar las fotos. / Could not copy photos."}
        return {"count": len(photos)}

    def copy_chatgpt_prompt(self, mode: str, key: str | None = None) -> dict:
        directory = self._chatgpt_download_folder(mode, key)
        if directory is None:
            return {"error": "No se encontró el intento actual. / The current run was not found."}
        prompt = directory.parent / "prompt.txt"
        try:
            self._copy_to_clipboard(prompt.read_bytes())
        except (OSError, subprocess.SubprocessError):
            return {"path": str(prompt), "error": "No se pudo copiar el prompt. / Could not copy the prompt."}
        return {"path": str(prompt)}

    def copy_chatgpt_download_path(self, mode: str, key: str | None = None) -> dict:
        directory = self._chatgpt_download_folder(mode, key)
        if directory is None:
            return {"error": "La carpeta de descarga no está disponible. / Download folder is unavailable."}
        try:
            self._copy_to_clipboard(str(directory).encode("utf-8"))
        except (OSError, subprocess.SubprocessError):
            return {"error": "No se pudo copiar la ruta de descarga. / Could not copy the download path."}
        return {"path": str(directory)}

    @staticmethod
    def _copy_to_clipboard(content: bytes) -> None:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command",
             "$ErrorActionPreference = 'Stop'; "
             "[Console]::InputEncoding = [Text.UTF8Encoding]::new($false); "
             "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
            input=content, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True, timeout=8,
        )

    def import_chatgpt_download(self, mode: str, key: str | None = None) -> dict:
        """Import a completed automatic or manual download from this job only."""
        directory = self._chatgpt_download_folder(mode, key)
        if directory is None:
            return {"pending": True}
        if mode == "catalog":
            row = self.store.get(key)
            if row and row.state is State.NEEDS_PHOTO:
                self._chatgpt_catalog_runs.pop(key, None)
                return {"error": "El trabajo ya no acepta importación automática. / This job no longer accepts automatic import."}
        try:
            images = [
                path for path in directory.iterdir()
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
            ]
            if len(images) > 1:
                return {"error": "Hay varias descargas. Elige el archivo exacto. / Multiple downloads. Choose the exact file."}
            if not images:
                return {"pending": True, "manual": True} if (directory / ".manual").exists() else {"pending": True}
            source = images[0]
            if mode == "series":
                result = self._import_catalog_series_angle(self._angle_series[key], source)
                if not result.get("error"):
                    self._persist_catalog_series(key, self._angle_series[key])
            elif mode == "catalog":
                result = self._import_catalog_image(key, source)
                if not result.get("error"):
                    self._chatgpt_catalog_runs.pop(key, None)
            else:
                snapshot = self._snapshot(source, directory.parent)
                result = self._client_result(snapshot) if mode == "client" else self._set_reference_candidate(snapshot)
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"pending": True}
        if result.get("error"):
            return {"pending": True, "warning": result["error"]} if mode == "series" else {"pending": True}
        return result

    def available_generators(self) -> list[str]:
        return [
            item for item in GENERATORS
            if (item != "chrome" or self.settings.chrome_profile)
            and (item not in {"openai", "gemini"} or self._preferences.key(item))
        ]

    def preferences(self) -> dict:
        try:
            statuses = {provider: self._preferences.key_status(provider) for provider in VARIABLES}
            return {
                "version": version(),
                "inbox": str(self.settings.inbox),
                "output": str(self.settings.output),
                "update_folder": self._preferences.folders().get("update_folder", ""),
                "language": self._preferences.language(),
                "guided_tour_seen": self._preferences.tour_seen(),
                "keys": statuses,
                "supervisors": ["local", *(name for name in ("openai", "claude")
                                               if statuses[name] != "missing")],
                "generators": self.available_generators(),
            }
        except Exception as error:
            return {
                "version": version(),
                "inbox": str(self.settings.inbox) if self.settings.inbox else "",
                "output": str(self.settings.output) if self.settings.output else "",
                "update_folder": "",
                "language": "es",
                "guided_tour_seen": False,
                "keys": {},
                "supervisors": ["local"],
                "generators": ["manual"],
                "_error": str(error),
            }

    def mark_guided_tour_seen(self) -> dict:
        try:
            self._preferences.mark_tour_seen()
        except OSError:
            return {"error": "No se pudo guardar la preferencia. / Could not save the preference."}
        return {}

    def install_app_update(self) -> dict:
        result = install_update(self._config_path, self._preferences.language())
        if result.get("updated") and self._close_after_update:
            timer = Timer(1, self._close_after_update)
            timer.daemon = True
            timer.start()
        return result

    def check_app_update(self) -> dict:
        """Comprueba si hay una actualización disponible sin instalar nada.

        Retorna información sobre la versión actual, la disponible y el tamaño.
        """
        return check_update(self._config_path, self._preferences.language())

    def set_language(self, language: str) -> dict:
        try:
            self._preferences.set_language(language)
        except (OSError, ValueError):
            return {"error": "No se pudo guardar el idioma. / Could not save the language."}
        return self.preferences()

    def update_api_key(self, provider: str, secret: str | None) -> dict:
        try:
            if secret is None:
                self._preferences.remove_key(provider)
            else:
                self._preferences.save_key(provider, secret)
        except Exception:
            return {"error": "No se pudo actualizar la clave. / Could not update the API key."}
        return self.preferences()

    def supervise(self, provider: str, mode: str, key: str | None = None,
                  client_permission: bool = False) -> dict:
        language = self._preferences.language()
        secret = self._preferences.key(provider) if provider in {"openai", "claude"} else ""
        if provider != "local" and not secret:
            return {"error": "Supervisor sin clave. / Supervisor requires an API key."}
        sources = []
        if mode == "catalog" and key in self._jobs:
            result = self._result_path(key)
            job = self._jobs[key]
            sources = [(f"Dress angle {i}", path) for i, path in enumerate(job.references, 1)]
        elif mode == "client":
            if provider != "local" and client_permission is not True:
                return {"error": "Confirma el permiso de la clienta. / Confirm the client's permission."}
            result = self._client_image_result
            sources = [(label, self._client_images[role]) for role, label in
                       (("clienta", "Client photo"), ("vestido", "Dress reference"))
                       if role in self._client_images]
        elif mode == "reference":
            result = self._reference_candidate or self._saved_reference
            if self._reference_folder and self._reference_metadata:
                sources = [(f"Dress angle {i}", self._reference_folder / name)
                           for i, name in enumerate(self._reference_metadata["angles"], 1)]
        else:
            return {"error": "Selecciona un trabajo. / Select a job."}
        if not result:
            return {"error": "Genera o importa un resultado. / Generate or import a result."}
        if provider != "local" and len(sources) > 8:
            return {"error": "La revisión remota admite hasta 8 referencias. / Remote review accepts up to 8 references."}
        feedback = review(provider, secret, mode, sources, Path(result), language)
        if provider == "local" and mode == "catalog" and "text" in feedback:
            report = self.open_job(key).get("report")
            if report:
                labels = ("Textura de piel", "Halo de marca de agua") if language == "es" else (
                    "Skin texture", "Watermark ghost",
                )
                values = (report["skin"]["value"], report["watermark"]["value"])
                measurements = [
                    f"{label}: {value:.1f}" if value is not None else f"{label}: —"
                    for label, value in zip(labels, values)
                ]
                feedback["text"] += "\n\n" + "\n".join(measurements)
        return feedback

    def collect_result(self, key: str) -> dict:
        """Import a stable copy so replacing a staged file cannot change a reviewed image."""
        if key not in self._jobs:
            return {"error": "El trabajo ya no está en la bandeja."}
        staging = self._staging(key)
        from app.generators.manual import ManualGenerator
        result = ManualGenerator(staging).collect()
        if result.image is None:
            return {"error": f"Guarda el archivo como result o resultado en {staging}."}
        return self._import_catalog_image(key, result.image)

    def choose_result(self, key: str) -> dict:
        if key not in self._jobs:
            return {"error": "El trabajo ya no está en la bandeja."}
        path = self._pick_image(self._staging(key)) if self._pick_image else None
        if path is None:
            return {"cancelled": True}
        result = self._import_catalog_image(key, path)
        if not result.get("error"):
            self._chatgpt_catalog_runs.pop(key, None)
        return result

    @staticmethod
    def _snapshot(source: Path, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        draft = directory / uuid4().hex
        try:
            shutil.copyfile(source, draft)
            target = draft.with_suffix(image_suffix(draft))
            draft.rename(target)
            return target
        finally:
            draft.unlink(missing_ok=True)

    def choose_client_image(self, role: str, from_library: bool = False) -> dict:
        if role not in {"clienta", "vestido"}:
            return {"error": "Selecciona una foto de la clienta o del vestido."}
        directory = self.settings.inbox if role == "vestido" else None
        if role == "vestido" and from_library:
            directory = self._reference_library()
            if not any(path.suffix.lower() in IMAGE_SUFFIXES for path in directory.rglob("*") if path.is_file()):
                directory = self.settings.work / "referencias-vestidos"
                if not any(path.suffix.lower() in IMAGE_SUFFIXES for path in directory.glob("*") if path.is_file()):
                    return {"error": "Todavía no hay referencias de vestido guardadas."}
        path = self._pick_image(directory) if self._pick_image else None
        if path is None:
            return {"cancelled": True}
        return self._set_client_image(role, path)

    def use_catalog_for_client(self, key: str) -> dict:
        job = self._jobs.get(key)
        if job is None:
            return {"error": "No se encontró el vestido. / The dress was not found."}
        reference = self._catalog_library_reference(job) if key in self._catalog_use_library else None
        source = reference or self._catalog_primary_angle(job)
        return self._set_client_image("vestido", source)

    def _set_client_image(self, role: str, path: Path) -> dict:
        try:
            image_suffix(path)
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudo leer la foto seleccionada."}
        preview = self._preview_path(path)
        if not preview:
            return {"error": "No se pudo mostrar la foto seleccionada."}
        self._client_images[role] = path
        self._client_run = None
        self._client_image_result = None
        self._client_fit_sheet = None
        return {"filename": path.name, "preview": preview}

    def clear_client_sample(self) -> None:
        self._client_images.clear()
        self._client_run = None
        self._client_image_result = None
        self._client_fit_sheet = None

    def open_client_fit_sheet(self) -> dict:
        if self._client_fit_sheet is None:
            return {"error": "Generate a Fit Preview first."}
        try:
            os.startfile(self._client_fit_sheet)
        except OSError:
            return {"error": "Could not open the fit review sheet."}
        return {"path": str(self._client_fit_sheet)}

    @staticmethod
    def preview_client_fit(measurements: dict) -> dict:
        try:
            return fit_report(measurements)
        except ValueError as exc:
            return {"error": str(exc)}

    def generate_client_sample(self, engine: str, consent: bool, measurements: dict | None = None) -> dict:
        if not all(role in self._client_images for role in ("clienta", "vestido")):
            return {"error": "Selecciona las dos fotos antes de generar la muestra."}
        if engine not in self.available_generators():
            return {"error": "El generador seleccionado no está disponible."}
        if engine != "manual" and consent is not True:
            return {"error": "Confirma el permiso de la clienta para enviar su foto al generador."}
        root = (self.settings.output / "Muestras-clienta" if self.settings.custom_output or measurements is not None
                else self.settings.work / "muestras-clienta")
        run = root / uuid4().hex
        self._client_run = None
        self._client_fit_sheet = None
        sources = [self._client_images[role] for role in ("clienta", "vestido")]
        prompt = CLIENT_PROMPT
        report = None
        if measurements is not None:
            report = self.preview_client_fit(measurements)
            if "error" in report:
                return report
            prompt += fit_prompt(report)
        try:
            run.mkdir(parents=True)
            if report is not None:
                (run / "fit-review.txt").write_text(fit_sheet(report), encoding="utf-8")
            generator = self._generator(run, engine)
            if engine == "manual" or engine in BROWSER_ENGINES:
                with TemporaryDirectory() as directory:
                    named = []
                    for role, source in zip(("01-clienta", "02-vestido"), sources):
                        reference = Path(directory) / (role + image_suffix(source))
                        shutil.copyfile(source, reference)
                        named.append(reference)
                    result = generator.generate(prompt, named, run / "muestra.png")
            else:
                result = generator.generate(prompt, sources, run / "muestra.png")
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudieron preparar las fotos de la muestra."}
        if result.error:
            return {"error": result.error}
        if report is not None:
            self._client_fit_sheet = run / "fit-review.txt"
        if result.image is None:
            self._client_run = run
            return {"staged_in": str(run), "preview": "", "fit_sheet": report is not None}
        return {**self._client_result(result.image), "fit_sheet": report is not None}

    # --- Hub API (delegado a HubApi) ---

    # Los métodos de HubApi se heredan y funcionan igual
    # (scan_hub, open_hub, create_hub, etc.)

    # --- Helpers legacy que aún no se han migrado ---

    def attach_result(self, key: str, image: Path | str, angle: Path | None = None) -> dict:
        """Record the result and its source so the catalog can open it for review."""
        self.store.set_state(key, State.GENERATED, str(Path(image)), source_angle=angle)
        return {"key": key, "image": str(image), "result": str(image), "state": State.GENERATED.value}

    def run_checks(self, key: str, region: list[float] | None = None) -> dict:
        result = self._result_path(key)
        row = self.store.get(key)
        if not result or row is None:
            return {"error": f"{key} has no result to check yet"}
        if row.state not in CHECKABLE:
            return {"error": "El estado actual no admite comprobaciones."}
        skin = skin_check.measure(result, tuple(region) if region else None)
        ghost = artifacts.watermark_ghost(result)
        report = {
            "skin": {"value": skin.value, "verdict": skin.verdict,
                     "anchored_on": skin.anchored_on, "floor": skin_check.REAL_FLOOR},
            "watermark": {"value": ghost,
                          "verdict": ("not measurable" if ghost is None
                                      else "clean" if ghost < artifacts.SKY_CLEAN else "ghost found"),
                          "clean_below": artifacts.SKY_CLEAN},
        }
        self.store.set_state(key, State.CHECKED, json.dumps(report))
        self.store.set_state(key, State.NEEDS_REVIEW)
        return report

    def choose_crop(self, key: str, choice: str) -> dict:
        if choice not in CROP_CHOICES:
            return {"error": f"{choice} is not a choice"}
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        angle = self._catalog_primary_angle(job)
        self.store.save_crop_choice(self._catalog_crop_key(job, angle), choice)
        if choice == "needs_photo":
            ask = MISSING_SHOT.get(view_of(self._catalog_primary_angle(job)), MISSING_SHOT["front"])
            self.store.set_state(key, State.NEEDS_PHOTO, ask)
            return {"key": key, "state": State.NEEDS_PHOTO.value, "ask_for": ask}
        row = self.store.get(key)
        if row and row.state is State.NEEDS_PHOTO:
            self.store.set_state(key, State.NEW)
            return {"key": key, "state": State.NEW.value}
        return {"key": key, "state": row.state.value if row else State.NEW.value}

    def approve(self, key: str) -> dict:
        return self.delivery.approve(key)

    def reject(self, key: str, reasons: list[str]) -> dict:
        return self.delivery.reject(key, reasons)

    def reset_catalog_set(self, key: str) -> dict:
        """Resetea un set/carpeta al estado NEW como si nunca se hubiera procesado.

        Se usa para desbloquear un set que quedó en limbo tras un proceso fallido
        y permitir volver a trabajarlo desde cero.
        """
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        try:
            self.store.reset_state(key)
        except KeyError:
            return {"error": f"{key} is not registered in the store"}
        # Limpiar cachés en memoria de esta sesión
        self._chatgpt_catalog_runs.pop(key, None)
        self._catalog_backgrounds.pop(key, None)
        self._catalog_use_library.discard(key)
        self._pending_catalog_angles.pop(key, None)
        # Forzar re-escaneo para que el job aparezca como nuevo
        self._scan_inbox()
        return {"key": key, "state": State.NEW.value, "reset": True}

    def set_catalog_visual_reference(self, key: str, photo_data: str | None) -> dict:
        """Establece o elimina la foto de referencia visual maestra para un set específico.

        Cada set (carpeta del inbox) puede tener su propia referencia visual maestra
        que se usará automáticamente en todas las generaciones de ese set.

        `photo_data` puede ser:
        - Una cadena base64 con los datos de la imagen (desde el frontend)
        - None para limpiar la referencia guardada
        """
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        try:
            if photo_data:
                # Decodificar base64 y guardar en ubicación persistente
                import base64 as _b64
                decoded = _b64.b64decode(photo_data)
                ref_dir = self.settings.work / "visual-references"
                ref_dir.mkdir(parents=True, exist_ok=True)
                safe_key = key.replace("/", "__").replace("\\", "__")
                ref_path = ref_dir / f"{safe_key}-visual.png"
                ref_path.write_bytes(decoded)
                self.store.set_visual_reference(key, ref_path)
                return {"key": key, "visual_reference": ref_path.name, "set": True}
            else:
                self.store.clear_visual_reference(key)
                return {"key": key, "visual_reference": None, "cleared": True}
        except OSError:
            return {"error": "No se pudo guardar la referencia visual."}

    def _generator(self, staging: Path, engine: str):
        if engine == "manual":
            from app.generators.manual import ManualGenerator
            return ManualGenerator(staging)
        elif engine == "chatgpt_web":
            from app.generators.chatgpt_web import ChatGPTWebGenerator
            return ChatGPTWebGenerator(staging)
        elif engine == "gemini_web":
            from app.generators.gemini_web import GeminiWebGenerator
            return GeminiWebGenerator(staging)
        elif engine == "chrome":
            from app.generators.chrome import ChromeGenerator
            return ChromeGenerator(self.settings.chrome_profile)
        elif engine == "gemini":
            from app.generators.gemini import GeminiGenerator
            return GeminiGenerator(key=self._preferences.key("gemini"))
        elif engine == "openai":
            from app.generators.openai_images import OpenAIImageGenerator
            return OpenAIImageGenerator(key=self._preferences.key("openai"))
        raise ValueError(f"Unknown generator: {engine}")

    def _reference_library(self) -> Path:
        return (self.settings.output / "Referencias" if self.settings.custom_output
                else self.settings.work / "referencias-vestidos")

    @staticmethod
    def _reference_filename_stem(folder: Path) -> str:
        set_name = "".join(folder.parent.name.lower().split())
        dress = "".join(folder.name.lower().split())
        if set_name.isdecimal():
            set_name = "set" + set_name
        return f"{set_name}-{dress}" if set_name else dress

    def _scan_reference_folder(self, folder: Path) -> dict:
        try:
            angles, unreadable = scan_angles(folder)
        except OSError:
            return {"error": "No se pudo leer la carpeta seleccionada."}
        self._reference_folder = folder
        self._reference_run = None
        self._reference_candidate = None
        self._saved_reference = None
        return {"name": folder.name, "filename_stem": self._reference_filename_stem(folder),
                "angles": [path.name for path in angles], "unreadable": unreadable,
                "primary": preferred_angle(angles)}

    def _set_reference_candidate(self, path: Path) -> dict:
        preview = self._preview_path(path)
        if not preview:
            return {"error": "No se pudo mostrar la referencia generada."}
        try:
            suffix = image_suffix(path)
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudo determinar el formato de la referencia."}
        self._reference_candidate = path
        self._reference_run = path.parent
        stem = self._reference_filename_stem(self._reference_folder)
        return {"preview": preview, "filename": stem + suffix, "candidate": str(path)}

    def choose_client_result(self) -> dict:
        if self._client_run is None:
            return {"error": "Primero prepara la muestra. / Prepare the preview first."}
        path = self._pick_image(self._client_run) if self._pick_image else None
        if path is None:
            return {"cancelled": True}
        try:
            return self._client_result(self._snapshot(path, self._client_run))
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudo leer la imagen seleccionada."}

    def _client_result(self, snapshot: Path) -> dict:
        preview = self._preview_path(snapshot)
        if not preview:
            return {"error": "No se pudo mostrar la muestra generada."}
        self._client_image_result = snapshot
        self._client_run = snapshot.parent
        return {"preview": preview, "result": str(snapshot), "path": str(snapshot)}

    def _import_catalog_image(self, key: str, source: Path) -> dict:
        try:
            snapshot = self._snapshot(source, self._staging(key))
        except (OSError, ValueError, Image.DecompressionBombError):
            return {"error": "No se pudo leer la imagen. Comprueba que haya terminado de copiarse."}
        angle = self._pending_catalog_angles.get(key)
        result = self.attach_result(key, snapshot, angle)
        self._pending_catalog_angles.pop(key, None)
        return {**result, "result": str(snapshot), "filename": source.name}

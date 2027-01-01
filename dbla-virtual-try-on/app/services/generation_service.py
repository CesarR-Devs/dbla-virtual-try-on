"""Servicio de generación: orquestación de adaptadores, prompts, series de ángulos."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional
from uuid import uuid4

from app.generators import AdapterFactory, GenResult
from app.locksheet import LockSheet, load as load_sheet
from app.prompt import build as build_prompt_text
from app.dress_views import DressViews
from app.angle_series import AngleSeries, continuity_prompt
from app.dress_reference import build_prompt as build_reference_prompt, preferred_angle, scan_angles
from app.settings import Settings
from app.store import State, Store
from app.scanner import Job

DEFAULT_SCENE = "a tropical lawn in soft late-afternoon light"


class GenerationService:
    """Orquesta la preparación, generación y gestión de series de ángulos."""

    def __init__(self, settings: Settings, store: Store, adapter_factory: AdapterFactory, jobs: Dict[str, Job]):
        self.settings = settings
        self.store = store
        self.adapter_factory = adapter_factory
        self._jobs = jobs
        self._views = DressViews(settings.work / "dress-views")
        self._views_lock = None  # Se inicializa desde Api si se necesita
        self._angle_series: Dict[str, AngleSeries] = {}
        self._chatgpt_catalog_runs: Dict[str, Path] = {}
        self._catalog_backgrounds: Dict[str, Path] = {}
        self._catalog_use_library: set[str] = set()
        self._pending_catalog_angles: Dict[str, Path] = {}

    def update_jobs(self, jobs: Dict[str, Job]) -> None:
        """Actualiza la referencia a jobs (llamado tras re-escaneo)."""
        self._jobs = jobs

    # --- Preparación ---

    def prepare(self, key: str, references: Optional[List[Path]] = None,
                override_primary: Optional[Path] = None,
                extra_instructions: Optional[str] = None,
                model_reference: Optional[Path] = None,
                visual_reference: Optional[Path] = None) -> Dict:
        """Prepara referencias y prompt en staging para un job.

        Si `override_primary` se proporciona, se usa en lugar de `job.primary`
        como primera referencia (útil para la imagen limpia de la limpieza F1b).
        Si `extra_instructions` se proporciona, se añade al prompt de generación.
        Si `model_reference` se proporciona, se usa como referencia de identidad de la modelo.
        Si `visual_reference` se proporciona, se usa como guía de estilo y consistencia visual.
        """
        job = self._get_job(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}

        # Usar referencias del job si no se pasan
        refs = references or job.references
        if not refs:
            return {"error": "No hay referencias para este job"}

        # Si hay override de imagen primaria (ej. imagen limpia de limpieza), usarla
        if override_primary is not None and override_primary.is_file():
            refs = [override_primary] + [r for r in refs if r != override_primary]

        # Crear staging
        staging = self.settings.work / "staging" / key.replace("/", "__")
        staging.mkdir(parents=True, exist_ok=True)
        (staging / "references").mkdir(exist_ok=True)

        # Copiar referencias
        for index, ref in enumerate(refs, start=1):
            target = staging / "references" / f"{index:03d}{ref.suffix}"
            target.write_bytes(ref.read_bytes())

        # Si hay modelo de referencia, copiarla también como primera referencia
        model_ref_path = None
        if model_reference is not None and model_reference.is_file():
            model_ref_path = staging / "references" / f"000{model_reference.suffix}"
            model_ref_path.write_bytes(model_reference.read_bytes())

        # Si hay referencia visual, copiarla como primera referencia
        visual_ref_path = None
        if visual_reference is not None and visual_reference.is_file():
            visual_ref_path = staging / "references" / f"000-visual{visual_reference.suffix}"
            visual_ref_path.write_bytes(visual_reference.read_bytes())

        # Construir prompt con locksheet si existe
        locksheet = self._load_locksheet(key, job)
        cut = self.settings.work and True  # placeholder; se ajusta desde window.py si es necesario
        prompt = build_prompt_text(
            job=job,
            sheet=locksheet,
            scene=DEFAULT_SCENE,
            source_is_cut=False,
            extra_instructions=extra_instructions,
            model_reference=str(model_ref_path) if model_ref_path else None,
            visual_reference=str(visual_ref_path) if visual_ref_path else None,
        )
        (staging / "prompt.txt").write_text(prompt, encoding="utf-8")

        return {"staging": str(staging), "prompt": prompt, "references": len(refs)}

    def _get_job(self, key: str) -> Optional[Job]:
        return self._jobs.get(key)

    def _load_locksheet(self, key: str, job: Optional[Job]) -> Optional[LockSheet]:
        """Carga locksheet existente o crea uno provisional."""
        if job is None:
            return None
        sheet_path = self.settings.work / "locksheets" / f"{key}.locksheet.json"
        if sheet_path.is_file():
            return load_sheet(sheet_path)

        # Provisional: remite a lo fotografiado
        angle_index = preferred_angle(job.references)
        view_name = job.references[angle_index].name if job.references else "front"
        return LockSheet(
            sku=job.key.rsplit("/", 1)[-1].rsplit(".", 1)[0],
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

    def build_prompt(self, key: str, references: List[Path], locksheet: Optional[LockSheet] = None) -> str:
        """Construye el prompt de generación."""
        job = self._get_job(key)
        if locksheet is None:
            locksheet = self._load_locksheet(key, job)
        return build_prompt_text(
            key=key,
            references=references,
            locksheet=locksheet,
            settings=self.settings,
        )

    # --- Generación ---

    def generate(self, key: str, generator_name: Optional[str] = None,
                 override_primary: Optional[Path] = None,
                 extra_instructions: Optional[str] = None,
                 model_reference: Optional[Path] = None,
                 visual_reference: Optional[Path] = None) -> GenResult:
        """Genera una imagen para un job usando el adaptador configurado.

        Si `override_primary` se proporciona (ej. imagen limpia de limpieza F1b),
        se usa como referencia principal en el staging.
        Si `extra_instructions` se proporciona, se añade al prompt de generación.
        Si `model_reference` se proporciona, se usa como referencia de identidad de la modelo.
        Si `visual_reference` se proporciona, se usa como guía de estilo y consistencia visual.
        """
        job = self._get_job(key)
        if job is None:
            return GenResult(None, error=f"{key} is not in the inbox")

        gen_name = generator_name or self.settings.generator
        adapter = self.adapter_factory.create_sync(gen_name)

        # Preparar staging
        prep = self.prepare(key, override_primary=override_primary,
                            extra_instructions=extra_instructions,
                            model_reference=model_reference,
                            visual_reference=visual_reference)
        if "error" in prep:
            return GenResult(None, error=prep["error"])
        if "error" in prep:
            return GenResult(None, error=prep["error"])

        staging = Path(prep["staging"])
        out_str = self.store.result_path(key)
        out = Path(out_str) if out_str else staging / f"{uuid4().hex}.png"
        out.parent.mkdir(parents=True, exist_ok=True)

        # Generar
        references = [staging / "references" / p.name for p in sorted((staging / "references").iterdir())]
        prompt = (staging / "prompt.txt").read_text(encoding="utf-8")

        result = adapter.generate(prompt, references, out)

        if result.ok:
            self.store.attach_result(key, result.image)

        return result

    # --- Series de ángulos (Catálogo) ---

    def start_catalog_series(self, key: str, anchor_image: Path) -> Dict:
        """Inicia una serie de ángulos para un vestido del catálogo."""
        job = self._get_job(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}

        series = AngleSeries(key, anchor_image, self.settings)
        self._angle_series[key] = series
        self._persist_catalog_series(key)

        first_prompt = series.first_prompt()
        return {"series_key": key, "first_prompt": first_prompt, "total_angles": len(series.angles)}

    def next_catalog_angle(self, key: str) -> Dict:
        """Obtiene el siguiente ángulo de la serie."""
        series = self._angle_series.get(key)
        if series is None:
            return {"error": f"No hay serie activa para {key}"}

        next_prompt = series.next_prompt()
        if next_prompt is None:
            return {"completed": True}

        return {"prompt": next_prompt, "angle": series.current_angle}

    def regenerate_catalog_angle(self, key: str) -> Dict:
        """Regenera el ángulo actual de la serie."""
        series = self._angle_series.get(key)
        if series is None:
            return {"error": f"No hay serie activa para {key}"}

        prompt = series.current_prompt()
        return {"prompt": prompt, "angle": series.current_angle}

    def confirm_catalog_anchor(self, key: str, confirmed: bool) -> Dict:
        """Confirma o rechaza el ancla de la serie."""
        series = self._angle_series.get(key)
        if series is None:
            return {"error": f"No hay serie activa para {key}"}

        if confirmed:
            series.confirm_anchor()
        else:
            series.reject_anchor()
        self._persist_catalog_series(key)
        return {"ok": True}

    def cancel_catalog_series(self, key: str) -> Dict:
        """Cancela una serie de catálogo en curso."""
        if key in self._angle_series:
            del self._angle_series[key]
        return {"ok": True}

    def _persist_catalog_series(self, key: str) -> None:
        """Persiste la serie en disco."""
        series = self._angle_series.get(key)
        if series:
            path = self._views.catalog_series_path(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(series.to_json(), encoding="utf-8")
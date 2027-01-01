# DBLA Studio — Referencia de la API

Versión: 0.4.9 (unreleased → 0.4.9)

Esta documentación describe la superficie pública de `app/window.py` (clase `Api`, expuesta al frontend vía puente pywebview como `window.pywebview.api`) y los servicios de aplicación en `app/services/`, el puente de Chrome (`app/chrome_bridge.py`) y los adaptadores de generación (`app/generators/`).

Todos los métodos de `Api` devuelven `dict` serializables a JSON. Los métodos marcados `async` deben ser llamados con `await` desde JavaScript.

---

## 1. Arquitectura

```
frontend (web/app.js)
        │ pywebview bridge
        ▼
app/window.py  ── class Api(DressViewsApi, HubApi)
        │ delega en
        ▼
app/services/
├── IngestionService      (escaneo inbox, registro SQLite, jobs)
├── GenerationService     (orquestación de adaptadores, prompts, series)
├── DeliveryService       (aprobación, rechazo, entrega a Aprobadas)
├── PreviewService        (previsualización, catálogo, fondo, referencias)
├── CleanupService        (máscara OpenCV editable, aislamiento sobre gris)
├── QualityService        (puntuación de confianza, defectos automáticos)
├── QueueService          (cola de generación en background)
└── TemplatesService      (plantillas de vestido, hoja de bloqueo)
```

Capa de puente con Chrome:

```
app/chrome_bridge.py  ── class ChromeBridge
        │ HTTP local en 127.0.0.1:47836
        ▼
Extensión de Chrome (v1.1.2)
├── worker.js         (service worker, envía/recibe peticiones al puente)
├── composer.js       (content script ChatGPT: rellena prompt + fotos)
├── gemini-composer.js (content script Gemini: rellena prompt + fotos)
├── result.js         (content script: detecta y captura imagen generada)
└── manifest.json     (manifest_version 3, host_permissions para chatgpt.com y gemini.google.com)
```

---

## 2. Clase Api (app/window.py)

### Inicialización

```python
Api(settings: Settings, store: Store | None = None, *, scan_on_start: bool = True)
```

- `settings`: configuración del estudio (`app.settings.Settings`).
- `store`: tienda SQLite opcional; si no se pasa, se crea una nueva.
- `scan_on_start`: si `True` (por defecto), escanea el inbox al iniciar.

### 2.1 Espacio de trabajo y carpetas

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `choose_workspace_folder(field)` | `field: str` ("inbox" o "output") | `{"path": str}` o `{"cancelled": True}` | Abre selector de carpeta para el campo indicado. |
| `save_workspace_folders(inbox, output)` | `inbox: str`, `output: str` | `{"error": str}` o `preferences()` | Guarda las carpetas de entrada y salida. |
| `preferences()` | — | `dict` | Versión, rutas, idioma, estado de claves API, supervisores, generadores disponibles. |

### 2.2 Ingesta y listado de trabajos

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `list_jobs()` | — | `list[dict]` | Lista todos los jobs con clave, tipo, estado, advertencias, ruta principal y resultado. |
| `open_job(key)` | `key: str` | `dict` | Detalle completo de un trabajo: estado, referencias, índice principal, resultado, advertencias, reporte de calidad, motivo de fallo, opciones de recorte. |
| `rescan()` | — | `{}` o `{"error": str}` | Fuerza re-escaneo del inbox. |
| `cleanup_has(key)` | `key: str` | `bool` | Indica si el trabajo tiene máscara de limpieza inicializada. |

Ejemplo de entrada de job:

```json
{
  "key": "Set 01/15",
  "kind": "single",
  "state": "NEW",
  "warnings": [],
  "primary": "C:/.../frente.jpg",
  "result": null,
  "primary_index": 0,
  "saved_reference": "",
  "has_delivery": false,
  "use_saved_reference": false,
  "background": "",
  "result_angle": null,
  "view": "front",
  "reasons": [],
  "report": null,
  "ask_for": "",
  "crop_choice": ["not_cut", "same_crop", "needs_photo"]
}
```

### 2.3 Limpieza (F1b)

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `cleanup_start(key)` | `key: str` | `{"key", "preview", "size", "masked_pixels"}` | Inicializa máscara para el trabajo y devuelve vista previa. |
| `cleanup_apply_stroke(key, points, mode, brush_size)` | `key`, `points: list[(x,y)]`, `mode: "add"\|"subtract"`, `brush_size: int` | `{"key", "preview", "masked_pixels"}` | Aplica trazo de pincel o borrador a la máscara. |
| `cleanup_reset(key)` | `key: str` | `{"key", "preview", "masked_pixels"}` | Restablece máscara al estado inicial. |
| `cleanup_accept(key)` | `key: str` | `{"key", "cleaned", "state"}` | Guarda imagen limpia en `work/cleaned/` y marca estado `CLEANED`. |
| `cleanup_stats(key)` | `key: str` | `{"masked_pixels", "total_pixels", "coverage"}` | Estadísticas de la máscara actual. |
| `cleanup_get_cleaned_path(key)` | `key: str` | `str \| None` | Ruta de la imagen limpia aceptada, si existe. |

### 2.4 Calidad automática (F2)

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `quality_score(key)` | `key: str` | `{"confidence", "defects", "metrics", "mandatory_review", "review_reasons"}` | Calcula puntuación de confianza y detecta defectos. |
| `quality_apply_verdict(key)` | `key: str` | `{"key", "confidence", "mandatory_review", "defects", "metrics"}` | Guarda veredicto y actualiza estado del trabajo. |

Métricas incluidas: `ssim`, `edge_anomaly_ratio`, `watermark_ghost`, `skin_texture`.

### 2.5 Cola de generación (F3)

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `queue_add(key, engine, scene)` | `key`, `engine: str`, `scene: str` | `{"queued", "position", "key"}` | Añade trabajo a la cola. |
| `queue_list()` | — | `list[dict]` | Todos los trabajos de la cola con estado. |
| `queue_remove(key)` | `key: str` | `{"removed": true}` o `{"error": str}` | Elimina trabajo pendiente. |
| `queue_clear()` | — | `{"cleared": true}` | Elimina todos los pendientes. |
| `queue_status()` | — | `{"total", "pending", "running", "done", "failed", "current"}` | Contador de la cola. |
| `queue_process_next()` | — | `{"key", "status", "result_path", "error"}` | Procesa el siguiente trabajo pendiente. |
| `queue_process_all(max_items)` | `max_items: int` | `{"processed", "results"}` | Procesa hasta N trabajos secuencialmente. |

### 2.6 Plantillas de vestido (F3)

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `templates_list()` | — | `list[dict]` | Todas las plantillas disponibles (id, nombre, descripción, silueta, escote, tirantes, encaje, cola, acabado, color, características, incógnitas). |
| `templates_apply(template_id, key)` | `template_id: str`, `key: str` | `{"key", "template_id", "sheet_path", "message"}` | Crea hoja de bloqueo desde plantilla y la guarda en `work/locksheets/`. |

Plantillas disponibles: `mermaid`, `princess`, `a_line`, `ball_gown`, `sheath`, `two_piece`.

### 2.7 Generación

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `prepare(key)` | `key: str` | `{"key", "cleaned", "state"}` | Aísla el vestido sobre gris (scissors, no generación). |
| `build_prompt(key, scene, background_name)` | `key`, `scene: str`, `background_name: str \| None` | `{"key", "scene", "view", "has_lock_sheet", "prompt"}` | Construye el prompt de generación. |
| `generate(key, scene, engine)` | `key`, `scene: str \| None`, `engine: str \| None` | `{"key", "generator", "has_lock_sheet", "image", "staged_in", "error"}` | Construye instrucción y la genera con el motor seleccionado. Si hay imagen limpia (F1b), la usa como referencia principal. |
| `generator_name()` | — | `str` | Nombre del motor actual. |
| `available_generators()` | — | `list[str]` | Motores disponibles (`manual`, `chatgpt_web`, `chrome`, `gemini`, `openai`, `gemini_web`). |
| `open_chatgpt()` | — | `bool` | Abre ChatGPT en pestaña nueva del navegador. |
| `prepare_chatgpt_tab(mode, key)` | `mode`, `key: str \| None` | `{"opened", "attached", "prepared"}` | Prepara pestaña de ChatGPT con prompt y referencias. |

### 2.8 Series de ángulos (catálogo 360°)

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `catalog_series(key)` | `key: str` | `dict` | Describe la serie actual. |
| `start_catalog_series(key, engine, use_current_result)` | `key`, `engine: str`, `use_current_result: bool` | `dict` | Inicia serie de ángulos. |
| `confirm_catalog_series_anchor(key)` | `key: str` | `dict` | Confirma ancla y pasa al siguiente ángulo. |
| `next_catalog_series_angle(key)` | `key: str` | `dict` | Prepara siguiente ángulo de la serie. |
| `regenerate_catalog_series_angle(key, index, engine)` | `key`, `index: int`, `engine: str` | `dict` | Regenera un ángulo existente. |
| `cancel_catalog_series_pending(key)` | `key: str` | `dict` | Cancela ángulo pendiente. |
| `open_catalog_series_results(key)` | `key: str` | `{}` o error | Abre carpeta de resultados. |
| `preview_catalog_series_angle(key, index)` | `key`, `index: int` | `str` (data URL o "") | Vista previa de un ángulo de la serie. |
| `choose_catalog_series_image(key)` | `key: str` | `dict` | Importa imagen de ángulo pendiente. |

### 2.9 Aprobación y entrega

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `approve(key)` | `key: str` | `{"key", "state", "delivered"}` | Aprueba y entrega a `work/Aprobadas/`. |
| `reject(key, reasons)` | `key`, `reasons: list[str]` | `{"key", "state", "reasons"}` | Rechaza resultado en revisión. |
| `choose_result(key)` | `key: str` | `dict` | Elige archivo de resultado desde el staging. |
| `collect_result(key)` | `key: str` | `dict` | Importa copia estable del staging. |
| `open_catalog_delivery(key)` | `key: str` | `{"path": str}` | Abre carpeta de entrega. |

### 2.10 Supervisión (humano en el bucle)

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `supervise(provider, mode, key, client_permission)` | `provider`, `mode`, `key`, `client_permission: bool` | `dict` | Revisa imagen con proveedor externo (OpenAI, Claude, local). |

### 2.11 Referencia de vestido y prueba con clienta

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `choose_reference_folder()` | — | `{"filename_stem", "angles", "primary", "unreadable?"}` | Escanea carpeta de referencias. |
| `generate_dress_reference(engine, view)` | `engine`, `view: str` | `{"staged_in"}` o `{"error"}` | Prepara staging para generar referencia. |
| `choose_dress_reference_result()` | — | `{"preview", "filename"}` o `{"cancelled": true}` | Elige archivo generado como referencia. |
| `save_dress_reference()` | — | `{"path"}` o `{"error"}` | Guarda referencia en `work/referencias-vestidos/`. |
| `choose_client_image(role, from_library)` | `role: "clienta"\|"vestido"`, `from_library: bool` | `{"filename", "preview"}` | Elige foto de clienta o vestido. |
| `use_catalog_for_client(key)` | `key: str` | `{"filename", "preview"}` | Usa vestido del catálogo como referencia de clienta. |
| `generate_client_sample(engine, consent, measurements)` | `engine`, `consent: bool`, `measurements: dict \| None` | `{"staged_in", "image"}` | Genera muestra de prueba con clienta. |
| `preview_client_fit(measurements)` | `measurements: dict` | `dict` | Reporte de ajuste (fit preview). |
| `open_client_fit_sheet()` | — | `{"path": str}` | Abre hoja de ajuste. |

### 2.12 ChatGPT (descarga e importación)

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `prepare_chatgpt_tab(mode, key)` | `mode`, `key` | `{"opened", "attached", "prepared"}` | Prepara pestaña ChatGPT. |
| `open_chatgpt_download_folder(mode, key)` | `mode`, `key` | `{"path"}` o `{"error"}` | Abre carpeta de descarga. |
| `copy_chatgpt_prompt(mode, key)` | `mode`, `key` | `{"path"}` o `{"error"}` | Copia prompt al portapapeles. |
| `copy_chatgpt_download_path(mode, key)` | `mode`, `key` | `{"path"}` o `{"error"}` | Copia ruta de descarga. |
| `import_chatgpt_download(mode, key)` | `mode`, `key` | `{"pending": true}` o resultado | Importa descarga del usuario. |

### 2.13 Actualización e idioma

| Método | Parámetros | Devuelve | Descripción |
|--------|------------|----------|-------------|
| `install_app_update()` | — | `dict` | Instala actualización de DBLA. |
| `set_language(language)` | `language: str` | `dict` o `preferences()` | Cambia idioma de interfaz. |
| `update_api_key(provider, secret)` | `provider: str`, `secret: str \| None` | `dict` o `preferences()` | Guarda o elimina clave API en credenciales de Windows. |

---

## 3. Servicios de aplicación (`app/services/`)

### 3.1 IngestionService

```python
class IngestionService:
    def __init__(self, settings: Settings, store: Store | None = None)
    def scan_inbox(self) -> dict[str, Job]
    def rescan(self) -> dict[str, Job]
    def list_jobs(self) -> list[dict]
    def get_job(self, key: str) -> Job | None
    def get_job_state(self, key: str) -> State | None
    def set_job_state(self, key: str, state: State, reason: str = "") -> bool
    def save_crop_choice(self, key: str, choice: str) -> bool
```

### 3.2 GenerationService

```python
class GenerationService:
    def __init__(self, settings: Settings, store: Store, adapter_factory: AdapterFactory, jobs: dict[str, Job])
    def prepare(self, key: str, references: list[Path] | None = None, override_primary: Path | None = None) -> dict
    def build_prompt(self, key: str, references: list[Path], locksheet: LockSheet | None = None) -> str
    def generate(self, key: str, generator_name: str | None = None, override_primary: Path | None = None) -> GenResult
    def start_catalog_series(self, key: str, anchor_image: Path) -> dict
    def next_catalog_angle(self, key: str) -> dict
    def regenerate_catalog_angle(self, key: str) -> dict
    def confirm_catalog_anchor(self, key: str, confirmed: bool) -> dict
    def cancel_catalog_series(self, key: str) -> dict
```

### 3.3 DeliveryService

```python
class DeliveryService:
    def __init__(self, settings: Settings, store: Store)
    def approve(self, key: str) -> dict
    def reject(self, key: str, reasons: list[str]) -> dict
    def retry_delivery(self, key: str) -> dict
    def get_delivery_status(self, key: str) -> dict
```

### 3.4 PreviewService

```python
class PreviewService:
    def __init__(self, settings: Settings, store: Store | None = None)
    def preview(self, key: str) -> dict
    def preview_catalog_angle(self, key: str, angle: str) -> dict
    def preview_catalog_background(self, key: str) -> dict
    def preview_catalog_library(self, key: str) -> dict
    def choose_catalog_angle(self, key: str, angle: str) -> dict
    def choose_catalog_background(self, key: str, background: Path) -> dict
    def clear_catalog_background(self, key: str) -> dict
    def choose_catalog_library(self, key: str, library_image: Path) -> dict
    def open_catalog_reference(self, key: str) -> dict
    def build_reference_prompt(self, key: str) -> str
    def set_client_image(self, key: str, image: Path) -> dict
    def get_client_sample(self, key: str) -> dict
```

### 3.5 CleanupService

```python
class CleanupService:
    def __init__(self, settings: Settings, store: Store)
    def start_cleanup(self, key: str) -> dict
    def apply_stroke(self, key: str, points: list[tuple[int, int]], mode: str, brush_size: int) -> dict
    def reset_cleanup(self, key: str) -> dict
    def accept_cleanup(self, key: str) -> dict
    def get_cleaned_path(self, key: str) -> str | None
    def has_cleanup(self, key: str) -> bool
    def get_mask_stats(self, key: str) -> dict
```

### 3.6 QualityService

```python
class QualityService:
    def __init__(self, settings: Settings, store: Store)
    def score(self, original_path: Path | str, result_path: Path | str) -> dict
    def apply_verdict(self, key: str, score_result: dict) -> dict
```

Resultado de `score()`:

```json
{
  "confidence": 0-100,
  "defects": ["string", ...],
  "metrics": {
    "ssim": float,
    "edge_anomaly_ratio": float,
    "watermark_ghost": float,
    "skin_texture": float | null
  },
  "mandatory_review": bool,
  "review_reasons": ["string", ...]
}
```

### 3.7 QueueService

```python
class QueueService:
    def __init__(self, settings: Settings, store: Store, adapter_factory: AdapterFactory)
    def add(self, key: str, engine: str, scene: str) -> dict
    def list(self) -> list[dict]
    def remove(self, key: str) -> dict
    def clear(self) -> dict
    def status(self) -> dict
    def process_next(self) -> dict        # async
    def process_all(self, max_items: int = 10) -> dict  # async
```

### 3.8 TemplatesService

```python
class TemplatesService:
    def __init__(self, settings: Settings, store: Store)
    def list_templates(self) -> list[dict]
    def apply_template(self, template_id: str, key: str, references: list[str]) -> LockSheet | None
```

Plantillas disponibles: `mermaid`, `princess`, `a_line`, `ball_gown`, `sheath`, `two_piece`.

---

## 4. Puente de Chrome (`app/chrome_bridge.py`)

### Clase ChromeBridge

Expone un servidor HTTP local en `127.0.0.1:47836` que actúa de intermediario entre DBLA Studio y la extensión de Chrome de DBLA (v1.1.2).

| Método | Descripción |
|--------|-------------|
| `start()` | Instala archivos de la extensión y inicia el servidor HTTP. |
| `listen()` | Inicia el hilo del servidor HTTP. |
| `cancel(folder)` | Cancela trabajos pendientes de una carpeta. |
| `prepare(folder, auto_send=False)` | Prepara un borrador en la extensión Chrome para una carpeta de staging. |
| `recover(folder, path)` | Arma un pickup de solo lectura para recuperación de descarga interrumpida. |
| `handle(route, data)` | Maneja rutas HTTP: `/claim`, `/photo`, `/ready`, `/manual`, `/result`, `/recover`. |

#### Endpoints HTTP (POST `http://127.0.0.1:47836/{route}`)

| Ruta | Descripción | Cabeceras requeridas |
|------|-------------|----------------------|
| `/claim` | Reclama un trabajo pendiente del sitio del remitente (chatgpt/gemini). | `X-DBLA: <token>`, `X-Build: <build>` |
| `/photo` | Devuelve bytes base64 de una foto de referencia por índice. | `X-DBLA`, `X-Build`, `X-Job` |
| `/ready` | Notifica que el borrador está listo y cuántas fotos se adjuntaron. | `X-DBLA`, `X-Build`, `X-Job` |
| `/manual` | Marca que el operador hará la generación manualmente. | `X-DBLA`, `X-Build`, `X-Job` |
| `/result` | Envía la imagen generada (blob o base64) para guardar en descargas. | `X-DBLA`, `X-Build`, `X-Job`, `X-Site` |
| `/recover` | Reclama un pickup de recuperación por ruta y sitio. | `X-DBLA`, `X-Build` |

---

## 5. Extensión de Chrome de DBLA (v1.1.2)

### Archivos instalados

| Archivo | Descripción |
|---------|-------------|
| `manifest.json` | Manifest v3 con `host_permissions` para `chatgpt.com` y `gemini.google.com`. |
| `worker.js` | Service worker: recibe peticiones del puente, las reenvía a la pestaña activa, gestiona tokens y sellos de compilación. |
| `composer.js` | Content script para ChatGPT: rellena prompt, adjunta fotos, detecta generación, captura imagen resultado. |
| `gemini-composer.js` | Content script para Gemini: misma lógica que composer pero adaptada a la UI de Gemini. |
| `result.js` | Content script: detecta imagen generada en la página y la envía al puente. |

### Flujo de generación automática

1. **Claim**: La extensión reclama un trabajo pendiente del sitio activo (ChatGPT o Gemini).
2. **Prepare**: El puente envía prompt y fotos de referencia como `File` objects al editor de la IA.
3. **Generar**: La operadora (o la extensión si `auto_send`) envía el borrador.
4. **Resultado**: La extensión detecta la imagen generada, la captura y la envía al puente vía `/result`.
5. **Guardar**: El puente guarda la imagen en `folder/descarga/` con nombre `ChatGPT<ext>` o `Gemini<ext>`.

---

## 6. Modelos y tipos clave

### Settings (`app.settings.Settings`)

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `inbox` | `Path` | Carpeta de entrada de fotos de vestidos. |
| `output` | `Path` | Carpeta de salida (Aprobadas). |
| `work` | `Path` | Directorio de trabajo (DB, thumbnails, staging). |
| `generator` | `str` | Motor por defecto (`manual`, `chatgpt_web`, `chrome`, `gemini`, `openai`, `gemini_web`). |
| `chrome_profile` | `Path \| None` | Perfil de Chrome para el motor `chrome`. |
| `chatgpt_chrome_profile` | `Path \| None` | Perfil de Chrome para motores web. |
| `custom_output` | `bool` | Si la carpeta de salida es personalizada. |
| `default_language` | `str` | Idioma de interfaz (`es`, `en`). |
| `generator_fallback_order` | `dict[str, list[str]]` | Orden de fallback por motor. |

Propiedad `db`: ruta a `vto.db`.

### State (`app.store.State`)

Enum: `NEW`, `CLEANED`, `LOCKED`, `GENERATED`, `CHECKED`, `NEEDS_REVIEW`, `APPROVED`, `DELIVERED`, `NEEDS_PHOTO`, `BLOCKED`, `FAILED`.

### LockSheet (`app.locksheet.LockSheet`)

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `sku` | `str` | Identificador del vestido. |
| `view` | `str` | Vista principal (front, back, side, detail). |
| `silhouette` | `str` | Silueta del vestido. |
| `neckline` | `str` | Escote. |
| `straps` | `str` | Tirantes. |
| `lace` | `str` | Encaje. |
| `train` | `str` | Cola. |
| `finish` | `str` | Acabado. |
| `colour_hex` | `str` | Color en hex. |
| `key_features` | `list[str]` | Características clave. |
| `unknowns` | `list[str]` | Incógnitas. |
| `written_at` | `str` | Fecha de escritura. |
| `written_from` | `list[str]` | Archivos de referencia. |

### GenResult (`app.generators.GenResult`)

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `image` | `Path \| None` | Ruta de la imagen generada. |
| `cost_usd` | `float` | Costo en USD. |
| `error` | `str` | Mensaje de error, si lo hay. |

Propiedad `ok: bool`: `True` si `image is not None`.

### Adaptadores de generación

Implementan el protocolo `Generator`:

| Motor | Clase | Descripción |
|-------|-------|-------------|
| `manual` | `ManualGenerator` | Staging manual para operador. |
| `chatgpt_web` | `ChatGPTWebGenerator` | ChatGPT en navegador (predeterminado). |
| `chrome` | `ChromeGenerator` | Gemini Web vía CDP (legacy/maintenance). |
| `gemini` | `GeminiGenerator` | Gemini API (requiere facturación). |
| `openai` | `OpenAIImageGenerator` | GPT Image 2.6 Sunburst (API). |
| `gemini_web` | `GeminiWebGenerator` | Gemini web vía extensión de Chrome (F3). |

---

## 7. Convenciones

- Todas las rutas usan `pathlib.Path`.
- Los métodos de `Api` que interactúan con el frontend son síncronos, excepto los que llaman a adaptadores asíncronos (`queue_process_next`, `queue_process_all`).
- Los errores se devuelven como `dict` con clave `"error"`, no se lanzan excepciones al frontend (excepto errores de programación).
- Los IDs de trabajo (`key`) usan rutas relativas del inbox, ej. `Set 01/15` o `foto.jpg`.
- El puerto del puente de Chrome es `47836`.
- El token de la extensión se almacena en `LOCALAPPDATA/DBLA-Studio/Chrome Extension/extension.key`.

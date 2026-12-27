# CHANGELOG — DBLA Studio

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/).
Este proyecto sigue [Versionado Semántico](https://semver.org/es/).

## [0.4.9] — 2026-12-26

- La extensión 1.1.2 reconoce los controles actuales de envío y espera mientras se genera la imagen de ChatGPT. Tolera el cambio de dirección inicial del chat.
- Si la descarga de una toma se interrumpe, puedes recuperarla desde el enlace privado del pedido original en ChatGPT y continuar con los ángulos restantes.
- Al actualizar desde DBLA, la nueva ventana vuelve a conectar la extensión cuando se cierra la versión anterior.
- Después de actualizar, recarga DBLA Studio en chrome://extensions y abre un chat nuevo.

## [0.4.8] — 2026-12-26

- La extensión detecta la imagen al cargarse y avisa al comparador en cuanto el archivo está completo. DBLA comprueba también la carpeta periódicamente por si se pierde el aviso.
- Recarga la extensión DBLA Studio en Chrome y abre un chat nuevo para usar la detección inmediata.

## [0.4.7] — 2026-12-26

- El catálogo procesa la serie completa y muestra cada toma junto a la foto original. La primera imagen sirve de referencia para las siguientes.
- ChatGPT web y Gemini web usan Google Chrome con la sesión habitual. La extensión admite el envío automático de series y reintenta descargas interrumpidas.
- Cada vestido conserva su propia descarga. Se puede cancelar el ángulo pendiente, continuar la serie y seleccionar una toma para revisión sin aprobarla automáticamente.
- Al actualizar hay que recargar DBLA Studio en Chrome y abrir una pestaña nueva del motor elegido.

## [0.4.6] — 2026-12-14

### Añadido
- Motor Gemini web a través de la extensión de Chrome de DBLA, igual que ChatGPT web.
- Asistente guiado de instalación de la extensión en Ajustes, paso a paso.
- Aviso cuando la extensión en Chrome está desactualizada y hay que recargarla.

## [Unreleased] — DBLA Studio 0.4.1 → próxima

### Añadido

**F0 — Base y endurecimiento (chatgpt_web como motor principal)**
- `app/generators/chatgpt_web.py`: selectores con fallbacks (múltiples opciones por elemento), viewport fijo 1280×900 (consistencia entre resoluciones/DPI), `health_check()` async (detecta login expirado, captcha, UI no cargada), backoff exponencial con hasta 3 reintentos, watcher de descargas con detección de tamaño estable, pantallazo de diagnóstico automático en errores.
- `app/generators/__init__.py`: `AdapterFactory` con health check y cadena de fallback automática (`chatgpt_web → chrome → manual`), configurable desde `settings.yaml` vía `generator_fallback_order`; `create_sync()` para retrocompatibilidad.
- `app/settings.py`: motor por defecto cambiado a `chatgpt_web`; nueva propiedad `generator_fallback_order` cargable desde YAML.
- `config/settings.example.yaml`: `generator: chatgpt_web`; nueva sección `generator_fallback_order`.

**F1a — Preparación en-app**
- `app/window.py`: refactorizado como fachada delgada (~700 líneas → menos) que delega en servicios; `Api.preview()` delegado a `PreviewService`.
- `web/index.html`: panel "Preparación" en el inspector del catálogo con hoja de bloqueo editable y selector de vista principal (radio buttons con thumbnails).
- `web/app.js`: `updatePreparationPanel()`, `renderLocksheetEditor()`, `renderViewThumbnails()`, `updatePrepStatus()`, `checkPreparationComplete()`; botón "Generar" requiere preparación completa antes de habilitarse.

**F1b — Limpieza en-app con OpenCV**
- `app/services/cleanup_service.py` (nuevo): `CleanupService` con `start_cleanup()`, `apply_stroke()` (pincel conservar / borrador fondo), `reset_cleanup()`, `accept_cleanup()` (guarda en `work/cleaned/` y marca estado `CLEANED`), `get_cleaned_path()`, `get_mask_stats()`.
- `app/window.py`: métodos de API `cleanup_start()`, `cleanup_apply_stroke()`, `cleanup_reset()`, `cleanup_accept()`, `cleanup_stats()`, `cleanup_has()`, `cleanup_get_cleaned_path()`; `CleanupService` instanciado de forma opcional (no rompe si falla).
- `web/index.html`: panel "Limpieza del vestido" con canvas 600×800, overlay, toolbar de herramienta (pincel/borrador), slider de tamaño (10–200 px), estadísticas de cobertura.
- `web/app.js`: lógica completa de canvas (puntero, trazo, vista previa en tiempo real), botones Iniciar/Restablecer/Aceptar, integración con `select()`.
- `app/cleanup.py`: ya existía (`isolate_on_grey`); ahora consumido por `CleanupService`.

**F2 — Calidad automática**
- `app/services/quality_service.py` (nuevo): `QualityService` con 4 métricas:
  - SSIM (similitud estructural original vs resultado),
  - ratio de bordes anormales (detecta candy-wrapper / elementos inventados),
  - marca de agua fantasma (halo estructural),
  - textura de piel (detecta piel demasiado lisa / render).
- Puntuación de confianza 0–100 con clasificación (alta ≥85, media 60–84, baja <60).
- Revisión humana obligatoria cuando hay defectos o confianza baja; auto-aprobación si confianza alta y sin defectos.
- `app/window.py`: métodos `quality_score()` y `quality_apply_verdict()`; `QualityService` instanciado de forma opcional.
- `web/index.html`: panel "Calidad automática" con puntuación, métricas (SSIM, bordes, fantasma, piel), lista de defectos, botones "Calcular calidad" y "Aplicar veredicto".
- `web/app.js`: `updateQualityActions()`, `qualityCalculate()`, `qualityApply()`; integración con `select()`.

**F3 — Productividad**
- `app/services/queue_service.py` (nuevo): `QueueService` con `add()`, `list()`, `remove()`, `clear()`, `status()`, `process_next()`, `process_all()`; persistencia en `work/queue.json`; estados `pending | running | done | failed`.
- `app/services/templates_service.py` (nuevo): `TemplatesService` con 6 plantillas de vestido (Sirena, Princesa, Corte A, Baile, Recto/Tubo, Dos piezas); cada una con silueta, escote, tirantes, encaje, cola, acabado, color, key_features, unknowns; `list_templates()`, `get_template()`, `apply_template()` (crea hoja de bloqueo).
- `app/window.py`: métodos `queue_add()`, `queue_list()`, `queue_remove()`, `queue_clear()`, `queue_status()`, `queue_process_next()`, `queue_process_all()`, `templates_list()`, `templates_apply()`; `QueueService` y `TemplatesService` instanciados de forma opcional.
- `web/index.html`: paneles "Cola de generación" (añadir, procesar todo, limpiar; lista con estados visuales) y "Plantillas de vestido" (grid de tarjetas, selección, aplicar).
- `web/app.js`: `updateQueueActions()`, `queueAdd()`, `queueProcessAll()`, `updateTemplatesActions()`, `templateApply()`, `loadTemplates()`; integración con `select()`.

### Cambiado
- `app/window.py`: de ~1,348 líneas a fachada delgada (~700 líneas) delegando en 6 servicios; `generate()` ahora síncrono; `PreviewService` recibe `store`.
- `app/settings.py`: `generator` por defecto `chatgpt_web` (era `manual`); `generator_fallback_order` cargable desde YAML.
- `app/generators/chatgpt_web.py`: reescrito con selectores robustos, health check, viewport fijo, backoff, watcher de descargas.
- `app/generators/__init__.py`: `AdapterFactory` con health check y fallback; `Generator` protocolo opcional `health_check()`.
- `app/services/generation_service.py`: `generate()` ahora acepta `override_primary` (usa imagen limpia de F1b como referencia principal si existe).
- `app/store.py`: añadidos `attach_result(key, image)` y `result_path(key)`.
- `app/services/delivery_service.py`, `ingestion_service.py`, `preview_service.py`: usan `store.result_path()` en lugar de `views.result_path()` (que no existía).

### Eliminado
- Nada eliminado; `chrome` (Gemini Web) queda como fallback legacy sin nuevas features.

### Corregido
- `app/fit_preview.py`: `fit_sheet()` ahora recibe `fit_report()` (diccionario) en lugar de `measurements` directo; evita `KeyError: 'status'`.
- `app/window.py`: `generate_client_sample()` pasa `fit_report(measurements)` a `fit_sheet()`.
- `app/services/generation_service.py`: `prepare()` acepta `override_primary`; `generate()` síncrono; usa `store.result_path()` en lugar de `views.result_path()`.
- `app/services/preview_service.py`: `__init__` acepta `store`; `preview()` usa `store.result_path()`.
- `app/services/delivery_service.py`: usa `store.result_path()`.
- `app/window.py`: `choose_reference_folder()` devuelve clave `primary`; `generate_dress_reference()` usa nombres de attachment con prefijo numérico para `chatgpt_web`; `choose_dress_reference_result()` usa `_pick_image` y nombra archivo con stem de carpeta.

### Tecnología
- Python 3.13, pywebview, OpenCV 4, NumPy, Pillow, PyYAML, SQLite, Playwright (opcional).
- 118 pruebas unitarias pasando (`pytest -q`).

---

## [0.4.1] — 2026-11-28

Versión de referencia antes de las mejoras F0–F3. Detalles en `docs/BASE-DE-CONOCIMIENTO.md` y `docs/DECISIONES-DE-CONSTRUCCION.md`.

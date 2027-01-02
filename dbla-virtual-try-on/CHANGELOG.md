# CHANGELOG — DBLA Studio

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/).
Este proyecto sigue [Versionado Semántico](https://semver.org/es/).

## [0.5.13] — 2027-01-02

### Corregido

- `app/window.py`: corregido `UnboundLocalError` en `Api.generate()` donde `names` se copiaba antes de definirse; ahora las referencias extra se insertan antes de calcular `_attachment_names()` y se separan limpiamente de las referencias del vestido.
- `app/window.py`: eliminado el método duplicado `preview()` que quedaba sobrescrito.
- `app/window.py` y `app/store.py`: `reset_catalog_set()` / `reset_state()` ahora también limpian `catalog_angle_series` y `self._angle_series` para desbloquear sets con series pendientes atascadas.
- `app/updater.py`: eliminado import sin usar de `urllib.request`.
- `web/app.js`: corregido shadowing de `updateActions` por variable local (`updateActionsPanel`) en `applyPreferences()` y `checkAppUpdate()` que provocaba `TypeError` al iniciar y forzaba fallback a `manual`.
- `web/app.js`: `updateActions()` muestra motivo cuando `#btn-generate` está deshabilitado por proceso en curso o serie pendiente; `#btn-reset-set` se muestra también si hay serie pendiente aunque el estado sea `NEW`; `Promise.all` en `select()` protegido contra errores parciales.
- `web/app.js`: consolidados los listeners `pywebviewready` y eliminados los monkey-patches `_originalSelect` / `_originalSelect2` y fallbacks hardcodeados `'0.5.10'`.
- `web/index.html`: agregados `id="update-progress"` e `id="update-bar"` faltantes.
- `pyproject.toml`: sincronizada `version` a `0.5.13` y agregado `app.services` a `packages`.

### Añadido

- `Abrir-DBLA.cmd`: lanzador de doble clic en la raíz del proyecto usando `.venv\Scripts\pythonw.exe` (sin consola negra).

## [0.5.12] — 2027-01-02

### Corregido

**Generate button does nothing (F4.8)**
- `web/app.js`: btn-generate onclick verifica que hay trabajo seleccionado antes de operar, con feedback claro si no hay ninguno
- `web/app.js`: select() tiene try/catch alrededor de api().open_job(key) para no dejar selectedJob en null si falla la apertura
- `web/app.js`: updateActions() agrega título explicativo al botón Generate cuando está deshabilitado (sin trabajo seleccionado o necesita foto primero)
- `VERSION`: 0.5.11 → 0.5.12

## [0.5.11] — 2027-01-02

### Corregido

**App no inicia / Settings deshabilitado (F4.7)**
- `web/app.js`: el controlador `pywebviewready` carga `generator_name()` y `preferences()` de forma independiente con try/catch separados; Settings siempre se habilita al iniciar aunque falle la carga inicial; `applyPreferences` tiene valores por defecto para todos los campos
- `app/window.py`: `preferences()` envuelto en try/except — devuelve datos parciales con `_error` en lugar de lanzar excepción

### Cambiado

- `VERSION`: 0.5.10 → 0.5.11

## [0.5.10] — 2027-01-02

### Corregido

**App no inicia / Settings deshabilitado (F4.7)**
- `web/app.js`: el controlador `pywebviewready` ahora carga `generator_name()` y `preferences()` de forma independiente. Si cualquiera falla, Settings sigue habilitado y el catálogo se escanea igual.
- `app/window.py`: `preferences()` envuelto en try/except — devuelve datos parciales con `_error` en lugar de lanzar excepción si algo falla.
- `app/window.py`: importación `check_update` verificada desde `app.updater`.

### Cambiado

- `VERSION`: 0.5.9 → 0.5.10

## [0.5.9] — 2027-01-02

### Corregido

**App no inicia (F4.6)**
- `app/window.py`: agregada importación faltante de `check_update` desde `app.updater`. Sin esta importación, al abrir Ajustes la app fallaba con NameError y no podía iniciar correctamente.
- Se eliminó importación no usada de `urllib.request` en `app/updater.py`.

### Cambiado

- `VERSION`: 0.5.8 → 0.5.9

## [0.5.8] — 2027-01-01

### Corregido

**Generación de imágenes (F4.5)**
- `app/window.py`: corregido bug donde los nombres de referencia del vestido se mezclaban con las referencias extra (modelo y visual) al construir el prompt, lo que causaba que la generación no pusiera el prompt ni las fotos correctamente.
- `web/index.html`: movido el botón "Actualizar ahora" fuera del panel oculto para que siempre se vea cuando hay una actualización disponible.
- `web/app.js`: panel de acciones de actualización separado para mostrar/ocultar correctamente; verificación de actualización al abrir Ajustes con manejo de errores.

### Cambiado

- `VERSION`: 0.5.7 → 0.5.8

## [0.5.7] — 2027-01-01

### Mejorado

**Experiencia de actualización clara y guiada (F4.4)**
- `app/updater.py`: nueva función `check_update()` que consulta si hay versión disponible sin descargar nada, con tamaño del archivo.
- `app/window.py`: método `check_app_update()` para consultar actualizaciones desde el frontend.
- `web/app.js`: al abrir Ajustes se verifica automáticamente si hay actualización; se muestra versión actual vs versión disponible y tamaño del archivo.
- `web/index.html`: panel de actualización con pasos visuales (1/3 descargando, 2/3 verificando, 3/3 instalando), barra de progreso y mensaje de reinicio claro.
- `web/i18n.js`: traducciones EN/ES para todos los mensajes de actualización.
- El botón "Actualizar ahora" solo se muestra cuando hay una versión nueva disponible.

### Cambiado

- `VERSION`: 0.5.6 → 0.5.7

## [0.5.6] — 2027-01-01

### Corregido

**Referencia visual por set (no global) (F4.3)**
- `app/store.py`: nueva tabla `catalog_visual_references` para guardar la foto de referencia visual maestra por set (key del job).
- `app/window.py`: `generate()` usa la referencia visual guardada por set si no se sube una nueva; `set_catalog_visual_reference()` guarda/elimina la referencia por set en `work/visual-references/`; `open_job()` retorna `visual_reference` en la respuesta.
- `web/index.html`: muestra el nombre de la referencia visual guardada para el set actual; botón "Usar esta foto como referencia del set" y botón "Quitar referencia".
- `web/app.js`: al abrir un set se muestra su referencia visual guardada; al generar, si no se sube una nueva foto se usa la guardada por set.
- `web/i18n.js`: traducciones EN/ES para los nuevos mensajes.

### Cambiado

- `VERSION`: 0.5.5 → 0.5.6

## [0.5.5] — 2027-01-01

### Añadido

**Actualización automática desde GitHub (F4.2)**
- `VERSION`: 0.5.4 → 0.5.5
- `app/updater.py`: `_install_github_update()` usa `gh` CLI para consultar `repos/CesarR-Devs/dbla-virtual-try-on/releases/latest`, descargar el asset `dbla-studio-windows.zip` y verificar su checksum SHA-256 antes de instalar.
- Repositorio público: https://github.com/CesarR-Devs/dbla-virtual-try-on.git
- Si no hay `update-channel.json` configurado (carpeta compartida), el actualizador consulta GitHub directamente.
- El cliente solo necesita `gh` CLI instalado o puede seguir usando la carpeta compartida de Google Drive como antes.

### Cambiado

- `VERSION`: 0.5.4 → 0.5.5

## [0.5.4] — 2027-01-01

### Añadido

**Actualizador funcional sin GitHub (F4.1)**
- `app/preferences.py`: `set_update_folder()` y `update_folder` en `folders()` para guardar y leer la carpeta compartida de actualizaciones.
- `app/window.py`: `_config_path` apunta a `settings.work / "config.json"`; `save_update_folder()` crea `update-channel.json` apuntando a la carpeta compartida; `preferences()` retorna `update_folder`.
- `app/updater.py`: cuando `update-channel.json` existe, lee `latest.json` desde la carpeta compartida, compara versiones, descarga e instala el ZIP sin necesidad de GitHub ni `gh` CLI.
- `web/index.html`: campo "Carpeta de actualizaciones (compartida)" con botón para elegir carpeta y guardar.
- `web/app.js`: renderiza y guarda la carpeta de actualizaciones; el botón "Actualizar DBLA" usa la carpeta configurada.
- `web/i18n.js`: traducciones EN/ES para el campo de actualizaciones.

### Cambiado

- `VERSION`: 0.5.3 → 0.5.4

## [0.5.3] — 2027-01-01

### Añadido

**Botón de reset para desbloquear sets en limbo (F3.4)**
- `app/store.py`: nuevo método `reset_state()` que resetea un trabajo al estado NEW, limpiando historial, crop_choices, result_angles y catalog_selections.
- `app/window.py`: método `reset_catalog_set()` en la clase Api que llama al store y limpia cachés en memoria.
- `web/index.html`: botón "Resetear este set (desbloquear)" que aparece solo cuando el set ya fue procesado.
- `web/app.js`: evento onclick para resetear con confirmación y re-escaneo del inbox.
- `web/i18n.js`: traducciones EN/ES para el botón de reset.

### Cambiado

- `VERSION`: 0.5.2 → 0.5.3

## [0.5.2] — 2027-01-01

### Añadido

**Foto de referencia visual para consistencia entre generaciones (F3.3)**
- `app/prompt.py`: `build()` acepta `visual_reference`; nuevo bloque `VISUAL_REFERENCE` que usa una foto de referencia previamente aprobada como guía maestra de estilo, iluminación, textura de piel y composición para todas las generaciones de la sesión.
- `app/services/generation_service.py`: `prepare()` y `generate()` aceptan `visual_reference` y lo copian al staging como referencia de estilo.
- `app/window.py`: `generate()` acepta `visual_reference` (decodifica base64 desde el frontend) e inserta el bloque VISUAL_REFERENCE al principio del prompt.
- `web/index.html`: input de archivo "Foto de referencia visual (close-up aprobado)" para subir un close-up perfecto ya generado.
- `web/app.js`: lee el archivo de referencia visual y lo envía como base64 al API.
- `web/i18n.js`: traducciones EN/ES para el nuevo campo.

### Cambiado

- `VERSION`: 0.5.1 → 0.5.2

## [0.5.1] — 2026-12-31

### Añadido

**Instrucciones adicionales y foto de modelo de referencia (F3.2)**
- `app/prompt.py`: `build()` acepta `extra_instructions` y `model_reference`; bloque `DRESS_REALISM` mejorado con reglas de oro para no inventar detalles, piel natural y sin marcas de agua.
- `app/services/generation_service.py`: `prepare()` y `generate()` aceptan `extra_instructions` y `model_reference`.
- `app/window.py`: `generate()` acepta `extra_instructions` y `model_reference` (decodifica base64 desde el frontend).
- `web/index.html`: campo de texto "Instrucciones adicionales" e input de archivo "Foto de la modelo (referencia de identidad)".
- `web/app.js`: envía instrucciones adicionales y foto de modelo (como base64) al generar.
- `web/i18n.js`: traducciones EN/ES para el nuevo campo.

### Cambiado

- `VERSION`: 0.5.0 → 0.5.1

## [0.5.0] — 2026-12-31

### Añadido

**Instrucciones adicionales en generación (F3.1)**
- `app/prompt.py`: `build()` acepta parámetro `extra_instructions` y lo añade como bloque "INSTRUCCIONES ADICIONALES" al final del prompt.
- `app/services/generation_service.py`: `prepare()` y `generate()` aceptan `extra_instructions` y lo pasan al constructor de prompt.
- `app/window.py`: `generate()` acepta `extra_instructions` y lo pasa al servicio de generación.
- `web/index.html`: panel de "Instrucciones adicionales" con campo de texto antes del botón "Preparar generación".
- `web/app.js`: `btn-generate` envía el texto del área de instrucciones a la API al generar.
- `web/i18n.js`: traducciones para "Instrucciones adicionales", ejemplo y hint en español e inglés.

### Cambiado

- `VERSION`: 0.4.9 → 0.5.0

## [0.4.9] — 2026-12-26

### Cambiado

**Extensión de Chrome de DBLA (v1.1.2)**
- La extensión reconoce los controles de envío actuales y espera mientras se genera la imagen de ChatGPT.
- Tolera el cambio de dirección inicial del chat.
- Si la descarga de una toma se interrumpe, se puede recuperar desde el enlace privado del pedido original en ChatGPT y continuar con los ángulos restantes.
- Al actualizar desde DBLA, la nueva ventana vuelve a conectar la extensión cuando se cierra la versión anterior.
- Después de actualizar, se debe recargar DBLA Studio en `chrome://extensions` y abrir un chat nuevo.

## [0.4.8] — 2026-12-26

### Cambiado

- La extensión detecta la imagen al cargarse y avisa al comparador en cuanto el archivo está completo.
- DBLA comprueba también la carpeta periódicamente por si se pierde el aviso.
- Al actualizar, se debe recargar la extensión DBLA Studio en Chrome y abrir un chat nuevo para usar la detección inmediata.

## [0.4.7] — 2026-12-26

### Añadido

- El catálogo procesa la serie completa y muestra cada toma junto a la foto original. La primera imagen sirve de referencia para las siguientes.
- ChatGPT web y Gemini web usan Google Chrome con la sesión habitual.
- La extensión admite el envío automático de series y reintenta descargas interrumpidas.
- Cada vestido conserva su propia descarga. Se puede cancelar el ángulo pendiente, continuar la serie y seleccionar una toma para revisión sin aprobarla automáticamente.

### Cambiado

- Al actualizar, hay que recargar DBLA Studio en Chrome y abrir una pestaña nueva del motor elegido.

## [0.4.6] — 2026-12-14

### Añadido

- **Motor Gemini web** a través de la extensión de Chrome de DBLA, igual que ChatGPT web.
- Asistente guiado de instalación de la extensión en **Ajustes**, paso a paso.
- Aviso cuando la extensión en Chrome está desactualizada y hay que recargarla.

## [0.4.5] — 2026-12-12

### Añadido

- **Puente de Chrome local** (`app/chrome_bridge.py`): servidor HTTP en `127.0.0.1:47836` que actúa de intermediario entre DBLA Studio y la extensión de Chrome. Permite:
  - Preparar borradores en ChatGPT/Gemini con prompt y fotos de referencia.
  - Reclamar trabajos pendientes por sitio (`chatgpt` / `gemini`).
  - Recibir imágenes generadas desde la extensión y guardarlas en la carpeta de descarga del trabajo.
  - Recuperar descargas interrumpidas mediante enlace privado del pedido original.
- **Extensión de Chrome de DBLA (v1.1.2)**:
  - `manifest.json` con `host_permissions` para `chatgpt.com` y `gemini.google.com`.
  - Content scripts: `dbla-composer.js` (ChatGPT), `dbla-gemini-composer.js` (Gemini), `dbla-worker.js` (service worker), `dbla-result.js` (captura de imágenes generadas).
  - Instalación automática desde Python (`chrome_bridge.install_files()`).
  - Clave privada por usuario (`extension.key`).
  - Sello de compilación (`build_stamp`) para detectar versiones desactualizadas.
- **Nuevos archivos web**: `dbla-composer.js`, `dbla-gemini-composer.js`, `dbla-result.js`, `dbla-worker.js`.

### Cambiado

- `app/settings.py`: `GENERATORS` incluye ahora `"gemini_web"`; `DEFAULT_FALLBACK_ORDER` incluye entradas para `gemini_web`; nuevo campo `chatgpt_chrome_profile`.
- `config/settings.example.yaml`: documenta `gemini_web` como motor y su orden de fallback.
- `app/generators/__init__.py`: `AdapterFactory` crea `GeminiWebGenerator` para `"gemini_web"`.
- `app/window.py`: soporta el motor `gemini_web`; `available_generators()` lo incluye sin condiciones adicionales.

## [0.4.4] — 2026-12-12

### Añadido

**F0 — Base y endurecimiento (chatgpt_web como motor principal)**
- `app/generators/chatgpt_web.py` reescrito:
  - Selectores con fallbacks (múltiples opciones por elemento).
  - Viewport fijo 1280×900 (consistencia entre resoluciones/DPI).
  - `health_check()` async (detecta login expirado, captcha, UI no cargada).
  - Backoff exponencial con hasta 3 reintentos.
  - Watcher de descargas con detección de tamaño estable.
  - Pantallazo de diagnóstico automático en errores.
- `app/generators/__init__.py`:
  - `AdapterFactory` con health check y cadena de fallback automática (`chatgpt_web → chrome → manual`).
  - `create_sync()` para retrocompatibilidad.
  - `Generator` protocolo opcional con `health_check()`.
- `config/settings.example.yaml`: `generator: chatgpt_web`; nueva sección `generator_fallback_order`.

**F1a — Preparación en-app**
- `app/window.py`: refactorizado como fachada delgada que delega en servicios; `Api.preview()` delegado a `PreviewService`.
- `web/index.html`: panel "Preparación" en el inspector del catálogo con hoja de bloqueo editable y selector de vista principal (radio buttons con thumbnails).
- `web/app.js`: `updatePreparationPanel()`, `renderLocksheetEditor()`, `renderViewThumbnails()`, `updatePrepStatus()`, `checkPreparationComplete()`; botón "Generar" requiere preparación completa antes de habilitarse.

**F1b — Limpieza en-app con OpenCV**
- `app/services/cleanup_service.py` (nuevo): `CleanupService` con `start_cleanup()`, `apply_stroke()` (pincel conservar / borrador fondo), `reset_cleanup()`, `accept_cleanup()` (guarda en `work/cleaned/` y marca estado `CLEANED`), `get_cleaned_path()`, `get_mask_stats()`.
- `app/window.py`: métodos de API `cleanup_start()`, `cleanup_apply_stroke()`, `cleanup_reset()`, `cleanup_accept()`, `cleanup_stats()`, `cleanup_has()`, `cleanup_get_cleaned_path()`; `CleanupService` instanciado de forma opcional.
- `web/index.html`: panel "Limpieza del vestido" con canvas 600×800, overlay, toolbar de herramienta (pincel/borrador), slider de tamaño (10–200 px), estadísticas de cobertura.
- `web/app.js`: lógica completa de canvas (puntero, trazo, vista previa en tiempo real), botones Iniciar/Restablecer/Aceptar, integración con `select()`.

**F2 — Calidad automática**
- `app/services/quality_service.py` (nuevo): `QualityService` con 4 métricas:
  - SSIM (similitud estructural original vs resultado).
  - Ratio de bordes anormales (detecta candy-wrapper / elementos inventados).
  - Marca de agua fantasma (halo estructural).
  - Textura de piel (detecta piel demasiado lisa / render).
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

- `app/window.py`: refactorizado como fachada delgada (~700 líneas) delegando en 6 servicios; `generate()` ahora síncrono; `PreviewService` recibe `store`.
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

## [0.4.1] — 2026-11-28

Versión de referencia antes de las mejoras F0–F3. Detalles en `docs/BASE-DE-CONOCIMIENTO.md` y `docs/DECISIONES-DE-CONSTRUCCION.md`.

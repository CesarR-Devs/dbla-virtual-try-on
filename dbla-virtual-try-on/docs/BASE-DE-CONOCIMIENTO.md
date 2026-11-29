# DBLA Virtual Try-On

Referencia de producto, arquitectura y estado del desarrollo. La revisión del 28 de noviembre de 2026 parte de `ef71945` e incluye las correcciones locales del flujo manual. El proyecto vive en el subdirectorio `dbla-virtual-try-on` del repositorio de Dresses By Linda and Agnes.

## Producto y criterio de publicación

La aplicación ayuda al equipo de la tienda a convertir fotografías de vestidos de novia en maniquí en imágenes editoriales de esos mismos vestidos puestos en una persona. La fotografía real permanece en la ficha del producto como evidencia. La imagen editorial complementa esa ficha mostrando la caída de la prenda. El diseño exige preservar escote, tirantes, silueta, encaje, color, cola, remate y encuadre. Si una parte queda fuera de las referencias, se registra como desconocida y se conserva el encuadre o se pide otra foto.

La herramienta organiza archivos, prepara instrucciones, mide defectos y registra la revisión y la entrega. La generación se delega a un adaptador. La persona operadora compara la prenda, decide sobre los defectos y autoriza la entrega. La aplicación copia la imagen aprobada al Drive sincronizado para que el equipo la publique.

## Flujo implementado

```mermaid
flowchart LR
    A["Fotografías sincronizadas con Drive"] --> B["Escaneo y registro en SQLite"]
    B --> C["Referencias, encuadre y hoja de bloqueo"]
    C --> D["Prompt y generador"]
    D --> E["Resultado asociado al trabajo"]
    E --> F["Mediciones de textura y fantasma"]
    F --> G["Comparación y decisión humana"]
    G -->|Aprobar| H["Copia en Aprobadas"]
    G -->|Rechazar| I["Motivos en el historial"]
```

1. **Ingesta.** El escáner espera dos segundos de forma conjunta para comprobar tamaños estables y verifica que las imágenes puedan decodificarse. Una imagen suelta origina un trabajo `single`. Dentro de un set, una carpeta de vestido agrupa vistas en un trabajo `angles`. Una carpeta de primer nivel con 2 a 12 imágenes y sin subcarpetas se marca como ambigua. Las vistas pendientes y las anidaciones profundas también producen avisos. Se excluye `Aprobadas` sin distinguir mayúsculas. La referencia principal favorece nombres con pistas de frente y, dentro de ese grupo o en su ausencia, el archivo de mayor tamaño.
2. **Identidad y estado.** La clave visible proviene de la ruta relativa. SQLite identifica los trabajos por SHA‑256 de la foto principal y conserva las rutas conocidas en `paths`, las transiciones en `history` y la elección de encuadre en `crop_choices`. Los duplicados exactos comparten estado, aunque pueden seguir apareciendo como entradas de catálogo. El visor usa la ruta del último evento de generación o entrega. Las referencias secundarias quedan fuera del hash.
3. **Preparación.** El operador decide si el vestido está entero, si se debe reproducir el recorte o si hay que pedir otra foto. La limpieza opcional usa una máscara OpenCV para aislar la prenda sobre gris y conservar píxeles en el borde. `Api.prepare()` guarda el derivado en `work/cleaned`. `Api.generate()` pasa las referencias originales al adaptador.
4. **Instrucción.** `work/locksheets/<sku>.locksheet.json` registra atributos visibles, rasgos que deben mantenerse, fuentes e incógnitas. Si falta, se usa una hoja provisional que remite a lo fotografiado. El prompt conserva la vista, enumera los atributos bloqueados, establece condiciones de fallo y añade una escena. Con la opción de mismo recorte incluye la prohibición explícita de extender el vestido.
5. **Generación.** El adaptador manual prepara archivos para el operador. Los adaptadores Chrome y API pueden devolver directamente una imagen, que `Api.generate()` registra con `attach_result()`. Las tres opciones comparten la interfaz `generate(prompt, references, out) → GenResult`.
6. **Control y entrega.** `run_checks()` guarda el informe como `CHECKED` y pasa el trabajo a `NEEDS_REVIEW`. La regla explícita de SQLite exige ese estado para aprobar. La aprobación llama a `deliver()`, que copia la imagen en `inbox/Aprobadas` con un nombre como `Set 11.6.25__E2343.png`, conserva la extensión y rechaza nombres existentes. Tras copiar, registra `DELIVERED`. Rechazar registra `FAILED` y los motivos en el historial.

## Adaptadores

| Motor | Implementación | Evidencia y límites |
| --- | --- | --- |
| `manual` | En `work/staging/<clave>` escribe `prompt.txt` y copia las referencias. Pulsa **Elegir archivo de resultado** y selecciona la imagen exacta en el explorador. | Predeterminado y activo en la configuración local. Se valida la imagen y se guarda una copia por intento, de modo que sustituir el archivo original no modifique el resultado bajo revisión. |
| `chatgpt_web` | Prepara `prompt.txt` y referencias numeradas, copia el prompt al portapapeles y abre ChatGPT en el navegador predeterminado. Adjunta las fotos, pega el prompt con **Ctrl+V** y guarda la imagen en la ruta que muestra **Abrir carpeta de descarga**. **Copiar prompt** permite volver a copiarlo durante el intento. Cada intento tiene su propia carpeta `descarga`. DBLA importa el archivo local cuando está listo. | Disponible sin clave en los tres flujos. ChatGPT procesa la generación en su servicio web. La app abre una URL sin fotos ni prompt y lee la imagen una vez guardada por el usuario. |
| `chrome` | Playwright abre una pestaña de Gemini mediante CDP en Chrome con perfil dedicado y sesión iniciada. Los selectores viven en `GeminiSelectors`. El resultado se captura como imagen renderizada. | Los tests usan una página simulada. El historial registra un ajuste de selectores sobre la página real y el código documenta una captura previa de 896 × 1195. El flujo actual completo y la calidad del archivo entregado siguen pendientes de validación real. La configuración exige `chrome_profile` aunque la conexión usa el puerto CDP y el lanzador define su propia ruta. |
| `gemini` | Realiza una petición individual a la API con el prompt y las referencias embebidas. Usa `GEMINI_API_KEY` y el modelo configurado en el código. | La equivalencia visual con Gemini web sigue pendiente. El diseño documentó un bloqueo histórico de facturación el 25 de noviembre. La disponibilidad y la facturación actuales quedaron sin comprobar. |
| `openai` | Usa GPT Image 2.6 Sunburst en `/v1/images/edits`, con la foto principal primero, hasta 16 referencias, un PNG, calidad alta y tamaño automático. Lee `OPENAI_API_KEY`. | Recibe el mismo prompt de la aplicación y pasa por la misma revisión. Se probó con una respuesta simulada. La fidelidad de encaje, silueta, cola y encuadre frente a Gemini requiere imágenes reales. |

El selector **Generador** cambia de motor durante la sesión. Para elegir el motor inicial, configura `generator` en `settings.yaml`. OpenAI usa la [API de edición de imágenes](https://developers.openai.com/api/reference/resources/images/methods/edit) con facturación de API.

**Preparar y abrir ChatGPT** conecta con el Chrome dedicado o lo inicia si el perfil ya existe. Escribe el prompt en un borrador y confirma los adjuntos en orden. Para preparar el perfil por primera vez, ejecuta `python tools/chrome_attach.py --signin --site chatgpt`, inicia sesión y cierra ese Chrome. Esta función requiere el extra `[chrome]` de Python. El operador revisa y envía el borrador. Si falla la conexión, el inicio de sesión, el cuadro de mensaje o los adjuntos, DBLA indica el paso y conserva el flujo manual.

### Supervisión y ajustes

Los tres flujos tienen **Supervisar resultado**, independiente del generador. **Local** es el supervisor inicial. Lee la imagen en el equipo y muestra comprobaciones y una lista de revisión. En catálogo recupera las mediciones disponibles de textura y fantasma de marca de agua. El modo local prescinde de un modelo de lenguaje y de solicitudes de red. Los supervisores opcionales ChatGPT y Claude hacen una revisión visual de solo lectura comparando el resultado con hasta ocho referencias mediante sus APIs remotas. La foto de una clienta requiere confirmar permiso por separado para esa revisión.

**Ajustes** permite guardar el idioma de la interfaz y los informes en `work/preferences.json`. Las claves de OpenAI, Anthropic y Gemini se guardan en el Administrador de credenciales de Windows. La interfaz recibe estados de disponibilidad. Las claves existentes en variables de entorno también se reconocen. OpenAI habilita generación y supervisión, Anthropic habilita supervisión y Gemini habilita generación por API. El estado de disponibilidad comprueba la presencia de una clave y la primera petición comprueba si el servicio la acepta.

El escaneo, la preparación de referencias y prompt, la generación mediante API y las mediciones de catálogo se pueden ejecutar sin pasos manuales intermedios una vez iniciados. La supervisión remota se solicita explícitamente. El catálogo exige aprobación humana antes de copiar a `Aprobadas`. El procesamiento por lotes en segundo plano, las colas permanentes y los reintentos automáticos quedan fuera del flujo actual.

### Ángulos y fondo en Catálogo

Cuando un trabajo tiene varias fotos del vestido, el visor muestra una miniatura por ángulo. Pulsar una miniatura muestra esa foto en el panel Original y la selecciona como **Principal** para la generación. La app conserva esta selección por trabajo durante la sesión.

Si la biblioteca tiene una referencia con metadatos de la misma carpeta, **Usar referencia guardada** permite elegirla como imagen principal en Catálogo. Su ángulo fija la salida y las fotos originales acompañan el prompt como comprobación de la prenda.

**Foto de ambiente** permite elegir, cambiar o quitar un fondo por trabajo durante la sesión. Si se elige una imagen, se adjunta después de los ángulos del vestido y el prompt la identifica como referencia de ambiente. Sin esa imagen se usa la escena habitual.

**Generar todos los ángulos** crea una serie de una imagen por foto original. Si ya hay un resultado de catálogo, **Usar resultado actual y continuar** lo incorpora como primera toma y genera los ángulos restantes. Sin resultado previo, la foto principal seleccionada produce la primera toma y requiere confirmación. Cada petición posterior usa la foto correspondiente para su encuadre y reutiliza la toma base para la identidad de la modelo, el lugar y la iluminación.

La serie activa, los resultados y el intento pendiente se recuperan al reabrir. **Abrir carpeta de resultados** abre `work/series-catalogo/<vestido>/<intento>/resultados`. El visor de cada resultado ofrece **Regenerar este ángulo**. **Regenerar toda la serie** crea una serie aparte. **Regenerar imagen principal** prepara una nueva versión para revisar en catálogo. Las versiones anteriores y las imágenes entregadas permanecen en sus carpetas. Con ChatGPT web, el operador envía cada borrador y guarda la descarga para importarla. Los motores API pueden continuar una serie después de confirmar la base.

### Prueba con clienta

La vista **Prueba con clienta** pide la foto de la clienta y la del vestido. La primera fija la identidad, la pose y el encuadre de la muestra. La segunda fija la prenda. La muestra es una visualización aproximada. En modo manual se preparan el prompt y las dos referencias numeradas y luego se elige el archivo final. Los motores automáticos requieren confirmar el permiso de la clienta antes de enviar ambas fotos.

El resultado se guarda en `work/muestras-clienta/<intento>/`. Los intentos manuales guardan además las copias de las referencias. Limpiar selección despeja el visor y conserva los archivos que ya se guardaron. Este flujo queda fuera de SQLite, la bandeja de catálogo y `Aprobadas`.

### Referencia de vestido

La vista **Referencia de vestido** escanea las imágenes compatibles del primer nivel de una carpeta que contiene un solo vestido. Si alguna imagen todavía no es legible, muestra el nombre y permite reescanear antes de generar. El prompt identifica por su nombre completo el archivo que fija la vista y el encuadre y enumera los nombres completos de las fotos de apoyo. En ChatGPT web usa los nombres exactos de los archivos preparados, con su prefijo y extensión. El prompt pide una sola imagen del vestido sin soporte visible sobre gris neutro `#808080`, conservando los detalles visibles. El operador revisa el resultado antes de guardarlo.

**Guardar en la biblioteca** copia la imagen a `work/referencias-vestidos` con un JSON que registra la carpeta, los ángulos, la vista principal y el motor. El nombre se forma con la carpeta padre y la del vestido en minúsculas y sin espacios. Por ejemplo, `Set 01/15` da `set01-15.jpg` para un JPEG, y el mismo nombre con `.png` para un PNG. Una referencia existente para el mismo set y vestido se conserva aunque el nuevo archivo tenga otro formato. En **Prueba con clienta → Elegir de la biblioteca** se puede seleccionar la imagen después de reiniciar la aplicación. Los originales siguen disponibles como evidencia del diseño. El motor OpenAI acepta hasta 16 imágenes por petición y devuelve un error si se supera ese límite.

## Controles de calidad y sus límites

- **Textura de piel.** Normaliza a 1100 px de ancho y mide detalle de alta frecuencia. El umbral local de `9.0` solo se aplica a una región indicada por la persona operadora. El detector facial da una región aproximada y puede devolver un valor sin veredicto calibrado. El diseño registra cuatro fotos reales alrededor de 9.5–15.1 y un ensayo de Gemini que pasó de aproximadamente 1.7 a 15.3 al convertir la piel lisa en condición explícita de fallo. Son mediciones históricas sobre muestras de la tienda.
- **Fantasma de marca de agua.** Busca energía estructural en áreas suficientemente uniformes. Por debajo de `2.0` el informe marca limpio y, cuando no encuentra área adecuada, devuelve no medible. El diseño registra 8.81 para una imagen con halo y 1.01 tras una regeneración limpia.
- **Fidelidad y encuadre.** El operador compara encaje, silueta y remate con el original. El equipo descartó cinco enfoques de detección automática de extensión del encuadre por falta de separación fiable en las muestras. Los resultados de FLUX.2 documentan redibujo de encaje y el aislamiento generativo llegó a inventar un borde de cola. Por eso el recorte local es mecánico y la aprobación requiere revisión visual.

## Mapa del código

| Área | Puntos de entrada |
| --- | --- |
| Inicio, configuración y puente local | [app/window.py](../app/window.py), [app/settings.py](../app/settings.py), [configuración de ejemplo](../config/settings.example.yaml) |
| Ingesta, identidad, historial y entrega | [app/scanner.py](../app/scanner.py), [app/store.py](../app/store.py), [app/deliver.py](../app/deliver.py) |
| Referencias, recorte e instrucciones | [app/vision.py](../app/vision.py), [app/cleanup.py](../app/cleanup.py), [app/locksheet.py](../app/locksheet.py), [app/prompt.py](../app/prompt.py) |
| Generación y mediciones | [app/generators](../app/generators), [app/checks](../app/checks), [medición por CLI](../tools/skin_texture.py) |
| Interfaz | [web/index.html](../web/index.html), [web/app.js](../web/app.js), [web/app.css](../web/app.css) |
| Pruebas | [tests](../tests), en especial [flujo de la API y regresiones](../tests/test_review_fixes.py) y [adaptador Chrome simulado](../tests/test_chrome_generator.py) |

Python y pywebview arrancan una ventana local de Windows. HTML, CSS y JavaScript llaman a `window.pywebview.api`. En Windows, pywebview sirve los recursos de la interfaz en loopback. Las miniaturas y las fotos llegan al visor por el puente de Python para que funcione cuando WebView bloquea las URL `file://`. OpenCV, NumPy y Pillow cubren el procesamiento de imagen y PyYAML carga la configuración. Se usa OpenCV 4 completo por el clasificador Haar. Playwright es opcional.

## Estado comprobado al 28 de noviembre de 2026

| Área | Resultado |
| --- | --- |
| Configuración local | `config/settings.yaml` existe. Selecciona `manual` por defecto y apunta al Drive sincronizado `G:/My Drive/Dresses By Linda and Agnes/DBLA-Studio`. El directorio de trabajo efectivo es `%LOCALAPPDATA%/DBLA-VTO`. |
| Cola real | El inbox configurado contenía solamente `desktop.ini`. `Aprobadas` aún no existía. La base local consultada en modo lectura tenía cero trabajos y cero eventos. `D:/DBLA-Studio` y `D:/DBLA-VTO` son rutas distintas del inbox y del directorio de trabajo efectivos. |
| Python | `pytest -q` completó 118 pruebas exitosas con Python 3.13.0. Incluye selección de archivo, muestras, referencias, supervisión simulada y preparación e importación desde una carpeta de descargas de ChatGPT web. |
| Ventana | Se corrigió el bloqueo de JavaScript y se verificó la ventana nativa de pywebview con un inbox temporal. Se visualizaron el original y el resultado, se importó, se aprobó, se preservó un archivo de destino existente y se completó la entrega al reintentar. |
| Servicios externos | Durante esta revisión no se ejecutaron generaciones reales, se enviaron fotografías ni se realizaron entregas al Drive. |

### Pendientes observados en el código

1. **Preparación avanzada.** La edición de hojas de bloqueo, la vista de limpieza y la selección manual de la foto principal siguen fuera de la ventana.
2. **Validación de motores.** Queda un ensayo completo con fotos autorizadas, comparación de fidelidad por motor y verificación de la resolución.

El filtro de estado reemplaza las pestañas de navegación provisionales. Reescanear vuelve a leer el inbox desde la misma sesión. Abrir un trabajo reutiliza su informe guardado y conserva los estados finales. Una aprobación cuya copia no pudo completarse aparece como **Por entregar** y admite **Reintentar entrega**.

## Comandos y fuentes

Desde el directorio del proyecto en PowerShell, con el entorno virtual existente:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --check web/app.js
.\.venv\Scripts\python.exe -m app.window
```

En otra máquina, preparar Python 3.12 o posterior, crear el entorno virtual, instalar las dependencias de [pyproject.toml](../pyproject.toml) y copiar [settings.example.yaml](../config/settings.example.yaml) a `config/settings.yaml`.

El paquete incluye los adaptadores, controles y archivos de la interfaz. Para iniciar una instalación desde una carpeta distinta del checkout, usa `dbla-vto --config C:/ruta/settings.yaml`.

- [Especificación del 25 de noviembre](superpowers/specs/2026-11-25-dbla-virtual-try-on-design.md) y [evidencia fotográfica](evidencia/) para entender el criterio de fidelidad y las mediciones originales.
- [Plan de implementación](superpowers/plans/2026-11-25-dbla-virtual-try-on.md) y [registro de decisiones](DECISIONES-DE-CONSTRUCCION.md) para reconstruir los cambios. El núcleo se integró en `c6f0fde`. La selección de motores y el adaptador Chrome llegaron después en `9b369a2`, el perfil dedicado en `ab844e3` y el ajuste de selectores en `ef71945`. Algunos comentarios de la configuración y del registro describen etapas anteriores.
- [Guía visual](UI-STYLE.md) para los principios de comparación lado a lado, zoom sincronizado y jerarquía de estados.

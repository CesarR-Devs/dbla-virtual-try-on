# Plan de mejoras para DBLA Studio

## Objetivo

Que una operadora que solo habla inglés pueda abrir un vestido, entender qué tiene listo, continuar el trabajo pendiente y encontrar los archivos aprobados por su cuenta. La primera entrega combina la ficha del vestido y una revisión visual más precisa. La cola de trabajos y las mejoras de entrega se incorporan después de probar ese recorrido.

## Alcance

- Reunir en una ficha las fotos originales, el catálogo, la referencia del vestido, el 360° y el 3D. Dar acceso a **Client try-on** desde la ficha y mantener los datos de cada clienta en su sesión privada.
- Mejorar la selección del encuadre, la revisión de resultados, la recuperación tras interrupciones y el acceso a los archivos terminados. Mantener una decisión humana antes de publicar resultados.
- Dejar para una fase futura la simulación física con moldes y tela. Este plan aprovecha los motores y flujos que ya tiene DBLA.

## Fase 1 · Ficha del vestido y revisión

- [ ] **Medir el flujo actual.** Usar `Set 01 / 3` y un set de prueba con dos vestidos del mismo nombre en carpetas distintas. Registrar pasos, dudas y errores al elegir un ángulo, revisar una imagen y abrir el archivo entregado. Usar datos ficticios para Client try-on.
- [ ] **Reunir los trabajos de cada vestido.** Usar el identificador de catálogo de `app/scanner.py` y `app/store.py` para vincular resultados y borradores. Leer los intentos de `app/dress_views.py` y las referencias existentes. Conservar los archivos y rutas al actualizar. Si un registro anterior tiene más de una coincidencia, dejarlo disponible en su sección actual hasta que la operadora elija dónde vincularlo.
- [ ] **Crear la ficha y la navegación.** En `web/index.html` y `web/app.js`, mostrar las miniaturas, marcar cuál foto está seleccionada para generar y destacar la próxima acción. Añadir **Continue work** y **Open finished files** cuando correspondan. Poner el motor y el supervisor en **More options**, recordar la última elección por proceso y mantener accesibles las secciones actuales durante la transición.
- [ ] **Mejorar la revisión visual y el reemplazo.** Dar a **Original / Result** zoom y desplazamiento sincronizados. En catálogo, revisar la distancia, el recorte y el ángulo de la foto seleccionada. En 360°, comparar con las vistas vecinas y las cuatro vistas aprobadas para detectar saltos de altura, escala o posición. Incluir una lista breve para revisar escote, corpiño, encaje y cola, además de piel, cabello e iluminación si hay una persona. Guardar cada regeneración como borrador y reemplazar la imagen visible como aprobada solo tras una nueva aprobación y una entrega exitosa.
- [x] **Añadir un tour guiado con un vestido de ejemplo.** Ofrecer **Take a quick tour** la primera vez que se abra la ficha y **Start guided tour** desde **Help**. Guiar a la operadora en inglés sencillo para elegir una miniatura, abrir **Review result**, comparar el encuadre con zoom sincronizado y practicar la aprobación y la apertura del resultado. Usar ilustraciones precargadas en una sesión de práctica. Permitir avanzar, retroceder, salir y volver a empezar con ratón o teclado. Recordar la decisión de omitir o completar el tour en esta instalación.

## Fase 2 · Cola de trabajo y recuperación

- [ ] **Guardar el progreso de la cola.** Usar `app/store.py` para registrar el vestido, el proceso, el ángulo, el motor y el siguiente paso, reutilizando los estados de cada flujo cuando sea posible. Mostrar estados claros como **Waiting for your download**, **Ready to review** y **Paused at view 14 of 36**.
- [ ] **Reanudar y reintentar desde el punto correcto.** Guardar cada resultado terminado, detener un lote después de la operación en curso y reintentar un solo ángulo. Con ChatGPT web, indicar cuándo enviar y dónde guardar. Con API, avanzar en segundo plano tras una confirmación que indique cuántas imágenes se solicitarán. Si una respuesta se pierde después del envío y el proveedor no permite comprobarla, mostrar esa situación antes de iniciar otra solicitud.

## Fase 3 · Entrega, ayuda y lanzamiento

- [ ] **Simplificar la entrega.** Agrupar las fotos aprobadas de catálogo por vestido, mantener las carpetas configuradas de set y vestido, y ofrecer accesos a la salida más reciente de catálogo, 360° y GLB. Ofrecer una ficha de ajuste imprimible desde la sesión privada de la clienta. Mantener fotos y medidas de clientas fuera de las exportaciones públicas.
- [ ] **Probar con la operadora y actualizar Help.** En Windows, pedirle que elija el ángulo correcto, detecte un mal recorte, regenere solo esa vista, retome el trabajo después de cerrar la app y abra el archivo aprobado. Hacer la prueba sin instrucciones verbales. Ajustar las pantallas donde necesite ayuda y documentar los pasos en inglés sencillo en `web/help.html`.
- [ ] **Validar la actualización en una copia de la instalación.** Probar con archivos y registros anteriores. Confirmar que permanecen accesibles los ajustes, originales, intentos y archivos aprobados. Preparar la actualización de un clic una vez que la primera fase supere el piloto. Entregar la cola y los paquetes de salida en entregas posteriores.

## Criterios de aceptación

| Área | Resultado esperado |
| --- | --- |
| Ficha | Cambiar de miniatura cambia la foto que se enviará a generar. Dos vestidos con el mismo nombre en sets distintos conservan sus propios trabajos. |
| Revisión | La operadora detecta por su cuenta un resultado demasiado abierto y repite solo ese ángulo. El archivo aprobado se puede abrir mientras se revisa el reemplazo. |
| Tour | La operadora puede completarlo o salir en cualquier paso y volver a abrirlo desde **Help**. Practicar la aprobación o la regeneración conserva intactos los vestidos y las carpetas de salida reales, y funciona sin conexión ni créditos. |
| Cola | Cerrar la app con un lote incompleto y volver a abrirla recupera las vistas terminadas. Una descarga o una respuesta tardía se vincula al vestido, intento y ángulo correctos. |
| Entrega | La operadora abre el resultado desde la ficha. La salida conserva set y vestido. El paquete de catálogo se comprueba con datos ficticios para verificar que solo incluya material aprobado y destinado al catálogo. |

## Avance de la primera fase

El catálogo ya abre una ficha con las fotos originales, la selección recordada por vestido, acceso a la revisión y enlaces a los otros procesos. La revisión incorpora una lista de detalles y las nuevas aprobaciones generan una revisión de archivo cuando ya existe una entrega registrada. Las entregas anteriores siguen disponibles. El tour se completó en Windows con datos ficticios y con la red bloqueada. Quedan por verificar con la operadora el recorrido con el vestido piloto y la vinculación de todos los intentos históricos en la ficha.

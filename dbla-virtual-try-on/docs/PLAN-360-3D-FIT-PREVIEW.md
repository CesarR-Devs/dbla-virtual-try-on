# Plan de DBLA para 360°, 3D y ajuste

## Enfoque

Crear una sección **360 & 3D** con dos opciones independientes. Añadir **Fit Preview** dentro de **Client try-on**. Empezar con un vestido cuyas fotos tengan encuadres y alturas distintos, y con dos fichas de medidas ficticias para probar el ajuste sin datos de clientas.

## Alcance

- **Create 360 View** parte de las fotos que ya recibe DBLA. Primero presenta cuatro vistas para revisión y, si se aprueban, completa el giro con 36 imágenes, una cada 10°. Exporta un visor web con sus imágenes.
- **Create 3D Model** permite comenzar directamente con las fotos originales. Entrega una vista interactiva y permite exportar un archivo GLB cuando el modelo pasa la revisión. Un modelo aprobado también puede servir para renderizar las 36 vistas.
- **Fit Preview** compara las medidas del vestido terminado con las de la clienta y genera una muestra visual de los cambios propuestos. Guarda la ficha por separado para revisión de la costurera.
- La autorización de publicación sigue siendo humana. La simulación física con moldes y tela se evaluará en una fase posterior si contamos con esos datos.

## Trabajo en orden

- [x] **Elegir el vestido piloto.** Seleccionar un vestido con fotos de cuerpo entero y de detalle, una vista frontal y una de espalda. Anotar qué muestran las fotos del escote, el corpiño, el encaje, la cintura y la cola. Registrar qué zonas carecen de evidencia y usar la misma ficha para evaluar 360° y 3D.
- [x] **Añadir la entrada 360 & 3D.** Incorporar las dos opciones en `web/index.html` y `web/app.js`. Reutilizar la selección de carpeta y el visor de fotos de `app/window.py`. Permitir que la operadora corrija la etiqueta de cada vista y separe las fotos de detalle. Guardar el progreso por vestido y por intento.
- [x] **Preparar las cuatro vistas iniciales del giro.** Generar frente, lateral derecho, espalda y lateral izquierdo, con fondo gris, altura, distancia y escala constantes. Mantener el mismo centro de giro y usar las fotos originales para comprobar el diseño. Marcar como aproximadas las zonas con evidencia insuficiente. Pedir aprobación de las cuatro vistas antes de preparar las 32 restantes y permitir repetir una vista por separado.
- [x] **Construir y exportar el visor giratorio.** Ordenar los archivos de 0° a 350°, con el frente como 0°. Añadir arrastre con mouse o dedo y controles de teclado. Guardar el visor y sus archivos en `Outbound/360/<set>/<vestido>/<intento>`. Mostrar una vista previa si la serie está incompleta y habilitar la exportación final cuando se hayan revisado las 36 vistas.
- [ ] **Probar la ruta 3D directa con el mismo vestido.** Evaluar una reconstrucción usando las fotos originales, sin exigir la serie de 36. Revisar el modelo contra las fotos y documentar qué detalles pudo conservar. Si el piloto pasa, incorporar vista libre, zoom y exportación GLB desde DBLA. Si las fotos resultan insuficientes, mostrar qué zonas son aproximadas y dejar su publicación pendiente de revisión.
- [x] **Añadir la ficha de medidas en Client try-on.** Separar las medidas del cuerpo de las del vestido terminado y usar una guía para que se tomen en puntos equivalentes. Empezar con busto, cintura, cadera y largo. Aceptar centímetros y pulgadas, convertir a una unidad interna y permitir dejar campos sin medir. Mostrar la diferencia por zona y, si se introduce la holgura deseada, la diferencia respecto a esa medida objetivo.
- [x] **Generar y guardar la muestra de ajuste.** Reutilizar `generate_client_sample` con los cambios escogidos por la operadora. Crear una imagen acompañada de una ficha con las medidas ingresadas, la holgura elegida, los cambios visualizados y los datos que la costurera debe comprobar. Mantener el proyecto privado y guardar las medidas localmente. Antes de usar un servicio externo, pedir permiso y enviar solo las fotos y los datos necesarios para la muestra.
- [ ] **Validar el piloto y actualizar Help.** Probar los criterios de la tabla en Windows con los dos conjuntos de prueba. Añadir a `web/help.html` instrucciones breves en inglés para cada función que pase su revisión. Publicar el 360°, la ficha de ajuste y el 3D por separado si quedan listos en fechas distintas.

## Cómo se acepta cada función

| Función | Prueba de aceptación |
| --- | --- |
| 360° | Las cuatro vistas iniciales mantienen el corpiño, el encaje, la silueta y la cola según lo visible en las originales. El giro final tiene 36 ángulos únicos, se puede manejar con mouse, dedo y teclado, y vuelve de 350° a 0° sin un salto apreciable de escala o posición. Se puede repetir un ángulo y recuperar el trabajo al reabrir DBLA. |
| 3D | El trabajo comienza con los originales aunque el vestido carezca de una serie 360°. Al rotar y acercar el modelo, la revisión del piloto encuentra fieles el escote, el corpiño y la cola en las zonas visibles. El GLB exportado abre en un visor independiente. Cuando la reconstrucción pierde un rasgo importante, queda pendiente de revisión. |
| Fit Preview | Para una cintura de vestido de 72 cm, una cintura corporal de 76 cm y 2 cm de holgura deseada, la ficha muestra 4 cm de diferencia corporal y 6 cm respecto al objetivo de 78 cm. Los mismos datos en pulgadas arrojan el mismo resultado dentro del redondeo indicado. Si falta una medida, la ficha dice **Not measured**. La posibilidad de hacer el arreglo se deja pendiente cuando faltan datos sobre costuras, cierre, forro o estructura. |

## Decisión después del piloto

Priorizar el **visor 360°** y la **ficha de medidas**. La interfaz incluye las dos rutas de visualización en el plan, con la disponibilidad de **Create 3D Model** condicionada al resultado del piloto de reconstrucción. La costurera conserva la decisión final sobre los cambios físicos del vestido.

La ruta 3D está implementada para pruebas. Permite importar y revisar un GLB local. Con una clave de Meshy permite generar desde una selección de hasta cuatro fotos originales. La fidelidad del vestido piloto con el servicio sigue pendiente de verificación.

## Vestido piloto

Se eligió **Set 01 / 3**. En la revisión local, el frente de cuerpo entero muestra el escote, los hombros descubiertos y el volumen delantero de la falda. La espalda de cuerpo entero muestra el largo y el ancho de la cola. Los acercamientos ayudan a verificar el brillo y la textura, la cintura y el cierre trasero. Hay una vista oblicua de cuerpo entero, dos fotos casi idénticas de esa vista y una vista de espalda más cerrada. Faltan laterales nítidos a 90° y 270°, y las fotos tienen escalas y recortes distintos.

| Uso | Archivo |
| --- | --- |
| Frente para 0° y primera foto 3D | `Hb5e3b70026cf4061984e7e7b73d19650P.png` |
| Espalda para 180° | `Ha8cc9eb377344b5096d1be5342373bceh.png` |
| Vista oblicua de apoyo, no lateral de 90° | `H1b3862f1cc344ac6ba4f73472eac2de6m.png` |
| Detalle de espalda | `Hcc840f4d6eea41ac9ad884cea5627d47q.png` |
| Detalle de frente | `He624e83a305d40b9b05eb893b5b45816q.png` |

Al evaluar las salidas, comprueba el escote, los hombros, el corpiño, la cintura y la cola contra estas fotos. Etiqueta los laterales como estimados. Las fotos solo se revisaron localmente. Queda pendiente medir la fidelidad de una generación real de este vestido.

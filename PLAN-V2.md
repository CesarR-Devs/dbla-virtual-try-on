# Dresses by Linda and Agnes — Tema V2

**Informe de mejoras y plan de acción**
Fecha: 2026-08-17 · Base: `theme_export__dressesbylindaandagnes/` (Venture, tema en vivo `t/22`)

## Decisiones de partida

| Decisión | Elección |
|---|---|
| Base técnica | Modernizar Venture en sitio (sin migrar a OS2) |
| Diseño | Respetar el diseño actual, arreglar la ejecución |
| Despliegue | Trabajo local sobre el export; la subida a Shopify la haces tú |
| SEO / GEO / Google Ads | **Fuera del alcance de la V2.** Fase posterior |

La V2 no cambia cómo se ve el sitio: cambia cómo está construido. El objetivo es que
el diseño que hoy existe sobre el papel se ejecute de verdad (tipografía correcta,
responsive real, carga rápida) y que el código quede en un estado sobre el que se
pueda trabajar el SEO/GEO/Ads después sin pelearse con él.

---

# Parte 1 — Informe de mejoras

## 1.1 Diagnóstico en una línea

El tema tiene un buen diseño mal ejecutado: la fuente de marca nunca se carga, se
descargan megabytes de imágenes que nadie ve, las páginas de categoría no muestran ni
el nombre ni el precio de los vestidos, y hay tres capas de parches JavaScript
tapando bugs que nunca se arreglaron de raíz.

## 1.2 Bloque A — Fundaciones

**A1. La tipografía de marca no existe en producción.**
Las 10 secciones custom declaran `font-family: 'Quicksand', sans-serif`. El sitio solo
carga Karla y Unica One (`snippets/google-fonts.liquid`, dirigido por los settings de
Venture). Resultado: toda la home se renderiza con la fuente por defecto del navegador.
Es el defecto más visible del sitio y el más barato de arreglar.

*Mejora:* auto-hospedar Quicksand en `assets/` como woff2 (pesos 300/400/500/600),
`font-display: swap`, `<link rel=preload>` del peso principal. Auto-hospedada en lugar
de Google Fonts: elimina una conexión a tercero en la ruta crítica y evita el bloqueo
de render. Exponerla como variable CSS, no repetida en 10 ficheros.

**A2. No hay sistema de estilos.**
19 bloques `<style>` inline repartidos entre secciones, templates y el layout. Los
colores de marca (`#84746c`, `#1a1a18`, `#fdfdfd`) están escritos a mano decenas de
veces. Cambiar un color de marca hoy significa buscar y reemplazar en 19 sitios.

*Mejora:* un único `snippets/tokens.liquid` con custom properties CSS
(`--brand-taupe`, `--ink`, `--font-display`, escala de espaciado y de tipografía) e
inyectado una sola vez en `theme.liquid`. Las secciones pasan a consumir variables.
No cambia ni un píxel del resultado visual; cambia el coste de cada modificación futura.

**A3. Código muerto y frágil.**
- `templates/page.new-static.liquid`: 81 KB, 1391 líneas, referencia 189 imágenes que
  no existen en el export, y **no lo usa nadie** (`/pages/lace` renderiza con `page`).
- Secciones legacy sin uso: `dresses-hero-banner`, `dresses-how-it-works`,
  `testimonials`, `why-were-different`, `home-features`.
- `templates/index.liquid`: ~200 líneas de bloques Venture (featured collections /
  featured products) desactivados por settings, más un `<style>` con un `.overlay-logo`
  que ya no se usa.
- `templates/page.QUALITY CONSTRUCTION OF DRESSES.liquid`: nombre con espacios y
  mayúsculas, no referenciable como template válido.
- URLs hardcodeadas a `/cdn/shop/t/18/` en el footer y en el JSON-LD, cuando el tema
  vivo es `t/22`.

*Mejora:* eliminar lo muerto y sustituir las URLs absolutas por `asset_url`. Menos
superficie, menos confusión, export coherente.

**A4. JavaScript roto y duplicado.**
- `assets/theme.js` línea 16: `document.getElementById("ProductPhotoImg").src` sin
  comprobar null → `TypeError` en todas las páginas que no son de producto.
- jQuery se carga **dos veces**: 3.6.0 en la línea 6 de `theme.liquid` y 1.11.0 más
  abajo. Gana la 1.11.0 (2014, con CVEs conocidos y sin mantenimiento).
- La lógica de miniaturas de producto está implementada **dos veces**: en
  `theme.liquid` (inline) y en `theme.js`.
- `theme.liquid` incluye dos "watchdogs" que fuerzan la visibilidad del hero con
  `setInterval` cada 100 ms durante 5 segundos, y un tercero en `window.onload`.
  Son parches sobre un bug de fondo que nunca se diagnosticó.
- `Shopify.Image.preload({{ product.images | json }}, 'large')` precarga **todas** las
  imágenes del producto en tamaño large al cargar la ficha.

*Mejora:* eliminar la segunda copia de jQuery (quedándose con 3.6.0), unificar la
lógica de miniaturas en un solo sitio, borrar los watchdogs tras arreglar la causa
real, y quitar el preload masivo.

> **Aviso de compatibilidad:** `theme.js` empaqueta Slick Carousel, que usa
> `.error(function(){...})` en su lazy-load — API **eliminada en jQuery 3.0**. Al
> quedarnos con la 3.6.0 hay que parchear esa llamada a `.on('error', function(){...})`.
> Es un cambio de una línea, pero no es opcional. Verificado: no hay otras APIs
> rotas (`$.size()`, `$.browser`, `.bind()`, `.live()` → 0 ocurrencias).

**A5. El proyecto no está bajo control de versiones.**
No hay repositorio git. Un refactor de este tamaño sin historial ni posibilidad de
revertir es un riesgo innecesario.

## 1.3 Bloque B — Rendimiento

Cifras medidas en producción, viewport móvil de 375 px:

| Página | Problema | Medido |
|---|---|---|
| Home | 4 slides de hero a `2200x` cargados los 4 a la vez | **~1,6 MB** (458+363+447+319 KB) |
| Colección | 49 imágenes 1000×1500, **ninguna** con lazy loading | **~7,0 MB** |
| Producto | Precarga de todas las imágenes en `large` | 18 imágenes |

**B1. Hero: 1,6 MB para mostrar una imagen.**
El slider mete los 4 slides en el DOM y los alterna con CSS, así que el navegador
descarga los cuatro. Además usa `img_url: '2200x'` sin `srcset` y sin imagen móvil
configurada: en un móvil de 375 px se baja la imagen de 2200 px completa.

*Mejora:* `srcset` + `sizes` con variantes de 640/960/1400/2200; `fetchpriority="high"`
y `preload` solo en el slide 1 (es el LCP); `loading="lazy"` en los slides 2-4;
`width`/`height` explícitos para reservar el espacio y matar el CLS; imagen móvil en
formato retrato por bloque. Objetivo: **de ~1,6 MB a <250 KB** en la carga inicial.

**B2. Colección: 7 MB por página.**
`templates/collection.liquid` pagina de 50 en 50, sirve cada imagen a 1000×1500 para
mostrarla a 331 px, y no usa `loading="lazy"` en ninguna. Encima carga Masonry desde
`unpkg.com` (tercero externo, bloqueante) aunque el tema ya trae
`assets/masonry.pkgd.min.js`, y el layout salta cuando Masonry recalcula.

*Mejora:* `srcset`/`sizes` reales, `loading="lazy"` + `decoding="async"` en todo lo que
esté bajo el pliegue, dimensiones explícitas, y **sustituir Masonry por CSS
multi-columna** (`column-count` responsive). Elimina 24 KB de JS, la petición a unpkg
y el reflow al cargar. Bajar la paginación de 50 a 24-36 por página.
Objetivo: **de ~7 MB a <900 KB** en la carga inicial.

**B3. Terceros y peso base.**
36 scripts en la home. Dos contenedores GTM distintos (`GTM-PS2Z6Q9V` y `GTM-PNZHGD8Q`
"Ramiro Tags") además de gtag de Google Ads cargado por separado. `modernizr.min.js`
(5 KB) es innecesario en 2026. `noUiSlider` desde cdnjs, más `flatpickr`, `luxon` y
`math.min.js` servidos desde Shopify Files.

*Mejora:* auditar qué carga cada cosa y quién la usa; quitar Modernizr; verificar si
flatpickr/luxon/math/noUiSlider siguen usados o son restos de una app desinstalada;
consolidar la duplicidad de GTM. **Los dos GTM y el pixel no se tocan sin tu visto
bueno** — pueden estar alimentando campañas activas.

**B4. CSS.**
`theme.scss.liquid` son 110 KB de Venture completo, del que las páginas custom usan
una fracción. Más los 19 `<style>` inline que se re-descargan con cada HTML porque no
son cacheables.

*Mejora:* mover los estilos de sección a un asset cacheable, purgar el CSS de Venture
que ya no aplica (con medida antes/después, sin heroicidades).

## 1.4 Bloque C — Responsive, UX y accesibilidad

**C1. Dos headers duplicados, ninguno completo.**
`header-home.liquid` (644 líneas) y `header-pages.liquid` (1189 líneas) son casi el
mismo componente copiado. Consecuencias:
- La home **no tiene carrito, ni buscador, ni acceso a cuenta**. El resto del sitio sí.
- El logo **no es un enlace** a la home en ninguno de los dos.
- El menú está **hardcodeado con URLs absolutas**, no usa `linklists`: no se puede
  editar desde el admin de Shopify y hay que tocar dos ficheros para cambiar un enlace.
- Los desplegables se abren solo con `:hover` (`onclick="return false;"` en el enlace
  padre): inutilizables con teclado y problemáticos en táctil.

*Mejora:* **una sola sección `header`** parametrizada, alimentada desde `linklists`,
con carrito/buscador/cuenta en todas las páginas, logo enlazado, navegación por teclado
(`aria-expanded`, cierre con `Esc`, foco visible) y menú móvil accesible.

**C2. La página de colección no vende.**
Es un muro de imágenes con un botón "VIEW" al hover. **Sin H1, sin nombre de vestido,
sin precio, sin ordenación, sin filtros, sin contador de resultados.** En móvil el hover
no existe, así que el botón "VIEW" es directamente invisible hasta que tocas.

*Mejora:* mantener la estética de muro (es una decisión de diseño válida para novia)
pero añadir la información que falta: H1 de colección, nombre y precio bajo cada
imagen, contador de resultados y ordenación. En móvil, la card entera es el enlace.

**C3. La ficha de producto no tiene H1.**
El título del vestido es un `<h3>`. No hay ningún `<h1>` en la página. Tampoco en la
home ni en la colección. Es un problema de estructura del documento, no solo de SEO:
afecta a lectores de pantalla y a la navegación por encabezados.

*Mejora:* jerarquía correcta en las tres plantillas — un `<h1>` por página, y `h2`/`h3`
consistentes por debajo. Sin tocar el aspecto visual (se ajusta con CSS).

**C4. Responsive sin verificar.**
El carrusel de colecciones se desborda 500 px fuera del viewport en móvil (contenido,
no rompe la página, pero no hay indicación de scroll). Los tamaños de fuente usan
`clamp()` en unas secciones y píxeles fijos en otras. Los breakpoints varían entre
767/768, 899/900, 991 y 1199 según el fichero.

*Mejora:* unificar breakpoints en tokens, escala tipográfica fluida coherente,
áreas táctiles ≥44 px, y verificación real en 320/375/414/768/1024/1440.

**C5. Accesibilidad base.**
Sin foco visible en varios controles, `alt` heredados sin revisar, drawers y slider sin
atributos ARIA, el slider con `setInterval` que ignora `prefers-reduced-motion` y no se
pausa nunca.

*Mejora:* pasada de accesibilidad de nivel básico (no certificación WCAG): foco,
etiquetas, ARIA en los componentes interactivos, respeto a `prefers-reduced-motion`.

## 1.5 Qué NO se toca en la V2

- **Apps de terceros**: EComposer (`ecom_*`), Easify Product Options, HulkApps Form
  Builder. Sus snippets se dejan intactos. Solo se documenta qué inyecta cada una.
- **Contenido**: textos, fotos, productos y páginas del admin.
- **Contenedores de analítica y pixel**: se documenta la duplicidad, no se desactiva
  nada sin confirmación.
- **SEO on-page, GEO y Google Ads**: fase posterior. En la V2 solo se dejan las bases
  estructurales (encabezados correctos, JSON-LD consolidado en un único snippet,
  `robots.txt` recuperando `{{ robots }}`), sin trabajo de contenido ni de campañas.

---

# Parte 2 — Plan de acción

Cinco fases secuenciales. Cada tarea indica ficheros y criterio de aceptación.
Trabajo en local sobre el export; tú subes a un tema duplicado y sin publicar.

## Fase 0 — Preparación y red de seguridad

| # | Tarea | Detalle |
|---|---|---|
| 0.1 | Control de versiones | `git init` en la raíz del proyecto + commit inicial del estado actual. Sin esto no empezamos. |
| 0.2 | Export fresco y completo | Descargar de nuevo el tema `t/22` desde el admin. El export actual **no trae 189 imágenes** referenciadas. Sirve además como copia de seguridad verificada. |
| 0.3 | Tema de trabajo en Shopify | Duplicar el tema vivo → `V2 — dev` (sin publicar). Todo se prueba ahí. |
| 0.4 | Baseline de métricas | Medir y guardar: peso inicial, LCP y CLS en móvil de home, `/collections/all` y una ficha de producto. Sin baseline no hay forma de demostrar la mejora. |
| 0.5 | Inventario de terceros | Documentar qué inyecta cada app y cada contenedor de tags, para no romper nada al limpiar. |

**Salida:** repositorio inicializado, tema `V2 — dev` en Shopify, `BASELINE.md` con números.

## Fase 1 — Fundaciones

| # | Tarea | Ficheros | Aceptación |
|---|---|---|---|
| 1.1 | Auto-hospedar Quicksand (300/400/500/600 woff2) + preload + `font-display: swap` | `assets/`, `layout/theme.liquid` | `document.fonts` incluye Quicksand; la home se ve con la tipografía de marca |
| 1.2 | Crear `snippets/tokens.liquid` con custom properties (color, tipografía, espaciado, breakpoints) | nuevo + `layout/theme.liquid` | Un solo punto de verdad para la paleta |
| 1.3 | Refactorizar los 19 `<style>` inline para consumir tokens | 10 secciones + 3 templates + layout | Cero valores de marca hardcodeados; **diff visual = 0** |
| 1.4 | Arreglar el `TypeError` de `theme.js` (guard null en `ProductPhotoImg`) | `assets/theme.js.liquid` | Consola limpia en home, colección y páginas |
| 1.5 | Eliminar la segunda carga de jQuery (queda 3.6.0) **y parchear `.error(` → `.on('error',` en Slick** | `layout/theme.liquid`, `assets/theme.js.liquid` | Una sola versión de jQuery; carrusel y lazy-load funcionando |
| 1.6 | Unificar la lógica de miniaturas de producto (hoy duplicada en layout + theme.js) | `layout/theme.liquid`, `assets/theme.js.liquid` | Una sola implementación |
| 1.7 | Diagnosticar el bug real del hero y **eliminar los 3 watchdogs** de `setInterval` | `layout/theme.liquid` | Hero estable sin polling |
| 1.8 | Borrar código muerto: `page.new-static.liquid`, 5 secciones legacy, bloques Venture de `index.liquid`, template con espacios en el nombre | varios | Export coherente y más ligero |
| 1.9 | Sustituir URLs `/t/18/` por `asset_url` | `layout/theme.liquid`, `snippets/ecom_header.liquid` | Cero rutas de tema hardcodeadas |

**Salida:** mismo aspecto visual, tipografía correcta por primera vez, consola limpia,
~90 KB menos de código muerto.
**Punto de control:** subes a `V2 — dev` y validamos que no hay regresiones visuales.

## Fase 2 — Rendimiento

| # | Tarea | Ficheros | Aceptación |
|---|---|---|---|
| 2.1 | Hero responsive: `srcset`/`sizes`, `fetchpriority=high` + preload solo en slide 1, `lazy` en 2-4, `width`/`height` | `sections/hero-slider.liquid` | Carga inicial del hero **<250 KB** (desde ~1,6 MB) |
| 2.2 | Añadir soporte real de imagen móvil por slide (retrato) | `sections/hero-slider.liquid` + settings | En 375 px se sirve la variante móvil |
| 2.3 | Slider: `prefers-reduced-motion`, pausa al interactuar, swipe táctil, `aria-live` | `sections/hero-slider.liquid` | Accesible y sin animación forzada |
| 2.4 | Colección: `srcset`/`sizes`, `loading=lazy`, `decoding=async`, dimensiones explícitas | `templates/collection.liquid` | Carga inicial **<900 KB** (desde ~7 MB) |
| 2.5 | **Sustituir Masonry por CSS multi-columna**; eliminar el script de unpkg y `masonry.pkgd.min.js` | `templates/collection.liquid`, `layout/theme.liquid` | −24 KB de JS, −1 petición externa, sin reflow |
| 2.6 | Bajar la paginación de 50 a 24-36 productos | `templates/collection.liquid` | Menos peso por página |
| 2.7 | Quitar `Shopify.Image.preload` de todas las imágenes de producto | `layout/theme.liquid` | La ficha carga solo lo visible |
| 2.8 | Quitar Modernizr; auditar flatpickr / luxon / math.js / noUiSlider | `layout/theme.liquid` | Solo se carga lo que se usa |
| 2.9 | Mover los `<style>` de sección a un asset cacheable y purgar CSS muerto de Venture | `assets/theme.scss.liquid` | CSS cacheable, medida antes/después |
| 2.10 | Informe de duplicidad de GTM/pixel (**documentar, no desactivar**) | — | Decides tú qué se queda |

**Salida:** home y colección varias veces más ligeras.
**Punto de control:** medición contra el baseline de la fase 0.

## Fase 3 — Responsive, UX y accesibilidad

| # | Tarea | Ficheros | Aceptación |
|---|---|---|---|
| 3.1 | **Header unificado**: fusionar los dos en una sección con variantes | `sections/header-home.liquid` + `header-pages.liquid` → `sections/header.liquid`, `layout/theme.liquid` | Un solo componente, ~1300 líneas menos |
| 3.2 | Menú desde `linklists` (editable desde el admin de Shopify) | `sections/header.liquid` | Cambiar un enlace ya no requiere tocar código |
| 3.3 | Carrito, buscador y cuenta también en la home | `sections/header.liquid` | Header idéntico en todo el sitio |
| 3.4 | Logo enlazado a `/` | `sections/header.liquid` | Convención básica cumplida |
| 3.5 | Desplegables accesibles: teclado, `aria-expanded`, `Esc`, foco visible | `sections/header.liquid` | Navegable sin ratón |
| 3.6 | Menú móvil revisado: apertura, cierre, bloqueo de scroll, trampa de foco | `sections/header.liquid` | Usable en 375 px |
| 3.7 | Colección: H1, nombre y precio por producto, contador, ordenación; card completa clicable en móvil | `templates/collection.liquid` | La categoría informa y vende |
| 3.8 | Producto: `<h1>` real, jerarquía `h2`/`h3` correcta | `templates/product.liquid` | Un H1 por página, aspecto sin cambios |
| 3.9 | Home: H1 (visualmente integrado en el hero o en la intro) | `sections/hero-slider.liquid` / `intro-brand.liquid` | Documento con estructura correcta |
| 3.10 | Unificar breakpoints y escala tipográfica fluida | tokens + secciones | Comportamiento coherente entre secciones |
| 3.11 | Áreas táctiles ≥44 px y foco visible en todo control | global | Cumple mínimos táctiles |
| 3.12 | Barrido responsive 320 / 375 / 414 / 768 / 1024 / 1440 en home, colección, producto, carrito y páginas | todo | Cero desbordamiento horizontal |
| 3.13 | Instagram al footer (`social_instagram_link` está vacío) | `config/settings_data.json` | Su canal principal enlazado |

**Salida:** un solo header mantenible, categorías que informan, responsive verificado.

## Fase 4 — QA y entrega

| # | Tarea |
|---|---|
| 4.1 | Prueba de regresión funcional: añadir al carrito, opciones de Easify, "Ask for price" de Ricca Sposa, formularios de HulkApps, buscador, páginas de EComposer |
| 4.2 | Comparativa visual antes/después de home, colección, producto y las 15 páginas |
| 4.3 | Medición final contra el baseline (peso, LCP, CLS, consola) |
| 4.4 | Navegadores: Chrome, Safari iOS, Firefox, Edge |
| 4.5 | `CHANGELOG-V2.md` y actualización de `CONTEXT.md` |
| 4.6 | Instrucciones de publicación y plan de reversión |

## Fase 5 — Posterior a la V2 (fuera de alcance)

Queda preparado, no ejecutado:
- SEO on-page: `robots.txt` con `{{ robots }}` + `Sitemap:`, `<title>` vacío de
  `/collections`, JSON-LD consolidado sin duplicados, `Product` schema en todos los
  productos, revisión del `aggregateRating` de 176 reseñas sin reseñas visibles.
- GEO / visibilidad en buscadores de IA.
- Google Ads: `dataLayer` limpio, eventos de e-commerce, feed de producto.

---

## Objetivos medibles de la V2

| Métrica (móvil) | Hoy | Objetivo |
|---|---|---|
| Peso inicial de la home | ~2,5 MB | **<700 KB** |
| Peso inicial de colección | ~7 MB | **<900 KB** |
| Errores de consola | 1 en cada página | **0** |
| Versiones de jQuery cargadas | 2 | **1** |
| Secciones de header | 2 (1833 líneas) | **1 (~600)** |
| Desbordamiento horizontal 320-1440 | sin verificar | **0** |
| Tipografía de marca | no carga | **carga** |
| Páginas con `<h1>` | 0 de 3 plantillas clave | **3 de 3** |

## Riesgos y mitigación

| Riesgo | Mitigación |
|---|---|
| Romper apps de terceros al limpiar JS/CSS | No tocar snippets `ecom_*`; prueba funcional dedicada en la fase 4 |
| jQuery 3.6 rompe el lazy-load de Slick | Parche identificado (`.error` → `.on('error'`); verificado que no hay otras APIs rotas |
| Perder conversiones al tocar analítica | No se desactiva ningún tag en la V2; solo se documenta |
| Faltan 189 imágenes en el export | Tarea 0.2 (export fresco) antes de nada |
| Regresión visual al refactorizar estilos | Comparativa visual antes/después; los tokens replican los valores actuales |
| Cambios perdidos sin git | Tarea 0.1, bloqueante |

## Orden de ataque sugerido

Si quieres ver resultado desde el primer día, el orden de mayor impacto por esfuerzo es:

1. **1.1 Quicksand** — media hora, cambia la cara del sitio entero.
2. **2.1 Hero responsive** — de 1,6 MB a <250 KB.
3. **2.4 + 2.5 Colección** — de 7 MB a <900 KB.
4. **1.4 + 1.5 JS** — consola limpia, una sola jQuery.
5. El resto en el orden de las fases.

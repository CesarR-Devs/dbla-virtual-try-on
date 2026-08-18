# Dresses by Linda and Agnes — Contexto técnico del proyecto

> **Estado: este documento describe el tema V1**, tal y como estaba en producción
> el 2026-08-17, y se conserva como registro de la auditoría de partida.
>
> La V2 ya está implementada en local. Para el estado actual del código:
> - [CHANGELOG-V2.md](CHANGELOG-V2.md) — qué cambió y por qué
> - [DEPLOY.md](DEPLOY.md) — cómo subirlo y verificarlo
> - [BASELINE.md](BASELINE.md) — métricas del V1, para comparar
> - [PLAN-V2.md](PLAN-V2.md) — el plan que se siguió
>
> Los puntos del apartado 6 están resueltos salvo donde se indica lo contrario.

Documento de referencia generado tras auditar `theme_export__dressesbylindaandagnes/`
y explorar el sitio en producción (https://dressesbylindaandagnes.com/).
Fecha de análisis: 2026-08-17.

---

## 1. Negocio

- Atelier de novia con base en Hawái (Honolulu / Mililani), fundado en 2012 (legado familiar de 1947).
- Producto: vestidos de novia a medida (bespoke) + reventa autorizada de otras marcas.
- Marcas / segmentos del catálogo:
  - **Dresses by Linda and Agnes** — marca propia, bespoke.
  - **Ricca Sposa** — distribuidor autorizado; sin precio público, botón "Ask for price".
  - **Two Sisters Bridal Gowns** — Mother of the Bride, Prom, Quinceañera.
- Canales externos: Etsy, eBay, Instagram (@gownsbylindaandagnes), Facebook, Pinterest.
- Contacto: +1 808 461 8222 · info@dressesbylindaandagnes.com
- Parte del contenido y del schema está escrito de forma defensiva para desmentir que sean
  un revendedor chino (FAQ de "clarification", `disambiguatingDescription`, etc.).

## 2. Catálogo (según sitemap en producción)

| Recurso | Cantidad |
|---|---|
| Productos | 258 |
| Colecciones | 6 (`all`, `ready-to-ship`, `ricca-sposa`, `mother-of-the-bride`, `formal-prom-dresses`, `quinceanera`) |
| Páginas | 15 |
| Artículos de blog | 9 |

## 3. Arquitectura del tema

- **Base:** `Venture` de Shopify (tema vintage, **no Online Store 2.0**).
  No hay templates JSON ni secciones dinámicas: la home es `templates/index.liquid`
  con `{% section %}` estáticos, y la configuración vive en `config/settings_data.json`
  bajo `current.sections`.
- **Tema en vivo:** `t/22`. El export contiene URLs hardcodeadas a `t/18`
  (JSON-LD del logo, iconos de teléfono/email del footer). Hoy responden 200, pero es frágil.
- **Export incompleto:** `templates/page.new-static.liquid` (81 KB, 1391 líneas) referencia
  ~189 imágenes (`1.jpg`, `chiffon_1.jpg`, …) que **no están** en `assets/` (solo hay 41 ficheros).
  Ese template además **no se usa**: `/pages/lace` renderiza con el template `page` normal.
  Es código muerto. *(Eliminado en V2.)*

  **Corrección posterior:** la auditoría dio por muerto también
  `page.QUALITY CONSTRUCTION OF DRESSES.liquid`. Al verificarlo antes de borrarlo
  resultó que lo usa `/pages/quality-construction-of-dresses`, así que se conserva.
  Ese template referencia 8 imágenes que **están rotas en producción ahora mismo**
  (404 en `t/22`, `t/20` y `t/18`), igual que las 15 de `/pages/new-contact`.

### Layout

- `layout/theme.liquid` (921 líneas) — head con SEO dinámico escrito a mano
  (title / description / OG / Twitter), 2 contenedores GTM (`GTM-PS2Z6Q9V` +
  `GTM-PNZHGD8Q` "Ramiro Tags"), Google Ads `AW-11123714202`, JSON-LD `ClothingStore`,
  CSS y JS inline, drawer de navegación, footer.
- `layout/ecom.liquid` — layout de la app EComposer.

### Home (`templates/index.liquid`) — orden de secciones

1. `hero-slider` — slider full width, 4 slides
2. `intro-brand` — "Bespoke Bridal Couture"
3. `how-it-works` — 3 pasos
4. `featured-products` — 6 productos de `all`, sin título ni precio
5. `trust-section` — "Why We Are Different", 3 bloques
6. `collection-carousel` — 6 colecciones
7. `refund-guarantee` — "100% Peace of Mind Guarantee"
8. `random-reviews` — 8 reseñas cargadas, muestra 3 al azar
9. `instagram-gallery` — 4 imágenes
10. `final-cta-closure` — CTA doble

Debajo quedan los bloques legacy de Venture (featured collections / featured products),
desactivados por settings: código muerto dentro del template.

### Secciones (20 ficheros)

- Activas: las 10 de la home + `header-home` / `header-pages`.
- Legacy o sin uso: `dresses-hero-banner`, `dresses-how-it-works`, `testimonials`,
  `why-were-different`, `home-features`.
- De la app EComposer: `ecom-default-template-quickview`, `ecom-predictive-search`, `ecom_filters`.

### Headers (dos, duplicados)

- `header-home.liquid` (644 líneas) — solo en la home.
- `header-pages.liquid` (1189 líneas) — resto del sitio.
- Ambos tienen el **menú hardcodeado con URLs absolutas** (no usan `linklists`): el menú
  **no se puede editar desde el admin de Shopify** y hay que tocarlo en dos ficheros.
- El logo **no es un enlace** a la home en ninguno de los dos.
- `header-home` **no tiene carrito, ni buscador, ni cuenta**; `header-pages` sí los tiene.

### Templates de producto y colección (reescritos a mano)

- `templates/collection.liquid`: muro de imágenes tipo Pinterest con Masonry.
  **Sin H1, sin título de producto, sin precio, sin filtros y sin ordenación**; solo un
  botón "VIEW" al hover. Pagina de 50 en 50. Carga Masonry desde unpkg aunque el tema ya
  incluye `masonry.pkgd.min.js` como asset.
- `templates/product.liquid`: título en `<h3>` (no hay H1), microdata `schema.org/Product`,
  variantes en un `<select>` simple, campo oculto `attributes[Dress]`, y botón
  "Ask for price" para la colección `ricca-sposa`.
  El JSON-LD `Product` **solo se emite** para quinceanera / mother-of-the-bride /
  formal-prom-dresses / ricca-sposa → los productos de marca propia se quedan sin él.

### Assets

- `theme.scss.liquid` (110 KB) y `theme.js.liquid` (178 KB) son la fuente;
  `theme.scss` / `theme.js` son las versiones ya renderizadas que incluye el export.
- Extras: `modaal` (lightbox), `masonry`, `modernizr`.

## 4. Apps y terceros detectados en producción

- **EComposer** (page builder) — snippets `ecom_*`, layout `ecom.liquid`.
- **Easify Product Options** — opciones de producto.
- **Form Builder by HulkApps** — formularios.
- Ficheros sueltos en Shopify Files: `flatpickr.js`, `luxon.min.js`, `math.min.js`;
  noUiSlider desde cdnjs.
- Facebook Pixel, 2× GTM, Google Ads, GA4 (`G-SDTD68L384`, `GT-PZVTC7D`).

## 5. Diseño

- Paleta de marca: `#84746c` (topo/taupe), `#1a1a18` (texto), fondos blanco / `#fdfdfd`.
- Header en settings: `color_header_bg: #a02cb7` (morado), heredado de Venture y ajeno a la
  paleta real; los headers custom pintan sus propios colores.
- Tipografía **declarada** en las 10 secciones custom: `'Quicksand', sans-serif`.
- Tipografía **cargada** realmente: `Karla` (body) y `Unica One` (accent), vía
  `snippets/google-fonts.liquid`.
- Cada sección lleva su propio `<style>` inline (19 bloques en total), sin sistema de tokens.

---

## 6. Problemas detectados (verificados en producción)

### Críticos

1. **Quicksand nunca se carga.** Las 10 secciones custom la piden; el sitio solo carga Karla y
   Unica One. Toda la home se renderiza con la fuente por defecto del navegador.
2. **Hero: ~1,6 MB de imágenes.** 4 slides a `2200x` WebP (458 / 363 / 447 / 319 KB), sin
   atributo `loading`, sin `srcset` de desktop y sin imagen móvil configurada: en un viewport
   de 375 px se descargan los 2200 px completos. Es el mayor problema de LCP.
3. **Colección: ~7 MB de imágenes.** 49 imágenes a 1000×1500, **ninguna** con `loading="lazy"`,
   mostradas a ~331 px.
4. **Sin H1** en home, colección ni producto. El título de producto es `<h3>`.
5. **Colección sin títulos ni precios**: cero texto indexable en las páginas de categoría.

### SEO y datos estructurados

6. `robots.txt.liquid` sustituye el de Shopify sin incluir `{{ robots }}`: **no hay `Sitemap:`**
   ni los `Disallow` por defecto (/cart, /checkout, /account, /search…).
7. `/collections` (lista de colecciones) sale con `<title>` vacío: `"| Dresses By Linda and Agnes"`.
8. JSON-LD duplicado y contradictorio: `Organization` aparece en `ecom_header` y en
   `theme.liquid`; el `FAQPage` de about-us está duplicado en `ecom_footer` y `theme.liquid`;
   emails distintos (`info@` vs `dressesbylindaandagnes@gmail.com`).
9. `aggregateRating` con 176 reseñas declarado sin reseñas visibles en la página: riesgo de
   penalización de rich snippets.
10. Sin `Product` JSON-LD en los productos de marca propia; `availability` siempre `InStock`.

### Funcionalidad y UX

11. Error JS en todas las páginas: `theme.js` lee `.src` de `#ProductPhotoImg` sin comprobar
    null → `TypeError` en cualquier página que no sea de producto.
12. **Doble jQuery**: 3.6.0 y después 1.11.0; gana la 1.11.0 (de 2014, con CVEs conocidos).
13. Home sin carrito ni buscador; logo no clicable en ambos headers.
14. Menú duplicado y hardcodeado en dos secciones, no editable desde el admin.
15. Instagram vacío en el footer (`social_instagram_link`) siendo su canal principal.
16. `templates/page.new-static.liquid` (81 KB) es código muerto con 189 imágenes inexistentes.
17. Watchdogs de JS en `theme.liquid` que fuerzan la visibilidad del hero con `setInterval`
    cada 100 ms durante 5 s: parche sobre un bug de fondo nunca resuelto.

---

## 7. Notas de trabajo

- El tema es vintage (no OS2). Cualquier cambio va sobre Liquid + `settings_data.json`;
  no existen `templates/*.json`.
- Antes de subir el export a un tema nuevo hay que resolver las ~189 imágenes que faltan
  (o eliminar `page.new-static.liquid`) y las URLs a `/t/18/`.
- Fuente de la verdad para estilos y JS: los `.liquid` (`theme.scss.liquid`, `theme.js.liquid`).

# Auditoría de partida — rediseño, carga y SEO/GEO/AEO

Fecha: 2026-10-26 · Medido en producción (https://dressesbylindaandagnes.com/)
con Chrome, viewport 375×812 y escritorio, sin caché.

---

## 0. El hallazgo que condiciona todo lo demás

**Producción sigue siendo la V1.** Todo el trabajo V2 → V5 de este repo
(22,5 MB de tema, 20 commits, agosto 2026) **nunca se publicó**. El tema vivo
sigue siendo `t/22` y su última modificación es de abril de 2026
(`theme.scss.css?v=…1776194570`).

Evidencia medida hoy:

| Síntoma V1 documentado en BASELINE.md | Estado hoy en producción |
|---|---|
| Quicksand declarada pero nunca cargada | `document.fonts` → `Karla`, `Unica One`. Quicksand **no** |
| 0 `<h1>` en home, colección y producto | 0 / 0 / 0 (el título de producto sigue en `<h3>`) |
| Hero 1 587 KB | 1 407 KB de imagen en la home, 4 slides a `2200x` |
| `/collections/all` 7 047 KB, 0 de 49 diferidas | **7 047 KB**, 0 de 52 diferidas |
| Doble jQuery (3.6.0 + 1.11.0) | Las dos siguen cargándose desde `ajax.googleapis.com` |
| `robots.txt` sin `Sitemap:` ni `Disallow` | 320 bytes, solo `Allow` para 5 bots de IA |
| `<meta name="keywords">` | Sigue ahí |

Las cifras coinciden al kilobyte con el baseline de agosto. **No hay que volver
a auditar la V1: hay que decidir qué se hace con la V2-V5.**

---

## 1. Qué mide hoy el sitio

### Peso y peticiones (375 px, sin caché)

| Página | Transferido | Imágenes | Peticiones | HTML |
|---|---|---|---|---|
| Home | **3 225 KB** | 1 407 KB | 267 | 238 KB |
| `/collections/all` | **8 902 KB** | **7 047 KB** | 313 | 1 258 KB |
| Ficha de producto | 2 348 KB | 487 KB | 275 | — |
| **404** | 1 861 KB | 6 KB | 262 | — |

Que un 404 arrastre 1,8 MB y 262 peticiones mide el suelo de terceros: ese es
el peso que paga **cualquier** página antes de pintar contenido propio.

### Desglose del gasto

- **JavaScript: 863 KB** en la home (82 `<script>` en el DOM). Reparto:
  Easify Product Options (145 KB), checkout-web de Shopify (~360 KB en varios
  chunks), Facebook Pixel (112 KB + 96 KB de config), `math.min.js` (195 KB,
  suelto en Shopify Files), jQuery ×2 (186 KB combinados), HulkApps, EComposer.
- **Hero: 1 371 KB** — 4 WebP a 2200 px de ancho, las cuatro a la vez, sin
  `srcset`, sin `loading` y sin variante móvil. En un móvil de 375 px se
  descargan ~6× los píxeles necesarios. Es el LCP.
- **Colección: 7 047 KB** — 52 imágenes de 1000×1500 mostradas a ~331 px,
  **ninguna diferida**.
- **CSS del tema: 12,5 KB** gzip. El CSS no es el problema; hay además 17
  bloques `<style>` inline repartidos por las secciones.
- **27 imágenes sin `width`/`height`** en la home → CLS garantizado.

---

## 2. SEO técnico

### Crítico

1. **`robots.txt` rompe lo básico.** `templates/robots.txt.liquid` sustituye el
   de Shopify sin `{{ robots }}`: no declara `Sitemap:` y elimina todos los
   `Disallow` por defecto. `/cart`, `/checkout`, `/search` y cada combinación
   de `?sort_by=` quedan rastreables.
2. **Sin `<h1>`** en las tres plantillas que venden: home, colección y producto.
3. **Las páginas de categoría no tienen texto.** `/collections/all` sirve 1,26 MB
   de HTML para **750 caracteres de texto visible**, sin nombres de producto,
   sin precios, sin filtros, sin ordenación y sin `h1`/`h2`. Para un rastreador
   son un muro de `<img>`.
4. **Sin `Product` JSON-LD** en la ficha: solo `Organization`, `ClothingStore` e
   `ImageObject`, más microdatos antiguos. Los productos de marca propia quedan
   fuera de los resultados enriquecidos.
5. **`aggregateRating` global declarado en todas las páginas** sin reseñas
   visibles en esa página: riesgo de retirada de rich snippets.
6. **Sin migas de pan** ni `BreadcrumbList` en ninguna plantilla.
7. **Errores Liquid visibles en el pie de TODAS las páginas**:
   `Liquid error (snippets/icon-sprite line 6): Could not find asset
   snippets/icon-amazon_pay.liquid` (×4). Texto de error, indexable, en el footer.
8. **`Translation missing: en.layout.customer.log_in`** visible en el menú.
9. **8 imágenes 404** en `/pages/quality-construction-of-dresses` — justo la
   página que demuestra la calidad de la confección (`bead_picture_1..4.JPG`,
   `Ykk-zipper.jpg`, `horsehair.jpg`, `3_1pages.jpg`, `4_3_page.jpg`).
10. `/pages/contact-us` muestra caracteres rotos (`facebook:?`) y URLs en crudo.
11. Dos contenedores GTM (`GTM-PS2Z6Q9V`, `GTM-PNZHGD8Q`) + GA4 `G-SDTD68L384`
    + Ads `AW-11123714202` + Pixel de Facebook, sin consolidar.

### Inventario indexable

| Recurso | Cantidad |
|---|---|
| Productos | **271** |
| Colecciones | 7 (`all`, `featured`, `ready-to-ship`, `ricca-sposa`, `mother-of-the-bride`, `formal-prom-dresses`, `quinceanera`) |
| Páginas | 15 (incluye `frontpage`, `thank-you`, `new-contact` → candidatas a `noindex`) |
| Artículos | 9, todos de 2023, sin cadencia desde entonces |

---

## 3. GEO / AEO

### Lo que ya funciona

- `llms.txt` responde 200: es el que **genera Shopify automáticamente** (Shop
  skill + UCP/MCP). No está escrito para la marca: no dice quién es, qué
  fabrica, dónde ni por qué es distinta.
- `/sitemap_agentic_discovery.xml` y `/.well-known/ucp` activos: la tienda ya es
  operable por agentes de compra.
- `robots.txt` permite explícitamente GPTBot, Claude-Bot, Google-Extended,
  PerplexityBot y CCBot (aunque le falte todo lo demás).
- `FAQPage` en `/pages/about-us` con respuestas **visibles** en `/pages/faq`:
  dónde está la empresa, desde dónde envía, si hace réplicas, si las fotos son
  reales. Es exactamente el formato que un modelo cita.

### El problema real de GEO, y no es técnico

Una búsqueda por el nombre de la marca **no devuelve ninguna fuente
independiente**: ni Google Business Profile, ni Yelp, ni BBB, ni The Knot, ni
prensa del sector. Lo único que aparece son sus propios listados de eBay, y
**con la ubicación en conflicto: unos dicen Mililani (Hawái) y otros Chicago
(Illinois)**.

Eso explica el contenido defensivo del sitio ("¿fabricáis réplicas?", "¿las
fotos son reales?"): algún modelo ya ha dudado de ellos. Un motor de IA
triangula entre fuentes; aquí solo encuentra afirmaciones propias y un dato
contradictorio. **Ninguna mejora de schema arregla eso.** Lo que sí:

1. Google Business Profile activo y coherente con el `LocalBusiness` del sitio.
2. NAP idéntico en eBay, Etsy, Instagram, Facebook y Pinterest (corregir Chicago).
3. Citaciones de terceros en listados de *wedding dresses made in USA*
   (The Knot, USA Love List, allamerican.org): enlaces que hay que pedir.
4. `llms.txt` propio con los hechos verificables en frases cortas y afirmativas.

### Competencia que sí ocupa ese espacio

**Modern Trousseau** (atelier en Connecticut desde 1986, corte a 30+ medidas) y
**Dreamers & Lovers** (California) dominan las respuestas de IA para
"custom wedding dress made in USA". Ganan por profundidad de contenido y
corroboración externa, no por tecnología.

---

## 4. Diseño y UX (lo que se ve hoy)

- **La tipografía de marca no se carga.** Toda la home se renderiza con la
  fuente del sistema: el sitio se ve genérico por un bug, no por decisión.
- **Home sin carrito ni buscador** (solo logo, menú y *Get Started*). El logo no
  enlaza a la home.
- **Colección = muro de fotos sin información.** Sin nombre, sin precio, sin
  filtros, sin ordenación; solo un *VIEW* al hover. Para un producto de
  400-4 000 $ es una barrera de decisión, no una galería.
- **Ficha de producto:** título en `<h3>`, miniatura rota (hueco con borde azul),
  el campo `DRESS` muestra en crudo `Ready to Ship - 21(https://dressesbylinda…`,
  botón *ADD TO CART* en azul Shopify por defecto, ajeno a la paleta (#84746c),
  iconos de compartir con **Google+** (muerto desde 2019), y ni envío, ni plazos,
  ni devoluciones, ni reseñas junto al CTA.
- **Hero sin `h1`**: el titular es un párrafo en versalitas con mucho tracking,
  difícil de leer en móvil.
- El pie muestra errores de Liquid a los clientes.

---

## 5. Restricción técnica que define el rediseño

El tema es **Venture (vintage), no Online Store 2.0**. No hay `templates/*.json`
ni secciones dinámicas: la home es `templates/index.liquid` con `{% section %}`
estáticos y la configuración vive en `config/settings_data.json`. Consecuencias:

- El cliente **no puede reordenar ni editar secciones** desde el personalizador.
- El menú está hardcodeado en el tema (la V2 ya lo corrigió en local).
- No hay metafields ni app blocks modernos, ni Section Rendering API.

El rediseño tiene dos caminos, y conviene elegir **antes** de tocar nada:

| | A — Publicar V2-V5 y rediseñar encima | B — Rebuild sobre OS2 (Dawn/Horizon) |
|---|---|---|
| Esfuerzo | Bajo: el código existe y está verificado | Alto: migrar 15 páginas, 7 colecciones y 3 apps |
| Ganancia inmediata | Hero 1 587→68 KB, colección 7 047→~230 KB, h1, schema, breadcrumbs | La misma, pero sin deuda del tema vintage |
| Techo | Sigue siendo vintage: sin OS2, sin editor de secciones | Base moderna, Core Web Vitals de serie, apps nativas |
| Riesgo | Bajo y reversible (basta republicar el tema anterior) | Medio: hay que revalidar Easify, HulkApps y EComposer |

Recomendación: **A primero, B después.** Publicar V2-V5 recupera ~7 MB por
página y el SEO on-page sin tocar el negocio; el rediseño visual y la migración
a OS2 se diseñan luego sobre una base limpia y medible.

---

## 6. Lo que necesito de ti para seguir

1. ¿Rediseño **visual completo** (nueva identidad y plantillas) o
   **modernización** de lo que hay respetando la estética actual?
2. ¿Publicamos ya la V2-V5 del repo, o la congelamos?
3. Acceso al admin de Shopify (o a Shopify CLI) para subir temas y leer GSC/GA4.
4. ¿Existe Google Business Profile? ¿Quién controla eBay, Etsy e Instagram?
   (hay que arreglar el conflicto Chicago/Mililani).
5. ¿Se puede retirar o sustituir alguna app? Easify + HulkApps + EComposer
   suman la mayor parte de los 863 KB de JS.

---

## 7. Acordado el 2026-10-26, pendiente de material

Cesar va a dejar en la carpeta del proyecto **dos exports de tema**:

1. El **tema actual de Shopify** (el que está en producción). Sus **textos son
   la fuente de la verdad**: están más actualizados que los del repo y son los
   que se conservan.
2. Una **versión algo mejorada**, como referencia.

Plan al recibirlos: diferenciar ambos contra `theme_export__dressesbylindaandagnes/`
(V5 de este repo) y construir la base del rediseño = **estructura y mejoras
técnicas de la V5 + copy del tema actual**. Hasta entonces, lo de arriba vale
como diagnóstico de producción, no como descripción del código que recibiremos.

### Nueva sección pedida: blog en la home

Tres columnas con tres artículos: **el más popular + los 2 más recientes**.

Decisión pendiente, porque Shopify **no expone popularidad de artículos en
Liquid**. Opciones, de menos a más trabajo:

| Opción | Cómo se marca "el más popular" | Coste |
|---|---|---|
| Artículo fijo elegido en el personalizador | Un `article` picker en los settings de la sección | Mínimo, control manual |
| Etiqueta `popular` en el artículo | `blog.articles` filtrado por tag | Bajo, lo gestiona el cliente desde el admin |
| Métrica real de GA4 | Export periódico a un metafield | Alto, requiere automatización |

Recomendación: **picker en el personalizador**, con los 2 recientes
automáticos y excluyendo el destacado para no repetirlo. Los 9 artículos
existentes son de 2023; sin cadencia editorial, la sección envejecerá sola.

---

## 8. Google Ads y Search Console — restricciones no negociables

Hay una campaña activa. El rediseño se diseña **alrededor** de la medición, no
al revés.

### Lo que hay instalado hoy

| Qué | ID | Dónde vive |
|---|---|---|
| Google Tag Manager | `GTM-PS2Z6Q9V` | `layout/theme.liquid` |
| Google Tag Manager ("Ramiro Tags") | `GTM-PNZHGD8Q` | `layout/theme.liquid` |
| Google Ads | `AW-11123714202` | `gtag.js` en el `<head>` |
| GA4 | `G-SDTD68L384` (+ `GT-PZVTC7D`) | vía GTM / canal de Shopify |
| Facebook Pixel | `6573210689439795` | terceros |
| Verificación de Search Console | `728Hx42rBNzA3rgpuHyYU8oC-_zMH8E8baArsdmzxRI` | **meta en `layout/theme.liquid`** |

### Reglas al cambiar de tema

1. **La verificación de GSC depende del tema.** Está en un `<meta>` dentro de
   `theme.liquid`. Si el tema nuevo no lo lleva, se pierde la propiedad.
   *Acción previa:* verificar también **por DNS (registro TXT)**, que no depende
   del tema, y conservar el meta igualmente.
2. **No se tocan las URLs.** Las *final URLs* de los anuncios, las extensiones y
   el feed de Merchant Center apuntan a las rutas actuales. Cualquier cambio de
   handle de producto, colección o página rompe anuncios y obliga a 301.
3. **El `gtag` de Ads y los contenedores GTM viajan con el tema.** Si se pierden
   al publicar, las conversiones caen a cero y el Smart Bidding se descalibra en
   días — se recupera mucho más lento de lo que se rompe.
4. **Protocolo de publicación:** validar sobre la vista previa del tema con Tag
   Assistant + GA4 DebugView **antes** de publicar; publicar en horario valle;
   revisar el diagnóstico de conversiones de Ads a las 24-48 h.
5. **Remarketing dinámico:** los IDs de producto deben seguir coincidiendo con el
   feed del canal Google & YouTube de Shopify.
6. **Los dos contenedores GTM son un riesgo de duplicado** (conversiones
   infladas). Consolidar es parte del trabajo, con medición antes/después.
7. **La velocidad es dinero en Ads, no solo SEO.** La experiencia de la página
   de destino entra en el Nivel de calidad: hoy la campaña paga CPC sobre un
   hero de 1,37 MB y 267 peticiones.
8. Consent Mode v2 si hay tráfico de la UE/Reino Unido.

El repo ya tiene parte hecho: la V4 emite 7 eventos de e-commerce para GA4 y
falta cerrar `purchase` y la configuración de GTM — detalle en [ANALYTICS.md](ANALYTICS.md).

---

## 9. AEO — por qué las IAs se agarran a la reseña negativa

### Fuente localizada

Un hilo de **Weddingbee Boards**, de hace ~11 años, cuyo *slug incluye el email
de la marca* (`do-not-order-from-dressesbylindaandagnesgmail-com`) y cuyo título
es *"HORRIBLE EXP FROM 'USA' DRESS SHOP"*. Alega que la tienda opera bajo varios
nombres, que hubo disputas de PayPal y que no es un negocio estadounidense
(menciona Chicago).

### Por qué pesa tanto, y no es culpa del algoritmo

| Hecho verificado hoy | Consecuencia para un modelo |
|---|---|
| Es la **única** fuente independiente en primera persona que existe | Si solo hay un testimonio, ese testimonio *es* la respuesta |
| No hay Google Business Profile, ni Yelp, ni BBB, ni The Knot, ni WeddingWire, ni Trustpilot, ni Reddit | No hay nada con qué contrastarla |
| El 99 % positivo vive donde un modelo no lo lee: feedback de eBay (tras JS), Etsy | Existe, pero no es citable |
| El sitio declara `aggregateRating` de 176 reseñas **sin una sola reseña visible** | Señal de baja confianza, no de alta: afirmación sin evidencia |
| El slug del hilo contiene el email de marca | Coincidencia léxica máxima en consultas de marca |
| Confusión de entidad: `ricidress.com` (quejas en Trustpilot) y `dressesbylindaandagnes.weebly.com` (propiedad huérfana) | Contamina la entidad; la propia página About ya admite la conflación |
| eBay declara Mililani en unos listados y Chicago en otros | **Confirma documentalmente** la alegación del hilo |

### Estrategia, por orden de impacto

1. **Cambiar la proporción de evidencia.** No se puede borrar un hilo de 2014 ni
   pedirle a un modelo que lo ignore. La única palanca real es que deje de ser
   1 de 1 y pase a ser 1 de 20.
2. **Google Business Profile** — es el hueco más grande y el más barato de
   tapar. Hoy no existe.
3. **Perfiles con reseñas en sitios que los modelos citan**: The Knot,
   WeddingWire, Trustpilot, recomendaciones de Facebook.
4. **Reseñas reales y visibles en el sitio**, con autor y fecha, marcadas con
   `Review`; retirar el `aggregateRating` inflado y sustituirlo por el agregado
   real de lo que se muestra. Menos número, más creíble.
5. **Página canónica de hechos** que responda *literalmente* a las alegaciones
   —dónde se fabrica, por qué apareció Chicago, cómo funciona el depósito, qué
   cubre la garantía— en formato pregunta/respuesta, frases cortas y
   afirmativas. Ese formato es el que un modelo cita entero.
6. **Arreglar el NAP de eBay** (Chicago → Mililani). Mientras ese dato exista,
   la alegación tiene una prueba a favor.
7. **Reclamar o desindexar el Weebly huérfano.**
8. **Monitorización mensual**: lanzar las consultas reales
   ("is Dresses by Linda and Agnes legit", "custom wedding dress made in USA")
   en ChatGPT, Perplexity y AI Overviews, y anotar **qué fuentes citan**. Eso
   dice dónde hay que estar, sin adivinar.

Lo que sí depende del tema, y entra en el rediseño: reseñas visibles con schema,
FAQ visible, bloque de hechos verificables, `llms.txt` propio escrito para la
marca y entidad única sin duplicados en el JSON-LD.

---

## 10. Lo hecho — V6 (2026-10-26)

Diez commits, `bfd5da3` → `7dc9848`. Todo sobre
`theme_export__dressesbylindaandagnes/`, nada subido a Shopify todavía.

### La base

| | |
|---|---|
| `Tema/Actual` | el V1 publicado |
| `Tema/V2` | **nuestro propio trabajo**, ya subido a Shopify como tema sin publicar (`t/23`): 158 de 164 ficheros idénticos al repo |

Del export subido se recuperaron las mejoras que el repo no tenía —**fotos de
hero nuevas con variante móvil** (completan el arreglo del LCP), el padding
del header y un campo de EComposer— y se conservaron del repo dos cosas que el
export había perdido: `settings_schema.json` (venía **vacío**, dejaría el
personalizador sin opciones) y `robots.txt.liquid` (no existía, se perderían
los permisos explícitos a los rastreadores de IA).

**Decisión de copy (Cesar, 2026-10-26):** manda el texto del tema publicado.
Vuelven los tres pasos de `how-it-works` y la garantía corta; se retira el
proceso de cuatro fases con la primera gratuita.

### Cambios por commit

| Commit | Qué |
|---|---|
| `bfd5da3` | Base sincronizada + **sección de blog en la home** (destacado + 2 recientes) |
| `05e388b` | El copy del tema publicado manda en `how-it-works` y en la garantía |
| `cd327f0` | Campo `Dress` con la URL a la vista → oculto · botones `#006eff` → `#84746c` · fuera Google+ y Fancy · barra del navegador móvil morada → blanca |
| `4d3e5e3` | Jerarquía y ritmo vertical con tokens (fluidos) · columna de compra reordenada · etiqueta en la talla · cuatro hechos bajo el botón |
| `fd9f500` | 33 tamaños de letra sueltos → escala del tema · bandas alternas en la home · nombre del vestido visible en tablet |
| `f27d5c0` | El argumento sube al 3.º, el proceso baja al 5.º |
| `d80c53e` | Blog y artículo: fuera barras laterales y microdatos duplicados · `Article` con autor, fechas e imagen |
| `5405da8` | Carrito: quitar línea, fotos con dimensiones, subtotal con rótulo, hechos junto a pagar |
| `304e303` | El contacto del pie deja de depender de un menú · **ubicación visible en todas las páginas** |
| `7dc9848` | `page.liquid`, 404 y calidad de confección reescritas |

### Lo que esto mueve respecto al V1

- **Peso**: el hero ya tiene variante móvil y todo lo que se pinta va diferido
  con dimensiones. La medición real queda pendiente de la preview.
- **SEO**: `h1` en todas las plantillas, `Article` completo, entidades sin
  duplicar, errores Liquid fuera del pie.
- **AEO**: los hechos verificables salen de `/pages/faq` y aparecen donde se
  decide —ficha y carrito—, la ubicación se repite en todas las páginas y la
  página de calidad deja de estar rota.
- **Conversión**: botón de compra a dos pantallas de scroll → inmediato;
  quitar del carrito sin adivinanzas.

---

## 11. Qué verificar en la preview

Antes de publicar, con el tema subido como **no publicado**.

### Lo que mueve dinero
- [ ] Añadir un vestido al carrito desde una ficha normal.
- [ ] Opciones de **Easify** se pintan y viajan con el pedido.
- [ ] **El atributo `Dress` sigue llegando al pedido** aunque el campo ya no se vea.
- [ ] Un producto de **Ricca Sposa** muestra *Ask for price*, sin precio.
- [ ] Formularios de **HulkApps** envían.
- [ ] Carrito: cambiar cantidad, **quitar una línea**, notas, ir a pago.
- [ ] Quitar una línea **después** de actualizar cantidades (el enlace vive también en la plantilla que repinta).

### Medición — antes de tocar nada en Ads
- [ ] Tag Assistant: GTM, Google Ads `AW-11123714202` y GA4 disparan en la preview.
- [ ] El `<meta>` de verificación de Search Console sigue en el `<head>`.
- [ ] **Verificar la propiedad también por DNS**, para que no dependa del tema.
- [ ] Ninguna URL ha cambiado.

### Lo nuevo
- [ ] Sección de blog en la home: selector de artículo destacado visible en el personalizador (es un tema vintage).
- [ ] El botón *Read the journal* hereda el estilo (su clase se define en otra sección de la home).
- [ ] `/blogs/news` usa la misma tarjeta que la home.
- [ ] Ficha: orden precio → talla → comprar → hechos → descripción; sin campo gris con la URL.
- [ ] Colección en tablet: el nombre del vestido se lee sin pasar el ratón.
- [ ] Home: ninguna sección pegada a otra del mismo color.
- [ ] Pie: contacto y ubicación salen aunque el segundo menú esté vacío.
- [ ] 404: buscador y los cuatro enlaces.
- [ ] Calidad de confección: sin iconos de imagen rota; los pies de foto siguen.

### Medición contra el baseline
Viewport 375 px, sin caché, en home y `/collections/all` — script en
[DEPLOY.md](DEPLOY.md).

| | V1 | Objetivo |
|---|---|---|
| Home, KB de imagen | 1 407 | 68–216 |
| Colección, KB de imagen | 7 047 | ~230 |
| `h1` por página | 0 | 1 |
| Peticiones a fonts.googleapis.com | 2 | 0 |

---

## 12. Lo que depende del cliente

1. **Las ocho fotos de `/pages/quality-construction-of-dresses`.** Devuelven
   404 y no están en ningún export: hay que volver a subirlas.
2. **Los textos del `trust-section`.** Ahora están en tercer lugar, que es
   donde más rinden, y ninguno de los tres dice que los vestidos se hacen en
   EE. UU. a medida. Cambiarlo son tres campos en el personalizador.
3. **Reseñas visibles con schema**, para retirar el `aggregateRating` sin
   respaldo.
4. **El blog lleva parado desde 2023.** La sección nueva lo pone en la home.
5. **Google Business Profile, The Knot, WeddingWire** y el NAP de eBay
   (Chicago → Mililani): el apartado 9 explica por qué esto pesa más que
   cualquier cambio de código.
6. **Los colores del checkout** en la configuración de la tienda: el tema no
   los controla y el salto visual desde el carrito es donde se pierde confianza.

---

## Anexos

- Baseline V1 de agosto: [BASELINE.md](BASELINE.md)
- Qué cambió en V2: [CHANGELOG-V2.md](CHANGELOG-V2.md)
- SEO/GEO implementado en V3: [SEO-GEO.md](SEO-GEO.md)
- Medición de conversiones: [ANALYTICS.md](ANALYTICS.md)
- Cómo publicar y revertir: [DEPLOY.md](DEPLOY.md)

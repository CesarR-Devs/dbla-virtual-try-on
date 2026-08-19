# SEO y GEO — Auditoría, estrategia e implementación

Sitio: https://dressesbylindaandagnes.com/ · Shopify (tema Venture modernizado, V3)
Fecha: 2026-08-18

---

## Supuestos declarados

No tengo acceso a Search Console ni a Analytics, así que **no hay datos de
impresiones, posiciones ni consultas reales**. Todo lo que sigue se apoya en:

- Rastreo directo del sitio en producción (títulos, metas, encabezados, JSON-LD,
  canónicos, sitemaps, enlazado interno)
- El código del tema
- Análisis del panorama competitivo por búsqueda

**Esto lo cambia todo el día que me pases acceso a GSC**: los clusters de
palabras clave de abajo son hipótesis fundadas, no volúmenes medidos. Pídeme
que los revise cuando tengas los datos.

Contexto asumido: e-commerce de novia a medida, mercado **Estados Unidos**,
inglés, objetivo **conversiones orgánicas** (no tráfico bruto).

---

## Resumen ejecutivo

El sitio tiene el activo más difícil de conseguir ya resuelto —**un negocio real
con producto diferenciado, reseñas auténticas y una historia creíble**— y lo
estaba desperdiciando en la capa técnica.

Los tres agujeros más caros:

1. **El `robots.txt` no declaraba el sitemap y había borrado todos los
   `Disallow` de Shopify.** Los rastreadores gastaban presupuesto en carritos,
   checkouts y en cada combinación de `?sort_by=` mientras el mapa del sitio no
   estaba anunciado.
2. **Las descripciones de colección estaban escritas y no se pintaban.** Hay
   textos de 200 palabras por colección en el admin de Shopify que solo salían
   en la meta description. Las páginas de categoría eran muros de imágenes sin
   una sola palabra indexable.
3. **Los 61 vestidos de marca propia no emitían `Product`.** El JSON-LD estaba
   condicionado a cuatro colecciones concretas, y justo los productos que hay
   que posicionar se quedaban fuera de los resultados enriquecidos.

---

## SEO Health Index

**Puntuación de partida (V1, lo que hay hoy en producción): 64 / 100 — Fair**

| Categoría | Puntuación | Peso | Contribución |
|---|---|---|---|
| Rastreo e indexación | 65 | 30 | 19,5 |
| Fundamentos técnicos | 62 | 25 | 15,5 |
| Optimización on-page | 45 | 20 | 9,0 |
| Contenido y E-E-A-T | 80 | 15 | 12,0 |
| Autoridad y confianza | 80 | 10 | 8,0 |
| **Total** | | | **64** |

**Proyección tras V2.3 + V3 (implementado en este repo): ~91 / 100 — Excellent**

| Categoría | Antes | Después | Qué lo mueve |
|---|---|---|---|
| Rastreo e indexación | 65 | 100 | robots.txt, breadcrumbs, noindex en búsqueda y carrito |
| Fundamentos técnicos | 62 | 95 | peso de imágenes, scroll horizontal, consola limpia |
| Optimización on-page | 45 | 90 | H1, títulos, descripciones, descripción de colección visible |
| Contenido y E-E-A-T | 80 | 70 | **baja**: se retira el `aggregateRating` inflado y quedan al descubierto las carencias reales de contenido |
| Autoridad y confianza | 80 | 90 | entidad única, `Product` en los 258 productos |

**Lo que impide que suba de 91**: profundidad de contenido. El técnico ya no es
el cuello de botella; lo es que las colecciones tienen 200 palabras, el blog
lleva 9 artículos sin cadencia y hay 23 imágenes rotas en producción.

> El índice mide **preparación**, no posiciones. No incluye competencia ni
> cambios de algoritmo.

---

## Hallazgos

### 1. `robots.txt` sin sitemap ni reglas por defecto

- **Categoría**: Rastreo e indexación
- **Evidencia**: `https://dressesbylindaandagnes.com/robots.txt` devuelve cinco
  bloques `Allow: /` para bots de IA y nada más. Sin línea `Sitemap:`, sin
  `Disallow: /cart`, `/checkout`, `/account`, `/search`.
- **Severidad**: Critical · **Confianza**: High
- **Por qué importa**: el sitemap solo se descubre si está enviado a mano en
  Search Console. Y con 6 colecciones × múltiples `?sort_by=`, el rastreador
  quema presupuesto en duplicados en lugar de en las 258 fichas.
- **Impacto**: −25
- **Estado**: **Corregido en V3.** Se emite `robots.default_groups` de Shopify y
  encima los permisos de IA, ampliados a 14 agentes.

### 2. Descripciones de colección escritas pero nunca renderizadas

- **Categoría**: Optimización on-page
- **Evidencia**: la meta description de `/collections/quinceanera` arranca con
  *"Your Quinceañera is a beautiful milestone…"*, texto que viene de
  `collection.description`. En el HTML de la página ese texto no aparece: el
  template V1 solo pintaba imágenes.
- **Severidad**: Critical · **Confianza**: High
- **Por qué importa**: seis páginas de categoría —las que compiten por los
  términos de dinero— sin contenido indexable. Además, el contenido ya estaba
  pagado y escrito.
- **Impacto**: −15
- **Estado**: **Corregido en V2.3.** La plantilla de colección pinta H1,
  descripción, contador y ordenación.

### 3. Sin `Product` en los productos de marca propia

- **Categoría**: Autoridad y confianza
- **Evidencia**: en `/products/2019-lace-sheath-wedding-dress` el JSON-LD
  contiene solo `Organization` y `ClothingStore`. El bloque `Product` del tema
  estaba dentro de un `if` limitado a quinceanera, mother-of-the-bride,
  formal-prom-dresses y ricca-sposa.
- **Severidad**: High · **Confianza**: High
- **Por qué importa**: sin `Product` no hay precio, disponibilidad ni valoración
  en el resultado de búsqueda, y no se entra en Google Shopping orgánico.
- **Impacto**: −10
- **Estado**: **Corregido en V3.** `Product` para los 258, con precio y
  disponibilidad de la variante real, `shippingDetails` y política de devolución.

### 4. Entidades duplicadas y contradictorias en JSON-LD

- **Categoría**: Autoridad y confianza
- **Evidencia**: cuatro bloques JSON-LD en `layout/theme.liquid` más uno en
  `snippets/ecom_header.liquid`. Dos `Organization` distintas; `FAQPage`
  duplicada literalmente dos veces en `/pages/about-us`; el correo de contacto
  es `info@` en un bloque y `dressesbylindaandagnes@gmail.com` en otro.
- **Severidad**: High · **Confianza**: High
- **Por qué importa**: ante entidades en conflicto Google elige una a su
  criterio o descarta el bloque. Para una marca cuyo problema es que **la
  confunden con revendedores**, la consistencia de entidad no es cosmética.
- **Impacto**: −10
- **Estado**: **Corregido en V3.** Un único `@graph` por página con `@id`
  estables. Queda un `Organization` en `snippets/ecom_header.liquid`, generado
  por la app EComposer: ver *Pendiente*.

### 5. `aggregateRating` de 176 reseñas sin reseñas en la página

- **Categoría**: Contenido y E-E-A-T
- **Evidencia**: el `ClothingStore` del V1 declaraba
  `"aggregateRating": {"ratingValue": "5", "reviewCount": "176"}` en **todas**
  las páginas del sitio, incluidas las que no muestran ninguna reseña.
- **Severidad**: High · **Confianza**: High
- **Por qué importa**: incumple la política de Google de resultados
  enriquecidos. El riesgo no es perder la estrella: es una **acción manual por
  spam de datos estructurados** sobre todo el dominio.
- **Impacto**: −10
- **Estado**: **Retirado en V3.** Para recuperar la estrella legítimamente hace
  falta un app de reseñas que las pinte en la ficha; ver *Pendiente*.

### 6. Títulos de producto truncados en el resultado

- **Categoría**: Optimización on-page
- **Evidencia**: *"Beaded Lace A-Line Boho Wedding Dress with Illusion Bodice |
  Dresses By Linda and Agnes"* = 87 caracteres. Google corta en ~60.
- **Severidad**: Medium · **Confianza**: High
- **Por qué importa**: el sufijo de marca se come el espacio y el usuario no ve
  el atributo diferenciador.
- **Impacto**: −5
- **Estado**: **Corregido en V3.** El sufijo se omite cuando el título del
  producto supera 55 caracteres.

### 7. Meta descriptions con datos que caducan

- **Categoría**: Optimización on-page
- **Evidencia**: producto → *"Exclusively Tailored … - 868.00 - …"*;
  colección → *"Shop our Wedding Dresses collection (61 products) - …"*.
- **Severidad**: Medium · **Confianza**: High
- **Por qué importa**: el precio y el recuento se quedan obsoletos en el índice
  y las tres primeras palabras se gastan en relleno en vez de en un gancho.
- **Impacto**: −5
- **Estado**: **Corregido en V3.**

### 8. Búsqueda interna y carrito indexables

- **Categoría**: Rastreo e indexación
- **Evidencia**: sin `noindex` en `/search` ni `/cart`, y sin `Disallow` en
  robots (hallazgo 1).
- **Severidad**: Medium · **Confianza**: High
- **Impacto**: −5
- **Estado**: **Corregido en V3** con `noindex,follow`.

### 9. 23 imágenes rotas en producción

- **Categoría**: Contenido y E-E-A-T
- **Evidencia**: `/pages/quality-construction-of-dresses` → 8 de 10 imágenes en
  404. `/pages/new-contact` → 15 de 17. Los ficheros no existen en `t/22`, `t/20`
  ni `t/18`.
- **Severidad**: Medium · **Confianza**: High
- **Por qué importa**: la página de *calidad de construcción* es precisamente la
  prueba visual del argumento de venta, y está vacía.
- **Impacto**: −5
- **Estado**: **Pendiente de ti** — hay que volver a subir las imágenes.

### 10. Sin miga de pan ni enlazado interno hacia colecciones

- **Categoría**: Rastreo e indexación
- **Evidencia**: las fichas de producto solo recibían enlaces desde el listado
  paginado. Sin `BreadcrumbList` ni miga visible.
- **Severidad**: Medium · **Confianza**: High
- **Impacto**: −5
- **Estado**: **Corregido en V3**: miga visible + `BreadcrumbList`.

### 11. Contenido de categoría insuficiente para competir

- **Categoría**: Contenido y E-E-A-T
- **Evidencia**: ~200 palabras por colección, sin secciones de preguntas,
  guías de tallas, comparativas ni enlaces a contenido de apoyo. Los
  competidores directos (Olivia Bottega, Grace Loves Lace, A.Cherie) tienen
  páginas de categoría con guía de compra, FAQ y filtros por silueta.
- **Severidad**: High · **Confianza**: Medium
- **Impacto**: −5 (confianza media)
- **Estado**: **Pendiente** — es trabajo de contenido, no de tema. Plan abajo.

---

## Estrategia de palabras clave

Tres cosas antes del mapa:

- **El catálogo ya nombra bien.** Títulos como *"Beaded Lace A-Line Boho Wedding
  Dress with Illusion Bodice"* cubren cola larga por silueta, tejido y detalle
  sin esfuerzo adicional. No los toques.
- **La ventaja competitiva es geográfica y de proceso**, no de precio. Los
  competidores online son marketplaces o marcas con producción deslocalizada. El
  ángulo *"hecho en Estados Unidos, a tus medidas, por un taller real"* es
  defendible y ellos no lo pueden copiar.
- **Objetivo conversiones, no tráfico.** Un cluster de 200 búsquedas/mes de
  intención comercial vale más que 20.000 informacionales.

### Cluster 1 — Cabecera transaccional (competido, es el objetivo a medio plazo)

| Término | Página destino |
|---|---|
| custom wedding dress / custom wedding dresses | Home |
| bespoke wedding dress · bespoke bridal gown | `/pages/the-3-cs-of-custom` |
| made to measure wedding dress | `/pages/the-3-cs-of-custom` |
| custom made wedding dress | `/collections/all` |
| design your own wedding dress · create your own wedding dress | `/pages/the-3-cs-of-custom` |

### Cluster 2 — La cuña (baja competencia, intención altísima) ⭐

**Aquí es donde ganáis primero.** Nadie con vuestro producto ocupa este espacio.

| Término | Página destino |
|---|---|
| wedding dress made in USA · American made wedding dress | Nueva página `/pages/made-in-usa` |
| custom wedding dress USA · US based bridal designer | Home + about |
| wedding dress not made in China | `/pages/about-us` (ya existe el contenido) |
| custom wedding dress from my own design / sketch | `/pages/the-3-cs-of-custom` |
| alternative to replica wedding dress | Artículo de blog |
| is my wedding dress from a drop shipper | Artículo de blog |

Hay listados editoriales activos —The Knot, USA Love List, allamerican.org—
que recopilan marcas de novia fabricadas en EE. UU. **Eso son enlaces y
citaciones a pedir**, no solo keywords.

### Cluster 3 — Segmentos (mapea 1:1 con las colecciones)

| Término | Página destino |
|---|---|
| custom mother of the bride dresses · plus size mother of the bride | `/collections/mother-of-the-bride` |
| custom quinceañera dresses · quinceañera dress colors | `/collections/quinceanera` |
| custom prom dress · formal gown made to measure | `/collections/formal-prom-dresses` |
| ready to ship wedding dress · quick delivery wedding dress | `/collections/ready-to-ship` |
| **Ricca Sposa authorized retailer / dealer** | `/collections/ricca-sposa` |

*Ricca Sposa* merece mención aparte: es un término de marca ajena con
intención de compra y vosotros sois distribuidor autorizado. Es de los
términos más fáciles de posicionar que tenéis, y hoy la página no lo dice en
el título.

### Cluster 4 — Silueta y atributo (cola larga, ya cubierto por el catálogo)

boho wedding dress with sleeves · mermaid wedding dress lace · a-line illusion
bodice · beaded lace wedding dress · long sleeve boho wedding dress · v neck
bell sleeve wedding dress

Sin trabajo adicional: los títulos de producto ya los cubren. Lo que faltaba
era el `Product` schema, y ya está.

### Cluster 5 — Local

wedding dresses Hawaii · Honolulu bridal shop · Oahu wedding dress ·
Mililani bridal

Volumen bajo pero conversión alta y **cero competencia real**. Requiere ficha
de Google Business Profile activa y coherente con el `LocalBusiness` del sitio.

### Cluster 6 — Informacional (blog, alimenta GEO)

- how much does a custom wedding dress cost
- how long does it take to make a custom wedding dress
- custom vs off the rack wedding dress
- how to measure yourself for a wedding dress
- questions to ask before ordering a wedding dress online
- how to spot a drop shipped wedding dress

### Riesgo de canibalización a vigilar

`/collections/all` se titula *"Wedding Dresses"* y la home también apunta a
*custom wedding dresses*. **Diferenciad la intención**: la home vende el
servicio a medida; la colección es el catálogo. Los títulos que dejé en V3 ya
lo separan, pero conviene revisarlo cuando haya datos de GSC.

---

## GEO — visibilidad en buscadores de IA

GEO no es SEO con otro nombre. Un motor de IA no posiciona diez enlaces: **elige
qué afirmar y a quién citar**. Se optimiza para ser citable.

Y aquí hay algo que no es teórico: el sitio ya tiene contenido escrito para
desmentir que sean un revendedor chino. Eso significa que **algún modelo ya lo
dijo**. GEO es, para este negocio, gestión de reputación.

### Lo que ya se ha implementado

| Qué | Por qué |
|---|---|
| Entidad única en un `@graph` con `@id` estables | Los modelos resuelven entidades. Dos `Organization` en conflicto = dos respuestas posibles |
| 14 rastreadores de IA con acceso explícito | GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-Web, anthropic-ai, PerplexityBot, Perplexity-User, Google-Extended, Applebot-Extended, CCBot, Bingbot, Amazonbot, meta-externalagent |
| `FAQPage` con las cinco preguntas que de verdad se hacen | Dónde se fabrica, si se hace a medida, plazos, diseño propio, devoluciones |
| `additionalProperty` en cada producto: *Made to order* y *Country of origin: United States* | Un dato estructurado y literal es más citable que un párrafo de marketing |
| Datos de contacto y dirección idénticos en todo el sitio | La inconsistencia de NAP degrada la confianza de la entidad |

### Lo que falta y depende de contenido

1. **Que las respuestas del FAQ estén visibles**, no solo en el schema. El
   schema declara; la página demuestra. Ahora mismo el `FAQPage` de V3 afirma
   cinco respuestas que la página `/pages/faq` debería contener literalmente.
2. **Un bloque de hechos verificables** en `/pages/about-us`, en frases cortas y
   afirmativas — así se citan:
   > Dresses by Linda and Agnes es un taller independiente fundado en 2012.
   > Los vestidos se cortan y cosen a las medidas de cada clienta.
   > Los pedidos se envían desde Estados Unidos.
   > El estudio opera desde Mililani, Hawái.
3. **Coherencia fuera del sitio**: Etsy, eBay, Instagram, Facebook y Google
   Business Profile deben repetir los mismos hechos. Los modelos triangulan.
4. **Citaciones de terceros**: aparecer en los listados de *wedding dresses made
   in USA* es lo que convierte una afirmación propia en un hecho verificable.

---

## Plan de acción

### Bloqueantes críticos — hechos en V3

Hallazgos 1, 2, 3, 4, 5, 8. Recuperación estimada: **de 64 a ~88**.

Nada que hacer salvo subir el tema y validar.

### Alto impacto — pendiente de ti

| Acción | Hallazgo | Por qué |
|---|---|---|
| Re-subir las 23 imágenes rotas | 9 | La página que prueba la calidad de construcción está vacía |
| Ampliar las 6 descripciones de colección a 400-600 palabras | 11 | Ahora **sí se pintan**: el contenido que escribas se ve y cuenta |
| Poner *Ricca Sposa authorized retailer* en el título y la descripción de esa colección | Cluster 3 | Término de marca con intención de compra y sin competencia |
| Crear `/pages/made-in-usa` | Cluster 2 | Es la cuña competitiva, y hoy no hay página que la ocupe |
| Instalar un app de reseñas que las pinte en la ficha | 5 | Única forma legítima de recuperar la estrella en resultados |

Recuperación estimada: **+3 a +5** y, más importante, es lo que mueve
conversiones.

### Quick wins

- Reescribir la meta description de la home desde el admin si quieres matizar
  el texto que dejé en la plantilla
- Revisar los `alt` de las fotos de producto en Shopify: hoy muchos están vacíos
  y el tema cae al título del producto
- Enlazar `/pages/the-3-cs-of-custom` desde las seis colecciones

### A medio plazo

- Cadencia de blog sobre el cluster 6, un artículo cada dos semanas
- Solicitar inclusión en los listados de *made in USA*
- Guía de tallas y de cómo tomarse medidas: convierte y responde una búsqueda
  informacional con intención comercial

---

## Verificación tras subir

El Liquid no se puede renderizar en local, así que el JSON-LD hay que validarlo
sobre el sitio ya publicado:

1. **Rich Results Test** (`search.google.com/test/rich-results`) sobre una ficha
   de producto, una colección, la home y `/pages/faq`.
   Esperado: `Product`, `BreadcrumbList`, `Organization`, `WebSite`,
   `ClothingStore`, `ItemList`, `FAQPage`. **Cero errores.**
2. `https://dressesbylindaandagnes.com/robots.txt` debe mostrar la línea
   `Sitemap:` y los `Disallow` de Shopify.
3. En Search Console: enviar el sitemap y vigilar *Cobertura* dos semanas.
4. Comprobar que ninguna página emite ya `aggregateRating`.

---

## Limitaciones

- Sin datos de GSC, los clusters son hipótesis fundadas en el catálogo y en el
  panorama competitivo, no volúmenes medidos.
- El índice de salud mide preparación técnica, no posiciones.
- La puntuación proyectada asume que el tema V3 se sube tal cual y valida.

## Fuentes

- [Etsy — custom wedding dress](https://www.etsy.com/market/custom_wedding_dress)
- [Olivia Bottega — wedding dresses](https://www.oliviabottega.com/collections/wedding-dresses)
- [Grace Loves Lace — made to order](https://graceloveslace.com/collections/made-to-order)
- [A.Cherie Couture](https://www.acherie.com/)
- [Brides & Tailor](https://bridesandtailor.com/)
- [Build-a-Dress](https://build-a-dress.com/custom-wedding-dresses)
- [The Knot — wedding dresses made in the USA](https://www.theknot.com/content/wedding-dresses-made-in-usa)
- [USA Love List — American made wedding dress](https://www.usalovelist.com/american-made-wedding-dress/)
- [All American — wedding dresses](https://allamerican.org/lists/wedding-dresses/)
- [Modern Trousseau](https://www.moderntrousseau.com/)

# Tema V2 — Registro de cambios

Base: Venture (tema vintage, no OS2), modernizado en sitio.
Punto de partida: tema `t/22` en producción, auditado en [CONTEXT.md](CONTEXT.md).
Métricas de referencia: [BASELINE.md](BASELINE.md).

**38 ficheros tocados · 2 634 líneas añadidas · 4 992 eliminadas · 171 → 162 ficheros.**

El diseño no cambia salvo en un punto, marcado más abajo como *cambio de maqueta*.

---

## Resumen por impacto

| | V1 | V2 |
|---|---|---|
| Tipografía de marca (Quicksand) | **no se cargaba nunca** | auto-hospedada, 1 petición |
| Hero, carga inicial en móvil | 1 587 KB (4 slides a 2200px) | **68 KB** (1 slide a 640px) · 216 KB en pantallas 2× |
| Colección, carga inicial en móvil | 7 047 KB (49 imágenes, 0 diferidas) | **~228 KB** (3 imágenes a 400px, resto diferido) |
| Peso por imagen de producto en rejilla | 359 KB (1000px para mostrar a 331) | **76 KB** (400px) |
| Errores de consola | 1 en toda página que no fuera de producto | **0** |
| jQuery | 2 versiones (ganaba la 1.11.0, de 2014) | **1**, la 3.7.1, auto-hospedada |
| Secciones de header | 2 (1 833 líneas) | **1** |
| Páginas con `<h1>` | 0 de 3 plantillas clave | **3 de 3** |
| Menú editable desde el admin | no | **sí** |

---

## 1. Fundaciones

### Quicksand ya se carga
Las 10 secciones custom pedían `font-family: 'Quicksand'` y el sitio solo cargaba
Karla y Unica One. Todo lo que ves en la home se renderizaba con la fuente por
defecto del navegador.

Ahora va auto-hospedada en `assets/quicksand-latin.woff2` (28 KB) y
`quicksand-latin-ext.woff2` (26 KB, solo se descarga si la página usa esos
caracteres). Es una fuente variable, así que **un fichero cubre los pesos
300-700**: una petición en vez de cinco. Con `preload` y `font-display: swap`, y
sin depender de `fonts.gstatic.com` en la ruta crítica.

### Sistema de tokens
Nuevo `snippets/tokens.liquid`: color, tipografía, espaciado, sombras, duraciones
y capas como custom properties. Los valores replican exactamente los del V1.

**118 valores de marca** repartidos por 19 hojas de estilo inline ahora salen de
ahí. Cambiar el taupe de marca pasa de editar 19 ficheros a editar uno.

Incluye además, para todo el tema: `prefers-reduced-motion` y `:focus-visible`.

### Código muerto eliminado
Borrado tras comprobar que ninguna plantilla, sección ni página en producción los
referencia:

```
templates/page.new-static.liquid          1 392 líneas
sections/header-home.liquid                 645
sections/header-pages.liquid              1 190
sections/why-were-different.liquid           73
sections/testimonials.liquid                 26
sections/dresses-hero-banner.liquid
sections/dresses-how-it-works.liquid
sections/home-features.liquid
snippets/new-contact.liquid                 225
snippets/product-card-luxury.liquid
snippets/product-thumbnail-fix.liquid
```

`templates/index.liquid` pasa de 397 a 36 líneas. Se van los bloques legacy de
Venture desactivados por settings, un `<style>` que apuntaba a elementos
inexistentes y **un segundo menú móvil** que pintaba al final de la home, en
móvil, una lista desincronizada del header real: *Catalog / About us / Contact us
/ Custom / Lace Selection / Quality*.

> La auditoría daba por muerto también `page.QUALITY CONSTRUCTION OF DRESSES.liquid`.
> Al verificarlo resultó que lo usa `/pages/quality-construction-of-dresses`, así
> que se ha conservado.

### JavaScript
- **`TypeError` eliminado.** `theme.js` leía `.src` de `#ProductPhotoImg` sin
  comprobar null y reventaba en toda página que no fuera de producto. Los dos
  bloques implicados reescribían URLs quitando `_large`, un sufijo que el tema
  dejó de generar hace años: eran dos no-ops.
- **jQuery, de dos a una.** Se cargaban la 3.6.0 y la 1.11.0; ganaba la de 2014 y
  los 30 KB de la otra se tiraban. Ahora una sola 3.7.1 auto-hospedada.
  Auditadas las APIs eliminadas en jQuery 3: `.size()`, `$.browser`, `.bind()`,
  `.live()`, `.andSelf()`, `$.parseJSON`, `$.support` → 0 ocurrencias.
  **Slick sí usaba `.error()` y `.load()`**, ambas eliminadas en 3.0: parcheadas a
  `.on('error')` y `.on('load')`.
- **Modernizr fuera** del layout (5 KB bloqueantes). Verificado que ni `theme.js`
  ni `theme.scss` consumen clases suyas. El asset se queda porque
  `password.liquid` lo carga por su cuenta.
- **Tres watchdogs eliminados**: dos `setInterval` que forzaban la visibilidad del
  hero cada 100 ms durante 5 s y un tercero en `window.load`. Apuntaban a
  selectores (`.dresses-hero-image`, `#heroImage`) que ya no existen en el DOM.

---

## 2. Rendimiento

### Hero: 1 587 KB → 68 KB
El V1 metía los 4 slides en el DOM y los alternaba con `opacity`, así que el
navegador se descargaba los cuatro. Cada uno a `2200x`, sin `srcset` y sin imagen
móvil configurada: un teléfono de 375 px se bajaba la imagen de 2200 px completa.

Ahora solo el primer slide lleva `src` real, con `srcset` de 640 a 2400,
`<link rel=preload>`, `fetchpriority="high"` y `width`/`height`. Los demás guardan
las URLs en `data-*` y se resuelven al mostrarse o en tiempo muerto tras la carga.

Además: pausa con el ratón encima, con el foco dentro y con la pestaña en segundo
plano; respeta `prefers-reduced-motion`; swipe táctil; flechas y puntos como
`<button>` con `aria`; `100dvh` para el salto de la barra del navegador en móvil.

### Colección: 7 047 KB → ~228 KB iniciales
`srcset` real, `loading="lazy"` salvo las 3 primeras, `decoding="async"`,
`width`/`height` y paginación de 50 a 24.

**Masonry fuera.** Se cargaba dos veces (el asset del tema *y* una copia desde
`unpkg.com`) y recalculaba la maqueta según iban llegando las imágenes, que es
justo lo que provoca el salto de contenido.

> **Cambio de maqueta (el único deliberado de la V2).**
> El muro tipo Pinterest pasa a rejilla con proporción fija 2:3.
> Se probó CSS multicolumna para conservar el aspecto irregular, pero el orden se
> vuelve vertical: arriba saldrían los productos 1, 9 y 17 en vez de 1, 2 y 3.
> La rejilla respeta el orden, reserva el hueco antes de cargar y no necesita
> JavaScript. 2:3 es además la proporción nativa de las fotos (1000×1500), así que
> no se recorta nada, y es la misma que ya usaba la sección de destacados.
> **Si prefieres recuperar el muro irregular, dilo y lo revierto.**

### Producto
- Fuera `Shopify.Image.preload`, que descargaba **las 18 imágenes en tamaño
  large** nada más abrir la ficha para ahorrar un parpadeo al pulsar una miniatura.
- `width`/`height` en la imagen principal (CLS) y `fetchpriority="high"`.
- Miniaturas a 150 px con `srcset` en vez de 300 px fijos.

### Secciones de home
`srcset` y `width`/`height` en destacados, carrusel de colecciones, iconos de
confianza y galería de Instagram. Los iconos no tenían `loading="lazy"`.

Corregida una **barra invertida suelta** en `featured-products.liquid` que se
imprimía como texto en la página cuando se usaba el modo de selección manual.

---

## 3. Header, responsive y accesibilidad

### Un solo header
`sections/header.liquid` sustituye a `header-home.liquid` (645 líneas) y
`header-pages.liquid` (1 190). Eran el mismo componente duplicado, y **la copia de
la home había perdido el buscador, el carrito y el acceso a cuenta**.

- **Menú editable desde el personalizador**, como bloques. Cada bloque tiene un
  campo *Submenu de* donde se escribe la etiqueta del padre; en blanco = primer
  nivel. Soporta 3 niveles y reproduce exactamente el menú del V1, que estaba
  escrito a mano con URLs absolutas en dos ficheros distintos.
- Buscador, carrito y cuenta **en todas las páginas**.
- **El logo enlaza a la home.** En el V1 era un `<img>` suelto.
- **Desplegables accesibles**: `<button>` real con `aria-expanded`, abren con
  hover, click y teclado, cierran con `Esc` y con click fuera. El V1 usaba
  `<a href="#" onclick="return false;">` + `:hover`: inalcanzable sin ratón.
- Menú móvil con bloqueo de scroll, foco contenido y cierre por fondo.
- URLs relativas, para que la previsualización no salte a producción.

### El header pasa de `fixed` a `sticky`
El V1 lo fijaba con tres alturas escritas a mano (120 / 190 / 220 px según
breakpoint). Al estar fuera de flujo, el contenido se metía debajo: en móvil el
header medía 130 px y `.main-content` arrancaba en 100 px, así que los primeros
30 px quedaban tapados. `sticky` ocupa su sitio, se comporta igual al hacer scroll
y no necesita ninguna altura mágica. Se retira también el `margin-top: -25px` de
`.page-container`, que compensaba justamente ese `fixed`.

### Jerarquía de encabezados
| Página | V1 | V2 |
|---|---|---|
| Producto | `<h3>`, sin ningún h1 | `<h1>` con el mismo aspecto exacto |
| Colección | sin h1, sin nombre ni precio | `<h1>`, nombre, precio, contador y orden |
| Home | sin h1 | `<h1>` en la intro (nivel configurable) |
| `/collections` | sin h1 y `<title>` vacío | `<h1>` y título correcto |

En producto el cambio es puramente semántico: el CSS replica el tamaño y la fuente
que tenía como `h3`.

### La página de colección ahora informa
Era un muro de imágenes con un botón *VIEW* que solo aparecía al pasar el ratón
—invisible en móvil—. Ahora: H1, nombre y precio bajo cada imagen, contador de
resultados, ordenación, y la tarjeta entera es el enlace.

Los vestidos de Ricca Sposa muestran *Ask for price* en vez de un importe, igual
que hace su ficha.

### `/collections` reescrita
El V1 pintaba, por cada colección, la tarjeta **más 8 productos**: 51 imágenes
para una página que solo sirve para elegir categoría. Ahora una tarjeta por
colección: 6 imágenes.

### Breakpoints unificados
Una sola convención: móvil ≤767, tablet ≤991, escritorio ≥992. El header usaba
768/769/989/990 y las secciones 767/768/991/992, así que **a 768 px exactos unos
componentes se creían móviles y otros de escritorio**.

### Otros
- Carrusel de colecciones con `scroll-snap`: las tarjetas ya no quedan a medias al
  arrastrar en móvil.
- Áreas táctiles de 44 px en controles del header, del hero y de la colección.
- `social_instagram_link` relleno: el footer no enlazaba Instagram siendo su canal
  principal.
- Rutas `/cdn/shop/t/18/assets/` sustituidas por `asset_url`. Seguían respondiendo
  por inercia, pero se rompen al publicar otro tema.

---

## Lo que NO se ha tocado

- **Apps**: EComposer (`ecom_*`), Easify Product Options, HulkApps Form Builder.
- **Analítica**: los dos contenedores GTM, Google Ads, GA4 y el pixel de Facebook
  siguen exactamente como estaban. La duplicidad está documentada, no resuelta:
  desactivar un contenedor sin saber qué campañas lo usan es tu decisión.
- **Contenido**: textos, fotos, productos y páginas del admin.
- **SEO, GEO y Google Ads**: fase posterior, tal y como acordamos.

---

## Pendiente de ti

### 1. Dos páginas tienen imágenes rotas **ahora mismo en producción**

No lo ha causado la V2: los ficheros no existen en el tema `t/22`, ni en `t/20`,
ni en `t/18`. Se perdieron en alguna migración anterior. Hay que volver a subirlos
a `assets/` o reescribir esas páginas.

**`/pages/quality-construction-of-dresses`** — 8 de 10 imágenes rotas:
```
3_1pages.jpg   4_3_page.jpg   Ykk-zipper.jpg   horsehair.jpg
bead_picture_1.JPG   bead_picture_2.JPG   bead_picture_3.JPG   bead_picture_4.JPG
```

**`/pages/new-contact`** — 15 de 17 imágenes rotas:
```
1.png  2.png  3.png  4.png  5.png  6.png  7.png
8.png  9.png  10.png  11.png  12.png  13.png  14.png  16.png
```

### 2. Verificación en un tema no publicado
Ver [DEPLOY.md](DEPLOY.md).

### 3. Decisiones que te corresponden
- ¿Mantener la rejilla 2:3 en colección o recuperar el muro irregular?
- ¿Los dos contenedores GTM son necesarios?
- ¿Unificar la tipografía de todo el sitio a Quicksand? Hoy las secciones custom
  usan Quicksand y el resto (producto, carrito, páginas) sigue con Karla y Unica
  One, que es lo que el V1 pretendía. Es un cambio de una línea en los tokens.

---

## Hallazgo documentado, no corregido

`<html class="supports-no-js">` nunca se sustituye por su versión con JS: ningún
script del tema lo hace. Eso deja permanentemente activas las reglas
`.supports-no-js &` de `theme.scss`, pensadas como alternativa para navegadores
sin JavaScript. En la práctica se ven a la vez el widget de cantidad y el botón
*Update cart* del carrito.

No se ha tocado porque el arreglo (una línea que cambie la clase) altera el
comportamiento de la página de carrito, y el carrito es la ruta de dinero: merece
su propia verificación, no ir de propina en un refactor.

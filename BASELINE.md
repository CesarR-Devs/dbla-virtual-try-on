# Baseline de métricas — antes de la V2

Medido en producción (https://dressesbylindaandagnes.com/) el 2026-08-17,
tema en vivo `t/22`, viewport móvil emulado de 375×812.

Estas cifras son la referencia contra la que se validará la V2 en la Fase 4.

## Peso de imágenes

| Página | Imágenes | Con `loading="lazy"` | Peso de imágenes |
|---|---|---|---|
| Home (hero) | 4 slides a `2200x` WebP | 0 de 4 | **1 587 KB** (458 + 363 + 447 + 319) |
| `/collections/all` | 49 a 1000×1500 | **0 de 49** | **7 047 KB** |
| Ficha de producto | 18 | thumbs sí, principal no | + `Shopify.Image.preload` de todas en `large` |

Detalle del hero: imagen natural 2200×1263 px, mostrada a 375×812. Se descarga
6× más resolución de la necesaria y las 4 diapositivas a la vez, porque el slider
las mantiene todas en el DOM y solo alterna clases CSS.

Detalle de colección: imagen natural 1000×1500, mostrada a 331 px de ancho.

## JavaScript y terceros

| Métrica | Valor |
|---|---|
| Scripts en la home | 36 |
| Versiones de jQuery cargadas | **2** (3.6.0 y 1.11.0 — gana la 1.11.0) |
| Errores de consola | **1 en toda página que no sea de producto** |
| Contenedores GTM | 2 (`GTM-PS2Z6Q9V`, `GTM-PNZHGD8Q`) |
| Otros tags | Google Ads `AW-11123714202`, GA4 `G-SDTD68L384` + `GT-PZVTC7D`, Facebook Pixel |
| Hosts externos de script | connect.facebook.net, googletagmanager.com, ajax.googleapis.com, shop.app, cdn.shopify.com, doubleclick.net, cdnjs.cloudflare.com |

Error de consola registrado:
```
TypeError: Cannot read properties of null (reading 'src')
  en theme.js:1
```

## Tipografía

| | |
|---|---|
| Declarada en las 10 secciones custom | `'Quicksand', sans-serif` |
| Realmente cargada (`document.fonts`) | `Karla`, `Unica One` |
| Resultado | **Quicksand no se carga nunca**; se renderiza con la fuente por defecto |

## Estructura del documento

| Página | `<h1>` |
|---|---|
| Home | **0** |
| `/collections/all` | **0** |
| Ficha de producto | **0** (el título es `<h3>`) |

En la página de colección tampoco hay nombre de producto, precio, contador de
resultados, ordenación ni filtros. El único texto es el botón "VIEW" del hover.

## Otros

| Métrica | Valor |
|---|---|
| Tamaño del HTML de la home | 257 KB |
| Nodos del DOM en colección | 641 |
| `robots.txt` | Sin `Sitemap:` y sin los `Disallow` por defecto de Shopify |
| `<title>` de `/collections` | Vacío: `"\| Dresses By Linda and Agnes"` |
| Bloques `<style>` inline en el tema | 19 |
| Líneas de las dos secciones de header | 1 833 (644 + 1 189) |
| Ficheros del tema | 171 |

## Cómo reproducir la medición

En la consola del navegador, con el viewport a 375 px y recarga sin caché:

```js
const imgs=[...document.images];
JSON.stringify({
  n: imgs.length,
  lazy: imgs.filter(i=>i.loading==='lazy').length,
  kb: Math.round(performance.getEntriesByType('resource')
        .filter(r=>r.initiatorType==='img')
        .reduce((a,r)=>a+(r.encodedBodySize||0),0)/1024),
  h1: document.querySelectorAll('h1').length,
  fonts: [...new Set([...document.fonts].map(f=>f.family))]
})
```

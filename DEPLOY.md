# Publicación y verificación de la V2

El código está en `theme_export__dressesbylindaandagnes/` y versionado en git.
Nada se ha subido a Shopify: la V2 no ha tocado la tienda.

---

## 1. Subir a un tema no publicado

**Opción A — subir el ZIP (recomendada).** `DBLA V2.zip` está en la raíz del
proyecto, listo para subir: 22,5 MB, 164 ficheros, carpetas en la raíz del zip
como espera Shopify.

1. Admin → **Tienda online → Temas → Añadir tema → Subir archivo ZIP**.
2. Selecciona `DBLA V2.zip`. Entra en la biblioteca de temas como **DBLA V2**,
   sin publicar.
3. **Previsualizar** y pasar la lista de verificación del punto 2.

El ZIP crea un tema nuevo, no toca el activo. Los ficheros borrados de la V2 ya
no están dentro, así que no hay que borrar nada a mano.

**Opción B — Shopify CLI**, si prefieres iterar sin resubir el zip cada vez:

```bash
shopify theme push --path theme_export__dressesbylindaandagnes --unpublished --theme "DBLA V2"
```

Para regenerar el ZIP tras nuevos cambios, ver el punto 5.

### Ficheros nuevos
```
assets/jquery.min.js
assets/quicksand-latin.woff2
assets/quicksand-latin-ext.woff2
assets/unica-one-latin.woff2
assets/unica-one-latin-ext.woff2
sections/header.liquid
snippets/tokens.liquid
```

### Ficheros a borrar
```
sections/header-home.liquid
sections/header-pages.liquid
sections/dresses-hero-banner.liquid
sections/dresses-how-it-works.liquid
sections/home-features.liquid
sections/testimonials.liquid
sections/why-were-different.liquid
snippets/new-contact.liquid
snippets/product-card-luxury.liquid
snippets/product-thumbnail-fix.liquid
templates/page.new-static.liquid
```

### Ficheros modificados
```
assets/theme.js            assets/theme.js.liquid
assets/theme.scss          assets/theme.scss.liquid
config/settings_data.json          config/settings_schema.json
layout/theme.liquid
snippets/google-fonts.liquid
sections/collection-carousel.liquid    sections/featured-products.liquid
sections/final-cta-closure.liquid      sections/hero-slider.liquid
sections/how-it-works.liquid           sections/instagram-gallery.liquid
sections/intro-brand.liquid            sections/random-reviews.liquid
sections/refund-guarantee.liquid       sections/trust-section.liquid
templates/collection.liquid            templates/index.liquid
templates/list-collections.liquid      templates/product.liquid
```

> `config/settings_data.json` lleva el menú del header como bloques. Si lo subes
> por el editor de código, revisa después el personalizador para confirmar que el
> menú aparece completo.

> `theme.js` y `theme.js.liquid` conviven en el tema desde antes de la V2, igual
> que `theme.scss` y `theme.scss.liquid`. Producción sirve la versión minificada
> de `theme.js`, así que **los cambios se han aplicado a los dos** para que sea
> indiferente cuál gane. Vale la pena decidir cuál se queda, pero no en esta
> entrega.

---

## 2. Lista de verificación antes de publicar

Marca cada punto sobre la previsualización de `V2 — dev`.

### Funcional — lo que mueve dinero
**Verificado por Cesar el 2026-08-18: los siete puntos pasan.**
- [x] Añadir un vestido al carrito desde una ficha normal → aparece la
      notificación verde y sube el contador del header.
- [x] Opciones de **Easify Product Options** se pintan y se envían con el pedido.
- [x] Un producto de **Ricca Sposa** muestra *Ask for price* y no precio.
- [x] Formularios de **HulkApps** (contacto, medidas) envían.
- [x] Página construida con **EComposer** carga igual que ahora.
- [x] Carrito: cantidades, eliminar línea, notas de pedido, ir a pago.
- [x] Buscador del header devuelve resultados.

### Header y navegación
- [ ] Los 17 elementos del menú aparecen, con sus 3 niveles
      (Shop → Wedding Dresses → Dresses by Linda and Agnes / Ready to Ship /
      Ricca Sposa).
- [ ] El logo lleva a la home.
- [ ] En la home hay buscador, carrito y cuenta (antes no estaban).
- [ ] Solo con teclado: `Tab` llega a los desplegables, `Enter` los abre,
      `Esc` los cierra.
- [ ] Móvil: el botón *Menu* abre el panel, bloquea el scroll de fondo y cierra
      al tocar fuera.
- [ ] El header queda pinchado arriba al hacer scroll y **no tapa** el contenido.

### Aspecto
- [ ] La home se ve en **Quicksand**, no en la fuente del sistema. Es el cambio
      más visible: si no lo notas, algo falla con la fuente.
- [ ] Los titulares (hero, secciones de la home, nombre de colección, nombre de
      producto) se ven en **Unica One**; el texto corrido, en Quicksand.
- [ ] Colección: el muro sigue siendo irregular y el **orden es correcto** — la
      primera fila son los productos 1, 2 y 3, no 1, 9 y 17.
- [ ] Colección: la página **no salta** mientras cargan las fotos.
- [ ] Home, colección, producto, carrito y las 15 páginas: sin desplazamiento
      horizontal en 320 / 375 / 414 / 768 / 1024 / 1440 px.
- [ ] El menú de escritorio cabe en **una sola línea**. Por debajo de 1200 px
      el header pasa al modo con botón de menú: es a propósito, no un fallo.
- [ ] En móvil se ven la lupa y el carrito; la cuenta y el botón *Get Started*
      viven dentro del panel del menú.
- [ ] Hero: se ve el primer slide, las flechas cambian, el swipe funciona en
      móvil y la rotación se para al pasar el ratón.
- [ ] Colección: se ven nombre y precio bajo cada vestido, y el desplegable de
      ordenación funciona.

### Técnico
- [ ] Consola sin errores en home, colección, producto y una página.
- [ ] Una sola versión de jQuery: en consola, `jQuery.fn.jquery` → `3.7.1`.
- [ ] Quicksand cargada: `[...new Set([...document.fonts].map(f=>f.family))]`
      incluye `Quicksand`.

### Medición contra el baseline
Con el viewport a 375 px y recarga sin caché, en home y en `/collections/all`:

```js
const imgs=[...document.images];
JSON.stringify({
  n: imgs.length,
  lazy: imgs.filter(i=>i.loading==='lazy').length,
  kb: Math.round(performance.getEntriesByType('resource')
        .filter(r=>r.initiatorType==='img')
        .reduce((a,r)=>a+(r.encodedBodySize||0),0)/1024),
  h1: document.querySelectorAll('h1').length
})
```

Referencia de [BASELINE.md](BASELINE.md) y objetivo:

| | V1 | Esperado en V2 |
|---|---|---|
| Home, KB de imagen | 1 587 | 68–216 según densidad de pantalla |
| Colección, KB de imagen inicial | 7 047 | ~230 |
| Colección, imágenes diferidas | 0 de 49 | 21 de 24 |
| `h1` por página | 0 | 1 |
| Peticiones a fonts.googleapis.com | 2 | **0** |

Comprobación rápida de tipografía y orden del muro, en `/collections/all`:

```js
const w = document.getElementById('GownWall');
const b = [...w.querySelectorAll('.gown-wall__item')].map(el => {
  const r = el.getBoundingClientRect();
  return { y: Math.round(r.top), x: Math.round(r.left) };
});
const minY = Math.min(...b.map(i => i.y));
JSON.stringify({
  fuentes: [...new Set([...document.fonts].map(f => f.family))],
  columnas: new Set(b.map(i => i.x)).size,
  enPrimeraFila: b.filter(i => i.y <= minY + 5).length
})
```

---

## 3. Publicar

Solo cuando la lista esté completa: **Temas → `V2 — dev` → Publicar**.

Hazlo en horario de poco tráfico y quédate mirando los pedidos la primera hora.

---

## 4. Volver atrás

El tema anterior sigue en la lista de temas sin haberse tocado. Revertir es
publicarlo de nuevo: **Temas → el tema anterior → Publicar**. Efecto inmediato,
sin pérdida de datos — los pedidos, productos y páginas no dependen del tema.

En local, cada fase es un commit independiente:

```bash
git log --oneline
```

```
9a8c62e V2.1: documentacion â€” masonry, tipografia y recomendacion de GTM
bac3ea9 V2.1: muro masonry en coleccion, conservando el orden
554a2a9 V2.1: tipografia unificada â€” Quicksand cuerpo, Unica One titulares
9e9773d F4: limpieza final (variable sin usar en header)
e74af86 F4: CHANGELOG, instrucciones de publicacion y estado de CONTEXT
c4f78d4 F3c: secciones sobre tokens, breakpoints unificados, Instagram
73eaf98 F3b: jerarquia de encabezados y pagina de colecciones
10eac68 F2: rendimiento (hero, coleccion, producto)
04cdcde F3a: header unificado, accesible y editable
a9bd696 F1c: arreglos de JavaScript
3547aeb F1b: eliminar codigo muerto y rutas de tema hardcodeadas
b44f4d0 F1a: tokens de diseno + Quicksand auto-hospedada
a69d440 Estado inicial: theme export Venture (t/22) + auditoria V1
```

Para descartar una fase concreta sin perder las demás:

```bash
git revert <hash>
```


---

## 5. Regenerar el ZIP

El ZIP se arma solo con lo que git tiene versionado dentro de la carpeta del
tema, así que nunca cuela `.git`, temporales ni basura del sistema:

```bash
python -c "import os,zipfile,subprocess;S='theme_export__dressesbylindaandagnes';O='DBLA V2.zip';A={'assets','config','layout','locales','sections','snippets','templates'};f=[x for x in subprocess.run(['git','ls-files',S],capture_output=True,text=True).stdout.split(chr(10)) if x.strip()];os.path.exists(O) and os.remove(O);z=zipfile.ZipFile(O,'w',zipfile.ZIP_DEFLATED,compresslevel=9);[z.write(x,os.path.relpath(x,S).replace(chr(92),'/')) for x in f if os.path.relpath(x,S).replace(chr(92),'/').split('/')[0] in A];z.close();print(O,round(os.path.getsize(O)/1048576,1),'MB')"
```

El `.zip` está en `.gitignore`: es un artefacto, no código.
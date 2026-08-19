# Medición de conversiones — configuración

El tema ya emite los eventos. Falta conectarlos en GTM y cerrar la compra en
el checkout. Sin estos dos pasos **el tema empuja al vacío**.

---

## Qué emite el tema (ya hecho)

`snippets/analytics-events.liquid` empuja al `dataLayer` con el esquema de GA4:

| Evento | Dónde | Datos |
|---|---|---|
| `view_item` | ficha de producto | id, nombre, marca real, categoría, variante, precio |
| `view_item_list` | colección | hasta 24 items con su posición |
| `select_item` | click en una tarjeta del muro | el item concreto y su lista |
| `add_to_cart` | al añadir | leído de la respuesta de `/cart/add.js`, no de la página |
| `view_cart` | página de carrito | líneas y valor total |
| `begin_checkout` | click en pagar | líneas y valor total |
| `search` | búsqueda interna | término y número de resultados |

Detalles que importan:

- Cada push hace `ecommerce: null` antes. Sin eso GTM arrastra el objeto del
  evento anterior y los informes salen mezclados.
- `add_to_cart` usa la respuesta real de `/cart/add.js`, así que la variante y
  el precio son los que se añadieron, no los que hubiera pintados.
- La medición va dentro de un `try/catch`: **si falla, el carrito sigue
  funcionando**.

---

## Paso 1 — GTM (30 minutos)

En el contenedor `GTM-PS2Z6Q9V`.

### 1.1 Variables de capa de datos

Crear una variable por cada una, tipo *Data Layer Variable*, **versión 2**:

```
ecommerce.items
ecommerce.value
ecommerce.currency
ecommerce.item_list_id
ecommerce.item_list_name
search_term
search_results
```

### 1.2 Activadores

Uno por evento, tipo *Custom Event*, con el nombre exacto:

```
view_item · view_item_list · select_item · add_to_cart
view_cart · begin_checkout · search
```

### 1.3 Etiquetas

Una etiqueta *GA4 Event* por activador. En cada una:

- **Nombre del evento**: el mismo que el activador
- **Parámetros**: `items` = `{{ecommerce.items}}`, `value` = `{{ecommerce.value}}`,
  `currency` = `{{ecommerce.currency}}`
- Marcar **Enviar datos de e-commerce** → *Data Layer*

> Necesitas una etiqueta *GA4 Configuration* con el ID `G-SDTD68L384`. Ya se
> carga en el sitio por gtag; si no existe como etiqueta en GTM, créala.

### 1.4 Verificar

Modo **Vista previa** de GTM sobre el preview del tema:

1. Abrir una colección → debe dispararse `view_item_list` con 24 items
2. Click en un vestido → `select_item`
3. En la ficha → `view_item`
4. Añadir al carrito → `add_to_cart` con la variante correcta
5. Ir al carrito → `view_cart`
6. Click en pagar → `begin_checkout`

---

## Paso 2 — `purchase` (lo que cierra el circuito)

**No se puede emitir desde el tema.** La compra ocurre en el checkout de
Shopify, que no ejecuta Liquid del tema.

Admin → **Ajustes → Eventos de cliente → Añadir píxel personalizado**:

```js
analytics.subscribe("checkout_completed", (event) => {
  const c = event.data.checkout;
  window.dataLayer = window.dataLayer || [];
  window.dataLayer.push({ ecommerce: null });
  window.dataLayer.push({
    event: "purchase",
    ecommerce: {
      transaction_id: c.order.id,
      value: c.totalPrice.amount,
      currency: c.currencyCode,
      shipping: c.shippingLine?.price?.amount ?? 0,
      tax: c.totalTax?.amount ?? 0,
      items: c.lineItems.map((li, i) => ({
        item_id: li.variant?.sku || li.variant?.id,
        item_name: li.title,
        item_variant: li.variant?.title,
        price: li.variant?.price?.amount,
        quantity: li.quantity,
        index: i
      }))
    }
  });
});
```

Luego, en GTM: activador *Custom Event* `purchase` + etiqueta GA4 Event.

---

## Paso 3 — Consolidar los dos GTM

Sigue pendiente y ahora es el momento, porque vas a tocar el contenedor igual.

Los dos disparan conversiones distintas de la **misma** cuenta de Ads
(`AW-11123714202`):

| | `GTM-PS2Z6Q9V` | `GTM-PNZHGD8Q` ("Ramiro") |
|---|---|---|
| Conversion Linker | **sí**, todas las páginas | no |
| Etiqueta de conversión | `jLkyCL6xnI8ZEJrRmbgp` | `1L0xCJ_nyvEbEJrRmbgp` |
| Dispara en | `/pages/thank-you` | `/pages/thank-you-for-sharing` |

**En este orden, no al revés:**

1. En `PS2Z6Q9V`, crear una segunda conversión de Ads con el ID `11123714202`
   y la etiqueta `1L0xCJ_nyvEbEJrRmbgp`, activador de URL igual a
   `/pages/thank-you-for-sharing`
2. Verificar con Tag Assistant que dispara ahí y **solo** ahí
3. Comprobar en Google Ads que sigue registrando unos días
4. Solo entonces, quitar el fragmento de `PNZHGD8Q` de `layout/theme.liquid`
   (dos bloques: el `<script>` del `<head>` y el `<noscript>` del `<body>`)

El orden importa porque **`PNZHGD8Q` no lleva Conversion Linker**: funciona
porque el otro lo carga en todas las páginas. Si quitas ese primero, las
conversiones del de Ramiro pierden la atribución sin que nada avise.

### Y una cosa más

`layout/theme.liquid` carga además `gtag('config', 'AW-11123714202')` por su
cuenta, en paralelo a GTM. Es una tercera vía de carga de la misma cuenta de
Ads. No dispara conversiones por sí sola, pero duplica la página vista de
remarketing y puede pisarse con el Conversion Linker. Revísalo con quien lleve
las campañas: la V4 no lo ha tocado.

---

## Qué podrás ver cuando esté

Lo que hoy es invisible:

- Qué vestidos se ven y cuáles se añaden al carrito, con tasa entre ambos
- **Qué colección convierte** y cuál solo atrae miradas
- Embudo completo: vista → carrito → checkout → compra
- Ingresos atribuidos a **orgánico** frente a pago — el dato que pediste
- Qué buscan en el buscador interno y cuántas veces no encuentran nada

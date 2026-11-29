# UI style

## Interfaz actual

La ventana usa una bandeja lateral con búsqueda y filtro, un visor central de comparación y un panel de generación y revisión. Los estados tienen etiquetas en español. El visor conserva el gris neutro `#808080`, el zoom paralelo y la visualización 1:1. Las superficies de trabajo usan tonos crema y el color ciruela identifica la acción principal.

El diseño anterior queda documentado debajo como referencia histórica.

---

The reference is a light frosted-glass dashboard: a soft pastel gradient behind
translucent cards, a pill-shaped top menu, generous radii, big numbers with small muted
labels, a lot of air. What is adopted is **the visual language of the elements and the
top menu**, not that dashboard's layout. The layout is the one asked for on day one and
repeated since, and it is in section 2.

Palette: Apple system colours.

---

## 1. The rule that overrides the style

**Never put a coloured surface next to an image being judged.**

The operator is deciding whether ivory lace is the right ivory and whether a model's skin
tone matches the light in the gown's photograph. Surround a photograph with peach and
lilac and the eye adapts to it: warm pixels read neutral, neutral reads cool. Retouchers
work on neutral grey for this reason, and this shop's whole business is a white dress
whose exact white matters.

So the interface splits in two:

| Region | Treatment |
|---|---|
| **Chrome** — menu, thumbnail strip, controls, panels, dialogs | The reference style in full: pastel gradient, frosted cards, colour, indigo accent |
| **The image stage** — the split view and anything shown at 1:1 | Flat neutral grey `#808080`. No gradient, no blur, no tint, no coloured border touching the image |

The grey stage is a feature, not a compromise: it makes the glass around it look better,
and it is what a photographer expects.

---

## 2. The layout

Four regions, top to bottom, exactly as asked:

```
┌──────────────────────────────────────────────────────────────┐
│  ◍  DBLA          ( Revisar ) Sets  Ajustes        ● READY    │  menu bar / title bar
├──────────────────────────────────────────────────────────────┤
│  ▣✓  ▣✓  ▣●  ▣   ▣   ▣   ▣   ▣   ▣   ▣   ▣   ▣   ▣   ▣  →    │  thumbnails + badges
│  184 fotos · 37 aprobadas · 12 por revisar · 3 fallidas       │
├───────────────────────────┬──────────────────────────────────┤
│                           │                                  │
│         ORIGINAL          │          TRY-ON                  │  split view
│                           │                                  │  on flat #808080
│        (grey stage, shared zoom and pan, 1:1 toggle)         │
├───────────────────────────┴──────────────────────────────────┤
│  piel 15,3 ✓   cielo 1,0 ✓   recorte —      [Rechazar] [✓]   │  controls + numbers
└──────────────────────────────────────────────────────────────┘
```

**Top menu.** One frosted bar, full width, 56 px. In a native window with no browser
chrome above it, **this bar is also the title bar**: it carries the window's drag region
and sits flush with the top edge. Left: a small mark and the current set. Centre: a pill
track holding the sections, the active one a solid white pill with a soft shadow. Right:
the environment light and the queue state.

**Thumbnail strip.** A horizontal rail of 96 px thumbnails, 8 px apart, on glass. Each
image sits on a `--gray5` tile so a photo with a white background still has an edge. One
badge per thumbnail, bottom-right, 18 px, with a white ring so it survives any image
behind it. Selected: a 2 px indigo ring with a 2 px white gap. Filter by state and by
set; clicking a counter filters the strip.

**Split view.** Original left, try-on right, one shared zoom and pan so moving over the
lace moves both sides. A 1:1 toggle, because lace is judged at 100%. The labels float as
small glass pills in the top corners, over the grey, never over the photographs. The
overlay buttons live in a floating bar at the bottom that fades while the operator pans.

**Controls.** The measured numbers first, as plain figures with their verdict — the
operator should see *why* before deciding. Then approve, reject with a reason checklist,
the crop choice when the source is cut, and the scene.

---

## 3. Tokens

Light mode only. Dark mode is not planned: judging a white gown against a black field has
the same adaptation problem in reverse.

```css
--bg-gradient : linear-gradient(135deg, #FDF2EC 0%, #F0EBFA 45%, #E9F3F6 100%);
--glass       : rgba(255, 255, 255, 0.55);   /* cards            */
--glass-strong: rgba(255, 255, 255, 0.78);   /* nav, active pill */
--glass-border: rgba(255, 255, 255, 0.70);   /* 1px, inset top   */
--blur        : 24px;
--stage       : #808080;                      /* image stage only */

--shadow-card : 0 1px 2px rgba(60,60,67,.06), 0 8px 24px rgba(60,60,67,.08);
--shadow-pill : 0 1px 3px rgba(60,60,67,.12);
```

Apple system colours:

```css
--blue: #007AFF;  --green: #34C759;  --indigo: #5856D6;
--orange: #FF9500; --red: #FF3B30;   --purple: #AF52DE;
--gray: #8E8E93;  --gray3: #C7C7CC;  --gray5: #E5E5EA;  --gray6: #F2F2F7;

--label-1: rgba(0,0,0,.85);    /* headings, numbers */
--label-2: rgba(60,60,67,.60); /* captions          */
--label-3: rgba(60,60,67,.30); /* disabled          */
```

Accent is `--indigo` — the lilac of the reference, and an Apple system colour. It carries
selection, focus rings and the active nav pill, and nothing else, so indigo always means
"this is where you are".

### The badges

Load-bearing, not decoration. One colour per state, used nowhere else:

| State | Colour | Badge |
|---|---|---|
| Pending | `--gray` | hollow ring |
| Processing | `--blue` | ring with a spinner |
| Needs review | `--orange` | filled dot |
| **Approved** | `--green` | **filled check** — the green checkmark asked for on day one |
| Failed | `--red` | filled cross |

**Green appears nowhere else in the interface.** The moment a green button exists, a
green badge stops meaning "this one is finished". The primary action is therefore an
indigo pill, not a green one. Colour is never the only signal: each badge has its own
shape as well.

### Type and geometry

```css
font-family: -apple-system, "Segoe UI Variable", "Segoe UI", system-ui, sans-serif;
```

| Role | Size / weight |
|---|---|
| Measured numbers, counters | 32 px / 700, tabular figures |
| Section title | 17 px / 600 |
| Body, controls | 14 px / 400 |
| Caption | 12 px / 400, `--label-2` |

```css
--r-card: 20px;  --r-control: 12px;  --r-pill: 999px;  --r-thumb: 10px;
--space : 8px;   /* every gap and pad is a multiple: 8, 16, 24, 32 */
```

---

## 4. Motion and restraint

200 ms, `cubic-bezier(.4,0,.2,1)`. Only three things animate: the nav pill, a badge
changing state, a card appearing. No parallax, no animated gradient, no glow, no sheen
sweeping across the glass. `prefers-reduced-motion: reduce` turns all of it off.

`--label-2` on glass must still clear 4.5:1 against the lightest point of the gradient,
so the gradient's lightest stop is capped and contrast is checked rather than assumed.
The focus ring is a 2 px indigo outline with a 2 px offset, visible on glass and on grey
alike.

---

## 5. What it costs

Frosted glass means `backdrop-filter: blur(24px)` over a gradient, which is real GPU
compositing work. If the window stutters, cut the blur on the thumbnail strip first — a
flat `--glass-strong` looks nearly identical over a quiet part of the gradient — and only
then elsewhere. The image stage is flat grey and costs nothing, which is the part that
has to stay smooth while panning at 1:1.

Before writing any CSS, read section 1 again. Every other rule here is a preference;
that one is not.

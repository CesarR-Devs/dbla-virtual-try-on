# DBLA Virtual Try-On — design

2026-11-25. Agreed with Cesar after a day of measurement; the numbers below were taken
from his own photographs and from live generations, not from documentation.

---

## 1. What this is, and why

Dresses by Linda and Agnes sells wedding gowns online. Every gown is photographed on a
dress form by the person who makes it, so the photos arrive as they arrive: a battered
form in a workshop, other gowns and racks in the frame, an uneven angle, the train
running off the edge. Those photos stay on the product page — they are the proof the
dress exists.

What the shop wants beside them is **an illustration of how the gown falls on a person**.

Cesar already produces these by hand with a Gemini Gem, and the good ones are good enough
to publish. The Gem is not the problem; running it is:

- after the first photo in a session it starts hallucinating,
- it half-erases the supplier's watermark and leaves the outline,
- the model's skin and hair come out plastic-perfect, which readers read as fake,
- and the only check is the same model grading its own work.

So this tool is not a better generator. It is **the operation around one**: the folder,
the queue, the record of what is done and approved, the instructions, the checking, and
the hand-off to the team.

Cesar's words for the role: *"necesito que tú seas el líder de la operación, el
supervisor, el que le dé las instrucciones a Gemini para hacer bien el trabajo."*

---

## 2. What we measured

Everything below is reproducible from `docs/evidencia/`. It is the reason the design
looks the way it does.

### Skin texture is measurable, and it is the realism test

Fine-detail energy in the chest skin, every image normalised to 1100 px wide first:

| | measurement |
|---|---|
| Four real photographs from the shop | 9.5 · 10.0 · 10.9 · 15.1 |
| **Gemini, told that smooth skin is a failure** | **15.3** |
| Gemini regenerating an existing AI image | 7.1 |
| FLUX.2 | 3.3 |
| Gemini as Cesar runs it today | 1.7 · 1.8 |

A real camera cannot give texture to sand and take it away from skin. So the photograph
accuses itself and no reference is needed — this check runs in plain code, in
milliseconds, for free.

The measurement is `tools/skin_texture.py`, and the numbers above are reproducible from
`docs/evidencia/referencias/`. **It measures the patch it is pointed at, and pointing it
is still a human's job.** Finding the chest automatically was attempted twice on the day
and failed both times — ivory satin, lace and beach sand all read as skin to a colour
test, which scored a plastic render 17.5 and one of the shop's own photographs 75% skin;
adding a saturation floor inverted the ranking. The honest fix is a face detector as the
anchor, since the chest sits at a fixed offset below a detected face, and that is the
first thing to build. Both failures are recorded in the script so nobody repeats them.

### Realism is a prompt-structure problem, not a model limitation

The Gem's playbook already asks for *"real skin texture (pores, fine hairs, natural tone
variation), no plastic smoothing"*. It is line 44, among twenty other instructions, and
it does nothing. Moved into its own block, in capitals, as **a fail condition** — *"smooth,
poreless, airbrushed or waxy skin means this generation has failed"* — the same model on
the same day went from 1.7 to 15.3.

This was a correction mid-investigation: the first conclusion was that asking does not
work. Asking works; competing with twenty other instructions does not.

### Two other defects, both detectable in code

- **The watermark is half-erased, not left.** In the supplier's beach image the sky holds
  a faint ring and a cut circle where a logo was blurred away. Local contrast enhancement
  makes it obvious; structural energy in the sky measured 8.81, against 1.01 after a
  clean regeneration.
- **"Isolate on grey" silently completed the gown.** In the workshop photo the train runs
  off both edges of the frame — nobody knows where it ends. Gemini closed it, with a full
  scalloped hem, on a grey floor. It looks right, which is why it is dangerous. The same
  pass also cost 37% of the sequin sparkle and 18% of the lace's fine detail.

### Not every model can be the generator

FLUX.2 produced the best skin of any non-Gemini engine (3.3) and **redrew the lace into a
generic pattern**. It made a nice photograph of *a* lace gown, not *this* one. Gemini's
edit fidelity is the reason it is the generator, not its image quality.

---

## 3. Goals, non-goals, anti-goals

**Goals**

1. One place that knows every photo in the Drive folder and its state: untouched, in
   progress, needs review, approved, failed.
2. A result as good as the best hand-run — consistently, not sometimes.
3. Automatic checks that catch what a tired human misses at a glance.
4. Approved images in a synced Drive folder the team can download from.
5. Claude supervises: writes the instruction, reads the result, diagnoses the fix.

**Non-goals**

- **Unattended batches.** Decided 2026-11-25: Claude supervises from a session with
  Cesar, the way today's work went, rather than being called by the app through an
  Anthropic key. That keeps the cost at the generator alone and adds no new credential,
  and it means nothing runs overnight. The app's job is the folder, the state, the
  checks and the window; the judgement happens in a session. Revisit only if the volume
  makes sitting with it impractical.

- Replacing the real photograph. It stays on the page as proof.
- A consistent model identity across gowns. Cesar: generating another woman is easier
  than keeping one.
- Local generation. Tried in the previous project and abandoned.
- Editing the gown's design to be prettier. Never.

**Anti-goals** — the ways this fails while appearing to work

- **Inventing a design attribute.** Length, train, neckline, sleeves, straps, silhouette:
  a bride chooses on these and complains on delivery. Texture may be approximate; design
  may not.
- **A silent pass.** A check that approves a bad image is worse than no check.
- **Flagging everything.** If every photo needs review, nothing was automated.

---

## 4. Constraints

- Windows 11, native desktop window. No VPS.
- **The input is `G:\My Drive\Dresses By Linda and Agnes\DBLA-Studio` and nothing else**
  (confirmed 2026-11-25). It is empty today; the person in charge uploads there. The
  sibling folders in that Drive hold about 950 supplier catalogue exports — `Latest`,
  `change background 11 6 25`, `Two Sisters`, `MOB`, `New Set` — and they are **out of
  scope**. The tool never reads them. `desktop.ini` is created by Windows and is ignored.
- The input folder is **read-only**; output goes elsewhere and is copied back on approval.
- The Gemini API key currently sits on the free tier, where image models have a quota of
  zero. Billing has to be enabled on that project; $10 of credit is waiting. **Until
  then the API path is unverified** — see section 7.
- Gemini's web app works and was used for both successful tests, but driving it
  automatically goes against Google's terms and breaks whenever the page changes.
- Removing the supplier's watermark is covered: these are gowns the shop sells and
  Cesar confirmed the right to publish them without it (2026-11-25).
- Higgsfield: a free account with 10 credits. Seedream needs a paid plan; FLUX.2 runs at
  2.5 credits for a 2K image and is not a candidate anyway.

---

## 5. Approaches considered

**A · Gemini API, generator as a swappable slot — chosen.** The reason is a fresh
context per image, which removes the hallucination-by-accumulation that makes the Gem
unusable past the first photo — that alone justifies the path. Negative prompts and
parameter control come with it, at about $0.13 an image with Nano Banana Pro. Unattended
running is no longer part of the case (see non-goals). The generator is a plug: if something better appears, only the plug
changes.

**B · Driving the Gemini web app in Chrome — rejected as a foundation, kept as a
fallback.** Costs nothing beyond the existing Pro subscription and produced today's two
best results. But the page changes without warning and the tool breaks in silence, there
is no negative prompt or parameter control, it cannot run unattended, and automated use
violates Google's terms. Thirty euros a month is not worth that.

**C · Local generation — rejected.** This is the previous project, abandoned on this same
day. The local models redraw the gown.

The per-image engine is settled the same way: **Gemini generates because it is the only
one tested that respects the lace.**

---

## 6. The design

### 6.1 How the input folder is read

Uploads are organised in sets, and **depth decides what a job is** (agreed 2026-11-25):

```
DBLA-Studio/
  <set>/                     a batch of uploads, e.g. "Set noviembre"
    gown-a.jpg               a loose image  -> one job, one gown
    gown-b.jpg               a loose image  -> one job, one gown
    <gown>/                  a folder       -> ONE job, from all the images inside
      front.jpg  back.jpg  side.jpg  detail.jpg
  Aprobadas/                 output; never scanned
```

A loose image inside a set is one gown and one generation. A folder inside a set is one
gown photographed from several angles, and it produces **one image of the whole gown**,
not one per angle.

**This is the best fidelity lever in the whole design, and it arrived late.** Several
angles of the same gown mean the lock sheet is written from evidence instead of
inference: the back is known rather than `unknown`, the train's real extent is visible,
and a detail shot settles the lace at native resolution. Much of section 6.4 shrinks —
where one frame cuts the train, another often shows it.

How the angles are used:

- One image is the **primary view**: the one that shows most of the gown. The tool
  proposes it (largest gown area, least cropped) and the operator can change it in one
  click. **The result keeps that view and its framing** — a back view produces a woman
  seen from behind, a bodice close-up produces that same close-up on a body. The output
  is never forced to be a front full-length, because turning a gown round means
  inventing the side nobody photographed.
- The rest are **detail references**, sent in the same request and named as such, so the
  model has them for the lace and the back without being asked to blend two viewpoints
  into one picture. Sending several views as equals invites exactly that blend.
- Verification runs against whichever source view shows the part being checked.
- A folder with no front view is not a problem: it yields a back view, or a detail shot,
  of whatever it does show. NEEDS PHOTO is for something else entirely (section 6.4).

Two things the builder has to handle, because they will happen:

- **Depth is the whole rule, so a gown folder dropped straight into `DBLA-Studio` instead
  of inside a set would be read as a set, and its angles would each become a separate
  job.** The tool detects the likely case — a folder of images that look like one gown —
  and asks rather than guessing.
- Nesting deeper than set/gown is not defined. Flag it; do not invent a meaning.

### 6.2 Two kinds of image

| Input | What it is | What the generator has to do |
|---|---|---|
| **Workshop photo** | The gown on the dress form, cluttered background, often cropped | Replace the form with a woman, replace the background |
| **Existing AI image** | The gown already on a generated model, dress right and everything else wrong | Replace the woman and the setting, keep the gown |

The second is the easier case and was Cesar's own observation: the fabric already hangs
on a body, so the hardest inference is done, and there is no dress form to remove —
which is where the neck and shoulder artifacts come from.

**But regenerating an AI image is a second generation, and detail degrades each pass.**
In today's test the corset's pearl chains came back fewer and thicker than in the input.
With a workshop photo there is a ground truth to check against; with an AI image there is
only another AI image.

So: **when both exist, send both.** The on-model image for pose, drape and composition;
the original workshop photo as the detail reference in the same request. Verification
always runs against the workshop photo, never against the generated one. Where no
original exists, the job proceeds and is **labelled as having unverifiable fine detail**.

### 6.3 Cleaning the input is mechanical, never generative

The clutter genuinely hurts: six other gowns in the frame is what confuses the model.
Cutting the gown out and placing it on grey is a scissors operation and it is allowed.
**Generating that clean view is not**, because whatever gets invented there arrives at
the next step looking like a reference photograph, and from then on nobody can tell what
was real. That is exactly how the train got closed.

### 6.4 Where the frame cuts the gown

First, a distinction worth keeping straight, because it removes most of this problem.
A close-up of a bodice is not a cropped gown: it is a detail shot, and it produces a
detail shot on a person. A back view is not a missing front: it produces a back view.
The output always keeps the source view, so the only real case left is **a full-length
shot whose train or hem runs off the edge of the frame** — the gown is meant to be seen
whole there, and part of it was not photographed.

For that case the tool **detects the cut and puts the choice to the operator, photo by
photo** (decided 2026-11-25):

- generate with the same crop, so the illustration is cut where the photograph is cut and
  the full gown is seen in the real photo beside it; or
- hold the job as NEEDS PHOTO and ask the seamstress for the missing shot, naming it.

Neither is the default, because neither is right for every gown: holding everything
stalls the queue, and cropping everything loses the trains that sell the dress. What the
tool must never do is choose to invent the missing part.

### 6.5 The instruction

Built per job, not stored as one blob. Three parts, in this order:

1. **Garment lock** — the gown's own attributes, from its lock sheet: silhouette,
   neckline, straps, closures, lace motifs, drape counts and asymmetry, finish and
   gloss, measured colour. Asymmetry is design and is never mirrored.
2. **Fail conditions** — skin and hair, in their own block, in the form proven today:
   *this generation has failed if…* rather than *please include…*
3. **Scene and framing** — the setting, the light, the crop, the ban on extending the
   gown past the original frame, and the instruction to leave no watermark, ring or text.

The lock sheet is written once per gown by Claude from the workshop photo and reused on
every later request for that gown.

### 6.6 Three layers of checking

**Layer 1 — code. Free, instant, deterministic.**

- Skin fine detail against the threshold taken from the shop's own photographs.
- Watermark and logo ghosts: structural energy in flat regions, especially sky.
- Sequin and lace detail loss against the original.
- Frame extension: the source cuts the gown and the result shows it whole.

**Layer 2 — Claude, in a session with the operator.** The lock sheet, the design review
(neckline, sleeves, length, train, straps), the diagnosis of what to change when a check
fails, and the written request for the next pass. A different vendor from the generator,
so it is a second opinion rather than a longer prompt. Not called by the app: the app
prepares the job and shows the evidence, and the session does the judging.

**Layer 3 — the operator.** Approves. Nothing reaches the Drive folder without it.

A failed check does not mean a failed job: it means one more pass, changing **one item**,
as the Gem's own fix loop does. After three passes the job goes to the operator with the
problems stated.

### 6.7 State

One row per photo, in SQLite:

```
NEW → CLEANED → LOCK SHEET → GENERATED → CHECKED → NEEDS REVIEW → APPROVED → DELIVERED
                                                        ↓
                        NEEDS PHOTO · BLOCKED · FAILED ←┘
```

`APPROVED` means a person pressed Approve. A file existing somewhere is not approval.
`DELIVERED` means the image has been copied to **`DBLA-Studio/Aprobadas`** and the team
can pull it from Drive (decided 2026-11-25).

That subfolder sits inside the read-only input folder, which is the one exception to
section 4 and needs one guard: **the scanner must exclude `Aprobadas`**, or every
delivered image comes back round as new input and is processed again.

### 6.8 The interface

Specified in full in [docs/UI-STYLE.md](../../UI-STYLE.md). In short: a native desktop window, light Apple palette, frosted cards, a pill
top bar; thumbnails with a state badge; original and result side by side with shared zoom
and a 1:1 toggle; approve and reject below. One rule overrides the style: **the image
stage is flat neutral grey**, because an ivory gown judged against a peach gradient is
not judged at all.

---

## 7. What is left to the builder

1. **Anchor the skin region on a detected face**, so layer 1 can run unattended. Needs a
   face detector: this machine's `cv2` has no `CascadeClassifier`, so mediapipe or a full
   OpenCV build. Until this exists the realism check is a tool the operator points, not
   an automatic gate — which means the strongest claim in this document is, today, only
   half true.
2. **Verify the API matches the web.** Both of today's good results came through the
   browser. If the API is worse, section 5 is reopened. Cesar has set this aside; it
   cannot stay set aside past the first milestone, and it is blocked on him enabling
   billing. Build the generator-agnostic parts — ingest, state, checks, window — while it
   is blocked.
3. The thresholds in layer 1 are starting points from a handful of photographs. They are
   stated assumptions, to be measured as real volume arrives — **never tuned until the
   current examples pass**, which would be fitting them to a sample tomorrow's gowns will
   not resemble.
4. Matching a workshop photo to an existing AI image of the same gown. The SKU is the
   obvious key, but three of the five gowns the predecessor processed had no readable
   SKU at all, so a filename convention probably has to be agreed with whoever uploads.
5. The watermark and lace-loss checks of layer 1 are one bullet each in section 6.6 and
   are not written yet. Lace loss is the hard one: it compares a result against a source
   in a different pose and scale, so it needs registration first.
4. Cost control: a per-batch ceiling, and a rule for how many passes a stubborn photo
   gets before a human looks.
5. Everything in section 6.8 beyond the layout: keyboard flow, what the operator sees
   when a check fails, how a rejection reason feeds the next pass.

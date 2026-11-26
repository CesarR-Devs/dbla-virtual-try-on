/* The page talks to Python directly through pywebview's js_api: no server, no port. */

const BADGE = {
  NEW: ['pending', ''], CLEANED: ['pending', ''], LOCKED: ['pending', ''],
  GENERATED: ['processing', '·'], CHECKED: ['processing', '·'],
  NEEDS_REVIEW: ['review', '!'],
  APPROVED: ['approved', '✓'], DELIVERED: ['approved', '✓'],
  NEEDS_PHOTO: ['review', '?'], BLOCKED: ['review', '?'],
  FAILED: ['failed', '✕'],
};

let jobs = [];
let current = null;
const view = { scale: 1, x: 0, y: 0, mode: 'fit' };

const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;

async function refresh() {
  jobs = await api().list_jobs();
  drawRail();
  drawCounters();
  if (!current && jobs.length) select(jobs[0].key);
}

function drawRail() {
  const rail = $('rail');
  rail.replaceChildren(...jobs.map((job) => {
    const [cls, glyph] = BADGE[job.state] || BADGE.NEW;
    const button = document.createElement('button');
    button.className = 'thumb';
    button.setAttribute('aria-selected', String(job.key === current));
    button.title = job.warnings.length ? job.warnings.join('\n') : job.key;
    // Built with DOM methods, not innerHTML: the key and the path are filenames from a
    // synced Drive folder, so they are untrusted input, and this page holds a handle
    // to the Python API.
    const image = document.createElement('img');
    image.src = 'file:///' + job.primary.replace(/\\/g, '/');
    image.alt = job.key;
    const badge = document.createElement('span');
    badge.className = 'badge ' + cls;
    badge.textContent = glyph;
    button.append(image, badge);
    button.onclick = () => select(job.key);
    return button;
  }));
}

function drawCounters() {
  const count = (...states) => jobs.filter((j) => states.includes(j.state)).length;
  $('counters').textContent =
    `${jobs.length} fotos · ${count('APPROVED', 'DELIVERED')} aprobadas · ` +
    `${count('NEEDS_REVIEW')} por revisar · ${count('FAILED')} fallidas · ` +
    `${count('NEEDS_PHOTO')} esperan foto`;
}

async function select(key) {
  current = key;
  const job = await api().open_job(key);
  $('set-name').textContent = key;
  $('img-original').src = 'file:///' + job.primary.replace(/\\/g, '/');
  $('img-result').src = job.result ? 'file:///' + job.result.replace(/\\/g, '/') : '';
  $('btn-approve').disabled = !job.result;
  drawAsks(job);
  drawRail();
  resetZoom();
  $('measures').innerHTML = job.result
    ? '<span class="muted">pulsa 1:1 y mira el encaje · comprobando…</span>' : '';
  if (job.result) drawMeasures(await api().run_checks(key));
}

/* Nothing detects a gown cut by the frame reliably, so the operator answers it once. */
function drawAsks(job) {
  const asks = $('asks');
  asks.replaceChildren();
  if (!job.crop_choice.length) return;
  const label = document.createElement('span');
  label.className = 'muted';
  label.textContent = '¿El encuadre corta el vestido?';
  const no = document.createElement('button');
  no.className = 'chip'; no.textContent = 'No, está entero';
  no.onclick = async () => { await api().choose_crop(current, 'not_cut'); select(current); };
  const same = document.createElement('button');
  same.className = 'chip'; same.textContent = 'Sí, genera con el mismo recorte';
  same.onclick = async () => { await api().choose_crop(current, 'same_crop'); select(current); };
  const ask = document.createElement('button');
  ask.className = 'chip'; ask.textContent = 'Sí, pedir foto';
  ask.onclick = async () => {
    const r = await api().choose_crop(current, 'needs_photo');
    alert('Pídele a la costurera: ' + r.ask_for);
    refresh();
  };
  asks.append(label, no, same, ask);
}

function drawMeasures(report) {
  if (report.error) { $('measures').textContent = report.error; return; }
  const skin = report.skin;
  const cls = skin.verdict === 'real-like' ? 'verdict-pass'
    : skin.verdict === 'too smooth' ? 'verdict-bad' : 'verdict-none';
  const water = report.watermark;
  /* A check that could not measure is never painted as a pass. */
  const waterCls = water.verdict === 'not measurable' ? 'verdict-none'
    : water.verdict === 'clean' ? 'verdict-pass' : 'verdict-bad';
  $('measures').innerHTML =
    `<span class="measure"><b class="${cls}">${skin.value === null ? '—' : skin.value.toFixed(1)}</b>` +
    `<small>piel · ${skin.verdict}${skin.anchored_on === 'face' ? ' (sin umbral, marca la piel)' : ''}</small></span>` +
    `<span class="measure"><b class="${waterCls}">${water.value === null ? '—' : water.value.toFixed(1)}</b>` +
    `<small>cielo · ${water.verdict}</small></span>`;
}

/* ---- shared zoom and pan: both panes move together, because lace is compared ---- */
function applyZoom() {
  for (const id of ['img-original', 'img-result']) {
    $(id).style.transform = `translate(${view.x}px, ${view.y}px) scale(${view.scale})`;
  }
  $('zoom-fit').classList.toggle('active', view.mode === 'fit');
  $('zoom-1to1').classList.toggle('active', view.mode === '1:1');
}
function resetZoom() { Object.assign(view, { scale: 1, x: 0, y: 0, mode: 'fit' }); applyZoom(); }

$('zoom-fit').onclick = resetZoom;
$('zoom-1to1').onclick = () => {
  const img = $('img-original');
  view.scale = img.naturalWidth ? img.naturalWidth / img.clientWidth : 2;
  view.mode = '1:1';
  applyZoom();
};

$('stage').addEventListener('wheel', (event) => {
  event.preventDefault();
  view.scale = Math.min(12, Math.max(1, view.scale * (event.deltaY < 0 ? 1.12 : 0.89)));
  view.mode = 'libre';
  applyZoom();
}, { passive: false });

let dragging = null;
$('stage').addEventListener('pointerdown', (event) => {
  dragging = { x: event.clientX - view.x, y: event.clientY - view.y };
  $('stage').classList.add('panning');
});
addEventListener('pointerup', () => { dragging = null; $('stage').classList.remove('panning'); });
addEventListener('pointermove', (event) => {
  if (!dragging) return;
  view.x = event.clientX - dragging.x;
  view.y = event.clientY - dragging.y;
  applyZoom();
});

/* ---- deciding ---- */
/* Preparing a generation builds the instruction in Python — the fail conditions and
   the garment lock are not retyped here, and cannot be forgotten. */
$('btn-generate').onclick = async () => {
  const r = await api().generate(current);
  if (r.error) { alert(r.error); return; }
  alert('Listo en:
' + r.staged_in +
        (r.has_lock_sheet ? '' : '

Aviso: este vestido no tiene hoja de bloqueo todavía.'));
};

$('btn-rescan').onclick = () => location.reload();

/* The skin check only gives a verdict for a region a person chose, so the operator
   has to be able to choose one. Drag a box on the result pane. */
let picking = false;
$('pick-skin').onclick = () => {
  picking = !picking;
  $('pick-skin').classList.toggle('active', picking);
};
$('img-result').addEventListener('pointerdown', (event) => {
  if (!picking) return;
  event.stopPropagation();
  const box = $('img-result').getBoundingClientRect();
  const start = { x: event.clientX, y: event.clientY };
  const finish = async (up) => {
    removeEventListener('pointerup', finish, true);
    const region = [
      (Math.min(start.x, up.clientX) - box.left) / box.width,
      (Math.min(start.y, up.clientY) - box.top) / box.height,
      Math.abs(up.clientX - start.x) / box.width,
      Math.abs(up.clientY - start.y) / box.height,
    ];
    picking = false;
    $('pick-skin').classList.remove('active');
    if (region[2] > 0.01 && region[3] > 0.01) drawMeasures(await api().run_checks(current, region));
  };
  addEventListener('pointerup', finish, true);
}, true);

$('btn-approve').onclick = async () => {
  const r = await api().approve(current);
  if (r.error) alert(r.error); else refresh();
};
$('btn-reject').onclick = () => $('reject-dialog').showModal();
$('reject-dialog').addEventListener('close', async (event) => {
  const dialog = event.target;
  if (dialog.returnValue !== 'confirm') return;
  const reasons = [...dialog.querySelectorAll('input:checked')].map((i) => i.value);
  if (reasons.length) { await api().reject(current, reasons); refresh(); }
  dialog.querySelectorAll('input').forEach((i) => { i.checked = false; });
});

for (const pill of document.querySelectorAll('.pill')) {
  pill.onclick = () => {
    document.querySelectorAll('.pill').forEach((p) => p.classList.remove('active'));
    pill.classList.add('active');
  };
}

window.addEventListener('pywebviewready', async () => {
  $('env-text').textContent = 'listo';
  await refresh();
});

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
  const same = document.createElement('button');
  same.className = 'chip'; same.textContent = 'No, genera igual';
  same.onclick = async () => { await api().choose_crop(current, 'same_crop'); select(current); };
  const ask = document.createElement('button');
  ask.className = 'chip'; ask.textContent = 'Sí, pedir foto';
  ask.onclick = async () => {
    const r = await api().choose_crop(current, 'needs_photo');
    alert('Pídele a la costurera: ' + r.ask_for);
    refresh();
  };
  asks.append(label, same, ask);
}

function drawMeasures(report) {
  if (report.error) { $('measures').textContent = report.error; return; }
  const skin = report.skin;
  const cls = skin.verdict === 'real-like' ? 'verdict-ok'
    : skin.verdict === 'too smooth' ? 'verdict-bad' : 'verdict-none';
  const water = report.watermark;
  const waterCls = water.value < water.clean_below ? 'verdict-ok' : 'verdict-bad';
  $('measures').innerHTML =
    `<span class="measure"><b class="${cls}">${skin.value === null ? '—' : skin.value.toFixed(1)}</b>` +
    `<small>piel · ${skin.verdict}${skin.anchored_on === 'face' ? ' (sin umbral)' : ''}</small></span>` +
    `<span class="measure"><b class="${waterCls}">${water.value.toFixed(1)}</b>` +
    `<small>cielo · limpio por debajo de ${water.clean_below}</small></span>`;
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

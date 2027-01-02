/* The page calls Python through pywebview's js_api. */

const BADGE = {
  NEW: ['pending', 'Sin generar'], CLEANED: ['pending', 'Preparado'], LOCKED: ['pending', 'Preparado'],
  GENERATED: ['processing', 'Generado'], CHECKED: ['processing', 'Comprobado'],
  NEEDS_REVIEW: ['review', 'Por revisar'],
  APPROVED: ['approved', 'Por entregar'], DELIVERED: ['approved', 'Entregado'],
  NEEDS_PHOTO: ['review', 'Espera foto'], BLOCKED: ['review', 'Bloqueado'],
  FAILED: ['failed', 'Rechazado'],
};

let jobs = [];
let current = null;
const view = { scale: 1, x: 0, y: 0, mode: 'fit' };

const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;
const BROWSER = new Set(['chatgpt_web', 'gemini_web']);
const stagesFiles = (engine) => engine === 'manual' || BROWSER.has(engine);
const site = (engine) => engine === 'gemini_web' ? 'Gemini' : 'ChatGPT';
const openLabel = (engine) => t(`Preparar y abrir ${site(engine)}`, `Prepare and open ${site(engine)}`);
const swapSite = (text, engine) => engine === 'gemini_web'
  ? text.replaceAll('chatgpt.com', 'gemini.google.com/app').replaceAll('ChatGPT', 'Gemini') : text;
const chatgptDownloads = new Map();
const downloadSlot = (mode, key = current) => mode === 'catalog' ? 'catalog/' + key : mode;

function updateDownloadFolder(mode) {
  const panel = $(`${mode}-download-folder`);
  const pending = chatgptDownloads.get(downloadSlot(mode));
  panel.hidden = !pending || (mode === 'catalog' && pending.key !== current);
  if (panel.hidden) return;
  const [label, address, buttons] = panel.children;
  label.textContent = pending.automatic
    ? t('Descarga automática activa', 'Automatic download active')
    : t('Guarda la imagen descargada aquí', 'Save the downloaded image here');
  address.textContent = pending.path;
  buttons.children[0].textContent = t('Copiar prompt', 'Copy prompt');
  buttons.children[1].textContent = t('Copiar ruta de guardado', 'Copy save path');
  buttons.children[2].textContent = t('Abrir carpeta de descarga', 'Open download folder');
  buttons.children[3].textContent = t('Preparar de nuevo en Chrome', 'Prepare again in Chrome');
  buttons.children[3].disabled = Boolean(pending.preparing);
  buttons.children[4].textContent = t('Abrir fotos preparadas', 'Open prepared photos');
  buttons.children[5].textContent = t('Copiar fotos', 'Copy photos');
  buttons.children[6].textContent = t('Ventana flotante', 'Floating controls');
}

for (const mode of ['catalog', 'client', 'reference']) {
  const panel = $(`${mode}-download-folder`);
  const show = (message) => ({ catalog: feedback, client: clientFeedback, reference: referenceFeedback })[mode](message);
  const copy = document.createElement('button');
  copy.className = 'button compact';
  copy.onclick = async () => {
    const pending = chatgptDownloads.get(downloadSlot(mode));
    if (!pending) return;
    try {
      const response = await api().copy_chatgpt_prompt(pending.apiMode, pending.key);
      show(response.error
        ? [response.error, response.path].filter(Boolean).join(' ')
        : swapSite(t('Prompt copiado. Pégalo en ChatGPT con Ctrl+V.', 'Prompt copied. Paste it into ChatGPT with Ctrl+V.'), pending.engine));
    } catch {
      show(t('No se pudo copiar el prompt.', 'Could not copy the prompt.'));
    }
  };
  const open = document.createElement('button');
  const copyPath = document.createElement('button');
  copyPath.className = 'button compact';
  copyPath.onclick = async () => {
    const pending = chatgptDownloads.get(downloadSlot(mode));
    if (!pending) return;
    try {
      const response = await api().copy_chatgpt_download_path(pending.apiMode, pending.key);
      show(response.error || t('Ruta de guardado copiada.', 'Save path copied.'));
    } catch {
      show(t('No se pudo copiar la ruta de guardado.', 'Could not copy the save path.'));
    }
  };
  open.className = 'button compact';
  open.onclick = async () => {
    const pending = chatgptDownloads.get(downloadSlot(mode));
    if (!pending) return;
    try {
      const response = await api().open_chatgpt_download_folder(pending.apiMode, pending.key);
      if (response.error) show(response.error);
    } catch {
      show(t('No se pudo abrir la carpeta.', 'Could not open the folder.'));
    }
  };
  const buttons = document.createElement('div');
  buttons.className = 'download-actions';
  const retry = document.createElement('button');
  retry.className = 'button compact';
  retry.onclick = async () => {
    const pending = chatgptDownloads.get(downloadSlot(mode));
    if (!pending || pending.preparing || (mode === 'catalog' && busy)) return;
    const directory = pending.directory || pending.path.replace(/[\\/][^\\/]+$/, '');
    show(await chatgptInstructions(directory, mode, pending.key, pending.apiMode, pending.engine));
  };
  const photos = document.createElement('button');
  photos.className = 'button compact';
  photos.onclick = async () => {
    const pending = chatgptDownloads.get(downloadSlot(mode));
    if (!pending) return;
    try {
      const result = await api().open_chatgpt_reference_folder(pending.apiMode, pending.key);
      if (result.error) show(result.error);
    } catch {
      show(t('No se pudo abrir la carpeta de fotos.', 'Could not open the photo folder.'));
    }
  };
  const copyPhotos = document.createElement('button');
  copyPhotos.className = 'button compact';
  copyPhotos.onclick = async () => {
    const pending = chatgptDownloads.get(downloadSlot(mode));
    if (!pending) return;
    const result = await api().copy_chatgpt_photos(pending.apiMode, pending.key);
    show(result.error || swapSite(t(`${result.count} fotos copiadas. Pégalas en ChatGPT con Ctrl+V.`,
      `${result.count} photos copied. Paste them into ChatGPT with Ctrl+V.`), pending.engine));
  };
  const floating = document.createElement('button');
  floating.className = 'button compact';
  floating.onclick = async () => {
    const pending = chatgptDownloads.get(downloadSlot(mode));
    if (pending) await api().show_clipboard_panel(pending.apiMode, pending.key);
  };
  buttons.append(copy, copyPath, open, retry, photos, copyPhotos, floating);
  panel.append(document.createElement('strong'), document.createElement('code'), buttons);
}

async function chatgptInstructions(directory, mode, key = null, apiMode = mode, engine = 'chatgpt_web', autoSend = false) {
  // %s marks a file path: swap the fixed text only, then insert the path untouched.
  const T = (es, en, path = '') => swapSite(t(es, en), engine).replaceAll('%s', () => path);
  const slash = directory.includes('\\') ? '\\' : '/';
  const download = directory + slash + 'descarga';
  const pending = { key, path: download, apiMode, directory, engine, preparing: true, autoSend };
  chatgptDownloads.set(downloadSlot(mode, key), pending);
  const background = mode === 'catalog' && current !== key;
  updateDownloadFolder(mode);
  const promptPath = directory + slash + 'prompt.txt';
  const refs = directory + slash + 'references';
  let copied = false;
  let draft = { opened: false, attached: 0, prepared: false };
  if (!background) ({ catalog: feedback, client: clientFeedback, reference: referenceFeedback })[mode](
    T('Abriendo ChatGPT y preparando las fotos…', 'Opening ChatGPT and preparing the photos…'));
  try {
    draft = await api().prepare_chatgpt_tab(apiMode, key, autoSend);
    pending.automatic = draft.automatic_download;
  } catch {
    // The ordinary browser handoff is available if the connected session fails.
  } finally {
    pending.preparing = false;
    updateDownloadFolder(mode);
  }
  if (background) return '';
  const save = pending.automatic
    ? T('Después de enviar, deja esta pestaña y DBLA abiertas. DBLA descargará la imagen y la importará para revisión.',
      'After sending, keep this tab and DBLA open. DBLA will download the image and import it for review.')
    : T('Guarda la imagen en la carpeta indicada para que DBLA la importe automáticamente.',
    'Save the image to the indicated folder and DBLA will import it automatically.');
  if (draft.submitted) {
    return T('Enviado a ChatGPT. Deja la pestaña y DBLA abiertas. El resultado aparecerá en el comparador.',
      'Sent to ChatGPT. Keep this tab and DBLA open. The result will appear in the comparison view.');
  }
  if (draft.prepared) {
    return [
      T(`El borrador tiene el prompt y ${draft.attached} fotos adjuntas. Revisa y pulsa Enviar.`,
        `The draft has the full prompt and ${draft.attached} attached photos. Review and click Send.`),
      draft.extension ? '' : draft.medium ? T('Esfuerzo Medio confirmado.', 'Medium effort confirmed.') :
        T('Si tu selector muestra Medio, puedes elegirlo en Chrome.', 'If Medium is available, you can select it in Chrome.'),
      save,
    ].filter(Boolean).join(' ');
  }
  const opened = draft.opened || draft.step === 'busy';
  if (draft.step === 'outdated') {
    openExtensionSetup();
    return T('Recarga DBLA Studio en chrome://extensions y vuelve a abrir ChatGPT. Pulsa Preparar de nuevo en Chrome.',
      'Reload DBLA Studio at chrome://extensions and reopen ChatGPT. Click Prepare again in Chrome.');
  }
  if (draft.step !== 'busy' && draft.step !== 'files' && draft.step !== 'existing') {
    if (!draft.prompt_ready) {
      const response = await api().copy_chatgpt_prompt(apiMode, key).catch(() => null);
      copied = response && !response.error;
    }
    await api().show_clipboard_panel(apiMode, key).catch(() => {});
  }
  if (draft.step === 'extension') {
    return T('Comprueba el borrador en Chrome. Usa la ventana flotante para añadir lo que falte.',
      'Check the draft in Chrome. Use the floating controls to add any missing items.');
  }
  if (draft.step === 'existing') {
    const setup = await api().extension_setup().catch(() => ({}));
    if ((setup.connected === false || setup.outdated) && !extensionAutoOpened) {
      extensionAutoOpened = true;
      openExtensionSetup();
    }
    return [
      T('En tu Google Chrome habitual, inicia sesión en ChatGPT, completa cualquier verificación y deja un chat nuevo vacío.',
        'In your usual Google Chrome window, sign in to ChatGPT, complete any verification and leave a new chat empty.'),
      T('Con la extensión activa, pulsa Preparar de nuevo en Chrome. La serie queda en pausa.',
        'With the extension active, click Prepare again in Chrome. Generation is paused.'),
    ].join(' ');
  }
  if (draft.step === 'verify') {
    return T('Chrome pide verificación. DBLA está en pausa. Si se repite, deja ChatGPT visible en tu Chrome habitual y pulsa Preparar de nuevo en Chrome.',
      'Chrome requires verification. DBLA is paused. If this repeats, show ChatGPT in your usual Chrome window and click Prepare again in Chrome.');
  }
  if (draft.step === 'occupied') {
    return T('Hay un borrador abierto. Revísalo antes de preparar otro trabajo.',
      'There is an open draft. Review it before preparing another job.');
  }
  const diagnosis = {
    files: T('No se encontraron el prompt o las fotos del trabajo. Prepara la generación una vez más.',
      'The job prompt or photos were missing. Prepare the generation again.'),
    connection: T('DBLA no pudo conectar con el Chrome dedicado.', 'DBLA could not connect to its dedicated Chrome.'),
    signin: T('Inicia sesión en el Chrome dedicado y vuelve a preparar el borrador.',
      'Sign in in the DBLA Chrome window, then click Prepare again in Chrome.'),
    busy: T('Ya se está preparando otro borrador. Espera a que termine y vuelve a intentarlo.',
      'Another draft is being prepared. Wait for it to finish, then try again.'),
    page: T('ChatGPT tardó demasiado en cargar. Cuando se abra, puedes preparar el borrador de nuevo.',
      'ChatGPT took too long to load. Once it opens, you can prepare the draft again.'),
    prompt: T('DBLA no pudo confirmar que el prompt quedara escrito.', 'DBLA could not confirm the prompt was entered.'),
    composer: T('DBLA no encontró el cuadro de mensaje de ChatGPT.', 'DBLA could not find the ChatGPT composer.'),
    effort: T('DBLA no pudo confirmar el esfuerzo Medio en ChatGPT.',
      'DBLA could not confirm Medium reasoning effort in ChatGPT.'),
    attachments: T('El prompt quedó escrito. Revisa cuáles fotos llegaron antes de añadir otras.',
      'The prompt is in the composer. Check which photos arrived before adding more.'),
    upload: T('ChatGPT recibió las fotos, pero aún no confirmó que estén listas. Revisa el botón Enviar en Chrome o vuelve a preparar el borrador.',
      'ChatGPT received the photos, but the Send button is still unavailable. Check Chrome or try preparing the draft again.'),
    playwright: T('Falta Playwright en el entorno de DBLA.', 'Playwright is missing from the DBLA environment.'),
  }[draft.step];
  const instructions = [
    diagnosis,
    draft.attached > 0
      ? T(`DBLA confirmó ${draft.attached} adjuntos. Revisa el borrador y añade los que falten desde %s.`,
        `DBLA confirmed ${draft.attached} attachments. Check the draft and add any missing photos from %s.`, refs)
      : T('Adjunta las fotos de %s en orden numérico. Si ya hay un borrador, añade solo las que falten.',
        'Attach the photos from %s in numeric order. If a draft is already open, add only any missing photos.', refs),
    draft.prompt_ready ? '' : copied ? T('El prompt ya está copiado. Pégalo en ChatGPT con Ctrl+V.',
      'The prompt is copied. Paste it into ChatGPT with Ctrl+V.')
      : T('Puedes reintentar con Copiar prompt o abrir %s.',
        'You can retry with Copy prompt or open %s.', promptPath),
    save,
  ].filter(Boolean).join(' ');
  return opened ? instructions : [
    T('Abre chatgpt.com en tu navegador.', 'Open chatgpt.com in your browser.'), instructions,
  ].join(' ');
}

const checkable = new Set(['GENERATED', 'CHECKED', 'NEEDS_REVIEW']);
let busy = false;
let selectedJob = null;
let reviewingDress = false;
let catalogSeries = {};
let previewedSeriesAngle = null;
let seriesFramingChanged = false;
const automaticSeries = new Set();
let catalogAngle = 0;
let generator = '';
let picking = false;
const thumbnails = new Map();
const angleThumbnails = new Map();
const railThumbnailObserver = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) {
    if (!isIntersecting) continue;
    railThumbnailObserver.unobserve(target);
    const key = target.dataset.key;
    const image = target.querySelector('img');
    if (!thumbnails.has(key)) thumbnails.set(key, api().preview(key, 'thumbnail'));
    thumbnails.get(key).then((src) => {
      if (src) image.src = src;
      else thumbnails.delete(key);
    }).catch(() => thumbnails.delete(key));
  }
}, { root: $('rail'), rootMargin: '160px 0px' });

function visibleJobs() {
  const filter = $('job-filter').value;
  const query = $('job-search').value.trim().toLocaleLowerCase('es');
  return jobs.filter((job) =>
    (!filter || job.state === filter) && job.key.toLocaleLowerCase('es').includes(query));
}

function feedback(message) {
  $('job-feedback').textContent = message;
  $('job-feedback').hidden = !message;
  $('dress-feedback').textContent = message;
  $('dress-feedback').hidden = !message || reviewingDress;
}

function showDressReview(show, focus = false) {
  reviewingDress = Boolean(show && selectedJob);
  const overview = Boolean(selectedJob && !reviewingDress);
  $('catalog-view').classList.toggle('dress-overview-mode', overview);
  $('dress-overview').hidden = !overview;
  $('dress-back').hidden = !reviewingDress;
  const location = $(overview ? 'dress-originals' : 'dress-review-originals');
  const angles = $('catalog-angles');
  if (angles.parentNode !== location) location.append(angles);
  $('dress-feedback').hidden = !overview || !$('dress-feedback').textContent;
  if (focus) $(reviewingDress ? 'set-name' : 'dress-continue').focus();
  if (reviewingDress) resetZoom();
}

function updateDressSummary() {
  const state = selectedJob?.state;
  const waiting = chatgptDownloads.get(downloadSlot('catalog'))?.key === current || Boolean(catalogSeries.download_folder);
  const hasResult = Boolean(selectedJob?.result);
  const ready = state === 'NEEDS_REVIEW' || state === 'APPROVED';
  const [title, action, hint] = ready
    ? [t('Lista para revisar', 'Ready to review'), t('Revisar resultado', 'Review result'),
      t('Compara el original y el resultado antes de aprobar.', 'Compare the original and the result before approving.')]
    : waiting ? [t('Esperando descarga', 'Waiting for your download'), t('Continuar trabajo', 'Continue work'), '']
      : hasResult ? [t('Resultado disponible', 'Result available'), t('Ver resultado', 'View result'), '']
        : [t('Fotos originales', 'Original photos'), t('Continuar trabajo', 'Continue work'),
          t('Elige la foto que quieres usar.', 'Choose the photo you want to use.')];
  $('dress-next-title').textContent = title;
  $('dress-next-hint').textContent = hint;
  $('dress-next-hint').hidden = !hint;
  $('dress-continue').textContent = action;
  $('dress-finished').hidden = !selectedJob?.has_delivery;
  for (const id of ['dress-continue', 'dress-finished', 'dress-reference-link', 'dress-client-link', 'dress-views-link']) {
    $(id).disabled = busy || !selectedJob;
  }
  $('dress-review-list').hidden = !hasResult || previewedSeriesAngle !== null;
}

$('dress-continue').onclick = () => operate(async () => {
  if (previewedSeriesAngle !== null || (!selectedJob?.result && catalogSeries.results?.length)) {
    await showSeriesPair(current, previewedSeriesAngle ?? catalogSeries.results.length - 1);
    return;
  }
  const angle = selectedJob?.result_angle;
  if (selectedJob?.state === 'NEEDS_REVIEW' && Number.isInteger(angle) && catalogAngle !== angle) {
    const preview = await api().preview_catalog_angle(current, angle, false);
    if (preview) {
      $('img-original').src = preview;
      const filename = selectedJob.references[angle].split(/[\\/]/).at(-1);
      $('catalog-original-caption').textContent = t('Original') + ' · ' + filename;
    }
  }
  showDressReview(true, true);
});
$('dress-back').onclick = () => showDressReview(false, true);
$('dress-finished').onclick = () => operate(async () => {
  const result = await api().open_catalog_delivery(current);
  const filename = result.path?.split(/[\\/]/).at(-1);
  feedback(result.error || t(`Archivo aprobado · ${filename}`, `Approved file · ${filename}`));
});
$('dress-reference-link').onclick = () => {
  openMode('reference');
  void operateReference(async () => {
    const result = await api().open_catalog_reference(current);
    if (result.single) {
      referenceFeedback(t('Elige una carpeta con fotos del vestido.', 'Choose a folder with photos of this dress.'));
      return;
    }
    if (result.current) return;
    await applyReferenceFolder(result);
  });
};
$('dress-views-link').onclick = () => {
  openMode('views');
  window.setDressViewCatalogKey?.(current);
};
$('dress-client-link').onclick = () => {
  openMode('client');
  void operateClient(async () => renderClientPhoto('vestido', await api().use_catalog_for_client(current)));
};

function updateActions() {
  updateDownloadFolder('catalog');
  const state = selectedJob?.state;
  const canGenerate = Boolean(state) && state !== 'NEEDS_PHOTO';
  const inSeries = previewedSeriesAngle !== null;
  const reviewing = !inSeries && state === 'NEEDS_REVIEW' && Boolean(selectedJob?.result);
  const seriesWaiting = Boolean(catalogSeries?.waiting);
  $('btn-generate').disabled = busy || !canGenerate || seriesWaiting;
  if (busy) {
    $('btn-generate').title = t('Procesando… Espera a que termine.', 'Processing… Please wait.');
  } else if (seriesWaiting) {
    $('btn-generate').title = t('Hay un ángulo pendiente en la serie. Cancélalo o impórtalo primero.',
      'There is a pending angle in the series. Cancel or import it first.');
  } else if (!canGenerate && selectedJob) {
    $('btn-generate').title = t('Este vestido necesita una foto primero.', 'This dress needs a photo first.');
  } else if (!canGenerate && !selectedJob) {
    $('btn-generate').title = t('Selecciona un vestido de la lista.', 'Select a dress from the list.');
  } else {
    $('btn-generate').title = '';
  }
  updateCatalogSeriesActions(canGenerate);
  $('choose-catalog-background').disabled = busy || !canGenerate;
  $('clear-catalog-background').disabled = busy || !canGenerate;
  $('use-catalog-library').disabled = busy || !canGenerate;
  $('catalog-preparation').hidden = !selectedJob;
  $('catalog-use-original').hidden = !selectedJob?.cleanup_active;
  $('catalog-clean-status').hidden = !selectedJob?.cleanup_active;
  $('catalog-clean-status').textContent = t('Se usará la copia limpia de esta foto.', 'The cleaned copy will be used for this photo.');
  $('catalog-framing-warning').hidden = !(inSeries ? seriesFramingChanged : selectedJob?.framing_changed);
  $('measures').hidden = inSeries;
  $('catalog-shot').disabled = busy || !selectedJob;
  $('catalog-shot').value = selectedJob?.shot || '';
  for (const id of ['catalog-edit-details', 'catalog-clean-photo', 'catalog-use-original',
    'catalog-save-details', 'catalog-apply-cleanup']) $(id).disabled = busy || !selectedJob;
  $('btn-import').disabled = busy || !canGenerate || catalogSeries.waiting;
  $('btn-import').hidden = !stagesFiles(generator);
  $('btn-generate').textContent = selectedJob?.result
    ? t('Regenerar imagen principal', 'Regenerate main image')
    : BROWSER.has(generator) ? openLabel(generator) : t(
      generator === 'manual' ? 'Preparar generación' : 'Generar imagen');
  $('btn-generate').classList.toggle('primary', !reviewing);
  $('review-hint').textContent = inSeries
    ? t('Para revisar y entregar esta toma, úsala como imagen principal.', 'Use this angle as the main image to review and deliver it.')
    : state === 'DELIVERED'
    ? t('La imagen aprobada está en la carpeta de salida.', 'The approved image is in the output folder.')
    : reviewing ? t('Compara encaje, silueta y cola antes de entregar.', 'Compare lace, silhouette, and train before delivering.')
      : selectedJob?.result ? '' : t('Los controles aparecerán al cargar un resultado.');
  $('review-hint').hidden = !$('review-hint').textContent;
  $('generator-hint').textContent = BROWSER.has(generator)
    ? t(`Deja DBLA y la pestaña de ${site(generator)} abiertas durante la generación.`,
        `Keep DBLA and the ${site(generator)} tab open during generation.`)
    : generator === 'manual'
    ? t('Prepara el prompt y las fotos. Después elige el archivo generado.', 'Prepare the prompt and photos, then choose the generated file.')
    : generator ? t('El motor recibe el prompt y las fotos del vestido.', 'The engine receives the prompt and dress photos.') : '';
  $('generator').disabled = busy || !generator;
  $('btn-approve').disabled = busy || inSeries || !(reviewing || (state === 'APPROVED' && selectedJob.result));
  $('btn-approve').textContent = t(state === 'APPROVED' ? 'Reintentar entrega' : 'Aprobar y entregar');
  $('btn-reject').disabled = busy || !reviewing;
  $('catalog-supervise').disabled = busy || inSeries || !selectedJob?.result;
  $('pick-skin').disabled = busy || !reviewing;
  $('btn-rescan').disabled = busy;
  $('job-filter').disabled = busy;
  for (const button of $('asks').querySelectorAll('button')) button.disabled = busy;

  // Botón de reset: mostrar cuando el set ya fue procesado o tiene una serie activa/pendiente
  const resettable = Boolean(selectedJob) && (selectedJob.state !== 'NEW' || Boolean(catalogSeries?.total));
  $('btn-reset-set').hidden = !resettable;
  $('btn-reset-set').disabled = busy;
  $('reset-hint').hidden = !resettable || busy;

  // Botón "Usar esta foto como referencia del set": mostrar solo si hay archivo seleccionado
  const visualInput = $('visual-reference');
  const hasVisualFile = Boolean(visualInput && visualInput.files && visualInput.files[0]);
  $('btn-set-visual-reference').hidden = !hasVisualFile || busy;

  // Mostrar/ocultar botón quitar referencia según si hay una guardada
  const hasSavedVisual = Boolean(selectedJob?.visual_reference);
  $('btn-clear-visual-reference').hidden = !hasSavedVisual || busy;

  updateDressSummary();
}

// Hidden this release: the lock-sheet editor has no backend (no save API).
function updatePreparationPanel() {
  $('preparation-panel').hidden = true;
}

function collectLocksheetData() {
  const data = {};
  for (const input of $('locksheet-grid').querySelectorAll('input[data-field]')) {
    data[input.dataset.field] = input.value;
  }
  return data;
}

function renderViewThumbnails(job) {
  const container = $('view-thumbnails');
  container.replaceChildren();
  container.setAttribute('role', 'radiogroup');
  container.setAttribute('aria-label', t('Vista principal', 'Primary view'));
  
  const references = job.references || [];
  if (references.length === 0) {
    container.innerHTML = '<p class="hint">Sin referencias disponibles</p>';
    return;
  }
  
  references.forEach((ref, index) => {
    const label = document.createElement('label');
    label.className = 'view-thumb';
    label.title = ref.split(/[\\/]/).at(-1);
    
    const radio = document.createElement('input');
    radio.type = 'radio';
    radio.name = 'primary-view';
    radio.value = index;
    radio.dataset.index = index;
    radio.checked = index === (job.primary_index ?? 0);
    radio.addEventListener('change', () => operate(async () => {
      const response = await api().choose_catalog_angle(current, index);
      if (!response.error) {
        await select(current);
      } else {
        feedback(response.error);
      }
    }));
    
    const img = document.createElement('img');
    img.alt = '';
    // Cargar thumbnail
    const token = JSON.stringify([job.key, index, ref]);
    if (!angleThumbnails.has(token)) {
      angleThumbnails.set(token, api().preview_catalog_angle(job.key, index, true));
    }
    angleThumbnails.get(token).then((src) => {
      if (src) img.src = src;
      else angleThumbnails.delete(token);
    }).catch(() => angleThumbnails.delete(token));
    
    label.append(radio, img);
    container.append(label);
  });
  
  // Actualizar hint
  const hasSelection = container.querySelector('input[type="radio"]:checked');
  $('view-select-hint').hidden = Boolean(hasSelection);
}

function updatePrepStatus() {
  const job = selectedJob;
  if (!job) return;
  
  const hasLocksheet = $('locksheet-grid').querySelector('input[data-field]');
  const hasViewSelection = $('view-thumbnails').querySelector('input[type="radio"]:checked');
  
  const checks = [
    { field: 'locksheet', complete: hasLocksheet && Array.from(hasLocksheet.querySelectorAll('input[data-field]')).some(i => i.value.trim()) },
    { field: 'view', complete: hasViewSelection },
  ];
  
  for (const check of checks) {
    const el = $('prep-status').querySelector(`.prep-check[data-field="${check.field}"]`);
    if (el) {
      el.setAttribute('data-complete', String(check.complete));
      el.querySelector('span').textContent = check.complete ? '✓' : '○';
    }
  }
}

function checkPreparationComplete() {
  const job = selectedJob;
  if (!job) return false;
  const hasLocksheet = $('locksheet-grid').querySelector('input[data-field]');
  const hasViewSelection = $('view-thumbnails').querySelector('input[type="radio"]:checked');
  return hasLocksheet && Array.from(hasLocksheet.querySelectorAll('input[data-field]')).some(i => i.value.trim()) && hasViewSelection;
}

async function operate(action) {
  if (busy) return;
  busy = true;
  try {
    updateActions();
    await action();
  } catch (error) {
    feedback(error.message || String(error));
  } finally {
    busy = false;
    updateActions();
  }
}

async function refresh(key = current) {
  jobs = await api().list_jobs();
  drawCounters();
  const visible = visibleJobs();
  await select(visible.some((job) => job.key === key) ? key : visible[0]?.key);
}

function drawRail() {
  const rail = $('rail');
  railThumbnailObserver.disconnect();
  const focusedKey = rail.contains(document.activeElement) ? document.activeElement.dataset.key : null;
  const visible = visibleJobs();
  rail.replaceChildren(...visible.map((job) => {
    const [cls, label] = BADGE[job.state] || BADGE.NEW;
    const row = document.createElement('div');
    row.className = 'queue-row';
    row.setAttribute('role', 'listitem');
    const button = document.createElement('button');
    button.className = 'thumb';
    button.dataset.key = job.key;
    button.setAttribute('aria-current', String(job.key === current));
    button.title = job.warnings.length ? job.warnings.join('\n') : job.key;
    // Built with DOM methods, not innerHTML: the key and the path are filenames from a
    // synced Drive folder, so they are untrusted input, and this page holds a handle
    // to the Python API.
    const image = document.createElement('img');
    image.alt = '';
    const badge = document.createElement('span');
    badge.className = 'badge ' + cls;
    badge.textContent = t(label);
    const description = document.createElement('span');
    const name = document.createElement('span');
    name.className = 'thumb-name';
    const segments = job.key.split('/');
    name.textContent = segments.pop();
    description.append(name);
    if (segments.length) {
      const context = document.createElement('small');
      context.className = 'thumb-set';
      context.textContent = segments.join(' / ');
      description.append(context);
    }
    description.append(badge);
    button.append(image, description);
    button.onclick = () => operate(() => select(job.key));
    row.append(button);
    return row;
  }));
  for (const button of rail.querySelectorAll('.thumb')) railThumbnailObserver.observe(button);
  if (focusedKey) {
    [...rail.querySelectorAll('.thumb')].find((button) => button.dataset.key === focusedKey)?.focus();
  }
  drawCounters(visible.length);
}

function drawCounters(visible = visibleJobs().length) {
  const review = jobs.filter((job) => job.state === 'NEEDS_REVIEW').length;
  $('counters').textContent = visible === jobs.length
    ? t(`${visible} ${visible === 1 ? 'trabajo' : 'trabajos'} · ${review} por revisar`,
        `${visible} ${visible === 1 ? 'job' : 'jobs'} · ${review} to review`)
    : t(`${visible} de ${jobs.length} trabajos`, `${visible} of ${jobs.length} jobs`);
}

async function select(key) {
  const sameDress = current === key;
  const previousResult = selectedJob?.result_path;
  current = key;
  setPicking(false);
  let job = null;
  if (key) {
    try {
      job = await api().open_job(key);
    } catch (error) {
      feedback(t('No se pudo abrir el trabajo: ') + String(error));
      job = null;
    }
  }
  const needsChecks = job?.result && checkable.has(job.state) &&
    (job.state !== 'NEEDS_REVIEW' || !job.report);
  let checkError = '';
  if (needsChecks) {
    const report = await api().run_checks(key);
    checkError = report.error || '';
    job = await api().open_job(key);
    jobs = await api().list_jobs();
    drawCounters();
  }
  const parts = key?.split('/') || [];
  $('set-name').textContent = parts.pop() || t('Mesa de revisión');
  $('set-context').textContent = parts.join(' / ');
  $('set-context').hidden = !parts.length;
  const [stateClass, stateLabel] = BADGE[job?.state] || BADGE.NEW;
  $('job-state').className = 'badge ' + stateClass;
  $('job-state').textContent = t(stateLabel);
  $('job-state').hidden = !job;
  catalogAngle = job?.primary_index ?? 0;
  const safeCall = (promise, fallback) => Promise.resolve(promise).catch((error) => {
    console.error('select preview/series failed:', error);
    return fallback;
  });
  const [original, result, background, libraryImage, series] = await Promise.all([
    job ? safeCall(api().preview_catalog_angle(key, catalogAngle, false), '') : '',
    job?.result ? safeCall(api().preview(key, 'result'), '') : '',
    job?.background ? safeCall(api().preview_catalog_background(key), '') : '',
    job?.saved_reference ? safeCall(api().preview_catalog_library(key, true), '') : '',
    job ? safeCall(api().catalog_series(key), {}) : {},
  ]);
  selectedJob = job && { ...job, result, result_path: job.result };
  // Mostrar referencia visual guardada para este set
  const savedVisualRef = $('visual-reference-saved');
  const savedVisualName = $('visual-reference-saved-name');
  if (job?.visual_reference) {
    savedVisualRef.hidden = false;
    savedVisualName.textContent = job.visual_reference;
  } else {
    savedVisualRef.hidden = true;
    savedVisualName.textContent = '';
  }
  if (!sameDress || job?.result !== previousResult) {
    for (const input of $('dress-review-list').querySelectorAll('input')) input.checked = false;
  }
  catalogSeries = series;
  previewedSeriesAngle = null;
  if (!sameDress) $('catalog-auto-send').checked = true;
  showDressReview(sameDress && reviewingDress);
  const watchedDownload = chatgptDownloads.get(downloadSlot('catalog'));
  if (series.download_folder && watchedDownload?.path !== series.download_folder) {
    chatgptDownloads.set(downloadSlot('catalog', key), { key, path: series.download_folder, apiMode: 'series', engine: series.engine });
  }
  renderCatalogSeries();
  $('stage').hidden = !job;
  $('viewer-tools').hidden = !job;
  $('workspace-empty').hidden = Boolean(job);
  $('result-empty').hidden = Boolean(result);
  $('empty-title').textContent = t(jobs.length ? 'No hay coincidencias' : 'La bandeja está vacía');
  $('empty-detail').textContent = jobs.length
    ? t('Cambia el filtro o el texto de búsqueda para ver otros trabajos.', 'Change the filter or search text to see other jobs.')
    : t('Añade las fotos a la carpeta DBLA-Studio y pulsa Reescanear.', 'Add photos to the DBLA-Studio folder and click Rescan.');
  for (const [id, src] of [['img-original', original], ['img-result', result]]) {
    if (src) $(id).src = src;
    else $(id).removeAttribute('src');
  }
  drawCatalogAngles(job);
  showCatalogBackground(job?.background, background);
  $('catalog-library').hidden = !job?.saved_reference;
  $('catalog-library-label').textContent = t('Usar referencia guardada para detalles', 'Use saved reference for dress details');
  $('catalog-library-name').textContent = job?.saved_reference || '';
  $('use-catalog-library').checked = Boolean(job?.use_saved_reference);
  if (libraryImage) $('catalog-library-image').src = libraryImage;
  else $('catalog-library-image').removeAttribute('src');
  $('catalog-library-image').hidden = !libraryImage;
  drawAsks(job);
  drawRail();
  resetZoom();
  $('measures').replaceChildren();
  if (job?.report) drawMeasures(job.report);
  const previewError = job && (!original || (job.result && !result))
    ? t('No se pudo mostrar una de las imágenes.', 'One of the images could not be displayed.') : '';
  feedback(previewError || checkError || job?.ask_for || job?.reasons.join(' · ') ||
    job?.warnings.join(' · ') || '');
  updatePreparationPanel();
  updateActions();
  updateCleanupActions();
  updateQualityActions();
  updateQueueActions();
  updateTemplatesActions();
}

function updateCatalogAngleSelection(job) {
  const filename = job?.references[catalogAngle]?.split(/[\\/]/).at(-1);
  const caption = job?.references.length > 1 ? `${t('Original')} · ${filename}` : t('Original');
  $('catalog-original-caption').textContent = caption;
  $('catalog-original-caption').title = caption;
  const resultIndex = job?.result_angle;
  const resultName = Number.isInteger(resultIndex) ? job.references[resultIndex]?.split(/[\\/]/).at(-1) : '';
  const resultCaption = resultName ? t('Resultado', 'Result') + ' · ' + resultName : t('Resultado', 'Result');
  $('catalog-result-caption').textContent = resultCaption;
  $('catalog-result-caption').title = resultCaption;
  [...$('catalog-angle-list').children].forEach((button, index) => {
    const primary = index === catalogAngle;
    button.setAttribute('aria-pressed', String(primary));
    button.querySelector('strong').textContent = primary
      ? t('Principal', 'Primary') : t(`Ángulo ${index + 1}`, `Angle ${index + 1}`);
  });
}

function updateCatalogSeriesActions(canGenerate) {
  $('catalog-series').hidden = !(selectedJob?.references.length > 1);
  const pending = catalogSeries.waiting || chatgptDownloads.get(downloadSlot('catalog'))?.key === current;
  $('catalog-series-start').disabled = busy || pending || !(canGenerate || selectedJob?.result);
  $('catalog-series-restart').disabled = busy || pending || !canGenerate;
  $('catalog-auto-label').hidden = !BROWSER.has(catalogSeries.waiting ? catalogSeries.engine : generator);
  $('catalog-auto-text').textContent = t('Enviar automáticamente cada ángulo de la serie a la IA',
    'Automatically send each angle in the series to the AI');
  $('catalog-auto-send').disabled = busy || Boolean(catalogSeries.waiting);
  if (catalogSeries.waiting) $('catalog-auto-send').checked = automaticSeries.has(catalogSeries.folder);
  $('series-review-actions').hidden = previewedSeriesAngle === null;
  $('catalog-series-regenerate-angle').disabled = busy || pending;
  $('catalog-series-main').disabled = busy || pending;
  $('catalog-series-return').disabled = busy;
  for (const action of ['confirm', 'next', 'import', 'cancel', 'open-folder', 'recover']) {
    $(`catalog-series-${action}`).disabled = busy;
  }
}

function renderCatalogSeries() {
  const series = catalogSeries;
  $('catalog-series-title').textContent = t('Serie de ángulos', 'Angle series');
  const hasResult = Boolean(selectedJob?.result);
  $('catalog-series-start').textContent = hasResult
    ? t('Usar resultado actual y continuar', 'Use current result and continue')
    : series.total ? t('Nueva serie', 'New series') : t('Generar todos los ángulos', 'Generate all angles');
  $('catalog-series-restart').textContent = series.total
    ? t('Regenerar toda la serie', 'Regenerate entire series')
    : t('Generar otra toma base', 'Generate a new anchor');
  $('catalog-series-restart').hidden = !hasResult && !series.total;
  $('catalog-series-confirm').textContent = t('Usar primera imagen y continuar', 'Use first image and continue');
  $('catalog-series-next').textContent = t('Continuar serie', 'Continue series');
  $('catalog-series-main').textContent = t('Usar como principal', 'Use as main image');
  $('catalog-series-return').textContent = t('Volver a la principal', 'Back to main image');
  $('catalog-series-regenerate-angle').textContent = t('Regenerar este ángulo', 'Regenerate this angle');
  $('catalog-series-import').textContent = t('Elegir resultado del ángulo', 'Choose angle result');
  $('catalog-series-confirm').hidden = !series.needs_anchor_confirmation;
  $('catalog-series-import').hidden = !series.waiting;
  const recovery = $('catalog-recovery');
  recovery.hidden = !series.waiting || series.engine !== 'chatgpt_web';
  if (recovery.dataset.folder !== series.download_folder) {
    recovery.dataset.folder = series.download_folder || '';
    recovery.open = false;
    $('catalog-chat-url').value = '';
    $('catalog-recover-auto').checked = automaticSeries.has(series.folder);
  }
  $('catalog-recovery-label').textContent = t('Recuperar imagen con enlace de ChatGPT', 'Recover image from ChatGPT link');
  $('catalog-recover-auto-label').textContent = t('Enviar automáticamente los ángulos restantes', 'Automatically send remaining angles');
  $('catalog-series-recover').textContent = t('Recuperar sin regenerar', 'Recover without regenerating');
  $('catalog-series-cancel').textContent = t('Cancelar ángulo pendiente', 'Cancel pending angle');
  $('catalog-series-cancel').hidden = !series.waiting;
  $('catalog-series-open-folder').textContent = t('Abrir carpeta de resultados', 'Open results folder');
  $('catalog-series-next').hidden = !series.total || series.waiting ||
    series.needs_anchor_confirmation || series.results.length === series.total;
  const completed = series.results?.length || 0;
  $('catalog-series-status').textContent = series.total
    ? t(`${completed} de ${series.total} imágenes`, `${completed} of ${series.total} images`)
    : hasResult
      ? t('El resultado que ves será la primera toma. DBLA generará los otros ángulos.',
        'The result shown will be the first shot. DBLA will generate the other angles.')
      : t('Una foto por ángulo con la misma modelo y el mismo lugar.',
        'One image per angle with the same model and location.');
  if (series.needs_anchor_confirmation) {
    $('catalog-series-status').textContent += t(' · Revisa la primera toma.', ' · Review the first shot.');
  }
  if (series.waiting) {
    const angle = series.angles[series.pending_index ?? completed];
    $('catalog-series-status').textContent += t(` · Esperando ${angle}`, ` · Waiting for ${angle}`);
  }
  $('catalog-series-folder').textContent = completed ? series.results_folder : '';
  $('catalog-series-folder').hidden = !completed;
  $('catalog-series-open-folder').hidden = !completed;
  const list = $('catalog-series-results');
  list.replaceChildren();
  for (const [index, filename] of (series.angles || []).entries()) {
    if (index >= completed) break;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button compact';
    button.textContent = index === 0 ? t(`Base · ${filename}`, `Anchor · ${filename}`) : filename;
    button.setAttribute('aria-pressed', String(index === previewedSeriesAngle));
    button.onclick = () => operate(() => showSeriesPair(current, index));
    list.append(button);
  }
}

async function showSeriesPair(key, index) {
  const filename = catalogSeries.angles[index];
  const originalIndex = selectedJob.references.findIndex(path => path.split(/[\\/]/).at(-1) === filename);
  const [original, result, changed] = await Promise.all([
    api().preview_catalog_angle(key, originalIndex, false),
    api().preview_catalog_series_angle(key, index),
    api().catalog_series_framing_changed(key, index),
  ]);
  if (current !== key) return;
  if (!original || !result) throw new Error(t('No se pudo mostrar el par de imágenes.', 'Unable to display the image pair.'));
  previewedSeriesAngle = index;
  seriesFramingChanged = changed;
  setPicking(false);
  $('img-original').src = original;
  $('img-result').src = result;
  $('result-empty').hidden = true;
  for (const [id, label] of [['catalog-original-caption', t('Original')], ['catalog-result-caption', t('Serie', 'Series')]]) {
    $(id).textContent = $(id).title = `${label} · ${index + 1}/${catalogSeries.total} · ${filename}`;
  }
  showDressReview(true);
  renderCatalogSeries();
  updateActions();
}

$('catalog-series-return').onclick = () => operate(() => select(current));
$('catalog-series-main').onclick = () => operate(async () => {
  const response = await api().use_series_as_main(current, previewedSeriesAngle);
  if (response.error) return feedback(response.error);
  await refresh(current);
});

async function applyCatalogSeries(key, result) {
  while (current === key && !result.cancelled) {
    if (result.series) {
      catalogSeries = result.series;
      renderCatalogSeries();
    }
    if (result.error) { feedback(result.error); return; }
    if (Number.isInteger(result.saved_index)) await showSeriesPair(key, result.saved_index);
    if (result.replaced) {
      feedback(t('Se guardó una nueva versión de este ángulo.', 'A new version of this angle was saved.'));
      return;
    }
    if (result.staged_in) {
      feedback(BROWSER.has(catalogSeries.engine)
        ? await chatgptInstructions(result.staged_in, 'catalog', key, 'series', catalogSeries.engine,
            automaticSeries.has(catalogSeries.folder) && catalogSeries.pending_index === catalogSeries.results.length)
        : t(`Ángulo preparado en ${result.staged_in}.`, `Angle prepared in ${result.staged_in}.`));
      return;
    }
    if (catalogSeries.results.length === catalogSeries.total) automaticSeries.delete(catalogSeries.folder);
    if (catalogSeries.needs_anchor_confirmation || catalogSeries.waiting ||
        catalogSeries.results.length === catalogSeries.total) {
      feedback(catalogSeries.needs_anchor_confirmation
        ? t('Abre la primera toma y confirma la modelo y el fondo para continuar.',
          'Open the first shot and confirm the model and background to continue.')
        : t('Resultados guardados en la carpeta de la serie.', 'Results saved in the series folder.'));
      return;
    }
    result = await api().next_catalog_series_angle(key);
  }
}

$('catalog-series-recover').onclick = () => operate(async () => {
  const pending = chatgptDownloads.get(downloadSlot('catalog'));
  if (!pending || pending.apiMode !== 'series' || pending.preparing) return;
  const auto = $('catalog-recover-auto').checked;
  const result = await api().recover_catalog_chat(current, $('catalog-chat-url').value);
  if (result.error) return feedback(result.error);
  pending.automatic = true;
  pending.autoSend = auto;
  pending.recoveryDeadline = Date.now() + 125000;
  if (auto) automaticSeries.add(catalogSeries.folder);
  else automaticSeries.delete(catalogSeries.folder);
  updateDownloadFolder('catalog');
  feedback(t('Comprobando el pedido y la imagen de ChatGPT…', 'Checking the ChatGPT request and image…'));
});

$('catalog-series-cancel').onclick = () => operate(async () => {
  const result = await api().cancel_catalog_series_pending(current);
  if (result.error) { feedback(result.error); return; }
  if (chatgptDownloads.get(downloadSlot('catalog'))?.apiMode === 'series') chatgptDownloads.delete(downloadSlot('catalog'));
  catalogSeries = result.series;
  automaticSeries.delete(catalogSeries.folder);
  renderCatalogSeries();
  feedback(t('Ángulo pendiente cancelado. Se conservaron los resultados guardados.',
    'Pending angle canceled. Saved results were kept.'));
});
$('catalog-series-open-folder').onclick = () => operate(async () => {
  const result = await api().open_catalog_series_results(current);
  if (result.error) feedback(result.error);
});
$('catalog-series-regenerate-angle').onclick = () => operate(async () => {
  feedback(t('Regenerando el ángulo…', 'Regenerating the angle…'));
  await applyCatalogSeries(current, await api().regenerate_catalog_series_angle(current, previewedSeriesAngle, generator));
});

for (const [action, method] of [['start', 'start_catalog_series'], ['restart', 'start_catalog_series'],
  ['confirm', 'confirm_catalog_series_anchor'],
  ['next', 'next_catalog_series_angle'], ['import', 'choose_catalog_series_image']]) {
  $(`catalog-series-${action}`).onclick = () => operate(async () => {
    const key = current;
    feedback(t('Preparando la serie…', 'Preparing the series…'));
    const starting = action === 'start' || action === 'restart';
    const autoSend = $('catalog-auto-send').checked;
    const response = starting ? await api()[method](key, generator, action === 'start', true) : await api()[method](key);
    if (response.cancelled) return;
    if (!response.error) chatgptDownloads.delete(downloadSlot('catalog'));
    if (response.series && action !== 'import') {
      const folder = response.series.folder;
      if (starting && previewedSeriesAngle !== null) await select(key);
      if (autoSend && BROWSER.has(response.series.engine)) automaticSeries.add(folder);
      else automaticSeries.delete(folder);
    }
    await applyCatalogSeries(key, response);
  });
}

function drawCatalogAngles(job) {
  const panel = $('catalog-angles');
  const list = $('catalog-angle-list');
  panel.hidden = !job || !job.references.length;
  list.replaceChildren();
  if (!panel.hidden) {
    const count = job.references.length;
    $('catalog-angles-title').textContent = t(`Fotos originales · ${count}`, `Original photos · ${count}`);
    list.append(...job.references.map((path, index) => {
      const filename = path.split(/[\\/]/).at(-1);
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'button catalog-angle';
      button.title = filename;
      const thumb = document.createElement('img');
      thumb.alt = '';
      const description = document.createElement('span');
      const label = document.createElement('strong');
      const name = document.createElement('small');
      name.textContent = filename;
      description.append(label, name);
      button.append(thumb, description);
      const token = JSON.stringify([job.key, index, path]);
      if (!angleThumbnails.has(token)) angleThumbnails.set(token, api().preview_catalog_angle(job.key, index, true));
      angleThumbnails.get(token).then((src) => {
        if (src) thumb.src = src;
        else angleThumbnails.delete(token);
      }).catch(() => angleThumbnails.delete(token));
      button.onclick = () => operate(async () => {
        const selected = await api().choose_catalog_angle(job.key, index);
        if (selected.error) { feedback(selected.error); return; }
        await select(job.key);
      });
      return button;
    }));
  }
  updateCatalogAngleSelection(job);
}

function showCatalogBackground(name, preview) {
  $('catalog-background').hidden = !selectedJob;
  $('catalog-background-label').textContent = t('Foto de ambiente (opcional)', 'Background photo (optional)');
  $('catalog-background-picked').hidden = !name;
  $('catalog-background-name').textContent = name || '';
  if (preview) $('catalog-background-image').src = preview;
  else $('catalog-background-image').removeAttribute('src');
  $('catalog-background-image').hidden = !preview;
  $('choose-catalog-background').textContent = name
    ? t('Cambiar foto', 'Change photo') : t('Elegir foto', 'Choose photo');
  $('clear-catalog-background').textContent = t('Quitar', 'Remove');
  $('clear-catalog-background').hidden = !name;
}

$('catalog-edit-details').onclick = () => operate(async () => {
  const preparation = await api().catalog_preparation(current, catalogAngle);
  if (preparation.error) { feedback(preparation.error); return; }
  const form = $('catalog-details-form');
  for (const [field, value] of Object.entries(preparation.fields)) form.elements.namedItem(field).value = value;
  $('catalog-details-feedback').textContent = '';
  $('catalog-details-dialog').showModal();
});
$('catalog-cancel-details').onclick = () => $('catalog-details-dialog').close();
$('catalog-details-form').onsubmit = (event) => {
  event.preventDefault();
  const fields = Object.fromEntries(new FormData(event.currentTarget));
  void operate(async () => {
    const result = await api().save_catalog_dress_details(current, fields);
    if (result.error) { $('catalog-details-feedback').textContent = result.error; return; }
    $('catalog-details-dialog').close();
    feedback(t('Ficha guardada.', 'Dress details saved.'));
  });
};

$('catalog-clean-photo').onclick = () => operate(async () => {
  feedback(t('Preparando vista previa de limpieza…', 'Preparing cleanup preview…'));
  const result = await api().preview_catalog_cleanup(current, catalogAngle);
  if (result.error) { feedback(result.error); return; }
  $('catalog-clean-original').src = result.original;
  $('catalog-clean-preview').src = result.cleaned;
  $('catalog-clean-feedback').textContent = '';
  $('catalog-clean-dialog').showModal();
  feedback('');
});

$('catalog-apply-cleanup').onclick = () => operate(async () => {
  const result = await api().set_catalog_cleanup(current, catalogAngle, true);
  if (result.error) { $('catalog-clean-feedback').textContent = result.error; return; }
  selectedJob.cleanup_active = result.cleaned;
  $('catalog-clean-dialog').close();
  feedback(t('Limpieza aplicada a esta foto.', 'Cleanup applied to this photo.'));
});

$('catalog-use-original').onclick = () => operate(async () => {
  const result = await api().set_catalog_cleanup(current, catalogAngle, false);
  if (result.error) { feedback(result.error); return; }
  selectedJob.cleanup_active = result.cleaned;
  feedback(t('Se usará la foto original.', 'The original photo will be used.'));
});

$('catalog-shot').onchange = (event) => {
  const shot = event.currentTarget.value;
  void operate(async () => {
    const result = await api().save_catalog_shot(current, catalogAngle, shot);
    if (result.error) { feedback(result.error); return; }
    selectedJob.shot = shot;
    feedback(t('Encuadre guardado para esta foto.', 'Framing saved for this photo.'));
  });
};

$('choose-catalog-background').onclick = () => operate(async () => {
  const response = await api().choose_catalog_background(current);
  if (response.error) feedback(response.error);
  else if (!response.cancelled) showCatalogBackground(response.name, response.preview);
});
$('clear-catalog-background').onclick = () => operate(async () => {
  await api().clear_catalog_background(current);
  showCatalogBackground('', '');
});
$('use-catalog-library').onchange = () => operate(async () => {
  const use = $('use-catalog-library').checked;
  const response = await api().choose_catalog_library(current, use);
  if (response.error) {
    $('use-catalog-library').checked = !use;
    feedback(response.error);
    return;
  }
  await select(current);
});

function drawAsks(job) {
  const asks = $('asks');
  asks.replaceChildren();
  asks.hidden = !job?.crop_choice.length || ['APPROVED', 'DELIVERED'].includes(job.state);
  if (asks.hidden) return;
  const label = document.createElement('p');
  label.textContent = job.references.length > 1
    ? t('¿La foto principal corta el vestido?', 'Does the primary photo crop the dress?')
    : t('¿El encuadre corta el vestido?');
  asks.append(label);
  for (const [choice, text] of [
    ['not_cut', 'El vestido está entero'],
    ['same_crop', 'Conservar el recorte'],
    ['needs_photo', 'Pedir otra foto'],
  ]) {
    const button = document.createElement('button');
    button.className = 'button';
    button.textContent = t(text);
    button.onclick = () => operate(async () => {
      const result = await api().choose_crop(job.key, choice);
      if (result.error) feedback(result.error);
      else {
        await refresh(job.key);
        if (result.ask_for) feedback(result.ask_for);
      }
    });
    asks.append(button);
  }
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
  const labels = {
    'real-like': 'Textura natural', 'too smooth': 'Demasiado lisa',
    'not measurable': 'No medible', clean: 'Sin halo detectado', 'ghost found': 'Halo detectado',
  };
  $('measures').replaceChildren(...[
    ['Textura de piel', skin, cls, skin.anchored_on === 'face' ? 'Marca una zona para evaluarla' : ''],
    ['Marca de agua', water, waterCls, ''],
  ].map(([title, measurement, style, guidance]) => {
    const row = document.createElement('div');
    const description = document.createElement('span');
    const heading = document.createElement('strong');
    const verdict = document.createElement('small');
    const value = document.createElement('b');
    row.className = 'measure';
    heading.textContent = t(title);
    verdict.textContent = t(guidance || labels[measurement.verdict] || 'Sin evaluar');
    value.className = style;
    value.textContent = measurement.value === null ? '—' : measurement.value.toFixed(1);
    description.append(heading, verdict);
    row.append(description, value);
    return row;
  }));
}

/* ---- shared zoom and pan: both panes move together, because lace is compared ---- */
function applyZoom() {
  for (const id of ['img-original', 'img-result']) {
    const image = $(id);
    const scale = view.mode === '1:1' && image.clientWidth
      ? image.naturalWidth / image.clientWidth : view.scale;
    image.style.transform = `translate(${view.x}px, ${view.y}px) scale(${scale})`;
  }
  $('zoom-fit').setAttribute('aria-pressed', String(view.mode === 'fit'));
  $('zoom-1to1').setAttribute('aria-pressed', String(view.mode === '1:1'));
}
function resetZoom() { Object.assign(view, { scale: 1, x: 0, y: 0, mode: 'fit' }); applyZoom(); }

$('zoom-fit').onclick = resetZoom;
$('zoom-1to1').onclick = () => {
  const img = $('img-original');
  if (!img.clientWidth) return;
  view.scale = img.naturalWidth / img.clientWidth;
  view.mode = '1:1';
  applyZoom();
};

function zoomBy(factor) {
  view.scale = Math.min(12, Math.max(1, view.scale * factor));
  view.mode = 'libre';
  applyZoom();
}
$('zoom-in').onclick = () => zoomBy(1.25);
$('zoom-out').onclick = () => zoomBy(0.8);
$('stage').addEventListener('wheel', (event) => {
  if (picking) return;
  event.preventDefault();
  zoomBy(event.deltaY < 0 ? 1.12 : 0.89);
}, { passive: false });
addEventListener('resize', () => { if (view.mode === '1:1') applyZoom(); });

let dragging = null;
$('stage').addEventListener('pointerdown', (event) => {
  if (picking || event.button !== 0 || !event.target.closest('.image-space')) return;
  dragging = { x: event.clientX - view.x, y: event.clientY - view.y };
  $('stage').classList.add('panning');
});
addEventListener('pointerup', () => { dragging = null; $('stage').classList.remove('panning'); });
addEventListener('pointercancel', () => { dragging = null; $('stage').classList.remove('panning'); });
addEventListener('pointermove', (event) => {
  if (!dragging) return;
  view.x = event.clientX - dragging.x;
  view.y = event.clientY - dragging.y;
  applyZoom();
});

/* ---- deciding ---- */
/* Preparing a generation builds the instruction in Python — the fail conditions and
   the garment lock are not retyped here, and cannot be forgotten. */
$('btn-generate').onclick = () => {
  const key = current;
  if (!key) {
    feedback(t('Selecciona primero un vestido de la lista.', 'Please select a dress from the list first.'));
    return;
  }
  operate(async () => {
    chatgptDownloads.delete(downloadSlot('catalog'));
    feedback(t(stagesFiles(generator) ? 'Preparando archivos…' : 'Generando imagen…'));
    const extraInstructions = $('extra-instructions').value.trim();
    
    // Leer foto de modelo de referencia si existe
    const modelFileInput = $('model-reference');
    let modelReferenceBase64 = null;
    if (modelFileInput && modelFileInput.files && modelFileInput.files[0]) {
      const file = modelFileInput.files[0];
      modelReferenceBase64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
      });
    }

    // Leer foto de referencia visual si existe (solo se envía si es nueva para este set)
    const visualFileInput = $('visual-reference');
    let visualReferenceBase64 = null;
    if (visualFileInput && visualFileInput.files && visualFileInput.files[0]) {
      const file = visualFileInput.files[0];
      visualReferenceBase64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
      });
    }

    const result = await api().generate(key, null, generator, extraInstructions, modelReferenceBase64, visualReferenceBase64);
    if (result.error) { feedback(result.error); return; }
    if (result.image) await refresh(key);
    else if (BROWSER.has(generator)) feedback(await chatgptInstructions(result.staged_in, 'catalog', key, 'catalog', generator));
    else feedback(t(`Archivos preparados en ${result.staged_in}. Cuando tengas la imagen, pulsa Elegir archivo de resultado.`,
      `Files prepared in ${result.staged_in}. When the image is ready, click Choose result file.`));
  });
};

$('btn-import').onclick = () => operate(async () => {
  const key = current;
  const result = await api().choose_result(key);
  if (result.error) feedback(result.error);
  else if (!result.cancelled) {
    chatgptDownloads.delete(downloadSlot('catalog'));
    await refresh(key);
    feedback(t(`Archivo importado: ${result.filename}`, `Imported file: ${result.filename}`));
  }
});

$('btn-reset-set').onclick = () => operate(async () => {
  const key = current;
  if (!confirm(t('¿Resetear este set? Todas las generaciones y el historial se borrarán y quedará como nuevo.',
                 'Reset this set? All generations and history will be deleted and it will be like new.'))) return;
  const result = await api().reset_catalog_set(key);
  if (result.error) { feedback(result.error); return; }
  feedback(t('Set reseteado. Puede volver a generar.', 'Set reset. You can generate again.'));
  await refresh(key);
});

$('btn-set-visual-reference').onclick = () => operate(async () => {
  const key = current;
  const fileInput = $('visual-reference');
  if (!fileInput || !fileInput.files || !fileInput.files[0]) {
    feedback(t('Selecciona una foto primero.', 'Select a photo first.'));
    return;
  }
  const reader = new FileReader();
  reader.onload = async () => {
    const base64 = reader.result.split(',')[1];
    const result = await api().set_catalog_visual_reference(key, base64);
    if (result.error) { feedback(result.error); return; }
    feedback(t('Referencia visual guardada para este set.', 'Visual reference saved for this set.'));
    await refresh(key);
  };
  reader.onerror = () => feedback(t('No se pudo leer la foto.', 'Could not read the photo.'));
  reader.readAsDataURL(fileInput.files[0]);
});

$('btn-clear-visual-reference').onclick = () => operate(async () => {
  const key = current;
  const result = await api().set_catalog_visual_reference(key, null);
  if (result.error) { feedback(result.error); return; }
  feedback(t('Referencia visual eliminada.', 'Visual reference removed.'));
  await refresh(key);
});

function studioStatus(state, message) {
  $('studio-status').dataset.state = state;
  $('env-text').textContent = message;
}

async function scanCatalog() {
  const loading = t('Buscando fotos del vestido…', 'Looking for dress photos…');
  studioStatus('loading', loading);
  $('retry-catalog-scan').hidden = true;
  $('empty-title').textContent = loading;
  $('empty-detail').textContent = t('Las carpetas sincronizadas pueden tardar un poco.', 'Synced folders can take a little longer.');
  $('catalog-scan-progress').hidden = false;
  feedback(current ? loading : '');
  let scanError = '';
  try {
    const result = await api().rescan();
    scanError = result?.error || '';
    if (!scanError) {
      angleThumbnails.clear();
      thumbnails.clear();
      await refresh();
    }
  } catch (error) {
    console.error('Could not refresh the catalog', error);
    scanError = 'scan_failed';
  } finally {
    $('catalog-scan-progress').hidden = true;
  }
  if (!scanError) {
    studioStatus('ready', t('Listo'));
    return;
  }
  const title = t('No se pudieron cargar las fotos', 'Could not load dress photos');
  const detail = scanError === 'inbox_unavailable' ? t(
    'Comprueba que la carpeta de entrada esté disponible o elige otra en Ajustes.',
    'Check that your input folder is available or choose another in Settings.',
  ) : t('Pulsa Volver a escanear para intentarlo otra vez.', 'Click Rescan to try again.');
  studioStatus('error', title);
  $('empty-title').textContent = title;
  $('empty-detail').textContent = detail;
  $('retry-catalog-scan').textContent = t('Volver a escanear', 'Rescan');
  $('retry-catalog-scan').hidden = false;
  if (current) feedback(detail);
}

for (const id of ['btn-rescan', 'retry-catalog-scan']) $(id).onclick = () => operate(scanCatalog);
$('job-filter').onchange = () => operate(() => refresh());
$('job-search').addEventListener('input', drawRail);
$('job-search').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') operate(() => refresh());
});

function setPicking(active) {
  picking = active;
  $('pick-skin').setAttribute('aria-pressed', String(active));
  $('stage').classList.toggle('picking', active);
  if (!active) $('skin-region').hidden = true;
  $('zoom-hint').textContent = active
    ? t('Dibuja un recuadro sobre la piel del resultado', 'Draw a box over skin in the result')
    : t('Arrastra para mover ambas imágenes');
}
$('pick-skin').onclick = () => setPicking(!picking);
addEventListener('keydown', (event) => { if (event.key === 'Escape' && picking) setPicking(false); });
$('img-result').addEventListener('pointerdown', (event) => {
  if (!picking || busy || event.button !== 0) return;
  const key = current;
  event.stopPropagation();
  const overlay = $('skin-region');
  const pane = overlay.parentElement.getBoundingClientRect();
  const box = $('img-result').getBoundingClientRect();
  const start = { x: event.clientX, y: event.clientY };
  const endPoint = (pointer) => ({
    x: Math.min(box.right, Math.max(box.left, pointer.clientX)),
    y: Math.min(box.bottom, Math.max(box.top, pointer.clientY)),
  });
  const controller = new AbortController();
  const options = { capture: true, signal: controller.signal };
  addEventListener('pointermove', (move) => {
    if (!picking || move.pointerId !== event.pointerId) return;
    const end = endPoint(move);
    overlay.hidden = false;
    overlay.style.left = `${Math.min(start.x, end.x) - pane.left}px`;
    overlay.style.top = `${Math.min(start.y, end.y) - pane.top}px`;
    overlay.style.width = `${Math.abs(end.x - start.x)}px`;
    overlay.style.height = `${Math.abs(end.y - start.y)}px`;
  }, options);
  addEventListener('pointercancel', () => {
    controller.abort();
    setPicking(false);
  }, options);
  addEventListener('pointerup', (up) => {
    if (up.pointerId !== event.pointerId) return;
    controller.abort();
    if (!picking) return;
    const end = endPoint(up);
    const region = [
      (Math.min(start.x, end.x) - box.left) / box.width,
      (Math.min(start.y, end.y) - box.top) / box.height,
      Math.abs(end.x - start.x) / box.width,
      Math.abs(end.y - start.y) / box.height,
    ];
    setPicking(false);
    if (region[2] > 0.01 && region[3] > 0.01 && key === current) {
      void operate(async () => drawMeasures(await api().run_checks(key, region)));
    }
  }, options);
}, true);

$('btn-approve').onclick = () => operate(async () => {
  const key = current;
  const result = await api().approve(key);
  await refresh(key);
  feedback(result.error || t(`Entregada en ${result.delivered}`, `Delivered to ${result.delivered}`));
});

let rejectingKey = null;
const rejectDialog = $('reject-dialog');
const confirmRejection = rejectDialog.querySelector('[value="confirm"]');
rejectDialog.addEventListener('change', () => {
  confirmRejection.disabled = !rejectDialog.querySelector('input:checked');
});
$('btn-reject').onclick = () => {
  rejectingKey = current;
  $('reject-dialog').returnValue = '';
  $('reject-dialog').showModal();
};
$('reject-dialog').addEventListener('close', () => {
  const dialog = $('reject-dialog');
  const checked = [...dialog.querySelectorAll('input:checked')];
  const reasons = checked.map((input) => input.value);
  checked.forEach((input) => { input.checked = false; });
  confirmRejection.disabled = true;
  if (dialog.returnValue !== 'confirm' || !reasons.length) return;
  const key = rejectingKey;
  void operate(async () => {
    const result = await api().reject(key, reasons);
    if (result.error) feedback(result.error);
    else {
      await refresh(key);
      feedback(result.reasons.join(' · '));
    }
  });
});

window.addEventListener('pywebviewready', async () => {
  // Siempre habilitar Settings primero, pase lo que pase
  try { $('open-settings').disabled = false; } catch {}

  // Cargar generador de forma independiente
  try {
    generator = await api().generator_name();
  } catch (error) {
    console.error('generator_name failed:', error);
    feedback(t('No se pudo leer el generador: ') + String(error));
  }

  // Cargar preferencias de forma independiente
  try {
    const prefs = await api().preferences();
    applyPreferences(prefs);
  } catch (error) {
    console.error('preferences failed:', error);
    feedback(t('No se pudieron cargar los ajustes: ') + String(error));
    // Aplicar preferencias mínimas para que la UI no quede rota
    try {
      applyPreferences({
        version: '',
        inbox: '',
        output: '',
        language: 'es',
        generators: ['manual'],
        supervisors: ['local'],
        keys: {}
      });
    } catch (e2) {
      console.error('applyPreferences fallback failed:', e2);
    }
  }

  // confirm_studio_ready no es crítico
  try {
    await api().confirm_studio_ready?.();
  } catch {}

  // Escanear catálogo
  try {
    await scanCatalog();
  } catch (error) {
    console.error('scanCatalog failed:', error);
    feedback(t('No se pudo escanear el catálogo: ') + String(error));
  }

  loadTemplates();
});

$('generator').onchange = () => {
  generator = $('generator').value;
  updateActions();
};

let clientBusy = false;
let clientManualRun = false;
let clientHasResult = false;
const clientPhotos = new Set();
const clientEngine = () => $('client-generator').value;

function openMode(mode) {
  for (const name of ['catalog', 'client', 'reference', 'views', 'hub']) {
    $(`${name}-view`).hidden = name !== mode;
    $(`mode-${name}`).setAttribute('aria-pressed', String(name === mode));
  }
  if (mode !== 'catalog') $(`${mode}-title`).focus();
  else if (generator) void operate(() => refresh(current));
  if (mode === 'views') void window.refreshDressViewAttempts?.();
  if (mode === 'hub') void window.openStoreHub?.();
}
for (const mode of ['catalog', 'client', 'reference', 'views', 'hub']) {
  $(`mode-${mode}`).onclick = () => {
    if (mode === 'views') window.setDressViewCatalogKey?.(null);
    openMode(mode);
  };
}

function clientFeedback(message) {
  $('client-feedback').textContent = message;
  $('client-feedback').hidden = !message;
}

function updateClientActions() {
  updateDownloadFolder('client');
  const engine = clientEngine();
  const needsPermission = Boolean(engine) && engine !== 'manual';
  $('client-generator').disabled = clientBusy || !engine;
  $('client-consent-label').hidden = !needsPermission;
  $('client-consent').disabled = clientBusy;
  $('client-generator-hint').textContent = BROWSER.has(engine)
    ? t(`Abre ${site(engine)} para adjuntar las fotos en tu sesión del navegador.`,
        `Open ${site(engine)} to attach the photos in your browser session.`)
    : needsPermission
    ? t('Las dos fotos se enviarán al motor seleccionado al generar.', 'Both photos will be sent to the selected engine.')
    : t('Prepara los archivos localmente y elige el resultado cuando lo tengas.', 'Prepare the files locally and choose the result when it is ready.');
  $('client-generate').disabled = clientBusy || !engine || clientPhotos.size !== 2 ||
    (needsPermission && !$('client-consent').checked);
  $('client-generate').textContent = BROWSER.has(engine) ? openLabel(engine) : t(
    stagesFiles(engine) ? 'Preparar muestra' : 'Generar muestra');
  $('client-clear').disabled = clientBusy || !clientPhotos.size;
  $('client-import').disabled = clientBusy;
  $('client-supervise').disabled = clientBusy || !clientHasResult;
  $('client-import').hidden = !stagesFiles(engine) || !clientManualRun;
  $('choose-clienta').disabled = clientBusy || !engine;
  $('choose-vestido').disabled = clientBusy || !engine;
  $('choose-library').disabled = clientBusy || !engine;
}

async function operateClient(action) {
  if (clientBusy) return;
  clientBusy = true;
  updateClientActions();
  try {
    await action();
  } catch (error) {
    clientFeedback(error.message || String(error));
  } finally {
    clientBusy = false;
    updateClientActions();
  }
}

function clientPreview(role, src) {
  const image = $(`sample-${role}`);
  if (src) image.src = src;
  else image.removeAttribute('src');
  image.hidden = !src;
  $(`empty-${role}`).hidden = Boolean(src);
  if (role === 'result') clientHasResult = Boolean(src);
}

function renderClientPhoto(role, result) {
  if (result.cancelled) return;
  if (result.error) { clientFeedback(result.error); return; }
  $('fit-open').hidden = true;
  clientPhotos.add(role);
  $(`name-${role}`).textContent = result.filename;
  clientPreview(role, result.preview);
  clientPreview('result', '');
  $('client-consent').checked = false;
  clientManualRun = false;
  chatgptDownloads.delete('client');
  clientFeedback('');
}

window.openHubTryOn = (result) => {
  openMode('client');
  clientPhotos.clear();
  $('name-clienta').textContent = '';
  clientPreview('clienta', '');
  window.resetFitPreview?.();
  renderClientPhoto('vestido', result);
  updateClientActions();
};

function chooseClientPhoto(role, fromLibrary = false) {
  return operateClient(async () => renderClientPhoto(role, await api().choose_client_image(role, fromLibrary)));
}
$('choose-clienta').onclick = () => chooseClientPhoto('clienta');
$('choose-vestido').onclick = () => chooseClientPhoto('vestido');
$('choose-library').onclick = () => chooseClientPhoto('vestido', true);

$('client-generator').onchange = () => {
  $('client-consent').checked = false;
  updateClientActions();
};
$('client-consent').onchange = updateClientActions;
$('client-clear').onclick = () => operateClient(async () => {
  await api().clear_client_sample();
  chatgptDownloads.delete('client');
  clientPhotos.clear();
  for (const role of ['clienta', 'vestido']) {
    $(`name-${role}`).textContent = '';
    clientPreview(role, '');
  }
  clientPreview('result', '');
  $('client-consent').checked = false;
  clientManualRun = false;
  clientFeedback('');
  window.resetFitPreview?.();
});

$('client-generate').onclick = () => operateClient(async () => {
  const engine = clientEngine();
  chatgptDownloads.delete('client');
  clientManualRun = false;
  clientFeedback(t(stagesFiles(engine) ? 'Preparando archivos…' : 'Generando muestra…'));
  $('fit-open').hidden = true;
  const result = await api().generate_client_sample(engine, $('client-consent').checked, window.fitMeasurements?.() || null);
  if (result.error) { clientFeedback(result.error); return; }
  $('fit-open').hidden = !result.fit_sheet;
  if (result.preview) {
    clientPreview('result', result.preview);
    clientFeedback(t(`Muestra guardada en ${result.path}`, `Preview saved to ${result.path}`));
  } else {
    clientManualRun = true;
    clientPreview('result', '');
    clientFeedback(BROWSER.has(engine) ? await chatgptInstructions(result.staged_in, 'client', null, 'client', engine) : t(
      `Archivos preparados en ${result.staged_in}. Usa primero la foto de la clienta y luego la del vestido. Cuando tengas la muestra, elige el archivo.`,
      `Files prepared in ${result.staged_in}. Use the client photo first, then the dress. Choose the result file when ready.`,
    ));
  }
});

$('client-import').onclick = () => operateClient(async () => {
  const result = await api().choose_client_result();
  if (result.cancelled) return;
  if (result.error) { clientFeedback(result.error); return; }
  chatgptDownloads.delete('client');
  clientPreview('result', result.preview);
  clientFeedback(t(`Muestra guardada en ${result.path}`, `Preview saved to ${result.path}`));
});
updateClientActions();

let referenceBusy = false;
let referenceFolder = null;
let referenceManualRun = false;
let referenceCanSave = false;
let referenceHasResult = false;
let referenceFilename = '';

function updateReferenceActions() {
  updateDownloadFolder('reference');
  const name = referenceFilename || referenceFolder?.filename_stem;
  $('reference-filename').hidden = !name;
  $('reference-filename').textContent = name ? t(`Nombre en biblioteca: ${name}`, `Library filename: ${name}`) : '';
  const engine = $('reference-generator').value;
  $('reference-folder').disabled = referenceBusy || !engine;
  $('reference-rescan').disabled = referenceBusy || !referenceFolder;
  $('reference-generator').disabled = referenceBusy || !engine;
  $('reference-primary').disabled = referenceBusy || !referenceFolder?.angles.length;
  $('reference-generate').disabled = referenceBusy || !engine || !$('reference-primary').value ||
    Boolean(referenceFolder?.unreadable.length);
  $('reference-generate').textContent = BROWSER.has(engine) ? openLabel(engine) : t(
    stagesFiles(engine) ? 'Preparar referencias' : 'Generar referencia');
  $('reference-import').hidden = !referenceManualRun || !stagesFiles(engine);
  $('reference-import').disabled = referenceBusy;
  $('reference-save').disabled = referenceBusy || !referenceCanSave;
  $('reference-supervise').disabled = referenceBusy || !referenceHasResult;
}

function referenceFeedback(message) {
  $('reference-feedback').textContent = message;
  $('reference-feedback').hidden = !message;
}

async function operateReference(action) {
  if (referenceBusy) return;
  referenceBusy = true;
  updateReferenceActions();
  try {
    await action();
  } catch (error) {
    referenceFeedback(error.message || String(error));
  } finally {
    referenceBusy = false;
    updateReferenceActions();
  }
}

function showReferenceImage(role, src) {
  const image = $(`reference-${role}`);
  if (src) image.src = src;
  else image.removeAttribute('src');
  image.hidden = !src;
  $(`empty-reference-${role}`).hidden = Boolean(src);
  if (role === 'result') referenceHasResult = Boolean(src);
}

async function showPrimaryAngle() {
  const name = $('reference-primary').value;
  showReferenceImage('source', name ? await api().preview_reference_angle(name) : '');
}

function resetReferenceResult() {
  chatgptDownloads.delete('reference');
  referenceManualRun = false;
  referenceCanSave = false;
  referenceFilename = '';
  showReferenceImage('result', '');
}

function updateReferenceCount() {
  const { name, angles } = referenceFolder;
  const count = angles.length;
  $('reference-count').textContent = t(
    `${name} · ${count} ${count === 1 ? 'ángulo' : 'ángulos'}`,
    `${name} · ${count} ${count === 1 ? 'angle' : 'angles'}`,
  );
  $('empty-reference-source').textContent = count
    ? t('No se pudo mostrar este ángulo.', 'This angle could not be displayed.')
    : t('La carpeta no contiene imágenes disponibles.', 'The folder contains no available images.');
}

async function applyReferenceFolder(result) {
  if (result.cancelled) return;
  if (result.error) { referenceFeedback(result.error); return; }
  referenceFolder = result;
  resetReferenceResult();
  $('reference-primary').replaceChildren(...result.angles.map((name) => new Option(name, name)));
  $('reference-primary').selectedIndex = result.angles.length ? result.primary : -1;
  updateReferenceCount();
  const unreadable = result.unreadable.join(', ');
  referenceFeedback(unreadable
    ? t(`Revisa estos archivos y vuelve a escanear: ${unreadable}`,
        `Check these files and rescan: ${unreadable}`) : '');
  await showPrimaryAngle();
}

$('reference-folder').onclick = () => operateReference(async () => {
  await applyReferenceFolder(await api().choose_reference_folder());
});
$('reference-rescan').onclick = () => operateReference(async () => {
  await applyReferenceFolder(await api().refresh_reference_folder());
});
$('reference-primary').onchange = () => operateReference(async () => {
  resetReferenceResult();
  await showPrimaryAngle();
});
$('reference-generator').onchange = updateReferenceActions;

$('reference-generate').onclick = () => operateReference(async () => {
  const engine = $('reference-generator').value;
  resetReferenceResult();
  referenceFeedback(t(stagesFiles(engine) ? 'Preparando los ángulos…' : 'Generando referencia…'));
  const result = await api().generate_dress_reference(engine, $('reference-primary').value);
  if (result.error) { referenceFeedback(result.error); return; }
  if (result.preview) {
    showReferenceImage('result', result.preview);
    referenceFilename = result.filename;
    referenceCanSave = true;
    referenceFeedback(t('Compara la referencia y guárdala si conserva el vestido.',
      'Compare the reference and save it if it matches the dress.'));
  } else {
    referenceManualRun = true;
    referenceFeedback(BROWSER.has(engine) ? await chatgptInstructions(result.staged_in, 'reference', null, 'reference', engine) : t(
      `Archivos preparados en ${result.staged_in}. Usa el orden indicado en prompt.txt y luego elige el archivo generado.`,
      `Files prepared in ${result.staged_in}. Follow the order in prompt.txt, then choose the generated file.`,
    ));
  }
});

$('reference-import').onclick = () => operateReference(async () => {
  const result = await api().choose_dress_reference_result();
  if (result.cancelled) return;
  if (result.error) { referenceFeedback(result.error); return; }
  chatgptDownloads.delete('reference');
  showReferenceImage('result', result.preview);
  referenceFilename = result.filename;
  referenceCanSave = true;
  referenceFeedback(t('Compara la referencia y guárdala si conserva el vestido.',
    'Compare the reference and save it if it matches the dress.'));
});

$('reference-save').onclick = () => operateReference(async () => {
  const result = await api().save_dress_reference();
  if (result.error) { referenceFeedback(result.error); return; }
  referenceCanSave = false;
  referenceFeedback(t(`Guardada en ${result.path}. Puedes elegirla desde Prueba con clienta.`,
    `Saved to ${result.path}. You can select it from Client try-on.`));
});
updateReferenceActions();

async function pollDownload(mode, download) {
  const slot = downloadSlot(mode, download.key);
  if (download.preparing || chatgptDownloads.get(slot) !== download) return;
  const background = mode === 'catalog' && download.key !== current;
  const operations = {
    catalog: [operate, feedback],
    client: [operateClient, clientFeedback],
    reference: [operateReference, referenceFeedback],
  };
  const [run, notify] = operations[mode];
  const show = message => { if (!background) notify(message); };
  await run(async () => {
    const result = await api().import_chatgpt_download(download.apiMode, download.key);
    if (chatgptDownloads.get(slot) !== download) return;
    if (result.pending) {
      if (result.warning) show(result.warning);
      if (download.recoveryDeadline && (result.manual || Date.now() >= download.recoveryDeadline)) {
        delete download.recoveryDeadline;
        download.automatic = false;
        updateDownloadFolder(mode);
        show(t('No se recuperó la imagen. Verifica el enlace del pedido original y la extensión de Chrome.',
          'Image not recovered. Check the original conversation link and the Chrome extension.'));
      } else if (result.manual && download.automatic !== false) {
        download.automatic = false;
        updateDownloadFolder(mode);
        show(t('La descarga automática se detuvo. Guarda la imagen en la carpeta indicada.',
          'Automatic download stopped. Save the image to the folder shown.'));
      }
      return;
    }
    chatgptDownloads.delete(slot);
    if (result.error) { show(result.error); return; }
    if (background) {
      const series = result.series;
      if (!result.replaced && automaticSeries.has(series.folder) && series.results.length < series.total) {
        const next = await api().next_catalog_series_angle(download.key);
        if (next.staged_in) {
          await chatgptInstructions(next.staged_in, 'catalog', download.key, 'series', series.engine, true);
        }
      } else automaticSeries.delete(series.folder);
      return;
    }
    if (download.apiMode === 'series') {
      await applyCatalogSeries(download.key, result);
    } else if (mode === 'catalog') {
      await refresh(download.key);
      if (current === download.key) showDressReview(true);
      show(t(`Archivo importado: ${result.filename}`, `Imported file: ${result.filename}`));
    } else if (mode === 'client') {
      clientPreview('result', result.preview);
      show(t(`Muestra guardada en ${result.path}`, `Preview saved to ${result.path}`));
    } else {
      showReferenceImage('result', result.preview);
      referenceFilename = result.filename;
      referenceCanSave = true;
      show(t('Compara la referencia y guárdala si conserva el vestido.',
        'Compare the reference and save it if it matches the dress.'));
    }
  });
}

async function checkDownloads() {
  const mode = ['catalog', 'client', 'reference'].find(name => !$(name + '-view').hidden);
  const visible = chatgptDownloads.get(downloadSlot(mode));
  if (visible) await pollDownload(mode, visible);
  // Keep a batch moving when the operator reviews a different dress.
  for (const download of [...chatgptDownloads.values()]) {
    if (download !== visible && download.apiMode === 'series' && download.autoSend) {
      await pollDownload('catalog', download);
    }
  }
}

// The bridge signals a fully written photo. Keep polling for manual files,
// busy windows and downloads that finished while the studio was restarting.
window.addEventListener('dbla-download', () => void checkDownloads());
setInterval(checkDownloads, 2500);

const engineLabels = {
  manual: 'Manual', chatgpt_web: 'ChatGPT web', gemini_web: 'Gemini web', chrome: 'Gemini (Chrome automático)',
  gemini: 'Gemini API', openai: 'OpenAI · GPT Image (API)',
};
const providerLabels = { openai: 'OpenAI', claude: 'Anthropic · Claude', gemini: 'Google · Gemini', meshy: 'Meshy · 3D',
  shopify: 'Shopify · Admin API', mail: 'Business email · IMAP credential' };
let settingsBusy = false;
let supervising = false;
let supervisorMode = 'catalog';

function applyPreferences(settings) {
  settings = settings || {};
  settings.language = settings.language || 'es';
  settings.inbox = settings.inbox || '';
  settings.output = settings.output || '';
  settings.version = settings.version || '';
  settings.update_folder = settings.update_folder || '';
  settings.generators = settings.generators || ['manual'];
  settings.supervisors = settings.supervisors || ['local'];
  settings.keys = settings.keys || {};
  setInterfaceLanguage(settings.language);
  window.applyTourPreferences?.(settings);
  $('workspace-folders-title').textContent = t('Carpetas de trabajo', 'Workspace folders');
  $('workspace-inbox-label').textContent = t('Entrada', 'Input');
  $('workspace-output-label').textContent = t('Salida', 'Output');
  for (const field of ['inbox', 'output']) {
    $(`workspace-${field}`).value = settings[field];
    $(`workspace-pick-${field}`).textContent = t('Elegir carpeta', 'Choose folder');
  }
  $('workspace-save-folders').textContent = t('Guardar carpetas', 'Save folders');
  $('workspace-update-title').textContent = t('Actualizaciones', 'Updates');
  $('connect-chrome').textContent = t('Abrir mi Google Chrome', 'Open my Google Chrome');
  $('extension-folder').textContent = t('Instalar la extensión de Chrome', 'Install the Chrome extension');
  $('workspace-version').textContent = t(`Versión ${settings.version}`, `Version ${settings.version}`);
  $('workspace-update-folder-label').textContent = t('Carpeta de actualizaciones (compartida)', 'Update folder (shared)');
  $('workspace-pick-update-folder').textContent = t('Elegir carpeta', 'Choose folder');
  $('workspace-save-update-folder').textContent = t('Guardar carpeta', 'Save folder');
  $('workspace-update-hint').textContent = t('Pega la ruta de la carpeta compartida (p. ej. Google Drive) donde el desarrollador sube los ZIP y latest.json.', 'Paste the path of the shared folder (e.g. Google Drive) where the developer uploads the ZIPs and latest.json.');
  $('workspace-update-folder').value = settings.update_folder || '';
  // Inicializar estado de actualización
  const updatePanel = $('update-status');
  const noUpdatePanel = $('update-no-update');
  const updateActionsPanel = $('update-actions');
  updatePanel.hidden = true;
  noUpdatePanel.hidden = true;
  updateActionsPanel.hidden = true;
  $('workspace-update').hidden = true;
  $('workspace-update-later').hidden = true;
  $('app-language').value = settings.language;
  const supervisorLabels = {
    local: t('Local · controles de la app', 'Local · app checks'),
    openai: 'ChatGPT · OpenAI API', claude: 'Claude · Anthropic API',
  };
  for (const id of ['generator', 'client-generator', 'reference-generator']) {
    const select = $(id);
    const previous = select.value || generator;
    select.replaceChildren(...settings.generators.map((engine) => new Option(engineLabels[engine], engine)));
    select.value = settings.generators.includes(previous) ? previous : 'manual';
  }
  generator = $('generator').value;
  const supervisor = $('supervisor');
  const previous = supervisor.value;
  supervisor.replaceChildren(...settings.supervisors.map((name) => new Option(supervisorLabels[name], name)));
  supervisor.value = settings.supervisors.includes(previous) ? previous : 'local';
  if ($('studio-status').dataset.state === 'ready') studioStatus('ready', t('Listo'));
  renderCredentials(settings.keys);
  updateActions();
  updateClientActions();
  updateReferenceActions();
  updateSupervisor();
  window.applyDressViewPreferences?.(settings);
  window.configureStoreHub?.(settings);
}

for (const field of ['inbox', 'output']) {
  $(`workspace-pick-${field}`).onclick = async () => {
    const result = await api().choose_workspace_folder(field);
    if (result.path) $(`workspace-${field}`).value = result.path;
  };
}
$('workspace-pick-update-folder').onclick = async () => {
  const result = await api().choose_workspace_folder('inbox');
  if (result.path) $('workspace-update-folder').value = result.path;
};
$('workspace-save-update-folder').onclick = () => changePreferences(async () => {
  const result = await api().save_update_folder($('workspace-update-folder').value || null);
  return result;
});
$('workspace-save-folders').onclick = () => changePreferences(async () => {
  const result = await api().save_workspace_folders($('workspace-inbox').value, $('workspace-output').value);
  if (!result.error) {
    current = null;
    automaticSeries.clear();
    for (const slot of chatgptDownloads.keys()) {
      if (slot.startsWith('catalog/')) chatgptDownloads.delete(slot);
    }
    thumbnails.clear();
    angleThumbnails.clear();
    await refresh();
    $('retry-catalog-scan').hidden = true;
    studioStatus('ready', t('Listo'));
  }
  return result;
});
$('connect-chrome').onclick = async () => {
  const button = $('connect-chrome');
  const status = $('chrome-status');
  button.disabled = true;
  status.textContent = t('Conectando…', 'Connecting…');
  try {
    const result = await api().extension_open_site(generator === 'gemini_web' ? 'gemini' : 'chatgpt');
    status.textContent = result.error || t('Inicia sesión y deja un chat nuevo abierto en Google Chrome.',
      'Sign in and leave a new chat open in Google Chrome.');
  } catch {
    status.textContent = t('No se pudo conectar.', 'Could not connect.');
  } finally {
    button.disabled = false;
  }
};
let extensionTimer = null;
let extensionAutoOpened = false;
async function pollExtension() {
  const result = await api().extension_setup().catch(() => ({}));
  $('ext-status').textContent = result.outdated
    ? t('Extensión desactualizada: en chrome://extensions pulsa ↻ (recargar) en DBLA Studio y vuelve a abrir la pestaña.', 'Extension out of date: in chrome://extensions press ↻ (reload) on DBLA Studio and reopen the tab.')
    : result.connected ? t('Extensión conectada ✓', 'Extension connected ✓')
    : t('Esperando… abre un chat nuevo y vacío', 'Waiting… open a new, empty chat');
}
function openExtensionSetup() {
  const dialog = $('extension-setup');
  if (dialog.open) return;
  $('extension-setup-title').textContent = t('Instalar la extensión de Chrome', 'Install the Chrome extension');
  $('ext-s1').textContent = t('Abre Chrome: pega con Ctrl+V en la barra de direcciones y pulsa Intro.', 'Open Chrome: paste with Ctrl+V into the address bar and press Enter.');
  $('ext-open-chrome').textContent = t('Copiar y abrir Chrome', 'Copy and open Chrome');
  $('ext-s2').textContent = t('Activa "Modo de desarrollador" (interruptor arriba a la derecha).',
    'Turn on "Developer mode" (switch at the top right).');
  $('ext-s3').textContent = t('Copia la ruta de la carpeta.', 'Copy the folder path.');
  $('ext-copy-path').textContent = t('Copiar la ruta de la carpeta', 'Copy the folder path');
  $('ext-s3b').textContent = t('Pulsa "Cargar descomprimida", pega con Ctrl+V en la barra de direcciones de la ventana que se abre, pulsa Enter y luego "Seleccionar carpeta". Si ya estaba instalada, pulsa su icono de recargar después de cada actualización de DBLA.',
    'Click "Load unpacked", paste with Ctrl+V into the address bar of the window that opens, press Enter, then "Select folder". If it was already installed, click its reload icon after each DBLA update.');
  $('ext-s4').textContent = t('Abre Gemini o ChatGPT.', 'Open Gemini or ChatGPT.');
  $('ext-open-gemini').textContent = t('Abrir Gemini', 'Open Gemini');
  $('ext-open-chatgpt').textContent = t('Abrir ChatGPT', 'Open ChatGPT');
  $('ext-close').textContent = t('Cerrar', 'Close');
  $('ext-feedback').textContent = '';
  dialog.showModal();
  pollExtension();
  extensionTimer = setInterval(pollExtension, 2000);
}
const extensionAction = (id, call, okMsg) => {
  $(id).onclick = async () => {
    const result = await call().catch(() => ({ error: t('No se pudo completar la acción.', 'Could not complete the action.') }));
    $('ext-feedback').textContent = result.error || okMsg;
  };
};
extensionAction('ext-open-chrome', () => api().extension_open_chrome(),
  t('Copiado. Pégalo en la barra de direcciones de Chrome.', 'Copied. Paste it into Chrome\'s address bar.'));
extensionAction('ext-copy-path', () => api().extension_copy_path(),
  t('Ruta copiada. Ahora pulsa «Cargar descomprimida» en Chrome.', 'Path copied. Now click "Load unpacked" in Chrome.'));
extensionAction('ext-open-gemini', () => api().extension_open_site('gemini'), t('Abriendo…', 'Opening…'));
extensionAction('ext-open-chatgpt', () => api().extension_open_site('chatgpt'), t('Abriendo…', 'Opening…'));
$('ext-close').onclick = () => $('extension-setup').close();
$('extension-setup').addEventListener('close', () => { clearInterval(extensionTimer); extensionTimer = null; });
$('extension-folder').onclick = openExtensionSetup;
$('workspace-update').onclick = async () => {
  const button = $('workspace-update');
  const laterButton = $('workspace-update-later');
  const progressPanel = $('update-progress');
  const barPanel = $('update-bar');
  const barFill = $('update-bar-fill');
  const barPct = $('update-bar-pct');
  const restartHint = $('update-restart-hint');
  const step1 = $('update-step-1');
  const step2 = $('update-step-2');
  const step3 = $('update-step-3');
  const step1Text = $('update-step-1-text');
  const step2Text = $('update-step-2-text');
  const step3Text = $('update-step-3-text');

  button.hidden = true;
  laterButton.hidden = true;
  progressPanel.hidden = false;
  barPanel.hidden = false;
  restartHint.hidden = true;

  // Paso 1: Descargando
  step1.classList.add('active');
  step1Text.textContent = t('Descargando la actualización…', 'Downloading the update…');
  barFill.style.width = '20%';
  barPct.textContent = '20%';

  try {
    // Paso 2: Verificando
    step1.classList.remove('active');
    step2.classList.add('active');
    step2Text.textContent = t('Verificando el archivo descargado…', 'Verifying the downloaded file…');
    barFill.style.width = '60%';
    barPct.textContent = '60%';

    const result = await api().install_app_update();

    // Paso 3: Instalando
    step2.classList.remove('active');
    step3.classList.add('active');
    step3Text.textContent = t('Instalando la nueva versión…', 'Installing the new version…');
    barFill.style.width = '100%';
    barPct.textContent = '100%';

    if (result.error) {
      $('settings-feedback').textContent = result.error;
      // Resetear UI
      step1.classList.add('active');
      step3.classList.remove('active');
      button.hidden = false;
      laterButton.hidden = false;
      return;
    }

    // Éxito: mostrar mensaje de reinicio
    progressPanel.hidden = true;
    barPanel.hidden = true;
    restartHint.hidden = false;
    restartHint.textContent = result.message || t('DBLA se actualizó correctamente. La aplicación se reiniciará en unos segundos.', 'DBLA has been updated successfully. The application will restart in a few seconds.');
    $('settings-feedback').textContent = t('Actualización completada.', 'Update completed.');
  } catch {
    $('settings-feedback').textContent = t('No se pudo actualizar DBLA.', 'DBLA could not update.');
    step1.classList.add('active');
    step3.classList.remove('active');
    button.hidden = false;
    laterButton.hidden = false;
  }
};

$('workspace-update-later').onclick = () => {
  $('workspace-update').hidden = false;
  $('workspace-update-later').hidden = true;
  $('update-status').hidden = true;
  $('update-actions').hidden = true;
};

function renderCredentials(keys) {
  $('credential-fields').replaceChildren(...Object.entries(keys).map(([provider, status]) => {
    const row = document.createElement('div');
    row.className = 'credential-row';
    const field = document.createElement('div');
    const input = document.createElement('input');
    const label = document.createElement('label');
    label.htmlFor = input.id = `api-key-${provider}`;
    label.className = 'field-label';
    label.textContent = providerLabels[provider];
    input.type = 'password';
    input.autocomplete = 'off';
    const save = document.createElement('button');
    save.className = 'button';
    save.textContent = t('Guardar', 'Save');
    save.disabled = true;
    input.oninput = () => { save.disabled = !input.value.trim(); };
    save.onclick = () => {
      const secret = input.value;
      input.value = '';
      save.disabled = true;
      void changePreferences(() => api().update_api_key(provider, secret));
    };
    const remove = document.createElement('button');
    remove.className = 'button';
    remove.textContent = t('Eliminar', 'Remove');
    remove.disabled = status !== 'saved';
    remove.onclick = () => changePreferences(() => api().update_api_key(provider, null));
    const message = document.createElement('small');
    message.className = 'hint';
    message.textContent = {
      saved: t('Guardada en Windows', 'Saved in Windows'),
      environment: t('Disponible en el entorno', 'Available from environment'),
      missing: t('Sin clave', 'No key'),
    }[status];
    field.append(label, input);
    row.append(field, save, remove, message);
    return row;
  }));
}

async function changePreferences(action) {
  if (settingsBusy) return;
  settingsBusy = true;
  const previousLanguage = appLanguage;
  try {
    const settings = await action();
    if (settings.error) {
      $('settings-feedback').textContent = settings.error;
      $('app-language').value = appLanguage;
      return;
    }
    applyPreferences(settings);
    if (previousLanguage !== appLanguage) {
      await refresh();
      if (referenceFolder) updateReferenceCount();
    }
    $('settings-feedback').textContent = t('Guardado.', 'Saved.');
  } catch {
    $('settings-feedback').textContent = t('No se pudieron actualizar los ajustes.', 'Settings could not be updated.');
  } finally {
    settingsBusy = false;
  }
}

$('open-settings').onclick = async () => {
  $('settings-feedback').textContent = '';
  // Verificar actualización al abrir ajustes
  try {
    const updateInfo = await api().check_app_update();
    const updatePanel = $('update-status');
    const noUpdatePanel = $('update-no-update');
    const updateActionsPanel = $('update-actions');
    const currentVersionEl = $('update-current-version');
    const latestVersionEl = $('update-latest-version');
    const updateSizeEl = $('update-size');
    const noUpdateTextEl = $('update-no-update-text');
    const updateBtn = $('workspace-update');
    const updateLaterBtn = $('workspace-update-later');

    updatePanel.hidden = true;
    noUpdatePanel.hidden = true;
    updateActionsPanel.hidden = true;
    updateBtn.hidden = true;
    updateLaterBtn.hidden = true;

    if (updateInfo.error) {
      // Si hay error, mostrar el botón de actualizar por si acaso
      updateActionsPanel.hidden = false;
      updateBtn.hidden = false;
      updateBtn.textContent = t('Actualizar DBLA', 'Update DBLA');
      updateLaterBtn.hidden = true;
      return;
    }
    if (updateInfo.update_available) {
      currentVersionEl.textContent = updateInfo.current_version;
      latestVersionEl.textContent = updateInfo.latest_version;
      updateSizeEl.textContent = updateInfo.size_human ? `(${updateInfo.size_human})` : '';
      updatePanel.hidden = false;
      updateActionsPanel.hidden = false;
      updateBtn.hidden = false;
      updateLaterBtn.hidden = false;
      updateBtn.textContent = t('Actualizar ahora', 'Update now');
      updateLaterBtn.textContent = t('Quizás después', 'Maybe later');
    } else {
      noUpdatePanel.hidden = false;
      noUpdateTextEl.textContent = t('Ya tienes la versión más reciente.', 'You already have the latest version.');
    }
  } catch {
    // Si falla la verificación, mostrar botón por si acaso
    $('update-actions').hidden = false;
    $('workspace-update').hidden = false;
    $('workspace-update').textContent = t('Actualizar DBLA', 'Update DBLA');
    $('workspace-update-later').hidden = true;
  }
  $('settings-dialog').showModal();
};
$('open-help').onclick = () => $('help-dialog').showModal();
$('settings-dialog').addEventListener('close', () => {
  for (const field of $('credential-fields').querySelectorAll('input')) {
    field.value = '';
    field.dispatchEvent(new Event('input'));
  }
});
$('app-language').onchange = () => changePreferences(() => api().set_language($('app-language').value));

function updateSupervisor() {
  const remote = $('supervisor').value !== 'local';
  const needsPermission = remote && supervisorMode === 'client';
  $('supervisor-permission-label').hidden = !needsPermission;
  $('supervisor').disabled = supervising;
  $('supervisor-permission').disabled = supervising;
  $('run-supervisor').disabled = supervising || (needsPermission && !$('supervisor-permission').checked);
  $('supervisor-hint').textContent = remote
    ? t('Envía el resultado y las referencias al servicio seleccionado.', 'Sends the result and references to the selected service.')
    : t('Revisión en este equipo sin enviar imágenes.', 'Review on this device without sending images.');
}

for (const mode of ['catalog', 'client', 'reference']) {
  $(`${mode}-supervise`).onclick = () => {
    if (supervising) return;
    supervisorMode = mode;
    $('supervisor-permission').checked = false;
    $('supervisor-result').hidden = true;
    updateSupervisor();
    $('supervisor-dialog').showModal();
  };
}
$('supervisor').onchange = () => {
  $('supervisor-permission').checked = false;
  $('supervisor-result').hidden = true;
  updateSupervisor();
};
$('supervisor-permission').onchange = updateSupervisor;
$('run-supervisor').onclick = async () => {
  if (supervising) return;
  supervising = true;
  updateSupervisor();
  const result = $('supervisor-result');
  result.hidden = false;
  result.textContent = t('Revisando…', 'Reviewing…');
  try {
    const response = await api().supervise($('supervisor').value, supervisorMode,
      supervisorMode === 'catalog' ? current : null, $('supervisor-permission').checked);
    result.textContent = response.error || response.text;
  } catch {
    result.textContent = t('No se pudo completar la revisión.', 'Review could not be completed.');
  } finally {
    supervising = false;
    updateSupervisor();
  }
};

/* ========== Limpieza con OpenCV (F1b) ========== */
let cleanupBusy = false;
let cleanupCanvas = null;
let cleanupCtx = null;
let cleanupOverlay = null;
let cleanupIsDrawing = false;
let cleanupCurrentTool = 'add'; // 'add' o 'subtract'
let cleanupBrushSize = 60;
let cleanupCurrentKey = null;
let cleanupScale = 1; // escala del canvas vs imagen real
let cleanupOffset = { x: 0, y: 0 };

// Hidden this release: brush cleanup is unfinished.
async function updateCleanupActions() {
  $('cleanup-panel').hidden = true;
  return;
  const job = selectedJob;

  let hasCleanup, stats;
  try {
    hasCleanup = await api().cleanup_has(job.key);
    if (hasCleanup) stats = await api().cleanup_stats(job.key);
  } catch (error) {
    if (selectedJob === job) $('cleanup-panel').hidden = true;
    console.error('Could not load the dress cleanup tools', error);
    return;
  }
  if (selectedJob !== job) return;

  $('cleanup-start').disabled = cleanupBusy;
  $('cleanup-reset').hidden = !hasCleanup;
  $('cleanup-reset').disabled = cleanupBusy;
  $('cleanup-accept').hidden = !hasCleanup;
  $('cleanup-accept').disabled = cleanupBusy;
  $('cleanup-tool-add').disabled = cleanupBusy || !hasCleanup;
  $('cleanup-tool-subtract').disabled = cleanupBusy || !hasCleanup;
  $('cleanup-brush-size').disabled = cleanupBusy || !hasCleanup;

  $('cleanup-stats').hidden = !stats;
  if (stats) {
    $('cleanup-masked').textContent = stats.masked_pixels.toLocaleString();
    $('cleanup-total').textContent = stats.total_pixels.toLocaleString();
    $('cleanup-coverage').textContent = (stats.coverage * 100).toFixed(1) + '%';
  }
}

async function cleanupRenderPreview(key) {
  const result = await api().cleanup_start(key);
  if (result.error) { feedback(result.error); return; }
  const img = $('cleanup-canvas');
  img.src = result.preview + '?t=' + Date.now();
  cleanupCurrentKey = key;
  cleanupBrushSize = parseInt($('cleanup-brush-size').value);
  cleanupScale = img.naturalWidth / img.clientWidth || 1;
  cleanupOffset = { x: img.getBoundingClientRect().left, y: img.getBoundingClientRect().top };
  updateCleanupActions();
}

function cleanupSetTool(tool) {
  cleanupCurrentTool = tool;
  $('cleanup-tool-add').classList.toggle('cleanup-tool-active', tool === 'add');
  $('cleanup-tool-subtract').classList.toggle('cleanup-tool-active', tool === 'subtract');
}

function cleanupDraw(x, y) {
  if (!cleanupCurrentKey) return;
  const mode = cleanupCurrentTool;
  const brushSize = cleanupBrushSize;
  // Convertir coordenadas de pantalla a coordenadas de imagen
  const rect = cleanupCanvas.getBoundingClientRect();
  const sx = (x - rect.left) * cleanupScale;
  const sy = (y - rect.top) * cleanupScale;
  void operate(async () => {
    const result = await api().cleanup_apply_stroke(cleanupCurrentKey, [[sx, sy]], mode, brushSize);
    if (result.error) { feedback(result.error); return; }
    cleanupCanvas.src = result.preview + '?t=' + Date.now();
    updateCleanupActions();
  });
}

async function cleanupAccept() {
  if (!cleanupCurrentKey) return;
  const result = await api().cleanup_accept(cleanupCurrentKey);
  if (result.error) { feedback(result.error); return; }
  feedback(t('Imagen limpia guardada. Usa Generar para crear con ella.', 'Clean image saved. Use Generate to create with it.'));
  await refresh(cleanupCurrentKey);
  updateCleanupActions();
}

// Inicializar canvas de limpieza
cleanupCanvas = $('cleanup-canvas');
cleanupCtx = cleanupCanvas.getContext('2d');
cleanupOverlay = $('cleanup-overlay');

cleanupCanvas.addEventListener('pointerdown', (event) => {
  if (!cleanupCurrentKey || cleanupBusy) return;
  cleanupIsDrawing = true;
  cleanupDraw(event.clientX, event.clientY);
});
cleanupCanvas.addEventListener('pointermove', (event) => {
  if (!cleanupIsDrawing || !cleanupCurrentKey || cleanupBusy) return;
  cleanupDraw(event.clientX, event.clientY);
});
addEventListener('pointerup', () => { cleanupIsDrawing = false; });
addEventListener('pointercancel', () => { cleanupIsDrawing = false; });

$('cleanup-tool-add').onclick = () => cleanupSetTool('add');
$('cleanup-tool-subtract').onclick = () => cleanupSetTool('subtract');
$('cleanup-brush-size').oninput = (event) => {
  cleanupBrushSize = parseInt(event.target.value);
  $('cleanup-brush-value').textContent = cleanupBrushSize + ' px';
};
$('cleanup-start').onclick = () => operate(async () => {
  const key = current;
  await cleanupRenderPreview(key);
  $('cleanup-reset').hidden = false;
  $('cleanup-accept').hidden = false;
  updateCleanupActions();
});
$('cleanup-reset').onclick = () => operate(async () => {
  const key = current;
  const result = await api().cleanup_reset(key);
  if (result.error) { feedback(result.error); return; }
  cleanupCanvas.src = result.preview + '?t=' + Date.now();
  updateCleanupActions();
});
$('cleanup-accept').onclick = () => operate(cleanupAccept);

/* ========== Calidad automática (F2) ========== */
let qualityBusy = false;

// Hidden this release: the quality verdict panel is unfinished.
function updateQualityActions() {
  $('quality-panel').hidden = true;
  return;
  const job = selectedJob;
  const hasResult = job && job.result;
  const qualityPanel = $('quality-panel');
  qualityPanel.hidden = !job || !hasResult;
  if (!job || !hasResult) return;

  $('quality-calc').disabled = qualityBusy || !hasResult;
  $('quality-apply').disabled = qualityBusy || !hasResult;
}

async function qualityCalculate() {
  if (!selectedJob) return;
  const result = await api().quality_score(selectedJob.key);
  if (result.error) { feedback(result.error); return; }

  const s = result;
  $('quality-score-value').textContent = s.confidence;
  $('quality-score-label').textContent = s.mandatory_review
    ? t('Revisión obligatoria', 'Mandatory review')
    : s.confidence >= 85
      ? t('Alta confianza', 'High confidence')
      : s.confidence >= 60
        ? t('Confianza media', 'Medium confidence')
        : t('Baja confianza', 'Low confidence');

  // Clase de color
  const scoreEl = $('quality-score-value');
  scoreEl.className = 'score-value';
  if (s.mandatory_review) scoreEl.classList.add('score-confidence-low');
  else if (s.confidence >= 85) scoreEl.classList.add('score-confidence-high');
  else if (s.confidence >= 60) scoreEl.classList.add('score-confidence-medium');

  // Métricas
  $('quality-metrics').hidden = false;
  $('metric-ssim').textContent = s.metrics.ssim?.toFixed(3) ?? '—';
  $('metric-edge').textContent = (s.metrics.edge_anomaly_ratio ?? 0).toFixed(3);
  $('metric-ghost').textContent = (s.metrics.watermark_ghost ?? 0).toFixed(2);
  $('metric-skin').textContent = s.metrics.skin_texture?.toFixed(1) ?? '—';

  // Defectos
  const defectsList = $('quality-defects-list');
  defectsList.replaceChildren();
  if (s.defects.length) {
    $('quality-defects').hidden = false;
    s.defects.forEach(d => {
      const li = document.createElement('li');
      li.textContent = d;
      defectsList.append(li);
    });
  } else {
    $('quality-defects').hidden = true;
  }

  // Botón aplicar
  $('quality-apply').hidden = false;
  $('quality-apply').disabled = qualityBusy;

  feedback(t('Calidad calculada: {{confidence}}/100', 'Quality score: {{confidence}}/100').replace('{{confidence}}', s.confidence));
}

async function qualityApply() {
  if (!selectedJob) return;
  const result = await api().quality_apply_verdict(selectedJob.key);
  if (result.error) { feedback(result.error); return; }
  feedback(t('Veredicto aplicado. Confianza: {{confidence}}/100', 'Verdict applied. Confidence: {{confidence}}/100').replace('{{confidence}}', result.confidence));
  await refresh(selectedJob.key);
  updateQualityActions();
}

// Event listeners de calidad
$('quality-calc').onclick = () => operate(qualityCalculate);
$('quality-apply').onclick = () => operate(qualityApply);

/* ========== Cola de generación y plantillas (F3) ========== */
let queueBusy = false;
let selectedTemplateId = null;

// Hidden this release: the queue is unfinished.
async function updateQueueActions() {
  $('queue-panel').hidden = true;
  return;
  const job = selectedJob;
  const hasJob = Boolean(job);

  let status, items;
  try {
    [status, items] = await Promise.all([api().queue_status(), api().queue_list()]);
  } catch (error) {
    if (selectedJob === job) $('queue-panel').hidden = true;
    console.error('Could not load the generation queue', error);
    return;
  }
  if (selectedJob !== job) return;
  $('queue-status').textContent = t(
    '{{total}} trabajos · {{pending}} pendientes · {{done}} hechos · {{failed}} fallidos',
    '{{total}} jobs · {{pending}} pending · {{done}} done · {{failed}} failed'
  ).replace('{{total}}', status.total)
   .replace('{{pending}}', status.pending)
   .replace('{{done}}', status.done)
   .replace('{{failed}}', status.failed);

  const list = $('queue-list');
  list.replaceChildren();
  for (const item of items) {
    const row = document.createElement('div');
    row.className = 'queue-item';
    const info = document.createElement('div');
    info.textContent = `${item.key} · ${item.engine} · ${item.status}`;
    const badge = document.createElement('span');
    badge.className = `queue-item-status ${item.status}`;
    badge.textContent = item.status;
    row.append(info, badge);
    list.append(row);
  }

  $('queue-add').disabled = queueBusy || !hasJob;
  $('queue-process-all').disabled = queueBusy || status.pending === 0;
  $('queue-clear').hidden = status.pending === 0;
  $('queue-clear').disabled = queueBusy;
}

async function queueAdd() {
  if (!selectedJob) return;
  const engine = $('generator').value;
  const scene = 'default';
  const result = await api().queue_add(selectedJob.key, engine, scene);
  if (result.error) { feedback(result.error); return; }
  feedback(t('Añadido a la cola (posición {{pos}})', 'Added to queue (position {{pos}})')
    .replace('{{pos}}', result.position));
  await refresh(selectedJob.key);
  updateQueueActions();
}

async function queueProcessAll() {
  if (queueBusy) return;
  queueBusy = true;
  $('queue-process-all').disabled = true;
  try {
    const result = await api().queue_process_all(10);
    feedback(t('Procesados {{n}} trabajos', 'Processed {{n}} jobs').replace('{{n}}', result.processed));
    await refresh(selectedJob.key);
    updateQueueActions();
  } catch (e) {
    feedback(e.message || String(e));
  } finally {
    queueBusy = false;
    $('queue-process-all').disabled = false;
  }
}

$('queue-add').onclick = () => operate(queueAdd);
$('queue-process-all').onclick = () => operate(queueProcessAll);
$('queue-clear').onclick = () => operate(async () => {
  const result = await api().queue_clear();
  if (result.error) { feedback(result.error); return; }
  feedback(t('Cola limpiada', 'Queue cleared'));
  updateQueueActions();
});

/* Plantillas */
let templatesData = [];

// Hidden this release: templates are unfinished.
function updateTemplatesActions() {
  $('templates-panel').hidden = true;
  return;
  const job = selectedJob;
  const hasJob = Boolean(job);

  const list = $('template-list');
  list.replaceChildren();
  templatesData.forEach(t => {
    const card = document.createElement('div');
    card.className = 'template-card';
    card.dataset.id = t.id;
    if (selectedTemplateId === t.id) card.classList.add('selected');
    card.innerHTML = `
      <h3>${t.name}</h3>
      <p>${t.description}</p>
      <div class="template-meta">
        <span>${t.silhouette}</span>
        <span>${t.neckline}</span>
        <span>${t.straps}</span>
        <span>${t.lace}</span>
        <span>${t.train}</span>
      </div>
    `;
    card.onclick = () => {
      selectedTemplateId = t.id;
      document.querySelectorAll('.template-card').forEach(c => c.classList.remove('selected'));
      card.classList.add('selected');
      $('template-apply').disabled = false;
    };
    list.append(card);
  });

  $('template-apply').disabled = !hasJob || !selectedTemplateId;
}

async function templateApply() {
  if (!selectedJob || !selectedTemplateId) return;
  const result = await api().templates_apply(selectedTemplateId, selectedJob.key);
  if (result.error) { feedback(result.error); return; }
  feedback(result.message);
  updateTemplatesActions();
}

$('template-apply').onclick = () => operate(templateApply);

// Cargar plantillas al iniciar
async function loadTemplates() {
  try {
    templatesData = await api().templates_list();
    updateTemplatesActions();
  } catch (e) {
    // silencioso: las plantillas son opcionales
  }
}



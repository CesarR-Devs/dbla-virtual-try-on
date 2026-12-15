(() => {
  const fitPoints = { bust: ['Busto', 'Bust'], waist: ['Cintura', 'Waist'],
    hips: ['Cadera', 'Hips'], length: ['Largo', 'Length'] };
  const fitLabels = { dress: ['Vestido terminado', 'Finished dress'], body: ['Clienta', 'Client'],
    ease: ['Holgura deseada', 'Desired ease'], visualize: ['Mostrar en la imagen', 'Show in image'] };

  function labelFor(input, spanish, english) {
    const label = document.createElement('label');
    const name = document.createElement('span');
    name.dataset.es = spanish;
    name.textContent = english;
    label.append(name, input);
    return label;
  }

  for (const [point, labels] of Object.entries(fitPoints)) {
    const group = document.createElement('fieldset');
    const legend = document.createElement('legend');
    [legend.dataset.es, legend.textContent] = labels;
    group.append(legend);
    for (const [field, label] of Object.entries(fitLabels)) {
      if (point === 'length' && field === 'ease') continue;
      const input = document.createElement('input');
      input.id = 'fit-' + point + '-' + field;
      input.type = field === 'visualize' ? 'checkbox' : 'text';
      if (input.type === 'text') {
        input.inputMode = 'decimal';
        input.maxLength = 12;
      }
      group.append(labelFor(input, ...label));
    }
    $('fit-fields').append(group);
  }
  $('fit-panel').oninput = () => { $('fit-report').replaceChildren(); };
  window.fitMeasurements = () => {
    if (!$('fit-panel').open) return null;
    const data = { unit: $('fit-unit').value };
    for (const point of Object.keys(fitPoints)) {
      data[point] = {};
      for (const field of Object.keys(fitLabels)) {
        const input = $('fit-' + point + '-' + field);
        if (input) data[point][field] = input.type === 'checkbox' ? input.checked : input.value.trim();
      }
    }
    return data;
  };
  window.resetFitPreview = () => {
    for (const input of $('fit-fields').querySelectorAll('input')) {
      input.value = input.type === 'checkbox' ? 'on' : '';
      input.checked = false;
    }
    $('fit-report').replaceChildren();
    $('fit-open').hidden = true;
    $('fit-panel').open = false;
  };
  $('fit-open').onclick = async () => {
    const result = await api().open_client_fit_sheet();
    if (result.error) $('fit-report').textContent = result.error;
  };
  $('fit-unit').onchange = () => {
    const unit = $('fit-unit');
    const scale = unit.value === 'cm' ? 2.54 : 1 / 2.54;
    for (const input of $('fit-fields').querySelectorAll('input[type=text]')) {
      const value = Number(input.value.trim().replace(',', '.'));
      if (input.value.trim() && Number.isFinite(value)) input.value = String(Number((value * scale).toFixed(4)));
    }
  };
  $('fit-compare').onclick = async () => {
    const data = await api().preview_client_fit(window.fitMeasurements());
    const target = $('fit-report');
    target.replaceChildren();
    if (data.error) {
      target.textContent = data.error;
      return;
    }
    for (const row of data.rows) {
      const line = document.createElement('p');
      const { gap, target: goal, change } = row.display;
      const show = (number) => (number > 0 ? '+' : '') + number + ' ' + data.unit;
      line.textContent = t(...fitPoints[row.point]) + ' · ' + (gap === null ?
        t('Sin medir', 'Not measured') : t('Cuerpo menos vestido ', 'Body minus dress ') + show(gap));
      if (change !== null) line.textContent += ' · ' + t('Objetivo ', 'Target ') + goal + ' ' + data.unit +
        ' · ' + t('Ajuste ', 'Change ') + show(change);
      target.append(line);
    }
  };

  const anchors = { 0: ['Frente · 0°', 'Front · 0°'], 90: ['Lateral · 90°', 'Side · 90°'],
    180: ['Espalda · 180°', 'Back · 180°'], 270: ['Lateral opuesto · 270°', 'Opposite side · 270°'] };
  const degrees = Array.from({ length: 36 }, (_, i) => i * 10);
  const bridge = (action, options = {}, id = project?.id) => api().dress_view_action(action, id || null, options);
  let project = null;
  let angle = 0;
  let busy = false;
  let stopBatch = false;
  let meshyReady = false;
  let modelLoaded = false;
  let modelFile = '';
  let modelUrl = '';
  let modulePromise;
  let nextMeshCheck = 0;
  let catalogKey = null;
  window.setDressViewCatalogKey = (key) => { catalogKey = key; };

  function notice(message) {
    $('views-feedback').textContent = message;
    $('views-feedback').hidden = !message;
  }

  function originalOptions(spanish, english, selected) {
    return [new Option(t(spanish, english), ''), ...project.sources.map(({ name, file }) =>
      new Option(name, file, false, file === selected))];
  }

  function translation() {
    for (const element of document.querySelectorAll('[data-es]')) {
      element.dataset.en ||= element.textContent.trim();
      element.textContent = t(element.dataset.es, element.dataset.en);
    }
  }

  window.applyDressViewPreferences = (settings) => {
    meshyReady = Boolean(settings.keys.meshy && settings.keys.meshy !== 'missing');
    const picker = $('views-engine');
    const previous = picker.value || generator;
    const engines = settings.generators.filter((engine) => engine !== 'chrome');
    picker.replaceChildren(...engines.map((engine) => new Option(engineLabels[engine], engine)));
    picker.value = engines.includes(previous) ? previous : 'manual';
    translation();
    updateControls();
  };

  window.refreshDressViewAttempts = async () => {
    const result = await bridge('list');
    if (result.error) { notice(result.error); return; }
    $('views-attempts').replaceChildren(new Option(t('Elige un intento…', 'Choose an attempt…'), ''), ...result.attempts.map(
      (item) => new Option(item.label + ' · ' + (item.mode === 'orbit' ? '360°' : '3D') + ' · ' + item.id.slice(0, 15),
        item.id, false, project?.id === item.id)));
  };

  const anchorAngles = Object.keys(anchors).map(Number);
  const frame = () => project?.frames[angle];
  const fullTurn = () => project && anchorAngles.every((value) => project.frames[value]?.approved);
  const mapSaved = () => Boolean(project && Object.keys(project.anchors).length);
  const canWork = () => mapSaved() && (Object.hasOwn(anchors, angle) || fullTurn());
  const meshRunning = () => ['PENDING', 'IN_PROGRESS'].includes(project?.task?.status);
  const meshSources = () => Array.from($('views-mesh-fields').querySelectorAll('select'), (picker) => picker.value).filter(Boolean);

  function updateControls() {
    for (const id of ['views-new-orbit', 'views-new-model', 'views-attempts']) $(id).disabled = busy;
    if (!project) return;
    const isOrbit = project.mode === 'orbit';
    $('views-open-export').hidden = !project.export;
    $('views-open-export').disabled = busy;
    if (isOrbit) {
      const rendered = Boolean(project.render_model);
      const count = degrees.filter((degree) => project.frames[degree]?.approved).length;
      $('views-gate').textContent = fullTurn() ?
        t(count + ' de 36 vistas aprobadas.', count + ' of 36 views approved.') :
        t('Aprueba las cuatro vistas iniciales para desbloquear el resto del giro.',
          'Approve the four starting views to unlock the rest of the turn.');
      for (const id of ['views-generate', 'views-import']) $(id).disabled = busy || !canWork();
      $('views-map').hidden = rendered;
      $('views-engine-label').hidden = rendered;
      $('views-model-turn-hint').hidden = !rendered;
      $('views-generate').textContent = rendered ? t('Renderizar vista', 'Render view') : t('Generar vista', 'Generate view');
      $('views-import').hidden = rendered;
      $('views-engine').disabled = busy;
      $('views-approve').disabled = busy || !canWork() || !frame();
      $('views-approve').textContent = frame()?.approved ? t('Retirar aprobación', 'Undo approval') : t('Aprobar vista', 'Approve view');
      const pending = Boolean(project.pending?.[angle]);
      $('views-open-run').hidden = !pending;
      $('views-copy-prompt').hidden = !pending;
      $('views-copy-download').hidden = !BROWSER.has(project.pending?.[angle]?.engine);
      for (const id of ['views-open-run', 'views-copy-prompt', 'views-copy-download']) $(id).disabled = busy;
      $('views-save-map').disabled = busy;
      $('views-batch').hidden = !rendered && !['openai', 'gemini'].includes($('views-engine').value);
      $('views-batch').textContent = rendered ? t('Renderizar vistas pendientes', 'Render missing views') :
        t('Generar vistas pendientes', 'Generate missing views');
      $('views-batch').disabled = busy || !mapSaved() ||
        (fullTurn() ? degrees : anchorAngles).every((degree) => project.frames[degree]);
      $('views-export').disabled = busy || count !== 36;
      $('views-export').textContent = t('Exportar visor de 360°', 'Export 360° viewer');
    } else {
      const task = project.task;
      const taskStatus = {
        PENDING: t('En cola', 'Queued'), IN_PROGRESS: t('En proceso', 'In progress'),
        SUCCEEDED: t('Completado', 'Complete'), FAILED: t('Falló', 'Failed'),
        CANCELED: t('Cancelado', 'Canceled'),
      };
      $('views-mesh-key').textContent = task ? 'Meshy · ' + (taskStatus[task.status] || task.status) + ' · ' + task.progress + '%' :
        (meshyReady ? t('Elige de una a cuatro fotos originales.', 'Choose one to four original photos.') :
          t('Agrega la clave de Meshy en Ajustes o importa un GLB.', 'Add a Meshy key in Settings or import a GLB.'));
      $('views-mesh-submit').disabled = busy || !meshyReady || meshRunning() ||
        !meshSources().length || !$('views-mesh-consent').checked;
      $('views-mesh-check').disabled = busy || !meshyReady || !task || task.downloaded;
      $('views-model-import').disabled = busy;
      $('views-model-approve').disabled = busy || !modelLoaded;
      $('views-model-turn').disabled = busy || !modelLoaded || !project.model?.approved;
      $('views-model-approve').textContent = project.model?.approved ? t('Retirar aprobación', 'Undo approval') :
        t('Aprobar modelo', 'Approve model');
      $('views-export').disabled = busy || !project.model?.approved;
      $('views-export').textContent = t('Exportar GLB', 'Export GLB');
    }
  }

  function renderAngleButtons() {
    $('views-angles').replaceChildren(...degrees.map((degree) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = degree + '°';
      button.dataset.status = project.frames[degree]?.approved ? 'approved' : project.frames[degree] ? 'review' : 'empty';
      button.setAttribute('aria-pressed', String(degree === angle));
      button.disabled = busy || (!Object.hasOwn(anchors, degree) && !fullTurn() && !project.frames[degree]);
      button.onclick = () => { void selectAngle(degree); };
      return button;
    }));
  }

  async function selectAngle(next, rebuild = true) {
    angle = next;
    if (rebuild) {
      for (const button of $('views-angles').children) {
        button.setAttribute('aria-pressed', String(button.textContent === angle + '°'));
      }
    }
    updateControls();
    const id = project.id;
    const current = frame();
    const status = current?.approved ? t('Aprobada', 'Approved') : current ? t('Por revisar', 'Needs review') :
      t('Sin imagen', 'No image');
    $('views-caption').textContent = angle + '° · ' + status +
      (current?.estimated || (!current && mapSaved() && !project.anchors[angle]) ? t(' · Vista estimada', ' · Estimated view') : '');
    const result = current ? await bridge('frame', { angle: next }, id) : {};
    if (id !== project.id || next !== angle || current !== frame()) return;
    const image = $('views-frame');
    if (result.preview) image.src = result.preview;
    else image.removeAttribute('src');
    image.hidden = !result.preview;
    $('views-no-frame').hidden = Boolean(result.preview);
  }

  function loadViewerModule() {
    modulePromise ||= new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'model-viewer.min.js';
      script.onload = resolve;
      script.onerror = reject;
      document.head.append(script);
    });
    return modulePromise;
  }

  async function modelBlob(id, file) {
    const chunks = [];
    let offset = 0;
    while (true) {
      const result = await bridge('model_chunk', { offset, file }, id);
      if (project.id !== id) return null;
      if (result.error) throw new Error(result.error);
      if (!result.size) break;
      chunks.push(Uint8Array.from(atob(result.bytes), (character) => character.charCodeAt(0)));
      offset += result.size;
    }
    return new Blob(chunks, { type: 'model/gltf-binary' });
  }

  async function showModel() {
    const model = project.model;
    const element = $('views-model');
    if ((model?.file || '') === modelFile) return;
    modelFile = model?.file || '';
    modelLoaded = false;
    element.removeAttribute('src');
    if (modelUrl) URL.revokeObjectURL(modelUrl);
    modelUrl = '';
    if (!model) return;
    const id = project.id;
    try {
      await loadViewerModule();
      const blob = await modelBlob(id, model.file);
      if (!blob || modelFile !== model.file) return;
      modelUrl = URL.createObjectURL(blob);
      element.src = modelUrl;
    } catch {
      notice(t('No se pudo abrir el visor de 3D.', 'Could not load the 3D viewer.'));
      modelFile = '';
    }
  }

  $('views-model').addEventListener('load', () => { modelLoaded = true; updateControls(); });
  $('views-model').addEventListener('error', () => {
    modelLoaded = false;
    updateControls();
    notice(t('Este modelo no se pudo mostrar. Intenta con otro GLB.', 'Could not display this model. Try another GLB.'));
  });

  async function applyProject(value, opening = false) {
    project = value;
    $('views-project').hidden = false;
    $('views-project-name').textContent = project.label;
    const isOrbit = project.mode === 'orbit';
    for (const id of ['views-orbit-display', 'views-orbit-controls']) $(id).hidden = !isOrbit;
    for (const id of ['views-model-display', 'views-model-controls']) $(id).hidden = isOrbit;
    if (opening) {
      angle = 0;
      $('views-sources').open = false;
      $('views-source-grid').replaceChildren();
      if (isOrbit) {
        $('views-map').open = !mapSaved();
        $('views-anchor-fields').replaceChildren(...Object.entries(anchors).map(([degree, label]) => {
          const picker = document.createElement('select');
          picker.id = 'views-anchor-' + degree;
          picker.replaceChildren(...originalOptions('Sin foto · Estimar', 'No photo · Estimate', project.anchors[degree]));
          return labelFor(picker, ...label);
        }));
        $('views-details').replaceChildren(...project.sources.map(({ name, file }) =>
          new Option(name, file, false, project.details.includes(file))));
      } else {
        $('views-mesh-fields').replaceChildren(...anchorAngles.map((degree, index) => {
          const picker = document.createElement('select');
          picker.replaceChildren(...originalOptions('Sin foto', 'No photo', project.task?.sources[index]));
          return labelFor(picker, ...anchors[degree]);
        }));
        $('views-mesh-consent').checked = false;
      }
      translation();
    }
    if (isOrbit) {
      renderAngleButtons();
      await selectAngle(angle, false);
    } else {
      await showModel();
    }
    updateControls();
  }

  async function operateViews(action) {
    if (busy) return;
    busy = true;
    notice('');
    updateControls();
    try {
      await action();
    } catch (error) {
      notice(error.message || String(error));
    } finally {
      busy = false;
      if (project?.mode === 'orbit') renderAngleButtons();
      updateControls();
    }
  }

  async function action(name, options = {}, opening = false) {
    const result = await bridge(name, options);
    if (result.error) throw new Error(result.error);
    if (result.project) await applyProject(result.project, opening);
    return result;
  }

  for (const mode of ['orbit', 'model']) {
    $('views-new-' + mode).onclick = () => operateViews(async () => {
      if ((await action('create', { mode, catalog_key: catalogKey }, true)).project) await window.refreshDressViewAttempts();
    });
  }
  $('views-attempts').onchange = () => operateViews(async () => {
    if (!$('views-attempts').value) return;
    const result = await bridge('load', {}, $('views-attempts').value);
    if (result.error) throw new Error(result.error);
    await applyProject(result.project, true);
  });
  $('views-sources').ontoggle = async () => {
    const grid = $('views-source-grid');
    if (!$('views-sources').open || grid.children.length || !project) return;
    const id = project.id;
    for (const { file, name } of project.sources) {
      const card = document.createElement('figure');
      const image = document.createElement('img');
      const caption = document.createElement('figcaption');
      image.alt = '';
      caption.textContent = name;
      card.append(image, caption);
      grid.append(card);
      const result = await bridge('source', { name: file }, id);
      if (id !== project.id) return;
      if (result.preview) image.src = result.preview;
    }
  };

  $('views-save-map').onclick = () => operateViews(async () => {
    const mapping = Object.fromEntries(anchorAngles.map((a) => [a, $('views-anchor-' + a).value]));
    const details = Array.from($('views-details').selectedOptions, (item) => item.value);
    const modified = anchorAngles.some((a) => mapping[a] !== project.anchors[a]) ||
      details.join('|') !== project.details.join('|');
    if (modified && Object.keys(project.frames).length && !window.confirm(t(
      'Cambiar las fotos reinicia la revisión de este giro. ¿Continuar?',
      'Changing the photos resets review for this turn. Continue?'))) return;
    await action('map', { anchors: mapping, details });
    $('views-map').open = false;
  });
  $('views-engine').onchange = updateControls;
  $('views-generate').onclick = () => operateViews(async () => {
    if (project.render_model) {
      await renderTurn([angle]);
      return;
    }
    const result = await action('generate', { angle, engine: $('views-engine').value });
    if (result.download) {
      const draft = result.browser?.prepared ? t(`Borrador listo en ${site($('views-engine').value)}.`, `Draft ready in ${site($('views-engine').value)}.`) :
        t('Abre la carpeta del trabajo para usar el prompt y las fotos.', 'Open the job folder for the prompt and photos.');
      const save = result.browser?.automatic_download
        ? t('Pulsa Enviar y deja la pestaña abierta. DBLA descargará la imagen en',
          'Click Send and leave the tab open. DBLA will download the image to')
        : t('Genera y guarda la imagen aquí:', 'Generate and save the image here:');
      notice(draft + ' ' + save + ' ' + result.download);
    } else if (result.staged) {
      notice(t('Archivos preparados en ', 'Files prepared in ') + result.staged);
    }
  });
  $('views-batch').onclick = () => operateViews(async () => {
    const engine = $('views-engine').value;
    const queue = (fullTurn() ? degrees : anchorAngles).filter((degree) => !project.frames[degree]);
    if (project.render_model) {
      await renderTurn(queue);
      return;
    }
    if (!window.confirm(t('Generar con API. Puede consumir créditos por vista. ¿Continuar?',
      'Generate with the API? Each view may use credits.'))) return;
    stopBatch = false;
    $('views-stop').hidden = false;
    $('views-stop').disabled = false;
    try {
      for (const [index, degree] of queue.entries()) {
        if (stopBatch) break;
        notice(t('Generando ', 'Generating ') + (index + 1) + ' / ' + queue.length + ' · ' + degree + '°');
        await action('generate', { angle: degree, engine });
      }
    } finally {
      $('views-stop').hidden = true;
    }
    notice(stopBatch ? t('Lote detenido. Las vistas terminadas se guardaron.', 'Batch stopped. Completed views were saved.') :
      t('Vistas generadas. Revísalas antes de exportar.', 'Views generated. Review them before exporting.'));
  });
  $('views-stop').onclick = () => { stopBatch = true; $('views-stop').disabled = true; };
  $('views-import').onclick = () => operateViews(() => action('import_frame', { angle }));
  $('views-approve').onclick = () => operateViews(() => action('approve_frame', { angle, approve: !frame()?.approved }));
  $('views-open-run').onclick = () => operateViews(() => action('open_run', { angle }));
  $('views-copy-prompt').onclick = () => operateViews(async () => {
    await action('copy_prompt', { angle });
    notice(t('Prompt copiado.', 'Prompt copied.'));
  });
  $('views-copy-download').onclick = () => operateViews(async () => {
    await action('copy_download', { angle });
    notice(t('Ruta copiada.', 'Path copied.'));
  });
  $('views-mesh-fields').onchange = () => { $('views-mesh-consent').checked = false; updateControls(); };
  $('views-mesh-consent').onchange = updateControls;
  $('views-mesh-submit').onclick = () => operateViews(() => action('mesh_submit', {
    sources: meshSources(), consent: $('views-mesh-consent').checked,
  }));
  $('views-mesh-check').onclick = () => operateViews(() => action('mesh_check'));
  $('views-model-import').onclick = () => operateViews(() => action('import_model'));
  $('views-model-approve').onclick = () => operateViews(() => action('approve_model', {
    file: project.model.file, approve: !project.model.approved,
  }));
  $('views-model-turn').onclick = () => operateViews(async () => {
    const front = $('views-model').getCameraOrbit().theta * 180 / Math.PI;
    await action('derive_orbit', { front: front % 360 }, true);
    await window.refreshDressViewAttempts();
    await renderTurn(anchorAngles);
  });
  $('views-export').onclick = () => operateViews(async () => {
    const result = await action('export');
    notice(t('Guardado en ', 'Saved to ') + result.path);
  });
  $('views-open-export').onclick = () => operateViews(() => action('open_export'));

  async function renderTurn(queue) {
    const reference = project.render_model;
    await loadViewerModule();
    const blob = await modelBlob(project.id, reference.file);
    if (!blob) return;
    const source = URL.createObjectURL(blob);
    const viewer = document.createElement('model-viewer');
    viewer.className = 'views-renderer';
    viewer.setAttribute('aria-hidden', 'true');
    const pendingLoad = new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('The 3D model did not load for rendering.')), 20000);
      viewer.addEventListener('load', () => { clearTimeout(timer); resolve(); }, { once: true });
      viewer.addEventListener('error', () => {
        clearTimeout(timer);
        reject(new Error('The 3D model could not be rendered.'));
      }, { once: true });
    });
    document.body.append(viewer);
    viewer.src = source;
    stopBatch = false;
    $('views-stop').hidden = queue.length < 2;
    $('views-stop').disabled = false;
    try {
      await pendingLoad;
      for (const degree of queue) {
        if (stopBatch) break;
        notice(t('Renderizando ', 'Rendering ') + degree + '°');
        viewer.cameraOrbit = reference.front + degree + 'deg 90deg auto';
        viewer.jumpCameraToGoal();
        await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const screenshot = await viewer.toBlob({ mimeType: 'image/png' });
        const capture = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result.split(',')[1]);
          reader.onerror = reject;
          reader.readAsDataURL(screenshot);
        });
        await action('render_frame', { angle: degree, capture });
      }
      notice(t('Vistas guardadas para revisión.', 'Rendered views saved for review.'));
    } finally {
      $('views-stop').hidden = true;
      viewer.remove();
      URL.revokeObjectURL(source);
    }
  }

  function stepAngle(delta) {
    if (busy) return;
    const available = degrees.filter((degree) => (fullTurn() || Object.hasOwn(anchors, degree)) && project.frames[degree]);
    if (!available.length) return;
    const index = available.indexOf(angle);
    void selectAngle(available[(index + delta + available.length) % available.length]);
  }
  const preview = $('views-image');
  let drag;
  preview.onkeydown = (event) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    event.preventDefault();
    stepAngle(event.key === 'ArrowRight' ? 1 : -1);
  };
  preview.onpointerdown = (event) => { drag = event.clientX; preview.setPointerCapture(event.pointerId); };
  preview.onpointerup = preview.onpointercancel = () => { drag = undefined; };
  preview.onpointermove = (event) => {
    if (drag === undefined || Math.abs(drag - event.clientX) < 22) return;
    stepAngle(drag > event.clientX ? 1 : -1);
    drag = event.clientX;
  };
  window.setInterval(async () => {
    if (busy || $('views-view').hidden || !project) return;
    if (project.mode === 'model') {
      if (meshyReady && meshRunning() && Date.now() >= nextMeshCheck) {
        nextMeshCheck = Date.now() + 12000;
        await operateViews(() => action('mesh_check'));
      }
      return;
    }
    const pendingAngle = angle;
    if (!BROWSER.has(project.pending?.[pendingAngle]?.engine) || !canWork()) return;
    const id = project.id;
    busy = true;
    try {
      const result = await bridge('download_frame', { angle: pendingAngle }, id);
      if (result.project && project.id === id) {
        await applyProject(result.project);
        notice(t('Imagen descargada y lista para revisar.', 'Downloaded image ready for review.'));
      } else if (result.error || result.multiple) {
        notice(result.error || t('Hay varias descargas. Usa Importar imagen.', 'Multiple downloads. Use Import image.'));
      }
    } finally {
      busy = false;
      renderAngleButtons();
      updateControls();
    }
  }, 4500);
  translation();
})();

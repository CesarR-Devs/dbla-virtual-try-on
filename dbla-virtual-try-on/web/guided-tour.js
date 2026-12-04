(() => {
  const dialog = $('guided-tour');
  const demo = $('tour-demo');
  let step = 0;
  let furthest = 0;
  let zoom = false;
  let regenerated = false;
  let completed = false;
  let returnFocus;

  const instructions = [
    ['Elige el ángulo', 'Choose an angle',
      'En el vestido de práctica, elige Detalle de espalda.',
      'On this practice dress, choose Back detail.'],
    ['Abre el resultado', 'Open the result',
      'Pulsa Revisar resultado para ver las dos imágenes juntas.',
      'Click Review result to see the images side by side.'],
    ['Compara el encuadre', 'Compare the framing',
      'Fíjate en el escote de espalda. Pulsa Acercar ambas para examinar el mismo detalle en las dos imágenes.',
      'Find the back neckline. Click Zoom both to inspect the same detail in both images.'],
    ['Aprueba la muestra', 'Approve the sample',
      'Pulsa Aprobar y guardar para practicar cómo guardar una imagen revisada.',
      'Click Approve & save to practice saving a reviewed image.'],
    ['Encuentra la imagen aprobada', 'Find the approved image',
      'Pulsa Abrir archivos terminados para ver dónde aparecería el archivo.',
      'Click Open finished files to see where the image would appear.'],
  ];

  function button(label, action, primary = false) {
    const result = document.createElement('button');
    result.type = 'button';
    result.className = primary ? 'button primary' : 'button';
    result.textContent = label;
    result.onclick = action;
    return result;
  }

  function picture(crop) {
    const image = document.createElement('span');
    image.className = crop ? 'tour-photo tour-detail' : 'tour-photo';
    image.setAttribute('aria-hidden', 'true');
    for (const shape of ['body', 'skirt', 'trim']) {
      const part = document.createElement('span');
      part.className = 'tour-photo-' + shape;
      image.append(part);
    }
    return image;
  }

  function advance() {
    furthest = Math.max(furthest, step + 1);
    render(true);
  }

  async function remember() {
    $('tour-invite').hidden = true;
    try {
      const response = await api().mark_guided_tour_seen();
      if (response.error) console.warn(response.error);
    } catch (error) {
      console.warn(error);
    }
  }

  function render(focusNext = false) {
    const [esTitle, enTitle, esText, enText] = instructions[step];
    $('tour-title').textContent = t(esTitle, enTitle);
    $('tour-position').textContent = t('Práctica · ', 'Practice · ') + (step + 1) + ' / ' + instructions.length;
    $('tour-instruction').textContent = t(esText, enText);
    $('tour-feedback').textContent = '';
    $('tour-next').textContent = step === 4 ? t('Terminar', 'Finish') : t('Siguiente', 'Next');
    $('tour-next').disabled = furthest <= step;
    $('tour-prev').disabled = step === 0;
    demo.replaceChildren();

    if (step === 0) {
      const gallery = document.createElement('div');
      gallery.className = 'tour-gallery';
      const front = button(t('Frente', 'Front'), () => {
        $('tour-feedback').textContent = t('Ahora elige Detalle de espalda.', 'Now choose Back detail.');
      });
      front.prepend(picture(false));
      const detail = button(t('Detalle de espalda', 'Back detail'), advance);
      detail.prepend(picture(true));
      detail.setAttribute('aria-pressed', String(furthest > step));
      gallery.append(front, detail);
      demo.append(gallery);
    } else if (step === 1) {
      demo.append(button(t('Revisar resultado', 'Review result'), advance, true));
    } else if (step === 2 || step === 3) {
      const comparison = document.createElement('div');
      comparison.className = zoom ? 'tour-comparison tour-zoom' : 'tour-comparison';
      for (const [index, title] of [t('Original'), t('Resultado', 'Result')].entries()) {
        const pane = document.createElement('figure');
        const name = document.createElement('figcaption');
        name.textContent = title;
        pane.append(name, picture(index === 0 || regenerated || step === 3));
        comparison.append(pane);
      }
      demo.append(comparison);
      if (step === 2) {
        demo.append(button(t('Acercar ambas', 'Zoom both'), () => {
          zoom = !zoom;
          advance();
          $('tour-feedback').textContent = t('Las dos imágenes se acercan juntas.', 'Both images zoom together.');
        }));
        demo.append(button(t('Regenerar esta vista', 'Regenerate this view'), () => {
          regenerated = true;
          advance();
          $('tour-feedback').textContent = t('La imagen de práctica ahora conserva el primer plano.',
            'The practice result now keeps the close-up.');
        }));
      } else {
        const approve = button(t('Aprobar y guardar', 'Approve & save'), advance, true);
        approve.disabled = furthest > step;
        demo.append(approve);
        if (approve.disabled) $('tour-feedback').textContent = t('Imagen de práctica aprobada.', 'Practice image approved.');
      }
    } else {
      demo.append(button(t('Abrir archivos terminados', 'Open finished files'), advance, true));
      if (furthest > step) {
        const filename = document.createElement('p');
        filename.className = 'tour-sample-path';
        filename.textContent = 'Outbound / Practice Set / Dress 03 / back-detail.jpg';
        demo.append(filename);
        $('tour-feedback').textContent = t('Esta es una ubicación de práctica.', 'This is a practice location.');
      }
    }
    if (focusNext) $('tour-next').focus();
  }

  function start() {
    if (dialog.open) return;
    returnFocus = document.activeElement;
    if ($('help-dialog').open) {
      $('help-dialog').close();
      returnFocus = $('open-help');
    }
    step = 0;
    furthest = 0;
    zoom = false;
    regenerated = false;
    completed = false;
    render();
    dialog.showModal();
    $('tour-title').focus();
  }

  $('take-tour').onclick = start;
  $('help-tour').onclick = start;
  $('skip-tour').onclick = () => {
    void remember();
    $('dress-continue').focus();
  };
  $('tour-exit').onclick = () => dialog.close();
  $('tour-prev').onclick = () => {
    step -= 1;
    render();
    $('tour-title').focus();
  };
  $('tour-next').onclick = () => {
    if (step === instructions.length - 1) {
      completed = true;
      dialog.close();
    } else {
      step += 1;
      render();
      $('tour-title').focus();
    }
  };
  dialog.addEventListener('close', () => {
    if (completed) void remember();
    if (completed && returnFocus === $('take-tour')) $('dress-continue').focus();
    else returnFocus?.focus();
  });

  window.applyTourPreferences = (settings) => {
    $('tour-invite').hidden = Boolean(settings.guided_tour_seen);
  };
})();

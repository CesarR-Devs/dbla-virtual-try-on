(() => {
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const visible = node => node && node.getClientRects().length > 0;
  const normalize = value => value.replace(/\s+/g, ' ').trim();
  const composer = () => [...document.querySelectorAll(
    '#prompt-textarea, .ProseMirror[contenteditable=true], [contenteditable=true][role=textbox]'
  )].find(visible);

  async function send(action, data = {}) {
    const result = await chrome.runtime.sendMessage({ action, ...data });
    if (result.error) throw new Error(result.error);
    return result;
  }

  function emptyEditor() {
    if (location.pathname !== '/' || document.hidden) return null;
    const editor = composer();
    const form = editor?.closest('form');
    if (!form || editor.innerText.trim() || form.querySelector('img, [data-testid*="attachment"], [data-testid*="file-chip"]')) return null;
    if (document.querySelector('[role=dialog], iframe[src*="challenges.cloudflare.com"]')) return null;
    if ([...document.querySelectorAll('button, a')].some(node =>
      visible(node) && /^(log in|sign in|iniciar sesión)$/i.test(node.innerText.trim()))) return null;
    return editor;
  }

  async function prepare(job) {
    const files = new DataTransfer();
    for (const [index, name] of job.names.entries()) {
      const { bytes } = await send('photo', { id: job.id, index });
      const buffer = Uint8Array.from(atob(bytes), c => c.charCodeAt(0));
      files.items.add(new File([buffer], name, { type: name.endsWith('.png') ? 'image/png' : 'image/jpeg' }));
    }
    const editor = emptyEditor();
    if (!editor) throw new Error('Editor occupied');
    const input = [...document.querySelectorAll('input[type=file]:not([disabled])')].find(node =>
      /^(attach photos|adjuntar fotos|upload photos)$/i.test(node.getAttribute('aria-label')));
    editor.focus();
    document.execCommand('insertText', false, job.prompt);
    if (normalize(editor.innerText) !== normalize(job.prompt)) throw new Error('Check draft');
    if (input && (input.multiple || files.files.length === 1)) {
      input.files = files.files;
      input.dispatchEvent(new Event('change', { bubbles: true }));
    } else {
      editor.dispatchEvent(new ClipboardEvent('paste', { clipboardData: files, bubbles: true, cancelable: true }));
    }
    for (let attempt = 0; attempt < 80; attempt++) {
      await pause(400);
      const current = composer();
      const form = current?.closest('form');
      const previews = form ? [...form.querySelectorAll('img')].filter(visible) : [];
      if (previews.length === job.names.length && normalize(current.innerText) === normalize(job.prompt)) {
        await dblaReady(job, send, () => {
          const fresh = composer();
          const scope = fresh?.closest('form');
          if (location.pathname !== '/' || !scope || normalize(fresh.innerText) !== normalize(job.prompt) ||
              [...scope.querySelectorAll('img')].filter(visible).length !== job.names.length) return null;
          const buttons = [...scope.querySelectorAll(
            'button[data-testid="send-button"], button[aria-label="Send prompt" i], button[aria-label="Enviar mensaje" i], ' +
            'button[aria-label="Send" i], button[aria-label="Enviar" i]'
          )].filter(visible);
          return buttons.length === 1 ? buttons[0] : null;
        });
        return;
      }
    }
    throw new Error('Check attachments');
  }

  async function poll() {
    let job;
    try {
      if (location.hash === '#dbla-recover' && location.pathname.startsWith('/c/')) {
        job = await send('recover');
        if (job.id) await dblaWatchResult(job, 'chatgpt', send);
        return;
      }
      if (!emptyEditor()) return;
      job = await send('claim');
      if (!job.id) return;
      await prepare(job);
      await dblaWatchResult(job, 'chatgpt', send);
    } catch {
      if (job?.id) await send('manual', { id: job.id }).catch(() => {});
    } finally {
      if (chrome.runtime?.id && location.hash !== '#dbla-recover') setTimeout(poll, 1200);
    }
  }
  poll();
})();

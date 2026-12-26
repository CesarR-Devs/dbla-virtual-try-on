(() => {
  const SITE = 'gemini';
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const visible = node => node && node.getClientRects().length > 0;
  const normalize = value => value.replace(/\s+/g, ' ').trim();
  const composer = () => [...document.querySelectorAll(
    'rich-textarea [contenteditable=true], div[contenteditable=true][role=textbox]'
  )].find(visible);
  const container = editor => editor.closest('input-area-v2, .input-area, form') ?? editor.parentElement;
  const images = box => [...box.querySelectorAll('img')].filter(visible);

  async function send(action, data = {}) {
    const result = await chrome.runtime.sendMessage({ action, site: SITE, ...data });
    if (result.error) throw new Error(result.error);
    return result;
  }

  function emptyEditor() {
    if (!/^(\/u\/\d+)?\/app\/?$/.test(location.pathname) || document.hidden) return null;
    const editor = composer();
    if (!editor || editor.innerText.trim() || images(container(editor)).length) return null;
    if ([...document.querySelectorAll('[role=dialog]')].some(visible)) return null;
    if ([...document.querySelectorAll('button, a')].some(node =>
      visible(node) && /^(sign in|iniciar sesión|acceder)$/i.test(node.innerText.trim()))) return null;
    return editor;
  }

  async function prepare(job) {
    const deadline = Date.now() + 30000;
    const files = new DataTransfer();
    for (const [index, name] of job.names.entries()) {
      const { bytes } = await send('photo', { id: job.id, index });
      const buffer = Uint8Array.from(atob(bytes), c => c.charCodeAt(0));
      files.items.add(new File([buffer], name, { type: name.endsWith('.png') ? 'image/png' : 'image/jpeg' }));
    }
    const editor = emptyEditor();
    if (!editor) throw new Error('Editor occupied');
    editor.focus();
    document.execCommand('insertText', false, job.prompt);
    if (normalize(editor.innerText) !== normalize(job.prompt)) throw new Error('Check draft');
    const attached = async until => {
      while (Date.now() < until) {
        await pause(400);
        const current = composer();
        const count = current ? images(container(current)).length : 0;
        if (count > job.names.length) throw new Error('Too many attachments');
        if (current && count === job.names.length && normalize(current.innerText) === normalize(job.prompt)) return true;
      }
      return false;
    };
    editor.dispatchEvent(new ClipboardEvent('paste', { clipboardData: files, bubbles: true, cancelable: true }));
    if (!await attached(Math.min(Date.now() + 4000, deadline))) {
      // A late paste must not be attached a second time by the drop.
      const box = container(composer() ?? editor);
      if (!images(box).length) {
        box.dispatchEvent(new DragEvent('dragover', { dataTransfer: files, bubbles: true, cancelable: true }));
        box.dispatchEvent(new DragEvent('drop', { dataTransfer: files, bubbles: true, cancelable: true }));
      }
      if (!await attached(deadline)) throw new Error('Check attachments');
    }
    await dblaReady(job, send, () => {
      const fresh = composer();
      if (!/^(\/u\/\d+)?\/app\/?$/.test(location.pathname) || !fresh ||
          normalize(fresh.innerText) !== normalize(job.prompt) ||
          images(container(fresh)).length !== job.names.length) return null;
      return container(fresh).querySelector('button.send-button, button[aria-label="Send message" i], button[aria-label="Enviar mensaje" i]');
    });
  }

  async function poll() {
    let job;
    try {
      if (!emptyEditor()) return;
      job = await send('claim');
      if (!job.id) return;
      await prepare(job);
      await dblaWatchResult(job, 'gemini', send);
    } catch {
      if (job?.id) await send('manual', { id: job.id }).catch(() => {});
    } finally {
      if (chrome.runtime?.id) setTimeout(poll, 1200);
    }
  }
  poll();
})();

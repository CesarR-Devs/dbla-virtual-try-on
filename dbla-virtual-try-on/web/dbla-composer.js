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
      if (previews.length >= job.names.length && normalize(current.innerText) === normalize(job.prompt)) {
        await send('ready', { id: job.id, count: job.names.length });
        return;
      }
    }
    throw new Error('Check attachments');
  }

  async function saveResult(job) {
    let conversation;
    const deadline = Date.now() + 1800000;
    while (Date.now() < deadline) {
      await pause(2000);
      if (!location.pathname.startsWith('/c/')) continue;
      conversation ??= location.pathname;
      if (location.pathname !== conversation) break;
      const previews = document.querySelectorAll('[data-testid="generated-image-preview"] img');
      if (previews.length > 1) break;
      const image = previews[0];
      if (!image?.complete || !image.naturalWidth) continue;
      const compact = text => text.replace(/[^a-z0-9]/gi, '').toLowerCase();
      if (!compact(document.body.innerText).includes(compact(job.prompt))) continue;
      const source = new URL(image.currentSrc);
      if (source.origin !== location.origin && !source.hostname.endsWith('.oaiusercontent.com')) break;
      const response = await fetch(source, { credentials: 'same-origin' });
      if (!response.ok) break;
      const blob = await response.blob();
      if (!blob.type.startsWith('image/') || blob.size > 40 * 1024 * 1024) break;
      const encoded = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.onerror = reject;
        reader.readAsDataURL(blob);
      });
      await send('result', { id: job.id, image: encoded });
      return;
    }
    throw new Error('Choose result manually');
  }

  async function poll() {
    let job;
    try {
      if (!emptyEditor()) return;
      job = await send('claim');
      if (!job.id) return;
      await prepare(job);
      await saveResult(job);
    } catch {
      if (job?.id) await send('manual', { id: job.id }).catch(() => {});
    } finally {
      if (chrome.runtime?.id) setTimeout(poll, 1200);
    }
  }
  poll();
})();

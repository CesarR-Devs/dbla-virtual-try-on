// This file is installed with a private key for the local Windows user.
const SITES = { 'https://chatgpt.com': 'chatgpt', 'https://gemini.google.com': 'gemini' };

async function request(message, sender) {
  const site = sender.tab && sender.frameId === 0 ? SITES[new URL(sender.url).origin] : undefined;
  if (!site) throw new Error('Unexpected sender');
  const { action, ...rest } = message;
  const data = { ...rest, site };
  if (!['claim', 'recover', 'photo', 'ready', 'manual', 'result'].includes(action)) throw new Error('Unknown action');
  if (action === 'recover') {
    if (site !== 'chatgpt') return {};
    data.path = new URL(sender.url).pathname;
  }
  if (action === 'claim') {
    const path = new URL(sender.url).pathname;
    const newChat = site === 'gemini' ? /^(\/u\/\d+)?\/app\/?$/.test(path) : path === '/';
    if (!sender.tab.active || !newChat) return {};
  }
  const headers = { 'X-DBLA': '__DBLA_KEY__', 'X-Build': '__DBLA_BUILD__' };
  let body;
  if (action === 'result') {
    headers['X-Job'] = data.id;
    headers['X-Site'] = site;
    if (data.source) {
      const url = new URL(data.source);
      const cdn = site === 'gemini' ? '.googleusercontent.com' : '.oaiusercontent.com';
      if (url.protocol !== 'https:' || !url.hostname.endsWith(cdn) || url.port) throw new Error('Unexpected source');
      const image = await fetch(url, { credentials: 'include', redirect: 'error', signal: AbortSignal.timeout(15000) });
      if (!image.ok || !image.headers.get('Content-Type')?.startsWith('image/') ||
          Number(image.headers.get('Content-Length')) > 40 * 1024 * 1024) throw new Error('Invalid image');
      body = await image.blob();
      if (!body.size || body.size > 40 * 1024 * 1024) throw new Error('Invalid image size');
    } else {
      body = Uint8Array.from(atob(data.image), c => c.charCodeAt(0));
    }
  } else {
    body = JSON.stringify(data);
  }
  const response = await fetch('http://127.0.0.1:47836/' + action, {
    method: 'POST', headers, body, redirect: 'error', signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) throw new Error('DBLA unavailable');
  const result = await response.json();
  if (result.id) await chrome.windows.update(sender.tab.windowId, { focused: true }).catch(() => {});
  return result;
}

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  request(message, sender).then(respond, () => respond({ error: 'offline' }));
  return true;
});

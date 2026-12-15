// This file is installed with a private key for the local Windows user.
async function request(message, sender) {
  if (!sender.tab || sender.frameId !== 0 || new URL(sender.url).origin !== 'https://chatgpt.com') {
    throw new Error('Unexpected sender');
  }
  const { action, ...data } = message;
  if (!['claim', 'photo', 'ready', 'manual', 'result'].includes(action)) throw new Error('Unknown action');
  if (action === 'claim' && (!sender.tab.active || new URL(sender.url).pathname !== '/')) return {};
  const headers = { 'X-DBLA': '__DBLA_KEY__' };
  let body;
  if (action === 'result') {
    headers['X-Job'] = data.id;
    body = Uint8Array.from(atob(data.image), c => c.charCodeAt(0));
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

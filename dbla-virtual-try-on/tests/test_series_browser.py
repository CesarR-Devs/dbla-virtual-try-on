"""Offline tests of Google Chrome, the unpacked extension and the studio UI."""
import asyncio
import base64
import threading
from dataclasses import replace
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app import chrome_bridge
from app.chrome_connection import chrome_path
from app.generators import chatgpt_web
from app.window import Api

WEB = Path(__file__).resolve().parents[1] / "web"
KEY = "set/E2343"

# A collapsed prompt, an input image, two copies of the same output, and a delayed send button.
FAKE_SITE = r"""
<form>
  <div role="textbox" id="prompt-textarea" contenteditable="true"></div>
  <input type="file" accept="image/*" hidden>
  <button type="button" data-testid="send-button" class="send-button" disabled>Send</button>
</form>
<script>
const gemini = location.hostname === 'gemini.google.com';
const box = document.querySelector('[role=textbox]');
const button = document.querySelector('button');
if (!gemini) {
  button.removeAttribute('data-testid');
  button.setAttribute('aria-label', ANGLE === 2 ? 'Enviar' : 'Send');
}
document.querySelector("input").onchange = event => {
  const img = new Image();
  img.src = URL.createObjectURL(event.target.files[0]);
  button.before(img);
  setTimeout(() => button.disabled = false, 900);
};
box.onpaste = event => {
  event.preventDefault();
  for (const file of event.clipboardData.files) {
    const img = new Image();
    img.src = URL.createObjectURL(file);
    button.before(img);
  }
  setTimeout(() => button.disabled = false, 900);
};
button.onclick = () => {
  const user = document.createElement(gemini ? 'user-query' : 'section');
  user.dataset.messageAuthorRole = 'user';
  user.textContent = box.innerText.slice(0, 220);
  user.append(document.querySelector('form img'));
  const response = document.createElement(gemini ? 'generated-image' : 'section');
  response.dataset.messageAuthorRole = 'assistant';
  document.body.replaceChildren(user, response);
  history.pushState({}, '', gemini ? '/app/job' : '/c/job');
  if (!gemini) {
    const form = document.createElement('form');
    form.innerHTML = '<button aria-label="Stop">Stop</button>';
    document.body.append(form);
    setTimeout(() => history.replaceState({}, '', '/c/final'), 550);
    setTimeout(() => form.remove(), 1050);
  }
  const canvas = document.createElement('canvas');
  canvas.width = 300 + ANGLE;
  canvas.height = 480;
  canvas.toBlob(blob => {
    const src = URL.createObjectURL(blob);
    for (let i = 0; i < 2; i++) {
      const img = new Image();
      if (!gemini) img.alt = 'Generated image';
      img.src = src;
      response.append(img);
    }
  });
};
</script>
"""


@pytest.mark.parametrize("site", ["chatgpt", "gemini"])
@pytest.mark.parametrize("installed_chrome", [True, False], ids=["google-chrome", "unpacked-extension"])
def test_full_series_in_browser(tree, monkeypatch, site, installed_chrome):
    playwright = pytest.importorskip("playwright.async_api")
    engine = site + "_web"
    api = Api(replace(tree.settings, generator=engine, default_language="en"))
    monkeypatch.setattr(api._preferences, "key", lambda *_: None)
    monkeypatch.setattr(api._preferences, "key_status", lambda *_: "missing")
    bridge = chrome_bridge.ChromeBridge()
    monkeypatch.setattr(chrome_bridge, "bridge", bridge)
    monkeypatch.setattr(chatgpt_web, "bridge", bridge)
    extension = tree.root / "extension"
    bridge.token = chrome_bridge.install_files(extension)
    server = ThreadingHTTPServer(("127.0.0.1", 0), chrome_bridge.Handler)
    server.bridge = bridge
    worker = extension / "worker.js"
    worker.write_text(worker.read_text().replace(":47836/", f":{server.server_port}/"))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    async def run():
        async with playwright.async_playwright() as pw:
            if installed_chrome:
                if not chrome_path():
                    pytest.skip("Google Chrome not installed")
                context = await pw.chromium.launch_persistent_context(
                    tree.root / "browser", executable_path=str(chrome_path()), headless=True)
            else:
                if not Path(pw.chromium.executable_path).exists():
                    pytest.skip("Install Playwright Chromium to test the unpacked extension")
                context = await pw.chromium.launch_persistent_context(
                    tree.root / "browser", channel="chromium", headless=True,
                    args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
                )
            tabs = []
            errors = []
            loop = asyncio.get_running_loop()
            url = chatgpt_web.GEMINI_URL if site == "gemini" else chatgpt_web.CHATGPT_URL

            async def fake_route(route):
                if route.request.url == url:
                    await route.fulfill(content_type="text/html", body=FAKE_SITE.replace("ANGLE", str(len(tabs))))
                else:
                    await route.abort()

            # Installed Chrome does not load unpacked extensions by command line.
            # Substitute only the runtime message channel here. The second variant
            # runs the unmodified extension with the real worker and HTTP server.
            def transport(message):
                action = message.pop("action")
                message["site"] = site
                if action == "result":
                    message["image"] = base64.b64decode(message["image"])
                return bridge.handle("/" + action, message)

            async def open_tab():
                tab = await context.new_page()
                tabs.append(tab)
                tab.on("pageerror", lambda err: errors.append(str(err)))
                await tab.route("**/*", fake_route)
                await tab.goto(url)
                if installed_chrome:
                    await tab.expose_function("transport", transport)
                    await tab.evaluate("window.chrome.runtime = {id: 'test', sendMessage: window.transport}")
                    await tab.add_script_tag(path=extension / "result.js")
                    await tab.add_script_tag(path=extension / ("gemini.js" if site == "gemini" else "composer.js"))

            def launch(cmd):
                assert cmd == [str(chatgpt_web.chrome_path()), url]
                asyncio.run_coroutine_threadsafe(open_tab(), loop).result(timeout=10)

            monkeypatch.setattr(chatgpt_web, "subprocess", SimpleNamespace(Popen=launch))
            if not installed_chrome:
                monkeypatch.setattr(chatgpt_web, "chrome_path", lambda: Path("test-chrome"))
            monkeypatch.setattr(chatgpt_web, "start_chatgpt_chrome", lambda *_: pytest.fail("Unexpected fallback"))

            async def call(method, args):
                assert not method.startswith("_")
                return await asyncio.to_thread(getattr(api, method), *args)

            page = context.pages[0]
            page.on("pageerror", lambda err: errors.append(str(err)))
            if not installed_chrome:
                # Verify that an extension notification alone drives the comparison.
                await page.add_init_script("""const interval = window.setInterval;
                    window.setInterval = (fn, ms, ...args) => fn.name === 'checkDownloads' ? 0 : interval(fn, ms, ...args);""")
                def notify():
                    asyncio.run_coroutine_threadsafe(
                        page.evaluate("window.dispatchEvent(new Event('dbla-download'))"), loop).result(10)
                bridge.on_download = notify
            await page.expose_function("studio", call)
            await page.goto((WEB / "index.html").as_uri())
            await page.evaluate("""() => {
                window.pywebview = {api: new Proxy({}, {get: (_, name) =>
                    name === 'confirm_studio_ready' ? undefined : (...args) => studio(name, args)})};
                dispatchEvent(new Event('pywebviewready'));
            }""")
            try:
                await page.locator('button[data-key="set/E2343"]').click(timeout=8000)
                await page.locator("#dress-continue").click(timeout=5000)
                if site == "chatgpt" and not installed_chrome:
                    await open_tab()
                    for _ in range(60):
                        if site in bridge.last_seen:
                            break
                        await asyncio.sleep(.1)
                    assert site in bridge.last_seen
                await page.locator("#catalog-series-start").click(timeout=5000)
                if installed_chrome and site == "gemini":
                    await page.wait_for_function("!busy && catalogSeries.waiting")
                    await page.locator('button[data-key="set/a.jpg"]').click()
                    for _ in range(200):
                        if len(api.catalog_series(KEY)["results"]) == 3:
                            break
                        await asyncio.sleep(.2)
                    assert len(api.catalog_series(KEY)["results"]) == 3
                    assert not await page.locator("#img-result").get_attribute("src")
                    await page.locator('button[data-key="set/E2343"]').click()
                    await page.locator("#dress-continue").click()
                for i in range(1, 4):
                    if installed_chrome and site == "gemini":
                        await page.locator("#catalog-series-results button").nth(i - 1).click()
                    await page.wait_for_function(
                        "i => document.querySelector('#img-result').naturalWidth === 300 + i",
                        arg=i, timeout=22000)
                    assert await page.locator("#img-result").is_visible()
                    assert await page.locator("#img-original").is_visible()
                    series = api.catalog_series(KEY)
                    assert series["angles"][i-1] in await page.locator("#catalog-original-caption").inner_text()
                    assert len(series["results"]) >= i
                assert len(tabs) == 3 and not series["waiting"] and not errors
                assert not await page.locator("#btn-approve").is_enabled()
                await page.locator("#catalog-series-results button").nth(1).click()
                await page.wait_for_function("document.querySelector('#img-result').naturalWidth === 302")
                assert not api.open_job(KEY)["result"]
                for index, name in enumerate(series["results"]):
                    with Image.open(Path(series["results_folder"]) / name) as image:
                        assert image.width == 301 + index
            except Exception:
                print(errors, bridge.last_seen, [tab.url for tab in tabs], api.catalog_series(KEY))
                print(await page.locator("#job-feedback").text_content())
                raise
            finally:
                await context.close()

    try:
        asyncio.run(run())
    finally:
        server.shutdown()
        server.server_close()

def test_dedicated_chrome_auto_sends_only_a_new_series_angle(tree, monkeypatch):
    playwright = pytest.importorskip("playwright.async_api")
    api = Api(replace(tree.settings, chatgpt_chrome_profile=tree.root / "profile"))
    bridge = chrome_bridge.ChromeBridge()
    monkeypatch.setattr(chatgpt_web, "bridge", bridge)
    monkeypatch.setattr(chatgpt_web, "focus_chatgpt_window", lambda: False)
    monkeypatch.setattr(api._preferences, "key", lambda *_: None)

    async def run():
        async with playwright.async_playwright() as pw:
            if not chrome_path():
                pytest.skip("Google Chrome not installed")
            profile = tree.root / "profile"
            context = await pw.chromium.launch_persistent_context(
                profile, executable_path=str(chrome_path()), headless=True, args=["--remote-debugging-port=0"])
            port = int((profile / "DevToolsActivePort").read_text().splitlines()[0])
            monkeypatch.setattr(chatgpt_web, "start_chatgpt_chrome", lambda *_: port)

            async def route_chat(route):
                if route.request.url == chatgpt_web.CHATGPT_URL:
                    await route.fulfill(content_type="text/html", body=FAKE_SITE.replace("ANGLE", "1"))
                else:
                    await route.abort()

            await context.route("**/*", route_chat)
            try:
                for mode in ["series", "catalog"]:
                    if mode == "series":
                        api.start_catalog_series(KEY, "chatgpt_web", False, True)
                    else:
                        api.generate(KEY, engine="chatgpt_web")
                    draft = await asyncio.to_thread(api.prepare_chatgpt_tab, mode, KEY, True)
                    assert draft["prepared"] and draft["automatic_download"], draft
                    if mode == "catalog":
                        assert not draft.get("submitted")
                        await context.pages[-1].locator("button").click()
                    else:
                        assert draft["submitted"]
                    for _ in range(100):
                        await asyncio.sleep(.2)
                        result = api.import_chatgpt_download(mode, KEY)
                        if not result.get("pending"):
                            break
                    assert not result.get("pending"), result
                    if mode == "series":
                        assert result["saved_index"] == 0
                        assert not result["series"]["needs_anchor_confirmation"]
                    else:
                        assert result["filename"] == "ChatGPT.png"
            finally:
                await context.close()

    asyncio.run(run())


def test_series_recovers_after_incomplete_download_and_cancel(tree, monkeypatch):
    api = Api(tree.settings)
    monkeypatch.setattr(Api, "available_generators", lambda _: ["gemini_web"])
    first = api.start_catalog_series(KEY, "gemini_web", False, True)
    file = Path(first["staged_in"]) / "descarga" / "image.png"
    file.write_bytes(b"partial")
    assert api.import_chatgpt_download("series", KEY)["pending"]
    assert not api.catalog_series(KEY)["results"]
    Image.new("RGB", (256, 320), "blue").save(file)
    assert api.import_chatgpt_download("series", KEY)["saved_index"] == 0
    pending = api.next_catalog_series_angle(KEY)
    api.cancel_catalog_series_pending(KEY)
    Image.new("RGB", (256, 320), "red").save(Path(pending["staged_in"]) / "descarga" / "late.png")
    api = Api(tree.settings)
    retry = api.next_catalog_series_angle(KEY)
    assert retry["series"]["pending_index"] == 1 and retry["staged_in"] != pending["staged_in"]
    assert api.import_chatgpt_download("series", KEY)["pending"]
    Image.new("RGB", (256, 320), "green").save(Path(retry["staged_in"]) / "descarga" / "ok.png")
    assert api.import_chatgpt_download("series", KEY)["saved_index"] == 1
    result = api.use_series_as_main(KEY, 1)
    assert result["state"] == "GENERATED"
    job = api.open_job(KEY)
    assert job["primary_index"] == job["result_angle"] == 1
    with Image.open(job["result"]) as image:
        assert image.getpixel((0, 0)) == (0, 128, 0)


def test_pickup_from_a_completed_chat_without_resubmitting(tree, monkeypatch):
    pw = pytest.importorskip("playwright.sync_api")
    if not chrome_path():
        pytest.skip("Google Chrome not installed")
    api = Api(tree.settings)
    monkeypatch.setattr(Api, "available_generators", lambda _: ["chatgpt_web"])
    bridge = chrome_bridge.ChromeBridge()
    monkeypatch.setattr(chrome_bridge, "bridge", bridge)
    folder = Path(api.start_catalog_series(KEY, "chatgpt_web", False, True)["staged_in"])
    prompt = (folder / "prompt.txt").read_text(encoding="utf-8")
    launches = []
    monkeypatch.setattr(api, "_open_in_chrome", lambda url: launches.append(url) or {"opened": True})
    url = "https://chatgpt.com/c/test-123"
    assert api.recover_catalog_chat(KEY, url + "?other")["error"] and not launches
    assert api.recover_catalog_chat(KEY, url)["opened"]
    assert launches == [url + "#dbla-recover"]
    with pw.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(chrome_path()), headless=True)
        page = browser.new_page()
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="""
            <main><div role="region" aria-label="Conversation"><h4>You said:You</h4><p></p>
            <button data-testid="generated-image-preview"><img alt="Generated image 1"></button>
            <form><button aria-label="Stop">Stop</button></form></div></main>"""))
        page.goto(launches[0])
        page.add_script_tag(path=WEB / "dbla-result.js")
        page.evaluate("""async prompt => {
            const canvas = document.createElement('canvas');
            canvas.width = canvas.height = 320;
            const img = document.querySelector('img');
            img.src = URL.createObjectURL(await new Promise(resolve => canvas.toBlob(resolve)));
            await img.decode();
            document.querySelector('p').textContent = prompt;
        }""", prompt)
        detect = "prompt => dblaResultSource({site:'chatgpt', prompt, recover:true})"
        assert not page.evaluate(detect, prompt)
        page.locator("form").evaluate("form => form.remove()")
        assert not page.evaluate(detect, prompt + "other angle")
        assert page.evaluate(detect, prompt).startswith("blob:")
        calls = []

        def transport(message):
            action = message.pop("action")
            calls.append(action)
            message.update(site="chatgpt", path="/c/test-123")
            if action == "result":
                message["image"] = base64.b64decode(message["image"])
            return bridge.handle("/" + action, message)

        page.expose_function("transport", transport)
        page.evaluate("window.chrome.runtime = {id:'test',sendMessage:window.transport}")
        page.add_script_tag(path=WEB / "dbla-composer.js")
        for _ in range(50):
            if (folder / "descarga" / "ChatGPT.png").exists():
                break
            page.wait_for_timeout(100)
        assert calls == ["recover", "result"]
        assert api.import_chatgpt_download("series", KEY)["saved_index"] == 0
        browser.close()

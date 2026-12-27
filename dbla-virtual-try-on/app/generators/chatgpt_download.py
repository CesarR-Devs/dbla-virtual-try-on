"""Download the first generated image from the tab prepared for one DBLA job."""
import base64
import logging
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

from PIL import Image

from app.client_sample import image_suffix
from app.scanner import IMAGE_SUFFIXES

PREVIEW = '[data-testid="generated-image-preview"] img'
DOWNLOAD = re.compile(r"^(?:descargar|download)(?: (?:imagen|image))?$", re.I)
LOG = logging.getLogger(__name__)


def _has_image(directory: Path) -> bool:
    return any(path.suffix.lower() in IMAGE_SUFFIXES for path in directory.iterdir())


def _save_result(page, directory: Path) -> bool:
    """Only publish a fully decoded file. Leave ambiguous galleries to the operator."""
    preview = page.locator(PREVIEW)
    if preview.count() != 1 or not preview.evaluate("img => img.complete && img.naturalWidth > 0"):
        return False
    dialog = page.get_by_role("dialog").filter(has=page.locator("img"))
    if not dialog.count():
        preview.click(timeout=3500)
    dialog.first.wait_for(state="visible", timeout=5000)
    source = preview.evaluate("img => img.currentSrc")
    if not dialog.locator("img").evaluate_all("(imgs, src) => imgs.some(i => i.currentSrc === src)", source):
        return False
    button = dialog.get_by_role("button", name=DOWNLOAD)
    with TemporaryDirectory(dir=directory) as temporary:
        with page.expect_download(timeout=20000) as event:
            button.click(timeout=5000)
        file = Path(temporary) / "image"
        event.value.save_as(file)
        suffix = image_suffix(file)
        if not _has_image(directory):
            file.rename(directory / ("ChatGPT" + suffix))
    return True


def _save_source(page, directory: Path, source: str) -> bool:
    """Read the generated file without depending on the site's download dialog."""
    url = urlparse(source)
    if url.scheme == "https" and url.hostname and url.hostname.endswith(".oaiusercontent.com"):
        response = page.context.request.get(source, timeout=15000, max_redirects=0)
        try:
            if not response.ok or not response.headers.get("content-type", "").startswith("image/"):
                return False
            payload = response.body()
        finally:
            response.dispose()
    else:
        data = page.evaluate("""async source => {
            const response = await fetch(source, {signal: AbortSignal.timeout(15000)});
            if (!response.ok) return '';
            const blob = await response.blob();
            if (!blob.type.startsWith('image/') || blob.size > 40 * 1024 * 1024) return '';
            return new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result.split(',')[1]);
                reader.onerror = reject;
                reader.readAsDataURL(blob);
            });
        }""", source)
        payload = base64.b64decode(data, validate=True)
    if not 0 < len(payload) <= 40 * 1024 * 1024:
        return False
    with TemporaryDirectory(dir=directory) as temporary:
        file = Path(temporary) / "image"
        file.write_bytes(payload)
        suffix = image_suffix(file)
        if not _has_image(directory):
            file.rename(directory / ("ChatGPT" + suffix))
    return True


def _wait_for_result(page, token: str, prompt: str, directory: Path) -> bool:
    from playwright.sync_api import Error

    script = (Path(__file__).resolve().parents[2] / "web/dbla-result.js").read_text(encoding="utf-8")
    detect = "prompt => {\n" + script + "\nreturn dblaResultSource({site:'chatgpt', prompt}); }"
    deadline = time.monotonic() + 1800
    conversation = previous = candidate = None
    since = 0.0
    failures = 0
    while time.monotonic() < deadline:
        if _has_image(directory):
            return True
        url = urlparse(page.url)
        if url.hostname != "chatgpt.com" or page.evaluate("sessionStorage.getItem('dbla-download')") != token:
            return False
        if conversation and conversation != url.path:
            return False
        if url.path.startswith("/c/"):
            if candidate != url.path:
                candidate, since = url.path, time.monotonic()
            if time.monotonic() - since < 2.5:
                page.wait_for_timeout(300)
                continue
            conversation = url.path
            source = page.evaluate(detect, prompt)
            if source and source == previous:
                if source == "ambiguous":
                    return False
                try:
                    if _save_source(page, directory, source):
                        return True
                except (Error, OSError, ValueError):
                    LOG.warning("Retrying image download", exc_info=True)
                failures += 1
                if failures >= 3:
                    return _save_result(page, directory)
            previous = source
        page.wait_for_timeout(1500)
    return False


def watch_result(port: int, target: str, token: str, prompt: str, directory: Path) -> None:
    """Playwright objects stay on their owning thread. Reconnect to the exact Chrome tab."""
    from playwright.sync_api import Error, sync_playwright

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=6500)
            for context in browser.contexts:
                for page in context.pages:
                    if urlparse(page.url).hostname != "chatgpt.com":
                        continue
                    session = context.new_cdp_session(page)
                    identity = session.send("Target.getTargetInfo")["targetInfo"]["targetId"]
                    session.detach()
                    if identity == target:
                        if _wait_for_result(page, token, prompt, directory):
                            return
                        break
    except (Error, OSError, ValueError, Image.DecompressionBombError):
        LOG.warning("Automatic ChatGPT download failed", exc_info=True)
    if directory.is_dir():
        (directory / ".manual").touch()

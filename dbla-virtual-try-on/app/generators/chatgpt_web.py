"""Use the operator's regular Google Chrome session for ChatGPT and Gemini."""
import hashlib
import json
import re
import shutil
import subprocess
import time
import webbrowser
from contextlib import suppress
from threading import Lock, Thread
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from PIL import Image, ImageOps

from app.chrome_connection import chrome_path, focus_chatgpt_window, start_chatgpt_chrome
from app.chrome_bridge import bridge
from app.generators.chatgpt_download import watch_result
from app.generators import GenResult

DOWNLOAD_DIR = "descarga"
CHATGPT_URL = "https://chatgpt.com/"
GEMINI_URL = "https://gemini.google.com/app"
GEMINI_WAIT = 10  # seconds to wait for the extension to claim after opening Gemini
BROWSER_ENGINES = frozenset({"chatgpt_web", "gemini_web"})

COMPOSER = (
    "#prompt-textarea, [data-testid='prompt-textarea'], div.ProseMirror[contenteditable=true], "
    "[contenteditable=true][role=textbox][aria-multiline=true]"
)
PHOTO_INPUT = re.compile(r"^(?:attach photos|adjuntar fotos|upload photos)$", re.I)
FILE_INPUT = re.compile(r"^(?:attach files|adjuntar archivos|upload files)$", re.I)
ATTACH = (
    "button[data-testid='composer-plus-btn'], button[data-testid='attach-button'], "
    "button[aria-label*='attach' i], button[aria-label*='adjuntar' i], "
    "button[aria-label*='añadir archivos' i], button[aria-label*='add files' i]"
)
UPLOAD = re.compile(r"add (?:photos|files)|upload (?:from|files|photos)|añadir (?:fotos|archivos)|agregar (?:fotos|archivos)|subir archivos", re.I)
LOGIN = re.compile(r"^(?:log in|sign in|iniciar sesi[oó]n|connexion|se connecter|accedi)$", re.I)
MODEL_PICKER = re.compile(r"select (?:a )?(?:chatgpt )?model|seleccionar (?:el )?modelo", re.I)
MEDIUM = re.compile(r"\b(?:medium|medio)\b", re.I)
PREPARE_LOCK = Lock()


SEND = (
    "button[data-testid='send-button'], button#composer-submit-button, "
    "button[aria-label='Send prompt' i], button[aria-label='Enviar mensaje' i], "
    "button[aria-label='Send' i], button[aria-label='Enviar' i]"
)
ENABLED_BUTTON = "button:enabled:not([aria-disabled='true'])"
PREVIEWS = "img[src^='blob:'], img[src^='data:image/']"


def _access_state(page) -> str:
    if urlparse(page.url).hostname != "chatgpt.com":
        return "signin"
    if page.title().lower().startswith(("un momento", "just a moment")) or page.locator(
        "iframe[src*='challenges.cloudflare.com'], iframe[src*='captcha']"
    ).filter(visible=True).count():
        return "verify"
    login = page.get_by_role("button", name=LOGIN).or_(page.get_by_role("link", name=LOGIN))
    return "signin" if login.filter(visible=True).count() else ""


def _available_composer(context, prompt):
    """Reuse a loaded home tab only when it is empty or contains this exact prompt."""
    from playwright.sync_api import Error

    expected = " ".join(prompt.split())
    for page in reversed(context.pages):
        with suppress(Error):
            url = urlparse(page.url)
            if url.hostname != "chatgpt.com" or url.path != "/" or _access_state(page):
                continue
            editor = page.locator(COMPOSER).filter(visible=True).first
            if not editor.is_visible():
                continue
            form = page.locator("form").filter(has=editor)
            if not form.count() or form.locator("img, [data-testid*='attachment'], [data-testid*='file-chip']").count():
                continue
            if " ".join(editor.inner_text(timeout=1200).split()) in ("", expected):
                return page
    return None


def _existing_tab(context, prompt):
    """Prefer a usable composer, then preserve any pending login, check or draft."""
    page = _available_composer(context, prompt)
    if page:
        return page, ""
    for page in reversed(context.pages):
        url = urlparse(page.url)
        if url.hostname in {"auth.openai.com", "auth0.openai.com"}:
            return page, "signin"
        if url.hostname == "chatgpt.com":
            state = _access_state(page)
            if state or url.path == "/":
                return page, state or "occupied"
    return None, ""


def open_connected_chrome(profile: Path | None) -> dict:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        return {"step": "playwright"}
    try:
        port = start_chatgpt_chrome(profile, explicit=True)
        if not port:
            return {"step": "connection"}
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=6500)
            context = browser.contexts[0]
            page, state = _existing_tab(context, "")
            if not page:
                page = next((p for p in context.pages if p.url == "about:blank"), None) or context.new_page()
                page.goto(CHATGPT_URL, wait_until="domcontentloaded", timeout=20000)
            page.bring_to_front()
            return {"step": state or _access_state(page) or "ready"}
    except (Error, OSError, IndexError):
        return {"step": "connection"}


def _extension_draft(staging: Path, result: dict, site: str, auto_send: bool,
                     dedicated: bool = False) -> dict | None:
    """After a completed turn the extension can claim only in a fresh chat."""
    url = GEMINI_URL if site == "gemini" else CHATGPT_URL
    options = {"auto_send": True} if auto_send else {}
    try:
        if extension := bridge.prepare(staging, **options):
            return extension
        if dedicated and site == "chatgpt" and site not in bridge.last_seen:
            return None  # Only an explicitly configured separate Google Chrome profile.
        chrome = chrome_path()
        try:
            if not chrome:
                raise OSError("no Chrome")
            subprocess.Popen([str(chrome), url])
        except OSError:
            try:
                webbrowser.open_new_tab(url)
            except (OSError, webbrowser.Error):
                return {**result, "step": "existing"}
        deadline = time.monotonic() + GEMINI_WAIT
        while time.monotonic() < deadline:
            seen = getattr(bridge, "last_seen", {})
            seen = seen.get(site, float("-inf")) if isinstance(seen, dict) else float("-inf")
            if time.monotonic() - seen <= 5:
                if extension := bridge.prepare(staging, **options):
                    return extension
            time.sleep(0.25)
    except OSError:
        return {**result, "step": "existing"}
    return {**result, "opened": True, "step": "existing"}


def fill_chatgpt_draft(staging: Path, profile: Path | None = None, *, auto_send=False) -> dict:
    """Prepare a draft. Only newly staged angles of an explicit batch may auto-send."""
    result = dict(opened=False, attached=0, prepared=False, prompt_ready=False, medium=False, step="files")
    site = "chatgpt"
    with suppress(OSError):
        if (staging / "site.txt").read_text(encoding="utf-8").strip().lower() == "gemini":
            site = "gemini"
    if extension := _extension_draft(staging, result, site, auto_send, dedicated=profile is not None):
        return extension
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        if focus_chatgpt_window():
            return {**result, "opened": True, "step": "existing"}
        return {**result, "step": "playwright"}
    if not PREPARE_LOCK.acquire(blocking=False):
        return {**result, "step": "busy"}
    try:
        prompt = (staging / "prompt.txt").read_text(encoding="utf-8")
        files = sorted(path for path in (staging / "references").iterdir()
                       if path.is_file() and path.suffix.lower() in {".jpg", ".png"})
        if not files or not prompt.strip():
            return result
        result["step"] = "connection"
        port = start_chatgpt_chrome(profile)
        if not port:
            if focus_chatgpt_window():
                return {**result, "opened": True, "step": "existing"}
            return result
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=6500)
            context = browser.contexts[0]
            result.update(opened=True, step="page")
            job_token = hashlib.sha256(str(staging.resolve()).encode("utf-8")).hexdigest()
            page, existing = _draft_page(context, job_token, create=False)
            if not page:
                page, state = _existing_tab(context, prompt)
                if state:
                    if state in {"verify", "signin"} and focus_chatgpt_window():
                        return {**result, "step": "existing"}
                    page.bring_to_front()
                    return {**result, "step": state}
            if page is None:
                if not auto_send and focus_chatgpt_window():
                    return {**result, "step": "existing"}
                page = next((item for item in context.pages if item.url == "about:blank"), None) or context.new_page()
                page.goto(CHATGPT_URL, wait_until="domcontentloaded", timeout=20000)
            page.bring_to_front()
            # Let ChatGPT restore the session before interpreting a transient login button.
            if urlparse(page.url).hostname == "chatgpt.com":
                with suppress(Error):
                    page.locator(COMPOSER).filter(visible=True).first.wait_for(timeout=6000)
            if urlparse(page.url).hostname == "chatgpt.com":
                page.evaluate("token => sessionStorage.setItem('dbla-waiting-draft', token)", job_token)
            result["step"] = _access_state(page) or "composer"
            if result["step"] != "composer":
                return result
            try:
                if existing == "ready" and _existing_draft_is_ready(page, prompt, files):
                    medium = page.evaluate("sessionStorage.getItem('dbla-medium')") == job_token
                    result.update(prepared=True, step="ready", prompt_ready=True, attached=len(files), medium=medium)
                elif existing and _composer_has_content(page):
                    return {**result, "step": "occupied"}
                else:
                    page.evaluate("sessionStorage.removeItem('dbla-waiting-draft')")
                    _fill_composer(page, prompt, files, result)
                    page.evaluate("token => sessionStorage.setItem('dbla-ready-draft', token)", job_token)
                    if result["medium"]:
                        page.evaluate("token => sessionStorage.setItem('dbla-medium', token)", job_token)
            except Error:
                result["step"] = _access_state(page) or result["step"]
            if result["prompt_ready"] and result["step"] not in {"signin", "verify"}:
                token = uuid4().hex
                page.evaluate("id => sessionStorage.setItem('dbla-download', id)", token)
                session = context.new_cdp_session(page)
                target = session.send("Target.getTargetInfo")["targetInfo"]["targetId"]
                session.detach()
                directory = staging / DOWNLOAD_DIR
                (directory / ".manual").unlink(missing_ok=True)
                Thread(target=watch_result, args=(port, target, token, prompt, directory),
                       name="DBLA ChatGPT download", daemon=True).start()
                result["automatic_download"] = True
                if auto_send and not existing and result["prepared"] and _existing_draft_is_ready(page, prompt, files):
                    button = page.locator(SEND).and_(page.locator(ENABLED_BUTTON)).filter(visible=True)
                    if button.count() == 1 and urlparse(page.url).path == "/":
                        button.click(timeout=3000)
                        result["submitted"] = True
    except (Error, IndexError, OSError, ValueError):
        if not result["prompt_ready"] and focus_chatgpt_window():
            return {**result, "opened": True, "step": "existing"}
        return result
    finally:
        PREPARE_LOCK.release()
    return result


def _draft_page(context, job_token, *, create=True):
    from playwright.sync_api import Error

    for page in reversed(context.pages):
        url = urlparse(page.url)
        if url.hostname != "chatgpt.com" or url.path not in {"", "/"}:
            continue
        with suppress(Error):
            state = page.evaluate("""token => {
                if (sessionStorage.getItem('dbla-ready-draft') === token) return 'ready';
                if (sessionStorage.getItem('dbla-waiting-draft') === token) return 'waiting';
                return '';
            }""", job_token)
            if state:
                return page, state
    if not create:
        return None, ""
    blank = next((page for page in context.pages if page.url == "about:blank"), None)
    return blank or context.new_page(), ""


def _attachment_chip(scope, path):
    filename = json.dumps(path.name, ensure_ascii=False)
    return scope.get_by_text(path.name, exact=True).or_(scope.locator(
        f"[title={filename}], [aria-label*={filename}], img[alt={filename}]"
    )).filter(visible=True)


def _composer_has_content(page):
    composer = page.locator(COMPOSER).filter(visible=True).first
    if composer.count() and composer.evaluate("node => node.value ?? node.innerText", timeout=2000).strip():
        return True
    form = page.locator("form").filter(has=page.locator(COMPOSER)).last
    return bool(form.locator(PREVIEWS).filter(visible=True).count())


def _existing_draft_is_ready(page, prompt, files):
    composer = page.locator(COMPOSER).filter(visible=True).first
    if not composer.count():
        return False
    current = composer.evaluate("node => node.value ?? node.innerText", timeout=2000)
    # Contenteditable paragraph breaks and Windows line endings render differently.
    if current.split() != prompt.split():
        return False
    form = page.locator("form").filter(has=page.locator(COMPOSER)).last
    send = page.locator(SEND).and_(page.locator(ENABLED_BUTTON)).filter(visible=True)
    if not form.count() or not send.count():
        return False
    return (all(_attachment_chip(form, path).count() for path in files)
            or form.locator(PREVIEWS).filter(visible=True).count() == len(files))


def _fill_composer(page, prompt, files, result):
    composer = page.locator(COMPOSER).filter(visible=True).first
    composer.wait_for(state="visible", timeout=18000)
    result["step"] = "prompt"
    composer.fill(prompt, timeout=5000)
    result.update(prompt_ready=True, step="attachments")
    for path in files:
        _attach_draft_image(page, path)
        result["attached"] += 1
    result["step"] = "prompt"
    # Recent composers may rerender during an upload. Restore the full prompt if needed.
    composer.fill(prompt, timeout=5000)
    result["medium"] = _try_medium(page)
    result["step"] = "upload"
    send = page.locator(SEND).and_(page.locator(ENABLED_BUTTON))
    send.filter(visible=True).first.wait_for(state="visible", timeout=18000)
    result.update(prepared=True, step="ready")


def _try_medium(page) -> bool:
    from playwright.sync_api import Error

    picker = page.get_by_role("button", name=MODEL_PICKER).or_(
        page.locator("button[data-testid='model-switcher-dropdown-button']")
    ).filter(visible=True).first
    if not picker.count():
        return False
    try:
        picker.click(timeout=1300)
        menu = page.get_by_role("menu").filter(visible=True).last
        status = menu.get_by_role("status").first
        if status.count():
            label = status.inner_text(timeout=900)
            if MEDIUM.search(label):
                return True
            slider = menu.locator("[data-reasoning-slider=true], [role=slider]").first
            if re.search(r"\b(?:low|bajo)\b|\b1\s*(?:of|de)\s*3\b", label, re.I):
                slider.press("ArrowRight", timeout=1000)
            elif re.search(r"\b(?:high|alto)\b|\b3\s*(?:of|de)\s*3\b", label, re.I):
                slider.press("ArrowLeft", timeout=1000)
            return bool(MEDIUM.search(status.inner_text(timeout=900)))
        medium = menu.get_by_text(re.compile(r"^(medium|medio)$", re.I)).filter(visible=True).first
        if medium.count():
            medium.click(timeout=1000)
            return True
    except Error:
        pass
    finally:
        with suppress(Error):
            page.keyboard.press("Escape")
    return False


def _attach_draft_image(page, path: Path) -> None:
    from playwright.sync_api import TimeoutError

    form = page.locator("form").filter(has=page.locator(COMPOSER)).last
    scoped = form if form.count() else None
    previews = scoped.locator(PREVIEWS).filter(visible=True) if scoped is not None else None
    new_preview = previews.nth(previews.count()) if previews is not None else None
    inputs = page.locator("input[type=file]:not([disabled])")
    labeled = page.get_by_label(PHOTO_INPUT).and_(inputs)
    files = page.get_by_label(FILE_INPUT).and_(inputs)
    form_inputs = scoped.locator("input[type=file]:not([disabled])") if scoped is not None else None
    image_inputs = inputs.and_(page.locator("input[accept*='image'], input[accept*='.jpg']"))
    direct = next((option for option in (labeled, files, form_inputs, image_inputs)
                   if option is not None and option.count() == 1), None)
    if direct is not None:
        direct.set_input_files(str(path), timeout=4500)
    else:
        attach = page.locator(ATTACH).or_(page.get_by_role("button", name=UPLOAD)).filter(visible=True).first
        try:
            # Some widths open a file chooser directly, others reveal an upload menu.
            with page.expect_file_chooser(timeout=1000) as chooser:
                attach.click(timeout=2600)
        except TimeoutError:
            picker = page.get_by_text(UPLOAD).filter(visible=True).first
            with page.expect_file_chooser(timeout=5000) as chooser:
                picker.click(timeout=4500)
        chooser.value.set_files(str(path), timeout=4500)
    chip = _attachment_chip(scoped if scoped is not None else page, path)
    if new_preview is not None:
        chip = chip.or_(new_preview)
    chip.filter(visible=True).first.wait_for(state="visible", timeout=14000)


class ChatGPTWebGenerator:
    name = "chatgpt_web"

    def __init__(self, staging: Path) -> None:
        self.staging = staging

    @staticmethod
    def _attachment_name(reference: Path, index: int, image_format: str | None) -> str:
        suffix = ".jpg" if image_format == "JPEG" else ".png"
        return f"{index:03d}-{reference.stem}{suffix}"

    def attachment_names(self, references: list[Path]) -> list[str]:
        names = []
        for index, reference in enumerate(references, start=1):
            with Image.open(reference) as image:
                names.append(self._attachment_name(reference, index, image.format))
        return names

    async def health_check(self) -> bool:
        """Staging is available when Chrome is installed. Sign-in is checked on use."""
        return chrome_path() is not None

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        directory = self.staging / "references"
        try:
            directory.mkdir(parents=True, exist_ok=True)
            (self.staging / DOWNLOAD_DIR).mkdir()
            for index, reference in enumerate(references, start=1):
                with Image.open(reference) as image:
                    target = directory / self._attachment_name(reference, index, image.format)
                    if image.format in {"JPEG", "PNG"}:
                        shutil.copyfile(reference, target)
                    else:
                        ImageOps.exif_transpose(image).convert("RGBA").save(target)
            (self.staging / "prompt.txt").write_text(prompt, encoding="utf-8")
        except (OSError, ValueError, Image.DecompressionBombError):
            return GenResult(None, error="No se pudieron preparar las referencias para ChatGPT. / Could not prepare the references for ChatGPT.")
        return GenResult(None)

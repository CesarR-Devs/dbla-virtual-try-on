"""Prepare an ordered image job for the user's own ChatGPT browser session."""
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageOps

from app.chrome_connection import start_dedicated_chrome
from app.generators import GenResult
from app.generators.chrome import CDP_PORT

DOWNLOAD_DIR = "descarga"
CHATGPT_URL = "https://chatgpt.com/"

COMPOSER = "#prompt-textarea, [contenteditable=true][role=textbox][aria-multiline=true]"
PHOTO_INPUT = re.compile(r"^(attach photos|adjuntar fotos)$", re.I)
ATTACH = "button[data-testid='composer-plus-btn'], button[aria-label*='attach' i], button[aria-label*='adjuntar' i], button[aria-label*='añadir archivos' i]"
UPLOAD = re.compile(r"add photos|upload (?:from|files)|añadir fotos|agregar fotos|subir archivos", re.I)
LOGIN = re.compile(r"^(log in|sign in|iniciar sesión)$", re.I)
MODEL_PICKER = re.compile(r"^(select chatgpt model|seleccionar modelo de chatgpt)$", re.I)
MEDIUM = re.compile(r"\b(?:medium|medio)\b", re.I)


def fill_chatgpt_draft(staging: Path) -> dict:
    """Attach a job and fill the composer in a new tab. The operator submits it."""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        return {"opened": False, "attached": 0, "prepared": False, "step": "playwright"}

    opened = False
    attached = 0
    step = "files"
    try:
        prompt = (staging / "prompt.txt").read_text(encoding="utf-8")
        files = sorted(path for path in (staging / "references").iterdir()
                       if path.is_file() and path.suffix.lower() in {".jpg", ".png"})
        if not files or not prompt.strip():
            return {"opened": False, "attached": 0, "prepared": False}
        step = "connection"
        if not start_dedicated_chrome(CDP_PORT):
            return {"opened": False, "attached": 0, "prepared": False, "step": step}
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}", timeout=2500)
            page = browser.contexts[0].new_page()
            opened = True
            step = "page"
            page.goto(CHATGPT_URL, wait_until="domcontentloaded", timeout=15000)
            if urlparse(page.url).hostname != "chatgpt.com":
                return {"opened": opened, "attached": attached, "prepared": False, "step": "signin"}
            if page.get_by_role("button", name=LOGIN).or_(
                page.get_by_role("link", name=LOGIN)
            ).filter(visible=True).count():
                return {"opened": opened, "attached": attached, "prepared": False, "step": "signin"}
            step = "composer"
            composer = page.locator(COMPOSER).filter(visible=True).first
            composer.wait_for(state="visible", timeout=10000)
            step = "effort"
            _set_medium_effort(page)
            step = "prompt"
            composer.fill(prompt, timeout=5000)
            step = "attachments"
            for path in files:
                _attach_draft_image(page, path)
                attached += 1
    except (Error, IndexError, OSError, ValueError):
        return {"opened": opened, "attached": attached, "prepared": False, "step": step}
    return {"opened": opened, "attached": attached, "prepared": True}


def _set_medium_effort(page) -> None:
    picker = page.get_by_role("button", name=MODEL_PICKER).filter(visible=True).first
    picker.click(timeout=4000)
    menu = page.get_by_role("menu").filter(visible=True).last
    status = menu.get_by_role("status").first
    label = status.inner_text(timeout=4000)
    if not MEDIUM.search(label):
        power = menu.locator("[data-reasoning-slider=true]")
        if re.search(r"\b(?:low|bajo)\b|\b1\s*(?:of|de)\s*3\b", label, re.I):
            power.press("ArrowRight", timeout=4000)
        elif re.search(r"\b(?:high|alto)\b|\b3\s*(?:of|de)\s*3\b", label, re.I):
            power.press("ArrowLeft", timeout=4000)
        else:
            raise ValueError("Unknown reasoning effort")
        menu.get_by_role("status").filter(has_text=MEDIUM).wait_for(state="attached", timeout=4000)
    picker.press("Escape", timeout=4000)


def _attach_draft_image(page, path: Path) -> None:
    file_input = page.get_by_label(PHOTO_INPUT).and_(page.locator("input[type=file][multiple]"))
    if file_input.count() == 1:
        file_input.set_input_files(str(path), timeout=4000)
    else:
        page.locator(ATTACH).or_(page.get_by_role("button", name=re.compile(
            r"^add (?:files|photos)", re.I
        ))).filter(visible=True).first.click(timeout=4000)
        with page.expect_file_chooser(timeout=4000) as chooser:
            page.get_by_text(UPLOAD).filter(visible=True).first.click(timeout=4000)
        chooser.value.set_files(str(path))
    filename = json.dumps(path.name, ensure_ascii=False)
    chip = page.get_by_text(path.name, exact=True).or_(page.locator(
        f"[title={filename}], [aria-label*={filename}], img[alt={filename}]"
    ))
    chip.filter(visible=True).first.wait_for(state="visible", timeout=12000)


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

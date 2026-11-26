"""Drive the Gemini web app in Chrome, on the shop's existing Pro subscription.

Built at the client's request as an option while Google billing is off, after the
trade was put to him and he chose it. The reasons it is not the default stand and are
recorded here rather than argued again:

- The page is not an interface anyone promised to keep. When Google moves a button
  this stops working, and it stops **silently** — the run produces no image and the
  cause looks like a timeout. `GeminiSelectors` below is in one place so the repair is
  one edit; that is the mitigation, not a fix.
- There is no negative prompt and no parameter control, so the levers the API path has
  are not available here.
- Automated use of the web app is against Google's terms of service. The account
  carrying that risk is the shop's.
- **Google refuses sign-in in an automated browser.** A fresh Playwright profile is
  met with "this browser or app may not be secure", deliberately, and there is no way
  past it that is not an attempt to look like something else. So this adapter never
  signs in: it attaches over CDP to the Chrome the shop already uses, already signed
  in. That means Chrome must be started with `tools/chrome_attach.py` first, and it
  means the path depends on a browser a person has open — it cannot run at 3am.

What it is good for: it costs nothing beyond the subscription, and the two best images
anyone has produced for this shop came through this page. Until the API is verified
against it, "free and known to work" is a real argument.

The browser work sits behind `page`, so the flow is tested without a browser and the
selectors can be replaced without touching the logic.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Protocol

from app.generators import GenResult

GEMINI_URL = "https://gemini.google.com/app"
CDP_PORT = 9222
WAIT_FOR_IMAGE_S = 300
TYPE_DELAY_MS = 0


class GeminiSelectors:
    """Everything that breaks when Google changes the page, in one place."""
    file_input = "input[type=file]"
    attach_button = "button[aria-label*='Abrir el menú de carga'], " \
                    "button[aria-label*='Open upload menu'], " \
                    "button[aria-label*='upload']"
    prompt_box = "div[contenteditable='true'], textarea"
    send_button = "button[aria-label*='Enviar'], button[aria-label*='Send']"
    result_image = "img[src^='blob:'], img[data-test-id='generated-image']"


class Page(Protocol):
    """The four things this adapter needs a browser to do."""

    def open(self) -> None: ...
    def attach(self, files: list[Path]) -> None: ...
    def write(self, text: str) -> None: ...
    def send(self) -> None: ...
    def wait_for_image(self, out: Path, timeout_s: int) -> Path | None: ...


def _playwright_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except Exception:
        return False


class ChromeGenerator:
    name = "chrome"

    def __init__(self, profile: Path | str | None = None, page: Page | None = None,
                 timeout_s: int = WAIT_FOR_IMAGE_S, cdp_port: int = CDP_PORT) -> None:
        self.profile = Path(profile) if profile else None
        self.page = page
        self.timeout_s = timeout_s
        self.cdp_port = cdp_port

    def guard_live_profile(self, in_use: bool) -> None:
        """Refuse to drive the Chrome profile the person is using.

        Two processes on one profile directory corrupt it, and the window would be
        fighting whoever is at the keyboard. Point this at a copy.
        """
        if in_use:
            raise ValueError(
                f"{self.profile} is the profile Chrome has open. Point this at a copy "
                f"of it instead: driving a live profile corrupts it.")

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        page = self.page
        if page is None:
            if not _playwright_available():
                return GenResult(None, error=(
                    "Playwright is not installed, so the Chrome path cannot run. "
                    "Install it with: pip install playwright && playwright install "
                    "chromium"))
            page = _PlaywrightPage(self.cdp_port)
        try:
            page.open()
            if references:
                page.attach([Path(r) for r in references])
            page.write(prompt)
            page.send()
            image = page.wait_for_image(Path(out), self.timeout_s)
        except Exception as error:
            # Never raises: a page that moved must not take the rest of a batch with it.
            return GenResult(None, error=f"the Gemini page did not cooperate: {error}")
        if image is None:
            return GenResult(None, error=(
                "no image came back within "
                f"{self.timeout_s}s. Either the generation failed, or the page changed "
                f"and the selectors in GeminiSelectors need updating."))
        return GenResult(Path(image), cost_usd=0.0)


class _PlaywrightPage:  # pragma: no cover - needs a real browser
    """The real browser, attached over CDP. Untested by the suite, so kept thin."""

    def __init__(self, cdp_port: int = CDP_PORT,
                 selectors: type[GeminiSelectors] = GeminiSelectors):
        self.cdp_port = cdp_port
        self.selectors = selectors
        self._browser = None
        self._page = None

    def open(self) -> None:
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.connect_over_cdp(
                f"http://127.0.0.1:{self.cdp_port}")
        except Exception as error:
            raise RuntimeError(
                f"nothing is listening on {self.cdp_port}. Start Chrome with "
                f"tools/chrome_attach.py first — this adapter attaches to a browser "
                f"you are already signed in to, because Google refuses sign-in in an "
                f"automated one ({error})") from error
        context = self._browser.contexts[0]
        self._page = context.new_page()
        self._page.goto(GEMINI_URL, wait_until="domcontentloaded")

    def attach(self, files: list[Path]) -> None:
        # The attach menu has to be opened before the file input exists in the DOM.
        try:
            self._page.click(self.selectors.attach_button, timeout=10_000)
        except Exception:
            pass
        self._page.set_input_files(self.selectors.file_input, [str(f) for f in files])

    def write(self, text: str) -> None:
        box = self._page.locator(self.selectors.prompt_box).first
        box.click()
        box.type(text, delay=TYPE_DELAY_MS)

    def send(self) -> None:
        self._page.click(self.selectors.send_button, timeout=30_000)

    def wait_for_image(self, out: Path, timeout_s: int) -> Path | None:
        deadline = time.time() + timeout_s
        locator = self._page.locator(self.selectors.result_image).last
        while time.time() < deadline:
            try:
                if locator.count() and locator.is_visible():
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with self._page.expect_download(timeout=60_000) as download:
                        self._page.keyboard.press("Escape")
                        locator.click(button="right")
                    shutil.move(download.value.path(), out)
                    return out
            except Exception:
                pass
            time.sleep(2)
        return None

    def close(self) -> None:
        # The browser belongs to the person, not to this run: close our tab only.
        if self._page is not None:
            self._page.close()
        if self._browser is not None:
            self._browser.close()
            self._pw.stop()

from pathlib import Path

import pytest
from PIL import Image

from app.generators import GenResult
from app.generators.chrome import ChromeGenerator

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"


class FakePage:
    """Stands in for the Gemini page. Records what was driven, returns an image."""

    def __init__(self, downloads: Path, *, fails: str = ""):
        self.downloads = downloads
        self.fails = fails
        self.uploaded: list[Path] = []
        self.typed = ""
        self.sent = False

    def open(self) -> None:
        if self.fails == "open":
            raise RuntimeError("could not reach the page")

    def attach(self, files: list[Path]) -> None:
        self.uploaded.extend(files)

    def write(self, text: str) -> None:
        self.typed = text

    def send(self) -> None:
        self.sent = True

    def wait_for_image(self, out: Path, timeout_s: int) -> Path | None:
        if self.fails == "no image":
            return None
        Image.new("RGB", (40, 60), (210, 200, 190)).save(out)
        return out


def test_it_drives_the_page_in_order_and_returns_the_image(tmp_path):
    page = FakePage(tmp_path)
    g = ChromeGenerator(profile=tmp_path / "profile", page=page)
    r = g.generate("PROMPT", [EVIDENCE / "taller-original.jpg"], tmp_path / "out.png")
    assert isinstance(r, GenResult) and r.image is not None
    assert page.uploaded and page.typed == "PROMPT" and page.sent is True


def test_the_prompt_is_sent_whole_and_not_summarised(tmp_path):
    page = FakePage(tmp_path)
    prompt = "A" * 4000
    ChromeGenerator(profile=tmp_path / "p", page=page).generate(prompt, [], tmp_path / "o.png")
    assert page.typed == prompt


def test_a_page_that_returns_nothing_is_an_error_not_a_crash(tmp_path):
    page = FakePage(tmp_path, fails="no image")
    r = ChromeGenerator(profile=tmp_path / "p", page=page).generate("P", [], tmp_path / "o.png")
    assert r.image is None and "no image" in r.error.lower()


def test_a_page_that_will_not_open_is_an_error_not_a_crash(tmp_path):
    page = FakePage(tmp_path, fails="open")
    r = ChromeGenerator(profile=tmp_path / "p", page=page).generate("P", [], tmp_path / "o.png")
    assert r.image is None and r.error


def test_it_costs_nothing_because_it_uses_the_subscription(tmp_path):
    page = FakePage(tmp_path)
    r = ChromeGenerator(profile=tmp_path / "p", page=page).generate("P", [], tmp_path / "o.png")
    assert r.cost_usd == 0.0


def test_without_playwright_it_says_so_instead_of_raising(tmp_path, monkeypatch):
    monkeypatch.setattr("app.generators.chrome._playwright_available", lambda: False)
    r = ChromeGenerator(profile=tmp_path / "p").generate("P", [], tmp_path / "o.png")
    assert r.image is None and "playwright" in r.error.lower()


def test_it_refuses_to_drive_the_live_profile(tmp_path):
    """Driving the profile Chrome has open corrupts it and fights the person using it."""
    with pytest.raises(ValueError, match="copy"):
        ChromeGenerator(profile=tmp_path / "p", page=FakePage(tmp_path)).guard_live_profile(
            in_use=True)

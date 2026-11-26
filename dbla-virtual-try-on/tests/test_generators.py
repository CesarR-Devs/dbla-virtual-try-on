import shutil
from pathlib import Path

from app.generators import GenResult
from app.generators.gemini import GeminiGenerator
from app.generators.manual import ManualGenerator

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"


def test_the_manual_adapter_stages_the_prompt_and_references(tmp_path):
    g = ManualGenerator(tmp_path)
    r = g.generate("PROMPT", [EVIDENCE / "taller-original.jpg"], tmp_path / "o.png")
    assert (tmp_path / "prompt.txt").read_text(encoding="utf-8") == "PROMPT"
    assert (tmp_path / "references" / "taller-original.jpg").exists()
    assert r.image is None and r.cost_usd == 0.0


def test_the_manual_adapter_picks_up_a_dropped_result(tmp_path):
    g = ManualGenerator(tmp_path)
    g.generate("P", [], tmp_path / "o.png")
    shutil.copy(EVIDENCE / "gemini-regenerada.jpg", tmp_path / "result.jpg")
    assert g.collect().image is not None


def test_the_manual_adapter_reports_nothing_dropped_yet(tmp_path):
    g = ManualGenerator(tmp_path)
    g.generate("P", [], tmp_path / "o.png")
    assert g.collect().image is None


def test_the_gemini_adapter_turns_a_quota_error_into_a_result(monkeypatch, tmp_path):
    def _429(*args, **kwargs):
        raise RuntimeError("429: Quota exceeded for metric generate_content_free_tier")

    monkeypatch.setattr("app.generators.gemini._post", _429)
    r = GeminiGenerator().generate("P", [], tmp_path / "o.png")
    assert isinstance(r, GenResult)
    assert r.image is None and "quota" in r.error.lower()


def test_the_gemini_adapter_needs_a_key(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = GeminiGenerator().generate("P", [], tmp_path / "o.png")
    assert r.image is None and "GEMINI_API_KEY" in r.error

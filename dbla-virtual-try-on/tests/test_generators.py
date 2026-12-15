import base64
import json
import shutil
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

from PIL import Image

from app.generators import GenResult
from app.generators.chatgpt_web import ChatGPTWebGenerator
from app.generators.gemini import GeminiGenerator
from app.generators.manual import ManualGenerator
from app.generators.openai_images import OpenAIImageGenerator
from app.window import Api

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"


def test_existing_verification_tab_is_preserved(monkeypatch):
    from app.generators import chatgpt_web

    page = Mock(url="https://chatgpt.com/")
    page.title.return_value = "Un momento…"
    context = Mock(pages=[page])
    monkeypatch.setattr(chatgpt_web, "_available_composer", lambda *_: None)
    assert chatgpt_web._existing_tab(context, "prompt") == (page, "verify")
    context.new_page.assert_not_called()
    page.reload.assert_not_called()
    page.goto.assert_not_called()


def test_existing_chrome_window_prevents_second_launch(monkeypatch, tmp_path):
    from app import chrome_connection

    launch = Mock()
    monkeypatch.setattr(chrome_connection, "chrome_path", lambda: Path("chrome.exe"))
    monkeypatch.setattr(chrome_connection, "chatgpt_window", lambda: 42)
    monkeypatch.setattr(chrome_connection.subprocess, "Popen", launch)
    assert chrome_connection.start_chatgpt_chrome(tmp_path) is None
    launch.assert_not_called()


def test_chatgpt_web_prepares_ordered_references_without_a_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    first = tmp_path / "client" / "photo.webp"
    second = tmp_path / "dress" / "photo.jpg"
    for path in (first, second):
        path.parent.mkdir()
        Image.new("RGB", (10, 15), "white").save(path)
    stage = tmp_path / "chatgpt"
    result = ChatGPTWebGenerator(stage).generate("Review these two images.", [first, second], stage / "out.png")
    assert not result.error and result.image is None
    assert sorted(p.name for p in (stage / "references").iterdir()) == ["001-photo.png", "002-photo.jpg"]
    assert (stage / "prompt.txt").read_text(encoding="utf-8") == "Review these two images."
    assert (stage / "references" / "002-photo.jpg").read_bytes() == second.read_bytes()


def test_gemini_web_stages_like_chatgpt_and_marks_site(tmp_path):
    from app.generators.gemini_web import GeminiWebGenerator

    png = tmp_path / "photo.png"
    Image.new("RGB", (10, 15), "white").save(png)
    stage = tmp_path / "gemini"
    result = GeminiWebGenerator(stage).generate("p", [png], stage / "out.png")
    assert result.image is None and not result.error
    assert [p.name for p in (stage / "references").iterdir()] == ["001-photo.png"]
    assert (stage / "prompt.txt").exists() and (stage / "descarga").is_dir()
    assert (stage / "site.txt").read_text(encoding="utf-8") == "gemini"


def test_gemini_staging_opens_gemini_then_prepares_again_after_claim(tmp_path, monkeypatch):
    from app.generators import chatgpt_web

    (tmp_path / "site.txt").write_text("gemini", encoding="utf-8")
    calls, launched = [], []

    class FakeBridge:
        last_seen = {}

        def prepare(self, staging):
            calls.append(staging)
            return {"step": "ready"} if len(calls) == 2 else None

    fake = FakeBridge()
    monkeypatch.setattr(chatgpt_web, "bridge", fake)
    monkeypatch.setattr(chatgpt_web, "chrome_path", lambda: Path("chrome.exe"))
    monkeypatch.setattr(chatgpt_web.subprocess, "Popen", lambda cmd: launched.append(cmd))

    def sleep(_):
        fake.last_seen = {"gemini": chatgpt_web.time.monotonic()}  # the claim appears

    monkeypatch.setattr(chatgpt_web.time, "sleep", sleep)
    assert chatgpt_web.fill_chatgpt_draft(tmp_path) == {"step": "ready"}
    assert launched == [["chrome.exe", chatgpt_web.GEMINI_URL]] and len(calls) == 2


def test_chatgpt_web_in_catalog_stages_a_fresh_job_and_opens_public_page(tree, monkeypatch):
    profile = tree.settings.work / "dedicated-chrome"
    api = Api(replace(tree.settings, chatgpt_chrome_profile=profile))
    assert "chatgpt_web" in api.available_generators()
    result = api.generate("set/E2343", engine="chatgpt_web")
    assert result["generator"] == "chatgpt_web"
    assert not result["image"]
    assert (Path(result["staged_in"]) / "prompt.txt").is_file()
    assert api.open_job("set/E2343")["state"] == "NEW"
    prepared = []
    def prepare_draft(folder, browser_profile):
        prepared.append((folder, browser_profile))
        return {"prepared": True}

    monkeypatch.setattr("app.window.fill_chatgpt_draft", prepare_draft)
    assert api.prepare_chatgpt_tab("catalog", "set/E2343") == {"prepared": True}
    assert prepared == [(Path(result["staged_in"]), profile)]
    assert api.import_chatgpt_download("catalog", "set/E2343") == {"pending": True}
    download = Path(result["staged_in"]) / "descarga" / "finished.png"
    explored = []
    monkeypatch.setattr("app.window.os.startfile", explored.append, raising=False)
    assert api.open_chatgpt_download_folder("catalog", "set/E2343") == {"path": str(download.parent)}
    assert explored == [download.parent]
    copied = []
    monkeypatch.setattr("app.window.subprocess.run", lambda *args, **kwargs: copied.append(kwargs["input"]))
    prompt = Path(result["staged_in"]) / "prompt.txt"
    assert api.copy_chatgpt_prompt("catalog", "set/E2343") == {"path": str(prompt)}
    assert copied == [prompt.read_bytes()]
    assert api.copy_chatgpt_download_path("catalog", "set/E2343") == {"path": str(download.parent)}
    assert copied[-1] == str(download.parent).encode("utf-8")
    download.write_bytes(b"unfinished")
    assert api.import_chatgpt_download("catalog", "set/E2343") == {"pending": True}
    Image.new("RGB", (40, 60), "blue").save(download)
    imported = api.import_chatgpt_download("catalog", "set/E2343")
    assert imported["filename"] == download.name
    assert Path(imported["result"]).read_bytes() == download.read_bytes()
    assert api.import_chatgpt_download("catalog", "set/E2343") == {"pending": True}
    opened = []
    monkeypatch.setattr("app.window.webbrowser.open_new_tab", lambda url: opened.append(url) or True)
    assert api.open_chatgpt()
    assert opened == ["https://chatgpt.com/"]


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


def test_openai_uses_the_shared_prompt_and_ordered_references(monkeypatch, tree):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    api = Api(tree.settings)
    key = "set/E2343"
    api.choose_crop(key, "same_crop")
    job = api.open_job(key)
    output = BytesIO()
    Image.new("RGB", (40, 60), "blue").save(output, format="PNG")

    def edit(request, timeout):
        assert request.full_url == "https://api.openai.com/v1/images/edits"
        assert request.get_header("Authorization") == "Bearer test-key"
        body = json.loads(request.data)
        assert body["prompt"] == api.build_prompt(key)["prompt"]
        assert (body["quality"], body["size"], body["output_format"], body["n"]) == (
            "high", "auto", "png", 1
        )
        assert [entry["image_url"] for entry in body["images"]] == [
            "data:image/jpeg;base64," + base64.b64encode(Path(path).read_bytes()).decode()
            for path in job["references"]
        ]
        encoded = base64.b64encode(output.getvalue()).decode()
        return BytesIO(json.dumps({"data": [{"b64_json": encoded}]}).encode())

    monkeypatch.setattr("app.generators.openai_images.urlopen", edit)
    result = api.generate(key, None, "openai")
    assert result["generator"] == "openai"
    assert Path(result["image"]).read_bytes() == output.getvalue()
    assert api.open_job(key)["state"] == "GENERATED"
    api.run_checks(key)
    assert api.open_job(key)["state"] == "NEEDS_REVIEW"
    assert api.settings.generator == "manual"


def test_openai_handles_missing_key_and_http_errors(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    out = tmp_path / "result.png"
    generator = OpenAIImageGenerator()
    assert "OPENAI_API_KEY" in generator.generate("prompt", [], out).error
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    def reject(request, timeout):
        raise HTTPError(request.full_url, 429, "Quota", None, None)

    monkeypatch.setattr("app.generators.openai_images.urlopen", reject)
    result = generator.generate("prompt", [EVIDENCE / "taller-original.jpg"], out)
    assert not result.ok and "429" in result.error
    assert not out.exists()


def test_gemini_popen_oserror_falls_back_to_the_default_browser(tmp_path, monkeypatch):
    from app.generators import chatgpt_web

    (tmp_path / "site.txt").write_text("gemini", encoding="utf-8")
    opened = []

    class FakeBridge:
        last_seen = {}

        def prepare(self, staging):
            return None

    def boom(cmd):
        raise OSError("no chrome")

    monkeypatch.setattr(chatgpt_web, "bridge", FakeBridge())
    monkeypatch.setattr(chatgpt_web, "chrome_path", lambda: Path("chrome.exe"))
    monkeypatch.setattr(chatgpt_web, "GEMINI_WAIT", 0)
    monkeypatch.setattr(chatgpt_web.subprocess, "Popen", boom)
    monkeypatch.setattr(chatgpt_web.webbrowser, "open_new_tab", lambda url: opened.append(url))
    result = chatgpt_web.fill_chatgpt_draft(tmp_path)
    assert opened == [chatgpt_web.GEMINI_URL] and result["step"] == "existing"

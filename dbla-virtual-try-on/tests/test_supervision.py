import json
from io import BytesIO

import pytest
from PIL import Image

from app.preferences import VARIABLES
from app.supervision import review
from app.window import Api


@pytest.fixture
def vault(monkeypatch):
    class Vault:
        keys = {}

        def get_password(self, _, provider):
            return self.keys.get(provider)

        def set_password(self, _, provider, secret):
            self.keys[provider] = secret

        def delete_password(self, _, provider):
            del self.keys[provider]

    vault = Vault()
    monkeypatch.setattr("app.preferences._vault", lambda: vault)
    for name in VARIABLES.values():
        monkeypatch.delenv(name, raising=False)
    return vault


def test_settings_store_only_language_and_activate_credentialed_options(tree, vault):
    api = Api(tree.settings)
    assert api.preferences()["supervisors"] == ["local"]
    assert api.preferences()["generators"] == ["manual", "chatgpt_web", "gemini_web"]
    prefs = api.update_api_key("openai", "test-secret")
    assert prefs["supervisors"] == ["local", "openai"]
    assert "openai" in prefs["generators"] and "test-secret" not in str(prefs)
    prefs = api.update_api_key("claude", "another-secret")
    assert prefs["supervisors"] == ["local", "openai", "claude"]
    assert "claude" not in prefs["generators"]
    api.set_language("en")
    file = api.settings.work / "preferences.json"
    assert json.loads(file.read_text(encoding="utf-8")) == {"language": "en"}
    assert Api(tree.settings).preferences()["language"] == "en"
    assert api.update_api_key("openai", None)["supervisors"] == ["local", "claude"]


def test_local_and_remote_supervision_do_not_approve_catalog(tree, vault, tmp_path, monkeypatch):
    api = Api(tree.settings)
    key = "set/E2343"
    output = tmp_path / "candidate.png"
    Image.new("RGB", (40, 60), "white").save(output)
    api.attach_result(key, output)
    api.set_language("en")

    def remote(request, timeout):
        assert request.full_url == "https://api.openai.com/v1/responses"
        body = json.loads(request.data)
        assert body["store"] is False
        content = body["input"][0]["content"]
        assert "Write in English" in content[0]["text"]
        expected = len(api.open_job(key)["references"]) + 1
        assert sum(item["type"] == "input_image" for item in content) == expected
        return BytesIO(b'{"output":[{"type":"message","content":[{"type":"output_text","text":"Check the lace."}]}]}')

    monkeypatch.setattr("app.supervision.urlopen", lambda *args, **kwargs: pytest.fail("Unexpected network call"))
    assert "40 × 60" in api.supervise("local", "catalog", key)["text"]
    assert "error" in api.supervise("openai", "catalog", key)
    api.update_api_key("openai", "test-key")
    assert "permission" in api.supervise("openai", "client")["error"]
    monkeypatch.setattr("app.supervision.urlopen", remote)
    assert api.supervise("openai", "catalog", key)["text"] == "Check the lace."
    assert api.open_job(key)["state"] == "GENERATED"


def test_claude_vision_labels_images_and_parses_text(tmp_path, monkeypatch):
    image = tmp_path / "dress.png"
    Image.new("RGB", (40, 60), "white").save(image)

    def remote(request, timeout):
        assert request.full_url == "https://api.anthropic.com/v1/messages"
        body = json.loads(request.data)
        content = body["messages"][0]["content"]
        assert content[1] == {"text": "Primary angle", "type": "text"}
        assert content[2]["source"]["media_type"] == "image/jpeg"
        assert content[-1]["type"] == "image"
        return BytesIO(b'{"content":[{"type":"text","text":"Revisa el encaje."}]}')

    monkeypatch.setattr("app.supervision.urlopen", remote)
    assert review("claude", "test-key", "reference", [("Primary angle", image)], image, "es") == {
        "text": "Revisa el encaje."
    }

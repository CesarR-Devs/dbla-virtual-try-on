from html.parser import HTMLParser
from pathlib import Path

from PIL import Image

from app.store import State
from app.window import Api

INDEX = Path(__file__).resolve().parent.parent / "web" / "index.html"
VOID = {"meta", "link", "br", "img", "input", "hr", "source"}


def test_top_level_views_are_not_inside_the_catalog_view():
    stack, inside = [], {}

    class Tree(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in VOID:
                return
            ident = dict(attrs).get("id")
            if ident in {"client-view", "views-view", "reference-view"}:
                inside[ident] = any(i == "catalog-view" for _, i in stack)
            stack.append((tag, ident))

        def handle_endtag(self, tag):
            if tag in VOID:
                return
            while stack and stack.pop()[0] != tag:
                pass

    Tree().feed(INDEX.read_text(encoding="utf-8"))
    assert set(inside) == {"client-view", "views-view", "reference-view"}
    assert not any(inside.values())


def test_vault_keys_reach_the_api_generators(tree, monkeypatch):
    api = Api(tree.settings)
    monkeypatch.setattr(api._preferences, "key", lambda provider: f"vault-{provider}")
    assert api._generator(tree.settings.work, "gemini").key == "vault-gemini"
    assert api._generator(tree.settings.work, "openai").key == "vault-openai"


def test_approve_does_not_deliver_an_older_result_when_the_latest_is_missing(tree, tmp_path):
    api = Api(tree.settings)
    key = "set/E2343"
    old, new = tmp_path / "old.png", tmp_path / "new.png"
    for path in (old, new):
        Image.new("RGB", (40, 60)).save(path)
    api.attach_result(key, old)
    api.attach_result(key, new)
    new.unlink()
    assert "error" in api.approve(key)
    assert api.store.get(key).state is State.GENERATED

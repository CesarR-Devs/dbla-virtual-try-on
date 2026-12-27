from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from time import monotonic, sleep

from PIL import Image

from app.chrome_bridge import ChromeBridge


def test_upgrade_reconnects_when_previous_window_releases_port(tmp_path, monkeypatch):
    import socket
    import threading
    from types import SimpleNamespace
    from app import chrome_bridge, launcher

    closed = threading.Event()
    window = SimpleNamespace(events=SimpleNamespace(closed=closed))
    bridge = ChromeBridge()
    monkeypatch.setattr(chrome_bridge, "EXTENSION", tmp_path / "extension")
    with socket.socket() as previous:
        previous.bind(("127.0.0.1", 0))
        previous.listen()
        monkeypatch.setattr(chrome_bridge, "PORT", previous.getsockname()[1])
        launcher._connect_chrome(window, bridge, True)
        assert not hasattr(bridge, "server")
    try:
        deadline = monotonic() + 6
        while not hasattr(bridge, "server") and monotonic() < deadline:
            sleep(0.05)
        assert bridge.server.server_port == chrome_bridge.PORT
    finally:
        closed.set()
        if hasattr(bridge, "server"):
            bridge.server.shutdown()
            bridge.server.server_close()


def test_extension_claim_delivers_only_one_validated_result(tmp_path):
    references = tmp_path / "references"
    references.mkdir()
    output = tmp_path / "descarga"
    output.mkdir()
    (tmp_path / "prompt.txt").write_text("Use this dress.", encoding="utf-8")
    for name in ["002-side.png", "001-front.png"]:
        Image.new("RGB", (10, 12)).save(references / name)

    bridge = ChromeBridge()
    assert bridge.prepare(tmp_path) is None
    assert bridge.handle("/claim", {}) == {}
    with ThreadPoolExecutor() as pool:
        result = pool.submit(bridge.prepare, tmp_path)
        deadline = monotonic() + 2
        while not (draft := bridge.handle("/claim", {})) and monotonic() < deadline:
            sleep(0.01)
        assert draft["names"] == ["001-front.png", "002-side.png"]
        assert draft["prompt"] == "Use this dress."
        assert bridge.handle("/claim", {}) == {}
        job = {"id": draft["id"]}
        assert bridge.handle("/photo", {**job, "index": 0})["bytes"]
        bridge.handle("/ready", {**job, "count": 2})
        assert result.result()["automatic_download"]

    image = BytesIO()
    Image.new("RGB", (40, 50), "green").save(image, format="JPEG")
    payload = {**job, "image": image.getvalue()}
    assert bridge.handle("/result", payload)["saved"]
    assert bridge.handle("/result", payload)["error"] == "expired"
    assert (output / "ChatGPT.jpg").read_bytes() == image.getvalue()


def _staging(tmp_path, site=None):
    (tmp_path / "references").mkdir()
    (tmp_path / "descarga").mkdir()
    (tmp_path / "prompt.txt").write_text("p", encoding="utf-8")
    if site:
        (tmp_path / "site.txt").write_text(site, encoding="utf-8")
    for name in ["002-b.png", "001-a.png"]:
        Image.new("RGB", (10, 12)).save(tmp_path / "references" / name)


def test_claim_only_matches_its_site(tmp_path):
    _staging(tmp_path, "gemini")
    bridge = ChromeBridge()
    bridge.handle("/claim", {"site": "gemini"})
    with ThreadPoolExecutor() as pool:
        result = pool.submit(bridge.prepare, tmp_path)
        deadline = monotonic() + 2
        draft = {}
        while not draft and monotonic() < deadline:
            assert bridge.handle("/claim", {"site": "chatgpt"}) == {}
            draft = bridge.handle("/claim", {"site": "gemini"})
            sleep(0.01)
        assert draft["names"] == ["001-a.png", "002-b.png"]
        job = {"id": draft["id"]}
        assert bridge.handle("/photo", {**job, "index": 0})["error"] == "site"
        bridge.handle("/ready", {**job, "count": 2, "site": "gemini"})
        assert result.result()["automatic_download"]
    image = BytesIO()
    Image.new("RGB", (4, 4)).save(image, format="PNG")
    assert bridge.handle("/result", {**job, "image": image.getvalue()})["error"] == "site"
    assert bridge.handle("/result", {**job, "image": image.getvalue(), "site": "gemini"})["saved"]
    assert (tmp_path / "descarga" / "Gemini.png").exists()


def test_prepare_needs_a_recent_claim_from_the_same_site(tmp_path):
    _staging(tmp_path, "gemini")
    bridge = ChromeBridge()
    bridge.handle("/claim", {"site": "chatgpt"})
    assert bridge.prepare(tmp_path) is None


def test_installed_manifest_has_gemini_script(tmp_path):
    from app.chrome_bridge import install_files
    install_files(tmp_path / "ext")
    assert "gemini.js" in (tmp_path / "ext" / "manifest.json").read_text(encoding="utf-8")
    assert (tmp_path / "ext" / "gemini.js").exists()


def test_installed_worker_carries_build_stamp(tmp_path):
    from app.chrome_bridge import build_stamp, install_files
    install_files(tmp_path / "ext")
    worker = (tmp_path / "ext" / "worker.js").read_text(encoding="utf-8")
    assert build_stamp() in worker
    assert "__DBLA_BUILD__" not in worker


def test_recovery_cannot_submit_or_claim_another_chat(tmp_path):
    _staging(tmp_path)
    bridge = ChromeBridge()
    path = "/c/test-123"
    assert bridge.recover(tmp_path, path)
    assert not bridge.handle("/claim", {"site": "chatgpt"})
    assert not bridge.handle("/recover", {"site": "chatgpt", "path": "/c/test-456"})
    assert not bridge.handle("/recover", {"site": "gemini", "path": path})
    item = bridge.handle("/recover", {"site": "chatgpt", "path": path})
    assert item["recover"] and "names" not in item and "autoSend" not in item
    assert not bridge.handle("/recover", {"site": "chatgpt", "path": path})
    image = BytesIO()
    Image.new("RGB", (200, 200)).save(image, format="PNG")
    assert bridge.handle("/result", {"id": item["id"], "image": image.getvalue()})["saved"]
    assert (tmp_path / "descarga" / "ChatGPT.png").read_bytes() == image.getvalue()
    assert not bridge.recover(tmp_path, path)

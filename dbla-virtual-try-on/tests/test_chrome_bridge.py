from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from time import monotonic, sleep

from PIL import Image

from app.chrome_bridge import ChromeBridge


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

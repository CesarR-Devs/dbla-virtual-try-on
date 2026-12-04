import base64
import json
import struct
from pathlib import Path

from PIL import Image

from app import meshy
from app.dress_views import ANGLES
from app.window import Api


def make_triangle_glb(path):
    geometry = struct.pack("<9f", -1, 0, 0, 1, 0, 0, 0, 2, 0)
    gltf = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "buffers": [{"byteLength": len(geometry)}],
        "bufferViews": [{"buffer": 0, "byteLength": len(geometry), "target": 34962}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3",
                       "min": [-1, 0, 0], "max": [1, 2, 0]}],
    }
    document = json.dumps(gltf).encode()
    document += b" " * (-len(document) % 4)
    path.write_bytes(
        struct.pack("<4sIIII", b"glTF", 2, 28 + len(document) + len(geometry), len(document), 0x4E4F534A)
        + document + struct.pack("<II", len(geometry), 0x004E4942) + geometry
    )
    return path


def test_orbit_approvals_resume_and_export(tree, tmp_path):
    api = Api(tree.settings)
    folder = tree.settings.inbox / "set" / "E2343"
    api._pick_folder = lambda _: folder
    api._pick_image = lambda _: frame
    frame = tmp_path / "view.jpg"
    Image.new("RGB", (480, 640), "#808080").save(frame)
    project = api.dress_view_action("create", options={"mode": "orbit"})["project"]
    uid = project["id"]
    parts = {source["name"]: source["file"] for source in project["sources"]}
    mapping = {"0": parts["front.jpg"], "90": parts["side.jpg"], "180": parts["back.jpg"], "270": ""}
    assert "project" in api.dress_view_action("map", uid, {"anchors": mapping, "details": []})
    assert "error" in api.dress_view_action("import_frame", uid, {"angle": 10})
    assert "error" in api.dress_view_action("export", uid)
    stage = api.dress_view_action("generate", uid, {"angle": 0, "engine": "manual"})
    assert "front.jpg" in (Path(stage["staged"]) / "prompt.txt").read_text(encoding="utf-8")

    for angle in (0, 90, 180, 270, *(angle for angle in ANGLES if angle % 90)):
        assert "project" in api.dress_view_action("import_frame", uid, {"angle": angle})
        result = api.dress_view_action("approve_frame", uid, {"angle": angle, "approve": True})["project"]
        assert result["frames"][str(angle)]["approved"]
    api = Api(tree.settings)
    target = Path(api.dress_view_action("export", uid)["path"])
    assert target.parent == tree.settings.output / "360" / "set" / "E2343"
    assert len(list(target.glob("*.jpg"))) == 36
    assert (target / "index.html").is_file()
    assert "270" in (target / "views.js").read_text(encoding="utf-8")
    api._pick_image = lambda _: frame
    regenerated = api.dress_view_action("import_frame", uid, {"angle": 0})["project"]
    assert not regenerated["frames"]["10"]["approved"]
    assert "error" in api.dress_view_action("export", uid)


def test_direct_3d_resumes_provider_job_and_exports_after_approval(tree, tmp_path, monkeypatch):
    api = Api(tree.settings)
    api._pick_folder = lambda _: tree.settings.inbox / "set" / "E2343"
    project = api.dress_view_action("create", options={"mode": "model"})["project"]
    uid = project["id"]
    sources = [source["file"] for source in project["sources"]]
    monkeypatch.setenv("MESHY_API_KEY", "fixture-only")
    monkeypatch.setattr(meshy, "create", lambda key, paths: "12345678-1234-1234-1234-123456789012")
    monkeypatch.setattr(meshy, "check", lambda key, task: {"status": "SUCCEEDED", "progress": 100,
                                                         "model_urls": {"glb": "fixture-only"}})
    monkeypatch.setattr(meshy, "download", lambda url, target: make_triangle_glb(target))
    assert "error" in api.dress_view_action("mesh_submit", uid, {"sources": sources})
    assert api.dress_view_action("mesh_submit", uid, {"sources": sources, "consent": True})["project"]["task"]

    api = Api(tree.settings)
    result = api.dress_view_action("mesh_check", uid)["project"]
    assert result["task"]["downloaded"]
    assert "error" in api.dress_view_action("export", uid)
    assert "error" in api.dress_view_action("derive_orbit", uid, {"front": 0})
    model = result["model"]["file"]
    assert api.dress_view_action("model_chunk", uid, {"file": model, "offset": 0})["size"] > 0
    api.dress_view_action("approve_model", uid, {"file": model, "approve": True})
    target = Path(api.dress_view_action("export", uid)["path"])
    assert (target / "dress.glb").read_bytes()[:4] == b"glTF"
    turn = api.dress_view_action("derive_orbit", uid, {"front": 135})["project"]
    assert turn["render_model"]["front"] == 135
    image = tmp_path / "rendered.png"
    Image.new("RGBA", (90, 120), (0, 0, 0, 0)).save(image)
    capture = base64.b64encode(image.read_bytes()).decode()
    assert "error" in api.dress_view_action("render_frame", turn["id"], {"angle": 10, "capture": capture})
    received = api.dress_view_action("render_frame", turn["id"], {"angle": 0, "capture": capture})["project"]
    assert received["frames"]["0"]["estimated"]
    assert not received["frames"]["0"]["approved"]


def test_fit_sheet_uses_only_selected_calculated_changes_in_prompt(tree):
    api = Api(tree.settings)
    folder = tree.settings.inbox / "set" / "E2343"
    api._pick_image = lambda _: folder / "front.jpg"
    for role in ("clienta", "vestido"):
        api.choose_client_image(role)
    measurements = {"unit": "cm", "waist": {"dress": "72", "body": "76", "ease": "2", "visualize": True},
                    "bust": {"dress": "88", "body": "99"}}
    report = api.preview_client_fit(measurements)
    assert report["rows"][1]["cm"]["gap"] == 4
    assert report["rows"][1]["cm"]["change"] == 6
    assert report["rows"][2]["cm"]["gap"] is None
    in_report = api.preview_client_fit({"unit": "in", "waist": {"dress": "28.3465",
                                                               "body": "29.9213", "ease": "0.7874"}})
    assert round(in_report["rows"][1]["cm"]["change"], 2) == 6
    stage = Path(api.generate_client_sample("manual", False, measurements)["staged_in"])
    prompt = (stage / "prompt.txt").read_text(encoding="utf-8")
    assert "Waist: visually add room by approximately 6.00 cm." in prompt
    assert "99" not in prompt
    assert "Target: 78.0" in (stage / "fit-review.txt").read_text(encoding="utf-8")

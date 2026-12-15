import json
from pathlib import Path

import pytest
from PIL import Image

from app.store import State
from app.window import Api

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"


@pytest.fixture
def api(tree):
    return Api(tree.settings)


@pytest.fixture
def reviewed(api, tmp_path):
    """A job with a generated result, waiting for a person."""
    key = "set/E2343"
    result = tmp_path / "result.png"
    Image.new("RGB", (40, 60), (210, 200, 190)).save(result)
    api.attach_result(key, result)
    api.run_checks(key)
    return key


def test_listing_jobs_includes_the_state_and_the_warnings(api):
    jobs = api.list_jobs()
    assert jobs and all("state" in j and "warnings" in j for j in jobs)


def test_catalog_can_wait_until_after_the_window_opens(tree):
    api = Api(tree.settings, scan_on_start=False)
    assert api.list_jobs() == []
    assert api.rescan() == {}
    assert api.list_jobs()


def test_unavailable_inbox_reports_an_error_then_can_be_retried(tree, tmp_path):
    from dataclasses import replace

    inbox = tmp_path / "not connected"
    api = Api(replace(tree.settings, inbox=inbox), scan_on_start=False)
    assert api.rescan() == {"error": "inbox_unavailable"}
    inbox.mkdir()
    assert api.rescan() == {}
    assert api.list_jobs() == []


def test_approve_delivers_and_records_it(api, reviewed):
    out = api.approve(reviewed)
    assert out["state"] == State.DELIVERED.value
    assert Path(out["delivered"]).exists()


def test_reapproval_keeps_previous_delivery_and_opens_latest(api, reviewed, tmp_path, monkeypatch):
    first = Path(api.approve(reviewed)["delivered"])
    previous = first.read_bytes()
    draft = tmp_path / "replacement.png"
    Image.new("RGB", (48, 64), (105, 95, 91)).save(draft)
    api.attach_result(reviewed, draft)
    assert api.open_job(reviewed)["has_delivery"]
    assert first.read_bytes() == previous
    api.run_checks(reviewed)
    latest = Path(api.approve(reviewed)["delivered"])
    assert latest.parent == first.parent
    assert latest != first
    assert latest.read_bytes() == draft.read_bytes()
    assert first.read_bytes() == previous
    opened = []
    monkeypatch.setattr("app.window.os.startfile", opened.append, raising=False)
    assert api.open_catalog_delivery(reviewed)["path"] == str(latest)
    assert opened == [latest.parent]


def test_dress_angle_and_tour_preference_survive_restart(api):
    key = "set/E2343"
    assert api.choose_catalog_angle(key, 1) == {}
    assert not api.preferences()["guided_tour_seen"]
    assert api.mark_guided_tour_seen() == {}

    reopened = Api(api.settings)
    assert reopened.open_job(key)["primary_index"] == 1
    assert reopened.preferences()["guided_tour_seen"]


def test_approve_refuses_a_job_nobody_reviewed(api):
    assert "error" in api.approve("set/a.jpg")


def test_reject_records_the_reasons_for_the_next_pass(api, reviewed):
    api.reject(reviewed, ["plastic skin", "lace rearranged"])
    assert "plastic skin" in api.open_job(reviewed)["reasons"]


def test_reject_does_not_deliver(api, reviewed, tree):
    api.reject(reviewed, ["plastic skin"])
    assert not list(tree.settings.output.glob("*.png"))


def test_a_result_with_no_face_is_not_measurable_not_a_pass(api, tmp_path):
    key = "set/a.jpg"
    api.attach_result(key, EVIDENCE / "taller-original.jpg")
    assert api.run_checks(key)["skin"]["verdict"] == "not measurable"


def test_checks_report_the_watermark_number(api):
    api.attach_result("set/a.jpg", EVIDENCE / "gemini-playa.jpg")
    assert api.run_checks("set/a.jpg")["watermark"]["value"] > 0


def test_the_crop_question_is_asked_because_nothing_can_detect_it(api):
    assert api.open_job("set/a.jpg")["crop_choice"] == ["not_cut", "same_crop", "needs_photo"]


def test_choosing_needs_photo_names_the_shot_to_ask_for(api):
    r = api.choose_crop("set/a.jpg", "needs_photo")
    assert r["state"] == State.NEEDS_PHOTO.value
    assert "ask_for" in r and r["ask_for"]


def test_choosing_same_crop_answers_the_question_once(api):
    api.choose_crop("set/a.jpg", "same_crop")
    assert api.open_job("set/a.jpg")["crop_choice"] == []


def test_manual_import_keeps_the_reviewed_bytes_when_staging_is_reused(api):
    key = "set/E2343"
    staging = Path(api.generate(key)["staged_in"])
    source = staging / "resultado.png"
    source.write_bytes(b"incomplete")
    assert "error" in api.collect_result(key)
    assert api.open_job(key)["state"] == State.NEW.value

    Image.new("RGB", (40, 60), "red").save(source)
    original = source.read_bytes()
    imported = api.collect_result(key)
    Image.new("RGB", (40, 60), "blue").save(source)
    assert Path(imported["result"]).read_bytes() == original
    assert api.open_job(key)["state"] == State.GENERATED.value


def test_review_details_survive_reopening(api, reviewed):
    api.choose_crop(reviewed, "same_crop")
    api.reject(reviewed, ["encaje distinto"])
    reopened = Api(api.settings)
    job = reopened.open_job(reviewed)
    assert job["report"]["skin"]
    assert job["crop_choice"] == []
    assert job["reasons"] == ["encaje distinto"]
    assert "error" in reopened.run_checks(reviewed)
    assert reopened.open_job(reviewed)["state"] == State.FAILED.value


def test_delivery_can_retry_after_a_conflict(api, reviewed):
    target = api.settings.output / "set" / "E2343" / "set__E2343.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"existing")
    assert "error" in api.approve(reviewed)
    assert api.open_job(reviewed)["state"] == State.APPROVED.value
    assert target.read_bytes() == b"existing"
    target.unlink()
    assert api.approve(reviewed)["state"] == State.DELIVERED.value
    assert "error" in api.run_checks(reviewed)
    assert api.open_job(reviewed)["state"] == State.DELIVERED.value


def test_rescan_registers_new_photos_in_the_same_session(api):
    image = api.settings.inbox / "new.png"
    Image.new("RGB", (40, 60), "red").save(image)
    api.rescan()
    assert api.open_job(image.name)["state"] == State.NEW.value


def test_workspace_folders_persist_and_keep_nested_outputs_out_of_the_inbox(api, tmp_path):
    inbox = tmp_path / "Entrada nueva"
    gown = inbox / "Set 01" / "15"
    gown.mkdir(parents=True)
    output = inbox / "Salida propia"
    output.mkdir()
    Image.new("RGB", (35, 55), "blue").save(gown / "front.jpg")
    Image.new("RGB", (35, 55), "red").save(gown / "back.jpg")
    assert "error" in api.save_workspace_folders(str(inbox), str(inbox))
    assert api.save_workspace_folders(str(inbox), str(output))["output"] == str(output)
    key = "Set 01/15"
    api.attach_result(key, gown / "front.jpg")
    api.store.set_state(key, State.NEEDS_REVIEW)
    delivered = Path(api.approve(key)["delivered"])
    assert delivered.relative_to(output).parts[:2] == ("Set 01", "15")
    reopened = Api(api._base_settings)
    assert list(reopened._jobs) == [key]
    assert reopened.open_job(key)["state"] == State.DELIVERED.value
    series = reopened.start_catalog_series(key, "manual")["series"]
    assert Path(series["results_folder"]).relative_to(output).parts[:3] == ("Series", "Set 01", "15")


def test_catalog_import_uses_the_exact_file_selected(api, tmp_path):
    key = "set/E2343"
    staging = Path(api.generate(key)["staged_in"])
    Image.new("RGB", (40, 60), "red").save(staging / "result.png")
    chosen = tmp_path / "nuevo resultado.webp"
    Image.new("RGB", (40, 60), "blue").save(chosen)
    api._pick_image = lambda _: chosen

    result = api.choose_result(key)
    assert result["filename"] == chosen.name
    assert Path(result["result"]).read_bytes() == chosen.read_bytes()
    api._pick_image = lambda _: None
    assert api.choose_result(key) == {"cancelled": True}
    assert api.open_job(key)["result"] == result["result"]


def test_client_sample_requires_permission_and_keeps_catalog_unchanged(api, tmp_path, monkeypatch):
    from app.generators import GenResult

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    client = tmp_path / "client.jpg"
    dress = tmp_path / "vestido.png"
    Image.new("RGB", (40, 60), "red").save(client)
    Image.new("RGB", (40, 60), "white").save(dress)
    files = iter((client, dress))
    api._pick_image = lambda _: next(files)
    assert api.choose_client_image("clienta")["filename"] == client.name
    assert api.choose_client_image("vestido")["filename"] == dress.name
    catalog = api.list_jobs()

    class Engine:
        def generate(self, prompt, references, out):
            assert "Image 1 is the client" in prompt
            assert references == [client, dress]
            Image.new("RGB", (40, 60), "blue").save(out)
            return GenResult(out)

    monkeypatch.setattr(api, "_generator", lambda *_: Engine())
    assert "permiso" in api.generate_client_sample("openai", False)["error"]
    result = api.generate_client_sample("openai", True)
    assert result["preview"].startswith("data:image/png;base64,")
    assert Path(result["path"]).is_relative_to(api.settings.work / "muestras-clienta")
    assert api.list_jobs() == catalog
    api.clear_client_sample()
    assert "error" in api.generate_client_sample("openai", True)


def test_client_manual_stages_the_two_roles_and_imports_the_chosen_sample(api, tmp_path):
    source = tmp_path / "referencia.png"
    Image.new("RGB", (40, 60), "red").save(source)
    api._pick_image = lambda _: source
    api.choose_client_image("clienta")
    api.choose_client_image("vestido")
    result = api.generate_client_sample("manual", False)
    run = Path(result["staged_in"])
    assert sorted(path.name for path in (run / "references").iterdir()) == [
        "01-clienta.png", "02-vestido.png"
    ]
    assert (run / "prompt.txt").is_file()
    imported = api.choose_client_result()
    assert Path(imported["path"]).read_bytes() == source.read_bytes()


def test_dress_reference_keeps_all_angles_and_can_be_reused_after_restart(api, tmp_path):
    folder = tmp_path / "Set 01" / "15"
    folder.mkdir(parents=True)
    for name in ("espalda.jpg", "frente.jpg", "lateral.png"):
        Image.new("RGB", (40, 60), "white").save(folder / name)
    (folder / "notas.txt").write_text("ignore", encoding="utf-8")
    api._pick_folder = lambda _: folder
    selection = api.choose_reference_folder()
    assert selection["filename_stem"] == "set01-15"
    assert selection["angles"][selection["primary"]] == "frente.jpg"
    assert len(selection["angles"]) == 3

    stage = Path(api.generate_dress_reference("manual", "lateral.png")["staged_in"])
    assert sorted(path.name for path in (stage / "references").iterdir()) == selection["angles"]
    prompt = (stage / "prompt.txt").read_text(encoding="utf-8")
    assert 'REQUIRED OUTPUT VIEWPOINT AND FRAMING: "lateral.png" (attachment 1)' in prompt
    assert '- "espalda.jpg" (attachment 2)' in prompt
    assert '- "frente.jpg" (attachment 3)' in prompt and "#808080" in prompt

    generated = tmp_path / "muestra.jpg"
    Image.new("RGB", (40, 60), "#808080").save(generated)
    api._pick_image = lambda _: generated
    chosen = api.choose_dress_reference_result()
    assert chosen["preview"].startswith("data:image/jpeg")
    assert chosen["filename"] == "set01-15.jpg"
    saved = Path(api.save_dress_reference()["path"])
    assert saved.name == "set01-15.jpg"
    assert saved.read_bytes() == generated.read_bytes()
    assert saved.is_relative_to(api.settings.work / "referencias-vestidos")
    metadata = json.loads(saved.with_suffix(".json").read_text(encoding="utf-8"))
    assert metadata["angles"] == ["lateral.png", "espalda.jpg", "frente.jpg"]
    assert metadata["engine"] == "manual"
    assert metadata["set"] == "Set 01"
    alternate = tmp_path / "otra-muestra.png"
    Image.new("RGB", (40, 60), "blue").save(alternate)
    api._pick_image = lambda _: alternate
    assert api.choose_dress_reference_result()["filename"] == "set01-15.png"
    assert "Ya existe" in api.save_dress_reference()["error"]
    assert sorted(path.name for path in saved.parent.iterdir()) == ["set01-15.jpg", "set01-15.json"]
    assert saved.read_bytes() == generated.read_bytes()

    reopened = Api(api.settings)
    assert len(api.list_jobs()) == len(reopened.list_jobs())

    def pick_library(directory):
        assert directory == saved.parent
        return saved

    reopened._pick_image = pick_library
    assert reopened.choose_client_image("vestido", True)["filename"] == saved.name


def test_dress_reference_reports_unreadable_images_instead_of_omitting_them(api, tmp_path):
    Image.new("RGB", (40, 60), "white").save(tmp_path / "frente.jpg")
    (tmp_path / "espalda.png").write_bytes(b"interrupted")
    api._pick_folder = lambda _: tmp_path
    assert api.choose_reference_folder()["unreadable"] == ["espalda.png"]
    assert "espalda.png" in api.generate_dress_reference("manual", "frente.jpg")["error"]


def test_chatgpt_reference_prompt_matches_exact_staged_attachment_names(api, tmp_path):
    for name in ("frente.jpeg", "lateral vestido.webp"):
        Image.new("RGB", (40, 60), "white").save(tmp_path / name)
    api._pick_folder = lambda _: tmp_path
    api.choose_reference_folder()
    run = Path(api.generate_dress_reference("chatgpt_web", "lateral vestido.webp")["staged_in"])
    prompt = (run / "prompt.txt").read_text(encoding="utf-8")
    assert 'REQUIRED OUTPUT VIEWPOINT AND FRAMING: "001-lateral vestido.png"' in prompt
    assert '- "002-frente.jpg" (attachment 2)' in prompt
    assert sorted(path.name for path in (run / "references").iterdir()) == [
        "001-lateral vestido.png", "002-frente.jpg",
    ]


def test_catalog_previews_each_angle_in_a_dress_set(api):
    key = "set/E2343"
    job = api.open_job(key)
    assert len(job["references"]) == 3
    assert all(api.preview_catalog_angle(key, index, True).startswith("data:image/png")
               for index in range(3))
    assert api.preview_catalog_angle(key, 0) == api.preview(key, "original")
    assert api.preview_catalog_angle(key, -1) == ""
    assert api.preview_catalog_angle(key, 3) == ""


def test_catalog_thumbnail_choice_sets_first_attachment_and_prompt(api):
    key = "set/E2343"
    job = api.open_job(key)
    index = next(i for i, value in enumerate(job["references"]) if Path(value).name == "back.jpg")
    assert index != job["primary_index"]
    assert api.choose_catalog_angle(key, index) == {}
    assert api.open_job(key)["primary_index"] == index
    assert api.open_job(key)["primary"] == job["primary"]
    assert 'PRIMARY DRESS PHOTO: "back.jpg" (attachment 1)' in api.build_prompt(key)["prompt"]
    result = api.generate(key, engine="chatgpt_web")
    run = Path(result["staged_in"])
    assert sorted(p.name for p in (run / "references").iterdir())[0] == "001-back.jpg"
    prompt = (run / "prompt.txt").read_text(encoding="utf-8")
    assert 'PRIMARY DRESS PHOTO: "001-back.jpg" (attachment 1)' in prompt
    assert "front-facing" not in prompt


def test_optional_catalog_preparation_keeps_original_camera_for_each_angle(api, monkeypatch):
    import numpy as np

    from app.generators import GenResult

    monkeypatch.setattr("app.cleanup.foreground_mask", lambda image: np.ones(image.shape[:2], dtype=bool))
    key = "set/E2343"
    job = api.open_job(key)
    front_index = next(i for i, path in enumerate(job["references"]) if Path(path).name == "front.jpg")
    detail_index = next(i for i, path in enumerate(job["references"]) if Path(path).name == "back.jpg")
    front, detail = (Path(job["references"][i]) for i in (front_index, detail_index))
    exif = Image.Exif()
    exif[274] = 6
    photo = Image.new("RGB", (120, 70), "ivory")
    photo.paste("black", (0, 0, 120, 15))
    photo.save(detail, exif=exif)
    original_bytes = detail.read_bytes()
    initial_state = job["state"]
    assert not api.build_prompt(key)["has_lock_sheet"]
    assert not api.catalog_preparation(key, detail_index)["cleaned"]

    assert api.choose_catalog_angle(key, detail_index) == {}
    assert api.save_catalog_dress_details(key, {"neckline": "Scalloped lace"}) == {}
    assert api.save_catalog_shot(key, detail_index, "detail") == {}
    assert api.choose_crop(key, "same_crop")["key"] == key
    preview = api.preview_catalog_cleanup(key, detail_index)
    assert preview["original"] and preview["cleaned"]
    assert detail.read_bytes() == original_bytes
    assert "CLEANED COPY" not in api.build_prompt(key)["prompt"]
    assert api.set_catalog_cleanup(key, detail_index, True)["cleaned"]
    assert api.open_job(key)["state"] == initial_state

    reopened = type(api)(api.settings, scan_on_start=False)
    reopened._jobs = api._jobs.copy()
    preparation = reopened.catalog_preparation(key, detail_index)
    assert preparation["cleaned"] and preparation["fields"]["neckline"] == "Scalloped lace"
    assert not reopened.catalog_preparation(key, front_index)["cleaned"]
    assert reopened.open_job(key)["shot"] == "detail"

    staged = Path(api.generate(key, engine="chatgpt_web")["staged_in"])
    prompt = (staged / "prompt.txt").read_text(encoding="utf-8")
    attachments = sorted((staged / "references").iterdir())
    assert attachments[0].name == "001-back.jpg"
    with Image.open(attachments[0]) as image:
        assert image.size == (70, 120) and image.getexif().get(274, 1) == 1
    assert 'PRIMARY DRESS PHOTO: "001-back.jpg" (attachment 1)' in prompt
    assert "70:120 aspect ratio" in prompt and "marked this as a close-up" in prompt
    assert "Scalloped lace" in prompt and "must still run off" in prompt
    cleaned = attachments[-1]
    assert f'CLEANED COPY: "{cleaned.name}" (attachment 4)' in prompt
    with Image.open(cleaned) as image:
        assert image.size == (70, 120)

    calls = []

    class Generator:
        def generate(self, prompt, references, out):
            calls.append((prompt, references))
            out.parent.mkdir(parents=True)
            Image.new("RGB", (48, 48), "blue").save(out)
            return GenResult(out)

    monkeypatch.setattr(api, "_generator", lambda *_: Generator())
    api.choose_catalog_angle(key, front_index)
    api.start_catalog_series(key, "manual", use_current_result=False)
    api.confirm_catalog_series_anchor(key)
    api.next_catalog_series_angle(key)
    (front_prompt, front_sources), (detail_prompt, detail_sources), *_ = calls
    assert front_sources[0] == front
    assert "marked this as a close-up" not in front_prompt and "CLEANED COPY" not in front_prompt
    assert "must still run off" not in front_prompt
    assert detail_sources[0].name == detail.name
    assert 'REQUIRED CAMERA VIEW: "back.jpg"' in detail_prompt
    assert "70:120 aspect ratio" in detail_prompt and "marked this as a close-up" in detail_prompt
    assert "Scalloped lace" in detail_prompt and "CLEANED COPY" in detail_prompt
    assert api.catalog_series_framing_changed(key, 1)

    assert api.set_catalog_cleanup(key, detail_index, False) == {"cleaned": False}
    api.choose_catalog_angle(key, detail_index)
    assert "CLEANED COPY" not in api.build_prompt(key)["prompt"]
    assert detail.read_bytes() == original_bytes


def test_catalog_series_waits_for_anchor_and_reuses_it_for_each_angle(api, monkeypatch):
    from app.generators import GenResult

    key = "set/E2343"
    assert api.choose_catalog_angle(key, 1) == {}
    calls = []

    class Generator:
        def generate(self, prompt, references, out):
            calls.append((prompt, list(references)))
            out.parent.mkdir(parents=True)
            Image.new("RGB", (40, 60), "blue").save(out)
            return GenResult(out)

    monkeypatch.setattr(api, "_generator", lambda *_: Generator())
    baseline = api.open_job(key)["state"]
    series = api.start_catalog_series(key, "manual")["series"]
    assert series["total"] == 3
    assert series["needs_anchor_confirmation"]
    assert series["angles"][0] == calls[0][1][0].name == "back.jpg"
    assert len(api.next_catalog_series_angle(key)["series"]["results"]) == 1
    second = api.confirm_catalog_series_anchor(key)["series"]
    assert len(second["results"]) == 2
    complete = api.next_catalog_series_angle(key)["series"]
    assert len(complete["results"]) == 3
    anchor = Path(complete["folder"]) / "resultados" / complete["results"][0]
    for index in (1, 2):
        prompt, references = calls[index]
        assert references[0].name == series["angles"][index]
        assert references[1] == anchor
        assert f'REQUIRED CAMERA VIEW: "{references[0].name}"' in prompt
        assert f'CONTINUITY ANCHOR: "{anchor.name}"' in prompt
        assert "Disregard its camera distance, zoom, aspect ratio and framing" in prompt
        assert "A close-up must remain a close-up" in prompt
        assert "60:90 aspect ratio" in prompt
    assert api.open_job(key)["state"] == baseline
    assert api.preview_catalog_series_angle(key, 2).startswith("data:image/png")


def test_chatgpt_catalog_series_imports_base_and_prepares_next_angle(api):
    key = "set/E2343"
    first = api.start_catalog_series(key, "chatgpt_web")
    stage = Path(first["staged_in"])
    download = stage / "descarga" / "first.png"
    Image.new("RGB", (40, 60), "gray").save(download)
    assert api.import_chatgpt_download("series", key)["series"]["needs_anchor_confirmation"]
    second = api.confirm_catalog_series_anchor(key)
    stage = Path(second["staged_in"])
    names = sorted(path.name for path in (stage / "references").iterdir())
    assert len(names) == 2 and names[0].startswith("001-")
    assert names[1].startswith("002-001-")
    assert f'CONTINUITY ANCHOR: "{names[1]}"' in (stage / "prompt.txt").read_text()


def test_catalog_series_reuses_existing_result_and_its_original_angle(api):
    key = "set/E2343"
    job = api.open_job(key)
    index = next(i for i, path in enumerate(job["references"]) if Path(path).name == "back.jpg")
    api.choose_catalog_angle(key, index)
    current_run = Path(api.generate(key, engine="chatgpt_web")["staged_in"])
    download = current_run / "descarga" / "back-result.png"
    Image.new("RGB", (40, 60), "blue").save(download)
    api.choose_catalog_angle(key, 0)
    imported = api.import_chatgpt_download("catalog", key)
    original = Path(imported["result"])
    # The original angle is recorded in SQLite, even after restarting the app.
    reopened = Api(api.settings)
    result = reopened.start_catalog_series(key, "chatgpt_web")
    assert result["reused_current"] and "staged_in" not in result
    series = result["series"]
    assert series["angles"][0] == "back.jpg" and series["needs_anchor_confirmation"]
    anchor = Path(series["folder"]) / "resultados" / series["results"][0]
    assert anchor.read_bytes() == original.read_bytes()
    next_angle = reopened.confirm_catalog_series_anchor(key)
    files = sorted(p.name for p in (Path(next_angle["staged_in"]) / "references").iterdir())
    assert files == ["001-front.jpg", "002-001-back.png"]


def test_approved_catalog_series_survives_restart_and_regenerates_one_angle(api, tmp_path):
    key = "set/E2343"
    principal = tmp_path / "approved-main.png"
    Image.new("RGB", (40, 60), "white").save(principal)
    api.attach_result(key, principal)
    api.store.set_state(key, State.NEEDS_REVIEW)
    delivered = Path(api.approve(key)["delivered"])
    original_bytes = delivered.read_bytes()
    initial = api.start_catalog_series(key, "chatgpt_web")
    assert initial["reused_current"]
    second = api.confirm_catalog_series_anchor(key)
    download = Path(second["staged_in"]) / "descarga" / "side.png"
    Image.new("RGB", (40, 60), "blue").save(download)

    reopened = Api(api.settings)
    assert reopened.catalog_series(key)["waiting"]
    imported = reopened.import_chatgpt_download("series", key)["series"]
    assert len(imported["results"]) == 2
    previous = Path(imported["results_folder"]) / imported["results"][1]
    replacement = reopened.regenerate_catalog_series_angle(key, 1, "chatgpt_web")
    download = Path(replacement["staged_in"]) / "descarga" / "new-side.png"
    Image.new("RGB", (40, 60), "red").save(download)

    again = Api(api.settings)
    replacement = again.import_chatgpt_download("series", key)
    assert replacement["replaced"]
    assert len(replacement["series"]["results"]) == 2
    assert replacement["series"]["results"][1] != previous.name
    assert previous.is_file() and delivered.read_bytes() == original_bytes
    assert again.open_job(key)["state"] == State.DELIVERED.value
    new_series = again.start_catalog_series(key, "chatgpt_web", False)
    assert new_series["series"]["folder"] != imported["folder"]
    assert previous.is_file()

    # A new primary can arrive from ChatGPT even when the earlier image was delivered.
    main = again.generate(key, engine="chatgpt_web")
    download = Path(main["staged_in"]) / "descarga" / "new-main.png"
    Image.new("RGB", (40, 60), "black").save(download)
    assert again.import_chatgpt_download("catalog", key)["state"] == State.GENERATED.value
    assert delivered.read_bytes() == original_bytes


def test_catalog_background_is_optional_and_labeled_separately_from_the_dress(api, tmp_path):
    key = "set/E2343"
    background = tmp_path / "jardín.webp"
    Image.new("RGB", (40, 60), "green").save(background)
    api._pick_image = lambda _: background
    assert api.choose_catalog_background(key)["name"] == background.name
    assert api.open_job("set/a.jpg")["background"] == ""
    assert api.open_job(key)["background"] == background.name

    result = api.generate(key, engine="chatgpt_web")
    run = Path(result["staged_in"])
    references = sorted(path.name for path in (run / "references").iterdir())
    assert len(references) == 4
    assert references[-1].startswith("004-ambiente-")
    prompt = (run / "prompt.txt").read_text(encoding="utf-8")
    assert f'BACKGROUND ONLY: "{references[-1]}" (attachment 4)' in prompt
    assert "tropical lawn" not in prompt
    assert len(api.open_job(key)["references"]) == 3

    api.clear_catalog_background(key)
    assert api.open_job(key)["background"] == ""
    assert "tropical lawn" in api.build_prompt(key)["prompt"]


def test_catalog_can_use_only_a_library_reference_from_the_same_dress_folder(api):
    key = "set/E2343"
    library = api.settings.work / "referencias-vestidos"
    library.mkdir()
    saved = library / "set-e2343.png"
    Image.new("RGB", (40, 60), "white").save(saved)
    metadata = saved.with_suffix(".json")
    metadata.write_text(json.dumps({"folder": str(api.settings.inbox / "other" / "E2343")}))
    assert not api.open_job(key)["saved_reference"]
    assert "error" in api.choose_catalog_library(key, True)

    metadata.write_text(json.dumps({"folder": str(api.settings.inbox / "set" / "E2343")}))
    assert api.open_job(key)["saved_reference"] == saved.name
    assert not api.open_job(key)["use_saved_reference"]
    assert api.choose_catalog_library(key, True) == {}
    assert api.preview_catalog_library(key).startswith("data:image/png")

    stage = Path(api.generate(key, engine="chatgpt_web")["staged_in"])
    attachments = sorted(path.name for path in (stage / "references").iterdir())
    prompt = (stage / "prompt.txt").read_text(encoding="utf-8")
    assert len(attachments) == 4
    assert attachments[:2] == ["001-front.jpg", "002-set-e2343.png"]
    assert 'PRIMARY DRESS PHOTO: "001-front.jpg" (attachment 1)' in prompt
    assert 'PRIMARY DRESS REFERENCE: "002-set-e2343.png" (attachment 2)' in prompt
    assert "saved cutout supplies garment details only" in prompt
    assert "front-facing" not in prompt
    api.choose_catalog_library(key, False)
    assert "PRIMARY DRESS REFERENCE" not in api.build_prompt(key)["prompt"]


def test_extension_setup_connected(api, monkeypatch):
    from time import monotonic
    from app.chrome_bridge import bridge
    monkeypatch.setattr(bridge, "server", object(), raising=False)
    monkeypatch.setattr(bridge, "last_seen", {"chatgpt": monotonic()})
    assert api.extension_setup()["connected"] is True
    monkeypatch.setattr(bridge, "last_seen", {"chatgpt": monotonic() - 60})
    assert api.extension_setup()["connected"] is False


def test_extension_setup_outdated(api, monkeypatch):
    from time import monotonic
    from app.chrome_bridge import bridge
    monkeypatch.setattr(bridge, "server", object(), raising=False)
    monkeypatch.setattr(bridge, "last_seen", {"chatgpt": monotonic()})
    monkeypatch.setattr(bridge, "build", "abc", raising=False)
    monkeypatch.setattr(bridge, "seen_build", "abc", raising=False)
    assert api.extension_setup()["outdated"] is False
    monkeypatch.setattr(bridge, "seen_build", "", raising=False)
    assert api.extension_setup()["outdated"] is True
    monkeypatch.setattr(bridge, "last_seen", {"chatgpt": monotonic() - 60})
    assert api.extension_setup()["outdated"] is False


def test_extension_open_site_urls(api, monkeypatch):
    import subprocess
    calls = []
    monkeypatch.setattr("app.chrome_connection.chrome_path", lambda: Path("chrome.exe"))
    monkeypatch.setattr(subprocess, "Popen", lambda cmd: calls.append(cmd))
    clipboard = []
    monkeypatch.setattr(api, "_copy_to_clipboard", lambda data: clipboard.append(data))
    assert api.extension_open_site("gemini") == {"opened": True}
    api.extension_open_site("chatgpt")
    assert api.extension_open_chrome() == {"opened": True, "copied": True}
    assert [c[1] for c in calls] == ["https://gemini.google.com/app", "https://chatgpt.com/", "about:blank"]
    assert clipboard == [b"chrome://extensions"]
    monkeypatch.setattr("app.chrome_connection.chrome_path", lambda: None)
    assert "error" in api.extension_open_site("gemini")


def test_busy_clipboard_reports_an_error_for_the_extension_path(api, monkeypatch):
    import subprocess

    def busy(data):
        raise subprocess.CalledProcessError(1, "x")

    monkeypatch.setattr(api, "_copy_to_clipboard", busy)
    assert "error" in api.extension_copy_path()

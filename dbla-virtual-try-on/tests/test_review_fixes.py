"""Regressions for the findings of the 2026-11-25 branch review.

Each test names the finding it pins. They live together because they were found
together, by driving the code rather than reading it.
"""
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from app.checks import artifacts
from app.deliver import delivered_name
from app.scanner import scan
from app.settings import OUTPUT_DIR_NAME, Settings
from app.store import State
from app.window import Api

EVIDENCE = Path(__file__).resolve().parent.parent / "docs" / "evidencia" / "referencias"


def _inbox(tmp_path, name="DBLA-Studio"):
    inbox = tmp_path / name
    inbox.mkdir(parents=True, exist_ok=True)
    return Settings(inbox=inbox, output=inbox / OUTPUT_DIR_NAME, work=tmp_path / "work")


def _photo(path, size=(40, 60)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 190, 180)).save(path)
    return path


# --- C3: a dotted set name collapsed every gown onto one delivered filename ---------

def test_a_dotted_set_name_does_not_collapse_two_gowns():
    assert delivered_name("Set 11.6.25/E2343", ".png") != delivered_name(
        "Set 11.6.25/E9999", ".png")


def test_the_delivered_name_keeps_the_whole_set_name():
    assert delivered_name("Set 11.6.25/E2343", ".png") == "Set 11.6.25__E2343.png"


def test_delivery_refuses_to_overwrite_an_existing_file(tmp_path):
    from app.deliver import deliver
    from app.store import Store
    settings = _inbox(tmp_path)
    source = _photo(tmp_path / "set" / "a.jpg")
    store = Store(settings.db)
    job = next(j for j in scan(settings) if True) if list(scan(settings)) else None
    # build a job by hand: the inbox copy is elsewhere
    from app.scanner import Job
    job = Job(key="set/a.jpg", primary=source, references=[source], kind="single",
              sha256="c" * 64)
    store.upsert(job)
    store.set_state(job.key, State.NEEDS_REVIEW)
    store.set_state(job.key, State.APPROVED)
    deliver(job.key, source, settings, store)
    store.set_state(job.key, State.NEEDS_REVIEW)
    store.set_state(job.key, State.APPROVED)
    with pytest.raises(FileExistsError):
        deliver(job.key, source, settings, store)


# --- I3: the output folder was matched case-sensitively ----------------------------

def test_a_lowercase_output_folder_is_still_skipped(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "aprobadas" / "already_done.jpg")
    _photo(settings.inbox / "set" / "a.jpg")
    assert not any("aprobadas" in j.key.lower() for j in scan(settings))


# --- I2: a gown folder at depth 1 was only flagged when filenames said "front" ------

def test_a_depth_one_folder_is_flagged_whatever_the_filenames_are(tmp_path):
    settings = _inbox(tmp_path)
    for name in ("IMG_0401.jpg", "IMG_0402.jpg", "IMG_0403.jpg"):
        _photo(settings.inbox / "E9999" / name)
    jobs = [j for j in scan(settings) if j.key.startswith("E9999")]
    assert jobs and all(j.warnings for j in jobs)


# --- I4: a truncated but stable JPEG became a job ----------------------------------

def test_a_truncated_jpeg_is_not_a_job(tmp_path):
    settings = _inbox(tmp_path)
    good = _photo(settings.inbox / "set" / "ok.jpg")
    half = settings.inbox / "set" / "half.jpg"
    half.write_bytes((EVIDENCE / "gemini-playa.jpg").read_bytes()[:3000])
    keys = {j.key for j in scan(settings)}
    assert "set/ok.jpg" in keys and "set/half.jpg" not in keys


# --- I5: an unready angle vanished from an angles job without a word ---------------

def test_a_gown_folder_with_an_unreadable_angle_says_so(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "set" / "E1" / "front.jpg")
    (settings.inbox / "set" / "E1" / "back.jpg").write_bytes(b"")
    job = next(j for j in scan(settings) if j.key == "set/E1")
    assert any("angle" in w or "ángulo" in w for w in job.warnings)


# --- I6: "1" matched almost every camera filename ----------------------------------

def test_a_numbered_camera_filename_is_not_read_as_a_front_view(tmp_path):
    from app.scanner import _pick_primary
    settings = _inbox(tmp_path)
    back = _photo(settings.inbox / "s" / "g" / "back1.jpg", size=(30, 40))
    front = _photo(settings.inbox / "s" / "g" / "frente.jpg", size=(80, 120))
    assert _pick_primary([back, front]) == front


# --- C4: the watermark check steered away from the defect and never said "unknown" --

def test_a_ghosted_sky_is_found_even_with_a_flat_patch_elsewhere(tmp_path):
    image = cv2.imread(str(EVIDENCE / "gemini-playa.jpg"))
    h, w = image.shape[:2]
    image[int(h * 0.75):, :int(w * 0.5)] = 128          # a flat grey corner
    probe = tmp_path / "with_flat_corner.png"
    cv2.imwrite(str(probe), image)
    assert artifacts.watermark_ghost(probe) > artifacts.SKY_CLEAN


def test_an_image_with_nowhere_flat_to_look_is_not_measurable(tmp_path):
    noise = (np.random.default_rng(0).random((400, 400, 3)) * 255).astype(np.uint8)
    probe = tmp_path / "noise.png"
    cv2.imwrite(str(probe), noise)
    assert artifacts.watermark_ghost(probe) is None


# --- I1: the check for the project's worst failure was never attempted -------------

def test_frame_extension_has_no_automated_check_and_the_reason_is_recorded():
    """Attempted and measured, not skipped: a fifth method separated the committed pair
    by only 1.4x (borders 25.2 against 35.2), inside the variation between two studio
    backdrops. What guards the disaster instead is structural — see the next test."""
    assert not hasattr(artifacts, "shows_more_than_source")
    assert "1.4x" in Path(artifacts.__file__).read_text(encoding="utf-8")


def test_the_cutout_cannot_state_where_the_gown_ends(tmp_path):
    """The structural guard: a train leaving the frame keeps its pixels, not grey."""
    from app.cleanup import isolate_on_grey
    out = isolate_on_grey(EVIDENCE / "taller-original.jpg", tmp_path / "o.png")
    src = cv2.imread(str(EVIDENCE / "taller-original.jpg"))
    res = cv2.imread(str(out))
    band = max(1, int(min(src.shape[:2]) * 0.04))
    assert np.array_equal(src[:band], res[:band])
    assert np.array_equal(src[:, -band:], res[:, -band:])


# --- C1 and C2: the pipeline could not be finished, and the prompt was never built --

def test_a_job_can_be_taken_from_scan_to_delivered_through_the_api_alone(tmp_path):
    """No api.store.set_state anywhere: only what the page can call.

    The first version of this walk set NEEDS_REVIEW by hand, which is how a branch
    whose approve path could never be reached passed its own end-to-end check.
    """
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "Set 1" / "E2343" / "front.jpg")
    api = Api(settings)
    key = "Set 1/E2343"

    api.choose_crop(key, "same_crop")
    api.attach_result(key, EVIDENCE / "gemini-condicion-fallo.jpg")
    api.run_checks(key)
    out = api.approve(key)
    assert "error" not in out, out
    assert out["state"] == State.DELIVERED.value
    assert Path(out["delivered"]).exists()


def test_the_api_builds_the_prompt_and_it_carries_the_fail_conditions(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "Set 1" / "E2343" / "front.jpg")
    api = Api(settings)
    text = api.build_prompt("Set 1/E2343", scene="tropical lawn")["prompt"]
    assert "has failed" in text and "pores" in text
    assert "Invent no lace" in text


def test_a_cut_source_puts_the_no_extending_clause_in_the_prompt(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "Set 1" / "E2343" / "front.jpg")
    api = Api(settings)
    api.choose_crop("Set 1/E2343", "same_crop")
    assert "must still run off" in api.build_prompt("Set 1/E2343", scene="lawn")["prompt"]


# --- I9: results and answers were in memory only -----------------------------------

def test_a_result_survives_a_restart(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "Set 1" / "E2343" / "front.jpg")
    Api(settings).attach_result("Set 1/E2343", EVIDENCE / "gemini-condicion-fallo.jpg")
    assert Api(settings).open_job("Set 1/E2343")["result"]


# --- I10: the only authoritative skin mode was unreachable from the window ---------

def test_the_operator_can_point_the_skin_check_at_a_region(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "Set 1" / "E2343" / "front.jpg")
    api = Api(settings)
    api.attach_result("Set 1/E2343", EVIDENCE / "gemini-playa.jpg")
    report = api.run_checks("Set 1/E2343", region=[0.47, 0.16, 0.10, 0.05])
    assert report["skin"]["verdict"] == "too smooth"


# --- I11: the shot to ask for came from the job key --------------------------------

def test_a_back_only_folder_asks_for_a_back_photograph(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "Set 1" / "E2343" / "espalda.jpg")
    api = Api(settings)
    assert "back" in api.choose_crop("Set 1/E2343", "needs_photo")["ask_for"]


# --- the generator is chosen in settings, not hardcoded -----------------------------

def test_the_generator_defaults_to_manual(tmp_path):
    settings = _inbox(tmp_path)
    _photo(settings.inbox / "Set 1" / "E1" / "front.jpg")
    assert Api(settings).generate("Set 1/E1")["generator"] == "manual"


def test_chrome_can_be_chosen_in_settings(tmp_path):
    from app.settings import load_settings
    cfg = tmp_path / "settings.yaml"
    cfg.write_text(f'inbox: "{(tmp_path / "in").as_posix()}"\ngenerator: chrome\n'
                   f'chrome_profile: "{(tmp_path / "prof").as_posix()}"\n', encoding="utf-8")
    s = load_settings(cfg)
    assert s.generator == "chrome" and s.chrome_profile is not None


def test_an_unknown_generator_name_is_refused_at_load(tmp_path):
    from app.settings import load_settings
    cfg = tmp_path / "settings.yaml"
    cfg.write_text(f'inbox: "{(tmp_path / "in").as_posix()}"\ngenerator: magic\n',
                   encoding="utf-8")
    with pytest.raises(ValueError, match="magic"):
        load_settings(cfg)


def test_chrome_without_a_profile_is_refused_at_load(tmp_path):
    from app.settings import load_settings
    cfg = tmp_path / "settings.yaml"
    cfg.write_text(f'inbox: "{(tmp_path / "in").as_posix()}"\ngenerator: chrome\n',
                   encoding="utf-8")
    with pytest.raises(ValueError, match="chrome_profile"):
        load_settings(cfg)

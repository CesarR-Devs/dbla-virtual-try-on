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


def test_approve_delivers_and_records_it(api, reviewed):
    out = api.approve(reviewed)
    assert out["state"] == State.DELIVERED.value
    assert Path(out["delivered"]).exists()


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

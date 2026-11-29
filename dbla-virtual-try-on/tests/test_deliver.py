from pathlib import Path

import pytest
from PIL import Image

from app.deliver import deliver
from app.scanner import Job, scan
from app.store import State, Store


@pytest.fixture
def image(tmp_path):
    path = tmp_path / "generated.png"
    Image.new("RGB", (40, 60), (220, 210, 200)).save(path)
    return path


@pytest.fixture
def approved(tree, image):
    store = Store(tree.settings.work / "vto.db")
    job = next(j for j in scan(tree.settings) if j.key == "set/E2343")
    store.upsert(job)
    store.set_state(job.key, State.NEEDS_REVIEW)
    store.set_state(job.key, State.APPROVED)
    return store, job


def test_an_approved_image_lands_in_aprobadas(tree, approved, image):
    store, job = approved
    out = deliver(job.key, image, tree.settings, store)
    assert out.relative_to(tree.settings.output).parts == ("set", "E2343", "set__E2343.png")
    assert out.exists()


def test_a_delivered_image_is_not_picked_up_as_new_input(tree, approved, image):
    store, job = approved
    deliver(job.key, image, tree.settings, store)
    assert not any(j.key.startswith("Aprobadas") for j in scan(tree.settings))


def test_delivering_moves_the_job_to_delivered(tree, approved, image):
    store, job = approved
    deliver(job.key, image, tree.settings, store)
    assert store.get(job.key).state is State.DELIVERED


def test_delivering_an_unapproved_job_is_refused(tree, image):
    store = Store(tree.settings.work / "vto.db")
    job = next(j for j in scan(tree.settings) if j.key == "set/E2343")
    store.upsert(job)
    with pytest.raises(ValueError, match="APPROVED"):
        deliver(job.key, image, tree.settings, store)


def test_the_delivered_name_carries_the_set_and_the_gown(tree, approved, image):
    store, job = approved
    out = deliver(job.key, image, tree.settings, store)
    assert "set" in out.name and "E2343" in out.name


def test_the_source_image_is_left_alone(tree, approved, image):
    store, job = approved
    before = image.read_bytes()
    deliver(job.key, image, tree.settings, store)
    assert image.read_bytes() == before

from dataclasses import replace

import pytest

from app.scanner import Job
from app.store import State, Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "vto.db")


@pytest.fixture
def job(tmp_path):
    return Job(key="set/a.jpg", primary=tmp_path / "a.jpg", references=[tmp_path / "a.jpg"],
               kind="single", sha256="a" * 64)


def test_rescanning_the_same_bytes_adds_nothing(store, job):
    store.upsert(job)
    store.upsert(job)
    assert len(store.all()) == 1


def test_a_renamed_file_with_the_same_bytes_is_the_same_job(store, job):
    store.upsert(job)
    store.upsert(replace(job, key="set/renamed.jpg"))
    assert len(store.all()) == 1
    assert store.get("set/renamed.jpg").key == "set/renamed.jpg"


def test_state_changes_are_kept_as_history(store, job):
    store.upsert(job)
    store.set_state(job.key, State.GENERATED)
    store.set_state(job.key, State.FAILED, "gate said no")
    assert [h[0] for h in store.history(job.key)] == [State.NEW, State.GENERATED, State.FAILED]


def test_the_reason_for_a_state_is_kept(store, job):
    store.upsert(job)
    store.set_state(job.key, State.FAILED, "gate said no")
    assert store.history(job.key)[-1][1] == "gate said no"


def test_approving_requires_passing_through_review(store, job):
    store.upsert(job)
    with pytest.raises(ValueError, match="NEEDS_REVIEW"):
        store.set_state(job.key, State.APPROVED)


def test_approving_after_review_is_allowed(store, job):
    store.upsert(job)
    store.set_state(job.key, State.NEEDS_REVIEW)
    store.set_state(job.key, State.APPROVED)
    assert store.get(job.key).state is State.APPROVED


def test_a_reopened_database_remembers_everything(tmp_path, job):
    Store(tmp_path / "vto.db").upsert(job)
    assert len(Store(tmp_path / "vto.db").all()) == 1

from dataclasses import replace
from pathlib import Path

import pytest

from app.locksheet import LockSheet
from app.prompt import build
from app.scanner import Job


@pytest.fixture
def sheet():
    return LockSheet(
        sku="E2343", view="front", silhouette="fit and flare",
        neckline="deep V with a scalloped lace edge", straps="beaded spaghetti straps",
        lace="large floral applique over tulle", train="sweep, scalloped lace hem",
        finish="matte lace over nude lining", colour_hex="#F2EBE0",
        key_features=["scalloped V neckline"], unknowns=[],
        written_at="2026-11-25", written_from=["front.jpg"])


@pytest.fixture
def job(tmp_path):
    return Job(key="set/E2343", primary=tmp_path / "front.jpg",
               references=[tmp_path / "front.jpg"], kind="angles", sha256="a" * 64)


def test_the_fail_condition_block_is_present(job, sheet):
    text = build(job, sheet, "tropical lawn", source_is_cut=False)
    assert "has failed" in text
    assert "pores" in text


def test_a_cut_source_forbids_extending_the_gown(job, sheet):
    assert "must still run off" in build(job, sheet, "lawn", source_is_cut=True)


def test_an_uncut_source_does_not_mention_running_off_the_edge(job, sheet):
    assert "must still run off" not in build(job, sheet, "lawn", source_is_cut=False)


def test_a_back_view_asks_for_a_woman_seen_from_behind(job, sheet):
    text = build(job, replace(sheet, view="back"), "lawn", source_is_cut=False)
    assert "from behind" in text


def test_a_detail_view_keeps_the_same_crop(job, sheet):
    text = build(job, replace(sheet, view="detail-bodice"), "lawn", source_is_cut=False)
    assert "same close-up" in text


def test_unknowns_become_an_explicit_ban(job, sheet):
    text = build(job, replace(sheet, unknowns=["back"]), "lawn", source_is_cut=False)
    assert "do not invent" in text.lower() and "back" in text


def test_the_lock_sheet_values_reach_the_prompt(job, sheet):
    text = build(job, sheet, "lawn", source_is_cut=False)
    assert sheet.neckline in text and sheet.lace in text and sheet.colour_hex in text


def test_the_scene_reaches_the_prompt(job, sheet):
    assert "north shore beach" in build(job, sheet, "north shore beach", source_is_cut=False)

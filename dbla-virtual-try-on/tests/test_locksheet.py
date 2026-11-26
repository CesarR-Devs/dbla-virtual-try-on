from dataclasses import replace

import pytest

from app.locksheet import LockSheet, load, save


@pytest.fixture
def sheet():
    return LockSheet(
        sku="E2343", view="front", silhouette="fit and flare",
        neckline="deep V with scalloped lace edge", straps="beaded spaghetti straps",
        lace="large floral applique over tulle, scroll motifs at centre front",
        train="sweep, scalloped lace hem", finish="matte lace over nude lining, sequins",
        colour_hex="#F2EBE0", key_features=["scalloped V neckline", "scroll motif"],
        unknowns=[], written_at="2026-11-25", written_from=["front.jpg"])


def test_a_sheet_round_trips(tmp_path, sheet):
    save(sheet, tmp_path)
    assert load(sheet.sku, tmp_path) == sheet


def test_unknowns_are_kept_not_dropped(tmp_path, sheet):
    s = replace(sheet, unknowns=["back", "hem"])
    save(s, tmp_path)
    assert load(s.sku, tmp_path).unknowns == ["back", "hem"]


def test_written_from_records_every_source_image(tmp_path, sheet):
    save(replace(sheet, written_from=["front.jpg", "back.jpg"]), tmp_path)
    assert len(load(sheet.sku, tmp_path).written_from) == 2


def test_a_missing_sheet_is_none_not_an_error(tmp_path):
    assert load("NOPE", tmp_path) is None

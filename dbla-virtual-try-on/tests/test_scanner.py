from app.scanner import is_ready, scan


def test_a_loose_image_in_a_set_is_one_job(tree):
    singles = {j.key for j in scan(tree.settings) if j.kind == "single"}
    assert {"set/a.jpg", "set/b.jpg"} <= singles


def test_a_folder_in_a_set_is_one_job_with_every_angle(tree):
    job = next(j for j in scan(tree.settings) if j.key == "set/E2343")
    assert job.kind == "angles"
    assert len(job.references) == 3


def test_the_aprobadas_folder_is_never_scanned(tree):
    assert not any(j.key.startswith("Aprobadas") for j in scan(tree.settings))


def test_desktop_ini_and_drive_placeholders_are_ignored(tree):
    assert not any(j.key.endswith((".ini", ".gdoc")) for j in scan(tree.settings))


def test_a_zero_byte_file_is_not_ready(tree):
    assert is_ready(tree.root / "set" / "half.jpg", settle_seconds=0.01) is False


def test_a_zero_byte_file_never_becomes_a_job(tree):
    assert not any(j.key.endswith("half.jpg") for j in scan(tree.settings))


def test_a_gown_folder_at_depth_one_is_flagged_not_guessed(tree):
    jobs = [j for j in scan(tree.settings) if j.key.startswith("E9999")]
    assert jobs, "the images were skipped entirely instead of being flagged"
    assert any("set" in w for j in jobs for w in j.warnings)


def test_nesting_deeper_than_set_gown_is_flagged(tree):
    job = next(j for j in scan(tree.settings) if j.key == "set/gown")
    assert any("deeper" in w for w in job.warnings)


def test_identity_is_the_bytes_not_the_name(tree):
    jobs = {j.key: j for j in scan(tree.settings)}
    assert jobs["set/a.jpg"].sha256 == jobs["set/b.jpg"].sha256
    assert len(jobs["set/a.jpg"].sha256) == 64

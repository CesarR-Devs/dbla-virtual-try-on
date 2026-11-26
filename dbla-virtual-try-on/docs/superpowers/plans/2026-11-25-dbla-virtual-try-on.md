# DBLA Virtual Try-On Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Windows desktop tool that reads gown photos from a synced Drive folder, tracks what has been generated and approved, checks each result against measurements taken from the shop's own photographs, and delivers approved images back to Drive for the team.

**Architecture:** One Python package. A scanner turns the Drive folder into jobs by folder depth; SQLite holds their state; a checks module measures a result and refuses to approve what it cannot verify; a generator interface has two adapters (a manual one for the session workflow, a Gemini one for when billing is on); a pywebview window is the review surface. Claude is not called by the app — it supervises from a session alongside the operator.

**Tech Stack:** Python 3.12 in the project's own venv (not the abandoned project's `D:\DBLA-Studio\runtime`), opencv-python (full build — the headless one has no face detector), numpy, Pillow, pywebview, pytest. `google-genai` only from Task 9.

**Spec:** [docs/superpowers/specs/2026-11-25-dbla-virtual-try-on-design.md](../specs/2026-11-25-dbla-virtual-try-on-design.md)

## Global Constraints

- Input is `G:\My Drive\Dresses By Linda and Agnes\DBLA-Studio` and nothing else. Its sibling folders (~950 supplier exports) are never read.
- The input folder is read-only except for the output subfolder `Aprobadas`, which the scanner must always exclude.
- `desktop.ini` is created by Windows and is always ignored.
- A result keeps the view and framing of its source image. Never turn a gown round; never force a front view.
- Never invent a design attribute: length, train, neckline, sleeves, straps, silhouette.
- No check may pass what it could not measure. "Not measurable" is its own answer, never a pass.
- Every size is a fraction of the image, never a pixel count: photos arrive between 800 and 2400 px.
- Skin texture is measured at WIDTH 1100 px, SIGMA 2.5, as `tools/skin_texture.py` defines it. Real photographs from the shop measure 9.48–15.29; the floor is 9.0.

## Review Focus

- **A gown folder dropped straight into `DBLA-Studio` instead of inside a set** reads as a set, and its angles each become a separate job for the same gown. Task 2 flags it instead of guessing.
- **A file still syncing** — zero bytes, a Drive placeholder, or a size still changing — must not reach the pipeline as a half-written JPEG. Task 2.
- **A gown with a high neckline, long sleeves, or a back view** leaves too little skin to measure. Task 4 answers "not measurable", which is not a pass.
- **A delivered image in `Aprobadas`** must never be picked up as new input on the next scan. Tasks 2 and 10.
- **A folder holding only a back view or only a detail crop** is a normal job, not a blocked one: the result keeps that view. Task 8.

---

### Task 1: Project skeleton and settings

**Files:**
- Create: `pyproject.toml`, `app/__init__.py`, `app/settings.py`
- Test: `tests/test_settings.py`

**Interfaces:**
- Produces: `Settings` dataclass with `inbox: Path`, `output: Path`, `db: Path`, `work: Path`; `load_settings(path: Path | None = None) -> Settings`; module constant `OUTPUT_DIR_NAME = "Aprobadas"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_loads_the_inbox_from_yaml(tmp_path):
    cfg = tmp_path / "settings.yaml"
    cfg.write_text('inbox: "G:/My Drive/Dresses By Linda and Agnes/DBLA-Studio"\n', encoding="utf-8")
    s = load_settings(cfg)
    assert s.inbox.name == "DBLA-Studio"

def test_output_is_the_aprobadas_subfolder_of_the_inbox(tmp_path):
    cfg = tmp_path / "settings.yaml"
    cfg.write_text(f'inbox: "{tmp_path.as_posix()}/in"\n', encoding="utf-8")
    s = load_settings(cfg)
    assert s.output == tmp_path / "in" / OUTPUT_DIR_NAME

def test_missing_settings_file_is_an_error_naming_the_example(tmp_path):
    with pytest.raises(FileNotFoundError, match="settings.example.yaml"):
        load_settings(tmp_path / "nope.yaml")
```

- [ ] **Step 2: Run them to verify they fail** — `pytest tests/test_settings.py -v`, expected FAIL on the import.

- [ ] **Step 3: Write `pyproject.toml`** declaring the dependencies in Tech Stack above, requires-python `>=3.12`, and pytest config with `testpaths = ["tests"]`. Pin `opencv-python`, not `opencv-python-headless`: Task 4 needs `cv2.CascadeClassifier`, which the headless build omits.

- [ ] **Step 4: Implement `app/settings.py`** with the Interfaces above. `work` defaults to `%LOCALAPPDATA%/DBLA-VTO`; `db` is `work/vto.db`. Derive `output` from `inbox` so the two can never drift apart.

- [ ] **Step 5: Create `config/settings.example.yaml`** with the inbox path from Global Constraints and a comment saying the folder is read-only input apart from `Aprobadas`.

- [ ] **Step 6: Run the tests** — `pytest tests/test_settings.py -v`, expected PASS.

- [ ] **Step 7: Commit** — `git add pyproject.toml app tests config && git commit -m "feat: project skeleton and settings"`

---

### Task 2: Scanner — the folder depth rule

**Files:**
- Create: `app/scanner.py`
- Test: `tests/test_scanner.py`

**Interfaces:**
- Consumes: `Settings` from Task 1.
- Produces: `Job` dataclass with `key: str` (relative POSIX path), `primary: Path`, `references: list[Path]`, `kind: Literal["single", "angles"]`, `sha256: str`, `warnings: list[str]`; `scan(settings: Settings) -> list[Job]`; `is_ready(path: Path, settle_seconds: float = 2.0) -> bool`.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_loose_image_in_a_set_is_one_job(tree):          # set/a.jpg, set/b.jpg
    jobs = scan(tree.settings)
    assert {j.key for j in jobs} == {"set/a.jpg", "set/b.jpg"}
    assert all(j.kind == "single" for j in jobs)

def test_a_folder_in_a_set_is_one_job_with_every_angle(tree):   # set/E2343/{front,back,side}.jpg
    job = next(j for j in scan(tree.settings) if j.key == "set/E2343")
    assert job.kind == "angles"
    assert len(job.references) == 3

def test_the_aprobadas_folder_is_never_scanned(tree):
    assert not any(j.key.startswith("Aprobadas") for j in scan(tree.settings))

def test_desktop_ini_and_drive_placeholders_are_ignored(tree):
    assert not any(j.key.endswith((".ini", ".gdoc")) for j in scan(tree.settings))

def test_a_zero_byte_file_is_not_ready(tmp_path):
    (tmp_path / "half.jpg").write_bytes(b"")
    assert is_ready(tmp_path / "half.jpg", settle_seconds=0.01) is False

def test_a_gown_folder_at_depth_one_is_flagged_not_guessed(tree):
    # DBLA-Studio/E9999/{front,back}.jpg — no set layer around it
    jobs = [j for j in scan(tree.settings) if j.key.startswith("E9999")]
    assert any("set" in w for j in jobs for w in j.warnings)

def test_nesting_deeper_than_set_gown_is_flagged(tree):     # set/gown/extra/a.jpg
    assert any(j.warnings for j in scan(tree.settings) if "extra" in j.key)
```

- [ ] **Step 2: Run them to verify they fail** — `pytest tests/test_scanner.py -v`.

- [ ] **Step 3: Write the `tree` fixture** in `tests/conftest.py`: a temporary inbox holding every shape above, plus an `Aprobadas/done.jpg`, a `desktop.ini` and a zero-byte file. Returns an object with `.settings`.

- [ ] **Step 4: Implement `app/scanner.py`.** Depth from the inbox decides the job: depth 1 is a loose image (one job) or a set folder; depth 2 inside a set is a gown folder (one job, all its images as references). Identity is the SHA-256 of the primary image's bytes, not its name, because Drive renames. The primary view is the image with the largest gown area and the least cropping; leave the choice overridable by storing all references in order.

- [ ] **Step 5: Run the tests** — expected PASS.

- [ ] **Step 6: Commit** — `git commit -m "feat: scan the inbox into jobs by folder depth"`

---

### Task 3: Job state

**Files:**
- Create: `app/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: `Job` from Task 2.
- Produces: `State` enum `NEW CLEANED LOCKED GENERATED CHECKED NEEDS_REVIEW APPROVED DELIVERED NEEDS_PHOTO BLOCKED FAILED`; `Store(db: Path)` with `upsert(job: Job) -> str`, `set_state(key: str, state: State, note: str = "") -> None`, `get(key: str) -> Row | None`, `all() -> list[Row]`, `history(key: str) -> list[tuple[State, str, str]]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_rescanning_the_same_bytes_adds_nothing(store, job):
    store.upsert(job); store.upsert(job)
    assert len(store.all()) == 1

def test_a_renamed_file_with_the_same_bytes_is_the_same_job(store, job):
    store.upsert(job)
    store.upsert(replace(job, key="set/renamed.jpg"))
    assert len(store.all()) == 1

def test_state_changes_are_kept_as_history(store, job):
    store.upsert(job)
    store.set_state(job.key, State.GENERATED)
    store.set_state(job.key, State.FAILED, "gate said no")
    assert [h[0] for h in store.history(job.key)] == [State.NEW, State.GENERATED, State.FAILED]

def test_approving_requires_passing_through_review(store, job):
    store.upsert(job)
    with pytest.raises(ValueError, match="NEEDS_REVIEW"):
        store.set_state(job.key, State.APPROVED)
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement `app/store.py`** over `sqlite3`. One row per job keyed by SHA-256, with the path as a mutable column. `set_state` enforces one rule and only one: `APPROVED` is reachable only from `NEEDS_REVIEW`, because a person pressing Approve is what the word means.

- [ ] **Step 4: Run the tests** — expected PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat: job state in sqlite"`

---

### Task 4: Skin texture check, anchored on a face

**Files:**
- Create: `app/checks/skin.py`
- Modify: `tools/skin_texture.py` — import from `app.checks.skin` instead of duplicating the measurement
- Test: `tests/test_skin.py`

**Interfaces:**
- Produces: `WIDTH = 1100`, `SIGMA = 2.5`, `REAL_FLOOR = 9.0`; `measure(path: Path, region: tuple[float, float, float, float] | None = None) -> SkinResult`; `SkinResult` with `value: float | None`, `region: tuple | None`, `anchored_on: Literal["face", "given", "none"]`, and `verdict` returning `"real-like" | "too smooth" | "not measurable"`.

This is the first task of section 7 in the spec: today the measurement works and pointing it is a human's job. A face is a reliable anchor because the chest sits at a fixed offset below it.

- [ ] **Step 1: Write the failing tests**

```python
REAL = {"real-espalda.webp": 10.92, "real-arbol.webp": 10.00,
        "real-detalle.webp": 9.48, "real-jardin.webp": 15.29}
SMOOTH = {"gemini-balcon.jpg": 1.68, "gemini-playa.jpg": 1.78, "flux2.jpg": 3.34}

@pytest.mark.parametrize("name,expected", [*REAL.items(), *SMOOTH.items()])
def test_given_region_reproduces_the_documented_numbers(name, expected, regions):
    assert measure(EVIDENCE / name, regions[name]).value == pytest.approx(expected, abs=0.05)

def test_the_face_anchor_separates_real_from_smooth():
    real = measure(EVIDENCE / "real-jardin.webp").value
    smooth = measure(EVIDENCE / "gemini-playa.jpg").value
    assert real >= REAL_FLOOR > smooth

def test_the_fail_condition_render_passes():
    assert measure(EVIDENCE / "gemini-condicion-fallo.jpg").value >= REAL_FLOOR

def test_no_face_means_not_measurable_never_a_pass():
    r = measure(EVIDENCE / "taller-original.jpg")       # a dress form, no person
    assert r.value is None and r.verdict == "not measurable"
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement `app/checks/skin.py`.** Normalise to `WIDTH` with `INTER_AREA`, high-pass as grey minus a Gaussian of `SIGMA`, standard deviation inside the region. With no region given, detect the largest frontal face with `cv2.CascadeClassifier` and take the chest as a box below it, sized from the face box; record `anchored_on`. No face and no region means `value = None`.

  Do not reach for a colour-based skin finder. Two were measured on 2026-11-25 and both failed — ivory satin, lace and sand all read as skin — and the failures are written into `tools/skin_texture.py` so they are not repeated.

- [ ] **Step 4: Run the tests** — expected PASS. If the face anchor cannot separate real from smooth on these eight images, stop and report rather than loosening `REAL_FLOOR`: the numbers come from the shop's own photographs and are not a knob.

- [ ] **Step 5: Commit** — `git commit -m "feat: skin texture check anchored on a detected face"`

---

### Task 5: Watermark ghost and frame-cut checks

**Files:**
- Create: `app/checks/artifacts.py`
- Test: `tests/test_artifacts.py`

**Interfaces:**
- Produces: `watermark_ghost(path: Path) -> float` — structural energy in the flattest large region, highest value wins; `touches_frame_edge(path: Path) -> bool`; `shows_more_than_source(source: Path, result: Path) -> bool`; `SKY_CLEAN = 2.0`.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_half_erased_watermark_is_found():
    assert watermark_ghost(EVIDENCE / "gemini-playa.jpg") > SKY_CLEAN

def test_a_clean_sky_measures_clean():
    assert watermark_ghost(EVIDENCE / "web_regen.jpg") < SKY_CLEAN

def test_closing_a_cut_off_train_is_detected():
    assert shows_more_than_source(EVIDENCE / "taller-original.jpg",
                                  EVIDENCE / "taller-aislado-gemini.jpg") is True

def test_a_source_whose_train_leaves_the_frame_is_cut():
    assert touches_frame_edge(EVIDENCE / "taller-original.jpg") is True

def test_an_isolated_gown_with_room_around_it_is_not_cut():
    assert touches_frame_edge(EVIDENCE / "taller-aislado-gemini.jpg") is False

def test_keeping_the_same_crop_is_not_flagged():
    assert shows_more_than_source(EVIDENCE / "taller-original.jpg",
                                  EVIDENCE / "taller-original.jpg") is False
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement `app/checks/artifacts.py`.** For the watermark: pick the largest low-variance region (sky, wall, backdrop), high-pass it at a wide sigma so only large smooth structures survive, and return its standard deviation — the measured values on 2026-11-25 were 8.81 before and 1.01 after. For the frame cut: the gown touches a frame edge in the source and does not in the result.

- [ ] **Step 4: Copy `web_regen.jpg` into `docs/evidencia/referencias/`** so the test has its clean-sky case.

- [ ] **Step 5: Run the tests** — expected PASS.

- [ ] **Step 6: Commit** — `git commit -m "feat: watermark ghost and frame-cut checks"`

---

### Task 6: Mechanical cleanup

**Files:**
- Create: `app/cleanup.py`
- Test: `tests/test_cleanup.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `isolate_on_grey(src: Path, dst: Path, grey: int = 128) -> Path`.

The spec is explicit that this is scissors, not generation: whatever a model invents here arrives at the next step looking like a reference photograph.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_gown_pixels_are_untouched(tmp_path):
    out = isolate_on_grey(EVIDENCE / "taller-original.jpg", tmp_path / "out.png")
    src, res = np.asarray(Image.open(EVIDENCE / "taller-original.jpg")), np.asarray(Image.open(out))
    kept = foreground_mask(res)
    assert np.array_equal(src[kept], res[kept])

def test_the_frame_is_not_extended(tmp_path):
    out = isolate_on_grey(EVIDENCE / "taller-original.jpg", tmp_path / "out.png")
    assert Image.open(out).size == Image.open(EVIDENCE / "taller-original.jpg").size

def test_the_background_becomes_grey(tmp_path):
    out = isolate_on_grey(EVIDENCE / "taller-original.jpg", tmp_path / "out.png")
    corner = np.asarray(Image.open(out))[:20, :20]
    assert abs(int(corner.mean()) - 128) < 3
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement `app/cleanup.py`** using `cv2.grabCut` seeded from the centre column, or `rembg` if the pyproject already carries it. Subject pixels are copied byte for byte; only the background is replaced. Same dimensions in and out.

- [ ] **Step 4: Run the tests** — expected PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat: isolate the gown on grey without generating"`

---

### Task 7: Lock sheet storage

**Files:**
- Create: `app/locksheet.py`
- Test: `tests/test_locksheet.py`

**Interfaces:**
- Produces: `LockSheet` dataclass — `sku: str`, `view: str`, `silhouette: str`, `neckline: str`, `straps: str`, `lace: str`, `train: str`, `finish: str`, `colour_hex: str`, `key_features: list[str]`, `unknowns: list[str]`, `written_at: str`, `written_from: list[str]`; `save(sheet, dir) -> Path`, `load(key, dir) -> LockSheet | None`.

Claude writes the content in a session; this task is only the record, so a sheet is written once per gown and reused.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_sheet_round_trips(tmp_path, sheet):
    save(sheet, tmp_path)
    assert load(sheet.sku, tmp_path) == sheet

def test_unknowns_are_kept_not_dropped(tmp_path):
    s = replace(sheet, unknowns=["back", "hem"])
    save(s, tmp_path)
    assert load(s.sku, tmp_path).unknowns == ["back", "hem"]

def test_written_from_records_every_source_image(tmp_path, sheet):
    save(replace(sheet, written_from=["front.jpg", "back.jpg"]), tmp_path)
    assert len(load(sheet.sku, tmp_path).written_from) == 2
```

- [ ] **Step 2: Run them to verify they fail.**
- [ ] **Step 3: Implement `app/locksheet.py`** as JSON on disk, one file per gown.
- [ ] **Step 4: Run the tests** — expected PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: lock sheet record"`

---

### Task 8: Prompt builder

**Files:**
- Create: `app/prompt.py`
- Test: `tests/test_prompt.py`

**Interfaces:**
- Consumes: `Job` (Task 2), `LockSheet` (Task 7).
- Produces: `build(job: Job, sheet: LockSheet, scene: str, source_is_cut: bool) -> str`.

Three blocks in order, per spec 6.5: garment lock, fail conditions, scene and framing. The fail-condition block is the measured difference between 1.68 and 15.33 and its wording is fixed.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_fail_condition_block_is_present_verbatim(job, sheet):
    assert "has failed" in build(job, sheet, "tropical lawn", False)
    assert "pores" in build(job, sheet, "tropical lawn", False)

def test_a_cut_source_forbids_extending_the_gown(job, sheet):
    assert "must still run off" in build(job, sheet, "tropical lawn", True)

def test_an_uncut_source_does_not_mention_running_off_the_edge(job, sheet):
    assert "must still run off" not in build(job, sheet, "tropical lawn", False)

def test_a_back_view_asks_for_a_back_view(sheet):
    job = replace(job, primary=Path("back.jpg"))
    assert "from behind" in build(replace(job), replace(sheet, view="back"), "lawn", False)

def test_unknowns_become_an_explicit_ban(job, sheet):
    text = build(job, replace(sheet, unknowns=["back"]), "lawn", False)
    assert "do not invent" in text.lower() and "back" in text

def test_the_lock_sheet_values_reach_the_prompt(job, sheet):
    assert sheet.neckline in build(job, sheet, "lawn", False)
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement `app/prompt.py`.** The fail-condition block is a module constant copied from the run that measured 15.33; it is not reworded per job. The view sentence is derived from `sheet.view`, so a back view asks for a woman seen from behind and a detail crop asks for the same crop on a body.

- [ ] **Step 4: Run the tests** — expected PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: build the generation prompt from the lock sheet"`

---

### Task 9: Generator interface, manual and Gemini adapters

**Files:**
- Create: `app/generators/__init__.py`, `app/generators/manual.py`, `app/generators/gemini.py`
- Test: `tests/test_generators.py`

**Interfaces:**
- Produces: `Generator` protocol with `name: str` and `generate(prompt: str, references: list[Path], out: Path) -> GenResult`; `GenResult` with `image: Path | None`, `cost_usd: float`, `error: str`.
- `ManualGenerator` writes the prompt and references to a staging folder and returns `image=None` with a note; the operator runs it and drops the result back. This is the adapter that works while billing is off and matches the in-session workflow.
- `GeminiGenerator(model: str = "gemini-3-pro-image")` calls the API.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_manual_adapter_stages_the_prompt_and_references(tmp_path, job):
    r = ManualGenerator(tmp_path).generate("PROMPT", [EVIDENCE / "taller-original.jpg"], tmp_path / "o.png")
    assert (tmp_path / "prompt.txt").read_text(encoding="utf-8") == "PROMPT"
    assert r.image is None and r.cost_usd == 0.0

def test_the_manual_adapter_picks_up_a_dropped_result(tmp_path, job):
    g = ManualGenerator(tmp_path); g.generate("P", [], tmp_path / "o.png")
    shutil.copy(EVIDENCE / "web_regen.jpg", tmp_path / "result.jpg")
    assert g.collect().image is not None

def test_the_gemini_adapter_reports_a_quota_error_without_raising(monkeypatch, tmp_path):
    monkeypatch.setattr("app.generators.gemini._post", _raise_429)
    r = GeminiGenerator().generate("P", [], tmp_path / "o.png")
    assert r.image is None and "quota" in r.error.lower()
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement the three files.** The protocol is the swappable slot the spec asks for. `gemini.py` posts to `generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with the references as `inline_data` parts, reads the key from the environment, and turns a 429 into a `GenResult` with an error rather than an exception — on 2026-11-25 the free tier returned `limit: 0` for every image model.

- [ ] **Step 4: Run the tests** — expected PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: generator interface with manual and gemini adapters"`

---

### Task 10: Delivery

**Files:**
- Create: `app/deliver.py`
- Test: `tests/test_deliver.py`

**Interfaces:**
- Consumes: `Settings` (1), `Store` (3).
- Produces: `deliver(key: str, image: Path, settings: Settings, store: Store) -> Path`.

- [ ] **Step 1: Write the failing tests**

```python
def test_an_approved_image_lands_in_aprobadas(tmp_inbox, store, approved_job):
    out = deliver(approved_job.key, IMAGE, settings, store)
    assert out.parent.name == "Aprobadas" and out.exists()

def test_a_delivered_image_is_not_picked_up_as_new_input(tmp_inbox, store, approved_job):
    deliver(approved_job.key, IMAGE, settings, store)
    assert not any(j.key.startswith("Aprobadas") for j in scan(settings))

def test_delivering_an_unapproved_job_is_refused(store, job):
    store.upsert(job)
    with pytest.raises(ValueError, match="APPROVED"):
        deliver(job.key, IMAGE, settings, store)

def test_the_delivered_name_carries_the_set_and_the_gown(tmp_inbox, store, approved_job):
    out = deliver(approved_job.key, IMAGE, settings, store)
    assert "E2343" in out.name
```

- [ ] **Step 2: Run them to verify they fail.**
- [ ] **Step 3: Implement `app/deliver.py`.** Refuse any job not in `APPROVED`; copy into `settings.output`, flattening the set and gown into the filename so the team can match an image to a product page; move the job to `DELIVERED`.
- [ ] **Step 4: Run the tests** — expected PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: deliver approved images to Aprobadas"`

---

### Task 11: The review window

**Files:**
- Create: `app/window.py`, `web/index.html`, `web/app.js`, `web/app.css`
- Test: `tests/test_window_api.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `Api` class exposed to the page through pywebview's `js_api` — `list_jobs() -> list[dict]`, `open_job(key) -> dict`, `approve(key) -> dict`, `reject(key, reasons: list[str]) -> dict`, `run_checks(key) -> dict`, `choose_crop(key, choice: Literal["same_crop", "needs_photo"]) -> dict`, `prepare(key) -> dict` (cleanup, per spec 6.3), `generate(key) -> dict` (via the generator named in settings). No HTTP server and no port: the window talks to Python directly.

- [ ] **Step 1: Write the failing tests** against `Api` directly, with no window.

```python
def test_approve_moves_a_reviewed_job_and_delivers(api, reviewed_job):
    assert api.approve(reviewed_job.key)["state"] == "DELIVERED"

def test_approve_refuses_a_job_that_failed_its_checks(api, failed_job):
    assert "error" in api.approve(failed_job.key)

def test_reject_records_the_reasons_for_the_next_pass(api, reviewed_job):
    api.reject(reviewed_job.key, ["plastic skin", "lace rearranged"])
    assert "plastic skin" in api.open_job(reviewed_job.key)["reasons"]

def test_a_not_measurable_check_does_not_read_as_a_pass(api, high_neck_job):
    assert api.run_checks(high_neck_job.key)["skin"]["verdict"] == "not measurable"

def test_a_cut_source_asks_the_operator_which_way_to_go(api, cut_job):
    assert api.open_job(cut_job.key)["crop_choice"] == ["same_crop", "needs_photo"]

def test_choosing_needs_photo_names_the_shot_to_ask_for(api, cut_job):
    r = api.choose_crop(cut_job.key, "needs_photo")
    assert r["state"] == "NEEDS_PHOTO" and "train" in r["ask_for"]
```

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement `app/window.py`** with the `Api` above and a `main()` that opens a pywebview window on `web/index.html`.

- [ ] **Step 4: Build `web/`**, to the layout asked for on day one:

  - **Top: a pill menu bar.** In a window with no browser chrome it is also the title bar, so it carries the drag region and sits flush with the top edge.
  - **Below it: the thumbnail strip**, every photo in the folder, each with one badge — grey pending, blue processing, amber needs review, **green check approved**, red failed. Green appears nowhere else in the interface, so a green check always means finished. Each badge has its own shape too, for anyone who does not separate those colours.
  - **Below that: the split view**, original left, result right, one shared zoom and pan, a 1:1 toggle because lace is judged at 100%.
  - **Below that: the controls** — approve, reject with a reason checklist, the crop choice when the source is cut, the scene, and the measured numbers from `run_checks`.

  The tokens, the badge table, the geometry and the reasoning are in [docs/UI-STYLE.md](../../UI-STYLE.md); build to that file, and read its section 1 before writing any CSS. Use the `frontend-design` skill.

- [ ] **Step 5: Run the tests** — expected PASS.

- [ ] **Step 6: Open the window on the real inbox and walk one job end to end** — scan, check, approve, confirm the file in `Aprobadas` and that a rescan does not pick it up.

- [ ] **Step 7: Commit** — `git commit -m "feat: review window"`

---

## After the plan

Two things in the spec are deliberately not tasks here:

- **Verifying that the Gemini API matches the web** (spec 7.2). It is blocked on billing being enabled, and the manual adapter in Task 9 keeps everything else moving meanwhile. It must be settled before the Gemini adapter is trusted in anger.
- **Pairing a workshop photo with an existing AI image of the same gown** (spec 6.2 and 7.4). The rule is settled — send both, verify against the real one — but the matching key is not, and three of five gowns the predecessor handled had no readable SKU. Agree a filename convention with whoever uploads before building it.
- **Sequin and lace loss against the original** (spec 7.5). It compares a result to a source in a different pose and scale, so it needs registration first, and that is its own piece of work. Until it exists, lace fidelity is checked by eye in the split view.

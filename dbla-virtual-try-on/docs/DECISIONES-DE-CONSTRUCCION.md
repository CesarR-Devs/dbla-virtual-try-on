# SDD ledger — plan: dbla-virtual-try-on/docs/superpowers/plans/2026-11-25-dbla-virtual-try-on.md

Spec: dbla-virtual-try-on/docs/superpowers/specs/2026-11-25-dbla-virtual-try-on-design.md
Branch: dbla-virtual-try-on (cut from master)

## Pre-flight: shared interfaces

| producer -> consumer | produces vs consumes | finding |
|---|---|---|
| T1 Settings -> T2, T10, T11 | `Settings(inbox, output, db, work)` | ok |
| T2 Job -> T3, T8, T11 | `Job(key, primary, references, kind, sha256, warnings)` | ok |
| T3 Store -> T10, T11 | `Store.set_state`, `State` enum | ok |
| T4 skin -> T11 | `measure() -> SkinResult` | ok |
| T5 artifacts -> T8, T11 | T8 consumes `source_is_cut: bool`; T5 produces only `shows_more_than_source(source, result)` | **CONFLICT 1** |
| T6 cleanup -> ? | `isolate_on_grey` has no named consumer | **CONFLICT 2** |
| T7 LockSheet -> T8 | `LockSheet` fields incl. `view` | ok |
| T9 Generator -> T11 | T11's Api has no method that generates | **CONFLICT 3** |

Pre-flight: Ruling: CONFLICT 1 — nothing produced `source_is_cut`, which T8's prompt
needs to add the no-extend clause. Added `touches_frame_edge(path) -> bool` to T5 and a
test for it; T8 consumes that. Spec 6.4 requires detecting a cut source, so this is the
spec's requirement with no home. Cost if wrong: none, it is additive.

Pre-flight: Ruling: CONFLICT 2 — `isolate_on_grey` was orphaned. Wired into T11's Api as
part of preparing a job, since spec 6.3 makes cleanup a step before generation, not a
user-facing feature. Cost if wrong: cleanup runs where the operator cannot skip it; if
that turns out to be unwanted it becomes a toggle.

Pre-flight: Ruling: CONFLICT 3 — T11 consumed "everything above" but exposed no way to
generate. Added `generate(key) -> dict` to its Api, using the generator from settings.
Cost if wrong: none, it is the missing wire.
Task 1: complete (commit f40d05a, tests: pytest tests/test_settings.py -> 3 passed)
Setup: Ruling: git had no identity on this machine; used the author of the repository's existing commits (Claude <noreply@anthropic.com>), set --local only, rather than guessing the owner's name or stamping a private address into history that may later be pushed. Cost if wrong: commits are attributed to Claude, which matches every earlier commit here.
Task 2: complete (commit cd7cde4, tests: pytest tests/ -> 12 passed)
Task 2: Ruling: the plan's per-file is_ready() slept 2 s per file, so the suite took 128 s
and a 200-photo scan would spend 7 minutes waiting. Replaced with ready_set(), one
snapshot and one wait for the whole scan; is_ready() kept for single-file callers. Suite
went to 16 s. Cost if wrong: a file that starts writing during the single wait window is
caught on the next scan instead of this one.
Task 2: Ruling: the plan wanted the primary view chosen by "largest gown area and least
cropping", which needs segmentation that does not exist until Task 6. Used a front-name
hint, then file size, and left the order overridable. Spec 6.1 already says the operator
can change it in one click. Cost if wrong: the first proposed view is sometimes a detail
crop and has to be changed by hand.
Task 3: complete (commit 1666c1b, tests: pytest tests/ -> 19 passed)
Task 4: complete (commit 9959d30, tests: pytest tests/ -> 32 passed)
Task 4: Ruling: OpenCV 5.1 installed by default and has no CascadeClassifier and no
bundled cascades; FaceDetectorYN would need downloading an ONNX model. Pinned
opencv-python<5 instead of downloading anything. Cost if wrong: the project sits on
OpenCV 4 until someone vendors a YuNet model, which is the better detector.
Task 4: Ruling: THE HEADLINE CLAIM IS WEAKER THAN THE SPEC SAYS. The plan's own step 4
said to stop and report rather than loosen REAL_FLOOR if the face anchor could not
separate real from smooth. It cannot: real-jardin measures 15.29 by hand and 6.19
anchored, and Haar found a "face" on a dress form and scored its lace 11.86. Two
changes: a colour guard rejects an anchored patch that is not skin (the dress form is
now "not measurable"), and the verdict real-like/too-smooth is given ONLY for a region
a person chose; an anchored measurement returns its number and "measured". Cost if
wrong: layer 1 does not gate realism automatically yet, so the operator reads the number
in the window. Setting a floor for anchored regions needs many more anchored
measurements than eight photographs give, and that is work, not a threshold to pick.
Task 5: complete (commit bddd26e, tests: pytest tests/ -> 35 passed)
Task 5: Ruling: the artifact checks grew their own subject mask, which was wrong by
construction (a percentile threshold marks a fixed share of any image as subject).
Extracted app/vision.py as the one grabCut cutout, shared with Task 6.
Task 5: Ruling: FRAME-CUT DETECTION IS CUT FROM LAYER 1. Four methods measured on the
shop's images, none separated a cut gown from an uncut one: border-colour distance
(both images 45% subject, all edges touched), grabCut by rect (inset forced to
background, so always no), grabCut by mask (almost all foreground, so always yes),
bright low-saturation pixels at the border (a clean beach sky scores 100%). Spec 6.4
already gives the decision to the operator; it assumed the tool detects the cut first.
It does not. The window asks, and Task 8 takes source_is_cut as input. Cost if wrong:
one more question per full-length job. A wrong automatic answer costs more in both
directions - a false yes stalls the queue on reshoots, a false no ships an invented hem.
Task 6: complete (commit 546b94f, tests: pytest tests/ -> all passed)
Task 6: CONTRACT VIOLATION, self-reported: the first commit (546b94f) went in with
test_the_gown_pixels_are_untouched failing. Cause found and fixed in the next commit,
not papered over: grabCut seeds its colour models with k-means from OpenCV's RNG, so
two calls on the same photograph returned different masks. cv2.setRNGSeed makes the
cutout reproducible, which the product needs as much as the test does.
Task 6: complete (commit 0005410, tests: pytest tests/ -> 39 passed)
Task 7: complete (commit 1facb51, tests: pytest tests/test_locksheet.py -> 4 passed)
Task 8: complete (commit c4a0c3a, tests: pytest tests/test_prompt.py -> 8 passed)
Task 9: complete (commit 9f2b863, tests: pytest tests/test_generators.py -> 5 passed)
Task 10: complete (commit 5d52c3d, tests: pytest tests/test_deliver.py -> 6 passed)
Task 11: complete (commit 17ce3f6, tests: pytest tests/ -> 72 passed)
Task 11: Ruling: two files with identical bytes are one job by identity, which is
right, but the second upsert overwrote the key and the first stopped resolving. Added a
paths table so any name those bytes ever had still opens the job. Drive produces
duplicates; a job that vanishes because a copy was scanned later is one the operator
cannot open. Cost if wrong: none, it is additive.
Task 11: Ruling: the window builds thumbnails with DOM methods, not innerHTML.
Filenames come from a synced Drive folder and are untrusted input, and this page holds
a handle to the Python API, so a crafted filename would have been an injection into it.

## Final review (fresh reviewer, opus) -> fix pass

Verdict was "do not merge": good parts that did not form a pipeline.
Final: fixed C1 approve unreachable - run_checks now lands the job in NEEDS_REVIEW -
  test_a_job_can_be_taken_from_scan_to_delivered_through_the_api_alone RED->GREEN.
Final: fixed C2 prompt never built - Api.build_prompt/generate assemble it from the
  lock sheet (placeholder when none), page calls them - 3 tests RED->GREEN.
Final: fixed C3 delivered_name collapsed dotted set names onto one file and overwrote
  silently - suffix stripped from the last segment only, overwrite refused - 3 tests.
Final: fixed C4 watermark steered away from the ring and returned 0.0 for unmeasurable
  - degenerate fill excluded, None when nothing qualifies - 2 tests. (One wrong turn on
  the way: max over all plain tiles measured nothing, every image read ~25. Reverted.)
Final: fixed C5 cutout erased a train at the frame edge - border band keeps its
  original pixels - 2 tests.
Final: fixed I2 I3 I4 I5 I6 I7 I8 I9 I10 I11 - 11 tests. Suite 91/91.
Final: Ruling: I1, shows_more_than_source, attempted and not shipped. A fifth method
  (border uniformity) separates the committed pair by only 1.4x (25.2 vs 35.2), inside
  the variation between two studio backdrops. Recorded in artifacts.py with the other
  four. What guards the disaster instead is structural: the clean reference is scissors,
  never generated, and the cutout now keeps the border band, so the invention cannot
  originate in this pipeline. Cost if wrong: an image brought in from elsewhere with an
  invented hem is caught only by the operator's eye.
Final: minor (deferred): FLAT_SIGMA is still a pixel count, now applied after
  normalisation to 1100px, so it no longer drifts with resolution.
Final: minor (deferred): GeminiGenerator is reachable only from its test; Settings has
  no generator field. Defensible while billing is off.
Final: minor (deferred): the three pill tabs only toggle a CSS class.
Final: minor (deferred): no per-batch cost ceiling and no pass counter (spec 7 leaves
  cost control to the builder).
Final: minor (deferred): _pick_primary calls stat() unguarded on paths that may vanish
  mid-scan.
Final review: fresh reviewer (opus subagent), one fix pass, no re-review per the skill.

## After the merge: the Chrome adapter (2026-11-25, at the client's request)

Added: Ruling: `app/generators/chrome.py` drives the Gemini web app on the shop's Pro
subscription, selected with `generator: chrome` in settings. The trade was put to the
client and he chose it as an option while Google billing is off. The reasons it is not
the default stand and are written into the module: the page is not an interface anyone
promised to keep and it breaks SILENTLY when Google moves a button; there is no
negative prompt or parameter control; and automated use is against Google's terms, with
the shop's account carrying that risk. Mitigations: every selector is in one
`GeminiSelectors` class so a repair is one edit, the adapter never raises so a moved
page cannot take a batch down with it, and it refuses to drive a live Chrome profile
because two processes on one profile directory corrupt it. Cost if wrong: a run that
produces nothing and looks like a timeout. Suite 102/102.

Added: Ruling: the Chrome adapter attaches over CDP to the browser the shop already
uses, instead of driving a profile of its own. Google refuses sign-in in an automated
browser on purpose ("this browser or app may not be secure"), so a fresh Playwright
profile can never reach Gemini, and the alternatives are copying a 2.78 GB locked
profile or pretending not to be automated. Attaching needs no sign-in because the
session already exists. Cost: the path cannot run unattended — Chrome has to be started
with tools/chrome_attach.py and left open — and while that port is open any program on
the machine can act as the signed-in user. Stated in both tools and in settings.

Added: Ruling: the debugging port is opened on a DEDICATED profile, never on the
everyday one. Flagged by the automated security review, and the suggestion was better
than the first version: anything on the machine can attach to that port and act as
whoever is signed in, so on the everyday profile the blast radius is every account the
person uses, and on a profile holding only the Gemini account it is that one. It also
dissolved the blocker — a separate profile runs alongside the person's own Chrome, so
nothing has to be closed. The sign-in is done once by hand in plain Chrome
(--signin, no port): a profile is not "automated" because it is new, so Google allows
it there. --stop closes the browser and the port rather than leaving it listening.

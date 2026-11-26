"""The review surface: a native window, and the Python it talks to.

No HTTP server and no port. pywebview hands the page a Python object directly, so there
is nothing to bind, nothing to leave running and nothing for another program on this
machine to reach.

`Api` is written so it can be driven with no window at all, which is how it is tested
and how a session can drive it alongside the operator.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.checks import artifacts
from app.checks import skin as skin_check
from app.cleanup import isolate_on_grey
from app.deliver import deliver
from app.generators.chrome import ChromeGenerator
from app.generators.gemini import GeminiGenerator
from app.generators.manual import ManualGenerator
from app.locksheet import LockSheet, load as load_sheet
from app.prompt import build as build_prompt_text
from app.scanner import scan
from app.settings import Settings
from app.store import State, Store

WEB = Path(__file__).resolve().parent.parent / "web"
DEFAULT_SCENE = "a tropical lawn in soft late-afternoon light"
# What to ask the seamstress for, by the view the photograph shows.
MISSING_SHOT = {
    "front": "a full-length front photograph with the whole train inside the frame",
    "back": "a full-length back photograph with the whole train inside the frame",
    "side": "a full-length side photograph with the whole train inside the frame",
    "detail": "a full-length photograph of this gown with the whole train in frame",
}
CROP_CHOICES = ("not_cut", "same_crop", "needs_photo")


def view_of(primary: Path) -> str:
    """The view a photograph shows, from its filename. The result keeps this view."""
    name = primary.stem.lower()
    if any(h in name for h in ("back", "espalda", "reverso")):
        return "back"
    if any(h in name for h in ("side", "lateral", "three-quarter", "3-4")):
        return "side"
    if any(h in name for h in ("detail", "detalle", "close", "bodice", "corpino")):
        return "detail"
    return "front"


class Api:
    """Everything the page can ask for. Each method returns plain JSON-able dicts."""

    def __init__(self, settings: Settings, store: Store | None = None) -> None:
        self.settings = settings
        self.store = store or Store(settings.db)
        self._jobs = {j.key: j for j in scan(settings)}
        for job in self._jobs.values():
            self.store.upsert(job)
        self._reasons: dict[str, list[str]] = {}
        self._crop: dict[str, str] = {}
        self.sheets = settings.work / "locksheets"

    # -- reading ---------------------------------------------------------------

    def list_jobs(self) -> list[dict]:
        rows = {r.key: r for r in self.store.all()}
        return [{"key": key,
                 "kind": job.kind,
                 "state": rows[key].state.value if key in rows else State.NEW.value,
                 "warnings": job.warnings,
                 "primary": str(job.primary),
                 "result": self._result_path(key),
                 } for key, job in sorted(self._jobs.items())]

    def open_job(self, key: str) -> dict:
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        row = self.store.get(key)
        return {"key": key,
                "state": row.state.value if row else State.NEW.value,
                "primary": str(job.primary),
                "references": [str(p) for p in job.references],
                "result": self._result_path(key),
                "warnings": job.warnings,
                "view": view_of(job.primary),
                "reasons": self._reasons.get(key, []),
                # Nothing can detect a gown cut by the frame reliably — four methods
                # were measured and none separated a cut gown from an uncut one — so
                # the operator answers it once, by looking.
                "crop_choice": [] if key in self._crop else list(CROP_CHOICES)}

    def _result_path(self, key: str) -> str:
        """The generated image, read back from the store so it survives a restart.

        Keeping it only in memory meant a CHECKED job came back after a restart
        reporting it had no result to approve, with the path already written in the
        row it was reading.
        """
        if self.store.get(key) is None:
            return ""
        for state, note, _ in reversed(self.store.history(key)):
            if state is State.GENERATED and note and Path(note).is_file():
                return note
        return ""

    # -- doing -----------------------------------------------------------------

    def prepare(self, key: str) -> dict:
        """Cut the gown out of its clutter onto grey. Scissors, never generation."""
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        out = self.settings.work / "cleaned" / f"{key.replace('/', '__')}.png"
        isolate_on_grey(job.primary, out)
        self.store.set_state(key, State.CLEANED, str(out))
        return {"key": key, "cleaned": str(out), "state": State.CLEANED.value}

    def build_prompt(self, key: str, scene: str = DEFAULT_SCENE) -> dict:
        """The instruction, assembled here rather than typed by whoever is at the keyboard.

        The fail-condition block is the measured difference between skin at 1.68 and
        skin at 15.33, and the garment lock is what keeps the design intact. Taking
        free text from the page meant neither reached the generator unless a person
        pasted them in by hand, every time, without forgetting.
        """
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        stored = load_sheet(_sku_of(key), self.sheets)
        sheet = stored or _placeholder_sheet(key, view_of(job.primary), job)
        cut = self._crop.get(key) == "same_crop"
        return {"key": key, "scene": scene, "view": sheet.view,
                "has_lock_sheet": stored is not None,
                "prompt": build_prompt_text(job, sheet, scene, source_is_cut=cut)}

    def generate(self, key: str, scene: str = DEFAULT_SCENE) -> dict:
        """Build the instruction and stage it with the references for this session."""
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        built = self.build_prompt(key, scene)
        if "error" in built:
            return built
        staging = self.settings.work / "staging" / key.replace("/", "__")
        generator = self._generator(staging)
        result = generator.generate(built["prompt"], list(job.references),
                                    staging / "result.png")
        if result.image is not None:
            self.attach_result(key, result.image)
        return {"key": key, "staged_in": str(staging), "generator": generator.name,
                "has_lock_sheet": built["has_lock_sheet"],
                "image": str(result.image) if result.image else "",
                "error": result.error} if result.error else {
                "key": key, "staged_in": str(staging), "generator": generator.name,
                "has_lock_sheet": built["has_lock_sheet"],
                "image": str(result.image) if result.image else ""}

    def _generator(self, staging: Path):
        """Whichever engine settings name. The slot the design asked for."""
        if self.settings.generator == "chrome":
            return ChromeGenerator(self.settings.chrome_profile)
        if self.settings.generator == "gemini":
            return GeminiGenerator()
        return ManualGenerator(staging)

    def attach_result(self, key: str, image: Path | str) -> dict:
        """Record the image a generation produced, however it was produced."""
        self.store.set_state(key, State.GENERATED, str(Path(image)))
        return {"key": key, "result": str(image), "state": State.GENERATED.value}

    def run_checks(self, key: str, region: list[float] | None = None) -> dict:
        """Measure the result. `region` is the operator pointing at a patch of skin.

        Pointing is the only mode the floor was calibrated for, so without a way to
        pass a region from the window the check could never say "too smooth" and
        contributed nothing to any decision.
        """
        result = self._result_path(key)
        if not result:
            return {"error": f"{key} has no result to check yet"}
        s = skin_check.measure(result, tuple(region) if region else None)
        ghost = artifacts.watermark_ghost(result)
        report = {
            "skin": {"value": s.value, "verdict": s.verdict,
                     "anchored_on": s.anchored_on,
                     "floor": skin_check.REAL_FLOOR},
            "watermark": {"value": ghost,
                          "verdict": ("not measurable" if ghost is None
                                      else "clean" if ghost < artifacts.SKY_CLEAN
                                      else "ghost found"),
                          "clean_below": artifacts.SKY_CLEAN},
        }
        self.store.set_state(key, State.CHECKED, json.dumps(report))
        # Checked and still here means it is a person's turn. Without this the job sat
        # at CHECKED for ever, and APPROVED is reachable only from NEEDS_REVIEW, so
        # nothing in the product could be delivered at all.
        self.store.set_state(key, State.NEEDS_REVIEW, "")
        return report

    def choose_crop(self, key: str, choice: str) -> dict:
        if choice not in CROP_CHOICES:
            return {"error": f"{choice} is not a choice"}
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        self._crop[key] = choice
        if choice == "needs_photo":
            # From the photograph, not from the job key: an angles job is keyed by the
            # gown folder, so reading the key asked for a front shot of a back-only
            # folder.
            ask = MISSING_SHOT.get(view_of(job.primary), MISSING_SHOT["front"])
            self.store.set_state(key, State.NEEDS_PHOTO, ask)
            return {"key": key, "state": State.NEEDS_PHOTO.value, "ask_for": ask}
        return {"key": key, "state": (self.store.get(key).state.value)}

    # -- deciding --------------------------------------------------------------

    def approve(self, key: str) -> dict:
        result = self._result_path(key)
        if not result:
            return {"error": f"{key} has no result to approve"}
        try:
            self.store.set_state(key, State.APPROVED)
            target = deliver(key, result, self.settings, self.store)
        except (ValueError, KeyError, OSError) as error:
            return {"error": str(error)}
        return {"key": key, "state": State.DELIVERED.value, "delivered": str(target)}

    def reject(self, key: str, reasons: list[str]) -> dict:
        self._reasons[key] = list(reasons)
        self.store.set_state(key, State.FAILED, "; ".join(reasons))
        return {"key": key, "state": State.FAILED.value, "reasons": self._reasons[key]}


def _sku_of(key: str) -> str:
    """The gown's name: the last path segment, without any file suffix."""
    last = key.replace("\\", "/").rsplit("/", 1)[-1]
    return last.rsplit(".", 1)[0] if "." in last else last


def _placeholder_sheet(key: str, view: str, job) -> LockSheet:
    """Stands in until a lock sheet is written in a session with the operator.

    Every descriptive field says so instead of guessing, so the prompt still carries
    the fail conditions and the ban on inventing, and carries no invented description
    of a gown nobody has described yet.
    """
    unknown = "not described yet - keep exactly as photographed"
    return LockSheet(
        sku=_sku_of(key), view=view, silhouette=unknown, neckline=unknown,
        straps=unknown, lace=unknown, train=unknown, finish=unknown,
        colour_hex="as photographed", key_features=[],
        unknowns=["anything the references do not show"],
        written_at="", written_from=[p.name for p in job.references])


def main() -> int:  # pragma: no cover - opens a window
    import webview

    from app.settings import load_settings

    api = Api(load_settings())
    webview.create_window("DBLA Virtual Try-On", str(WEB / "index.html"),
                          js_api=api, width=1440, height=900, min_size=(1100, 700))
    webview.start()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

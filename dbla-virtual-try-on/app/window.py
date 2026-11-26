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
from app.generators.manual import ManualGenerator
from app.scanner import scan
from app.settings import Settings
from app.store import State, Store

WEB = Path(__file__).resolve().parent.parent / "web"
# What to ask the seamstress for, by the view the photograph shows.
MISSING_SHOT = {
    "front": "a full-length front photograph with the whole train inside the frame",
    "back": "a full-length back photograph with the whole train inside the frame",
}


class Api:
    """Everything the page can ask for. Each method returns plain JSON-able dicts."""

    def __init__(self, settings: Settings, store: Store | None = None) -> None:
        self.settings = settings
        self.store = store or Store(settings.db)
        self._jobs = {j.key: j for j in scan(settings)}
        for job in self._jobs.values():
            self.store.upsert(job)
        self._results: dict[str, Path] = {}
        self._reasons: dict[str, list[str]] = {}
        self._crop: dict[str, str] = {}

    # -- reading ---------------------------------------------------------------

    def list_jobs(self) -> list[dict]:
        rows = {r.key: r for r in self.store.all()}
        return [{"key": key,
                 "kind": job.kind,
                 "state": rows[key].state.value if key in rows else State.NEW.value,
                 "warnings": job.warnings,
                 "primary": str(job.primary),
                 "result": str(self._results.get(key, "")),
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
                "result": str(self._results.get(key, "")),
                "warnings": job.warnings,
                "reasons": self._reasons.get(key, []),
                # Nothing can detect a gown cut by the frame reliably — four methods
                # were measured and none separated a cut gown from an uncut one — so
                # the operator answers it once, by looking.
                "crop_choice": [] if key in self._crop else ["same_crop", "needs_photo"]}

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

    def generate(self, key: str, prompt: str) -> dict:
        """Stage the job for whoever is running the generator this session."""
        job = self._jobs.get(key)
        if job is None:
            return {"error": f"{key} is not in the inbox"}
        staging = self.settings.work / "staging" / key.replace("/", "__")
        generator = ManualGenerator(staging)
        generator.generate(prompt, list(job.references), staging / "result.png")
        return {"key": key, "staged_in": str(staging), "generator": generator.name}

    def attach_result(self, key: str, image: Path | str) -> dict:
        """Record the image a generation produced, however it was produced."""
        self._results[key] = Path(image)
        self.store.set_state(key, State.GENERATED, str(image))
        return {"key": key, "result": str(image), "state": State.GENERATED.value}

    def run_checks(self, key: str) -> dict:
        result = self._results.get(key)
        if result is None:
            return {"error": f"{key} has no result to check yet"}
        s = skin_check.measure(result)
        report = {
            "skin": {"value": s.value, "verdict": s.verdict,
                     "anchored_on": s.anchored_on,
                     "floor": skin_check.REAL_FLOOR},
            "watermark": {"value": artifacts.watermark_ghost(result),
                          "clean_below": artifacts.SKY_CLEAN},
        }
        self.store.set_state(key, State.CHECKED, json.dumps(report))
        return report

    def choose_crop(self, key: str, choice: str) -> dict:
        if choice not in ("same_crop", "needs_photo"):
            return {"error": f"{choice} is not a choice"}
        self._crop[key] = choice
        if choice == "needs_photo":
            view = "back" if "back" in key.lower() else "front"
            ask = MISSING_SHOT[view]
            self.store.set_state(key, State.NEEDS_PHOTO, ask)
            return {"key": key, "state": State.NEEDS_PHOTO.value, "ask_for": ask}
        return {"key": key, "state": (self.store.get(key).state.value)}

    # -- deciding --------------------------------------------------------------

    def approve(self, key: str) -> dict:
        result = self._results.get(key)
        if result is None:
            return {"error": f"{key} has no result to approve"}
        try:
            self.store.set_state(key, State.APPROVED)
            target = deliver(key, result, self.settings, self.store)
        except (ValueError, KeyError) as error:
            return {"error": str(error)}
        return {"key": key, "state": State.DELIVERED.value, "delivered": str(target)}

    def reject(self, key: str, reasons: list[str]) -> dict:
        self._reasons[key] = list(reasons)
        self.store.set_state(key, State.FAILED, "; ".join(reasons))
        return {"key": key, "state": State.FAILED.value, "reasons": self._reasons[key]}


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

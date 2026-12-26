"""One catalog output per source angle, with a fixed continuity anchor."""
from dataclasses import dataclass, field
from pathlib import Path

from app.generators.chatgpt_web import BROWSER_ENGINES
from app.prompt import FRAME_LOCK, frame_format

@dataclass
class AngleSeries:
    folder: Path
    angles: list[Path]
    engine: str
    background: Path | None
    results: list[Path] = field(default_factory=list)
    pending: Path | None = None
    confirmed: bool = False
    pending_index: int | None = None
    anchor: Path | None = None

    def describe(self) -> dict:
        return {
            "folder": str(self.folder),
            "engine": self.engine,
            "total": len(self.angles),
            "results": [path.name for path in self.results],
            "angles": [path.name for path in self.angles],
            "waiting": self.pending is not None,
            "pending_index": self.pending_index,
            "download_folder": str(self.pending / "descarga")
            if self.pending and self.engine in BROWSER_ENGINES else "",
            "results_folder": str(self.folder / "resultados"),
            "needs_anchor_confirmation": len(self.results) == 1 and not self.confirmed,
        }

    def record(self) -> dict:
        return {
            "folder": str(self.folder), "angles": [str(path) for path in self.angles],
            "engine": self.engine, "background": str(self.background) if self.background else None,
            "results": [str(path) for path in self.results],
            "pending": str(self.pending) if self.pending else None,
            "confirmed": self.confirmed, "pending_index": self.pending_index,
            "anchor": str(self.anchor) if self.anchor else None,
        }

    @classmethod
    def from_record(cls, record: dict) -> "AngleSeries":
        return cls(
            Path(record["folder"]), [Path(path) for path in record["angles"]], record["engine"],
            Path(record["background"]) if record["background"] else None,
            [Path(path) for path in record["results"]],
            Path(record["pending"]) if record["pending"] else None,
            record["confirmed"], record.get("pending_index"),
            Path(record["anchor"]) if record.get("anchor") else None,
        )


def continuity_prompt(angle: str, anchor: str, width: int, height: int,
                      details: str = "", cleanup_reference: str | None = None, shot: str = "") -> str:
    cleanup = (
        f'\nCLEANED COPY: "{cleanup_reference}" (attachment 3). Use this only to separate the '
        "dress from the original background. Resolve missing fabric or edges from the original.\n"
        if cleanup_reference else ""
    )
    return f"""Create exactly one catalog photograph of this wedding gown.

REQUIRED CAMERA VIEW: "{angle}" (attachment 1). Use this original photo as the
only camera and framing reference. Match its side of the dress, camera angle,
height, perspective and crop. {frame_format((width, height), shot)}
Keep the visible silhouette, neckline, lace, seams, beading, hem, color and train
faithful to this garment photograph.

{FRAME_LOCK}
{cleanup}
{details}

CONTINUITY ANCHOR: "{anchor}" (attachment 2). Use the very same adult model,
with the same facial features, skin tone, hair, styling and proportions. Keep her
in the same physical location with the same lighting, time of day, color treatment
and background objects. Reproject that location from the required camera view so
background perspective and occlusion change naturally. The anchor supplies model
and location only. Disregard its camera distance, zoom, aspect ratio and framing.
If the anchor is a full-length photograph and "{angle}" is a close-up, the output
must be a close-up at the same scale as "{angle}".

Keep believable skin texture, hair, anatomy and garment drape within the original
crop. Use contact shadows only where the ground is visible in the source.
Keep any parts outside the original crop outside it. Do not invent missing garment
details. Return the single photograph without labels, watermark or collage.
"""

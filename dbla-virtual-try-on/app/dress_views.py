"""Persistent photo-orbit and direct 3D attempts."""

import json
import math
import re
import shutil
import struct
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from app.client_sample import image_suffix

ANGLES = tuple(range(0, 360, 10))
ANCHORS = (0, 90, 180, 270)
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
MAX_MODEL_BYTES = 64 * 1024 * 1024


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def validate_glb(path):
    size = path.stat().st_size
    if not 20 <= size <= MAX_MODEL_BYTES:
        raise ValueError("Choose a GLB file smaller than 64 MB.")
    with path.open("rb") as stream:
        magic, version, total, length, kind = struct.unpack("<4sIIII", stream.read(20))
        if (magic, version, total, kind) != (b"glTF", 2, size, 0x4E4F534A) or not 0 < length <= size - 20:
            raise ValueError("Choose a valid GLB 2.0 file.")
        data = json.loads(stream.read(length).decode())
        if not isinstance(data, dict) or not data.get("meshes"):
            raise ValueError("The GLB file has no mesh to display.")
        for field in ("buffers", "images"):
            if any("uri" in item and not str(item["uri"]).startswith("data:") for item in data.get(field, [])):
                raise ValueError("Choose a GLB with its textures and geometry embedded.")


class DressViews:
    def __init__(self, root):
        self.root = root

    def list(self):
        results = []
        for path in self.root.glob("*/project.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                results.append({key: record[key] for key in ("id", "mode", "label")})
            except (OSError, ValueError, KeyError):
                continue
        return list(reversed(sorted(results, key=lambda item: item["id"])))

    def create(self, folder, inbox, mode):
        if mode not in {"orbit", "model"}:
            raise ValueError("Choose a 360° view or a 3D model.")
        photos = sorted(
            (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in PHOTO_TYPES),
            key=lambda path: path.name.casefold(),
        )
        if not photos:
            raise ValueError("Choose a folder that contains photos of one dress.")
        try:
            relative = folder.resolve().relative_to(inbox.resolve()).parts
        except ValueError:
            relative = ()
        group = list(relative) if relative else [folder.parent.name or "Dresses", folder.name or "Dress"]
        project_id = self._new_id()
        data = dict(id=project_id, mode=mode, label=" / ".join(group), group=group, sources=[],
                    anchors={}, details=[], frames={}, model=None, task=None)
        directory = self.root / project_id
        original = directory / "originals"
        original.mkdir(parents=True)
        try:
            for path in photos:
                try:
                    suffix = image_suffix(path)
                    filename = f"{len(data['sources']):03d}-{path.stem[:100]}{suffix}"
                    shutil.copyfile(path, original / filename)
                except (OSError, ValueError, Image.DecompressionBombError):
                    continue
                data["sources"].append({"name": path.name, "file": filename})
            if not data["sources"]:
                raise ValueError("There are no readable photos in this folder.")
            self.save(directory, data)
        except (OSError, ValueError):
            shutil.rmtree(directory)
            raise
        return directory, data

    @staticmethod
    def _new_id():
        return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]

    def derive_orbit(self, directory, data, front):
        if data["mode"] != "model" or not (data["model"] or {}).get("approved"):
            raise ValueError("Approve the 3D model before using it for a 360° turn.")
        if type(front) not in {int, float} or abs(front) > 3600 or not math.isfinite(front):
            raise ValueError("Choose the front view in the 3D viewer.")
        project_id = self._new_id()
        target = self.root / project_id
        target.mkdir()
        result = dict(id=project_id, mode="orbit", label=data["label"], group=data["group"],
                      sources=data["sources"], anchors={str(a): "" for a in ANCHORS},
                      details=[], frames={}, task=None, model=None, pending={},
                      render_model={"file": "dress.glb", "front": front % 360})
        try:
            shutil.copytree(directory / "originals", target / "originals")
            shutil.copyfile(directory / data["model"]["file"], target / "dress.glb")
            self.save(target, result)
        except OSError:
            shutil.rmtree(target)
            raise
        return result

    def load(self, project_id):
        if not isinstance(project_id, str) or not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}", project_id):
            raise ValueError("Choose a saved attempt.")
        directory = self.root / project_id
        return directory, json.loads((directory / "project.json").read_text(encoding="utf-8"))

    @staticmethod
    def save(directory, data):
        write_json(directory / "project.json", data)

    @staticmethod
    def sources(directory, data, names):
        paths = {item["file"]: directory / "originals" / item["file"] for item in data["sources"]}
        if not isinstance(names, list) or any(not isinstance(name, str) or name not in paths for name in names):
            raise ValueError("Choose photos from this attempt.")
        if len(set(names)) != len(names):
            raise ValueError("Use a different photo for each view.")
        return [paths[name] for name in names]

    def set_map(self, directory, data, anchors, details):
        if data.get("render_model"):
            raise ValueError("This turn uses its approved 3D model for the camera views.")
        if data["mode"] != "orbit" or not isinstance(anchors, dict) or set(anchors) != {str(a) for a in ANCHORS}:
            raise ValueError("Choose the photos for the four starting views.")
        selected = [name for name in anchors.values() if name]
        if not selected or not isinstance(details, list) or len(details) > 4:
            raise ValueError("Choose at least one full view and up to four detail photos.")
        self.sources(directory, data, selected + details)
        if data["anchors"] != anchors or data["details"] != details:
            data.update(anchors=anchors, details=details, frames={}, pending={})
            self.save(directory, data)

    @staticmethod
    def require_angle(data, angle):
        if data["mode"] != "orbit" or type(angle) is not int or angle not in ANGLES or not data["anchors"]:
            raise ValueError("Save the four starting views before creating a frame.")
        if angle not in ANCHORS and not all(data["frames"].get(str(a), {}).get("approved") for a in ANCHORS):
            raise ValueError("Approve the four starting views before creating the rest of the turn.")

    def frame_request(self, directory, data, angle):
        self.require_angle(data, angle)
        if data.get("render_model"):
            raise ValueError("Render this view from the approved 3D model.")
        selected = data["anchors"].get(str(angle))
        originals = [(a, data["anchors"][str(a)]) for a in ANCHORS if data["anchors"][str(a)]]
        originals.sort(key=lambda item: item[0] != angle)
        references = [
            (f"Original photograph from {a} degrees", path) for (a, _), path in
            zip(originals, self.sources(directory, data, [name for _, name in originals]))
        ]
        references.extend(("Original detail photograph only", path) for path in
                          self.sources(directory, data, data["details"]))
        for a in ANCHORS:
            frame = data["frames"].get(str(a))
            if frame and frame["approved"] and a != angle:
                references.append((f"Approved studio framing at {a} degrees", directory / frame["file"]))
        names = "\n".join(f"Attachment {i}: {role} ({path.name})"
                          for i, (role, path) in enumerate(references, 1))
        prompt = (
            f"Create one portrait 3:4 studio product photo of the same dress alone at {angle} degrees. "
            "At 0 degrees look at the front. Move clockwise when viewed from above. "
            "At 90 degrees show one side, at 180 show the back and at 270 show the opposite side. "
            "The camera circles the stationary dress with constant height, focal length, distance, pitch, "
            "center of rotation, muted gray background and soft lighting. Match the dress scale and vertical "
            "position in approved studio references. Keep the full silhouette and train visible with margin. "
            "The source camera crop, height and zoom vary. Use the originals to match the actual garment "
            "and construction, including neckline, seams, lace, beadwork, waist and train. "
            "Preserve the available evidence and avoid adding decoration to inferred areas. "
            "Remove people, mannequins, stands, text and watermarks.\n" + names
        )
        if not selected:
            prompt += "\nThis angle is an estimate. Use the nearest evidenced features."
        return prompt, [path for _, path in references]

    def put_frame(self, directory, data, angle, source):
        self.require_angle(data, angle)
        frames = directory / "frames"
        frames.mkdir(exist_ok=True)
        path = frames / f"{angle:03d}-{uuid4().hex[:8]}.jpg"
        try:
            with Image.open(source) as photo:
                photo = ImageOps.exif_transpose(photo)
                if not 0.64 <= photo.width / photo.height <= 0.85:
                    raise ValueError("Use a portrait image with proportions close to 3:4.")
                opaque = Image.new("RGBA", photo.size, "#808080")
                opaque.alpha_composite(photo.convert("RGBA"))
                frame = ImageOps.pad(opaque.convert("RGB"), (900, 1200), color="#808080")
                frame.save(path, quality=91)
            data["frames"][str(angle)] = {
                "file": path.relative_to(directory).as_posix(), "approved": False,
                "estimated": not bool(data["anchors"].get(str(angle))),
            }
            data.get("pending", {}).pop(str(angle), None)
            if angle in ANCHORS:
                for a in ANGLES:
                    if a not in ANCHORS and str(a) in data["frames"]:
                        data["frames"][str(a)]["approved"] = False
            self.save(directory, data)
        except (OSError, ValueError):
            path.unlink(missing_ok=True)
            raise

    def put_model(self, directory, data, source):
        if data["mode"] != "model":
            raise ValueError("Open a 3D model attempt first.")
        path = directory / f"model-{uuid4().hex[:8]}.glb"
        try:
            validate_glb(source)
            shutil.copyfile(source, path)
            data["model"] = {"file": path.name, "approved": False}
            self.save(directory, data)
        except (OSError, ValueError, AttributeError, TypeError):
            path.unlink(missing_ok=True)
            raise ValueError("Choose a valid GLB with embedded textures and geometry.") from None

    def export(self, directory, data, output, web):
        mode = data["mode"]
        if mode == "orbit" and not all(data["frames"].get(str(a), {}).get("approved") for a in ANGLES):
            raise ValueError("Approve all 36 views before exporting.")
        if mode == "model" and not (data["model"] or {}).get("approved"):
            raise ValueError("Review and approve the 3D model before exporting.")
        target = output.joinpath("360" if mode == "orbit" else "3D", *data["group"], data["id"])
        if target.exists():
            target = target.with_name(target.name + "-" + uuid4().hex[:8])
        staging = target.with_name(target.name + ".tmp-" + uuid4().hex[:8])
        staging.mkdir(parents=True)
        try:
            if mode == "orbit":
                for angle in ANGLES:
                    shutil.copyfile(directory / data["frames"][str(angle)]["file"], staging / f"{angle:03d}.jpg")
                shutil.copyfile(web / "orbit-viewer.html", staging / "index.html")
                (staging / "views.js").write_text(
                    "const estimated = " + json.dumps([a for a in ANGLES if data["frames"][str(a)]["estimated"]]) + ";\n",
                    encoding="utf-8",
                )
            else:
                shutil.copyfile(directory / data["model"]["file"], staging / "dress.glb")
                (staging / "README.txt").write_text(
                    "Visual 3D reconstruction. Surfaces missing from the original photos are estimated.\n",
                    encoding="utf-8")
            staging.rename(target)
        except OSError:
            shutil.rmtree(staging)
            raise
        return target

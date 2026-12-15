"""Bridge between the 360° / 3D workspace and the desktop."""

import base64
import os
import subprocess
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image

from app import meshy
from app.dress_views import PHOTO_TYPES
from app.generators.chatgpt_web import BROWSER_ENGINES, DOWNLOAD_DIR, fill_chatgpt_draft


class DressViewsApi:
    def dress_view_action(self, action, project=None, options=None):
        options = options or {}
        if not isinstance(options, dict):
            return {"error": "Invalid workspace request."}
        try:
            with self._views_lock:
                if action == "list":
                    return {"attempts": self._views.list()}
                if action == "create":
                    catalog_key = options.get("catalog_key")
                    job = self._jobs.get(catalog_key) if isinstance(catalog_key, str) else None
                    initial = job.primary.parent if job and job.kind == "angles" else self.settings.inbox
                    folder = self._pick_folder(initial) if self._pick_folder else None
                    if folder is None:
                        return {"cancelled": True}
                    _, data = self._views.create(folder, self.settings.inbox, options["mode"])
                    return {"project": data}
                directory, data = self._views.load(project)
                return self._dress_view_project(action, directory, data, options)
        except (OSError, ValueError, KeyError, Image.DecompressionBombError, subprocess.SubprocessError) as exc:
            return {"error": str(exc) if isinstance(exc, ValueError) else "The workspace file or request could not be read."}

    def _dress_view_project(self, action, directory, data, options):
        angle = options.get("angle")
        if action == "load":
            return {"project": data}
        if action == "source":
            path, = self._views.sources(directory, data, [options.get("name")])
            return {"preview": self._preview_path(path, thumbnail=True)}
        if action == "map":
            self._views.set_map(directory, data, options["anchors"], options["details"])
        elif action == "frame":
            frame = data["frames"].get(str(angle))
            return {"preview": self._preview_path(directory / frame["file"]) if frame else ""}
        elif action in {"generate", "import_frame", "download_frame", "approve_frame", "copy_download", "copy_prompt", "open_run"}:
            self._views.require_angle(data, angle)
            return self._dress_view_frame(action, directory, data, angle, options)
        elif action == "derive_orbit":
            return {"project": self._views.derive_orbit(directory, data, options.get("front"))}
        elif action == "render_frame":
            if not data.get("render_model"):
                raise ValueError("This turn has no approved 3D model.")
            capture = options.get("capture")
            if not isinstance(capture, str) or len(capture) > 4 * 1024 * 1024:
                raise ValueError("Could not read the rendered 3D view.")
            self._views.put_frame(directory, data, angle, BytesIO(base64.b64decode(capture, validate=True)))
        elif action == "export":
            path = self._views.export(directory, data, self.settings.output,
                                      Path(__file__).resolve().parent.parent / "web")
            data["export"] = str(path)
            self._views.save(directory, data)
            return {"path": str(path), "project": data}
        elif action == "open_export":
            path = Path(data["export"])
            target = path / "index.html" if data["mode"] == "orbit" else path
            os.startfile(target)
        elif action == "model_chunk":
            return self._dress_model_chunk(directory, data.get("render_model") or data["model"], options)
        elif action in {"mesh_submit", "mesh_check", "import_model", "approve_model"}:
            if data["mode"] != "model":
                raise ValueError("Open a 3D model attempt first.")
            return self._dress_view_model(action, directory, data, options)
        else:
            raise ValueError("Unknown workspace action.")
        return {"project": data}

    def _dress_view_frame(self, action, directory, data, angle, options):
        pending = data.get("pending", {})
        entry = pending.get(str(angle))
        run = directory / entry["path"] if entry else None
        if action == "generate":
            engine = options.get("engine")
            if engine not in self.available_generators() or engine == "chrome":
                raise ValueError("Choose an available image engine.")
            run = directory / "jobs" / f"{angle:03d}-{uuid4().hex[:8]}"
            prompt, refs = self._views.frame_request(directory, data, angle)
            generator = self._generator(run, engine)
            if engine in BROWSER_ENGINES:
                for reference, name in zip(refs, generator.attachment_names(refs)):
                    prompt = prompt.replace(f"({reference.name})", f"({name})", 1)
            result = generator.generate(prompt, refs, run / "result.png")
            if result.error:
                return {"error": result.error}
            if result.image:
                self._views.put_frame(directory, data, angle, result.image)
            else:
                download = run / DOWNLOAD_DIR
                data.setdefault("pending", {})[str(angle)] = {
                    "path": run.relative_to(directory).as_posix(), "engine": engine,
                }
                self._views.save(directory, data)
                reply = {"project": data, "staged": str(run)}
                if engine in BROWSER_ENGINES:
                    reply.update(browser=fill_chatgpt_draft(run, self.settings.chatgpt_chrome_profile),
                                 download=str(download))
                    try:
                        self._copy_to_clipboard(str(download).encode("utf-8"))
                    except (OSError, subprocess.SubprocessError):
                        reply["clipboard"] = False
                return reply
        elif action in {"import_frame", "download_frame"}:
            if action == "import_frame":
                source = self._pick_image(run or directory) if self._pick_image else None
                if not source:
                    return {"cancelled": True}
            else:
                if not run or not (run / DOWNLOAD_DIR).is_dir():
                    return {"waiting": True}
                files = [path for path in (run / DOWNLOAD_DIR).iterdir()
                         if path.is_file() and path.suffix.lower() in PHOTO_TYPES]
                if len(files) != 1:
                    return {"waiting": True, "multiple": len(files) > 1}
                source = files[0]
            try:
                self._views.put_frame(directory, data, angle, source)
            except (OSError, Image.DecompressionBombError):
                if action == "download_frame":
                    return {"waiting": True}
                raise
        elif action == "approve_frame":
            frame = data["frames"].get(str(angle))
            if not frame or not (directory / frame["file"]).is_file():
                raise ValueError("Generate or import this view first.")
            frame["approved"] = options.get("approve") is True
            self._views.save(directory, data)
        elif action == "copy_download":
            if not run or not (run / DOWNLOAD_DIR).is_dir():
                raise ValueError("Prepare the ChatGPT draft first.")
            self._copy_to_clipboard(str(run / DOWNLOAD_DIR).encode("utf-8"))
        elif action == "copy_prompt":
            if not run or not (run / "prompt.txt").is_file():
                raise ValueError("Prepare this angle first.")
            self._copy_to_clipboard((run / "prompt.txt").read_bytes())
        elif action == "open_run":
            if not run or not run.is_dir():
                raise ValueError("Prepare this angle first.")
            os.startfile(run)
        return {"project": data}

    @staticmethod
    def _dress_model_chunk(directory, model, options):
        if not model or model["file"] != options.get("file"):
            raise ValueError("Open the current 3D model first.")
        offset = options.get("offset")
        if type(offset) is not int or offset < 0:
            raise ValueError("Invalid model position.")
        with (directory / model["file"]).open("rb") as stream:
            stream.seek(offset)
            content = stream.read(512 * 1024)
        return {"bytes": base64.b64encode(content).decode("ascii"), "size": len(content)}

    def _dress_view_model(self, action, directory, data, options):
        model = data["model"]
        if action == "import_model":
            path = self._pick_glb(directory) if self._pick_glb else None
            if path is None:
                return {"cancelled": True}
            self._views.put_model(directory, data, path)
        elif action == "approve_model":
            if not model or model["file"] != options.get("file"):
                raise ValueError("Open the current 3D model first.")
            model["approved"] = options.get("approve") is True
            self._views.save(directory, data)
        else:
            key = self._preferences.key("meshy")
            if not key:
                raise ValueError("Add your Meshy API key in Settings first.")
            task = data["task"] or {}
            if action == "mesh_submit":
                if task.get("status") in {"PENDING", "IN_PROGRESS"}:
                    raise ValueError("There is a reconstruction running for this attempt.")
                if options.get("consent") is not True:
                    raise ValueError("Confirm you want to send the selected dress photos to Meshy.")
                names = options.get("sources")
                paths = self._views.sources(directory, data, names)
                data["task"] = {"id": meshy.create(key, paths), "status": "PENDING",
                                "progress": 0, "sources": names}
            elif action == "mesh_check":
                if not task.get("id"):
                    raise ValueError("Start a 3D reconstruction first.")
                if not task.get("downloaded"):
                    response = meshy.check(key, task["id"])
                    task.update(status=response.get("status", "PENDING"), progress=response.get("progress", 0))
                    if task["status"] == "SUCCEEDED":
                        address = (response.get("model_urls") or {}).get("glb")
                        if not isinstance(address, str):
                            raise ValueError("Meshy did not return a GLB for this task.")
                        temporary = directory / f"download-{uuid4().hex[:8]}.glb"
                        try:
                            meshy.download(address, temporary)
                            self._views.put_model(directory, data, temporary)
                            task["downloaded"] = True
                        finally:
                            temporary.unlink(missing_ok=True)
            self._views.save(directory, data)
        return {"project": data}

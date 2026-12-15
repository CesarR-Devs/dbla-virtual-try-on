"""Local handoff between DBLA and its per-user Chrome extension."""
import json
import os
import secrets
import threading
import time
from base64 import b64encode
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from app.client_sample import image_suffix
from app.generators.chatgpt_download import _has_image

PORT = 47836
EXTENSION = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "DBLA-Studio" / "Chrome Extension"
WEB = Path(__file__).resolve().parent.parent / "web"


def install_files(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    key = folder.parent / "extension.key"
    if not key.exists():
        key.write_text(secrets.token_hex(32), encoding="ascii")
    token = key.read_text(encoding="ascii").strip()
    if len(token) != 64:
        raise ValueError("Invalid extension key")
    manifest = {
        "manifest_version": 3, "name": "DBLA Studio", "version": "1.0.0",
        "description": "Prepare a DBLA draft in ChatGPT and save the generated image for review.",
        "background": {"service_worker": "worker.js"},
        "host_permissions": ["http://127.0.0.1/*"],
        "content_scripts": [{"matches": ["https://chatgpt.com/*"], "js": ["composer.js"]}],
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    worker = (WEB / "dbla-worker.js").read_text(encoding="utf-8")
    (folder / "worker.js").write_text(worker.replace("__DBLA_KEY__", token), encoding="utf-8")
    (folder / "composer.js").write_bytes((WEB / "dbla-composer.js").read_bytes())
    return token


@dataclass
class Draft:
    folder: Path
    files: list[Path]
    expires: float = field(default_factory=lambda: time.monotonic() + 1800)
    ready: threading.Event = field(default_factory=threading.Event)
    count: int = 0
    claimed: bool = False


class ChromeBridge:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}
        self.last_seen = float("-inf")

    def start(self):
        self.token = install_files(EXTENSION)
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        self.server.bridge = self
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def prepare(self, folder):
        if time.monotonic() - self.last_seen > 5:
            return None
        files = sorted(p for p in (folder / "references").iterdir() if p.suffix.lower() in {".jpg", ".png"})
        if not files:
            return None
        draft = Draft(folder, files)
        job_id = secrets.token_hex(16)
        with self.lock:
            if any(job.folder == folder and not job.ready.is_set() for job in self.jobs.values()):
                return {"step": "busy", "prepared": False}
            for previous in list(self.jobs):
                if self.jobs[previous].folder == folder:
                    del self.jobs[previous]
            (folder / "descarga" / ".manual").unlink(missing_ok=True)
            self.jobs[job_id] = draft
        if not draft.ready.wait(3):
            with self.lock:
                if not draft.claimed:
                    self.jobs.pop(job_id, None)
                    return None
            draft.ready.wait(45)
        success = draft.count == len(files)
        if not success:
            with self.lock:
                self.jobs.pop(job_id, None)
        return dict(opened=True, extension=True, prepared=success, prompt_ready=success, attached=draft.count,
                    automatic_download=success, step="ready" if success else "extension")

    def handle(self, route, data):
        now = time.monotonic()
        with self.lock:
            self.jobs = {key: job for key, job in self.jobs.items() if job.expires > now}
            if route == "/claim":
                self.last_seen = now
                for key, job in self.jobs.items():
                    if not job.claimed:
                        job.claimed = True
                        return {"id": key, "prompt": (job.folder / "prompt.txt").read_text(encoding="utf-8"),
                                "names": [p.name for p in job.files]}
                return {}
            job = self.jobs.get(data.get("id"))
            if not job or not job.claimed:
                return {"error": "expired"}
            if route == "/photo":
                index = data["index"]
                if not 0 <= index < len(job.files):
                    return {"error": "index"}
                return {"bytes": b64encode(job.files[index].read_bytes()).decode("ascii")}
            if route == "/ready":
                job.count = data["count"]
                job.ready.set()
                return {}
            directory = job.folder / "descarga"
            if route == "/manual":
                (directory / ".manual").touch()
                job.ready.set()
            elif route == "/result" and job.count == len(job.files):
                with TemporaryDirectory(dir=directory) as temporary:
                    file = Path(temporary) / "image"
                    file.write_bytes(data["image"])
                    suffix = image_suffix(file)
                    if not _has_image(directory):
                        file.rename(directory / ("ChatGPT" + suffix))
            else:
                return {"error": "request"}
            del self.jobs[data["id"]]
            return {"saved": route == "/result"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        bridge = self.server.bridge
        if not secrets.compare_digest(self.headers.get("X-DBLA", ""), bridge.token):
            self.send_error(403)
            return
        self.connection.settimeout(10)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 40 * 1024 * 1024:
                raise ValueError
            payload = self.rfile.read(size)
            data = ({"id": self.headers["X-Job"], "image": payload}
                    if self.path == "/result" else json.loads(payload))
            result = bridge.handle(self.path, data)
        except (ValueError, OSError, KeyError, TypeError, Image.DecompressionBombError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())


bridge = ChromeBridge()

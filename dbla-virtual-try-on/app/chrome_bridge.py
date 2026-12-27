"""Local handoff between DBLA and its per-user Chrome extension."""
import hashlib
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


MANIFEST = {
    "manifest_version": 3, "name": "DBLA Studio", "version": "1.1.2",
    "description": "Prepare a DBLA draft in ChatGPT or Gemini and save the generated image for review.",
    "background": {"service_worker": "worker.js"},
    "host_permissions": ["http://127.0.0.1/*", "https://*.oaiusercontent.com/*",
                         "https://*.googleusercontent.com/*"],
    "content_scripts": [{"matches": ["https://chatgpt.com/*"], "js": ["result.js", "composer.js"]},
                        {"matches": ["https://gemini.google.com/*"], "js": ["result.js", "gemini.js"]}],
}


def build_stamp() -> str:
    digest = hashlib.sha256()
    for name in ("dbla-worker.js", "dbla-result.js", "dbla-composer.js", "dbla-gemini-composer.js"):
        digest.update((WEB / name).read_bytes())
    digest.update(json.dumps(MANIFEST, indent=2).encode("utf-8"))
    return digest.hexdigest()[:12]


def install_files(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    key = folder.parent / "extension.key"
    if not key.exists():
        key.write_text(secrets.token_hex(32), encoding="ascii")
    token = key.read_text(encoding="ascii").strip()
    if len(token) != 64:
        raise ValueError("Invalid extension key")
    (folder / "manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    worker = (WEB / "dbla-worker.js").read_text(encoding="utf-8")
    worker = worker.replace("__DBLA_KEY__", token).replace("__DBLA_BUILD__", build_stamp())
    (folder / "worker.js").write_text(worker, encoding="utf-8")
    (folder / "result.js").write_bytes((WEB / "dbla-result.js").read_bytes())
    (folder / "composer.js").write_bytes((WEB / "dbla-composer.js").read_bytes())
    (folder / "gemini.js").write_bytes((WEB / "dbla-gemini-composer.js").read_bytes())
    return token


@dataclass
class Draft:
    folder: Path
    files: list[Path]
    expires: float = field(default_factory=lambda: time.monotonic() + 1800)
    ready: threading.Event = field(default_factory=threading.Event)
    count: int = 0
    claimed: bool = False
    site: str = "chatgpt"
    auto_send: bool = False
    submitted: bool = False
    recovery_path: str = ""


class _BridgeServer(ThreadingHTTPServer):
    # Windows can bind two HTTPServer instances to one port with SO_REUSEADDR.
    # During an upgrade the original process must finish before the new one listens.
    allow_reuse_address = os.name != "nt"


class ChromeBridge:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}
        self.on_download = None
        self.last_seen = {}  # site -> time.monotonic()
        self.build = build_stamp()
        self.seen_build = None  # build sent by the extension worker; "" for old workers

    def start(self):
        self.token = install_files(EXTENSION)
        self.listen()

    def listen(self):
        self.server = _BridgeServer(("127.0.0.1", PORT), Handler)
        self.server.bridge = self
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def cancel(self, folder):
        with self.lock:
            for key, job in list(self.jobs.items()):
                if job.folder == folder:
                    del self.jobs[key]
                    job.ready.set()

    def prepare(self, folder, *, auto_send=False):
        site = (folder / "site.txt").read_text(encoding="utf-8").strip().lower() \
            if (folder / "site.txt").exists() else "chatgpt"
        if site != "gemini":
            site = "chatgpt"
        if time.monotonic() - self.last_seen.get(site, float("-inf")) > 5:
            return None
        if self.seen_build is not None and self.seen_build != self.build:
            return {"opened": True, "step": "outdated", "prepared": False}
        files = sorted(p for p in (folder / "references").iterdir() if p.suffix.lower() in {".jpg", ".png"})
        if not files:
            return None
        draft = Draft(folder, files, site=site, auto_send=auto_send)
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
            draft.ready.wait(75)
        success = draft.count == len(files)
        if not success:
            with self.lock:
                self.jobs.pop(job_id, None)
        return dict(opened=True, extension=True, prepared=success, prompt_ready=success, attached=draft.count,
                    automatic_download=success, submitted=draft.submitted, step="ready" if success else "extension")

    def recover(self, folder: Path, path: str):
        """Arm a single read-only pickup. Never hand it to the composer."""
        with self.lock:
            if _has_image(folder / "descarga"):
                return False
            for key, old in list(self.jobs.items()):
                if old.folder == folder:
                    if not old.ready.is_set() and not old.recovery_path:
                        return False
                    self.jobs.pop(key)
            (folder / "descarga" / ".manual").unlink(missing_ok=True)
            self.jobs[secrets.token_hex(16)] = Draft(
                folder, [], recovery_path=path, expires=time.monotonic() + 90)
            return True

    def handle(self, route, data):
        now = time.monotonic()
        with self.lock:
            self.jobs = {key: job for key, job in self.jobs.items() if job.expires > now}
            if route == "/recover":
                for key, job in self.jobs.items():
                    if (job.recovery_path and not job.claimed and data.get("site") == "chatgpt"
                            and data.get("path") == job.recovery_path):
                        prompt = (job.folder / "prompt.txt").read_text(encoding="utf-8")
                        job.claimed = True
                        job.expires = now + 150
                        job.ready.set()
                        return {"id": key, "prompt": prompt, "recover": True}
                return {}
            if route == "/claim":
                site = data.get("site", "chatgpt")
                self.last_seen[site] = now
                for key, job in self.jobs.items():
                    if not job.recovery_path and not job.claimed and job.site == site:
                        job.claimed = True
                        return {"id": key, "prompt": (job.folder / "prompt.txt").read_text(encoding="utf-8"),
                                "names": [p.name for p in job.files], "autoSend": job.auto_send}
                return {}
            job = self.jobs.get(data.get("id"))
            if not job or not job.claimed:
                return {"error": "expired"}
            if data.get("site", "chatgpt") != job.site:
                return {"error": "site"}
            if route == "/photo":
                index = data["index"]
                if not 0 <= index < len(job.files):
                    return {"error": "index"}
                return {"bytes": b64encode(job.files[index].read_bytes()).decode("ascii")}
            if route == "/ready":
                job.count = data["count"]
                job.submitted = job.auto_send and data.get("submitted") is True
                job.expires = now + 1860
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
                        file.rename(directory / (("Gemini" if job.site == "gemini" else "ChatGPT") + suffix))
            else:
                return {"error": "request"}
            del self.jobs[data["id"]]
        # The validated file is now visible. Do not hold the bridge lock while
        # the window imports it or asks Chrome for the next angle.
        if self.on_download:
            threading.Thread(target=self.on_download, daemon=True, name="DBLA download notification").start()
        return {"saved": route == "/result"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        bridge = self.server.bridge
        if not secrets.compare_digest(self.headers.get("X-DBLA", ""), bridge.token):
            self.send_error(403)
            return
        bridge.seen_build = self.headers.get("X-Build", "")
        self.connection.settimeout(10)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 40 * 1024 * 1024:
                raise ValueError
            payload = self.rfile.read(size)
            data = ({"id": self.headers["X-Job"], "image": payload,
                             "site": self.headers.get("X-Site", "chatgpt")}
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

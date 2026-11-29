"""Run a Chrome the app can drive, on a profile kept for this and nothing else.

Two facts shaped this, both found the hard way:

Google refuses sign-in in an automated browser on purpose — a Playwright-launched
profile is met with "this browser or app may not be secure". But a profile is not
automated because it is new: Chrome started normally on a fresh directory is an
ordinary Chrome, and signing in there works. So the profile is created and signed in
once by hand (`--signin`), and only afterwards opened with a debugging port.

And the port is the dangerous part. Anything running on this machine can attach to it
and act as whoever is signed in. On your everyday profile that is every account you
use; on a profile that holds only the Google account used for Gemini, it is that one
account. That is the whole reason this does not touch your main profile — which also
means your own Chrome can stay open while it runs.

    python tools/chrome_attach.py --signin   # once: sign in, normally, no port
    python tools/chrome_attach.py            # start it with the port, to work
    python tools/chrome_attach.py --stop     # close it; stop listening
    python tools/chrome_attach.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PORT = 9222
PROFILE = Path("D:/DBLA-VTO/chrome-profile")
GEMINI = "https://gemini.google.com/app"
CHATGPT = "https://chatgpt.com/"
CHROME_PATHS = (
    Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
    / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)"))
    / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
)


def listening(port: int = PORT) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
            return json.load(r)
    except (urllib.error.URLError, OSError, TimeoutError):
        return None


def chrome_exe() -> Path | None:
    return next((p for p in CHROME_PATHS if p.is_file()), None)


def _pid_file(profile: Path) -> Path:
    return profile.parent / "chrome-attach.pid"


def _launch(exe: Path, profile: Path, port: int | None, site: str = GEMINI) -> subprocess.Popen:
    args = [str(exe), f"--user-data-dir={profile}", "--no-first-run",
            "--no-default-browser-check"]
    if port is not None:
        args.append(f"--remote-debugging-port={port}")
    args.append(site)
    return subprocess.Popen(args)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", type=Path, default=PROFILE)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--site", choices=("gemini", "chatgpt"), default="gemini")
    parser.add_argument("--signin", action="store_true",
                        help="open the profile WITHOUT the port, to sign in by hand")
    parser.add_argument("--stop", action="store_true",
                        help="close it, so nothing is listening any more")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    site = CHATGPT if args.site == "chatgpt" else GEMINI

    if args.check:
        found = listening(args.port)
        print(f"port {args.port}: " + (f"ready, {found['Browser']}" if found else "nothing"))
        return 0 if found else 1

    if args.stop:
        pid_file = _pid_file(args.profile)
        if not pid_file.is_file():
            print("nothing was started from here; close the window yourself")
            return 1
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, check=False)
        pid_file.unlink(missing_ok=True)
        print(f"stopped chrome {pid}; port {args.port} is closed")
        return 0

    exe = chrome_exe()
    if exe is None:
        print("Chrome was not found in the usual places.", file=sys.stderr)
        return 2
    args.profile.mkdir(parents=True, exist_ok=True)

    if args.signin:
        print(f"opening {args.profile} as an ordinary Chrome, with no debugging port.")
        print(f"sign in at {site}, then close the dedicated Chrome window.")
        print("your everyday Chrome can stay open: this is a separate profile.")
        _launch(exe, args.profile, port=None, site=site).wait()
        print("done. now run this again without --signin to work.")
        return 0

    if listening(args.port):
        print(f"already listening on {args.port}")
        return 0
    if not (args.profile / "Default").exists():
        print(f"{args.profile} has never been signed in. Run --signin first: the app "
              f"cannot sign in for you, Google blocks that deliberately.", file=sys.stderr)
        return 1

    process = _launch(exe, args.profile, args.port, site=site)
    _pid_file(args.profile).write_text(str(process.pid), encoding="utf-8")
    for _ in range(30):
        time.sleep(1)
        found = listening(args.port)
        if found:
            print(f"ready: {found['Browser']} on {args.port}")
            print("close it with --stop when you finish: while it listens, anything on "
                  "this machine can act as that account.")
            return 0
    print("started, but the port never opened.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

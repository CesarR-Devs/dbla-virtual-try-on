"""Start your own Chrome with a debugging port, so the app can drive it.

Google refuses sign-in in an automated browser on purpose: a fresh Playwright profile
gets "this browser or app may not be secure" and there is no way round it that is not
an attempt to look like something you are not. So the app does not sign in. It attaches
to the Chrome you already use, already signed in to Gemini.

    python tools/chrome_attach.py            # starts Chrome on port 9222
    python tools/chrome_attach.py --check     # just says whether something is listening

Chrome has to be fully closed first (check the tray), because a second instance on the
same profile hands over to the first and the port never opens.

Worth knowing: while Chrome runs with this port open, any program on this machine can
attach to it and act as you in every site you are signed in to. Use it while you are
working and close Chrome when you finish.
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    found = listening(args.port)
    if args.check:
        print(f"port {args.port}: " + (f"ready, {found['Browser']}" if found else "nothing"))
        return 0 if found else 1
    if found:
        print(f"already listening on {args.port}: {found['Browser']}")
        return 0

    exe = chrome_exe()
    if exe is None:
        print("Chrome was not found in the usual places; pass its path yourself.",
              file=sys.stderr)
        return 2
    profile = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data"
    print(f"starting {exe.name} on port {args.port} with your own profile")
    subprocess.Popen([str(exe), f"--remote-debugging-port={args.port}",
                      f"--user-data-dir={profile}", "https://gemini.google.com/app"],
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    for _ in range(30):
        time.sleep(1)
        found = listening(args.port)
        if found:
            print(f"ready: {found['Browser']}")
            return 0
    print("Chrome started but the port never opened. It is usually another Chrome "
          "already running: close every window, check the tray, and try again.",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

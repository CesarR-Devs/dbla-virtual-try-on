"""Start the dedicated, already configured DBLA Chrome profile."""
import json
import os
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

PROFILE = Path("D:/DBLA-VTO/chrome-profile")
CHROME_PATHS = (
    Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
)


def chatgpt_profile() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "DBLA-Studio" / "ChatGPT Chrome"


def chrome_path() -> Path | None:
    return next((path for path in CHROME_PATHS if path.is_file()), None)


def start_chatgpt_chrome() -> int | None:
    """Use a private profile and the debug port Chrome assigns to this profile."""
    chrome = chrome_path()
    if chrome is None:
        return None
    profile = chatgpt_profile()
    profile.mkdir(parents=True, exist_ok=True)
    endpoint = profile / "DevToolsActivePort"

    def current_port() -> int | None:
        try:
            port, browser_path = endpoint.read_text(encoding="utf-8").splitlines()[:2]
            port = int(port)
        except (OSError, ValueError):
            return None
        info = listening(port) if 0 < port < 65536 else None
        if info and info["webSocketDebuggerUrl"].endswith(browser_path) and browser_path.startswith("/devtools/browser/"):
            return port
        return None

    if port := current_port():
        return port
    subprocess.Popen([
        str(chrome), f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
        "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0", "about:blank",
    ])
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if port := current_port():
            return port
        time.sleep(0.25)
    return None


def listening(port: int) -> dict | None:
    try:
        with urlopen(f"http://127.0.0.1:{port}/json/version", timeout=0.8) as response:
            info = json.load(response)
    except (OSError, ValueError):
        return None
    return info if info.get("webSocketDebuggerUrl") else None


def start_dedicated_chrome(port: int) -> bool:
    if listening(port):
        return True
    chrome = chrome_path()
    if chrome is None or not (PROFILE / "Default").is_dir():
        return False
    process = subprocess.Popen([
        str(chrome), f"--user-data-dir={PROFILE}", "--no-first-run",
        "--no-default-browser-check", f"--remote-debugging-port={port}", "about:blank",
    ])
    # The existing chrome_attach --stop command recognizes the same dedicated profile.
    if process.poll() is None:
        (PROFILE.parent / "chrome-attach.pid").write_text(str(process.pid), encoding="utf-8")
    for _ in range(24):
        if listening(port):
            return True
        time.sleep(0.25)
    return False

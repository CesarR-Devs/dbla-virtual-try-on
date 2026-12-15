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


def chatgpt_window() -> int | None:
    """Find an existing Windows Chrome window showing the ChatGPT home tab."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32")
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    ]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    matches = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def inspect_window(hwnd, _):
        title = ctypes.create_unicode_buffer(256)
        user.GetWindowTextW(hwnd, title, len(title))
        if not user.IsWindowVisible(hwnd) or title.value != "ChatGPT - Google Chrome":
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        process = kernel.OpenProcess(0x1000, False, pid.value)
        if process:
            try:
                path = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(len(path))
                if kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                    if Path(path.value).name.lower() == "chrome.exe":
                        matches.append(hwnd)
            finally:
                kernel.CloseHandle(process)
        return not matches

    user.EnumWindows(inspect_window, 0)
    return matches[0] if matches else None


def focus_chatgpt_window() -> bool:
    hwnd = chatgpt_window()
    if not hwnd:
        return False
    import ctypes
    user = ctypes.windll.user32
    if user.IsIconic(hwnd):
        user.ShowWindow(hwnd, 9)
    user.SetForegroundWindow(hwnd)
    return True


def start_chatgpt_chrome(profile: Path | None = None, *, explicit=False) -> int | None:
    """Use a private profile and the debug port Chrome assigns to this profile."""
    chrome = chrome_path()
    if chrome is None:
        return None
    profile = profile or chatgpt_profile()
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
    if not explicit and chatgpt_window():
        return None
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

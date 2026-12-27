"""Open the Windows studio before loading the catalog and image tools."""

import argparse
import errno
import json
import os
import tempfile
import time
import threading
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def _report_error():
    details = traceback.format_exc()
    for directory in (Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "DBLA-Studio",
                      Path(tempfile.gettempdir()) / "DBLA-Studio"):
        try:
            directory.mkdir(parents=True, exist_ok=True)
            log = directory / "startup.log"
            log.write_text(details, encoding="utf-8")
            return str(log)
        except OSError:
            continue
    return ""


def _show_native_error(log):
    from ctypes import windll

    message = "DBLA Studio could not start. Reopen the app to try again."
    if log:
        message += "\n\nIf it still will not open, the startup report is at\n" + log
    windll.user32.MessageBoxW(None, message, "DBLA Studio", 0x10)


def _bind_api(window, api):
    import webview

    def pick_file(directory, file_types):
        selected = window.create_file_dialog(directory=str(directory or ""), file_types=file_types)
        return Path(selected[0]) if selected else None

    def pick_folder(directory):
        dialog_type = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
        selected = window.create_file_dialog(dialog_type, directory=str(directory))
        return Path(selected[0]) if selected else None

    def pick_hub_files(file_types):
        selected = window.create_file_dialog(allow_multiple=True, file_types=file_types)
        return [Path(path) for path in selected] if selected else []

    api._close_after_update = window.destroy
    api._pick_image = lambda directory: pick_file(directory, ("Images (*.png;*.jpg;*.jpeg;*.webp;*.tif;*.tiff)",))
    api._pick_glb = lambda directory: pick_file(directory, ("3D model (*.glb)",))
    api._pick_folder = pick_folder
    api._pick_hub_files = pick_hub_files
    window.expose(*(getattr(api, name) for name in dir(api)
                    if not name.startswith("_") and callable(getattr(api, name))))


def _connect_chrome(window, bridge, updating):
    """An update opens the new window before the previous process releases its port."""
    bridge.on_download = lambda: window.run_js("window.dispatchEvent(new Event('dbla-download'))")
    try:
        bridge.start()
    except OSError as error:
        if not updating or error.errno != errno.EADDRINUSE:
            return

        def reconnect():
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline and not window.events.closed.wait(timeout=1):
                try:
                    bridge.listen()
                    return
                except OSError as exc:
                    if exc.errno != errno.EADDRINUSE:
                        return

        threading.Thread(target=reconnect, name="DBLA Chrome reconnect", daemon=True).start()
    except ValueError:
        return


def _load_studio(window, config, startup_ready):
    try:
        deadline = time.monotonic() + 20
        while not window.events.loaded.wait(timeout=0.2):
            if window.events.closed.is_set():
                return
            if time.monotonic() >= deadline:
                raise TimeoutError("Windows did not load the DBLA startup page.")
        if window.events.closed.is_set():
            return

        from app.settings import load_settings
        from app.window import Api
        from app.chrome_bridge import bridge

        api = Api(load_settings(config), scan_on_start=False)
        _connect_chrome(window, bridge, startup_ready is not None)
        api._config_path = config
        window.events.closed += api._close_clipboard_panel
        if window.events.closed.is_set():
            return
        _bind_api(window, api)
        if startup_ready is not None:
            def confirm_studio_ready():
                startup_ready.touch(exist_ok=True)

            window.expose(confirm_studio_ready)
        window.load_url(str(WEB / "index.html"))
    except Exception:
        log = _report_error()
        if not window.events.closed.is_set():
            if startup_ready is not None:
                window.destroy()
            elif window.events.loaded.is_set():
                window.evaluate_js("window.showStartupError(" + json.dumps(log) + ")")
            elif os.name == "nt":
                _show_native_error(log)


def main() -> int:  # pragma: no cover - opens a native window
    parser = argparse.ArgumentParser(description="DBLA Studio")
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "settings.yaml")
    parser.add_argument("--startup-ready", type=Path)
    options = parser.parse_args()
    try:
        import webview

        window = webview.create_window(
            "DBLA Studio", str(WEB / "startup.html"), width=1440, height=900, min_size=(1100, 700),
            background_color="#f7f5f1",
        )
        webview.start(_load_studio, (window, options.config, options.startup_ready), icon=str(WEB / "dbla.ico"))
    except (Exception, SystemExit):
        log = _report_error()
        if os.name != "nt":
            raise
        if options.startup_ready is None:
            _show_native_error(log)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import hashlib
import json
from zipfile import ZipFile

from app import updater


def test_shared_channel_finds_drive_and_installs_verified_package(tmp_path, monkeypatch):
    install = tmp_path / "App"
    install.mkdir()
    config = install / "settings.yaml"
    config.write_text("language: en", encoding="utf-8")
    drive = tmp_path / "alternate-drive"
    shared = drive / "My Drive" / "App Setup"
    shared.mkdir(parents=True)
    (install / "update-channel.json").write_text(json.dumps({
        "folder": str(tmp_path / "unavailable"),
        "drive_relative_path": r"My Drive\App Setup",
    }), encoding="utf-8")
    monkeypatch.setattr(updater.os, "listdrives", lambda: [str(drive)], raising=False)
    monkeypatch.setattr(updater, "version", lambda: "0.2.2")

    package = shared / "dbla-studio-0.3.0-windows.zip"
    with ZipFile(package, "w") as archive:
        archive.writestr("VERSION", "0.3.0\n")
        archive.writestr("tools/install.ps1", "# Windows installer")
    digest = "sha256:" + hashlib.sha256(package.read_bytes()).hexdigest()
    manifest = shared / "latest.json"
    manifest.write_text(json.dumps({"version": "0.3.0", "digest": digest}), encoding="utf-8")

    commands = []
    monkeypatch.setattr(updater.subprocess, "run", lambda command, **options: commands.append(command))
    assert updater.install_update(config, "en")["updated"]
    assert commands[0][-2:] == ["-ConfigFrom", str(config)]

    manifest.write_text(json.dumps({"version": "0.3.0", "digest": "sha256:invalid"}), encoding="utf-8")
    assert "error" in updater.install_update(config, "en")
    assert len(commands) == 1

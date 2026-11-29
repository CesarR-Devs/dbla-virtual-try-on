# DBLA Virtual Try-On for Windows

1. Right-click the ZIP you received and choose **Extract All**.
2. Open the extracted folder and double-click **Install-DBLA.cmd**. Leave the setup window open while it downloads the required components.
3. DBLA opens in English and adds a **DBLA Virtual Try-On** shortcut to your desktop.

Put your original photos in **C:\DBLA-Studio\Inbound**. Approved results go to **C:\DBLA-Studio\Outbound**, keeping the same set and dress folders. You can change both locations under **Settings → Workspace folders**. Setup puts the program in **C:\DBLA-Studio\App** and keeps folder choices you already saved.

Click **Help** at the top of DBLA for a simple guide to each task.

When your administrator has set up an update folder, click **Settings → Update DBLA**. The new version installs and opens automatically.

## For the person distributing DBLA

The private GitHub release ZIP is suitable for sending directly to the operator. For updates without a GitHub account, prepare the operator's ZIP with a trusted shared folder that appears at the same path on their laptop. Grant the operator read access and reserve write access for release publishers.

```powershell
python tools/package_release.py dbla-studio-windows.zip --update-folder '\\server\DBLAUpdates'
```

This creates a ZIP with the update folder preconfigured and publishes the versioned package and its checksum manifest to that folder. Send the ZIP to the operator. For future versions, bump `VERSION` and `pyproject.toml` and run the same command again. The operator only needs to click **Update DBLA**.

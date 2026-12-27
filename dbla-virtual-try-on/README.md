# DBLA Virtual Try-On for Windows

1. Right-click the ZIP you received and choose **Extract All**.
2. Open the extracted folder and double-click **Install-DBLA.cmd**. Leave the setup window open while it prepares the included components. You do not need a separate Python installation.
3. DBLA opens in English and adds a **DBLA Virtual Try-On** shortcut to your desktop.

### Before generating a series

Open **Settings → Install the Chrome extension** in DBLA if this is your first installation. If you already have the extension, open `chrome://extensions` in Google Chrome, click the reload arrow on **DBLA Studio** and check that it shows **1.1.2**. Open a fresh chat after reloading.

In **Catalog**, select the dress and choose a full view as the primary photo. Under **More options**, select **ChatGPT web** or **Gemini web**. Leave automatic sending checked if you want DBLA to submit each angle to the selected service. Keep DBLA and the AI tabs open. Check each result against the original before approving it.

If a ChatGPT series download stops, choose **Recover image from ChatGPT link**. Paste the original conversation address from Chrome (`https://chatgpt.com/c/…`). Select **Automatically send remaining angles** if desired, then click **Recover without regenerating**. For either service, you can also use **Choose angle result** to import a saved image.

When you open DBLA from the shortcut, a startup screen appears while the app gets ready. If a synced folder takes longer to respond, DBLA shows **Looking for dress photos**. If the folder is unavailable, check the connection and click **Rescan**.

Put your original photos in **C:\DBLA-Studio\Inbound**. Approved results go to **C:\DBLA-Studio\Outbound**, keeping the same set and dress folders. You can change both locations under **Settings → Workspace folders**. Setup puts the program in **C:\DBLA-Studio\App** and keeps folder choices you already saved.

Click **Help** at the top of DBLA for a simple guide to each task.

**Store hub** keeps the private client file, email attachments, versioned designs and agreements, installments, and shipping checks together. A saved email can be imported as an EML file. To connect a mailbox, set its IMAP server and authentication method in **Store hub → Inbox** and save the provider-issued mail credential under **Settings**. Shopify order links support manual confirmations. An authorized Admin API token with order read access enables transaction lookup. Record any payment disputes from Shopify in the hub to hold shipment and prepare the evidence file.

When your administrator has set up an update folder, click **Settings → Update DBLA**. The new version installs and opens automatically.

Setup installs a fresh copy of the program and then retires older copies created by the installer. Your photos, client files, settings, and update channel are kept. If the old app is still closing, setup retries the cleanup in the background.

## Using your existing Chrome session

Choose **ChatGPT web** or **Gemini web** to use the Google Chrome profile where you are signed in. In DBLA settings, click **Install the Chrome extension**. Follow the instructions to load the DBLA Studio folder in Chrome. After updating DBLA, open `chrome://extensions`, reload **DBLA Studio**, accept the image host permissions if prompted and reopen the AI tab. Complete any sign-in or verification yourself in Chrome.

**Single photo** — Check the draft and attached photos in Chrome, then click **Send**. Keep DBLA and the tab open. DBLA imports the generated image for comparison.

**Whole series** — Put all angles for one dress in the same folder under a set. In Catalog, open that dress and choose **Generate all angles** or **Use current result and continue**. With **Automatically send each angle** checked, each new angle is submitted once when the browser confirms the draft and attachments. Uncheck it before starting to review and send each draft yourself. Each angle uses one generation. DBLA keeps the first result as a reference for later shots and shows the original and generated photo together. Use **Cancel pending angle** to stop the queue. Already submitted requests may still finish at the provider.

If the AI asks you to sign in, leave a new chat open after signing in and click **Prepare again in Chrome**. Check and send this retry yourself. If the file cannot be collected or the AI returns several different images, use **Choose angle result**. Use **Continue series** to resume a stopped series. **Use as main image** selects a shot for quality checks and approval. Approval remains manual.

## For the person distributing DBLA

The private GitHub release ZIP is suitable for sending directly to the operator. For updates without a GitHub account, prepare the operator's ZIP with a trusted shared folder that appears at the same path on their laptop. Grant the operator read access and reserve write access for release publishers.

```powershell
python tools/build_windows_runtime.py runtime.zip
python tools/package_release.py dbla-studio-windows.zip --runtime runtime.zip --update-folder '\\server\DBLAUpdates'
```

This creates a ZIP with the update folder preconfigured and publishes the versioned package and its checksum manifest to that folder. With a synced drive that can use a different letter on each PC, also pass `--drive-relative-path 'My Drive\Folder\App Setup'` using the folder's path from the root of that drive. Send the configured ZIP to the operator. A computer that was set up with a ZIP without an update channel needs to run the configured installer once. For future versions, bump `VERSION` and `pyproject.toml` and run the same packaging command again. The operator can then click **Update DBLA**.

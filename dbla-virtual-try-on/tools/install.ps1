param(
    [switch]$NoStart,
    [string]$InstallRoot = 'C:\DBLA-Studio\App',
    [string]$DesktopPath = [Environment]::GetFolderPath('DesktopDirectory'),
    [string]$DataRoot = 'C:\DBLA-Studio',
    [string]$ConfigFrom,
    [int]$PreviousProcessId = 0
)

$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $PSScriptRoot
$version = (Get-Content -LiteralPath (Join-Path $source 'VERSION') -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'This installer is damaged. Ask for a fresh copy.' }
$runtimeZip = Join-Path $source 'runtime.zip'
if (!(Test-Path -LiteralPath $runtimeZip -PathType Leaf)) {
    throw 'Setup files are missing. Right-click the downloaded ZIP, choose Extract All, and open Install-DBLA.cmd from the extracted folder.'
}

Write-Host 'Setting up DBLA Studio. Please leave this window open.'
$entry = Join-Path $DataRoot 'Inbound'
$exitFolder = Join-Path $DataRoot 'Outbound'
$workspace = Join-Path $InstallRoot 'Workspace'
try {
    New-Item -ItemType Directory -Path $InstallRoot, $entry, $exitFolder, $workspace -Force | Out-Null
} catch {
    throw 'Setup could not create C:\DBLA-Studio. Ask the person who manages this computer to give you access to that folder, then try again.'
}
$stamp = [Guid]::NewGuid().ToString('N').Substring(0, 8)
$install = Join-Path $InstallRoot "versions\$version-$stamp"
New-Item -ItemType Directory -Path $install -Force | Out-Null
foreach ($name in @('app', 'web', 'tools', 'config', 'pyproject.toml', 'VERSION')) {
    $item = Join-Path $source $name
    if ($name -eq 'config') {
        $cfgDir = Join-Path $install 'config'
        New-Item -ItemType Directory -Path $cfgDir -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $item 'settings.example.yaml') -Destination $cfgDir
    } else {
        Copy-Item -LiteralPath $item -Destination $install -Recurse
    }
}
Write-Host 'Preparing the included program files. Please wait...'
$runtime = Join-Path $install 'runtime'
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory($runtimeZip, $runtime)
$python = Join-Path $runtime 'python.exe'
$pythonw = Join-Path $runtime 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw -PathType Leaf)) { throw 'Setup files are incomplete. Download a fresh copy.' }
Push-Location -LiteralPath $install
try {
    & $python -c 'import cv2, yaml, webview; from app.launcher import main'
    if ($LASTEXITCODE -ne 0) { throw 'The included DBLA components could not start on this computer.' }
} finally {
    Pop-Location
}

$config = Join-Path $InstallRoot 'settings.yaml'
$channel = Join-Path $source 'update-channel.json'
if (!(Test-Path -LiteralPath $config)) {
    if ($ConfigFrom -and (Test-Path -LiteralPath $ConfigFrom -PathType Leaf)) {
        Copy-Item -LiteralPath $ConfigFrom -Destination $config
    } else {
        @{inbox = $entry; output = $exitFolder; work = $workspace; generator = 'chatgpt_web'; language = 'en'} |
            ConvertTo-Json | Set-Content -LiteralPath $config -Encoding UTF8
    }
}
$shell = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path $DesktopPath 'DBLA Virtual Try-On.lnk'
$stagedShortcut = Join-Path $DesktopPath "DBLA-$stamp.lnk"
$shortcutBackup = Join-Path $DesktopPath "DBLA-$stamp.bak"
$shortcut = $shell.CreateShortcut($stagedShortcut)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '-m app.launcher --config "' + $config + '"'
$shortcut.WorkingDirectory = $install
$shortcut.Description = 'Open DBLA Virtual Try-On'
$shortcut.IconLocation = (Join-Path $install 'web\dbla.ico') + ',0'
$candidate = $null
$confirmed = $false
$startupReady = Join-Path $install 'startup-ready'
try {
    $shortcut.Save()
    if ($PreviousProcessId -gt 0 -and !$NoStart) {
        Write-Host 'Checking that the new DBLA window opens...'
        $arguments = $shortcut.Arguments + ' --startup-ready "' + $startupReady + '"'
        $candidate = Start-Process -FilePath $pythonw -ArgumentList $arguments -WorkingDirectory $install -PassThru
        $timer = [Diagnostics.Stopwatch]::StartNew()
        while (!$candidate.HasExited -and $timer.Elapsed.TotalSeconds -lt 75) {
            if (Test-Path -LiteralPath $startupReady -PathType Leaf) { break }
            Start-Sleep -Milliseconds 250
        }
        if ($candidate.HasExited -or !(Test-Path -LiteralPath $startupReady -PathType Leaf)) {
            throw 'The new DBLA window did not open. Your previous version is still available.'
        }
    }
    if (Test-Path -LiteralPath $shortcutPath -PathType Leaf) {
        [IO.File]::Replace($stagedShortcut, $shortcutPath, $shortcutBackup)
    } else {
        [IO.File]::Move($stagedShortcut, $shortcutPath)
    }
    $confirmed = $true
} finally {
    if (!$confirmed -and $candidate -and !$candidate.HasExited) {
        Stop-Process -InputObject $candidate -ErrorAction SilentlyContinue
    }
    if (!$confirmed -and (Test-Path -LiteralPath $shortcutBackup -PathType Leaf)) {
        Copy-Item -LiteralPath $shortcutBackup -Destination $shortcutPath -Force
    }
    foreach ($temporaryFile in @($stagedShortcut, $shortcutBackup, $startupReady)) {
        if (Test-Path -LiteralPath $temporaryFile -PathType Leaf) {
            Remove-Item -LiteralPath $temporaryFile -ErrorAction SilentlyContinue
        }
    }
}
try {
    if (Test-Path -LiteralPath $channel -PathType Leaf) {
        Copy-Item -LiteralPath $channel -Destination (Join-Path $InstallRoot 'update-channel.json') -Force
    }
} catch {
    Write-Warning 'DBLA is ready. The update folder settings could not be refreshed.'
}
try {
    $cleanup = Join-Path $install 'tools\retire-versions.ps1'
    $pending = & $cleanup -InstallRoot $InstallRoot -KeepVersion $install -ShortcutPath $shortcutPath -PreviousProcessId $PreviousProcessId
    if ($pending) {
        Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $cleanup + '"'),
            '-InstallRoot', ('"' + $InstallRoot + '"'), '-KeepVersion', ('"' + $install + '"'),
            '-ShortcutPath', ('"' + $shortcutPath + '"'),
            '-PreviousProcessId', $PreviousProcessId, '-Retry'
        )
    }
} catch {
    Write-Warning 'DBLA is ready. Some files from an older version could not be removed.'
}
Write-Host "DBLA $version is ready. Look for DBLA Virtual Try-On on your Desktop."
if (!$NoStart -and !$candidate) { Start-Process -FilePath $shortcutPath }

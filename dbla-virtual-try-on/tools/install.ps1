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

Write-Host 'Setting up DBLA Studio. Please leave this window open.'
$entry = Join-Path $DataRoot 'Inbound'
$exitFolder = Join-Path $DataRoot 'Outbound'
$workspace = Join-Path $InstallRoot 'Workspace'
try {
    New-Item -ItemType Directory -Path $InstallRoot, $entry, $exitFolder, $workspace -Force | Out-Null
} catch {
    throw 'Setup could not create C:\DBLA-Studio. Ask the person who manages this computer to give you access to that folder, then try again.'
}
$venv = Join-Path $InstallRoot 'runtime'
$python = Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        $registered = (& $launcher.Source -0p | Out-String)
        if ($registered -match '-(?:V:)?3\.13\b') { & $launcher.Source -3.13 -m venv $venv }
        elseif ($registered -match '-(?:V:)?3\.12\b') { & $launcher.Source -3.12 -m venv $venv }
    }
    if (!(Test-Path -LiteralPath $python)) {
        $fallback = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($fallback -and $fallback.Source -notmatch 'WindowsApps') {
            & $fallback.Source -c 'import sys; sys.exit(not ((3, 12) <= sys.version_info[:2] < (3, 15)))'
            if ($LASTEXITCODE -eq 0) { & $fallback.Source -m venv $venv }
        }
    }
    if (!(Test-Path -LiteralPath $python)) {
        Write-Host 'Downloading the Python runtime. Please wait...'
        $pythonSetup = Join-Path ([System.IO.Path]::GetTempPath()) ("DBLA-Python-" + [Guid]::NewGuid().ToString('N') + ".exe")
        try {
            Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe' -OutFile $pythonSetup
            $expected = '5da012101ba2e17113a9a1cd901e9ce1441086f2b7ecb5de06ec94163899a190'
            if ((Get-FileHash -Algorithm SHA256 -LiteralPath $pythonSetup).Hash -ne $expected) {
                throw 'Setup could not verify the Python download.'
            }
            $runtimeHome = Join-Path $InstallRoot 'python'
            $installPython = Start-Process -FilePath $pythonSetup -ArgumentList @(
                '/quiet', 'InstallAllUsers=0', 'Include_launcher=0', 'Include_test=0',
                'PrependPath=0', ('TargetDir="' + $runtimeHome + '"')
            ) -Wait -PassThru -WindowStyle Hidden
            if ($installPython.ExitCode -ne 0) { throw 'Windows could not finish installing Python.' }
        } finally {
            if (Test-Path -LiteralPath $pythonSetup) { Remove-Item -LiteralPath $pythonSetup -Force }
        }
        $installedPython = Join-Path $runtimeHome 'python.exe'
        if (!(Test-Path -LiteralPath $installedPython)) { throw 'Windows could not finish installing Python.' }
        & $installedPython -m venv $venv
    }
    if (!(Test-Path -LiteralPath $python)) { throw 'Setup could not prepare DBLA.' }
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
Push-Location $install
try {
    Write-Host 'Installing the components DBLA needs. This can take a few minutes...'
    & $python -m pip install --disable-pip-version-check --quiet '.[chrome]'
    if ($LASTEXITCODE -ne 0) { throw 'Setup could not download everything DBLA needs. Check your internet connection and try again.' }
} finally {
    Pop-Location
}

$config = Join-Path $InstallRoot 'settings.yaml'
$channel = Join-Path $source 'update-channel.json'
if (Test-Path -LiteralPath $channel -PathType Leaf) {
    Copy-Item -LiteralPath $channel -Destination (Join-Path $InstallRoot 'update-channel.json')
}
if (!(Test-Path -LiteralPath $config)) {
    if ($ConfigFrom -and (Test-Path -LiteralPath $ConfigFrom -PathType Leaf)) {
        Copy-Item -LiteralPath $ConfigFrom -Destination $config
    } else {
        @{inbox = $entry; output = $exitFolder; work = $workspace; generator = 'manual'; language = 'en'} |
            ConvertTo-Json | Set-Content -LiteralPath $config -Encoding UTF8
    }
}
$shell = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path $DesktopPath 'DBLA Virtual Try-On.lnk'
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $venv 'Scripts\pythonw.exe'
$shortcut.Arguments = '-m app.launcher --config "' + $config + '"'
$shortcut.WorkingDirectory = $install
$shortcut.Description = 'Open DBLA Virtual Try-On'
$shortcut.IconLocation = (Join-Path $install 'web\dbla.ico') + ',0'
$shortcut.Save()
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
if (!$NoStart) { Start-Process -FilePath $shortcutPath }

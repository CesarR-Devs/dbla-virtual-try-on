param(
    [switch]$NoStart,
    [string]$InstallRoot = (Join-Path $env:LOCALAPPDATA 'DBLA-Studio-App'),
    [string]$DesktopPath = [Environment]::GetFolderPath('DesktopDirectory'),
    [string]$ConfigFrom
)

$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $PSScriptRoot
$version = (Get-Content -LiteralPath (Join-Path $source 'VERSION') -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'La versión del paquete no es válida.' }

Write-Host 'Preparando DBLA Studio...'
$venv = Join-Path $InstallRoot 'runtime'
$python = Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        & $launcher.Source -3.12 -m venv $venv
        if ($LASTEXITCODE -ne 0) { & $launcher.Source -3.13 -m venv $venv }
    }
    if (!(Test-Path -LiteralPath $python)) {
        $fallback = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($fallback -and $fallback.Source -notmatch 'WindowsApps') {
            & $fallback.Source -c 'import sys; sys.exit(not ((3, 12) <= sys.version_info[:2] < (3, 15)))'
            if ($LASTEXITCODE -eq 0) { & $fallback.Source -m venv $venv }
        }
    }
    if (!(Test-Path -LiteralPath $python)) {
        if (!(Get-Command winget.exe -ErrorAction SilentlyContinue)) {
            throw 'Instala Python 3.12 desde python.org y vuelve a hacer doble clic en Instalar-DBLA.'
        }
        winget.exe install --id Python.Python.3.12 -e --scope user --silent --accept-source-agreements --accept-package-agreements
        $installedPython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
        if (!(Test-Path -LiteralPath $installedPython)) { throw 'Windows no completó la instalación de Python.' }
        & $installedPython -m venv $venv
    }
    if (!(Test-Path -LiteralPath $python)) { throw 'No se pudo preparar el entorno de DBLA.' }
}

if (!(Get-Command gh.exe -ErrorAction SilentlyContinue) -and (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
    Write-Host 'Preparando las actualizaciones de GitHub...'
    winget.exe install --id GitHub.cli -e --silent --accept-source-agreements --accept-package-agreements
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
    & $python -m pip install --disable-pip-version-check '.[chrome]'
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias de DBLA.' }
} finally {
    Pop-Location
}

$config = Join-Path $InstallRoot 'settings.yaml'
if (!(Test-Path -LiteralPath $config)) {
    if ($ConfigFrom -and (Test-Path -LiteralPath $ConfigFrom -PathType Leaf)) {
        Copy-Item -LiteralPath $ConfigFrom -Destination $config
    } else {
        $documents = [Environment]::GetFolderPath('MyDocuments')
        $entry = Join-Path $documents 'DBLA Studio\Entrada'
        $exitFolder = Join-Path $documents 'DBLA Studio\Salida'
        New-Item -ItemType Directory -Path $entry, $exitFolder -Force | Out-Null
        @{inbox = $entry; output = $exitFolder; generator = 'manual'} |
            ConvertTo-Json | Set-Content -LiteralPath $config -Encoding UTF8
    }
}
$shell = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path $DesktopPath 'DBLA Virtual Try-On.lnk'
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $venv 'Scripts\pythonw.exe'
$shortcut.Arguments = '-m app.window --config "' + $config + '"'
$shortcut.WorkingDirectory = $install
$shortcut.Description = 'Abrir DBLA Virtual Try-On'
$shortcut.Save()
Write-Host "DBLA $version está listo. El acceso directo quedó en el Escritorio."
if (!$NoStart) { Start-Process -FilePath $shortcutPath }

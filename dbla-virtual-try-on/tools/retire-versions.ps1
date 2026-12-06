[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$InstallRoot,
    [Parameter(Mandatory)][string]$KeepVersion,
    [Parameter(Mandatory)][string]$ShortcutPath,
    [int]$PreviousProcessId = 0,
    [switch]$Retry
)

$ErrorActionPreference = 'Stop'
$pattern = '^(?:\.retired-)?(\d+\.\d+\.\d+)-[0-9a-f]{8}$'

function IsPlainPath($item) {
    return ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0
}

function HasOnlyProgramFiles($directory) {
    $allowed = @('app', 'web', 'tools', 'config', 'runtime', 'build', 'dbla_virtual_try_on.egg-info', 'VERSION', 'pyproject.toml')
    foreach ($entry in Get-ChildItem -LiteralPath $directory -Force) {
        if ($entry.Name -notin $allowed) { return $false }
    }
    $check = [Collections.Generic.Stack[string]]::new()
    $check.Push($directory)
    while ($check.Count) {
        foreach ($entry in Get-ChildItem -LiteralPath ($check.Pop()) -Force) {
            if (!(IsPlainPath $entry)) { return $false }
            if ($entry.PSIsContainer) { $check.Push($entry.FullName) }
        }
    }
    return $true
}

function ShortcutPointsTo($directory) {
    if (!(Test-Path -LiteralPath $ShortcutPath -PathType Leaf)) { return $false }
    $current = (New-Object -ComObject WScript.Shell).CreateShortcut($ShortcutPath)
    return $current.WorkingDirectory -eq $directory
}

function GetProtectedPaths($directory) {
    $python = Join-Path $directory 'runtime\python.exe'
    $settings = Join-Path $InstallRoot 'settings.yaml'
    $reader = @'
import json
import sys
from pathlib import Path
from app.preferences import Preferences
from app.settings import load_settings
s = load_settings(Path(sys.argv[1]))
overrides = Preferences(s.work).folders()
print(json.dumps([str(Path(overrides.get(name, getattr(s, name))).resolve())
                  for name in ('inbox', 'output', 'work')]))
'@
    Push-Location -LiteralPath $directory
    try {
        $json = & $python -c $reader $settings
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify DBLA data folders.' }
        foreach ($path in ($json | ConvertFrom-Json)) { [string]$path }
    } finally {
        Pop-Location
    }
}

function RemoveObsoleteVersions {
    $root = Get-Item -LiteralPath (Join-Path $InstallRoot 'versions')
    for ($ancestor = $root; $ancestor; $ancestor = $ancestor.Parent) {
        if (!(IsPlainPath $ancestor)) { return $false }
    }
    $keep = Get-Item -LiteralPath $KeepVersion
    $keptName = [regex]::Match($keep.Name, $pattern)
    if (!$keep.PSIsContainer -or !(IsPlainPath $keep) -or $keep.Parent.FullName -ne $root.FullName -or
        !$keptName.Success -or $keep.Name.StartsWith('.') -or !(ShortcutPointsTo $keep.FullName)) { return $false }
    $installedVersion = [version]$keptName.Groups[1].Value
    Write-Verbose "Keeping $($keep.FullName)"
    $protectedPaths = $null
    $pending = $false
    foreach ($candidate in Get-ChildItem -LiteralPath $root.FullName -Directory -Force) {
        $candidateName = [regex]::Match($candidate.Name, $pattern)
        if ($candidate.FullName -eq $keep.FullName -or !(IsPlainPath $candidate) -or
            $candidate.Parent.FullName -ne $root.FullName -or !$candidateName.Success) { continue }
        $candidateVersion = $candidateName.Groups[1].Value
        if ([version]$candidateVersion -gt $installedVersion) { continue }
        $marked = $candidate.Name.StartsWith('.retired-')
        try {
            if (!(HasOnlyProgramFiles $candidate.FullName)) {
                Write-Verbose "Keeping $($candidate.Name) because it contains unmanaged files or links."
                continue
            }
            if ($null -eq $protectedPaths) { $protectedPaths = @(GetProtectedPaths $keep.FullName) }
            $pathsToCheck = @($candidate.FullName)
            if ($marked) { $pathsToCheck += (Join-Path $root.FullName $candidate.Name.Substring(9)) }
            $containsData = $false
            foreach ($appPath in $pathsToCheck) {
                foreach ($protected in $protectedPaths) {
                    if ($protected -eq $appPath -or $protected.StartsWith($appPath + '\', [StringComparison]::OrdinalIgnoreCase)) {
                        $containsData = $true
                    }
                }
            }
            if ($containsData -or !(ShortcutPointsTo $keep.FullName)) {
                Write-Verbose "Keeping $($candidate.Name) because it has data or the shortcut changed."
                continue
            }
            if (!$marked) {
                $marker = Join-Path $candidate.FullName 'VERSION'
                if (!(Test-Path -LiteralPath $marker -PathType Leaf) -or
                    !(Test-Path -LiteralPath (Join-Path $candidate.FullName 'tools\install.ps1') -PathType Leaf) -or
                    !(Test-Path -LiteralPath (Join-Path $candidate.FullName 'app\window.py') -PathType Leaf) -or
                    (Get-Content -LiteralPath $marker -Raw).Trim() -ne $candidateVersion) { continue }
                if ($PreviousProcessId -and (Get-Process -Id $PreviousProcessId -ErrorAction SilentlyContinue)) {
                    $pending = $true
                    continue
                }
                $retired = Join-Path $root.FullName ('.retired-' + $candidate.Name)
                [IO.Directory]::Move($candidate.FullName, $retired)
                $candidate = Get-Item -LiteralPath $retired -Force
            }
            if ($candidate.Parent.FullName -ne $root.FullName -or !(IsPlainPath $candidate) -or
                $candidate.FullName -eq $keep.FullName -or !(HasOnlyProgramFiles $candidate.FullName)) { continue }
            Remove-Item -LiteralPath $candidate.FullName -Recurse -Force
        } catch {
            # A running copy or a file being scanned can temporarily hold these files open.
            Write-Verbose $_.Exception.Message
            $pending = $true
        }
    }
    return $pending
}

if (!$Retry) {
    RemoveObsoleteVersions
} else {
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if (!(RemoveObsoleteVersions)) { break }
        Start-Sleep -Seconds 3
    }
}

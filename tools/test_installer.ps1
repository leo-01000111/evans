# Install, update and uninstall Evans the way a user does, on a throwaway
# machine: CI runs it. It replaces the Evans of whoever runs it, so it stops
# anywhere else.
#
#   pwsh tools/test_installer.ps1 -New dist\Evans-Setup-1.0.4.exe [-Old last.exe]
param([Parameter(Mandatory)][string]$New, [string]$Old = "")
$ErrorActionPreference = "Stop"
if (-not $env:CI) { throw "This replaces your own Evans; it runs in CI only." }

$app = Join-Path $env:LOCALAPPDATA "Programs\Evans"
$exe = Join-Path $app "Evans.exe"
$settings = "HKCU:\Software\Evans"

function Invoke-Checked([string]$File, [string[]]$Arguments) {
    $p = Start-Process -FilePath $File -ArgumentList $Arguments -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "$File ended with $($p.ExitCode)" }
}

function Install-Evans([string]$Setup) {
    # What Evans' own updater passes (evans.update.installer_arguments).
    Invoke-Checked $Setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS")
    if (-not (Test-Path $exe)) { throw "$Setup did not put Evans in $app" }
    Invoke-Checked $exe @("--check")
    Write-Output "installed and checked: $Setup"
}

if ($Old) { Install-Evans $Old }
New-Item -Path $settings -Force | Out-Null
Set-ItemProperty -Path $settings -Name "installer-test" -Value "kept"
$stale = Join-Path $app "_internal\left-from-last-time.dll"
Set-Content -Path $(if ($Old) { $stale } else { New-TemporaryFile }) -Value "x"

Install-Evans $New
if (Test-Path $stale) { throw "The update left an old file in _internal" }
$version = (Get-Item $exe).VersionInfo.ProductVersion
if ((Split-Path $New -Leaf) -ne "Evans-Setup-$version.exe") {
    throw "$New installed version $version"
}
$command = (Get-ItemProperty "HKCU:\Software\Classes\Evans.Model\shell\open\command")."(default)"
if ($command -notlike "*$exe*") { throw ".evx files open with: $command" }

Invoke-Checked (Join-Path $app "unins000.exe") @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
# The uninstaller hands over to a copy of itself, which deletes the last files.
for ($i = 0; $i -lt 60 -and (Test-Path $exe); $i++) { Start-Sleep 1 }
if (Test-Path $exe) { throw "Uninstalling left $exe" }
if (Test-Path "HKCU:\Software\Classes\Evans.Model") { throw "Uninstalling left the file type" }
if ((Get-ItemProperty $settings)."installer-test" -ne "kept") { throw "The settings are gone" }
Write-Output "uninstalled; the settings stay"

<#
.SYNOPSIS
    Compila webforensicpage.exe e webforensicpage-gui.exe su Windows 10/11.
.DESCRIPTION
    Crea un ambiente virtuale isolato, installa le dipendenze, compila con
    PyInstaller e deposita gli eseguibili in dist\.
    Richiede Python 3.11+ a 64 bit (python.org o Microsoft Store).
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
#>
param(
    [switch]$IncludeChromium,   # include il Chromium di Playwright nel bundle (+350 MB)
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== Ambiente virtuale ==" -ForegroundColor Cyan
& $Python -m venv .venv-build
$venvPython = Join-Path $root ".venv-build\Scripts\python.exe"

Write-Host "== Dipendenze ==" -ForegroundColor Cyan
& $venvPython -m pip install --upgrade pip wheel
& $venvPython -m pip install -e ".[build]"

if ($IncludeChromium) {
    Write-Host "== Download del Chromium di Playwright nel bundle ==" -ForegroundColor Cyan
    $env:PLAYWRIGHT_BROWSERS_PATH = "0"
    & $venvPython -m playwright install chromium
} else {
    Write-Host "Chromium non incluso: l'exe usera' Edge installato nel sistema" -ForegroundColor Yellow
    Write-Host "(opzione --browser-channel msedge, predefinita su Windows)" -ForegroundColor Yellow
}

Write-Host "== Compilazione ==" -ForegroundColor Cyan
& $venvPython -m PyInstaller packaging\webforensicpage.spec --clean --noconfirm

Write-Host "== Impronte degli eseguibili prodotti ==" -ForegroundColor Cyan
Get-ChildItem dist\*.exe | ForEach-Object {
    $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
    "{0,-22} {1}" -f $_.Name, $hash
}
Write-Host ""
Write-Host "Fatto. Eseguibili in dist\" -ForegroundColor Green
Write-Host "  dist\webforensicpage.exe      (riga di comando)"
Write-Host "  dist\webforensicpage-gui.exe  (doppio clic)"

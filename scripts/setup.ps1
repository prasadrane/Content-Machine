# One-command local setup for Windows PowerShell.
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -NoUI
param([switch]$NoUI)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

# Windows PowerShell 5.1 compatible (no ternary operator).
if (Get-Command py -ErrorAction SilentlyContinue) { $py = "py"; $pyArgs = @("-3") }
else { $py = "python"; $pyArgs = @() }
& $py @pyArgs -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) { Write-Error "Python 3.11+ is required."; exit 1 }

if (-not (Test-Path .venv)) {
    Write-Host "==> Creating .venv"
    & $py @pyArgs -m venv .venv
}
$venvPy = ".venv\Scripts\python.exe"

Write-Host "==> Installing Python dependencies"
& $venvPy -m pip install --quiet --upgrade pip
& $venvPy -m pip install --quiet -r requirements.txt

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "==> Created .env from .env.example. Add at least one free AI key to it."
}

if (-not $NoUI) {
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        Write-Host "==> Building the web UI"
        npm --prefix ui ci --silent
        npm --prefix ui run build --silent
    } else {
        Write-Host "==> npm not found: using the committed ui/dist build."
    }
}

Write-Host ""
& $venvPy -m content_machine doctor
Write-Host ""
Write-Host "Start the app:  $venvPy -m content_machine serve   (then open http://127.0.0.1:8080)"

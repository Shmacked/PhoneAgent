# One setup pass for a Windows PC: Python environment, then the Bluetooth mouse setup.
$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot
Set-Location $Here

Write-Host 'PhoneAgent setup' -ForegroundColor Cyan
Write-Host 'This prepares the Python tools, then the Bluetooth mouse helper.'
Write-Host 'Taking the Bluetooth chip still asks for administrator permission once.'

$venvPy = Join-Path $Here '.venv\Scripts\python.exe'
$uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
if (-not (Test-Path $venvPy)) {
    Write-Host 'Creating .venv and installing packages...'
    if (Test-Path $uv) {
        & $uv venv (Join-Path $Here '.venv')
        & $uv pip install -e $Here --python $venvPy
    } else {
        $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
        if (-not $pyLauncher) { Write-Host 'Need uv or the Windows py launcher' -ForegroundColor Red; exit 1 }
        & py -3 -m venv (Join-Path $Here '.venv')
        & $venvPy -m pip install -e $Here -q
    }
}
if (-not (Test-Path $venvPy)) { Write-Host 'Python environment was not created.' -ForegroundColor Red; exit 1 }
if (Test-Path $uv) {
    & $uv pip install -e $Here --python $venvPy
} else {
    & $venvPy -m pip install -e $Here -q
}
Write-Host 'Python environment is ready.' -ForegroundColor Green

$ux = 'C:\msys64\ucrt64\bin\uxplay.exe'
if (-not (Test-Path $ux) -and -not (Get-Command uxplay -ErrorAction SilentlyContinue)) {
    Write-Host 'UxPlay is not built yet. Run Build UxPlay.bat, then run this setup again.' -ForegroundColor Yellow
} else {
    Write-Host 'UxPlay is present.' -ForegroundColor Green
}

$mouseSetup = Join-Path $Here 'mouse\setup.ps1'
if (-not (Test-Path $mouseSetup)) { Write-Host "Missing $mouseSetup" -ForegroundColor Red; exit 1 }
& powershell -NoProfile -ExecutionPolicy Bypass -File $mouseSetup

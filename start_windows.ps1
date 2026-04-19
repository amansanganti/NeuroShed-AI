$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Check-Admin {
    $currentPrincipal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $currentPrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Check-Admin)) {
    Write-Host "--------------------------------------------------------" -ForegroundColor Yellow
    Write-Host "WARNING: Not running as Administrator." -ForegroundColor Yellow
    Write-Host "NeuroSched AI requires Admin privileges for full control" -ForegroundColor Yellow
    Write-Host "over process priorities and CPU/RAM limits." -ForegroundColor Yellow
    Write-Host "--------------------------------------------------------" -ForegroundColor Yellow
    Write-Host ""
    $resp = Read-Host "Would you like to restart as Administrator? (Y/N)"
    if ($resp -eq "Y" -or $resp -eq "y") {
        Start-Process powershell -Verb runAs -ArgumentList "-File `"$PSCommandPath`""
        exit
    }
}

if (-not $env:PYTHON) { $env:PYTHON = "python" }
if (-not $env:NEUROSCHED_HOST) { $env:NEUROSCHED_HOST = "127.0.0.1" }
if (-not $env:NEUROSCHED_PORT) { $env:NEUROSCHED_PORT = "8000" }

Write-Host "Checking dependencies..." -ForegroundColor Cyan
& $env:PYTHON -m pip install -r requirements.txt --quiet --disable-pip-version-check

Write-Host ""
Write-Host "Starting NeuroSched AI on http://$($env:NEUROSCHED_HOST):$($env:NEUROSCHED_PORT)" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop."
& $env:PYTHON backend.py

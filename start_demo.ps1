# AttendSure Capstone Defense Demo Launcher (Windows Native - No Docker)
# File: D:\AttendSure_V3\start_demo.ps1

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Test-Path (Join-Path $ProjectRoot "backend"))) {
    $ProjectRoot = "D:\AttendSure_V3"
}

$BackendDir = Join-Path $ProjectRoot "backend"
$WebDir = Join-Path $ProjectRoot "web"
$PublicOrigin = "https://attendsure.tailfda8ed.ts.net"
$PublicHealthUrl = "$PublicOrigin/api/v1/health/db/"
$LocalHealthUrl = "http://127.0.0.1:8000/api/v1/health/db/"
$LocalWebUrl = "http://localhost:5173"

# 1. Automatically detect Python virtual environment (venv or .venv)
$VenvPython = Join-Path $BackendDir "venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    $VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
}
if (-not (Test-Path $VenvPython)) {
    Write-Host "[ERROR] Could not find venv or .venv inside $BackendDir." -ForegroundColor Red
    Write-Host "Create one with: python -m venv backend\venv" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  AttendSure Live Defense Demo Launcher (No Docker)" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Python: $VenvPython" -ForegroundColor Gray

# 2. Publish local port 8000 over Tailscale Funnel
Write-Host ""
Write-Host "[1/4] Publishing Django API (port 8000) via Tailscale Funnel..." -ForegroundColor Cyan
$TailscaleCmd = Get-Command tailscale -ErrorAction SilentlyContinue
if (-not $TailscaleCmd) {
    Write-Host "  [WARN] 'tailscale' command not found in PATH. Public mobile bridge skipped." -ForegroundColor Yellow
} else {
    try {
        & tailscale funnel reset | Out-Null
    } catch {
        Write-Host "  [INFO] Funnel reset skipped (no previous funnel active)." -ForegroundColor Gray
    }
    & tailscale funnel --bg 8000
    & tailscale funnel status
}

# 3. Start local Django backend server (0.0.0.0:8000)
Write-Host ""
Write-Host "[2/4] Starting Django Backend Server on 0.0.0.0:8000..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "`$Host.UI.RawUI.WindowTitle = 'AttendSure Django Server (Port 8000)'; Set-Location '$BackendDir'; & '$VenvPython' manage.py runserver 0.0.0.0:8000"
)

# 4. Start React + Vite Desktop/Web Portal (port 5173)
Write-Host "[3/4] Starting AttendSure Desktop/Web Portal on http://localhost:5173..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "`$Host.UI.RawUI.WindowTitle = 'AttendSure Web Portal (Port 5173)'; Set-Location '$WebDir'; npm run dev"
)

# 5. Live health verification helper
function Test-EndpointReady {
    param(
        [string]$Url,
        [int]$MaxAttempts = 10,
        [int]$DelaySeconds = 2
    )
    for ($i = 1; $i -le $MaxAttempts; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
            return @{
                Ok         = ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400)
                StatusCode = [int]$resp.StatusCode
                Body       = [string]$resp.Content
                Error      = $null
            }
        } catch {
            if ($i -lt $MaxAttempts) {
                Start-Sleep -Seconds $DelaySeconds
            } else {
                return @{
                    Ok         = $false
                    StatusCode = 0
                    Body       = ""
                    Error      = $_.Exception.Message
                }
            }
        }
    }
}

Write-Host ""
Write-Host "[4/4] Running live health checks (waiting for servers to start)..." -ForegroundColor Cyan
Start-Sleep -Seconds 3

$LocalDbCheck = Test-EndpointReady -Url $LocalHealthUrl -MaxAttempts 8 -DelaySeconds 2
$WebCheck = Test-EndpointReady -Url $LocalWebUrl -MaxAttempts 8 -DelaySeconds 2
$PublicCheck = Test-EndpointReady -Url $PublicHealthUrl -MaxAttempts 5 -DelaySeconds 2

Write-Host ""
Write-Host "================ LIVE HEALTH CHECK RESULTS ================" -ForegroundColor Cyan

if ($LocalDbCheck.Ok) {
    Write-Host "  [OK] Local API & Database : $LocalHealthUrl (HTTP $($LocalDbCheck.StatusCode))" -ForegroundColor Green
} else {
    Write-Host "  [FAIL] Local API & DB     : $LocalHealthUrl - $($LocalDbCheck.Error)" -ForegroundColor Red
}

if ($WebCheck.Ok) {
    Write-Host "  [OK] Desktop / Web Portal : $LocalWebUrl (HTTP $($WebCheck.StatusCode))" -ForegroundColor Green
} else {
    Write-Host "  [FAIL] Desktop / Web App  : $LocalWebUrl - $($WebCheck.Error)" -ForegroundColor Red
}

if ($PublicCheck.Ok) {
    Write-Host "  [OK] Public Mobile Bridge : $PublicHealthUrl (HTTP $($PublicCheck.StatusCode))" -ForegroundColor Green
} else {
    Write-Host "  [WARN] Public Mobile Link : $PublicHealthUrl - $($PublicCheck.Error)" -ForegroundColor Yellow
    Write-Host "         Ensure Tailscale is signed in and Funnel is enabled on this laptop." -ForegroundColor Yellow
}

Write-Host "===========================================================" -ForegroundColor Cyan
Write-Host "  Desktop App : $LocalWebUrl" -ForegroundColor White
Write-Host "  Mobile API  : $PublicOrigin" -ForegroundColor White
Write-Host ""

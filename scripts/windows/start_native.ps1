# Start Kakapo Studio natively on Windows x64 (no WSL2 required).
# Wraps scripts/windows/native_editor.py for first-time setup and runs the studio with UTF-8 enabled.
#
# Examples (from repository root in PowerShell):
#   powershell -ExecutionPolicy Bypass -File scripts/windows/start_native.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/windows/start_native.ps1 -Port 8771 -JudgePlugin qwen.qwen3-asr
#   powershell -ExecutionPolicy Bypass -File scripts/windows/start_native.ps1 -Setup -Smoke
#   powershell -ExecutionPolicy Bypass -File scripts/windows/start_native.ps1 -NoBrowser
#
# Loads non-comment KEY=VALUE lines from .env in the repo root when present (existing env vars win).
param(
  [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Kakapo-Native-Preview"),
  [string]$Workspace = "",
  [string]$ModelsDir = "",
  [string]$JudgePlugin = "",
  [int]$Port = 8770,
  [switch]$Setup,
  [switch]$Smoke,
  [switch]$NoBrowser,
  [switch]$DryRun
)
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$NativeScript = Join-Path $PSScriptRoot "native_editor.py"
$VenvPython = Join-Path $InstallDir ".venv\Scripts\python.exe"
$PythonVersion = "3.13.18"

# Load optional .env without overwriting variables already set in this session.
$EnvFile = Join-Path $RepoRoot ".env"
if (Test-Path $EnvFile) {
  foreach ($raw in Get-Content $EnvFile -Encoding UTF8) {
    $line = $raw.Trim()
    if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) { continue }
    $idx = $line.IndexOf("=")
    $key = $line.Substring(0, $idx).Trim()
    $val = $line.Substring($idx + 1).Trim().Trim('"').Trim("'")
    if ($key -and -not (Test-Path "Env:$key")) {
      Set-Item -Path "Env:$key" -Value $val
    }
  }
}

# Explicit parameters override .env/environment defaults.
$env:PYTHONUTF8 = "1"
if ($Workspace) { $env:KAKAPO_WORKSPACE = $Workspace }
if ($ModelsDir) { $env:KAKAPO_MODELS = $ModelsDir }
if ($JudgePlugin) { $env:KAKAPO_STEP_JUDGE = $JudgePlugin }
if (-not $env:KAKAPO_WORKSPACE) {
  $env:KAKAPO_WORKSPACE = Join-Path $env:LOCALAPPDATA "Kakapo-Workspace"
}
if ($Port -le 0 -or $Port -gt 65535) {
  throw "Invalid port: $Port. Choose a value between 1 and 65535."
}

function Test-Tool([string]$name, [string]$hint) {
  if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
    Write-Warning "$name was not found on PATH. $hint"
  }
}

# Non-blocking hints for optional platform tools used in PDF import and YouTube export.
Test-Tool "ffmpeg" "Install full FFmpeg for YouTube MP4/burned-in captions: winget install Gyan.FFmpeg"
Test-Tool "ffprobe" "Install full FFmpeg for media probing/YouTube export: winget install Gyan.FFmpeg"
Test-Tool "pdftotext" "Install Poppler to import PDF books (EPUB works without it): winget install oschwartz10612.Poppler"

if (-not (Test-Path $NativeScript)) {
  throw "Could not find $NativeScript"
}

$NeedsSetup = $Setup -or (-not (Test-Path $VenvPython))
if ($NeedsSetup -or $Smoke) {
  if (-not (Get-Command "uv" -ErrorAction SilentlyContinue)) {
    Write-Error "uv is required for native Windows setup. Install it from https://docs.astral.sh/uv/getting-started/installation/ and re-run."
    exit 1
  }
}

if ($DryRun) {
  Write-Output "RepoRoot     : $RepoRoot"
  Write-Output "InstallDir   : $InstallDir"
  Write-Output "Workspace    : $env:KAKAPO_WORKSPACE"
  Write-Output "Port         : $Port"
  Write-Output "NeedsSetup   : $NeedsSetup"
  Write-Output "RunSmoke     : $([bool]$Smoke)"
  if ($env:KAKAPO_MODELS) { Write-Output "KAKAPO_MODELS: $env:KAKAPO_MODELS" }
  if ($env:KAKAPO_STEP_JUDGE) { Write-Output "KAKAPO_STEP_JUDGE: $env:KAKAPO_STEP_JUDGE" }
  Write-Output "Command      : $VenvPython -X utf8 -m kakapo studio --port $Port"
  exit 0
}

Push-Location $RepoRoot
try {
  if ($NeedsSetup) {
    Write-Host "Setting up native Windows editor environment in $InstallDir ..." -ForegroundColor Cyan
    & uv run --no-project --managed-python --python $PythonVersion $NativeScript setup --into $InstallDir
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  }

  if ($Smoke) {
    $Report = Join-Path $InstallDir "smoke.json"
    Write-Host "Running native Windows smoke test ($Report) ..." -ForegroundColor Cyan
    & uv run --no-project --managed-python --python $PythonVersion $NativeScript smoke --into $InstallDir --report $Report
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  }

  New-Item -ItemType Directory -Force -Path $env:KAKAPO_WORKSPACE | Out-Null
  $Url = "http://localhost:$Port"
  Write-Host "Starting Kakapo Studio natively on $Url (workspace: $env:KAKAPO_WORKSPACE)" -ForegroundColor Green
  Write-Host "Press Ctrl+C to stop." -ForegroundColor DarkGray

  if (-not $NoBrowser) {
    # Open browser tab shortly after launch without blocking the server process.
    Start-Job -ScriptBlock {
      param($target)
      Start-Sleep -Seconds 3
      Start-Process $target
    } -ArgumentList $Url | Out-Null
  }

  & $VenvPython -X utf8 -m kakapo studio --port $Port
  exit $LASTEXITCODE
} finally {
  Pop-Location
}

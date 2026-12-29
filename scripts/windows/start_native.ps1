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
  [string]$InstallDir = "",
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
$PythonVersion = "3.13.18"

# Load optional .env without overwriting variables already set in this session.
$EnvFile = Join-Path $RepoRoot ".env"
if (Test-Path $EnvFile) {
  foreach ($raw in Get-Content $EnvFile -Encoding UTF8) {
    $line = $raw.Trim()
    if (-not $line -or $line.StartsWith("#")) { continue }
    if ($line -match '^export\s+(.*)$') { $line = $Matches[1].Trim() }
    if (-not $line.Contains("=")) { continue }
    $idx = $line.IndexOf("=")
    $key = $line.Substring(0, $idx).Trim()
    if ($key -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') { continue }
    $val = $line.Substring($idx + 1).Trim()
    if ($val.Length -ge 2) {
      $first = $val[0]
      $last = $val[$val.Length - 1]
      if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) {
        $val = $val.Substring(1, $val.Length - 2)
      }
    }
    if (-not (Test-Path "Env:$key")) {
      Set-Item -Path "Env:$key" -Value $val
    }
  }
}

# Resolve default paths safely (works even if LOCALAPPDATA is unset).
if (-not $InstallDir) {
  if (-not $env:LOCALAPPDATA) {
    throw "LOCALAPPDATA is not set. Pass -InstallDir explicitly."
  }
  $InstallDir = Join-Path $env:LOCALAPPDATA "Kakapo-Native-Preview"
}
$VenvPython = Join-Path $InstallDir ".venv\Scripts\python.exe"

# Explicit parameters override .env/environment defaults.
$env:PYTHONUTF8 = "1"
if ($Workspace) { $env:KAKAPO_WORKSPACE = $Workspace }
if ($ModelsDir) { $env:KAKAPO_MODELS = $ModelsDir }
if ($JudgePlugin) { $env:KAKAPO_STEP_JUDGE = $JudgePlugin }
if (-not $env:KAKAPO_WORKSPACE) {
  if (-not $env:LOCALAPPDATA) {
    throw "LOCALAPPDATA is not set. Pass -Workspace or set KAKAPO_WORKSPACE explicitly."
  }
  $env:KAKAPO_WORKSPACE = Join-Path $env:LOCALAPPDATA "Kakapo-Workspace"
}

# Honor KAKAPO_PORT from .env / environment when -Port was not passed explicitly.
if (-not $PSBoundParameters.ContainsKey("Port") -and $env:KAKAPO_PORT) {
  $parsedPort = 0
  if (-not [int]::TryParse($env:KAKAPO_PORT.Trim(), [ref]$parsedPort)) {
    throw "Invalid KAKAPO_PORT value: '$env:KAKAPO_PORT'. Expected an integer between 1 and 65535."
  }
  $Port = $parsedPort
}
if ($Port -le 0 -or $Port -gt 65535) {
  throw "Invalid port: $Port. Choose a value between 1 and 65535."
}

function Test-Tool([string]$name, [string]$hint) {
  if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
    Write-Warning "$name was not found on PATH. $hint"
  }
}

if ($env:KAKAPO_PREVIEW_BUILDS -eq "0") {
  Write-Warning "KAKAPO_PREVIEW_BUILDS=0 hides Windows CUDA preview models (VoxCPM2, Director 2B, Qwen3-ASR, ACE-Step 1.5, etc.). Unset it to use your NVIDIA GPU."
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
  if ($env:KAKAPO_PREVIEW_BUILDS) { Write-Output "KAKAPO_PREVIEW_BUILDS: $env:KAKAPO_PREVIEW_BUILDS" }
  Write-Output "Command      : $VenvPython -X utf8 -m kakapo studio --port $Port"
  exit 0
}

$BrowserJob = $null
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
  $HealthUrl = "http://127.0.0.1:$Port/api/health"
  Write-Host "Starting Kakapo Studio natively on $Url (workspace: $env:KAKAPO_WORKSPACE)" -ForegroundColor Green
  Write-Host "Press Ctrl+C to stop." -ForegroundColor DarkGray

  if (-not $NoBrowser) {
    # Poll /api/health before opening the browser so cold starts do not hit ERR_CONNECTION_REFUSED.
    $BrowserJob = Start-Job -ScriptBlock {
      param($health, $target)
      $deadline = (Get-Date).AddSeconds(30)
      while ((Get-Date) -lt $deadline) {
        try {
          $resp = Invoke-WebRequest -Uri $health -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
          if ($resp.StatusCode -eq 200) {
            Start-Process $target
            return
          }
        } catch {
          Start-Sleep -Milliseconds 500
        }
      }
    } -ArgumentList $HealthUrl, $Url
  }

  & $VenvPython -X utf8 -m kakapo studio --port $Port
  exit $LASTEXITCODE
} finally {
  if ($BrowserJob) {
    Stop-Job -Job $BrowserJob -ErrorAction SilentlyContinue
    Remove-Job -Job $BrowserJob -Force -ErrorAction SilentlyContinue
  }
  Pop-Location
}

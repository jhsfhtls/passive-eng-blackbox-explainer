$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
$StateDir = Join-Path $env:USERPROFILE ".peb-explainer"

if (-not (Test-Path $VenvPy)) {
    Write-Host "[bootstrap] Creating .venv at $VenvDir"
    python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "[bootstrap] Installing pinned dependencies in editable mode..."
& $VenvPy -m pip install -e "$RepoRoot[dev]"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (-not (Test-Path $StateDir)) {
    New-Item -ItemType Directory -Path $StateDir -Force | Out-Null
}

Push-Location $RepoRoot
try {
    & $VenvPy -m ruff check .
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $VenvPy -m mypy src tests scripts
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $VenvPy -m pytest
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "[bootstrap] Ready. State isolated at $StateDir"

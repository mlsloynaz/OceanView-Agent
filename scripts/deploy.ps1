# First deploy: .\scripts\deploy.ps1 -Guided
# Later:       .\scripts\deploy.ps1

param(
  [switch]$Guided
)

Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv")) {
  python -m venv .venv
}

.\.venv\Scripts\pip install -q -r requirements-dev.txt

sam build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($Guided) {
  sam deploy --guided
} else {
  if (-not (Test-Path "samconfig.toml")) {
    Write-Host "No samconfig.toml - run: .\scripts\deploy.ps1 -Guided" -ForegroundColor Yellow
    exit 1
  }
  sam deploy
}

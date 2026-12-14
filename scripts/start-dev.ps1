# Start Savomart SiteScout (development profile)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Created .env from .env.example"
}

Write-Host "Building and starting containers..."
docker compose up --build -d

Write-Host ""
Write-Host "Frontend:  http://localhost:5173"
Write-Host "API:       http://localhost:8000/api/"
Write-Host "API docs:  http://localhost:8000/api/docs/"
Write-Host "Health:    http://localhost:8000/health/"
Write-Host ""
Write-Host "Demo login: pick a user on the login screen (password demo1234 if prompted)."
Write-Host "Logs: docker compose logs -f"

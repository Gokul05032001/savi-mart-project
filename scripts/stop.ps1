Set-Location (Split-Path $PSScriptRoot -Parent)
docker compose down
Write-Host "Stopped. Use 'docker compose down -v' to also wipe database/media volumes."

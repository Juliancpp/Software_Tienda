# =============================================================================
# POS Manager V3.0 — Script de actualización segura para Windows (PowerShell)
# =============================================================================
# GARANTÍAS DE SEGURIDAD:
# - NO elimina volúmenes de Docker ni bases de datos.
# - NO sobrescribe archivos .env existentes.
# - NO ejecuta seed_demo_users ni reimporta archivos Excel históricos.
# - Genera un respaldo PostgreSQL antes de aplicar migraciones aditivas.
# =============================================================================

$ErrorActionPreference = "Stop"

$RepoDir = Split-Path -Parent $PSScriptRoot
Set-Location $RepoDir

Write-Host "=== [1/6] Verificando entorno y archivo backend\.env ===" -ForegroundColor Cyan
if (-not (Test-Path "backend\.env")) {
    Write-Error "No se encontró backend\.env. Configura tus variables antes de actualizar."
    exit 1
}

$VenvActivate = $null
if (Test-Path "backend\.venv\Scripts\Activate.ps1") {
    $VenvActivate = "backend\.venv\Scripts\Activate.ps1"
} elseif (Test-Path "backend\.venv312\Scripts\Activate.ps1") {
    $VenvActivate = "backend\.venv312\Scripts\Activate.ps1"
} else {
    Write-Error "No se encontró entorno virtual Python en backend\.venv ni backend\.venv312."
    exit 1
}

Write-Host "=== [2/6] Generando respaldo previo de PostgreSQL ===" -ForegroundColor Cyan
& $VenvActivate
Push-Location backend
python manage.py backup_database
Pop-Location

Write-Host "=== [3/6] Actualizando código desde Git (sin tocar .env) ===" -ForegroundColor Cyan
git pull --ff-only

Write-Host "=== [4/6] Instalando dependencias de Python y aplicando migraciones aditivas ===" -ForegroundColor Cyan
pip install -r backend\requirements.txt
Push-Location backend
python manage.py migrate
Pop-Location

Write-Host "=== [5/6] Compilando frontend (React + Vite) ===" -ForegroundColor Cyan
Push-Location frontend
npm install
npm run build
Pop-Location

Write-Host "=== [6/6] Actualización completada sin pérdida de datos ===" -ForegroundColor Green
Write-Host "Reinicia tus servicios locales (backend y frontend) y verifica con:"
Write-Host "  cd backend; python manage.py check"
Write-Host "  cd backend; python manage.py test tests.test_v3_enterprise"

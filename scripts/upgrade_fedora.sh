#!/usr/bin/env bash
# =============================================================================
# POS Manager V3.0 — Script de actualización segura para Fedora Linux
# =============================================================================
# GARANTÍAS DE SEGURIDAD:
# - NO elimina volúmenes de Docker ni bases de datos.
# - NO sobrescribe archivos .env existentes.
# - NO ejecuta seed_demo_users ni reimporta archivos Excel históricos.
# - Genera un respaldo PostgreSQL antes de aplicar migraciones aditivas.
# =============================================================================

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

echo "=== [1/6] Verificando entorno y archivo .env ==="
if [ ! -f "backend/.env" ]; then
  echo "ERROR: No se encontró backend/.env. Crea tu configuración local antes de actualizar."
  exit 1
fi

VENV_DIR=""
if [ -d "backend/.venv312" ]; then
  VENV_DIR="backend/.venv312"
elif [ -d "backend/.venv" ]; then
  VENV_DIR="backend/.venv"
else
  echo "ERROR: No se encontró entorno virtual Python en backend/.venv312 ni backend/.venv."
  exit 1
fi

echo "=== [2/6] Generando respaldo previo de PostgreSQL ==="
source "$VENV_DIR/bin/activate"
(cd backend && python manage.py backup_database)

echo "=== [3/6] Actualizando código desde Git (sin tocar .env) ==="
git pull --ff-only

echo "=== [4/6] Instalando dependencias de Python y aplicando migraciones aditivas ==="
pip install -r backend/requirements.txt
(cd backend && python manage.py migrate)

echo "=== [5/6] Compilando frontend (React + Vite) ==="
(cd frontend && npm install && npm run build)

echo "=== [6/6] Actualización completada sin pérdida de datos ==="
echo "Reinicia el servicio backend/frontend según tu método de ejecución local."
echo "Verificación recomendada:"
echo "  cd backend && source $VENV_DIR/bin/activate && python manage.py check"
echo "  cd backend && python manage.py test tests.test_v3_enterprise"

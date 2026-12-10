# Guía de Actualización Segura y Recuperación (POS Manager V3.0)

Esta guía cubre la actualización sin pérdida de datos desde V1/V2/V2.1 hacia **POS Manager V3.0** en **Fedora Linux** y **Windows**, así como el procedimiento oficial de respaldos y restauración de PostgreSQL.

## Reglas de seguridad obligatorias
- **Nunca** ejecutes `docker compose down -v` (destruye el volumen de PostgreSQL).
- **Nunca** sobrescribas tu archivo `.env` local.
- **Nunca** ejecutes `seed_demo_users` ni reimportes el Excel piloto sobre una instalación en producción con datos reales.
- **Siempre** genera un respaldo verificado antes de aplicar migraciones.

---

## 1. Actualización rápida mediante scripts incluidos

### Fedora Linux
```bash
chmod +x scripts/upgrade_fedora.sh
./scripts/upgrade_fedora.sh
```

### Windows (PowerShell)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\upgrade_windows.ps1
```

---

## 2. Actualización manual paso a paso

### Fedora Linux
```bash
# 1. Respaldo previo (guardado en backend/backups/, fuera del frontend público)
cd backend
source .venv312/bin/activate   # o .venv/bin/activate
python manage.py backup_database

# 2. Actualizar código fuente (conservando .env)
cd ..
git pull --ff-only

# 3. Verificar dependencias y aplicar migraciones aditivas
cd backend
pip install -r requirements.txt
python manage.py migrate

# 4. Compilar frontend
cd ../frontend
npm install
npm run build

# 5. Verificación funcional
cd ../backend
python manage.py check
python manage.py test tests.test_v3_enterprise
```

### Windows (PowerShell)
```powershell
# 1. Respaldo previo
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py backup_database

# 2. Actualizar código fuente
cd ..
git pull --ff-only

# 3. Dependencias y migraciones aditivas
cd backend
pip install -r requirements.txt
python manage.py migrate

# 4. Compilar frontend
cd ..\frontend
npm install
npm run build

# 5. Verificación funcional
cd ..\backend
python manage.py check
python manage.py test tests.test_v3_enterprise
```

---

## 3. Respaldos automáticos de PostgreSQL (`pg_dump`)

El comando `python manage.py backup_database` utiliza `pg_dump` oficial (vía variable de entorno `PGPASSWORD`, sin exponer contraseñas en logs ni argumentos visibles), almacena archivos `.sql` en `backend/backups/` y aplica automáticamente la política de retención configurada en **Configuración → Inventario, alertas y respaldos** (`backup_retention_days`).

### Programar en Fedora (`cron`)
```bash
crontab -e
# Respaldo diario a las 02:30 (America/Guayaquil)
30 2 * * * cd /ruta/a/Software_TIenda/backend && /ruta/a/Software_TIenda/backend/.venv312/bin/python manage.py backup_database
```

### Programar en Windows (Programador de tareas)
- Programa: `powershell.exe`
- Argumentos: `-NoProfile -Command "cd C:\ruta\Software_TIenda\backend; .\.venv\Scripts\Activate.ps1; python manage.py backup_database"`

### Sincronización programable de alertas inteligentes (opcional)
```bash
python manage.py sync_smart_alerts
```

---

## 4. Procedimiento de restauración ante fallos

1. **Detén** el servidor Django para evitar escrituras concurrentes.
2. **Genera un respaldo de seguridad del estado actual** (si la base aún responde) antes de restaurar:
   ```bash
   python manage.py backup_database
   ```
3. **Restaura el archivo `.sql` deseado** con `psql` (o `docker exec -i <contenedor_postgres> psql ...`):
   ```bash
   # Ejemplo con PostgreSQL en Docker:
   docker exec -i pos_manager_postgres psql -U "$DB_USER" -d "$DB_NAME" < backend/backups/pos_backup_YYYYMMDD_HHMMSS.sql
   ```
4. **Reinicia** el backend y verifica inicio de sesión, caja, inventario y reportes.

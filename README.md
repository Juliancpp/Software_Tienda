# POS Manager V3.0

Sistema web integral de Punto de Venta (POS), inteligencia comercial, finanzas, abastecimiento e inventario multitienda para tiendas y micromercados (USD · zona horaria `America/Guayaquil`).

## Módulos principales (V3.0)
- **Operaciones POS**: Escáner USB de código de barras, promociones, pagos mixtos, ventas suspendidas, devoluciones parciales/totales (reingreso o merma), comprobantes térmicos 58mm/80mm + PDF no fiscal, caja y clientes frecuentes (LOPDP) con puntos.
- **Inteligencia Comercial**: Dashboard personalizable con resumen ejecutivo por reglas, Inteligencia de demanda con validación temporal y pedidos pendientes, clasificación ABC-XYZ, inventario estancado, productos comprados juntos (POS), mapa de calor horario y simulador/optimización de márgenes.
- **Finanzas**: Gastos operativos con proyección de recurrentes, Estado de resultados simplificado con gráfico waterfall, Punto de equilibrio con simulador y Metas comerciales.
- **Abastecimiento e Inventario Avanzado**: Comparador multiproveedor, Órdenes de compra (PDF), recepciones parciales/totales idempotentes, evaluación de proveedores, lotes/caducidad (FEFO), mermas atómicas, conteos físicos con conciliación concurrente y transferencias entre tiendas.
- **Centro de Alertas, Reportes y Continuidad**: Alertas deduplicadas, buscador global `Ctrl+K`, modo claro/oscuro/sistema, exportación PDF/Excel/CSV de 14 reportes y respaldos PostgreSQL (`backup_database`).

Consulta [`docs/UPGRADE_GUIDE.md`](docs/UPGRADE_GUIDE.md) para actualizar instalaciones existentes en Fedora Linux o Windows sin pérdida de datos.

## Stack tecnológico

- **Backend**: Python 3.12+, Django 5.1, Django REST Framework, PostgreSQL 16, `openpyxl`.
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, Recharts.
- **Autenticación**: Sesiones de Django + protección CSRF + control de acceso basado en roles (`superadmin`, `store_admin`, `cashier`).

## Requisitos (Fedora Linux)

```bash
sudo dnf install -y python3 python3-pip python3-devel gcc postgresql-libs nodejs npm docker docker-compose
```

## Instalación y configuración

1. Copiar variables de entorno y ajustar credenciales locales:
   ```bash
   cp .env.example .env
   ```

2. Levantar PostgreSQL con Docker Compose:
   ```bash
   docker compose up -d
   ```

3. Configurar el backend:
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python manage.py makemigrations
   python manage.py migrate
   ```

4. Crear superadministrador inicial:
   ```bash
   python manage.py createsuperuser
   ```
   *(Asegúrate de asignar `role = 'superadmin'` en el admin de Django o mediante `python manage.py shell` si usas `createsuperuser` estándar).*

5. Importar el archivo Excel piloto (simulación primero, luego importación real):
   ```bash
   python manage.py import_excel_pilot "../Plantilla_Inventario_Piloto 2.xlsx" --dry-run
   python manage.py import_excel_pilot "../Plantilla_Inventario_Piloto 2.xlsx"
   ```

6. Ejecutar el backend:
   ```bash
   python manage.py runserver
   ```

7. En otra terminal, instalar y ejecutar el frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Abrir `http://localhost:5173`.

## Comandos de pruebas y diagnóstico

```bash
cd backend
DJANGO_USE_SQLITE=True python manage.py test tests
# O solo la suite V3.0:
DJANGO_USE_SQLITE=True python manage.py test tests.test_v3_enterprise
# Diagnóstico de solo lectura de predicción de demanda:
python manage.py audit_demand_forecast --store T01 --horizon weekly --reference-date 2026-11-30
# Respaldo PostgreSQL seguro:
python manage.py backup_database
```
*(O contra PostgreSQL omitiendo `DJANGO_USE_SQLITE=True`).*

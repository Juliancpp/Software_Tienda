import os
import subprocess
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from audit.models import log_audit
from finance.models import BackupRecord
from stores.models import SystemSettings


class Command(BaseCommand):
    help = (
        "Genera un respaldo seguro de PostgreSQL usando pg_dump fuera de directorios públicos "
        "y aplica la política de retención configurada."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            type=str,
            default=None,
            help="Directorio privado donde guardar el respaldo (.sql). Por defecto backend/backups.",
        )

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if "postgresql" not in db.get("ENGINE", ""):
            raise CommandError(
                "Este comando respalda bases de datos PostgreSQL. Configura PostgreSQL antes de ejecutarlo."
            )

        out_dir = Path(options["output_dir"] or (settings.BASE_DIR / "backups")).resolve()
        # Seguridad: jamás permitir escribir dentro de frontend/
        frontend_dir = (settings.ROOT_DIR / "frontend").resolve()
        if str(out_dir).startswith(str(frontend_dir)):
            raise CommandError("El directorio de respaldos no puede estar dentro de frontend/.")

        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
        filename = f"pos_manager_backup_{stamp}.sql"
        target_path = out_dir / filename

        env = os.environ.copy()
        if db.get("PASSWORD"):
            env["PGPASSWORD"] = str(db["PASSWORD"])

        cmd = [
            "pg_dump",
            "-h",
            str(db.get("HOST") or "localhost"),
            "-p",
            str(db.get("PORT") or "5432"),
            "-U",
            str(db.get("USER") or "postgres"),
            "-F",
            "p",
            "-f",
            str(target_path),
            str(db.get("NAME") or "pos_manager"),
        ]

        try:
            proc = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError as exc:
            BackupRecord.objects.create(
                filename=filename,
                storage_dir=str(out_dir),
                size_bytes=0,
                status=BackupRecord.Status.FAILED,
                notes="pg_dump no está instalado o no se encuentra en PATH.",
            )
            raise CommandError(
                "No se encontró 'pg_dump' en PATH. Instala las herramientas cliente de PostgreSQL o usa docker compose exec."
            ) from exc

        if proc.returncode != 0:
            err_msg = (proc.stderr or "Error desconocido en pg_dump")[:500]
            BackupRecord.objects.create(
                filename=filename,
                storage_dir=str(out_dir),
                size_bytes=0,
                status=BackupRecord.Status.FAILED,
                notes=err_msg,
            )
            raise CommandError(f"El respaldo falló: {err_msg}")

        size_bytes = target_path.stat().st_size if target_path.exists() else 0
        rec = BackupRecord.objects.create(
            filename=filename,
            storage_dir=str(out_dir),
            size_bytes=size_bytes,
            status=BackupRecord.Status.SUCCESS,
            notes="Respaldo generado correctamente con pg_dump.",
        )

        # Política de retención configurable
        retention_days = SystemSettings.get_solo().backup_retention_days
        cutoff = timezone.now() - timedelta(days=retention_days)
        removed = 0
        for old_file in out_dir.glob("pos_manager_backup_*.sql"):
            mtime = timezone.datetime.fromtimestamp(
                old_file.stat().st_mtime, tz=timezone.get_current_timezone()
            )
            if mtime < cutoff:
                old_file.unlink(missing_ok=True)
                removed += 1

        log_audit(
            action="backup",
            entity_type="BackupRecord",
            entity_id=str(rec.id),
            description=f"Respaldo generado: {filename} ({size_bytes} bytes). Eliminados por retención: {removed}.",
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Respaldo completado: {target_path} ({size_bytes} bytes). Retención ({retention_days}d): {removed} archivo(s) antiguos eliminados."
            )
        )

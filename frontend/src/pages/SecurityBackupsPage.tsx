import React, { useCallback, useEffect, useState } from "react";
import { Database, HardDriveDownload, RefreshCw, ShieldAlert, Terminal } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, EmptyState, Skeleton } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { apiFetch } from "@/lib/api";
import { formatDateTimeEC } from "@/lib/format";

interface BackupItem {
  id: number;
  filename: string;
  storage_dir: string;
  size_bytes: number;
  status: string;
  status_display: string;
  notes: string;
  created_by: string;
  created_at: string;
}

interface BackupPayload {
  retention_days: number;
  commands: {
    linux: string;
    windows: string;
  };
  items: BackupItem[];
}

function formatBytes(bytes: number): string {
  if (!bytes) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function SecurityBackupsPage() {
  const { toast } = useToast();
  const [data, setData] = useState<BackupPayload | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<BackupPayload>("/finance/backups/");
      setData(res);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando historial de respaldos", "error");
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Seguridad y respaldos</h1>
          <p className="text-sm text-slate-500">
            Respaldos PostgreSQL protegidos fuera del frontend, retención configurable y auditoría.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link to="/reports">
            <Button variant="outline" size="sm">
              Ver bitácora de auditoría
            </Button>
          </Link>
          <Button variant="outline" size="sm" onClick={loadData}>
            <RefreshCw className="h-4 w-4" /> Actualizar
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="p-4">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <Database className="h-4 w-4 text-brand-600" /> Política de retención
          </div>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {data ? `${data.retention_days} días` : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Configurable en Configuración → Respaldos.
          </p>
        </Card>
        <Card className="p-4">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <HardDriveDownload className="h-4 w-4 text-emerald-600" /> Último respaldo registrado
          </div>
          <p className="mt-1 text-base font-bold text-slate-900">
            {data?.items[0] ? formatDateTimeEC(data.items[0].created_at) : "Ninguno registrado"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {data?.items[0] ? formatBytes(data.items[0].size_bytes) : "Ejecuta el comando seguro en el servidor"}
          </p>
        </Card>
        <Card className="border-amber-200 bg-amber-50/50 p-4">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-800">
            <ShieldAlert className="h-4 w-4" /> Política de seguridad
          </div>
          <p className="mt-1 text-xs text-amber-900">
            Por seguridad, la interfaz web nunca ejecuta comandos arbitrarios de shell ni permite
            restauraciones destructivas sin respaldo previo y confirmación manual en el servidor.
          </p>
        </Card>
      </div>

      {data && (
        <Card className="p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Terminal className="h-4 w-4 text-brand-600" /> Comandos oficiales de respaldo (pg_dump)
          </div>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div>
              <p className="mb-1 text-xs font-medium text-slate-600">Fedora Linux / cron</p>
              <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
                {data.commands.linux}
              </pre>
            </div>
            <div>
              <p className="mb-1 text-xs font-medium text-slate-600">
                Windows PowerShell / Programador de tareas
              </p>
              <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
                {data.commands.windows}
              </pre>
            </div>
          </div>
          <p className="text-xs text-slate-500">
            Los archivos se guardan en un directorio privado protegido (`backend/backups/`) y no
            almacenan contraseñas en bitácoras. Consulta `docs/UPGRADE_GUIDE.md` para el
            procedimiento completo de restauración con respaldo previo obligatorio.
          </p>
        </Card>
      )}

      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">
          Historial de respaldos PostgreSQL
        </div>
        {loading ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : !data || data.items.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={Database}
              title="Aún no hay respaldos registrados"
              description="Ejecuta `python manage.py backup_database` para generar el primer respaldo verificado de PostgreSQL."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Fecha</th>
                  <th className="px-4 py-2.5 font-medium">Archivo</th>
                  <th className="px-4 py-2.5 font-medium">Tamaño</th>
                  <th className="px-4 py-2.5 font-medium">Estado</th>
                  <th className="px-4 py-2.5 font-medium">Ejecutado por</th>
                  <th className="px-4 py-2.5 font-medium">Notas</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 text-xs">{formatDateTimeEC(r.created_at)}</td>
                    <td className="px-4 py-2.5 font-mono text-xs">{r.filename}</td>
                    <td className="px-4 py-2.5 text-xs">{formatBytes(r.size_bytes)}</td>
                    <td className="px-4 py-2.5">
                      <Badge variant={r.status === "success" ? "success" : "danger"}>
                        {r.status_display}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-xs">{r.created_by}</td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">{r.notes || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

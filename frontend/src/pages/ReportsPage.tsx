import React, { useCallback, useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText, Table } from "lucide-react";
import { Badge, Button, Card, Skeleton } from "@/components/ui/Primitives";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch, getExportUrl } from "@/lib/api";
import { formatDateTimeEC } from "@/lib/format";

interface AuditEntry {
  id: number;
  username: string;
  store_code: string;
  action_display: string;
  entity_type: string;
  description: string;
  created_at: string;
}

const REPORT_CATALOG = [
  {
    id: "income_statement",
    title: "Estado de resultados",
    description: "Ingresos netos, COGS, ganancia bruta, gastos operativos y ganancia operativa.",
    category: "Finanzas",
  },
  {
    id: "break_even",
    title: "Punto de equilibrio",
    description: "Costos fijos, margen de contribución y escenarios de cumplimiento.",
    category: "Finanzas",
  },
  {
    id: "expenses",
    title: "Gastos operativos",
    description: "Detalle de gastos fijos, variables, pagados y pendientes por categoría.",
    category: "Finanzas",
  },
  {
    id: "sales",
    title: "Ventas y rentabilidad",
    description: "Tickets POS y registros históricos con métodos de pago y descuentos.",
    category: "Comercial",
  },
  {
    id: "demand",
    title: "Inteligencia de demanda",
    description: "Predicciones, días de cobertura, compra recomendada e inversión.",
    category: "Inteligencia",
  },
  {
    id: "abc",
    title: "Clasificación ABC-XYZ",
    description: "Participación acumulada Pareto, coeficiente de variación y recomendaciones.",
    category: "Inteligencia",
  },
  {
    id: "stagnant",
    title: "Inventario estancado",
    description: "Productos sin rotación reciente y capital inmovilizado.",
    category: "Inteligencia",
  },
  {
    id: "purchases",
    title: "Órdenes de compra",
    description: "Historial de órdenes emitidas, recibidas y pendientes con proveedores.",
    category: "Abastecimiento",
  },
  {
    id: "suppliers",
    title: "Evaluación de proveedores",
    description: "Cumplimiento histórico, entregas puntuales y retraso promedio.",
    category: "Abastecimiento",
  },
  {
    id: "shrinkage",
    title: "Mermas y pérdidas",
    description: "Pérdidas por caducidad, daño o rotura con su impacto económico.",
    category: "Inventario",
  },
  {
    id: "expiry",
    title: "Lotes y caducidad",
    description: "Lotes activos, fechas de vencimiento y valor económico en riesgo.",
    category: "Inventario",
  },
  {
    id: "transfers",
    title: "Transferencias entre tiendas",
    description: "Movimientos entre sucursales, estado en tránsito y recepciones.",
    category: "Inventario",
  },
  {
    id: "customers",
    title: "Clientes frecuentes",
    description: "Listado de clientes registrados y saldo de puntos (LOPDP).",
    category: "Comercial",
  },
  {
    id: "cash_sessions",
    title: "Cierres de caja",
    description: "Arqueos, efectivo esperado vs contado y diferencias por turno.",
    category: "Operaciones",
  },
];

export function ReportsPage() {
  const { selectedStoreId } = useAuth();
  const [preset, setPreset] = useState("auto");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const q = selectedStoreId ? `?store_id=${selectedStoreId}` : "";
      const res = await apiFetch<{ results: AuditEntry[] }>(`/audit/logs/${q}`);
      setLogs(res.results || []);
    } finally {
      setLoading(false);
    }
  }, [selectedStoreId]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  const buildReportUrl = (reportType: string, exportFormat: "pdf" | "xlsx" | "csv") => {
    const params = new URLSearchParams();
    params.set("report_type", reportType);
    params.set("export_format", exportFormat);
    params.set("preset", preset);
    if (selectedStoreId) params.set("store_id", selectedStoreId);
    if (preset === "custom" && dateFrom && dateTo) {
      params.set("date_from", dateFrom);
      params.set("date_to", dateTo);
    }
    return getExportUrl(`/analytics/reports/export/?${params.toString()}`);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Centro de reportes y auditoría</h1>
          <p className="text-sm text-slate-500">
            Exportación ejecutiva en PDF, Excel (.xlsx) y CSV utilizando los filtros de tienda y
            período activos.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={preset}
            onChange={(e) => setPreset(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700"
          >
            <option value="auto">Último período con datos</option>
            <option value="today">Hoy</option>
            <option value="last_7_days">Últimos 7 días</option>
            <option value="last_30_days">Últimos 30 días</option>
            <option value="current_month">Mes actual</option>
            <option value="previous_month">Mes anterior</option>
            <option value="custom">Rango personalizado</option>
          </select>
          {preset === "custom" && (
            <>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              />
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              />
            </>
          )}
        </div>
      </div>

      {/* Exportaciones rápidas heredadas (Ventas / Inventario Excel completo) */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Card className="flex items-center justify-between p-4">
          <div className="flex items-center gap-3">
            <FileSpreadsheet className="h-5 w-5 text-emerald-600" />
            <div>
              <p className="text-sm font-semibold text-slate-900">
                Exportación completa de ventas (.xlsx)
              </p>
              <p className="text-xs text-slate-500">Todas las líneas de venta con costos y márgenes</p>
            </div>
          </div>
          <a href={getExportUrl(`/sales/export/?store_id=${selectedStoreId || "all"}`)}>
            <Button variant="outline" size="sm">
              <Download className="h-4 w-4" /> Excel
            </Button>
          </a>
        </Card>
        <Card className="flex items-center justify-between p-4">
          <div className="flex items-center gap-3">
            <FileSpreadsheet className="h-5 w-5 text-emerald-600" />
            <div>
              <p className="text-sm font-semibold text-slate-900">
                Exportación completa de inventario (.xlsx)
              </p>
              <p className="text-xs text-slate-500">Stock actual, mínimos y valorización por tienda</p>
            </div>
          </div>
          <a href={getExportUrl(`/inventory/export/?store_id=${selectedStoreId || "all"}`)}>
            <Button variant="outline" size="sm">
              <Download className="h-4 w-4" /> Excel
            </Button>
          </a>
        </Card>
      </div>

      {/* Catálogo de 14 reportes profesionales PDF / Excel / CSV */}
      <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3">
        {REPORT_CATALOG.map((r) => (
          <Card key={r.id} className="flex flex-col justify-between p-4">
            <div>
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-900">{r.title}</h3>
                <Badge variant="neutral">{r.category}</Badge>
              </div>
              <p className="mt-1 text-xs text-slate-500">{r.description}</p>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
              <a href={buildReportUrl(r.id, "pdf")}>
                <Button size="sm" variant="outline">
                  <FileText className="h-3.5 w-3.5 text-red-600" /> PDF
                </Button>
              </a>
              <a href={buildReportUrl(r.id, "xlsx")}>
                <Button size="sm" variant="outline">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" /> Excel
                </Button>
              </a>
              <a href={buildReportUrl(r.id, "csv")}>
                <Button size="sm" variant="ghost">
                  <Table className="h-3.5 w-3.5 text-slate-600" /> CSV
                </Button>
              </a>
            </div>
          </Card>
        ))}
      </div>

      {/* Bitácora de auditoría */}
      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h3 className="text-sm font-semibold text-slate-900">Bitácora de auditoría</h3>
          <p className="text-xs text-slate-500">
            Trazabilidad de precios, inventario, compras, mermas, gastos, devoluciones y respaldos.
          </p>
        </div>
        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-9" />
            ))}
          </div>
        ) : (
          <div className="divide-y divide-slate-100 text-sm">
            {logs.map((l) => (
              <div
                key={l.id}
                className="flex flex-wrap items-center justify-between gap-2 px-5 py-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <Badge variant="neutral">{l.action_display}</Badge>
                    <span className="font-medium text-slate-800">{l.description}</span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-400">
                    {l.username} {l.store_code ? `· ${l.store_code}` : ""} ·{" "}
                    {formatDateTimeEC(l.created_at)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

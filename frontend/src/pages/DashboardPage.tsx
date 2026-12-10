import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  Info,
  Minus,
  SlidersHorizontal,
  Sparkles,
  Target,
} from "lucide-react";
import { Badge, Button, Card, EmptyState, Modal, Skeleton } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import { formatDateEC, formatUSD } from "@/lib/format";
import { RecommendationStatus, TrendDirection } from "@/types/demand";

interface UpcomingStockout {
  store_id: number;
  store_code: string;
  product_id: number;
  sku: string;
  name: string;
  current_stock: string;
  days_of_coverage: string | null;
  estimated_stockout_date: string | null;
  recommended_purchase_qty: string | null;
  recommendation_status: RecommendationStatus;
  recommendation_label: string;
}

interface DashboardIntelligence {
  reference_date: string;
  latest_data_date: string | null;
  is_stale: boolean;
  freshness_warning: string | null;
  horizon: string;
  horizon_label: string;
  products_needing_attention: number;
  products_at_stockout_risk: number;
  products_with_excess_inventory: number;
  recommended_investment: string;
  projected_revenue: string;
  projected_gross_profit: string;
  unrealized_revenue: string;
  commercial_trend_direction: TrendDirection;
  commercial_trend_pct: string | null;
  upcoming_stockouts: UpcomingStockout[];
}

interface DashboardData {
  date_from: string;
  date_to: string;
  kpis: {
    revenue: string;
    cogs: string;
    gross_profit: string;
    gross_margin_pct: string | null;
    units_sold: string;
    real_transactions_count: number;
    historical_records_count: number;
    average_ticket: string | null;
    active_products_count: number;
    available_products_count: number;
    out_of_stock_count: number;
    low_stock_count: number;
    inventory_value: string;
    cash_differences_total: string;
  };
  charts: {
    daily_series: {
      date: string;
      revenue: number;
      cogs: number;
      gross_profit: number;
      purchases: number;
    }[];
    weekly_series: { week: string; revenue: number }[];
    sales_by_category: { category: string; revenue: number; units: number }[];
    top_products: { sku: string; name: string; units: number; revenue: number; gross_profit: number }[];
    bottom_products: { sku: string; name: string; units: number; revenue: number }[];
    most_profitable_products: { sku: string; name: string; gross_profit: number }[];
    store_comparison: { store_code: string; store_name: string; revenue: number; transactions: number }[];
    payment_methods: { method: string; label: string; total: number; count: number }[];
  };
  intelligence?: DashboardIntelligence;
  executive_summary?: {
    what_happened: string;
    what_is_happening: string;
    what_could_happen: string;
    recommended_actions: string[];
  };
  goals?: {
    id: number;
    store_code: string;
    period_type_display: string;
    metric_display: string;
    target_value: string;
    current_value: string;
    achievement_pct: string;
    remaining_value: string;
  }[];
}

const KPI_CONFIG_KEYS = [
  { key: "revenue", label: "Ingresos realizados" },
  { key: "gross_profit", label: "Ganancia bruta real" },
  { key: "gross_margin_pct", label: "Margen bruto real" },
  { key: "units_sold", label: "Unidades vendidas" },
  { key: "available_products", label: "Productos disponibles" },
  { key: "out_of_stock", label: "Productos agotados" },
  { key: "inventory_value", label: "Valor del inventario" },
  { key: "cash_differences", label: "Diferencias de caja" },
];

const CHART_CONFIG_KEYS = [
  { key: "executive_summary", label: "Resumen ejecutivo" },
  { key: "goals", label: "Metas comerciales" },
  { key: "intelligence", label: "Inteligencia comercial y proyección" },
  { key: "charts_grid", label: "Gráficos de evolución y comparación" },
  { key: "rankings", label: "Rankings de productos" },
];

export function DashboardPage() {
  const { selectedStoreId, user, refreshMe } = useAuth();
  const { toast } = useToast();
  const [preset, setPreset] = useState<string>(
    () => (user?.ui_preferences?.dashboard_default_preset as string) || "auto"
  );
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [customizeOpen, setCustomizeOpen] = useState(false);
  const [hiddenKpis, setHiddenKpis] = useState<string[]>(
    () => (user?.ui_preferences?.dashboard_hidden_kpis as string[]) || []
  );
  const [hiddenCharts, setHiddenCharts] = useState<string[]>(
    () => (user?.ui_preferences?.dashboard_hidden_charts as string[]) || []
  );
  const [savingPrefs, setSavingPrefs] = useState(false);

  const saveDashboardPrefs = async (
    nextKpis: string[],
    nextCharts: string[],
    nextPreset: string
  ) => {
    setSavingPrefs(true);
    try {
      await apiFetch("/auth/preferences/", {
        method: "PATCH",
        body: JSON.stringify({
          dashboard_hidden_kpis: nextKpis,
          dashboard_hidden_charts: nextCharts,
          dashboard_default_preset: nextPreset,
        }),
      });
      setHiddenKpis(nextKpis);
      setHiddenCharts(nextCharts);
      await refreshMe();
      toast("Preferencias del dashboard guardadas");
      setCustomizeOpen(false);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error guardando preferencias", "error");
    } finally {
      setSavingPrefs(false);
    }
  };

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (selectedStoreId) params.set("store_id", selectedStoreId);
      params.set("preset", preset);
      if (preset === "custom" && dateFrom && dateTo) {
        params.set("date_from", dateFrom);
        params.set("date_to", dateTo);
      }
      const res = await apiFetch<DashboardData>(
        `/analytics/dashboard/?${params.toString()}`
      );
      setData(res);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando analítica", "error");
    } finally {
      setLoading(false);
    }
  }, [selectedStoreId, preset, dateFrom, dateTo, toast]);

  useEffect(() => {
    if (preset === "custom" && (!dateFrom || !dateTo)) return;
    loadDashboard();
  }, [loadDashboard, preset, dateFrom, dateTo]);

  const intel = data?.intelligence;

  const renderTrendLabel = (dir: TrendDirection, pct: string | null) => {
    if (dir === "up") {
      return (
        <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold tabular-nums">
          <ArrowUpRight className="h-4 w-4" />
          Creciente {pct !== null ? `(+${pct}%)` : ""}
        </span>
      );
    }
    if (dir === "down") {
      return (
        <span className="inline-flex items-center gap-1 text-red-600 font-semibold tabular-nums">
          <ArrowDownRight className="h-4 w-4" />
          Decreciente {pct !== null ? `(${pct}%)` : ""}
        </span>
      );
    }
    if (dir === "stable") {
      return (
        <span className="inline-flex items-center gap-1 text-slate-700 font-semibold tabular-nums">
          <Minus className="h-4 w-4" />
          Estable {pct !== null ? `(${pct}%)` : ""}
        </span>
      );
    }
    return <span className="text-slate-400 font-medium">Sin tendencia clara</span>;
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Dashboard comercial
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            {data
              ? `Datos reales del período: ${data.date_from} al ${data.date_to}`
              : "Indicadores reales en USD"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={preset}
            onChange={(e) => setPreset(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 shadow-sm focus:border-emerald-500 focus:outline-none"
          >
            <option value="auto">Último período con ventas</option>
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
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              />
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              />
            </>
          )}
          <Button variant="outline" size="sm" onClick={() => setCustomizeOpen(true)}>
            <SlidersHorizontal className="h-3.5 w-3.5" /> Personalizar
          </Button>
        </div>
      </div>

      {loading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-24" />
            ))}
          </div>
          <Skeleton className="h-44" />
        </div>
      ) : !data ? (
        <EmptyState
          icon={BarChart3}
          title="Sin datos disponibles"
          description="No se pudieron cargar los indicadores del período seleccionado."
        />
      ) : (
        <>
          {/* Resumen ejecutivo determinista por reglas (V3.0) */}
          {data.executive_summary && !hiddenCharts.includes("executive_summary") && (
            <Card className="p-4 border-slate-200 bg-slate-50/60">
              <div className="mb-2.5 flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Resumen ejecutivo (basado en datos reales)
                </h2>
                <Badge variant="info">Automático</Badge>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3 text-xs text-slate-700">
                <div className="rounded-lg border border-slate-200/80 bg-white p-3">
                  <p className="font-semibold text-slate-900">Qué ocurrió</p>
                  <p className="mt-1">{data.executive_summary.what_happened}</p>
                </div>
                <div className="rounded-lg border border-slate-200/80 bg-white p-3">
                  <p className="font-semibold text-slate-900">Qué está ocurriendo</p>
                  <p className="mt-1">{data.executive_summary.what_is_happening}</p>
                </div>
                <div className="rounded-lg border border-slate-200/80 bg-white p-3">
                  <p className="font-semibold text-slate-900">Qué podría ocurrir</p>
                  <p className="mt-1">{data.executive_summary.what_could_happen}</p>
                </div>
              </div>
              {data.executive_summary.recommended_actions.length > 0 && (
                <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-700">
                  <span className="font-semibold text-slate-900">Conviene revisar:</span>
                  {data.executive_summary.recommended_actions.map((act, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 border border-slate-200"
                    >
                      <CheckCircle2 className="h-3 w-3 text-emerald-600 shrink-0" />
                      {act}
                    </span>
                  ))}
                </div>
              )}
            </Card>
          )}

          {/* KPIs REALES (strictly historical/POS) */}
          <div>
            <div className="flex items-center justify-between mb-2.5">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Resultados reales registrados
              </h2>
              <Badge variant="neutral">Ventas efectuadas</Badge>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
              {[
                {
                  key: "revenue",
                  label: "Ingresos realizados",
                  value: formatUSD(data.kpis.revenue),
                  sub: `${data.kpis.real_transactions_count} tickets POS · ${data.kpis.historical_records_count} reg. hist.`,
                },
                {
                  key: "gross_profit",
                  label: "Ganancia bruta real",
                  value: formatUSD(data.kpis.gross_profit),
                  sub: `Costo vendido: ${formatUSD(data.kpis.cogs)}`,
                  accent: true,
                },
                {
                  key: "gross_margin_pct",
                  label: "Margen bruto real",
                  value:
                    data.kpis.gross_margin_pct !== null
                      ? `${data.kpis.gross_margin_pct}%`
                      : "No disponible",
                  sub: "Ganancia bruta / Ingresos",
                },
                {
                  key: "units_sold",
                  label: "Unidades vendidas",
                  value: data.kpis.units_sold,
                  sub:
                    data.kpis.average_ticket !== null
                      ? `Ticket prom. POS: ${formatUSD(data.kpis.average_ticket)}`
                      : "Ticket prom.: No disponible",
                },
                {
                  key: "available_products",
                  label: "Productos disponibles",
                  value: String(data.kpis.available_products_count),
                  sub: `${data.kpis.active_products_count} activos en catálogo`,
                },
                {
                  key: "out_of_stock",
                  label: "Productos agotados",
                  value: String(data.kpis.out_of_stock_count),
                  sub: `${data.kpis.low_stock_count} con stock bajo`,
                },
                {
                  key: "inventory_value",
                  label: "Valor del inventario",
                  value: formatUSD(data.kpis.inventory_value),
                  sub: "Calculado a costo vigente",
                },
                {
                  key: "cash_differences",
                  label: "Diferencias de caja",
                  value: formatUSD(data.kpis.cash_differences_total),
                  sub: "Arqueos cerrados del período",
                },
              ]
                .filter((k) => !hiddenKpis.includes(k.key))
                .map((k) => (
                  <Card key={k.label} className="p-4 hover:shadow-sm">
                    <p className="text-xs font-medium text-slate-500">{k.label}</p>
                    <p
                      className={`mt-1 text-xl font-semibold tabular-nums ${
                        k.accent ? "text-emerald-700" : "text-slate-900"
                      }`}
                    >
                      {k.value}
                    </p>
                    <p className="mt-1 text-[11px] text-slate-400">{k.sub}</p>
                  </Card>
                ))}
            </div>
          </div>

          {/* Metas comerciales activas (V3.0) */}
          {data.goals && data.goals.length > 0 && !hiddenCharts.includes("goals") && (
            <Card className="p-4">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Target className="h-4 w-4 text-brand-600" />
                  <h2 className="text-sm font-semibold text-slate-900">Metas comerciales activas</h2>
                </div>
                <Link to="/finance" className="text-xs font-medium text-emerald-700 hover:underline">
                  Gestionar metas →
                </Link>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {data.goals.slice(0, 3).map((g) => {
                  const pct = Math.min(100, parseFloat(g.achievement_pct || "0"));
                  return (
                    <div key={g.id} className="rounded-lg border border-slate-200 p-3">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-slate-800">
                          {g.store_code} · {g.metric_display}
                        </span>
                        <Badge variant={pct >= 100 ? "success" : "info"}>
                          {g.achievement_pct}%
                        </Badge>
                      </div>
                      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-emerald-600"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <p className="mt-1.5 text-[11px] text-slate-500">
                        Actual: {g.current_value} / Meta: {g.target_value} ({g.period_type_display})
                      </p>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}

          {/* Sección compacta de INTELIGENCIA COMERCIAL (Proyecciones separadas de datos reales) */}
          {intel && !hiddenCharts.includes("intelligence") && (
            <Card className="p-5 border-emerald-200/80 bg-gradient-to-br from-white via-white to-emerald-50/30">
              <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-slate-100">
                <div className="flex items-start gap-2.5">
                  <div className="rounded-lg bg-emerald-100/80 p-2 text-emerald-700">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-slate-900">
                        Inteligencia comercial y proyección
                      </h2>
                      <Badge variant="info">
                        Proyección {intel.horizon_label} · Ref. {intel.reference_date}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Estimación estadística separada de los ingresos ya realizados.
                    </p>
                  </div>
                </div>

                <Link
                  to="/demand"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 transition-colors"
                >
                  Abrir Inteligencia de demanda
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {intel.is_stale && intel.freshness_warning && (
                <div className="mt-3 flex items-center gap-2 rounded-lg bg-amber-50 border border-amber-200/80 px-3 py-2 text-xs text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                  <span>{intel.freshness_warning}</span>
                </div>
              )}

              <div className="mt-4 grid grid-cols-1 lg:grid-cols-12 gap-4">
                <div className="lg:col-span-7 grid grid-cols-2 gap-3">
                  <div className="rounded-xl border border-slate-200/80 bg-white p-3.5">
                    <p className="text-[11px] font-medium text-slate-500">
                      Productos que requieren atención
                    </p>
                    <p className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">
                      {intel.products_needing_attention}
                    </p>
                    <p className="mt-0.5 text-[11px] text-red-600 font-medium">
                      {intel.products_at_stockout_risk} en riesgo urgente de agotamiento
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-white p-3.5">
                    <p className="text-[11px] font-medium text-slate-500">
                      Inversión recomendada
                    </p>
                    <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
                      {formatUSD(intel.recommended_investment)}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Reposición sugerida (costo)
                    </p>
                  </div>

                  <div className="rounded-xl border border-emerald-200/70 bg-white p-3.5">
                    <p className="text-[11px] font-medium text-emerald-700">
                      Ganancia bruta prevista
                    </p>
                    <p className="mt-1 text-xl font-semibold text-emerald-700 tabular-nums">
                      {formatUSD(intel.projected_gross_profit)}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Ingresos proy.: {formatUSD(intel.projected_revenue)}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200/80 bg-white p-3.5">
                    <p className="text-[11px] font-medium text-slate-500">
                      Tendencia comercial
                    </p>
                    <div className="mt-1.5 text-sm">
                      {renderTrendLabel(
                        intel.commercial_trend_direction,
                        intel.commercial_trend_pct
                      )}
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">
                      Comparativa de unidades recientes
                    </p>
                  </div>
                </div>

                {/* Lista compacta de próximos agotamientos */}
                <div className="lg:col-span-5 rounded-xl border border-slate-200/80 bg-white p-3.5 flex flex-col">
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-xs font-semibold text-slate-800">
                      Próximos agotamientos y alertas
                    </h3>
                    <Link
                      to="/demand"
                      className="text-[11px] font-medium text-emerald-700 hover:underline"
                    >
                      Ver todos
                    </Link>
                  </div>

                  {intel.upcoming_stockouts.length === 0 ? (
                    <div className="flex-1 flex items-center justify-center text-xs text-slate-400 py-4 text-center">
                      Sin alertas urgentes de agotamiento para el horizonte actual.
                    </div>
                  ) : (
                    <div className="divide-y divide-slate-100 text-xs">
                      {intel.upcoming_stockouts.map((u) => (
                        <div
                          key={`${u.store_id}-${u.product_id}`}
                          className="flex items-center justify-between py-2 gap-2"
                        >
                          <div className="min-w-0">
                            <p className="font-medium text-slate-900 truncate">
                              {u.name}
                            </p>
                            <p className="text-[10px] text-slate-400">
                              {u.store_code} · Stock: {u.current_stock} ·{" "}
                              {u.days_of_coverage !== null
                                ? `${u.days_of_coverage} d cob.`
                                : "Sin cobertura"}
                              {u.estimated_stockout_date
                                ? ` · Agota ~${formatDateEC(u.estimated_stockout_date)}`
                                : ""}
                            </p>
                          </div>
                          <div className="text-right shrink-0">
                            <Badge
                              variant={
                                u.recommendation_status === "urgent_purchase"
                                  ? "danger"
                                  : "warning"
                              }
                            >
                              Pedir +{u.recommended_purchase_qty ?? "0"}
                            </Badge>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </Card>
          )}

          {/* Nota metodológica */}
          <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
            <Info className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
            <span>
              Las ventas del POS conservan el costo unitario exacto del momento de la venta.
              En registros históricos del Excel con venta por unidad sobre cajas (ej. huevos),
              el costo unitario corresponde a la proporción estimada por unidad.
            </span>
          </div>

          {/* Gráficos principales */}
          {!hiddenCharts.includes("charts_grid") && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Evolución de ventas durante el período
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Tendencia diaria de ingresos reales y ganancia bruta.
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.charts.daily_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "8px",
                        border: "1px solid #e2e8f0",
                        fontSize: "12px",
                      }}
                      formatter={(v: number) => formatUSD(v)}
                    />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="revenue"
                      name="Ingresos ($)"
                      stroke="#0f172a"
                      strokeWidth={2}
                      dot={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="gross_profit"
                      name="Ganancia bruta ($)"
                      stroke="#10b981"
                      strokeWidth={2}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Evolución semanal de ingresos
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Ingresos reales agrupados por semana calendario.
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.weekly_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="week" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v: number) => formatUSD(v)} />
                    <Bar
                      dataKey="revenue"
                      name="Ingresos semanales ($)"
                      fill="#10b981"
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Ingresos frente a costos
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Comparación diaria entre ventas netas y costo de lo vendido.
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.daily_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v: number) => formatUSD(v)} />
                    <Legend />
                    <Bar dataKey="revenue" name="Ingresos ($)" fill="#0f172a" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="cogs" name="Costos ($)" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Ventas por categoría
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                ¿Qué categorías generan mayores ingresos?
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.sales_by_category}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v: number) => formatUSD(v)} />
                    <Bar
                      dataKey="revenue"
                      name="Ingresos ($)"
                      fill="#10b981"
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Comparación entre tiendas
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                ¿Qué sucursal tiene mejores resultados en el período?
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.store_comparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="store_code" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v: number) => formatUSD(v)} />
                    <Bar
                      dataKey="revenue"
                      name="Ingresos ($)"
                      fill="#0f172a"
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Productos más rentables
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Top 5 por ganancia bruta generada (USD).
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.most_profitable_products} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis dataKey="name" type="category" width={120} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v: number) => formatUSD(v)} />
                    <Bar
                      dataKey="gross_profit"
                      name="Ganancia bruta ($)"
                      fill="#10b981"
                      radius={[0, 6, 6, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
          )}

          {/* Rankings: más vendidos y menos vendidos */}
          {!hiddenCharts.includes("rankings") && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-1">
                Productos más vendidos
              </h3>
              <p className="text-xs text-slate-500 mb-3">
                Mayor rotación por unidades vendidas.
              </p>
              <div className="divide-y divide-slate-100 text-sm">
                {data.charts.top_products.map((p) => (
                  <div key={p.sku} className="flex justify-between py-2">
                    <span>
                      <span className="font-mono text-xs text-slate-400 mr-2">
                        {p.sku}
                      </span>
                      {p.name}
                    </span>
                    <span className="font-semibold tabular-nums">
                      {p.units} u. · {formatUSD(p.revenue)}
                    </span>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-1">
                Productos menos vendidos
              </h3>
              <p className="text-xs text-slate-500 mb-3">
                Menor rotación en el período seleccionado.
              </p>
              <div className="divide-y divide-slate-100 text-sm">
                {data.charts.bottom_products.map((p) => (
                  <div key={p.sku} className="flex justify-between py-2">
                    <span>
                      <span className="font-mono text-xs text-slate-400 mr-2">
                        {p.sku}
                      </span>
                      {p.name}
                    </span>
                    <span className="font-medium text-slate-600 tabular-nums">
                      {p.units} u. · {formatUSD(p.revenue)}
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          </div>
          )}
        </>
      )}

      {/* Modal Personalizar Dashboard (guarda en User.ui_preferences) */}
      <Modal
        open={customizeOpen}
        onClose={() => setCustomizeOpen(false)}
        title="Personalizar dashboard"
      >
        <div className="space-y-4 text-sm">
          <div>
            <p className="mb-2 text-xs font-semibold uppercase text-slate-500">
              Tarjetas de KPIs visibles
            </p>
            <div className="grid grid-cols-2 gap-2">
              {KPI_CONFIG_KEYS.map((k) => {
                const visible = !hiddenKpis.includes(k.key);
                return (
                  <label key={k.key} className="flex items-center gap-2 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={visible}
                      onChange={() =>
                        setHiddenKpis((prev) =>
                          prev.includes(k.key)
                            ? prev.filter((x) => x !== k.key)
                            : [...prev, k.key]
                        )
                      }
                    />
                    {k.label}
                  </label>
                );
              })}
            </div>
          </div>

          <div>
            <p className="mb-2 text-xs font-semibold uppercase text-slate-500">
              Secciones y gráficos visibles
            </p>
            <div className="space-y-1.5">
              {CHART_CONFIG_KEYS.map((c) => {
                const visible = !hiddenCharts.includes(c.key);
                return (
                  <label key={c.key} className="flex items-center gap-2 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={visible}
                      onChange={() =>
                        setHiddenCharts((prev) =>
                          prev.includes(c.key)
                            ? prev.filter((x) => x !== c.key)
                            : [...prev, c.key]
                        )
                      }
                    />
                    {c.label}
                  </label>
                );
              })}
            </div>
          </div>

          <div className="flex items-center justify-between border-t border-slate-100 pt-3">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={savingPrefs}
              onClick={() => saveDashboardPrefs([], [], "auto")}
            >
              Restaurar predeterminado
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={savingPrefs}
              onClick={() => saveDashboardPrefs(hiddenKpis, hiddenCharts, preset)}
            >
              {savingPrefs ? "Guardando..." : "Guardar preferencias"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

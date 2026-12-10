import React, { useState } from "react";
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
  Calendar,
  FileText,
  Info,
  Package,
  ShoppingBag,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  Badge,
  Card,
  InfoTooltip,
  Skeleton,
  SlideOver,
} from "@/components/ui/Primitives";
import { PurchaseSimulator } from "@/components/demand/PurchaseSimulator";
import { FINANCIAL_TOOLTIPS } from "@/components/demand/FinancialBreakdownDrawer";
import {
  formatDateEC,
  formatNumberES,
  formatQty,
  formatUSD,
  pluralizeUnit,
} from "@/lib/format";
import {
  DemandHorizon,
  DemandItem,
  DemandMeta,
  EstimationQuality,
  RecommendationStatus,
} from "@/types/demand";

interface ProductDetailDrawerProps {
  open: boolean;
  onClose: () => void;
  item: DemandItem | null;
  meta: DemandMeta | null;
  loading: boolean;
  horizon: DemandHorizon;
}

export function statusBadgeVariant(
  status: RecommendationStatus
): "danger" | "warning" | "success" | "info" | "neutral" {
  switch (status) {
    case "urgent_purchase":
      return "danger";
    case "recommended_restock":
      return "warning";
    case "sufficient_stock":
      return "success";
    case "excess_inventory":
      return "info";
    default:
      return "neutral";
  }
}

export function qualityBadgeVariant(
  q: EstimationQuality
): "success" | "warning" | "danger" | "neutral" {
  switch (q) {
    case "high":
      return "success";
    case "medium":
      return "warning";
    case "low":
      return "danger";
    default:
      return "neutral";
  }
}

export function ProductDetailDrawer({
  open,
  onClose,
  item,
  meta,
  loading,
  horizon,
}: ProductDetailDrawerProps) {
  const [chartTab, setChartTab] = useState<
    "weekly" | "daily" | "monthly" | "revenue"
  >("weekly");

  const detail = item?.detail;

  return (
    <SlideOver
      open={open}
      onClose={onClose}
      title={item ? `${item.name}` : "Informe de producto"}
      subtitle={
        item
          ? `${item.sku} · ${item.category_name} · ${item.store_code} (${item.store_name})`
          : "Cargando análisis individual..."
      }
      headerActions={
        item ? (
          <Badge variant={statusBadgeVariant(item.recommendation_status)}>
            {item.recommendation_label}
          </Badge>
        ) : null
      }
    >
      {loading || !item || !detail ? (
        <div className="space-y-4">
          <Skeleton className="h-28" />
          <Skeleton className="h-56" />
          <Skeleton className="h-48" />
        </div>
      ) : (
        <div className="space-y-5">
          {/* Contexto temporal y advertencia de stock histórico vs actual */}
          {meta && (meta.is_forecast_in_past || meta.stock_basis_warning) && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/85 px-4 py-3 text-xs text-amber-950 space-y-1">
              <div className="flex items-center gap-2 font-semibold">
                <AlertTriangle className="h-4 w-4 text-amber-700 shrink-0" />
                <span>
                  {meta.projection_mode_label}: {meta.forecast_start_date} al{" "}
                  {meta.forecast_end_date} (ref. {meta.reference_date})
                </span>
              </div>
              {meta.stock_basis_warning && (
                <p className="text-amber-900 leading-relaxed pl-6">
                  {meta.stock_basis_warning}
                </p>
              )}
            </div>
          )}

          {/* Advertencia de unidad comercial ambigua */}
          {item.unit_ambiguous && item.unit_warning && (
            <div className="flex items-start gap-2 rounded-xl border border-sky-200 bg-sky-50/80 px-3.5 py-2.5 text-xs text-sky-950">
              <Info className="h-4 w-4 text-sky-700 shrink-0 mt-0.5" />
              <span>{item.unit_warning}</span>
            </div>
          )}

          {/* Mini informe ejecutivo automático */}
          <Card className="p-4 border-emerald-200/80 bg-emerald-50/40">
            <div className="flex items-start gap-2.5">
              <div className="rounded-lg bg-emerald-100 p-1.5 text-emerald-700 shrink-0 mt-0.5">
                <FileText className="h-4 w-4" />
              </div>
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-900">
                    Resumen ejecutivo automático
                  </h3>
                  <Badge variant={qualityBadgeVariant(item.estimation_quality)}>
                    Calidad: {item.estimation_quality_label}
                  </Badge>
                </div>
                <p className="text-sm leading-relaxed text-slate-800">
                  {detail.auto_report}
                </p>
                <p className="text-[11px] text-slate-600">
                  {meta?.disclaimer ||
                    "Estimación estadística basada en historial; no garantiza ventas futuras."}
                </p>
              </div>
            </div>
          </Card>

          {/* 1. Resumen del producto y método estadístico */}
          <section className="space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
              <Package className="h-3.5 w-3.5" />
              Resumen operativo, económico y del modelo
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">
                  Stock actual registrado
                </span>
                <span className="text-base font-semibold text-slate-900 tabular-nums">
                  {formatQty(item.current_stock, item.unit)}
                </span>
                <span className="block text-[11px] text-slate-500">
                  Mín: {item.min_stock ? formatNumberES(item.min_stock) : "No definido"}
                </span>
              </Card>
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">Precio vigente</span>
                <span className="text-base font-semibold text-slate-900 tabular-nums">
                  {formatUSD(item.unit_sale_price)}
                </span>
                <span className="block text-[11px] text-slate-500">
                  Por {pluralizeUnit(item.unit, 1)}
                </span>
              </Card>
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">Costo vigente</span>
                <span className="text-base font-semibold text-slate-900 tabular-nums">
                  {item.cost_known ? formatUSD(item.unit_cost) : "No registrado"}
                </span>
                <span className="block text-[11px] text-slate-500 truncate">
                  {item.supplier_name || "Sin proveedor"}
                </span>
              </Card>
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">Margen bruto est.</span>
                <span className="text-base font-semibold text-emerald-700 tabular-nums">
                  {item.projected_gross_margin_pct !== null
                    ? `${item.projected_gross_margin_pct}%`
                    : "No disponible"}
                </span>
                <span className="block text-[11px] text-slate-500">
                  {item.method_label}
                </span>
              </Card>
            </div>

            {/* Transparencia del método: ajuste histórico vs fiabilidad actual */}
            <Card className="p-3.5 space-y-2 text-xs text-slate-700">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-900 inline-flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
                  Método utilizado: {item.method_label}
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                  {item.backtest_wape !== null && (
                    <Badge variant="neutral">
                      Error histórico WAPE: {item.backtest_wape}%
                    </Badge>
                  )}
                  <Badge variant={qualityBadgeVariant(item.estimation_quality)}>
                    Calidad: {item.estimation_quality_label}
                  </Badge>
                </div>
              </div>
              <p className="text-slate-600 leading-relaxed">
                <strong>Motivo de selección:</strong> {item.method_selection_reason}
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 border-t border-slate-100 text-[11px]">
                <div>
                  <span className="text-slate-500 block">Días observados</span>
                  <strong className="text-slate-900">
                    {item.observed_days} d ({item.active_days} con venta)
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500 block">Antigüedad de datos</span>
                  <strong className="text-slate-900">
                    {item.data_staleness_days !== null
                      ? `${item.data_staleness_days} día(s)`
                      : "Sin ventas"}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500 block">Error MAE histórico</span>
                  <strong className="text-slate-900">
                    {item.backtest_mae !== null ? `${item.backtest_mae} u/día` : "No aplicable"}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500 block">Días sin info / agot.</span>
                  <strong className="text-slate-900">
                    {item.missing_info_days} / {item.effective_stockout_days}
                  </strong>
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200/70 px-3 py-2 text-[11px] text-slate-700">
                <strong>Ajuste histórico vs. vigencia actual:</strong>{" "}
                {item.fit_vs_freshness_note}
              </div>
            </Card>
          </section>

          {/* 2. Desglose paso a paso de la recomendación de compra */}
          <section className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            <Card className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
                  <ShoppingBag className="h-3.5 w-3.5" />
                  Desglose de compra recomendada
                </h3>
                <Badge variant={statusBadgeVariant(item.recommendation_status)}>
                  {item.recommendation_label}
                </Badge>
              </div>

              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold text-slate-900 tabular-nums">
                  {item.recommended_purchase_qty !== null
                    ? formatNumberES(item.recommended_purchase_qty)
                    : "—"}
                </span>
                <span className="text-xs font-medium text-slate-600">
                  {pluralizeUnit(item.unit, item.recommended_purchase_qty)} sugeridas
                </span>
              </div>

              {/* Tabla reconciliada de cada componente */}
              {item.data_sufficient && (
                <div className="rounded-lg border border-slate-200/80 bg-slate-50/70 p-3 space-y-1.5 text-xs">
                  <div className="flex justify-between">
                    <span className="text-slate-600">
                      Demanda horizonte ({meta?.horizon_days}d)
                    </span>
                    <span className="font-medium text-slate-900 tabular-nums">
                      {formatQty(item.horizon_demand, item.unit)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">
                      + Plazo de entrega ({item.lead_time_days}{" "}
                      {item.lead_time_days === 1 ? "día" : "días"})
                    </span>
                    <span className="font-medium text-slate-900 tabular-nums">
                      +{formatQty(item.lead_time_additional_demand || "0", item.unit)}
                    </span>
                  </div>
                  <div className="flex justify-between border-t border-slate-200/70 pt-1">
                    <span className="font-medium text-slate-700">
                      = Demanda cobertura ({item.coverage_days}d)
                    </span>
                    <span className="font-semibold text-slate-900 tabular-nums">
                      {formatQty(item.coverage_demand, item.unit)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">
                      + Stock de seguridad ({formatNumberES(item.safety_stock_pct)}%)
                    </span>
                    <span className="font-medium text-slate-900 tabular-nums">
                      +{formatQty(item.safety_stock, item.unit)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">− Stock actual disponible</span>
                    <span className="font-medium text-slate-900 tabular-nums">
                      −{formatQty(item.current_stock, item.unit)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">− Pedidos pendientes</span>
                    <span className="font-medium text-slate-500 tabular-nums">
                      {formatNumberES(item.pending_orders)} (no registrados)
                    </span>
                  </div>
                  {item.rounding_adjustment !== null &&
                    parseFloat(item.rounding_adjustment) > 0 && (
                      <div className="flex justify-between text-sky-800">
                        <span>
                          + Redondeo comercial (desde{" "}
                          {formatNumberES(item.raw_recommended_qty)})
                        </span>
                        <span className="font-medium tabular-nums">
                          +{formatNumberES(item.rounding_adjustment)}
                        </span>
                      </div>
                    )}
                  <div className="flex justify-between border-t border-slate-300 pt-1.5 font-semibold text-emerald-800">
                    <span>= Cantidad final recomendada</span>
                    <span className="tabular-nums">
                      {formatQty(item.recommended_purchase_qty, item.unit)}
                    </span>
                  </div>
                </div>
              )}

              <div className="flex items-center justify-between text-xs pt-1 border-t border-slate-100">
                <span className="text-slate-600 inline-flex items-center gap-1">
                  Inversión requerida
                  <InfoTooltip text={FINANCIAL_TOOLTIPS.investment} />
                </span>
                <span className="font-semibold text-slate-900 tabular-nums">
                  {formatUSD(item.replenishment_investment)}
                </span>
              </div>
              <p className="text-[11px] text-slate-500">
                Origen del plazo: {item.lead_time_source}.
              </p>
            </Card>

            <Card className="p-4 space-y-2.5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Proyección de rentabilidad ({meta?.horizon_label})
              </h3>
              <div className="space-y-2 text-xs">
                <div className="flex justify-between items-center">
                  <span className="text-slate-600 inline-flex items-center gap-1">
                    Ingresos proyectados
                    <InfoTooltip text={FINANCIAL_TOOLTIPS.revenue} />
                  </span>
                  <span className="font-semibold text-slate-900 tabular-nums">
                    {formatUSD(item.projected_revenue)}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-slate-600 inline-flex items-center gap-1">
                    Costo de ventas proyectado
                    <InfoTooltip text={FINANCIAL_TOOLTIPS.cogs} />
                  </span>
                  <span className="font-medium text-slate-800 tabular-nums">
                    {formatUSD(item.projected_cogs)}
                  </span>
                </div>
                <div className="flex justify-between items-center pt-1.5 border-t border-slate-100">
                  <span className="font-medium text-slate-800 inline-flex items-center gap-1">
                    Ganancia bruta proyectada
                    <InfoTooltip text={FINANCIAL_TOOLTIPS.grossProfit} />
                  </span>
                  <span className="font-semibold text-emerald-700 tabular-nums">
                    {formatUSD(item.projected_gross_profit)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">
                    Ganancia potencial con reposición
                  </span>
                  <span className="font-semibold text-emerald-700 tabular-nums">
                    {formatUSD(item.gross_profit_with_restock)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">
                    Ganancia potencial sin reposición
                  </span>
                  <span className="font-medium text-slate-700 tabular-nums">
                    {formatUSD(item.gross_profit_without_restock)}
                  </span>
                </div>
                <div className="flex justify-between text-amber-900 bg-amber-50/80 rounded-lg px-2.5 py-1.5">
                  <span>Ingresos no realizados sin reponer</span>
                  <span className="font-semibold tabular-nums">
                    {formatUSD(item.unrealized_revenue)}
                  </span>
                </div>
              </div>
              <div className="flex items-start gap-1.5 text-[11px] text-slate-600 pt-1">
                <Info className="h-3.5 w-3.5 text-slate-400 shrink-0 mt-0.5" />
                <span>{item.cost_basis_note}</span>
              </div>
            </Card>
          </section>

          {/* 3. Predicción multi-horizonte y gráficos */}
          <section className="space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
              <TrendingUp className="h-3.5 w-3.5" />
              Predicción de demanda y cobertura
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">1 día</span>
                <span className="text-base font-semibold text-slate-900 tabular-nums">
                  {formatNumberES(item.next_day_demand)}
                </span>
              </Card>
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">7 días</span>
                <span className="text-base font-semibold text-slate-900 tabular-nums">
                  {formatNumberES(item.next_week_demand)}
                </span>
              </Card>
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">30 días</span>
                <span className="text-base font-semibold text-slate-900 tabular-nums">
                  {formatNumberES(item.next_month_demand)}
                </span>
              </Card>
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">Cobertura</span>
                <span className="text-base font-semibold text-slate-900 tabular-nums">
                  {item.days_of_coverage !== null
                    ? `${formatNumberES(item.days_of_coverage, 1)} d`
                    : "—"}
                </span>
              </Card>
              <Card className="p-3">
                <span className="text-[11px] text-slate-600 block">Agotamiento est.</span>
                <span className="text-xs font-semibold text-slate-900 block mt-1">
                  {item.estimated_stockout_date
                    ? formatDateEC(item.estimated_stockout_date)
                    : "No calculable"}
                </span>
              </Card>
            </div>

            <Card className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs">
                  {[
                    { id: "weekly", label: "Semanal + Proyección" },
                    { id: "daily", label: "Diario" },
                    { id: "revenue", label: "Ingresos y ganancia" },
                    ...(detail.monthly_history.length >= 2
                      ? [{ id: "monthly", label: "Mensual" }]
                      : []),
                  ].map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setChartTab(t.id as typeof chartTab)}
                      className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                        chartTab === t.id
                          ? "bg-white text-slate-900 shadow-sm"
                          : "text-slate-600 hover:text-slate-900"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>
                <span className="text-[11px] text-slate-500">
                  Ref: {meta?.reference_date}
                </span>
              </div>

              <div className="h-56">
                {chartTab === "weekly" && (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={item.weekly_preview}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip
                        formatter={(v: number, name: string) => [
                          formatQty(v, item.unit),
                          name,
                        ]}
                      />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <Line
                        type="monotone"
                        dataKey="actual_units"
                        name="Ventas reales"
                        stroke="#0f172a"
                        strokeWidth={2.2}
                        dot={{ r: 3 }}
                        connectNulls={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="forecast_units"
                        name="Proyección"
                        stroke="#10b981"
                        strokeWidth={2.2}
                        strokeDasharray="6 4"
                        dot={{ r: 3 }}
                        connectNulls={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                )}

                {chartTab === "daily" && (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={detail.daily_history.filter((d) => d.status !== "no_data")}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip
                        formatter={(v: number) => [formatQty(v, item.unit), "Vendido"]}
                      />
                      <Bar
                        dataKey="units"
                        name="Unidades vendidas"
                        fill="#0f172a"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}

                {chartTab === "revenue" && (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={detail.weekly_history}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v: number) => formatUSD(v)} />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <Line
                        type="monotone"
                        dataKey="revenue"
                        name="Ingresos ($)"
                        stroke="#0f172a"
                        strokeWidth={2}
                      />
                      <Line
                        type="monotone"
                        dataKey="gross_profit"
                        name="Ganancia bruta ($)"
                        stroke="#10b981"
                        strokeWidth={2}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                )}

                {chartTab === "monthly" && (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={detail.monthly_history}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar
                        dataKey="units"
                        name="Unidades mensuales"
                        fill="#10b981"
                        radius={[5, 5, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>

              {detail.next_4_weeks.length > 0 && (
                <div className="mt-4 pt-3 border-t border-slate-100">
                  <p className="text-xs font-medium text-slate-700 mb-2">
                    Proyección de 4 semanas desde {meta?.reference_date}
                  </p>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {detail.next_4_weeks.map((w) => (
                      <div
                        key={w.label}
                        className="rounded-lg border border-slate-200/70 bg-slate-50/70 p-2.5 text-xs"
                      >
                        <p className="font-semibold text-slate-800">{w.label}</p>
                        <p className="text-[10px] text-slate-500">
                          {w.start_date} al {w.end_date}
                        </p>
                        <p className="mt-1 font-semibold text-emerald-700 tabular-nums">
                          {formatQty(w.predicted_units, item.unit)}
                        </p>
                        {w.projected_revenue !== null && (
                          <p className="text-[10px] text-slate-600 tabular-nums">
                            Ing: {formatUSD(w.projected_revenue)}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Card>

            {detail.method_comparison.length > 0 && (
              <Card className="p-3.5">
                <p className="text-xs font-semibold text-slate-800 mb-2">
                  Validación temporal walk-forward (sin fuga futura)
                </p>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-slate-600 border-b border-slate-100">
                      <tr>
                        <th className="py-1.5 font-medium">Método evaluado</th>
                        <th className="py-1.5 font-medium text-right">MAE</th>
                        <th className="py-1.5 font-medium text-right">WAPE</th>
                        <th className="py-1.5 font-medium text-right">Puntos</th>
                        <th className="py-1.5 font-medium text-right">Estado</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {detail.method_comparison.map((m) => (
                        <tr key={m.method}>
                          <td className="py-1.5 font-medium text-slate-800">
                            {m.label}
                          </td>
                          <td className="py-1.5 text-right tabular-nums">{m.mae}</td>
                          <td className="py-1.5 text-right tabular-nums">
                            {m.wape !== null ? `${m.wape}%` : "—"}
                          </td>
                          <td className="py-1.5 text-right tabular-nums">
                            {m.evaluated_points}
                          </td>
                          <td className="py-1.5 text-right">
                            {m.selected ? (
                              <Badge variant="success">Seleccionado</Badge>
                            ) : (
                              <span className="text-slate-500">Evaluado</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}
          </section>

          {/* 4. Simulador de compra */}
          <PurchaseSimulator
            key={`${item.store_id}-${item.product_id}-${horizon}`}
            item={item}
            initialHorizon={horizon}
          />

          {/* 5. Historial de agotamientos */}
          <Card className="p-4">
            <div className="flex items-center justify-between gap-2 mb-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5" />
                Historial de agotamientos ({detail.stockout_history.length})
              </h3>
              {detail.prefilled_stockout_warning && (
                <Badge variant="warning">
                  <AlertTriangle className="h-3 w-3" />
                  Hoja Excel prellenada
                </Badge>
              )}
            </div>
            {detail.stockout_history.length === 0 ? (
              <p className="text-xs text-slate-600">
                No existen registros de agotamiento para este producto hasta la fecha de referencia.
              </p>
            ) : (
              <div className="max-h-40 overflow-y-auto divide-y divide-slate-100 text-xs">
                {detail.stockout_history.slice(0, 12).map((r, i) => (
                  <div
                    key={i}
                    className="flex items-center justify-between py-1.5 gap-2"
                  >
                    <span className="font-mono text-slate-700">{r.date}</span>
                    <span className="text-slate-600 truncate flex-1">
                      {r.note || r.source_label}
                    </span>
                    {r.had_sales_same_day ? (
                      <Badge variant="neutral">Con ventas ese día</Badge>
                    ) : (
                      <Badge variant="danger">Sin ventas</Badge>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}
    </SlideOver>
  );
}

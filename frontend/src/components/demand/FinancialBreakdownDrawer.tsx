import React, { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, ArrowUpDown, ChevronRight, Info } from "lucide-react";
import {
  Badge,
  Card,
  InfoTooltip,
  SlideOver,
} from "@/components/ui/Primitives";
import { formatNumberES, formatQty, formatUSD } from "@/lib/format";
import { DemandItem, DemandMeta, DemandSummary } from "@/types/demand";

export type FinancialFocus = "investment" | "revenue" | "profit";
type SortCol = "revenue" | "cogs" | "profit" | "margin" | "investment";

interface FinancialBreakdownDrawerProps {
  open: boolean;
  onClose: () => void;
  focus: FinancialFocus;
  items: DemandItem[];
  meta: DemandMeta | null;
  summary: DemandSummary | null;
  onOpenProductDetail: (item: DemandItem) => void;
}

const FOCUS_META: Record<
  FinancialFocus,
  { title: string; subtitle: string; defaultSort: SortCol }
> = {
  investment: {
    title: "Desglose de inversión recomendada",
    subtitle: "Costo de adquisición necesario para reponer las cantidades recomendadas.",
    defaultSort: "investment",
  },
  revenue: {
    title: "Desglose de ingresos proyectados",
    subtitle: "Ingresos estimados según demanda prevista y precios vigentes por producto.",
    defaultSort: "revenue",
  },
  profit: {
    title: "Desglose de ganancia bruta proyectada",
    subtitle: "Diferencia entre ingresos proyectados y costo de ventas estimado.",
    defaultSort: "profit",
  },
};

export const FINANCIAL_TOOLTIPS = {
  revenue:
    "Dinero que se estima recibir por las ventas durante el período seleccionado.",
  cogs: "Costo de adquisición de los productos que se estima vender.",
  grossProfit:
    "Diferencia entre los ingresos proyectados y el costo de los productos vendidos, antes de gastos operativos.",
  investment: "Dinero necesario para adquirir el inventario recomendado.",
} as const;

export function FinancialBreakdownDrawer({
  open,
  onClose,
  focus,
  items,
  meta,
  summary,
  onOpenProductDetail,
}: FinancialBreakdownDrawerProps) {
  const [sortCol, setSortCol] = useState<SortCol>(FOCUS_META[focus].defaultSort);
  const [sortAsc, setSortAsc] = useState(false);

  React.useEffect(() => {
    if (open) {
      setSortCol(FOCUS_META[focus].defaultSort);
      setSortAsc(false);
    }
  }, [open, focus]);

  const handleSort = (col: SortCol) => {
    if (sortCol === col) {
      setSortAsc((v) => !v);
    } else {
      setSortCol(col);
      setSortAsc(false);
    }
  };

  const sortedItems = useMemo(() => {
    const getVal = (it: DemandItem, col: SortCol): number => {
      const raw =
        col === "revenue"
          ? it.projected_revenue
          : col === "cogs"
          ? it.projected_cogs
          : col === "profit"
          ? it.projected_gross_profit
          : col === "margin"
          ? it.projected_gross_margin_pct
          : it.replenishment_investment;
      return raw !== null ? parseFloat(raw) : -Infinity;
    };
    return [...items].sort((a, b) => {
      const va = getVal(a, sortCol);
      const vb = getVal(b, sortCol);
      if (va === vb) return a.sku.localeCompare(b.sku);
      return sortAsc ? va - vb : vb - va;
    });
  }, [items, sortCol, sortAsc]);

  const cogsNum = summary ? parseFloat(summary.total_projected_cogs) || 0 : 0;
  const gpNum = summary ? parseFloat(summary.total_projected_gross_profit) || 0 : 0;
  const matchedRevNum = summary
    ? parseFloat(summary.total_projected_revenue_matched) || 0
    : 0;
  const cogsPct = matchedRevNum > 0 ? (cogsNum / matchedRevNum) * 100 : 0;
  const gpPct = matchedRevNum > 0 ? (gpNum / matchedRevNum) * 100 : 0;

  const stackedData = [
    {
      name: "Distribución",
      cogs: Math.max(0, Number(cogsNum.toFixed(2))),
      gross_profit: Math.max(0, Number(gpNum.toFixed(2))),
    },
  ];

  const cfg = FOCUS_META[focus];

  return (
    <SlideOver
      open={open}
      onClose={onClose}
      title={cfg.title}
      subtitle={
        meta
          ? `${meta.store_scope_label} · Horizonte ${meta.horizon_label} · Período ${meta.forecast_start_date} al ${meta.forecast_end_date}`
          : cfg.subtitle
      }
      headerActions={
        meta ? (
          <Badge variant={meta.is_forecast_in_past ? "warning" : "info"}>
            {meta.projection_mode_label}
          </Badge>
        ) : null
      }
      widthClass="w-full sm:w-[95vw] lg:w-[860px] max-w-[900px]"
    >
      {!summary || !meta ? null : (
        <div className="space-y-5">
          {/* Resumen consolidado con tooltips explicativos */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
            <Card className="p-3">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-medium text-slate-600">
                  Ingresos proy.
                </span>
                <InfoTooltip text={FINANCIAL_TOOLTIPS.revenue} />
              </div>
              <p className="mt-1 text-base font-semibold text-slate-900 tabular-nums">
                {formatUSD(summary.total_projected_revenue)}
              </p>
            </Card>

            <Card className="p-3">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-medium text-slate-600">
                  Costo de ventas
                </span>
                <InfoTooltip text={FINANCIAL_TOOLTIPS.cogs} />
              </div>
              <p className="mt-1 text-base font-semibold text-slate-800 tabular-nums">
                {formatUSD(summary.total_projected_cogs)}
              </p>
            </Card>

            <Card className="p-3 border-emerald-200/80 bg-emerald-50/35">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-medium text-emerald-800">
                  Ganancia bruta
                </span>
                <InfoTooltip text={FINANCIAL_TOOLTIPS.grossProfit} />
              </div>
              <p className="mt-1 text-base font-semibold text-emerald-700 tabular-nums">
                {formatUSD(summary.total_projected_gross_profit)}
              </p>
            </Card>

            <Card className="p-3">
              <span className="text-[11px] font-medium text-slate-600 block">
                Margen bruto
              </span>
              <p className="mt-1 text-base font-semibold text-slate-900 tabular-nums">
                {summary.consolidated_gross_margin_pct !== null
                  ? `${summary.consolidated_gross_margin_pct}%`
                  : "No disp."}
              </p>
              <span className="text-[10px] text-slate-500">Consolidado</span>
            </Card>

            <Card className="p-3 border-slate-300/80">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-medium text-slate-600">
                  Inversión recom.
                </span>
                <InfoTooltip text={FINANCIAL_TOOLTIPS.investment} />
              </div>
              <p className="mt-1 text-base font-semibold text-slate-900 tabular-nums">
                {formatUSD(summary.total_recommended_investment)}
              </p>
            </Card>
          </div>

          {/* Distribución visual de ingresos: Costo de ventas vs Ganancia bruta */}
          {matchedRevNum > 0 && (
            <Card className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <div>
                  <h4 className="text-xs font-semibold text-slate-900">
                    Distribución de ingresos proyectados
                  </h4>
                  <p className="text-[11px] text-slate-600">
                    Proporción entre costo de ventas ({cogsPct.toFixed(1)}%) y ganancia bruta ({gpPct.toFixed(1)}%) sobre {formatUSD(summary.total_projected_revenue_matched)}.
                  </p>
                </div>
                <div className="flex items-center gap-3 text-[11px]">
                  <span className="inline-flex items-center gap-1.5 text-slate-700">
                    <span className="h-2.5 w-2.5 rounded-sm bg-slate-700" />
                    Costo de ventas
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-emerald-700 font-medium">
                    <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
                    Ganancia bruta
                  </span>
                </div>
              </div>
              <div className="h-14 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={stackedData}
                    layout="vertical"
                    margin={{ top: 4, right: 8, left: 0, bottom: 4 }}
                  >
                    <XAxis type="number" hide domain={[0, matchedRevNum]} />
                    <YAxis type="category" dataKey="name" hide />
                    <Tooltip
                      formatter={(val: number, name: string) => [
                        formatUSD(val),
                        name,
                      ]}
                      contentStyle={{
                        borderRadius: "8px",
                        border: "1px solid #e2e8f0",
                        fontSize: "11px",
                      }}
                    />
                    <Bar
                      dataKey="cogs"
                      name="Costo de ventas"
                      stackId="rev"
                      fill="#334155"
                      radius={[6, 0, 0, 6]}
                      barSize={26}
                    />
                    <Bar
                      dataKey="gross_profit"
                      name="Ganancia bruta"
                      stackId="rev"
                      fill="#10b981"
                      radius={[0, 6, 6, 0]}
                      barSize={26}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="mt-1.5 text-[11px] text-slate-500">
                La inversión recomendada ({formatUSD(summary.total_recommended_investment)}) es un flujo de compra separado del costo de ventas ({formatUSD(summary.total_projected_cogs)}) porque descuenta el stock disponible y suma el stock de seguridad.
              </p>
            </Card>
          )}

          {/* Advertencias de costos o precios desconocidos */}
          {(summary.products_with_unknown_cost > 0 ||
            summary.products_with_unknown_price > 0) && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-900">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                {summary.products_with_unknown_cost > 0 && (
                  <>
                    <strong>{summary.products_with_unknown_cost} producto(s)</strong> no tienen costo unitario registrado; sus costos, ganancia bruta e inversión se muestran como &ldquo;No disponible&rdquo; (nunca como $0,00) y el margen consolidado se calcula únicamente sobre los ingresos con costo conocido.{" "}
                  </>
                )}
                {summary.products_with_unknown_price > 0 && (
                  <>
                    <strong>{summary.products_with_unknown_price} producto(s)</strong> no tienen precio de venta registrado.
                  </>
                )}
              </span>
            </div>
          )}

          {/* Controles de ordenamiento por contribución */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-700">
              Contribución por producto ({sortedItems.length})
            </span>
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <span className="text-slate-500">Ordenar por:</span>
              {(
                [
                  { id: "revenue", label: "Ingresos" },
                  { id: "cogs", label: "Costo ventas" },
                  { id: "profit", label: "Ganancia bruta" },
                  { id: "margin", label: "Margen %" },
                  { id: "investment", label: "Inversión" },
                ] as { id: SortCol; label: string }[]
              ).map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => handleSort(c.id)}
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition-colors ${
                    sortCol === c.id
                      ? "border-slate-900 bg-slate-900 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {c.label}
                  {sortCol === c.id && <ArrowUpDown className="h-3 w-3" />}
                </button>
              ))}
            </div>
          </div>

          {/* Tabla detallada con totales */}
          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[11px] text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">Producto</th>
                    <th className="px-2.5 py-2.5 font-semibold">Tienda</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Demanda</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Precio u.</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Costo u.</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Ingresos</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Costo ventas</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Ganancia</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Margen</th>
                    <th className="px-2.5 py-2.5 font-semibold text-right">Compra</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Inversión</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sortedItems.map((it) => (
                    <tr
                      key={`${it.store_id}-${it.product_id}`}
                      className="hover:bg-slate-50/90 transition-colors"
                    >
                      <td className="px-3 py-2.5">
                        <button
                          type="button"
                          onClick={() => onOpenProductDetail(it)}
                          className="group text-left hover:text-emerald-700 transition-colors"
                        >
                          <span className="font-medium text-slate-900 group-hover:text-emerald-700 inline-flex items-center gap-0.5">
                            {it.name}
                            <ChevronRight className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                          </span>
                          <span className="block font-mono text-[10px] text-slate-500">
                            {it.sku}
                          </span>
                        </button>
                      </td>
                      <td className="px-2.5 py-2.5 font-mono text-[11px] text-slate-600">
                        {it.store_code}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums text-slate-800 whitespace-nowrap">
                        {it.horizon_demand !== null
                          ? formatQty(it.horizon_demand, it.unit)
                          : "Insuf."}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums text-slate-700">
                        {it.price_known ? formatUSD(it.unit_sale_price) : (
                          <span className="text-amber-700">No disp.</span>
                        )}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums text-slate-700">
                        {it.cost_known ? formatUSD(it.unit_cost) : (
                          <span className="text-amber-700 font-medium">No disp.</span>
                        )}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums font-medium text-slate-900">
                        {it.projected_revenue !== null
                          ? formatUSD(it.projected_revenue)
                          : "—"}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums text-slate-700">
                        {it.projected_cogs !== null
                          ? formatUSD(it.projected_cogs)
                          : "No disp."}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums font-semibold text-emerald-700">
                        {it.projected_gross_profit !== null
                          ? formatUSD(it.projected_gross_profit)
                          : "No disp."}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums text-slate-700">
                        {it.projected_gross_margin_pct !== null
                          ? `${it.projected_gross_margin_pct}%`
                          : "—"}
                      </td>
                      <td className="px-2.5 py-2.5 text-right tabular-nums text-slate-800">
                        {it.recommended_purchase_qty !== null
                          ? formatNumberES(it.recommended_purchase_qty)
                          : "—"}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums font-semibold text-slate-900">
                        {it.replenishment_investment !== null
                          ? formatUSD(it.replenishment_investment)
                          : "No disp."}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot className="bg-slate-100/90 border-t-2 border-slate-200 font-semibold text-slate-900">
                  <tr>
                    <td colSpan={5} className="px-3 py-3 text-xs">
                      Totales consolidados ({sortedItems.length} productos)
                    </td>
                    <td className="px-2.5 py-3 text-right tabular-nums">
                      {formatUSD(summary.total_projected_revenue)}
                    </td>
                    <td className="px-2.5 py-3 text-right tabular-nums">
                      {formatUSD(summary.total_projected_cogs)}
                    </td>
                    <td className="px-2.5 py-3 text-right tabular-nums text-emerald-700">
                      {formatUSD(summary.total_projected_gross_profit)}
                    </td>
                    <td className="px-2.5 py-3 text-right tabular-nums">
                      {summary.consolidated_gross_margin_pct !== null
                        ? `${summary.consolidated_gross_margin_pct}%`
                        : "—"}
                    </td>
                    <td className="px-2.5 py-3 text-right tabular-nums text-slate-500">
                      —
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">
                      {formatUSD(summary.total_recommended_investment)}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </Card>

          <div className="flex items-start gap-2 text-[11px] text-slate-600">
            <Info className="h-3.5 w-3.5 text-slate-400 shrink-0 mt-0.5" />
            <span>
              Cálculos monetarios ejecutados en precisión decimal en el servidor. El margen bruto consolidado corresponde a ganancia bruta total dividida entre ingresos de productos con costo conocido, no al promedio simple de márgenes individuales.
            </span>
          </div>
        </div>
      )}
    </SlideOver>
  );
}

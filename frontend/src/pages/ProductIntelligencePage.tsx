import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  Flame,
  Info,
  Layers,
  PackageX,
  ShoppingBasket,
  Sliders,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Modal,
  Skeleton,
} from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import { formatNumberES, formatUSD } from "@/lib/format";

interface AbcItem {
  product_id: number;
  sku: string;
  name: string;
  category_name: string;
  revenue: string;
  gross_profit: string;
  units: string;
  share_pct: string;
  cumulative_pct: string;
  abc_class: string;
  xyz_class: string;
  cv: string | null;
  matrix_cell: string;
}

interface MarginOptItem {
  product_id: number;
  sku: string;
  name: string;
  category_name: string;
  cost_price: string;
  sale_price: string;
  gross_margin_pct: string;
  markup_pct: string;
  target_margin_pct: string;
  suggested_price: string | null;
  units_30d: string;
  flags: string[];
  recommendation: string;
}

export function ProductIntelligencePage() {
  const { selectedStoreId } = useAuth();
  const { toast } = useToast();

  const [tab, setTab] = useState<"abc" | "pricing" | "stagnant" | "basket" | "heatmap">("abc");
  const [abcMetric, setAbcMetric] = useState("revenue");
  const [abcFilter, setAbcFilter] = useState<string>("all");
  const [cellFilter, setCellFilter] = useState<string | null>(null);
  const [stagnantDays, setStagnantDays] = useState(30);

  const [abcData, setAbcData] = useState<{
    abc_summary: { group: string; count: number; recommendation: string }[];
    matrix: { cell: string; abc: string; xyz: string; count: number; contribution: string; risk: string; strategy: string }[];
    items: AbcItem[];
  } | null>(null);
  const [marginData, setMarginData] = useState<{
    global_target_margin_pct: string;
    counts: Record<string, number>;
    disclaimer: string;
    items: MarginOptItem[];
  } | null>(null);
  const [stagnantData, setStagnantData] = useState<{
    days: number;
    reference_date: string;
    total_immobilized_capital: string;
    items: {
      store_code: string;
      sku: string;
      name: string;
      current_stock: string;
      days_since_last_sale: number | null;
      inventory_value: string | null;
      coverage_days: string | null;
      classification_label: string;
      suggestion: string;
    }[];
  } | null>(null);
  const [basketData, setBasketData] = useState<{
    transactions_used: number;
    evidence_level: string;
    explanation: string;
    pairs: {
      product_a_name: string;
      product_b_name: string;
      co_occurrences: number;
      support_pct: string;
      confidence_pct: string;
      lift: string;
      suggestion: string;
    }[];
  } | null>(null);
  const [heatmapData, setHeatmapData] = useState<{
    transactions_used: number;
    has_data: boolean;
    explanation: string;
    peak_day: string | null;
    peak_hour: string | null;
    quiet_hour: string | null;
    recommendations: string[];
    cells: { weekday: number; weekday_label: string; hour: number; hour_label: string; transactions: number; revenue: number }[];
  } | null>(null);
  const [loading, setLoading] = useState(true);

  // Simulador de precios
  const [simProd, setSimProd] = useState<MarginOptItem | null>(null);
  const [simPrice, setSimPrice] = useState(0);
  const [simCost, setSimCost] = useState(0);
  const [simQty, setSimQty] = useState(30);
  const [simDiscountPct, setSimDiscountPct] = useState(0);
  const [simDemandVarPct, setSimDemandVarPct] = useState(0);
  const [applyingPrice, setApplyingPrice] = useState(false);

  const loadSection = useCallback(async () => {
    setLoading(true);
    try {
      const storeQ = selectedStoreId ? `store_id=${selectedStoreId}` : "store_id=all";
      if (tab === "abc") {
        const res = await apiFetch<typeof abcData>(
          `/analytics/product-intelligence/?section=abc_xyz&metric=${abcMetric}&${storeQ}`
        );
        setAbcData(res);
      } else if (tab === "pricing") {
        const res = await apiFetch<typeof marginData>(
          `/products/margin-optimization/?${storeQ}`
        );
        setMarginData(res);
      } else if (tab === "stagnant") {
        const res = await apiFetch<typeof stagnantData>(
          `/analytics/product-intelligence/?section=stagnant&days=${stagnantDays}&${storeQ}`
        );
        setStagnantData(res);
      } else if (tab === "basket") {
        const res = await apiFetch<typeof basketData>(
          `/analytics/product-intelligence/?section=basket&${storeQ}`
        );
        setBasketData(res);
      } else if (tab === "heatmap") {
        const res = await apiFetch<typeof heatmapData>(
          `/analytics/product-intelligence/?section=heatmap&${storeQ}`
        );
        setHeatmapData(res);
      }
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando análisis", "error");
    } finally {
      setLoading(false);
    }
  }, [tab, selectedStoreId, abcMetric, stagnantDays, toast]);

  useEffect(() => {
    loadSection();
  }, [loadSection]);

  const filteredAbcItems = useMemo(() => {
    if (!abcData) return [];
    return abcData.items.filter((it) => {
      if (cellFilter && it.matrix_cell !== cellFilter) return false;
      if (abcFilter !== "all" && it.abc_class !== abcFilter) return false;
      return true;
    });
  }, [abcData, abcFilter, cellFilter]);

  const openPriceSim = (item: MarginOptItem) => {
    setSimProd(item);
    setSimPrice(parseFloat(item.sale_price) || 0);
    setSimCost(parseFloat(item.cost_price) || 0);
    setSimQty(Math.max(10, Math.round(parseFloat(item.units_30d) || 30)));
    setSimDiscountPct(0);
    setSimDemandVarPct(0);
  };

  const simMetrics = useMemo(() => {
    if (!simProd) return null;
    const basePrice = parseFloat(simProd.sale_price) || 0;
    const baseCost = parseFloat(simProd.cost_price) || 0;
    const baseGp = (basePrice - baseCost) * simQty;

    const netPrice = Math.max(0, simPrice * (1 - simDiscountPct / 100));
    const effQty = Math.max(0, simQty * (1 + simDemandVarPct / 100));
    const revenue = netPrice * effQty;
    const cogs = simCost * effQty;
    const gp = revenue - cogs;
    const margin = revenue > 0 ? (gp / revenue) * 100 : 0;
    const markup = simCost > 0 ? ((netPrice - simCost) / simCost) * 100 : 0;
    const unitGp = netPrice - simCost;
    const unitsToPreserve = unitGp > 0 && baseGp > 0 ? baseGp / unitGp : null;

    const scenarios = [
      { name: "Conservador (-15% dem.)", gp: (netPrice - simCost) * simQty * 0.85 },
      { name: "Base (0%)", gp: (netPrice - simCost) * simQty },
      { name: "Optimista (+15% dem.)", gp: (netPrice - simCost) * simQty * 1.15 },
      { name: "Personalizado", gp },
    ];
    return { netPrice, effQty, revenue, cogs, gp, margin, markup, unitGp, diffGp: gp - baseGp, unitsToPreserve, scenarios };
  }, [simProd, simPrice, simCost, simQty, simDiscountPct, simDemandVarPct]);

  const handleApplySimulatedPrice = async () => {
    if (!simProd) return;
    setApplyingPrice(true);
    try {
      await apiFetch(`/products/${simProd.product_id}/apply-price/`, {
        method: "POST",
        body: JSON.stringify({
          confirm: true,
          sale_price: simPrice.toFixed(4),
          cost_price: simCost.toFixed(4),
          reason: "Precio aplicado desde Simulador de Precios V3.0",
        }),
      });
      toast(`Precio actualizado para ${simProd.name} y registrado en historial`);
      setSimProd(null);
      loadSection();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error aplicando precio", "error");
    } finally {
      setApplyingPrice(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Análisis de productos y rentabilidad
        </h1>
        <p className="mt-0.5 text-sm text-slate-600">
          Clasificación ABC-XYZ, optimización de márgenes, simulador de precios, inventario estancado y patrones POS.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap items-center gap-1 border-b border-slate-200">
        {[
          { id: "abc", label: "ABC-XYZ y Pareto", icon: Layers },
          { id: "pricing", label: "Márgenes y Simulador", icon: Sliders },
          { id: "stagnant", label: "Inventario estancado", icon: PackageX },
          { id: "basket", label: "Comprados juntos", icon: ShoppingBasket },
          { id: "heatmap", label: "Mapa de calor", icon: Flame },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id as typeof tab)}
            className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs sm:text-sm font-medium transition-colors ${
              tab === t.id
                ? "border-emerald-600 text-emerald-700"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <t.icon className="h-3.5 w-3.5" />
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <Skeleton className="h-64" />
      ) : tab === "abc" && abcData ? (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs">
              {[
                { id: "revenue", label: "Por ingresos" },
                { id: "gross_profit", label: "Por ganancia bruta" },
                { id: "units", label: "Por unidades" },
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setAbcMetric(m.id)}
                  className={`rounded-md px-2.5 py-1 font-medium ${
                    abcMetric === m.id ? "bg-slate-900 text-white" : "text-slate-600"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
            {(abcFilter !== "all" || cellFilter) && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setAbcFilter("all");
                  setCellFilter(null);
                }}
              >
                Quitar filtro ABC/XYZ
              </Button>
            )}
          </div>

          {/* Tarjetas interactivas ABC */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {abcData.abc_summary.map((g) => (
              <button
                key={g.group}
                type="button"
                onClick={() => {
                  setCellFilter(null);
                  setAbcFilter((prev) => (prev === g.group ? "all" : g.group));
                }}
                className={`text-left rounded-xl border p-3.5 transition-all ${
                  abcFilter === g.group
                    ? "border-emerald-600 bg-emerald-50/40 ring-2 ring-emerald-500/20"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between">
                  <Badge variant={g.group === "A" ? "success" : g.group === "N" ? "danger" : "neutral"}>
                    Grupo {g.group}
                  </Badge>
                  <span className="text-xl font-bold text-slate-900 tabular-nums">{g.count}</span>
                </div>
                <p className="mt-2 text-[11px] text-slate-600 leading-relaxed">{g.recommendation}</p>
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Gráfico de Pareto */}
            <Card className="p-4">
              <h3 className="text-sm font-semibold text-slate-900 mb-3">
                Curva de Pareto (Contribución acumulada %)
              </h3>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={abcData.items.slice(0, 12).map((i) => ({
                      sku: i.sku,
                      val: parseFloat(i.revenue),
                      cum: parseFloat(i.cumulative_pct),
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="sku" tick={{ fontSize: 10 }} />
                    <YAxis yAxisId="left" tick={{ fontSize: 10 }} />
                    <YAxis yAxisId="right" orientation="right" domain={[0, 100]} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar yAxisId="left" dataKey="val" name="Ingresos ($)" fill="#0f172a" radius={[4, 4, 0, 0]} />
                    <Line yAxisId="right" type="monotone" dataKey="cum" name="% Acumulado" stroke="#10b981" strokeWidth={2} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </Card>

            {/* Matriz interactiva ABC-XYZ */}
            <Card className="p-4">
              <h3 className="text-sm font-semibold text-slate-900 mb-1">
                Matriz ABC-XYZ interactiva
              </h3>
              <p className="text-xs text-slate-500 mb-3">
                Pulsa una celda para filtrar sus productos (X estable · Y variable · Z irregular).
              </p>
              <div className="grid grid-cols-3 gap-2">
                {abcData.matrix.map((cell) => (
                  <button
                    key={cell.cell}
                    type="button"
                    onClick={() => {
                      setAbcFilter("all");
                      setCellFilter((prev) => (prev === cell.cell ? null : cell.cell));
                    }}
                    className={`rounded-lg border p-2.5 text-left transition-all ${
                      cellFilter === cell.cell
                        ? "border-emerald-600 bg-emerald-50/60 ring-2 ring-emerald-500/20"
                        : "border-slate-200 bg-slate-50/50 hover:bg-white"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-xs text-slate-900">{cell.cell}</span>
                      <Badge variant="neutral">{cell.count}</Badge>
                    </div>
                    <p className="mt-1 text-[10px] font-medium text-slate-700 truncate">{cell.risk}</p>
                    <p className="text-[10px] text-slate-500 tabular-nums">{formatUSD(cell.contribution)}</p>
                  </button>
                ))}
              </div>
            </Card>
          </div>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="px-3.5 py-2.5 font-semibold">Producto</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Ingresos</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Ganancia</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Part. %</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Acum. %</th>
                    <th className="px-3 py-2.5 font-semibold">ABC / XYZ</th>
                    <th className="px-3 py-2.5 font-semibold text-right">CV</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredAbcItems.map((it) => (
                    <tr key={it.product_id} className="hover:bg-slate-50">
                      <td className="px-3.5 py-2.5">
                        <span className="font-mono text-[10px] text-slate-500 mr-1.5">{it.sku}</span>
                        <span className="font-medium text-slate-900">{it.name}</span>
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{formatUSD(it.revenue)}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-emerald-700">{formatUSD(it.gross_profit)}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{it.share_pct}%</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{it.cumulative_pct}%</td>
                      <td className="px-3 py-2.5">
                        <Badge variant={it.abc_class === "A" ? "success" : "neutral"}>
                          {it.matrix_cell}
                        </Badge>
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-slate-600">
                        {it.cv ?? "Insuf."}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      ) : tab === "pricing" && marginData ? (
        <div className="space-y-4">
          <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
            <Info className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
            <span>
              Margen bruto objetivo global: <strong>{marginData.global_target_margin_pct}%</strong>. {marginData.disclaimer}
            </span>
          </div>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="px-3.5 py-2.5 font-semibold">Producto</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Costo</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Precio</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Margen</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Objetivo</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Precio sug.</th>
                    <th className="px-3 py-2.5 font-semibold">Diagnóstico</th>
                    <th className="px-3.5 py-2.5 font-semibold text-right">Simular</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {marginData.items.map((it) => (
                    <tr key={it.product_id} className="hover:bg-slate-50">
                      <td className="px-3.5 py-2.5">
                        <span className="font-mono text-[10px] text-slate-500 mr-1.5">{it.sku}</span>
                        <span className="font-medium text-slate-900">{it.name}</span>
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{formatUSD(it.cost_price)}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums font-medium">{formatUSD(it.sale_price)}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{it.gross_margin_pct}%</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{it.target_margin_pct}%</td>
                      <td className="px-3 py-2.5 text-right tabular-nums font-semibold text-emerald-700">
                        {it.suggested_price ? formatUSD(it.suggested_price) : "—"}
                      </td>
                      <td className="px-3 py-2.5 max-w-xs text-slate-600">{it.recommendation}</td>
                      <td className="px-3.5 py-2.5 text-right">
                        <Button size="sm" variant="outline" onClick={() => openPriceSim(it)}>
                          Simular precio
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      ) : tab === "stagnant" && stagnantData ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs">
              {[7, 15, 30, 60, 90].map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setStagnantDays(d)}
                  className={`rounded-md px-2.5 py-1 font-medium ${
                    stagnantDays === d ? "bg-slate-900 text-white" : "text-slate-600"
                  }`}
                >
                  {d} días
                </button>
              ))}
            </div>
            <Card className="px-4 py-2 text-xs">
              Capital inmovilizado estimado:{" "}
              <strong className="text-slate-900 tabular-nums">
                {formatUSD(stagnantData.total_immobilized_capital)}
              </strong>{" "}
              (ref. {stagnantData.reference_date})
            </Card>
          </div>
          {stagnantData.items.length === 0 ? (
            <EmptyState
              icon={PackageX}
              title="Sin inventario estancado en este período"
              description="Todos los productos con stock presentan rotación saludable para el rango seleccionado."
            />
          ) : (
            <Card className="overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                    <tr>
                      <th className="px-3.5 py-2.5 font-semibold">Tienda</th>
                      <th className="px-3 py-2.5 font-semibold">Producto</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Stock</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Días s/venta</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Valor inv.</th>
                      <th className="px-3 py-2.5 font-semibold">Clasificación</th>
                      <th className="px-3.5 py-2.5 font-semibold">Sugerencia</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {stagnantData.items.map((it, idx) => (
                      <tr key={idx} className="hover:bg-slate-50">
                        <td className="px-3.5 py-2.5 font-mono">{it.store_code}</td>
                        <td className="px-3 py-2.5 font-medium text-slate-900">{it.sku} · {it.name}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{formatNumberES(it.current_stock)}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{it.days_since_last_sale ?? "—"}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums font-medium">{formatUSD(it.inventory_value)}</td>
                        <td className="px-3 py-2.5"><Badge variant="warning">{it.classification_label}</Badge></td>
                        <td className="px-3.5 py-2.5 text-slate-600">{it.suggestion}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      ) : tab === "basket" && basketData ? (
        <div className="space-y-4">
          <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
            <Info className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
            <span>{basketData.explanation}</span>
          </div>
          {basketData.pairs.length === 0 ? (
            <EmptyState
              icon={ShoppingBasket}
              title="Evidencia insuficiente de tickets POS"
              description={basketData.explanation}
            />
          ) : (
            <Card className="overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                    <tr>
                      <th className="px-3.5 py-2.5 font-semibold">Combinación</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Frecuencia</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Soporte</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Confianza</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Lift</th>
                      <th className="px-3.5 py-2.5 font-semibold">Acción comercial</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {basketData.pairs.map((p, idx) => (
                      <tr key={idx} className="hover:bg-slate-50">
                        <td className="px-3.5 py-2.5 font-medium text-slate-900">
                          {p.product_a_name} + {p.product_b_name}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{p.co_occurrences}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{p.support_pct}%</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{p.confidence_pct}%</td>
                        <td className="px-3 py-2.5 text-right tabular-nums font-semibold text-emerald-700">{p.lift}×</td>
                        <td className="px-3.5 py-2.5 text-slate-600">{p.suggestion}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      ) : tab === "heatmap" && heatmapData ? (
        <div className="space-y-4">
          {!heatmapData.has_data ? (
            <EmptyState
              icon={Flame}
              title="Sin horarios POS registrados aún"
              description={heatmapData.explanation}
            />
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
                <Card className="p-4">
                  <p className="text-xs text-slate-500">Día de mayor actividad</p>
                  <p className="mt-1 text-lg font-semibold text-slate-900">{heatmapData.peak_day}</p>
                </Card>
                <Card className="p-4">
                  <p className="text-xs text-slate-500">Horario pico</p>
                  <p className="mt-1 text-lg font-semibold text-emerald-700">{heatmapData.peak_hour}</p>
                </Card>
                <Card className="p-4">
                  <p className="text-xs text-slate-500">Franja más tranquila</p>
                  <p className="mt-1 text-lg font-semibold text-slate-800">{heatmapData.quiet_hour}</p>
                </Card>
              </div>
              <Card className="p-4 space-y-2 text-xs text-slate-600">
                {heatmapData.recommendations.map((r, i) => (
                  <p key={i}>• {r}</p>
                ))}
              </Card>
            </>
          )}
        </div>
      ) : null}

      {/* Modal Simulador de Precios */}
      <Modal
        open={Boolean(simProd)}
        onClose={() => setSimProd(null)}
        title={simProd ? `Simulador de precios · ${simProd.name}` : "Simulador de precios"}
        subtitle="Modifica precio, costo, descuento y variación hipotética de demanda sin cambiar datos reales hasta confirmar."
        maxWidthClass="max-w-2xl"
      >
        {simProd && simMetrics && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              <div>
                <label className="text-xs font-medium text-slate-700">Precio venta (USD)</label>
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={simPrice}
                  onChange={(e) => setSimPrice(parseFloat(e.target.value) || 0)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Costo adquisición (USD)</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={simCost}
                  onChange={(e) => setSimCost(parseFloat(e.target.value) || 0)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Unidades base</label>
                <input
                  type="number"
                  min="1"
                  value={simQty}
                  onChange={(e) => setSimQty(Math.max(1, parseInt(e.target.value, 10) || 1))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Descuento (%)</label>
                <input
                  type="number"
                  min="0"
                  max="90"
                  value={simDiscountPct}
                  onChange={(e) => setSimDiscountPct(Math.max(0, parseFloat(e.target.value) || 0))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="text-xs font-medium text-slate-700">
                  Variación hipotética de demanda ({simDemandVarPct >= 0 ? `+${simDemandVarPct}` : simDemandVarPct}%)
                </label>
                <input
                  type="range"
                  min="-50"
                  max="50"
                  step="5"
                  value={simDemandVarPct}
                  onChange={(e) => setSimDemandVarPct(parseFloat(e.target.value))}
                  className="mt-2 w-full accent-emerald-600"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
              <Card className="p-2.5">
                <span className="text-slate-500 block">Ganancia bruta</span>
                <strong className="text-sm text-emerald-700 tabular-nums">{formatUSD(simMetrics.gp)}</strong>
                <span className="block text-[10px] text-slate-500">
                  Dif: {simMetrics.diffGp >= 0 ? "+" : ""}{formatUSD(simMetrics.diffGp)}
                </span>
              </Card>
              <Card className="p-2.5">
                <span className="text-slate-500 block">Margen / Markup</span>
                <strong className="text-sm tabular-nums">
                  {simMetrics.margin.toFixed(1)}% / {simMetrics.markup.toFixed(1)}%
                </strong>
              </Card>
              <Card className="p-2.5">
                <span className="text-slate-500 block">Ganancia unitaria</span>
                <strong className="text-sm tabular-nums">{formatUSD(simMetrics.unitGp)}</strong>
              </Card>
              <Card className="p-2.5">
                <span className="text-slate-500 block">Unid. p/conservar gan.</span>
                <strong className="text-sm tabular-nums">
                  {simMetrics.unitsToPreserve !== null ? simMetrics.unitsToPreserve.toFixed(1) : "—"}
                </strong>
              </Card>
            </div>

            <div className="h-40">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={simMetrics.scenarios}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(v: number) => formatUSD(v)} />
                  <Bar dataKey="gp" name="Ganancia bruta ($)" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="flex items-start gap-2 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-[11px] text-amber-900">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                No existe evidencia histórica suficiente para estimar elasticidad automática; usa los escenarios manuales antes de aplicar el precio. Aplicar el cambio conservará las ganancias históricas de ventas anteriores.
              </span>
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button variant="outline" onClick={() => setSimProd(null)}>
                Cerrar sin cambiar
              </Button>
              <Button onClick={handleApplySimulatedPrice} disabled={applyingPrice}>
                {applyingPrice ? "Aplicando..." : "Confirmar y aplicar precio al catálogo"}
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

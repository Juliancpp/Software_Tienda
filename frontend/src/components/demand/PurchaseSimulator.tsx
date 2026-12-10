import React, { useMemo, useState } from "react";
import { RotateCcw, SlidersHorizontal } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/Primitives";
import { formatNumberES, formatQty, formatUSD, pluralizeUnit } from "@/lib/format";
import { DemandHorizon, DemandItem } from "@/types/demand";

interface PurchaseSimulatorProps {
  item: DemandItem;
  initialHorizon: DemandHorizon;
}

const HORIZON_MULTIPLIER: Record<DemandHorizon, number> = {
  daily: 1,
  weekly: 7,
  monthly: 30,
};

export function PurchaseSimulator({
  item,
  initialHorizon,
}: PurchaseSimulatorProps) {
  const baseQty = item.recommended_purchase_qty
    ? parseFloat(item.recommended_purchase_qty)
    : 0;
  const baseCost = item.unit_cost ? parseFloat(item.unit_cost) : 0;
  const basePrice = item.unit_sale_price ? parseFloat(item.unit_sale_price) : 0;
  const baseSafetyPct = parseFloat(item.safety_stock_pct || "20");
  const currentStock = parseFloat(item.current_stock || "0");
  const avgDaily = item.avg_daily_demand ? parseFloat(item.avg_daily_demand) : 0;

  const [purchaseQty, setPurchaseQty] = useState<number>(baseQty);
  const [unitCost, setUnitCost] = useState<number>(baseCost);
  const [salePrice, setSalePrice] = useState<number>(basePrice);
  const [horizon, setHorizon] = useState<DemandHorizon>(initialHorizon);
  const [safetyPct, setSafetyPct] = useState<number>(baseSafetyPct);

  const handleReset = () => {
    setPurchaseQty(baseQty);
    setUnitCost(baseCost);
    setSalePrice(basePrice);
    setHorizon(initialHorizon);
    setSafetyPct(baseSafetyPct);
  };

  const sim = useMemo(() => {
    const demandByHorizon =
      horizon === "daily" && item.next_day_demand !== null
        ? parseFloat(item.next_day_demand)
        : horizon === "weekly" && item.next_week_demand !== null
        ? parseFloat(item.next_week_demand)
        : horizon === "monthly" && item.next_month_demand !== null
        ? parseFloat(item.next_month_demand)
        : avgDaily * HORIZON_MULTIPLIER[horizon];

    const safeQty = Math.max(0, Number.isFinite(purchaseQty) ? purchaseQty : 0);
    const safeCost = Math.max(0, Number.isFinite(unitCost) ? unitCost : 0);
    const safePrice = Math.max(0, Number.isFinite(salePrice) ? salePrice : 0);
    const safeSafetyPct = Math.max(0, Number.isFinite(safetyPct) ? safetyPct : 0);

    const resultingStock = Math.max(0, currentStock) + safeQty;
    const investment = safeQty * safeCost;
    const coverageDays = avgDaily > 0 ? resultingStock / avgDaily : null;
    const targetWithSafety =
      demandByHorizon +
      avgDaily * item.lead_time_days +
      (demandByHorizon + avgDaily * item.lead_time_days) * (safeSafetyPct / 100);

    // Ventas proyectadas limitadas estrictamente por demanda prevista y stock disponible
    const sellableUnits = Math.min(demandByHorizon, resultingStock);
    const sellableWithoutBuy = Math.min(demandByHorizon, Math.max(0, currentStock));

    const potentialRevenue = sellableUnits * safePrice;
    const hasCost = safeCost > 0;
    const potentialGrossProfit = hasCost
      ? sellableUnits * (safePrice - safeCost)
      : null;
    const marginPct =
      potentialGrossProfit !== null && potentialRevenue > 0
        ? (potentialGrossProfit / potentialRevenue) * 100
        : null;

    const gpWithoutBuy = hasCost
      ? sellableWithoutBuy * (safePrice - safeCost)
      : null;

    let risk: "high" | "medium" | "low" = "low";
    if (demandByHorizon > 0 && resultingStock < demandByHorizon) {
      risk = "high";
    } else if (demandByHorizon > 0 && resultingStock < targetWithSafety) {
      risk = "medium";
    }

    return {
      demandByHorizon,
      resultingStock,
      investment,
      coverageDays,
      targetWithSafety,
      sellableUnits,
      potentialRevenue,
      potentialGrossProfit,
      marginPct,
      gpWithoutBuy,
      hasCost,
      risk,
    };
  }, [
    purchaseQty,
    unitCost,
    salePrice,
    horizon,
    safetyPct,
    currentStock,
    avgDaily,
    item.next_day_demand,
    item.next_week_demand,
    item.next_month_demand,
    item.lead_time_days,
  ]);

  const maxSliderQty = Math.max(50, Math.ceil((baseQty || 20) * 3));

  return (
    <Card className="p-4 border-emerald-200/70 bg-gradient-to-b from-white to-slate-50/50">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <div className="rounded-lg bg-emerald-50 p-1.5 text-emerald-700">
            <SlidersHorizontal className="h-4 w-4" />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-slate-900">
              Simulador interactivo de compra
            </h4>
            <p className="text-[11px] text-slate-500">
              Escenario temporal — los ajustes aquí no modifican inventario ni precios reales.
            </p>
          </div>
        </div>
        <Button size="sm" variant="outline" onClick={handleReset}>
          <RotateCcw className="h-3.5 w-3.5" />
          Restaurar recomendación
        </Button>
      </div>

      {/* Controles */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mb-4">
        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
          <div className="flex items-center justify-between text-xs mb-1">
            <label className="font-medium text-slate-700">Cantidad a comprar</label>
            <span className="text-[11px] text-slate-500">
              {pluralizeUnit(item.unit, purchaseQty)}
            </span>
          </div>
          <input
            type="number"
            min="0"
            step="1"
            value={purchaseQty}
            onChange={(e) => setPurchaseQty(Math.max(0, parseFloat(e.target.value) || 0))}
            className="w-full rounded-md border border-slate-200 px-2.5 py-1.5 text-sm font-semibold text-slate-900 tabular-nums focus:border-emerald-500 focus:outline-none"
          />
          <input
            type="range"
            min="0"
            max={maxSliderQty}
            step="1"
            value={Math.min(maxSliderQty, purchaseQty)}
            onChange={(e) => setPurchaseQty(parseFloat(e.target.value))}
            className="mt-2 w-full accent-emerald-600"
          />
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
          <label className="block text-xs font-medium text-slate-700 mb-1">
            Costo de adquisición (USD)
          </label>
          <input
            type="number"
            min="0"
            step="0.01"
            value={unitCost}
            onChange={(e) => setUnitCost(Math.max(0, parseFloat(e.target.value) || 0))}
            className="w-full rounded-md border border-slate-200 px-2.5 py-1.5 text-sm tabular-nums focus:border-emerald-500 focus:outline-none"
          />
          <p className="mt-1 text-[10px] text-slate-400">
            Vigente: {item.unit_cost ? formatUSD(item.unit_cost) : "No registrado"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
          <label className="block text-xs font-medium text-slate-700 mb-1">
            Precio de venta (USD)
          </label>
          <input
            type="number"
            min="0"
            step="0.01"
            value={salePrice}
            onChange={(e) => setSalePrice(Math.max(0, parseFloat(e.target.value) || 0))}
            className="w-full rounded-md border border-slate-200 px-2.5 py-1.5 text-sm tabular-nums focus:border-emerald-500 focus:outline-none"
          />
          <p className="mt-1 text-[10px] text-slate-400">
            Vigente: {item.unit_sale_price ? formatUSD(item.unit_sale_price) : "No registrado"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
          <label className="block text-xs font-medium text-slate-700 mb-1">
            Horizonte simulado
          </label>
          <select
            value={horizon}
            onChange={(e) => setHorizon(e.target.value as DemandHorizon)}
            className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-emerald-500 focus:outline-none"
          >
            <option value="daily">Diario (1 día)</option>
            <option value="weekly">Semanal (7 días)</option>
            <option value="monthly">Mensual (30 días)</option>
          </select>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-2.5 sm:col-span-2">
          <div className="flex items-center justify-between text-xs mb-1">
            <label className="font-medium text-slate-700">Stock de seguridad (%)</label>
            <span className="font-semibold text-slate-900 tabular-nums">{safetyPct}%</span>
          </div>
          <input
            type="range"
            min="0"
            max="100"
            step="5"
            value={safetyPct}
            onChange={(e) => setSafetyPct(parseFloat(e.target.value))}
            className="mt-1.5 w-full accent-emerald-600"
          />
          <p className="mt-1 text-[10px] text-slate-500">
            Objetivo sugerido con seguridad: {formatQty(sim.targetWithSafety, item.unit)}
          </p>
        </div>
      </div>

      {/* Resultados inmediatos */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
        <div className="rounded-lg border border-slate-200/80 bg-white p-2.5">
          <span className="text-[11px] text-slate-500 block">Inversión necesaria</span>
          <span className="text-sm font-semibold text-slate-900 tabular-nums">
            {sim.hasCost ? formatUSD(sim.investment) : "Ingresa costo"}
          </span>
        </div>
        <div className="rounded-lg border border-slate-200/80 bg-white p-2.5">
          <span className="text-[11px] text-slate-500 block">Inventario resultante</span>
          <span className="text-sm font-semibold text-slate-900 tabular-nums">
            {formatQty(sim.resultingStock, item.unit)}
          </span>
        </div>
        <div className="rounded-lg border border-slate-200/80 bg-white p-2.5">
          <span className="text-[11px] text-slate-500 block">Cobertura estimada</span>
          <span className="text-sm font-semibold text-slate-900 tabular-nums">
            {sim.coverageDays !== null ? `${formatNumberES(sim.coverageDays, 1)} días` : "—"}
          </span>
        </div>
        <div className="rounded-lg border border-slate-200/80 bg-white p-2.5">
          <span className="text-[11px] text-slate-500 block">Riesgo de agotamiento</span>
          <div className="mt-0.5">
            <Badge
              variant={
                sim.risk === "high"
                  ? "danger"
                  : sim.risk === "medium"
                  ? "warning"
                  : "success"
              }
            >
              {sim.risk === "high"
                ? "Alto (quiebre probable)"
                : sim.risk === "medium"
                ? "Medio (bajo seguridad)"
                : "Bajo (cubierto)"}
            </Badge>
          </div>
        </div>
        <div className="rounded-lg border border-slate-200/80 bg-white p-2.5">
          <span className="text-[11px] text-slate-500 block">Unidades vendibles</span>
          <span className="text-sm font-semibold text-slate-900 tabular-nums">
            {sim.sellableUnits.toFixed(1)} / {sim.demandByHorizon.toFixed(1)}
          </span>
        </div>
        <div className="rounded-lg border border-slate-200/80 bg-white p-2.5">
          <span className="text-[11px] text-slate-500 block">Ingresos potenciales</span>
          <span className="text-sm font-semibold text-slate-900 tabular-nums">
            {formatUSD(sim.potentialRevenue)}
          </span>
        </div>
        <div className="rounded-lg border border-emerald-200/80 bg-emerald-50/40 p-2.5">
          <span className="text-[11px] text-emerald-800 block">Ganancia bruta potencial</span>
          <span className="text-sm font-semibold text-emerald-700 tabular-nums">
            {sim.potentialGrossProfit !== null
              ? formatUSD(sim.potentialGrossProfit)
              : "Costo no definido"}
          </span>
        </div>
        <div className="rounded-lg border border-slate-200/80 bg-white p-2.5">
          <span className="text-[11px] text-slate-500 block">Margen bruto</span>
          <span className="text-sm font-semibold text-slate-900 tabular-nums">
            {sim.marginPct !== null ? `${sim.marginPct.toFixed(1)}%` : "—"}
          </span>
        </div>
      </div>

      {sim.gpWithoutBuy !== null && sim.potentialGrossProfit !== null && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-100/80 px-3 py-2 text-xs text-slate-700">
          <span>
            Sin compra: ganancia bruta potencial{" "}
            <strong className="tabular-nums">{formatUSD(sim.gpWithoutBuy)}</strong>
          </span>
          <span>
            Diferencia por reponer:{" "}
            <strong
              className={
                sim.potentialGrossProfit - sim.gpWithoutBuy >= 0
                  ? "text-emerald-700 tabular-nums"
                  : "text-red-700 tabular-nums"
              }
            >
              {sim.potentialGrossProfit - sim.gpWithoutBuy >= 0 ? "+" : ""}
              {formatUSD(sim.potentialGrossProfit - sim.gpWithoutBuy)}
            </strong>
          </span>
        </div>
      )}
    </Card>
  );
}

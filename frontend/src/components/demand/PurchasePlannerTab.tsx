import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  CheckSquare,
  Download,
  FilePlus2,
  FileSpreadsheet,
  Info,
  Layers,
  List,
  ShoppingCart,
  Sparkles,
  Square,
  Truck,
  Wallet,
} from "lucide-react";
import { Badge, Button, Card, EmptyState } from "@/components/ui/Primitives";
import { statusBadgeVariant } from "@/components/demand/ProductDetailDrawer";
import { useToast } from "@/components/ui/Toast";
import { apiFetch, getExportUrl } from "@/lib/api";
import { formatNumberES, formatQty, formatUSD } from "@/lib/format";
import { DemandHorizon, DemandItem } from "@/types/demand";

interface PurchasePlannerTabProps {
  items: DemandItem[];
  storeIdParam: string;
  horizon: DemandHorizon;
  referenceDate: string;
  onOpenDetail: (item: DemandItem) => void;
}

function itemKey(it: DemandItem) {
  return `${it.store_id}:${it.product_id}`;
}

export function PurchasePlannerTab({
  items,
  storeIdParam,
  horizon,
  referenceDate,
  onOpenDetail,
}: PurchasePlannerTabProps) {
  const restockItems = useMemo(
    () =>
      items.filter(
        (it) =>
          it.recommended_purchase_qty !== null &&
          parseFloat(it.recommended_purchase_qty) > 0
      ),
    [items]
  );

  const navigate = useNavigate();
  const { toast } = useToast();
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());
  const [groupBySupplier, setGroupBySupplier] = useState(true);
  const [budgetStr, setBudgetStr] = useState("");
  const [creatingOrders, setCreatingOrders] = useState(false);

  const handleGeneratePurchaseOrders = async () => {
    const selectedItems = restockItems.filter((it) => selectedKeys.has(itemKey(it)));
    if (selectedItems.length === 0) {
      toast("Selecciona al menos un producto para generar órdenes", "error");
      return;
    }
    setCreatingOrders(true);
    try {
      const res = await apiFetch<{ created_count: number; skipped_no_supplier: number }>(
        "/purchasing/orders/from-demand/",
        {
          method: "POST",
          body: JSON.stringify({
            items: selectedItems.map((it) => ({
              store_id: it.store_id,
              supplier_id: it.supplier_id,
              product_id: it.product_id,
              quantity: it.recommended_purchase_qty,
              unit_cost: it.unit_cost,
            })),
          }),
        }
      );
      if (res.created_count === 0) {
        toast(
          "Ninguno de los productos seleccionados tiene proveedor asignado. Asigna un proveedor primero.",
          "error"
        );
      } else {
        toast(
          `${res.created_count} orden(es) de compra en borrador creadas` +
            (res.skipped_no_supplier > 0
              ? ` (${res.skipped_no_supplier} producto(s) omitidos sin proveedor)`
              : "")
        );
        navigate("/purchases");
      }
    } catch (err) {
      toast(
        err instanceof Error ? err.message : "Error generando órdenes de compra",
        "error"
      );
    } finally {
      setCreatingOrders(false);
    }
  };

  useEffect(() => {
    setSelectedKeys(new Set(restockItems.map(itemKey)));
  }, [restockItems]);

  const toggleKey = (k: string) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });
  };

  const selectAll = () => setSelectedKeys(new Set(restockItems.map(itemKey)));
  const selectUrgentOnly = () =>
    setSelectedKeys(
      new Set(
        restockItems
          .filter((it) => it.recommendation_status === "urgent_purchase")
          .map(itemKey)
      )
    );
  const clearSelection = () => setSelectedKeys(new Set());

  const budgetValue = useMemo(() => {
    const parsed = parseFloat(budgetStr);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  }, [budgetStr]);

  const suggestWithinBudget = () => {
    if (budgetValue === null) return;
    // Priorización heurística: riesgo de agotamiento -> demanda/ganancia potencial
    const ranked = [...restockItems].sort((a, b) => {
      if (a.recommendation_priority !== b.recommendation_priority) {
        return a.recommendation_priority - b.recommendation_priority;
      }
      const gpA = a.gross_profit_with_restock
        ? parseFloat(a.gross_profit_with_restock)
        : 0;
      const gpB = b.gross_profit_with_restock
        ? parseFloat(b.gross_profit_with_restock)
        : 0;
      if (gpB !== gpA) return gpB - gpA;
      const demA = a.horizon_demand ? parseFloat(a.horizon_demand) : 0;
      const demB = b.horizon_demand ? parseFloat(b.horizon_demand) : 0;
      return demB - demA;
    });

    const chosen = new Set<string>();
    let acc = 0;
    for (const it of ranked) {
      const inv = it.replenishment_investment
        ? parseFloat(it.replenishment_investment)
        : 0;
      if (inv <= 0) {
        chosen.add(itemKey(it));
        continue;
      }
      if (acc + inv <= budgetValue) {
        chosen.add(itemKey(it));
        acc += inv;
      }
    }
    setSelectedKeys(chosen);
  };

  const totals = useMemo(() => {
    let selectedInvestment = 0;
    let totalInvestment = 0;
    let selectedPotentialProfit = 0;
    let selectedCount = 0;
    let unknownCostSelected = 0;

    for (const it of restockItems) {
      const inv = it.replenishment_investment
        ? parseFloat(it.replenishment_investment)
        : 0;
      totalInvestment += inv;
      if (selectedKeys.has(itemKey(it))) {
        selectedCount += 1;
        selectedInvestment += inv;
        if (!it.cost_known) unknownCostSelected += 1;
        if (it.gross_profit_with_restock) {
          selectedPotentialProfit += parseFloat(it.gross_profit_with_restock);
        }
      }
    }
    return {
      selectedInvestment,
      totalInvestment,
      selectedPotentialProfit,
      selectedCount,
      unknownCostSelected,
    };
  }, [restockItems, selectedKeys]);

  const grouped = useMemo(() => {
    const map = new Map<
      string,
      { supplierLabel: string; items: DemandItem[]; subtotal: number }
    >();
    for (const it of restockItems) {
      const label = it.supplier_name
        ? `${it.supplier_code ? `${it.supplier_code} · ` : ""}${it.supplier_name}`
        : "Sin proveedor asignado";
      const entry = map.get(label) || {
        supplierLabel: label,
        items: [],
        subtotal: 0,
      };
      entry.items.push(it);
      if (selectedKeys.has(itemKey(it)) && it.replenishment_investment) {
        entry.subtotal += parseFloat(it.replenishment_investment);
      }
      map.set(label, entry);
    }
    return Array.from(map.values()).sort((a, b) =>
      a.supplierLabel.localeCompare(b.supplierLabel)
    );
  }, [restockItems, selectedKeys]);

  const buildExportLink = (fmt: "xlsx" | "csv") => {
    const params = new URLSearchParams();
    if (storeIdParam) params.set("store_id", storeIdParam);
    params.set("horizon", horizon);
    if (referenceDate) params.set("reference_date", referenceDate);
    params.set("export_format", fmt);
    if (selectedKeys.size > 0) {
      params.set("selected", Array.from(selectedKeys).join(","));
    }
    return getExportUrl(`/analytics/demand/purchase-plan/export/?${params.toString()}`);
  };

  if (restockItems.length === 0) {
    return (
      <EmptyState
        icon={ShoppingCart}
        title="Sin reposiciones pendientes en este filtro"
        description="Ninguno de los productos mostrados requiere compra adicional para el horizonte y stock de seguridad actuales."
      />
    );
  }

  const budgetDiff =
    budgetValue !== null ? budgetValue - totals.selectedInvestment : null;
  const budgetPct =
    budgetValue !== null
      ? Math.min(100, (totals.selectedInvestment / budgetValue) * 100)
      : 0;

  const renderRows = (list: DemandItem[]) => (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead className="bg-slate-50/90 text-[11px] uppercase tracking-wider text-slate-500 border-b border-slate-200/80">
          <tr>
            <th className="px-3 py-2.5 w-9" />
            <th className="px-3 py-2.5 font-medium">Producto</th>
            {!groupBySupplier && (
              <th className="px-3 py-2.5 font-medium hidden md:table-cell">
                Proveedor
              </th>
            )}
            <th className="px-3 py-2.5 font-medium text-right">Stock</th>
            <th className="px-3 py-2.5 font-medium text-right">Compra sug.</th>
            <th className="px-3 py-2.5 font-medium text-right hidden sm:table-cell">
              Costo u.
            </th>
            <th className="px-3 py-2.5 font-medium text-right">Inversión</th>
            <th className="px-3 py-2.5 font-medium text-right hidden lg:table-cell">
              Ganancia pot.
            </th>
            <th className="px-3 py-2.5 font-medium">Prioridad</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {list.map((it) => {
            const k = itemKey(it);
            const checked = selectedKeys.has(k);
            return (
              <tr
                key={k}
                className={`transition-colors ${
                  checked ? "bg-emerald-50/25 hover:bg-emerald-50/45" : "hover:bg-slate-50"
                }`}
              >
                <td className="px-3 py-2.5">
                  <button
                    type="button"
                    onClick={() => toggleKey(k)}
                    className="text-slate-500 hover:text-emerald-700"
                    aria-label={`Seleccionar ${it.name}`}
                  >
                    {checked ? (
                      <CheckSquare className="h-4 w-4 text-emerald-600" />
                    ) : (
                      <Square className="h-4 w-4 text-slate-300" />
                    )}
                  </button>
                </td>
                <td className="px-3 py-2.5">
                  <button
                    type="button"
                    onClick={() => onOpenDetail(it)}
                    className="text-left hover:text-emerald-700 transition-colors"
                  >
                    <span className="font-mono text-[10px] text-slate-400 mr-1.5">
                      {it.sku}
                    </span>
                    <span className="font-medium text-slate-900">{it.name}</span>
                    <span className="block text-[10px] text-slate-400">
                      {it.store_code} · {it.store_name}
                    </span>
                  </button>
                </td>
                {!groupBySupplier && (
                  <td className="px-3 py-2.5 text-slate-600 hidden md:table-cell">
                    {it.supplier_name || "Sin proveedor"}
                  </td>
                )}
                <td className="px-3 py-2.5 text-right tabular-nums text-slate-700">
                  {formatNumberES(it.current_stock)}
                </td>
                <td className="px-3 py-2.5 text-right font-semibold text-emerald-700 tabular-nums whitespace-nowrap">
                  {formatQty(it.recommended_purchase_qty, it.unit)}
                </td>
                <td className="px-3 py-2.5 text-right tabular-nums text-slate-600 hidden sm:table-cell">
                  {it.cost_known ? formatUSD(it.unit_cost) : "No disp."}
                </td>
                <td className="px-3 py-2.5 text-right font-semibold text-slate-900 tabular-nums">
                  {formatUSD(it.replenishment_investment)}
                </td>
                <td className="px-3 py-2.5 text-right text-emerald-700 font-medium tabular-nums hidden lg:table-cell">
                  {formatUSD(it.gross_profit_with_restock)}
                </td>
                <td className="px-3 py-2.5">
                  <Badge variant={statusBadgeVariant(it.recommendation_status)}>
                    {it.recommendation_label}
                  </Badge>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );

  return (
    <div className="space-y-4">
      {/* Barra superior de presupuesto, selección y exportación */}
      <Card className="p-4 space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-end">
          <div className="lg:col-span-4">
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Presupuesto disponible (USD)
            </label>
            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <Wallet className="h-4 w-4 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  type="number"
                  min="0"
                  step="1"
                  placeholder="Ej. 250.00"
                  value={budgetStr}
                  onChange={(e) => setBudgetStr(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 pl-8 pr-3 py-2 text-sm tabular-nums focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <Button
                size="sm"
                variant="outline"
                disabled={budgetValue === null}
                onClick={suggestWithinBudget}
                title="Prioriza productos urgentes, con mayor demanda y ganancia potencial dentro del presupuesto"
              >
                <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
                Priorizar
              </Button>
            </div>
          </div>

          <div className="lg:col-span-4 grid grid-cols-2 gap-2.5">
            <div className="rounded-lg bg-slate-50 px-3 py-2 border border-slate-200/70">
              <span className="text-[11px] text-slate-500 block">
                Inversión seleccionada ({totals.selectedCount})
              </span>
              <span className="text-base font-semibold text-slate-900 tabular-nums">
                {formatUSD(totals.selectedInvestment)}
              </span>
            </div>
            <div className="rounded-lg bg-emerald-50/60 px-3 py-2 border border-emerald-200/70">
              <span className="text-[11px] text-emerald-800 block">
                Ganancia bruta potencial
              </span>
              <span className="text-base font-semibold text-emerald-700 tabular-nums">
                {formatUSD(totals.selectedPotentialProfit)}
              </span>
            </div>
          </div>

          <div className="lg:col-span-4 flex flex-wrap items-center justify-end gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={creatingOrders || totals.selectedCount === 0}
              onClick={handleGeneratePurchaseOrders}
              title="Agrupa los productos seleccionados por proveedor y crea órdenes de compra editables en estado Borrador"
            >
              <FilePlus2 className="h-3.5 w-3.5 text-brand-600" />
              {creatingOrders ? "Generando..." : "Generar órdenes"}
            </Button>
            <a
              href={buildExportLink("csv")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors"
            >
              <Download className="h-3.5 w-3.5" />
              CSV
            </a>
            <a
              href={buildExportLink("xlsx")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-medium text-white hover:bg-emerald-700 transition-colors shadow-sm"
            >
              <FileSpreadsheet className="h-3.5 w-3.5" />
              Exportar Excel
            </a>
          </div>
        </div>

        {/* Comparador visual contra presupuesto */}
        {budgetValue !== null && budgetDiff !== null && (
          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-1.5">
            <div className="flex flex-wrap items-center justify-between text-xs gap-2">
              <span className="font-medium text-slate-700">
                Uso de presupuesto: {formatUSD(totals.selectedInvestment)} de{" "}
                {formatUSD(budgetValue)}
              </span>
              <span
                className={`font-semibold tabular-nums ${
                  budgetDiff >= 0 ? "text-emerald-700" : "text-red-700"
                }`}
              >
                {budgetDiff >= 0
                  ? `Saldo disponible: ${formatUSD(budgetDiff)}`
                  : `Excede presupuesto por ${formatUSD(Math.abs(budgetDiff))}`}
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-slate-200 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-200 ${
                  budgetDiff >= 0 ? "bg-emerald-500" : "bg-red-500"
                }`}
                style={{ width: `${budgetPct}%` }}
              />
            </div>
            <p className="text-[11px] text-slate-500">
              La sugerencia por presupuesto prioriza productos con riesgo de agotamiento, alta demanda y mayor ganancia bruta estimada como guía práctica (no constituye una optimización matemática exacta).
            </p>
          </div>
        )}

        {/* Acciones de selección y agrupación */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
          <div className="flex flex-wrap items-center gap-1.5">
            <Button size="sm" variant="ghost" onClick={selectAll}>
              Seleccionar todos ({restockItems.length})
            </Button>
            <Button size="sm" variant="ghost" onClick={selectUrgentOnly}>
              Solo urgentes
            </Button>
            <Button size="sm" variant="ghost" onClick={clearSelection}>
              Limpiar
            </Button>
          </div>

          <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setGroupBySupplier(true)}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
                groupBySupplier
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              Por proveedor
            </button>
            <button
              type="button"
              onClick={() => setGroupBySupplier(false)}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
                !groupBySupplier
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <List className="h-3.5 w-3.5" />
              Lista consolidada
            </button>
          </div>
        </div>
      </Card>

      {/* Aviso explícito de no ejecución automática */}
      <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
        <Info className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
        <span>
          Este planificador consolida sugerencias para preparar pedidos a proveedores.{" "}
          <strong>No registra compras ni modifica el inventario automáticamente.</strong>
          {totals.unknownCostSelected > 0 &&
            ` (${totals.unknownCostSelected} producto(s) seleccionado(s) no tienen costo registrado.)`}
        </span>
      </div>

      {/* Tablas agrupadas o plana */}
      {groupBySupplier ? (
        <div className="space-y-3.5">
          {grouped.map((g) => (
            <Card key={g.supplierLabel} className="overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50/80 border-b border-slate-200/80 px-4 py-2.5">
                <div className="flex items-center gap-2">
                  <Truck className="h-4 w-4 text-slate-500" />
                  <h4 className="text-sm font-semibold text-slate-900">
                    {g.supplierLabel}
                  </h4>
                  <Badge variant="neutral">{g.items.length} prod.</Badge>
                </div>
                <span className="text-xs font-medium text-slate-600">
                  Inversión seleccionada:{" "}
                  <strong className="text-slate-900 tabular-nums">
                    {formatUSD(g.subtotal)}
                  </strong>
                </span>
              </div>
              {renderRows(g.items)}
            </Card>
          ))}
        </div>
      ) : (
        <Card className="overflow-hidden">{renderRows(restockItems)}</Card>
      )}
    </div>
  );
}

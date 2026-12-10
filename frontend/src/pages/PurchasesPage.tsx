import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  FileDown,
  PackageCheck,
  Plus,
  Send,
  ShoppingBag,
  Truck,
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
import { apiFetch, getExportUrl } from "@/lib/api";
import { formatNumberES, formatUSD } from "@/lib/format";

interface OrderItem {
  id: number;
  product: number;
  product_sku: string;
  product_name: string;
  quantity_ordered: string;
  quantity_received: string;
  quantity_pending: string;
  unit_cost: string;
  line_total: string;
}

interface PurchaseOrder {
  id: number;
  order_number: string;
  store_code: string;
  store_name: string;
  supplier_name: string;
  status: string;
  status_display: string;
  order_date: string;
  expected_delivery_date: string | null;
  total: string;
  notes: string;
  items: OrderItem[];
}

interface SupplierEval {
  supplier_id: number;
  supplier_code: string;
  supplier_name: string;
  configured_delivery_days: number;
  supplied_products_count: number;
  total_orders: number;
  received_orders: number;
  incomplete_orders: number;
  on_time_deliveries: number;
  fulfillment_pct: string | null;
  avg_delay_days: string | null;
  avg_cost_variation_pct: string | null;
  has_history: boolean;
}

export function PurchasesPage() {
  const { selectedStoreId, stores } = useAuth();
  const { toast } = useToast();

  const [tab, setTab] = useState<"orders" | "compare" | "evaluation">("orders");
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [evaluations, setEvaluations] = useState<SupplierEval[]>([]);
  const [products, setProducts] = useState<{ id: number; sku: string; name: string; cost_price: string }[]>([]);
  const [suppliers, setSuppliers] = useState<{ id: number; code: string; name: string }[]>([]);
  const [loading, setLoading] = useState(true);

  // Comparador de proveedores
  const [compareProdId, setCompareProdId] = useState<string>("");
  const [comparison, setComparison] = useState<{
    product_name: string;
    options: {
      id: number;
      supplier_name: string;
      unit_cost: string;
      commercial_unit: string;
      min_order_qty: string;
      lead_time_days: number;
      is_available: boolean;
      fulfillment_pct: string | null;
      recommended: boolean;
      recommendation_reason: string;
    }[];
  } | null>(null);

  // Modal nueva orden
  const [createOpen, setCreateOpen] = useState(false);
  const [newOrder, setNewOrder] = useState({
    store_id: "",
    supplier_id: "",
    product_id: "",
    quantity_ordered: "10",
    unit_cost: "",
    notes: "",
  });

  // Modal recepción parcial/total
  const [receiveOrder, setReceiveOrder] = useState<PurchaseOrder | null>(null);
  const [recLines, setRecLines] = useState<
    Record<number, { qty: string; cost: string; lot: string; exp: string }>
  >({});
  const [receiving, setReceiving] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const storeQ = selectedStoreId ? `?store_id=${selectedStoreId}` : "";
      const [ordRes, evalRes, prodRes, supRes] = await Promise.all([
        apiFetch<PurchaseOrder[]>(`/purchasing/orders/${storeQ}`),
        apiFetch<{ suppliers: SupplierEval[] }>(`/purchasing/suppliers-evaluation/${storeQ}`),
        apiFetch<{ id: number; sku: string; name: string; cost_price: string }[]>("/products/?active=true"),
        apiFetch<{ id: number; code: string; name: string }[]>("/suppliers/"),
      ]);
      setOrders(ordRes);
      setEvaluations(evalRes.suppliers || []);
      setProducts(prodRes);
      setSuppliers(supRes);
      if (!compareProdId && prodRes[0]) {
        setCompareProdId(String(prodRes[0].id));
      }
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando compras", "error");
    } finally {
      setLoading(false);
    }
  }, [selectedStoreId, toast, compareProdId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (tab !== "compare" || !compareProdId) return;
    apiFetch<typeof comparison>(
      `/purchasing/compare/${compareProdId}/?store_id=${selectedStoreId || "all"}`
    )
      .then(setComparison)
      .catch(() => setComparison(null));
  }, [tab, compareProdId, selectedStoreId]);

  const handleCreateOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const storeId =
        newOrder.store_id ||
        (selectedStoreId && selectedStoreId !== "all"
          ? selectedStoreId
          : stores[0]
          ? String(stores[0].id)
          : "");
      await apiFetch("/purchasing/orders/", {
        method: "POST",
        body: JSON.stringify({
          store_id: Number(storeId),
          supplier_id: Number(newOrder.supplier_id || suppliers[0]?.id),
          notes: newOrder.notes,
          items: [
            {
              product_id: Number(newOrder.product_id || products[0]?.id),
              quantity_ordered: newOrder.quantity_ordered,
              unit_cost: newOrder.unit_cost || undefined,
            },
          ],
        }),
      });
      toast("Orden de compra creada en borrador (inventario sin cambios hasta recepción)");
      setCreateOpen(false);
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error creando orden", "error");
    }
  };

  const handleOrderAction = async (id: number, action: "confirm" | "send" | "cancel") => {
    try {
      await apiFetch(`/purchasing/orders/${id}/${action}/`, { method: "POST" });
      toast("Estado de orden actualizado");
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error actualizando orden", "error");
    }
  };

  const openReceive = (po: PurchaseOrder) => {
    setReceiveOrder(po);
    const init: Record<number, { qty: string; cost: string; lot: string; exp: string }> = {};
    po.items.forEach((it) => {
      init[it.id] = {
        qty: it.quantity_pending,
        cost: it.unit_cost,
        lot: "",
        exp: "",
      };
    });
    setRecLines(init);
  };

  const handleConfirmReceive = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!receiveOrder) return;
    setReceiving(true);
    try {
      const idempotencyKey =
        typeof crypto !== "undefined" && crypto.randomUUID
          ? crypto.randomUUID()
          : `rec-${Date.now()}-${Math.random()}`;
      await apiFetch(`/purchasing/orders/${receiveOrder.id}/receive/`, {
        method: "POST",
        body: JSON.stringify({
          idempotency_key: idempotencyKey,
          items: Object.entries(recLines).map(([oiId, v]) => ({
            order_item_id: Number(oiId),
            quantity_received: v.qty,
            actual_unit_cost: v.cost,
            lot_number: v.lot,
            expiration_date: v.exp || null,
          })),
        }),
      });
      toast("Mercadería recibida e inventario actualizado atómicamente");
      setReceiveOrder(null);
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error recibiendo orden", "error");
    } finally {
      setReceiving(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Compras, recepciones y proveedores
          </h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Órdenes de compra trazables, recepciones parciales con lotes, comparador y evaluación real de proveedores.
          </p>
        </div>
        <Button size="sm" onClick={() => setCreateOpen(true)}>
          <Plus className="h-4 w-4" /> Nueva orden de compra
        </Button>
      </div>

      <div className="flex items-center gap-1 border-b border-slate-200">
        {[
          { id: "orders", label: `Órdenes y recepciones (${orders.length})` },
          { id: "compare", label: "Comparador de proveedores" },
          { id: "evaluation", label: "Evaluación de desempeño" },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id as typeof tab)}
            className={`border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors ${
              tab === t.id
                ? "border-emerald-600 text-emerald-700"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <Skeleton className="h-64" />
      ) : tab === "orders" ? (
        orders.length === 0 ? (
          <EmptyState
            icon={ShoppingBag}
            title="Sin órdenes de compra registradas"
            description="Crea una orden manual o genera borradores agrupados por proveedor desde Inteligencia de demanda."
            action={
              <Button size="sm" onClick={() => setCreateOpen(true)}>
                Crear primera orden
              </Button>
            }
          />
        ) : (
          <div className="space-y-3">
            {orders.map((po) => (
              <Card key={po.id} className="p-4 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm font-bold text-slate-900">
                        {po.order_number}
                      </span>
                      <Badge
                        variant={
                          po.status === "received"
                            ? "success"
                            : po.status === "cancelled"
                            ? "danger"
                            : po.status === "partially_received"
                            ? "warning"
                            : "info"
                        }
                      >
                        {po.status_display}
                      </Badge>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-600">
                      {po.supplier_name} → {po.store_code} ({po.store_name}) · Emisión:{" "}
                      {po.order_date}
                      {po.expected_delivery_date
                        ? ` · Entrega est.: ${po.expected_delivery_date}`
                        : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-base font-bold text-slate-900 tabular-nums mr-2">
                      {formatUSD(po.total)}
                    </span>
                    <a href={getExportUrl(`/purchasing/orders/${po.id}/pdf/`)}>
                      <Button size="sm" variant="outline">
                        <FileDown className="h-3.5 w-3.5" /> PDF
                      </Button>
                    </a>
                    {po.status === "draft" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleOrderAction(po.id, "confirm")}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Confirmar
                      </Button>
                    )}
                    {(po.status === "draft" || po.status === "confirmed") && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleOrderAction(po.id, "send")}
                      >
                        <Send className="h-3.5 w-3.5" /> Enviar
                      </Button>
                    )}
                    {(po.status === "confirmed" ||
                      po.status === "sent" ||
                      po.status === "partially_received") && (
                      <Button size="sm" onClick={() => openReceive(po)}>
                        <PackageCheck className="h-3.5 w-3.5" /> Recibir
                      </Button>
                    )}
                  </div>
                </div>
                <div className="overflow-x-auto border-t border-slate-100 pt-2">
                  <table className="w-full text-left text-xs">
                    <thead className="text-slate-500">
                      <tr>
                        <th className="py-1 font-medium">Producto</th>
                        <th className="py-1 font-medium text-right">Pedido</th>
                        <th className="py-1 font-medium text-right">Recibido</th>
                        <th className="py-1 font-medium text-right">Pendiente</th>
                        <th className="py-1 font-medium text-right">Costo u.</th>
                        <th className="py-1 font-medium text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {po.items.map((it) => (
                        <tr key={it.id}>
                          <td className="py-1.5 font-medium text-slate-800">
                            {it.product_sku} · {it.product_name}
                          </td>
                          <td className="py-1.5 text-right tabular-nums">
                            {formatNumberES(it.quantity_ordered)}
                          </td>
                          <td className="py-1.5 text-right tabular-nums text-emerald-700">
                            {formatNumberES(it.quantity_received)}
                          </td>
                          <td className="py-1.5 text-right tabular-nums text-amber-700">
                            {formatNumberES(it.quantity_pending)}
                          </td>
                          <td className="py-1.5 text-right tabular-nums">
                            {formatUSD(it.unit_cost)}
                          </td>
                          <td className="py-1.5 text-right tabular-nums font-medium">
                            {formatUSD(it.line_total)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            ))}
          </div>
        )
      ) : tab === "compare" ? (
        <div className="space-y-4">
          <Card className="p-3.5 flex flex-wrap items-center gap-3">
            <label className="text-xs font-medium text-slate-700">Producto a comparar:</label>
            <select
              value={compareProdId}
              onChange={(e) => setCompareProdId(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium"
            >
              {products.map((p) => (
                <option key={p.id} value={String(p.id)}>
                  {p.sku} · {p.name}
                </option>
              ))}
            </select>
          </Card>

          {!comparison || comparison.options.length === 0 ? (
            <EmptyState
              icon={Truck}
              title="Sin múltiples proveedores asociados a este producto"
              description="Asocia proveedores con costo, plazo y mínimo de compra vía API o en Compras para compararlos."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {comparison.options.map((opt) => (
                <Card
                  key={opt.id}
                  className={`p-4 space-y-2 ${
                    opt.recommended ? "border-emerald-400 ring-1 ring-emerald-500/20" : ""
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-semibold text-slate-900">{opt.supplier_name}</h4>
                    {opt.recommended && <Badge variant="success">Recomendado</Badge>}
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div>
                      <span className="text-slate-500 block">Costo</span>
                      <strong className="tabular-nums">{formatUSD(opt.unit_cost)}</strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Plazo</span>
                      <strong>{opt.lead_time_days} día(s)</strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Mínimo</span>
                      <strong className="tabular-nums">
                        {formatNumberES(opt.min_order_qty)} {opt.commercial_unit}
                      </strong>
                    </div>
                  </div>
                  {opt.recommendation_reason && (
                    <p className="text-xs text-emerald-800 bg-emerald-50 rounded-lg px-2.5 py-1.5">
                      {opt.recommendation_reason}
                    </p>
                  )}
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-3.5 py-2.5 font-semibold">Proveedor</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Órdenes</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Recibidas</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Puntuales</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Cumplimiento</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Retraso prom.</th>
                  <th className="px-3.5 py-2.5 font-semibold text-right">Var. costos</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {evaluations.map((e) => (
                  <tr key={e.supplier_id} className="hover:bg-slate-50">
                    <td className="px-3.5 py-2.5 font-medium text-slate-900">
                      {e.supplier_code} · {e.supplier_name}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{e.total_orders}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{e.received_orders}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{e.on_time_deliveries}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">
                      {e.fulfillment_pct !== null ? `${e.fulfillment_pct}%` : "Sin historial"}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums">
                      {e.avg_delay_days !== null ? `${e.avg_delay_days} d` : "—"}
                    </td>
                    <td className="px-3.5 py-2.5 text-right tabular-nums">
                      {e.avg_cost_variation_pct !== null ? `${e.avg_cost_variation_pct}%` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Modal crear orden */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Nueva orden de compra (Borrador)">
        <form onSubmit={handleCreateOrder} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-700">Tienda destino</label>
              <select
                value={newOrder.store_id || (stores[0] ? String(stores[0].id) : "")}
                onChange={(e) => setNewOrder({ ...newOrder, store_id: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {stores.map((s) => (
                  <option key={s.id} value={String(s.id)}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Proveedor</label>
              <select
                value={newOrder.supplier_id || (suppliers[0] ? String(suppliers[0].id) : "")}
                onChange={(e) => setNewOrder({ ...newOrder, supplier_id: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {suppliers.map((s) => (
                  <option key={s.id} value={String(s.id)}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div className="col-span-2">
              <label className="text-xs font-medium text-slate-700">Producto</label>
              <select
                value={newOrder.product_id || (products[0] ? String(products[0].id) : "")}
                onChange={(e) => setNewOrder({ ...newOrder, product_id: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {products.map((p) => (
                  <option key={p.id} value={String(p.id)}>
                    {p.sku} · {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Cantidad</label>
              <input
                type="number"
                min="1"
                step="1"
                required
                value={newOrder.quantity_ordered}
                onChange={(e) => setNewOrder({ ...newOrder, quantity_ordered: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
              />
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Observaciones</label>
            <input
              value={newOrder.notes}
              onChange={(e) => setNewOrder({ ...newOrder, notes: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit">Crear borrador</Button>
          </div>
        </form>
      </Modal>

      {/* Modal recepción parcial/total */}
      <Modal
        open={Boolean(receiveOrder)}
        onClose={() => setReceiveOrder(null)}
        title={receiveOrder ? `Recibir mercadería · ${receiveOrder.order_number}` : "Recibir"}
        subtitle="Registra cantidades recibidas, costo real y opcionalmente lote y fecha de vencimiento."
        maxWidthClass="max-w-2xl"
      >
        {receiveOrder && (
          <form onSubmit={handleConfirmReceive} className="space-y-3">
            {receiveOrder.items.map((it) => {
              const row = recLines[it.id] || { qty: "0", cost: it.unit_cost, lot: "", exp: "" };
              return (
                <div key={it.id} className="rounded-xl border border-slate-200 p-3 space-y-2 text-xs">
                  <div className="flex justify-between font-semibold text-slate-900">
                    <span>{it.product_sku} · {it.product_name}</span>
                    <span>Pendiente: {formatNumberES(it.quantity_pending)}</span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    <div>
                      <label className="text-[11px] text-slate-600">Cant. recibida</label>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        max={it.quantity_pending}
                        value={row.qty}
                        onChange={(e) =>
                          setRecLines({ ...recLines, [it.id]: { ...row, qty: e.target.value } })
                        }
                        className="mt-0.5 w-full rounded-md border border-slate-200 px-2 py-1 text-xs tabular-nums"
                      />
                    </div>
                    <div>
                      <label className="text-[11px] text-slate-600">Costo real ($)</label>
                      <input
                        type="number"
                        step="0.0001"
                        min="0"
                        value={row.cost}
                        onChange={(e) =>
                          setRecLines({ ...recLines, [it.id]: { ...row, cost: e.target.value } })
                        }
                        className="mt-0.5 w-full rounded-md border border-slate-200 px-2 py-1 text-xs tabular-nums"
                      />
                    </div>
                    <div>
                      <label className="text-[11px] text-slate-600">Lote (opcional)</label>
                      <input
                        value={row.lot}
                        onChange={(e) =>
                          setRecLines({ ...recLines, [it.id]: { ...row, lot: e.target.value } })
                        }
                        placeholder="L-001"
                        className="mt-0.5 w-full rounded-md border border-slate-200 px-2 py-1 text-xs"
                      />
                    </div>
                    <div>
                      <label className="text-[11px] text-slate-600">Vencimiento</label>
                      <input
                        type="date"
                        value={row.exp}
                        onChange={(e) =>
                          setRecLines({ ...recLines, [it.id]: { ...row, exp: e.target.value } })
                        }
                        className="mt-0.5 w-full rounded-md border border-slate-200 px-2 py-1 text-xs"
                      />
                    </div>
                  </div>
                </div>
              );
            })}
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setReceiveOrder(null)}>
                Cancelar
              </Button>
              <Button type="submit" disabled={receiving}>
                {receiving ? "Procesando..." : "Confirmar recepción"}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}

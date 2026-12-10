import React, { useCallback, useEffect, useState } from "react";
import { Download, Eye, FileText, History, RotateCcw, Search, XCircle } from "lucide-react";
import { Badge, Button, Card, ConfirmModal, EmptyState, Modal, Skeleton } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch, getExportUrl } from "@/lib/api";
import { formatDateTimeEC, formatUSD } from "@/lib/format";
import { Sale } from "@/types";

interface PartialReturnLine {
  sale_item_id: number;
  product_name: string;
  sold_qty: number;
  unit_price: string;
  return_qty: string;
  restock_action: "restock" | "shrinkage";
}

export function SalesHistoryPage() {
  const { selectedStoreId, user } = useAuth();
  const { toast } = useToast();

  const [sales, setSales] = useState<Sale[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [count, setCount] = useState(0);

  const [selectedSale, setSelectedSale] = useState<Sale | null>(null);
  const [voidModalSale, setVoidModalSale] = useState<Sale | null>(null);
  const [voidReason, setVoidReason] = useState("");

  // Modal de devolución parcial o total (V3.0)
  const [returnSale, setReturnSale] = useState<Sale | null>(null);
  const [returnLines, setReturnLines] = useState<PartialReturnLine[]>([]);
  const [returnMethod, setReturnMethod] = useState<"cash" | "card" | "transfer" | "store_credit">(
    "cash"
  );
  const [returnReason, setReturnReason] = useState("");
  const [submittingReturn, setSubmittingReturn] = useState(false);

  const buildQuery = useCallback(() => {
    const params = new URLSearchParams();
    if (selectedStoreId) params.set("store_id", selectedStoreId);
    if (search.trim()) params.set("search", search.trim());
    if (source) params.set("source", source);
    if (paymentMethod) params.set("payment_method", paymentMethod);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    params.set("page", String(page));
    return params.toString();
  }, [selectedStoreId, search, source, paymentMethod, dateFrom, dateTo, page]);

  const loadSales = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiFetch<{ count: number; results: Sale[] }>(
        `/sales/?${buildQuery()}`
      );
      setSales(data.results || []);
      setCount(data.count || 0);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando ventas", "error");
    } finally {
      setLoading(false);
    }
  }, [buildQuery, toast]);

  useEffect(() => {
    loadSales();
  }, [loadSales]);

  const openPartialReturn = (sale: Sale) => {
    setReturnSale(sale);
    setReturnMethod("cash");
    setReturnReason("");
    setReturnLines(
      sale.items.map((it) => ({
        sale_item_id: it.id,
        product_name: it.product_name,
        sold_qty: parseFloat(it.quantity),
        unit_price: it.unit_price,
        return_qty: "0",
        restock_action: "restock",
      }))
    );
  };

  const handleSubmitReturn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!returnSale) return;
    if (!returnReason.trim()) {
      toast("Indica un motivo obligatorio para la devolución", "error");
      return;
    }
    const items = returnLines
      .filter((l) => parseFloat(l.return_qty || "0") > 0)
      .map((l) => ({
        sale_item_id: l.sale_item_id,
        quantity: l.return_qty,
        restock_action: l.restock_action,
      }));
    if (items.length === 0) {
      toast("Ingresa al menos una cantidad mayor a 0 para devolver", "error");
      return;
    }
    setSubmittingReturn(true);
    try {
      const res = await apiFetch<{ return_number: string; total_refund: string }>(
        "/sales/returns/",
        {
          method: "POST",
          body: JSON.stringify({
            sale_id: returnSale.id,
            reason: returnReason.trim(),
            refund_method: returnMethod,
            items,
          }),
        }
      );
      toast(`Devolución ${res.return_number} registrada (${formatUSD(res.total_refund)})`);
      setReturnSale(null);
      loadSales();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error registrando devolución", "error");
    } finally {
      setSubmittingReturn(false);
    }
  };

  const handleVoidSale = async () => {
    if (!voidModalSale || !voidReason.trim()) {
      toast("Debes indicar un motivo obligatorio", "error");
      return;
    }
    try {
      await apiFetch(`/sales/${voidModalSale.id}/void/`, {
        method: "POST",
        body: JSON.stringify({ reason: voidReason }),
      });
      toast("Venta anulada y stock restaurado");
      setVoidModalSale(null);
      setVoidReason("");
      loadSales();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error procesando solicitud", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Historial de ventas</h1>
          <p className="text-sm text-slate-500">
            Diferencia tickets generados en el POS de registros históricos importados, con
            devoluciones parciales/totales y comprobantes PDF.
          </p>
        </div>
        {!user?.is_cashier && (
          <a href={getExportUrl(`/sales/export/?${buildQuery()}`)}>
            <Button variant="outline">
              <Download className="h-4 w-4" /> Exportar Excel
            </Button>
          </a>
        )}
      </div>

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Ticket o producto..."
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
              className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-sm"
            />
          </div>
          <select
            value={source}
            onChange={(e) => {
              setPage(1);
              setSource(e.target.value);
            }}
            className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
          >
            <option value="">Todos los orígenes</option>
            <option value="pos">Ticket POS</option>
            <option value="excel_import">Histórico Excel</option>
          </select>
          <select
            value={paymentMethod}
            onChange={(e) => {
              setPage(1);
              setPaymentMethod(e.target.value);
            }}
            className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
          >
            <option value="">Todos los métodos</option>
            <option value="cash">Efectivo</option>
            <option value="card">Tarjeta</option>
            <option value="transfer">Transferencia</option>
            <option value="mixed">Pago mixto</option>
            <option value="historical">Histórico</option>
          </select>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setPage(1);
              setDateFrom(e.target.value);
            }}
            className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => {
              setPage(1);
              setDateTo(e.target.value);
            }}
            className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
        </div>
      </Card>

      <Card className="overflow-hidden">
        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : sales.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={History}
              title="Sin transacciones"
              description="No se encontraron ventas con los filtros aplicados."
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Comprobante</th>
                    <th className="px-4 py-2.5 font-medium">Origen</th>
                    <th className="px-4 py-2.5 font-medium">Tienda</th>
                    <th className="px-4 py-2.5 font-medium">Fecha</th>
                    <th className="px-4 py-2.5 font-medium">Método</th>
                    <th className="px-4 py-2.5 font-medium">Estado</th>
                    <th className="px-4 py-2.5 font-medium text-right">Total</th>
                    <th className="px-4 py-2.5 font-medium text-right">Acciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sales.map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-mono text-xs">{s.ticket_number}</td>
                      <td className="px-4 py-2.5">
                        <Badge variant={s.source === "pos" ? "success" : "neutral"}>
                          {s.source_display}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5">{s.store_code}</td>
                      <td className="px-4 py-2.5 text-xs text-slate-500">
                        {formatDateTimeEC(s.sold_at)}
                      </td>
                      <td className="px-4 py-2.5 text-xs">{s.payment_method_display}</td>
                      <td className="px-4 py-2.5">
                        <Badge
                          variant={
                            s.status === "completed"
                              ? "success"
                              : s.status === "voided"
                              ? "danger"
                              : "warning"
                          }
                        >
                          {s.status_display}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 text-right font-semibold">
                        {formatUSD(s.total)}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="inline-flex items-center gap-1">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setSelectedSale(s)}
                            title="Ver detalle"
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </Button>
                          <a
                            href={getExportUrl(`/sales/${s.id}/receipt-pdf/`)}
                            title="Descargar comprobante PDF (no fiscal)"
                            className="inline-flex items-center rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                          >
                            <FileText className="h-3.5 w-3.5" />
                          </a>
                          {!user?.is_cashier &&
                            s.source === "pos" &&
                            s.status === "completed" && (
                              <>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => openPartialReturn(s)}
                                  title="Devolución parcial o total"
                                >
                                  <RotateCcw className="h-3.5 w-3.5 text-amber-600" />
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => setVoidModalSale(s)}
                                  title="Anular venta"
                                >
                                  <XCircle className="h-3.5 w-3.5 text-red-600" />
                                </Button>
                              </>
                            )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-500">
              <span>Total: {count} registros</span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  Anterior
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page * 25 >= count}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Siguiente
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>

      {/* Detalle de comprobante */}
      <Modal
        open={Boolean(selectedSale)}
        onClose={() => setSelectedSale(null)}
        title={`Detalle · ${selectedSale?.ticket_number ?? ""}`}
      >
        {selectedSale && (
          <div className="space-y-3">
            <p className="text-xs text-slate-500">
              {selectedSale.store_name} · {formatDateTimeEC(selectedSale.sold_at)}
              {selectedSale.customer_name ? ` · Cliente: ${selectedSale.customer_name}` : ""}
            </p>
            <div className="divide-y divide-slate-100 text-sm">
              {selectedSale.items.map((it) => (
                <div key={it.id} className="flex justify-between py-2">
                  <span>
                    {it.quantity} × {it.product_name}
                  </span>
                  <span className="font-medium">{formatUSD(it.line_total)}</span>
                </div>
              ))}
            </div>
            {selectedSale.payments && selectedSale.payments.length > 0 && (
              <div className="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-600 space-y-1">
                <p className="font-semibold text-slate-700">Distribución de pago:</p>
                {selectedSale.payments.map((p) => (
                  <div key={p.id} className="flex justify-between">
                    <span>{p.method_display}</span>
                    <span className="font-medium">{formatUSD(p.amount)}</span>
                  </div>
                ))}
              </div>
            )}
            <div className="flex justify-between border-t border-slate-200 pt-3 text-sm font-bold">
              <span>Total</span>
              <span>{formatUSD(selectedSale.total)}</span>
            </div>
            {selectedSale.void_reason && (
              <p className="text-xs text-red-600">Motivo: {selectedSale.void_reason}</p>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <a href={getExportUrl(`/sales/${selectedSale.id}/receipt-pdf/`)}>
                <Button variant="outline" size="sm">
                  <FileText className="h-4 w-4" /> Descargar PDF
                </Button>
              </a>
              <Button size="sm" onClick={() => setSelectedSale(null)}>
                Cerrar
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Modal de devolución parcial o total (V3.0) */}
      <Modal
        open={Boolean(returnSale)}
        onClose={() => setReturnSale(null)}
        title={`Devolución parcial o total · ${returnSale?.ticket_number ?? ""}`}
        size="lg"
      >
        {returnSale && (
          <form onSubmit={handleSubmitReturn} className="space-y-4">
            <p className="text-xs text-slate-500">
              Indica cuántas unidades se devuelven de cada producto y si regresan al inventario
              vendible o se registran como merma. Nunca se elimina la venta histórica.
            </p>
            <div className="max-h-64 overflow-y-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2 font-medium">Producto</th>
                    <th className="px-3 py-2 font-medium text-right">Vendido</th>
                    <th className="px-3 py-2 font-medium text-right">Devolver</th>
                    <th className="px-3 py-2 font-medium">Destino</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {returnLines.map((line, idx) => (
                    <tr key={line.sale_item_id}>
                      <td className="px-3 py-2 font-medium text-slate-900">{line.product_name}</td>
                      <td className="px-3 py-2 text-right">{line.sold_qty}</td>
                      <td className="px-3 py-2 text-right">
                        <input
                          type="number"
                          min="0"
                          max={line.sold_qty}
                          step="0.01"
                          value={line.return_qty}
                          onChange={(e) => {
                            const val = e.target.value;
                            setReturnLines((prev) =>
                              prev.map((l, i) => (i === idx ? { ...l, return_qty: val } : l))
                            );
                          }}
                          className="w-20 rounded border border-slate-200 px-2 py-1 text-right text-xs"
                        />
                      </td>
                      <td className="px-3 py-2">
                        <select
                          value={line.restock_action}
                          onChange={(e) => {
                            const val = e.target.value as "restock" | "shrinkage";
                            setReturnLines((prev) =>
                              prev.map((l, i) => (i === idx ? { ...l, restock_action: val } : l))
                            );
                          }}
                          className="rounded border border-slate-200 px-2 py-1 text-xs"
                        >
                          <option value="restock">Reingresar a stock</option>
                          <option value="shrinkage">Registrar como merma</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Método de reembolso
                </label>
                <select
                  value={returnMethod}
                  onChange={(e) =>
                    setReturnMethod(
                      e.target.value as "cash" | "card" | "transfer" | "store_credit"
                    )
                  }
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                >
                  <option value="cash">Efectivo (descuenta caja física)</option>
                  <option value="transfer">Transferencia</option>
                  <option value="card">Reverso de tarjeta</option>
                  <option value="store_credit">Crédito en tienda</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Motivo obligatorio *
                </label>
                <input
                  type="text"
                  required
                  placeholder="Ej. Producto con empaque abierto"
                  value={returnReason}
                  onChange={(e) => setReturnReason(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setReturnSale(null)}>
                Cancelar
              </Button>
              <Button type="submit" disabled={submittingReturn}>
                {submittingReturn ? "Procesando..." : "Confirmar devolución"}
              </Button>
            </div>
          </form>
        )}
      </Modal>

      <ConfirmModal
        open={Boolean(voidModalSale)}
        title="Anular venta POS"
        description="Esta operación restaurará el inventario completo y quedará registrada en auditoría sin eliminar la transacción histórica."
        confirmLabel="Confirmar anulación"
        onCancel={() => {
          setVoidModalSale(null);
          setVoidReason("");
        }}
        onConfirm={handleVoidSale}
      >
        <input
          type="text"
          required
          placeholder="Motivo obligatorio..."
          value={voidReason}
          onChange={(e) => setVoidReason(e.target.value)}
          className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
        />
      </ConfirmModal>
    </div>
  );
}

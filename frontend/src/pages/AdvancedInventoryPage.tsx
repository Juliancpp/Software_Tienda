import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRightLeft,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  PackageX,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  Truck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card, EmptyState, Modal, Skeleton } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import { formatDateTimeEC, formatNumber, formatUSD } from "@/lib/format";
import { Product } from "@/types";

type TabId = "lots" | "shrinkages" | "counts" | "transfers";

interface LotItem {
  id: number;
  store: number;
  store_code: string;
  product: number;
  product_sku: string;
  product_name: string;
  supplier_name: string | null;
  lot_number: string;
  received_date: string;
  expiration_date: string | null;
  initial_quantity: string;
  available_quantity: string;
  unit_cost: string;
  days_remaining: number | null;
  expiry_status: "expired" | "expiring_soon" | "ok" | "no_expiry";
  value_at_risk: string;
}

interface ShrinkageItem {
  id: number;
  store_code: string;
  product_sku: string;
  product_name: string;
  category_name: string;
  lot_number: string | null;
  cause: string;
  cause_display: string;
  quantity: string;
  unit_cost: string;
  total_cost: string;
  occurred_date: string;
  username: string;
  notes: string;
}

interface CountLine {
  id: number;
  product: number;
  product_sku: string;
  product_name: string;
  unit: string;
  system_stock_at_start: string;
  counted_quantity: string | null;
  concurrent_delta: string;
  final_difference: string | null;
}

interface CountSession {
  id: number;
  store: number;
  store_code: string;
  store_name: string;
  status: "open" | "completed" | "cancelled";
  status_display: string;
  started_by_name: string;
  started_at: string;
  completed_at: string | null;
  notes: string;
  lines: CountLine[];
}

interface TransferItem {
  id: number;
  product: number;
  product_sku: string;
  product_name: string;
  quantity: string;
  unit_cost: string;
}

interface TransferRecord {
  id: number;
  transfer_number: string;
  from_store: number;
  from_store_code: string;
  from_store_name: string;
  to_store: number;
  to_store_code: string;
  to_store_name: string;
  status: "draft" | "confirmed" | "in_transit" | "received" | "cancelled";
  status_display: string;
  shipped_at: string | null;
  received_at: string | null;
  notes: string;
  created_at: string;
  items: TransferItem[];
}

interface TransferSuggestion {
  product_id: number;
  sku: string;
  product_name: string;
  from_store_id: number;
  from_store_code: string;
  from_store_stock: string;
  to_store_id: number;
  to_store_code: string;
  to_store_stock: string;
  suggested_qty: string;
  unit?: string;
  reason: string;
}

const SHRINKAGE_CAUSES = [
  { value: "expiry", label: "Caducidad" },
  { value: "damage", label: "Daño" },
  { value: "breakage", label: "Rotura" },
  { value: "deterioration", label: "Deterioro" },
  { value: "theft", label: "Robo / hurto" },
  { value: "inventory_error", label: "Error de inventario" },
  { value: "other", label: "Otra causa" },
];

export function AdvancedInventoryPage() {
  const { selectedStoreId, stores } = useAuth();
  const { toast } = useToast();

  const [tab, setTab] = useState<TabId>("lots");
  const [loading, setLoading] = useState(true);
  const [products, setProducts] = useState<Product[]>([]);

  // Lotes
  const [lotsFilter, setLotsFilter] = useState<string>("");
  const [lotsSummary, setLotsSummary] = useState({
    active_lots: 0,
    expired_units: "0",
    expiring_soon_units: "0",
    value_at_risk: "0.00",
  });
  const [expiryAlertDays, setExpiryAlertDays] = useState(15);
  const [lots, setLots] = useState<LotItem[]>([]);
  const [lotModalOpen, setLotModalOpen] = useState(false);
  const [lotForm, setLotForm] = useState({
    store_id: "",
    product_id: "",
    lot_number: "",
    quantity: "10",
    unit_cost: "",
    received_date: new Date().toISOString().slice(0, 10),
    expiration_date: "",
    add_to_stock: false,
  });

  // Mermas
  const [shrinkageCauseFilter, setShrinkageCauseFilter] = useState("all");
  const [shrinkages, setShrinkages] = useState<ShrinkageItem[]>([]);
  const [shrinkageSummary, setShrinkageSummary] = useState({
    count: 0,
    total_quantity: "0",
    total_cost: "0.00",
  });
  const [shrinkageCharts, setShrinkageCharts] = useState<{
    by_cause: { cause: string; cost: number }[];
    by_store: { store_code: string; cost: number }[];
  }>({ by_cause: [], by_store: [] });
  const [shrinkModalOpen, setShrinkModalOpen] = useState(false);
  const [shrinkForm, setShrinkForm] = useState({
    store_id: "",
    product_id: "",
    cause: "damage",
    quantity: "1",
    occurred_date: new Date().toISOString().slice(0, 10),
    notes: "",
  });

  // Conteos físicos
  const [counts, setCounts] = useState<CountSession[]>([]);
  const [activeCount, setActiveCount] = useState<CountSession | null>(null);
  const [draftCounts, setDraftCounts] = useState<Record<number, string>>({});
  const [countModalOpen, setCountModalOpen] = useState(false);
  const [countStoreId, setCountStoreId] = useState("");
  const [countNotes, setCountNotes] = useState("");
  const [savingCount, setSavingCount] = useState(false);

  // Transferencias
  const [transfers, setTransfers] = useState<TransferRecord[]>([]);
  const [suggestions, setSuggestions] = useState<TransferSuggestion[]>([]);
  const [transferModalOpen, setTransferModalOpen] = useState(false);
  const [transferForm, setTransferForm] = useState({
    from_store_id: "",
    to_store_id: "",
    product_id: "",
    quantity: "5",
    notes: "",
  });

  useEffect(() => {
    const defaultStore = selectedStoreId || (stores[0] ? String(stores[0].id) : "");
    setLotForm((f) => ({ ...f, store_id: f.store_id || defaultStore }));
    setShrinkForm((f) => ({ ...f, store_id: f.store_id || defaultStore }));
    setCountStoreId((prev) => prev || defaultStore);
    if (stores.length >= 2) {
      setTransferForm((f) => ({
        ...f,
        from_store_id: f.from_store_id || String(stores[0].id),
        to_store_id: f.to_store_id || String(stores[1].id),
      }));
    }
  }, [selectedStoreId, stores]);

  useEffect(() => {
    apiFetch<Product[]>("/products/?active_only=true")
      .then((list) => setProducts(list || []))
      .catch(() => {});
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const storeQ = selectedStoreId ? `store_id=${selectedStoreId}` : "";
      if (tab === "lots") {
        const params = new URLSearchParams();
        if (selectedStoreId) params.set("store_id", selectedStoreId);
        if (lotsFilter) params.set("expiry_status", lotsFilter);
        const res = await apiFetch<{
          expiry_alert_days: number;
          summary: typeof lotsSummary;
          items: LotItem[];
        }>(`/inventory/lots/?${params.toString()}`);
        setExpiryAlertDays(res.expiry_alert_days || 15);
        setLotsSummary(res.summary);
        setLots(res.items || []);
      } else if (tab === "shrinkages") {
        const params = new URLSearchParams();
        if (selectedStoreId) params.set("store_id", selectedStoreId);
        if (shrinkageCauseFilter !== "all") params.set("cause", shrinkageCauseFilter);
        const res = await apiFetch<{
          summary: typeof shrinkageSummary;
          charts: typeof shrinkageCharts;
          items: ShrinkageItem[];
        }>(`/inventory/shrinkages/?${params.toString()}`);
        setShrinkageSummary(res.summary);
        setShrinkageCharts(res.charts);
        setShrinkages(res.items || []);
      } else if (tab === "counts") {
        const res = await apiFetch<CountSession[]>(
          `/inventory/counts/${storeQ ? `?${storeQ}` : ""}`
        );
        setCounts(res || []);
      } else if (tab === "transfers") {
        const [trList, sugRes] = await Promise.all([
          apiFetch<TransferRecord[]>(`/inventory/transfers/${storeQ ? `?${storeQ}` : ""}`),
          apiFetch<{ suggestions: TransferSuggestion[] }>("/inventory/transfers/suggestions/"),
        ]);
        setTransfers(trList || []);
        setSuggestions(sugRes.suggestions || []);
      }
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando inventario avanzado", "error");
    } finally {
      setLoading(false);
    }
  }, [tab, selectedStoreId, lotsFilter, shrinkageCauseFilter, toast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateLot = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/inventory/lots/", {
        method: "POST",
        body: JSON.stringify({
          store_id: Number(lotForm.store_id),
          product_id: Number(lotForm.product_id),
          lot_number: lotForm.lot_number,
          quantity: lotForm.quantity,
          unit_cost: lotForm.unit_cost || undefined,
          received_date: lotForm.received_date,
          expiration_date: lotForm.expiration_date || null,
          add_to_stock: lotForm.add_to_stock,
        }),
      });
      toast("Lote registrado correctamente");
      setLotModalOpen(false);
      setLotForm((f) => ({ ...f, lot_number: "", expiration_date: "" }));
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error creando lote", "error");
    }
  };

  const handleCreateShrinkage = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/inventory/shrinkages/", {
        method: "POST",
        body: JSON.stringify({
          store_id: Number(shrinkForm.store_id),
          product_id: Number(shrinkForm.product_id),
          cause: shrinkForm.cause,
          quantity: shrinkForm.quantity,
          occurred_date: shrinkForm.occurred_date,
          notes: shrinkForm.notes,
        }),
      });
      toast("Merma registrada y stock actualizado atómicamente");
      setShrinkModalOpen(false);
      setShrinkForm((f) => ({ ...f, quantity: "1", notes: "" }));
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error registrando merma", "error");
    }
  };

  const handleStartCount = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const session = await apiFetch<CountSession>("/inventory/counts/", {
        method: "POST",
        body: JSON.stringify({
          store_id: Number(countStoreId),
          notes: countNotes,
        }),
      });
      toast(`Sesión de conteo #${session.id} iniciada`);
      setCountModalOpen(false);
      setCountNotes("");
      openCountSession(session);
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error iniciando conteo", "error");
    }
  };

  const openCountSession = (session: CountSession) => {
    setActiveCount(session);
    const map: Record<number, string> = {};
    for (const line of session.lines) {
      map[line.id] = line.counted_quantity ?? "";
    }
    setDraftCounts(map);
  };

  const handleSaveCountDraft = async () => {
    if (!activeCount) return;
    setSavingCount(true);
    try {
      const updated = await apiFetch<CountSession>(`/inventory/counts/${activeCount.id}/`, {
        method: "PATCH",
        body: JSON.stringify({
          lines: activeCount.lines.map((l) => ({
            id: l.id,
            counted_quantity: draftCounts[l.id] === "" ? null : draftCounts[l.id],
          })),
        }),
      });
      setActiveCount(updated);
      toast("Cantidades guardadas en borrador");
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error guardando borrador", "error");
    } finally {
      setSavingCount(false);
    }
  };

  const handleConfirmCount = async () => {
    if (!activeCount) return;
    setSavingCount(true);
    try {
      await apiFetch(`/inventory/counts/${activeCount.id}/`, {
        method: "PATCH",
        body: JSON.stringify({
          lines: activeCount.lines.map((l) => ({
            id: l.id,
            counted_quantity: draftCounts[l.id] === "" ? null : draftCounts[l.id],
          })),
        }),
      });
      const completed = await apiFetch<CountSession>(`/inventory/counts/${activeCount.id}/`, {
        method: "POST",
      });
      setActiveCount(completed);
      toast("Conteo confirmado: ajustes aplicados considerando movimientos concurrentes");
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error confirmando conteo", "error");
    } finally {
      setSavingCount(false);
    }
  };

  const handleCreateTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/inventory/transfers/", {
        method: "POST",
        body: JSON.stringify({
          from_store_id: Number(transferForm.from_store_id),
          to_store_id: Number(transferForm.to_store_id),
          notes: transferForm.notes,
          items: [
            {
              product_id: Number(transferForm.product_id),
              quantity: transferForm.quantity,
            },
          ],
        }),
      });
      toast("Borrador de transferencia creado");
      setTransferModalOpen(false);
      setTransferForm((f) => ({ ...f, notes: "" }));
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error creando transferencia", "error");
    }
  };

  const handleCreateFromSuggestion = async (s: TransferSuggestion) => {
    try {
      await apiFetch("/inventory/transfers/", {
        method: "POST",
        body: JSON.stringify({
          from_store_id: s.from_store_id,
          to_store_id: s.to_store_id,
          notes: `Sugerencia automática desde motor de demanda: ${s.reason}`,
          items: [{ product_id: s.product_id, quantity: s.suggested_qty }],
        }),
      });
      toast(`Borrador de transferencia creado (${s.from_store_code} → ${s.to_store_code})`);
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error creando borrador", "error");
    }
  };

  const handleTransferAction = async (
    id: number,
    action: "confirm" | "ship" | "receive" | "cancel"
  ) => {
    try {
      await apiFetch(`/inventory/transfers/${id}/${action}/`, { method: "POST" });
      const labels: Record<typeof action, string> = {
        confirm: "Transferencia confirmada",
        ship: "Transferencia despachada (en tránsito)",
        receive: "Transferencia recibida en tienda destino",
        cancel: "Transferencia cancelada",
      };
      toast(labels[action]);
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error actualizando transferencia", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Inventario avanzado</h1>
          <p className="text-sm text-slate-500">
            Control opcional de lotes y caducidad (FEFO), mermas trazables, conteos físicos y
            transferencias entre tiendas.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={loadData}>
            <RefreshCw className="h-4 w-4" /> Actualizar
          </Button>
          {tab === "lots" && (
            <Button size="sm" onClick={() => setLotModalOpen(true)}>
              <Plus className="h-4 w-4" /> Registrar lote
            </Button>
          )}
          {tab === "shrinkages" && (
            <Button size="sm" onClick={() => setShrinkModalOpen(true)}>
              <Plus className="h-4 w-4" /> Registrar merma
            </Button>
          )}
          {tab === "counts" && (
            <Button size="sm" onClick={() => setCountModalOpen(true)}>
              <Plus className="h-4 w-4" /> Nuevo conteo físico
            </Button>
          )}
          {tab === "transfers" && (
            <Button size="sm" onClick={() => setTransferModalOpen(true)}>
              <Plus className="h-4 w-4" /> Nueva transferencia
            </Button>
          )}
        </div>
      </div>

      {/* Pestañas */}
      <div className="flex flex-wrap gap-1.5 rounded-xl border border-slate-200 bg-white p-1.5">
        {[
          { id: "lots" as TabId, label: "Lotes y caducidad", icon: CalendarClock },
          { id: "shrinkages" as TabId, label: "Control de mermas", icon: PackageX },
          { id: "counts" as TabId, label: "Conteos físicos", icon: ClipboardCheck },
          { id: "transfers" as TabId, label: "Transferencias entre tiendas", icon: ArrowRightLeft },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                active
                  ? "bg-brand-600 text-white shadow-sm"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: LOTES Y CADUCIDAD */}
      {tab === "lots" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4">
              <p className="text-xs font-medium text-slate-500">Lotes activos</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{lotsSummary.active_lots}</p>
              <p className="mt-1 text-xs text-slate-500">Política FEFO activa en POS</p>
            </Card>
            <Card
              className={`cursor-pointer p-4 transition-colors ${
                lotsFilter === "expired" ? "ring-2 ring-red-500" : ""
              }`}
              onClick={() => setLotsFilter((f) => (f === "expired" ? "" : "expired"))}
            >
              <p className="text-xs font-medium text-red-600">Unidades vencidas</p>
              <p className="mt-1 text-2xl font-bold text-red-600">
                {formatNumber(lotsSummary.expired_units)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {lotsFilter === "expired" ? "Quitar filtro" : "Filtrar vencidos"}
              </p>
            </Card>
            <Card
              className={`cursor-pointer p-4 transition-colors ${
                lotsFilter === "expiring_soon" ? "ring-2 ring-amber-500" : ""
              }`}
              onClick={() =>
                setLotsFilter((f) => (f === "expiring_soon" ? "" : "expiring_soon"))
              }
            >
              <p className="text-xs font-medium text-amber-600">
                Próximas a vencer (&le; {expiryAlertDays} días)
              </p>
              <p className="mt-1 text-2xl font-bold text-amber-600">
                {formatNumber(lotsSummary.expiring_soon_units)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {lotsFilter === "expiring_soon" ? "Quitar filtro" : "Filtrar próximos"}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs font-medium text-slate-500">Valor económico en riesgo</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {formatUSD(lotsSummary.value_at_risk)}
              </p>
              <p className="mt-1 text-xs text-slate-500">Vencidos + próximos a vencer</p>
            </Card>
          </div>

          <Card className="overflow-hidden">
            {loading ? (
              <div className="space-y-2 p-4">
                {Array.from({ length: 5 }).map((_, i) => (
                  <Skeleton key={i} className="h-10" />
                ))}
              </div>
            ) : lots.length === 0 ? (
              <div className="p-8">
                <EmptyState
                  icon={CalendarClock}
                  title="Sin lotes activos registrados"
                  description="El control por lotes es opcional por producto. Registra un lote manualmente o al recibir una orden de compra."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Lote</th>
                      <th className="px-4 py-2.5 font-medium">Tienda</th>
                      <th className="px-4 py-2.5 font-medium">Producto</th>
                      <th className="px-4 py-2.5 font-medium">Vencimiento</th>
                      <th className="px-4 py-2.5 font-medium text-right">Disponible</th>
                      <th className="px-4 py-2.5 font-medium text-right">Valor</th>
                      <th className="px-4 py-2.5 font-medium">Estado</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {lots.map((l) => (
                      <tr key={l.id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 font-mono text-xs font-semibold">
                          {l.lot_number}
                        </td>
                        <td className="px-4 py-2.5 text-xs">{l.store_code}</td>
                        <td className="px-4 py-2.5">
                          <div className="font-medium text-slate-900">{l.product_name}</div>
                          <div className="text-xs text-slate-400">{l.product_sku}</div>
                        </td>
                        <td className="px-4 py-2.5 text-xs">
                          {l.expiration_date ? (
                            <>
                              <div>{l.expiration_date}</div>
                              <div className="text-slate-400">
                                {l.days_remaining !== null && l.days_remaining < 0
                                  ? `Vencido hace ${Math.abs(l.days_remaining)} d`
                                  : `${l.days_remaining} días restantes`}
                              </div>
                            </>
                          ) : (
                            <span className="text-slate-400">Sin caducidad</span>
                          )}
                        </td>
                        <td className="px-4 py-2.5 text-right font-semibold">
                          {formatNumber(l.available_quantity)}
                        </td>
                        <td className="px-4 py-2.5 text-right">{formatUSD(l.value_at_risk)}</td>
                        <td className="px-4 py-2.5">
                          <Badge
                            variant={
                              l.expiry_status === "expired"
                                ? "danger"
                                : l.expiry_status === "expiring_soon"
                                ? "warning"
                                : "success"
                            }
                          >
                            {l.expiry_status === "expired"
                              ? "Vencido"
                              : l.expiry_status === "expiring_soon"
                              ? "Próximo a vencer"
                              : l.expiry_status === "no_expiry"
                              ? "Sin fecha"
                              : "Vigente"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 2: MERMAS */}
      {tab === "shrinkages" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Card className="p-4">
              <p className="text-xs font-medium text-slate-500">Registros de merma</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{shrinkageSummary.count}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs font-medium text-slate-500">Unidades perdidas</p>
              <p className="mt-1 text-2xl font-bold text-amber-600">
                {formatNumber(shrinkageSummary.total_quantity)}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs font-medium text-slate-500">Impacto económico total</p>
              <p className="mt-1 text-2xl font-bold text-red-600">
                {formatUSD(shrinkageSummary.total_cost)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Integrado al estado de resultados sin duplicar costos
              </p>
            </Card>
          </div>

          {shrinkageCharts.by_cause.length > 0 && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card className="p-4">
                <h3 className="mb-3 text-sm font-semibold text-slate-900">
                  Pérdida económica por causa (USD)
                </h3>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={shrinkageCharts.by_cause}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="cause" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(val: number) => formatUSD(val)} />
                      <Bar dataKey="cost" name="Costo perdido" fill="#dc2626" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
              <Card className="p-4">
                <h3 className="mb-3 text-sm font-semibold text-slate-900">
                  Pérdida económica por tienda (USD)
                </h3>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={shrinkageCharts.by_store}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="store_code" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(val: number) => formatUSD(val)} />
                      <Bar dataKey="cost" name="Costo perdido" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>
          )}

          <Card className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
              <span className="text-sm font-semibold text-slate-900">Historial de mermas</span>
              <select
                value={shrinkageCauseFilter}
                onChange={(e) => setShrinkageCauseFilter(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
              >
                <option value="all">Todas las causas</option>
                {SHRINKAGE_CAUSES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
            {loading ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-10" />
                <Skeleton className="h-10" />
              </div>
            ) : shrinkages.length === 0 ? (
              <div className="p-8">
                <EmptyState
                  icon={PackageX}
                  title="Sin mermas registradas"
                  description="No se registran pérdidas de inventario para el filtro actual."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Fecha</th>
                      <th className="px-4 py-2.5 font-medium">Tienda</th>
                      <th className="px-4 py-2.5 font-medium">Producto</th>
                      <th className="px-4 py-2.5 font-medium">Causa</th>
                      <th className="px-4 py-2.5 font-medium text-right">Cantidad</th>
                      <th className="px-4 py-2.5 font-medium text-right">Impacto</th>
                      <th className="px-4 py-2.5 font-medium">Responsable</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {shrinkages.map((s) => (
                      <tr key={s.id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 text-xs">{s.occurred_date}</td>
                        <td className="px-4 py-2.5 text-xs">{s.store_code}</td>
                        <td className="px-4 py-2.5">
                          <div className="font-medium text-slate-900">{s.product_name}</div>
                          {s.notes && <div className="text-xs text-slate-400">{s.notes}</div>}
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge variant="danger">{s.cause_display}</Badge>
                        </td>
                        <td className="px-4 py-2.5 text-right font-medium">
                          {formatNumber(s.quantity)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-semibold text-red-600">
                          {formatUSD(s.total_cost)}
                        </td>
                        <td className="px-4 py-2.5 text-xs text-slate-500">{s.username}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 3: CONTEOS FÍSICOS */}
      {tab === "counts" && (
        <div className="space-y-4">
          {activeCount && (
            <Card className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
                <div>
                  <h3 className="text-base font-semibold text-slate-900">
                    Conteo físico #{activeCount.id} · {activeCount.store_code} ({activeCount.store_name})
                  </h3>
                  <p className="text-xs text-slate-500">
                    Iniciado por {activeCount.started_by_name} el{" "}
                    {formatDateTimeEC(activeCount.started_at)} · Al confirmar se concilian
                    automáticamente ventas o entradas concurrentes ocurridas durante el conteo.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Button variant="ghost" size="sm" onClick={() => setActiveCount(null)}>
                    Cerrar detalle
                  </Button>
                  {activeCount.status === "open" && (
                    <>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={savingCount}
                        onClick={handleSaveCountDraft}
                      >
                        Guardar borrador
                      </Button>
                      <Button size="sm" disabled={savingCount} onClick={handleConfirmCount}>
                        <CheckCircle2 className="h-4 w-4" /> Confirmar y ajustar
                      </Button>
                    </>
                  )}
                </div>
              </div>

              <div className="mt-3 max-h-[420px] overflow-auto">
                <table className="w-full text-left text-sm">
                  <thead className="sticky top-0 bg-slate-50 text-xs text-slate-500">
                    <tr>
                      <th className="px-3 py-2 font-medium">Producto</th>
                      <th className="px-3 py-2 font-medium text-right">Stock inicial</th>
                      <th className="px-3 py-2 font-medium text-right">Conteo físico</th>
                      <th className="px-3 py-2 font-medium text-right">Mov. concurrentes</th>
                      <th className="px-3 py-2 font-medium text-right">Diferencia final</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {activeCount.lines.map((line) => {
                      const val = draftCounts[line.id] ?? "";
                      const diffNum =
                        line.final_difference !== null
                          ? Number(line.final_difference)
                          : val !== ""
                          ? Number(val) - Number(line.system_stock_at_start)
                          : null;
                      return (
                        <tr key={line.id}>
                          <td className="px-3 py-2">
                            <span className="font-medium text-slate-900">{line.product_name}</span>
                            <span className="ml-2 text-xs text-slate-400">{line.product_sku}</span>
                          </td>
                          <td className="px-3 py-2 text-right font-mono text-xs">
                            {formatNumber(line.system_stock_at_start)}
                          </td>
                          <td className="px-3 py-2 text-right">
                            {activeCount.status === "open" ? (
                              <input
                                type="number"
                                step="0.01"
                                min="0"
                                value={val}
                                onChange={(e) =>
                                  setDraftCounts((prev) => ({
                                    ...prev,
                                    [line.id]: e.target.value,
                                  }))
                                }
                                placeholder="Sin contar"
                                className="w-24 rounded border border-slate-200 px-2 py-1 text-right text-xs"
                              />
                            ) : (
                              <span className="font-semibold">
                                {line.counted_quantity !== null
                                  ? formatNumber(line.counted_quantity)
                                  : "—"}
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-right text-xs text-slate-500">
                            {formatNumber(line.concurrent_delta)}
                          </td>
                          <td className="px-3 py-2 text-right text-xs font-semibold">
                            {diffNum === null ? (
                              <span className="text-slate-400">—</span>
                            ) : (
                              <span
                                className={
                                  diffNum === 0
                                    ? "text-emerald-600"
                                    : diffNum > 0
                                    ? "text-blue-600"
                                    : "text-red-600"
                                }
                              >
                                {diffNum > 0 ? `+${formatNumber(diffNum)}` : formatNumber(diffNum)}
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          <Card className="overflow-hidden">
            {loading ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-10" />
                <Skeleton className="h-10" />
              </div>
            ) : counts.length === 0 ? (
              <div className="p-8">
                <EmptyState
                  icon={ClipboardCheck}
                  title="Sin sesiones de conteo físico"
                  description="Inicia una sesión para comparar el inventario físico contra el sistema y aplicar ajustes trazables."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Sesión</th>
                      <th className="px-4 py-2.5 font-medium">Tienda</th>
                      <th className="px-4 py-2.5 font-medium">Iniciado</th>
                      <th className="px-4 py-2.5 font-medium">Estado</th>
                      <th className="px-4 py-2.5 font-medium text-right">Productos</th>
                      <th className="px-4 py-2.5 font-medium text-right">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {counts.map((c) => (
                      <tr key={c.id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 font-mono text-xs font-semibold">#{c.id}</td>
                        <td className="px-4 py-2.5">{c.store_code}</td>
                        <td className="px-4 py-2.5 text-xs text-slate-500">
                          {formatDateTimeEC(c.started_at)} · {c.started_by_name}
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge variant={c.status === "completed" ? "success" : "warning"}>
                            {c.status_display}
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 text-right">{c.lines.length}</td>
                        <td className="px-4 py-2.5 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => openCountSession(c)}
                          >
                            {c.status === "open" ? "Continuar conteo" : "Ver resultado"}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 4: TRANSFERENCIAS ENTRE TIENDAS */}
      {tab === "transfers" && (
        <div className="space-y-4">
          {suggestions.length > 0 && (
            <Card className="border-indigo-200 bg-indigo-50/40 p-4">
              <div className="mb-3 flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Sugerencias de transferencia antes de comprar ({suggestions.length})
                </h3>
              </div>
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {suggestions.slice(0, 6).map((s, idx) => (
                  <div
                    key={`${s.product_id}-${s.from_store_id}-${s.to_store_id}-${idx}`}
                    className="flex items-center justify-between gap-3 rounded-lg border border-indigo-100 bg-white p-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900">
                        {s.product_name}
                      </p>
                      <p className="text-xs text-slate-500">
                        {s.from_store_code} (stock {formatNumber(s.from_store_stock)}) →{" "}
                        {s.to_store_code} (stock {formatNumber(s.to_store_stock)}) · Sugerido:{" "}
                        <strong>{formatNumber(s.suggested_qty)}</strong>
                      </p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleCreateFromSuggestion(s)}
                    >
                      Crear borrador
                    </Button>
                  </div>
                ))}
              </div>
            </Card>
          )}

          <Card className="overflow-hidden">
            {loading ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-10" />
                <Skeleton className="h-10" />
              </div>
            ) : transfers.length === 0 ? (
              <div className="p-8">
                <EmptyState
                  icon={ArrowRightLeft}
                  title="Sin transferencias registradas"
                  description="Mueve inventario entre tiendas sin duplicar stock con trazabilidad de estado en tránsito."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Número</th>
                      <th className="px-4 py-2.5 font-medium">Ruta</th>
                      <th className="px-4 py-2.5 font-medium">Productos</th>
                      <th className="px-4 py-2.5 font-medium">Estado</th>
                      <th className="px-4 py-2.5 font-medium text-right">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {transfers.map((tr) => (
                      <tr key={tr.id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 font-mono text-xs font-semibold">
                          {tr.transfer_number}
                        </td>
                        <td className="px-4 py-2.5 text-xs font-medium">
                          {tr.from_store_code} → {tr.to_store_code}
                        </td>
                        <td className="px-4 py-2.5 text-xs text-slate-600">
                          {tr.items
                            .map((i) => `${formatNumber(i.quantity)} × ${i.product_name}`)
                            .join(", ")}
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge
                            variant={
                              tr.status === "received"
                                ? "success"
                                : tr.status === "in_transit"
                                ? "warning"
                                : tr.status === "cancelled"
                                ? "danger"
                                : "neutral"
                            }
                          >
                            {tr.status_display}
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            {tr.status === "draft" && (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleTransferAction(tr.id, "confirm")}
                              >
                                Confirmar
                              </Button>
                            )}
                            {(tr.status === "draft" || tr.status === "confirmed") && (
                              <>
                                <Button
                                  size="sm"
                                  onClick={() => handleTransferAction(tr.id, "ship")}
                                >
                                  <Send className="h-3.5 w-3.5" /> Despachar
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => handleTransferAction(tr.id, "cancel")}
                                >
                                  Cancelar
                                </Button>
                              </>
                            )}
                            {tr.status === "in_transit" && (
                              <Button
                                size="sm"
                                onClick={() => handleTransferAction(tr.id, "receive")}
                              >
                                <Truck className="h-3.5 w-3.5" /> Recibir
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Modal: Registrar Lote */}
      <Modal open={lotModalOpen} onClose={() => setLotModalOpen(false)} title="Registrar lote">
        <form onSubmit={handleCreateLot} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Tienda</label>
              <select
                required
                value={lotForm.store_id}
                onChange={(e) => setLotForm({ ...lotForm, store_id: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {stores.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Producto</label>
              <select
                required
                value={lotForm.product_id}
                onChange={(e) => setLotForm({ ...lotForm, product_id: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="">Selecciona producto...</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.sku} · {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Número de lote</label>
              <input
                type="text"
                placeholder="Ej. LOTE-2026-01"
                value={lotForm.lot_number}
                onChange={(e) => setLotForm({ ...lotForm, lot_number: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Cantidad</label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={lotForm.quantity}
                onChange={(e) => setLotForm({ ...lotForm, quantity: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Fecha recepción
              </label>
              <input
                type="date"
                value={lotForm.received_date}
                onChange={(e) => setLotForm({ ...lotForm, received_date: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Fecha vencimiento
              </label>
              <input
                type="date"
                value={lotForm.expiration_date}
                onChange={(e) => setLotForm({ ...lotForm, expiration_date: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={lotForm.add_to_stock}
              onChange={(e) => setLotForm({ ...lotForm, add_to_stock: e.target.checked })}
            />
            Sumar esta cantidad al stock actual de la tienda (desmarca si el lote representa stock
            ya existente)
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setLotModalOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit">Guardar lote</Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Registrar Merma */}
      <Modal
        open={shrinkModalOpen}
        onClose={() => setShrinkModalOpen(false)}
        title="Registrar merma de inventario"
      >
        <form onSubmit={handleCreateShrinkage} className="space-y-3">
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Descuenta el inventario de forma atómica y registra un movimiento de pérdida auditable.
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Tienda</label>
              <select
                required
                value={shrinkForm.store_id}
                onChange={(e) => setShrinkForm({ ...shrinkForm, store_id: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {stores.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Producto</label>
              <select
                required
                value={shrinkForm.product_id}
                onChange={(e) => setShrinkForm({ ...shrinkForm, product_id: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="">Selecciona producto...</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.sku} · {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Causa</label>
              <select
                value={shrinkForm.cause}
                onChange={(e) => setShrinkForm({ ...shrinkForm, cause: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {SHRINKAGE_CAUSES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Cantidad</label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={shrinkForm.quantity}
                onChange={(e) => setShrinkForm({ ...shrinkForm, quantity: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Observaciones</label>
            <input
              type="text"
              placeholder="Ej. Envase roto durante descarga"
              value={shrinkForm.notes}
              onChange={(e) => setShrinkForm({ ...shrinkForm, notes: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setShrinkModalOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit">Registrar merma</Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Nuevo Conteo Físico */}
      <Modal
        open={countModalOpen}
        onClose={() => setCountModalOpen(false)}
        title="Iniciar sesión de conteo físico"
      >
        <form onSubmit={handleStartCount} className="space-y-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Tienda</label>
            <select
              required
              value={countStoreId}
              onChange={(e) => setCountStoreId(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            >
              {stores.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} · {s.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Observaciones opcionales
            </label>
            <input
              type="text"
              placeholder="Ej. Conteo mensual de abarrotes"
              value={countNotes}
              onChange={(e) => setCountNotes(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCountModalOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit">Iniciar conteo</Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Nueva Transferencia */}
      <Modal
        open={transferModalOpen}
        onClose={() => setTransferModalOpen(false)}
        title="Nueva transferencia entre tiendas"
      >
        <form onSubmit={handleCreateTransfer} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Tienda origen
              </label>
              <select
                required
                value={transferForm.from_store_id}
                onChange={(e) =>
                  setTransferForm({ ...transferForm, from_store_id: e.target.value })
                }
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {stores.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Tienda destino
              </label>
              <select
                required
                value={transferForm.to_store_id}
                onChange={(e) => setTransferForm({ ...transferForm, to_store_id: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {stores.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Producto</label>
              <select
                required
                value={transferForm.product_id}
                onChange={(e) => setTransferForm({ ...transferForm, product_id: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="">Selecciona producto...</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.sku} · {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Cantidad</label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={transferForm.quantity}
                onChange={(e) => setTransferForm({ ...transferForm, quantity: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Observaciones</label>
            <input
              type="text"
              placeholder="Ej. Reposición urgente por fin de semana"
              value={transferForm.notes}
              onChange={(e) => setTransferForm({ ...transferForm, notes: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setTransferModalOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit">Crear borrador</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

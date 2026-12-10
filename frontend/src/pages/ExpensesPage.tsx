import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Ban,
  CalendarClock,
  Download,
  FileSpreadsheet,
  Plus,
  Receipt,
  Search,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  ConfirmModal,
  EmptyState,
  Modal,
  Skeleton,
} from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch, getExportUrl } from "@/lib/api";
import { formatUSD } from "@/lib/format";

interface ExpenseRow {
  id: number;
  store: number;
  store_code: string;
  store_name: string;
  category: string;
  category_display: string;
  description: string;
  amount: string;
  expense_date: string;
  payment_method: string;
  payment_method_display: string;
  expense_type: "fixed" | "variable";
  expense_type_display: string;
  frequency: "one_time" | "recurring";
  frequency_display: string;
  status: "paid" | "pending" | "voided";
  status_display: string;
  notes: string;
  receipt_reference: string;
  created_by_name: string;
  void_reason: string;
}

interface ProjectedExpense {
  template_expense_id: number;
  store_code: string;
  category_label: string;
  description: string;
  amount: string;
  projected_date: string;
  expense_type: string;
}

const CATEGORIES = [
  ["rent", "Arriendo"],
  ["salaries", "Sueldos"],
  ["utilities", "Servicios básicos"],
  ["internet", "Internet"],
  ["transport", "Transporte"],
  ["maintenance", "Mantenimiento"],
  ["advertising", "Publicidad"],
  ["commissions", "Comisiones"],
  ["losses", "Pérdidas"],
  ["other", "Otros gastos operativos"],
];

export function ExpensesPage() {
  const { selectedStoreId, stores } = useAuth();
  const { toast } = useToast();

  const [items, setItems] = useState<ExpenseRow[]>([]);
  const [projected, setProjected] = useState<ProjectedExpense[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [catFilter, setCatFilter] = useState("all");

  const [modalOpen, setModalOpen] = useState(false);
  const [voidTarget, setVoidTarget] = useState<ExpenseRow | null>(null);
  const [voidReason, setVoidReason] = useState("");
  const [form, setForm] = useState({
    store: "",
    category: "rent",
    description: "",
    amount: "",
    expense_date: new Date().toISOString().slice(0, 10),
    payment_method: "cash",
    expense_type: "fixed",
    frequency: "one_time",
    status: "paid",
    receipt_reference: "",
    notes: "",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (selectedStoreId) params.set("store_id", selectedStoreId);
      if (statusFilter !== "all") params.set("status", statusFilter);
      if (catFilter !== "all") params.set("category", catFilter);
      if (search.trim()) params.set("search", search.trim());

      const [listRes, projRes] = await Promise.all([
        apiFetch<ExpenseRow[]>(`/finance/expenses/?${params.toString()}`),
        apiFetch<{ items: ProjectedExpense[] }>(
          `/finance/expenses/projected/${selectedStoreId ? `?store_id=${selectedStoreId}` : ""}`
        ),
      ]);
      setItems(listRes);
      setProjected(projRes.items || []);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando gastos", "error");
    } finally {
      setLoading(false);
    }
  }, [selectedStoreId, statusFilter, catFilter, search, toast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const totals = useMemo(() => {
    let paid = 0;
    let pending = 0;
    let proj = 0;
    items.forEach((e) => {
      if (e.status === "paid") paid += parseFloat(e.amount);
      else if (e.status === "pending") pending += parseFloat(e.amount);
    });
    projected.forEach((p) => {
      proj += parseFloat(p.amount);
    });
    return { paid, pending, proj };
  }, [items, projected]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const storeId =
      form.store ||
      (selectedStoreId && selectedStoreId !== "all"
        ? selectedStoreId
        : stores[0]
        ? String(stores[0].id)
        : "");
    try {
      await apiFetch("/finance/expenses/", {
        method: "POST",
        body: JSON.stringify({ ...form, store: Number(storeId) }),
      });
      toast("Gasto registrado correctamente");
      setModalOpen(false);
      setForm({ ...form, description: "", amount: "", receipt_reference: "", notes: "" });
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error registrando gasto", "error");
    }
  };

  const handleMarkPaid = async (exp: ExpenseRow) => {
    await apiFetch(`/finance/expenses/${exp.id}/`, {
      method: "PATCH",
      body: JSON.stringify({ status: "paid" }),
    });
    toast("Gasto marcado como pagado");
    loadData();
  };

  const handleConfirmVoid = async () => {
    if (!voidTarget || !voidReason.trim()) {
      toast("Ingresa el motivo de anulación", "error");
      return;
    }
    try {
      await apiFetch(`/finance/expenses/${voidTarget.id}/void/`, {
        method: "POST",
        body: JSON.stringify({ reason: voidReason.trim() }),
      });
      toast("Gasto anulado");
      setVoidTarget(null);
      setVoidReason("");
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error anulando gasto", "error");
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Gastos operativos
          </h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Control de gastos fijos, variables y recurrentes integrados con Finanzas.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a href={getExportUrl(`/finance/expenses/export/?export_format=csv&store_id=${selectedStoreId || "all"}`)}>
            <Button size="sm" variant="outline">
              <Download className="h-3.5 w-3.5" /> CSV
            </Button>
          </a>
          <a href={getExportUrl(`/finance/expenses/export/?export_format=xlsx&store_id=${selectedStoreId || "all"}`)}>
            <Button size="sm" variant="outline">
              <FileSpreadsheet className="h-3.5 w-3.5" /> Excel
            </Button>
          </a>
          <Button size="sm" onClick={() => setModalOpen(true)}>
            <Plus className="h-4 w-4" /> Registrar gasto
          </Button>
        </div>
      </div>

      {/* KPIs de estado */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
        <Card className="p-4">
          <p className="text-xs text-slate-600">Gastos pagados (listados)</p>
          <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
            {formatUSD(totals.paid)}
          </p>
        </Card>
        <Card className="p-4 border-amber-200/80">
          <p className="text-xs text-amber-800">Gastos pendientes</p>
          <p className="mt-1 text-xl font-semibold text-amber-700 tabular-nums">
            {formatUSD(totals.pending)}
          </p>
        </Card>
        <Card className="p-4 border-sky-200/80">
          <p className="text-xs text-sky-800">Recurrentes proyectados (mes actual)</p>
          <p className="mt-1 text-xl font-semibold text-sky-700 tabular-nums">
            {formatUSD(totals.proj)}
          </p>
          <p className="text-[11px] text-slate-500">
            {projected.length} sin registrar aún (sin duplicar reales)
          </p>
        </Card>
      </div>

      {/* Filtros */}
      <Card className="p-3 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <div className="relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-2.5 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Buscar descripción o comprobante..."
            className="w-full rounded-lg border border-slate-200 pl-8 pr-3 py-1.5 text-xs"
          />
        </div>
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="all">Todas las categorías</option>
          {CATEGORIES.map(([val, lbl]) => (
            <option key={val} value={val}>
              {lbl}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="all">Todos los estados</option>
          <option value="paid">Pagados</option>
          <option value="pending">Pendientes</option>
          <option value="voided">Anulados</option>
        </select>
      </Card>

      {/* Proyección de gastos recurrentes */}
      {projected.length > 0 && (
        <Card className="p-4 border-sky-200/80 bg-sky-50/30">
          <div className="flex items-center gap-2 text-xs font-semibold text-sky-900 mb-2">
            <CalendarClock className="h-4 w-4" />
            Gastos recurrentes proyectados este mes (aún no registrados)
          </div>
          <div className="divide-y divide-slate-200/70 text-xs">
            {projected.map((p) => (
              <div key={`${p.template_expense_id}-${p.projected_date}`} className="flex items-center justify-between py-1.5 gap-2">
                <span>
                  <strong>{p.store_code}</strong> · {p.category_label}: {p.description} ({p.projected_date})
                </span>
                <span className="font-semibold tabular-nums">{formatUSD(p.amount)}</span>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Tabla de gastos */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-4 space-y-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={Receipt}
              title="Sin gastos registrados"
              description="Registra tus gastos operativos (arriendo, sueldos, servicios) para calcular tu ganancia operativa y punto de equilibrio."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-3.5 py-2.5 font-semibold">Fecha</th>
                  <th className="px-3 py-2.5 font-semibold">Tienda</th>
                  <th className="px-3 py-2.5 font-semibold">Categoría / Descripción</th>
                  <th className="px-3 py-2.5 font-semibold">Tipo</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Importe</th>
                  <th className="px-3 py-2.5 font-semibold">Estado</th>
                  <th className="px-3.5 py-2.5 font-semibold text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((e) => (
                  <tr key={e.id} className="hover:bg-slate-50/80">
                    <td className="px-3.5 py-2.5 font-mono text-slate-600">{e.expense_date}</td>
                    <td className="px-3 py-2.5 font-mono">{e.store_code}</td>
                    <td className="px-3 py-2.5">
                      <span className="font-semibold text-slate-900">{e.description}</span>
                      <span className="block text-[11px] text-slate-500">
                        {e.category_display} · {e.payment_method_display}
                        {e.receipt_reference ? ` · Comp. ${e.receipt_reference}` : ""}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge variant="neutral">
                        {e.expense_type_display} · {e.frequency === "recurring" ? "Recurrente" : "Único"}
                      </Badge>
                    </td>
                    <td className="px-3 py-2.5 text-right font-semibold tabular-nums text-slate-900">
                      {formatUSD(e.amount)}
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge
                        variant={
                          e.status === "paid"
                            ? "success"
                            : e.status === "pending"
                            ? "warning"
                            : "danger"
                        }
                      >
                        {e.status_display}
                      </Badge>
                    </td>
                    <td className="px-3.5 py-2.5 text-right">
                      <div className="inline-flex gap-1">
                        {e.status === "pending" && (
                          <Button size="sm" variant="outline" onClick={() => handleMarkPaid(e)}>
                            Pagar
                          </Button>
                        )}
                        {e.status !== "voided" && (
                          <Button size="sm" variant="ghost" onClick={() => setVoidTarget(e)}>
                            <Ban className="h-3.5 w-3.5 text-red-600" />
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

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Registrar gasto operativo">
        <form onSubmit={handleSave} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-700">Tienda</label>
              <select
                value={form.store || (stores[0] ? String(stores[0].id) : "")}
                onChange={(e) => setForm({ ...form, store: e.target.value })}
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
              <label className="text-xs font-medium text-slate-700">Categoría</label>
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                {CATEGORIES.map(([val, lbl]) => (
                  <option key={val} value={val}>
                    {lbl}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Descripción</label>
            <input
              required
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Ej. Arriendo local mes noviembre"
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-700">Importe (USD)</label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={form.amount}
                onChange={(e) => setForm({ ...form, amount: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Fecha</label>
              <input
                type="date"
                required
                value={form.expense_date}
                onChange={(e) => setForm({ ...form, expense_date: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Método de pago</label>
              <select
                value={form.payment_method}
                onChange={(e) => setForm({ ...form, payment_method: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
              >
                <option value="cash">Efectivo</option>
                <option value="transfer">Transferencia</option>
                <option value="card">Tarjeta</option>
                <option value="other">Otro</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-700">Tipo</label>
              <select
                value={form.expense_type}
                onChange={(e) => setForm({ ...form, expense_type: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
              >
                <option value="fixed">Fijo</option>
                <option value="variable">Variable</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Frecuencia</label>
              <select
                value={form.frequency}
                onChange={(e) => setForm({ ...form, frequency: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
              >
                <option value="one_time">Único</option>
                <option value="recurring">Recurrente mensual</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Estado</label>
              <select
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
              >
                <option value="paid">Pagado</option>
                <option value="pending">Pendiente</option>
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Comprobante / Referencia (opcional)</label>
            <input
              value={form.receipt_reference}
              onChange={(e) => setForm({ ...form, receipt_reference: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit">Guardar gasto</Button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        open={Boolean(voidTarget)}
        title="Anular gasto operativo"
        description={
          voidTarget
            ? `¿Deseas anular "${voidTarget.description}" (${formatUSD(voidTarget.amount)})? El registro se conservará para auditoría.`
            : ""
        }
        confirmLabel="Confirmar anulación"
        onCancel={() => {
          setVoidTarget(null);
          setVoidReason("");
        }}
        onConfirm={handleConfirmVoid}
      >
        <input
          value={voidReason}
          onChange={(e) => setVoidReason(e.target.value)}
          placeholder="Motivo obligatorio de anulación..."
          className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
        />
      </ConfirmModal>
    </div>
  );
}

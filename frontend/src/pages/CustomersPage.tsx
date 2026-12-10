import React, { useCallback, useEffect, useState } from "react";
import { Award, Plus, Search, ShieldCheck, Users } from "lucide-react";
import { Badge, Button, Card, EmptyState, Modal, Skeleton } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import { formatDateTimeEC, formatNumber, formatUSD } from "@/lib/format";

interface CustomerRow {
  id: number;
  name: string;
  phone: string;
  email: string;
  preferences_consent: boolean;
  notes: string;
  points_balance: string;
  is_active: boolean;
  created_at: string;
  purchases_count: number;
  total_spent: string;
  average_ticket: string;
  last_purchase_at: string | null;
}

interface PointsHistory {
  customer_id: number;
  points_balance: string;
  logs: {
    id: number;
    event_type: string;
    event_type_display: string;
    points: string;
    description: string;
    created_at: string;
  }[];
}

export function CustomersPage() {
  const { brand } = useAuth();
  const { toast } = useToast();

  const [customers, setCustomers] = useState<CustomerRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<CustomerRow | null>(null);
  const [form, setForm] = useState({
    name: "",
    phone: "",
    email: "",
    preferences_consent: false,
    notes: "",
  });

  const [pointsModal, setPointsModal] = useState<{
    customer: CustomerRow;
    history: PointsHistory | null;
  } | null>(null);

  const loadCustomers = useCallback(async () => {
    setLoading(true);
    try {
      const q = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
      const data = await apiFetch<CustomerRow[]>(`/sales/customers/${q}`);
      setCustomers(data || []);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando clientes", "error");
    } finally {
      setLoading(false);
    }
  }, [search, toast]);

  useEffect(() => {
    const t = setTimeout(loadCustomers, 200);
    return () => clearTimeout(t);
  }, [loadCustomers]);

  const openCreate = () => {
    setEditing(null);
    setForm({ name: "", phone: "", email: "", preferences_consent: false, notes: "" });
    setModalOpen(true);
  };

  const openEdit = (c: CustomerRow) => {
    setEditing(c);
    setForm({
      name: c.name,
      phone: c.phone || "",
      email: c.email || "",
      preferences_consent: c.preferences_consent,
      notes: c.notes || "",
    });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editing) {
        await apiFetch(`/sales/customers/${editing.id}/`, {
          method: "PATCH",
          body: JSON.stringify(form),
        });
        toast("Cliente actualizado");
      } else {
        await apiFetch("/sales/customers/", {
          method: "POST",
          body: JSON.stringify(form),
        });
        toast("Cliente registrado");
      }
      setModalOpen(false);
      loadCustomers();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error guardando cliente", "error");
    }
  };

  const openPoints = async (customer: CustomerRow) => {
    setPointsModal({ customer, history: null });
    try {
      const history = await apiFetch<PointsHistory>(`/sales/customers/${customer.id}/points/`);
      setPointsModal({ customer, history });
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error consultando puntos", "error");
    }
  };

  const totalPoints = customers.reduce((acc, c) => acc + Number(c.points_balance || 0), 0);
  const totalVolume = customers.reduce((acc, c) => acc + Number(c.total_spent || 0), 0);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Clientes frecuentes</h1>
          <p className="text-sm text-slate-500">
            Registro opcional con datos mínimos conforme a la LOPDP Ecuador y programa de puntos.
          </p>
        </div>
        <Button onClick={openCreate}>
          <Plus className="h-4 w-4" /> Nuevo cliente
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Card className="p-4">
          <p className="text-xs font-medium text-slate-500">Clientes registrados</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{customers.length}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-medium text-slate-500">Total comprado acumulado</p>
          <p className="mt-1 text-2xl font-bold text-emerald-600">{formatUSD(totalVolume)}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs font-medium text-slate-500">Puntos vigentes</p>
          <p className="mt-1 text-2xl font-bold text-indigo-600">{formatNumber(totalPoints)}</p>
          <p className="mt-1 text-xs text-slate-500">
            Programa de fidelización: {brand?.loyalty_enabled ? "Activo" : "Desactivado en Configuración"}
          </p>
        </Card>
      </div>

      <Card className="p-4">
        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Buscar por nombre o teléfono..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-sm"
          />
        </div>
      </Card>

      <Card className="overflow-hidden">
        {loading ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : customers.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={Users}
              title="Sin clientes frecuentes registrados"
              description="Registra clientes opcionales para seguimiento de compras y acumulación de puntos en el POS."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Cliente</th>
                  <th className="px-4 py-2.5 font-medium">Contacto</th>
                  <th className="px-4 py-2.5 font-medium text-right">Compras</th>
                  <th className="px-4 py-2.5 font-medium text-right">Total comprado</th>
                  <th className="px-4 py-2.5 font-medium text-right">Ticket promedio</th>
                  <th className="px-4 py-2.5 font-medium text-right">Puntos</th>
                  <th className="px-4 py-2.5 font-medium text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {customers.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <div className="font-medium text-slate-900">{c.name}</div>
                      {c.last_purchase_at && (
                        <div className="text-xs text-slate-400">
                          Última compra: {formatDateTimeEC(c.last_purchase_at)}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-600">
                      <div>{c.phone || "Sin teléfono"}</div>
                      {c.email && <div className="text-slate-400">{c.email}</div>}
                    </td>
                    <td className="px-4 py-2.5 text-right">{c.purchases_count}</td>
                    <td className="px-4 py-2.5 text-right font-semibold">
                      {formatUSD(c.total_spent)}
                    </td>
                    <td className="px-4 py-2.5 text-right text-slate-600">
                      {formatUSD(c.average_ticket)}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <Badge variant="info">{formatNumber(c.points_balance)} pts</Badge>
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Button size="sm" variant="ghost" onClick={() => openPoints(c)}>
                          <Award className="h-3.5 w-3.5" /> Puntos
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => openEdit(c)}>
                          Editar
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? "Editar cliente" : "Registrar cliente frecuente"}
      >
        <form onSubmit={handleSave} className="space-y-3">
          <div className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-2.5 text-xs text-emerald-800">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              Principio de minimización (LOPDP Ecuador): registra únicamente nombre y un medio de
              contacto voluntario. No solicites cédula ni datos sensibles innecesarios.
            </span>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Nombre *</label>
            <input
              type="text"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Teléfono (opcional)
              </label>
              <input
                type="text"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Correo (opcional)
              </label>
              <input
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={form.preferences_consent}
              onChange={(e) => setForm({ ...form, preferences_consent: e.target.checked })}
            />
            El cliente autorizó registrar sus preferencias comerciales
          </label>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Notas comerciales (opcional)
            </label>
            <input
              type="text"
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit">Guardar</Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(pointsModal)}
        onClose={() => setPointsModal(null)}
        title={`Historial de puntos · ${pointsModal?.customer.name ?? ""}`}
      >
        {pointsModal && (
          <div className="space-y-3">
            <div className="rounded-lg bg-slate-50 p-3 text-sm">
              Saldo actual:{" "}
              <strong className="text-indigo-600">
                {formatNumber(pointsModal.customer.points_balance)} puntos
              </strong>
            </div>
            {!pointsModal.history ? (
              <Skeleton className="h-24" />
            ) : pointsModal.history.logs.length === 0 ? (
              <p className="text-sm text-slate-500">Aún no existen movimientos de puntos.</p>
            ) : (
              <div className="max-h-72 divide-y divide-slate-100 overflow-y-auto text-sm">
                {pointsModal.history.logs.map((log) => (
                  <div key={log.id} className="flex items-center justify-between py-2">
                    <div>
                      <p className="font-medium text-slate-900">{log.event_type_display}</p>
                      <p className="text-xs text-slate-500">
                        {log.description} · {formatDateTimeEC(log.created_at)}
                      </p>
                    </div>
                    <span
                      className={`font-semibold ${
                        Number(log.points) >= 0 ? "text-emerald-600" : "text-red-600"
                      }`}
                    >
                      {Number(log.points) >= 0 ? `+${log.points}` : log.points}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}

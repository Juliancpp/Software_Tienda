import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bell,
  Check,
  CheckCheck,
  Clock,
  ExternalLink,
  RefreshCw,
} from "lucide-react";
import { Badge, Button, SlideOver } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import { formatDateTimeEC } from "@/lib/format";

interface SmartAlertItem {
  id: number;
  alert_type: string;
  alert_type_display: string;
  priority: "critical" | "high" | "medium" | "low";
  priority_display: string;
  store_code: string | null;
  title: string;
  description: string;
  action_url: string;
  recommended_action: string;
  is_read: boolean;
  is_resolved: boolean;
  updated_at: string;
}

export function NotificationsBell() {
  const { user, selectedStoreId } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<SmartAlertItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [priorityFilter, setPriorityFilter] = useState("all");
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);

  const loadAlerts = useCallback(async () => {
    if (!user || user.is_cashier) return;
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (selectedStoreId) params.set("store_id", selectedStoreId);
      if (priorityFilter !== "all") params.set("priority", priorityFilter);
      const res = await apiFetch<{ unread_count: number; items: SmartAlertItem[] }>(
        `/finance/alerts/?${params.toString()}`
      );
      setItems(res.items);
      setUnreadCount(res.unread_count);
    } catch {
      // ignore initial load errors
    } finally {
      setLoading(false);
    }
  }, [user, selectedStoreId, priorityFilter]);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  if (!user || user.is_cashier) return null;

  const handleSync = async () => {
    setSyncing(true);
    try {
      await apiFetch("/finance/alerts/sync/", {
        method: "POST",
        body: JSON.stringify({ store_id: selectedStoreId || "all" }),
      });
      await loadAlerts();
      toast("Alertas actualizadas");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error actualizando alertas", "error");
    } finally {
      setSyncing(false);
    }
  };

  const handleMarkAllRead = async () => {
    await apiFetch("/finance/alerts/mark-all-read/", {
      method: "POST",
      body: JSON.stringify({ store_id: selectedStoreId || "all" }),
    });
    await loadAlerts();
  };

  const handleAction = async (
    id: number,
    payload: { is_read?: boolean; resolve?: boolean; snooze_hours?: number }
  ) => {
    await apiFetch(`/finance/alerts/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    await loadAlerts();
  };

  const priorityVariant = (p: SmartAlertItem["priority"]) =>
    p === "critical"
      ? "danger"
      : p === "high"
      ? "warning"
      : p === "medium"
      ? "info"
      : "neutral";

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setOpen(true);
          loadAlerts();
        }}
        className="relative rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40 transition-colors"
        aria-label="Centro de alertas inteligentes"
        title="Alertas inteligentes"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white tabular-nums">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      <SlideOver
        open={open}
        onClose={() => setOpen(false)}
        title="Centro de alertas inteligentes"
        subtitle="Riesgos de inventario, márgenes, vencimientos, pedidos y finanzas."
        widthClass="w-full sm:w-[460px] max-w-[520px]"
        headerActions={
          <Button size="sm" variant="outline" onClick={handleSync} disabled={syncing}>
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
            Evaluar
          </Button>
        }
      >
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="all">Todas las prioridades</option>
              <option value="critical">Críticas</option>
              <option value="high">Altas</option>
              <option value="medium">Medias</option>
              <option value="low">Bajas</option>
            </select>
            {unreadCount > 0 && (
              <Button size="sm" variant="ghost" onClick={handleMarkAllRead}>
                <CheckCheck className="h-3.5 w-3.5" />
                Marcar todo leído
              </Button>
            )}
          </div>

          {loading ? (
            <p className="py-8 text-center text-xs text-slate-500">Cargando alertas...</p>
          ) : items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 bg-white p-8 text-center">
              <Bell className="mx-auto h-6 w-6 text-slate-400 mb-2" />
              <p className="text-sm font-medium text-slate-800">Sin alertas pendientes</p>
              <p className="mt-1 text-xs text-slate-500">
                Pulsa &ldquo;Evaluar&rdquo; para analizar el estado actual del negocio.
              </p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {items.map((a) => (
                <div
                  key={a.id}
                  className={`rounded-xl border p-3.5 bg-white transition-colors ${
                    a.is_read ? "border-slate-200/80" : "border-emerald-300 shadow-sm"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant={priorityVariant(a.priority)}>
                        {a.priority_display}
                      </Badge>
                      <Badge variant="neutral">{a.alert_type_display}</Badge>
                      {a.store_code && (
                        <span className="font-mono text-[10px] text-slate-500">
                          {a.store_code}
                        </span>
                      )}
                    </div>
                    <span className="text-[10px] text-slate-400 shrink-0">
                      {formatDateTimeEC(a.updated_at)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs font-semibold text-slate-900">
                    {a.title}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-600 leading-relaxed">
                    {a.description}
                  </p>
                  {a.recommended_action && (
                    <p className="mt-1.5 text-[11px] font-medium text-emerald-700">
                      Sugerencia: {a.recommended_action}
                    </p>
                  )}
                  <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
                    <div className="flex items-center gap-1">
                      {!a.is_read && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => handleAction(a.id, { is_read: true })}
                        >
                          <Check className="h-3 w-3" /> Leída
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleAction(a.id, { snooze_hours: 24 })}
                      >
                        <Clock className="h-3 w-3" /> 24h
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleAction(a.id, { resolve: true })}
                      >
                        Resolver
                      </Button>
                    </div>
                    {a.action_url && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setOpen(false);
                          navigate(a.action_url);
                        }}
                      >
                        Ir
                        <ExternalLink className="h-3 w-3" />
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </SlideOver>
    </>
  );
}

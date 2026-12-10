import React, { useCallback, useEffect, useState } from "react";
import {
  Bell,
  Database,
  HelpCircle,
  Info,
  Layers,
  Moon,
  Palette,
  RotateCcw,
  Save,
  ShoppingCart,
  Sliders,
  Sparkles,
  Sun,
} from "lucide-react";
import { Badge, Button, Card, Skeleton } from "@/components/ui/Primitives";
import { ForecastMethodsModal } from "@/components/settings/ForecastMethodsModal";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { useTheme } from "@/hooks/useTheme";
import { apiFetch } from "@/lib/api";
import {
  DemandHorizon,
  DemandPlanningSettings,
  ForecastMethodOption,
} from "@/types/demand";

interface SystemSettingsPayload {
  app_name: string;
  tagline: string;
  primary_color: string;
  logo_url: string;
  allow_negative_stock: boolean;
  max_cashier_discount_pct: string;
  receipt_footer_note: string;
  receipt_paper_width: "58mm" | "80mm";
  business_phone: string;
  business_address: string;
  default_target_margin_pct: string;
  abc_a_threshold_pct: string;
  abc_b_threshold_pct: string;
  xyz_x_cv_threshold: string;
  xyz_y_cv_threshold: string;
  stagnant_days_default: number;
  expiry_alert_days: number;
  allow_expired_sale: boolean;
  loyalty_enabled: boolean;
  loyalty_points_per_usd: string;
  loyalty_point_value_usd: string;
  enabled_alert_categories: string[];
  backup_retention_days: number;
}

type SettingsTab = "demand" | "appearance" | "general" | "pos" | "margins" | "inventory_backups";

const ALERT_CATEGORY_OPTIONS = [
  { key: "stockout_risk", label: "Riesgo de agotamiento y stock cero" },
  { key: "excess_inventory", label: "Exceso de inventario" },
  { key: "margin_low", label: "Márgenes bajos / venta bajo costo" },
  { key: "expiry", label: "Lotes vencidos o próximos a vencer" },
  { key: "delayed_po", label: "Órdenes de compra retrasadas" },
  { key: "pending_expense", label: "Gastos pendientes" },
  { key: "cash_diff", label: "Diferencias de caja" },
  { key: "stale_data", label: "Datos históricos desactualizados" },
  { key: "backup", label: "Respaldos pendientes o fallidos" },
];

export function SettingsPage() {
  const { user, stores, selectedStoreId, refreshMe } = useAuth();
  const { theme, setTheme } = useTheme();
  const { toast } = useToast();

  const [activeTab, setActiveTab] = useState<SettingsTab>("demand");

  // Configuración general/empresarial (solo SuperAdmin)
  const [sysForm, setSysForm] = useState<SystemSettingsPayload | null>(null);
  const [savingSys, setSavingSys] = useState(false);

  // Planificación de demanda (por tienda o global)
  const [demandScope, setDemandScope] = useState<string>(() => {
    if (user?.is_superadmin) return "global";
    return selectedStoreId && selectedStoreId !== "all"
      ? selectedStoreId
      : stores[0]
      ? String(stores[0].id)
      : "";
  });
  const [demandForm, setDemandForm] = useState<DemandPlanningSettings | null>(null);
  const [loadingDemand, setLoadingDemand] = useState(true);
  const [savingDemand, setSavingDemand] = useState(false);
  const [resettingDemand, setResettingDemand] = useState(false);
  const [methodsModalOpen, setMethodsModalOpen] = useState(false);

  useEffect(() => {
    if (!user?.is_superadmin) return;
    apiFetch<SystemSettingsPayload>("/stores/settings/")
      .then(setSysForm)
      .catch((err) =>
        toast(
          err instanceof Error ? err.message : "Error cargando configuración general",
          "error"
        )
      );
  }, [user?.is_superadmin, toast]);

  useEffect(() => {
    if (!demandScope && stores.length > 0) {
      setDemandScope(user?.is_superadmin ? "global" : String(stores[0].id));
    }
  }, [demandScope, stores, user?.is_superadmin]);

  const loadDemandSettings = useCallback(async () => {
    if (!demandScope && !user?.is_superadmin) return;
    setLoadingDemand(true);
    try {
      const q = demandScope && demandScope !== "global" ? `?store_id=${demandScope}` : "";
      const res = await apiFetch<DemandPlanningSettings>(`/stores/demand-settings/${q}`);
      setDemandForm(res);
    } catch (err) {
      toast(
        err instanceof Error
          ? err.message
          : "Error cargando configuración de planificación de demanda",
        "error"
      );
    } finally {
      setLoadingDemand(false);
    }
  }, [demandScope, user?.is_superadmin, toast]);

  useEffect(() => {
    loadDemandSettings();
  }, [loadDemandSettings]);

  const handleSaveSystem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sysForm) return;
    setSavingSys(true);
    try {
      await apiFetch("/stores/settings/", {
        method: "PATCH",
        body: JSON.stringify(sysForm),
      });
      await refreshMe();
      toast("Configuración guardada y aplicada");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error guardando configuración", "error");
    } finally {
      setSavingSys(false);
    }
  };

  const handleSaveDemand = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!demandForm) return;
    setSavingDemand(true);
    try {
      const q = demandScope && demandScope !== "global" ? `?store_id=${demandScope}` : "";
      const saved = await apiFetch<DemandPlanningSettings>(`/stores/demand-settings/${q}`, {
        method: "PATCH",
        body: JSON.stringify({
          default_horizon: demandForm.default_horizon,
          history_days: Number(demandForm.history_days),
          safety_stock_pct: demandForm.safety_stock_pct,
          default_lead_time_days: Number(demandForm.default_lead_time_days),
          forecast_method: demandForm.forecast_method,
          coverage_alert_days: Number(demandForm.coverage_alert_days),
          show_financial_projection: demandForm.show_financial_projection,
          show_purchase_recommendations: demandForm.show_purchase_recommendations,
        }),
      });
      setDemandForm(saved);
      toast("Planificación de demanda guardada; ya se refleja en el análisis.");
    } catch (err) {
      toast(
        err instanceof Error ? err.message : "Error guardando planificación de demanda",
        "error"
      );
    } finally {
      setSavingDemand(false);
    }
  };

  const handleResetDemand = async () => {
    setResettingDemand(true);
    try {
      const q = demandScope && demandScope !== "global" ? `?store_id=${demandScope}` : "";
      const reset = await apiFetch<DemandPlanningSettings>(`/stores/demand-settings/${q}`, {
        method: "POST",
        body: JSON.stringify({ action: "reset" }),
      });
      setDemandForm(reset);
      toast("Valores predeterminados de planificación restaurados");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error restaurando valores", "error");
    } finally {
      setResettingDemand(false);
    }
  };

  const tabs: { id: SettingsTab; label: string; icon: React.ElementType; superOnly?: boolean }[] = [
    { id: "demand", label: "Planificación de demanda", icon: Sparkles },
    { id: "appearance", label: "Apariencia (usuario)", icon: Palette },
    { id: "general", label: "General y marca", icon: Sliders, superOnly: true },
    { id: "pos", label: "POS y fidelización", icon: ShoppingCart, superOnly: true },
    { id: "margins", label: "Márgenes y ABC-XYZ", icon: Layers, superOnly: true },
    { id: "inventory_backups", label: "Inventario, alertas y respaldos", icon: Database, superOnly: true },
  ];

  const visibleTabs = tabs.filter((t) => !t.superOnly || user?.is_superadmin);

  return (
    <div className="max-w-5xl space-y-6 animate-fade-in">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Configuración centralizada
        </h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Diferencia preferencias de usuario, reglas por tienda y parámetros globales en USD
          (America/Guayaquil).
        </p>
      </div>

      {/* Pestañas modulares */}
      <div className="flex flex-wrap gap-1.5 rounded-xl border border-slate-200 bg-white p-1.5">
        {visibleTabs.map((t) => {
          const Icon = t.icon;
          const isActive = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-medium transition-colors ${
                isActive
                  ? "bg-brand-600 text-white shadow-sm"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB: PLANIFICACIÓN DE DEMANDA */}
      {activeTab === "demand" && (
        <Card className="space-y-5 p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
            <div className="flex items-start gap-2.5">
              <div className="mt-0.5 rounded-lg bg-emerald-50 p-2 text-emerald-700">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">Planificación de demanda</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Configuración por tienda o global para horizonte, historial, stock de seguridad y
                  método estadístico.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <label className="text-xs font-medium text-slate-600">Ámbito:</label>
              <select
                value={demandScope}
                onChange={(e) => setDemandScope(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
              >
                {user?.is_superadmin && <option value="global">Global (predeterminado)</option>}
                {stores.map((s) => (
                  <option key={s.id} value={String(s.id)}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-start gap-2 rounded-lg border border-slate-200/80 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
            <span>
              Los cambios se reflejan inmediatamente al consultar <strong>Inteligencia de demanda</strong>{" "}
              sin reiniciar el servidor.
            </span>
          </div>

          {loadingDemand || !demandForm ? (
            <div className="space-y-3">
              <Skeleton className="h-12" />
              <Skeleton className="h-12" />
            </div>
          ) : (
            <form onSubmit={handleSaveDemand} className="space-y-4">
              {demandForm.inherited_from_global && (
                <div className="flex items-center gap-2 text-xs text-slate-600">
                  <Badge variant="info">Heredando configuración global</Badge>
                  <span>Al guardar se creará una configuración específica para esta tienda.</span>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Horizonte predeterminado
                  </label>
                  <select
                    value={demandForm.default_horizon}
                    onChange={(e) =>
                      setDemandForm({
                        ...demandForm,
                        default_horizon: e.target.value as DemandHorizon,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
                  >
                    <option value="daily">Diario (1 día)</option>
                    <option value="weekly">Semanal (7 días)</option>
                    <option value="monthly">Mensual (30 días)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Días de historial utilizados
                  </label>
                  <input
                    type="number"
                    min={7}
                    max={365}
                    required
                    value={demandForm.history_days}
                    onChange={(e) =>
                      setDemandForm({
                        ...demandForm,
                        history_days: parseInt(e.target.value, 10) || 28,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Stock de seguridad (%)
                  </label>
                  <input
                    type="number"
                    step="0.5"
                    min={0}
                    max={200}
                    required
                    value={demandForm.safety_stock_pct}
                    onChange={(e) =>
                      setDemandForm({ ...demandForm, safety_stock_pct: e.target.value })
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Plazo de entrega predeterminado (días)
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={180}
                    required
                    value={demandForm.default_lead_time_days}
                    onChange={(e) =>
                      setDemandForm({
                        ...demandForm,
                        default_lead_time_days: Math.max(0, parseInt(e.target.value, 10) || 0),
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between gap-1">
                    <label className="block text-xs font-medium text-slate-700">
                      Método de predicción
                    </label>
                    <button
                      type="button"
                      onClick={() => setMethodsModalOpen(true)}
                      className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium text-emerald-700 hover:bg-emerald-50"
                    >
                      <HelpCircle className="h-3.5 w-3.5" />
                      ¿Cómo funciona?
                    </button>
                  </div>
                  <select
                    value={demandForm.forecast_method}
                    onChange={(e) =>
                      setDemandForm({
                        ...demandForm,
                        forecast_method: e.target.value as ForecastMethodOption,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
                  >
                    <option value="auto">Automático (selección por validación temporal)</option>
                    <option value="moving_average">Media móvil simple</option>
                    <option value="weighted_moving_average">Media móvil ponderada</option>
                    <option value="linear_trend">Tendencia lineal amortiguada</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Umbral de cobertura para alertas (días)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={180}
                    required
                    value={demandForm.coverage_alert_days}
                    onChange={(e) =>
                      setDemandForm({
                        ...demandForm,
                        coverage_alert_days: Math.max(1, parseInt(e.target.value, 10) || 7),
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="flex flex-wrap gap-6 pt-2">
                <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={demandForm.show_financial_projection}
                    onChange={(e) =>
                      setDemandForm({
                        ...demandForm,
                        show_financial_projection: e.target.checked,
                      })
                    }
                  />
                  Mostrar proyección financiera
                </label>
                <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={demandForm.show_purchase_recommendations}
                    onChange={(e) =>
                      setDemandForm({
                        ...demandForm,
                        show_purchase_recommendations: e.target.checked,
                      })
                    }
                  />
                  Mostrar recomendaciones de compra
                </label>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                <Button
                  type="button"
                  variant="outline"
                  disabled={resettingDemand}
                  onClick={handleResetDemand}
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Restaurar predeterminados
                </Button>
                <Button type="submit" disabled={savingDemand}>
                  <Save className="h-3.5 w-3.5" />
                  {savingDemand ? "Guardando..." : "Guardar planificación"}
                </Button>
              </div>
            </form>
          )}
        </Card>
      )}

      {/* TAB: APARIENCIA (POR USUARIO) */}
      {activeTab === "appearance" && (
        <Card className="space-y-4 p-6">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Preferencia visual del usuario</h2>
            <p className="text-xs text-slate-500">
              Se guarda en tu perfil de usuario y se aplica en todos tus dispositivos.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {[
              { id: "light" as const, label: "Modo claro", desc: "Fondo limpio de alto contraste", icon: Sun },
              { id: "dark" as const, label: "Modo oscuro", desc: "Reduce fatiga visual nocturna", icon: Moon },
              { id: "system" as const, label: "Automático (SO)", desc: "Sigue la preferencia del sistema", icon: Palette },
            ].map((opt) => {
              const Icon = opt.icon;
              const selected = theme === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    setTheme(opt.id);
                    toast(`Tema cambiado a ${opt.label}`);
                  }}
                  className={`flex flex-col items-start rounded-xl border p-4 text-left transition-colors ${
                    selected
                      ? "border-brand-600 bg-emerald-50/40 ring-2 ring-brand-600/20"
                      : "border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <Icon className="h-5 w-5 text-brand-600" />
                  <p className="mt-2 text-sm font-semibold text-slate-900">{opt.label}</p>
                  <p className="mt-0.5 text-xs text-slate-500">{opt.desc}</p>
                </button>
              );
            })}
          </div>
        </Card>
      )}

      {/* TABS DE SUPERADMIN */}
      {user?.is_superadmin &&
        (activeTab === "general" ||
          activeTab === "pos" ||
          activeTab === "margins" ||
          activeTab === "inventory_backups") && (
          <Card className="p-6">
            {!sysForm ? (
              <Skeleton className="h-48" />
            ) : (
              <form onSubmit={handleSaveSystem} className="space-y-4">
                {activeTab === "general" && (
                  <>
                    <h2 className="text-base font-semibold text-slate-900">
                      Identidad comercial y comprobantes
                    </h2>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                      <div>
                        <label className="text-xs font-medium text-slate-700">Nombre comercial</label>
                        <input
                          required
                          value={sysForm.app_name}
                          onChange={(e) => setSysForm({ ...sysForm, app_name: e.target.value })}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Color principal (HEX)
                        </label>
                        <input
                          value={sysForm.primary_color}
                          onChange={(e) => setSysForm({ ...sysForm, primary_color: e.target.value })}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">Subtítulo</label>
                        <input
                          value={sysForm.tagline}
                          onChange={(e) => setSysForm({ ...sysForm, tagline: e.target.value })}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          URL del logotipo (opcional)
                        </label>
                        <input
                          value={sysForm.logo_url}
                          onChange={(e) => setSysForm({ ...sysForm, logo_url: e.target.value })}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">Teléfono de contacto</label>
                        <input
                          value={sysForm.business_phone}
                          onChange={(e) => setSysForm({ ...sysForm, business_phone: e.target.value })}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Ancho térmico predeterminado
                        </label>
                        <select
                          value={sysForm.receipt_paper_width}
                          onChange={(e) =>
                            setSysForm({
                              ...sysForm,
                              receipt_paper_width: e.target.value as "58mm" | "80mm",
                            })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
                        >
                          <option value="80mm">80 mm (estándar)</option>
                          <option value="58mm">58 mm (compacto)</option>
                        </select>
                      </div>
                    </div>
                    <div>
                      <label className="text-xs font-medium text-slate-700">Dirección comercial</label>
                      <input
                        value={sysForm.business_address}
                        onChange={(e) => setSysForm({ ...sysForm, business_address: e.target.value })}
                        className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="text-xs font-medium text-slate-700">
                        Nota legal en comprobante no fiscal
                      </label>
                      <input
                        value={sysForm.receipt_footer_note}
                        onChange={(e) =>
                          setSysForm({ ...sysForm, receipt_footer_note: e.target.value })
                        }
                        className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                      />
                    </div>
                  </>
                )}

                {activeTab === "pos" && (
                  <>
                    <h2 className="text-base font-semibold text-slate-900">
                      Reglas de Punto de Venta y Fidelización
                    </h2>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Descuento máximo permitido a cajeros (%)
                        </label>
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          max="100"
                          value={sysForm.max_cashier_discount_pct}
                          onChange={(e) =>
                            setSysForm({ ...sysForm, max_cashier_discount_pct: e.target.value })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div className="flex items-end pb-2">
                        <label className="flex items-center gap-2 text-xs text-slate-700">
                          <input
                            type="checkbox"
                            checked={sysForm.allow_negative_stock}
                            onChange={(e) =>
                              setSysForm({ ...sysForm, allow_negative_stock: e.target.checked })
                            }
                          />
                          Permitir ventas con inventario negativo (no recomendado)
                        </label>
                      </div>
                    </div>

                    <div className="space-y-3 border-t border-slate-100 pt-4">
                      <label className="flex items-center gap-2 text-sm font-medium text-slate-800">
                        <input
                          type="checkbox"
                          checked={sysForm.loyalty_enabled}
                          onChange={(e) =>
                            setSysForm({ ...sysForm, loyalty_enabled: e.target.checked })
                          }
                        />
                        Activar programa de puntos para clientes frecuentes
                      </label>
                      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        <div>
                          <label className="text-xs font-medium text-slate-700">
                            Puntos otorgados por cada $1 USD de compra
                          </label>
                          <input
                            type="number"
                            step="0.1"
                            min="0"
                            value={sysForm.loyalty_points_per_usd}
                            onChange={(e) =>
                              setSysForm({ ...sysForm, loyalty_points_per_usd: e.target.value })
                            }
                            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                          />
                        </div>
                        <div>
                          <label className="text-xs font-medium text-slate-700">
                            Valor de canje por punto (USD)
                          </label>
                          <input
                            type="number"
                            step="0.001"
                            min="0"
                            value={sysForm.loyalty_point_value_usd}
                            onChange={(e) =>
                              setSysForm({ ...sysForm, loyalty_point_value_usd: e.target.value })
                            }
                            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                          />
                        </div>
                      </div>
                    </div>
                  </>
                )}

                {activeTab === "margins" && (
                  <>
                    <h2 className="text-base font-semibold text-slate-900">
                      Márgenes objetivo y umbrales ABC-XYZ
                    </h2>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Margen bruto objetivo global (%)
                        </label>
                        <input
                          type="number"
                          step="0.5"
                          min="0"
                          max="94.9"
                          value={sysForm.default_target_margin_pct}
                          onChange={(e) =>
                            setSysForm({ ...sysForm, default_target_margin_pct: e.target.value })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Umbral clase A (% acumulado)
                        </label>
                        <input
                          type="number"
                          step="1"
                          value={sysForm.abc_a_threshold_pct}
                          onChange={(e) =>
                            setSysForm({ ...sysForm, abc_a_threshold_pct: e.target.value })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Umbral clase B (% acumulado)
                        </label>
                        <input
                          type="number"
                          step="1"
                          value={sysForm.abc_b_threshold_pct}
                          onChange={(e) =>
                            setSysForm({ ...sysForm, abc_b_threshold_pct: e.target.value })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          XYZ: CV máximo clase X (estable)
                        </label>
                        <input
                          type="number"
                          step="0.05"
                          value={sysForm.xyz_x_cv_threshold}
                          onChange={(e) =>
                            setSysForm({ ...sysForm, xyz_x_cv_threshold: e.target.value })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          XYZ: CV máximo clase Y (moderada)
                        </label>
                        <input
                          type="number"
                          step="0.05"
                          value={sysForm.xyz_y_cv_threshold}
                          onChange={(e) =>
                            setSysForm({ ...sysForm, xyz_y_cv_threshold: e.target.value })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Días para detectar inventario estancado
                        </label>
                        <input
                          type="number"
                          min={7}
                          max={180}
                          value={sysForm.stagnant_days_default}
                          onChange={(e) =>
                            setSysForm({
                              ...sysForm,
                              stagnant_days_default: parseInt(e.target.value, 10) || 30,
                            })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                    </div>
                  </>
                )}

                {activeTab === "inventory_backups" && (
                  <>
                    <h2 className="text-base font-semibold text-slate-900">
                      Caducidad, categorías de alertas y respaldos
                    </h2>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Anticipación alerta de caducidad (días)
                        </label>
                        <input
                          type="number"
                          min={1}
                          max={365}
                          value={sysForm.expiry_alert_days}
                          onChange={(e) =>
                            setSysForm({
                              ...sysForm,
                              expiry_alert_days: parseInt(e.target.value, 10) || 15,
                            })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="text-xs font-medium text-slate-700">
                          Retención de respaldos PostgreSQL (días)
                        </label>
                        <input
                          type="number"
                          min={1}
                          max={365}
                          value={sysForm.backup_retention_days}
                          onChange={(e) =>
                            setSysForm({
                              ...sysForm,
                              backup_retention_days: parseInt(e.target.value, 10) || 30,
                            })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                        />
                      </div>
                      <div className="flex items-end pb-2">
                        <label className="flex items-center gap-2 text-xs text-slate-700">
                          <input
                            type="checkbox"
                            checked={sysForm.allow_expired_sale}
                            onChange={(e) =>
                              setSysForm({ ...sysForm, allow_expired_sale: e.target.checked })
                            }
                          />
                          Permitir venta de lotes vencidos (no recomendado)
                        </label>
                      </div>
                    </div>

                    <div className="border-t border-slate-100 pt-3">
                      <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                        <Bell className="h-3.5 w-3.5 text-brand-600" /> Categorías activas en el
                        Centro de alertas
                      </p>
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                        {ALERT_CATEGORY_OPTIONS.map((opt) => {
                          const enabled =
                            !sysForm.enabled_alert_categories ||
                            sysForm.enabled_alert_categories.length === 0 ||
                            sysForm.enabled_alert_categories.includes(opt.key);
                          return (
                            <label key={opt.key} className="flex items-center gap-2 text-xs text-slate-700">
                              <input
                                type="checkbox"
                                checked={enabled}
                                onChange={() => {
                                  const current =
                                    sysForm.enabled_alert_categories &&
                                    sysForm.enabled_alert_categories.length > 0
                                      ? sysForm.enabled_alert_categories
                                      : ALERT_CATEGORY_OPTIONS.map((o) => o.key);
                                  const next = current.includes(opt.key)
                                    ? current.filter((x) => x !== opt.key)
                                    : [...current, opt.key];
                                  setSysForm({ ...sysForm, enabled_alert_categories: next });
                                }}
                              />
                              {opt.label}
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  </>
                )}

                <div className="flex justify-end border-t border-slate-100 pt-3">
                  <Button type="submit" disabled={savingSys}>
                    <Save className="h-3.5 w-3.5" />
                    {savingSys ? "Guardando..." : "Guardar cambios"}
                  </Button>
                </div>
              </form>
            )}
          </Card>
        )}

      <ForecastMethodsModal open={methodsModalOpen} onClose={() => setMethodsModalOpen(false)} />
    </div>
  );
}

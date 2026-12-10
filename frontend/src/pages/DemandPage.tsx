import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  Calendar,
  ChevronRight,
  Filter,
  Info,
  Minus,
  PackageCheck,
  RefreshCw,
  Search,
  Settings,
  ShoppingBag,
  Store as StoreIcon,
  TrendingUp,
  X,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  InfoTooltip,
  Skeleton,
} from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { ProductDemandPopover } from "@/components/demand/ProductDemandPopover";
import {
  ProductDetailDrawer,
  qualityBadgeVariant,
  statusBadgeVariant,
} from "@/components/demand/ProductDetailDrawer";
import {
  FINANCIAL_TOOLTIPS,
  FinancialBreakdownDrawer,
  FinancialFocus,
} from "@/components/demand/FinancialBreakdownDrawer";
import { PurchasePlannerTab } from "@/components/demand/PurchasePlannerTab";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import {
  cn,
  formatDateEC,
  formatNumberES,
  formatUSD,
  pluralizeUnit,
} from "@/lib/format";
import {
  DemandHorizon,
  DemandItem,
  DemandProductDetailResponse,
  DemandResponse,
} from "@/types/demand";

type SortKey = "urgency" | "profit" | "demand" | "investment" | "coverage";
type KpiClassificationFilter =
  | "needs_restock"
  | "urgent_purchase"
  | "excess_inventory"
  | null;

const KPI_FILTER_LABELS: Record<Exclude<KpiClassificationFilter, null>, string> = {
  needs_restock: "Necesitan reposición",
  urgent_purchase: "Riesgo de agotamiento",
  excess_inventory: "Exceso de inventario",
};

export function DemandPage() {
  const { selectedStoreId } = useAuth();
  const { toast } = useToast();

  const [activeTab, setActiveTab] = useState<"analysis" | "planner">("analysis");
  const [data, setData] = useState<DemandResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Filtros de servidor
  const [horizon, setHorizon] = useState<DemandHorizon | "">("");
  const [referenceDate, setReferenceDate] = useState<string>("");
  const [categoryId, setCategoryId] = useState<string>("all");

  // Filtros interactivos locales (usando las mismas reglas de clasificación del backend)
  const [search, setSearch] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState<string>("all");
  const [qualityFilter, setQualityFilter] = useState("all");
  const [sortBy, setSortBy] = useState<SortKey>("urgency");
  const [showMethodology, setShowMethodology] = useState(false);

  // Desglose financiero
  const [financialDrawerOpen, setFinancialDrawerOpen] = useState(false);
  const [financialFocus, setFinancialFocus] = useState<FinancialFocus>("revenue");

  // Panel de detalle con caché en memoria por clave
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedDetailItem, setSelectedDetailItem] = useState<DemandItem | null>(
    null
  );
  const [detailLoading, setDetailLoading] = useState(false);
  const detailCacheRef = useRef<Map<string, DemandItem>>(new Map());
  const tableSectionRef = useRef<HTMLDivElement | null>(null);

  const loadDemand = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const params = new URLSearchParams();
      if (selectedStoreId) params.set("store_id", selectedStoreId);
      if (horizon) params.set("horizon", horizon);
      if (referenceDate) params.set("reference_date", referenceDate);
      if (categoryId && categoryId !== "all") params.set("category_id", categoryId);

      const res = await apiFetch<DemandResponse>(
        `/analytics/demand/?${params.toString()}`
      );
      setData(res);
      detailCacheRef.current.clear();
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "No se pudo cargar el análisis de inteligencia de demanda.";
      setErrorMsg(msg);
      toast(msg, "error");
    } finally {
      setLoading(false);
    }
  }, [selectedStoreId, horizon, referenceDate, categoryId, toast]);

  useEffect(() => {
    loadDemand();
  }, [loadDemand]);

  const effectiveHorizon: DemandHorizon =
    (horizon || data?.meta.horizon || "weekly") as DemandHorizon;
  const effectiveRefDate = referenceDate || data?.meta.reference_date || "";

  const activeKpiFilter: KpiClassificationFilter =
    urgencyFilter === "needs_restock" ||
    urgencyFilter === "urgent_purchase" ||
    urgencyFilter === "excess_inventory"
      ? urgencyFilter
      : null;

  const handleToggleKpiFilter = (target: Exclude<KpiClassificationFilter, null>) => {
    if (urgencyFilter === target) {
      setUrgencyFilter("all");
      return;
    }
    setUrgencyFilter(target);
    if (activeTab !== "analysis") {
      setActiveTab("analysis");
    }
    window.setTimeout(() => {
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")
        .matches;
      tableSectionRef.current?.scrollIntoView({
        behavior: reduced ? "auto" : "smooth",
        block: "start",
      });
    }, 40);
  };

  const openFinancialBreakdown = (focus: FinancialFocus) => {
    setFinancialFocus(focus);
    setFinancialDrawerOpen(true);
  };

  const openProductDetail = useCallback(
    async (row: DemandItem) => {
      setFinancialDrawerOpen(false);
      setDrawerOpen(true);
      const cacheKey = `${row.store_id}:${row.product_id}:${effectiveHorizon}:${effectiveRefDate}`;
      const cached = detailCacheRef.current.get(cacheKey);
      if (cached) {
        setSelectedDetailItem(cached);
        setDetailLoading(false);
        return;
      }

      setSelectedDetailItem(row);
      setDetailLoading(true);
      try {
        const params = new URLSearchParams();
        params.set("store_id", String(row.store_id));
        if (effectiveHorizon) params.set("horizon", effectiveHorizon);
        if (effectiveRefDate) params.set("reference_date", effectiveRefDate);

        const res = await apiFetch<DemandProductDetailResponse>(
          `/analytics/demand/product/${row.product_id}/?${params.toString()}`
        );
        detailCacheRef.current.set(cacheKey, res.item);
        setSelectedDetailItem(res.item);
      } catch (err) {
        toast(
          err instanceof Error
            ? err.message
            : "Error cargando el informe individual del producto.",
          "error"
        );
      } finally {
        setDetailLoading(false);
      }
    },
    [effectiveHorizon, effectiveRefDate, toast]
  );

  // Filtrado usando exclusivamente los campos clasificados por el backend
  const filteredItems = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    const list = data.items.filter((it) => {
      if (urgencyFilter === "needs_restock") {
        if (!it.needs_restock) return false;
      } else if (
        urgencyFilter !== "all" &&
        it.recommendation_status !== urgencyFilter
      ) {
        return false;
      }
      if (qualityFilter !== "all" && it.estimation_quality !== qualityFilter) {
        return false;
      }
      if (q) {
        const matches =
          it.name.toLowerCase().includes(q) ||
          it.sku.toLowerCase().includes(q) ||
          it.category_name.toLowerCase().includes(q) ||
          it.store_code.toLowerCase().includes(q) ||
          (it.supplier_name && it.supplier_name.toLowerCase().includes(q));
        if (!matches) return false;
      }
      return true;
    });

    const numVal = (v: string | null, fallback: number) =>
      v !== null ? parseFloat(v) : fallback;

    return [...list].sort((a, b) => {
      if (sortBy === "urgency") {
        if (a.recommendation_priority !== b.recommendation_priority) {
          return a.recommendation_priority - b.recommendation_priority;
        }
        return (
          numVal(b.projected_gross_profit, -1) -
          numVal(a.projected_gross_profit, -1)
        );
      }
      if (sortBy === "profit") {
        return (
          numVal(b.projected_gross_profit, -1) -
          numVal(a.projected_gross_profit, -1)
        );
      }
      if (sortBy === "demand") {
        return numVal(b.horizon_demand, -1) - numVal(a.horizon_demand, -1);
      }
      if (sortBy === "investment") {
        return (
          numVal(b.replenishment_investment, -1) -
          numVal(a.replenishment_investment, -1)
        );
      }
      return numVal(a.days_of_coverage, 99999) - numVal(b.days_of_coverage, 99999);
    });
  }, [data, search, urgencyFilter, qualityFilter, sortBy]);

  const showFinancial = data?.meta.show_financial_projection ?? true;
  const showRecommendations = data?.meta.show_purchase_recommendations ?? true;

  const hasSecondaryFilters =
    urgencyFilter !== "all" ||
    qualityFilter !== "all" ||
    search.trim() !== "" ||
    categoryId !== "all";

  const clearLocalFilters = () => {
    setSearch("");
    setUrgencyFilter("all");
    setQualityFilter("all");
    setCategoryId("all");
  };

  // Distribución porcentual para la barra apilada de transparencia financiera
  const financialDistribution = useMemo(() => {
    if (!data) return null;
    const revMatched = parseFloat(data.summary.total_projected_revenue_matched) || 0;
    const cogs = parseFloat(data.summary.total_projected_cogs) || 0;
    const gp = parseFloat(data.summary.total_projected_gross_profit) || 0;
    if (revMatched <= 0) return null;
    const cogsPct = Math.max(0, Math.min(100, (cogs / revMatched) * 100));
    const gpPct = Math.max(0, Math.min(100, (gp / revMatched) * 100));
    return { cogsPct, gpPct, revMatched, cogs, gp };
  }, [data]);

  const renderTrendCell = (it: DemandItem) => {
    if (it.trend_direction === "up") {
      return (
        <span className="inline-flex items-center gap-0.5 text-xs font-medium text-emerald-700 tabular-nums">
          <ArrowUpRight className="h-3.5 w-3.5" />
          {it.weekly_trend_pct !== null ? `+${it.weekly_trend_pct}%` : "Alza"}
        </span>
      );
    }
    if (it.trend_direction === "down") {
      return (
        <span className="inline-flex items-center gap-0.5 text-xs font-medium text-red-600 tabular-nums">
          <ArrowDownRight className="h-3.5 w-3.5" />
          {it.weekly_trend_pct !== null ? `${it.weekly_trend_pct}%` : "Baja"}
        </span>
      );
    }
    if (it.trend_direction === "stable") {
      return (
        <span className="inline-flex items-center gap-0.5 text-xs text-slate-600 tabular-nums">
          <Minus className="h-3 w-3" />
          {it.weekly_trend_pct !== null ? `${it.weekly_trend_pct}%` : "Estable"}
        </span>
      );
    }
    return <span className="text-xs text-slate-400">—</span>;
  };

  return (
    <div className="space-y-5 animate-fade-in">
      {/* Encabezado principal */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              Inteligencia de demanda
            </h1>
            {data && (
              <Badge
                variant={
                  data.meta.is_forecast_in_past ? "warning" : "info"
                }
              >
                {data.meta.projection_mode_label}
              </Badge>
            )}
          </div>
          <p className="mt-0.5 text-sm text-slate-600">
            Anticipa las ventas, optimiza tu inventario y planifica tus próximas compras.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => setShowMethodology((v) => !v)}
          >
            <Info className="h-3.5 w-3.5" />
            Metodología
          </Button>
          <Link
            to="/settings"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors"
          >
            <Settings className="h-3.5 w-3.5" />
            Planificación
          </Link>
          <Button
            size="sm"
            variant="primary"
            onClick={loadDemand}
            disabled={loading}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Actualizar análisis
          </Button>
        </div>
      </div>

      {/* Barra de contexto transparente (Tienda, Horizonte, Referencia y Ventana Proyectada) */}
      {data && (
        <Card className="px-4 py-3 bg-white border-slate-200/90">
          <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 text-xs text-slate-700">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
              <span className="inline-flex items-center gap-1.5 font-medium text-slate-900">
                <StoreIcon className="h-3.5 w-3.5 text-slate-500" />
                {data.meta.store_scope_label}
              </span>
              <span className="text-slate-300 hidden sm:inline">|</span>
              <span>
                <span className="text-slate-500">Horizonte:</span>{" "}
                <strong className="text-slate-900">{data.meta.horizon_label}</strong>
              </span>
              <span className="text-slate-300 hidden sm:inline">|</span>
              <span>
                <span className="text-slate-500">Referencia:</span>{" "}
                <strong className="text-slate-900 tabular-nums">
                  {data.meta.reference_date}
                </strong>
              </span>
              <span className="text-slate-300 hidden sm:inline">|</span>
              <span>
                <span className="text-slate-500">Período proyectado:</span>{" "}
                <strong className="text-slate-900 tabular-nums">
                  {data.meta.forecast_start_date} al {data.meta.forecast_end_date}
                </strong>
              </span>
            </div>
            <span className="text-[11px] text-slate-500">
              Hoy: {data.meta.current_date}
            </span>
          </div>

          {(data.meta.freshness_warning || data.meta.stock_basis_warning) && (
            <div className="mt-2.5 pt-2.5 border-t border-slate-100 flex flex-wrap items-start justify-between gap-2 text-xs">
              <div className="flex items-start gap-2 text-amber-900">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                <div className="space-y-0.5">
                  {data.meta.freshness_warning && (
                    <p className="font-medium">{data.meta.freshness_warning}</p>
                  )}
                  {data.meta.stock_basis_warning && (
                    <p className="text-amber-800">{data.meta.stock_basis_warning}</p>
                  )}
                </div>
              </div>
              {referenceDate &&
                data.meta.latest_data_date &&
                referenceDate !== data.meta.latest_data_date && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setReferenceDate("")}
                  >
                    Ir al último período con datos
                  </Button>
                )}
            </div>
          )}
        </Card>
      )}

      {/* Nota metodológica plegable */}
      {showMethodology && data && (
        <Card className="p-4 bg-slate-50/80 animate-fade-in">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs text-slate-700">
            {Object.entries(data.methodology).map(([k, v]) => (
              <div
                key={k}
                className="rounded-lg bg-white p-3 border border-slate-200/70"
              >
                <p className="font-semibold text-slate-900 capitalize mb-0.5">
                  {k.replace(/_/g, " ")}
                </p>
                <p className="leading-relaxed">{v}</p>
              </div>
            ))}
          </div>
          <p className="mt-2.5 text-[11px] text-slate-600">
            {data.meta.disclaimer}
          </p>
        </Card>
      )}

      {/* Indicadores KPI superiores INTERACTIVOS */}
      {loading && !data ? (
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
      ) : data ? (
        <div className="space-y-3">
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
            {/* KPI Clasificación 1: Necesitan reposición */}
            <button
              type="button"
              onClick={() => handleToggleKpiFilter("needs_restock")}
              aria-pressed={activeKpiFilter === "needs_restock"}
              className={cn(
                "group text-left rounded-xl border p-3.5 transition-all duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40",
                activeKpiFilter === "needs_restock"
                  ? "border-amber-500 bg-amber-50/50 ring-2 ring-amber-500/20 shadow-sm"
                  : "border-slate-200/90 bg-white hover:border-amber-300 hover:shadow-sm"
              )}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-xs font-medium text-slate-600">
                  Necesitan reposición
                </span>
                <Filter
                  className={cn(
                    "h-3.5 w-3.5 transition-colors",
                    activeKpiFilter === "needs_restock"
                      ? "text-amber-700"
                      : "text-slate-400 group-hover:text-amber-600"
                  )}
                />
              </div>
              <p className="mt-1.5 text-2xl font-semibold text-slate-900 tabular-nums">
                {data.summary.products_needing_restock}
              </p>
              <div className="mt-1.5 flex items-center justify-between text-[11px]">
                <span className="text-slate-500">
                  de {data.summary.total_products_analyzed} prod.
                </span>
                <span
                  className={cn(
                    "font-medium",
                    activeKpiFilter === "needs_restock"
                      ? "text-amber-800"
                      : "text-emerald-700 group-hover:underline"
                  )}
                >
                  {activeKpiFilter === "needs_restock"
                    ? "Quitar filtro"
                    : "Ver productos"}
                </span>
              </div>
            </button>

            {/* KPI Clasificación 2: Riesgo de agotamiento */}
            <button
              type="button"
              onClick={() => handleToggleKpiFilter("urgent_purchase")}
              aria-pressed={activeKpiFilter === "urgent_purchase"}
              className={cn(
                "group text-left rounded-xl border p-3.5 transition-all duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40",
                activeKpiFilter === "urgent_purchase"
                  ? "border-red-500 bg-red-50/60 ring-2 ring-red-500/20 shadow-sm"
                  : "border-red-200/75 bg-white hover:border-red-400 hover:shadow-sm"
              )}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-xs font-medium text-red-700">
                  Riesgo de agotamiento
                </span>
                <Filter
                  className={cn(
                    "h-3.5 w-3.5 transition-colors",
                    activeKpiFilter === "urgent_purchase"
                      ? "text-red-700"
                      : "text-red-400 group-hover:text-red-600"
                  )}
                />
              </div>
              <p className="mt-1.5 text-2xl font-semibold text-red-700 tabular-nums">
                {data.summary.products_at_stockout_risk}
              </p>
              <div className="mt-1.5 flex items-center justify-between text-[11px]">
                <span className="text-slate-500">Urgentes</span>
                <span
                  className={cn(
                    "font-medium",
                    activeKpiFilter === "urgent_purchase"
                      ? "text-red-800"
                      : "text-red-700 group-hover:underline"
                  )}
                >
                  {activeKpiFilter === "urgent_purchase"
                    ? "Quitar filtro"
                    : "Ver productos"}
                </span>
              </div>
            </button>

            {/* KPI Financiero 1: Inversión recomendada */}
            {showRecommendations && (
              <div
                role="button"
                tabIndex={0}
                onClick={() => openFinancialBreakdown("investment")}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    openFinancialBreakdown("investment");
                  }
                }}
                className="group text-left rounded-xl border border-slate-200/90 bg-white p-3.5 hover:border-slate-400 hover:shadow-sm transition-all duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-xs font-medium text-slate-600">
                    Inversión recomendada
                  </span>
                  <InfoTooltip text={FINANCIAL_TOOLTIPS.investment} />
                </div>
                <p className="mt-1.5 text-xl font-semibold text-slate-900 tabular-nums">
                  {formatUSD(data.summary.total_recommended_investment)}
                </p>
                <div className="mt-1.5 flex items-center justify-between text-[11px]">
                  <span className="text-slate-500">Reposición</span>
                  <span className="font-medium text-slate-700 group-hover:text-emerald-700 inline-flex items-center gap-0.5">
                    Desglose
                    <ChevronRight className="h-3 w-3" />
                  </span>
                </div>
              </div>
            )}

            {/* KPI Financiero 2: Ingresos proyectados */}
            {showFinancial && (
              <div
                role="button"
                tabIndex={0}
                onClick={() => openFinancialBreakdown("revenue")}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    openFinancialBreakdown("revenue");
                  }
                }}
                className="group text-left rounded-xl border border-slate-200/90 bg-white p-3.5 hover:border-slate-400 hover:shadow-sm transition-all duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-xs font-medium text-slate-600">
                    Ingresos proyectados
                  </span>
                  <InfoTooltip text={FINANCIAL_TOOLTIPS.revenue} />
                </div>
                <p className="mt-1.5 text-xl font-semibold text-slate-900 tabular-nums">
                  {formatUSD(data.summary.total_projected_revenue)}
                </p>
                <div className="mt-1.5 flex items-center justify-between text-[11px]">
                  <span className="text-slate-500">
                    COGS: {formatUSD(data.summary.total_projected_cogs)}
                  </span>
                  <span className="font-medium text-slate-700 group-hover:text-emerald-700 inline-flex items-center gap-0.5">
                    Desglose
                    <ChevronRight className="h-3 w-3" />
                  </span>
                </div>
              </div>
            )}

            {/* KPI Financiero 3: Ganancia bruta proyectada */}
            {showFinancial && (
              <div
                role="button"
                tabIndex={0}
                onClick={() => openFinancialBreakdown("profit")}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    openFinancialBreakdown("profit");
                  }
                }}
                className="group text-left rounded-xl border border-emerald-200/80 bg-white p-3.5 hover:border-emerald-400 hover:shadow-sm transition-all duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-xs font-medium text-emerald-800">
                    Ganancia bruta proy.
                  </span>
                  <InfoTooltip text={FINANCIAL_TOOLTIPS.grossProfit} />
                </div>
                <p className="mt-1.5 text-xl font-semibold text-emerald-700 tabular-nums">
                  {formatUSD(data.summary.total_projected_gross_profit)}
                </p>
                <div className="mt-1.5 flex items-center justify-between text-[11px]">
                  <span className="text-slate-600 tabular-nums">
                    Margen:{" "}
                    {data.summary.consolidated_gross_margin_pct !== null
                      ? `${data.summary.consolidated_gross_margin_pct}%`
                      : "N/D"}
                  </span>
                  <span className="font-medium text-emerald-700 inline-flex items-center gap-0.5">
                    Desglose
                    <ChevronRight className="h-3 w-3" />
                  </span>
                </div>
              </div>
            )}

            {/* KPI Clasificación 3: Exceso de inventario */}
            <button
              type="button"
              onClick={() => handleToggleKpiFilter("excess_inventory")}
              aria-pressed={activeKpiFilter === "excess_inventory"}
              className={cn(
                "group text-left rounded-xl border p-3.5 transition-all duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500/40",
                activeKpiFilter === "excess_inventory"
                  ? "border-sky-500 bg-sky-50/60 ring-2 ring-sky-500/20 shadow-sm"
                  : "border-slate-200/90 bg-white hover:border-sky-300 hover:shadow-sm"
              )}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-xs font-medium text-slate-600">
                  Exceso de inventario
                </span>
                <Filter
                  className={cn(
                    "h-3.5 w-3.5 transition-colors",
                    activeKpiFilter === "excess_inventory"
                      ? "text-sky-700"
                      : "text-slate-400 group-hover:text-sky-600"
                  )}
                />
              </div>
              <p className="mt-1.5 text-2xl font-semibold text-sky-700 tabular-nums">
                {data.summary.products_with_excess_inventory}
              </p>
              <div className="mt-1.5 flex items-center justify-between text-[11px]">
                <span className="text-slate-500">Alta cobertura</span>
                <span
                  className={cn(
                    "font-medium",
                    activeKpiFilter === "excess_inventory"
                      ? "text-sky-800"
                      : "text-sky-700 group-hover:underline"
                  )}
                >
                  {activeKpiFilter === "excess_inventory"
                    ? "Quitar filtro"
                    : "Ver productos"}
                </span>
              </div>
            </button>
          </div>

          {/* Barra compacta de distribución financiera: Ingresos = Costo de ventas + Ganancia bruta */}
          {showFinancial && financialDistribution && (
            <Card className="px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs mb-2">
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  <span className="font-semibold text-slate-900 inline-flex items-center gap-1.5">
                    <BarChart3 className="h-3.5 w-3.5 text-slate-500" />
                    Composición de ingresos proyectados
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-slate-700 tabular-nums">
                    <span className="h-2.5 w-2.5 rounded-sm bg-slate-700" />
                    Costo de ventas:{" "}
                    <strong>{formatUSD(data.summary.total_projected_cogs)}</strong> (
                    {financialDistribution.cogsPct.toFixed(1)}%)
                    <InfoTooltip text={FINANCIAL_TOOLTIPS.cogs} />
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-emerald-800 tabular-nums">
                    <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
                    Ganancia bruta:{" "}
                    <strong>
                      {formatUSD(data.summary.total_projected_gross_profit)}
                    </strong>{" "}
                    ({financialDistribution.gpPct.toFixed(1)}%)
                    <InfoTooltip text={FINANCIAL_TOOLTIPS.grossProfit} />
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => openFinancialBreakdown("profit")}
                  className="text-xs font-medium text-emerald-700 hover:underline inline-flex items-center gap-0.5"
                >
                  Ver tabla financiera completa
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className="bg-slate-700 transition-all duration-200"
                  style={{ width: `${financialDistribution.cogsPct}%` }}
                  title={`Costo de ventas: ${formatUSD(data.summary.total_projected_cogs)}`}
                />
                <div
                  className="bg-emerald-500 transition-all duration-200"
                  style={{ width: `${financialDistribution.gpPct}%` }}
                  title={`Ganancia bruta: ${formatUSD(data.summary.total_projected_gross_profit)}`}
                />
              </div>
            </Card>
          )}
        </div>
      ) : null}

      {/* Pestañas: Análisis por producto vs Plan de compras */}
      <div
        ref={tableSectionRef}
        className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 scroll-mt-16"
      >
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setActiveTab("analysis")}
            className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors ${
              activeTab === "analysis"
                ? "border-emerald-600 text-emerald-700"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <TrendingUp className="h-4 w-4" />
            Análisis por producto
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("planner")}
            className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors ${
              activeTab === "planner"
                ? "border-emerald-600 text-emerald-700"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <ShoppingBag className="h-4 w-4" />
            Plan de compras
            {data && data.summary.products_needing_restock > 0 && (
              <span className="ml-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 tabular-nums">
                {data.summary.products_needing_restock}
              </span>
            )}
          </button>
        </div>

        {/* Selector de horizonte y fecha de referencia */}
        <div className="flex flex-wrap items-center gap-2 pb-2">
          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs">
            {(
              [
                { id: "daily", label: "Diario" },
                { id: "weekly", label: "Semanal" },
                { id: "monthly", label: "Mensual" },
              ] as { id: DemandHorizon; label: string }[]
            ).map((h) => (
              <button
                key={h.id}
                type="button"
                onClick={() => setHorizon(h.id)}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  effectiveHorizon === h.id
                    ? "bg-slate-900 text-white shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {h.label}
              </button>
            ))}
          </div>

          <div className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs">
            <Calendar className="h-3.5 w-3.5 text-slate-500" />
            <span className="text-slate-600 hidden sm:inline">Referencia:</span>
            <input
              type="date"
              aria-label="Fecha de referencia histórica"
              value={effectiveRefDate}
              onChange={(e) => setReferenceDate(e.target.value)}
              className="bg-transparent text-slate-900 font-medium focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Estado de error */}
      {errorMsg && !loading && (
        <Card className="p-6 border-red-200 bg-red-50/40">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="text-sm font-semibold text-red-800">
                No se pudo calcular el análisis de demanda
              </h3>
              <p className="mt-1 text-xs text-red-700">{errorMsg}</p>
            </div>
            <Button size="sm" variant="outline" onClick={loadDemand}>
              Reintentar
            </Button>
          </div>
        </Card>
      )}

      {/* Contenido de la pestaña activa */}
      {activeTab === "planner" ? (
        loading && !data ? (
          <Skeleton className="h-64" />
        ) : (
          <PurchasePlannerTab
            items={filteredItems}
            storeIdParam={selectedStoreId}
            horizon={effectiveHorizon}
            referenceDate={effectiveRefDate}
            onOpenDetail={openProductDetail}
          />
        )
      ) : (
        <div className="space-y-3.5">
          {/* Barra compacta de búsqueda y filtros */}
          <Card className="p-3 space-y-2.5">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-2.5">
              <div className="relative lg:col-span-4">
                <Search className="h-4 w-4 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  type="text"
                  placeholder="Buscar por producto, SKU, categoría o proveedor..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 pl-8 pr-3 py-1.5 text-xs focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <select
                aria-label="Filtrar por categoría"
                value={categoryId}
                onChange={(e) => setCategoryId(e.target.value)}
                className="lg:col-span-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-emerald-500 focus:outline-none"
              >
                <option value="all">Todas las categorías</option>
                {data?.filters_meta.categories.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.name}
                  </option>
                ))}
              </select>

              <select
                aria-label="Filtrar por nivel de urgencia"
                value={urgencyFilter}
                onChange={(e) => setUrgencyFilter(e.target.value)}
                className="lg:col-span-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-emerald-500 focus:outline-none"
              >
                <option value="all">Todas las prioridades</option>
                <option value="needs_restock">Necesitan reposición (todos)</option>
                <option value="urgent_purchase">Compra urgente</option>
                <option value="recommended_restock">Reposición recomendada</option>
                <option value="sufficient_stock">Stock suficiente</option>
                <option value="excess_inventory">Exceso de inventario</option>
                <option value="insufficient_data">Información insuficiente</option>
              </select>

              <select
                aria-label="Filtrar por calidad de estimación"
                value={qualityFilter}
                onChange={(e) => setQualityFilter(e.target.value)}
                className="lg:col-span-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-emerald-500 focus:outline-none"
              >
                <option value="all">Calidad: Todas</option>
                <option value="high">Calidad alta</option>
                <option value="medium">Calidad media</option>
                <option value="low">Calidad baja</option>
                <option value="insufficient_data">Datos insuficientes</option>
              </select>

              <select
                aria-label="Ordenar productos"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortKey)}
                className="lg:col-span-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-emerald-500 focus:outline-none"
              >
                <option value="urgency">Orden: Urgencia</option>
                <option value="profit">Orden: Ganancia</option>
                <option value="demand">Orden: Demanda</option>
                <option value="investment">Orden: Inversión</option>
                <option value="coverage">Orden: Menor cobertura</option>
              </select>
            </div>

            {/* Indicador visible de filtro activo y conteo resultante */}
            {data && (activeKpiFilter || hasSecondaryFilters) && (
              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-slate-600">
                    Mostrando{" "}
                    <strong className="text-slate-900 tabular-nums">
                      {filteredItems.length}
                    </strong>{" "}
                    de{" "}
                    <strong className="text-slate-900 tabular-nums">
                      {data.items.length}
                    </strong>{" "}
                    productos
                  </span>
                  {activeKpiFilter && (
                    <Badge
                      variant={
                        activeKpiFilter === "urgent_purchase"
                          ? "danger"
                          : activeKpiFilter === "excess_inventory"
                          ? "info"
                          : "warning"
                      }
                    >
                      <Filter className="h-3 w-3" />
                      Filtro KPI: {KPI_FILTER_LABELS[activeKpiFilter]}
                    </Badge>
                  )}
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={clearLocalFilters}
                  className="h-7 px-2 text-xs text-slate-600 hover:text-slate-900"
                >
                  <X className="h-3.5 w-3.5" />
                  Limpiar filtros
                </Button>
              </div>
            )}
          </Card>

          {/* Tabla principal de Inteligencia de Demanda */}
          <Card className="overflow-hidden">
            {loading ? (
              <div className="p-4 space-y-2.5">
                {Array.from({ length: 7 }).map((_, i) => (
                  <Skeleton key={i} className="h-11" />
                ))}
              </div>
            ) : filteredItems.length === 0 ? (
              <div className="p-8">
                <EmptyState
                  icon={PackageCheck}
                  title="Sin productos que coincidan"
                  description="Ajusta la búsqueda, categoría, fecha de referencia o quita el filtro activo para ver el resto del catálogo."
                  action={
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={clearLocalFilters}
                    >
                      Limpiar filtros
                    </Button>
                  }
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50/95 text-[11px] uppercase tracking-wider text-slate-600 border-b border-slate-200/85">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Producto</th>
                      <th className="px-3 py-3 font-semibold hidden md:table-cell">
                        Tendencia
                      </th>
                      <th className="px-3 py-3 font-semibold text-right">Stock</th>
                      <th className="px-3 py-3 font-semibold text-right">
                        Demanda prev.
                      </th>
                      <th className="px-3 py-3 font-semibold text-right hidden sm:table-cell">
                        Cobertura
                      </th>
                      {showRecommendations && (
                        <th className="px-3 py-3 font-semibold text-right">
                          Compra sug.
                        </th>
                      )}
                      {showRecommendations && showFinancial && (
                        <th className="px-3 py-3 font-semibold text-right hidden xl:table-cell">
                          Inversión est.
                        </th>
                      )}
                      {showFinancial && (
                        <th className="px-3 py-3 font-semibold text-right hidden lg:table-cell">
                          Ganancia proy.
                        </th>
                      )}
                      <th className="px-3 py-3 font-semibold">Estado</th>
                      <th className="px-3 py-3 font-semibold text-right">Detalle</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredItems.map((it) => (
                      <tr
                        key={`${it.store_id}-${it.product_id}`}
                        className="group hover:bg-slate-50/90 transition-colors"
                      >
                        <td className="px-4 py-3 max-w-[260px]">
                          <ProductDemandPopover
                            item={it}
                            showFinancial={showFinancial}
                            onOpenDetail={openProductDetail}
                          />
                        </td>

                        <td className="px-3 py-3 hidden md:table-cell">
                          {renderTrendCell(it)}
                        </td>

                        <td className="px-3 py-3 text-right tabular-nums">
                          <span className="font-medium text-slate-900">
                            {formatNumberES(it.current_stock)}
                          </span>
                          <span className="block text-[11px] text-slate-500">
                            {pluralizeUnit(it.unit, it.current_stock)}
                          </span>
                        </td>

                        <td className="px-3 py-3 text-right tabular-nums">
                          <span className="font-medium text-slate-900">
                            {formatNumberES(it.horizon_demand)}
                          </span>
                          {it.avg_daily_demand !== null && (
                            <span className="block text-[11px] text-slate-500">
                              {formatNumberES(it.avg_daily_demand)}/d
                            </span>
                          )}
                        </td>

                        <td className="px-3 py-3 text-right tabular-nums hidden sm:table-cell">
                          <span
                            className={`font-medium ${
                              it.days_of_coverage !== null &&
                              parseFloat(it.days_of_coverage) <=
                                (data?.meta.coverage_alert_days || 7)
                                ? "text-red-600"
                                : "text-slate-800"
                            }`}
                          >
                            {it.days_of_coverage !== null
                              ? `${formatNumberES(it.days_of_coverage, 1)} d`
                              : "—"}
                          </span>
                          {it.estimated_stockout_date && (
                            <span className="block text-[11px] text-slate-500">
                              Agota ~{formatDateEC(it.estimated_stockout_date)}
                            </span>
                          )}
                        </td>

                        {showRecommendations && (
                          <td className="px-3 py-3 text-right tabular-nums">
                            {it.recommended_purchase_qty !== null &&
                            parseFloat(it.recommended_purchase_qty) > 0 ? (
                              <>
                                <span className="font-semibold text-emerald-700">
                                  +{formatNumberES(it.recommended_purchase_qty)}
                                </span>
                                <span className="block text-[11px] text-slate-500">
                                  {pluralizeUnit(
                                    it.unit,
                                    it.recommended_purchase_qty
                                  )}
                                </span>
                              </>
                            ) : (
                              <span className="text-slate-400">0</span>
                            )}
                          </td>
                        )}

                        {showRecommendations && showFinancial && (
                          <td className="px-3 py-3 text-right tabular-nums text-slate-800 hidden xl:table-cell">
                            {formatUSD(it.replenishment_investment)}
                          </td>
                        )}

                        {showFinancial && (
                          <td className="px-3 py-3 text-right tabular-nums font-medium text-slate-900 hidden lg:table-cell">
                            {formatUSD(it.projected_gross_profit)}
                          </td>
                        )}

                        <td className="px-3 py-3">
                          <div className="flex flex-col items-start gap-1">
                            <Badge
                              variant={statusBadgeVariant(
                                it.recommendation_status
                              )}
                            >
                              {it.recommendation_label}
                            </Badge>
                            <Badge
                              variant={qualityBadgeVariant(
                                it.estimation_quality
                              )}
                              className="text-[10px] py-0 px-1.5"
                            >
                              Calidad: {it.estimation_quality_label}
                            </Badge>
                          </div>
                        </td>

                        <td className="px-3 py-3 text-right">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => openProductDetail(it)}
                            className="text-slate-700 hover:text-emerald-700"
                          >
                            Ver
                            <ChevronRight className="h-3.5 w-3.5" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <p className="text-xs text-slate-500 px-1">
            Pasa el cursor sobre cualquier producto (o pulsa el icono de gráfico en pantallas táctiles) para ver la curva semanal real frente a la proyección. Haz clic en las tarjetas superiores para filtrar el listado o abrir el desglose financiero.
          </p>
        </div>
      )}

      {/* Panel lateral de desglose financiero (Portal) */}
      <FinancialBreakdownDrawer
        open={financialDrawerOpen}
        onClose={() => setFinancialDrawerOpen(false)}
        focus={financialFocus}
        items={data?.items ?? []}
        meta={data?.meta ?? null}
        summary={data?.summary ?? null}
        onOpenProductDetail={openProductDetail}
      />

      {/* Panel lateral de informe individual y simulador (Portal) */}
      <ProductDetailDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        item={selectedDetailItem}
        meta={data?.meta ?? null}
        loading={detailLoading}
        horizon={effectiveHorizon}
      />
    </div>
  );
}

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Download,
  Info,
  Plus,
  RotateCcw,
  SlidersHorizontal,
  Target,
  TrendingUp,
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
import { formatUSD } from "@/lib/format";

interface IncomeStatementData {
  period: {
    date_from: string;
    date_to: string;
    previous_from: string;
    previous_to: string;
    days: number;
  };
  summary: {
    gross_revenue: string;
    discounts: string;
    returns: string;
    net_revenue: string;
    cogs: string;
    gross_profit: string;
    gross_margin_pct: string | null;
    paid_expenses: string;
    shrinkage_cost: string;
    operating_expenses: string;
    fixed_expenses: string;
    variable_expenses: string;
    pending_expenses: string;
    operating_profit: string;
    operating_margin_pct: string | null;
    units_sold: string;
    variations: {
      net_revenue_pct: string | null;
      gross_profit_pct: string | null;
      operating_expenses_pct: string | null;
      operating_profit_pct: string | null;
    };
  };
  charts: {
    waterfall: { step: string; amount: number; type: string }[];
    daily_series: {
      date: string;
      net_revenue: number;
      cogs: number;
      gross_profit: number;
      operating_expenses: number;
      operating_profit: number;
    }[];
    expense_distribution: { category: string; label: string; amount: number; count: number }[];
    store_profitability: {
      store_id: number;
      store_code: string;
      store_name: string;
      net_revenue: string;
      cogs: string;
      gross_profit: string;
      gross_margin_pct: string | null;
      operating_expenses: string;
      operating_profit: string;
      operating_margin_pct: string | null;
    }[];
  };
  notes: string[];
}

interface BreakEvenData {
  achievable: boolean;
  explanation: string;
  metrics: {
    net_revenue: string;
    fixed_costs: string;
    cogs: string;
    other_variable_costs: string;
    total_variable_costs: string;
    contribution_margin: string;
    contribution_margin_pct: string | null;
    gross_margin_pct: string | null;
    break_even_revenue: string | null;
    gap_to_break_even: string | null;
    surplus_above_break_even: string | null;
    achievement_pct: string | null;
    monthly_projected_revenue: string;
  };
  scenarios: {
    label: string;
    revenue: number;
    operating_profit: number;
    covers_break_even: boolean;
  }[];
}

interface GoalRow {
  id: number;
  store_code: string;
  store_name: string;
  period_label: string;
  metric: string;
  metric_label: string;
  target_value: string;
  actual_value: string;
  achievement_pct: string;
  remaining_value: string;
  required_daily_pace: string;
  projected_final_value: string;
  projected_will_meet: boolean;
  start_date: string;
  end_date: string;
  disclaimer: string;
}

export function FinancePage() {
  const { selectedStoreId, stores } = useAuth();
  const { toast } = useToast();

  const [tab, setTab] = useState<"statement" | "breakeven" | "goals">("statement");
  const [preset, setPreset] = useState("auto");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [statement, setStatement] = useState<IncomeStatementData | null>(null);
  const [breakEven, setBreakEven] = useState<BreakEvenData | null>(null);
  const [goals, setGoals] = useState<GoalRow[]>([]);
  const [loading, setLoading] = useState(true);

  // Simulador interactivo de punto de equilibrio
  const [simFixed, setSimFixed] = useState<number>(0);
  const [simMarginPct, setSimMarginPct] = useState<number>(20);
  const [simRevenue, setSimRevenue] = useState<number>(0);

  // Modal nueva meta
  const [goalModal, setGoalModal] = useState(false);
  const [goalForm, setGoalForm] = useState({
    store: "",
    period_type: "monthly",
    metric: "revenue",
    target_value: "1000.00",
    start_date: new Date().toISOString().slice(0, 8) + "01",
    end_date: new Date().toISOString().slice(0, 10),
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (selectedStoreId) params.set("store_id", selectedStoreId);
      params.set("preset", preset);
      if (preset === "custom" && dateFrom && dateTo) {
        params.set("date_from", dateFrom);
        params.set("date_to", dateTo);
      }
      const [stRes, beRes, gRes] = await Promise.all([
        apiFetch<IncomeStatementData>(`/finance/income-statement/?${params.toString()}`),
        apiFetch<BreakEvenData>(`/finance/break-even/?${params.toString()}`),
        apiFetch<{ goals: GoalRow[] }>(
          `/finance/goals/${selectedStoreId ? `?store_id=${selectedStoreId}` : ""}`
        ),
      ]);
      setStatement(stRes);
      setBreakEven(beRes);
      setGoals(gRes.goals || []);
      setSimFixed(parseFloat(beRes.metrics.fixed_costs) || 0);
      setSimMarginPct(parseFloat(beRes.metrics.contribution_margin_pct || "20") || 20);
      setSimRevenue(parseFloat(beRes.metrics.net_revenue) || 0);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando finanzas", "error");
    } finally {
      setLoading(false);
    }
  }, [selectedStoreId, preset, dateFrom, dateTo, toast]);

  useEffect(() => {
    if (preset === "custom" && (!dateFrom || !dateTo)) return;
    loadAll();
  }, [loadAll, preset, dateFrom, dateTo]);

  const simResult = useMemo(() => {
    const ratio = simMarginPct / 100;
    if (ratio <= 0) return { achievable: false, be: null, profit: -simFixed };
    const be = simFixed / ratio;
    const profit = simRevenue * ratio - simFixed;
    return { achievable: true, be, profit };
  }, [simFixed, simMarginPct, simRevenue]);

  const handleCreateGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const storeId =
        goalForm.store ||
        (selectedStoreId && selectedStoreId !== "all"
          ? selectedStoreId
          : stores[0]
          ? String(stores[0].id)
          : "");
      await apiFetch("/finance/goals/", {
        method: "POST",
        body: JSON.stringify({ ...goalForm, store: Number(storeId) }),
      });
      toast("Meta comercial registrada");
      setGoalModal(false);
      loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error guardando meta", "error");
    }
  };

  const renderVar = (pct: string | null) => {
    if (pct === null) return null;
    const n = parseFloat(pct);
    return (
      <span
        className={`inline-flex items-center gap-0.5 text-[11px] font-medium tabular-nums ${
          n >= 0 ? "text-emerald-700" : "text-red-600"
        }`}
      >
        {n >= 0 ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
        {n >= 0 ? "+" : ""}
        {pct}% vs ant.
      </span>
    );
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Finanzas y rentabilidad
          </h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Estado de resultados simplificado, punto de equilibrio y metas comerciales en USD.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={preset}
            onChange={(e) => setPreset(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium"
          >
            <option value="auto">Último período activo</option>
            <option value="today">Hoy</option>
            <option value="this_week">Esta semana</option>
            <option value="this_month">Este mes</option>
            <option value="previous_month">Mes anterior</option>
            <option value="this_quarter">Este trimestre</option>
            <option value="this_year">Este año</option>
            <option value="custom">Rango personalizado</option>
          </select>
          {preset === "custom" && (
            <>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
              />
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
              />
            </>
          )}
          <a
            href={getExportUrl(
              `/analytics/reports/export/?report_type=income_statement&export_format=pdf&preset=${preset}&store_id=${selectedStoreId || "all"}`
            )}
          >
            <Button size="sm" variant="outline">
              <Download className="h-3.5 w-3.5" /> PDF
            </Button>
          </a>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1 border-b border-slate-200">
        {[
          { id: "statement", label: "Estado de resultados" },
          { id: "breakeven", label: "Punto de equilibrio" },
          { id: "goals", label: `Metas comerciales (${goals.length})` },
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
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : tab === "statement" && statement ? (
        <div className="space-y-5">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
            <Card className="p-4">
              <p className="text-xs text-slate-600">Ingresos netos</p>
              <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
                {formatUSD(statement.summary.net_revenue)}
              </p>
              <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                <span>Brutos: {formatUSD(statement.summary.gross_revenue)}</span>
                {renderVar(statement.summary.variations.net_revenue_pct)}
              </div>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-600">Costo de ventas (COGS)</p>
              <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
                {formatUSD(statement.summary.cogs)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Desc: {formatUSD(statement.summary.discounts)} · Dev: {formatUSD(statement.summary.returns)}
              </p>
            </Card>
            <Card className="p-4 border-emerald-200/80">
              <p className="text-xs text-emerald-800">Ganancia bruta</p>
              <p className="mt-1 text-xl font-semibold text-emerald-700 tabular-nums">
                {formatUSD(statement.summary.gross_profit)}
              </p>
              <div className="mt-1 flex items-center justify-between text-[11px] text-slate-600">
                <span>Margen: {statement.summary.gross_margin_pct ?? "N/D"}%</span>
                {renderVar(statement.summary.variations.gross_profit_pct)}
              </div>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-600">Gastos operativos y mermas</p>
              <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
                {formatUSD(statement.summary.operating_expenses)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Pendientes: {formatUSD(statement.summary.pending_expenses)}
              </p>
            </Card>
          </div>

          {/* Banner Ganancia operativa */}
          <Card className="p-4 flex flex-wrap items-center justify-between gap-4 border-slate-300/80">
            <div>
              <p className="text-xs font-medium text-slate-600">
                Ganancia operativa del período ({statement.period.date_from} al {statement.period.date_to})
              </p>
              <p
                className={`mt-1 text-2xl font-bold tabular-nums ${
                  parseFloat(statement.summary.operating_profit) >= 0
                    ? "text-emerald-700"
                    : "text-red-600"
                }`}
              >
                {formatUSD(statement.summary.operating_profit)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-xs">
              <div>
                <span className="text-slate-500 block">Margen operativo</span>
                <strong className="text-base text-slate-900 tabular-nums">
                  {statement.summary.operating_margin_pct ?? "N/D"}%
                </strong>
              </div>
              <div>
                <span className="text-slate-500 block">Variación vs anterior</span>
                {renderVar(statement.summary.variations.operating_profit_pct) || (
                  <span className="text-slate-500">Sin base comparable</span>
                )}
              </div>
            </div>
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Waterfall del Estado de Resultados */}
            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Cascada del estado de resultados (Waterfall)
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                De ingresos brutos hasta ganancia operativa antes de impuestos.
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={statement.charts.waterfall}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="step" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v: number) => formatUSD(v)} />
                    <Bar dataKey="amount" name="USD" radius={[4, 4, 0, 0]}>
                      {statement.charts.waterfall.map((entry, idx) => (
                        <Cell
                          key={idx}
                          fill={
                            entry.type === "negative"
                              ? "#ef4444"
                              : entry.type === "total"
                              ? entry.amount >= 0
                                ? "#10b981"
                                : "#dc2626"
                              : "#0f172a"
                          }
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            {/* Evolución de ingresos, costos y ganancia operativa */}
            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Evolución diaria: ingresos vs. ganancia operativa
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Tendencia real diaria del período seleccionado.
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={statement.charts.daily_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v: number) => formatUSD(v)} />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    <Line type="monotone" dataKey="net_revenue" name="Ingresos netos" stroke="#0f172a" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="operating_profit" name="Ganancia operativa" stroke="#10b981" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>

            {/* Distribución de gastos */}
            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Distribución de gastos operativos y mermas
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Categorías con mayor peso en los gastos pagados.
              </p>
              {statement.charts.expense_distribution.length === 0 ? (
                <p className="py-12 text-center text-xs text-slate-500">
                  Sin gastos operativos ni mermas registrados en este período.
                </p>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={statement.charts.expense_distribution} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis dataKey="label" type="category" width={130} tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v: number) => formatUSD(v)} />
                      <Bar dataKey="amount" name="Gasto (USD)" fill="#334155" radius={[0, 5, 5, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>

            {/* Rentabilidad por tienda */}
            <Card className="p-5 overflow-x-auto">
              <h3 className="text-sm font-semibold text-slate-900 mb-1">
                Rentabilidad por tienda
              </h3>
              <p className="text-xs text-slate-500 mb-3">
                Comparativa consolidada de ingresos, margen bruto y ganancia operativa.
              </p>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-2 font-semibold">Tienda</th>
                    <th className="py-2 font-semibold text-right">Ingresos</th>
                    <th className="py-2 font-semibold text-right">G. bruta</th>
                    <th className="py-2 font-semibold text-right">Gastos</th>
                    <th className="py-2 font-semibold text-right">G. operativa</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {statement.charts.store_profitability.map((s) => (
                    <tr key={s.store_id}>
                      <td className="py-2 font-medium text-slate-900">
                        {s.store_code} · {s.store_name}
                      </td>
                      <td className="py-2 text-right tabular-nums">{formatUSD(s.net_revenue)}</td>
                      <td className="py-2 text-right tabular-nums text-emerald-700">{formatUSD(s.gross_profit)}</td>
                      <td className="py-2 text-right tabular-nums">{formatUSD(s.operating_expenses)}</td>
                      <td className="py-2 text-right font-semibold tabular-nums">{formatUSD(s.operating_profit)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 space-y-1">
            {statement.notes.map((n, i) => (
              <p key={i} className="flex items-start gap-2">
                <Info className="h-3.5 w-3.5 text-emerald-600 shrink-0 mt-0.5" />
                <span>{n}</span>
              </p>
            ))}
          </div>
        </div>
      ) : tab === "breakeven" && breakEven ? (
        <div className="space-y-5">
          {!breakEven.achievable && (
            <div className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-900">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{breakEven.explanation}</span>
            </div>
          )}

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
            <Card className="p-4">
              <p className="text-xs text-slate-600">Costos fijos del período</p>
              <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
                {formatUSD(breakEven.metrics.fixed_costs)}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-600">Margen de contribución</p>
              <p className="mt-1 text-xl font-semibold text-emerald-700 tabular-nums">
                {breakEven.metrics.contribution_margin_pct ?? "N/D"}%
              </p>
              <p className="text-[11px] text-slate-500">
                Bruto: {breakEven.metrics.gross_margin_pct ?? "N/D"}% (otros var: {formatUSD(breakEven.metrics.other_variable_costs)})
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-600">Punto de equilibrio</p>
              <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
                {breakEven.metrics.break_even_revenue
                  ? formatUSD(breakEven.metrics.break_even_revenue)
                  : "No alcanzable"}
              </p>
              <p className="text-[11px] text-slate-500">Ingresos necesarios para cubrir fijos</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-600">Cumplimiento actual</p>
              <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
                {breakEven.metrics.achievement_pct ? `${breakEven.metrics.achievement_pct}%` : "—"}
              </p>
              <p className="text-[11px] text-slate-500">
                Proy. mensual: {formatUSD(breakEven.metrics.monthly_projected_revenue)}
              </p>
            </Card>
          </div>

          {/* Simulador interactivo de Punto de Equilibrio */}
          <Card className="p-5 space-y-4 border-emerald-200/80">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <SlidersHorizontal className="h-4 w-4 text-emerald-700" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Simulador interactivo de punto de equilibrio
                </h3>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setSimFixed(parseFloat(breakEven.metrics.fixed_costs) || 0);
                  setSimMarginPct(parseFloat(breakEven.metrics.contribution_margin_pct || "20") || 20);
                  setSimRevenue(parseFloat(breakEven.metrics.net_revenue) || 0);
                }}
              >
                <RotateCcw className="h-3.5 w-3.5" /> Restaurar reales
              </Button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="text-xs font-medium text-slate-700">Costos fijos simulados (USD)</label>
                <input
                  type="number"
                  min="0"
                  step="10"
                  value={simFixed}
                  onChange={(e) => setSimFixed(Math.max(0, parseFloat(e.target.value) || 0))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Margen de contribución (%)</label>
                <input
                  type="number"
                  min="-50"
                  max="95"
                  step="1"
                  value={simMarginPct}
                  onChange={(e) => setSimMarginPct(parseFloat(e.target.value) || 0)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Ingresos simulados (USD)</label>
                <input
                  type="number"
                  min="0"
                  step="50"
                  value={simRevenue}
                  onChange={(e) => setSimRevenue(Math.max(0, parseFloat(e.target.value) || 0))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-xl bg-slate-50 p-3.5 text-sm">
              <div>
                <span className="text-xs text-slate-600 block">Punto de equilibrio simulado</span>
                <strong className="text-lg text-slate-900 tabular-nums">
                  {simResult.achievable && simResult.be !== null
                    ? formatUSD(simResult.be)
                    : "No alcanzable (margen <= 0%)"}
                </strong>
              </div>
              <div>
                <span className="text-xs text-slate-600 block">Resultado operativo simulado</span>
                <strong
                  className={`text-lg tabular-nums ${
                    simResult.profit >= 0 ? "text-emerald-700" : "text-red-600"
                  }`}
                >
                  {formatUSD(simResult.profit)}
                </strong>
              </div>
            </div>
          </Card>

          {breakEven.scenarios.length > 0 && (
            <Card className="p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-3">
                Escenarios de ventas
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                {breakEven.scenarios.map((sc) => (
                  <div key={sc.label} className="rounded-xl border border-slate-200 p-3.5">
                    <p className="text-xs font-semibold text-slate-800">{sc.label}</p>
                    <p className="mt-1 text-base font-bold text-slate-900 tabular-nums">
                      {formatUSD(sc.revenue)}
                    </p>
                    <p
                      className={`text-xs font-medium tabular-nums mt-0.5 ${
                        sc.operating_profit >= 0 ? "text-emerald-700" : "text-red-600"
                      }`}
                    >
                      Resultado: {formatUSD(sc.operating_profit)}
                    </p>
                    <div className="mt-2">
                      <Badge variant={sc.covers_break_even ? "success" : "warning"}>
                        {sc.covers_break_even ? "Cubre equilibrio" : "Bajo equilibrio"}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex justify-end">
            <Button size="sm" onClick={() => setGoalModal(true)}>
              <Plus className="h-4 w-4" /> Nueva meta comercial
            </Button>
          </div>
          {goals.length === 0 ? (
            <EmptyState
              icon={Target}
              title="Sin metas comerciales activas"
              description="Define metas diarias, semanales o mensuales por tienda para medir el ritmo de cumplimiento real."
              action={
                <Button size="sm" onClick={() => setGoalModal(true)}>
                  Crear primera meta
                </Button>
              }
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {goals.map((g) => {
                const pct = Math.min(100, parseFloat(g.achievement_pct) || 0);
                return (
                  <Card key={g.id} className="p-4 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-sm font-semibold text-slate-900">
                          {g.store_code} · {g.metric_label}
                        </p>
                        <p className="text-xs text-slate-500">
                          {g.period_label} · {g.start_date} al {g.end_date}
                        </p>
                      </div>
                      <Badge variant={g.projected_will_meet ? "success" : "warning"}>
                        {g.achievement_pct}%
                      </Badge>
                    </div>
                    <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className="h-full bg-emerald-500 rounded-full"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <span className="text-slate-500 block">Actual</span>
                        <strong className="tabular-nums">
                          {g.metric === "units" ? g.actual_value : formatUSD(g.actual_value)}
                        </strong>
                      </div>
                      <div>
                        <span className="text-slate-500 block">Meta</span>
                        <strong className="tabular-nums">
                          {g.metric === "units" ? g.target_value : formatUSD(g.target_value)}
                        </strong>
                      </div>
                      <div>
                        <span className="text-slate-500 block">Ritmo diario nec.</span>
                        <strong className="tabular-nums">
                          {g.metric === "units"
                            ? g.required_daily_pace
                            : formatUSD(g.required_daily_pace)}
                        </strong>
                      </div>
                    </div>
                    <p className="text-[11px] text-slate-500 flex items-center gap-1">
                      <TrendingUp className="h-3 w-3 text-emerald-600" />
                      Proyección al ritmo actual:{" "}
                      {g.metric === "units"
                        ? g.projected_final_value
                        : formatUSD(g.projected_final_value)}
                      . {g.disclaimer}
                    </p>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      )}

      <Modal
        open={goalModal}
        onClose={() => setGoalModal(false)}
        title="Nueva meta comercial"
        maxWidthClass="max-w-md"
      >
        <form onSubmit={handleCreateGoal} className="space-y-3">
          <div>
            <label className="text-xs font-medium text-slate-700">Tienda</label>
            <select
              value={goalForm.store || (stores[0] ? String(stores[0].id) : "")}
              onChange={(e) => setGoalForm({ ...goalForm, store: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            >
              {stores.map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {s.code} · {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-700">Período</label>
              <select
                value={goalForm.period_type}
                onChange={(e) => setGoalForm({ ...goalForm, period_type: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="daily">Diaria</option>
                <option value="weekly">Semanal</option>
                <option value="monthly">Mensual</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Métrica</label>
              <select
                value={goalForm.metric}
                onChange={(e) => setGoalForm({ ...goalForm, metric: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="revenue">Ingresos netos (USD)</option>
                <option value="gross_profit">Ganancia bruta (USD)</option>
                <option value="units">Unidades vendidas</option>
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Objetivo</label>
            <input
              type="number"
              step="0.01"
              min="1"
              required
              value={goalForm.target_value}
              onChange={(e) => setGoalForm({ ...goalForm, target_value: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-700">Desde</label>
              <input
                type="date"
                required
                value={goalForm.start_date}
                onChange={(e) => setGoalForm({ ...goalForm, start_date: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-700">Hasta</label>
              <input
                type="date"
                required
                value={goalForm.end_date}
                onChange={(e) => setGoalForm({ ...goalForm, end_date: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setGoalModal(false)}>
              Cancelar
            </Button>
            <Button type="submit">Guardar meta</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

import React, { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  BarChart2,
  Minus,
  Sparkles,
} from "lucide-react";
import { Badge, Button } from "@/components/ui/Primitives";
import { formatQty, formatUSD } from "@/lib/format";
import { LAYERS } from "@/lib/layers";
import { DemandItem } from "@/types/demand";

interface ProductDemandPopoverProps {
  item: DemandItem;
  showFinancial: boolean;
  onOpenDetail: (item: DemandItem) => void;
}

export function ProductDemandPopover({
  item,
  showFinancial,
  onOpenDetail,
}: ProductDemandPopoverProps) {
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const closeTimer = useRef<number | null>(null);
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number }>({
    top: 0,
    left: 0,
  });

  const updatePosition = useCallback(() => {
    const el = triggerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const popWidth = 370;
    const popHeight = 365;
    const margin = 12;

    let left = rect.left;
    if (left + popWidth > window.innerWidth - margin) {
      left = Math.max(margin, window.innerWidth - popWidth - margin);
    }

    let top = rect.bottom + 8;
    if (top + popHeight > window.innerHeight - margin) {
      top = Math.max(margin, rect.top - popHeight - 8);
    }
    setCoords({ top, left });
  }, []);

  const clearTimer = () => {
    if (closeTimer.current !== null) {
      window.clearTimeout(closeTimer.current);
      closeTimer.current = null;
    }
  };

  const openPopover = () => {
    clearTimer();
    updatePosition();
    setOpen(true);
  };

  const scheduleClose = () => {
    if (pinned) return;
    clearTimer();
    closeTimer.current = window.setTimeout(() => {
      setOpen(false);
    }, 180);
  };

  useEffect(() => {
    if (!open) return;
    const onScrollOrResize = () => updatePosition();
    const onDocClick = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        popoverRef.current &&
        !popoverRef.current.contains(target) &&
        triggerRef.current &&
        !triggerRef.current.contains(target)
      ) {
        setPinned(false);
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setPinned(false);
        setOpen(false);
      }
    };
    window.addEventListener("scroll", onScrollOrResize, true);
    window.addEventListener("resize", onScrollOrResize);
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("scroll", onScrollOrResize, true);
      window.removeEventListener("resize", onScrollOrResize);
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, updatePosition]);

  useEffect(() => () => clearTimer(), []);

  const trendBadge = () => {
    if (item.trend_direction === "up") {
      return (
        <Badge variant="success">
          <ArrowUpRight className="h-3 w-3" />
          {item.weekly_trend_pct !== null ? `+${item.weekly_trend_pct}%` : "Creciente"}
        </Badge>
      );
    }
    if (item.trend_direction === "down") {
      return (
        <Badge variant="danger">
          <ArrowDownRight className="h-3 w-3" />
          {item.weekly_trend_pct !== null ? `${item.weekly_trend_pct}%` : "Decreciente"}
        </Badge>
      );
    }
    if (item.trend_direction === "stable") {
      return (
        <Badge variant="neutral">
          <Minus className="h-3 w-3" />
          {item.weekly_trend_pct !== null ? `${item.weekly_trend_pct}%` : "Estable"}
        </Badge>
      );
    }
    return <Badge variant="neutral">Sin tendencia</Badge>;
  };

  const hasChartData = item.weekly_preview && item.weekly_preview.length > 0;

  return (
    <div className="inline-flex items-center gap-1.5 min-w-0">
      <button
        ref={triggerRef}
        type="button"
        onMouseEnter={openPopover}
        onMouseLeave={scheduleClose}
        onFocus={openPopover}
        onBlur={scheduleClose}
        onClick={(e) => {
          e.stopPropagation();
          onOpenDetail(item);
        }}
        className="group text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40 rounded-md min-w-0"
      >
        <div className="flex items-center gap-1.5">
          <span className="font-mono text-[11px] text-slate-400 shrink-0">
            {item.sku}
          </span>
          <span className="font-medium text-slate-900 group-hover:text-emerald-700 transition-colors truncate">
            {item.name}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] text-slate-500 mt-0.5">
          <span>{item.category_name}</span>
          <span>·</span>
          <span className="font-mono text-[10px] text-slate-400">{item.store_code}</span>
        </div>
      </button>

      {/* Botón compacto de vista rápida para dispositivos táctiles y teclado */}
      <button
        type="button"
        aria-label={`Vista rápida semanal de ${item.name}`}
        onClick={(e) => {
          e.stopPropagation();
          if (open && pinned) {
            setPinned(false);
            setOpen(false);
          } else {
            updatePosition();
            setPinned(true);
            setOpen(true);
          }
        }}
        className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-emerald-700 transition-colors shrink-0"
        title="Vista rápida semanal"
      >
        <BarChart2 className="h-3.5 w-3.5" />
      </button>

      {open &&
        createPortal(
          <div
            ref={popoverRef}
            onMouseEnter={clearTimer}
            onMouseLeave={scheduleClose}
            style={{ top: coords.top, left: coords.left, width: 370 }}
            className={`fixed ${LAYERS.popover} rounded-xl border border-slate-200/95 bg-white p-4 shadow-2xl animate-popover-in`}
            role="tooltip"
          >
            <div className="flex items-start justify-between gap-2 mb-2.5">
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-900 truncate">
                  {item.name}
                </p>
                <p className="text-[11px] text-slate-500">
                  {item.sku} · {item.store_code} ({item.store_name})
                </p>
              </div>
              {trendBadge()}
            </div>

            {hasChartData ? (
              <div className="h-36 w-full mb-3">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={item.weekly_preview}
                    margin={{ top: 6, right: 8, left: -18, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 10, fill: "#64748b" }}
                      axisLine={{ stroke: "#e2e8f0" }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fontSize: 10, fill: "#64748b" }}
                      axisLine={false}
                      tickLine={false}
                      allowDecimals={false}
                    />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "8px",
                        border: "1px solid #e2e8f0",
                        fontSize: "11px",
                        boxShadow: "0 4px 12px rgba(15,23,42,0.08)",
                      }}
                      labelFormatter={(label, payload) => {
                        const row = payload?.[0]?.payload;
                        return row?.date_range
                          ? `${label} (${row.date_range})`
                          : String(label);
                      }}
                      formatter={(val: number, name: string) => [
                        formatQty(val, item.unit),
                        name,
                      ]}
                    />
                    <Legend
                      wrapperStyle={{ fontSize: "10px", paddingTop: "2px" }}
                      iconSize={10}
                    />
                    <Line
                      type="monotone"
                      dataKey="actual_units"
                      name="Ventas reales"
                      stroke="#0f172a"
                      strokeWidth={2}
                      dot={{ r: 2.5, fill: "#0f172a" }}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="forecast_units"
                      name="Proyección"
                      stroke="#10b981"
                      strokeWidth={2}
                      strokeDasharray="5 4"
                      dot={{ r: 2.5, fill: "#10b981" }}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="mb-3 rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-4 text-center text-xs text-slate-500">
                Sin suficientes observaciones semanales para graficar.
              </div>
            )}

            <div className="grid grid-cols-2 gap-2 text-xs mb-3">
              <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                <span className="text-[10px] text-slate-500 block">
                  Vendido ({item.observed_days} d obs.)
                </span>
                <span className="font-semibold text-slate-900 tabular-nums">
                  {formatQty(item.window_units_sold, item.unit)}
                </span>
              </div>
              <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                <span className="text-[10px] text-slate-500 block">
                  Período proyectado
                </span>
                <span className="font-semibold text-slate-900 tabular-nums">
                  {item.horizon_demand !== null
                    ? formatQty(item.horizon_demand, item.unit)
                    : "Insuficiente"}
                </span>
              </div>
              <div className="rounded-lg bg-emerald-50/70 px-2.5 py-1.5">
                <span className="text-[10px] text-emerald-700 block">
                  Compra recomendada
                </span>
                <span className="font-semibold text-emerald-800 tabular-nums">
                  {item.recommended_purchase_qty !== null
                    ? formatQty(item.recommended_purchase_qty, item.unit)
                    : "—"}
                </span>
              </div>
              {showFinancial && (
                <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                  <span className="text-[10px] text-slate-500 block">
                    Ganancia bruta est.
                  </span>
                  <span className="font-semibold text-slate-900 tabular-nums">
                    {formatUSD(item.projected_gross_profit)}
                  </span>
                </div>
              )}
            </div>

            <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-100">
              <span className="inline-flex items-center gap-1 text-[10px] text-slate-400">
                <Sparkles className="h-3 w-3 text-emerald-600" />
                {item.method_label} · Calidad {item.estimation_quality_label}
              </span>
              <Button
                size="sm"
                variant="ghost"
                onClick={(e) => {
                  e.stopPropagation();
                  setPinned(false);
                  setOpen(false);
                  onOpenDetail(item);
                }}
                className="text-emerald-700 hover:bg-emerald-50 px-2 py-1 h-auto text-[11px]"
              >
                Informe completo
                <ArrowRight className="h-3 w-3" />
              </Button>
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}

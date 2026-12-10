export type DemandHorizon = "daily" | "weekly" | "monthly";
export type ForecastMethodOption =
  | "auto"
  | "moving_average"
  | "weighted_moving_average"
  | "linear_trend";
export type RecommendationStatus =
  | "urgent_purchase"
  | "recommended_restock"
  | "sufficient_stock"
  | "excess_inventory"
  | "insufficient_data";
export type EstimationQuality =
  | "high"
  | "medium"
  | "low"
  | "insufficient_data";
export type TrendDirection = "up" | "down" | "stable" | "insufficient_data";

export interface DemandPlanningSettings {
  id?: number;
  store: number | null;
  store_code?: string | null;
  store_name?: string | null;
  scope?: "global" | "store";
  inherited_from_global?: boolean;
  requested_store_id?: number | null;
  default_horizon: DemandHorizon;
  history_days: number;
  safety_stock_pct: string;
  default_lead_time_days: number;
  forecast_method: ForecastMethodOption;
  coverage_alert_days: number;
  show_financial_projection: boolean;
  show_purchase_recommendations: boolean;
  updated_at?: string;
  defaults?: {
    default_horizon: DemandHorizon;
    history_days: number;
    safety_stock_pct: string;
    default_lead_time_days: number;
    forecast_method: ForecastMethodOption;
    coverage_alert_days: number;
    show_financial_projection: boolean;
    show_purchase_recommendations: boolean;
  };
}

export interface WeeklyPreviewPoint {
  label: string;
  date_range: string;
  actual_units: number | null;
  forecast_units: number | null;
  is_forecast: boolean;
}

export interface DailyHistoryPoint {
  date: string;
  units: number | null;
  revenue: number | null;
  cogs: number | null;
  gross_profit: number | null;
  status: "sold" | "zero_confirmed" | "no_data" | "stockout";
  had_stockout_record: boolean;
}

export interface WeeklyHistoryPoint {
  label: string;
  week_start: string;
  week_end: string;
  units: number;
  revenue: number;
  gross_profit: number | null;
  observed_days: number;
  week_index: number;
}

export interface MonthlyHistoryPoint {
  month: string;
  units: number;
  revenue: number;
  gross_profit: number | null;
  active_days: number;
}

export interface Next4WeekPoint {
  label: string;
  start_date: string;
  end_date: string;
  predicted_units: number;
  projected_revenue: number | null;
  projected_gross_profit: number | null;
}

export interface MethodComparisonRow {
  method: string;
  label: string;
  mae: string;
  wape: string | null;
  evaluated_points: number;
  selected: boolean;
}

export interface StockoutHistoryRow {
  date: string;
  source: string;
  source_label: string;
  note: string;
  had_sales_same_day: boolean;
}

export interface DemandItemDetail {
  auto_report: string;
  coverage_days: number;
  pending_orders: string;
  sellable_units_without_restock: string | null;
  sellable_units_with_restock: string | null;
  revenue_without_restock: string | null;
  daily_history: DailyHistoryPoint[];
  weekly_history: WeeklyHistoryPoint[];
  monthly_history: MonthlyHistoryPoint[];
  next_4_weeks: Next4WeekPoint[];
  next_30_days: { date: string; predicted_units: number }[];
  stockout_history: StockoutHistoryRow[];
  prefilled_stockout_warning: boolean;
  method_comparison: MethodComparisonRow[];
}

export interface DemandItem {
  store_id: number;
  store_code: string;
  store_name: string;
  product_id: number;
  sku: string;
  name: string;
  category_id: number;
  category_name: string;
  supplier_id: number | null;
  supplier_name: string | null;
  supplier_code: string | null;
  unit: string;
  catalog_unit: string;
  allow_fractional_purchase: boolean;
  unit_ambiguous: boolean;
  unit_warning: string | null;
  units_per_box: number;
  is_perishable: boolean;
  current_stock: string;
  min_stock: string | null;
  max_stock: string | null;
  lead_time_days: number;
  lead_time_source: string;
  avg_daily_demand: string | null;
  demand_std_dev: string | null;
  demand_cv: string | null;
  weekly_trend_pct: string | null;
  trend_direction: TrendDirection;
  days_of_coverage: string | null;
  estimated_stockout_date: string | null;
  lead_time_demand: string | null;
  lead_time_additional_demand: string | null;
  horizon_demand: string | null;
  coverage_demand: string | null;
  coverage_days: number;
  next_day_demand: string | null;
  next_week_demand: string | null;
  next_month_demand: string | null;
  safety_stock: string | null;
  safety_stock_pct: string;
  pending_orders: string;
  raw_recommended_qty: string | null;
  rounding_adjustment: string | null;
  recommended_reorder_qty: string | null;
  recommended_purchase_qty: string | null;
  needs_restock: boolean;
  recommendation_status: RecommendationStatus;
  recommendation_label: string;
  recommendation_priority: number;
  recommendation_reason: string;
  stockout_risk: "high" | "medium" | "low" | "insufficient_data";
  data_sufficient: boolean;
  active_days: number;
  observed_days: number;
  confirmed_zero_days: number;
  missing_info_days: number;
  effective_stockout_days: number;
  data_staleness_days: number | null;
  latest_product_sale_date: string | null;
  window_units_sold: string;
  recent_period_units: string | null;
  previous_period_units: string | null;
  method_used: string;
  method_label: string;
  method_note: string | null;
  method_selection_reason: string;
  fit_vs_freshness_note: string;
  backtest_mae: string | null;
  backtest_wape: string | null;
  estimation_quality: EstimationQuality;
  estimation_quality_label: string;
  quality_reasons: string[];
  unit_sale_price: string | null;
  unit_cost: string | null;
  price_known: boolean;
  cost_known: boolean;
  cost_basis_note: string;
  projected_revenue: string | null;
  projected_cogs: string | null;
  projected_gross_profit: string | null;
  projected_gross_margin_pct: string | null;
  replenishment_investment: string | null;
  gross_profit_without_restock: string | null;
  gross_profit_with_restock: string | null;
  unrealized_revenue: string | null;
  weekly_preview: WeeklyPreviewPoint[];
  detail?: DemandItemDetail;
}

export interface DemandMeta {
  current_date: string;
  latest_data_date: string | null;
  reference_date: string;
  forecast_start_date: string;
  forecast_end_date: string;
  is_historical_reference: boolean;
  is_forecast_in_past: boolean;
  projection_mode: "historical_backtest" | "historical_reference" | "current_forward";
  projection_mode_label: string;
  stock_basis_warning: string | null;
  store_scope_label: string;
  staleness_days: number | null;
  is_stale: boolean;
  freshness_warning: string | null;
  horizon: DemandHorizon;
  horizon_days: number;
  horizon_label: string;
  history_days: number;
  method_configured: string;
  safety_stock_pct: string;
  default_lead_time_days: number;
  coverage_alert_days: number;
  show_financial_projection: boolean;
  show_purchase_recommendations: boolean;
  pending_orders_tracked: boolean;
  disclaimer: string;
}

export interface DemandSummary {
  total_products_analyzed: number;
  products_needing_restock: number;
  products_at_stockout_risk: number;
  products_with_excess_inventory: number;
  products_sufficient_stock: number;
  products_insufficient_data: number;
  products_with_unknown_cost: number;
  products_with_unknown_price: number;
  products_with_ambiguous_unit: number;
  total_recommended_investment: string;
  total_projected_revenue: string;
  total_projected_revenue_matched: string;
  total_projected_cogs: string;
  total_projected_gross_profit: string;
  consolidated_gross_margin_pct: string | null;
  total_unrealized_revenue: string;
  commercial_trend_direction: TrendDirection;
  commercial_trend_pct: string | null;
}

export interface DemandResponse {
  meta: DemandMeta;
  summary: DemandSummary;
  filters_meta: {
    categories: { id: number; name: string }[];
    suppliers: { id: number; name: string }[];
  };
  methodology: Record<string, string>;
  items: DemandItem[];
}

export interface DemandProductDetailResponse {
  meta: DemandMeta;
  item: DemandItem;
  all_store_items: DemandItem[];
}

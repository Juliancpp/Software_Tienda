export type UserRole = "superadmin" | "store_admin" | "cashier";

export interface Store {
  id: number;
  code: string;
  name: string;
  neighborhood: string;
  address?: string;
  schedule?: string;
  closed_days?: string;
  is_active: boolean;
}

export interface BrandConfig {
  app_name: string;
  tagline: string;
  primary_color: string;
  logo_url: string;
  receipt_footer_note: string;
  receipt_paper_width?: "58mm" | "80mm";
  business_phone?: string;
  business_address?: string;
  max_cashier_discount_pct: string;
  loyalty_enabled?: boolean;
  loyalty_points_per_usd?: string;
  loyalty_point_value_usd?: string;
}

export interface User {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
  role: UserRole;
  is_active: boolean;
  is_superadmin: boolean;
  is_store_admin: boolean;
  is_cashier: boolean;
  assigned_stores: Store[];
  ui_preferences?: Record<string, unknown>;
  brand?: BrandConfig;
}

export interface PosCatalogItem {
  id: number;
  sku: string;
  barcode: string | null;
  name: string;
  category_id: number;
  category_name: string;
  unit: string;
  sale_price: string;
  stock: string;
  min_stock: string | null;
  is_out_of_stock: boolean;
  is_favorite: boolean;
  sales_volume: string;
  image_url: string;
}

export interface SaleItem {
  id: number;
  product: number;
  product_sku: string;
  product_name: string;
  quantity: string;
  unit_price: string;
  line_total: string;
}

export interface Sale {
  id: number;
  ticket_number: string;
  store: number;
  store_code: string;
  store_name: string;
  cash_session: number | null;
  cashier: number | null;
  cashier_name: string;
  source: "pos" | "excel_import";
  source_display: string;
  status: "completed" | "voided" | "returned";
  status_display: string;
  payment_method: "cash" | "card" | "transfer" | "mixed" | "historical";
  payment_method_display: string;
  customer?: number | null;
  customer_name?: string | null;
  points_earned?: string;
  points_redeemed?: string;
  payments?: { id: number; method: string; method_display: string; amount: string }[];
  subtotal: string;
  discount_amount: string;
  total: string;
  amount_received: string | null;
  change_given: string | null;
  void_reason: string;
  sold_at: string;
  items: SaleItem[];
}

export interface CashMovement {
  id: number;
  movement_type: "cash_in" | "cash_out";
  movement_type_display: string;
  amount: string;
  reason: string;
  created_by_name: string;
  created_at: string;
}

export interface CashRegisterSession {
  id: number;
  store: number;
  store_code: string;
  store_name: string;
  opened_by_name: string;
  closed_by_name: string;
  opened_at: string;
  closed_at: string | null;
  status: "open" | "closed";
  opening_amount: string;
  expected_cash: string | null;
  counted_cash: string | null;
  difference: string | null;
  opening_notes: string;
  closing_notes: string;
  movements: CashMovement[];
  summary: {
    opening_amount: string;
    cash_sales_total: string;
    card_sales_total: string;
    transfer_sales_total: string;
    total_sales: string;
    transactions_count: number;
    cash_in_total: string;
    cash_out_total: string;
    expected_cash: string;
  };
}

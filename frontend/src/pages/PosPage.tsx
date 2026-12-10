import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Banknote,
  Barcode,
  Clock,
  CreditCard,
  FileText,
  Landmark,
  Layers,
  Minus,
  Package,
  PauseCircle,
  Plus,
  Printer,
  Search,
  ShoppingBag,
  Star,
  Tag,
  Trash2,
  UserCheck,
  Wallet,
} from "lucide-react";
import { Badge, Button, Card, EmptyState, Modal, Skeleton } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch, getExportUrl } from "@/lib/api";
import { formatDateTimeEC, formatUSD } from "@/lib/format";
import { CashRegisterSession, PosCatalogItem, Sale } from "@/types";

interface CartLine {
  product: PosCatalogItem;
  quantity: number;
}

interface CustomerOption {
  id: number;
  name: string;
  phone: string;
  points_balance: string;
}

interface ActivePromotion {
  id: number;
  name: string;
  promo_type: "percent" | "fixed" | "quantity" | "combo";
  product: number | null;
  min_quantity: string;
  discount_value: string;
  loss_warning: string | null;
}

interface SuspendedRecord {
  id: number;
  label: string;
  customer: number | null;
  customer_name: string | null;
  items_json: { product_id: number; quantity: number }[];
  discount_amount: string;
  created_at: string;
}

export function PosPage() {
  const { selectedStoreId, stores, brand, user } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const activeStoreId =
    selectedStoreId && selectedStoreId !== "all"
      ? selectedStoreId
      : stores[0]
      ? String(stores[0].id)
      : "";

  const [catalog, setCatalog] = useState<PosCatalogItem[]>([]);
  const [cashSession, setCashSession] = useState<CashRegisterSession | null>(null);
  const [customers, setCustomers] = useState<CustomerOption[]>([]);
  const [promotions, setPromotions] = useState<ActivePromotion[]>([]);
  const [suspendedList, setSuspendedList] = useState<SuspendedRecord[]>([]);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [tabFilter, setTabFilter] = useState<"all" | "favorites" | "frequent">("all");
  const [cart, setCart] = useState<CartLine[]>([]);

  // Cliente, puntos, promoción y pagos
  const [selectedCustomerId, setSelectedCustomerId] = useState<string>("");
  const [redeemPoints, setRedeemPoints] = useState<string>("0");
  const [selectedPromoId, setSelectedPromoId] = useState<string>("");
  const [paymentMethod, setPaymentMethod] = useState<"cash" | "card" | "transfer" | "mixed">("cash");
  const [amountReceived, setAmountReceived] = useState<string>("");
  const [mixedCash, setMixedCash] = useState<string>("0.00");
  const [mixedCard, setMixedCard] = useState<string>("0.00");
  const [mixedTransfer, setMixedTransfer] = useState<string>("0.00");
  const [discountAmount, setDiscountAmount] = useState<string>("0");

  const [submitting, setSubmitting] = useState(false);
  const [receiptSale, setReceiptSale] = useState<Sale | null>(null);
  const [receiptWidth, setReceiptWidth] = useState<"58mm" | "80mm">(
    brand?.receipt_paper_width === "58mm" ? "58mm" : "80mm"
  );
  const [openCashModal, setOpenCashModal] = useState(false);
  const [openingAmount, setOpeningAmount] = useState("20.00");
  const [openingCashSubmitting, setOpeningCashSubmitting] = useState(false);
  const [suspendedModalOpen, setSuspendedModalOpen] = useState(false);

  const loadData = useCallback(async () => {
    if (!activeStoreId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [catData, cashData, custData, promoData, suspData] = await Promise.all([
        apiFetch<PosCatalogItem[]>(`/products/pos-catalog/?store_id=${activeStoreId}`),
        apiFetch<{ open_session: CashRegisterSession | null }>(
          `/cash-register/current/?store_id=${activeStoreId}`
        ),
        apiFetch<CustomerOption[]>("/sales/customers/").catch(() => []),
        apiFetch<ActivePromotion[]>("/sales/promotions/?active_only=true").catch(() => []),
        apiFetch<SuspendedRecord[]>(`/sales/suspended/?store_id=${activeStoreId}`).catch(() => []),
      ]);
      setCatalog(catData || []);
      setCashSession(cashData.open_session);
      setCustomers(custData || []);
      setPromotions(promoData || []);
      setSuspendedList(suspData || []);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando POS", "error");
    } finally {
      setLoading(false);
    }
  }, [activeStoreId, toast]);

  useEffect(() => {
    loadData();
    setCart([]);
  }, [loadData]);

  const categories = useMemo(() => {
    const map = new Map<number, string>();
    catalog.forEach((p) => map.set(p.category_id, p.category_name));
    return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
  }, [catalog]);

  const filteredCatalog = useMemo(() => {
    let list = catalog;
    if (tabFilter === "favorites") {
      list = list.filter((p) => p.is_favorite);
    } else if (tabFilter === "frequent") {
      list = [...list].sort((a, b) => parseFloat(b.sales_volume) - parseFloat(a.sales_volume));
    }
    if (categoryFilter !== "all") {
      list = list.filter((p) => String(p.category_id) === categoryFilter);
    }
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      list = list.filter(
        (p) =>
          p.name.toLowerCase().includes(q) ||
          p.sku.toLowerCase().includes(q) ||
          (p.barcode && p.barcode.toLowerCase().includes(q))
      );
    }
    return list;
  }, [catalog, tabFilter, categoryFilter, search]);

  const addToCart = useCallback(
    (product: PosCatalogItem, qtyToAdd = 1) => {
      const avail = parseFloat(product.stock);
      if (avail <= 0) {
        toast("Producto agotado en esta tienda", "error");
        return;
      }
      setCart((prev) => {
        const existing = prev.find((l) => l.product.id === product.id);
        if (existing) {
          if (existing.quantity + qtyToAdd > avail) {
            toast(`Stock máximo disponible: ${avail}`, "error");
            return prev;
          }
          return prev.map((l) =>
            l.product.id === product.id ? { ...l, quantity: l.quantity + qtyToAdd } : l
          );
        }
        return [...prev, { product, quantity: Math.min(qtyToAdd, avail) }];
      });
    },
    [toast]
  );

  // Soporte rápido para lector USB de códigos de barras (modo teclado + Enter)
  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    const raw = search.trim().toLowerCase();
    if (!raw) return;
    const exactMatch = catalog.find(
      (p) =>
        (p.barcode && p.barcode.trim().toLowerCase() === raw) ||
        p.sku.trim().toLowerCase() === raw
    );
    if (exactMatch) {
      e.preventDefault();
      addToCart(exactMatch, 1);
      setSearch("");
      toast(`Escaneado: ${exactMatch.name}`);
    } else if (filteredCatalog.length === 1) {
      e.preventDefault();
      addToCart(filteredCatalog[0], 1);
      setSearch("");
    }
  };

  const updateQty = (productId: number, delta: number) => {
    setCart((prev) =>
      prev
        .map((l) => {
          if (l.product.id !== productId) return l;
          const next = l.quantity + delta;
          if (next <= 0) return null;
          const avail = parseFloat(l.product.stock);
          if (next > avail) {
            toast(`Stock máximo disponible: ${avail}`, "error");
            return l;
          }
          return { ...l, quantity: next };
        })
        .filter(Boolean) as CartLine[]
    );
  };

  const subtotal = useMemo(
    () =>
      cart.reduce((acc, line) => acc + parseFloat(line.product.sale_price) * line.quantity, 0),
    [cart]
  );

  // Cálculo de promoción activa seleccionada (sin acumular de forma destructiva)
  const activePromo = useMemo(
    () => promotions.find((p) => String(p.id) === selectedPromoId) || null,
    [promotions, selectedPromoId]
  );

  const promoDiscountVal = useMemo(() => {
    if (!activePromo || subtotal <= 0) return 0;
    const val = parseFloat(activePromo.discount_value) || 0;
    if (activePromo.product) {
      const line = cart.find((l) => l.product.id === activePromo.product);
      if (!line || line.quantity < (parseFloat(activePromo.min_quantity) || 1)) return 0;
      const lineSub = parseFloat(line.product.sale_price) * line.quantity;
      return activePromo.promo_type === "percent"
        ? (lineSub * val) / 100
        : Math.min(lineSub, val * line.quantity);
    }
    return activePromo.promo_type === "percent" ? (subtotal * val) / 100 : Math.min(subtotal, val);
  }, [activePromo, cart, subtotal]);

  const selectedCustomer = useMemo(
    () => customers.find((c) => String(c.id) === selectedCustomerId) || null,
    [customers, selectedCustomerId]
  );

  const pointValueUsd = parseFloat(brand?.loyalty_point_value_usd || "0.01") || 0.01;
  const redeemPointsNum = Math.max(
    0,
    Math.min(
      parseFloat(redeemPoints || "0") || 0,
      selectedCustomer ? parseFloat(selectedCustomer.points_balance) || 0 : 0
    )
  );
  const pointsDiscountVal = brand?.loyalty_enabled && selectedCustomer ? redeemPointsNum * pointValueUsd : 0;

  const manualDiscountVal = Math.max(0, parseFloat(discountAmount || "0") || 0);
  const combinedPrePointsDiscount = Math.min(subtotal, manualDiscountVal + promoDiscountVal);
  const total = Math.max(0, Number((subtotal - combinedPrePointsDiscount - pointsDiscountVal).toFixed(2)));

  const receivedVal = parseFloat(amountReceived || "0") || 0;
  const change = paymentMethod === "cash" ? Math.max(0, receivedVal - total) : 0;

  const mixedSum = useMemo(() => {
    const c = parseFloat(mixedCash || "0") || 0;
    const k = parseFloat(mixedCard || "0") || 0;
    const t = parseFloat(mixedTransfer || "0") || 0;
    return Number((c + k + t).toFixed(2));
  }, [mixedCash, mixedCard, mixedTransfer]);

  const canConfirm =
    Boolean(cashSession) &&
    cart.length > 0 &&
    total >= 0 &&
    !submitting &&
    (paymentMethod === "card" ||
      paymentMethod === "transfer" ||
      (paymentMethod === "cash" && receivedVal >= total) ||
      (paymentMethod === "mixed" && Math.abs(mixedSum - total) < 0.005));

  const handleCheckout = async () => {
    if (!canConfirm || !activeStoreId) return;
    setSubmitting(true);
    const idempotencyKey =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random()}`;

    const mixedPayments =
      paymentMethod === "mixed"
        ? [
            { method: "cash", amount: (parseFloat(mixedCash || "0") || 0).toFixed(2) },
            { method: "card", amount: (parseFloat(mixedCard || "0") || 0).toFixed(2) },
            { method: "transfer", amount: (parseFloat(mixedTransfer || "0") || 0).toFixed(2) },
          ].filter((p) => parseFloat(p.amount) > 0)
        : undefined;

    try {
      const sale = await apiFetch<Sale>("/sales/pos/", {
        method: "POST",
        body: JSON.stringify({
          store_id: Number(activeStoreId),
          payment_method: paymentMethod,
          discount_amount: combinedPrePointsDiscount.toFixed(2),
          amount_received: paymentMethod === "cash" ? receivedVal.toFixed(2) : null,
          payments: mixedPayments,
          customer_id: selectedCustomer ? selectedCustomer.id : null,
          redeem_points:
            brand?.loyalty_enabled && selectedCustomer && redeemPointsNum > 0
              ? redeemPointsNum.toFixed(2)
              : undefined,
          idempotency_key: idempotencyKey,
          items: cart.map((l) => ({
            product_id: l.product.id,
            quantity: l.quantity,
          })),
        }),
      });
      setCart([]);
      setAmountReceived("");
      setMixedCash("0.00");
      setMixedCard("0.00");
      setMixedTransfer("0.00");
      setDiscountAmount("0");
      setSelectedPromoId("");
      setSelectedCustomerId("");
      setRedeemPoints("0");
      setReceiptSale(sale);
      toast(`Venta ${sale.ticket_number} registrada`);
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error al registrar la venta", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSuspendCart = async () => {
    if (!activeStoreId || cart.length === 0) return;
    try {
      await apiFetch("/sales/suspended/", {
        method: "POST",
        body: JSON.stringify({
          store_id: Number(activeStoreId),
          customer_id: selectedCustomer ? selectedCustomer.id : null,
          discount_amount: manualDiscountVal.toFixed(2),
          items: cart.map((l) => ({ product_id: l.product.id, quantity: l.quantity })),
        }),
      });
      setCart([]);
      setDiscountAmount("0");
      toast("Carrito suspendido sin descontar inventario");
      loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error suspendiendo carrito", "error");
    }
  };

  const handleRecoverSuspended = async (rec: SuspendedRecord) => {
    const recoveredLines: CartLine[] = [];
    let skipped = 0;
    for (const row of rec.items_json || []) {
      const prod = catalog.find((p) => p.id === row.product_id);
      if (!prod || parseFloat(prod.stock) <= 0) {
        skipped += 1;
        continue;
      }
      const avail = parseFloat(prod.stock);
      recoveredLines.push({ product: prod, quantity: Math.min(row.quantity, avail) });
    }
    setCart(recoveredLines);
    setDiscountAmount(rec.discount_amount || "0");
    if (rec.customer) setSelectedCustomerId(String(rec.customer));
    await apiFetch(`/sales/suspended/${rec.id}/`, { method: "DELETE" }).catch(() => {});
    setSuspendedModalOpen(false);
    toast(
      skipped > 0
        ? `Carrito recuperado (${skipped} producto(s) sin stock actual omitidos)`
        : "Carrito recuperado y validado contra stock/precios actuales"
    );
    loadData();
  };

  const handleDeleteSuspended = async (id: number) => {
    try {
      await apiFetch(`/sales/suspended/${id}/`, { method: "DELETE" });
      setSuspendedList((prev) => prev.filter((s) => s.id !== id));
      toast("Carrito suspendido eliminado");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error eliminando carrito", "error");
    }
  };

  const handleQuickOpenCash = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeStoreId) return;
    setOpeningCashSubmitting(true);
    try {
      const opened = await apiFetch<CashRegisterSession>("/cash-register/open/", {
        method: "POST",
        body: JSON.stringify({
          store_id: Number(activeStoreId),
          opening_amount: openingAmount || "0.00",
          opening_notes: "Apertura rápida desde POS",
        }),
      });
      setCashSession(opened);
      setOpenCashModal(false);
      toast("Caja abierta. Ya puedes cobrar ventas.");
    } catch (err) {
      toast(err instanceof Error ? err.message : "No se pudo abrir la caja", "error");
    } finally {
      setOpeningCashSubmitting(false);
    }
  };

  if (!activeStoreId) {
    return (
      <EmptyState
        icon={ShoppingBag}
        title="Sin tienda asignada"
        description="Solicita a un administrador que te asigne al menos una tienda activa."
      />
    );
  }

  return (
    <div className="space-y-4">
      {!loading && !cashSession && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <div className="flex items-center gap-2">
            <Wallet className="h-4 w-4 text-amber-700" />
            <span>La caja está cerrada en esta tienda. Ábrela para comenzar a cobrar.</span>
          </div>
          <div className="flex items-center gap-2">
            <Button size="sm" onClick={() => setOpenCashModal(true)}>
              Abrir caja ahora
            </Button>
            <Button size="sm" variant="outline" onClick={() => navigate("/cash-register")}>
              Ir a Caja
            </Button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Catálogo a la izquierda */}
        <div className="space-y-4 lg:col-span-8">
          <Card className="space-y-3 p-3.5">
            <div className="flex flex-col gap-2.5 sm:flex-row">
              <div className="relative flex-1">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  ref={searchInputRef}
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  onKeyDown={handleSearchKeyDown}
                  placeholder="Escanear código de barras (Enter) o buscar producto / SKU..."
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-9 pr-9 text-sm focus:border-emerald-500 focus:bg-white focus:outline-none"
                />
                <Barcode className="absolute right-3 top-2.5 h-4 w-4 text-slate-400" />
              </div>
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 focus:border-emerald-500 focus:outline-none"
              >
                <option value="all">Todas las categorías</option>
                {categories.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex gap-1.5">
                {[
                  { key: "all", label: "Todos" },
                  { key: "frequent", label: "Frecuentes" },
                  { key: "favorites", label: "Favoritos" },
                ].map((t) => (
                  <button
                    key={t.key}
                    type="button"
                    onClick={() => setTabFilter(t.key as "all" | "favorites" | "frequent")}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                      tabFilter === t.key
                        ? "bg-slate-900 text-white"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
              {suspendedList.length > 0 && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setSuspendedModalOpen(true)}
                >
                  <Clock className="h-3.5 w-3.5 text-amber-600" />
                  En espera ({suspendedList.length})
                </Button>
              )}
            </div>
          </Card>

          {loading ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
              {Array.from({ length: 8 }).map((_, i) => (
                <Skeleton key={i} className="h-36" />
              ))}
            </div>
          ) : filteredCatalog.length === 0 ? (
            <EmptyState
              icon={Package}
              title="Sin productos"
              description="No hay productos que coincidan con tu búsqueda."
            />
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
              {filteredCatalog.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => addToCart(p)}
                  disabled={p.is_out_of_stock}
                  className={`group flex flex-col justify-between rounded-xl border p-3 text-left transition-all ${
                    p.is_out_of_stock
                      ? "cursor-not-allowed border-slate-200 bg-slate-50 opacity-60"
                      : "border-slate-200 bg-white hover:border-emerald-500 hover:shadow-sm"
                  }`}
                >
                  <div>
                    <div className="mb-2 flex items-start justify-between gap-2">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100 text-slate-400">
                        {p.image_url ? (
                          <img
                            src={p.image_url}
                            alt={p.name}
                            className="h-10 w-10 rounded-lg object-cover"
                          />
                        ) : (
                          <Package className="h-5 w-5" />
                        )}
                      </div>
                      {p.is_favorite && (
                        <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                      )}
                    </div>
                    <p className="font-mono text-xs text-slate-400">{p.sku}</p>
                    <p className="mt-0.5 line-clamp-2 text-sm font-medium text-slate-900">
                      {p.name}
                    </p>
                  </div>

                  <div className="mt-3 flex items-end justify-between">
                    <span className="text-sm font-semibold text-emerald-700">
                      {formatUSD(p.sale_price)}
                    </span>
                    <Badge variant={p.is_out_of_stock ? "danger" : "neutral"}>
                      {p.is_out_of_stock ? "Agotado" : `Stock: ${p.stock}`}
                    </Badge>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Carrito y cobro a la derecha */}
        <div className="lg:col-span-4">
          <Card className="sticky top-4 flex flex-col p-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Carrito de venta</h2>
                <p className="text-xs text-slate-500">
                  {cart.reduce((s, l) => s + l.quantity, 0)} unidades
                </p>
              </div>
              {cart.length > 0 && (
                <div className="flex items-center gap-1">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={handleSuspendCart}
                    title="Guardar carrito en espera sin descontar inventario"
                  >
                    <PauseCircle className="h-3.5 w-3.5 text-amber-600" /> Suspender
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => setCart([])}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              )}
            </div>

            {/* Cliente opcional y promoción */}
            <div className="mt-3 space-y-2 border-b border-slate-100 pb-3">
              <div className="flex items-center gap-1.5">
                <UserCheck className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                <select
                  value={selectedCustomerId}
                  onChange={(e) => {
                    setSelectedCustomerId(e.target.value);
                    setRedeemPoints("0");
                  }}
                  className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
                >
                  <option value="">Cliente casual (sin registro)</option>
                  {customers.map((c) => (
                    <option key={c.id} value={String(c.id)}>
                      {c.name} ({c.points_balance} pts)
                    </option>
                  ))}
                </select>
              </div>

              {brand?.loyalty_enabled && selectedCustomer && parseFloat(selectedCustomer.points_balance) > 0 && (
                <div className="flex items-center justify-between gap-2 rounded-md bg-indigo-50/70 px-2.5 py-1.5 text-xs">
                  <span className="text-indigo-800">
                    Canjear pts (máx {selectedCustomer.points_balance}):
                  </span>
                  <input
                    type="number"
                    min="0"
                    max={selectedCustomer.points_balance}
                    step="1"
                    value={redeemPoints}
                    onChange={(e) => setRedeemPoints(e.target.value)}
                    className="w-20 rounded border border-indigo-200 bg-white px-2 py-0.5 text-right text-xs"
                  />
                </div>
              )}

              {promotions.length > 0 && (
                <div className="flex items-center gap-1.5">
                  <Tag className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                  <select
                    value={selectedPromoId}
                    onChange={(e) => setSelectedPromoId(e.target.value)}
                    className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
                  >
                    <option value="">Sin promoción aplicada</option>
                    {promotions.map((pr) => (
                      <option key={pr.id} value={String(pr.id)}>
                        {pr.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              {activePromo?.loss_warning && (
                <p className="rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-800">
                  {activePromo.loss_warning}
                </p>
              )}
            </div>

            <div className="my-3 max-h-56 divide-y divide-slate-100 overflow-y-auto">
              {cart.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">
                  Escanea un código o haz clic en un producto del catálogo.
                </p>
              ) : (
                cart.map((line) => (
                  <div
                    key={line.product.id}
                    className="flex items-center justify-between gap-2 py-2"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-900">
                        {line.product.name}
                      </p>
                      <p className="text-xs text-slate-500">
                        {formatUSD(line.product.sale_price)} c/u
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => updateQty(line.product.id, -1)}
                        className="rounded-md border border-slate-200 p-1 hover:bg-slate-100"
                        aria-label="Disminuir"
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="w-7 text-center text-xs font-semibold">
                        {line.quantity}
                      </span>
                      <button
                        type="button"
                        onClick={() => updateQty(line.product.id, 1)}
                        className="rounded-md border border-slate-200 p-1 hover:bg-slate-100"
                        aria-label="Aumentar"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    </div>
                    <span className="w-16 text-right text-sm font-semibold text-slate-900">
                      {formatUSD(parseFloat(line.product.sale_price) * line.quantity)}
                    </span>
                  </div>
                ))
              )}
            </div>

            <div className="space-y-1.5 border-t border-slate-200 pt-3 text-sm">
              <div className="flex justify-between text-slate-600">
                <span>Subtotal</span>
                <span>{formatUSD(subtotal)}</span>
              </div>
              {(!user?.is_cashier || parseFloat(brand.max_cashier_discount_pct) > 0) && (
                <div className="flex items-center justify-between text-slate-600">
                  <span>Descuento manual (USD)</span>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={discountAmount}
                    onChange={(e) => setDiscountAmount(e.target.value)}
                    className="w-24 rounded-md border border-slate-200 px-2 py-1 text-right text-xs"
                  />
                </div>
              )}
              {promoDiscountVal > 0 && (
                <div className="flex justify-between text-xs text-emerald-700">
                  <span>Promoción ({activePromo?.name})</span>
                  <span>-{formatUSD(promoDiscountVal)}</span>
                </div>
              )}
              {pointsDiscountVal > 0 && (
                <div className="flex justify-between text-xs text-indigo-700">
                  <span>Canje de puntos ({redeemPointsNum} pts)</span>
                  <span>-{formatUSD(pointsDiscountVal)}</span>
                </div>
              )}
              <div className="flex justify-between pt-1 text-base font-bold text-slate-900">
                <span>Total a pagar</span>
                <span className="text-emerald-700">{formatUSD(total)}</span>
              </div>
            </div>

            {/* Método de pago */}
            <div className="mt-4 space-y-3 border-t border-slate-200 pt-3">
              <p className="text-xs font-medium text-slate-700">Método de pago</p>
              <div className="grid grid-cols-4 gap-1.5">
                {[
                  { id: "cash", label: "Efectivo", icon: Banknote },
                  { id: "card", label: "Tarjeta", icon: CreditCard },
                  { id: "transfer", label: "Transf.", icon: Landmark },
                  { id: "mixed", label: "Mixto", icon: Layers },
                ].map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      const next = m.id as "cash" | "card" | "transfer" | "mixed";
                      setPaymentMethod(next);
                      if (next === "mixed" && mixedSum === 0 && total > 0) {
                        setMixedCash(total.toFixed(2));
                      }
                    }}
                    className={`flex flex-col items-center gap-1 rounded-lg border py-2 text-[11px] font-medium transition-colors ${
                      paymentMethod === m.id
                        ? "border-emerald-600 bg-emerald-50 text-emerald-700"
                        : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    <m.icon className="h-4 w-4" />
                    {m.label}
                  </button>
                ))}
              </div>

              {paymentMethod === "cash" && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <label className="text-xs text-slate-600">Efectivo recibido</label>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={amountReceived}
                      onChange={(e) => setAmountReceived(e.target.value)}
                      placeholder="0.00"
                      className="w-28 rounded-lg border border-slate-200 px-2.5 py-1.5 text-right text-sm font-semibold focus:border-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {[1, 5, 10, 20].map((v) => (
                      <button
                        key={v}
                        type="button"
                        onClick={() => setAmountReceived(String(v))}
                        className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium hover:bg-slate-100"
                      >
                        ${v}
                      </button>
                    ))}
                    <button
                      type="button"
                      onClick={() => setAmountReceived(total.toFixed(2))}
                      className="rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-100"
                    >
                      Exacto
                    </button>
                  </div>
                  <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2 text-sm">
                    <span className="text-slate-600">Cambio</span>
                    <span className="font-semibold text-slate-900">{formatUSD(change)}</span>
                  </div>
                </div>
              )}

              {paymentMethod === "mixed" && (
                <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-slate-600">Efectivo (suma a caja física)</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={mixedCash}
                      onChange={(e) => setMixedCash(e.target.value)}
                      className="w-24 rounded border border-slate-200 bg-white px-2 py-1 text-right"
                    />
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-slate-600">Tarjeta</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={mixedCard}
                      onChange={(e) => setMixedCard(e.target.value)}
                      className="w-24 rounded border border-slate-200 bg-white px-2 py-1 text-right"
                    />
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-slate-600">Transferencia</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={mixedTransfer}
                      onChange={(e) => setMixedTransfer(e.target.value)}
                      className="w-24 rounded border border-slate-200 bg-white px-2 py-1 text-right"
                    />
                  </div>
                  <div className="flex justify-between border-t border-slate-200 pt-1.5 font-semibold">
                    <span>Suma ingresada</span>
                    <span
                      className={
                        Math.abs(mixedSum - total) < 0.005 ? "text-emerald-700" : "text-red-600"
                      }
                    >
                      {formatUSD(mixedSum)} / {formatUSD(total)}
                    </span>
                  </div>
                </div>
              )}

              <Button
                className="w-full"
                size="lg"
                disabled={!canConfirm}
                onClick={handleCheckout}
              >
                {submitting ? "Procesando..." : `Confirmar cobro (${formatUSD(total)})`}
              </Button>
            </div>
          </Card>
        </div>
      </div>

      {/* Modal apertura rápida de caja */}
      <Modal
        open={openCashModal}
        onClose={() => setOpenCashModal(false)}
        title="Abrir caja"
      >
        <p className="mb-3 text-xs text-slate-500">
          Ingresa el fondo inicial en efectivo para iniciar el turno.
        </p>
        <form onSubmit={handleQuickOpenCash} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Monto inicial (USD)
            </label>
            <input
              type="number"
              step="0.01"
              min="0"
              required
              autoFocus
              value={openingAmount}
              onChange={(e) => setOpeningAmount(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setOpenCashModal(false)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={openingCashSubmitting}>
              {openingCashSubmitting ? "Abriendo..." : "Abrir caja"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal de ventas suspendidas */}
      <Modal
        open={suspendedModalOpen}
        onClose={() => setSuspendedModalOpen(false)}
        title="Carritos suspendidos"
      >
        <div className="space-y-2.5">
          {suspendedList.length === 0 ? (
            <p className="text-sm text-slate-500">No hay carritos en espera.</p>
          ) : (
            suspendedList.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 p-3"
              >
                <div>
                  <p className="text-sm font-semibold text-slate-900">{s.label}</p>
                  <p className="text-xs text-slate-500">
                    {s.items_json.length} línea(s) · {formatDateTimeEC(s.created_at)}
                    {s.customer_name ? ` · ${s.customer_name}` : ""}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button size="sm" onClick={() => handleRecoverSuspended(s)}>
                    Recuperar
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => handleDeleteSuspended(s.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-red-600" />
                  </Button>
                </div>
              </div>
            ))
          )}
        </div>
      </Modal>

      {/* Comprobante no fiscal (térmico 58mm / 80mm + PDF) */}
      <Modal
        open={Boolean(receiptSale)}
        onClose={() => setReceiptSale(null)}
        title="Comprobante comercial interno"
      >
        {receiptSale && (
          <div className="space-y-4">
            <div className="flex items-center justify-between text-xs no-print">
              <span className="text-slate-500">Formato térmico de impresión:</span>
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5">
                {(["58mm", "80mm"] as const).map((w) => (
                  <button
                    key={w}
                    type="button"
                    onClick={() => setReceiptWidth(w)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                      receiptWidth === w ? "bg-slate-900 text-white" : "text-slate-600"
                    }`}
                  >
                    {w}
                  </button>
                ))}
              </div>
            </div>

            <div
              className={`mx-auto rounded-lg border border-slate-200 bg-white p-4 ${
                receiptWidth === "58mm" ? "thermal-58mm max-w-[260px]" : "thermal-80mm max-w-[340px]"
              }`}
            >
              <div className="border-b border-slate-200 pb-3 text-center">
                <p className="text-base font-bold text-slate-900">{brand.app_name}</p>
                <p className="text-xs text-slate-500">
                  {receiptSale.store_code} · {receiptSale.store_name}
                </p>
                {brand.business_address && (
                  <p className="text-[11px] text-slate-400">{brand.business_address}</p>
                )}
                <p className="mt-1 font-mono text-xs text-slate-600">
                  {receiptSale.ticket_number}
                </p>
                <p className="text-[11px] text-slate-400">
                  {formatDateTimeEC(receiptSale.sold_at)}
                </p>
                {receiptSale.customer_name && (
                  <p className="mt-1 text-xs text-slate-600">
                    Cliente: {receiptSale.customer_name}
                  </p>
                )}
              </div>

              <div className="my-3 space-y-1.5 text-xs">
                {receiptSale.items.map((it) => (
                  <div key={it.id} className="flex justify-between gap-2">
                    <span>
                      {it.quantity} × {it.product_name}
                    </span>
                    <span className="font-medium">{formatUSD(it.line_total)}</span>
                  </div>
                ))}
              </div>

              <div className="space-y-1 border-t border-slate-200 pt-2.5 text-sm">
                {parseFloat(receiptSale.discount_amount) > 0 && (
                  <div className="flex justify-between text-xs text-slate-500">
                    <span>Descuento</span>
                    <span>-{formatUSD(receiptSale.discount_amount)}</span>
                  </div>
                )}
                <div className="flex justify-between font-bold">
                  <span>Total ({receiptSale.payment_method_display})</span>
                  <span>{formatUSD(receiptSale.total)}</span>
                </div>
                {receiptSale.payments && receiptSale.payments.length > 0 && (
                  <div className="pt-1 text-xs text-slate-500">
                    {receiptSale.payments.map((p) => (
                      <div key={p.id} className="flex justify-between">
                        <span>{p.method_display}</span>
                        <span>{formatUSD(p.amount)}</span>
                      </div>
                    ))}
                  </div>
                )}
                {receiptSale.amount_received && (
                  <div className="flex justify-between text-xs text-slate-500">
                    <span>Recibido / Cambio</span>
                    <span>
                      {formatUSD(receiptSale.amount_received)} /{" "}
                      {formatUSD(receiptSale.change_given)}
                    </span>
                  </div>
                )}
              </div>

              <p className="mt-3 border-t border-dashed border-slate-200 pt-2 text-center text-[10px] text-slate-500">
                {brand.receipt_footer_note}
              </p>
            </div>

            <div className="flex flex-wrap justify-end gap-2 no-print">
              <a href={getExportUrl(`/sales/${receiptSale.id}/receipt-pdf/`)}>
                <Button variant="outline" size="sm">
                  <FileText className="h-4 w-4" /> Descargar PDF
                </Button>
              </a>
              <Button variant="outline" size="sm" onClick={() => window.print()}>
                <Printer className="h-4 w-4" /> Imprimir ({receiptWidth})
              </Button>
              <Button size="sm" onClick={() => setReceiptSale(null)}>
                Listo
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

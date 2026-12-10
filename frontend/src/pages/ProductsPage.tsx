import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Edit2, History, Package, Plus, Power, Search } from "lucide-react";
import { Badge, Button, Card, EmptyState, Skeleton } from "@/components/ui/Primitives";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import { formatDateTimeEC, formatUSD } from "@/lib/format";

interface Category {
  id: number;
  name: string;
}

interface Supplier {
  id: number;
  code: string;
  name: string;
}

interface ProductAdmin {
  id: number;
  sku: string;
  barcode: string | null;
  name: string;
  description: string;
  category: number;
  category_name: string;
  unit: string;
  replenishment_unit: string;
  allow_fractional_purchase: boolean;
  units_per_box: number;
  supplier: number | null;
  supplier_name: string;
  cost_price: string;
  sale_price: string;
  unit_gross_profit: string;
  gross_margin_pct: string;
  markup_pct: string;
  is_perishable: boolean;
  is_favorite: boolean;
  image_url: string;
  is_active: boolean;
}

interface ProductFormState extends Partial<ProductAdmin> {
  initial_stock?: string;
  min_stock?: string;
  store_id?: string;
}

interface PriceHistoryItem {
  id: number;
  store_code: string;
  old_cost: string;
  new_cost: string;
  old_price: string;
  new_price: string;
  changed_by_name: string;
  reason: string;
  created_at: string;
}

export function ProductsPage() {
  const { selectedStoreId, stores } = useAuth();
  const { toast } = useToast();
  const [products, setProducts] = useState<ProductAdmin[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [editing, setEditing] = useState<ProductFormState | null>(null);
  const [historyFor, setHistoryFor] = useState<{ product: ProductAdmin; rows: PriceHistoryItem[] } | null>(null);

  const defaultStoreId =
    selectedStoreId && selectedStoreId !== "all"
      ? selectedStoreId
      : stores[0]
      ? String(stores[0].id)
      : "";

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (categoryFilter) params.set("category", categoryFilter);
      const [p, c, s] = await Promise.all([
        apiFetch<ProductAdmin[]>(`/products/?${params.toString()}`),
        apiFetch<Category[]>("/products/categories/"),
        apiFetch<Supplier[]>("/suppliers/"),
      ]);
      setProducts(p);
      setCategories(c);
      setSuppliers(s);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando productos", "error");
    } finally {
      setLoading(false);
    }
  }, [search, categoryFilter, toast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const liveMetrics = useMemo(() => {
    const cost = parseFloat(editing?.cost_price || "0") || 0;
    const sale = parseFloat(editing?.sale_price || "0") || 0;
    const profit = sale - cost;
    const margin = sale > 0 ? (profit / sale) * 100 : 0;
    const markup = cost > 0 ? (profit / cost) * 100 : 0;
    return {
      profit: profit.toFixed(2),
      margin: margin.toFixed(2),
      markup: markup.toFixed(2),
    };
  }, [editing?.cost_price, editing?.sale_price]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      if (editing.id) {
        await apiFetch(`/products/${editing.id}/`, {
          method: "PATCH",
          body: JSON.stringify(editing),
        });
        toast("Producto actualizado");
      } else {
        await apiFetch("/products/", {
          method: "POST",
          body: JSON.stringify(editing),
        });
        toast("Producto creado correctamente");
      }
      setEditing(null);
      loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error guardando producto", "error");
    }
  };

  const toggleActive = async (p: ProductAdmin) => {
    try {
      await apiFetch(`/products/${p.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !p.is_active }),
      });
      toast(p.is_active ? "Producto desactivado" : "Producto reactivado");
      loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cambiando estado", "error");
    }
  };

  const openHistory = async (p: ProductAdmin) => {
    try {
      const rows = await apiFetch<PriceHistoryItem[]>(`/products/${p.id}/price-history/`);
      setHistoryFor({ product: p, rows });
    } catch (err) {
      toast(err instanceof Error ? err.message : "Error cargando historial", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Productos</h1>
          <p className="text-sm text-slate-500">
            Catálogo maestro con cálculo automático de ganancia, margen bruto y markup.
          </p>
        </div>
        <Button
          onClick={() =>
            setEditing({
              sku: "",
              name: "",
              category: categories[0]?.id,
              unit: "unidad",
              replenishment_unit: "",
              allow_fractional_purchase: false,
              units_per_box: 1,
              cost_price: "0.00",
              sale_price: "0.00",
              image_url: "",
              store_id: defaultStoreId,
              initial_stock: "0",
              min_stock: "",
              is_active: true,
              is_favorite: false,
            })
          }
        >
          <Plus className="h-4 w-4" /> Nuevo producto
        </Button>
      </div>

      <Card className="p-3.5 flex flex-col sm:flex-row gap-2.5">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Buscar por código, barras o nombre..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-sm"
          />
        </div>
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"
        >
          <option value="">Todas las categorías</option>
          {categories.map((c) => (
            <option key={c.id} value={String(c.id)}>
              {c.name}
            </option>
          ))}
        </select>
      </Card>

      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-4 space-y-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : products.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={Package}
              title="Sin productos"
              description="Crea tu primer producto o importa la plantilla Excel."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Código</th>
                  <th className="px-4 py-2.5 font-medium">Nombre</th>
                  <th className="px-4 py-2.5 font-medium">Categoría</th>
                  <th className="px-4 py-2.5 font-medium text-right">Costo</th>
                  <th className="px-4 py-2.5 font-medium text-right">Precio</th>
                  <th className="px-4 py-2.5 font-medium text-right">Margen</th>
                  <th className="px-4 py-2.5 font-medium text-right">Markup</th>
                  <th className="px-4 py-2.5 font-medium">Estado</th>
                  <th className="px-4 py-2.5 font-medium text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {products.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-mono text-xs">{p.sku}</td>
                    <td className="px-4 py-2.5 font-medium text-slate-900">{p.name}</td>
                    <td className="px-4 py-2.5 text-slate-500">{p.category_name}</td>
                    <td className="px-4 py-2.5 text-right">{formatUSD(p.cost_price)}</td>
                    <td className="px-4 py-2.5 text-right font-semibold">{formatUSD(p.sale_price)}</td>
                    <td className="px-4 py-2.5 text-right text-emerald-700">{p.gross_margin_pct}%</td>
                    <td className="px-4 py-2.5 text-right text-slate-600">{p.markup_pct}%</td>
                    <td className="px-4 py-2.5">
                      <Badge variant={p.is_active ? "success" : "neutral"}>
                        {p.is_active ? "Activo" : "Inactivo"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <div className="inline-flex gap-1">
                        <Button variant="ghost" size="sm" onClick={() => setEditing(p)}>
                          <Edit2 className="h-3.5 w-3.5" />
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => openHistory(p)}>
                          <History className="h-3.5 w-3.5" />
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => toggleActive(p)}>
                          <Power className="h-3.5 w-3.5" />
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

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <Card className="w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
            <h3 className="text-base font-semibold text-slate-900 mb-4">
              {editing.id ? `Editar ${editing.sku}` : "Nuevo producto"}
            </h3>
            <form onSubmit={handleSave} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-700">Código (SKU)</label>
                  <input
                    required
                    value={editing.sku || ""}
                    onChange={(e) => setEditing({ ...editing, sku: e.target.value })}
                    placeholder="P010"
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-700">Código de barras</label>
                  <input
                    value={editing.barcode || ""}
                    onChange={(e) => setEditing({ ...editing, barcode: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Nombre</label>
                <input
                  required
                  value={editing.name || ""}
                  onChange={(e) => setEditing({ ...editing, name: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-700">Categoría</label>
                  <select
                    required
                    value={editing.category || ""}
                    onChange={(e) => setEditing({ ...editing, category: Number(e.target.value) })}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  >
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-700">Proveedor</label>
                  <select
                    value={editing.supplier || ""}
                    onChange={(e) =>
                      setEditing({
                        ...editing,
                        supplier: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  >
                    <option value="">Sin proveedor</option>
                    {suppliers.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.code} · {s.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-700">Unidad catálogo</label>
                  <input
                    required
                    value={editing.unit || "unidad"}
                    onChange={(e) => setEditing({ ...editing, unit: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-700">Costo unit. (USD)</label>
                  <input
                    type="number"
                    step="0.0001"
                    min="0"
                    required
                    value={editing.cost_price || "0"}
                    onChange={(e) => setEditing({ ...editing, cost_price: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-700">Precio venta (USD)</label>
                  <input
                    type="number"
                    step="0.0001"
                    min="0"
                    required
                    value={editing.sale_price || "0"}
                    onChange={(e) => setEditing({ ...editing, sale_price: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-lg border border-slate-200/80 bg-slate-50/70 p-2.5">
                <div>
                  <label className="text-xs font-medium text-slate-700">
                    Unidad comercial de reposición (opcional)
                  </label>
                  <input
                    value={editing.replenishment_unit || ""}
                    onChange={(e) =>
                      setEditing({ ...editing, replenishment_unit: e.target.value })
                    }
                    placeholder="Ej. botella, paquete, unidad"
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                  />
                  <p className="mt-0.5 text-[10px] text-slate-500">
                    Útil si el catálogo indica contenido (litro/gramo) pero se compra por envase. No altera historial.
                  </p>
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer pt-3 sm:pt-5">
                  <input
                    type="checkbox"
                    checked={Boolean(editing.allow_fractional_purchase)}
                    onChange={(e) =>
                      setEditing({
                        ...editing,
                        allow_fractional_purchase: e.target.checked,
                      })
                    }
                  />
                  Permitir compra fraccionada (venta a granel / peso)
                </label>
              </div>

              {/* Cálculo en vivo de ganancia, margen y markup */}
              <div className="grid grid-cols-3 gap-2 rounded-lg border border-emerald-200 bg-emerald-50/70 p-2.5 text-center text-xs">
                <div>
                  <p className="text-slate-500">Ganancia bruta</p>
                  <p className="font-semibold text-slate-900">{formatUSD(liveMetrics.profit)}</p>
                </div>
                <div>
                  <p className="text-slate-500">Margen</p>
                  <p className="font-semibold text-emerald-700">{liveMetrics.margin}%</p>
                </div>
                <div>
                  <p className="text-slate-500">Markup</p>
                  <p className="font-semibold text-slate-900">{liveMetrics.markup}%</p>
                </div>
              </div>

              {!editing.id && (
                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="text-xs font-medium text-slate-700">Tienda</label>
                    <select
                      value={editing.store_id || defaultStoreId}
                      onChange={(e) => setEditing({ ...editing, store_id: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                    >
                      {stores.map((s) => (
                        <option key={s.id} value={String(s.id)}>
                          {s.code} · {s.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs font-medium text-slate-700">Stock inicial</label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={editing.initial_stock || "0"}
                      onChange={(e) => setEditing({ ...editing, initial_stock: e.target.value })}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-slate-700">Stock mínimo</label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={editing.min_stock || ""}
                      onChange={(e) => setEditing({ ...editing, min_stock: e.target.value })}
                      placeholder="Opcional"
                      className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
              )}

              <div>
                <label className="text-xs font-medium text-slate-700">URL de imagen (opcional)</label>
                <input
                  value={editing.image_url || ""}
                  onChange={(e) => setEditing({ ...editing, image_url: e.target.value })}
                  placeholder="https://..."
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                />
              </div>

              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(editing.is_favorite)}
                  onChange={(e) => setEditing({ ...editing, is_favorite: e.target.checked })}
                />
                Destacar como favorito en el POS
              </label>
              <div className="pt-3 flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setEditing(null)}>
                  Cancelar
                </Button>
                <Button type="submit">Guardar</Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {historyFor && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <Card className="w-full max-w-lg p-5">
            <h3 className="text-base font-semibold text-slate-900">
              Historial de precios · {historyFor.product.name}
            </h3>
            <div className="my-4 max-h-72 overflow-y-auto divide-y divide-slate-100 text-xs">
              {historyFor.rows.map((r) => (
                <div key={r.id} className="py-2.5 flex justify-between">
                  <div>
                    <p className="font-medium text-slate-800">{r.reason}</p>
                    <p className="text-slate-400">
                      {r.changed_by_name} · {formatDateTimeEC(r.created_at)}
                    </p>
                  </div>
                  <div className="text-right">
                    <p>Precio: {formatUSD(r.old_price)} → {formatUSD(r.new_price)}</p>
                    <p className="text-slate-500">Costo: {formatUSD(r.old_cost)} → {formatUSD(r.new_cost)}</p>
                  </div>
                </div>
              ))}
            </div>
            <div className="flex justify-end">
              <Button onClick={() => setHistoryFor(null)}>Cerrar</Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

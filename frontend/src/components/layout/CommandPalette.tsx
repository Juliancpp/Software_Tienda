import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Search } from "lucide-react";
import { Badge, Modal } from "@/components/ui/Primitives";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";

interface SearchHit {
  type: string;
  label: string;
  sublabel: string;
  url: string;
}

const SECTION_LINKS: { label: string; url: string; roles: string[] }[] = [
  { label: "Punto de venta (POS)", url: "/pos", roles: ["superadmin", "store_admin", "cashier"] },
  { label: "Historial de ventas y devoluciones", url: "/sales", roles: ["superadmin", "store_admin", "cashier"] },
  { label: "Caja", url: "/cash-register", roles: ["superadmin", "store_admin", "cashier"] },
  { label: "Dashboard comercial", url: "/dashboard", roles: ["superadmin", "store_admin"] },
  { label: "Inteligencia de demanda", url: "/demand", roles: ["superadmin", "store_admin"] },
  { label: "Análisis de productos (ABC-XYZ, Estancado, Precios)", url: "/product-intelligence", roles: ["superadmin", "store_admin"] },
  { label: "Finanzas (Estado de resultados y Punto de equilibrio)", url: "/finance", roles: ["superadmin", "store_admin"] },
  { label: "Gastos operativos", url: "/expenses", roles: ["superadmin", "store_admin"] },
  { label: "Compras y órdenes a proveedores", url: "/purchases", roles: ["superadmin", "store_admin"] },
  { label: "Inventario avanzado (Lotes, Mermas, Conteos, Transferencias)", url: "/advanced-inventory", roles: ["superadmin", "store_admin"] },
  { label: "Productos", url: "/products", roles: ["superadmin", "store_admin"] },
  { label: "Inventario", url: "/inventory", roles: ["superadmin", "store_admin"] },
  { label: "Proveedores", url: "/suppliers", roles: ["superadmin", "store_admin"] },
  { label: "Clientes frecuentes", url: "/customers", roles: ["superadmin", "store_admin"] },
  { label: "Reportes (PDF / Excel / CSV)", url: "/reports", roles: ["superadmin", "store_admin"] },
  { label: "Configuración modular", url: "/settings", roles: ["superadmin", "store_admin"] },
  { label: "Seguridad y respaldos", url: "/security-backups", roles: ["superadmin"] },
];

export function CommandPalette({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [remoteHits, setRemoteHits] = useState<SearchHit[]>([]);
  const [activeIdx, setActiveIdx] = useState(0);

  const role = user?.is_superadmin ? "superadmin" : user?.role || "cashier";

  useEffect(() => {
    if (!open) {
      setQuery("");
      setRemoteHits([]);
      setActiveIdx(0);
    }
  }, [open]);

  useEffect(() => {
    if (!open || query.trim().length < 2) {
      setRemoteHits([]);
      return;
    }
    const timer = window.setTimeout(() => {
      apiFetch<{ results: SearchHit[] }>(
        `/analytics/global-search/?q=${encodeURIComponent(query.trim())}`
      )
        .then((res) => setRemoteHits(res.results || []))
        .catch(() => setRemoteHits([]));
    }, 180);
    return () => window.clearTimeout(timer);
  }, [open, query]);

  const sectionHits = useMemo(() => {
    const q = query.trim().toLowerCase();
    return SECTION_LINKS.filter(
      (s) => s.roles.includes(role) && (!q || s.label.toLowerCase().includes(q))
    ).map((s) => ({
      type: "section",
      label: s.label,
      sublabel: "Sección del sistema",
      url: s.url,
    }));
  }, [query, role]);

  const combined = useMemo(
    () => [...remoteHits, ...sectionHits].slice(0, 14),
    [remoteHits, sectionHits]
  );

  const go = (url: string) => {
    onClose();
    navigate(url);
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Buscador global (Ctrl+K)"
      subtitle="Navega a módulos o busca productos, tickets, clientes, proveedores y órdenes."
      maxWidthClass="max-w-xl"
    >
      <div className="space-y-3">
        <div className="relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIdx(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") {
                e.preventDefault();
                setActiveIdx((i) => Math.min(combined.length - 1, i + 1));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setActiveIdx((i) => Math.max(0, i - 1));
              } else if (e.key === "Enter" && combined[activeIdx]) {
                e.preventDefault();
                go(combined[activeIdx].url);
              }
            }}
            placeholder="Escribe un producto, número de ticket, orden o módulo..."
            className="w-full rounded-lg border border-slate-200 pl-9 pr-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
          />
        </div>

        <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 rounded-xl border border-slate-200/80">
          {combined.length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">
              No se encontraron coincidencias para &ldquo;{query}&rdquo;.
            </p>
          ) : (
            combined.map((item, idx) => (
              <button
                key={`${item.type}-${item.label}-${idx}`}
                type="button"
                onClick={() => go(item.url)}
                onMouseEnter={() => setActiveIdx(idx)}
                className={`flex w-full items-center justify-between px-3.5 py-2.5 text-left text-xs transition-colors ${
                  idx === activeIdx ? "bg-emerald-50/70" : "hover:bg-slate-50"
                }`}
              >
                <div className="min-w-0">
                  <p className="font-medium text-slate-900 truncate">{item.label}</p>
                  <p className="text-[11px] text-slate-500 truncate">{item.sublabel}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <Badge variant="neutral">{item.type}</Badge>
                  <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                </div>
              </button>
            ))
          )}
        </div>
      </div>
    </Modal>
  );
}

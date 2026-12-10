import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowLeftRight,
  BarChart3,
  Boxes,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Database,
  DollarSign,
  FileSpreadsheet,
  HeartHandshake,
  History,
  Layers,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Package,
  Receipt,
  Search,
  Settings,
  ShoppingBag,
  ShoppingCart,
  Sparkles,
  Store as StoreIcon,
  Sun,
  Truck,
  Users,
  Wallet,
} from "lucide-react";
import { CommandPalette } from "@/components/layout/CommandPalette";
import { NotificationsBell } from "@/components/layout/NotificationsBell";
import { useAuth } from "@/hooks/useAuth";
import { ThemeMode, useTheme } from "@/hooks/useTheme";
import { cn } from "@/lib/format";
import { LAYERS } from "@/lib/layers";

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: ("superadmin" | "store_admin" | "cashier")[];
  highlight?: boolean;
}

interface NavGroup {
  id: string;
  label: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    id: "operations",
    label: "Operaciones",
    items: [
      { to: "/pos", label: "Punto de venta", icon: ShoppingCart, roles: ["superadmin", "store_admin", "cashier"] },
      { to: "/sales", label: "Historial y devoluciones", icon: History, roles: ["superadmin", "store_admin", "cashier"] },
      { to: "/cash-register", label: "Caja", icon: Wallet, roles: ["superadmin", "store_admin", "cashier"] },
    ],
  },
  {
    id: "intelligence",
    label: "Inteligencia comercial",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: BarChart3, roles: ["superadmin", "store_admin"] },
      { to: "/demand", label: "Inteligencia de demanda", icon: Sparkles, roles: ["superadmin", "store_admin"], highlight: true },
      { to: "/product-intelligence", label: "Análisis de productos", icon: Layers, roles: ["superadmin", "store_admin"] },
      { to: "/finance", label: "Finanzas", icon: DollarSign, roles: ["superadmin", "store_admin"] },
      { to: "/reports", label: "Reportes", icon: FileSpreadsheet, roles: ["superadmin", "store_admin"] },
    ],
  },
  {
    id: "supply",
    label: "Abastecimiento",
    items: [
      { to: "/purchases", label: "Compras y recepciones", icon: ShoppingBag, roles: ["superadmin", "store_admin"] },
      { to: "/suppliers", label: "Proveedores", icon: Truck, roles: ["superadmin", "store_admin"] },
      { to: "/advanced-inventory", label: "Inventario avanzado", icon: ArrowLeftRight, roles: ["superadmin", "store_admin"] },
    ],
  },
  {
    id: "management",
    label: "Gestión",
    items: [
      { to: "/products", label: "Productos", icon: Package, roles: ["superadmin", "store_admin"] },
      { to: "/inventory", label: "Inventario", icon: Boxes, roles: ["superadmin", "store_admin"] },
      { to: "/expenses", label: "Gastos", icon: Receipt, roles: ["superadmin", "store_admin"] },
      { to: "/customers", label: "Clientes", icon: HeartHandshake, roles: ["superadmin", "store_admin"] },
      { to: "/employees", label: "Empleados", icon: Users, roles: ["superadmin", "store_admin"] },
      { to: "/stores", label: "Tiendas", icon: StoreIcon, roles: ["superadmin", "store_admin"] },
    ],
  },
  {
    id: "system",
    label: "Sistema",
    items: [
      { to: "/settings", label: "Configuración", icon: Settings, roles: ["superadmin", "store_admin"] },
      { to: "/security-backups", label: "Seguridad y respaldos", icon: Database, roles: ["superadmin"] },
    ],
  },
];

const ALL_NAV = NAV_GROUPS.flatMap((g) => g.items);

export function AppLayout() {
  const { user, stores, selectedStoreId, setSelectedStoreId, brand, logout } = useAuth();
  const { mode, setMode } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [closedGroups, setClosedGroups] = useState<Record<string, boolean>>({});
  const navigate = useNavigate();
  const location = useLocation();

  // Atajo global Ctrl+K / Cmd+K
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (!user) return null;

  const userRole = user.is_superadmin ? "superadmin" : user.role;
  const visibleGroups = NAV_GROUPS.map((g) => ({
    ...g,
    items: g.items.filter((i) => i.roles.includes(userRole)),
  })).filter((g) => g.items.length > 0);

  const currentNav = ALL_NAV.find((n) => location.pathname.startsWith(n.to));

  const cycleTheme = () => {
    const order: ThemeMode[] = ["light", "dark", "system"];
    const next = order[(order.indexOf(mode) + 1) % order.length];
    setMode(next);
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const toggleGroup = (id: string) => {
    setClosedGroups((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="flex min-h-screen bg-[#f8fafc] dark:bg-[#0b1120]">
      {mobileOpen && (
        <div
          className={cn(
            "fixed inset-0 bg-slate-900/40 backdrop-blur-[1px] lg:hidden",
            LAYERS.sidebarBackdrop
          )}
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "no-print fixed inset-y-0 left-0 flex flex-col border-r border-slate-200/90 bg-white transition-all duration-200 lg:static lg:z-auto",
          LAYERS.sidebar,
          collapsed ? "w-[66px]" : "w-64",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-200/80 px-3">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-900 text-white font-semibold text-xs shadow-sm">
              {brand.app_name.slice(0, 2).toUpperCase()}
            </div>
            {!collapsed && (
              <div className="truncate">
                <p className="text-sm font-semibold tracking-tight text-slate-900 truncate">
                  {brand.app_name}
                </p>
                <p className="text-[11px] text-slate-400 truncate">V3.0 · USD</p>
              </div>
            )}
          </div>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="hidden lg:inline-flex rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors"
            aria-label="Colapsar menú"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-3">
          {visibleGroups.map((group) => {
            const isClosed = Boolean(closedGroups[group.id]) && !collapsed;
            return (
              <div key={group.id}>
                {!collapsed && (
                  <button
                    type="button"
                    onClick={() => toggleGroup(group.id)}
                    className="flex w-full items-center justify-between px-2.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400 hover:text-slate-600"
                  >
                    <span>{group.label}</span>
                    {isClosed ? (
                      <ChevronRight className="h-3 w-3" />
                    ) : (
                      <ChevronDown className="h-3 w-3" />
                    )}
                  </button>
                )}
                {!isClosed && (
                  <div className="space-y-0.5">
                    {group.items.map((item) => (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        title={collapsed ? item.label : undefined}
                        onClick={() => setMobileOpen(false)}
                        className={({ isActive }) =>
                          cn(
                            "group relative flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium transition-all duration-150",
                            isActive
                              ? "bg-emerald-50/90 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 shadow-[inset_0_0_0_1px_rgba(16,185,129,0.2)]"
                              : "text-slate-600 hover:bg-slate-100/80 hover:text-slate-900 dark:hover:bg-slate-800/70"
                          )
                        }
                      >
                        {({ isActive }) => (
                          <>
                            <item.icon
                              className={cn(
                                "h-4 w-4 shrink-0 transition-colors",
                                isActive
                                  ? "text-emerald-600"
                                  : item.highlight
                                  ? "text-emerald-600/80 group-hover:text-emerald-700"
                                  : "text-slate-400 group-hover:text-slate-600"
                              )}
                            />
                            {!collapsed && <span className="truncate">{item.label}</span>}
                          </>
                        )}
                      </NavLink>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </nav>

        <div className="border-t border-slate-200/80 p-2.5">
          {!collapsed && (
            <div className="mb-2 rounded-lg bg-slate-50 px-2.5 py-2">
              <p className="text-xs font-semibold text-slate-900 truncate">
                {user.first_name || user.username}
              </p>
              <p className="text-[11px] text-slate-500 truncate">
                {user.is_superadmin
                  ? "Superadministrador"
                  : user.is_store_admin
                  ? "Administrador de tienda"
                  : "Cajero"}
              </p>
            </div>
          )}
          <button
            onClick={handleLogout}
            className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium text-slate-600 hover:bg-red-50 hover:text-red-700 transition-colors"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!collapsed && <span>Cerrar sesión</span>}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header
          className={cn(
            "no-print sticky top-0 flex h-14 items-center justify-between gap-2 border-b border-slate-200/85 bg-white/95 backdrop-blur-sm px-4 lg:px-6",
            LAYERS.header
          )}
        >
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-md p-1.5 text-slate-600 hover:bg-slate-100"
              aria-label="Abrir menú"
            >
              <Menu className="h-5 w-5" />
            </button>

            {currentNav && (
              <div className="hidden md:flex items-center gap-1.5 text-xs text-slate-500 pr-2 border-r border-slate-200">
                <currentNav.icon className="h-3.5 w-3.5 text-slate-400" />
                <span className="font-medium text-slate-700 truncate">
                  {currentNav.label}
                </span>
              </div>
            )}

            <div className="flex items-center gap-2">
              <StoreIcon className="h-4 w-4 text-slate-400 shrink-0" />
              <select
                value={selectedStoreId}
                onChange={(e) => setSelectedStoreId(e.target.value)}
                aria-label="Seleccionar tienda"
                className="rounded-lg border border-slate-200 bg-slate-50/80 px-2.5 py-1.5 text-xs font-medium text-slate-800 hover:border-slate-300 focus:border-emerald-500 focus:outline-none transition-colors"
              >
                {user.is_superadmin && (
                  <option value="all">Todas las tiendas</option>
                )}
                {stores.map((s) => (
                  <option key={s.id} value={String(s.id)}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Botón buscador global Ctrl+K */}
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-500 hover:border-slate-300 hover:text-slate-800 transition-colors"
              title="Buscador global (Ctrl+K)"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Buscar...</span>
              <kbd className="hidden md:inline rounded border border-slate-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
                Ctrl+K
              </kbd>
            </button>

            {/* Toggle tema claro / oscuro / sistema */}
            <button
              type="button"
              onClick={cycleTheme}
              className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors"
              title={`Tema: ${mode === "light" ? "Claro" : mode === "dark" ? "Oscuro" : "Automático"}`}
              aria-label="Cambiar tema visual"
            >
              {mode === "dark" ? (
                <Moon className="h-4 w-4" />
              ) : mode === "system" ? (
                <Monitor className="h-4 w-4" />
              ) : (
                <Sun className="h-4 w-4" />
              )}
            </button>

            {/* Campana de alertas inteligentes */}
            <NotificationsBell />

            <span className="hidden xl:inline-flex items-center gap-1 text-[11px] text-slate-400 pl-1 border-l border-slate-200">
              <ClipboardCheck className="h-3.5 w-3.5" />
              USD · EC
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 overflow-x-hidden">
          <Outlet />
        </main>
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} />
    </div>
  );
}

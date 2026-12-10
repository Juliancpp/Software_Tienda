import React, { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ToastProvider } from "@/components/ui/Toast";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { ThemeProvider, useTheme } from "@/hooks/useTheme";
import { AppLayout } from "@/layouts/AppLayout";
import { AdvancedInventoryPage } from "@/pages/AdvancedInventoryPage";
import { CashRegisterPage } from "@/pages/CashRegisterPage";
import { CustomersPage } from "@/pages/CustomersPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DemandPage } from "@/pages/DemandPage";
import { EmployeesPage } from "@/pages/EmployeesPage";
import { ExpensesPage } from "@/pages/ExpensesPage";
import { FinancePage } from "@/pages/FinancePage";
import { InventoryPage } from "@/pages/InventoryPage";
import { LoginPage } from "@/pages/LoginPage";
import { PosPage } from "@/pages/PosPage";
import { ProductIntelligencePage } from "@/pages/ProductIntelligencePage";
import { ProductsPage } from "@/pages/ProductsPage";
import { PurchasesPage } from "@/pages/PurchasesPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { SalesHistoryPage } from "@/pages/SalesHistoryPage";
import { SecurityBackupsPage } from "@/pages/SecurityBackupsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { StoresPage } from "@/pages/StoresPage";
import { SuppliersPage } from "@/pages/SuppliersPage";

function ProtectedRoutes() {
  const { user, loading } = useAuth();
  const { syncFromUser } = useTheme();

  useEffect(() => {
    const savedTheme = user?.ui_preferences?.theme;
    if (savedTheme === "light" || savedTheme === "dark" || savedTheme === "system") {
      syncFromUser(savedTheme);
    }
  }, [user?.ui_preferences?.theme, syncFromUser]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Cargando POS Manager...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/pos" element={<PosPage />} />
        <Route path="/sales" element={<SalesHistoryPage />} />
        <Route path="/cash-register" element={<CashRegisterPage />} />

        {!user.is_cashier && (
          <>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/demand" element={<DemandPage />} />
            <Route path="/product-intelligence" element={<ProductIntelligencePage />} />
            <Route path="/finance" element={<FinancePage />} />
            <Route path="/expenses" element={<ExpensesPage />} />
            <Route path="/purchases" element={<PurchasesPage />} />
            <Route path="/suppliers" element={<SuppliersPage />} />
            <Route path="/products" element={<ProductsPage />} />
            <Route path="/inventory" element={<InventoryPage />} />
            <Route path="/advanced-inventory" element={<AdvancedInventoryPage />} />
            <Route path="/customers" element={<CustomersPage />} />
            <Route path="/employees" element={<EmployeesPage />} />
            <Route path="/stores" element={<StoresPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </>
        )}

        {user.is_superadmin && (
          <Route path="/security-backups" element={<SecurityBackupsPage />} />
        )}

        <Route
          path="*"
          element={<Navigate to={user.is_cashier ? "/pos" : "/dashboard"} replace />}
        />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/*" element={<ProtectedRoutes />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;

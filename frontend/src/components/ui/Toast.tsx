import React, { createContext, useCallback, useContext, useState } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { LAYERS } from "@/lib/layers";

type ToastType = "success" | "error" | "info";

interface ToastItem {
  id: number;
  message: string;
  type: ToastType;
}

interface ToastContextValue {
  toast: (message: string, type?: ToastType) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const toast = useCallback((message: string, type: ToastType = "success") => {
    const id = Date.now() + Math.random();
    setItems((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setItems((prev) => prev.filter((t) => t.id !== id));
    }, 3800);
  }, []);

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div
        className={`fixed bottom-4 right-4 ${LAYERS.toast} flex flex-col gap-2 max-w-sm no-print`}
      >
        {items.map((item) => (
          <div
            key={item.id}
            className={`animate-fade-in flex items-center gap-2.5 rounded-xl border px-4 py-3 text-sm shadow-lg ${
              item.type === "error"
                ? "border-red-200 bg-white text-red-700"
                : item.type === "info"
                ? "border-sky-200 bg-white text-slate-800"
                : "border-emerald-200 bg-white text-slate-800"
            }`}
          >
            {item.type === "error" ? (
              <AlertCircle className="h-4 w-4 text-red-500 shrink-0" />
            ) : item.type === "info" ? (
              <Info className="h-4 w-4 text-sky-600 shrink-0" />
            ) : (
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
            )}
            <span className="flex-1 text-xs font-medium">{item.message}</span>
            <button
              onClick={() => setItems((prev) => prev.filter((t) => t.id !== item.id))}
              className="text-slate-400 hover:text-slate-600 transition-colors"
              aria-label="Cerrar notificación"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}

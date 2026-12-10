import React from "react";
import { Sparkles } from "lucide-react";
import { Badge, Modal } from "@/components/ui/Primitives";

interface ForecastMethodsModalProps {
  open: boolean;
  onClose: () => void;
}

function MiniChart({
  actualPoints,
  forecastPoints,
  highlight = "#10b981",
}: {
  actualPoints: string;
  forecastPoints: string;
  highlight?: string;
}) {
  return (
    <svg
      viewBox="0 0 120 46"
      className="h-12 w-28 shrink-0 rounded-lg border border-slate-200/80 bg-slate-50/70 p-1"
      aria-hidden="true"
    >
      <line x1="8" y1="38" x2="112" y2="38" stroke="#cbd5e1" strokeWidth="1" />
      <polyline
        fill="none"
        stroke="#0f172a"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={actualPoints}
      />
      <polyline
        fill="none"
        stroke={highlight}
        strokeWidth="2"
        strokeDasharray="4 3"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={forecastPoints}
      />
    </svg>
  );
}

const METHOD_CARDS = [
  {
    id: "auto",
    title: "Automático — recomendado",
    badge: "Recomendado",
    badgeVariant: "success" as const,
    description:
      "Compara los métodos disponibles utilizando ventas históricas anteriores a cada día evaluado y selecciona el que presenta menor error según las reglas del motor.",
    whenToUse:
      "Ideal para la mayoría de tiendas: se adapta automáticamente a productos estables, con tendencia o con variación por día de la semana.",
    actualPoints: "10,28 28,24 46,20 64,22 82,16",
    forecastPoints: "82,16 98,14 112,12",
  },
  {
    id: "moving_average",
    title: "Media móvil simple",
    badge: "Estable",
    badgeVariant: "neutral" as const,
    description:
      "Calcula el promedio de las ventas recientes otorgando el mismo peso a cada día observado.",
    whenToUse:
      "Adecuada para productos básicos con rotación constante y pocos cambios bruscos.",
    actualPoints: "10,22 28,25 46,21 64,24 82,23",
    forecastPoints: "82,23 98,23 112,23",
  },
  {
    id: "weighted_moving_average",
    title: "Media móvil ponderada",
    badge: "Adaptativa",
    badgeVariant: "info" as const,
    description:
      "Da mayor importancia a las ventas más recientes que a las de semanas anteriores.",
    whenToUse:
      "Adecuada cuando el comportamiento de compra está cambiando por temporada, precio o promociones.",
    actualPoints: "10,32 28,30 46,26 64,19 82,16",
    forecastPoints: "82,16 98,17 112,17",
  },
  {
    id: "linear_trend",
    title: "Tendencia lineal amortiguada",
    badge: "Tendencia",
    badgeVariant: "warning" as const,
    description:
      "Identifica si las ventas vienen subiendo o bajando y proyecta esa dirección de forma moderada para evitar estimaciones exageradas.",
    whenToUse:
      "Útil para productos nuevos en crecimiento o artículos cuya rotación está disminuyendo gradualmente.",
    actualPoints: "10,34 28,29 46,25 64,20 82,16",
    forecastPoints: "82,16 98,13 112,11",
  },
  {
    id: "seasonal_dow",
    title: "Estacionalidad semanal",
    badge: "Vía Automático",
    badgeVariant: "neutral" as const,
    description:
      "Identifica diferencias de demanda entre días de la semana (por ejemplo, mayores ventas en viernes y sábado) cuando existe al menos 2 semanas de historial.",
    whenToUse:
      "Se activa y evalúa automáticamente dentro del modo Automático cuando hay suficiente historial por día de la semana.",
    actualPoints: "10,29 24,27 38,14 52,29 66,26 80,13",
    forecastPoints: "80,13 94,28 110,14",
  },
];

export function ForecastMethodsModal({
  open,
  onClose,
}: ForecastMethodsModalProps) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={
        <span className="inline-flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-emerald-600" />
          Guía de métodos de predicción
        </span>
      }
      subtitle="Cómo estima el sistema la demanda futura a partir de tu historial de ventas."
      maxWidthClass="max-w-2xl"
    >
      <div className="space-y-3">
        <div className="flex items-center gap-4 rounded-lg bg-slate-50 border border-slate-200/80 px-3.5 py-2 text-[11px] text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 bg-slate-900" />
            Línea continua: ventas reales
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 border-t-2 border-dashed border-emerald-500" />
            Línea discontinua: proyección
          </span>
        </div>

        {METHOD_CARDS.map((m) => (
          <div
            key={m.id}
            className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-slate-200/85 bg-white p-3.5"
          >
            <div className="space-y-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h4 className="text-sm font-semibold text-slate-900">
                  {m.title}
                </h4>
                <Badge variant={m.badgeVariant}>{m.badge}</Badge>
              </div>
              <p className="text-xs leading-relaxed text-slate-700">
                {m.description}
              </p>
              <p className="text-[11px] text-slate-500">{m.whenToUse}</p>
            </div>
            <MiniChart
              actualPoints={m.actualPoints}
              forecastPoints={m.forecastPoints}
            />
          </div>
        ))}

        <p className="text-[11px] text-slate-500 pt-1">
          Nota: Ningún método garantiza ventas exactas. La calidad de la estimación depende siempre de la cantidad de días observados, la estabilidad de la demanda y qué tan recientes sean tus registros.
        </p>
      </div>
    </Modal>
  );
}

import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatUSD(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "No disponible";
  const num = typeof value === "string" ? parseFloat(value) : value;
  if (Number.isNaN(num)) return "No disponible";
  return new Intl.NumberFormat("es-EC", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatNumberES(
  value: string | number | null | undefined,
  maxDecimals = 2
): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = typeof value === "string" ? parseFloat(value) : value;
  if (Number.isNaN(num)) return "—";
  const isInt = Math.abs(num - Math.round(num)) < 1e-6;
  return new Intl.NumberFormat("es-EC", {
    minimumFractionDigits: 0,
    maximumFractionDigits: isInt ? 0 : maxDecimals,
  }).format(isInt ? Math.round(num) : num);
}

export const formatNumber = formatNumberES;

const UNIT_PLURALS: Record<string, [string, string]> = {
  unidad: ["unidad", "unidades"],
  u: ["unidad", "unidades"],
  und: ["unidad", "unidades"],
  unid: ["unidad", "unidades"],
  botella: ["botella", "botellas"],
  paquete: ["paquete", "paquetes"],
  funda: ["funda", "fundas"],
  caja: ["caja", "cajas"],
  lata: ["lata", "latas"],
  bolsa: ["bolsa", "bolsas"],
  sobre: ["sobre", "sobres"],
  envase: ["envase", "envases"],
  tarro: ["tarro", "tarros"],
  frasco: ["frasco", "frascos"],
  docena: ["docena", "docenas"],
  cubeta: ["cubeta", "cubetas"],
  litro: ["litro", "litros"],
  litros: ["litro", "litros"],
  lt: ["litro", "litros"],
  lts: ["litro", "litros"],
  l: ["litro", "litros"],
  gramo: ["gramo", "gramos"],
  gramos: ["gramo", "gramos"],
  gr: ["gramo", "gramos"],
  g: ["gramo", "gramos"],
  kilogramo: ["kilogramo", "kilogramos"],
  kilogramos: ["kilogramo", "kilogramos"],
  kilo: ["kilo", "kilos"],
  kilos: ["kilo", "kilos"],
  kg: ["kg", "kg"],
  libra: ["libra", "libras"],
  libras: ["libra", "libras"],
  lb: ["lb", "lb"],
  lbs: ["lb", "lb"],
  ml: ["ml", "ml"],
};

export function pluralizeUnit(
  unit: string | null | undefined,
  value: string | number | null | undefined
): string {
  const raw = (unit || "unidad").trim();
  const key = raw.toLowerCase();
  const num =
    typeof value === "string"
      ? parseFloat(value)
      : typeof value === "number"
      ? value
      : 2;
  const isSingular = !Number.isNaN(num) && Math.abs(num - 1) < 1e-6;
  if (UNIT_PLURALS[key]) {
    return isSingular ? UNIT_PLURALS[key][0] : UNIT_PLURALS[key][1];
  }
  if (isSingular) return raw;
  if (key.endsWith("s")) return raw;
  if (/[aeiou]$/.test(key)) return `${raw}s`;
  return `${raw}es`;
}

export function formatQty(
  value: string | number | null | undefined,
  unit: string | null | undefined = "unidad"
): string {
  const formatted = formatNumberES(value);
  if (formatted === "—") return "—";
  return `${formatted} ${pluralizeUnit(unit, value)}`;
}

export function formatDateTimeEC(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("es-EC", {
    timeZone: "America/Guayaquil",
    dateStyle: "short",
    timeStyle: "short",
  }).format(new Date(iso));
}

export function formatDateEC(iso: string | null | undefined): string {
  if (!iso) return "—";
  // Parse YYYY-MM-DD as noon UTC so timezone conversion to Guayaquil (-05:00) never shifts the calendar day
  const safeIso = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? `${iso}T12:00:00Z` : iso;
  return new Intl.DateTimeFormat("es-EC", {
    timeZone: "America/Guayaquil",
    dateStyle: "medium",
  }).format(new Date(safeIso));
}

/**
 * Jerarquía centralizada de capas (z-index) para toda la aplicación.
 * Evita valores arbitrarios y garantiza que overlays, drawers y modales
 * cubran consistentemente la cabecera y la barra lateral.
 */
export const LAYERS = {
  header: "z-20",
  sidebarBackdrop: "z-30",
  sidebar: "z-[35]",
  dropdown: "z-40",
  popover: "z-[45]",
  drawer: "z-50",
  modal: "z-[55]",
  toast: "z-[60]",
} as const;

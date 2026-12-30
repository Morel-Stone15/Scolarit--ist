export const COLORS = {
  bgDark: "#0F1E30",
  bgMid: "#162840",
  bgCard: "#1A3352",
  bgInput: "#102136",
  primary: "#1E3A5F",
  primaryHover: "#2A4F80",
  gold: "#C8A951",
  goldDark: "#A98B3B",
  goldText: "#121E2E",
  accent: "#2E86AB",
  accentHover: "#399CC5",
  success: "#27AE60",
  warning: "#F39C12",
  danger: "#E74C3C",
  border: "#2A4A6B",
  borderLight: "#365B82",
  text: "#E8EFF7",
  muted: "#8BA3BE",
  white: "#FFFFFF",
  overlay: "rgba(5, 12, 22, 0.72)",
};

export const STATUS_COLORS = {
  BROUILLON: { bg: "rgba(139, 163, 190, 0.18)", text: "#B8CBE0", border: "#4F6A87" },
  EN_VALIDATION: { bg: "rgba(243, 156, 18, 0.18)", text: "#F7BE59", border: "#9C6D1A" },
  VALIDE: { bg: "rgba(39, 174, 96, 0.18)", text: "#58D68D", border: "#1E7C45" },
  IMPRIME: { bg: "rgba(46, 134, 171, 0.22)", text: "#6CC6EA", border: "#266D8A" },
  REMIS: { bg: "rgba(200, 169, 81, 0.22)", text: "#E8CC79", border: "#9C8138" },
  REJETE: { bg: "rgba(231, 76, 60, 0.20)", text: "#F1948A", border: "#993227" },
};

export const TYPE_COLORS = {
  DUT: "#2E86AB",
  LICENCE: "#27AE60",
  MASTER: "#C8A951",
  DOCTORAT: "#8E44AD",
  BTS: "#16A085",
  INGENIEUR: "#D35400",
  MANAGEMENT: "#7D3C98",
  AUTRES: "#6C7A89",
};

export const MENTION_SHORT = {
  PASSABLE: "Passable",
  ASSEZ_BIEN: "Assez Bien",
  BIEN: "Bien",
  TRES_BIEN: "Très Bien",
  FELICITATIONS: "Félicitations",
};

export const MANAGEMENT_CODES = new Set(["MGE", "GFC", "MKT", "GRH", "MPR"]);

export function filiereForSpeciality(spec) {
  if (!spec) return "Informatique";
  const dept = String(spec.department || "").toLowerCase();
  const code = String(spec.code || "").toUpperCase();
  return dept.includes("management") || MANAGEMENT_CODES.has(code)
    ? "Management"
    : "Informatique";
}

/** Human-readable formatting helpers (no raw ISO timestamps / internal enum codes in UI). */

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12-12T06:14:00" -> "Dec 12, 2026 · 06:14 AM" */
export function formatDateTime(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const hours = d.getHours();
  const ampm = hours >= 12 ? "PM" : "AM";
  const h12 = hours % 12 === 0 ? 12 : hours % 12;
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${MONTHS[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()} · ${h12}:${mm} ${ampm}`;
}

/** Relative label: "just now", "25m ago", "3h ago", "2d ago", else the formatted date. */
export function timeAgo(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const diffMs = Date.now() - d.getTime();
  if (diffMs < 0) return formatDateTime(iso);
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return formatDateTime(iso);
}

const MODEL_LABELS: Record<string, string> = {
  "deterministic-rule-engine-v1": "AquaLens Local AI Engine (Offline Parity v2)",
  "calibrated-ensemble-hgb+rf": "Calibrated ML Ensemble (Gradient Boosting + Random Forest)",
  "calibrated-hgb": "Calibrated Gradient Boosting Model",
  "calibrated-rf-imputer": "Calibrated Random Forest (Imputation Pipeline)",
  "seeded-demo-v1": "Regional Baseline Dataset",
};

/** Map internal model identifiers to display names. */
export function humanModel(name?: string | null): string {
  if (!name) return "AquaLens Local AI Engine (Offline Parity v2)";
  return MODEL_LABELS[name] || name;
}

/** Prefer backend-provided mode_label; fall back to mapping the internal code. */
export function humanMode(mode?: string | null, modeLabel?: string | null): string {
  if (modeLabel) return modeLabel;
  if (mode && mode.includes("IMAGE_PLUS")) return "Fused Optical + Chemical Mode";
  if (mode && mode.includes("IMAGE")) return "Optical Inspection Mode";
  return "Chemical Telemetry Mode";
}

const STATUS_LABELS: Record<string, string> = {
  OPEN: "Open",
  ACKNOWLEDGED: "Acknowledged",
  IN_PROGRESS: "In Progress",
  INVESTIGATING: "In Progress",
  RESOLVED: "Resolved",
};

export function humanStatus(status?: string | null): string {
  if (!status) return "Open";
  return STATUS_LABELS[status] || status;
}

/** Friendly dataset descriptor for transparency panels. */
export function friendlyDataset(name?: string | null, nSamples?: number | null): string {
  const base = name && name !== "unknown" ? name : null;
  if (base && /\d[\d,]*\s+samples/i.test(base)) return base;
  const count = nSamples ? `${nSamples.toLocaleString()} samples` : null;
  if (base && /synthetic/i.test(base)) return `Physically-grounded synthetic benchmark${count ? ` (${count})` : ""}`;
  if (base) return count ? `${base} (${count})` : base;
  return "Regional baseline dataset";
}

export function severityLabel(severity?: string | null): string {
  if (!severity) return "Safe";
  return severity.charAt(0) + severity.slice(1).toLowerCase();
}

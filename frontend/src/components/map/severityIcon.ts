import L from "leaflet";

const PIN_COLORS: Record<string, string> = {
  SAFE: "#10B981",
  ADVISORY: "#F59E0B",
  WARNING: "#F97316",
  CRITICAL: "#EF4444",
};

/** Custom inline-SVG teardrop severity pin with a soft pulse ring. */
export function severityIcon(severity: string): L.DivIcon {
  const color = PIN_COLORS[severity] || "#64748B";
  return L.divIcon({
    className: "sev-pin-wrap",
    html: `<div class="sev-pin sev-${severity}">
      <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true">
        <path d="M12 1.8C8.2 1.8 5.1 4.9 5.1 8.7c0 5.1 6.9 12.6 6.9 12.6s6.9-7.5 6.9-12.6c0-3.8-3.1-6.9-6.9-6.9z" fill="${color}" stroke="#ffffff" stroke-width="1.4"/>
        <circle cx="12" cy="8.6" r="2.7" fill="#ffffff"/>
      </svg>
    </div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 26],
  });
}

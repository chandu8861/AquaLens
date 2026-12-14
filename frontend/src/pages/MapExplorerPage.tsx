import "leaflet/dist/leaflet.css";
import { useEffect, useMemo, useState } from "react";
import { MapContainer, Marker, Popup, TileLayer } from "react-leaflet";
import { BadgeCheck, Download, Loader2 } from "lucide-react";
import { apiGet } from "../api/client";
import { useAuthStore } from "../store/authStore";
import { severityIcon as sevIcon } from "../components/map/severityIcon";
import { SeverityBadge } from "../components/ui";
import { formatDateTime } from "../lib/format";
import type { InspectionRecord } from "../types";

const BASEMAPS = {
  street: {
    label: "Street",
    url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  },
  satellite: {
    label: "Satellite",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri — Source: Esri, Maxar, Earthstar Geographics",
  },
  topo: {
    label: "Topographic",
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, <a href="http://viewfinderpanoramas.org">SRTM</a> | style: &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)',
  },
} as const;
type BasemapKey = keyof typeof BASEMAPS;

export function MapExplorerPage({ openRecord }: { openRecord: (id: string) => void }) {
  const role = useAuthStore((s) => s.user?.role);
  const canExport = role === "researcher" || role === "admin";
  const [records, setRecords] = useState<InspectionRecord[]>([]);
  const [severity, setSeverity] = useState("");
  const [waterType, setWaterType] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [selected, setSelected] = useState<InspectionRecord | null>(null);
  const [verify, setVerify] = useState<string>("");
  const [basemap, setBasemap] = useState<BasemapKey>("street");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const qs = new URLSearchParams();
    if (severity) qs.set("severity", severity);
    if (waterType) qs.set("water_type", waterType);
    if (dateFrom) qs.set("date_from", dateFrom);
    if (dateTo) qs.set("date_to", dateTo);
    apiGet<InspectionRecord[]>(`/api/records/map?${qs.toString()}`)
      .then((data) => { setRecords(data); setSelected((s) => s || data[0] || null); })
      .catch(() => setRecords([]))
      .finally(() => setLoading(false));
  }, [severity, waterType, dateFrom, dateTo]);

  const nearby = useMemo(() => {
    if (!selected) return [];
    return records.filter((r) => r.water_type === selected.water_type).slice(0, 8).reverse();
  }, [records, selected]);

  async function checkVerify(id: string) {
    setVerify("verifying…");
    try {
      const res = await apiGet<{ verified: boolean }>(`/api/records/${id}/verify`);
      setVerify(res.verified ? "SHA-256 chain verified ✓" : "TAMPER DETECTED");
    } catch { setVerify("Verification failed"); }
  }

  function exportMapCsv() {
    if (records.length === 0) return;
    const esc = (v: string | number | null | undefined) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [
      "record_id,location_label,source_name,water_type,severity,wri_score,latitude,longitude,created_at,record_hash",
      ...records.map((r) =>
        [
          esc(r.id),
          esc(r.location_label),
          esc(r.source_name ?? ""),
          esc(r.water_type),
          esc(r.severity),
          Math.round(r.fusion_score),
          r.latitude ?? "",
          r.longitude ?? "",
          esc(r.created_at ?? ""),
          esc(r.record_hash ?? ""),
        ].join(","),
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "aqualens-filtered-map-data.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  const points = nearby.map((r) => r.fusion_score);
  const spark = points.length > 1
    ? `M ${points.map((v, i) => `${(i / (points.length - 1)) * 220},${42 - (v / 100) * 38}`).join(" L ")}`
    : "";

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-3xl font-extrabold">Spatial Water Health Map</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Severity-pulsing SVG pins over keyless OpenStreetMap / Esri / OpenTopoMap tiles — switch layers to compare street context, satellite imagery, and terrain.</p>
      </div>

      <div className="card !py-3 px-4 flex flex-nowrap items-center gap-2 overflow-x-auto">
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-500 dark:text-slate-400 shrink-0">Severity
          <select className="input !w-auto !py-1.5" value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">All</option><option>SAFE</option><option>ADVISORY</option><option>WARNING</option><option>CRITICAL</option>
          </select></label>
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-500 dark:text-slate-400 shrink-0">Water type
          <select className="input !w-auto !py-1.5" value={waterType} onChange={(e) => setWaterType(e.target.value)}>
            <option value="">All types</option><option value="drinking">Drinking</option><option value="surface">Surface</option>
            <option value="groundwater">Groundwater</option><option value="municipal">Municipal</option>
          </select></label>
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-500 dark:text-slate-400 shrink-0">From
          <input type="date" className="input !w-auto !py-1.5" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} /></label>
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-500 dark:text-slate-400 shrink-0">To
          <input type="date" className="input !w-auto !py-1.5" value={dateTo} onChange={(e) => setDateTo(e.target.value)} /></label>
        <div className="flex rounded-full bg-slate-100 dark:bg-slate-800 p-1 ml-auto shrink-0" role="group" aria-label="Basemap">
          {(Object.keys(BASEMAPS) as BasemapKey[]).map((k) => (
            <button key={k} onClick={() => setBasemap(k)}
              className={`px-3 py-1.5 rounded-full text-xs font-semibold transition ${basemap === k ? "bg-sky-600 text-white shadow-sm" : "text-slate-600 dark:text-slate-300 hover:bg-white/70 dark:hover:bg-slate-700/60"}`}>
              {BASEMAPS[k].label}
            </button>
          ))}
        </div>
        {canExport && (
          <button type="button" className="btn-ghost !py-1.5 !px-3 text-xs shrink-0" disabled={records.length === 0} onClick={exportMapCsv}>
            <Download size={14} /> Export Filtered Map Data (CSV)
          </button>
        )}
        <button className="btn-ghost !py-1.5 !px-3 text-xs shrink-0" onClick={() => { setSeverity(""); setWaterType(""); setDateFrom(""); setDateTo(""); setBasemap("street"); }}>Reset</button>
      </div>

      {loading && <p className="text-sm text-slate-500 dark:text-slate-400 flex gap-2 items-center"><Loader2 className="animate-spin" size={16} /> Loading geospatial feed…</p>}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 relative h-[calc(100vh-13rem)] min-h-[540px]">
          <MapContainer center={[20.5, 78.5]} zoom={5} scrollWheelZoom className={`h-full w-full shadow ${basemap === "street" ? "dark-tiles" : ""}`}>
            <TileLayer key={basemap} url={BASEMAPS[basemap].url} attribution={BASEMAPS[basemap].attribution} />
            {records.filter((r) => r.latitude !== null && r.longitude !== null).map((r) => (
              <Marker key={r.id} position={[Number(r.latitude), Number(r.longitude)]} icon={sevIcon(r.severity)} eventHandlers={{ click: () => setSelected(r) }}>
                <Popup>
                  <div className="space-y-1 text-xs">
                    <p className="font-bold">{r.location_label || "Unspecified location"}</p>
                    <p>{r.severity} · WRI {Math.round(r.fusion_score)}/100</p>
                    <p className="text-slate-500">{formatDateTime(r.created_at)}</p>
                  </div>
                </Popup>
              </Marker>
            ))}
          </MapContainer>
          <div className="absolute bottom-3 left-3 z-[500] rounded-xl bg-white/90 dark:bg-slate-900/90 backdrop-blur border border-slate-200 dark:border-slate-700 px-3 py-2 shadow text-[11px] space-y-1">
            <p className="font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wide">Water Risk Index</p>
            {(["SAFE", "ADVISORY", "WARNING", "CRITICAL"] as const).map((s) => (
              <p key={s} className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
                <span className={`sev-dot sev-${s}`} style={{ width: 12, height: 12 }} />{s.charAt(0) + s.slice(1).toLowerCase()}
              </p>
            ))}
          </div>
        </div>

        <div className="card-pad space-y-3 h-fit lg:col-span-4 lg:max-h-[calc(100vh-13rem)] lg:overflow-y-auto">
          {selected ? (
            <>
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-bold leading-snug">{selected.location_label || "Unspecified location"}</h3>
                <SeverityBadge severity={selected.severity} />
              </div>
              <p className="text-sm text-slate-500 capitalize">{selected.water_type} &middot; WRI <b className="font-mono">{Math.round(selected.fusion_score)}/100</b></p>
              {(selected.overlay_path || selected.image_path) && (
                <img src={selected.overlay_path || selected.image_path || undefined} alt="Inspection imagery" className="rounded-xl w-full h-36 object-cover border border-slate-200 dark:border-slate-800" />
              )}
              {selected.cv_metrics && typeof selected.cv_metrics === "object" && "forel_ule_index" in selected.cv_metrics && (
                <p className="text-xs"><span className="chip bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25">Forel-Ule {String((selected.cv_metrics as Record<string, unknown>).forel_ule_index)}/21</span></p>
              )}
              <p className="text-xs text-slate-500 dark:text-slate-400">{formatDateTime(selected.created_at)}</p>
              <p className="text-xs text-slate-500 dark:text-slate-400 font-mono break-all">{selected.latitude !== null && selected.latitude !== undefined && selected.longitude !== null && selected.longitude !== undefined ? `${selected.latitude}, ${selected.longitude}` : "Location not tagged"}</p>
              <p className="text-xs font-mono text-slate-500 dark:text-slate-400 break-all">record_hash: {selected.record_hash?.slice(0, 24)}…</p>
              <p className="text-sm">{selected.triage.executive_summary || "No triage summary stored."}</p>
              <div>
                <p className="label">Nearby {selected.water_type} trend (WRI)</p>
                {spark ? (
                  <svg width="100%" height="48" viewBox="0 0 220 48" preserveAspectRatio="none" className="rounded-lg bg-slate-100 dark:bg-slate-800/70">
                    <path d={spark} fill="none" stroke="#0284C7" strokeWidth="2.5" />
                  </svg>
                ) : <p className="text-xs text-slate-500 dark:text-slate-400">Single reading in this category.</p>}
              </div>
              <button className="btn-ghost w-full justify-center" onClick={() => void checkVerify(selected.id)}>
                <BadgeCheck size={16} className="text-emerald-500" /> Verify Ledger Chain
              </button>
              {verify && <p className="text-xs font-mono text-center text-emerald-500">{verify}</p>}
              <button className="btn-primary w-full justify-center" onClick={() => openRecord(selected.id)}>Open full record</button>
            </>
          ) : (
            <p className="text-sm text-slate-500 dark:text-slate-400">Select a marker to inspect its summary. {records.length} geo-tagged records loaded.</p>
          )}
          <p className="text-xs text-slate-500 dark:text-slate-400">{records.length} locations in current filter.</p>
        </div>
      </div>
    </div>
  );
}

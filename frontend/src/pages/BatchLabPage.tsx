import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Braces, Download, FileSpreadsheet, Loader2, UploadCloud } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiUpload } from "../api/client";
import { DataProvenanceButton, DataProvenanceModal } from "../components/DataProvenanceModal";
import { MetricTile, PageHeader, SegmentedControl, SurfaceCard } from "../components/ui/primitives";

type Standard = "WHO" | "BIS" | "EPA" | "CPCB";
type SortKey = "site" | "completeness_pct" | "potability_pct" | "wri_score" | "violation_count" | "status";

interface BatchSite {
  site: string;
  completeness_pct: number;
  potability_pct: number;
  wri_score: number;
  violations: string[];
  violation_count: number;
  status: string;
  severity: string;
  hard_override: boolean;
}

interface BatchResult {
  standard: string;
  sites: BatchSite[];
  summary: {
    sites_analyzed: number;
    mean_completeness_pct: number;
    non_compliant_sites: number;
    hard_rule_overrides: number;
  };
}

interface CompareRow {
  standard: string;
  "Non-Compliant Sites": number;
  "Total Violations": number;
  "Hard-Rule Overrides": number;
}

const COMPARE_STANDARDS: { value: Standard; label: string }[] = [
  { value: "WHO", label: "WHO" },
  { value: "BIS", label: "BIS IS 10500" },
  { value: "EPA", label: "US EPA" },
];

const STANDARD_OPTIONS: { value: Standard; label: string }[] = [
  { value: "WHO", label: "WHO" },
  { value: "BIS", label: "BIS IS 10500" },
  { value: "EPA", label: "US EPA" },
  { value: "CPCB", label: "CPCB" },
];

const SAMPLE_CSV = `site,ph,Turbidity,Solids,Hardness,Chloramines,Sulfate,Conductivity,Organic_carbon,Trihalomethanes,Nitrate,Fluoride,Arsenic,Iron,Dissolved_Oxygen,Chloride,Water_Temp_C
Municipal tap Indiranagar Bengaluru,7.3,0.8,320,145,1.8,95,480,1.2,42,12,0.4,0.002,0.05,6.9,28,27
Apartment sump Koramangala Bengaluru,7.1,1.2,410,180,0.4,120,620,1.5,38,9,0.6,0.001,0.08,7.1,44,26
Borewell Whitefield Bengaluru,7.6,2.0,480,190,0,140,700,0.8,10,15,1.1,0.004,0.12,6.5,61,28
Bellandur Lake inflow Bengaluru,6.1,42,2150,320,0,240,2400,8.5,120,68,0.8,0.03,1.8,2.1,420,30
Bellandur Lake outflow Bengaluru,6.7,18,620,210,0,300,1100,2.4,60,44,0.5,0.012,0.6,4.2,180,29
Varthur Lake outflow Bengaluru,6.6,6,700,230,0,180,1250,2.6,55,44,0.9,0.008,0.4,5.1,210,28
Ulsoor Lake North Pier Bengaluru,7.0,5,690,200,0,160,1150,2.2,48,38,0.7,0.005,0.3,5.4,150,28
Sankey Tank treated supply Bengaluru,7.4,2.1,380,160,1.2,110,540,1.0,35,10,0.5,0.001,0.06,6.8,39,27
Yamuna Wazirabad Intake Delhi,6.9,7,720,260,0.3,210,1380,3.1,95,44,1.0,0.015,0.9,4.8,230,29
Hussain Sagar East Hyderabad,6.8,6,680,240,0,190,1210,2.8,52,31,0.8,0.006,0.35,5.0,275,29
Ennore coastal borewell Chennai,7.7,9,2450,640,0,380,2350,1.6,15,22,1.3,0.010,0.5,6.2,1250,30
Godavari Ghats Nashik,7.2,4,540,175,0,130,860,1.8,30,33,0.6,0.003,0.15,5.8,88,27
Lake Pichola shore Udaipur,7.0,5,690,205,0,150,1080,2.0,44,38,0.7,0.004,0.2,5.2,140,28
Peenya industrial borewell Bengaluru,5.8,3,1380,520,0,260,1900,3.4,70,26,0.9,0.040,1.8,3.9,310,29
Agricultural drain Punjab,7.8,11,890,280,0,220,1520,4.2,65,85,1.2,0.007,0.45,4.6,195,28
School drinking tap Pune,7.2,1.5,350,155,,100,510,1.1,40,11,0.5,0.001,0.04,7.0,32,26
Rural handpump Bihar,7.9,3,760,340,0,175,1240,1.4,,28,1.8,0.020,2.4,5.6,120,28
Coastal well Kochi,7.5,4,1120,290,0,310,1980,2.6,22,19,0.9,0.005,0.3,6.0,640,29
Hill spring Shillong,6.8,1,180,65,0,35,240,0.6,3,4,0.2,0.001,0.02,,14,18
Industrial drain Ludhiana,6.3,24,1750,380,0,420,2260,6.8,110,57,1.1,0.055,1.4,3.2,390,30`;

export function BatchLabPage() {
  const [standard, setStandard] = useState<Standard>("WHO");
  const [csvText, setCsvText] = useState<string | null>(null);
  const [fileName, setFileName] = useState("");
  const [result, setResult] = useState<BatchResult | null>(null);
  const [compare, setCompare] = useState<CompareRow[]>([]);
  const [provOpen, setProvOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("wri_score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  async function runBatch(text: string, std: Standard): Promise<BatchResult> {
    const form = new FormData();
    form.append("file", new Blob([text], { type: "text/csv" }), fileName || "field-sites.csv");
    form.append("standard", std);
    return apiUpload<BatchResult>("/api/inspect/batch", form);
  }

  async function analyze(text: string, std: Standard) {
    setBusy(true);
    setError("");
    try {
      const res = await runBatch(text, std);
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Batch analysis failed");
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  async function analyzeCompare(text: string): Promise<BatchResult[]> {
    const results = await Promise.all(COMPARE_STANDARDS.map((s) => runBatch(text, s.value)));
    setCompare(
      results.map((r, i) => ({
        standard: COMPARE_STANDARDS[i].label,
        "Non-Compliant Sites": r.summary.non_compliant_sites,
        "Total Violations": r.sites.reduce((sum, s) => sum + s.violation_count, 0),
        "Hard-Rule Overrides": r.summary.hard_rule_overrides,
      })),
    );
    return results;
  }

  async function loadAndCompare(text: string) {
    setBusy(true);
    setError("");
    try {
      const results = await analyzeCompare(text);
      const idx = COMPARE_STANDARDS.findIndex((s) => s.value === standard);
      setResult(idx >= 0 ? results[idx] : await runBatch(text, standard));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Batch analysis failed");
      setResult(null);
      setCompare([]);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!csvText) return;
    const timer = window.setTimeout(() => void analyze(csvText, standard), 250);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [standard]);

  function loadText(text: string, name: string) {
    setCsvText(text);
    setFileName(name);
    setCompare([]);
    void loadAndCompare(text);
  }

  async function onFile(file: File | undefined) {
    if (!file) return;
    const text = await file.text();
    loadText(text, file.name);
  }

  function exportCsv() {
    if (!result) return;
    const esc = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
    const lines = [
      "site,completeness_pct,potability_pct,wri_score,violations,status,severity,hard_override",
      ...result.sites.map((s) =>
        [
          esc(s.site),
          s.completeness_pct,
          s.potability_pct,
          s.wri_score,
          esc(s.violations.join("; ")),
          esc(s.status),
          esc(s.severity),
          s.hard_override ? "yes" : "no",
        ].join(","),
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `aqualens-batch-${result.standard.toLowerCase()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function exportJson() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `aqualens-batch-${result.standard.toLowerCase()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const visibleSites = useMemo(() => {
    if (!result) return [];
    const q = filter.trim().toLowerCase();
    const filtered = q
      ? result.sites.filter(
          (s) =>
            s.site.toLowerCase().includes(q) ||
            s.status.toLowerCase().includes(q) ||
            s.violations.join(" ").toLowerCase().includes(q),
        )
      : [...result.sites];
    const factor = sortDir === "asc" ? 1 : -1;
    filtered.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (typeof av === "string" && typeof bv === "string") return av.localeCompare(bv) * factor;
      return (Number(av) - Number(bv)) * factor;
    });
    return filtered;
  }, [result, filter, sortKey, sortDir]);

  function toggleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "site" || key === "status" ? "asc" : "desc");
    }
  }

  const sortIcon = (key: SortKey) =>
    key !== sortKey ? (
      <ArrowUpDown size={12} className="text-slate-300 dark:text-slate-600" />
    ) : sortDir === "asc" ? (
      <ArrowUp size={12} />
    ) : (
      <ArrowDown size={12} />
    );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Batch CSV Field Analyzer"
        subtitle="Score a whole field campaign at once — compliance recalculates instantly when you switch standards."
        actions={
          <>
            <DataProvenanceButton onClick={() => setProvOpen(true)} />
            <SegmentedControl
              options={STANDARD_OPTIONS}
              value={standard}
              onChange={setStandard}
              ariaLabel="Regulatory standard"
            />
          </>
        }
      />

      {error && (
        <p className="text-sm text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 rounded-xl px-4 py-3">
          {error}
        </p>
      )}

      <SurfaceCard title="Dataset" subtitle={fileName ? `Loaded: ${fileName}` : "CSV with a header row — parameter columns such as ph, Turbidity, Solids, Nitrate, Arsenic."}>
        <div className="flex flex-wrap items-center gap-3">
          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              void onFile(e.dataTransfer.files?.[0]);
            }}
            className={`inline-flex items-center gap-2 rounded-xl border-2 border-dashed px-5 py-3 text-sm font-medium cursor-pointer transition-colors ${
              dragging
                ? "border-[#0284C7] bg-sky-500/5 text-[#0369A1]"
                : "border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-sky-500/60"
            }`}
          >
            <UploadCloud size={17} className="text-[#0284C7]" />
            Drag &amp; drop a .csv, or click to browse
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => void onFile(e.target.files?.[0])}
            />
          </label>
          <button
            type="button"
            className="btn-primary !py-2.5"
            disabled={busy}
            onClick={() => loadText(SAMPLE_CSV, "sample-field-dataset-20.csv")}
          >
            <FileSpreadsheet size={16} /> Load Sample Field Dataset (20 Sites)
          </button>
          <button type="button" className="btn-ghost !py-2.5" disabled={!result || busy} onClick={exportCsv}>
            <Download size={16} /> Export Enriched CSV
          </button>
          <button type="button" className="btn-ghost !py-2.5" disabled={!result || busy} onClick={exportJson}>
            <Braces size={16} /> Export Enriched JSON
          </button>
          {busy && (
            <span className="inline-flex items-center gap-2 text-sm text-slate-500">
              <Loader2 size={15} className="animate-spin" /> Analysing under {standard}…
            </span>
          )}
        </div>
      </SurfaceCard>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">
        <MetricTile label="Sites Analyzed" value={result ? result.summary.sites_analyzed : "—"} icon={<FileSpreadsheet size={18} />} />
        <MetricTile
          label="Mean Data Completeness"
          value={result ? `${result.summary.mean_completeness_pct}%` : "—"}
          sub={result ? `under ${result.standard}` : undefined}
        />
        <MetricTile
          label="Non-Compliant Sites"
          value={result ? result.summary.non_compliant_sites : "—"}
          sub={result ? `of ${result.summary.sites_analyzed} sites` : undefined}
        />
        <MetricTile
          label="Hard-Rule Overrides"
          value={result ? result.summary.hard_rule_overrides : "—"}
          sub="critical parameter exceedances"
        />
      </div>

      <SurfaceCard
        title="Multi-Standard Compliance Comparison"
        subtitle="The same sites scored simultaneously under WHO, BIS IS 10500 and US EPA. BIS acceptable limits are stricter (Turbidity 1.0 NTU, Nitrate 45 mg/L), so watch non-compliance climb — standard-sensitive sites flip between columns."
      >
        {compare.length > 0 ? (
          <div className="h-72">
            <ResponsiveContainer width="100%" height={288}>
              <BarChart data={compare} margin={{ top: 8, right: 12, left: -12, bottom: 0 }} barCategoryGap="28%">
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} vertical={false} />
                <XAxis dataKey="standard" fontSize={12} tickLine={false} axisLine={{ stroke: "#E2E8F0" }} />
                <YAxis allowDecimals={false} fontSize={12} tickLine={false} axisLine={false} />
                <Tooltip cursor={{ fill: "rgba(148,163,184,0.12)" }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="Non-Compliant Sites" fill="#F43F5E" radius={[4, 4, 0, 0]} maxBarSize={44} />
                <Bar dataKey="Total Violations" fill="#0284C7" radius={[4, 4, 0, 0]} maxBarSize={44} />
                <Bar dataKey="Hard-Rule Overrides" fill="#F59E0B" radius={[4, 4, 0, 0]} maxBarSize={44} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="py-8 text-center text-sm text-slate-500 dark:text-slate-400">
            Load a dataset to compare WHO, BIS IS 10500 and US EPA compliance side by side.
          </p>
        )}
      </SurfaceCard>

      <SurfaceCard
        title="Site Results"
        subtitle={result ? `${visibleSites.length} of ${result.sites.length} sites · ${result.standard}` : "Load a dataset to see scored sites"}
        actions={
          <input
            className="input !w-56 !py-2"
            placeholder="Filter by site, status, violation…"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            aria-label="Filter sites"
          />
        }
        className="overflow-x-auto"
      >
        {result ? (
          <table className="w-full text-sm min-w-[820px] tabular-nums">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800">
                <th className="py-2 pr-4">
                  <button type="button" onClick={() => toggleSort("site")} className="inline-flex items-center gap-1 hover:text-slate-700 dark:hover:text-slate-200">
                    Site {sortIcon("site")}
                  </button>
                </th>
                <th className="py-2 pr-4 text-right">
                  <button type="button" onClick={() => toggleSort("completeness_pct")} className="inline-flex items-center gap-1 hover:text-slate-700 dark:hover:text-slate-200">
                    Completeness % {sortIcon("completeness_pct")}
                  </button>
                </th>
                <th className="py-2 pr-4 text-right">
                  <button type="button" onClick={() => toggleSort("potability_pct")} className="inline-flex items-center gap-1 hover:text-slate-700 dark:hover:text-slate-200">
                    Potability % {sortIcon("potability_pct")}
                  </button>
                </th>
                <th className="py-2 pr-4 text-right">
                  <button type="button" onClick={() => toggleSort("wri_score")} className="inline-flex items-center gap-1 hover:text-slate-700 dark:hover:text-slate-200">
                    WRI Score {sortIcon("wri_score")}
                  </button>
                </th>
                <th className="py-2 pr-4">
                  <button type="button" onClick={() => toggleSort("violation_count")} className="inline-flex items-center gap-1 hover:text-slate-700 dark:hover:text-slate-200">
                    Violations {sortIcon("violation_count")}
                  </button>
                </th>
                <th className="py-2 text-right">
                  <button type="button" onClick={() => toggleSort("status")} className="inline-flex items-center gap-1 hover:text-slate-700 dark:hover:text-slate-200">
                    Status {sortIcon("status")}
                  </button>
                </th>
              </tr>
            </thead>
            <tbody>
              {visibleSites.map((s, i) => (
                <tr
                  key={`${s.site}-${i}`}
                  className={`border-b border-slate-100 dark:border-slate-800/60 hover:bg-slate-50 dark:hover:bg-white/[0.03] ${
                    i % 2 === 1 ? "bg-slate-50/70 dark:bg-white/[0.015]" : ""
                  }`}
                >
                  <td className="py-3 pr-4 font-medium text-slate-800 dark:text-slate-100">
                    {s.site}
                    {s.hard_override && (
                      <span className="chip bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-500/30 ml-2 !py-0.5">
                        Hard Regulatory Override
                      </span>
                    )}
                  </td>
                  <td className="py-3 pr-4 text-right">{s.completeness_pct}%</td>
                  <td className="py-3 pr-4 text-right">{s.potability_pct}%</td>
                  <td className="py-3 pr-4 text-right font-semibold">{s.wri_score}</td>
                  <td className="py-3 pr-4 text-slate-500 dark:text-slate-400 max-w-[320px]">
                    {s.violations.length ? (
                      <span className="block truncate" title={s.violations.join("; ")}>
                        {s.violations.join("; ")}
                      </span>
                    ) : (
                      <span className="text-emerald-600 dark:text-emerald-400">none</span>
                    )}
                  </td>
                  <td className="py-3 text-right">
                    <span
                      className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold ${
                        s.status === "Compliant"
                          ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400 dark:border-emerald-500/30"
                          : "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-400 dark:border-rose-500/30"
                      }`}
                    >
                      {s.status}
                    </span>
                  </td>
                </tr>
              ))}
              {visibleSites.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-500 dark:text-slate-400">
                    No sites match the current filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        ) : (
          <p className="py-8 text-center text-sm text-slate-500 dark:text-slate-400">
            Drop a field-survey CSV above, or load the sample dataset of 20 sites to score it under {standard}.
          </p>
        )}
      </SurfaceCard>

      <DataProvenanceModal open={provOpen} onClose={() => setProvOpen(false)} />
    </div>
  );
}

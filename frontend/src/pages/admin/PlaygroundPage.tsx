import { useEffect, useRef, useState } from "react";
import { Check, Cloud, Cpu, Eye, FlaskConical, Gauge, Loader2, Play, ShieldCheck, Upload, X } from "lucide-react";
import { apiGet, apiPost, apiUpload } from "../../api/client";
import { PageHeader, SurfaceCard } from "../../components/ui/primitives";
import { ValidationBenchmarkCard } from "../../components/ValidationBenchmarkCard";
import { humanModel } from "../../lib/format";

interface SampleInfo { id: string; label: string; image: string; expected: string[]; expected_severity: string }
interface Stage1 {
  forel_ule_index: number | null; forel_ule_label: string | null;
  algal_area_pct: number | null; algal_bloom_risk: string | null;
  sewage_score: number | null; sewage_effluent_risk: string | null;
  visual_turbidity_score: number | null; estimated_ntu_band: string | null;
  cv_risk_score: number | null; foam_coverage_pct: number | null;
  latency_ms: number;
}
interface Stage2 {
  status: string; predicted_class: string | null; confidence: number | null;
  visual_ml_risk: number | null; backbone: string | null;
  top3: { label: string; probability: number }[]; latency_ms: number; message?: string;
}
interface VlmVerdict {
  visual_category: string; detected_hazards: string[]; visual_severity: string;
  visual_risk_score: number; visual_observation: string;
}
interface Stage3 {
  status: string; label: string; provider: string; model: string;
  latency_ms: number; verdict: VlmVerdict | null; message: string;
}
interface Stage4 {
  engine: string; provider: string; fallback_used: boolean; vision_used: boolean;
  schema_valid: boolean; latency_ms: number;
  wri: number | null; severity: string | null; mode_label: string | null;
  hard_override: boolean; safety_overrides: string[];
  executive_summary: string; precautions: string[];
}
interface Diagnostic {
  mode: string; sample_id: string; sample_label: string; standard: string;
  stage1_cv: Stage1; stage2_visual_ml: Stage2; stage3_cloud_vlm: Stage3; stage4_triage: Stage4;
  total_latency_ms: number;
}
interface BenchmarkRow {
  sample_id: string; label: string; expected_severity: string;
  offline: { wri: number | null; severity: string | null; passed: boolean };
  online: { wri: number | null; severity: string | null; passed: boolean; engine: string };
  parity_match: boolean;
}
interface Benchmark {
  rows: BenchmarkRow[]; total: number;
  offline_passed: number; online_passed: number; parity_count: number;
  offline_pass_rate_pct: number; online_pass_rate_pct: number; parity_rate_pct: number;
}

type Mode = "hybrid" | "offline";

const SEVERITY_PILL: Record<string, string> = {
  SAFE: "bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400",
  ADVISORY: "bg-amber-50 text-amber-700 border border-amber-200 dark:bg-amber-500/15 dark:text-amber-400",
  WARNING: "bg-orange-50 text-orange-700 border border-orange-200 dark:bg-orange-500/15 dark:text-orange-400",
  CRITICAL: "bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400",
};

const OVERRIDE_FIELDS: { key: string; label: string; unit: string; step: string }[] = [
  { key: "Nitrate", label: "Nitrate", unit: "mg/L", step: "0.1" },
  { key: "Arsenic", label: "Arsenic", unit: "mg/L", step: "0.001" },
  { key: "Turbidity", label: "Turbidity", unit: "NTU", step: "0.1" },
  { key: "ph", label: "pH", unit: "", step: "0.1" },
  { key: "Solids", label: "Solids (TDS)", unit: "mg/L", step: "1" },
];

function humanClass(label: string | null | undefined): string {
  if (!label) return "—";
  return label.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function SeverityPill({ severity }: { severity: string | null }) {
  if (!severity) return <span className="text-slate-400 text-xs">—</span>;
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold tracking-wide ${SEVERITY_PILL[severity] || "bg-slate-100 text-slate-600 border border-slate-200"}`}>
      {severity}
    </span>
  );
}

function MetricRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5 border-b border-slate-100 dark:border-white/[0.06] last:border-0">
      <dt className="text-xs text-slate-500 dark:text-slate-400">{label}</dt>
      <dd className="text-sm font-medium tabular-nums text-right text-[#0F172A] dark:text-slate-50">{value}</dd>
    </div>
  );
}

function LatencyChip({ ms }: { ms: number }) {
  return <span className="chip tabular-nums bg-slate-100 dark:bg-white/[0.06] border border-slate-200 dark:border-white/10">{Math.round(ms)} ms</span>;
}

export function PlaygroundPage() {
  const [samples, setSamples] = useState<SampleInfo[]>([]);
  const [mode, setMode] = useState<Mode>("offline");
  const [selectedId, setSelectedId] = useState<string>("algal_bloom");
  const [customFile, setCustomFile] = useState<File | null>(null);
  const [customPreview, setCustomPreview] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [standard, setStandard] = useState("WHO");
  const [result, setResult] = useState<Diagnostic | null>(null);
  const [benchmark, setBenchmark] = useState<Benchmark | null>(null);
  const [running, setRunning] = useState(false);
  const [benchmarking, setBenchmarking] = useState(false);
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    apiGet<{ samples: SampleInfo[] }>("/api/admin/playground/samples")
      .then((d) => setSamples(d.samples))
      .catch(() => undefined);
  }, []);

  function pickSample(id: string) {
    setSelectedId(id);
    setCustomFile(null);
    if (customPreview) { URL.revokeObjectURL(customPreview); setCustomPreview(null); }
  }

  function pickCustom(file: File | undefined) {
    if (!file) return;
    if (customPreview) URL.revokeObjectURL(customPreview);
    setCustomFile(file);
    setCustomPreview(URL.createObjectURL(file));
    setSelectedId("");
  }

  function buildTabularJson(): string {
    const parsed: Record<string, number> = {};
    for (const [key, raw] of Object.entries(overrides)) {
      const value = Number(raw);
      if (raw.trim() !== "" && Number.isFinite(value)) parsed[key] = value;
    }
    return JSON.stringify(parsed);
  }

  async function runDiagnostic() {
    setRunning(true); setError("");
    try {
      const form = new FormData();
      form.append("mode", mode);
      form.append("standard", standard);
      form.append("tabular_json", buildTabularJson());
      if (customFile) form.append("image", customFile);
      else form.append("sample_id", selectedId);
      const data = await apiUpload<Diagnostic>("/api/admin/playground/run", form);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Diagnostic run failed");
    } finally { setRunning(false); }
  }

  async function runBenchmark() {
    setBenchmarking(true); setError(""); setBenchmark(null);
    try {
      const form = new FormData();
      form.append("standard", standard);
      form.append("tabular_json", buildTabularJson());
      const data = await apiUpload<Benchmark>("/api/admin/playground/benchmark", form);
      setBenchmark(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Benchmark failed");
    } finally { setBenchmarking(false); }
  }

  const hybrid = mode === "hybrid";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Pipeline Playground"
        subtitle="Run the full 4-stage AquaLens pipeline live — OpenCV optical, offline Visual ML, cloud VLM, and triage — and benchmark Online vs Offline on the 6-sample kit."
      />
      {error && <p className="text-sm text-rose-600 dark:text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-4 py-2.5">{error}</p>}

      <SurfaceCard title={<span className="flex items-center gap-2"><FlaskConical size={18} className="text-[#0284C7]" /> Diagnostic Controls</span>} subtitle="Pick a sample (or upload your own photo), optionally override chemical readings, then run the pipeline.">
        <div className="space-y-5">
          <div>
            <span className="label">Execution mode</span>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Execution mode">
              <button
                type="button" aria-pressed={hybrid}
                onClick={() => setMode("hybrid")}
                className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium border transition-colors ${hybrid ? "bg-[#0F172A] text-white border-[#0F172A] dark:bg-sky-600 dark:border-sky-600" : "bg-white dark:bg-white/[0.04] text-slate-600 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-slate-300"}`}
              >
                <Cloud size={15} /> Hybrid Online (NVIDIA/OpenRouter + Local)
              </button>
              <button
                type="button" aria-pressed={!hybrid}
                onClick={() => setMode("offline")}
                className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium border transition-colors ${!hybrid ? "bg-[#0F172A] text-white border-[#0F172A] dark:bg-sky-600 dark:border-sky-600" : "bg-white dark:bg-white/[0.04] text-slate-600 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-slate-300"}`}
              >
                <ShieldCheck size={15} /> Strictly Offline Mode (Local AI Only)
              </button>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-2">
              {hybrid
                ? "Hybrid: the configured free cloud VLM inspects the photo (Stage 3) and the Stage-B summary model writes the report — every cloud failure degrades honestly to the local engine."
                : "Strictly Offline: no cloud calls at all. OpenCV + the trained offline Visual ML + the Offline Expert Parity Engine produce the verdict — the same results a citizen gets with zero API keys."}
            </p>
          </div>

          <div>
            <span className="label">Benchmark sample</span>
            <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
              {samples.map((s) => {
                const active = selectedId === s.id;
                return (
                  <button
                    key={s.id} type="button" onClick={() => pickSample(s.id)} aria-pressed={active}
                    className={`text-left rounded-xl overflow-hidden border bg-white dark:bg-white/[0.03] transition-shadow ${active ? "border-sky-500 ring-2 ring-sky-500/40" : "border-slate-200 dark:border-white/10 hover:border-slate-300 dark:hover:border-white/20"}`}
                  >
                    <img src={s.image} alt={s.label} width={240} height={135} loading="lazy" decoding="async" className="w-full aspect-video object-cover" />
                    <span className="block px-2.5 py-2">
                      <span className="block text-xs font-semibold truncate text-[#0F172A] dark:text-slate-50">{s.label}</span>
                      <span className="block text-[11px] text-slate-500 dark:text-slate-400">Expected: {s.expected_severity}</span>
                    </span>
                  </button>
                );
              })}
            </div>
            {samples.length === 0 && <p className="text-xs text-slate-500 dark:text-slate-400">Loading samples…</p>}
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <div>
              <span className="label">Custom photo</span>
              <div
                role="button" tabIndex={0}
                aria-label="Upload a custom water photo"
                onClick={() => fileInputRef.current?.click()}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInputRef.current?.click(); } }}
                onDragEnter={(e) => { e.preventDefault(); setDragging(true); }}
                onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => { e.preventDefault(); setDragging(false); pickCustom(e.dataTransfer.files?.[0]); }}
                className={`rounded-xl border-2 border-dashed px-4 py-4 text-center cursor-pointer transition-colors ${dragging ? "border-sky-500 bg-sky-500/10" : "border-slate-300 dark:border-white/15 hover:border-slate-400"}`}
              >
                {customPreview ? (
                  <img src={customPreview} alt="Custom upload preview" className="mx-auto max-h-28 rounded-lg object-cover" />
                ) : (
                  <Upload size={20} className="mx-auto text-slate-400" />
                )}
                <p className="text-sm font-medium mt-2">{customFile ? customFile.name : "Drop a water photo here, or click to browse"}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400">Overrides the benchmark sample selection for the single diagnostic run.</p>
              </div>
              <input
                ref={fileInputRef} type="file" accept="image/*" className="hidden"
                onChange={(e) => pickCustom(e.target.files?.[0])}
              />
            </div>
            <div>
              <span className="label">Chemical overrides (optional)</span>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {OVERRIDE_FIELDS.map((f) => (
                  <div key={f.key}>
                    <label className="text-[11px] text-slate-500 dark:text-slate-400" htmlFor={`override-${f.key}`}>{f.label}{f.unit ? ` (${f.unit})` : ""}</label>
                    <input
                      id={`override-${f.key}`} type="number" step={f.step} min="0"
                      className="input tabular-nums !py-1.5" placeholder="—"
                      value={overrides[f.key] || ""}
                      onChange={(e) => setOverrides((prev) => ({ ...prev, [f.key]: e.target.value }))}
                    />
                  </div>
                ))}
                <div>
                  <label className="text-[11px] text-slate-500 dark:text-slate-400" htmlFor="playground-standard">Standard</label>
                  <select id="playground-standard" className="input !py-1.5" value={standard} onChange={(e) => setStandard(e.target.value)}>
                    <option>WHO</option><option>BIS</option><option>EPA</option><option>CPCB</option>
                  </select>
                </div>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-2">Leave blank for a pure optical run — the fusion engine then uses visual evidence only (no imputed base-rate dilution).</p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-primary" disabled={running || (!customFile && !selectedId)} onClick={() => void runDiagnostic()}>
              {running ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />} Run Full Pipeline Diagnostic
            </button>
            <button type="button" className="btn-ghost" disabled={benchmarking} onClick={() => void runBenchmark()}>
              {benchmarking ? <Loader2 size={16} className="animate-spin" /> : <Gauge size={16} />} Run All 6 Benchmarks (Compare Online vs. Offline)
            </button>
          </div>
          {benchmarking && <p className="text-xs text-slate-500 dark:text-slate-400">Running 12 diagnostics (6 offline + 6 hybrid)… with live cloud keys this can take a few minutes; without keys the hybrid pass degrades to offline instantly.</p>}
        </div>
      </SurfaceCard>

      {result && (
        <section aria-label="Pipeline diagnostic results" className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold tracking-tight text-[#0F172A] dark:text-slate-50">
              {result.sample_label} · {result.mode === "hybrid" ? "Hybrid Online" : "Strictly Offline"} · {result.standard}
            </h2>
            <LatencyChip ms={result.total_latency_ms} />
            <span className="text-xs text-slate-500 dark:text-slate-400">total wall time</span>
          </div>
          <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4 items-start">
            <SurfaceCard title={<span className="flex items-center gap-2"><Eye size={16} className="text-[#0284C7]" /> 1 · OpenCV Optical</span>} subtitle="Deterministic computer vision">
              <dl>
                <MetricRow label="Forel-Ule Index" value={`${result.stage1_cv.forel_ule_index ?? "—"} / 21${result.stage1_cv.forel_ule_label ? ` · ${result.stage1_cv.forel_ule_label}` : ""}`} />
                <MetricRow label="Algal Coverage" value={`${result.stage1_cv.algal_area_pct ?? "—"}%`} />
                <MetricRow label="Algal Bloom Risk" value={result.stage1_cv.algal_bloom_risk || "—"} />
                <MetricRow label="Sewage / Dark Score" value={`${result.stage1_cv.sewage_score ?? "—"}${result.stage1_cv.sewage_effluent_risk ? ` · ${result.stage1_cv.sewage_effluent_risk}` : ""}`} />
                <MetricRow label="Visual Turbidity" value={`${result.stage1_cv.visual_turbidity_score ?? "—"}${result.stage1_cv.estimated_ntu_band ? ` (${result.stage1_cv.estimated_ntu_band})` : ""}`} />
                <MetricRow label="Foam Coverage" value={`${result.stage1_cv.foam_coverage_pct ?? "—"}%`} />
                <MetricRow label="CV Risk Score" value={result.stage1_cv.cv_risk_score ?? "—"} />
              </dl>
              <div className="mt-2"><LatencyChip ms={result.stage1_cv.latency_ms} /></div>
            </SurfaceCard>

            <SurfaceCard title={<span className="flex items-center gap-2"><Cpu size={16} className="text-[#0284C7]" /> 2 · Offline Visual ML</span>} subtitle="Trained classifier · no network">
              {result.stage2_visual_ml.status === "ok" ? (
                <>
                  <p className="font-semibold text-[#0F172A] dark:text-slate-50">{humanClass(result.stage2_visual_ml.predicted_class)}</p>
                  <dl className="mt-1">
                    <MetricRow label="Confidence" value={result.stage2_visual_ml.confidence != null ? `${Math.round(result.stage2_visual_ml.confidence * 100)}%` : "—"} />
                    <MetricRow label="Visual ML Risk" value={result.stage2_visual_ml.visual_ml_risk ?? "—"} />
                  </dl>
                  <div className="space-y-1.5 mt-2">
                    {result.stage2_visual_ml.top3.map((t) => (
                      <div key={t.label}>
                        <div className="flex justify-between text-[11px] text-slate-500 dark:text-slate-400">
                          <span className="truncate">{humanClass(t.label)}</span>
                          <span className="tabular-nums">{Math.round(t.probability * 100)}%</span>
                        </div>
                        <div className="h-1.5 rounded-full bg-slate-100 dark:bg-white/[0.06]" role="img" aria-label={`${humanClass(t.label)} probability ${Math.round(t.probability * 100)}%`}>
                          <div className="h-full rounded-full bg-[#0284C7]" style={{ width: `${Math.max(2, t.probability * 100)}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <p className="text-sm text-slate-500 dark:text-slate-400">{result.stage2_visual_ml.message || "Visual classifier unavailable on this server."}</p>
              )}
              <div className="mt-2"><LatencyChip ms={result.stage2_visual_ml.latency_ms} /></div>
            </SurfaceCard>

            <SurfaceCard title={<span className="flex items-center gap-2"><Cloud size={16} className="text-[#0284C7]" /> 3 · Cloud VLM</span>} subtitle="NVIDIA / OpenRouter free vision">
              {result.stage3_cloud_vlm.status === "skipped" && (
                <p className="text-sm text-slate-500 dark:text-slate-400"><ShieldCheck size={15} className="inline mr-1 -mt-0.5" />{result.stage3_cloud_vlm.label}</p>
              )}
              {result.stage3_cloud_vlm.status === "ok" && result.stage3_cloud_vlm.verdict && (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="chip bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25">{result.stage3_cloud_vlm.provider}</span>
                    <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400 break-all">{result.stage3_cloud_vlm.model}</span>
                  </div>
                  <div className="flex items-center gap-2 mt-2.5">
                    <SeverityPill severity={result.stage3_cloud_vlm.verdict.visual_severity} />
                    <span className="text-sm tabular-nums font-medium">Risk {result.stage3_cloud_vlm.verdict.visual_risk_score}</span>
                  </div>
                  <p className="text-sm font-medium mt-2 text-[#0F172A] dark:text-slate-50">{result.stage3_cloud_vlm.verdict.visual_category}</p>
                  {result.stage3_cloud_vlm.verdict.detected_hazards.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-1.5">
                      {result.stage3_cloud_vlm.verdict.detected_hazards.map((h) => (
                        <span key={h} className="chip bg-amber-50 text-amber-700 border border-amber-200 dark:bg-amber-500/15 dark:text-amber-400 !normal-case">{h}</span>
                      ))}
                    </div>
                  )}
                  <p className="text-sm text-slate-600 dark:text-slate-300 mt-2">{result.stage3_cloud_vlm.verdict.visual_observation}</p>
                </>
              )}
              {result.stage3_cloud_vlm.status === "unavailable" && (
                <>
                  <p className="text-sm font-medium text-amber-700 dark:text-amber-300">{result.stage3_cloud_vlm.label}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5 break-words">{result.stage3_cloud_vlm.message}</p>
                </>
              )}
              <div className="mt-2"><LatencyChip ms={result.stage3_cloud_vlm.latency_ms} /></div>
            </SurfaceCard>

            <SurfaceCard title={<span className="flex items-center gap-2"><Gauge size={16} className="text-[#0284C7]" /> 4 · Triage &amp; Final WRI</span>} subtitle={result.stage4_triage.mode_label || "Fusion verdict"}>
              <div className="flex items-end gap-2">
                <span className="text-4xl font-bold tracking-[-0.025em] tabular-nums text-[#0F172A] dark:text-slate-50">{result.stage4_triage.wri ?? "—"}</span>
                <SeverityPill severity={result.stage4_triage.severity} />
              </div>
              <dl className="mt-1">
                <MetricRow label="Engine" value={humanModel(result.stage4_triage.engine)} />
                <MetricRow label="Schema" value={result.stage4_triage.schema_valid
                  ? <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400"><Check size={14} /> Schema Valid</span>
                  : <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400"><X size={14} /> Schema Invalid</span>} />
                <MetricRow label="Cloud VLM used" value={result.stage4_triage.vision_used ? "Yes" : "No"} />
                <MetricRow label="Offline fallback" value={result.stage4_triage.fallback_used ? "Yes" : "No"} />
              </dl>
              {result.stage4_triage.safety_overrides.length > 0 && (
                <p className="text-xs font-medium text-rose-600 dark:text-rose-400 mt-2">Hard override: {result.stage4_triage.safety_overrides.join(", ").replace(/_/g, " ")}</p>
              )}
              <div className="mt-2"><LatencyChip ms={result.stage4_triage.latency_ms} /></div>
            </SurfaceCard>
          </div>

          {(result.stage4_triage.executive_summary || result.stage4_triage.precautions.length > 0) && (
            <SurfaceCard title="Citizen Precautions Preview" subtitle="What the triage report tells a citizen, verbatim">
              {result.stage4_triage.executive_summary && (
                <p className="text-sm text-slate-700 dark:text-slate-200">{result.stage4_triage.executive_summary}</p>
              )}
              {result.stage4_triage.precautions.length > 0 && (
                <ul className="mt-3 space-y-1.5">
                  {result.stage4_triage.precautions.slice(0, 4).map((action) => (
                    <li key={action} className="flex gap-2 text-sm text-slate-700 dark:text-slate-200">
                      <Check size={16} className="shrink-0 mt-0.5 text-emerald-600 dark:text-emerald-400" /><span>{action}</span>
                    </li>
                  ))}
                </ul>
              )}
            </SurfaceCard>
          )}
        </section>
      )}

      {benchmark && (
        <SurfaceCard title="Online vs Offline Benchmark — 6 Samples" subtitle="Same photos through Strictly Offline mode and Hybrid Online mode; parity means both severities agree.">
          <div className="grid grid-cols-3 gap-3 mb-4 text-center">
            <div className="rounded-xl border border-slate-200 dark:border-white/[0.08] py-3">
              <p className="text-2xl font-bold tracking-[-0.025em] tabular-nums text-[#0F172A] dark:text-slate-50">{benchmark.offline_pass_rate_pct}%</p>
              <p className="text-xs text-slate-500 dark:text-slate-400">Offline pass rate · {benchmark.offline_passed}/{benchmark.total}</p>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-white/[0.08] py-3">
              <p className="text-2xl font-bold tracking-[-0.025em] tabular-nums text-[#0F172A] dark:text-slate-50">{benchmark.online_pass_rate_pct}%</p>
              <p className="text-xs text-slate-500 dark:text-slate-400">Online pass rate · {benchmark.online_passed}/{benchmark.total}</p>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-white/[0.08] py-3">
              <p className="text-2xl font-bold tracking-[-0.025em] tabular-nums text-[#0F172A] dark:text-slate-50">{benchmark.parity_rate_pct}%</p>
              <p className="text-xs text-slate-500 dark:text-slate-400">Parity match · {benchmark.parity_count}/{benchmark.total}</p>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-white/[0.08]">
                  <th scope="col" className="py-2 pr-3 font-medium">Sample</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Expected Severity</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Offline WRI &amp; Verdict</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Online WRI &amp; Verdict</th>
                  <th scope="col" className="py-2 font-medium">Parity Match</th>
                </tr>
              </thead>
              <tbody>
                {benchmark.rows.map((row) => {
                  const sample = samples.find((s) => s.id === row.sample_id);
                  return (
                    <tr key={row.sample_id} className="border-b border-slate-100 dark:border-white/[0.06] last:border-0 align-top">
                      <td className="py-2.5 pr-3">
                        <span className="flex items-center gap-2.5">
                          {sample && <img src={sample.image} alt="" width={40} height={40} loading="lazy" className="h-10 w-10 rounded-lg object-cover shrink-0" />}
                          <span className="font-medium text-[#0F172A] dark:text-slate-50">{row.label}</span>
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-slate-500 dark:text-slate-400 whitespace-nowrap">{row.expected_severity}</td>
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <span className="tabular-nums font-medium">{row.offline.wri ?? "—"}</span>{" "}
                        <SeverityPill severity={row.offline.severity} />{" "}
                        <span className={row.offline.passed ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"} aria-label={row.offline.passed ? "passed" : "missed expected band"}>
                          {row.offline.passed ? <Check size={14} className="inline" /> : <X size={14} className="inline" />}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <span className="tabular-nums font-medium">{row.online.wri ?? "—"}</span>{" "}
                        <SeverityPill severity={row.online.severity} />{" "}
                        <span className={row.online.passed ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"} aria-label={row.online.passed ? "passed" : "missed expected band"}>
                          {row.online.passed ? <Check size={14} className="inline" /> : <X size={14} className="inline" />}
                        </span>
                        {row.online.engine && <span className="block text-[11px] text-slate-400 truncate max-w-[220px]" title={row.online.engine}>{humanModel(row.online.engine)}</span>}
                      </td>
                      <td className="py-2.5">
                        {row.parity_match
                          ? <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-medium"><Check size={15} /> Match</span>
                          : <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400 font-medium"><X size={15} /> Differ</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-3">
            Total pass rate (offline): <span className="font-semibold tabular-nums">{benchmark.offline_pass_rate_pct}%</span> — the offline stack alone, with no API key and no network.
          </p>
        </SurfaceCard>
      )}

      <ValidationBenchmarkCard />
    </div>
  );
}

import { useEffect, useState } from "react";
import { ArrowRight, KeyRound, Loader2, Play, Swords } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { SeverityBadge } from "../../components/ui";
import { PageHeader, SurfaceCard } from "../../components/ui/primitives";
import type { Page } from "../../types";

interface CatalogModel { id: string; name: string; vision: boolean; structured_outputs: boolean; provider: string; pricing?: { prompt?: string; completion?: string } }
interface ArenaRecord { id: string; location_label: string; severity: string; fusion_score: number; tabular_inputs: Record<string, number> }
interface ArenaResult {
  spec: string; provider: string; model: string; latency_ms: number;
  prompt_tokens: number; completion_tokens: number; schema_valid: boolean; fallback_used: boolean;
  error: string; triage: { severity: string; executive_summary?: string };
}

export function ModelArenaPage({ go }: { go: (p: Page) => void }) {
  const [records, setRecords] = useState<ArenaRecord[]>([]);
  const [recordId, setRecordId] = useState("");
  const [catalog, setCatalog] = useState<CatalogModel[]>([]);
  const [hasLiveKey, setHasLiveKey] = useState<boolean | null>(null);
  const [models, setModels] = useState<string[]>(["", "", ""]);
  const [results, setResults] = useState<ArenaResult[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiGet<ArenaRecord[]>("/api/records?limit=50").then(setRecords).catch(() => undefined);
    apiGet<{ models: CatalogModel[] }>("/api/admin/model-catalog?provider=all").then((d) => setCatalog(d.models)).catch(() => undefined);
    apiGet<{ is_active: boolean }[]>("/api/admin/vault")
      .then((rows) => setHasLiveKey(rows.some((r) => r.is_active)))
      .catch(() => setHasLiveKey(false));
  }, []);

  async function run() {
    setError(""); setResults([]);
    const specs = models.filter(Boolean);
    if (specs.length === 0) {
      setError("Select at least one model to benchmark — or pick the Built-in Regulatory Engine to compare against the offline baseline.");
      return;
    }
    setBusy(true);
    try {
      const rec = records.find((r) => r.id === recordId);
      const base = rec
        ? {
            record_id: rec.id,
            payload_summary: `${rec.location_label}: WRI ${Math.round(rec.fusion_score)}/100 (${rec.severity}); measured ${Object.keys(rec.tabular_inputs || {}).join(", ") || "image only"}`,
            tabular: rec.tabular_inputs || {}, regulatory_standard: "WHO", location_label: rec.location_label,
          }
        : {
            payload_summary: "Bengaluru groundwater: pH 6.2, turbidity 18 NTU, nitrate 62 mg/L",
            tabular: { ph: 6.2, Turbidity: 18, Nitrate: 62, Solids: 900 }, regulatory_standard: "WHO", location_label: "Bengaluru test site",
          };
      const res = await apiPost<{ results: ArenaResult[] }>("/api/admin/arena", { models: specs, ...base });
      setResults(res.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Arena run failed");
    } finally { setBusy(false); }
  }

  const specs = catalog.map((m) => `${m.provider}:${m.id}`);

  return (
    <div className="space-y-6">
      <PageHeader title="Model Arena" subtitle="Same grounded inspection payload, benchmarked side-by-side across providers." />
      {error && <p className="text-sm text-rose-600 dark:text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-4 py-2.5">{error}</p>}

      {hasLiveKey === false && (
        <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-amber-300 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/10 px-4 py-3" role="status">
          <KeyRound size={18} className="text-amber-600 dark:text-amber-400 shrink-0" />
          <p className="text-sm text-amber-800 dark:text-amber-200 flex-1 min-w-[240px]">
            <span className="font-semibold">No live API key configured.</span> Live models will fall back to the built-in
            deterministic regulatory engine — you can still benchmark it below, or add a key for real provider comparisons.
          </p>
          <button type="button" className="btn-primary !py-2 text-xs shrink-0" onClick={() => go("admin-ai")}>
            Configure OpenRouter / NVIDIA Key <ArrowRight size={14} />
          </button>
        </div>
      )}

      <SurfaceCard title={<span className="flex items-center gap-2"><Swords size={18} className="text-[#0284C7]" /> Benchmark Setup</span>}>
        <div className="grid md:grid-cols-[1fr_repeat(3,1fr)] gap-3 items-end">
          <div>
            <label className="label" htmlFor="arena-record">Grounded inspection</label>
            <select id="arena-record" className="input" value={recordId} onChange={(e) => setRecordId(e.target.value)}>
              <option value="">Default test payload (Bengaluru groundwater)</option>
              {records.map((r) => (
                <option key={r.id} value={r.id}>{r.location_label} — {r.severity} · WRI {Math.round(r.fusion_score)}</option>
              ))}
            </select>
          </div>
          {models.map((m, i) => (
            <div key={i}>
              <label className="label" htmlFor={`arena-model-${i}`}>Model {i + 1}</label>
              <select
                id={`arena-model-${i}`}
                className="input font-mono text-xs"
                value={m}
                onChange={(e) => setModels(models.map((x, xi) => (xi === i ? e.target.value : x)))}
              >
                <option value="">Not selected</option>
                <option value="offline:builtin">offline:Built-in Regulatory Engine (Offline)</option>
                {catalog.map((c) => (
                  <option key={`${c.provider}:${c.id}`} value={`${c.provider}:${c.id}`}>{c.provider}:{c.id}</option>
                ))}
              </select>
            </div>
          ))}
        </div>
        <button type="button" className="btn-primary mt-4" disabled={busy || specs.length === 0} onClick={() => void run()}>
          {busy ? <Loader2 className="animate-spin" size={16} /> : <Play size={16} />} Run Side-by-Side Benchmark
        </button>
        {catalog.length === 0 && <p className="text-xs text-slate-500 dark:text-slate-400 mt-2">Loading model catalog… if this persists, the catalog endpoint is offline and selection will be empty.</p>}
      </SurfaceCard>

      {results.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          {results.map((r) => (
            <section key={r.spec} className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs p-5 space-y-2.5 text-sm">
              <div className="flex items-start justify-between gap-2">
                <p className="font-mono font-bold break-all text-[#0F172A] dark:text-slate-50">{r.model}</p>
                <span className="chip bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25 shrink-0">{r.provider}</span>
              </div>
              <dl className="space-y-1.5 tabular-nums">
                <div className="flex justify-between gap-3"><dt className="text-slate-500 dark:text-slate-400">Latency</dt><dd className="font-semibold">{Math.round(r.latency_ms)} ms</dd></div>
                <div className="flex justify-between gap-3"><dt className="text-slate-500 dark:text-slate-400">Token Usage</dt><dd className="font-semibold">{r.prompt_tokens + r.completion_tokens} tok</dd></div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">JSON Schema Validity</dt>
                  <dd className={r.schema_valid ? "font-semibold text-emerald-600 dark:text-emerald-400" : "font-semibold text-rose-500"}>
                    {r.schema_valid ? "Valid ✓" : "Invalid ✗"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 items-center">
                  <dt className="text-slate-500 dark:text-slate-400">Severity Verdict</dt>
                  <dd><SeverityBadge severity={r.triage?.severity || "ADVISORY"} /></dd>
                </div>
                {r.fallback_used && (
                  <div className="flex justify-between gap-3"><dt className="text-slate-500 dark:text-slate-400">Routing</dt><dd className="font-semibold text-amber-600 dark:text-amber-400">Fallback used</dd></div>
                )}
              </dl>
              <p className="text-slate-500 dark:text-slate-400 leading-relaxed line-clamp-5">{r.triage?.executive_summary || "No summary returned."}</p>
              {r.error && <p className="text-xs text-rose-500 break-all">{r.error}</p>}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

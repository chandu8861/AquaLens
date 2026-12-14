import { useCallback, useEffect, useState } from "react";
import { Download, Link2, Loader2, Search, ShieldCheck } from "lucide-react";
import { apiGet } from "../../api/client";
import { PageHeader, StatusBadge, SurfaceCard } from "../../components/ui/primitives";
import { formatDateTime } from "../../lib/format";

interface AuditRow {
  id: number; inspection_id?: string; provider: string; model_id: string; latency_ms: number;
  prompt_tokens: number; completion_tokens: number; estimated_cost_usd: number;
  schema_valid: boolean; fallback_used: boolean; error_message: string; created_at?: string;
}
interface LedgerHealth {
  valid: boolean; checked: number; message: string;
  total_records?: number; genesis_hash?: string; tip_hash?: string | null;
}

function truncateHash(v?: string | null): string {
  if (!v) return "—";
  return v.length > 26 ? `${v.slice(0, 14)}…${v.slice(-8)}` : v;
}

export function AuditLedgerPage() {
  const [audits, setAudits] = useState<AuditRow[]>([]);
  const [q, setQ] = useState("");
  const [ledger, setLedger] = useState<LedgerHealth | null>(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState("");

  const loadAudits = useCallback((query = "") => {
    apiGet<AuditRow[]>(`/api/admin/audit-logs?limit=200&q=${encodeURIComponent(query)}`)
      .then(setAudits).catch((e) => setError(e instanceof Error ? e.message : "Failed to load audit logs"));
  }, []);

  const checkLedger = useCallback(async () => {
    setChecking(true); setError("");
    try { setLedger(await apiGet<LedgerHealth>("/api/admin/ledger-health")); }
    catch (e) { setError(e instanceof Error ? e.message : "Ledger check failed"); }
    finally { setChecking(false); }
  }, []);

  useEffect(() => { loadAudits(); void checkLedger(); }, [loadAudits, checkLedger]);

  function exportAuditCsv() {
    if (audits.length === 0) return;
    const esc = (v: string | number | boolean | undefined) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [
      "id,created_at,provider,model_id,inspection_id,latency_ms,prompt_tokens,completion_tokens,estimated_cost_usd,schema_valid,fallback_used,error_message",
      ...audits.map((a) =>
        [
          a.id, esc(a.created_at ?? ""), esc(a.provider), esc(a.model_id), esc(a.inspection_id ?? ""),
          Math.round(a.latency_ms), a.prompt_tokens, a.completion_tokens, (a.estimated_cost_usd || 0).toFixed(6),
          a.schema_valid ? "yes" : "no", a.fallback_used ? "yes" : "no", esc(a.error_message || ""),
        ].join(","),
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "aqualens-audit-logs.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Audit & Ledger" subtitle="Every model call is logged; every record is SHA-256 hash-chained." />
      {error && <p className="text-sm text-rose-600 dark:text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-4 py-2.5">{error}</p>}

      <SurfaceCard
        title={<span className="flex items-center gap-2"><ShieldCheck size={18} className="text-emerald-500" /> Verify Full SHA-256 Ledger Chain</span>}
        subtitle="Recomputes the full hash chain from genesis and compares each record fingerprint."
        actions={
          <button type="button" className="btn-ghost" disabled={checking} onClick={() => void checkLedger()}>
            {checking ? <Loader2 size={15} className="animate-spin" /> : <Link2 size={15} />} Verify Full SHA-256 Ledger Chain
          </button>
        }
      >
        {ledger ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <span className={`chip border ${ledger.valid ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400" : "bg-rose-50 text-rose-600 border-rose-200 dark:bg-rose-500/15 dark:text-rose-400"}`}>
                {ledger.valid ? "CHAIN INTACT ✓" : "TAMPER DETECTED ✗"}
              </span>
              <p className="text-sm tabular-nums text-slate-500 dark:text-slate-400">{ledger.message}</p>
            </div>
            <dl className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
              <div>
                <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Total records checked</dt>
                <dd className="mt-1 text-lg font-semibold tracking-tight tabular-nums text-[#0F172A] dark:text-slate-50">{ledger.total_records ?? ledger.checked}</dd>
              </div>
              <div>
                <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Live integrity status</dt>
                <dd className={`mt-1 font-semibold ${ledger.valid ? "text-emerald-600 dark:text-emerald-400" : "text-rose-500"}`}>{ledger.valid ? "Intact — all hashes verify" : "Broken — investigate immediately"}</dd>
              </div>
              <div className="min-w-0">
                <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Genesis hash</dt>
                <dd className="mt-1 font-mono text-xs text-slate-600 dark:text-slate-300 truncate" title={ledger.genesis_hash}>{truncateHash(ledger.genesis_hash)}</dd>
              </div>
              <div className="min-w-0">
                <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Latest tip hash</dt>
                <dd className="mt-1 font-mono text-xs text-slate-600 dark:text-slate-300 truncate" title={ledger.tip_hash ?? undefined}>{truncateHash(ledger.tip_hash)}</dd>
              </div>
            </dl>
          </div>
        ) : (
          <p className="text-sm text-slate-500 dark:text-slate-400">{checking ? "Verifying chain…" : "Verification has not run yet."}</p>
        )}
      </SurfaceCard>

      <SurfaceCard
        title="AI Inference Audit Logs"
        subtitle="Provider, model, latency, token usage and schema validity for every routed call."
        actions={
          <div className="flex items-center gap-2">
            <button type="button" className="btn-ghost !py-2 text-xs" disabled={audits.length === 0} onClick={exportAuditCsv}>
              <Download size={14} /> Export Audit Logs (CSV)
            </button>
            <div className="relative">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500 dark:text-slate-400" />
              <input
                className="input !pl-9 !w-56" placeholder="Search model / provider" aria-label="Search audit logs"
                value={q}
                onChange={(e) => { setQ(e.target.value); loadAudits(e.target.value); }}
              />
            </div>
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[860px]">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-white/[0.08]">
                <th className="py-2 pr-3">Model</th><th className="py-2 pr-3">Provider</th><th className="py-2 pr-3">Latency</th>
                <th className="py-2 pr-3">Tokens</th><th className="py-2 pr-3">Est. Cost</th><th className="py-2 pr-3">Schema</th><th className="py-2">When</th>
              </tr>
            </thead>
            <tbody>
              {audits.map((a) => (
                <tr key={a.id} className="border-b border-slate-100 dark:border-white/[0.06]">
                  <td className="py-2.5 pr-3 font-medium break-all">{a.model_id || "—"}</td>
                  <td className="py-2.5 pr-3 text-slate-500 dark:text-slate-400">{a.provider}</td>
                  <td className="py-2.5 pr-3 tabular-nums">{Math.round(a.latency_ms)} ms</td>
                  <td className="py-2.5 pr-3 tabular-nums">{a.prompt_tokens}+{a.completion_tokens}</td>
                  <td className="py-2.5 pr-3 tabular-nums">${(a.estimated_cost_usd || 0).toFixed(4)}</td>
                  <td className="py-2.5 pr-3 whitespace-nowrap">
                    {a.schema_valid
                      ? <span className="text-emerald-600 dark:text-emerald-400 font-semibold">Valid ✓</span>
                      : <span className="text-rose-500 font-semibold">Invalid ✗</span>}
                    {a.fallback_used && <span className="ml-2"><StatusBadge status="WARNING" label="Fallback" /></span>}
                  </td>
                  <td className="py-2.5 text-slate-500 dark:text-slate-400 whitespace-nowrap">{formatDateTime(a.created_at)}</td>
                </tr>
              ))}
              {audits.length === 0 && (
                <tr><td colSpan={7} className="py-5 text-slate-500 dark:text-slate-400">No inference calls recorded — run a scan or arena benchmark.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </SurfaceCard>
    </div>
  );
}

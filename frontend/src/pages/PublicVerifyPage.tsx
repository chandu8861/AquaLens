import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Check, Copy, ShieldAlert, ShieldCheck } from "lucide-react";
import { apiGet } from "../api/client";
import { PublicNav } from "../components/public/PublicNav";
import { SeverityBadge } from "../components/ui";
import { StatusBadge, SurfaceCard } from "../components/ui/primitives";
import { formatDateTime, humanModel, humanStatus } from "../lib/format";

interface VerifyData {
  record_id: string;
  source_name: string;
  location_label: string;
  water_type: string;
  latitude: number | null;
  longitude: number | null;
  timestamp: string | null;
  wri_score: number;
  severity: string;
  forel_ule_index: number | string | null;
  forel_ule_label: string | null;
  regulatory_standard: string | null;
  violations: { label?: string; message?: string; parameter?: string }[];
  model_used: string;
  image_sha256: string | null;
  payload_hash: string;
  previous_hash: string;
  record_hash: string;
  chain_verified: boolean;
  checks: { payload_hash: boolean; record_hash: boolean; previous_hash_linkage: boolean };
  escalated: boolean;
  civic_ticket: { status: string; priority: string; target_authority: string } | null;
}

function truncateHash(value: string | null | undefined): string {
  if (!value) return "—";
  return value.length > 24 ? `${value.slice(0, 14)}…${value.slice(-8)}` : value;
}

function HashRow({ label, value }: { label: string; value: string | null | undefined }) {
  const [copied, setCopied] = useState(false);
  function copy() {
    if (!value) return;
    navigator.clipboard?.writeText(value).catch(() => undefined);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  }
  return (
    <div className="flex items-center gap-3 py-2.5 border-b border-slate-100 dark:border-white/[0.06] last:border-b-0">
      <span className="w-36 shrink-0 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</span>
      <span className="font-mono text-xs text-slate-700 dark:text-slate-200 truncate" title={value ?? undefined}>
        {truncateHash(value)}
      </span>
      <button
        type="button"
        onClick={copy}
        disabled={!value}
        className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-[#0284C7] hover:text-[#0369A1] disabled:opacity-40 shrink-0"
        aria-label={`Copy ${label}`}
      >
        {copied ? <Check size={13} className="text-emerald-500" /> : <Copy size={13} />}
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">{label}</p>
      <div className="mt-1 text-sm text-slate-800 dark:text-slate-100">{children}</div>
    </div>
  );
}

export function PublicVerifyPage({ id }: { id: string }) {
  const [data, setData] = useState<VerifyData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet<VerifyData>(`/api/public/verify/${encodeURIComponent(id)}`)
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Record not found"));
  }, [id]);

  const verified = data?.chain_verified === true;

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-abyss text-slate-950 dark:text-slate-50">
      <PublicNav />
      <main className="max-w-3xl mx-auto px-6 py-10 space-y-6 pb-16">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#0284C7]">Public Record Verification</p>
          <h1 className="text-3xl font-semibold tracking-tight mt-2.5">Is this AquaLens record authentic?</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-2 leading-relaxed">
            Anyone can verify this record — no account needed. We recompute its SHA-256 hashes live against the sealed
            ledger chain.
          </p>
        </div>

        {error && (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="rounded-2xl border border-rose-300 dark:border-rose-500/30 bg-rose-50 dark:bg-rose-500/10 p-6 text-center">
            <ShieldAlert size={26} className="mx-auto text-rose-500" />
            <p className="font-semibold tracking-tight mt-3 text-slate-950 dark:text-slate-50">Integrity Warning · Record Not Found</p>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-1.5">
              No inspection matches this verification link{error ? ` (${error})` : ""}. Check the QR code or link and try again.
            </p>
          </motion.div>
        )}

        {!error && !data && (
          <div className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs p-6 text-sm text-slate-500 dark:text-slate-400">
            Verifying record hashes…
          </div>
        )}

        {data && (
          <>
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: "easeOut" }}
              className={`rounded-2xl border p-6 ${
                verified
                  ? "border-emerald-300 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/10"
                  : "border-rose-300 dark:border-rose-500/30 bg-rose-50 dark:bg-rose-500/10"
              }`}
              role="status"
            >
              <div className="flex flex-wrap items-center gap-3">
                {verified ? (
                  <ShieldCheck size={26} className="text-emerald-600 dark:text-emerald-400 shrink-0" />
                ) : (
                  <ShieldAlert size={26} className="text-rose-500 shrink-0" />
                )}
                <p className={`text-lg font-semibold tracking-tight ${verified ? "text-emerald-800 dark:text-emerald-200" : "text-rose-700 dark:text-rose-200"}`}>
                  {verified ? "Cryptographically Verified · Tamper-Free Record" : "Integrity Warning · Record Modified"}
                </p>
              </div>
              <div className="flex flex-wrap gap-2 mt-4">
                {([
                  ["Payload hash", data.checks.payload_hash],
                  ["Record hash", data.checks.record_hash],
                  ["Previous-hash linkage", data.checks.previous_hash_linkage],
                ] as [string, boolean][]).map(([label, ok]) => (
                  <span
                    key={label}
                    className={`chip border ${ok ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-400/40" : "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-400/40"}`}
                  >
                    {ok ? <Check size={11} /> : <ShieldAlert size={11} />} {label}
                  </span>
                ))}
              </div>
            </motion.div>

            <SurfaceCard title="Inspection Evidence" subtitle={`Record ${data.record_id}`}>
              <div className="grid sm:grid-cols-2 gap-x-8 gap-y-5">
                <Field label="Source">{data.source_name || "Water inspection"}{data.location_label ? <span className="block text-slate-500 dark:text-slate-400">{data.location_label}</span> : null}</Field>
                <Field label="Water Type"><span className="capitalize">{data.water_type}</span></Field>
                <Field label="Coordinates">
                  <span className="tabular-nums">
                    {data.latitude !== null && data.longitude !== null ? `${data.latitude}, ${data.longitude}` : "Not recorded"}
                  </span>
                </Field>
                <Field label="Timestamp">{formatDateTime(data.timestamp)}</Field>
                <Field label="Water Risk Index">
                  <span className="inline-flex items-center gap-2.5">
                    <span className="text-xl font-semibold tracking-tight tabular-nums">{Math.round(Number(data.wri_score))}<span className="text-slate-500 dark:text-slate-400 text-sm font-medium">/100</span></span>
                    <SeverityBadge severity={data.severity} />
                  </span>
                </Field>
                <Field label="Forel-Ule Index">
                  {data.forel_ule_index !== null && data.forel_ule_index !== undefined ? (
                    <span className="tabular-nums">{String(data.forel_ule_index)}/21{data.forel_ule_label ? <span className="text-slate-500 dark:text-slate-400"> · {data.forel_ule_label}</span> : null}</span>
                  ) : "—"}
                </Field>
                <Field label="Regulatory Standard">{data.regulatory_standard ?? "—"}</Field>
                <Field label="Model Used">{humanModel(data.model_used)}</Field>
                <Field label="Civic Escalation">
                  {data.civic_ticket ? (
                    <span className="inline-flex flex-wrap items-center gap-2">
                      <StatusBadge status={data.civic_ticket.status === "RESOLVED" ? "SAFE" : data.civic_ticket.status === "INVESTIGATING" ? "ADVISORY" : "WARNING"} label={humanStatus(data.civic_ticket.status)} />
                      <span className="text-slate-500 dark:text-slate-400">{data.civic_ticket.target_authority} · {data.civic_ticket.priority}</span>
                    </span>
                  ) : (
                    "Not escalated"
                  )}
                </Field>
              </div>

              <div className="mt-6 border-t border-slate-100 dark:border-white/[0.08] pt-4">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Regulatory Violations</p>
                {data.violations.length > 0 ? (
                  <ul className="mt-2 space-y-1.5">
                    {data.violations.map((v, i) => (
                      <li key={i} className="text-sm text-rose-600 dark:text-rose-300">
                        <span className="font-semibold">{v.label || v.parameter || "Violation"}</span>
                        {v.message ? <span className="text-slate-500 dark:text-slate-400"> — {v.message}</span> : null}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-emerald-700 dark:text-emerald-300 mt-1.5">No regulatory violations recorded for this inspection.</p>
                )}
              </div>
            </SurfaceCard>

            <SurfaceCard title="Cryptographic Hashes" subtitle="Truncated for display — copy the full value to verify independently">
              <HashRow label="Payload SHA-256" value={data.payload_hash} />
              <HashRow label="Previous Hash" value={data.previous_hash} />
              <HashRow label="Record SHA-256" value={data.record_hash} />
              <HashRow label="Image SHA-256" value={data.image_sha256} />
            </SurfaceCard>

            <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs p-5">
              <p className="text-sm text-slate-500 dark:text-slate-400 leading-relaxed flex-1 min-w-[240px]">
                Hashes were recomputed live from the sealed record payload. Any edited field — score, severity, or
                evidence — would break verification instantly.
              </p>
              <a href="/" className="btn-primary shrink-0">View Full Platform</a>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

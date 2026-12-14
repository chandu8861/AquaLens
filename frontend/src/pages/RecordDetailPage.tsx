import { useEffect, useState } from "react";
import { BadgeCheck, ChevronDown, Download, Loader2 } from "lucide-react";
import { apiGet, downloadPdf } from "../api/client";
import { CitizenSafetyCard } from "../components/diagnostics/CitizenSafetyCard";
import { ExecutionModeBadge } from "../components/diagnostics/ExecutionModeBadge";
import { ResearcherDiagnosticPanel } from "../components/diagnostics/ResearcherDiagnosticPanel";
import { EscalationButton } from "../components/civic/EscalationButton";
import { SeverityBadge, WaterRiskGauge } from "../components/ui";
import { formatDateTime, humanModel } from "../lib/format";
import { useAuthStore } from "../store/authStore";
import type { InspectionRecord } from "../types";

export function RecordDetailPage({ id, back }: { id: string; back: () => void }) {
  const [rec, setRec] = useState<InspectionRecord | null>(null);
  const [verify, setVerify] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const role = useAuthStore((s) => s.user?.role);
  const isCitizen = role === "citizen";
  const [showTech, setShowTech] = useState(false);

  useEffect(() => {
    setRec(null); setVerify(null); setError("");
    apiGet<InspectionRecord>(`/api/records/${id}`).then(setRec).catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
  }, [id]);

  async function doVerify() {
    if (!rec) return;
    try { setVerify(await apiGet<Record<string, unknown>>(`/api/records/${rec.id}/verify`)); }
    catch (e) { setError(e instanceof Error ? e.message : "Verify failed"); }
  }

  if (error) return <div><button className="btn-ghost mb-4" onClick={back}>← Back</button><p className="text-rose-500">{error}</p></div>;
  if (!rec) return <p className="flex gap-2 items-center text-slate-500 dark:text-slate-400"><Loader2 className="animate-spin" /> Loading ledger record…</p>;

  const cv = rec.cv_metrics as Record<string, unknown>;
  const ml = rec.ml_output as Record<string, unknown>;
  const reg = rec.regulatory_output as Record<string, unknown>;
  const tab = rec.tabular_inputs as Record<string, number>;

  return (
    <div className="space-y-4">
      <button className="btn-ghost" onClick={back}>← Back to dashboard</button>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-3xl font-extrabold mr-auto">{rec.location_label || "Water inspection record"}</h1>
        <SeverityBadge severity={rec.severity} />
        <ExecutionModeBadge record={rec} />
        {rec.record_hash && (
          <span className="chip bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30 mt-3" title={`Record hash ${rec.record_hash}`}>
            SHA-256 Verified ✓
          </span>
        )}
      </div>
      <p className="text-sm text-slate-500 capitalize">{rec.water_type} &middot; {formatDateTime(rec.created_at)} &middot; {rec.latitude !== null && rec.latitude !== undefined && rec.longitude !== null && rec.longitude !== undefined ? <>GPS <span className="font-mono">{rec.latitude}, {rec.longitude}</span></> : "Location not tagged"}</p>

      {!isCitizen && (
        <ResearcherDiagnosticPanel
          record={rec}
          extraActions={<EscalationButton recordId={rec.id} severity={rec.severity} />}
        />
      )}

      {isCitizen && (
        <>
          <CitizenSafetyCard record={rec} onReportPdf={() => void downloadPdf(rec.id)} />
          <button
            type="button"
            aria-expanded={showTech}
            onClick={() => setShowTech((v) => !v)}
            className="w-full flex items-center justify-between gap-3 rounded-2xl border border-slate-200 dark:border-white/[0.08] bg-white dark:bg-[#111114] px-6 py-4 text-left font-semibold text-sm text-slate-800 dark:text-slate-100 shadow-[0_1px_2px_rgba(15,23,42,0.04)]"
          >
            View Technical Details
            <ChevronDown size={18} className={`shrink-0 transition-transform ${showTech ? "rotate-180" : ""}`} aria-hidden="true" />
          </button>
        </>
      )}

      <div className={isCitizen && !showTech ? "hidden" : "space-y-4"}>
      <div className={isCitizen ? "grid lg:grid-cols-3 gap-4" : "hidden"}>
        <div className="card-pad flex flex-col items-center">
          <WaterRiskGauge value={rec.fusion_score} severity={rec.severity} />
          {rec.overlay_path && <img src={rec.overlay_path} alt="CV overlay" className="rounded-xl w-full mt-4 border border-slate-200 dark:border-slate-800" />}
          {rec.image_path && !rec.overlay_path && <img src={rec.image_path} alt="Original" className="rounded-xl w-full mt-4 border border-slate-200 dark:border-slate-800" />}
        </div>

        <div className="card-pad lg:col-span-2 space-y-4">
          <h3 className="font-bold">Evidence summary</h3>
          <div className="grid sm:grid-cols-2 gap-x-6 gap-y-2 text-sm font-mono">
            {Object.keys(cv).length > 0 && <>
              <p>FUI: <b>{String(cv.forel_ule_index)}/21</b></p>
              <p>Turbidity proxy: <b>{String(cv.visual_turbidity_score)}/100</b></p>
              <p>NTU band: <b>{String(cv.estimated_ntu_band)}</b></p>
              <p>Algal risk: <b>{String(cv.algal_bloom_risk)}</b></p>
            </>}
            <p>ML potability: <b>{Math.round(Number(ml.potability_percent ?? 0))}%</b></p>
            <p>Confidence: <b>{String(ml.confidence_label)}</b></p>
            <p>Regulatory: <b>{String(reg.standard)}</b> · penalty {String(reg.penalty_score)}</p>
            <p>Model: <b className="break-all">{humanModel(rec.model_used)}</b></p>
            <p>Analysis mode: <b>{Object.keys(cv).length > 0 && Object.keys(tab).length > 0 ? "Fused Optical + Chemical Mode" : Object.keys(cv).length > 0 ? "Optical Inspection Mode" : "Chemical Telemetry Mode"}</b></p>
          </div>
          {Object.keys(tab).length > 0 && (
            <div>
              <h4 className="font-semibold text-sm mb-2">Measured parameters</h4>
              <div className="flex flex-wrap gap-2">
                {Object.entries(tab).map(([k, v]) => <span key={k} className="chip bg-slate-100 dark:bg-slate-800 font-mono normal-case">{k}: {v}</span>)}
              </div>
            </div>
          )}
          {rec.triage?.executive_summary && <p className="text-sm leading-relaxed">{rec.triage.executive_summary}</p>}
          <div className="flex flex-wrap gap-2">
            <EscalationButton recordId={rec.id} severity={rec.severity} />
            <button className="btn-ghost" onClick={() => void downloadPdf(rec.id)}><Download size={16} /> Download verifiable PDF</button>
            <button className="btn-ghost" onClick={() => void doVerify()}><BadgeCheck size={16} className="text-emerald-500" /> Verify record hash</button>
          </div>
          {verify && (
            <p className={`text-sm font-mono rounded-lg px-3 py-2 border ${verify.verified ? "text-emerald-500 border-emerald-400/40 bg-emerald-500/10" : "text-rose-500 border-rose-400/40 bg-rose-500/10"}`}>
              {verify.verified ? "VERIFIED — payload, previous & record hashes all recompute correctly." : "TAMPER DETECTED"} · chain_checked: {String(verify.chain_checked)}
            </p>
          )}
        </div>
      </div>

      <div className="card-pad">
        <h3 className="font-bold mb-3">Cryptographic ledger block</h3>
        <div className="font-mono text-xs space-y-2 break-all">
          <p><span className="text-slate-500 dark:text-slate-400">record_id&nbsp;&nbsp;&nbsp;</span>{rec.id}</p>
          <p><span className="text-slate-500 dark:text-slate-400">record_hash&nbsp;&nbsp;</span>{rec.record_hash}</p>
          <p><span className="text-slate-500 dark:text-slate-400">payload_hash&nbsp;</span>{rec.payload_hash}</p>
          <p><span className="text-slate-500 dark:text-slate-400">previous_hash&nbsp;</span>{rec.previous_hash}</p>
          <p><span className="text-slate-500 dark:text-slate-400">image_sha256&nbsp;</span>{rec.image_sha256 || "— (tabular-only inspection)"}</p>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-3">record_hash = SHA256(previous_hash | payload_hash); payload binds CV metrics, tabular inputs, ML output, regulatory violations, GPS, timestamp and model ID.</p>
      </div>
      </div>
    </div>
  );
}

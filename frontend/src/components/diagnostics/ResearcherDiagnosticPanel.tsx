import { useEffect, useState, type ReactNode } from "react";
import { BadgeCheck, Check, ChevronsLeftRight, Download, FileJson, Loader2, ShieldCheck, X } from "lucide-react";
import { apiGet, apiPost, downloadPdf } from "../../api/client";
import { humanModel } from "../../lib/format";
import type { InspectionRecord } from "../../types";
import { SurfaceCard } from "../ui/primitives";

type Rec = Record<string, unknown>;

function num(v: unknown): number | null {
  if (v === null || v === undefined || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}
function str(v: unknown): string {
  return v === null || v === undefined ? "—" : String(v);
}
function fmt(v: unknown, digits = 1): string {
  const n = num(v);
  return n === null ? "—" : n.toFixed(digits);
}

const FUI_STOPS: [number, string][] = [[1, "#2b6cb0"], [5, "#4299c8"], [9, "#38b2a3"], [13, "#48bb78"], [17, "#d69e2e"], [21, "#975a16"]];
function fuiHex(fui: number): string {
  for (let i = 0; i < FUI_STOPS.length - 1; i++) {
    const [f0, c0] = FUI_STOPS[i];
    const [f1, c1] = FUI_STOPS[i + 1];
    if (fui >= f0 && fui <= f1) {
      const t = (fui - f0) / (f1 - f0);
      const parse = (h: string) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
      const a = parse(c0);
      const b = parse(c1);
      return `rgb(${a.map((v, idx) => Math.round(v + (b[idx] - v) * t)).join(", ")})`;
    }
  }
  return "#975a16";
}

function CompareSlider({ original, overlay }: { original: string; overlay: string }) {
  const [split, setSplit] = useState(50);
  return (
    <div>
      <div className="relative rounded-xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-black aspect-[4/3] max-h-[420px] select-none touch-none">
        <img src={overlay} alt="OpenCV anomaly and ROI overlay" draggable={false} className="absolute inset-0 h-full w-full object-cover" />
        <img
          src={original}
          alt="Original water photo"
          draggable={false}
          className="absolute inset-0 h-full w-full object-cover"
          style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
        />
        <span className="pointer-events-none absolute top-2.5 left-2.5 chip bg-slate-950/70 text-white border border-white/20">Original Photo</span>
        <span className="pointer-events-none absolute top-2.5 right-2.5 chip bg-slate-950/70 text-white border border-white/20">OpenCV Anomaly &amp; ROI Overlay</span>
        <div className="pointer-events-none absolute inset-y-0" style={{ left: `${split}%` }} aria-hidden="true">
          <div className="absolute inset-y-0 -translate-x-1/2 w-[3px] bg-white shadow-[0_0_10px_rgba(0,0,0,0.55)]" />
          <div className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 grid place-items-center w-9 h-9 rounded-full bg-white text-slate-800 shadow-lg border border-slate-200">
            <ChevronsLeftRight size={17} />
          </div>
        </div>
        <input
          type="range"
          min={0}
          max={100}
          value={split}
          onChange={(e) => setSplit(Number(e.target.value))}
          aria-label="Drag to compare original photo (left) with OpenCV overlay (right)"
          className="absolute inset-0 w-full h-full opacity-0 cursor-ew-resize"
        />
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400 mt-2 text-center">Drag the handle to compare before / after — original on the left, OpenCV anomaly &amp; ROI overlay on the right.</p>
    </div>
  );
}

function FuiScale({ value, label }: { value: number; label?: string }) {
  const clamped = Math.min(21, Math.max(1, Math.round(value)));
  const pct = ((clamped - 0.5) / 21) * 100;
  return (
    <div className="mt-10 px-1">
      <div className="relative">
        <div className="absolute -top-8 -translate-x-1/2" style={{ left: `${pct}%` }}>
          <span className="chip bg-[#0F172A] text-white border border-[#0F172A] dark:bg-white dark:text-slate-900 dark:border-white tabular-nums shadow-sm">FUI {clamped}</span>
        </div>
        <div className="flex h-4 rounded-full overflow-hidden border border-slate-900/10 dark:border-white/10" role="img" aria-label={`Forel-Ule colour scale, detected index ${clamped} of 21`}>
          {Array.from({ length: 21 }, (_, i) => i + 1).map((n) => (
            <span key={n} className="flex-1 h-full" style={{ backgroundColor: fuiHex(n) }} />
          ))}
        </div>
        <div className="absolute top-0 -translate-x-1/2 w-1 h-[22px] -mt-[3px] bg-slate-900 dark:bg-white rounded" style={{ left: `${pct}%` }} aria-hidden="true" />
      </div>
      <div className="flex justify-between text-[10px] text-slate-500 dark:text-slate-400 mt-1.5 tabular-nums">
        <span>1 · Ocean blue</span>
        <span>{label ? `${label} · ` : ""}Detected FUI {clamped}/21</span>
        <span>21 · Humic brown</span>
      </div>
    </div>
  );
}

interface StandardRow {
  standard: string;
  label: string;
  passed: boolean;
  penalty_score: number;
  compliant_count: number;
  evaluated_count: number;
  violations: { parameter: string; label: string; value: number; unit: string; limit: string }[];
}

interface ContributorRow {
  label: string;
  display: string;
  pct: number | null;
}

export function ResearcherDiagnosticPanel({
  record,
  includeVisualEvidence = true,
  extraActions,
}: {
  record: InspectionRecord;
  includeVisualEvidence?: boolean;
  extraActions?: ReactNode;
}) {
  const cv = (record.cv_metrics || {}) as Rec;
  const ml = (record.ml_output || {}) as Rec;
  const reg = (record.regulatory_output || {}) as Rec;
  const tab = record.tabular_inputs || {};
  const fusion = record.fusion;
  const meta = (record.triage_meta || {}) as Rec;
  const visual = (cv.visual_ml || {}) as Rec;
  const visionResult = (meta.vision_result || {}) as Rec;
  const hasVisionResult = Boolean(visionResult.visual_category);

  const [standards, setStandards] = useState<StandardRow[] | null>(null);
  const [stdLoading, setStdLoading] = useState(false);
  const [stdError, setStdError] = useState("");
  const [verifyMsg, setVerifyMsg] = useState("");
  const [verifying, setVerifying] = useState(false);

  const hasChemical = Object.keys(tab).length > 0;
  const providedCount = num(ml.provided_count) ?? Object.keys(tab).length;
  const completenessPct = fusion?.chemical_completeness_pct ?? ((num(ml.data_completeness) ?? 0) * 100);
  const chemicalZero = completenessPct === 0 || providedCount === 0;

  useEffect(() => {
    if (!hasChemical) return;
    let alive = true;
    setStdLoading(true);
    apiPost<{ standards: StandardRow[] }>("/api/inspect/standards-compare", { tabular: tab })
      .then((r) => { if (alive) setStandards(r.standards); })
      .catch(() => { if (alive) setStdError("Multi-standard comparison unavailable — showing active-standard result only."); })
      .finally(() => { if (alive) setStdLoading(false); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [record.id]);

  const mlRisk = fusion?.ml_risk_score
    ?? (num(ml.potability_probability) !== null ? (1 - Number(ml.potability_probability)) * 100
      : num(ml.potability_percent) !== null ? 100 - Number(ml.potability_percent) : null);
  const visualRisk = fusion?.visual_ml_risk_score ?? num(visual.visual_ml_risk);
  const vlmRisk = fusion?.vlm_visual_risk_score ?? num(visionResult.visual_risk_score);
  const regPenalty = num(reg.penalty_score);
  const violations = (reg.violations || []) as Rec[];

  const contributors: ContributorRow[] = [];
  const fui = num(cv.forel_ule_index);
  if (Object.keys(cv).length > 0) {
    const algalPct = num(cv.algal_area_pct);
    if (algalPct !== null) contributors.push({ label: "Algal coverage", display: `${fmt(algalPct)}% · ${str(cv.algal_bloom_risk)}`, pct: Math.min(100, algalPct) });
    const sewage = num(cv.sewage_score);
    if (sewage !== null) contributors.push({ label: "Dark sewage score", display: `${fmt(sewage)}/100 · ${str(cv.sewage_effluent_risk)}`, pct: sewage });
    if (fui !== null) contributors.push({ label: "Forel-Ule Index", display: `${fui}/21 · ${str(cv.forel_ule_label)}`, pct: (fui / 21) * 100 });
    const turb = num(cv.visual_turbidity_score);
    if (turb !== null) contributors.push({ label: "Turbidity proxy", display: `${fmt(turb)}/100 · ${str(cv.estimated_ntu_band)}`, pct: turb });
    if (visual.predicted_class) {
      contributors.push({
        label: "Visual ML class",
        display: `${str(visual.predicted_class)} (${fmt(num(visual.confidence) !== null ? Number(visual.confidence) * 100 : null, 0)}%${visualRisk !== null ? `, risk ${fmt(visualRisk, 0)}` : ""})`,
        pct: visualRisk,
      });
    }
  }
  if (!chemicalZero) {
    if (mlRisk !== null) contributors.push({ label: "Tabular ML risk", display: `${fmt(mlRisk)}/100`, pct: mlRisk });
    if (regPenalty !== null) contributors.push({ label: "Regulatory penalty", display: `${fmt(regPenalty)}/100 · ${violations.length} violation(s)`, pct: regPenalty });
    contributors.push({ label: "Chemical completeness", display: `${fmt(completenessPct, 0)}% (${providedCount} parameter(s))`, pct: completenessPct });
  }

  const probEntries = Object.entries((visual.class_probabilities || {}) as Rec)
    .map(([k, v]) => ({ cls: k, p: Number(v) || 0 }))
    .sort((a, b) => b.p - a.p);

  const weights = fusion?.fusion_weights;
  const provenance: [string, string][] = [
    ["OpenCV Risk", num(cv.cv_risk_score) !== null ? `${fmt(cv.cv_risk_score)}/100` : "—"],
    ["Offline Visual ML Risk", visualRisk !== null ? `${fmt(visualRisk)}/100` : "—"],
    ["Cloud VLM Risk", vlmRisk !== null ? `${fmt(vlmRisk)}/100` : "Offline Parity Mode (no cloud VLM)"],
    ["Tabular ML Risk", mlRisk !== null ? `${fmt(mlRisk)}/100` : "—"],
    ["Optical Risk (fused)", fusion?.optical_risk_score != null ? `${fmt(fusion.optical_risk_score)}/100` : "—"],
    ...(weights ? [["Fusion weights", `optical ${Math.round((weights.optical ?? 0) * 100)}% · chemical ML ${Math.round((weights.chemical_ml ?? 0) * 100)}% · regulatory ${Math.round((weights.regulatory ?? 0) * 100)}%`] as [string, string]] : []),
    ["Vision/VLM agreement", fusion?.agreement_boost ? "Yes — confidence HIGH" : "—"],
    ["Vision Model Used", str(meta.vision_model || visual.backbone || (visual.predicted_class ? "Offline visual classifier (MobileNetV3-Small)" : undefined))],
    ["Summary Model Used", humanModel(record.model_used)],
    ["Total latency", num(meta.latency_ms) !== null ? `${fmt(meta.latency_ms, 0)} ms` : "—"],
    ...(num(visual.latency_ms) !== null ? [["Visual ML latency", `${fmt(visual.latency_ms, 0)} ms`] as [string, string]] : []),
  ];

  async function doVerify() {
    setVerifying(true);
    setVerifyMsg("");
    try {
      const r = await apiGet<Rec>(`/api/records/${record.id}/verify`);
      setVerifyMsg(r.verified
        ? `VERIFIED — payload, previous & record hashes recompute correctly (chain_checked: ${str(r.chain_checked)}).`
        : "TAMPER DETECTED — stored hashes do not recompute.");
    } catch (e) {
      setVerifyMsg(e instanceof Error ? e.message : "Verification failed");
    } finally {
      setVerifying(false);
    }
  }

  function downloadJson() {
    const dossier = {
      record_id: record.id,
      created_at: record.created_at,
      location_label: record.location_label,
      water_type: record.water_type,
      gps: { latitude: record.latitude, longitude: record.longitude },
      severity: record.severity,
      fusion_score: record.fusion_score,
      fusion,
      cv_metrics: record.cv_metrics,
      ml_output: record.ml_output,
      regulatory_output: record.regulatory_output,
      tabular_inputs: record.tabular_inputs,
      triage_meta: record.triage_meta,
      triage: record.triage,
      model_used: record.model_used,
      hashes: {
        payload_hash: record.payload_hash,
        previous_hash: record.previous_hash,
        record_hash: record.record_hash,
        image_sha256: record.image_sha256,
      },
      multi_standard: standards,
      exported_at: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(dossier, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `aqualens-scientific-${record.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      {includeVisualEvidence && (
        <SurfaceCard
          title="Visual Evidence — Before / After"
          subtitle="Draggable split-slider: original photo vs OpenCV ROI/anomaly overlay, with the 21-stop Forel-Ule scale."
        >
          {record.image_path && record.overlay_path ? (
            <CompareSlider original={record.image_path} overlay={record.overlay_path} />
          ) : record.image_path ? (
            <figure>
              <figcaption className="label">Original Photo</figcaption>
              <img src={record.image_path} alt="Original water photo" className="rounded-xl w-full max-h-[420px] object-contain bg-black border border-slate-200 dark:border-slate-800" />
            </figure>
          ) : record.overlay_path ? (
            <figure>
              <figcaption className="label">OpenCV Anomaly &amp; ROI Overlay</figcaption>
              <img src={record.overlay_path} alt="CV anomaly overlay" className="rounded-xl w-full max-h-[420px] object-contain bg-black border border-slate-200 dark:border-slate-800" />
            </figure>
          ) : (
            <p className="text-sm text-slate-500 dark:text-slate-400 py-6 text-center">No image supplied — tabular-only diagnostic.</p>
          )}
          {fui !== null && (
            <div className="max-w-xl mx-auto mt-2">
              <FuiScale value={fui} label={str(cv.forel_ule_label) !== "—" ? str(cv.forel_ule_label) : undefined} />
            </div>
          )}
        </SurfaceCard>
      )}

      <div className="grid lg:grid-cols-2 gap-4 items-start">
        <SurfaceCard
          title="Offline Visual ML Probability"
          subtitle={visual.predicted_class ? `Predicted: ${str(visual.predicted_class)} · confidence ${fmt(num(visual.confidence) !== null ? Number(visual.confidence) * 100 : null, 0)}%` : "6-class calibrated classifier output"}
        >
          {probEntries.length > 0 ? (
            <div className="space-y-2.5">
              {probEntries.map(({ cls, p }) => {
                const isTop = cls === visual.predicted_class;
                return (
                  <div key={cls} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className={isTop ? "font-semibold text-slate-900 dark:text-slate-50" : "text-slate-600 dark:text-slate-300"}>{cls.replace(/_/g, " ")}</span>
                      <span className="tabular-nums text-slate-500 dark:text-slate-400">{(p * 100).toFixed(1)}%</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                      <div className={`h-full rounded-full ${isTop ? "bg-[#0284C7]" : "bg-slate-400 dark:bg-slate-600"}`} style={{ width: `${Math.min(100, p * 100)}%` }} />
                    </div>
                  </div>
                );
              })}
              <p className="font-mono text-[11px] text-slate-500 dark:text-slate-400 pt-1">
                backbone {str(visual.backbone || "mobilenet_v3_small")}{num(visual.latency_ms) !== null ? ` · latency ${fmt(visual.latency_ms, 0)} ms` : ""}
              </p>
            </div>
          ) : (
            <p className="text-sm text-slate-500 dark:text-slate-400 py-4">Visual classifier probabilities unavailable for this record (tabular-only inspection, or classifier artifacts offline).</p>
          )}
        </SurfaceCard>

        <SurfaceCard
          title="Cloud VLM Observation"
          subtitle={hasVisionResult ? `${str(meta.vision_provider)}:${str(meta.vision_model)}` : "Dual-stage online vision (Stage A)"}
        >
          {hasVisionResult ? (
            <div className="space-y-2 text-sm">
              <p><span className="font-semibold">Category:</span> {str(visionResult.visual_category)}</p>
              <p><span className="font-semibold">Severity:</span> {str(visionResult.visual_severity)} · <span className="tabular-nums">risk {fmt(visionResult.visual_risk_score, 0)}/100</span></p>
              {visionResult.visual_observation != null && <p className="text-slate-600 dark:text-slate-300 leading-relaxed">{str(visionResult.visual_observation)}</p>}
              {Array.isArray(visionResult.detected_hazards) && (visionResult.detected_hazards as unknown[]).length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {(visionResult.detected_hazards as unknown[]).map((h) => (
                    <span key={String(h)} className="chip bg-slate-100 dark:bg-slate-800 normal-case">{String(h)}</span>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-4 text-sm text-slate-500 dark:text-slate-400">
              Cloud VLM not used — <span className="font-semibold text-slate-700 dark:text-slate-200">Offline Parity Mode</span>.
              {visual.predicted_class
                ? <> Offline visual classifier: <span className="font-mono">{str(visual.predicted_class)}</span> at {fmt(num(visual.confidence) !== null ? Number(visual.confidence) * 100 : null, 0)}% confidence.</>
                : " No visual classifier output was recorded for this inspection."}
            </div>
          )}
        </SurfaceCard>
      </div>

      <SurfaceCard
        title={chemicalZero ? "Optical & Visual ML Risk Contributors" : "Risk Contributors"}
        subtitle={chemicalZero
          ? "Chemical completeness 0% — optical and visual-ML evidence carries the assessment (no chemical rows to show)."
          : "Visual, tabular-ML, and regulatory contributors behind the fused Water Risk Index."}
      >
        {contributors.length > 0 ? (
          <dl className="grid sm:grid-cols-2 gap-x-8 gap-y-3">
            {contributors.map((row) => (
              <div key={row.label} className="space-y-1">
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <dt className="text-slate-500 dark:text-slate-400">{row.label}</dt>
                  <dd className="font-mono text-xs font-semibold text-right break-words">{row.display}</dd>
                </div>
                {row.pct !== null && (
                  <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden" aria-hidden="true">
                    <div className="h-full rounded-full bg-[#0284C7]" style={{ width: `${Math.max(0, Math.min(100, row.pct))}%` }} />
                  </div>
                )}
              </div>
            ))}
          </dl>
        ) : (
          <p className="text-sm text-slate-500 dark:text-slate-400 py-4">No contributor signals recorded for this inspection.</p>
        )}
      </SurfaceCard>

      {hasChemical && (
        <SurfaceCard
          title="Multi-Standard Regulatory Comparison"
          subtitle="The same chemical readings evaluated simultaneously under WHO, BIS IS 10500:2012, and US EPA."
        >
          {stdLoading && standards === null && (
            <p className="flex items-center gap-2 text-sm text-slate-500 dark:text-slate-400 py-4"><Loader2 size={16} className="animate-spin" /> Evaluating against three standards…</p>
          )}
          {stdError && <p className="text-sm text-amber-600 dark:text-amber-300 py-2">{stdError}</p>}
          {standards && (
            <div className="grid sm:grid-cols-3 gap-3">
              {standards.map((s) => (
                <div key={s.standard} className={`rounded-xl border p-4 ${s.passed ? "border-emerald-500/40 bg-emerald-500/[0.06]" : "border-rose-500/40 bg-rose-500/[0.06]"}`}>
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-semibold text-sm">{s.label}</p>
                    <span className={`chip ${s.passed ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" : "bg-rose-500/15 text-rose-600 dark:text-rose-300"}`}>
                      {s.passed ? <Check size={13} /> : <X size={13} />} {s.passed ? "PASS" : "FAIL"}
                    </span>
                  </div>
                  <p className="font-mono text-[11px] text-slate-500 dark:text-slate-400 mt-2">
                    penalty {fmt(s.penalty_score)} · compliant {s.compliant_count}/{s.evaluated_count}
                  </p>
                  {!s.passed && (
                    <ul className="mt-2 space-y-1">
                      {s.violations.map((v) => (
                        <li key={v.parameter} className="text-xs text-rose-600 dark:text-rose-300 font-mono">
                          {v.label}: {v.value} {v.unit} <span className="text-slate-400">(limit {v.limit})</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
        </SurfaceCard>
      )}

      <SurfaceCard title="AI Provenance &amp; Fusion Breakdown" subtitle="Every stage that produced this score, with risks on the shared 0–100 scale.">
        <dl className="grid sm:grid-cols-2 gap-x-8 gap-y-2.5 text-sm">
          {provenance.map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between gap-3 border-b border-slate-100 dark:border-white/[0.06] pb-2">
              <dt className="text-slate-500 dark:text-slate-400">{k}</dt>
              <dd className="font-mono text-xs font-semibold text-right break-all">{v}</dd>
            </div>
          ))}
        </dl>
      </SurfaceCard>

      <SurfaceCard title="Export Controls" subtitle="Take the full scientific dossier offline, or re-verify the ledger anchor.">
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-primary" onClick={downloadJson}><FileJson size={16} /> Download Scientific JSON</button>
          <button type="button" className="btn-ghost" onClick={() => void downloadPdf(record.id)}><Download size={16} /> Download Verifiable PDF</button>
          <button type="button" className="btn-ghost" onClick={() => void doVerify()} disabled={verifying}>
            {verifying ? <Loader2 size={16} className="animate-spin" /> : <ShieldCheck size={16} className="text-emerald-500" />} Verify SHA-256 Ledger
          </button>
          {extraActions}
        </div>
        {verifyMsg && (
          <p className={`text-sm font-mono rounded-lg px-3 py-2 border mt-3 ${verifyMsg.startsWith("VERIFIED") ? "text-emerald-600 dark:text-emerald-300 border-emerald-400/40 bg-emerald-500/10" : "text-rose-500 border-rose-400/40 bg-rose-500/10"}`}>
            <BadgeCheck size={15} className="inline mr-1 -mt-0.5" aria-hidden="true" />{verifyMsg}
          </p>
        )}
      </SurfaceCard>
    </div>
  );
}

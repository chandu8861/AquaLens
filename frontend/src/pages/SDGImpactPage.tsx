import { useEffect, useState } from "react";
import { Activity, Baby, Droplets, Gauge, Link2, Recycle, ShieldCheck } from "lucide-react";
import { CartesianGrid, ComposedChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiGet } from "../api/client";
import { DataProvenanceButton, DataProvenanceModal } from "../components/DataProvenanceModal";
import { ValidationBenchmarkCard } from "../components/ValidationBenchmarkCard";
import { MetricTile, PageHeader, SurfaceCard } from "../components/ui/primitives";
import { formatDateTime, friendlyDataset } from "../lib/format";
import type { InspectionRecord } from "../types";

interface Stats {
  total_scans: number; active_alerts: number; critical_alerts: number;
  chain_valid: boolean; severity_counts: Record<string, number>;
  ml_metrics: { roc_auc?: number; f1?: number; brier_score?: number; accuracy?: number };
  ml_degradation: Record<string, { roc_auc: number; f1: number; brier_score: number; accuracy: number }>;
  calibration_curve: { predicted: number[]; observed: number[] };
  dataset_source: string; recent: InspectionRecord[];
}

interface VisionMetrics {
  accuracy?: number; macro_f1?: number; backbone?: string; n_samples?: number; n_sources?: number;
  classes?: string[];
  per_class?: Record<string, { precision: number; recall: number; f1: number; support: number }>;
  confusion_matrix?: number[][];
  split_policy?: string; trained_at?: string;
}

interface Diagnostics {
  dataset_name: string; n_samples: number; n_features: number; trained_at: string;
  overall: { roc_auc: number; f1: number; brier_score: number; accuracy: number };
  missingness_resilience: { missing_pct: number; label: string; roc_auc: number; f1: number; brier_score: number; accuracy?: number }[];
  calibration_curve: { bin_mean_predicted: number; fraction_of_positives: number; ideal: number }[];
  vision?: VisionMetrics;
}

export function SDGImpactPage() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [diag, setDiag] = useState<Diagnostics | null>(null);
  const [provOpen, setProvOpen] = useState(false);
  useEffect(() => {
    apiGet<Stats>("/api/public/stats").then(setStats).catch(() => undefined);
    apiGet<Diagnostics>("/api/analytics/model-diagnostics").then(setDiag).catch(() => undefined);
  }, []);

  const resilienceList = diag?.missingness_resilience?.length ? diag.missingness_resilience : null;
  const degradation = resilienceList
    ? [...resilienceList].sort((a, b) => a.missing_pct - b.missing_pct).map((e) => ({
        missing: `${e.missing_pct}%`, roc_auc: e.roc_auc, f1: e.f1, brier_score: e.brier_score,
      }))
    : Object.entries(stats?.ml_degradation || {}).map(([k, v]) => ({
        missing: k.replace("pct_missing", "%"), roc_auc: v.roc_auc, f1: v.f1, brier_score: v.brier_score,
      })).sort((a, b) => parseInt(a.missing, 10) - parseInt(b.missing, 10));

  const calibration = (diag?.calibration_curve?.length ? diag.calibration_curve : (stats?.calibration_curve?.predicted || []).map((p, i) => ({
    bin_mean_predicted: p,
    fraction_of_positives: stats?.calibration_curve?.observed?.[i] ?? p,
    ideal: p,
  }))).map((e) => ({ bin_mean_predicted: e.bin_mean_predicted, fraction_of_positives: e.fraction_of_positives, ideal: e.ideal }));
  const overall = diag?.overall || stats?.ml_metrics;

  const safePct = stats && stats.total_scans > 0 ? Math.round(((stats.severity_counts.SAFE || 0) / stats.total_scans) * 100) : 0;
  const totalScans = stats?.total_scans || 0;
  const flaggedPct = totalScans ? Math.round((((stats?.severity_counts.WARNING || 0) + (stats?.severity_counts.CRITICAL || 0)) / totalScans) * 100) : 0;
  const communityPct = totalScans ? Math.round((((stats?.severity_counts.SAFE || 0) + (stats?.severity_counts.ADVISORY || 0)) / totalScans) * 100) : 0;
  const nonCriticalPct = totalScans ? Math.round(((totalScans - (stats?.critical_alerts || 0)) / totalScans) * 100) : 0;

  const cards = [
    { icon: <Droplets size={26} />, code: "SDG 6.1", title: "Safe drinking water for all", pct: safePct, pctLabel: "SAFE-rated share of verified inspections", body: `${safePct}% of verified inspections rate SAFE on measured parameters; ${stats?.critical_alerts ?? "—"} critical sources flagged for immediate alternate supply.` },
    { icon: <Recycle size={26} />, code: "SDG 6.3", title: "Reduce pollution, eliminate dumping", pct: flaggedPct, pctLabel: "WARNING + CRITICAL share flagged for remediation", body: "Every red-band inspection can be escalated as a QR-verifiable civic ticket to municipal / pollution-control boards with hashed evidence." },
    { icon: <Activity size={26} />, code: "SDG 6.b", title: "Community participation", pct: communityPct, pctLabel: "Community-verified without lab escalation", body: "Citizen scientists contribute geo-tagged scans from any phone camera — no probes, no lab required for first-line triage." },
    { icon: <Baby size={26} />, code: "SDG 3.9", title: "Reduce illness from unsafe water", pct: nonCriticalPct, pctLabel: "Share of sources NOT rated critical", body: "Hard regulatory overrides (arsenic, nitrate, pH extremes) force CRITICAL regardless of how clear the water looks — preventing false reassurance." },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Model & Calibration Lab"
        subtitle="Live metrics mapped to SDG targets, plus full ML transparency: calibration and imputation resilience."
        actions={<DataProvenanceButton onClick={() => setProvOpen(true)} />}
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">
        <MetricTile
          label="Ensemble ROC-AUC"
          value={overall?.roc_auc ?? "…"}
          sub={diag ? friendlyDataset(diag.dataset_name, diag.n_samples) : undefined}
          icon={<Gauge size={18} />}
        />
        <MetricTile label="F1 Score" value={overall?.f1 ?? "…"} sub={overall?.accuracy !== undefined ? `Accuracy ${overall.accuracy}` : undefined} icon={<Activity size={18} />} />
        <MetricTile label="Brier Score" value={overall?.brier_score ?? "…"} sub="lower is better" icon={<ShieldCheck size={18} />} />
        <MetricTile
          label="Ledger Integrity"
          value={stats ? (stats.chain_valid ? "Intact" : "BROKEN") : "…"}
          sub="SHA-256 chain recomputed live"
          icon={<Link2 size={18} />}
        />
      </div>

      <div className="grid lg:grid-cols-2 gap-6 items-start">
        <SurfaceCard title="Imputation Resilience Curve (0%–80% Missing Features)">
          <p className="text-sm text-slate-500 dark:text-slate-400 -mt-2 mb-4">
            Held-out performance as features are randomly masked. Dataset:{" "}
            <span className="font-medium text-slate-700 dark:text-slate-200">
              {friendlyDataset(diag?.dataset_name || stats?.dataset_source, diag?.n_samples)}
            </span>
            {diag?.trained_at ? <> · Trained {formatDateTime(diag.trained_at)}</> : null} — the ensemble degrades
            gracefully because the boosting path learns missing-value directions natively and the second path imputes
            iteratively.
          </p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height={288}>
              <LineChart data={degradation} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} vertical={false} />
                <XAxis dataKey="missing" fontSize={12} tickLine={false} axisLine={{ stroke: "#E2E8F0" }} />
                <YAxis domain={[0, 1]} fontSize={12} tickLine={false} axisLine={false} />
                <Tooltip />
                <Line type="monotone" dataKey="roc_auc" name="ROC-AUC" stroke="#0284C7" strokeWidth={3} dot={{ r: 5 }} />
                <Line type="monotone" dataKey="f1" name="F1" stroke="#10B981" strokeWidth={2.5} dot={{ r: 4 }} />
                <Line type="monotone" dataKey="brier_score" name="Brier (lower=better)" stroke="#F59E0B" strokeWidth={2.5} dot={{ r: 4 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="overflow-x-auto mt-4">
            <table className="w-full text-sm tabular-nums">
              <thead>
                <tr className="text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-4 text-left">Missingness</th>
                  <th className="py-2 pr-4 text-right">ROC-AUC</th>
                  <th className="py-2 pr-4 text-right">F1</th>
                  <th className="py-2 text-right">Brier</th>
                </tr>
              </thead>
              <tbody>
                {degradation.map((d) => (
                  <tr key={d.missing} className="border-t border-slate-200 dark:border-slate-800">
                    <td className="py-2 pr-4">{d.missing}</td>
                    <td className="py-2 pr-4 text-right">{d.roc_auc}</td>
                    <td className="py-2 pr-4 text-right">{d.f1}</td>
                    <td className="py-2 text-right">{d.brier_score}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SurfaceCard>

        <SurfaceCard title="Isotonic Calibration Reliability Diagram">
          <p className="text-sm text-slate-500 dark:text-slate-400 -mt-2 mb-4">
            Held-out reliability diagram: predicted potability probability vs observed potable fraction per bin.
            Points on the dashed ideal diagonal mean stated probabilities can be trusted as true risk likelihoods.
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height={256}>
              <ComposedChart data={calibration} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} vertical={false} />
                <XAxis dataKey="bin_mean_predicted" type="number" domain={[0, 1]} fontSize={12} tickLine={false} axisLine={{ stroke: "#E2E8F0" }} tickFormatter={(v: number) => v.toFixed(1)} />
                <YAxis domain={[0, 1]} fontSize={12} tickLine={false} axisLine={false} />
                <Tooltip formatter={(v: number) => v.toFixed(3)} />
                <Line type="monotone" dataKey="fraction_of_positives" name="Observed fraction" stroke="#0284C7" strokeWidth={3} dot={{ r: 4 }} />
                <Line type="monotone" dataKey="ideal" name="Ideal (perfect calibration)" stroke="#94A3B8" strokeWidth={1.5} strokeDasharray="6 4" dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </SurfaceCard>
      </div>

      {diag?.vision && (diag.vision.accuracy !== undefined) && (
        <SurfaceCard title="Offline Visual Classifier — Honest Held-Out-Source Metrics">
          <p className="text-sm text-slate-500 dark:text-slate-400 -mt-2 mb-4">
            Calibrated visual model (MobileNetV3 embeddings + 18 OpenCV optical features) over physics-augmented
            photos from {diag.vision.n_sources ?? "—"} real source images · {diag.vision.n_samples ?? "—"} samples.
            Metrics are 5-fold <span className="font-medium text-slate-700 dark:text-slate-200">GroupKFold by source image</span> —
            augmented siblings of a validation photo never appear in training, so these numbers are leak-free.
            {diag.vision.trained_at ? <> Trained {formatDateTime(diag.vision.trained_at)}.</> : null}
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-5">
            {[
              ["Validation Accuracy", diag.vision.accuracy],
              ["Macro F1", diag.vision.macro_f1],
              ["Backbone", diag.vision.backbone?.split("/").pop() ?? "MobileNetV3"],
              ["Source Images", diag.vision.n_sources],
            ].map(([label, value]) => (
              <div key={String(label)} className="rounded-xl bg-slate-50 dark:bg-white/[0.03] border border-slate-200 dark:border-white/[0.08] px-4 py-3">
                <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">{label}</p>
                <p className="text-lg font-semibold tabular-nums mt-0.5">{value ?? "—"}</p>
              </div>
            ))}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm tabular-nums">
              <thead>
                <tr className="text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-4 text-left">Visual class</th>
                  <th className="py-2 pr-4 text-right">Precision</th>
                  <th className="py-2 pr-4 text-right">Recall</th>
                  <th className="py-2 pr-4 text-right">F1</th>
                  <th className="py-2 text-right">Support</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(diag.vision.per_class || {}).map(([cls, m]) => (
                  <tr key={cls} className="border-t border-slate-200 dark:border-slate-800">
                    <td className="py-2 pr-4 font-medium">{cls.replace(/_/g, " ")}</td>
                    <td className="py-2 pr-4 text-right">{m.precision}</td>
                    <td className="py-2 pr-4 text-right">{m.recall}</td>
                    <td className="py-2 pr-4 text-right">{m.f1}</td>
                    <td className="py-2 text-right">{m.support}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {diag.vision.confusion_matrix && diag.vision.classes && (
            <div className="overflow-x-auto mt-4">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-2">Confusion matrix (rows = true class, columns = predicted)</p>
              <table className="text-xs tabular-nums">
                <thead>
                  <tr>
                    <th className="pr-2 py-1" aria-label="True class" />
                    {diag.vision.classes.map((c) => (
                      <th key={c} className="px-1.5 py-1 text-slate-500 dark:text-slate-400 font-medium" title={c}>{c.slice(0, 4)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {diag.vision.confusion_matrix.map((row, i) => (
                    <tr key={diag.vision?.classes?.[i] ?? i}>
                      <th className="pr-2 py-1 text-left text-slate-500 dark:text-slate-400 font-medium">{(diag.vision?.classes?.[i] ?? "").slice(0, 4)}</th>
                      {row.map((v, j) => (
                        <td key={j} className={`px-1.5 py-1 text-center rounded ${i === j ? "bg-sky-600/15 font-semibold" : ""}`}>{v}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SurfaceCard>
      )}

      <ValidationBenchmarkCard />

      <div className="grid md:grid-cols-2 gap-6">
        {cards.map((c) => (
          <div key={c.code} className="card-pad flex gap-4">
            <span className="grid place-items-center w-14 h-14 shrink-0 rounded-2xl bg-sky-600/15 text-sky-600">{c.icon}</span>
            <div className="min-w-0">
              <p className="chip bg-sky-600/15 text-sky-700 dark:text-sky-300 mb-1">{c.code}</p>
              <h3 className="font-bold">{c.title}</h3>
              <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">{c.body}</p>
              <div className="mt-3">
                <div className="flex justify-between text-[11px] text-slate-500 dark:text-slate-400 mb-1 tabular-nums">
                  <span>{c.pctLabel}</span>
                  <span className="font-semibold">{c.pct}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                  <div className="h-full rounded-full bg-[#0284C7]" style={{ width: `${c.pct}%` }} />
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>

      <DataProvenanceModal open={provOpen} onClose={() => setProvOpen(false)} />
    </div>
  );
}

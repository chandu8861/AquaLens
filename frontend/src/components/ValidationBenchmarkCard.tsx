import { useEffect, useState } from "react";
import { FlaskConical } from "lucide-react";
import { apiGet } from "../api/client";
import { SurfaceCard } from "./ui/primitives";
import { formatDateTime } from "../lib/format";

interface ValidationBenchmark {
  status: string;
  generated_at: string | null;
  n_samples: number;
  optical_only_accuracy_pct: number | null;
  multimodal_accuracy_pct: number | null;
  critical_hazard_recall_pct: number | null;
  watur_spearman_rho: number | null;
  online_offline_parity_pct: number | null;
  track_c_status: string | null;
  track_c_reason: string | null;
}

function fmtPct(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${v}%`;
}

export function ValidationBenchmarkCard() {
  const [data, setData] = useState<ValidationBenchmark | null>(null);
  useEffect(() => {
    apiGet<ValidationBenchmark>("/api/analytics/validation-benchmark")
      .then(setData)
      .catch(() => undefined);
  }, []);

  const n = data?.n_samples ? data.n_samples : null;
  const tiles: [string, string][] = [
    ["Samples Tested", n !== null ? String(n) : "—"],
    ["Optical-Only Accuracy", fmtPct(data?.optical_only_accuracy_pct)],
    ["Multimodal 50%-Missing Accuracy", fmtPct(data?.multimodal_accuracy_pct)],
    ["Critical Hazard Recall", fmtPct(data?.critical_hazard_recall_pct)],
    ["WaTur NTU Correlation", data?.watur_spearman_rho === null || data?.watur_spearman_rho === undefined ? "—" : String(data.watur_spearman_rho)],
    ["Online/Offline Parity %", fmtPct(data?.online_offline_parity_pct)],
  ];

  return (
    <SurfaceCard
      title={<span className="flex items-center gap-2"><FlaskConical size={18} className="text-[#0284C7]" /> Real-World External Validation (N={n ?? "80–100"})</span>}
      subtitle="Held-out paired image + chemistry samples never used in training (zero-leakage SHA-256 asserted). Track A optical-only · Track B multimodal with 50% missing chemistry · Track C online/offline parity."
    >
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-4">
        {tiles.map(([label, value]) => (
          <div key={label} className="rounded-xl bg-slate-50 dark:bg-white/[0.03] border border-slate-200 dark:border-white/[0.08] px-4 py-3">
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">{label}</p>
            <p className="text-lg font-semibold tabular-nums mt-0.5">{value}</p>
          </div>
        ))}
      </div>
      {data && data.status === "available" ? (
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-3">
          Generated {data.generated_at ? formatDateTime(data.generated_at) : "—"} · Full artifacts: <span className="font-mono">validation_benchmark/validation_report.json</span> and <span className="font-mono">VALIDATION_SUMMARY.md</span>.
          {data.track_c_status !== "ran" && data.track_c_reason ? <> Track C: {data.track_c_reason}</> : null}
        </p>
      ) : (
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-3">
          No report generated yet — run <span className="font-mono">validation_benchmark/run_full_validation.py</span> to populate.
        </p>
      )}
    </SurfaceCard>
  );
}

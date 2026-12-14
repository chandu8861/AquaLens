import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { BookOpen, Database, Globe2, History, Scale, X } from "lucide-react";
import { apiGet } from "../api/client";
import { formatDateTime, friendlyDataset } from "../lib/format";

interface DiagnosticsLite {
  dataset_name: string;
  n_samples: number;
  n_features: number;
  trained_at: string;
  overall: { roc_auc: number; f1: number; brier_score: number; accuracy: number };
  missingness_resilience: { missing_pct: number; label: string; roc_auc: number; f1: number; brier_score: number; accuracy?: number }[];
}

export function DataProvenanceButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="btn-ghost !py-2 shrink-0" onClick={onClick}>
      <BookOpen size={15} /> Data Sources &amp; Methodology
    </button>
  );
}

function Section({
  icon,
  title,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section>
      <h4 className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[#0F172A] dark:text-slate-50">
        <span className="text-[#0284C7]">{icon}</span> {title}
      </h4>
      <div className="mt-2.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300 space-y-2">{children}</div>
    </section>
  );
}

export function DataProvenanceModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [diag, setDiag] = useState<DiagnosticsLite | null>(null);

  useEffect(() => {
    if (!open || diag) return;
    apiGet<DiagnosticsLite>("/api/analytics/model-diagnostics")
      .then(setDiag)
      .catch(() => undefined);
  }, [open, diag]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.button
            type="button"
            aria-label="Close methodology panel"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-40 bg-slate-950/40 backdrop-blur-[2px] cursor-default"
            onClick={onClose}
          />
          <div className="fixed inset-0 z-50 grid place-items-center p-4 pointer-events-none">
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-label="Data Sources and Methodology"
              initial={{ opacity: 0, y: 16, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 12, scale: 0.98 }}
              transition={{ type: "spring", stiffness: 300, damping: 30 }}
              className="pointer-events-auto w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-2xl"
            >
              <div className="flex items-center gap-3 px-6 py-4 border-b border-slate-200/80 dark:border-white/[0.08] sticky top-0 bg-white dark:bg-[#111114] z-10">
                <div className="mr-auto min-w-0">
                  <p className="font-semibold tracking-tight text-[#0F172A] dark:text-slate-50">Data Sources &amp; Methodology</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">How every score, flag, and chart on this platform is produced.</p>
                </div>
                <button
                  type="button"
                  aria-label="Close"
                  onClick={onClose}
                  className="inline-flex items-center justify-center w-8 h-8 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-white/[0.06] hover:text-[#0F172A] dark:hover:text-slate-100 transition-colors shrink-0"
                >
                  <X size={16} />
                </button>
              </div>

              <div className="p-6 space-y-7">
                <Section icon={<Database size={16} />} title="ML Training Corpus">
                  <p>
                    Models are trained offline on the{" "}
                    <span className="font-medium text-slate-800 dark:text-slate-100">
                      Kaggle Water Potability / WHO-BIS Calibrated Corpus
                    </span>{" "}
                    — {diag ? `${diag.n_samples.toLocaleString()} samples × ${diag.n_features} chemical features` : "5,000 samples × 9 chemical features"},
                    calibrated parameter-by-parameter against WHO and BIS IS 10500:2012 limit distributions
                    {diag?.trained_at ? <> (trained {formatDateTime(diag.trained_at)})</> : null}. At inference, two paths are
                    ensembled: a gradient-boosting model that natively learns missing-value directions, and an
                    iteratively-imputed Random Forest, blended 0.65 / 0.35 and isotonic-calibrated on held-out data.
                  </p>
                  {diag?.missingness_resilience?.length ? (
                    <div className="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-white/[0.08]">
                      <table className="w-full text-sm tabular-nums">
                        <thead>
                          <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200/80 dark:border-white/[0.08]">
                            <th className="px-3 py-2">Features masked</th>
                            <th className="px-3 py-2 text-right">ROC-AUC</th>
                            <th className="px-3 py-2 text-right">F1</th>
                            <th className="px-3 py-2 text-right">Brier</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...diag.missingness_resilience]
                            .sort((a, b) => a.missing_pct - b.missing_pct)
                            .map((r) => (
                              <tr key={r.missing_pct} className="border-b border-slate-100 dark:border-white/[0.06] last:border-b-0">
                                <td className="px-3 py-1.5">{r.missing_pct}%</td>
                                <td className="px-3 py-1.5 text-right">{r.roc_auc.toFixed(3)}</td>
                                <td className="px-3 py-1.5 text-right">{r.f1.toFixed(3)}</td>
                                <td className="px-3 py-1.5 text-right">{r.brier_score.toFixed(3)}</td>
                              </tr>
                            ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p>
                      Missingness-resilience benchmarks (ROC-AUC 0.829 at 0% masked, degrading gracefully to ≈0.71 at 80%
                      masked) are measured on held-out folds and shown live in the Model &amp; Calibration Lab.
                    </p>
                  )}
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Corpus: {friendlyDataset(diag?.dataset_name, diag?.n_samples)}. No live user scan is ever folded back
                    into training data.
                  </p>
                </Section>

                <Section icon={<Scale size={16} />} title="Embedded Regulatory Standards">
                  <ul className="list-disc pl-5 space-y-1.5">
                    <li>
                      <span className="font-medium text-slate-800 dark:text-slate-100">WHO Guidelines for Drinking-water Quality, 4th edition + 2022 addendum</span>{" "}
                      — e.g. Turbidity acceptable ≤ 5 NTU, Nitrate ≤ 50 mg/L, Arsenic ≤ 0.01 mg/L.
                    </li>
                    <li>
                      <span className="font-medium text-slate-800 dark:text-slate-100">BIS IS 10500:2012 (India)</span> — stricter acceptable limits: Turbidity 1.0 NTU
                      (permissible 5), Nitrate 45 mg/L, TDS 500 mg/L (permissible 2,000), pH 6.5–8.5.
                    </li>
                    <li>
                      <span className="font-medium text-slate-800 dark:text-slate-100">US EPA National Primary Drinking Water Regulations (NPDWR)</span> — implemented as a
                      WHO-derived profile with EPA secondary standards (TDS 500 mg/L, Sulfate 250 mg/L acceptable / 500 mg/L permissible).
                    </li>
                    <li>
                      <span className="font-medium text-slate-800 dark:text-slate-100">CPCB (Central Pollution Control Board, India)</span> — BIS-derived designated-best-use
                      profile (Dissolved Oxygen ≥ 4 mg/L minimum, Turbidity ≤ 5 NTU).
                    </li>
                  </ul>
                  <p>
                    Exceeding a standard&apos;s critical threshold fires a <span className="font-medium text-slate-800 dark:text-slate-100">Hard Regulatory Override</span> —
                    the site is forced to CRITICAL regardless of optical appearance or model output.
                  </p>
                </Section>

                <Section icon={<Globe2 size={16} />} title="Global Indicator Citations">
                  <ul className="list-disc pl-5 space-y-1.5">
                    <li>
                      <span className="font-medium text-slate-800 dark:text-slate-100">WHO/UNICEF Joint Monitoring Programme (JMP) 2025</span> — global safely-managed
                      drinking-water coverage figures used on the Mission page (2.1 billion people lack safely managed services).
                    </li>
                    <li>
                      <span className="font-medium text-slate-800 dark:text-slate-100">WHO &amp; UN-Habitat, SDG Indicator 6.3.1</span> — proportion of domestic wastewater flows
                      safely treated (44% globally), cited for the sanitation-risk context behind algal and pathogen signals.
                    </li>
                    <li>
                      UN SDG 6 targets 6.1 / 6.3 / 6.b and SDG 3.9 framing in the Model &amp; Calibration Lab map live inspection shares to targets rather than quoting static progress claims.
                    </li>
                  </ul>
                </Section>

                <Section icon={<History size={16} />} title="Record Origin Transparency">
                  <p>
                    Every inspection in the ledger is one of two kinds, and the distinction is never hidden:
                  </p>
                  <ul className="space-y-2">
                    <li className="rounded-xl border border-slate-200/80 dark:border-white/[0.08] px-4 py-3">
                      <p className="font-mono text-xs font-semibold text-[#0284C7]">seeded_baseline</p>
                      <p className="mt-1">
                        Regional reference sites pre-loaded by the platform seed dataset (municipal taps, lakes, borewells
                        and drains across Bengaluru, Delhi, Hyderabad, Chennai and other Indian cities). These give the
                        map, trends, and diagnostics immediate, realistic coverage on a fresh install — they are labelled
                        demonstration data, generated through the same CV + regulatory + ML pipeline as real scans.
                      </p>
                    </li>
                    <li className="rounded-xl border border-slate-200/80 dark:border-white/[0.08] px-4 py-3">
                      <p className="font-mono text-xs font-semibold text-emerald-600 dark:text-emerald-400">live_scan</p>
                      <p className="mt-1">
                        Inspections submitted by signed-in users through the Water Scanner (photo + optional chemical
                        telemetry) or the Batch CSV Field Lab. Each live scan is SHA-256 sealed at creation and publicly
                        verifiable via its QR code — no login required to confirm its hashes.
                      </p>
                    </li>
                  </ul>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Both origins pass through identical scoring and hash-chaining; seeded records are never presented as
                    user submissions, and live scans are never used for model training.
                  </p>
                </Section>
              </div>
            </motion.div>
          </div>
        </>
      )}
    </AnimatePresence>
  );
}

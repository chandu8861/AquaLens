import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { apiPost } from "../api/client";
import { WaterRiskGauge } from "../components/analytics/WaterRiskGauge";
import { Meter, SeverityBadge } from "../components/ui";
import { PARAM_FIELDS } from "../types";

interface SimResult {
  tabular_norm: Record<string, number>;
  regulatory: { standard: string; penalty_score: number; violations: { label: string; message: string }[]; critical_overrides: { label: string; message: string }[]; per_parameter: { label: string; value: number; unit: string; status: string }[] };
  ml: { potability_percent: number; confidence_interval_low: number; confidence_interval_high: number; confidence_label: string; data_completeness: number; provided_count: number; feature_attributions: { parameter: string; value: number | null; risk_contribution: number }[] };
  fusion: { water_risk_index: number; severity: string; mode: string; mode_label?: string; warnings: string[] };
}

const DEFAULTS: Record<string, number> = {
  ph: 7.2, Turbidity: 2, Solids: 350, Hardness: 150, Chloramines: 1.5, Sulfate: 150,
  Conductivity: 350, Organic_carbon: 2, Trihalomethanes: 40, Nitrate: 20, Fluoride: 0.7,
  Arsenic: 0.005, Iron: 0.1, Dissolved_Oxygen: 7, Chloride: 120, Water_Temp_C: 26,
};

const GROUPS: { title: string; keys: string[] }[] = [
  { title: "Core Physical", keys: ["ph", "Turbidity", "Water_Temp_C", "Dissolved_Oxygen"] },
  { title: "Minerals & Salinity", keys: ["Solids", "Hardness", "Conductivity", "Sulfate", "Chloride"] },
  { title: "Disinfection & Organics", keys: ["Chloramines", "Organic_carbon", "Trihalomethanes"] },
  { title: "Toxicants & Heavy Metals", keys: ["Arsenic", "Nitrate", "Fluoride", "Iron"] },
];

/** WHO/BIS reference thresholds for inline hints + over-limit highlighting: [acceptable, critical]. */
const LIMITS: Record<string, [number, number]> = {
  Turbidity: [5, 25], Solids: [500, 2000], Hardness: [200, 600], Chloramines: [3, 4],
  Sulfate: [200, 600], Conductivity: [400, 2500], Organic_carbon: [2, 10], Trihalomethanes: [80, 150],
  Nitrate: [45, 50], Fluoride: [1.0, 1.5], Chloride: [250, 1000], Iron: [0.3, 1.0], Arsenic: [0.01, 0.05],
};

const PRESETS: { name: string; values: Record<string, number> }[] = [
  { name: "WHO Safe Tap", values: { ...DEFAULTS } },
  { name: "Agricultural Runoff", values: { ...DEFAULTS, ph: 7.4, Turbidity: 14, Solids: 720, Nitrate: 85, Organic_carbon: 3.5, Dissolved_Oxygen: 5.4 } },
  { name: "Industrial Heavy Metal Spill", values: { ...DEFAULTS, ph: 5.8, Turbidity: 22, Solids: 1500, Arsenic: 0.06, Iron: 1.6, Conductivity: 1800, Nitrate: 38 } },
];

export function SimulatorPage() {
  const [standard, setStandard] = useState("WHO");
  const [group, setGroup] = useState(GROUPS[0].title);
  const [values, setValues] = useState<Record<string, number>>({ ...DEFAULTS });
  const [result, setResult] = useState<SimResult | null>(null);
  const [error, setError] = useState("");
  const timer = useRef<number | null>(null);

  useEffect(() => {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      apiPost<SimResult>("/api/inspect/simulate", { tabular: values, regulatory_standard: standard })
        .then(setResult)
        .catch((e) => setError(e instanceof Error ? e.message : "Simulation failed"));
    }, 350);
    return () => { if (timer.current) window.clearTimeout(timer.current); };
  }, [values, standard]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="text-3xl font-extrabold">What-If Parameter Simulator</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Drag sliders — ML potability, regulatory violations and the Water Risk Index update live as you drag.</p>
        </div>
        <div><label className="label">Standard</label>
          <select className="input" value={standard} onChange={(e) => setStandard(e.target.value)}>
            <option value="WHO">WHO</option><option value="BIS">BIS IS 10500</option><option value="EPA">US EPA</option><option value="CPCB">CPCB</option>
          </select></div>
      </div>

      {error && <p className="text-sm text-rose-500">{error}</p>}

      <div className="grid lg:grid-cols-3 gap-4 items-start">
        <div className="card-pad lg:col-span-2">
          <div className="flex flex-wrap gap-2 mb-4">
            {PRESETS.map((p) => (
              <button key={p.name} className="btn-ghost !py-1.5 text-xs" onClick={() => setValues({ ...p.values })}>{p.name}</button>
            ))}
          </div>
          <div className="flex flex-wrap gap-1 rounded-full bg-slate-100 dark:bg-slate-800/70 p-1 w-fit max-w-full overflow-x-auto mb-5" role="tablist" aria-label="Parameter groups">
            {GROUPS.map((g) => (
              <button key={g.title} role="tab" aria-selected={group === g.title} onClick={() => setGroup(g.title)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap transition ${group === g.title ? "bg-white dark:bg-slate-900 shadow-sm text-sky-700 dark:text-sky-300" : "text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"}`}>
                {g.title}
              </button>
            ))}
          </div>
          <div className="grid sm:grid-cols-2 gap-x-6 gap-y-4">
            {PARAM_FIELDS.filter((f) => GROUPS.find((g) => g.title === group)?.keys.includes(f.key)).map((f) => {
              const limits = LIMITS[f.key];
              const v = Number(values[f.key]);
              const overCritical = limits ? v > limits[1] : f.key === "ph" ? (v < 5.5 || v > 9.5) : false;
              const overAcceptable = limits ? v > limits[0] : f.key === "ph" ? (v < 6.5 || v > 8.5) : false;
              const valueClass = overCritical ? "text-rose-600 dark:text-rose-400" : overAcceptable ? "text-amber-600 dark:text-amber-400" : "";
              return (
                <div key={f.key}>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="font-medium">{f.label} <span className="text-slate-500 dark:text-slate-400 text-xs">{f.unit}</span>
                      {f.key === "ph" ? (
                        <span className="chip bg-slate-100 dark:bg-white/[0.06] text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-white/[0.08] ml-2 !py-0.5">WHO 6.5–8.5</span>
                      ) : limits ? (
                        <span className="chip bg-slate-100 dark:bg-white/[0.06] text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-white/[0.08] ml-2 !py-0.5">{standard} ≤ {limits[0]} {f.unit}</span>
                      ) : null}
                    </span>
                    <span className={`font-mono font-bold ${valueClass}`}>{values[f.key]}</span>
                  </div>
                  <input type="range" className="w-full sim-range" min={f.min} max={f.max} step={f.step}
                    value={values[f.key]} onChange={(e) => setValues({ ...values, [f.key]: Number(e.target.value) })} />
                  <p className={`text-[11px] mt-0.5 ${overCritical ? "text-rose-500" : overAcceptable ? "text-amber-500" : "text-slate-500 dark:text-slate-400"}`}>
                    {f.key === "ph" ? "WHO acceptable: 6.5–8.5"
                      : limits ? `${standard} acceptable ≤ ${limits[0]} · critical > ${limits[1]}`
                      : values[f.key] !== undefined ? "Reference parameter" : ""}
                    {overCritical ? " — critical exceedance" : overAcceptable ? " — above acceptable limit" : ""}
                  </p>
                </div>
              );
            })}
          </div>
        </div>

        <div className="space-y-4 lg:sticky lg:top-20">
          <div className="card-pad flex flex-col items-center">
            {result ? <WaterRiskGauge value={result.fusion.water_risk_index} severity={result.fusion.severity} /> : <p className="text-slate-500 dark:text-slate-400 text-sm py-10">Computing…</p>}
            {result && (
              <span className="chip bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25 mt-3">
                Chemical Telemetry Simulation
              </span>
            )}
          </div>
          {result && (
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="card-pad space-y-3">
              <Meter value={result.ml.potability_percent} label="ML potability probability" color="#10B981" />
              <p className="text-xs font-mono text-slate-500 dark:text-slate-400">95% CI [{result.ml.confidence_interval_low}–{result.ml.confidence_interval_high}] · {result.ml.confidence_label} · {result.ml.provided_count} params</p>
              {result.fusion.warnings.map((w) => <p key={w} className="text-xs text-amber-600 dark:text-amber-300 bg-amber-500/10 border border-amber-400/30 rounded-lg px-3 py-2">{w}</p>)}
              <div>
                <p className="label">Violations ({result.regulatory.violations.length})</p>
                {result.regulatory.violations.length === 0 ? <p className="text-sm text-emerald-500">Compliant on all measured parameters under {result.regulatory.standard}.</p>
                  : result.regulatory.violations.map((v) => <p key={v.label} className="text-sm text-rose-500">• {v.message}</p>)}
              </div>
              <div>
                <p className="label">Top risk contributors</p>
                {[...result.ml.feature_attributions]
                  .filter((a) => a.risk_contribution !== 0)
                  .sort((a, b) => Math.abs(b.risk_contribution) - Math.abs(a.risk_contribution)).slice(0, 5).map((a) => {
                    const risk = Number(a.risk_contribution);
                    const pct = Math.min(100, (Math.abs(risk) / 30) * 100);
                    return (
                      <div key={a.parameter} className="flex items-center gap-2 text-sm py-1">
                        <span className="w-28 truncate shrink-0">{a.parameter}</span>
                        <span className="flex-1 h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden flex">
                          {risk >= 0
                            ? <span className="h-full bg-rose-500 rounded-full" style={{ width: `${pct}%` }} />
                            : <span className="h-full bg-emerald-500 rounded-full ml-auto" style={{ width: `${pct}%` }} />}
                        </span>
                        <span className="font-mono text-xs w-24 text-right shrink-0" style={{ color: risk > 1 ? "#EF4444" : risk < -1 ? "#10B981" : undefined }}>
                          {a.value ?? "—"} ({risk > 0 ? "+" : ""}{risk.toFixed(1)})
                        </span>
                      </div>
                    );
                  })}
                {result.ml.feature_attributions.every((a) => a.risk_contribution === 0) && <p className="text-sm text-slate-500 dark:text-slate-400">All measured parameters sit in the safe zone for this model.</p>}
              </div>
              <SeverityBadge severity={result.fusion.severity} />
            </motion.div>
          )}
        </div>
      </div>
    </div>
  );
}

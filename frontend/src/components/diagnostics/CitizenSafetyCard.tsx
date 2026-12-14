import { useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, FileText } from "lucide-react";
import { SEVERITY_COLORS, type InspectionRecord } from "../../types";

const CLASS_PLAIN: Record<string, string> = {
  clear_water: "The water looks clear",
  mild_turbidity: "Slightly cloudy water",
  heavy_mud_sediment: "Thick muddy sediment in the water",
  algal_bloom_scum: "Dense green algal scum",
  black_sewage_effluent: "Dark wastewater discharge pattern",
  foam_oil_debris: "Foam or oil-like film on the surface",
};

function num(v: unknown): number | null {
  const n = Number(v);
  return v !== null && v !== undefined && Number.isFinite(n) ? n : null;
}

export function citizenVerdict(record: InspectionRecord): { label: string; guidance: string } {
  const sev = (record.severity || "").toUpperCase();
  const actions = (record.triage?.immediate_public_health_actions || []).join(" ").toLowerCase();
  const hasImage = Boolean(record.image_path || Object.keys(record.cv_metrics || {}).length > 0);
  if (sev === "CRITICAL") {
    return {
      label: "Do Not Drink or Boil",
      guidance: "Use a verified alternate safe source. Do not try to make this water safe by boiling it.",
    };
  }
  if (sev === "WARNING") {
    return {
      label: "Use Caution",
      guidance: "Do not drink this water untreated. Treat it first, or use a verified alternate safe source.",
    };
  }
  if (sev === "ADVISORY") {
    if (actions.includes("boil for one minute")) {
      return {
        label: "Boil Before Drinking",
        guidance: "Bring to a rolling boil for one minute before drinking, cooking, or making ice.",
      };
    }
    return {
      label: "Use Caution",
      guidance: "Use caution and treat the water before drinking until laboratory testing confirms it is safe.",
    };
  }
  return {
    label: hasImage ? "Low Visual Risk" : "Low Risk",
    guidance: "No major risk was detected, but clear-looking water can still hide infections — laboratory testing is recommended.",
  };
}

export function citizenDetected(record: InspectionRecord): string[] {
  const cv = record.cv_metrics || {};
  const visual = (cv.visual_ml || {}) as Record<string, unknown>;
  const reg = record.regulatory_output || {};
  const violations = (reg.violations || []) as Record<string, unknown>[];
  const bullets: string[] = [];
  const push = (b?: string) => {
    if (b && !bullets.includes(b)) bullets.push(b);
  };

  const vclass = String(visual.predicted_class || "");
  const vconf = num(visual.confidence);
  if (vclass && CLASS_PLAIN[vclass]) {
    const suffix = vconf !== null && vconf >= 0.5 ? ` (${Math.round(vconf * 100)}% confidence)` : "";
    push(`${CLASS_PLAIN[vclass]}${vclass === "algal_bloom_scum" ? " detected" : ""}${suffix}`);
  }
  const algalRisk = String(cv.algal_bloom_risk || "").toUpperCase();
  if (["HIGH", "CRITICAL"].includes(algalRisk) && vclass !== "algal_bloom_scum") {
    const pct = num(cv.algal_area_pct);
    push(`Green algae covering ${pct !== null ? `${Math.round(pct)}% of` : "much of"} the surface`);
  }
  const sewageRisk = String(cv.sewage_effluent_risk || "").toUpperCase();
  if (["HIGH", "CRITICAL"].includes(sewageRisk) && vclass !== "black_sewage_effluent") {
    push("Dark wastewater discharge pattern");
  }
  const foam = num(cv.foam_coverage_pct);
  if (foam !== null && foam >= 3 && vclass !== "foam_oil_debris") {
    push("Foam patches visible on the surface");
  }
  const fui = num(cv.forel_ule_index);
  if (fui !== null && fui >= 16 && vclass !== "heavy_mud_sediment") {
    push("The water looks muddy brown");
  }
  for (const v of violations.slice(0, 2)) {
    push(`${String(v.label || v.parameter)} outside safe range (${String(v.value)} ${String(v.unit || "")})`.trim());
  }
  if (bullets.length === 0) {
    push(record.image_path || Object.keys(cv).length > 0
      ? "No visible contamination detected"
      : "No danger detected in the measured values");
  }
  return bullets.slice(0, 3);
}

function fallbackActions(sev: string): string[] {
  if (sev === "CRITICAL") {
    return [
      "Do not drink this water.",
      "Use a verified alternate safe source.",
      "Keep children and pets away from the source.",
    ];
  }
  if (sev === "WARNING") {
    return [
      "Treat the water before drinking.",
      "Use an alternate source for infants if possible.",
    ];
  }
  return [
    "Laboratory testing is still recommended before regular drinking.",
    "Re-test after heavy rain or any change in taste, smell, or colour.",
  ];
}

function WriRing({ value, color }: { value: number; color: string }) {
  const r = 52;
  const circumference = 2 * Math.PI * r;
  const clamped = Math.min(100, Math.max(0, value));
  return (
    <div className="relative w-[128px] h-[128px] shrink-0 mx-auto md:mx-0" role="img" aria-label={`Risk score ${Math.round(clamped)} of 100`}>
      <svg width="128" height="128" viewBox="0 0 128 128" className="-rotate-90">
        <circle cx="64" cy="64" r={r} fill="none" strokeWidth="10" className="stroke-slate-900/10 dark:stroke-white/15" />
        <circle
          cx="64"
          cy="64"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - clamped / 100)}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <p className="text-3xl font-bold leading-none tabular-nums text-slate-950 dark:text-slate-50">{Math.round(clamped)}</p>
          <p className="text-[10px] uppercase tracking-wide text-slate-500 dark:text-slate-400 mt-1">/ 100 risk</p>
        </div>
      </div>
    </div>
  );
}

export function CitizenSafetyCard({
  record,
  onReportPdf,
  technicalDetails,
}: {
  record: InspectionRecord;
  onReportPdf?: () => void;
  technicalDetails?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const sev = (record.severity || "ADVISORY").toUpperCase();
  const color = SEVERITY_COLORS[sev] || "#0284C7";
  const verdict = citizenVerdict(record);
  const detected = citizenDetected(record);
  const actions = (record.triage?.immediate_public_health_actions?.length
    ? record.triage.immediate_public_health_actions.slice(0, 4)
    : fallbackActions(sev));

  return (
    <div className="space-y-4">
      <section aria-label="Citizen safety summary" className="rounded-2xl border border-slate-200 dark:border-white/[0.08] bg-white dark:bg-[#111114] p-6 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="flex flex-col md:flex-row gap-6">
          <WriRing value={Number(record.fusion_score || 0)} color={color} />
          <div className="flex-1 min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Your water result</p>
            <h2 className="text-2xl font-bold tracking-tight mt-1" style={{ color }}>{verdict.label}</h2>
            <p className="text-sm text-slate-600 dark:text-slate-300 mt-1.5 leading-relaxed">{verdict.guidance}</p>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-2 capitalize">
              {record.location_label || "Water inspection"} · {record.water_type}
            </p>

            <h3 className="font-semibold text-sm mt-5 text-slate-900 dark:text-slate-50">What was detected</h3>
            <ul className="list-disc ml-5 text-sm text-slate-700 dark:text-slate-200 space-y-1 mt-1.5">
              {detected.map((d) => <li key={d}>{d}</li>)}
            </ul>
          </div>

          <div className="md:w-80 shrink-0">
            <h3 className="font-semibold text-sm text-slate-900 dark:text-slate-50">Immediate precautions</h3>
            <ul className="space-y-2 mt-2">
              {actions.map((a) => {
                const alert = /do not|avoid|stop|never/i.test(a);
                const Icon = alert ? AlertTriangle : CheckCircle2;
                return (
                  <li key={a} className="flex gap-2 text-sm text-slate-700 dark:text-slate-200 leading-snug">
                    <Icon size={17} className={`shrink-0 mt-0.5 ${alert ? "text-amber-600 dark:text-amber-400" : "text-emerald-600 dark:text-emerald-400"}`} aria-hidden="true" />
                    <span>{a}</span>
                  </li>
                );
              })}
            </ul>
            {onReportPdf && (
              <button type="button" className="btn-primary w-full justify-center mt-5" onClick={onReportPdf}>
                <FileText size={17} /> Report to Municipal Water Board (PDF)
              </button>
            )}
          </div>
        </div>
      </section>

      {technicalDetails && (
        <section className="rounded-2xl border border-slate-200 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-[0_1px_2px_rgba(15,23,42,0.04)] overflow-hidden">
          <button
            type="button"
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
            className="w-full flex items-center justify-between gap-3 px-6 py-4 text-left font-semibold text-sm text-slate-800 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-white/[0.03] transition"
          >
            View Technical Details
            <ChevronDown size={18} className={`shrink-0 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true" />
          </button>
          {open && <div className="px-6 pb-6 pt-2">{technicalDetails}</div>}
        </section>
      )}
    </div>
  );
}

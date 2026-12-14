import { useCallback, useEffect, useState } from "react";
import { Loader2, Save, ShieldCheck } from "lucide-react";
import { apiGet, apiPut } from "../../api/client";
import { PageHeader, SegmentedControl, SurfaceCard } from "../../components/ui/primitives";

type Standard = "WHO" | "BIS" | "EPA" | "CPCB";
const STANDARDS: Standard[] = ["WHO", "BIS", "EPA", "CPCB"];
const STANDARD_LABELS: Record<Standard, string> = {
  WHO: "WHO Guidelines",
  BIS: "BIS IS 10500:2012",
  EPA: "US EPA",
  CPCB: "CPCB",
};

interface MatrixRow {
  parameter: string; label: string; unit: string; kind: "range" | "min" | "max";
  acceptable_max: number | null; acceptable_range: [number, number] | null; acceptable_min: number | null;
  permissible_max: number | null; critical: number | null; critical_low: number | null; critical_high: number | null;
}

interface EditableRow {
  parameter: string; label: string; unit: string; kind: "range" | "min" | "max";
  acceptable: string; acceptableAlt: string; permissible: string; critical: string; criticalAlt: string;
}

function toEditable(row: MatrixRow): EditableRow {
  const num = (v: number | null) => (v === null || v === undefined ? "" : String(v));
  if (row.kind === "range") {
    return {
      parameter: row.parameter, label: row.label, unit: row.unit, kind: row.kind,
      acceptable: num(row.acceptable_range?.[0] ?? null), acceptableAlt: num(row.acceptable_range?.[1] ?? null),
      permissible: num(row.permissible_max), critical: num(row.critical_low), criticalAlt: num(row.critical_high),
    };
  }
  if (row.kind === "min") {
    return {
      parameter: row.parameter, label: row.label, unit: row.unit, kind: row.kind,
      acceptable: num(row.acceptable_min), acceptableAlt: "",
      permissible: num(row.permissible_max), critical: num(row.critical_low), criticalAlt: "",
    };
  }
  return {
    parameter: row.parameter, label: row.label, unit: row.unit, kind: row.kind,
    acceptable: num(row.acceptable_max), acceptableAlt: "",
    permissible: num(row.permissible_max), critical: num(row.critical), criticalAlt: "",
  };
}

function numOrUndef(v: string): number | undefined {
  if (v.trim() === "") return undefined;
  const n = Number(v);
  return Number.isFinite(n) ? n : undefined;
}

function toThresholds(row: EditableRow): Record<string, number | [number, number]> {
  const out: Record<string, number | [number, number]> = {};
  if (row.kind === "range") {
    const lo = numOrUndef(row.acceptable); const hi = numOrUndef(row.acceptableAlt);
    if (lo !== undefined && hi !== undefined) out.acceptable = [lo, hi];
    const clo = numOrUndef(row.critical); if (clo !== undefined) out.critical_low = clo;
    const chi = numOrUndef(row.criticalAlt); if (chi !== undefined) out.critical_high = chi;
  } else if (row.kind === "min") {
    const v = numOrUndef(row.acceptable); if (v !== undefined) out.acceptable_min = v;
    const c = numOrUndef(row.critical); if (c !== undefined) out.critical_low = c;
  } else {
    const v = numOrUndef(row.acceptable); if (v !== undefined) out.acceptable_max = v;
    const p = numOrUndef(row.permissible); if (p !== undefined) out.permissible_max = p;
    const c = numOrUndef(row.critical); if (c !== undefined) out.critical = c;
  }
  return out;
}

export function RegulatoryPoliciesPage() {
  const [standard, setStandard] = useState<Standard>("WHO");
  const [defaultStandard, setDefaultStandard] = useState<Standard>("WHO");
  const [enforce, setEnforce] = useState(true);
  const [rows, setRows] = useState<EditableRow[]>([]);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async (std: Standard) => {
    setError("");
    try {
      const data = await apiGet<{ default_standard: string; enforce_hard_overrides: boolean; matrix: MatrixRow[] }>(`/api/admin/policies?standard=${std}`);
      setDefaultStandard(data.default_standard as Standard);
      setEnforce(data.enforce_hard_overrides);
      setRows(data.matrix.map(toEditable));
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load policies"); }
  }, []);

  useEffect(() => { void load(standard); }, [load, standard]);

  function updateRow(parameter: string, field: keyof EditableRow, value: string) {
    setRows((prev) => prev.map((r) => (r.parameter === parameter ? { ...r, [field]: value } : r)));
  }

  async function save() {
    setSaving(true); setError(""); setMsg("");
    try {
      const thresholds: Record<string, Record<string, number | [number, number]>> = {};
      rows.forEach((r) => { thresholds[r.parameter] = toThresholds(r); });
      const data = await apiPut<{ default_standard: string; enforce_hard_overrides: boolean; matrix: MatrixRow[] }>(
        "/api/admin/policies",
        { standard, default_standard: defaultStandard, enforce_hard_overrides: enforce, thresholds },
      );
      setDefaultStandard(data.default_standard as Standard);
      setEnforce(data.enforce_hard_overrides);
      setRows(data.matrix.map(toEditable));
      setMsg(`Policy changes saved for ${STANDARD_LABELS[standard]}. New scans evaluate against the updated thresholds immediately.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Save failed"); }
    finally { setSaving(false); }
  }

  const numInput = (parameter: string, field: keyof EditableRow, value: string, aria: string) => (
    <input
      type="number" step="any" min="0"
      className="input !w-24 !py-1.5 text-sm tabular-nums"
      value={value} aria-label={aria}
      onChange={(e) => updateRow(parameter, field, e.target.value)}
      placeholder="—"
    />
  );

  return (
    <div className="space-y-6">
      <PageHeader title="Regulatory Policies" subtitle="The WHO / BIS IS 10500 / US EPA / CPCB rulebook every scan is scored against." />
      {msg && <p className="text-sm text-emerald-700 dark:text-emerald-300 bg-emerald-500/10 border border-emerald-400/30 rounded-xl px-4 py-2.5">{msg}</p>}
      {error && <p className="text-sm text-rose-600 dark:text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-4 py-2.5">{error}</p>}

      <SurfaceCard title="Active Regulatory Baseline" subtitle="Select the standard to edit. The system default applies to new scans unless a scan picks another.">
        <div className="flex flex-wrap items-center gap-2">
          {STANDARDS.map((s) => (
            <button
              key={s} type="button" onClick={() => setStandard(s)}
              className={`chip border transition-colors ${standard === s ? "bg-[#0F172A] text-white border-[#0F172A] dark:bg-sky-600 dark:border-sky-600" : "bg-white dark:bg-white/[0.06] text-slate-600 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-sky-500/40"}`}
            >
              {STANDARD_LABELS[s]}
              {defaultStandard === s && <span className={standard === s ? "text-sky-300" : "text-[#0284C7]"}>· Default</span>}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-4">
          <span className="text-sm font-medium text-slate-600 dark:text-slate-300">System default standard</span>
          <SegmentedControl<Standard>
            ariaLabel="System default standard"
            value={defaultStandard}
            onChange={setDefaultStandard}
            options={STANDARDS.map((s) => ({ value: s, label: s }))}
          />
        </div>
      </SurfaceCard>

      <div className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs p-6 flex flex-wrap items-center gap-4">
        <span className="text-[#0284C7]"><ShieldCheck size={20} /></span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold tracking-tight text-[#0F172A] dark:text-slate-50">Enforce Critical Hard-Rule Safety Overrides</p>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            When on, crossing a critical threshold forces a CRITICAL verdict regardless of the blended score. When off, violations are still listed but no scan is forced critical.
          </p>
        </div>
        <button
          type="button" role="switch" aria-checked={enforce} aria-label="Enforce critical hard-rule safety overrides"
          onClick={() => setEnforce(!enforce)}
          className={`w-12 h-7 rounded-full p-1 transition-colors shrink-0 ${enforce ? "bg-[#0284C7]" : "bg-slate-300 dark:bg-slate-700"}`}
        >
          <span className={`block w-5 h-5 rounded-full bg-white shadow transition-transform ${enforce ? "translate-x-5" : "translate-x-0"}`} />
        </button>
      </div>

      <SurfaceCard
        title={`Threshold Matrix — ${STANDARD_LABELS[standard]}`}
        subtitle="Blank cells keep the built-in standard value. Range parameters (pH) and minimums (Dissolved Oxygen) use both bounds."
        actions={
          <button type="button" className="btn-primary" disabled={saving} onClick={() => void save()}>
            {saving ? <Loader2 className="animate-spin" size={16} /> : <Save size={16} />} Save Policy Changes
          </button>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[760px]">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-white/[0.08]">
                <th className="py-2 pr-3">Parameter</th><th className="py-2 pr-3">Unit</th>
                <th className="py-2 pr-3">Acceptable Limit</th><th className="py-2 pr-3">Permissible Max</th><th className="py-2">Critical Override</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.parameter} className="border-b border-slate-100 dark:border-white/[0.06]">
                  <td className="py-2 pr-3 font-medium whitespace-nowrap">{r.label}</td>
                  <td className="py-2 pr-3 text-slate-500 dark:text-slate-400 whitespace-nowrap">{r.unit}</td>
                  <td className="py-2 pr-3">
                    {r.kind === "range" ? (
                      <span className="flex items-center gap-1.5">
                        {numInput(r.parameter, "acceptable", r.acceptable, `${r.label} acceptable minimum`)}
                        <span className="text-slate-500 dark:text-slate-400">–</span>
                        {numInput(r.parameter, "acceptableAlt", r.acceptableAlt, `${r.label} acceptable maximum`)}
                      </span>
                    ) : r.kind === "min" ? (
                      <span className="flex items-center gap-1.5">
                        <span className="text-slate-500 dark:text-slate-400 text-xs">≥</span>
                        {numInput(r.parameter, "acceptable", r.acceptable, `${r.label} acceptable minimum`)}
                      </span>
                    ) : (
                      <span className="flex items-center gap-1.5">
                        <span className="text-slate-500 dark:text-slate-400 text-xs">≤</span>
                        {numInput(r.parameter, "acceptable", r.acceptable, `${r.label} acceptable maximum`)}
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-3">
                    {r.kind === "max"
                      ? <span className="flex items-center gap-1.5"><span className="text-slate-500 dark:text-slate-400 text-xs">≤</span>{numInput(r.parameter, "permissible", r.permissible, `${r.label} permissible maximum`)}</span>
                      : <span className="text-slate-500 dark:text-slate-400">—</span>}
                  </td>
                  <td className="py-2">
                    {r.kind === "range" ? (
                      <span className="flex items-center gap-1.5">
                        {numInput(r.parameter, "critical", r.critical, `${r.label} critical low`)}
                        <span className="text-slate-500 dark:text-slate-400">–</span>
                        {numInput(r.parameter, "criticalAlt", r.criticalAlt, `${r.label} critical high`)}
                      </span>
                    ) : r.kind === "min" ? (
                      <span className="flex items-center gap-1.5"><span className="text-slate-500 dark:text-slate-400 text-xs">≤</span>{numInput(r.parameter, "critical", r.critical, `${r.label} critical low`)}</span>
                    ) : (
                      <span className="flex items-center gap-1.5"><span className="text-slate-500 dark:text-slate-400 text-xs">≤</span>{numInput(r.parameter, "critical", r.critical, `${r.label} critical override`)}</span>
                    )}
                  </td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={5} className="py-5 text-slate-500 dark:text-slate-400">Loading threshold matrix…</td></tr>}
            </tbody>
          </table>
        </div>
      </SurfaceCard>
    </div>
  );
}

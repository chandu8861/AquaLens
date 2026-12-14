import { useEffect, useMemo, useState } from "react";
import { Check, Download, Loader2 } from "lucide-react";
import { apiGet, apiPatch, downloadPdf } from "../api/client";
import { useAuthStore } from "../store/authStore";
import { SeverityBadge } from "../components/ui";
import { MetricTile, PageHeader, SegmentedControl, SlideOverDrawer, StatusBadge } from "../components/ui/primitives";
import { useToast } from "../components/ui/toast";
import { formatDateTime, humanStatus } from "../lib/format";

interface Ticket {
  id: number; inspection_id: string; submitted_by: string; target_authority: string;
  status: string; priority: string; notes: string;
  letter: { subject: string; target_authority: string; formal_body: string };
  created_at?: string; updated_at?: string;
}
interface RecordLite { id: string; severity: string; fusion_score: number; location_label: string; water_type: string }

const COLUMNS = ["OPEN", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED"] as const;
const COLUMN_DOTS: Record<string, string> = {
  OPEN: "bg-rose-500", ACKNOWLEDGED: "bg-amber-500", INVESTIGATING: "bg-sky-500", RESOLVED: "bg-emerald-500",
};
const PRIORITIES = ["P1", "P2", "P3"] as const;

function StatusStepper({ status }: { status: string }) {
  const current = Math.max(0, COLUMNS.indexOf(status as (typeof COLUMNS)[number]));
  return (
    <ol className="flex items-start" aria-label={`Ticket progress: ${humanStatus(status)}`}>
      {COLUMNS.map((col, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li key={col} className={`flex items-start ${i < COLUMNS.length - 1 ? "flex-1" : ""}`}>
            <div className="flex flex-col items-center gap-1.5 w-16 -ml-8 first:ml-0 shrink-0">
              <span className={`grid place-items-center w-7 h-7 rounded-full border text-[11px] font-bold tabular-nums ${done ? "bg-emerald-500 text-white border-emerald-500" : active ? "bg-[#0284C7] text-white border-[#0284C7]" : "bg-white dark:bg-white/[0.06] text-slate-500 dark:text-slate-400 border-slate-300 dark:border-white/15"}`}>
                {done ? <Check size={14} /> : i + 1}
              </span>
              <span className={`text-[11px] font-medium text-center leading-tight ${active ? "text-[#0F172A] dark:text-slate-50" : "text-slate-500 dark:text-slate-400"}`}>
                {col === "INVESTIGATING" ? "Investigating" : humanStatus(col)}
              </span>
            </div>
            {i < COLUMNS.length - 1 && (
              <span className={`flex-1 h-0.5 mt-3.5 rounded ${i < current ? "bg-emerald-500" : "bg-slate-200 dark:bg-white/10"}`} />
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function CivicDeskPage({ openRecord }: { openRecord: (id: string) => void }) {
  const toast = useToast();
  const user = useAuthStore((s) => s.user);
  const canUpdate = user?.role === "admin" || user?.role === "researcher";
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [records, setRecords] = useState<Record<string, RecordLite>>({});
  const [selected, setSelected] = useState<Ticket | null>(null);
  const [draftStatus, setDraftStatus] = useState("");
  const [draftNotes, setDraftNotes] = useState("");
  const [draftTarget, setDraftTarget] = useState("");
  const [draftPriority, setDraftPriority] = useState("P2");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [view, setView] = useState<"board" | "table">("board");

  async function load() {
    try {
      const [tk, rc] = await Promise.all([
        apiGet<Ticket[]>("/api/civic"),
        apiGet<RecordLite[]>("/api/records?limit=200"),
      ]);
      setTickets(tk);
      const map: Record<string, RecordLite> = {};
      rc.forEach((r) => { map[r.id] = r; });
      setRecords(map);
    } catch (e) { setError(e instanceof Error ? e.message : "Failed to load tickets"); }
  }

  useEffect(() => { void load(); }, []);

  function pick(t: Ticket) {
    setSelected(t);
    setDraftStatus(t.status);
    setDraftNotes(t.notes || "");
    setDraftTarget(t.target_authority || "");
    setDraftPriority(t.priority || "P2");
    setError("");
  }

  async function save() {
    if (!selected) return;
    setSaving(true);
    try {
      const updated = await apiPatch<Ticket>(`/api/civic/${selected.id}`, {
        status: draftStatus,
        notes: draftNotes,
        priority: draftPriority,
        target_authority: draftTarget,
      });
      setTickets((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setSelected(updated);
      toast("Ticket updated.");
    } catch (e) { setError(e instanceof Error ? e.message : "Update failed"); }
    finally { setSaving(false); }
  }

  const linked = selected ? records[selected.inspection_id] : undefined;

  const summary = useMemo(() => {
    const byStatus = (s: string) => tickets.filter((t) => t.status === s).length;
    const resolved = tickets.filter((t) => t.status === "RESOLVED" && t.created_at && t.updated_at);
    const avgHours = resolved.length
      ? resolved.reduce((acc, t) => acc + (new Date(t.updated_at as string).getTime() - new Date(t.created_at as string).getTime()) / 3600000, 0) / resolved.length
      : null;
    return [
      { label: "Total Tickets", value: String(tickets.length) },
      { label: "Open", value: String(byStatus("OPEN")) },
      { label: "In Progress", value: String(byStatus("INVESTIGATING")) },
      { label: "Resolved", value: String(byStatus("RESOLVED")) },
      { label: "Avg. Resolution", value: avgHours === null ? "—" : avgHours >= 24 ? `${(avgHours / 24).toFixed(1)} d` : `${avgHours.toFixed(0)} h` },
    ];
  }, [tickets]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Civic Governance"
        subtitle="Hash-verified pollution incidents escalated to municipal and pollution-control authorities. Select a ticket to review its chain of custody."
        actions={
          <SegmentedControl<"board" | "table">
            ariaLabel="View mode"
            value={view}
            onChange={setView}
            options={[
              { value: "board", label: "Board" },
              { value: "table", label: "Table" },
            ]}
          />
        }
      />
      {error && <p className="text-sm text-rose-600 dark:text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-4 py-2.5">{error}</p>}

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-4">
        {summary.map((s) => (
          <MetricTile key={s.label} label={s.label} value={s.value} />
        ))}
      </div>

      {view === "table" ? (
        <div className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs p-6 overflow-x-auto">
          <table className="w-full text-sm min-w-[720px]">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-white/[0.08]">
                <th className="py-2 pr-3">Ticket</th><th className="py-2 pr-3">Authority</th><th className="py-2 pr-3">Severity</th>
                <th className="py-2 pr-3">Priority</th><th className="py-2 pr-3">Status</th><th className="py-2 pr-3">Filed</th><th className="py-2" />
              </tr>
            </thead>
            <tbody>
              {tickets.map((t) => (
                <tr key={t.id} className="border-b border-slate-100 dark:border-white/[0.06] hover:bg-slate-50 dark:hover:bg-white/[0.03]">
                  <td className="py-2.5 pr-3 font-medium">#{t.id} · {t.letter?.subject || "Water quality alert"}</td>
                  <td className="py-2.5 pr-3 text-slate-500 dark:text-slate-400">{t.target_authority}</td>
                  <td className="py-2.5 pr-3">{records[t.inspection_id] ? <SeverityBadge severity={records[t.inspection_id].severity} /> : "—"}</td>
                  <td className="py-2.5 pr-3"><span className="chip bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400">{t.priority}</span></td>
                  <td className="py-2.5 pr-3">{humanStatus(t.status)}</td>
                  <td className="py-2.5 pr-3 text-slate-500 dark:text-slate-400 whitespace-nowrap">{formatDateTime(t.created_at)}</td>
                  <td className="py-2.5"><button type="button" className="btn-ghost !py-1 !px-2.5 text-xs" onClick={() => pick(t)}>View</button></td>
                </tr>
              ))}
              {tickets.length === 0 && <tr><td colSpan={7} className="py-4 text-slate-500 dark:text-slate-400">No tickets yet — escalate a WARNING or CRITICAL record from its dossier.</td></tr>}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4 items-start">
          {COLUMNS.map((col) => (
            <div key={col} className="space-y-3">
              <h3 className="font-semibold tracking-tight text-sm flex items-center gap-2 text-[#0F172A] dark:text-slate-50">
                <span className={`w-2.5 h-2.5 rounded-full ${COLUMN_DOTS[col]}`} />
                {col === "INVESTIGATING" ? "Investigating" : humanStatus(col)}
                <span className="text-slate-500 dark:text-slate-400 tabular-nums">({tickets.filter((t) => t.status === col).length})</span>
              </h3>
              <div className="space-y-3 max-h-[calc(100vh-22rem)] overflow-y-auto pr-1">
                {tickets.filter((t) => t.status === col).map((t) => {
                  const rec = records[t.inspection_id];
                  return (
                    <button
                      key={t.id} type="button" onClick={() => pick(t)}
                      className={`w-full text-left rounded-2xl border bg-white dark:bg-[#111114] shadow-xs p-4 transition-colors hover:border-sky-500/40 ${selected?.id === t.id ? "!border-sky-500" : "border-slate-200/80 dark:border-white/[0.08]"}`}
                    >
                      <div className="flex items-center gap-2 mb-1.5">
                        <span className="chip bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400">{t.priority}</span>
                        {rec && <SeverityBadge severity={rec.severity} />}
                      </div>
                      <p className="font-semibold text-sm leading-snug text-[#0F172A] dark:text-slate-50">{t.letter?.subject || "Water quality alert"}</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{rec?.location_label || t.inspection_id.slice(0, 8)} · {formatDateTime(t.created_at)}</p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 truncate">To: {t.target_authority}</p>
                    </button>
                  );
                })}
                {tickets.filter((t) => t.status === col).length === 0 && (
                  <p className="text-xs text-slate-500 dark:text-slate-400 border border-dashed border-slate-300 dark:border-white/10 rounded-xl p-4 text-center">No tickets</p>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <SlideOverDrawer
        open={!!selected}
        onClose={() => setSelected(null)}
        title={selected ? `Ticket #${selected.id} — ${selected.letter?.subject || "Water quality alert"}` : undefined}
        footer={selected ? (
          <>
            <button type="button" className="btn-ghost" onClick={() => void downloadPdf(selected.inspection_id)}>
              <Download size={15} /> Download QR-Verified PDF
            </button>
            <button type="button" className="btn-ghost" onClick={() => { setSelected(null); openRecord(selected.inspection_id); }}>
              Open Linked Record
            </button>
          </>
        ) : undefined}
      >
        {selected && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              {linked && <SeverityBadge severity={linked.severity} />}
              <StatusBadge status={selected.status === "RESOLVED" ? "SAFE" : selected.status === "INVESTIGATING" ? "ADVISORY" : "WARNING"} label={humanStatus(selected.status)} />
              {linked?.id && <StatusBadge status="SAFE" label="SHA-256 Verified ✓" />}
              <span className="chip bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400">{selected.priority}</span>
            </div>

            <StatusStepper status={draftStatus || selected.status} />

            <div className="space-y-1 text-sm text-slate-500 dark:text-slate-400">
              <p><span className="font-semibold text-slate-700 dark:text-slate-200">Submitted by:</span> {selected.submitted_by}</p>
              <p><span className="font-semibold text-slate-700 dark:text-slate-200">Filed:</span> {formatDateTime(selected.created_at)}{selected.updated_at ? ` · Last update ${formatDateTime(selected.updated_at)}` : ""}</p>
              {linked && <p><span className="font-semibold text-slate-700 dark:text-slate-200">Location:</span> {linked.location_label} · WRI {Math.round(linked.fusion_score)}/100</p>}
            </div>

            <div>
              <label className="label" htmlFor="civic-target">Target Authority / Board</label>
              <input
                id="civic-target" className="input" value={draftTarget} disabled={!canUpdate}
                onChange={(e) => setDraftTarget(e.target.value)}
                placeholder="e.g. BWSSB Commissioner Office"
              />
            </div>

            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="civic-status">Status</label>
                <select id="civic-status" className="input capitalize" value={draftStatus} disabled={!canUpdate} onChange={(e) => setDraftStatus(e.target.value)}>
                  {COLUMNS.map((c) => <option key={c} value={c}>{c === "INVESTIGATING" ? "Investigating" : humanStatus(c)}</option>)}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="civic-priority">Priority</label>
                <select id="civic-priority" className="input" value={draftPriority} disabled={!canUpdate} onChange={(e) => setDraftPriority(e.target.value)}>
                  {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </div>
            </div>

            <div>
              <label className="label" htmlFor="civic-notes">Official Notes</label>
              <textarea
                id="civic-notes" className="input min-h-[88px]" value={draftNotes} disabled={!canUpdate}
                onChange={(e) => setDraftNotes(e.target.value)}
                placeholder="e.g. Field team visited, samples collected, remedial flushing scheduled…"
              />
            </div>

            {canUpdate ? (
              <button type="button" className="btn-primary w-full justify-center" disabled={saving} onClick={() => void save()}>
                {saving ? <Loader2 className="animate-spin" size={16} /> : null} Save Update
              </button>
            ) : (
              <p className="text-xs text-slate-500 dark:text-slate-400">Status updates require Researcher or Admin role (403 for Citizens, by design).</p>
            )}

            <div>
              <p className="label">Formal Escalation Letter</p>
              <p className="text-sm leading-relaxed bg-slate-50 dark:bg-white/[0.04] border border-slate-200/80 dark:border-white/[0.08] rounded-xl p-4 whitespace-pre-line">
                {selected.letter?.formal_body}
              </p>
            </div>
          </>
        )}
      </SlideOverDrawer>
    </div>
  );
}

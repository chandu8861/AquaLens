import { useEffect, useState } from "react";
import { ArrowRight, Check, Download, Droplets, FileText, ScanLine, TriangleAlert } from "lucide-react";
import { apiGet, downloadPdf } from "../api/client";
import { MetricTile, StatusBadge, SurfaceCard } from "../components/ui/primitives";
import { useAuthStore } from "../store/authStore";
import type { InspectionRecord } from "../types";

interface StatsLite {
  total_scans: number;
  severity_counts: Record<string, number>;
  recent: InspectionRecord[];
}

interface TicketLite {
  id: number;
  inspection_id: string;
  submitted_by: string;
  status: string;
  priority: string;
  letter?: { subject?: string };
  created_at?: string;
}

const PLAIN_BADGES: Record<string, string> = {
  SAFE: "Safe to Drink",
  ADVISORY: "Advisory: Filter/Boil",
  WARNING: "Warning: Avoid Use",
  CRITICAL: "Critical: Do Not Use",
};

const PLAIN_TAKEAWAYS: Record<string, string> = {
  SAFE: "Within safety limits — safe for everyday drinking.",
  ADVISORY: "Slightly above safety limits — filtering or boiling is recommended.",
  WARNING: "Above safety limits — avoid drinking until retested.",
  CRITICAL: "Dangerously above safety limits — do not use this water.",
};

const TRACKER_STEPS = ["Submitted", "Acknowledged", "Resolved"] as const;

function trackerStage(status: string): number {
  if (status === "RESOLVED") return 2;
  if (status === "ACKNOWLEDGED" || status === "INVESTIGATING") return 1;
  return 0;
}

function takeaway(record: InspectionRecord): string {
  const summary = record.triage?.executive_summary?.trim();
  if (summary) {
    const first = summary.split(/(?<=[.!?])\s+/)[0];
    return first.length > 140 ? `${first.slice(0, 140).trim()}…` : first;
  }
  return PLAIN_TAKEAWAYS[record.severity] ?? "Latest verified community reading.";
}

export function CitizenHomePage({
  goScan,
  goMap,
  openRecord,
}: {
  goScan: () => void;
  goMap: () => void;
  openRecord: (id: string) => void;
}) {
  const user = useAuthStore((s) => s.user);
  const [stats, setStats] = useState<StatsLite | null>(null);
  const [tickets, setTickets] = useState<TicketLite[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiGet<StatsLite>("/api/public/stats"),
      apiGet<TicketLite[]>("/api/civic"),
    ])
      .then(([s, t]) => {
        setStats(s);
        setTickets(t);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  const mine = tickets.filter((t) => t.submitted_by === user?.email);
  const resolvedMine = mine.filter((t) => t.status === "RESOLVED").length;
  const critical = stats?.severity_counts?.CRITICAL ?? 0;
  const warning = stats?.severity_counts?.WARNING ?? 0;

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-[#BAE6FD] dark:border-sky-500/25 bg-[#F0F9FF] dark:bg-sky-500/[0.06] p-6 sm:p-8 flex flex-wrap items-center justify-between gap-5">
        <div className="max-w-xl min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950 dark:text-slate-50">
            Check if your water is safe
          </h1>
          <p className="text-slate-600 dark:text-slate-400 mt-2 leading-relaxed">
            Take a photo or enter test-strip readings for an instant, science-backed safety check.
          </p>
        </div>
        <button
          type="button"
          onClick={goScan}
          className="btn-primary !py-3 !px-6 rounded-full shrink-0"
        >
          <ScanLine size={17} /> Start 30-Second Water Scan
        </button>
      </section>

      {error && <p className="text-sm text-rose-600 dark:text-rose-400">{error}</p>}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <MetricTile
          label="Community Water Status"
          value={stats ? String(stats.total_scans) : "…"}
          sub="Local Sources Monitored"
          icon={<Droplets size={18} />}
        />
        <MetricTile
          label="Active Local Advisories"
          value={stats ? `${critical} Critical` : "…"}
          sub={`Boil or avoid use${warning ? ` · ${warning} Warning${warning === 1 ? "" : "s"}` : ""}`}
          icon={<TriangleAlert size={18} />}
        />
        <MetricTile
          label="Your Civic Reports"
          value={stats ? `${mine.length} Submitted` : "…"}
          sub={`${resolvedMine} Resolved`}
          icon={<FileText size={18} />}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <SurfaceCard
          title="Nearby Water Safety Updates"
          className="lg:col-span-7"
          actions={
            <button
              type="button"
              onClick={goMap}
              className="inline-flex items-center gap-1 text-sm font-medium text-[#0284C7] hover:text-[#0369A1] transition-colors"
            >
              View Community Map <ArrowRight size={14} />
            </button>
          }
        >
          <div className="divide-y divide-slate-100 dark:divide-white/[0.06]">
            {(stats?.recent ?? []).slice(0, 5).map((r) => (
              <div key={r.id} className="py-4 first:pt-1 last:pb-1 flex items-start gap-4">
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-slate-900 dark:text-slate-100 truncate">
                    {r.location_label || "Local water source"}
                  </p>
                  <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5 line-clamp-1">{takeaway(r)}</p>
                </div>
                <div className="shrink-0 flex flex-col items-end gap-2">
                  <StatusBadge status={r.severity} label={PLAIN_BADGES[r.severity] ?? r.severity} />
                  <button
                    type="button"
                    onClick={() => openRecord(r.id)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#0284C7] hover:text-[#0369A1] transition-colors"
                  >
                    View Details <ArrowRight size={12} />
                  </button>
                </div>
              </div>
            ))}
            {stats && (stats.recent ?? []).length === 0 && (
              <p className="py-6 text-sm text-slate-500 dark:text-slate-400">No community readings yet — be the first to scan your water.</p>
            )}
            {!stats && <p className="py-6 text-sm text-slate-500 dark:text-slate-400">Loading community updates…</p>}
          </div>
        </SurfaceCard>

        <SurfaceCard title="Your Civic Escalations" className="lg:col-span-5">
          <div className="space-y-5">
            {mine.slice(0, 4).map((t) => {
              const stage = trackerStage(t.status);
              const subject = (t.letter?.subject || "Water quality report").replace(
                /^Water Quality Escalation —\s*/,
                "",
              );
              return (
                <div key={t.id} className="space-y-3">
                  <div className="flex items-center gap-2 min-w-0">
                    <p className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate mr-auto">{subject}</p>
                    <span className="chip bg-rose-500/10 text-rose-600 dark:text-rose-300 shrink-0 tabular-nums">
                      {t.priority}
                    </span>
                  </div>
                  <ol className="flex items-center" aria-label={`Report status: ${t.status}`}>
                    {TRACKER_STEPS.map((step, i) => {
                      const done = i < stage;
                      const current = i === stage && t.status !== "RESOLVED";
                      return (
                        <li key={step} className={`flex items-center ${i > 0 ? "flex-1" : ""}`}>
                          {i > 0 && (
                            <span
                              aria-hidden="true"
                              className={`h-px flex-1 mx-1.5 ${i <= stage ? "bg-[#0284C7]" : "bg-slate-200 dark:bg-white/[0.12]"}`}
                            />
                          )}
                          <span className="flex items-center gap-1.5 shrink-0">
                            <span
                              className={`grid place-items-center w-5 h-5 rounded-full text-[10px] font-bold tabular-nums ${
                                done || (current && t.status === "RESOLVED")
                                  ? "bg-[#0284C7] text-white"
                                  : current
                                    ? "border-2 border-[#0284C7] text-[#0284C7]"
                                    : "border border-slate-300 dark:border-slate-600 text-slate-500 dark:text-slate-400"
                              }`}
                            >
                              {done ? <Check size={11} /> : i + 1}
                            </span>
                            <span
                              className={`text-xs whitespace-nowrap ${
                                done || current
                                  ? "font-medium text-slate-800 dark:text-slate-100"
                                  : "text-slate-500 dark:text-slate-400"
                              }`}
                            >
                              {step}
                              {t.status === "INVESTIGATING" && i === 1 ? " · In Progress" : ""}
                            </span>
                          </span>
                        </li>
                      );
                    })}
                  </ol>
                  <button
                    type="button"
                    onClick={() => void downloadPdf(t.inspection_id)}
                    className="btn-ghost w-full justify-center !py-2 text-xs"
                  >
                    <Download size={14} /> Download Verified PDF
                  </button>
                </div>
              );
            })}
            {stats && mine.length === 0 && (
              <p className="text-sm text-slate-500 dark:text-slate-400 py-2">
                You have not submitted any civic reports yet. Unsafe results can be escalated straight from your
                safety report.
              </p>
            )}
          </div>
        </SurfaceCard>
      </div>
    </div>
  );
}

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Activity, AlertTriangle, ChevronRight, Gauge, Link2, ShieldCheck } from "lucide-react";
import { Area, Bar, CartesianGrid, Cell, ComposedChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiGet } from "../api/client";
import { SeverityBadge } from "../components/ui";
import { MetricTile, PageHeader, SurfaceCard } from "../components/ui/primitives";
import { formatDateTime, severityLabel, timeAgo } from "../lib/format";
import type { InspectionRecord } from "../types";
import { SEVERITY_COLORS } from "../types";

interface Stats {
  total_scans: number; active_alerts: number; critical_alerts: number;
  chain_valid: boolean; chain_checked: number; active_model: string; has_api_key: boolean;
  active_standard?: string;
  severity_counts: Record<string, number>; recent: InspectionRecord[];
  ml_metrics: { roc_auc?: number; f1?: number; brier_score?: number };
  dataset_source: string; dataset_name?: string;
  trend_14d?: { date: string; avg_wri: number; alerts: number; scans: number }[];
  scans_last_7d?: number; scans_prior_7d?: number;
  top_exceedances?: { label: string; count: number }[];
  open_civic_tickets?: number; median_latency_ms?: number | null;
}

function TrendTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#111114] px-3.5 py-2.5 shadow-lg text-xs tabular-nums">
      <p className="font-semibold text-slate-800 dark:text-slate-100 mb-1">{label}</p>
      {payload.map((p: any) => (
        <p key={String(p.dataKey)} className="flex items-center justify-between gap-5 py-0.5">
          <span className="inline-flex items-center gap-1.5 text-slate-500 dark:text-slate-400">
            <span className="w-2 h-2 rounded-full" style={{ background: p.color || p.fill }} />
            {p.name}
          </span>
          <b className="font-semibold">{p.value}</b>
        </p>
      ))}
    </div>
  );
}

export function OverviewPage({ openRecord }: { openRecord: (id: string) => void }) {
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState("");
  const [verifyMsg, setVerifyMsg] = useState("");

  function load() {
    apiGet<Stats>("/api/public/stats").then(setStats).catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }
  useEffect(load, []);

  async function verifyLedger() {
    setVerifyMsg("Recomputing chain…");
    try {
      const fresh = await apiGet<Stats>("/api/public/stats");
      setStats(fresh);
      setVerifyMsg(fresh.chain_valid ? `Ledger intact — ${fresh.chain_checked}/${fresh.total_scans} records verified` : "Ledger check failed");
    } catch {
      setVerifyMsg("Verification unavailable — is the backend running?");
    }
  }

  const pieData = stats ? Object.entries(stats.severity_counts).map(([name, value]) => ({ name, value, fill: SEVERITY_COLORS[name] })) : [];
  const total = stats?.total_scans ?? 0;
  const delta = stats ? (stats.scans_last_7d ?? 0) - (stats.scans_prior_7d ?? 0) : 0;
  const trend = (stats?.trend_14d || []).map((d) => ({ ...d, label: d.date.slice(5) }));
  const maxExceed = Math.max(1, ...(stats?.top_exceedances || []).map((e) => e.count));
  
  return (
    <div className="space-y-6">
      <PageHeader
        title="Research Overview"
        subtitle={`${formatDateTime(new Date().toISOString())} · Active standard ${stats?.active_standard || "WHO"} · ${total} verified inspections on the civic ledger`}
        actions={
          <button className="btn-ghost" onClick={() => void verifyLedger()}>
            <ShieldCheck size={16} /> Verify Ledger
          </button>
        }
      />
      {verifyMsg && <p className="text-sm text-emerald-600 dark:text-emerald-300 -mt-3">{verifyMsg}</p>}
      {error && <p className="text-rose-500 text-sm">{error}</p>}

      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-5">
        <MetricTile
          label="Verified Samples"
          value={stats ? String(total) : "…"}
          sub={stats ? `${delta >= 0 ? "+" : ""}${delta} vs prior 7 days` : undefined}
          icon={<Activity size={18} />}
        />
        <MetricTile
          label="Critical & Warning Alerts"
          value={stats ? String(stats.active_alerts) : "…"}
          sub={stats ? `${stats.critical_alerts} critical · ${stats.severity_counts?.WARNING ?? 0} warning` : undefined}
          icon={<AlertTriangle size={18} />}
        />
        <MetricTile
          label="Cryptographic Ledger"
          value={stats ? (stats.chain_valid ? "Intact" : "BROKEN") : "…"}
          sub={stats ? `${stats.chain_checked}/${total} valid` : undefined}
          icon={<Link2 size={18} />}
        />
        <MetricTile
          label="AI Triage Engine"
          value={stats ? (stats.has_api_key ? "Cloud AI" : "Built-in") : "…"}
          sub={stats ? (stats.has_api_key
            ? `${stats.active_model}${stats.median_latency_ms ? ` · median ${Math.round(stats.median_latency_ms)} ms` : ""}`
            : `Regulatory Engine (Offline)${stats.median_latency_ms ? ` · median ${Math.round(stats.median_latency_ms)} ms` : ""}`) : undefined}
          icon={<Gauge size={18} />}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="lg:col-span-7">
          <SurfaceCard title="14-Day Water Risk Index & Alert Trend" subtitle="Mean WRI (area) and daily alerts (bars)" className="h-full">
            <ResponsiveContainer width="100%" height={260}>
              <ComposedChart data={trend} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} vertical={false} />
                <XAxis dataKey="label" fontSize={11} tickLine={false} axisLine={{ stroke: "#E2E8F0" }} />
                <YAxis yAxisId="wri" domain={[0, 100]} fontSize={11} tickLine={false} axisLine={false} />
                <YAxis yAxisId="alerts" orientation="right" allowDecimals={false} fontSize={11} tickLine={false} axisLine={false} />
                <Tooltip content={<TrendTooltip />} />
                <Bar yAxisId="alerts" dataKey="alerts" name="Alerts" fill="#F59E0B" opacity={0.45} radius={[4, 4, 0, 0]} maxBarSize={22} />
                <Area yAxisId="wri" type="monotone" dataKey="avg_wri" name="Avg WRI" stroke="#0284C7" strokeWidth={2.5} fill="#0284C7" fillOpacity={0.15} dot={{ r: 3 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </SurfaceCard>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="lg:col-span-5">
          <SurfaceCard title="Severity Distribution" className="h-full">
            <div className="relative h-56">
              <ResponsiveContainer width="100%" height={224}>
                <PieChart>
                  <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={62} outerRadius={92} paddingAngle={3} strokeWidth={0}>
                    {pieData.map((d) => <Cell key={d.name} fill={d.fill} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 grid place-items-center pointer-events-none">
                <div className="text-center">
                  <p className="text-2xl font-semibold tracking-tight leading-none tabular-nums">{total}</p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">Total Scans</p>
                </div>
              </div>
            </div>
            <div className="space-y-1.5 mt-2">
              {pieData.map((d) => (
                <div key={d.name} className="flex items-center gap-2 text-sm tabular-nums">
                  <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: d.fill }} />
                  <span className="flex-1">{severityLabel(d.name)}</span>
                  <span className="font-semibold w-8 text-right">{d.value}</span>
                  <span className="text-slate-500 dark:text-slate-400 text-xs w-12 text-right">{total ? Math.round((d.value / total) * 100) : 0}%</span>
                </div>
              ))}
            </div>
          </SurfaceCard>
        </motion.div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <SurfaceCard title="Recent Field Inspections" className="lg:col-span-7 overflow-x-auto">
          <table className="w-full text-sm min-w-[560px] tabular-nums">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800">
                <th className="py-2 pr-3 font-semibold">Source</th>
                <th className="py-2 pr-3 font-semibold">Type</th>
                <th className="py-2 pr-3 font-semibold w-36">WRI Bar</th>
                <th className="py-2 pr-3 font-semibold">Severity</th>
                <th className="py-2 pr-3 font-semibold">Date</th>
                <th className="py-2" aria-label="Open record" />
              </tr>
            </thead>
            <tbody>
              {(stats?.recent || []).map((r) => (
                <tr key={r.id} onClick={() => openRecord(r.id)} className="border-b border-slate-100 dark:border-slate-800/60 hover:bg-slate-50 dark:hover:bg-slate-800/40 cursor-pointer">
                  <td className="py-2.5 pr-3 font-medium max-w-[220px] truncate">{r.location_label || "Unspecified location"}</td>
                  <td className="py-2.5 pr-3 capitalize text-slate-500 dark:text-slate-400">{r.water_type}</td>
                  <td className="py-2.5 pr-3">
                    <span className="flex items-center gap-2">
                      <span className="flex-1 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden min-w-[56px]">
                        <span className="block h-full rounded-full" style={{ width: `${Math.min(100, Math.round(r.fusion_score))}%`, background: SEVERITY_COLORS[r.severity] || "#64748B" }} />
                      </span>
                      <span className="font-semibold">{Math.round(r.fusion_score)}</span>
                    </span>
                  </td>
                  <td className="py-2.5 pr-3"><SeverityBadge severity={r.severity} /></td>
                  <td className="py-2.5 pr-3 text-slate-500 dark:text-slate-400 whitespace-nowrap">{formatDateTime(r.created_at)}{timeAgo(r.created_at) ? <span className="text-xs"> ({timeAgo(r.created_at)})</span> : null}</td>
                  <td className="py-2.5 text-slate-500 dark:text-slate-400"><ChevronRight size={16} /></td>
                </tr>
              ))}
              {!stats && <tr><td colSpan={6} className="py-4 text-slate-500 dark:text-slate-400">Loading telemetry…</td></tr>}
              {stats && (stats.recent || []).length === 0 && <tr><td colSpan={6} className="py-4 text-slate-500 dark:text-slate-400">No inspections recorded yet — run your first scan.</td></tr>}
            </tbody>
          </table>
        </SurfaceCard>

        <SurfaceCard title="Active Civic Escalations & Top Exceedances" subtitle="Open civic tickets plus the most frequently exceeded limits across verified samples" className="lg:col-span-5">
          <div className="flex items-center justify-between rounded-xl bg-[#F8FAFC] dark:bg-white/[0.04] border border-[#E2E8F0] dark:border-white/10 px-3.5 py-2.5 mb-4">
            <span className="text-xs font-medium text-slate-600 dark:text-slate-300">Open civic escalation tickets</span>
            <span className="text-sm font-bold tabular-nums text-[#0F172A] dark:text-slate-50">{stats ? String(stats.open_civic_tickets ?? 0) : "…"}</span>
          </div>
          <div className="space-y-3">
            {(stats?.top_exceedances || []).map((e) => (
              <div key={e.label}>
                <div className="flex justify-between text-xs mb-1 tabular-nums">
                  <span>{e.label}</span>
                  <span className="font-semibold">{e.count} site{e.count === 1 ? "" : "s"}</span>
                </div>
                <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                  <div className="h-full rounded-full bg-[#0284C7]" style={{ width: `${Math.round((e.count / maxExceed) * 100)}%` }} />
                </div>
              </div>
            ))}
            {stats && (!stats.top_exceedances || stats.top_exceedances.length === 0) && (
              <p className="text-sm text-slate-500 dark:text-slate-400">No exceedances recorded across verified inspections.</p>
            )}
          </div>
        </SurfaceCard>
      </div>
    </div>
  );
}

import { useEffect, useState } from "react";
import { Activity, KeyRound, Link2, Megaphone, ScrollText, Swords, Users } from "lucide-react";
import { apiGet } from "../../api/client";
import { MetricTile, PageHeader, StatusBadge, SurfaceCard } from "../../components/ui/primitives";
import { formatDateTime } from "../../lib/format";
import type { Page } from "../../types";

interface AuditRow { id: number; provider: string; model_id: string; latency_ms: number; schema_valid: boolean; fallback_used: boolean; created_at?: string }
interface TicketLite { status: string }

export function AdminOverviewPage({ go }: { go: (p: Page) => void }) {
  const [chainValid, setChainValid] = useState<boolean | null>(null);
  const [chainChecked, setChainChecked] = useState(0);
  const [activeKeys, setActiveKeys] = useState(0);
  const [totalKeys, setTotalKeys] = useState(0);
  const [primaryModel, setPrimaryModel] = useState("—");
  const [provider, setProvider] = useState("—");
  const [audits, setAudits] = useState<AuditRow[]>([]);
  const [userCount, setUserCount] = useState(0);
  const [openTickets, setOpenTickets] = useState(0);
  const [totalTickets, setTotalTickets] = useState(0);

  useEffect(() => {
    apiGet<{ valid: boolean; checked: number }>("/api/admin/ledger-health")
      .then((d) => { setChainValid(d.valid); setChainChecked(d.checked); }).catch(() => setChainValid(false));
    apiGet<{ is_active: boolean }[]>("/api/admin/vault")
      .then((rows) => { setTotalKeys(rows.length); setActiveKeys(rows.filter((r) => r.is_active).length); }).catch(() => undefined);
    apiGet<{ primary_model: string; active_provider: string }>("/api/admin/router-config")
      .then((c) => { setPrimaryModel(c.primary_model); setProvider(c.active_provider); }).catch(() => undefined);
    apiGet<AuditRow[]>("/api/admin/audit-logs?limit=8").then(setAudits).catch(() => undefined);
    apiGet<unknown[]>("/api/admin/users").then((u) => setUserCount(u.length)).catch(() => undefined);
    apiGet<TicketLite[]>("/api/civic")
      .then((tk) => { setTotalTickets(tk.length); setOpenTickets(tk.filter((t) => t.status === "OPEN" || t.status === "INVESTIGATING").length); })
      .catch(() => undefined);
  }, []);

  const avgLatency = audits.length ? Math.round(audits.reduce((a, r) => a + (r.latency_ms || 0), 0) / audits.length) : null;

  const links: { page: Page; title: string; desc: string; icon: React.ReactNode }[] = [
    { page: "admin-ai", title: "AI Vault & Router", desc: "Encrypted keys, fallback chain and generation settings.", icon: <KeyRound size={18} /> },
    { page: "admin-arena", title: "Model Arena", desc: "Benchmark models side-by-side on grounded inspections.", icon: <Swords size={18} /> },
    { page: "admin-users", title: "Users & Roles", desc: "Accounts, inline roles, activity status and scan counts.", icon: <Users size={18} /> },
    { page: "admin-policies", title: "Regulatory Policies", desc: "WHO/BIS/EPA/CPCB thresholds and hard-rule overrides.", icon: <ScrollText size={18} /> },
    { page: "civic", title: "Civic Governance", desc: "Track escalations from board acknowledgment to resolution.", icon: <Megaphone size={18} /> },
    { page: "admin-audit", title: "Audit & Ledger", desc: "Inference audit trail and SHA-256 chain verification.", icon: <Link2 size={18} /> },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Command Overview"
        subtitle="Platform health across the encrypted AI vault, civic ledger, users and escalations."
      />

      <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
        <MetricTile
          label="Ledger Integrity"
          value={chainValid === null ? "…" : chainValid ? "Valid" : "Check failed"}
          sub={`${chainChecked} records hash-verified`}
          icon={<Link2 size={16} />}
        />
        <MetricTile label="Active API Keys" value={`${activeKeys} / ${totalKeys}`} sub="Fernet-encrypted vault entries" icon={<KeyRound size={16} />} />
        <MetricTile label="Open Civic Tickets" value={openTickets} sub={`${totalTickets} total escalations`} icon={<Megaphone size={16} />} />
        <MetricTile label="Registered Users" value={userCount} sub="Across citizen, researcher, admin" icon={<Users size={16} />} />
        <MetricTile label="Recent AI Calls" value={audits.length} sub={avgLatency !== null ? `Avg latency ${avgLatency} ms` : "No inference calls yet"} icon={<Activity size={16} />} />
        <MetricTile label="Router Primary" value={<span className="text-base font-mono break-all">{primaryModel}</span>} sub={`via ${provider}`} icon={<Swords size={16} />} />
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {links.map((l) => (
          <button
            key={l.page}
            onClick={() => go(l.page)}
            className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs p-5 text-left hover:border-sky-500/40 transition-colors"
          >
            <span className="text-[#0284C7]">{l.icon}</span>
            <p className="font-semibold tracking-tight text-[#0F172A] dark:text-slate-50 mt-2">{l.title}</p>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">{l.desc}</p>
          </button>
        ))}
      </div>

      <SurfaceCard title="Recent AI Audit Activity" subtitle="Latest inference calls routed through the model router">
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[640px]">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-white/[0.08]">
                <th className="py-2 pr-3">Model</th><th className="py-2 pr-3">Latency</th><th className="py-2 pr-3">Schema</th><th className="py-2 pr-3">Fallback</th><th className="py-2">When</th>
              </tr>
            </thead>
            <tbody>
              {audits.map((a) => (
                <tr key={a.id} className="border-b border-slate-100 dark:border-white/[0.06]">
                  <td className="py-2 pr-3 font-medium break-all">{a.model_id || a.provider}</td>
                  <td className="py-2 pr-3 tabular-nums">{Math.round(a.latency_ms)} ms</td>
                  <td className="py-2 pr-3">{a.schema_valid ? <span className="text-emerald-600 dark:text-emerald-400 font-semibold">Valid ✓</span> : <span className="text-rose-500 font-semibold">Invalid ✗</span>}</td>
                  <td className="py-2 pr-3">{a.fallback_used ? <StatusBadge status="WARNING" label="Fallback" /> : <span className="text-slate-500 dark:text-slate-400">—</span>}</td>
                  <td className="py-2 text-slate-500 dark:text-slate-400 whitespace-nowrap">{formatDateTime(a.created_at)}</td>
                </tr>
              ))}
              {audits.length === 0 && <tr><td colSpan={5} className="py-4 text-slate-500 dark:text-slate-400">No inference calls yet — run a scan or arena benchmark.</td></tr>}
            </tbody>
          </table>
        </div>
      </SurfaceCard>
    </div>
  );
}

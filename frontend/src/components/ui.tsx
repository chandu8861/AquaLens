import { motion } from "framer-motion";
import { SEVERITY_COLORS } from "../types";

const SEVERITY_BADGE_STYLES: Record<string, string> = {
  SAFE: "bg-[#ECFDF5] text-[#047857] border border-[#A7F3D0] dark:bg-emerald-500/15 dark:text-emerald-400 dark:border-emerald-500/30",
  ADVISORY: "bg-[#FFFBEB] text-[#B45309] border border-[#FDE68A] dark:bg-amber-500/15 dark:text-amber-400 dark:border-amber-500/30",
  WARNING: "bg-[#FFF7ED] text-[#C2410C] border border-[#FED7AA] dark:bg-orange-500/15 dark:text-orange-400 dark:border-orange-500/30",
  CRITICAL: "bg-[#FEF2F2] text-[#B91C1C] border border-[#FECACA] dark:bg-rose-500/15 dark:text-rose-400 dark:border-rose-500/30",
};

export function SeverityBadge({ severity }: { severity: string }) {
  const style = SEVERITY_BADGE_STYLES[severity] || "bg-slate-500/15 text-slate-600 dark:text-slate-300 border border-slate-500/30";
  const label = severity ? severity.charAt(0) + severity.slice(1).toLowerCase() : severity;
  return <span className={`chip ${style}`}>{label}</span>;
}

export function RoleBadge({ role }: { role: string }) {
  const styles: Record<string, string> = {
    admin: "bg-rose-500/15 text-rose-600 dark:text-rose-300 border border-rose-400/30",
    researcher: "bg-violet-500/15 text-violet-600 dark:text-violet-300 border border-violet-400/30",
    citizen: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-400/30",
  };
  return <span className={`chip capitalize ${styles[role] || styles.citizen}`}>{role}</span>;
}

export function WaterRiskGauge({ value, severity, size = 190 }: { value: number; severity: string; size?: number }) {
  const color = SEVERITY_COLORS[severity] || "#0284C7";
  const r = 78;
  const cx = size / 2;
  const cy = size / 2 + 8;
  const arc = Math.PI;
  const filled = (Math.min(100, Math.max(0, value)) / 100) * arc;
  const x2 = cx + r * Math.cos(Math.PI - filled);
  const y2 = cy - r * Math.sin(Math.PI - filled);
  const arcLen = Math.PI * r;
  const filledLen = (Math.min(100, Math.max(0, value)) / 100) * arcLen;
  return (
    <div className="flex flex-col items-center">
      <svg width={size} height={size / 2 + 34} viewBox={`0 0 ${size} ${size / 2 + 34}`}>
        <path d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`} fill="none" stroke="#334155" strokeWidth="13" strokeLinecap="round" opacity={0.35} />
        <motion.path
          d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
          fill="none" stroke={color} strokeWidth="13" strokeLinecap="round"
          strokeDasharray={`${filledLen} ${arcLen}`}
          initial={{ opacity: 0.2 }} animate={{ opacity: 1 }} transition={{ duration: 0.7, ease: "easeOut" }}
        />
        <text x={cx} y={cy - 14} textAnchor="middle" fontSize="30" fontWeight="800" fill={color}>{Math.round(value)}</text>
        <text x={cx} y={cy + 6} textAnchor="middle" fontSize="10" fill="#94A3B8">WATER RISK INDEX / 100</text>
      </svg>
      <SeverityBadge severity={severity} />
    </div>
  );
}

const FUI_STOPS: [number, string][] = [[1, "#2b6cb0"], [5, "#4299c8"], [9, "#38b2a3"], [13, "#48bb78"], [17, "#d69e2e"], [21, "#975a16"]];

function fuiColor(fui: number): string {
  for (let i = 0; i < FUI_STOPS.length - 1; i++) {
    const [f0, c0] = FUI_STOPS[i];
    const [f1, c1] = FUI_STOPS[i + 1];
    if (fui >= f0 && fui <= f1) {
      const t = (fui - f0) / (f1 - f0);
      const p = (c: string) => [parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16)];
      const a = p(c0); const b = p(c1);
      const mix = a.map((v, idx) => Math.round(v + t * (b[idx] - v)));
      return `rgb(${mix.join(",")})`;
    }
  }
  return "#975a16";
}

export function FuiWheel({ value }: { value: number }) {
  const cx = 120; const cy = 120; const r1 = 62; const r2 = 104;
  const segments = [];
  for (let i = 0; i < 21; i++) {
    const a0 = (i / 21) * Math.PI * 2;
    const a1 = ((i + 1) / 21) * Math.PI * 2;
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const p = (r: number, a: number) => `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
    segments.push(
      <path key={i} d={`M ${p(r1, a0)} L ${p(r2, a0)} A ${r2} ${r2} 0 ${large} 1 ${p(r2, a1)} L ${p(r1, a1)} A ${r1} ${r1} 0 ${large} 0 ${p(r1, a0)} Z`}
        fill={fuiColor(i + 1)} stroke={i + 1 === value ? "#fff" : "rgba(0,0,0,0.25)"} strokeWidth={i + 1 === value ? 3 : 1} />
    );
  }
  return (
    <svg width={240} height={240} viewBox="0 0 240 240">
      {segments}
      <circle cx={cx} cy={cy} r={44} fill="#111114" />
      <text x={cx} y={cy - 2} textAnchor="middle" fontSize="26" fontWeight="800" fill="#38BDF8">{value}</text>
      <text x={cx} y={cy + 18} textAnchor="middle" fontSize="9" fill="#94A3B8">FOREL-ULE INDEX</text>
    </svg>
  );
}

export function Meter({ value, label, color = "#0284C7" }: { value: number; label: string; color?: string }) {
  return (
    <div>
      <div className="flex justify-between text-xs mb-1"><span className="text-slate-500 dark:text-slate-400">{label}</span><span className="font-mono">{Math.round(value)}%</span></div>
      <div className="h-2.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
        <motion.div className="h-full rounded-full" style={{ background: color }} initial={{ width: 0 }} animate={{ width: `${Math.min(100, Math.max(0, value))}%` }} transition={{ duration: 0.6 }} />
      </div>
    </div>
  );
}

export function StatCard({ title, value, sub, icon }: { title: string; value: string; sub?: string; icon?: React.ReactNode }) {
  return (
    <div className="card-pad">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{title}</p>
          <p className="text-3xl font-extrabold mt-1">{value}</p>
          {sub && <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{sub}</p>}
        </div>
        {icon && <div className="text-sky-600">{icon}</div>}
      </div>
    </div>
  );
}

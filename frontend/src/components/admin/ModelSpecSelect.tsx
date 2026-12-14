import { useMemo, useRef, useState } from "react";

export interface ModelOption {
  id: string;
  name?: string;
  vision?: boolean;
  structured_outputs?: boolean;
  provider?: string;
  pricing?: { prompt?: string; completion?: string };
  category?: string;
  modality?: string;
  capability_label?: string;
  health_status?: string | null;
  probe_latency_ms?: number | null;
  unavailable?: boolean;
  health?: { status?: string; latency_ms?: number | null } | null;
}

export function formatProbeLatency(ms?: number | null): string {
  if (ms === null || ms === undefined) return "";
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.round(ms)}ms`;
}

export function healthOf(m: ModelOption): { status: string; latencyMs: number | null; unavailable: boolean } {
  const status = m.health_status || m.health?.status || "";
  const latencyMs = m.probe_latency_ms ?? m.health?.latency_ms ?? null;
  return { status, latencyMs, unavailable: Boolean(m.unavailable) || status === "unavailable" };
}

function HealthDot({ m }: { m: ModelOption }) {
  const h = healthOf(m);
  if (!h.status) return null;
  const color =
    h.status === "working" ? "bg-emerald-500" :
    h.status === "slow" ? "bg-amber-500" :
    h.status === "rate_limited" ? "bg-yellow-400" :
    h.status === "non_chat" ? "bg-slate-400" :
    h.status === "unavailable" ? "bg-rose-500" :
    "bg-slate-300 dark:bg-slate-600";
  const lat = formatProbeLatency(h.latencyMs);
  return (
    <span className="inline-flex items-center gap-1 shrink-0" title={`Probe: ${h.status}${lat ? ` · ${lat}` : ""}`}>
      <span className={`w-2 h-2 rounded-full ${color}`} />
      {lat && <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400">{lat}</span>}
    </span>
  );
}

function pricePer1M(pricing?: { prompt?: string; completion?: string }): string {
  const p = Number(pricing?.prompt || 0);
  const c = Number(pricing?.completion || 0);
  if (!p && !c) return "";
  const fmt = (v: number) => (v * 1_000_000).toFixed(2);
  return `$${fmt(p)} / $${fmt(c)} per 1M tok`;
}

/**
 * Searchable model combobox: free-text input (custom IDs allowed) with a
 * dropdown of catalog models showing name, Vision / JSON-schema badges,
 * probe health dot + latency, [Unavailable] flags, and per-1M-token pricing.
 */
export function ModelSpecSelect({
  value,
  onChange,
  options,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  options: ModelOption[];
  placeholder?: string;
}) {
  const [open, setOpen] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const filtered = useMemo(() => {
    const q = value.trim().toLowerCase();
    const pool = q
      ? options.filter((m) => `${m.id} ${m.name || ""}`.toLowerCase().includes(q))
      : options;
    return pool.slice(0, 40);
  }, [options, value]);

  const exact = filtered.some((m) => m.id === value);
  const showCustom = value.trim().length > 0 && !exact;

  return (
    <div className="relative">
      <input
        ref={inputRef}
        className="input font-mono text-xs"
        value={value}
        onChange={(e) => { onChange(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        placeholder={placeholder || "Search models or type a custom model ID…"}
        autoComplete="off"
        spellCheck={false}
      />
      {open && (
        <div className="absolute z-30 mt-1 w-full max-h-72 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg">
          {showCustom && (
            <button type="button" className="w-full text-left px-3 py-2 text-xs font-mono hover:bg-slate-50 dark:hover:bg-slate-800 border-b border-slate-100 dark:border-slate-800"
              onMouseDown={(e) => { e.preventDefault(); onChange(value.trim()); setOpen(false); }}>
              Use custom ID: <b>{value.trim()}</b>
            </button>
          )}
          {filtered.map((m) => {
            const h = healthOf(m);
            return (
              <button key={`${m.provider || ""}:${m.id}`} type="button"
                className="w-full text-left px-3 py-2 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2"
                onMouseDown={(e) => { e.preventDefault(); onChange(m.id); setOpen(false); inputRef.current?.blur(); }}>
                <HealthDot m={m} />
                <span className="flex-1 min-w-0">
                  <span className="block text-xs font-semibold truncate">{m.name || m.id}</span>
                  <span className="block text-[11px] font-mono text-slate-500 dark:text-slate-400 truncate">
                    {m.id}{h.unavailable ? " [Unavailable]" : ""}
                  </span>
                </span>
                {m.capability_label && <span className="chip bg-slate-500/10 text-slate-600 dark:text-slate-300 border border-slate-500/25 !text-[10px]">{m.capability_label}</span>}
                {m.vision && <span className="chip bg-sky-500/15 text-sky-600 dark:text-sky-300 border border-sky-500/25 !text-[10px]">Vision</span>}
                {m.structured_outputs && <span className="chip bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-500/25 !text-[10px]">JSON</span>}
                {pricePer1M(m.pricing) && <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400 shrink-0">{pricePer1M(m.pricing)}</span>}
              </button>
            );
          })}
          {filtered.length === 0 && !showCustom && (
            <p className="px-3 py-2 text-xs text-slate-500 dark:text-slate-400">No catalog matches — type a custom model ID and it will be used as-is.</p>
          )}
        </div>
      )}
      <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
        Search the live catalog (health dot = last probe latency), or paste any custom model ID.
      </p>
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { Activity, CheckCircle2, ChevronDown, ChevronUp, Eye, FileText, KeyRound, Loader2, Play, Plus, ShieldCheck, ShieldX, Trash2, X, XCircle } from "lucide-react";
import { apiDelete, apiGet, apiPost, apiPut } from "../../api/client";
import { ModelSpecSelect, formatProbeLatency, type ModelOption } from "../../components/admin/ModelSpecSelect";
import { PageHeader, SurfaceCard } from "../../components/ui/primitives";
import { useToast } from "../../components/ui/toast";
import { formatDateTime } from "../../lib/format";

interface VaultEntry { id: number; provider: string; label: string; masked_key: string; is_active: boolean; created_by: string; last_tested_at?: string }
interface StructuredFallback { provider: string; model: string }
interface RouterCfg {
  active_provider: string; primary_model: string; fallback_models: string[];
  summary_provider: string; summary_model: string; summary_fallbacks: StructuredFallback[];
  vision_provider: string; vision_model: string; vision_fallbacks: StructuredFallback[];
  vision_enabled: boolean; temperature: number; max_tokens: number; regulatory_standard_default: string;
}
interface CatalogModel extends ModelOption { id: string; provider: string }
interface ProbeResult {
  provider: string; model: string; model_id?: string; category: string; status: string;
  latency_ms?: number | null; details?: string; probed_at?: string | null;
}
interface PipelinePhase { ok: boolean; latency_ms: number; message: string; model?: string }
interface PipelineTestResult {
  provider?: string; ok: boolean; auth_valid?: boolean;
  text?: PipelinePhase; vision?: PipelinePhase;
  models_count?: number; free_models_count?: number;
  latency_ms?: number; message?: string; error?: string;
}

const SF = (provider: string, models: string[]): StructuredFallback[] =>
  models.map((model) => ({ provider, model }));

function toStructured(raw: unknown, defaultProvider: string): StructuredFallback[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .map((e) => {
      if (typeof e === "string") return { provider: defaultProvider, model: e };
      const d = e as Record<string, unknown>;
      return {
        provider: String(d.provider || defaultProvider),
        model: String(d.model || d.model_id || d.id || ""),
      };
    })
    .filter((f) => f.model.trim().length > 0);
}

const VISION_PRESETS: { label: string; provider: string; model: string; fallbacks: StructuredFallback[] }[] = [
  { label: "Gemma 4 26B (free)", provider: "openrouter", model: "google/gemma-4-26b-a4b-it:free", fallbacks: SF("openrouter", ["google/gemma-4-31b-it:free", "openrouter/free"]) },
  { label: "Gemma 4 31B (free)", provider: "openrouter", model: "google/gemma-4-31b-it:free", fallbacks: SF("openrouter", ["google/gemma-4-26b-a4b-it:free", "openrouter/free"]) },
  { label: "OpenRouter Free Router", provider: "openrouter", model: "openrouter/free", fallbacks: SF("openrouter", ["google/gemma-4-26b-a4b-it:free", "google/gemma-4-31b-it:free"]) },
  { label: "Cosmos3 Nano (NVIDIA)", provider: "nvidia", model: "nvidia/cosmos3-nano-reasoner", fallbacks: SF("nvidia", ["google/paligemma"]) },
  { label: "PaliGemma (NVIDIA)", provider: "nvidia", model: "google/paligemma", fallbacks: SF("nvidia", ["nvidia/cosmos3-nano-reasoner"]) },
];

const SUMMARY_PRESETS: { label: string; provider: string; model: string; fallbacks: StructuredFallback[] }[] = [
  { label: "Gemma 4 31B (free)", provider: "openrouter", model: "google/gemma-4-31b-it:free", fallbacks: SF("openrouter", ["google/gemma-4-26b-a4b-it:free", "openrouter/free"]) },
  { label: "Gemma 4 26B (free)", provider: "openrouter", model: "google/gemma-4-26b-a4b-it:free", fallbacks: SF("openrouter", ["google/gemma-4-31b-it:free", "openrouter/free"]) },
  { label: "OpenRouter Free Router", provider: "openrouter", model: "openrouter/free", fallbacks: SF("openrouter", ["google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free"]) },
];

function normalizeCfg(data: Partial<RouterCfg> & Record<string, unknown>): RouterCfg {
  const legacyFallbacks = (data.fallback_models as string[] | undefined) || [];
  const summaryProvider = String(data.summary_provider || data.active_provider || "openrouter");
  const visionProvider = String(data.vision_provider || "openrouter");
  return {
    active_provider: String(data.active_provider || data.summary_provider || "openrouter"),
    primary_model: String(data.primary_model || data.summary_model || "google/gemma-4-31b-it:free"),
    fallback_models: legacyFallbacks,
    summary_provider: summaryProvider,
    summary_model: String(data.summary_model || data.primary_model || "google/gemma-4-31b-it:free"),
    summary_fallbacks: toStructured(data.summary_fallbacks, summaryProvider).length
      ? toStructured(data.summary_fallbacks, summaryProvider)
      : toStructured(legacyFallbacks, summaryProvider),
    vision_provider: visionProvider,
    vision_model: String(data.vision_model || "google/gemma-4-26b-a4b-it:free"),
    vision_fallbacks: toStructured(data.vision_fallbacks, visionProvider),
    vision_enabled: data.vision_enabled !== false && data.vision_provider !== "offline_only",
    temperature: typeof data.temperature === "number" ? data.temperature : 0.2,
    max_tokens: typeof data.max_tokens === "number" ? data.max_tokens : 1400,
    regulatory_standard_default: String(data.regulatory_standard_default || "WHO"),
  };
}

function FallbackEditor({ value, onChange, optionsByProvider, defaultProvider, addLabel }: {
  value: StructuredFallback[];
  onChange: (v: StructuredFallback[]) => void;
  optionsByProvider: Record<string, CatalogModel[]>;
  defaultProvider: string;
  addLabel: string;
}) {
  function move(i: number, dir: -1 | 1) {
    const j = i + dir;
    if (j < 0 || j >= value.length) return;
    const next = [...value];
    [next[i], next[j]] = [next[j], next[i]];
    onChange(next);
  }
  function setRow(i: number, patch: Partial<StructuredFallback>) {
    const next = value.map((row, xi) => (xi === i ? { ...row, ...patch } : row));
    onChange(next);
  }
  function add() {
    const prov = defaultProvider === "nvidia" ? "nvidia" : "openrouter";
    const first = (optionsByProvider[prov] || [])[0]?.id || "";
    onChange([...value, { provider: prov, model: first }]);
  }
  return (
    <div>
      <div className="space-y-2">
        {value.length === 0 && <p className="text-xs text-slate-500 dark:text-slate-400">No fallbacks configured — the provider default chain, then the offline expert engine, take over on failure.</p>}
        {value.map((row, i) => (
          <div key={i} className="flex items-center gap-2">
            <span className="text-xs font-mono text-slate-500 dark:text-slate-400 w-5 shrink-0">{i + 1}.</span>
            <select
              className="input !w-auto text-xs shrink-0"
              value={row.provider}
              aria-label={`Fallback ${i + 1} provider`}
              onChange={(e) => {
                const prov = e.target.value;
                const opts = optionsByProvider[prov] || [];
                const model = opts.some((m) => m.id === row.model) ? row.model : (opts[0]?.id || "");
                setRow(i, { provider: prov, model });
              }}
            >
              <option value="openrouter">OpenRouter</option>
              <option value="nvidia">NVIDIA NIM</option>
            </select>
            <div className="flex-1 min-w-0">
              <ModelSpecSelect
                value={row.model}
                onChange={(v) => setRow(i, { model: v })}
                options={optionsByProvider[row.provider] || []}
                placeholder="Select a provider-filtered model…"
              />
            </div>
            <button type="button" className="btn-ghost !px-1.5 !py-1.5 shrink-0" aria-label={`Move fallback ${i + 1} earlier`} disabled={i === 0} onClick={() => move(i, -1)}><ChevronUp size={14} /></button>
            <button type="button" className="btn-ghost !px-1.5 !py-1.5 shrink-0" aria-label={`Move fallback ${i + 1} later`} disabled={i === value.length - 1} onClick={() => move(i, 1)}><ChevronDown size={14} /></button>
            <button type="button" className="btn-ghost !px-1.5 !py-1.5 shrink-0 text-rose-500" aria-label={`Remove fallback ${i + 1}`} onClick={() => onChange(value.filter((_, xi) => xi !== i))}><X size={14} /></button>
          </div>
        ))}
      </div>
      <button type="button" className="btn-ghost text-xs mt-2" onClick={add}><Plus size={14} /> {addLabel}</button>
    </div>
  );
}

function PhaseBadge({ label, phase, icon }: { label: string; phase?: PipelinePhase; icon: React.ReactNode }) {
  const ok = Boolean(phase?.ok);
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums ${ok ? "bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400" : "bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400"}`}>
      {ok ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
      {icon} {label} {phase ? `· ${Math.round(phase.latency_ms || 0)} ms` : "· not run"}
    </span>
  );
}

function probeBadge(status: string, latencyMs?: number | null): { label: string; classes: string } {
  const lat = formatProbeLatency(latencyMs);
  switch (status) {
    case "working":
      return { label: `Working${lat ? ` (${lat})` : ""}`, classes: "bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400" };
    case "slow":
      return { label: `Slow${lat ? ` (${lat})` : ""}`, classes: "bg-amber-50 text-amber-700 border border-amber-200 dark:bg-amber-500/15 dark:text-amber-400" };
    case "rate_limited":
      return { label: "Rate-Limited (429 — Temporary)", classes: "bg-yellow-50 text-yellow-700 border border-yellow-200 dark:bg-yellow-500/15 dark:text-yellow-300" };
    case "non_chat":
      return { label: "Audio / Embed Only", classes: "bg-slate-100 text-slate-600 border border-slate-200 dark:bg-white/[0.06] dark:text-slate-300 dark:border-white/10" };
    case "unavailable":
      return { label: "Flagged / Unavailable (404 / 410 EOL)", classes: "bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400" };
    case "skipped_no_key":
      return { label: "No Key Stored", classes: "bg-slate-100 text-slate-600 border border-slate-200 dark:bg-white/[0.06] dark:text-slate-300 dark:border-white/10" };
    default:
      return { label: status || "Unknown", classes: "bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400" };
  }
}

export function AiControlPage() {
  const toast = useToast();
  const [vault, setVault] = useState<VaultEntry[]>([]);
  const [label, setLabel] = useState("");
  const [provider, setProvider] = useState<"openrouter" | "nvidia">("openrouter");
  const [apiKey, setApiKey] = useState("");
  const [cfg, setCfg] = useState<RouterCfg | null>(null);
  const [catalog, setCatalog] = useState<CatalogModel[]>([]);
  const [catalogSource, setCatalogSource] = useState("");
  const [testResults, setTestResults] = useState<Record<number, PipelineTestResult>>({});
  const [testingId, setTestingId] = useState<number | null>(null);
  const [probeResults, setProbeResults] = useState<ProbeResult[]>([]);
  const [probing, setProbing] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadVault = useCallback(() => {
    apiGet<VaultEntry[]>("/api/admin/vault").then(setVault).catch(() => undefined);
  }, []);

  const loadCatalog = useCallback(() => {
    apiGet<{ source: string; models: CatalogModel[] }>("/api/admin/model-catalog?provider=all")
      .then((d) => { setCatalog(d.models); setCatalogSource(d.source); }).catch(() => undefined);
  }, []);

  const loadProbeHealth = useCallback(() => {
    apiGet<{ results: ProbeResult[] }>("/api/admin/vault/probe-health")
      .then((d) => setProbeResults(d.results || [])).catch(() => undefined);
  }, []);

  useEffect(() => {
    loadVault();
    loadCatalog();
    loadProbeHealth();
    apiGet<RouterCfg>("/api/admin/router-config").then((d) => setCfg(normalizeCfg(d as unknown as Record<string, unknown>))).catch(() => undefined);
  }, [loadVault, loadCatalog, loadProbeHealth]);

  async function addKey(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setMsg("");
    try {
      const defaultLabel = provider === "openrouter" ? "OpenRouter Key" : "NVIDIA NIM Key";
      await apiPost("/api/admin/vault", { provider, label: label.trim() || defaultLabel, api_key: apiKey });
      setApiKey(""); setLabel("");
      setMsg("Key encrypted (Fernet AES) and stored — plaintext is never returned by the API. Use Test Key (Text + Vision) to verify it live.");
      toast("Key encrypted & saved to the vault.");
      loadVault();
    } catch (err) { setError(err instanceof Error ? err.message : "Failed to save key"); }
  }

  async function testKey(entry: VaultEntry) {
    setTestingId(entry.id);
    try {
      const res = await apiPost<PipelineTestResult>("/api/admin/vault/test-pipeline", {
        provider: entry.provider, vault_id: entry.id,
      });
      setTestResults((prev) => ({ ...prev, [entry.id]: res }));
      loadVault();
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [entry.id]: {
          ok: false, auth_valid: false,
          text: { ok: false, latency_ms: 0, message: err instanceof Error ? err.message : "Test failed" },
          vision: { ok: false, latency_ms: 0, message: "" },
          message: err instanceof Error ? err.message : "Test failed",
        },
      }));
    } finally { setTestingId(null); }
  }

  const QUICK_PRESETS: { label: string; apply: Partial<RouterCfg> }[] = [
    {
      label: "Fast & Free Tier",
      apply: {
        vision_provider: "openrouter", vision_model: "google/gemma-4-26b-a4b-it:free",
        vision_fallbacks: SF("openrouter", ["google/gemma-4-31b-it:free", "openrouter/free"]), vision_enabled: true,
        summary_provider: "openrouter", summary_model: "google/gemma-4-31b-it:free",
        summary_fallbacks: SF("openrouter", ["google/gemma-4-26b-a4b-it:free", "openrouter/free"]),
      },
    },
    {
      label: "Balanced Vision + Triage",
      apply: {
        vision_provider: "openrouter", vision_model: "google/gemma-4-31b-it:free",
        vision_fallbacks: SF("openrouter", ["google/gemma-4-26b-a4b-it:free", "openrouter/free"]), vision_enabled: true,
        summary_provider: "openrouter", summary_model: "google/gemma-4-26b-a4b-it:free",
        summary_fallbacks: SF("openrouter", ["google/gemma-4-31b-it:free", "openrouter/free"]),
      },
    },
    {
      label: "Offline Parity Preferred",
      apply: {
        vision_provider: "offline_only", vision_enabled: false,
        summary_provider: "offline_only",
      },
    },
  ];

  function applyPreset(preset: (typeof QUICK_PRESETS)[number]) {
    if (!cfg) return;
    setCfg({ ...cfg, ...preset.apply });
    setMsg(`Preset "${preset.label}" applied — review both stages, then Save Router Config.`);
    setError("");
  }

  function applyVisionPreset(p: (typeof VISION_PRESETS)[number]) {
    if (!cfg) return;
    setCfg({ ...cfg, vision_provider: p.provider, vision_model: p.model, vision_fallbacks: p.fallbacks, vision_enabled: true });
  }

  function applySummaryPreset(p: (typeof SUMMARY_PRESETS)[number]) {
    if (!cfg) return;
    setCfg({ ...cfg, summary_provider: p.provider, summary_model: p.model, summary_fallbacks: p.fallbacks });
  }

  async function revokeKey(id: number) {
    try {
      await apiDelete(`/api/admin/vault/${id}`);
      setMsg("Key revoked and removed from the vault.");
      toast("Key revoked and removed from the vault.");
      loadVault();
    } catch (err) { setError(err instanceof Error ? err.message : "Revoke failed"); }
  }

  async function saveConfig() {
    if (!cfg) return;
    setBusy(true); setError(""); setMsg("");
    try {
      const summaryFallbacks = (cfg.summary_fallbacks || []).filter((f) => f.model.trim());
      const visionFallbacks = (cfg.vision_fallbacks || []).filter((f) => f.model.trim());
      const updated = await apiPut<RouterCfg>("/api/admin/router-config", {
        active_provider: cfg.summary_provider,
        primary_model: cfg.summary_model,
        fallback_models_json: JSON.stringify(summaryFallbacks.map((f) => f.model)),
        summary_provider: cfg.summary_provider,
        summary_model: cfg.summary_model,
        summary_fallbacks: summaryFallbacks,
        summary_fallbacks_json: JSON.stringify(summaryFallbacks),
        vision_provider: cfg.vision_provider,
        vision_model: cfg.vision_model,
        vision_fallbacks: visionFallbacks,
        vision_fallbacks_json: JSON.stringify(visionFallbacks),
        vision_enabled: cfg.vision_provider === "offline_only" ? false : cfg.vision_enabled,
        temperature: cfg.temperature,
        max_tokens: cfg.max_tokens,
        regulatory_standard_default: cfg.regulatory_standard_default,
      });
      setCfg(normalizeCfg(updated as unknown as Record<string, unknown>));
      setMsg("Router configuration saved — dual-stage chains updated.");
      toast("Router configuration saved.");
    } catch (err) { setError(err instanceof Error ? err.message : "Save failed"); }
    finally { setBusy(false); }
  }

  async function runProbe() {
    setProbing(true); setError(""); setMsg("");
    try {
      const res = await apiPost<{ results: ProbeResult[]; count: number; message?: string }>("/api/admin/vault/probe-models", {});
      setProbeResults(res.results || []);
      setMsg(res.message || `Probed ${res.count} model(s) — health cached for routing and dropdowns.`);
      toast(`Probe complete — ${res.count} model(s) health-cached.`);
      loadCatalog();
    } catch (err) { setError(err instanceof Error ? err.message : "Model probe failed"); }
    finally { setProbing(false); }
  }

  const isChatModel = (m: CatalogModel) => !m.modality || m.modality === "chat";
  const orModels = catalog.filter((m) => m.provider === "openrouter");
  const nvModels = catalog.filter((m) => m.provider === "nvidia");
  const orChatModels = orModels.filter(isChatModel);
  const nvChatModels = nvModels.filter(isChatModel);
  const fallbackOptions = { openrouter: orChatModels, nvidia: nvChatModels };
  const visionOffline = cfg?.vision_provider === "offline_only";
  const summaryOffline = cfg?.summary_provider === "offline_only";

  return (
    <div className="space-y-6">
      <PageHeader title="AI Vault & Router" subtitle="Encrypted provider keys and the auditable dual-stage model routing chain." />
      {msg && <p className="text-sm text-emerald-700 dark:text-emerald-300 bg-emerald-500/10 border border-emerald-400/30 rounded-xl px-4 py-2.5">{msg}</p>}
      {error && <p className="text-sm text-rose-600 dark:text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-4 py-2.5">{error}</p>}

      <div className="grid xl:grid-cols-2 gap-6 items-start">
        <SurfaceCard id="admin-vault-section" title={<span className="flex items-center gap-2"><KeyRound size={18} className="text-[#0284C7]" /> Encrypted API Key Vault</span>} subtitle="Fernet AES-256 at rest · masked keys only · master key lives in the server .env">
          <form onSubmit={(e) => void addKey(e)} className="space-y-3">
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="vault-provider">Provider</label>
                <select id="vault-provider" className="input" value={provider} onChange={(e) => setProvider(e.target.value as "openrouter" | "nvidia")}>
                  <option value="openrouter">OpenRouter</option>
                  <option value="nvidia">NVIDIA NIM</option>
                </select>
              </div>
              <div>
                <label className="label" htmlFor="vault-label">Label (optional)</label>
                <input id="vault-label" className="input" value={label} onChange={(e) => setLabel(e.target.value)} placeholder={provider === "openrouter" ? "OpenRouter Key" : "NVIDIA NIM Key"} />
              </div>
            </div>
            <div>
              <label className="label" htmlFor="vault-key">API key</label>
              <input
                id="vault-key"
                className="input font-mono text-xs"
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                required
                autoComplete="off"
                placeholder="Paste once — stored Fernet-encrypted, never shown again"
              />
            </div>
            <button type="submit" className="btn-primary w-full justify-center"><Plus size={16} /> Encrypt &amp; Save</button>
          </form>

          <h4 className="font-semibold text-sm tracking-tight mt-6 mb-3 text-[#0F172A] dark:text-slate-50">Active Keys</h4>
          <div className="space-y-2">
            {vault.map((v) => {
              const test = testResults[v.id];
              const modelsDetected = test ? (test.free_models_count ?? test.models_count ?? 0) : null;
              return (
                <div key={v.id} className="rounded-xl border border-slate-200 dark:border-white/[0.08] px-3.5 py-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`chip ${v.is_active ? "bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400" : "bg-slate-50 text-slate-500 border border-slate-200 dark:bg-white/[0.06] dark:text-slate-400"}`}>
                      {v.is_active ? "Active" : "Inactive"}
                    </span>
                    <span className="chip bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25">{v.provider}</span>
                    <span className="font-medium">{v.label}</span>
                    <span className="font-mono text-xs text-slate-500 dark:text-slate-400">{v.masked_key}</span>
                    <span className="ml-auto flex items-center gap-1.5">
                      <button type="button" className="btn-primary !px-2.5 !py-1.5 text-xs" disabled={testingId === v.id} onClick={() => void testKey(v)}>
                        {testingId === v.id ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />} Test Key (Text + Vision)
                      </button>
                      {!v.is_active && (
                        <button type="button" className="btn-ghost !px-2.5 !py-1.5 text-xs" onClick={() => { void apiPost(`/api/admin/vault/${v.id}/activate`).then(loadVault); }}>
                          Activate
                        </button>
                      )}
                      <button type="button" className="btn-ghost !px-2.5 !py-1.5 text-xs text-rose-500" onClick={() => void revokeKey(v.id)} aria-label={`Revoke ${v.label}`}>
                        <Trash2 size={13} /> Revoke
                      </button>
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 mt-2 text-xs">
                    {v.last_tested_at && <span className="text-slate-500 dark:text-slate-400">Last tested {formatDateTime(v.last_tested_at)}</span>}
                    {test && (
                      <>
                        <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${test.auth_valid ? "bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400" : "bg-rose-50 text-rose-600 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-400"}`}>
                          {test.auth_valid ? <ShieldCheck size={12} /> : <ShieldX size={12} />} Auth Valid {test.auth_valid ? "✓" : "✗"}
                        </span>
                        <PhaseBadge label="Text Ping" phase={test.text} icon={<FileText size={12} />} />
                        <PhaseBadge label="Vision Ping" phase={test.vision} icon={<Eye size={12} />} />
                        <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25">
                          Detected Free/Active Models: {modelsDetected}
                        </span>
                      </>
                    )}
                  </div>
                  {test && (test.message || test.error) && (
                    <p className={`text-xs mt-2 ${test.ok ? "text-emerald-700 dark:text-emerald-300" : "text-rose-600 dark:text-rose-300"}`}>
                      {test.message || test.error}
                    </p>
                  )}
                </div>
              );
            })}
            {vault.length === 0 && (
              <p className="text-sm text-slate-500 dark:text-slate-400">No keys stored. AquaLens runs on the built-in offline regulatory engine until a key is added.</p>
            )}
          </div>
        </SurfaceCard>

        <SurfaceCard id="admin-router-section" title="AI Model Router Configuration" subtitle={`Catalog source: ${catalogSource || "loading…"} · ${catalog.length} models available · free models only — paid IDs are rejected`}>
          {cfg ? (
            <div className="space-y-5">
              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="label" htmlFor="router-standard">Default regulatory standard</label>
                  <select id="router-standard" className="input" value={cfg.regulatory_standard_default} onChange={(e) => setCfg({ ...cfg, regulatory_standard_default: e.target.value })}>
                    <option>WHO</option><option>BIS</option><option>EPA</option><option>CPCB</option>
                  </select>
                </div>
                <div>
                  <span className="label">Quick presets</span>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {QUICK_PRESETS.map((p) => (
                      <button key={p.label} type="button" className="btn-ghost !py-1.5 text-xs" onClick={() => applyPreset(p)}>{p.label}</button>
                    ))}
                  </div>
                </div>
              </div>

              <section aria-label="Stage 1 vision routing" className="rounded-xl border border-slate-200 dark:border-white/[0.08] p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="font-semibold text-sm tracking-tight text-[#0F172A] dark:text-slate-50">Stage 1 · Vision Inspection</h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">The cloud VLM examines the photo first (cross-provider failover to the other free chain when a key exists).</p>
                  </div>
                  <div className="shrink-0 text-right">
                    <span className="label block">Vision enabled</span>
                    <button
                      type="button" role="switch" aria-checked={cfg.vision_enabled && !visionOffline} disabled={visionOffline}
                      aria-label="Toggle vision stage"
                      onClick={() => setCfg({ ...cfg, vision_enabled: !cfg.vision_enabled })}
                      className={`w-11 h-6 rounded-full p-0.5 transition-colors ${cfg.vision_enabled && !visionOffline ? "bg-[#0284C7]" : "bg-slate-300 dark:bg-slate-700"} ${visionOffline ? "opacity-50 cursor-not-allowed" : ""}`}
                    >
                      <span className={`block w-5 h-5 rounded-full bg-white shadow transition-transform ${cfg.vision_enabled && !visionOffline ? "translate-x-5" : "translate-x-0"}`} />
                    </button>
                  </div>
                </div>
                <div>
                  <label className="label" htmlFor="vision-provider">Vision provider</label>
                  <select
                    id="vision-provider" className="input" value={cfg.vision_provider}
                    onChange={(e) => {
                      const next = e.target.value;
                      const pool = (next === "nvidia" ? nvModels : orModels).filter((m) => m.vision !== false && isChatModel(m));
                      setCfg({
                        ...cfg, vision_provider: next,
                        vision_model: pool.some((m) => m.id === cfg.vision_model) ? cfg.vision_model : (pool[0]?.id || cfg.vision_model),
                        vision_enabled: next === "offline_only" ? false : true,
                      });
                    }}
                  >
                    <option value="nvidia">NVIDIA NIM</option>
                    <option value="openrouter">OpenRouter</option>
                    <option value="offline_only">Offline Only</option>
                  </select>
                </div>
                <div className={visionOffline ? "opacity-50 pointer-events-none" : ""}>
                  <label className="label">Vision model</label>
                  <ModelSpecSelect
                    value={cfg.vision_model}
                    onChange={(v) => setCfg({ ...cfg, vision_model: v })}
                    options={(cfg.vision_provider === "nvidia" ? nvChatModels : orChatModels).filter((m) => m.vision !== false)}
                    placeholder={cfg.vision_provider === "nvidia" ? "e.g. nvidia/cosmos3-nano-reasoner" : "e.g. google/gemma-4-26b-a4b-it:free"}
                  />
                  <span className="label mt-2">Verified free vision presets</span>
                  <div className="flex flex-wrap gap-1.5">
                    {VISION_PRESETS.map((p) => (
                      <button
                        key={`${p.provider}:${p.model}`} type="button"
                        className="btn-ghost !py-1.5 text-xs"
                        aria-pressed={cfg.vision_model === p.model && cfg.vision_provider === p.provider}
                        onClick={() => applyVisionPreset(p)}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                  <div className="mt-3">
                    <span className="label">Vision fallback chain</span>
                    <FallbackEditor
                      value={cfg.vision_fallbacks || []}
                      onChange={(v) => setCfg({ ...cfg, vision_fallbacks: v })}
                      optionsByProvider={fallbackOptions}
                      defaultProvider={cfg.vision_provider === "nvidia" ? "nvidia" : "openrouter"}
                      addLabel="+ Add Vision Fallback"
                    />
                  </div>
                </div>
                {visionOffline && (
                  <p className="text-xs text-slate-500 dark:text-slate-400">Local Offline Only — Stage 1 is skipped entirely; OpenCV + the trained offline Visual ML carry the visual evidence.</p>
                )}
              </section>

              <section aria-label="Stage 2 summary routing" className="rounded-xl border border-slate-200 dark:border-white/[0.08] p-4 space-y-3">
                <div>
                  <h3 className="font-semibold text-sm tracking-tight text-[#0F172A] dark:text-slate-50">Stage 2 · Report &amp; Summary</h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Synthesizes the citizen/researcher report and precaution letter from verified machine outputs.</p>
                </div>
                <div>
                  <label className="label" htmlFor="summary-provider">Summary provider</label>
                  <select
                    id="summary-provider" className="input" value={cfg.summary_provider}
                    onChange={(e) => {
                      const next = e.target.value;
                      const pool = next === "nvidia" ? nvChatModels : orChatModels;
                      setCfg({
                        ...cfg, summary_provider: next,
                        summary_model: pool.some((m) => m.id === cfg.summary_model) ? cfg.summary_model : (pool[0]?.id || cfg.summary_model),
                      });
                    }}
                  >
                    <option value="openrouter">OpenRouter</option>
                    <option value="nvidia">NVIDIA NIM</option>
                    <option value="offline_only">Offline Only</option>
                  </select>
                </div>
                <div className={summaryOffline ? "opacity-50 pointer-events-none" : ""}>
                  <label className="label">Summary model</label>
                  <ModelSpecSelect
                    value={cfg.summary_model}
                    onChange={(v) => setCfg({ ...cfg, summary_model: v })}
                    options={cfg.summary_provider === "nvidia" ? nvChatModels : orChatModels}
                    placeholder={cfg.summary_provider === "nvidia" ? "e.g. minimaxai/minimax-m3.1-flash" : "e.g. google/gemma-4-31b-it:free"}
                  />
                  <span className="label mt-2">Verified free summary presets</span>
                  <div className="flex flex-wrap gap-1.5">
                    {SUMMARY_PRESETS.map((p) => (
                      <button
                        key={`${p.provider}:${p.model}`} type="button"
                        className="btn-ghost !py-1.5 text-xs"
                        aria-pressed={cfg.summary_model === p.model && cfg.summary_provider === p.provider}
                        onClick={() => applySummaryPreset(p)}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                  <div className="mt-3">
                    <span className="label">Summary fallback chain</span>
                    <FallbackEditor
                      value={cfg.summary_fallbacks || []}
                      onChange={(v) => setCfg({ ...cfg, summary_fallbacks: v })}
                      optionsByProvider={fallbackOptions}
                      defaultProvider={cfg.summary_provider === "nvidia" ? "nvidia" : "openrouter"}
                      addLabel="+ Add Summary Fallback"
                    />
                  </div>
                </div>
                {summaryOffline && (
                  <p className="text-xs text-slate-500 dark:text-slate-400">Offline Expert Parity Engine — reports are synthesized locally from deterministic CV, Visual ML, and regulatory evidence. The chain above is retained for when you re-enable a cloud provider.</p>
                )}
              </section>

              <div className="grid sm:grid-cols-2 gap-4 items-end">
                <div>
                  <label className="label">Temperature · <span className="tabular-nums">{cfg.temperature.toFixed(2)}</span></label>
                  <input type="range" min={0} max={1} step={0.05} className="w-full accent-[#0284C7]" value={cfg.temperature} onChange={(e) => setCfg({ ...cfg, temperature: Number(e.target.value) })} />
                </div>
                <div>
                  <label className="label" htmlFor="router-max-tokens">Max Tokens</label>
                  <input id="router-max-tokens" type="number" min={128} max={8192} className="input tabular-nums" value={cfg.max_tokens} onChange={(e) => setCfg({ ...cfg, max_tokens: Number(e.target.value) })} />
                </div>
              </div>

              <button type="button" className="btn-primary w-full justify-center" disabled={busy} onClick={() => void saveConfig()}>
                {busy ? <Loader2 className="animate-spin" size={16} /> : null} Save Router Config
              </button>
            </div>
          ) : (
            <p className="text-sm text-slate-500 dark:text-slate-400">Loading router configuration…</p>
          )}
        </SurfaceCard>
      </div>

      <SurfaceCard
        title={<span className="flex items-center gap-2"><Activity size={18} className="text-[#0284C7]" /> Live Model Prober</span>}
        subtitle="Pings every registered model with the stored keys (vision: 128×128 JPEG @ 45s · text: structured JSON @ 30s). Results are cached in SQLite — dropdowns show ● health + latency, and unavailable models are skipped by routing."
      >
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <button type="button" className="btn-primary" disabled={probing} onClick={() => void runProbe()}>
            {probing ? <Loader2 className="animate-spin" size={16} /> : <Activity size={16} />}
            {probing ? "Probing all models… (vision 45s / text 30s timeouts)" : "Probe All Models"}
          </button>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            {probeResults.length ? `${probeResults.length} model(s) probed — latest cached results below.` : "No probe run yet this session."}
          </span>
        </div>
        {probeResults.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-white/10">
                  <th className="py-2 pr-3 font-medium">Provider</th>
                  <th className="py-2 pr-3 font-medium">Model ID</th>
                  <th className="py-2 pr-3 font-medium">Category</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 pr-3 font-medium">Response Time</th>
                  <th className="py-2 font-medium">Details</th>
                </tr>
              </thead>
              <tbody>
                {probeResults.map((r) => {
                  const badge = probeBadge(r.status, r.latency_ms);
                  return (
                    <tr key={`${r.provider}:${r.model}`} className="border-b border-slate-100 dark:border-white/[0.06] align-top">
                      <td className="py-2.5 pr-3 whitespace-nowrap">{r.provider === "nvidia" ? "NVIDIA NIM" : "OpenRouter"}</td>
                      <td className="py-2.5 pr-3 font-mono text-xs">{r.model}{r.status === "unavailable" ? " [Unavailable]" : ""}</td>
                      <td className="py-2.5 pr-3 whitespace-nowrap capitalize">{r.category}</td>
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${badge.classes}`}>{badge.label}</span>
                      </td>
                      <td className="py-2.5 pr-3 whitespace-nowrap tabular-nums font-mono text-xs">{formatProbeLatency(r.latency_ms) || "—"}</td>
                      <td className="py-2.5 text-xs text-slate-500 dark:text-slate-400">{r.details || ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </SurfaceCard>
    </div>
  );
}

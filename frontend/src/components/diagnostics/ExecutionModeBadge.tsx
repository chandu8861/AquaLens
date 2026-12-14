import { humanModel } from "../../lib/format";
import type { InspectionRecord } from "../../types";

interface ExecutionMode {
  online: boolean;
  providerLabel: string;
  label: string;
  title: string;
}

const PROVIDER_LABELS: Record<string, string> = {
  openrouter: "OpenRouter",
  nvidia: "NVIDIA",
};

/**
 * Derive how a specific scan was executed from its persisted `model_used`
 * ("openrouter:<model>" / "nvidia:<model>" for cloud, the Local AI label for
 * offline) and, when present (fresh scan response), `triage_meta`
 * (provider / fallback_used).
 */
export function executionModeOf(record: Pick<InspectionRecord, "model_used" | "triage_meta">): ExecutionMode {
  const meta = (record.triage_meta || {}) as Record<string, unknown>;
  const metaProvider = String(meta.provider || "").toLowerCase();
  const modelUsed = String(record.model_used || "");
  const prefix = modelUsed.includes(":") ? modelUsed.split(":")[0].toLowerCase() : "";
  const cloudProvider = [metaProvider, prefix].find((p) => p === "openrouter" || p === "nvidia") || "";

  if (meta.fallback_used) {
    const attempted = PROVIDER_LABELS[cloudProvider];
    return {
      online: false,
      providerLabel: "Local AI",
      label: "⚡ Analyzed Offline (Local AI Parity Engine)",
      title: attempted
        ? `Cloud AI (${attempted}) was unavailable or rate-limited — seamlessly handled by the Local AI Parity Engine.`
        : "Offline mode — analyzed entirely by the Local AI Parity Engine on this server.",
    };
  }
  if (cloudProvider) {
    const providerLabel = PROVIDER_LABELS[cloudProvider];
    const visionProvider = String(meta.vision_provider || "").toLowerCase();
    const visionNote = visionProvider && visionProvider !== cloudProvider
      ? ` · vision via ${PROVIDER_LABELS[visionProvider] || visionProvider}`
      : "";
    return {
      online: true,
      providerLabel,
      label: `🌐 Analyzed Online (${providerLabel})`,
      title: `Cloud AI analysis${modelUsed ? ` · ${humanModel(modelUsed)}` : ""}${visionNote}`,
    };
  }
  return {
    online: false,
    providerLabel: "Local AI",
    label: "⚡ Analyzed Offline (Local AI Parity Engine)",
    title: `Analyzed locally by the AquaLens Local AI Engine (Offline Parity)${modelUsed ? ` · ${humanModel(modelUsed)}` : ""} — no cloud model was used for this scan.`,
  };
}

export function ExecutionModeBadge({ record }: { record: Pick<InspectionRecord, "model_used" | "triage_meta"> }) {
  const mode = executionModeOf(record);
  return (
    <span
      className={`chip border mt-3 ${mode.online
        ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30"
        : "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30"}`}
      title={mode.title}
    >
      {mode.label}
    </span>
  );
}

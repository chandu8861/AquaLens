"""Dual-stage free AI pipeline: Stage A vision inspection (NVIDIA NIM /
OpenRouter free VLMs, cross-provider failover) feeding Stage B report &
summary synthesis (free text models), with a deterministic offline expert
engine as the final fallback. Strict free-only guard: no paid models, so a
zero-credit key can never trigger HTTP 402."""

import asyncio
import base64
import io
import json
import logging
import re
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..core.redaction import redact
from ..core.vault import decrypt_secret
from .offline_triage_engine import OFFLINE_MODEL_LABEL

logger = logging.getLogger(__name__)

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"

# Free VLMs routinely take 8-25s on cold start; vision gets 45s, summary 30s.
VISION_TIMEOUT_SECONDS = 45.0
SUMMARY_TIMEOUT_SECONDS = 30.0
FAILOVER_RETRY_DELAY_SECONDS = 1.5
# Hard stage budgets so a live scan (vision + summary) always finishes well
# under a minute: attempts share one deadline instead of each getting a full
# timeout, and each stage tries at most a handful of candidates.
VISION_STAGE_BUDGET_SECONDS = 25.0
SUMMARY_STAGE_BUDGET_SECONDS = 20.0
VISION_MAX_ATTEMPTS = 6
SUMMARY_MAX_ATTEMPTS = 4
VISION_ATTEMPT_TIMEOUT_SECONDS = 10.0
SUMMARY_ATTEMPT_TIMEOUT_SECONDS = 10.0
MAX_IMAGE_EDGE = 768
MAX_IMAGE_BYTES = 120 * 1024

OPENROUTER_VISION_CHAIN = ["google/gemma-4-26b-a4b-it:free", "google/gemma-4-31b-it:free", "openrouter/free"]
NVIDIA_VISION_CHAIN = [
    "nvidia/cosmos3-nano-reasoner", "google/paligemma",
    "nvidia/ising-calibration-1.5-31b", "nvidia/ising-calibration-1-35b-a3b",
]
OPENROUTER_SUMMARY_CHAIN = [
    "google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free", "openrouter/free",
    "recursive/flint-latest:free", "perplexity/decider-flash-latest:free",
    "perplexity/decider-latest:free", "antdigital/lingdt-decision-fast-1.0:free",
    "respan/span-01-lite:free",
]
# No hard-coded NVIDIA text slug as a *tested* default: live discovery picks
# the text model that actually exists on the account (see test_nvidia_pipeline).
# This curated fallback is only used when live discovery is unavailable.
NVIDIA_SUMMARY_CHAIN = ["minimaxai/minimax-m3.1-flash"]  # live-verified working (nemotron-70b hit EOL 410 on 2026-11-15)

VISION_CHAINS = {"openrouter": OPENROUTER_VISION_CHAIN, "nvidia": NVIDIA_VISION_CHAIN}
SUMMARY_CHAINS = {"openrouter": OPENROUTER_SUMMARY_CHAIN, "nvidia": NVIDIA_SUMMARY_CHAIN}
PROVIDERS = ("openrouter", "nvidia")

# All 13 specified OpenRouter free models (3 vision + 8 summary incl. overlap
# + 5 specialized non-chat). Union = 13 unique IDs.
OPENROUTER_VISION_MODELS = list(OPENROUTER_VISION_CHAIN)
OPENROUTER_SUMMARY_MODELS = list(OPENROUTER_SUMMARY_CHAIN)
OPENROUTER_SPECIALIZED_MODELS = [
    "nvidia/nemotron-3.5-embed-1b:free",
    "fish-audio/transcribe-2-pro:free",
    "fish-audio/s3-pro:free",
    "fish-audio/s2.1-pro-free",
    "heygen/heygen-voice-turbo:free",
]
OPENROUTER_FREE_MODELS = list(dict.fromkeys(
    OPENROUTER_VISION_MODELS + OPENROUTER_SUMMARY_MODELS + OPENROUTER_SPECIALIZED_MODELS))
NVIDIA_SPECIFIED_VISION_MODELS = list(NVIDIA_VISION_CHAIN)
NON_CHAT_MODELS = frozenset(OPENROUTER_SPECIALIZED_MODELS)
_SPECIALIZED_LABELS = {
    "nvidia/nemotron-3.5-embed-1b:free": "Multimodal Embedding",
    "fish-audio/transcribe-2-pro:free": "Speech-to-Text",
    "fish-audio/s3-pro:free": "Text-to-Speech",
    "fish-audio/s2.1-pro-free": "Text-to-Speech",
    "heygen/heygen-voice-turbo:free": "Text-to-Speech",
}

PAID_MODELS = frozenset({
    "openai/gpt-4o-mini", "openai/gpt-4o", "openai/gpt-4o-2024-11-20",
    "anthropic/claude-sonnet-4", "anthropic/claude-3.5-haiku", "anthropic/claude-3-5-sonnet",
    "google/gemini-2.0-flash-001", "google/gemini-2.5-pro", "google/gemini-1.5-pro",
    "openrouter/auto",
})

def _or_entry(model_id: str, name: str, *, vision: bool, category: str, modality: str = "chat",
              structured: bool = False, context_length: int | None = None) -> dict:
    return {
        "id": model_id, "name": name, "vision": vision, "structured_outputs": structured,
        "context_length": context_length, "pricing": {}, "provider": "openrouter",
        "category": category, "modality": modality,
        "capability_label": _SPECIALIZED_LABELS.get(model_id, ""),
    }


OFFLINE_OPENROUTER_CATALOG = [
    _or_entry("google/gemma-4-26b-a4b-it:free", "Gemma 4 26B A4B (free)", vision=True, category="vision", context_length=262144),
    _or_entry("google/gemma-4-31b-it:free", "Gemma 4 31B (free)", vision=True, category="vision+summary", context_length=262144),
    _or_entry("openrouter/free", "OpenRouter Free Router (auto-selects a free model)", vision=True, category="vision+summary", context_length=200000),
    _or_entry("recursive/flint-latest:free", "Recursive Flint Latest (free)", vision=False, category="summary"),
    _or_entry("perplexity/decider-flash-latest:free", "Perplexity Decider Flash Latest (free)", vision=False, category="summary"),
    _or_entry("perplexity/decider-latest:free", "Perplexity Decider Latest (free)", vision=False, category="summary"),
    _or_entry("antdigital/lingdt-decision-fast-1.0:free", "AntDigital LingDT Decision Fast 1.0 (free)", vision=False, category="summary"),
    _or_entry("respan/span-01-lite:free", "Respan Span 01 Lite (free)", vision=False, category="summary"),
    _or_entry("nvidia/nemotron-3.5-embed-1b:free", "Nemotron 3.5 Embed 1B (free)", vision=False, category="specialized", modality="embedding"),
    _or_entry("fish-audio/transcribe-2-pro:free", "Fish Audio Transcribe 2 Pro (free)", vision=False, category="specialized", modality="audio"),
    _or_entry("fish-audio/s3-pro:free", "Fish Audio S3 Pro (free)", vision=False, category="specialized", modality="audio"),
    _or_entry("fish-audio/s2.1-pro-free", "Fish Audio S2.1 Pro (free)", vision=False, category="specialized", modality="audio"),
    _or_entry("heygen/heygen-voice-turbo:free", "HeyGen Voice Turbo (free)", vision=False, category="specialized", modality="audio"),
]

NVIDIA_CURATED_MODELS = [
    {"id": "nvidia/cosmos3-nano-reasoner", "name": "Cosmos3 Nano Reasoner (NVIDIA)", "vision": True, "structured_outputs": False, "provider": "nvidia", "category": "vision", "modality": "chat"},
    {"id": "google/paligemma", "name": "PaliGemma (NVIDIA)", "vision": True, "structured_outputs": False, "provider": "nvidia", "category": "vision", "modality": "chat"},
    {"id": "nvidia/ising-calibration-1.5-31b", "name": "Ising Calibration 1.5 31B (NVIDIA)", "vision": True, "structured_outputs": False, "provider": "nvidia", "category": "vision", "modality": "chat"},
    {"id": "nvidia/ising-calibration-1-35b-a3b", "name": "Ising Calibration 1 35B A3B (NVIDIA)", "vision": True, "structured_outputs": False, "provider": "nvidia", "category": "vision", "modality": "chat"},
    {"id": "minimaxai/minimax-m3.1-flash", "name": "MiniMax M3.1 Flash (NVIDIA)", "vision": False, "structured_outputs": False, "provider": "nvidia", "category": "summary", "modality": "chat"},
]

PROVIDER_FREE_CATALOGS = {"openrouter": OFFLINE_OPENROUTER_CATALOG, "nvidia": NVIDIA_CURATED_MODELS}


def catalog_entry(provider: str, model_id: str | None) -> dict | None:
    for entry in PROVIDER_FREE_CATALOGS.get((provider or "").lower(), []):
        if entry.get("id") == model_id:
            return entry
    return None


def is_non_chat_model(provider: str, model_id: str | None) -> bool:
    entry = catalog_entry(provider, model_id)
    if entry is not None:
        return entry.get("modality") not in (None, "chat")
    return (model_id or "") in NON_CHAT_MODELS

TRIAGE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "severity", "executive_summary", "empirical_citations", "immediate_public_health_actions",
        "likely_contamination_drivers", "recommended_lab_followup", "civic_escalation_required",
        "civic_escalation_letter", "uncertainty_and_limitations",
    ],
    "properties": {
        "severity": {"type": "string", "enum": ["SAFE", "ADVISORY", "WARNING", "CRITICAL"]},
        "executive_summary": {"type": "string"},
        "empirical_citations": {"type": "array", "items": {"type": "string"}},
        "immediate_public_health_actions": {"type": "array", "items": {"type": "string"}},
        "likely_contamination_drivers": {"type": "array", "items": {"type": "string"}},
        "recommended_lab_followup": {"type": "array", "items": {"type": "string"}},
        "civic_escalation_required": {"type": "boolean"},
        "civic_escalation_letter": {
            "type": "object", "additionalProperties": False,
            "required": ["subject", "target_authority", "formal_body"],
            "properties": {
                "subject": {"type": "string"}, "target_authority": {"type": "string"}, "formal_body": {"type": "string"},
            },
        },
        "uncertainty_and_limitations": {"type": "string"},
    },
}


class CivicLetter(BaseModel):
    subject: str
    target_authority: str
    formal_body: str


class TriageResponse(BaseModel):
    severity: Literal["SAFE", "ADVISORY", "WARNING", "CRITICAL"]
    executive_summary: str
    empirical_citations: list[str] = Field(default_factory=list)
    immediate_public_health_actions: list[str] = Field(default_factory=list)
    likely_contamination_drivers: list[str] = Field(default_factory=list)
    recommended_lab_followup: list[str] = Field(default_factory=list)
    civic_escalation_required: bool = False
    civic_escalation_letter: CivicLetter
    uncertainty_and_limitations: str = ""


def extract_json_object(content: Any) -> Any:
    """Clean JSON extraction: strip markdown code fences (free models often
    wrap JSON in ```json fences), fall back to the outermost {...} span."""
    if not isinstance(content, str):
        return content
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = text.replace("```json", "").replace("```", "")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("No JSON object found in model response")
        return json.loads(text[start:end + 1])


def parse_and_validate(content: Any) -> TriageResponse:
    """Response healing: strip fences, extract JSON object, validate."""
    return TriageResponse.model_validate(extract_json_object(content))


VISION_PROMPT = (
    "You are the AquaLens Stage-A vision inspector. Examine this water photograph and respond with ONLY a JSON "
    "object (no markdown fences, no commentary) with exactly these fields: "
    '"visual_category" (short label, e.g. "clear drinking water", "algal bloom", "muddy sediment-laden water"), '
    '"detected_hazards" (array of short strings, e.g. "oil sheen", "foam", "algae mat"; empty array if none), '
    '"visual_severity" (one of SAFE|ADVISORY|WARNING|CRITICAL based only on what is visible), '
    '"visual_risk_score" (number 0-100), '
    '"visual_observation" (1-2 sentences describing only visible evidence). '
    "Do not claim anything about dissolved chemistry, which cannot be seen in a photo."
)


class VisionInspection(BaseModel):
    visual_category: str = "unknown"
    detected_hazards: list[str] = Field(default_factory=list)
    visual_severity: Literal["SAFE", "ADVISORY", "WARNING", "CRITICAL"] = "ADVISORY"
    visual_risk_score: float = 50.0
    visual_observation: str = ""


def parse_vision(content: Any) -> VisionInspection:
    data = extract_json_object(content)
    if not isinstance(data, dict):
        raise ValueError("Vision response is not a JSON object")
    data = dict(data)
    aliases = {
        "category": "visual_category", "hazards": "detected_hazards",
        "severity": "visual_severity", "risk_score": "visual_risk_score",
        "score": "visual_risk_score", "observation": "visual_observation",
    }
    for alias, canonical in aliases.items():
        if canonical not in data and alias in data:
            data[canonical] = data[alias]
    sev = str(data.get("visual_severity") or "ADVISORY").upper()
    data["visual_severity"] = sev if sev in ("SAFE", "ADVISORY", "WARNING", "CRITICAL") else "ADVISORY"
    try:
        score = float(data.get("visual_risk_score", 50.0))
    except (TypeError, ValueError):
        score = 50.0
    data["visual_risk_score"] = max(0.0, min(100.0, score))
    if not isinstance(data.get("detected_hazards"), list):
        data["detected_hazards"] = [str(data["detected_hazards"])] if data.get("detected_hazards") else []
    return VisionInspection.model_validate(data)


def _parse_model_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass
        return [p.strip() for p in text.replace("\n", ",").split(",") if p.strip()]
    return []


def is_free_model(provider: str, model: str | None) -> bool:
    """Strict free-only guard. OpenRouter: only `:free` ids and the
    `openrouter/free` router. NVIDIA NIM hosted models are free-tier, but
    the paid deny-list still applies everywhere."""
    m = (model or "").strip()
    if not m or m in PAID_MODELS:
        return False
    if (provider or "").lower() == "openrouter":
        # Specified free registrations win over the suffix rule (e.g.
        # fish-audio/s2.1-pro-free has no :free suffix but is a free model).
        if m in OPENROUTER_FREE_MODELS:
            return True
        return m == "openrouter/free" or m.endswith(":free")
    return True


def sanitize_chain(provider: str, primary: str | None, fallbacks: Any, defaults: list[str]) -> tuple[str, list[str]]:
    """Filter a configured chain through the free-only guard, dedupe, and
    fall back to the verified free default chain if nothing survives."""
    chain: list[str] = []
    for cand in [primary, *_parse_model_list(fallbacks)]:
        if cand and is_free_model(provider, cand) and cand.strip() not in chain:
            chain.append(cand.strip())
    if not chain:
        chain = [m for m in defaults if is_free_model(provider, m)] or list(defaults)
    return chain[0], chain[1:]


def parse_structured_fallbacks(raw: Any, default_provider: str = "openrouter") -> list[dict]:
    """Parse fallback storage into [{provider, model}] preserving order.

    Accepts: JSON string of objects, JSON string of plain model strings
    (legacy; provider = default_provider), newline/comma string, or an
    already-parsed list mixing dicts and strings."""
    items: list[Any] = []
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            items = parsed if isinstance(parsed, list) else [parsed]
        except Exception:
            items = _parse_model_list(text)
    elif isinstance(raw, list):
        items = raw
    else:
        items = [raw]
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        if isinstance(item, dict):
            prov = str(item.get("provider") or default_provider).strip().lower()
            model = str(item.get("model") or item.get("model_id") or item.get("id") or "").strip()
        else:
            prov, model = (default_provider or "openrouter").lower(), str(item or "").strip()
        if prov not in PROVIDERS or not model:
            continue
        key = (prov, model)
        if key not in seen:
            seen.add(key)
            out.append({"provider": prov, "model": model})
    return out


def sanitize_structured_fallbacks(primary_provider: str, primary_model: str | None,
                                  fallbacks_raw: Any, default_structured: list[dict] | None = None) -> list[dict]:
    """Free-guard + dedupe structured fallbacks, drop non-chat models and the
    primary pair; fall back to defaults when nothing survives."""
    primary_pair = ((primary_provider or "").lower(), (primary_model or "").strip())
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for entry in parse_structured_fallbacks(fallbacks_raw, primary_provider):
        prov, model = entry["provider"], entry["model"]
        if (prov, model) == primary_pair or (prov, model) in seen:
            continue
        if not is_free_model(prov, model) or is_non_chat_model(prov, model):
            continue
        seen.add((prov, model))
        out.append(entry)
    if not out and default_structured:
        for entry in default_structured:
            prov, model = entry["provider"], entry["model"]
            if (prov, model) == primary_pair or (prov, model) in seen:
                continue
            if is_free_model(prov, model) and not is_non_chat_model(prov, model):
                seen.add((prov, model))
                out.append({"provider": prov, "model": model})
    return out


def structured_chain(provider: str, models: list[str]) -> list[dict]:
    return [{"provider": provider, "model": m} for m in models if m]


def default_structured_fallbacks(provider: str, primary_model: str | None, kind: str) -> list[dict]:
    chain = (VISION_CHAINS if kind == "vision" else SUMMARY_CHAINS).get(provider, [])
    return [{"provider": provider, "model": m} for m in chain if m != (primary_model or "").strip()]


def normalize_attempts(raw: Any, default_provider: str = "openrouter") -> list[tuple[str, str]]:
    """Any legacy/structured attempt list -> ordered deduped (provider, model)."""
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for entry in parse_structured_fallbacks(raw, default_provider):
        pair = (entry["provider"], entry["model"])
        if pair not in seen and is_free_model(*pair) and not is_non_chat_model(*pair):
            seen.add(pair)
            out.append(pair)
    return out


def deterministic_fallback_triage(ctx: dict) -> dict:
    """Offline-parity fallback: delegate to the WHO/BIS/CDC knowledge-base
    synthesizer in offline_triage_engine and validate against the exact
    TRIAGE_JSON_SCHEMA contract used by the online LLM pipeline."""
    from .offline_triage_engine import build_offline_triage

    return TriageResponse.model_validate(build_offline_triage(ctx)).model_dump()


def _build_prompt(ctx: dict, vision: dict | None = None) -> str:
    compact = {
        "water_type": ctx.get("water_type"), "location": ctx.get("location_label"),
        "latitude": ctx.get("latitude"), "longitude": ctx.get("longitude"),
        "regulatory_standard": ctx.get("regulatory_standard"),
        "cv": {k: v for k, v in (ctx.get("cv") or {}).items() if k != "overlay_base64"},
        "vlm_inspection": vision,
        "tabular": ctx.get("tabular_norm"),
        "ml": {k: v for k, v in (ctx.get("ml") or {}).items()},
        "regulatory_violations": (ctx.get("regulatory") or {}).get("violations"),
        "critical_overrides": (ctx.get("regulatory") or {}).get("critical_overrides"),
        "fusion": ctx.get("fusion"),
    }
    return (
        "You are the AquaLens water-safety triage engine. You are given VERIFIED machine outputs (computer vision, "
        "calibrated ML, regulatory engine) from a field inspection in JSON below. Never invent measurements. "
        "Reference exact numbers. Respond with ONLY a JSON object matching the required schema: severity "
        "(SAFE|ADVISORY|WARNING|CRITICAL must equal the fusion severity), executive_summary (2-3 sentences), "
        "empirical_citations (array of strings quoting exact numbers), immediate_public_health_actions, "
        "likely_contamination_drivers, recommended_lab_followup, civic_escalation_required (boolean), "
        "civic_escalation_letter {subject, target_authority, formal_body}, uncertainty_and_limitations (state what "
        "could not be measured, e.g. microbial pathogens; note boiling does not remove chemical contaminants).\n\n"
        + json.dumps(compact, default=str)[:9000]
    )


def _active_key(db, provider: str) -> str:
    if db is None:
        return ""
    try:
        from ..db.models import ApiVault

        row = (
            db.query(ApiVault)
            .filter(ApiVault.provider == provider, ApiVault.is_active == True)  # noqa: E712
            .order_by(ApiVault.id.desc())
            .first()
        )
        return decrypt_secret(row.encrypted_key) if row else ""
    except Exception:
        return ""


# --- Live probe health cache (SQLite-backed, memory fallback) ----------------
_probe_memory: dict[tuple[str, str], dict] = {}


def _probe_row_dict(row) -> dict:
    return {
        "provider": row.provider, "model": row.model_id, "model_id": row.model_id,
        "category": row.category or "text", "status": row.status or "unknown",
        "latency_ms": row.latency_ms, "details": row.details or "",
        "probed_at": row.probed_at.isoformat() if getattr(row, "probed_at", None) else None,
    }


def get_probe_health(db=None) -> dict[tuple[str, str], dict]:
    """Latest probe result per (provider, model): DB rows win, memory fills in."""
    health = dict(_probe_memory)
    if db is not None:
        try:
            from ..db.models import ModelProbeResult

            for row in db.query(ModelProbeResult).all():
                health[(row.provider, row.model_id)] = _probe_row_dict(row)
        except Exception:
            pass
    return health


def flagged_unavailable(db=None) -> set[tuple[str, str]]:
    return {pair for pair, res in get_probe_health(db).items() if res.get("status") == "unavailable"}


def _exc_text(exc: Exception) -> str:
    """Human-readable exception text; some httpx timeouts stringify to ''."""
    return redact(str(exc) or type(exc).__name__)


def _attempt_health_rank(status: str | None) -> int:
    return {"working": 0, "slow": 2, "error": 2, "rate_limited": 2}.get(status or "", 1)


def _sort_by_health(pairs: list[tuple[str, str]], db) -> list[tuple[str, str]]:
    """Stable-sort auto-chain attempts by latest probe health (working →
    unknown → slow/error). Configured primary/fallbacks are never reordered."""
    if len(pairs) <= 1:
        return pairs
    health = get_probe_health(db)
    return sorted(pairs, key=lambda p: _attempt_health_rank((health.get(p) or {}).get("status")))


def invalidate_probe_provider(db, provider: str) -> None:
    """Drop cached probe results for a provider (key saved/revoked/activated)
    so status badges and routing never act on results from a previous key."""
    for key in [k for k in _probe_memory if k[0] == provider]:
        _probe_memory.pop(key, None)
    if db is None:
        return
    try:
        from ..db.models import ModelProbeResult

        db.query(ModelProbeResult).filter(ModelProbeResult.provider == provider).delete(synchronize_session=False)
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


def _persist_probe_results(db, results: list[dict]) -> None:
    for res in results:
        _probe_memory[(res["provider"], res["model"])] = dict(res)
    if db is None:
        return
    try:
        from ..db.models import ModelProbeResult

        for res in results:
            row = (
                db.query(ModelProbeResult)
                .filter(ModelProbeResult.provider == res["provider"],
                        ModelProbeResult.model_id == res["model"])
                .first()
            )
            if row is None:
                row = ModelProbeResult(provider=res["provider"], model_id=res["model"])
                db.add(row)
            row.category = res.get("category", "text")
            row.status = res.get("status", "unknown")
            row.latency_ms = res.get("latency_ms")
            row.details = (res.get("details") or "")[:500]
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


def _normalize_provider(value: Any, allowed: tuple[str, ...] = PROVIDERS, default: str = "openrouter") -> str:
    v = str(value or "").strip().lower()
    return v if v in allowed else default


def _router_config(db) -> dict:
    """Resolve the dual-stage config. Stage fallbacks are structured
    [{provider, model}] lists; legacy string storage is parsed transparently.
    Returns legacy keys (active_provider, primary_model, fallback_models_json
    as plain model strings) for back-compat. Free-only guard throughout."""
    cfg: dict[str, Any] = {
        "vision_provider": "openrouter",
        "vision_model": OPENROUTER_VISION_CHAIN[0],
        "vision_fallbacks": structured_chain("openrouter", OPENROUTER_VISION_CHAIN[1:]),
        "summary_provider": "openrouter",
        "summary_model": OPENROUTER_SUMMARY_CHAIN[0],
        "summary_fallbacks": structured_chain("openrouter", OPENROUTER_SUMMARY_CHAIN[1:]),
        "temperature": 0.2, "max_tokens": 1400, "vision_enabled": True,
    }
    if db is not None:
        try:
            from ..db.models import RouterConfig

            row = db.query(RouterConfig).order_by(RouterConfig.id.asc()).first()
            if row:
                v_prov = _normalize_provider(
                    getattr(row, "vision_provider", None), ("openrouter", "nvidia", "offline_only"), "openrouter")
                cfg["vision_provider"] = v_prov
                if v_prov in PROVIDERS:
                    head, rest = sanitize_chain(
                        v_prov, getattr(row, "vision_model", None),
                        getattr(row, "vision_fallbacks_json", None), VISION_CHAINS[v_prov])
                    cfg["vision_model"] = head
                    cfg["vision_fallbacks"] = sanitize_structured_fallbacks(
                        v_prov, head, getattr(row, "vision_fallbacks_json", None),
                        default_structured_fallbacks(v_prov, head, "vision"))
                s_prov = _normalize_provider(
                    getattr(row, "summary_provider", None) or getattr(row, "active_provider", None),
                    ("openrouter", "nvidia", "offline_only"), "openrouter")
                cfg["summary_provider"] = s_prov
                s_primary = getattr(row, "summary_model", None) or getattr(row, "primary_model", None)
                s_fallbacks = getattr(row, "summary_fallbacks_json", None)
                if s_fallbacks in (None, "", "[]") and getattr(row, "fallback_models_json", None):
                    s_fallbacks = row.fallback_models_json
                if s_prov in PROVIDERS:
                    head, rest = sanitize_chain(s_prov, s_primary, s_fallbacks, SUMMARY_CHAINS[s_prov])
                    cfg["summary_model"] = head
                    cfg["summary_fallbacks"] = sanitize_structured_fallbacks(
                        s_prov, head, s_fallbacks, default_structured_fallbacks(s_prov, head, "summary"))
                else:  # offline_only summary: keep last good chain for display only
                    head, rest = sanitize_chain("openrouter", s_primary, s_fallbacks, OPENROUTER_SUMMARY_CHAIN)
                    cfg["summary_model"] = head
                    cfg["summary_fallbacks"] = sanitize_structured_fallbacks(
                        "openrouter", head, s_fallbacks,
                        default_structured_fallbacks("openrouter", head, "summary"))
                cfg["temperature"] = row.temperature if row.temperature is not None else 0.2
                cfg["max_tokens"] = row.max_tokens or 1400
                cfg["vision_enabled"] = True if row.vision_enabled is None else bool(row.vision_enabled)
        except Exception:
            pass
    cfg["active_provider"] = cfg["summary_provider"]
    cfg["primary_model"] = cfg["summary_model"]
    cfg["fallback_models_json"] = json.dumps([f["model"] for f in cfg["summary_fallbacks"]])
    cfg["vision_fallbacks_json"] = json.dumps(cfg["vision_fallbacks"])
    cfg["summary_fallbacks_json"] = json.dumps(cfg["summary_fallbacks"])
    return cfg


def _encode_jpeg(img, max_edge: int = MAX_IMAGE_EDGE, max_bytes: int = MAX_IMAGE_BYTES) -> bytes:
    from PIL import Image

    img = img.convert("RGB")
    img.thumbnail((max_edge, max_edge))
    data = b""
    for quality in (80, 65, 50, 35):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            break
    return data


def preprocess_image(image_bytes: bytes) -> str:
    """Resize to max 768px longest edge, JPEG quality 80 (<120 KB), base64."""
    from PIL import Image

    img = Image.open(io.BytesIO(image_bytes))
    img.load()
    return base64.b64encode(_encode_jpeg(img)).decode("ascii")


def _test_image_b64() -> str:
    from PIL import Image

    img = Image.new("RGB", (64, 64), (56, 150, 200))
    return base64.b64encode(_encode_jpeg(img)).decode("ascii")


def _probe_image_b64() -> str:
    from PIL import Image

    img = Image.new("RGB", (128, 128), (56, 150, 200))
    return base64.b64encode(_encode_jpeg(img)).decode("ascii")


def _log_audit(db, meta: dict, inspection_id, user_id, error_message=""):
    if db is None:
        return None
    try:
        from ..db.models import AiAuditLog

        row = AiAuditLog(
            inspection_id=inspection_id, user_id=user_id, provider=meta.get("provider", ""),
            model_id=meta.get("model_used", ""), latency_ms=meta.get("latency_ms", 0.0),
            prompt_tokens=int(meta.get("prompt_tokens", 0) or 0),
            completion_tokens=int(meta.get("completion_tokens", 0) or 0),
            estimated_cost_usd=float(meta.get("estimated_cost_usd", 0.0) or 0.0),
            schema_valid=bool(meta.get("schema_valid")), fallback_used=bool(meta.get("fallback_used")),
            error_message=redact(error_message or ""),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.id
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        return None


def _provider_headers(provider: str, api_key: str) -> dict:
    if provider == "openrouter":
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:5173",
            "X-Title": "AquaLens SDG Platform",
        }
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "Accept": "application/json"}


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(str(part.get("text") or ""))
            else:
                parts.append(str(part))
        return "".join(parts)
    return str(content or "")


async def _chat_completion(provider: str, api_key: str, payload: dict, timeout: float = VISION_TIMEOUT_SECONDS):
    """One chat-completions call. On any failure, logs the exact HTTP status
    and response body (redacted) and raises with the same detail."""
    base = OPENROUTER_BASE if provider == "openrouter" else NVIDIA_BASE
    model_label = payload.get("model", "")
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base}/chat/completions", headers=_provider_headers(provider, api_key), json=payload)
    except Exception as exc:  # timeout / connect error
        logger.warning("AI call failed provider=%s model=%s transport=%s",
                       provider, model_label, redact(str(exc))[:300])
        raise
    if resp.status_code != 200:
        body = redact(resp.text or "")[:500]
        logger.warning("AI call failed provider=%s model=%s status=%s body=%s",
                       provider, model_label, resp.status_code, body)
        raise RuntimeError(f"{provider} HTTP {resp.status_code}: {body[:200]}")
    data = resp.json()
    content = _content_text(data["choices"][0]["message"].get("content"))
    usage = data.get("usage", {}) or {}
    cost = 0.0
    try:
        cost = float(usage.get("cost", 0) or 0)
    except Exception:
        cost = 0.0
    return content, int(usage.get("prompt_tokens", 0) or 0), int(usage.get("completion_tokens", 0) or 0), cost


async def _call_openrouter(api_key: str, primary: str, fallbacks: list[str], prompt: str, temperature: float, max_tokens: int,
                           timeout: float = SUMMARY_TIMEOUT_SECONDS):
    payload = {
        "model": primary,
        "models": [primary, *fallbacks],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "provider": {"require_parameters": True},
        "plugins": [{"id": "response-healing"}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "aqualens_triage", "strict": True, "schema": TRIAGE_JSON_SCHEMA},
        },
    }
    return await _chat_completion("openrouter", api_key, payload, timeout=timeout)


async def _call_nvidia(api_key: str, model_id: str, prompt: str, temperature: float, max_tokens: int,
                       timeout: float = SUMMARY_TIMEOUT_SECONDS):
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    return await _chat_completion("nvidia", api_key, payload, timeout=timeout)


def _vision_payload(model_id: str, image_b64: str, temperature: float) -> dict:
    return {
        "model": model_id,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": VISION_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
            ],
        }],
        "temperature": temperature,
        "max_tokens": 400,
        "stream": False,
    }


async def _call_vision_openrouter(api_key: str, model_id: str, image_b64: str, temperature: float = 0.2,
                                  timeout: float = VISION_TIMEOUT_SECONDS):
    return await _chat_completion("openrouter", api_key, _vision_payload(model_id, image_b64, temperature),
                                  timeout=timeout)


async def _call_vision_nvidia(api_key: str, model_id: str, image_b64: str, temperature: float = 0.2,
                              timeout: float = VISION_TIMEOUT_SECONDS):
    return await _chat_completion("nvidia", api_key, _vision_payload(model_id, image_b64, temperature),
                                  timeout=timeout)


def _vision_attempts(cfg: dict, db) -> list[tuple[str, str]]:
    """Ordered (provider, model) attempts: configured primary, then the
    structured vision fallback chain, then automatic cross-provider failover
    to the other free chain — each provider only with a stored key, and
    probe-flagged unavailable models skipped."""
    primary = cfg.get("vision_provider") or "openrouter"
    if primary == "offline_only":
        return []
    flagged = flagged_unavailable(db)
    attempts: list[tuple[str, str]] = []
    auto_attempts: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(prov: str, model: str | None, auto: bool = False) -> None:
        if not model or prov not in PROVIDERS:
            return
        pair = (prov, model.strip())
        if pair in seen or pair in flagged:
            return
        if not is_free_model(prov, model) or is_non_chat_model(prov, model):
            return
        seen.add(pair)
        (auto_attempts if auto else attempts).append(pair)

    if cfg.get("vision_model"):
        add(primary, cfg.get("vision_model"))
    for prov, model in normalize_attempts(cfg.get("vision_fallbacks"), primary):
        add(prov, model)
    # Remainder of the primary provider's default vision chain, then the
    # other provider's default chain (cross-provider failover).
    for prov in [primary] + [p for p in PROVIDERS if p != primary]:
        if not _active_key(db, prov):
            continue
        for model in VISION_CHAINS[prov]:
            add(prov, model, auto=True)
    # Only attempts whose provider has a key can actually run.
    combined = attempts + _sort_by_health(auto_attempts, db)
    return [pair for pair in combined if _active_key(db, pair[0])]


async def run_vision_stage(image_bytes: bytes | None, cfg: dict | None = None, db=None) -> dict:
    """Stage A vision inspection as a standalone step (also used by the Admin
    Playground diagnostic so its latency/verdict can be shown separately).
    Tries the configured vision chain then cross-provider failover; each
    provider only with a stored key. Returns {result, provider, model,
    latency_ms, prompt_tokens, completion_tokens, estimated_cost_usd,
    errors}; result is None when vision is disabled/offline or every
    attempt fails."""
    started = time.perf_counter()
    cfg = cfg if cfg is not None else _router_config(db)
    out: dict[str, Any] = {
        "result": None, "provider": "", "model": "",
        "latency_ms": 0.0, "prompt_tokens": 0, "completion_tokens": 0,
        "estimated_cost_usd": 0.0, "errors": [],
    }
    if not image_bytes:
        out["errors"].append("no image supplied")
        return out
    if not cfg.get("vision_enabled", True):
        out["errors"].append("vision stage disabled in router config")
        return out
    if cfg.get("vision_provider") == "offline_only":
        out["errors"].append("vision provider set to Local Offline Only")
        return out
    try:
        image_b64 = preprocess_image(image_bytes)
    except Exception as exc:  # undecodable image -> vision stage skipped
        out["errors"].append(f"vision preprocessing failed: {redact(str(exc))[:160]}")
        out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        return out
    temperature = float(cfg.get("temperature", 0.2))
    deadline = time.perf_counter() + VISION_STAGE_BUDGET_SECONDS
    attempted = 0
    for prov, model in _vision_attempts(cfg, db):
        if attempted >= VISION_MAX_ATTEMPTS:
            break
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            out["errors"].append("vision stage time budget exhausted — falling back to offline analysis")
            break
        try:
            api_key = _active_key(db, prov)
            if not api_key:
                continue
            attempted += 1
            call = _call_vision_openrouter if prov == "openrouter" else _call_vision_nvidia
            # Hard wall-clock deadline: httpx read timeouts reset per chunk, so
            # wait_for guarantees the stage budget actually bounds total time.
            content, pt, ct, cost = await asyncio.wait_for(
                call(api_key, model, image_b64, temperature,
                     timeout=min(VISION_ATTEMPT_TIMEOUT_SECONDS, remaining)),
                timeout=remaining)
            out.update({
                "result": parse_vision(content).model_dump(),
                "provider": prov, "model": model,
                "prompt_tokens": pt, "completion_tokens": ct, "estimated_cost_usd": cost,
            })
            break
        except Exception as exc:  # noqa: BLE001 - next model/provider
            out["errors"].append(f"vision {prov}:{model} failed: {_exc_text(exc)[:200]}")
            logger.warning("Vision attempt failed provider=%s model=%s error=%s",
                           prov, model, redact(str(exc))[:300])
            if "429" in str(exc) and deadline - time.perf_counter() > FAILOVER_RETRY_DELAY_SECONDS + 1:
                await asyncio.sleep(FAILOVER_RETRY_DELAY_SECONDS)  # 1.5s backoff before failover
            continue
    if not out["errors"] and out["result"] is None:
        out["errors"].append("no active API key configured for any vision provider")
    out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return out


def _summary_attempts(cfg: dict, override_provider: str | None = None,
                      override_model: str | None = None, db=None) -> list[tuple[str, str]]:
    """Ordered structured (provider, model) attempts for Stage B: configured
    primary first, then the structured summary fallback chain, then the
    primary provider's remaining default chain, then cross-provider defaults.
    Handles legacy configs (string fallbacks / fallback_models_json)."""
    cfg_provider_raw = cfg.get("summary_provider") or cfg.get("active_provider")
    if override_provider == "offline_only":
        return []
    if not override_provider and not override_model and cfg_provider_raw == "offline_only":
        return []
    cfg_provider = _normalize_provider(cfg_provider_raw, PROVIDERS, "openrouter")
    flagged = flagged_unavailable(db)
    attempts: list[tuple[str, str]] = []
    auto_attempts: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(prov: str, model: str | None, auto: bool = False) -> None:
        if not model or prov not in PROVIDERS:
            return
        pair = (prov, str(model).strip())
        if pair in seen or pair in flagged:
            return
        if not is_free_model(prov, model) or is_non_chat_model(prov, model):
            return
        seen.add(pair)
        (auto_attempts if auto else attempts).append(pair)

    if override_model:
        prov = _normalize_provider(override_provider or cfg_provider, PROVIDERS, cfg_provider)
        add(prov, override_model)
        primary_prov = prov
    else:
        primary_prov = _normalize_provider(override_provider or cfg_provider, PROVIDERS, cfg_provider)
        primary_model = (
            cfg.get("summary_model") or cfg.get("primary_model")
            if primary_prov == cfg_provider else (SUMMARY_CHAINS[primary_prov][0] if SUMMARY_CHAINS[primary_prov] else None)
        )
        if primary_prov == cfg_provider:
            add(primary_prov, primary_model)
        else:
            add(primary_prov, primary_model)
    # Structured (or legacy string) configured fallbacks, in order.
    raw_fallbacks = cfg.get("summary_fallbacks")
    if raw_fallbacks is None:
        raw_fallbacks = cfg.get("fallback_models_json")
    for prov, model in normalize_attempts(raw_fallbacks, cfg_provider):
        # With an override primary on another provider, same-provider legacy
        # fallbacks still apply after it (matches legacy chain behavior).
        add(prov, model)
    # Remainder of the primary provider's default chain. (Cross-provider
    # summary attempts happen only when explicitly configured as structured
    # fallbacks above — never as surprise default calls.)
    for model in SUMMARY_CHAINS[primary_prov]:
        add(primary_prov, model, auto=True)
    return attempts + _sort_by_health(auto_attempts, db)


def _summary_plan(cfg: dict, override_provider: str | None, override_model: str | None) -> tuple[str, list[str]]:
    """Legacy (provider, candidate models) view of _summary_attempts."""
    cfg_provider_raw = cfg.get("summary_provider") or cfg.get("active_provider")
    if override_provider == "offline_only" or (
            not override_provider and not override_model and cfg_provider_raw == "offline_only"):
        return "offline_only", []
    attempts = _summary_attempts(cfg, override_provider, override_model)
    if not attempts:
        prov = _normalize_provider(override_provider or cfg_provider_raw, PROVIDERS, "openrouter")
        return prov, [m for m in SUMMARY_CHAINS[prov] if is_free_model(prov, m)]
    first_prov = attempts[0][0]
    return first_prov, [m for p, m in attempts if p == first_prov]


async def generate_triage(ctx: dict, db=None, user_id=None, inspection_id=None,
                          override_provider: str | None = None, override_model: str | None = None,
                          image_bytes: bytes | None = None, force_offline: bool = False,
                          precomputed_vision: dict | None = None,
                          precomputed_vision_meta: dict | None = None) -> tuple[dict, dict]:
    """Dual-stage pipeline. Stage A (vision, only with an image): free VLM
    inspection with cross-provider failover. Stage B (summary): free text
    model synthesizes the full TRIAGE_JSON_SCHEMA from CV + local ML + VLM +
    tabular ML + regulatory evidence. Any stage failure degrades gracefully
    to the deterministic offline expert engine. Returns (triage, meta).

    force_offline skips both cloud stages (Admin Playground strict-offline
    mode). precomputed_vision (+ meta with provider/model/tokens) supplies
    an already-run Stage A result (Playground hybrid mode) so the VLM is
    not called twice."""
    started = time.perf_counter()
    cfg = _router_config(db)
    temperature = float(cfg.get("temperature", 0.2))
    max_tokens = int(cfg.get("max_tokens", 1400))
    errors: list[str] = []
    meta: dict[str, Any] = {
        "provider": "offline", "model_used": OFFLINE_MODEL_LABEL,
        "latency_ms": 0.0, "prompt_tokens": 0, "completion_tokens": 0,
        "estimated_cost_usd": 0.0, "schema_valid": True, "fallback_used": True,
        "vision_used": False, "vision_provider": "", "vision_model": "",
    }

    # ---- Stage A: vision inspection -------------------------------------
    vision_result: dict | None = None
    if precomputed_vision is not None:
        vision_result = precomputed_vision
        pv = precomputed_vision_meta or {}
        meta["vision_used"] = True
        meta["vision_provider"] = pv.get("provider", "")
        meta["vision_model"] = pv.get("model", "")
        meta["prompt_tokens"] += int(pv.get("prompt_tokens", 0) or 0)
        meta["completion_tokens"] += int(pv.get("completion_tokens", 0) or 0)
        meta["estimated_cost_usd"] += float(pv.get("estimated_cost_usd", 0.0) or 0.0)
    elif image_bytes and not force_offline:
        stage_a = await run_vision_stage(image_bytes, cfg, db)
        errors.extend(stage_a.get("errors", []))
        if stage_a.get("result") is not None:
            vision_result = stage_a["result"]
            meta["vision_used"] = True
            meta["vision_provider"] = stage_a.get("provider", "")
            meta["vision_model"] = stage_a.get("model", "")
            meta["prompt_tokens"] += int(stage_a.get("prompt_tokens", 0) or 0)
            meta["completion_tokens"] += int(stage_a.get("completion_tokens", 0) or 0)
            meta["estimated_cost_usd"] += float(stage_a.get("estimated_cost_usd", 0.0) or 0.0)

    # ---- Stage B: report & summary synthesis ----------------------------
    # Walk the structured attempts: primary (provider, model), then each
    # fallback in order (1.5s backoff after a 429), then Offline Parity.
    prompt = _build_prompt(ctx, vision_result)
    attempts = [] if force_offline else _summary_attempts(cfg, override_provider, override_model, db=db)
    if force_offline:
        errors.append("strict offline mode: cloud summary skipped")
    meta["provider"] = attempts[0][0] if attempts else "offline_only"
    triage: TriageResponse | None = None
    if not attempts:
        if not force_offline:
            errors.append("summary chain empty after free-only guard — no free model configured")
    else:
        keys = {prov: _active_key(db, prov) for prov in PROVIDERS}
        if not any(keys.values()):
            errors.append("No active API key configured for provider")
        deadline = time.perf_counter() + SUMMARY_STAGE_BUDGET_SECONDS
        attempted = 0
        for prov, model in attempts:
            if attempted >= SUMMARY_MAX_ATTEMPTS:
                break
            api_key = keys.get(prov, "")
            if not api_key:
                errors.append(f"summary {prov}:{model} skipped — no active key for provider")
                continue
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                errors.append("summary stage time budget exhausted — offline fallback")
                break
            attempted += 1
            attempt_timeout = min(SUMMARY_ATTEMPT_TIMEOUT_SECONDS, remaining)
            try:
                if prov == "openrouter":
                    call_coro = _call_openrouter(
                        api_key, model, [], prompt, temperature, max_tokens, timeout=attempt_timeout)
                else:
                    call_coro = _call_nvidia(
                        api_key, model, prompt, temperature, max_tokens, timeout=attempt_timeout)
                content, pt, ct, cost = await asyncio.wait_for(call_coro, timeout=remaining)
                triage = parse_and_validate(content)
                fusion_sev = (ctx.get("fusion") or {}).get("severity")
                if fusion_sev and triage.severity != fusion_sev:
                    triage.severity = fusion_sev  # type: ignore[assignment]
                meta.update({
                    "provider": prov,
                    "model_used": f"{prov}:{model}",
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                    "prompt_tokens": meta["prompt_tokens"] + pt,
                    "completion_tokens": meta["completion_tokens"] + ct,
                    "estimated_cost_usd": meta["estimated_cost_usd"] + cost,
                    "schema_valid": True, "fallback_used": False,
                })
                break
            except Exception as exc:  # noqa: BLE001 - try next structured fallback
                errors.append(f"summary {prov}:{model} failed: {_exc_text(exc)[:200]}")
                triage = None
                if "429" in str(exc) and deadline - time.perf_counter() > FAILOVER_RETRY_DELAY_SECONDS + 1:
                    await asyncio.sleep(FAILOVER_RETRY_DELAY_SECONDS)  # 1.5s backoff on rate-limit
                continue

    if triage is None:
        triage_dict = deterministic_fallback_triage(ctx)
        meta["provider"] = "offline"
        meta["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        meta["schema_valid"] = True
        meta["fallback_used"] = True
        meta["model_used"] = OFFLINE_MODEL_LABEL
    else:
        triage_dict = triage.model_dump()
    error_message = redact("; ".join(errors))[:500]
    audit_id = _log_audit(db, meta, inspection_id, user_id, error_message)
    if audit_id:
        meta["audit_log_id"] = audit_id
    meta["error_message"] = error_message
    if vision_result is not None:
        meta["vision_result"] = vision_result
    return triage_dict, meta


def filter_catalog(models: list[dict], vision_only: bool = False, structured_only: bool = False,
                   query: str = "", max_prompt_price: float | None = None) -> list[dict]:
    """Filter a model catalog by capability / search text / cost tier (spec §6.2)."""
    out = []
    q = (query or "").strip().lower()
    for m in models:
        if vision_only and not m.get("vision"):
            continue
        if structured_only and not m.get("structured_outputs"):
            continue
        if q and q not in f"{m.get('id', '')} {m.get('name', '')}".lower():
            continue
        if max_prompt_price is not None:
            try:
                price = float((m.get("pricing") or {}).get("prompt") or 0)
            except (TypeError, ValueError):
                price = 0.0
            if price > max_prompt_price:
                continue
        out.append(m)
    return out


_catalog_cache: dict[str, Any] = {"at": 0.0, "data": None}


async def fetch_openrouter_catalog(api_key: str | None = None, force: bool = False) -> dict:
    now = time.time()
    if not force and _catalog_cache["data"] and now - _catalog_cache["at"] < 900:
        return _catalog_cache["data"]
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{OPENROUTER_BASE}/models", headers=headers)
            resp.raise_for_status()
            raw = resp.json().get("data", [])
        models = []
        for m in raw:
            params = m.get("supported_parameters") or []
            arch = m.get("architecture") or {}
            modalities = arch.get("input_modalities") or []
            vision = ("image" in modalities) or ("vision" in params) or ("image" in params)
            structured = ("response_format" in params) or ("structured_outputs" in params) or bool(m.get("supported_parameters"))
            models.append({
                "id": m.get("id"), "name": m.get("name") or m.get("id"),
                "context_length": m.get("context_length"), "pricing": m.get("pricing") or {},
                "vision": bool(vision), "structured_outputs": bool(structured), "provider": "openrouter",
                "category": "vision" if vision else "summary",
                "modality": "chat",
                "input_modalities": modalities,
                "output_modalities": arch.get("output_modalities") or [],
                "supported_parameters": params,
            })
        result = {"source": "openrouter-live", "models": models, "count": len(models)}
    except Exception as exc:
        result = {"source": f"curated-offline ({redact(str(exc))[:120]})", "models": OFFLINE_OPENROUTER_CATALOG, "count": len(OFFLINE_OPENROUTER_CATALOG)}
    _catalog_cache.update({"at": now, "data": result})
    return result


_VLM_HINTS = ("vision", "cosmos", "paligemma", "llava", "pixtral", "ising", "-vl", "vl-")


def _or_live_is_chat(m: dict) -> bool:
    mid = m.get("id") or ""
    if mid in NON_CHAT_MODELS:
        return False
    outputs = [str(x).lower() for x in (m.get("output_modalities") or [])]
    if outputs and "text" not in outputs:
        return False
    modality = m.get("modality")
    return modality in (None, "chat")


def _nv_is_vision(mid: str) -> bool:
    low = (mid or "").lower()
    return any(h in low for h in _VLM_HINTS) or mid in NVIDIA_SPECIFIED_VISION_MODELS


def live_text_candidates(provider: str, live_models: list[dict], limit: int = 3) -> list[str]:
    """First text/chat models that ACTUALLY exist in the live catalog:
    curated preference order intersected with live IDs, then any remaining
    live chat IDs in catalog order."""
    live_ids = [m.get("id") for m in live_models if m.get("id")]
    live_set = set(live_ids)
    out: list[str] = []

    def push(mid: str | None) -> None:
        if mid and mid in live_set and mid not in out and not is_non_chat_model(provider, mid):
            out.append(mid)

    if provider == "openrouter":
        push("openrouter/free")
        for mid in OPENROUTER_SUMMARY_CHAIN:
            push(mid)
        for m in live_models:
            if is_free_model("openrouter", m.get("id")) and _or_live_is_chat(m):
                push(m.get("id"))
    else:
        for mid in NVIDIA_SUMMARY_CHAIN:
            push(mid)
        for m in live_models:
            if m.get("id") and not _nv_is_vision(m["id"]):
                push(m["id"])
        for mid in live_ids:  # vision models can also answer text pings
            push(mid)
    return out[:limit]


def live_vision_candidates(provider: str, live_models: list[dict], limit: int = 3,
                           preferred: str | None = None) -> list[str]:
    live_ids = [m.get("id") for m in live_models if m.get("id")]
    live_set = set(live_ids)
    out: list[str] = []

    def push(mid: str | None) -> None:
        if mid and mid in live_set and mid not in out and not is_non_chat_model(provider, mid):
            out.append(mid)

    push((preferred or "").strip() or None)
    chain = OPENROUTER_VISION_CHAIN if provider == "openrouter" else NVIDIA_SPECIFIED_VISION_MODELS
    for mid in chain:
        push(mid)
    for m in live_models:
        mid = m.get("id") or ""
        if provider == "openrouter":
            if is_free_model("openrouter", mid) and (m.get("vision") or "image" in (m.get("input_modalities") or [])):
                push(mid)
        elif _nv_is_vision(mid):
            push(mid)
    return out[:limit]


async def fetch_nvidia_catalog(api_key: str | None = None, force: bool = False) -> dict:
    """Live NVIDIA NIM model list merged over the specified curated registry.
    Matching uses exact live IDs, so no slug typos can leak into dropdowns."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{NVIDIA_BASE}/models", headers=headers)
            resp.raise_for_status()
            raw = resp.json().get("data", [])
        live = []
        for m in raw:
            mid = m.get("id") or ""
            if not mid:
                continue
            known = catalog_entry("nvidia", mid)
            live.append({
                "id": mid, "name": (known or {}).get("name") or m.get("name") or mid,
                "vision": bool((known or {}).get("vision")) or _nv_is_vision(mid),
                "structured_outputs": bool((known or {}).get("structured_outputs", False)),
                "provider": "nvidia",
                "category": (known or {}).get("category") or ("vision" if _nv_is_vision(mid) else "summary"),
                "modality": "chat", "pricing": {},
            })
        merged = merge_catalogs("nvidia", live)
        return {"source": "nvidia-live", "models": merged, "count": len(merged), "live_count": len(live)}
    except Exception as exc:
        return {"source": f"nvidia-curated ({redact(str(exc))[:120]})",
                "models": [dict(m) for m in NVIDIA_CURATED_MODELS],
                "count": len(NVIDIA_CURATED_MODELS), "live_count": 0}


def merge_catalogs(provider: str, live_models: list[dict]) -> list[dict]:
    """Static specified registry first (exact entries preserved), then any
    additional live models for that provider not already registered."""
    merged: list[dict] = [dict(m) for m in PROVIDER_FREE_CATALOGS.get(provider, [])]
    seen = {m["id"] for m in merged}
    for m in live_models:
        mid = m.get("id")
        if not mid or mid in seen:
            continue
        if provider == "openrouter" and not is_free_model("openrouter", mid):
            continue
        seen.add(mid)
        entry = dict(m)
        entry["provider"] = provider
        outputs = [str(x).lower() for x in (entry.get("output_modalities") or [])]
        non_chat_live = bool(outputs) and "text" not in outputs
        if non_chat_live:
            entry["modality"] = "audio" if "audio" in outputs else "embedding"
            entry.setdefault("category", "specialized")
            entry.setdefault("capability_label", "Non-Chat Modality (Embed/Audio)")
        entry.setdefault("category", "vision" if entry.get("vision") else "summary")
        entry.setdefault("modality", "chat")
        merged.append(entry)
    return merged


def annotate_catalog_health(models: list[dict], db=None) -> list[dict]:
    health = get_probe_health(db)
    out = []
    for m in models:
        entry = dict(m)
        res = health.get((entry.get("provider", ""), entry.get("id", "")))
        if res:
            entry["health_status"] = res.get("status")
            entry["probe_latency_ms"] = res.get("latency_ms")
            entry["health"] = res
            entry["unavailable"] = res.get("status") == "unavailable"
        else:
            entry.setdefault("health_status", None)
            entry.setdefault("probe_latency_ms", None)
            entry.setdefault("unavailable", False)
        out.append(entry)
    return out


async def test_provider_key(provider: str, api_key: str) -> dict:
    started = time.perf_counter()

    def done(ok: bool, status_code: int, message: str) -> dict:
        return {"ok": ok, "status_code": status_code,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "message": redact(message)}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            if provider == "openrouter":
                resp = await client.get(f"{OPENROUTER_BASE}/auth/key", headers={"Authorization": f"Bearer {api_key}"})
            else:
                resp = await client.get(f"{NVIDIA_BASE}/models", headers={"Authorization": f"Bearer {api_key}"})
    except httpx.TimeoutException:
        return done(False, 0, "Timeout — the provider did not respond in time. Check your network and retry.")
    except httpx.ConnectError:
        return done(False, 0, "Network error — could not reach the provider. Check connectivity and retry.")
    except Exception as exc:
        return done(False, 0, f"Connection failed: {redact(str(exc))[:160] or 'unexpected error'}")
    if resp.status_code == 200:
        return done(True, 200, "Connection successful — key accepted by provider.")
    if resp.status_code in (401, 403):
        return done(False, resp.status_code, "Invalid API key — the provider rejected this credential. Re-copy the key and try again.")
    if resp.status_code == 429:
        return done(False, resp.status_code, "Rate limited — the provider throttled this key. Wait a moment and retry.")
    if resp.status_code >= 500:
        return done(False, resp.status_code, f"Provider server error (HTTP {resp.status_code}) — try again shortly.")
    return done(False, resp.status_code, f"Provider rejected the request (HTTP {resp.status_code}).")


async def test_openrouter_pipeline(api_key: str) -> dict:
    """Live OpenRouter health test: auth probe (/auth/key) + live /models
    catalog, then minimal text and vision pings against the first models that
    ACTUALLY exist in the live catalog (up to 3 candidates each, 1.5s backoff
    on 429; vision timeout 45s, text 30s). Returns legacy keys {ok, text_ok,
    vision_ok, latency_ms, model_responded, error} plus the unified tester
    shape {auth_valid, text:{ok,latency_ms,message,model}, vision:{...},
    models_count, free_models_count, message}."""
    started = time.perf_counter()
    out: dict[str, Any] = {
        "ok": False, "text_ok": False, "vision_ok": False, "auth_valid": False,
        "latency_ms": 0.0, "model_responded": "", "error": "", "message": "",
        "text": {"ok": False, "latency_ms": 0.0, "message": "", "model": "openrouter/free"},
        "vision": {"ok": False, "latency_ms": 0.0, "message": "", "model": "google/gemma-4-26b-a4b-it:free"},
        "models_count": 0, "free_models_count": 0,
    }
    errors: list[str] = []
    live_models: list[dict] = []
    try:
        async with httpx.AsyncClient(timeout=VISION_TIMEOUT_SECONDS) as client:
            resp = await client.get(f"{OPENROUTER_BASE}/models",
                                    headers={"Authorization": f"Bearer {api_key}"})
        if resp.status_code != 200:
            body = redact(resp.text or "")[:300]
            logger.warning("OpenRouter pipeline test catalog failed status=%s body=%s", resp.status_code, body)
            errors.append(f"catalog HTTP {resp.status_code}: {body[:160]}")
            if resp.status_code in (401, 403):
                out["error"] = "Invalid API key — OpenRouter rejected this credential. Re-copy the key and try again."
                out["message"] = out["error"]
                out["text"]["message"] = "Not tested — authentication failed."
                out["vision"]["message"] = "Not tested — authentication failed."
                out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
                return out
        else:
            # NOTE: OpenRouter's /models catalog is public (200 even with a
            # bad key), so it must NOT be used as the auth signal — the
            # /auth/key probe below decides auth_valid.
            try:
                raw_models = resp.json().get("data") or []
            except Exception:
                raw_models = []
            ids = [m.get("id", "") for m in raw_models]
            live_models = []
            for m in raw_models:
                arch = m.get("architecture") or {}
                modalities = arch.get("input_modalities") or []
                params = m.get("supported_parameters") or []
                live_models.append({
                    "id": m.get("id"),
                    "vision": ("image" in modalities) or ("vision" in params) or ("image" in params),
                    "input_modalities": modalities,
                    "output_modalities": arch.get("output_modalities") or [],
                })
            out["models_count"] = len(ids)
            out["free_models_count"] = sum(1 for mid in ids if is_free_model("openrouter", mid))
    except Exception as exc:
        errors.append(f"catalog request failed: {redact(str(exc))[:160]}")
    try:
        async with httpx.AsyncClient(timeout=VISION_TIMEOUT_SECONDS) as client:
            auth_resp = await client.get(f"{OPENROUTER_BASE}/auth/key",
                                         headers={"Authorization": f"Bearer {api_key}"})
        if auth_resp.status_code == 200:
            out["auth_valid"] = True
        elif auth_resp.status_code in (401, 403):
            out["error"] = "Invalid API key — OpenRouter rejected this credential. Re-copy the key and try again."
            out["message"] = out["error"]
            out["text"]["message"] = "Not tested — authentication failed."
            out["vision"]["message"] = "Not tested — authentication failed."
            out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
            return out
        else:
            errors.append(f"auth probe HTTP {auth_resp.status_code}")
    except Exception as exc:
        errors.append(f"auth probe request failed: {redact(str(exc))[:160]}")
    text_candidates = live_text_candidates("openrouter", live_models, limit=3)
    if text_candidates:
        out["text"]["model"] = text_candidates[0]
    for candidate in text_candidates:
        t0 = time.perf_counter()
        try:
            await _chat_completion("openrouter", api_key, {
                "model": candidate,
                "messages": [{"role": "user", "content": "Reply with OK."}],
                "max_tokens": 5, "temperature": 0,
            }, timeout=SUMMARY_TIMEOUT_SECONDS)
            out["text_ok"] = True
            out["auth_valid"] = True
            out["model_responded"] = candidate
            out["text"].update({"ok": True, "model": candidate,
                                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                "message": f"Text ping succeeded ({candidate})."})
            break
        except Exception as exc:
            msg = _exc_text(exc)[:200]
            errors.append(f"text ping failed ({candidate}): {msg}")
            out["text"].update({"ok": False, "model": candidate,
                                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                "message": f"Text ping failed ({candidate}): {msg}"})
            if "429" in str(exc):
                await asyncio.sleep(FAILOVER_RETRY_DELAY_SECONDS)
    if not text_candidates:
        errors.append("text ping failed: no live text model found in the OpenRouter catalog for this key")
        out["text"]["message"] = "Text ping failed — no live text model in catalog."
    vision_candidates = live_vision_candidates("openrouter", live_models, limit=3)
    if vision_candidates:
        out["vision"]["model"] = vision_candidates[0]
    for candidate in vision_candidates:
        t0 = time.perf_counter()
        try:
            await _chat_completion("openrouter", api_key, _vision_payload(
                candidate, _test_image_b64(), 0.2), timeout=VISION_TIMEOUT_SECONDS)
            out["vision_ok"] = True
            out["model_responded"] = candidate
            out["vision"].update({"ok": True, "model": candidate,
                                  "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                  "message": f"Vision ping succeeded ({candidate})."})
            break
        except Exception as exc:
            msg = _exc_text(exc)[:200]
            errors.append(f"vision ping failed ({candidate}): {msg}")
            out["vision"].update({"ok": False, "model": candidate,
                                  "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                  "message": f"Vision ping failed ({candidate}): {msg}"})
            if "429" in str(exc):
                await asyncio.sleep(FAILOVER_RETRY_DELAY_SECONDS)
    if not vision_candidates:
        errors.append("vision ping failed: no live vision model found in the OpenRouter catalog for this key")
        out["vision"]["message"] = "Vision ping failed — no live vision model in catalog."
    out["ok"] = bool(out["text_ok"] and out["vision_ok"])
    if out["ok"]:
        out["message"] = (
            f"OpenRouter key valid — text and vision pings succeeded. "
            f"{out['free_models_count']} free models detected in the catalog."
        )
    else:
        parts = (["Auth valid."] if out.get("auth_valid") else []) + [
            "Text ping OK." if out["text_ok"] else "Text ping FAILED.",
            "Vision ping OK." if out["vision_ok"] else "Vision ping FAILED.",
        ]
        detail = redact("; ".join(errors))[:360]
        out["error"] = redact(" ".join(parts) + (f" {detail}" if detail else ""))[:500]
        out["message"] = out["error"]
    out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return out


async def test_nvidia_pipeline(api_key: str, model: str | None = None) -> dict:
    """Live NVIDIA NIM health test: list live models on the key
    (GET /v1/models = auth + catalog), then ping text and vision models that
    ACTUALLY exist in the live catalog (up to 3 candidates each, 1.5s backoff
    on 429; vision timeout 45s, text 30s). No hard-coded EOL slugs are ever
    pinged unless present live. Returns legacy keys {ok, available_vlm_models,
    latency_ms, error} plus the unified tester shape {auth_valid,
    text:{ok,latency_ms,message,model}, vision:{...}, models_count,
    free_models_count, message}."""
    started = time.perf_counter()
    out: dict[str, Any] = {
        "ok": False, "available_vlm_models": [], "latency_ms": 0.0, "error": "",
        "auth_valid": False, "text_ok": False, "vision_ok": False, "message": "",
        "text": {"ok": False, "latency_ms": 0.0, "message": "", "model": ""},
        "vision": {"ok": False, "latency_ms": 0.0, "message": "", "model": ""},
        "models_count": 0, "free_models_count": 0, "model_responded": "",
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=VISION_TIMEOUT_SECONDS) as client:
            resp = await client.get(f"{NVIDIA_BASE}/models", headers=headers)
    except Exception as exc:
        out["error"] = redact(f"models request failed: {exc}")[:300]
        out["message"] = f"Could not reach NVIDIA NIM: {out['error']}"
        out["text"]["message"] = "Not tested — catalog request failed."
        out["vision"]["message"] = "Not tested — catalog request failed."
        out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        return out
    if resp.status_code != 200:
        body = redact(resp.text or "")[:300]
        logger.warning("NVIDIA pipeline test catalog failed status=%s body=%s", resp.status_code, body)
        out["error"] = ("Invalid API key — NVIDIA rejected this credential. Re-copy the key and try again."
                        if resp.status_code in (401, 403) else f"models HTTP {resp.status_code}: {body[:160]}")
        out["message"] = out["error"]
        out["text"]["message"] = "Not tested — authentication failed."
        out["vision"]["message"] = "Not tested — authentication failed."
        out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        return out
    out["auth_valid"] = True
    try:
        live_models = [{"id": m.get("id")} for m in (resp.json().get("data") or []) if m.get("id")]
    except Exception:
        live_models = []
    ids = [m["id"] for m in live_models]
    out["models_count"] = len(ids)
    out["free_models_count"] = sum(1 for mid in ids if is_free_model("nvidia", mid))
    out["available_vlm_models"] = [mid for mid in ids if _nv_is_vision(mid)]
    errors: list[str] = []
    text_candidates = live_text_candidates("nvidia", live_models, limit=3)
    if text_candidates:
        out["text"]["model"] = text_candidates[0]
    for candidate in text_candidates:
        t0 = time.perf_counter()
        try:
            await _chat_completion("nvidia", api_key, {
                "model": candidate,
                "messages": [{"role": "user", "content": "Reply with OK."}],
                "max_tokens": 5, "temperature": 0,
            }, timeout=SUMMARY_TIMEOUT_SECONDS)
            out["text_ok"] = True
            out["text"].update({"ok": True, "model": candidate,
                                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                "message": f"Text ping succeeded ({candidate})."})
            break
        except Exception as exc:
            msg = _exc_text(exc)[:200]
            errors.append(f"text ping failed ({candidate}): {msg}")
            out["text"].update({"ok": False, "model": candidate,
                                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                "message": f"Text ping failed ({candidate}): {msg}"})
            if "429" in str(exc):
                await asyncio.sleep(FAILOVER_RETRY_DELAY_SECONDS)
    if not text_candidates:
        errors.append("text ping failed: no live text model found in the NVIDIA catalog for this key")
        out["text"]["message"] = "Text ping failed — no live text model in catalog."
    vision_candidates = live_vision_candidates("nvidia", live_models, limit=3, preferred=model)
    if not vision_candidates and (model or "").strip():
        vision_candidates = [(model or "").strip()]
    if vision_candidates:
        out["vision"]["model"] = vision_candidates[0]
    for candidate in vision_candidates:
        t0 = time.perf_counter()
        try:
            await _chat_completion("nvidia", api_key, _vision_payload(candidate, _test_image_b64(), 0.2),
                                   timeout=VISION_TIMEOUT_SECONDS)
            out["vision_ok"] = True
            out["model_responded"] = candidate
            out["vision"].update({"ok": True, "model": candidate,
                                  "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                  "message": f"Vision ping succeeded ({candidate})."})
            break
        except Exception as exc:
            msg = redact(f"vision ping to {candidate} failed: {_exc_text(exc)}")[:400]
            errors.append(msg)
            out["vision"].update({"ok": False, "model": candidate,
                                  "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                  "message": msg})
            if "429" in str(exc):
                await asyncio.sleep(FAILOVER_RETRY_DELAY_SECONDS)
    if not vision_candidates:
        errors.append("vision ping failed: no live vision model found in the NVIDIA catalog for this key")
        out["vision"]["message"] = "Vision ping failed — no live vision model in catalog."
    out["ok"] = bool(out["auth_valid"] and out["text_ok"] and out["vision_ok"])
    if out["ok"]:
        out["message"] = (
            f"NVIDIA NIM key valid — text ({out['text'].get('model')}) and vision ({out['vision'].get('model')}) "
            f"pings succeeded. {len(out['available_vlm_models'])} vision model(s) detected on this key."
        )
    else:
        parts = (["Auth valid."] if out.get("auth_valid") else []) + [
            "Text ping OK." if out["text_ok"] else "Text ping FAILED.",
            "Vision ping OK." if out["vision_ok"] else "Vision ping FAILED.",
        ]
        detail = redact("; ".join(errors))[:360]
        out["error"] = redact(" ".join(parts) + (f" {detail}" if detail else ""))[:500]
        out["message"] = out["error"]
    out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return out


PROBE_SLOW_THRESHOLD_MS = 15000.0


def _classify_probe_error(exc: Exception) -> tuple[str, str]:
    text = str(exc)
    low = text.lower()
    detail = redact(text)[:240]
    if "429" in text or "rate" in low and "limit" in low:
        return "rate_limited", f"Rate-limited (429) — temporary: {detail}"
    if "404" in text or "410" in text or "not found" in low or "deprecated" in low or "end of life" in low or "eol" in low:
        return "unavailable", f"Flagged / unavailable (404/410 EOL): {detail}"
    if "401" in text or "403" in text or "unauthorized" in low or "invalid api key" in low:
        return "unavailable", f"Authentication rejected: {detail}"
    if "timeout" in low or "timed out" in low:
        return "error", f"Timed out: {detail}"
    return "error", detail or "Probe failed"


async def probe_all_models(db=None) -> dict:
    """Probe every registered model (13 OpenRouter free + 4 specified NVIDIA
    vision + any additional live NVIDIA models) with the stored keys.
    Vision models get a 128x128 JPEG one-sentence ping (45s); chat/summary
    models get a structured-JSON text ping (30s); embedding/audio models are
    flagged Non-Chat without a chat call. Results persist to ModelProbeResult
    so catalog dropdowns can show health dot + latency and routing skips
    flagged-unavailable models."""
    started = time.perf_counter()
    results: list[dict] = []

    def record(provider: str, model_id: str, category: str, status: str,
               latency_ms: float | None, details: str) -> None:
        results.append({
            "provider": provider, "model": model_id, "model_id": model_id,
            "category": category, "status": status,
            "latency_ms": round(latency_ms, 1) if latency_ms is not None else None,
            "details": redact(details)[:500],
        })

    try:
        probe_img = _probe_image_b64()
    except Exception:
        probe_img = _test_image_b64()

    # OpenRouter: all 13 specified free models (live catalog merged for names/vision flags)
    or_key = _active_key(db, "openrouter") if db is not None else ""
    or_live: dict[str, dict] = {}
    if or_key:
        try:
            live = await fetch_openrouter_catalog(or_key, force=True)
            or_live = {m.get("id"): m for m in live.get("models", []) if m.get("id")}
        except Exception:
            or_live = {}
    for model_id in OPENROUTER_FREE_MODELS:
        entry = catalog_entry("openrouter", model_id) or or_live.get(model_id) or {}
        category = entry.get("category") or "text"
        if is_non_chat_model("openrouter", model_id):
            record("openrouter", model_id, "specialized", "non_chat", None,
                   f"Non-Chat Modality ({entry.get('capability_label') or entry.get('modality') or 'Embed/Audio'}) — not chat-probed")
            continue
        if not or_key:
            record("openrouter", model_id, category, "skipped_no_key", None, "No active OpenRouter key stored")
            continue
        is_vision = bool(entry.get("vision")) or model_id in OPENROUTER_VISION_MODELS
        # openrouter/free untagged live entries: probe as vision-capable router via its registered vision flag
        t0 = time.perf_counter()
        try:
            if is_vision:
                await _chat_completion("openrouter", or_key,
                                       _vision_payload(model_id, probe_img, 0.2),
                                       timeout=VISION_TIMEOUT_SECONDS)
                kind = "vision"
            else:
                await _chat_completion("openrouter", or_key, {
                    "model": model_id,
                    "messages": [{"role": "user", "content": 'Reply with JSON only: {"ok": true}'}],
                    "max_tokens": 32, "temperature": 0,
                }, timeout=SUMMARY_TIMEOUT_SECONDS)
                kind = "text"
            latency = (time.perf_counter() - t0) * 1000
            status = "slow" if latency > PROBE_SLOW_THRESHOLD_MS else "working"
            record("openrouter", model_id, category if kind == "text" else "vision", status, latency,
                   f"{'Slow' if status == 'slow' else 'Working'} — {kind} ping responded in {latency:.0f}ms")
        except Exception as exc:
            latency = (time.perf_counter() - t0) * 1000
            status, details = _classify_probe_error(exc)
            record("openrouter", model_id, category, status, latency, details)

    # NVIDIA: 4 specified vision + discovered live models
    nv_key = _active_key(db, "nvidia") if db is not None else ""
    nv_models: list[dict] = [dict(m) for m in NVIDIA_CURATED_MODELS]
    if nv_key:
        try:
            live = await fetch_nvidia_catalog(nv_key)
            nv_models = merge_catalogs("nvidia", live.get("models", []))
        except Exception:
            pass
    for entry in nv_models:
        model_id = entry.get("id") or ""
        if not model_id:
            continue
        category = entry.get("category") or ("vision" if entry.get("vision") else "summary")
        if is_non_chat_model("nvidia", model_id):
            record("nvidia", model_id, "specialized", "non_chat", None,
                   "Non-Chat Modality (Embed/Audio) — not chat-probed")
            continue
        if not nv_key:
            record("nvidia", model_id, category, "skipped_no_key", None, "No active NVIDIA NIM key stored")
            continue
        is_vision = bool(entry.get("vision")) or _nv_is_vision(model_id)
        t0 = time.perf_counter()
        try:
            if is_vision:
                await _chat_completion("nvidia", nv_key,
                                       _vision_payload(model_id, probe_img, 0.2),
                                       timeout=VISION_TIMEOUT_SECONDS)
                kind = "vision"
            else:
                await _chat_completion("nvidia", nv_key, {
                    "model": model_id,
                    "messages": [{"role": "user", "content": 'Reply with JSON only: {"ok": true}'}],
                    "max_tokens": 32, "temperature": 0,
                }, timeout=SUMMARY_TIMEOUT_SECONDS)
                kind = "text"
            latency = (time.perf_counter() - t0) * 1000
            status = "slow" if latency > PROBE_SLOW_THRESHOLD_MS else "working"
            record("nvidia", model_id, category if kind == "text" else "vision", status, latency,
                   f"{'Slow' if status == 'slow' else 'Working'} — {kind} ping responded in {latency:.0f}ms")
        except Exception as exc:
            latency = (time.perf_counter() - t0) * 1000
            status, details = _classify_probe_error(exc)
            record("nvidia", model_id, category, status, latency, details)

    _persist_probe_results(db, results)
    counts: dict[str, int] = {}
    for res in results:
        counts[res["status"]] = counts.get(res["status"], 0) + 1
    return {
        "ok": True,
        "results": results,
        "count": len(results),
        "counts": counts,
        "latency_ms": round((time.perf_counter() - started) * 1000, 1),
        "message": f"Probed {len(results)} model(s): {counts}.",
    }

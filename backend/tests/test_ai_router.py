import asyncio
import json

import pytest

from app.services import ai_router
from app.services.ai_router import TriageResponse, deterministic_fallback_triage, parse_and_validate

CTX = {
    "cv": {"forel_ule_index": 13, "forel_ule_label": "Eutrophic green / yellow-green", "visual_turbidity_score": 62.0,
           "estimated_ntu_band": "25–100 NTU High", "algal_bloom_risk": "HIGH", "algal_area_pct": 41.0, "cv_risk_score": 66.0},
    "ml": {"potability_probability": 0.31, "confidence_interval_low": 0.1, "confidence_interval_high": 0.52,
           "confidence_label": "MODERATE", "data_completeness": 0.42, "provided_count": 5},
    "regulatory": {"standard": "WHO", "violations": [{"label": "Nitrate", "value": 62.0, "unit": "mg/L", "limit": "<= 50.0",
                                                       "message": "Nitrate = 62.0 mg/L exceeds limit <= 50.0 mg/L"}],
                   "critical_overrides": [{"label": "Nitrate", "value": 62.0, "unit": "mg/L", "limit": "<= 50.0",
                                            "message": "Nitrate = 62.0 mg/L exceeds limit <= 50.0 mg/L"}]},
    "fusion": {"severity": "CRITICAL", "water_risk_index": 91.0, "warnings": ["Hard safety override"]},
    "tabular_norm": {"Nitrate": 62.0, "Turbidity": 22.0},
    "water_type": "surface", "location_label": "Bellandur Lake outfall, Bengaluru",
    "latitude": 12.9235, "longitude": 77.6572, "regulatory_standard": "WHO", "timestamp": "2026-01-01T00:00:00",
}

VALID_JSON = json.dumps({
    "severity": "WARNING", "executive_summary": "Unsafe nitrate levels measured at 62 mg/L.",
    "empirical_citations": ["Nitrate = 62.0 mg/L exceeds limit <= 50.0 mg/L"],
    "immediate_public_health_actions": ["Do not drink untreated."],
    "likely_contamination_drivers": ["Agricultural runoff"],
    "recommended_lab_followup": ["E. coli test"],
    "civic_escalation_required": True,
    "civic_escalation_letter": {"subject": "Alert", "target_authority": "Water Board", "formal_body": "Please inspect."},
    "uncertainty_and_limitations": "Microbes not measured.",
})


def test_deterministic_fallback_matches_schema():
    triage = deterministic_fallback_triage(CTX)
    parsed = TriageResponse.model_validate(triage)
    assert parsed.severity == "CRITICAL"
    assert parsed.civic_escalation_required is True
    assert parsed.empirical_citations


def test_parse_and_validate_heals_fenced_json():
    parsed = parse_and_validate(f"```json\n{VALID_JSON}\n```")
    assert parsed.severity == "WARNING"


def test_router_falls_back_when_no_key(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "")
    triage, meta = asyncio.run(ai_router.generate_triage(dict(CTX), db=None))
    assert meta["fallback_used"] is True
    assert meta["model_used"] == "AquaLens Local AI Engine (Offline Parity v2)"
    TriageResponse.model_validate(triage)


def test_router_falls_back_on_upstream_500(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "sk-or-fake-key-for-test")

    async def boom(*args, **kwargs):
        raise RuntimeError("500 upstream unavailable")

    monkeypatch.setattr(ai_router, "_call_openrouter", boom)
    triage, meta = asyncio.run(ai_router.generate_triage(dict(CTX), db=None))
    assert meta["fallback_used"] is True
    assert "500" in meta["error_message"] or "upstream" in meta["error_message"]
    TriageResponse.model_validate(triage)


def test_router_success_and_severity_grounding(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "sk-or-fake-key-for-test")

    async def ok(*args, **kwargs):
        return VALID_JSON, 120, 80, 0.001

    monkeypatch.setattr(ai_router, "_call_openrouter", ok)
    triage, meta = asyncio.run(ai_router.generate_triage(dict(CTX), db=None))
    assert meta["fallback_used"] is False
    assert meta["schema_valid"] is True
    assert triage["severity"] == "CRITICAL"  # corrected to deterministic fusion severity


def test_filter_catalog_by_capability_and_query():
    models = [
        {"id": "a/vision-pro", "name": "Vision Pro", "vision": True, "structured_outputs": True, "pricing": {"prompt": "0.000001"}},
        {"id": "b/text-only", "name": "Text Only", "vision": False, "structured_outputs": True, "pricing": {"prompt": "0.0000005"}},
        {"id": "c/plain", "name": "Plain", "vision": False, "structured_outputs": False, "pricing": {}},
    ]
    assert [m["id"] for m in ai_router.filter_catalog(models, vision_only=True)] == ["a/vision-pro"]
    assert {m["id"] for m in ai_router.filter_catalog(models, structured_only=True)} == {"a/vision-pro", "b/text-only"}
    assert [m["id"] for m in ai_router.filter_catalog(models, query="vision")] == ["a/vision-pro"]
    assert {m["id"] for m in ai_router.filter_catalog(models, max_prompt_price=0.0000006)} == {"b/text-only", "c/plain"}


def test_nvidia_fallback_chain_used(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "nvapi-fake-key-for-test")
    monkeypatch.setattr(ai_router, "_router_config", lambda db: {
        "active_provider": "nvidia", "primary_model": "bad/model",
        "fallback_models_json": json.dumps(["good/model"]), "temperature": 0.2, "max_tokens": 800,
    })
    calls = []

    async def flaky(api_key, model_id, prompt, temperature, max_tokens, timeout=None):
        calls.append(model_id)
        if model_id == "bad/model":
            raise RuntimeError("404 model not found")
        return VALID_JSON, 90, 60, 0.0

    monkeypatch.setattr(ai_router, "_call_nvidia", flaky)
    triage, meta = asyncio.run(ai_router.generate_triage(
        dict(CTX), db=None, override_provider="nvidia", override_model="bad/model"))
    assert calls == ["bad/model", "good/model"]
    assert meta["model_used"] == "nvidia:good/model"
    assert meta["fallback_used"] is False
    TriageResponse.model_validate(triage)


VISION_JSON = json.dumps({
    "visual_category": "algal bloom surface water",
    "detected_hazards": ["green algae mat", "surface scum"],
    "visual_severity": "WARNING",
    "visual_risk_score": 72,
    "visual_observation": "Dense green film covers much of the surface.",
})

DUAL_STAGE_CFG = {
    "vision_provider": "nvidia", "vision_model": "nvidia/cosmos3-nano-reasoner",
    "vision_fallbacks": ["google/paligemma"],
    "summary_provider": "openrouter", "summary_model": "google/gemma-4-31b-it:free",
    "summary_fallbacks": ["google/gemma-4-26b-a4b-it:free", "openrouter/free"],
    "active_provider": "openrouter", "primary_model": "google/gemma-4-31b-it:free",
    "fallback_models_json": json.dumps(["google/gemma-4-26b-a4b-it:free", "openrouter/free"]),
    "temperature": 0.2, "max_tokens": 1400, "vision_enabled": True,
}


def _tiny_png_bytes(w=320, h=240):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (w, h), (40, 120, 90)).save(buf, "PNG")
    return buf.getvalue()


def _as_models(entries):
    return [e["model"] if isinstance(e, dict) else e for e in entries]


def test_zero_paid_models_in_default_config():
    cfg = ai_router._router_config(None)
    chains = [
        ("openrouter", ai_router.OPENROUTER_VISION_CHAIN),
        ("nvidia", ai_router.NVIDIA_VISION_CHAIN),
        ("openrouter", ai_router.OPENROUTER_SUMMARY_CHAIN),
        ("nvidia", ai_router.NVIDIA_SUMMARY_CHAIN),
        ("openrouter", [cfg["vision_model"], *_as_models(cfg["vision_fallbacks"])]),
        ("openrouter", [cfg["summary_model"], *_as_models(cfg["summary_fallbacks"])]),
        ("openrouter", [m["id"] for m in ai_router.OFFLINE_OPENROUTER_CATALOG]),
    ]
    for provider, chain in chains:
        for model in chain:
            assert model not in ai_router.PAID_MODELS, model
            assert ai_router.is_free_model(provider, model), model
    assert ai_router.OPENROUTER_VISION_CHAIN == [
        "google/gemma-4-26b-a4b-it:free", "google/gemma-4-31b-it:free", "openrouter/free"]
    assert ai_router.OPENROUTER_SUMMARY_CHAIN == [
        "google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free", "openrouter/free",
        "recursive/flint-latest:free", "perplexity/decider-flash-latest:free",
        "perplexity/decider-latest:free", "antdigital/lingdt-decision-fast-1.0:free",
        "respan/span-01-lite:free"]
    assert ai_router.NVIDIA_VISION_CHAIN == [
        "nvidia/cosmos3-nano-reasoner", "google/paligemma",
        "nvidia/ising-calibration-1.5-31b", "nvidia/ising-calibration-1-35b-a3b"]
    # sanitize_chain drops paid models and falls back to the free default chain
    head, rest = ai_router.sanitize_chain(
        "openrouter", "openai/gpt-4o-mini", ["google/gemini-2.0-flash-001", "openrouter/free"],
        ai_router.OPENROUTER_SUMMARY_CHAIN)
    assert head == "openrouter/free"
    assert all(ai_router.is_free_model("openrouter", m) for m in [head, *rest])
    head, _ = ai_router.sanitize_chain(
        "openrouter", "openai/gpt-4o-mini", ["anthropic/claude-sonnet-4"],
        ai_router.OPENROUTER_SUMMARY_CHAIN)
    assert head == ai_router.OPENROUTER_SUMMARY_CHAIN[0]


def test_all_specified_free_models_registered_provider_scoped():
    assert len(ai_router.OPENROUTER_FREE_MODELS) == 13
    assert len(set(ai_router.OPENROUTER_FREE_MODELS)) == 13
    assert ai_router.OPENROUTER_VISION_MODELS == ai_router.OPENROUTER_VISION_CHAIN
    assert ai_router.OPENROUTER_SUMMARY_MODELS == ai_router.OPENROUTER_SUMMARY_CHAIN
    assert ai_router.OPENROUTER_SPECIALIZED_MODELS == [
        "nvidia/nemotron-3.5-embed-1b:free", "fish-audio/transcribe-2-pro:free",
        "fish-audio/s3-pro:free", "fish-audio/s2.1-pro-free", "heygen/heygen-voice-turbo:free"]
    assert len(ai_router.OFFLINE_OPENROUTER_CATALOG) == 13
    assert {m["id"] for m in ai_router.OFFLINE_OPENROUTER_CATALOG} == set(ai_router.OPENROUTER_FREE_MODELS)
    assert all(m["provider"] == "openrouter" for m in ai_router.OFFLINE_OPENROUTER_CATALOG)
    assert ai_router.NVIDIA_SPECIFIED_VISION_MODELS == [
        "nvidia/cosmos3-nano-reasoner", "google/paligemma",
        "nvidia/ising-calibration-1.5-31b", "nvidia/ising-calibration-1-35b-a3b"]
    assert {m["id"] for m in ai_router.NVIDIA_CURATED_MODELS if m["vision"]} == set(ai_router.NVIDIA_SPECIFIED_VISION_MODELS)
    # Specialized models are categorized/labelled and never chat-probed/routed
    labels = {m["id"]: m.get("capability_label") for m in ai_router.OFFLINE_OPENROUTER_CATALOG}
    assert labels["nvidia/nemotron-3.5-embed-1b:free"] == "Multimodal Embedding"
    assert labels["fish-audio/transcribe-2-pro:free"] == "Speech-to-Text"
    assert labels["fish-audio/s3-pro:free"] == "Text-to-Speech"
    for mid in ai_router.OPENROUTER_SPECIALIZED_MODELS:
        assert ai_router.is_non_chat_model("openrouter", mid)
        assert mid not in ai_router.OPENROUTER_SUMMARY_CHAIN
        assert mid not in ai_router.OPENROUTER_VISION_CHAIN


def test_provider_scoped_catalogs_do_not_leak():
    or_ids = {m["id"] for m in ai_router.PROVIDER_FREE_CATALOGS["openrouter"]}
    nv_ids = {m["id"] for m in ai_router.PROVIDER_FREE_CATALOGS["nvidia"]}
    assert or_ids == set(ai_router.OPENROUTER_FREE_MODELS)
    assert nv_ids == set(ai_router.NVIDIA_SPECIFIED_VISION_MODELS) | {"minimaxai/minimax-m3.1-flash"}
    assert "meta/llama-3.3-70b-instruct" not in nv_ids


def test_timeouts_are_45s_vision_30s_summary():
    assert ai_router.VISION_TIMEOUT_SECONDS == 45.0
    assert ai_router.SUMMARY_TIMEOUT_SECONDS == 30.0
    assert ai_router.FAILOVER_RETRY_DELAY_SECONDS == 1.5


def test_structured_fallbacks_sanitize_and_parse():
    raw = [
        {"provider": "nvidia", "model": "google/paligemma"},
        {"provider": "openrouter", "model": "google/gemma-4-31b-it:free"},
        {"provider": "openrouter", "model": "google/gemma-4-31b-it:free"},  # dup
        {"provider": "openrouter", "model": "openai/gpt-4o"},  # paid -> dropped
        {"provider": "openrouter", "model": "fish-audio/s3-pro:free"},  # non-chat -> dropped
        "google/gemma-4-26b-a4b-it:free",  # legacy string -> primary provider
    ]
    out = ai_router.sanitize_structured_fallbacks("openrouter", "google/gemma-4-26b-a4b-it:free", raw, [])
    assert out == [{"provider": "nvidia", "model": "google/paligemma"},
                   {"provider": "openrouter", "model": "google/gemma-4-31b-it:free"}]
    # primary pair dropped, JSON-string storage parses identically
    parsed = ai_router.parse_structured_fallbacks(json.dumps(raw), "openrouter")
    assert parsed[0] == {"provider": "nvidia", "model": "google/paligemma"}
    assert ai_router.normalize_attempts(raw, "openrouter") == [
        ("nvidia", "google/paligemma"), ("openrouter", "google/gemma-4-31b-it:free"),
        ("openrouter", "google/gemma-4-26b-a4b-it:free")]


def test_live_candidates_only_pick_models_that_exist():
    live_or = [{"id": "google/gemma-4-26b-a4b-it:free", "vision": True, "input_modalities": ["image"]}
               ]
    assert ai_router.live_text_candidates("openrouter", live_or) == ["google/gemma-4-26b-a4b-it:free"]
    assert ai_router.live_vision_candidates("openrouter", live_or) == ["google/gemma-4-26b-a4b-it:free"]
    live_nv = [{"id": "nvidia/cosmos3-nano-reasoner"}, {"id": "meta/llama-3.3-70b-instruct"}]
    # nemotron curated fallback is NOT live -> never pinged; live text model picked instead
    assert ai_router.live_text_candidates("nvidia", live_nv) == ["meta/llama-3.3-70b-instruct", "nvidia/cosmos3-nano-reasoner"]
    assert ai_router.live_vision_candidates("nvidia", live_nv) == ["nvidia/cosmos3-nano-reasoner"]
    assert ai_router.live_text_candidates("nvidia", []) == []
    assert ai_router.live_vision_candidates("nvidia", []) == []


def test_summary_429_triggers_structured_failover(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "key-for-test")
    monkeypatch.setattr(ai_router, "_router_config", lambda db: {
        "summary_provider": "openrouter", "summary_model": "google/gemma-4-31b-it:free",
        "summary_fallbacks": [{"provider": "nvidia", "model": "minimaxai/minimax-m3.1-flash"}],
        "active_provider": "openrouter", "primary_model": "google/gemma-4-31b-it:free",
        "temperature": 0.2, "max_tokens": 1400, "vision_enabled": True,
    })
    calls = []
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    async def openrouter_429(*args, **kwargs):
        calls.append(("openrouter", args[1]))
        raise RuntimeError("429 rate limited")

    async def nvidia_ok(api_key, model_id, prompt, temperature, max_tokens, timeout=None):
        calls.append(("nvidia", model_id))
        return VALID_JSON, 90, 60, 0.0

    monkeypatch.setattr(ai_router.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(ai_router, "_call_openrouter", openrouter_429)
    monkeypatch.setattr(ai_router, "_call_nvidia", nvidia_ok)
    triage, meta = asyncio.run(ai_router.generate_triage(dict(CTX), db=None))
    assert calls == [("openrouter", "google/gemma-4-31b-it:free"),
                     ("nvidia", "minimaxai/minimax-m3.1-flash")]
    assert sleeps == [ai_router.FAILOVER_RETRY_DELAY_SECONDS]
    assert meta["model_used"] == "nvidia:minimaxai/minimax-m3.1-flash"
    assert meta["fallback_used"] is False


def test_probe_all_models_without_keys_flags_non_chat(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "")
    result = asyncio.run(ai_router.probe_all_models(db=None))
    by_model = {(r["provider"], r["model"]): r for r in result["results"]}
    assert len(result["results"]) == 13 + 5  # 13 OpenRouter + 4 NVIDIA vision + nemotron summary
    for mid in ai_router.OPENROUTER_SPECIALIZED_MODELS:
        assert by_model[("openrouter", mid)]["status"] == "non_chat", mid
    assert by_model[("openrouter", "google/gemma-4-26b-a4b-it:free")]["status"] == "skipped_no_key"
    assert by_model[("nvidia", "nvidia/cosmos3-nano-reasoner")]["status"] == "skipped_no_key"
    assert result["counts"].get("non_chat") == 5


def test_probe_error_classification():
    assert ai_router._classify_probe_error(RuntimeError("429 Too Many Requests"))[0] == "rate_limited"
    assert ai_router._classify_probe_error(RuntimeError("404 model not found"))[0] == "unavailable"
    assert ai_router._classify_probe_error(RuntimeError("410 Gone"))[0] == "unavailable"
    assert ai_router._classify_probe_error(RuntimeError("401 Unauthorized"))[0] == "unavailable"


def test_vision_fence_stripping():
    parsed = ai_router.parse_vision(f"```json\n{VISION_JSON}\n```")
    assert parsed.visual_severity == "WARNING"
    assert parsed.visual_risk_score == 72
    parsed2 = ai_router.parse_vision(f"Sure, here is the inspection:\n```\n{VISION_JSON}\n```\nDone.")
    assert parsed2.visual_category == "algal bloom surface water"
    assert parsed2.detected_hazards == ["green algae mat", "surface scum"]


def test_preprocess_image_bounds():
    import base64
    import io

    from PIL import Image

    big = Image.new("RGB", (1600, 1200), (30, 90, 60))
    buf = io.BytesIO()
    big.save(buf, "PNG")
    b64 = ai_router.preprocess_image(buf.getvalue())
    raw = base64.b64decode(b64)
    assert len(raw) < 120 * 1024
    assert raw[:2] == b"\xff\xd8"  # JPEG magic
    out = Image.open(io.BytesIO(raw))
    assert max(out.size) <= 768


def test_cross_provider_vision_fallback_nvidia_to_openrouter(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: f"key-for-{provider}")
    monkeypatch.setattr(ai_router, "_router_config", lambda db: dict(DUAL_STAGE_CFG))
    vision_calls = []

    async def nvidia_vision(api_key, model_id, image_b64, temperature=0.2, timeout=None):
        vision_calls.append(("nvidia", model_id))
        raise RuntimeError("nvidia HTTP 503: model loading")

    async def openrouter_vision(api_key, model_id, image_b64, temperature=0.2, timeout=None):
        vision_calls.append(("openrouter", model_id))
        assert image_b64  # preprocessed JPEG base64
        return f"```json\n{VISION_JSON}\n```", 300, 60, 0.0

    async def summary_ok(*args, **kwargs):
        return VALID_JSON, 120, 80, 0.0

    monkeypatch.setattr(ai_router, "_call_vision_nvidia", nvidia_vision)
    monkeypatch.setattr(ai_router, "_call_vision_openrouter", openrouter_vision)
    monkeypatch.setattr(ai_router, "_call_openrouter", summary_ok)
    triage, meta = asyncio.run(ai_router.generate_triage(
        dict(CTX), db=None, image_bytes=_tiny_png_bytes()))
    # NVIDIA chain exhausted first, then cross-provider failover to OpenRouter free VLM
    assert ("nvidia", "nvidia/cosmos3-nano-reasoner") in vision_calls
    assert ("nvidia", "google/paligemma") in vision_calls
    assert vision_calls.index(("openrouter", "google/gemma-4-26b-a4b-it:free")) > vision_calls.index(("nvidia", "google/paligemma"))
    assert meta["vision_used"] is True
    assert meta["vision_provider"] == "openrouter"
    assert meta["fallback_used"] is False
    TriageResponse.model_validate(triage)


def test_all_vision_failures_degrade_to_offline_engine(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: f"key-for-{provider}")
    monkeypatch.setattr(ai_router, "_router_config", lambda db: dict(DUAL_STAGE_CFG))

    async def vision_boom(*args, **kwargs):
        raise RuntimeError("vision HTTP 502: bad gateway")

    async def summary_boom(*args, **kwargs):
        raise RuntimeError("summary HTTP 429: rate limited")

    monkeypatch.setattr(ai_router, "_call_vision_nvidia", vision_boom)
    monkeypatch.setattr(ai_router, "_call_vision_openrouter", vision_boom)
    monkeypatch.setattr(ai_router, "_call_openrouter", summary_boom)
    triage, meta = asyncio.run(ai_router.generate_triage(
        dict(CTX), db=None, image_bytes=_tiny_png_bytes()))
    assert meta["vision_used"] is False
    assert meta["fallback_used"] is True
    assert meta["model_used"] == "AquaLens Local AI Engine (Offline Parity v2)"
    TriageResponse.model_validate(triage)


def test_pipeline_testers(monkeypatch):
    class FakeResp:
        def __init__(self, status_code=200, data=None, text=""):
            self.status_code = status_code
            self._data = data or {}
            self.text = text

        def json(self):
            return self._data

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, headers=None):
            if "openrouter" in url:
                return FakeResp(200, {"data": [{"id": "google/gemma-4-26b-a4b-it:free"}]})
            return FakeResp(200, {"data": [
                {"id": "nvidia/cosmos3-nano-reasoner"}, {"id": "meta/llama-3.3-70b-instruct"}]})

    async def chat_ok(*args, **kwargs):
        return "OK", 10, 2, 0.0

    monkeypatch.setattr(ai_router.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(ai_router, "_chat_completion", chat_ok)

    or_result = asyncio.run(ai_router.test_openrouter_pipeline("sk-or-test"))
    assert or_result["ok"] is True
    assert or_result["text_ok"] is True and or_result["vision_ok"] is True
    assert or_result["model_responded"] == "google/gemma-4-26b-a4b-it:free"
    # Unified tester shape for Admin Playground key-card badges
    assert or_result["auth_valid"] is True
    assert or_result["text"]["ok"] is True and or_result["vision"]["ok"] is True
    assert or_result["text"]["latency_ms"] >= 0 and or_result["vision"]["latency_ms"] >= 0
    assert or_result["models_count"] == 1 and or_result["free_models_count"] == 1
    assert "valid" in or_result["message"].lower()

    nv_result = asyncio.run(ai_router.test_nvidia_pipeline("nvapi-test"))
    assert nv_result["ok"] is True
    assert "nvidia/cosmos3-nano-reasoner" in nv_result["available_vlm_models"]
    assert "meta/llama-3.3-70b-instruct" not in nv_result["available_vlm_models"]
    assert nv_result["auth_valid"] is True
    assert nv_result["text"]["ok"] is True and nv_result["vision"]["ok"] is True
    assert nv_result["vision"]["model"] == "nvidia/cosmos3-nano-reasoner"
    assert nv_result["models_count"] == 2
    assert "valid" in nv_result["message"].lower()


def test_force_offline_skips_both_cloud_stages(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: f"key-for-{provider}")
    monkeypatch.setattr(ai_router, "_router_config", lambda db: dict(DUAL_STAGE_CFG))
    calls = []

    async def boom(*args, **kwargs):
        calls.append(1)
        raise AssertionError("cloud must not be called in strict offline mode")

    monkeypatch.setattr(ai_router, "_call_vision_nvidia", boom)
    monkeypatch.setattr(ai_router, "_call_vision_openrouter", boom)
    monkeypatch.setattr(ai_router, "_call_openrouter", boom)
    monkeypatch.setattr(ai_router, "_call_nvidia", boom)
    triage, meta = asyncio.run(ai_router.generate_triage(
        dict(CTX), db=None, image_bytes=_tiny_png_bytes(), force_offline=True))
    assert calls == []
    assert meta["vision_used"] is False
    assert meta["fallback_used"] is True
    assert meta["model_used"] == "AquaLens Local AI Engine (Offline Parity v2)"
    TriageResponse.model_validate(triage)


def test_run_vision_stage_standalone(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: f"key-for-{provider}")
    monkeypatch.setattr(ai_router, "_router_config", lambda db: dict(DUAL_STAGE_CFG))

    async def ok_vision(api_key, model_id, image_b64, temperature=0.2, timeout=None):
        return VISION_JSON, 300, 60, 0.0

    monkeypatch.setattr(ai_router, "_call_vision_nvidia", ok_vision)
    stage = asyncio.run(ai_router.run_vision_stage(_tiny_png_bytes(), dict(DUAL_STAGE_CFG), None))
    assert stage["provider"] == "nvidia"
    assert stage["model"] == "nvidia/cosmos3-nano-reasoner"
    assert stage["result"]["visual_severity"] == "WARNING"
    assert stage["latency_ms"] >= 0

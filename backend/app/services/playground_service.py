"""Admin Playground diagnostic engine: runs the full 4-stage AquaLens
pipeline (OpenCV optical -> offline trained Visual ML -> cloud VLM ->
triage/fusion) in either Strictly Offline or Hybrid Online mode, and the
6-sample Online-vs-Offline benchmark. No inspection record is persisted;
this is a live diagnostic surface for administrators."""

import time
from datetime import datetime, timezone
from pathlib import Path

from . import ai_router, cv_engine, fusion_engine, ml_engine, policy_store, regulatory_engine, visual_classifier

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "static" / "samples"

SAMPLES: list[dict] = [
    {"id": "clear_tap", "label": "Clear Tap", "file": "clear_tap.jpg",
     "expected": ["SAFE", "ADVISORY"], "expected_label": "SAFE / ADVISORY"},
    {"id": "clear_river_rocks", "label": "Clear River w/ Rocks", "file": "clear_river_rocks.jpg",
     "expected": ["SAFE", "ADVISORY"], "expected_label": "SAFE / ADVISORY"},
    {"id": "algal_bloom", "label": "Algal Bloom", "file": "algal_bloom.jpg",
     "expected": ["WARNING", "CRITICAL"], "expected_label": "WARNING / CRITICAL"},
    {"id": "black_sewage_pipe", "label": "Black Sewage Pipe", "file": "black_sewage_pipe.jpg",
     "expected": ["WARNING", "CRITICAL"], "expected_label": "WARNING / CRITICAL"},
    {"id": "muddy_turbid_river", "label": "Muddy River", "file": "muddy_turbid_river.jpg",
     "expected": ["WARNING", "CRITICAL"], "expected_label": "WARNING / CRITICAL"},
    {"id": "foam_detergent_water", "label": "Foamy Detergent", "file": "foam_detergent_water.jpg",
     "expected": ["WARNING", "CRITICAL"], "expected_label": "WARNING / CRITICAL"},
]

STAGE1_KEYS = (
    "forel_ule_index", "forel_ule_label", "algal_area_pct", "hsv_algal_zone_pct",
    "algal_bloom_risk", "sewage_score", "sewage_effluent_risk", "dark_pixel_ratio",
    "blackwater_index", "visual_turbidity_score", "estimated_ntu_band",
    "cv_risk_score", "foam_coverage_pct", "sheen_score", "mean_l_star",
)


def get_sample(sample_id: str) -> dict | None:
    for sample in SAMPLES:
        if sample["id"] == sample_id:
            return sample
    return None


def sample_image_bytes(sample_id: str) -> bytes | None:
    sample = get_sample(sample_id)
    if sample is None:
        return None
    path = SAMPLES_DIR / sample["file"]
    return path.read_bytes() if path.exists() else None


def samples_catalog() -> list[dict]:
    return [
        {
            "id": s["id"], "label": s["label"], "image": f"/samples/{s['file']}",
            "expected": s["expected"], "expected_severity": s["expected_label"],
        }
        for s in SAMPLES
    ]


async def run_diagnostic(
    image_bytes: bytes,
    *,
    tabular_raw: dict | None = None,
    standard: str = "WHO",
    mode: str = "offline",
    db=None,
    sample_id: str = "custom",
    sample_label: str = "Custom upload",
) -> dict:
    """Execute the 4-stage pipeline once and return per-stage evidence.

    mode="offline" is Strictly Offline: Stage 3 is skipped and Stage 4 uses
    the deterministic Offline Expert Parity Engine. mode="hybrid" runs the
    configured cloud VLM for Stage 3 (precomputed, then handed to
    generate_triage so it is never called twice) and the configured Stage-B
    summary model, degrading honestly to offline pieces on any failure."""
    started_total = time.perf_counter()
    mode = "hybrid" if str(mode).lower() == "hybrid" else "offline"

    # ---- Stage 1: OpenCV optical engine -----------------------------------
    t0 = time.perf_counter()
    cv = cv_engine.analyze_image_bytes(image_bytes)
    cv.pop("overlay_base64", None)
    stage1 = {k: cv.get(k) for k in STAGE1_KEYS}
    stage1["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    # ---- Stage 2: offline trained visual ML --------------------------------
    t0 = time.perf_counter()
    visual_ml = visual_classifier.predict_image_bytes(image_bytes)
    if visual_ml:
        cv["visual_ml"] = visual_ml
        top3 = sorted(
            (visual_ml.get("class_probabilities") or {}).items(),
            key=lambda kv: kv[1], reverse=True,
        )[:3]
        stage2 = {
            "status": "ok",
            "predicted_class": visual_ml.get("predicted_class"),
            "confidence": visual_ml.get("confidence"),
            "visual_ml_risk": visual_ml.get("visual_ml_risk"),
            "backbone": visual_ml.get("backbone", "mobilenet_v3_small"),
            "top3": [{"label": label, "probability": prob} for label, prob in top3],
            "latency_ms": visual_ml.get("latency_ms", round((time.perf_counter() - t0) * 1000, 1)),
        }
    else:
        stage2 = {
            "status": "unavailable", "predicted_class": None, "confidence": None,
            "visual_ml_risk": None, "backbone": None, "top3": [],
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "message": "Visual classifier artifacts unavailable — Stage 1 CV risk only.",
        }

    # ---- Stage 3: cloud VLM (hybrid only) ----------------------------------
    precomputed_vision: dict | None = None
    precomputed_meta: dict | None = None
    if mode == "offline":
        stage3 = {
            "status": "skipped", "label": "Skipped — Offline Mode",
            "provider": "", "model": "", "latency_ms": 0.0, "verdict": None,
            "message": "Strictly Offline Mode — no cloud VLM call was made. Local OpenCV + trained Visual ML only.",
        }
    else:
        stage_a = await ai_router.run_vision_stage(image_bytes, None, db)
        if stage_a.get("result") is not None:
            precomputed_vision = stage_a["result"]
            precomputed_meta = {
                "provider": stage_a.get("provider", ""), "model": stage_a.get("model", ""),
                "prompt_tokens": stage_a.get("prompt_tokens", 0),
                "completion_tokens": stage_a.get("completion_tokens", 0),
                "estimated_cost_usd": stage_a.get("estimated_cost_usd", 0.0),
            }
            cv["vlm_inspection"] = precomputed_vision
            stage3 = {
                "status": "ok", "label": "Cloud VLM responded",
                "provider": stage_a.get("provider", ""), "model": stage_a.get("model", ""),
                "latency_ms": stage_a.get("latency_ms", 0.0),
                "verdict": precomputed_vision, "message": "",
            }
        else:
            stage3 = {
                "status": "unavailable",
                "label": "Cloud VLM unavailable — fell back to offline visual ML",
                "provider": stage_a.get("provider", ""), "model": stage_a.get("model", ""),
                "latency_ms": stage_a.get("latency_ms", 0.0), "verdict": None,
                "message": "; ".join(stage_a.get("errors", []))[:400]
                           or "No active API key configured for a vision provider.",
            }

    # ---- Stage 4: regulatory + tabular ML + fusion + triage -----------------
    norm = regulatory_engine.normalize_tabular(tabular_raw or {})
    eff_standard = policy_store.resolve_standard(db, standard) if db is not None else (standard or "WHO")
    overrides = policy_store.thresholds_for(db, eff_standard) if db is not None else {}
    enforce = policy_store.enforce_hard(db) if db is not None else True
    reg = regulatory_engine.evaluate(norm, eff_standard, overrides=overrides, enforce_hard=enforce)
    ml = ml_engine.predict(norm, reg_penalty=reg["penalty_score"])
    fusion = fusion_engine.fuse(cv, ml, reg, norm)
    ctx = {
        "cv": cv, "ml": ml, "regulatory": reg, "fusion": fusion,
        "tabular_norm": norm, "water_type": "drinking",
        "location_label": f"Playground diagnostic — {sample_label}",
        "latitude": None, "longitude": None,
        "regulatory_standard": eff_standard,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    triage, meta = await ai_router.generate_triage(
        ctx, db=db, image_bytes=None,
        force_offline=(mode == "offline"),
        precomputed_vision=precomputed_vision,
        precomputed_vision_meta=precomputed_meta,
    )
    try:
        ai_router.TriageResponse.model_validate(triage)
        schema_valid = True
    except Exception:
        schema_valid = False
    stage4 = {
        "engine": meta.get("model_used", ""),
        "model_used": meta.get("model_used", ""),
        "provider": meta.get("provider", ""),
        "fallback_used": bool(meta.get("fallback_used")),
        "vision_used": bool(meta.get("vision_used")),
        "schema_valid": schema_valid,
        "latency_ms": meta.get("latency_ms", 0.0),
        "wri": fusion.get("water_risk_index"),
        "severity": fusion.get("severity"),
        "mode": fusion.get("mode"),
        "mode_label": fusion.get("mode_label"),
        "hard_override": bool(fusion.get("hard_override")),
        "safety_overrides": fusion.get("safety_overrides", []),
        "executive_summary": triage.get("executive_summary", ""),
        "precautions": triage.get("immediate_public_health_actions", []),
        "triage": triage,
        "meta": {k: v for k, v in meta.items() if k not in ("error_message", "vision_result")},
    }

    return {
        "mode": mode,
        "sample_id": sample_id,
        "sample_label": sample_label,
        "standard": eff_standard,
        "stage1_cv": stage1,
        "stage2_visual_ml": stage2,
        "stage3_cloud_vlm": stage3,
        "stage4_triage": stage4,
        "fusion": fusion,
        "tabular_norm": norm,
        "total_latency_ms": round((time.perf_counter() - started_total) * 1000, 1),
    }


async def run_benchmark(db=None, tabular_raw: dict | None = None, standard: str = "WHO") -> dict:
    """Run all 6 samples in Strictly Offline mode and in Hybrid mode and
    compare severities (parity), each against its expected band."""
    rows: list[dict] = []
    for sample in SAMPLES:
        data = sample_image_bytes(sample["id"])
        if data is None:
            rows.append({
                "sample_id": sample["id"], "label": sample["label"],
                "expected": sample["expected"], "expected_severity": sample["expected_label"],
                "offline": {"wri": None, "severity": None, "passed": False},
                "online": {"wri": None, "severity": None, "passed": False, "engine": ""},
                "parity_match": False, "message": "sample image missing on server",
            })
            continue
        offline = await run_diagnostic(
            data, tabular_raw=tabular_raw, standard=standard, mode="offline",
            db=db, sample_id=sample["id"], sample_label=sample["label"])
        online = await run_diagnostic(
            data, tabular_raw=tabular_raw, standard=standard, mode="hybrid",
            db=db, sample_id=sample["id"], sample_label=sample["label"])
        off_sev = offline["fusion"].get("severity")
        on_sev = online["fusion"].get("severity")
        rows.append({
            "sample_id": sample["id"], "label": sample["label"],
            "expected": sample["expected"], "expected_severity": sample["expected_label"],
            "offline": {
                "wri": offline["fusion"].get("water_risk_index"), "severity": off_sev,
                "passed": off_sev in sample["expected"],
            },
            "online": {
                "wri": online["fusion"].get("water_risk_index"), "severity": on_sev,
                "passed": on_sev in sample["expected"],
                "engine": online["stage4_triage"].get("engine", ""),
                "vision_used": online["stage4_triage"].get("vision_used", False),
            },
            "parity_match": off_sev == on_sev and off_sev is not None,
        })
    total = len(rows) or 1
    offline_passed = sum(1 for r in rows if r["offline"]["passed"])
    online_passed = sum(1 for r in rows if r["online"]["passed"])
    parity = sum(1 for r in rows if r["parity_match"])
    return {
        "rows": rows,
        "total": len(rows),
        "offline_passed": offline_passed,
        "online_passed": online_passed,
        "parity_count": parity,
        "offline_pass_rate_pct": round(offline_passed / total * 100, 1),
        "online_pass_rate_pct": round(online_passed / total * 100, 1),
        "parity_rate_pct": round(parity / total * 100, 1),
    }

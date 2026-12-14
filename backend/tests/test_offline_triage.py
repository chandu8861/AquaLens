"""Offline-Parity Expert Triage Engine + calibrated multimodal fusion tests.

Covers:
- Optical-only fusion never diluted by the tabular ML base rate.
- Online VLM agreement boosting -> HIGH visual confidence.
- Completeness-dynamic fused weighting (1-2 params visual 60%; 6+ chemical-led).
- Hard public-health overrides: algal >=82, sewage/foam >=84, nitrate/arsenic >=88.
- Offline triage: 100% TRIAGE_JSON_SCHEMA validity across all 6 visual classes
  plus arsenic/nitrate cases, zero "Boil Advisory" on algal/sewage/chemical
  hazards, rich precautions and civic letters.
"""

import asyncio

import pytest

from app.services import ai_router, fusion_engine, ml_engine, regulatory_engine
from app.services.ai_router import TRIAGE_JSON_SCHEMA, TriageResponse
from app.services.offline_triage_engine import OFFLINE_MODEL_LABEL, build_offline_triage

REG0 = {"penalty_score": 0.0, "has_critical_override": False, "critical_overrides": [], "violations": []}


def _ml(potability, provided):
    return {"potability_probability": potability, "provided_count": provided,
            "provided_core_parameters": [], "data_completeness": provided / 12.0}


# --------------------------------------------------------------------------
# Fusion: optical-only mode
# --------------------------------------------------------------------------

def test_optical_only_ml_base_rate_never_dilutes_visual():
    cv = {"cv_risk_score": 20.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW",
          "visual_ml": {"predicted_class": "heavy_mud_sediment", "confidence": 0.7, "visual_ml_risk": 80.0}}
    out = fusion_engine.fuse(cv, _ml(0.41, 0), dict(REG0), {})  # ml_risk = 59 base rate
    assert out["mode"] == "IMAGE_ONLY"
    assert out["water_risk_index"] == pytest.approx(0.45 * 20.0 + 0.55 * 80.0)  # 53.0, ML ignored
    assert out["ml_risk_score"] == pytest.approx(59.0)  # still reported, just not blended


def test_optical_only_without_visual_ml_uses_cv_risk_only():
    cv = {"cv_risk_score": 35.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW"}
    out = fusion_engine.fuse(cv, _ml(0.1, 0), dict(REG0), {})
    assert out["water_risk_index"] == pytest.approx(35.0)


def test_optical_online_vlm_agreement_boosts_confidence_high():
    cv = {"cv_risk_score": 40.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW",
          "visual_ml": {"predicted_class": "heavy_mud_sediment", "confidence": 0.7, "visual_ml_risk": 80.0},
          "vlm_inspection": {"visual_category": "sediment plume", "visual_severity": "CRITICAL",
                             "visual_risk_score": 85.0, "detected_hazards": ["muddy plume"]}}
    out = fusion_engine.fuse(cv, _ml(0.5, 0), dict(REG0), {})
    assert out["agreement_boost"] is True
    assert out["visual_confidence"] == "HIGH"
    assert out["water_risk_index"] >= 80.0


def test_optical_online_vlm_kwarg_path():
    cv = {"cv_risk_score": 30.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW",
          "visual_ml": {"predicted_class": "clear_water", "confidence": 0.8, "visual_ml_risk": 10.0}}
    out = fusion_engine.fuse(cv, _ml(0.5, 0), dict(REG0), {}, vlm_visual_risk=20.0)
    assert out["vlm_visual_risk_score"] == pytest.approx(20.0)
    assert out["agreement_boost"] is False


# --------------------------------------------------------------------------
# Fusion: completeness-dynamic weighting
# --------------------------------------------------------------------------

def test_fused_sparse_chemistry_visual_keeps_sixty_percent():
    cv = {"cv_risk_score": 50.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW"}
    reg = dict(REG0, penalty_score=10.0)
    out = fusion_engine.fuse(cv, _ml(0.9, 2), reg, {"Nitrate": 10.0})
    assert out["mode"] == "IMAGE_PLUS_TABULAR"
    assert out["fusion_weights"]["optical"] == pytest.approx(0.60)
    assert out["water_risk_index"] == pytest.approx(0.60 * 50 + 0.25 * 10 + 0.15 * 10)


def test_fused_rich_chemistry_chemical_evidence_primary():
    cv = {"cv_risk_score": 50.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW"}
    reg = dict(REG0, penalty_score=10.0)
    out = fusion_engine.fuse(cv, _ml(0.9, 8), reg, {"Nitrate": 10.0})
    assert out["fusion_weights"]["optical"] == pytest.approx(0.20)
    assert out["fusion_weights"]["chemical_ml"] == pytest.approx(0.50)
    assert out["water_risk_index"] == pytest.approx(0.20 * 50 + 0.50 * 10 + 0.30 * 10)


# --------------------------------------------------------------------------
# Fusion: hard public-health overrides
# --------------------------------------------------------------------------

def test_algal_override_forces_82_critical():
    cv = {"cv_risk_score": 10.0, "algal_bloom_risk": "HIGH", "sewage_effluent_risk": "LOW"}
    out = fusion_engine.fuse(cv, _ml(0.95, 0), dict(REG0), {})
    assert out["water_risk_index"] >= 82.0
    assert out["severity"] == "CRITICAL"
    assert "ALGAL_BLOOM" in out["safety_overrides"]
    assert any("microcystin" in w.lower() for w in out["warnings"])


def test_black_sewage_visual_override_forces_84():
    cv = {"cv_risk_score": 5.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW",
          "visual_ml": {"predicted_class": "black_sewage_effluent", "confidence": 0.9, "visual_ml_risk": 93.0}}
    out = fusion_engine.fuse(cv, _ml(0.9, 0), dict(REG0), {})
    assert out["water_risk_index"] >= 84.0
    assert out["severity"] == "CRITICAL"
    assert "SEWAGE_EFFLUENT" in out["safety_overrides"]
    assert any("do not drink, boil, or touch" in w.lower() for w in out["warnings"])


def test_foam_oil_visual_override_forces_84():
    cv = {"cv_risk_score": 10.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW",
          "visual_ml": {"predicted_class": "foam_oil_debris", "confidence": 0.8, "visual_ml_risk": 82.0}}
    out = fusion_engine.fuse(cv, _ml(0.9, 0), dict(REG0), {})
    assert out["water_risk_index"] >= 84.0
    assert "SEWAGE_EFFLUENT" in out["safety_overrides"]


def test_nitrate_override_forces_88():
    cv = {"cv_risk_score": 2.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW"}
    out = fusion_engine.fuse(cv, _ml(0.9, 1), dict(REG0), {"Nitrate": 46.0})
    assert out["water_risk_index"] >= 88.0
    assert out["severity"] == "CRITICAL"
    assert "NITRATE_OVERRIDE" in out["safety_overrides"]
    assert any("concentrates" in w.lower() for w in out["warnings"])


def test_arsenic_override_forces_88():
    cv = {"cv_risk_score": 2.0, "algal_bloom_risk": "LOW", "sewage_effluent_risk": "LOW"}
    out = fusion_engine.fuse(cv, _ml(0.9, 1), dict(REG0), {"Arsenic": 0.02})
    assert out["water_risk_index"] >= 88.0
    assert "ARSENIC_OVERRIDE" in out["safety_overrides"]


# --------------------------------------------------------------------------
# Offline triage: context builder (real regulatory + ML + fusion pipeline)
# --------------------------------------------------------------------------

def _ctx(cv_over=None, visual=None, tabular=None, fusion_severity=None):
    cv = {
        "forel_ule_index": 2, "forel_ule_label": "Oligotrophic clear blue",
        "visual_turbidity_score": 4.0, "estimated_ntu_band": "< 1 NTU Clear",
        "algal_bloom_risk": "LOW", "algal_area_pct": 0.5,
        "cv_risk_score": 6.0, "sewage_effluent_risk": "LOW", "sewage_score": 10.0,
        "dark_pixel_ratio": 0.04, "blackwater_index": 0.03, "mean_l_star": 62.0,
        "ngrdi": 0.01, "excess_green_index": 0.0, "foam_coverage_pct": 0.1,
        "sheen_score": 2.0, "mean_rgb": [120.0, 150.0, 170.0],
    }
    cv.update(cv_over or {})
    if visual:
        cv["visual_ml"] = visual
    norm = regulatory_engine.normalize_tabular(tabular or {})
    reg = regulatory_engine.evaluate(norm, "WHO")
    ml = ml_engine.predict(norm, reg_penalty=reg["penalty_score"])
    fusion = fusion_engine.fuse(cv, ml, reg, norm)
    if fusion_severity:
        fusion = dict(fusion, severity=fusion_severity)
    return {
        "cv": cv, "ml": ml, "regulatory": reg, "fusion": fusion, "tabular_norm": norm,
        "water_type": "surface water", "location_label": "Bellandur Lake outfall, Bengaluru",
        "latitude": 12.9235, "longitude": 77.6572, "regulatory_standard": "WHO",
        "timestamp": "2026-12-13T06:00:00+00:00",
        "record_hash": "abc123def4567890abcdef1234567890abcdef1234567890abcdef12345678",
    }


def _text(triage):
    parts = [triage["executive_summary"], triage["uncertainty_and_limitations"],
             triage["civic_escalation_letter"]["subject"], triage["civic_escalation_letter"]["formal_body"]]
    for key in ("immediate_public_health_actions", "likely_contamination_drivers",
                "recommended_lab_followup", "empirical_citations"):
        parts.extend(triage.get(key) or [])
    return " ".join(parts).lower()


def _assert_schema_rich(triage):
    parsed = TriageResponse.model_validate(triage)
    assert set(triage.keys()) == set(TRIAGE_JSON_SCHEMA["required"])
    assert 4 <= len(triage["immediate_public_health_actions"]) <= 5
    assert all(a.strip() for a in triage["immediate_public_health_actions"])
    assert len(triage["civic_escalation_letter"]["formal_body"]) > 250
    assert "bellandur" in triage["civic_escalation_letter"]["formal_body"].lower()
    assert "2026" in triage["civic_escalation_letter"]["formal_body"]
    assert "12.9235" in triage["civic_escalation_letter"]["formal_body"]
    assert "abc123def456" in triage["civic_escalation_letter"]["formal_body"]
    assert triage["likely_contamination_drivers"]
    assert triage["recommended_lab_followup"]
    assert triage["empirical_citations"]
    return parsed


def _assert_no_boil_advice(triage):
    text = _text(triage)
    assert "boil advisory" not in text
    for action in triage["immediate_public_health_actions"]:
        low = action.lower()
        if "boil" in low:
            assert ("do not" in low or "not boil" in low or "never boil" in low
                    or "does not remove" in low or "concentrates" in low or "ineffective" in low), action


def test_offline_label_is_transparent_parity_v2():
    assert OFFLINE_MODEL_LABEL == "AquaLens Local AI Engine (Offline Parity v2)"


def test_clear_water_untested_is_schema_valid_and_boiling_allowed():
    ctx = _ctx(visual={"predicted_class": "clear_water", "confidence": 0.82, "visual_ml_risk": 12.0})
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    assert triage["severity"] in ("SAFE", "ADVISORY")
    assert triage["civic_escalation_required"] is False
    assert any("boil" in a.lower() for a in triage["immediate_public_health_actions"])
    assert "clear" in _text(triage)


def test_mild_turbidity_schema_valid():
    ctx = _ctx(cv_over={"forel_ule_index": 7, "forel_ule_label": "Mesotrophic blue-green",
                        "visual_turbidity_score": 38.0, "estimated_ntu_band": "5-25 NTU Moderate",
                        "cv_risk_score": 34.0},
               visual={"predicted_class": "mild_turbidity", "confidence": 0.55, "visual_ml_risk": 41.0},
               tabular={"Turbidity": 9.0})
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    assert any("turbidity" in t.lower() or "suspended" in t.lower()
               for t in triage["recommended_lab_followup"])


def test_heavy_mud_schema_valid():
    ctx = _ctx(cv_over={"forel_ule_index": 20, "forel_ule_label": "Humic / turbid brown-yellow",
                        "visual_turbidity_score": 72.0, "estimated_ntu_band": "25-100 NTU High",
                        "cv_risk_score": 58.0},
               visual={"predicted_class": "heavy_mud_sediment", "confidence": 0.71, "visual_ml_risk": 70.0},
               tabular={"Turbidity": 68.0})
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    assert any("sediment" in d.lower() for d in triage["likely_contamination_drivers"])


def test_algal_bloom_no_boil_microcystin_and_eutrophic_driver():
    ctx = _ctx(cv_over={"forel_ule_index": 13, "forel_ule_label": "Eutrophic green / yellow-green",
                        "visual_turbidity_score": 44.0, "algal_bloom_risk": "HIGH",
                        "algal_area_pct": 46.0, "ngrdi": 0.24, "excess_green_index": 0.31,
                        "cv_risk_score": 66.0},
               visual={"predicted_class": "algal_bloom_scum", "confidence": 0.68, "visual_ml_risk": 86.0},
               tabular={"Nitrate": 38.0, "Water_Temp_C": 29.0})
    assert ctx["fusion"]["water_risk_index"] >= 82.0
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    _assert_no_boil_advice(triage)
    text = _text(triage)
    assert "microcystin" in text
    assert "cyanobacteria" in text
    assert any("eutrophic" in d.lower() for d in triage["likely_contamination_drivers"])
    follow = " ".join(triage["recommended_lab_followup"]).lower()
    assert "microcystin-lr" in follow and "chlorophyll-a" in follow


def test_black_sewage_no_boil_touch_bod_panel_and_driver():
    ctx = _ctx(cv_over={"forel_ule_index": 16, "visual_turbidity_score": 30.0,
                        "sewage_effluent_risk": "CRITICAL", "sewage_score": 91.0,
                        "dark_pixel_ratio": 0.71, "blackwater_index": 0.62, "mean_l_star": 28.0,
                        "foam_coverage_pct": 6.0, "cv_risk_score": 88.0},
               visual={"predicted_class": "black_sewage_effluent", "confidence": 0.9, "visual_ml_risk": 93.0})
    assert ctx["fusion"]["water_risk_index"] >= 84.0
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    _assert_no_boil_advice(triage)
    text = _text(triage)
    assert "do not drink, boil, or touch" in text
    assert any("sewage" in d.lower() for d in triage["likely_contamination_drivers"])
    follow = " ".join(triage["recommended_lab_followup"]).lower()
    assert "bod5" in follow and "cod" in follow and "e. coli" in follow


def test_foam_oil_schema_valid_no_boil():
    ctx = _ctx(cv_over={"forel_ule_index": 3, "visual_turbidity_score": 18.0,
                        "foam_coverage_pct": 9.0, "sheen_score": 44.0, "cv_risk_score": 40.0},
               visual={"predicted_class": "foam_oil_debris", "confidence": 0.8, "visual_ml_risk": 82.0})
    assert ctx["fusion"]["water_risk_index"] >= 84.0
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    _assert_no_boil_advice(triage)
    follow = " ".join(triage["recommended_lab_followup"]).lower()
    assert "surfactant" in follow or "oil" in follow


def test_arsenic_override_triage_no_boil_icpms():
    ctx = _ctx(tabular={"Arsenic": 0.05})
    assert ctx["fusion"]["water_risk_index"] >= 88.0
    assert ctx["fusion"]["severity"] == "CRITICAL"
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    _assert_no_boil_advice(triage)
    text = _text(triage)
    assert "concentrates" in text
    assert "icp-ms" in text


def test_nitrate_override_triage_no_boil_infant_warning():
    ctx = _ctx(tabular={"Nitrate": 62.0})
    assert ctx["fusion"]["water_risk_index"] >= 88.0
    assert ctx["fusion"]["severity"] == "CRITICAL"
    triage = build_offline_triage(ctx)
    _assert_schema_rich(triage)
    _assert_no_boil_advice(triage)
    text = _text(triage)
    assert "concentrates" in text
    assert "infant formula" in text


def test_generate_triage_fallback_uses_parity_label(monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "")
    ctx = _ctx(visual={"predicted_class": "clear_water", "confidence": 0.82, "visual_ml_risk": 12.0})
    triage, meta = asyncio.run(ai_router.generate_triage(ctx, db=None))
    assert meta["fallback_used"] is True
    assert meta["model_used"] == "AquaLens Local AI Engine (Offline Parity v2)"
    TriageResponse.model_validate(triage)

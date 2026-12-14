from app.services import fusion_engine, ml_engine, regulatory_engine

FULL_SAFE = {
    "ph": 7.2, "Hardness": 150, "Solids": 320, "Chloramines": 1.8, "Sulfate": 140,
    "Conductivity": 340, "Organic_carbon": 1.8, "Trihalomethanes": 38, "Turbidity": 1.5,
}
LOW_CV = {"cv_risk_score": 2.0, "forel_ule_index": 1, "visual_turbidity_score": 3.0, "algal_bloom_risk": "LOW"}


def test_inference_full_features():
    out = ml_engine.predict(dict(FULL_SAFE))
    assert 0.0 <= out["potability_probability"] <= 1.0
    assert out["potability_probability"] > 0.5
    assert out["provided_count"] == 9


def test_inference_half_missing():
    partial = {k: v for i, (k, v) in enumerate(FULL_SAFE.items()) if i % 2 == 0}
    out = ml_engine.predict(partial)
    assert 0.0 <= out["potability_probability"] <= 1.0
    assert out["confidence_label"] in ("MODERATE", "LOW", "HIGH")


def test_inference_all_missing_graceful():
    out = ml_engine.predict({})
    assert 0.0 <= out["potability_probability"] <= 1.0
    assert out["data_completeness"] == 0.0
    assert out["confidence_interval_high"] - out["confidence_interval_low"] >= 0.8


def test_hard_rule_override_arsenic_and_ph():
    for tabular in ({"Arsenic": 0.05}, {"ph": 3.5}):
        norm = regulatory_engine.normalize_tabular(tabular)
        reg = regulatory_engine.evaluate(norm, "WHO")
        assert reg["has_critical_override"], tabular
        ml = ml_engine.predict(norm, reg_penalty=reg["penalty_score"])
        fusion = fusion_engine.fuse(LOW_CV, ml, reg, norm)
        assert fusion["severity"] == "CRITICAL"
        assert fusion["water_risk_index"] >= 85


def test_trained_metrics_cover_missingness_and_calibration():
    metrics = ml_engine.get_metrics()
    # v2 schema: overall + missingness_resilience (legacy keys retained as aliases)
    overall = metrics.get("overall") or metrics.get("test_metrics") or {}
    assert 0.0 <= overall["roc_auc"] <= 1.0
    assert metrics.get("n_samples", 0) > 0 and metrics.get("n_features", 0) > 0
    degradation = metrics.get("degradation_by_missingness") or {}
    for key in ("0pct_missing", "20pct_missing", "40pct_missing", "60pct_missing", "80pct_missing"):
        assert key in degradation, metrics.keys()
        assert 0.0 <= degradation[key]["roc_auc"] <= 1.0
    resilience = metrics.get("missingness_resilience") or []
    assert isinstance(resilience, list) and len(resilience) == 5
    assert [e["missing_pct"] for e in resilience] == [0, 20, 40, 60, 80]
    assert all(e["roc_auc"] is not None and e["label"].endswith("Missing") for e in resilience)
    curve = metrics.get("calibration_legacy") or metrics.get("calibration_curve", {})
    if isinstance(curve, dict):
        assert len(curve.get("predicted", [])) == len(curve.get("observed", [])) > 0
    entries = metrics.get("calibration_curve") if isinstance(metrics.get("calibration_curve"), list) else metrics.get("calibration_entries") or []
    assert len(entries) >= 5
    assert all("bin_mean_predicted" in e and "fraction_of_positives" in e and "ideal" in e for e in entries)

"""Imputation-tolerant calibrated ML inference + feature attribution."""

import json
import math
import warnings
from pathlib import Path

import numpy as np
from sklearn.exceptions import ConvergenceWarning

warnings.filterwarnings("ignore", category=ConvergenceWarning)
warnings.filterwarnings("ignore", message="Setting the shape on a NumPy array.*")

ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "ml_pipeline" / "artifacts"

CORE_FEATURES = ["ph", "Hardness", "Solids", "Chloramines", "Sulfate", "Conductivity", "Organic_carbon", "Trihalomethanes", "Turbidity"]
EXTENDED_FEATURES = ["Nitrate", "Fluoride", "Chloride", "Dissolved_Oxygen", "Iron", "Arsenic", "Water_Temp_C"]

# WHO-safe medians used as attribution baseline
SAFE_MEDIANS = {
    "ph": 7.2, "Hardness": 150.0, "Solids": 350.0, "Chloramines": 1.5, "Sulfate": 150.0,
    "Conductivity": 350.0, "Organic_carbon": 2.0, "Trihalomethanes": 40.0, "Turbidity": 2.0,
    "Nitrate": 20.0, "Fluoride": 0.7, "Arsenic": 0.005,
}

_cache: dict = {}


def _force_single_thread(model) -> None:
    """Tree ensembles predict a single row far faster serially than via
    joblib's process pool (pool spin-up dominates at ~400 ms/call on
    Windows). Mutates only the cached in-memory estimators; predictions
    are identical, artifacts on disk are untouched."""
    try:
        if hasattr(model, "calibrated_classifiers_"):
            for cc in model.calibrated_classifiers_:
                _force_single_thread(cc.estimator)
        if hasattr(model, "estimator"):
            _force_single_thread(model.estimator)
        if hasattr(model, "steps"):  # sklearn Pipeline
            _force_single_thread(model.steps[-1][1])
        if hasattr(model, "n_jobs"):
            model.n_jobs = 1
    except Exception:
        pass


def _load_artifacts():
    if "loaded" in _cache:
        return _cache
    _cache["loaded"] = True
    _cache["hgb"] = None
    _cache["et"] = None
    _cache["rf"] = None
    _cache["meta"] = {}
    try:
        import joblib

        raw_path = ARTIFACTS_DIR / "raw_booster_model.joblib"
        hgb_path = ARTIFACTS_DIR / "hgb_model.joblib"
        et_path = ARTIFACTS_DIR / "et_pipeline.joblib"
        rf_path = ARTIFACTS_DIR / "rf_pipeline.joblib"
        meta_path = ARTIFACTS_DIR / "ensemble_meta.json"
        metrics_path = ARTIFACTS_DIR / "metrics.json"
        booster_path = raw_path if raw_path.exists() else hgb_path
        if booster_path.exists():
            _cache["hgb"] = joblib.load(booster_path)
        if et_path.exists():
            _cache["et"] = joblib.load(et_path)
        if rf_path.exists():
            _cache["rf"] = joblib.load(rf_path)
        for _m in (_cache.get("et"), _cache.get("rf")):
            if _m is not None:
                _force_single_thread(_m)
        if meta_path.exists():
            _cache["meta"] = json.loads(meta_path.read_text(encoding="utf-8"))
        if metrics_path.exists():
            _cache["metrics"] = json.loads(metrics_path.read_text(encoding="utf-8"))
        else:
            _cache["metrics"] = {}
    except Exception:
        pass
    return _cache


def reload_artifacts():
    _cache.clear()
    return _load_artifacts()


def _feature_vector(tabular_norm: dict) -> list:
    return [tabular_norm.get(f) for f in CORE_FEATURES]


def _rule_based_probability(tabular_norm: dict, reg_penalty: float) -> float:
    """Fallback when no trained artifact: map regulatory penalty + completeness to risk."""
    if not tabular_norm:
        return 0.5
    risk = 0.08 + (reg_penalty / 100.0) * 0.8
    return float(max(0.02, min(0.98, risk)))


def predict(tabular_norm: dict, reg_penalty: float = 0.0) -> dict:
    art = _load_artifacts()
    hgb, et, rf = art.get("hgb"), art.get("et"), art.get("rf")
    provided = [f for f in CORE_FEATURES if tabular_norm.get(f) is not None]
    completeness_core = len(provided) / len(CORE_FEATURES)
    extended_provided = [f for f in EXTENDED_FEATURES if tabular_norm.get(f) is not None]
    all_provided = len(provided) + len(extended_provided)
    completeness = round(min(1.0, all_provided / 12.0) if all_provided else 0.0, 3)
    # If only extended params supplied, core completeness is 0 but overall >0
    if provided:
        completeness = round(max(completeness, completeness_core * 0.85), 3) if len(provided) >= 3 else completeness

    vec = np.array([_feature_vector(tabular_norm)], dtype=float)  # None -> nan via object? convert
    # Build float array with nan
    row = []
    for f in CORE_FEATURES:
        v = tabular_norm.get(f)
        row.append(float(v) if v is not None else np.nan)
    X = np.array([row], dtype=float)

    prob = None
    model_used = "Built-in Regulatory Engine (Offline)"
    hgb_prob = et_prob = rf_prob = None
    weights = art.get("meta", {}).get("weights", {"hgb": 0.4, "et": 0.55, "rf": 0.05})
    try:
        if hgb is not None and hasattr(hgb, "predict_proba"):
            hgb_prob = float(hgb.predict_proba(X)[0][-1])
        if et is not None and hasattr(et, "predict_proba"):
            et_prob = float(et.predict_proba(X)[0][-1])
        if rf is not None and hasattr(rf, "predict_proba"):
            rf_prob = float(rf.predict_proba(X)[0][-1])
    except Exception:
        hgb_prob = et_prob = rf_prob = None
    parts = []
    if hgb_prob is not None:
        parts.append((hgb_prob, float(weights.get("hgb", 0.0))))
    if et_prob is not None:
        parts.append((et_prob, float(weights.get("et", 0.0))))
    if rf_prob is not None:
        parts.append((rf_prob, float(weights.get("rf", 0.0))))
    if len(parts) >= 2:
        total_w = sum(w for _p, w in parts)
        if total_w > 0:
            prob = sum(p * w for p, w in parts) / total_w
        else:
            prob = sum(p for p, _w in parts) / len(parts)
        model_used = "Calibrated ML Ensemble (Gradient Boosting + Extra Trees + Random Forest)"
    elif parts:
        prob = parts[0][0]
        model_used = ("Calibrated Gradient Boosting Model" if hgb_prob is not None
                      else "Calibrated Extra Trees (Imputation Pipeline)" if et_prob is not None
                      else "Calibrated Random Forest (Imputation Pipeline)")
    if prob is None:
        prob = _rule_based_probability(tabular_norm, reg_penalty)
    prob = float(max(0.0, min(1.0, prob)))

    # Epistemic confidence band widens as completeness drops
    half_width = 0.05 + (1.0 - completeness_core) * 0.30
    if not provided and not extended_provided:
        half_width = 0.45
    ci_low = max(0.0, prob - half_width)
    ci_high = min(1.0, prob + half_width)
    confidence_label = "HIGH" if completeness_core >= 0.7 else "MODERATE" if completeness_core >= 0.35 else "LOW"

    attributions = _attributions(tabular_norm, prob, hgb, et, rf, weights)

    return {
        "potability_probability": round(prob, 4),
        "potability_percent": round(prob * 100, 1),
        "risk_probability": round(1 - prob, 4),
        "confidence_interval_low": round(ci_low, 4),
        "confidence_interval_high": round(ci_high, 4),
        "confidence_label": confidence_label,
        "model_used": model_used,
        "hgb_probability": round(hgb_prob, 4) if hgb_prob is not None else None,
        "et_probability": round(et_prob, 4) if et_prob is not None else None,
        "rf_probability": round(rf_prob, 4) if rf_prob is not None else None,
        "data_completeness": completeness,
        "core_completeness": round(completeness_core, 3),
        "provided_core_parameters": provided,
        "provided_extended_parameters": extended_provided,
        "provided_count": all_provided,
        "feature_attributions": attributions,
    }


def _ensemble_prob(row: list, hgb, et, rf, weights) -> float | None:
    X = np.array([row], dtype=float)
    probs = []
    ws = []
    try:
        if hgb is not None:
            probs.append(float(hgb.predict_proba(X)[0][-1])); ws.append(float(weights.get("hgb", 0.4)))
        if et is not None:
            probs.append(float(et.predict_proba(X)[0][-1])); ws.append(float(weights.get("et", 0.55)))
        if rf is not None:
            probs.append(float(rf.predict_proba(X)[0][-1])); ws.append(float(weights.get("rf", 0.05)))
    except Exception:
        return None
    if not probs:
        return None
    return float(np.average(probs, weights=ws))


def _ensemble_probs_batch(rows_list: list, hgb, et, rf, weights) -> list[float] | None:
    """Weighted ensemble probability for many rows in ONE predict per model.
    Row-independent models give identical per-row results to repeated
    single-row calls, at a fraction of the wall time."""
    if not rows_list:
        return []
    X = np.array(rows_list, dtype=float)
    gathered: list[tuple[np.ndarray, float]] = []
    try:
        if hgb is not None:
            gathered.append((hgb.predict_proba(X)[:, -1], float(weights.get("hgb", 0.4))))
        if et is not None:
            gathered.append((et.predict_proba(X)[:, -1], float(weights.get("et", 0.55))))
        if rf is not None:
            gathered.append((rf.predict_proba(X)[:, -1], float(weights.get("rf", 0.05))))
    except Exception:
        return None
    if not gathered:
        return None
    total_w = sum(w for _p, w in gathered)
    if total_w > 0:
        out = sum(p * (w / total_w) for p, w in gathered)
    else:
        out = sum(p for p, _w in gathered) / len(gathered)
    return [float(v) for v in out]


def _attributions(tabular_norm, base_prob, hgb, et, rf, weights):
    out = []
    have_models = hgb is not None or et is not None or rf is not None
    # Batch all counterfactual rows (one per measured feature) into a single
    # ensemble pass; p_full is identical for every feature (same base row).
    base_row = [float(tabular_norm.get(c)) if tabular_norm.get(c) is not None else np.nan
                for c in CORE_FEATURES]
    pending: list[int] = []  # indices into `out` awaiting a batched probability
    safe_rows: list[list] = []
    for f in CORE_FEATURES:
        v = tabular_norm.get(f)
        if v is None:
            out.append({"parameter": f, "value": None, "risk_contribution": 0.0, "direction": "UNKNOWN", "note": "not measured"})
            continue
        safe = SAFE_MEDIANS.get(f, v)
        entry = {"parameter": f, "value": float(v), "safe_median": float(safe),
                 "risk_contribution": 0.0, "direction": "NEUTRAL"}
        if have_models and safe != v:
            row_safe = list(base_row)
            row_safe[CORE_FEATURES.index(f)] = float(safe)
            pending.append(len(out))
            safe_rows.append(row_safe)
        else:
            # Heuristic fallback vs safe median distance
            if f == "ph":
                contribution = max(0.0, (abs(v - 7.2) - 0.7)) * 6
            else:
                ratio = v / safe if safe else 1.0
                contribution = max(0.0, (ratio - 1.0)) * 12
            if v < safe and f in ("Conductivity",):
                contribution = 0.0
            entry["risk_contribution"] = round(float(contribution), 2)
            entry["direction"] = "INCREASES_RISK" if contribution > 1 else "DECREASES_RISK" if contribution < -1 else "NEUTRAL"
        out.append(entry)
    if pending:
        p_safe_list = _ensemble_probs_batch(safe_rows, hgb, et, rf, weights)
        p_full = base_prob  # identical weighted ensemble probability on the base row
        for pos, out_idx in enumerate(pending):
            contribution = 0.0
            if p_safe_list is not None:
                contribution = (float(p_full) - p_safe_list[pos]) * 100
            out[out_idx]["risk_contribution"] = round(float(contribution), 2)
            out[out_idx]["direction"] = "INCREASES_RISK" if contribution > 1 else "DECREASES_RISK" if contribution < -1 else "NEUTRAL"
    return out


def get_metrics() -> dict:
    art = _load_artifacts()
    return art.get("metrics", {}) or {}

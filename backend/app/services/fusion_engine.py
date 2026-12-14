"""Calibrated multimodal fusion: CV + offline visual ML + cloud VLM + tabular
ML + regulatory penalty -> AquaLens Water Risk Index (0-100).

Calibration principles:
- Optical-only mode NEVER blends in the tabular ML base rate (an imputed
  all-missing prediction sits near 59% risk and would dilute genuine visual
  findings). Offline: WRI = max(0.45*CVrisk + 0.55*visual_ml_risk,
  max_critical_signal). Online (cloud VLM present): CV / visual ML / VLM are
  fused with agreement boosting (both visual systems calling CRITICAL raises
  confidence to HIGH).
- Fused mode weights visual vs chemical evidence by chemical completeness:
  1-2 measured parameters -> optical evidence keeps 60%; 6+ -> chemical ML +
  regulatory penalty dominate, while severe visual hazards still floor the WRI.
- Hard public-health overrides (algal bloom, sewage/foam effluent, nitrate,
  arsenic) floor the WRI regardless of blend weights.
"""

import json
from pathlib import Path

from . import regulatory_engine  # noqa: F401  (kept for call-site compatibility)

CRITICAL_VISUAL_CLASSES = ("black_sewage_effluent", "algal_bloom_scum", "foam_oil_debris")
SEWAGE_VISUAL_CLASSES = ("black_sewage_effluent", "foam_oil_debris")
_SEV_RISK_FALLBACK = {"SAFE": 10.0, "ADVISORY": 30.0, "WARNING": 55.0, "CRITICAL": 80.0}

# Severity cutoffs default to (25, 50, 75), visual-override confidence floor
# defaults to 0.5, and the sewage guard is off. The validation calibration
# loop may write ml_pipeline/artifacts/fusion_thresholds.json (tuned ONLY on
# the training corpora) to shift them; absent/invalid file -> defaults, which
# reproduce the original behavior exactly.
_THRESHOLDS_PATH = Path(__file__).resolve().parent.parent.parent / "ml_pipeline" / "artifacts" / "fusion_thresholds.json"
_FUSION_DEFAULTS = {
    "safe_max": 25.0, "advisory_max": 50.0, "warning_max": 75.0,
    "visual_override_min_conf": 0.5,
    "sewage_guard_min_turbidity": None, "sewage_guard_min_fui": None,
}
_fusion_cache: dict = {"mtime": None, "cfg": dict(_FUSION_DEFAULTS)}


def _fusion_config() -> dict:
    try:
        mtime = _THRESHOLDS_PATH.stat().st_mtime
    except OSError:
        _fusion_cache.update({"mtime": None, "cfg": dict(_FUSION_DEFAULTS)})
        return dict(_fusion_cache["cfg"])
    if _fusion_cache["mtime"] != mtime:
        cfg = dict(_FUSION_DEFAULTS)
        try:
            raw = json.loads(_THRESHOLDS_PATH.read_text(encoding="utf-8"))
            cuts = (float(raw["safe_max"]), float(raw["advisory_max"]), float(raw["warning_max"]))
            if 0 < cuts[0] < cuts[1] < cuts[2] <= 100:
                cfg.update({"safe_max": cuts[0], "advisory_max": cuts[1], "warning_max": cuts[2]})
            vfloor = float(raw.get("visual_override_min_conf", 0.5))
            if 0.0 <= vfloor <= 1.0:
                cfg["visual_override_min_conf"] = vfloor
            for key in ("sewage_guard_min_turbidity", "sewage_guard_min_fui"):
                val = raw.get(key)
                if val is not None and float(val) > 0:
                    cfg[key] = float(val)
        except Exception:
            pass
        _fusion_cache.update({"mtime": mtime, "cfg": cfg})
    return dict(_fusion_cache["cfg"])


def _severity_cuts() -> tuple[float, float, float]:
    cfg = _fusion_config()
    return (cfg["safe_max"], cfg["advisory_max"], cfg["warning_max"])


def _sewage_guard_blocks(cv: dict, cfg: dict) -> bool:
    """Sewage-deliberation guard (calibration-tunable): dark+flat regions in a
    bright-field, low-turbidity, low-FUI scene are far more likely to be
    shade/rocks/background than effluent, so the sewage signal is withheld."""
    guard_turb = cfg.get("sewage_guard_min_turbidity")
    guard_fui = cfg.get("sewage_guard_min_fui")
    if guard_turb is None and guard_fui is None:
        return False
    turb = _f(cv.get("visual_turbidity_score"), 0.0)
    fui = _f(cv.get("forel_ule_index"), 0.0)
    if guard_turb is not None and guard_fui is not None:
        return turb < guard_turb and fui < guard_fui
    if guard_turb is not None:
        return turb < guard_turb
    return fui < guard_fui


def severity_from_wri(wri: float) -> str:
    safe_max, advisory_max, warning_max = _severity_cuts()
    if wri < safe_max:
        return "SAFE"
    if wri < advisory_max:
        return "ADVISORY"
    if wri < warning_max:
        return "WARNING"
    return "CRITICAL"


MODE_LABELS = {
    "IMAGE_ONLY": "Optical Inspection Mode",
    "CHEMICAL_ONLY": "Chemical Telemetry Mode",
    "IMAGE_PLUS_TABULAR": "Fused Optical + Chemical Mode",
}


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _clamp(v):
    return max(0.0, min(100.0, float(v)))


def _vlm_signal(cv_metrics: dict | None, kwarg_risk):
    """Resolve (risk, severity, inspection_dict) from kwarg / cv payload."""
    insp = {}
    if isinstance(cv_metrics, dict):
        raw = cv_metrics.get("vlm_inspection")
        if isinstance(raw, dict):
            insp = raw
    sev = str(insp.get("visual_severity") or "").upper() or None
    risk = None
    if kwarg_risk is not None:
        risk = _clamp(_f(kwarg_risk, 50.0))
    elif insp.get("visual_risk_score") is not None:
        risk = _clamp(_f(insp.get("visual_risk_score"), 50.0))
    elif isinstance(cv_metrics, dict) and cv_metrics.get("vlm_visual_risk") is not None:
        risk = _clamp(_f(cv_metrics.get("vlm_visual_risk"), 50.0))
    if risk is None and sev in _SEV_RISK_FALLBACK:
        risk = _SEV_RISK_FALLBACK[sev]
    return risk, sev, insp


def _vlm_text(insp: dict) -> str:
    parts = [str(insp.get("visual_category") or "")]
    hazards = insp.get("detected_hazards") or []
    if isinstance(hazards, list):
        parts.extend(str(h) for h in hazards)
    return " ".join(parts).lower()


def _chem_value(tabular_norm: dict, reg_output: dict, canonical: str):
    for src in (tabular_norm or {},):
        for key in (canonical, canonical.lower()):
            if isinstance(src, dict) and src.get(key) is not None:
                return _f(src.get(key))
    for row in (reg_output or {}).get("per_parameter", []) or []:
        if row.get("parameter") == canonical and row.get("value") is not None:
            return _f(row.get("value"))
    for row in (reg_output or {}).get("violations", []) or []:
        if row.get("parameter") == canonical and row.get("value") is not None:
            return _f(row.get("value"))
    return None


def fuse(cv_metrics: dict | None, ml_output: dict, reg_output: dict, tabular_norm: dict,
         vlm_visual_risk: float | None = None) -> dict:
    ml_output = ml_output or {}
    reg_output = reg_output or {}
    tabular_norm = tabular_norm or {}
    ml_risk = (1.0 - _f(ml_output.get("potability_probability"), 0.5)) * 100 if ml_output else 50.0
    reg_penalty = _f(reg_output.get("penalty_score", 0.0))
    has_image = cv_metrics is not None
    cv = cv_metrics or {}
    cv_risk = _f(cv.get("cv_risk_score")) if has_image else None

    # Calibration-tunable guards (defaults reproduce original behavior).
    _fcfg = _fusion_config()
    _vfloor = float(_fcfg.get("visual_override_min_conf", 0.5))
    _sewage_blocked = _sewage_guard_blocks(cv, _fcfg) if has_image else False

    visual_ml = cv.get("visual_ml") if has_image else None
    visual_ml_risk = None
    eff_cv_risk = cv_risk
    if has_image and isinstance(visual_ml, dict) and visual_ml.get("visual_ml_risk") is not None:
        visual_ml_risk = _clamp(_f(visual_ml["visual_ml_risk"]))
        # Legacy effective CV risk (kept for reporting/back-compat).
        eff_cv_risk = 0.65 * (cv_risk or 0.0) + 0.35 * visual_ml_risk
        if _f(visual_ml.get("confidence")) >= _vfloor and visual_ml.get("predicted_class") in CRITICAL_VISUAL_CLASSES:
            eff_cv_risk = max(eff_cv_risk, visual_ml_risk * 0.85)

    vlm_risk, vlm_sev, vlm_insp = _vlm_signal(cv, vlm_visual_risk)
    vlm_text = _vlm_text(vlm_insp)

    # --- calibrated optical risk -------------------------------------------
    cv_val = _clamp(cv_risk or 0.0)
    if vlm_risk is not None and visual_ml_risk is not None:
        optical_risk = 0.30 * cv_val + 0.35 * visual_ml_risk + 0.35 * vlm_risk
    elif vlm_risk is not None:
        optical_risk = 0.50 * cv_val + 0.50 * vlm_risk
    elif visual_ml_risk is not None:
        optical_risk = 0.45 * cv_val + 0.55 * visual_ml_risk
    else:
        optical_risk = cv_val

    # Agreement boosting: offline visual ML and cloud VLM both call CRITICAL.
    agreement_boost = False
    if vlm_risk is not None and visual_ml_risk is not None:
        offline_critical = (
            _f((visual_ml or {}).get("confidence")) >= _vfloor
            and (visual_ml or {}).get("predicted_class") in CRITICAL_VISUAL_CLASSES
        ) or visual_ml_risk >= 75.0
        vlm_critical = vlm_sev == "CRITICAL" or vlm_risk >= 75.0
        if offline_critical and vlm_critical:
            agreement_boost = True
            optical_risk = max(optical_risk, visual_ml_risk, vlm_risk)

    if agreement_boost:
        visual_confidence = "HIGH"
    elif visual_ml_risk is not None and _f((visual_ml or {}).get("confidence")) >= 0.65:
        visual_confidence = "HIGH"
    elif visual_ml_risk is not None and _f((visual_ml or {}).get("confidence")) >= 0.45:
        visual_confidence = "MODERATE"
    else:
        visual_confidence = "LOW"

    # --- critical-signal floors --------------------------------------------
    signals: list[float] = []
    algal_risk = str(cv.get("algal_bloom_risk") or "").upper()
    if algal_risk == "HIGH":
        signals.append(80.0)
    elif algal_risk == "CRITICAL":
        signals.append(88.0)
    sewage_risk = str(cv.get("sewage_effluent_risk") or "").upper()
    if not _sewage_blocked:
        if sewage_risk == "HIGH":
            signals.append(78.0)
        elif sewage_risk == "CRITICAL":
            signals.append(88.0)
    if (visual_ml_risk is not None and _f((visual_ml or {}).get("confidence")) >= _vfloor
            and (visual_ml or {}).get("predicted_class") in CRITICAL_VISUAL_CLASSES):
        signals.append(visual_ml_risk * 0.85)
    if vlm_risk is not None:
        if vlm_sev == "CRITICAL":
            signals.append(vlm_risk)
        elif vlm_sev == "WARNING":
            signals.append(vlm_risk * 0.85)
    max_critical_signal = max(signals) if signals else 0.0
    severe_floor = max([s for s in signals if s >= 70.0], default=0.0)
    optical_risk = max(optical_risk, max_critical_signal)

    provided_ml = ml_output.get("provided_count")
    total_provided = int(provided_ml) if provided_ml is not None else len(tabular_norm)
    if ml_output.get("data_completeness") is not None:
        completeness_pct = round(_f(ml_output.get("data_completeness")) * 100.0, 1)
    else:
        completeness_pct = round(min(100.0, total_provided / 12.0 * 100.0), 1)

    warnings: list[str] = []
    if has_image and total_provided == 0:
        mode = "IMAGE_ONLY"
        # Tabular ML base rate deliberately excluded: it reflects imputation,
        # not evidence, and must never dilute visual findings.
        wri_raw = optical_risk
        weights = {"optical": 1.0, "chemical_ml": 0.0, "regulatory": 0.0}
        warnings.append("Visual inspection cannot detect colorless dissolved toxins (arsenic, lead, nitrates, bacteria).")
    elif has_image and total_provided > 0:
        mode = "IMAGE_PLUS_TABULAR"
        if total_provided <= 2:
            weights = {"optical": 0.60, "chemical_ml": 0.25, "regulatory": 0.15}
            warnings.append("Fewer than 3 chemical parameters measured — visual evidence is weighted higher; dissolved toxins cannot be detected from imagery alone.")
        elif total_provided <= 5:
            weights = {"optical": 0.40, "chemical_ml": 0.40, "regulatory": 0.20}
        else:
            weights = {"optical": 0.20, "chemical_ml": 0.50, "regulatory": 0.30}
        blend = weights["optical"] * optical_risk + weights["chemical_ml"] * ml_risk + weights["regulatory"] * reg_penalty
        wri_raw = max(blend, severe_floor)  # severe visual hazards still floor the WRI
    else:
        mode = "CHEMICAL_ONLY"
        weights = {"optical": 0.0, "chemical_ml": 0.65, "regulatory": 0.35}
        if total_provided == 0:
            wri_raw = 50.0
            warnings.append("No image and no chemical parameters supplied — score is maximally uncertain.")
        else:
            wri_raw = 0.65 * ml_risk + 0.35 * reg_penalty

    # --- hard public-health safety overrides --------------------------------
    safety_overrides: list[str] = []
    reg_hard = bool(reg_output.get("has_critical_override"))
    if reg_hard and wri_raw < 85.0:
        wri_raw = 85.0
        warnings.append("Hard safety override: a critical regulatory threshold was crossed.")

    visual_class = (visual_ml or {}).get("predicted_class") if isinstance(visual_ml, dict) else None
    visual_conf = _f((visual_ml or {}).get("confidence")) if isinstance(visual_ml, dict) else 0.0
    vlm_algal = vlm_sev in ("WARNING", "CRITICAL") and any(
        t in vlm_text for t in ("alga", "cyanobacteria", "scum"))
    if algal_risk in ("HIGH", "CRITICAL") or (visual_class == "algal_bloom_scum" and visual_conf >= _vfloor) or vlm_algal:
        wri_raw = max(wri_raw, 82.0)
        safety_overrides.append("ALGAL_BLOOM")
        warnings.append(
            "Hard safety override — algal bloom/cyanobacteria detected: Boiling algal-contaminated water "
            "ruptures cyanobacteria cells and releases microcystin toxins. Do not boil; use an alternate safe source.")

    vlm_sewage = vlm_sev in ("WARNING", "CRITICAL") and any(
        t in vlm_text for t in ("sewage", "effluent", "foam", "oil"))
    if ((sewage_risk in ("HIGH", "CRITICAL") and not _sewage_blocked)
            or (visual_class in SEWAGE_VISUAL_CLASSES and visual_conf >= _vfloor)
            or vlm_sewage):
        wri_raw = max(wri_raw, 84.0)
        safety_overrides.append("SEWAGE_EFFLUENT")
        warnings.append(
            "Hard safety override — probable sewage/industrial discharge detected: "
            "Do Not Drink, Boil, or Touch this water; use an alternate safe source and keep children and livestock away.")

    # Chemical hard overrides respect the stored hard-rules policy flag
    # (regulatory evaluate sets hard_rules_enforced; default on). Visual
    # public-health overrides above remain absolute regardless of policy.
    enforce_hard_rules = reg_output.get("hard_rules_enforced", True) is not False
    nitrate = _chem_value(tabular_norm, reg_output, "Nitrate")
    if enforce_hard_rules and nitrate is not None and nitrate > 45.0:
        wri_raw = max(wri_raw, 88.0)
        safety_overrides.append("NITRATE_OVERRIDE")
        warnings.append(
            "Hard safety override — nitrate above 45 mg/L: Boiling concentrates dissolved nitrates "
            "instead of removing them. Do not boil and do not use for infant formula; use an alternate safe source.")

    arsenic = _chem_value(tabular_norm, reg_output, "Arsenic")
    if enforce_hard_rules and arsenic is not None and arsenic > 0.01:
        wri_raw = max(wri_raw, 88.0)
        safety_overrides.append("ARSENIC_OVERRIDE")
        warnings.append(
            "Hard safety override — arsenic above 0.01 mg/L: Boiling concentrates dissolved arsenic "
            "instead of removing it. Do not boil; use an alternate safe source.")

    hard_override = reg_hard or bool(safety_overrides)
    wri = round(_clamp(wri_raw), 2)
    severity = severity_from_wri(wri)

    return {
        "water_risk_index": wri,
        "wri": wri,
        "severity": severity,
        "mode": mode,
        "mode_label": MODE_LABELS.get(mode, mode),
        "hard_override": hard_override,
        "safety_overrides": safety_overrides,
        "ml_risk_score": round(ml_risk, 2),
        "cv_risk_score": round(cv_risk, 2) if cv_risk is not None else None,
        "visual_ml_risk_score": round(visual_ml_risk, 2) if visual_ml_risk is not None else None,
        "vlm_visual_risk_score": round(vlm_risk, 2) if vlm_risk is not None else None,
        "optical_risk_score": round(optical_risk, 2) if has_image else None,
        "effective_cv_risk_score": round(eff_cv_risk, 2) if eff_cv_risk is not None else None,
        "max_critical_signal": round(max_critical_signal, 2),
        "agreement_boost": agreement_boost,
        "visual_confidence": visual_confidence,
        "regulatory_penalty": round(reg_penalty, 2),
        "data_completeness": ml_output.get("data_completeness", 0.0) if ml_output else 0.0,
        "chemical_completeness_pct": completeness_pct,
        "provided_parameter_count": total_provided,
        "fusion_weights": weights,
        "warnings": warnings,
        "critical_overrides": reg_output.get("critical_overrides", []),
    }

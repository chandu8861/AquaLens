"""Train the 3-model tuned & isotonic-calibrated tabular ensemble:
HistGradientBoosting (native NaN) + ExtraTrees/IterativeImputer +
RandomForest/IterativeImputer. Ensemble weights (w_hgb, w_et, w_rf) are
optimized on out-of-fold train predictions minimizing Brier score
(AUC tie-break). Corpus: Kaggle water-potability if available, topped up
with the physics-grounded generator + WHO/BIS/EPA edge-case profiles to
8,600+ samples with realistic missingness.

Saves .joblib artifacts + ensemble_meta.json + metrics.json (v2 schema:
overall / missingness_resilience list / calibration list / weights).

Run from backend/:  python -m ml_pipeline.train_models
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.experimental import enable_iterative_imputer  # noqa: F401
from sklearn.impute import IterativeImputer
from sklearn.metrics import brier_score_loss, f1_score, roc_auc_score
from sklearn.model_selection import cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from download_or_generate_data import FEATURES, ensure_dataset, generate_synthetic

HERE = Path(__file__).resolve().parent
ARTIFACTS = HERE / "artifacts"
TARGET_ROWS = 8600


# ---------------------------------------------------------------- corpus --
def _edge_case_rows(rng: np.random.Generator, per_profile: int = 60) -> pd.DataFrame:
    """Physics-grounded WHO/BIS/EPA edge profiles over the 9 core features."""
    rows = []

    def add(n, label, **kw):
        for _ in range(n):
            row = {f: float(rng.normal(kw[f][0], kw[f][1])) for f in FEATURES}
            row["Potability"] = label
            rows.append(row)

    # severe turbidity / sediment
    add(per_profile, 0, ph=(7.3, 0.3), Hardness=(450, 90), Solids=(2200, 450), Chloramines=(2.0, 0.7),
        Sulfate=(450, 120), Conductivity=(2200, 500), Organic_carbon=(11, 3), Trihalomethanes=(150, 40), Turbidity=(140, 60))
    # salinity / high TDS
    add(per_profile, 0, ph=(7.6, 0.4), Hardness=(700, 150), Solids=(3200, 500), Chloramines=(1.5, 0.6),
        Sulfate=(700, 150), Conductivity=(4800, 800), Organic_carbon=(4, 1.5), Trihalomethanes=(60, 20), Turbidity=(8, 4))
    # chemical load (organic + THM, nitrate-era proxy profile)
    add(per_profile, 0, ph=(7.1, 0.4), Hardness=(300, 80), Solids=(1100, 300), Chloramines=(4.5, 1.2),
        Sulfate=(380, 100), Conductivity=(1400, 350), Organic_carbon=(16, 4), Trihalomethanes=(200, 50), Turbidity=(35, 12))
    # pristine WHO-compliant
    add(per_profile, 1, ph=(7.3, 0.25), Hardness=(140, 45), Solids=(300, 110), Chloramines=(2.0, 0.8),
        Sulfate=(100, 40), Conductivity=(400, 140), Organic_carbon=(1.2, 0.6), Trihalomethanes=(22, 12), Turbidity=(1.2, 0.7))
    # pH extremes (acid + alkaline)
    for center in (5.0, 9.6):
        add(per_profile // 2, 0, ph=(center, 0.3), Hardness=(250, 70), Solids=(800, 250), Chloramines=(2.0, 0.7),
            Sulfate=(250, 80), Conductivity=(900, 250), Organic_carbon=(5, 2), Trihalomethanes=(90, 30), Turbidity=(6, 3))
    df = pd.DataFrame(rows, columns=FEATURES + ["Potability"])
    # realistic missingness 10-30% sprinkled on edge profiles too
    for col in FEATURES:
        mask = rng.random(len(df)) < rng.uniform(0.10, 0.30)
        df.loc[mask, col] = np.nan
    df["Turbidity"] = np.clip(df["Turbidity"], 0.05, 400)
    df["Solids"] = np.clip(df["Solids"], 20, 6000)
    df["Conductivity"] = np.clip(df["Conductivity"], 30, 8000)
    df["ph"] = np.clip(df["ph"], 3.5, 11.0)
    return df


def build_corpus() -> tuple[pd.DataFrame, str]:
    path, source = ensure_dataset()
    df = pd.read_csv(path)
    n_edge_target = 360
    need = TARGET_ROWS - len(df) - n_edge_target
    if need > 0:
        extra = generate_synthetic(n=need, seed=123)
        df = pd.concat([df, extra], ignore_index=True)
        source = f"{source}+synthetic-topup-seed123"
    rng = np.random.default_rng(7)
    df = pd.concat([df, _edge_case_rows(rng)], ignore_index=True)
    df = df.sample(frac=1.0, random_state=42).reset_index(drop=True)
    return df, source


# ---------------------------------------------------------------- models --
def base_estimators() -> dict:
    return {
        "hgb": HistGradientBoostingClassifier(
            max_iter=400, learning_rate=0.05, max_leaf_nodes=31, max_depth=None,
            min_samples_leaf=20, l2_regularization=0.1, random_state=42),
        "et": Pipeline([
            ("imputer", IterativeImputer(random_state=42, max_iter=10)),
            ("clf", ExtraTreesClassifier(n_estimators=300, min_samples_leaf=2,
                                         random_state=42, n_jobs=-1)),
        ]),
        "rf": Pipeline([
            ("imputer", IterativeImputer(random_state=42, max_iter=10)),
            ("scaler", StandardScaler()),
            ("clf", RandomForestClassifier(n_estimators=250, class_weight="balanced",
                                           min_samples_leaf=2, random_state=42, n_jobs=-1)),
        ]),
    }


def mask_missing(X, frac, seed=7):
    rng = np.random.default_rng(seed)
    Xm = X.copy().astype(float)
    Xm[rng.random(Xm.shape) < frac] = np.nan
    return Xm


def _metrics(y, prob):
    pred = (prob >= 0.5).astype(int)
    return {
        "roc_auc": round(float(roc_auc_score(y, prob)), 4) if len(set(y)) > 1 else None,
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "brier_score": round(float(brier_score_loss(y, prob)), 4),
        "accuracy": round(float((pred == y).mean()), 4),
    }


def optimize_weights(P: np.ndarray, y: np.ndarray) -> tuple[dict, dict]:
    """Grid-search simplex weights minimizing OOF Brier (AUC tie-break)."""
    best = None
    steps = np.arange(0.0, 1.0001, 0.05)
    for w1 in steps:
        for w2 in steps:
            w3 = 1.0 - w1 - w2
            if w3 < -1e-9 or w3 > 1.0:
                continue
            w = np.array([w1, w2, max(0.0, w3)])
            p = P @ w
            brier = float(brier_score_loss(y, p))
            auc = float(roc_auc_score(y, p)) if len(set(y)) > 1 else 0.0
            key = (round(brier, 6), -round(auc, 6))
            if best is None or key < best[0]:
                best = (key, w.copy(), brier, auc)
    _, w, brier, auc = best
    weights = {"hgb": round(float(w[0]), 3), "et": round(float(w[1]), 3), "rf": round(float(w[2]), 3)}
    return weights, {"oof_brier_score": round(brier, 4), "oof_roc_auc": round(auc, 4)}


def main():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    df, source = build_corpus()
    X = df[FEATURES].to_numpy(dtype=float)
    y = df["Potability"].to_numpy(dtype=int)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    print(f"Corpus {source}: n={len(df)} train={X_train.shape} test={X_test.shape} prevalence={y.mean():.3f}")

    bases = base_estimators()
    print("Computing out-of-fold predictions for weight optimization...")
    P = np.zeros((len(y_train), 3))
    for j, name in enumerate(["hgb", "et", "rf"]):
        P[:, j] = cross_val_predict(bases[name], X_train, y_train, cv=5, method="predict_proba")[:, -1]
        print(f"  OOF {name}: {_metrics(y_train, P[:, j])}")
    weights, oof_info = optimize_weights(P, y_train)
    s = sum(weights.values())
    weights = {k: round(v / s, 4) for k, v in weights.items()}
    oof_blend = P @ np.array([weights["hgb"], weights["et"], weights["rf"]])
    print(f"Optimal weights {weights} | OOF blend {_metrics(y_train, oof_blend)}")

    calibrated = {}
    for name, est in bases.items():
        print(f"Fitting isotonic-calibrated {name}...")
        cal = CalibratedClassifierCV(est, method="isotonic", cv=3)
        cal.fit(X_train, y_train)
        calibrated[name] = cal

    def ensemble_proba(Xin):
        return (
            weights["hgb"] * calibrated["hgb"].predict_proba(Xin)[:, -1]
            + weights["et"] * calibrated["et"].predict_proba(Xin)[:, -1]
            + weights["rf"] * calibrated["rf"].predict_proba(Xin)[:, -1]
        )

    metrics = _metrics(y_test, ensemble_proba(X_test))
    print(f"Test ensemble: {metrics}")
    try:
        frac_pos, mean_pred = calibration_curve(y_test, ensemble_proba(X_test), n_bins=10)
        calibration_entries = [
            {"bin_mean_predicted": round(float(p), 4), "fraction_of_positives": round(float(o), 4), "ideal": round(float(p), 4)}
            for p, o in zip(mean_pred, frac_pos)
        ]
    except Exception:
        calibration_entries = []

    resilience_list = []
    degradation = {}
    for frac in (0.0, 0.2, 0.4, 0.6, 0.8):
        pct = int(frac * 100)
        m = _metrics(y_test, ensemble_proba(mask_missing(X_test, frac, seed=11)))
        degradation[f"{pct}pct_missing"] = m
        resilience_list.append({
            "missing_pct": pct, "label": f"{pct}% Missing",
            "roc_auc": m["roc_auc"], "f1": m["f1"], "brier_score": m["brier_score"], "accuracy": m["accuracy"],
        })
        print(f"missing {pct}%: {m}")

    joblib.dump(calibrated["hgb"], ARTIFACTS / "raw_booster_model.joblib")
    joblib.dump(calibrated["hgb"], ARTIFACTS / "hgb_model.joblib")  # legacy alias
    joblib.dump(calibrated["et"], ARTIFACTS / "et_pipeline.joblib")
    joblib.dump(calibrated["rf"], ARTIFACTS / "rf_pipeline.joblib")
    (ARTIFACTS / "ensemble_meta.json").write_text(json.dumps(
        {"weights": weights, "raw_booster": "HistGradientBoostingClassifier",
         "models": ["HistGradientBoostingClassifier", "ExtraTreesClassifier+IterativeImputer",
                    "RandomForestClassifier+IterativeImputer"],
         "features": FEATURES, "dataset_source": source, "n_rows": int(len(df)),
         "weight_optimization": {**oof_info, "objective": "minimize OOF Brier, AUC tie-break", "grid_step": 0.05}},
        indent=2), encoding="utf-8")

    full_metrics = {
        "dataset_name": f"WHO/BIS Calibrated Water Quality Corpus ({len(df):,} samples)",
        "dataset_source": source,
        "n_samples": int(len(df)),
        "n_rows": int(len(df)),
        "n_features": int(len(FEATURES)),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "features": FEATURES,
        "overall": metrics,
        "test_metrics": metrics,
        "missingness_resilience": resilience_list,
        "degradation_by_missingness": degradation,
        "calibration_entries": calibration_entries,
        "calibration_curve": calibration_entries,
        "weights": weights,
        "weight_optimization": {**oof_info, "objective": "minimize OOF Brier score, ROC-AUC tie-break"},
        "raw_booster": "HistGradientBoostingClassifier",
        "models": ["HistGradientBoostingClassifier (tuned, native NaN)",
                   "ExtraTreesClassifier + IterativeImputer",
                   "RandomForestClassifier + IterativeImputer"],
        "calibration_method": "isotonic (CalibratedClassifierCV cv=3 per model)",
        "prevalence_potable": round(float(y.mean()), 4),
    }
    (ARTIFACTS / "metrics.json").write_text(json.dumps(full_metrics, indent=2), encoding="utf-8")
    print("Wrote artifacts + metrics.json")
    print(json.dumps(full_metrics, indent=2)[:900])


if __name__ == "__main__":
    main()

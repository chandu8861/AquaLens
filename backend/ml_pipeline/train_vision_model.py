"""Train the offline visual classifier (Stage: real calibrated model, not
heuristics). Features = MobileNetV3-Small pretrained embeddings (576-d)
+ class-prototype cosine similarities (zero-shot-style scores) + the 18
deterministic OpenCV optical features from cv_engine. Classifier =
CalibratedClassifierCV(HistGradientBoostingClassifier, isotonic, cv=3).

Split is STRICTLY by source image (manifest "group"): one whole source per
class goes to validation, so augmented siblings never leak across the split.

Saves artifacts/vision_fusion_model.joblib (bundle) and
artifacts/vision_metrics.json (honest held-out-source metrics).

Run from backend/:  python -m ml_pipeline.train_vision_model
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import joblib
import numpy as np

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.cv_engine import OPTICAL_FEATURE_NAMES, extract_optical_features  # noqa: E402

DATA_DIR = HERE / "data"
AUG_DIR = DATA_DIR / "vision_augmented"
ARTIFACTS = HERE / "artifacts"
CLASSES = ["clear_water", "mild_turbidity", "heavy_mud_sediment",
           "algal_bloom_scum", "black_sewage_effluent", "foam_oil_debris"]
RISK_BY_CLASS = {
    "clear_water": 5.0, "mild_turbidity": 32.0, "heavy_mud_sediment": 68.0,
    "algal_bloom_scum": 86.0, "black_sewage_effluent": 93.0, "foam_oil_debris": 82.0,
}
BACKBONE = "torchvision/mobilenet_v3_small"


def _build_backbone():
    import torch
    from torchvision import models

    weights = models.MobileNet_V3_Small_Weights.DEFAULT
    model = models.mobilenet_v3_small(weights=weights)
    model.eval()
    extractor = torch.nn.Sequential(model.features, torch.nn.AdaptiveAvgPool2d(1), torch.nn.Flatten())
    transform = weights.transforms()
    return extractor, transform


def embed_images(extractor, transform, paths: list[Path], batch: int = 32) -> np.ndarray:
    import torch
    from PIL import Image

    out = []
    for i in range(0, len(paths), batch):
        chunk = []
        for p in paths[i:i + batch]:
            img = Image.open(p).convert("RGB")
            chunk.append(transform(img))
        batch_t = torch.stack(chunk)
        with torch.no_grad():
            emb = extractor(batch_t).numpy()
        out.append(emb.astype(np.float32))
        if (i // batch) % 10 == 0:
            print(f"  embedded {min(i + batch, len(paths))}/{len(paths)}")
    return np.vstack(out)


def grouped_split(samples: list[dict], seed: int = 42):
    """One whole source group per class -> validation (honest, non-leaky)."""
    rng = np.random.default_rng(seed)
    groups_by_class: dict[str, list[str]] = {}
    for s in samples:
        groups_by_class.setdefault(s["class"], set()).add(s["group"])
    val_groups = set()
    for cls, groups in groups_by_class.items():
        ordered = sorted(groups)
        rng.shuffle(ordered)
        val_groups.add((cls, ordered[0]))
    train_idx, val_idx = [], []
    for i, s in enumerate(samples):
        (val_idx if (s["class"], s["group"]) in val_groups else train_idx).append(i)
    return np.array(train_idx), np.array(val_idx)


def _make_classifier():
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.ensemble import HistGradientBoostingClassifier

    base = HistGradientBoostingClassifier(
        max_iter=180, learning_rate=0.08, max_leaf_nodes=31,
        min_samples_leaf=10, l2_regularization=0.1, random_state=42)
    try:
        return CalibratedClassifierCV(base, method="isotonic", cv=3)
    except Exception:
        return CalibratedClassifierCV(base, method="sigmoid", cv=3)


def _prototypes_from(embeddings_norm: np.ndarray, labels: np.ndarray, idx: np.ndarray) -> np.ndarray:
    prototypes = np.zeros((len(CLASSES), embeddings_norm.shape[1]), dtype=np.float32)
    for ci in range(len(CLASSES)):
        members = idx[labels[idx] == ci]
        if len(members) == 0:
            continue
        proto = embeddings_norm[members].mean(axis=0)
        prototypes[ci] = proto / (np.linalg.norm(proto) + 1e-9)
    return prototypes


def _feature_matrix(embeddings: np.ndarray, optical: np.ndarray, prototypes: np.ndarray) -> np.ndarray:
    emb_norm = embeddings / (np.linalg.norm(embeddings, axis=1, keepdims=True) + 1e-9)
    sims = (emb_norm @ prototypes.T).astype(np.float32)
    return np.hstack([embeddings, optical, sims]).astype(np.float32)


def main():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((AUG_DIR / "manifest.json").read_text(encoding="utf-8"))
    samples = manifest["samples"]
    print(f"Corpus: {len(samples)} samples, {manifest['n_sources']} sources")

    paths = [AUG_DIR / s["file"] for s in samples]
    labels = np.array([CLASSES.index(s["class"]) for s in samples])

    import hashlib

    cache_key = hashlib.sha256("\n".join(s["file"] for s in samples).encode()).hexdigest()[:16]
    cache_path = DATA_DIR / "vision_features_cache.npz"
    embeddings = optical = None
    if cache_path.exists():
        cached = np.load(cache_path, allow_pickle=True)
        if str(cached.get("key")) == cache_key:
            embeddings, optical = cached["embeddings"], cached["optical"]
            print(f"Loaded cached features ({embeddings.shape})")
    if embeddings is None:
        t0 = time.time()
        extractor, transform = _build_backbone()
        embeddings = embed_images(extractor, transform, paths)
        print(f"Embeddings {embeddings.shape} in {time.time() - t0:.1f}s")

        print("Extracting 18 optical features...")
        optical = np.zeros((len(paths), len(OPTICAL_FEATURE_NAMES)), dtype=np.float32)
        for i, p in enumerate(paths):
            img = cv2.imread(str(p))
            if img is None:
                continue
            feats = extract_optical_features(img)
            optical[i] = [feats[name] for name in OPTICAL_FEATURE_NAMES]
        np.savez_compressed(cache_path, embeddings=embeddings, optical=optical, key=cache_key)

    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
    from sklearn.model_selection import GroupKFold

    # Honest evaluation: 5-fold GroupKFold over source images — every source
    # is held out exactly once; prototypes are fit per-fold on train only.
    groups = np.array([s["group"] for s in samples])
    oof_pred = np.full(len(samples), -1, dtype=int)
    gkf = GroupKFold(n_splits=5)
    emb_norm_all = embeddings / (np.linalg.norm(embeddings, axis=1, keepdims=True) + 1e-9)
    for fold, (tr_idx, va_idx) in enumerate(gkf.split(embeddings, labels, groups)):
        protos = _prototypes_from(emb_norm_all, labels, tr_idx)
        X_all = _feature_matrix(embeddings, optical, protos)
        clf = _make_classifier()
        clf.fit(X_all[tr_idx], labels[tr_idx])
        oof_pred[va_idx] = clf.predict(X_all[va_idx])
        fold_acc = float((oof_pred[va_idx] == labels[va_idx]).mean())
        print(f"  fold {fold + 1}/5: acc={fold_acc:.4f} (train={len(tr_idx)} val={len(va_idx)})")

    acc = float(accuracy_score(labels, oof_pred))
    macro_f1 = float(f1_score(labels, oof_pred, average="macro", zero_division=0))
    report = classification_report(labels, oof_pred, target_names=CLASSES, output_dict=True, zero_division=0)
    per_class = {
        cls: {
            "precision": round(float(report[cls]["precision"]), 4),
            "recall": round(float(report[cls]["recall"]), 4),
            "f1": round(float(report[cls]["f1-score"]), 4),
            "support": int(report[cls]["support"]),
        } for cls in CLASSES
    }
    cm = confusion_matrix(labels, oof_pred, labels=list(range(len(CLASSES)))).tolist()
    print(f"OOF GroupKFold(5) by source: accuracy={acc:.4f} macro_f1={macro_f1:.4f}")
    for cls in CLASSES:
        pc = per_class[cls]
        print(f"  {cls:22s} P={pc['precision']:.3f} R={pc['recall']:.3f} F1={pc['f1']:.3f} n={pc['support']}")

    # Final deployment model: refit on ALL sources (post-eval), prototypes from all data.
    all_idx = np.arange(len(samples))
    prototypes = _prototypes_from(emb_norm_all, labels, all_idx)
    X = _feature_matrix(embeddings, optical, prototypes)
    model = _make_classifier()
    print("Refitting final model on all sources...")
    model.fit(X, labels)

    bundle = {
        "model": model,
        "classes": CLASSES,
        "prototypes": prototypes,
        "optical_feature_names": OPTICAL_FEATURE_NAMES,
        "embedding_dim": int(embeddings.shape[1]),
        "backbone": BACKBONE,
        "risk_by_class": RISK_BY_CLASS,
    }
    joblib.dump(bundle, ARTIFACTS / "vision_fusion_model.joblib")

    metrics = {
        "backbone": BACKBONE,
        "classes": CLASSES,
        "accuracy": round(acc, 4),
        "macro_f1": round(macro_f1, 4),
        "per_class": per_class,
        "confusion_matrix": cm,
        "n_samples": int(len(samples)),
        "n_sources": int(manifest["n_sources"]),
        "n_train": int(len(samples)),
        "n_val": int(len(samples)),
        "n_folds": 5,
        "feature_dim": int(X.shape[1]),
        "optical_features": OPTICAL_FEATURE_NAMES,
        "split_policy": "GroupKFold(5) by source image for honest OOF metrics; final deployment model refit on all sources after evaluation.",
        "calibration": "CalibratedClassifierCV(HistGradientBoostingClassifier, isotonic, cv=3)",
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    (ARTIFACTS / "vision_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("Wrote vision_fusion_model.joblib + vision_metrics.json")


if __name__ == "__main__":
    main()

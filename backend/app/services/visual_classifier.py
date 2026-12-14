"""Offline visual classifier inference (<250ms CPU, no network).

Loads ml_pipeline/artifacts/vision_fusion_model.joblib: MobileNetV3-Small
embeddings (576-d) + 6 class-prototype similarities + the 18 deterministic
OpenCV optical features -> calibrated HistGradientBoosting classifier over
6 water-appearance classes. Returns None (fusion falls back to pure CV
risk) if artifacts or torch are unavailable.
"""

import time
from pathlib import Path

import numpy as np

ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "ml_pipeline" / "artifacts"
BUNDLE_PATH = ARTIFACTS_DIR / "vision_fusion_model.joblib"

_cache: dict = {}


def _load():
    if "bundle" in _cache:
        return _cache["bundle"]
    _cache["bundle"] = None
    _cache["extractor"] = None
    _cache["transform"] = None
    try:
        import joblib
        import torch
        from torchvision import models

        if not BUNDLE_PATH.exists():
            return None
        bundle = joblib.load(BUNDLE_PATH)
        weights = models.MobileNet_V3_Small_Weights.DEFAULT
        model = models.mobilenet_v3_small(weights=weights)
        model.eval()
        extractor = torch.nn.Sequential(model.features, torch.nn.AdaptiveAvgPool2d(1), torch.nn.Flatten())
        _cache.update({"bundle": bundle, "extractor": extractor, "transform": weights.transforms()})
        return bundle
    except Exception:
        return None


def reload_classifier():
    _cache.clear()
    return _load()


def _embed(bgr_img: np.ndarray) -> np.ndarray:
    import cv2
    import torch
    from PIL import Image

    rgb = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB)
    tensor = _cache["transform"](Image.fromarray(rgb)).unsqueeze(0)
    with torch.no_grad():
        return _cache["extractor"](tensor).numpy()[0].astype(np.float32)


def predict_array(bgr_img: np.ndarray) -> dict | None:
    bundle = _load()
    if bundle is None or bgr_img is None:
        return None
    started = time.perf_counter()
    try:
        import cv2

        from .cv_engine import OPTICAL_FEATURE_NAMES, extract_optical_features

        img = bgr_img
        h, w = img.shape[:2]
        scale = min(1.0, 640 / max(h, w)) if max(h, w) > 0 else 1.0
        if scale < 1.0:
            img = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))))
        embedding = _embed(img)
        feats = extract_optical_features(img)
        optical = np.array([feats[name] for name in OPTICAL_FEATURE_NAMES], dtype=np.float32)
        prototypes = np.asarray(bundle["prototypes"], dtype=np.float32)
        emb_norm = embedding / (np.linalg.norm(embedding) + 1e-9)
        sims = (prototypes @ emb_norm).astype(np.float32)
        X = np.concatenate([embedding, optical, sims]).reshape(1, -1).astype(np.float32)
        classes = list(bundle["classes"])
        # Inference uses the first isotonic-calibrated fold classifier: the full
        # CalibratedClassifierCV(cv=3) ensemble costs ~3x predict time and would
        # breach the 250ms CPU budget; a single calibrated fold keeps the same
        # calibration method at ~40ms.
        cal_model = bundle["model"]
        fold_clf = cal_model.calibrated_classifiers_[0] if getattr(cal_model, "calibrated_classifiers_", None) else cal_model
        proba = fold_clf.predict_proba(X)[0]
        model_classes = list(getattr(fold_clf, "classes_", None) or fold_clf.estimator.classes_)
        class_probas = {classes[int(ci)]: float(proba[i]) for i, ci in enumerate(model_classes)}
        best = max(class_probas, key=class_probas.get)
        risk_by_class = bundle.get("risk_by_class", {})
        visual_ml_risk = float(sum(p * float(risk_by_class.get(c, 50.0)) for c, p in class_probas.items()))
        return {
            "predicted_class": best,
            "class_probabilities": {c: round(float(p), 4) for c, p in class_probas.items()},
            "confidence": round(float(class_probas[best]), 4),
            "visual_ml_risk": round(max(0.0, min(100.0, visual_ml_risk)), 2),
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "backbone": bundle.get("backbone", "mobilenet_v3_small"),
        }
    except Exception:
        return None


def predict_image_bytes(image_bytes: bytes) -> dict | None:
    import cv2

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return None
    return predict_array(img)

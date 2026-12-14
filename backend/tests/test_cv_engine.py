import time

import cv2
import numpy as np

from app.services.cv_engine import analyze_array, analyze_image_bytes


def _img(rgb, size=240):
    img = np.zeros((size, size, 3), dtype=np.uint8)
    img[:, :] = (rgb[2], rgb[1], rgb[0])  # to BGR
    return img


def _png_bytes(img):
    ok, enc = cv2.imencode(".png", img)
    assert ok
    return enc.tobytes()


def test_determinism_identical_inputs():
    data = _png_bytes(_img((30, 170, 70)))
    r1 = analyze_image_bytes(data)
    r2 = analyze_image_bytes(data)
    # Byte-for-byte identical metrics including the annotated overlay
    assert r1 == r2
    assert r1["overlay_base64"]


def test_green_algal_image_high_risk_and_fui():
    result = analyze_array(_img((25, 175, 60)))
    assert result["algal_bloom_risk"] == "HIGH"
    assert result["forel_ule_index"] >= 10


def test_clear_blue_and_white_low_turbidity():
    for rgb in [(255, 255, 255), (45, 115, 225)]:
        result = analyze_array(_img(rgb))
        assert result["forel_ule_index"] <= 5, (rgb, result)
        assert result["visual_turbidity_score"] < 35, (rgb, result)


def test_test_strip_mode_returns_estimates():
    result = analyze_array(_img((200, 180, 60)), test_strip_mode=True)
    estimates = result.get("test_strip_estimates") or {}
    assert "ph" in estimates and "nitrate" in estimates
    for est in estimates.values():
        assert 0.3 <= est["confidence"] <= 0.9


def test_cv_runtime_under_500ms():
    rng = np.random.default_rng(3)
    img = rng.integers(40, 220, (640, 640, 3), dtype=np.uint8)
    start = time.perf_counter()
    analyze_array(img)
    assert time.perf_counter() - start < 0.5


def test_test_strip_exact_palette_pads():
    # Bands aligned to ROI pads: pH=7 green, chlorine=0 white, hardness=300, nitrate=100 stops
    img = np.zeros((200, 300, 3), dtype=np.uint8)  # BGR
    bands = [(0, 105, (80, 200, 90)), (105, 150, (250, 250, 250)), (150, 195, (220, 130, 80)), (195, 300, (210, 60, 80))]
    for x0, x1, rgb in bands:
        img[:, x0:x1] = (rgb[2], rgb[1], rgb[0])
    result = analyze_array(img, test_strip_mode=True)
    est = result["test_strip_estimates"]
    assert est["ph"]["value"] == 7.0 and est["ph"]["delta_e"] < 2.0
    assert est["chlorine"]["value"] == 0.0
    assert est["hardness"]["value"] == 300.0
    assert est["nitrate"]["value"] == 100.0

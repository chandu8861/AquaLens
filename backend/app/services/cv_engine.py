"""Deterministic OpenCV water inspection engine (CPU, <500ms, reproducible)."""

import base64
import math

import cv2
import numpy as np


def _clamp(v, lo=0.0, hi=100.0):
    return float(max(lo, min(hi, v)))


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def compute_fui(rgb_mean: tuple[float, float, float], saturation: float) -> tuple[int, float]:
    r, g, b = (_srgb_to_linear(max(0.0, min(1.0, c / 255.0))) for c in rgb_mean)
    x_tri = 2.7689 * r + 1.7517 * g + 1.1302 * b
    y_tri = 1.0000 * r + 4.5907 * g + 0.0601 * b
    z_tri = 0.0000 * r + 0.0565 * g + 5.5943 * b
    total = x_tri + y_tri + z_tri
    if total <= 1e-9:
        return 1, 0.0
    x = x_tri / total
    y = y_tri / total
    alpha = math.degrees(math.atan2(y - 1 / 3, x - 1 / 3)) % 360
    if saturation < 0.12:
        # Near-white / very clear: stable low FUI
        luminance = (rgb_mean[0] + rgb_mean[1] + rgb_mean[2]) / 3
        return (1 if luminance > 200 else 2 if luminance > 120 else 3), round(alpha, 2)
    # Bands by hue angle in CIE xy relative to white point
    if 200 <= alpha < 270:
        fui = 1 + int((alpha - 200) / 70 * 3)  # 1-3 blue
    elif 140 <= alpha < 200:
        fui = 4 + int((alpha - 140) / 60 * 6)  # 4-9 blue-green
    elif 80 <= alpha < 140:
        fui = 10 + int((alpha - 80) / 60 * 6)  # 10-15 green
    elif 30 <= alpha < 80:
        fui = 16 + int((alpha - 30) / 50 * 4)  # 16-19 yellow/brown
    else:
        fui = 20 + int(((alpha + 360) % 360) / 390 * 2)  # 20-21 reddish/brown wrap
    return max(1, min(21, fui)), round(alpha, 2)


def _ntu_band(score: float) -> str:
    if score < 15:
        return "< 1 NTU Clear"
    if score < 35:
        return "1–5 NTU Slight"
    if score < 60:
        return "5–25 NTU Moderate"
    if score < 85:
        return "25–100 NTU High"
    return "> 100 NTU Severe"


# Test-strip reference palettes: stops (value, RGB)
_STRIP_REFS = {
    "ph": [(4.0, (230, 60, 50)), (5.0, (240, 130, 40)), (6.0, (250, 200, 60)), (7.0, (80, 200, 90)), (8.0, (40, 140, 210)), (9.0, (60, 60, 180)), (10.0, (120, 50, 150))],
    "chlorine": [(0.0, (250, 250, 250)), (1.0, (245, 230, 180)), (3.0, (240, 190, 110)), (5.0, (225, 150, 70)), (10.0, (200, 100, 40))],
    "hardness": [(0.0, (250, 250, 250)), (100.0, (240, 210, 160)), (200.0, (230, 170, 110)), (300.0, (220, 130, 80)), (500.0, (190, 90, 60))],
    "nitrate": [(0.0, (250, 250, 250)), (10.0, (248, 215, 190)), (25.0, (242, 165, 140)), (50.0, (235, 110, 110)), (100.0, (210, 60, 80))],
}


def _rgb_to_cie_lab(rgb) -> tuple[float, float, float]:
    """Single RGB pixel -> CIE L*a*b* (via OpenCV, unscaled)."""
    px = np.uint8([[tuple(int(round(float(c))) for c in rgb)]])
    lab = cv2.cvtColor(px, cv2.COLOR_RGB2Lab)[0, 0].astype(np.float64)
    return float(lab[0] * 100.0 / 255.0), float(lab[1] - 128.0), float(lab[2] - 128.0)


def _nearest_on_palette(rgb, stops):
    """CIE ΔE (Euclidean distance in CIE L*a*b*) to the closest reference pad."""
    target = _rgb_to_cie_lab(rgb)
    best_val, best_d = stops[0][0], 1e18
    for val, ref_rgb in stops:
        ref = _rgb_to_cie_lab(ref_rgb)
        d = math.sqrt(sum((target[i] - ref[i]) ** 2 for i in range(3)))
        if d < best_d:
            best_d, best_val = d, val
    return float(best_val), float(best_d)


def analyze_image_bytes(image_bytes: bytes, bbox: list | None = None, test_strip_mode: bool = False) -> dict:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image")
    return analyze_array(img, bbox=bbox, test_strip_mode=test_strip_mode)


def analyze_array(img_bgr, bbox: list | None = None, test_strip_mode: bool = False, render_overlay: bool = True) -> dict:
    h, w = img_bgr.shape[:2]
    scale = min(1.0, 640 / max(h, w)) if max(h, w) > 0 else 1.0
    if scale < 1.0:
        work = cv2.resize(img_bgr, (max(1, int(w * scale)), max(1, int(h * scale))))
    else:
        work = img_bgr.copy()
    wh, ww = work.shape[:2]
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    luminance = float(gray.mean())
    hsv = cv2.cvtColor(work, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(work, cv2.COLOR_BGR2Lab)

    # Central 60% ROI (or bbox)
    if bbox and len(bbox) == 4:
        x0, y0, x1, y1 = [int(v) for v in bbox]
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(ww, x1), min(wh, y1)
        if x1 <= x0 or y1 <= y0:
            x0, y0, x1, y1 = ww // 5, wh // 5, ww * 4 // 5, wh * 4 // 5
    else:
        x0, y0, x1, y1 = ww // 5, wh // 5, ww * 4 // 5, wh * 4 // 5

    roi_hsv = hsv[y0:y1, x0:x1]
    # Smart water masking: exclude specular glare (V>245, S<25) and dry
    # high-contrast rock/pipe borders (near-neutral low-saturation textured
    # pixels) so banks/rocks in frame do not skew the Forel-Ule estimate.
    roi_gray = gray[y0:y1, x0:x1]
    roi_lap_abs = cv2.Laplacian(roi_gray, cv2.CV_64F).__abs__()
    roi_lab_pre = lab[y0:y1, x0:x1].astype(np.float32)
    roi_chroma_pre = np.sqrt((roi_lab_pre[:, :, 1] - 128.0) ** 2 + (roi_lab_pre[:, :, 2] - 128.0) ** 2)
    glare = (roi_hsv[:, :, 1] < 25) & (roi_hsv[:, :, 2] > 245)
    rock = (
        (roi_hsv[:, :, 1] < 42)
        & (roi_hsv[:, :, 2] >= 12)
        & (roi_hsv[:, :, 2] <= 240)
        & (roi_chroma_pre < 30.0)
        & (roi_lap_abs > 35)
    )
    valid = ~glare & ~rock
    if valid.mean() < 0.35:  # masking would gut the ROI -> keep glare-only mask
        valid = ~glare
    if valid.mean() < 0.10:
        valid = np.ones_like(valid)
    masked_fraction = float((~valid).mean() * 100) if valid.size else 0.0
    roi_bgr = work[y0:y1, x0:x1]
    roi_pixels = roi_bgr[valid] if valid.any() else roi_bgr.reshape(-1, 3)
    if roi_pixels.size == 0:
        roi_pixels = roi_bgr.reshape(-1, 3)
    mean_bgr = roi_pixels.mean(axis=0)
    median_bgr = np.median(roi_pixels, axis=0)
    # BGR -> RGB
    mean_rgb = (float(mean_bgr[2]), float(mean_bgr[1]), float(mean_bgr[0]))
    median_rgb = (float(median_bgr[2]), float(median_bgr[1]), float(median_bgr[0]))

    roi_lab = lab[y0:y1, x0:x1]
    lab_pixels = roi_lab[valid] if valid.any() else roi_lab.reshape(-1, 3)
    mean_lab = lab_pixels.mean(axis=0) if lab_pixels.size else np.array([0, 0, 0])
    # OpenCV Lab: L 0-255, a/b 0-255 offset 128 -> CIE approx
    cie_l = float(mean_lab[0] * 100 / 255)
    cie_a = float(mean_lab[1] - 128)
    cie_b = float(mean_lab[2] - 128)

    roi_hsv_pixels = roi_hsv[valid] if valid.any() else roi_hsv.reshape(-1, 3)
    mean_hsv = roi_hsv_pixels.mean(axis=0) if roi_hsv_pixels.size else np.array([0, 0, 0])
    saturation_norm = float(mean_hsv[1]) / 255.0

    # FUI chromaticity must use the saturation OF THE MEAN COLOR itself.
    # Averaging per-pixel saturation inflates near-neutral scenes (dark wet
    # rock/shadow mixed with bright water) into a false brown FUI.
    _mx = max(mean_rgb)
    fui_saturation = ((_mx - min(mean_rgb)) / _mx) if _mx > 0 else 0.0
    fui, hue_angle = compute_fui(mean_rgb, fui_saturation)

    r_n, g_n, b_n = mean_rgb[0] / 255, mean_rgb[1] / 255, mean_rgb[2] / 255
    edge_density = float((cv2.Laplacian(gray, cv2.CV_64F).__abs__() > 40).mean())
    rb_ratio = mean_rgb[0] / (mean_rgb[2] + 1e-6)
    brown_shift = max(0.0, (cie_b - 2) / 35.0)
    rb_term = max(0.0, min(1.0, (rb_ratio - 0.85) / 1.1))
    # Edge attenuation: low laplacian var relative to a textured clear reference
    edge_att = max(0.0, min(1.0, 1.0 - lap_var / 800.0))
    # Flat synthetic images have low lap var regardless; downweight texture term when image is near-uniform
    color_spread = float(roi_pixels.std(axis=0).mean()) / 255.0
    edge_weight = 0.35 if color_spread > 0.03 else 0.10
    turbidity = _clamp(brown_shift * 45 + rb_term * 35 + edge_att * 20 * edge_weight + max(0.0, (saturation_norm - 0.25)) * 10)

    # Algal / vegetation indices on ROI (RGB normalized per pixel).
    # Yellow-green & olive detector: expanded HSV zone (H 22-95 deg,
    # S 25-255, V 25-255) UNION the classic ExG/NGRDI green response, so
    # both olive mats and vivid green blooms register.
    roi_rgb = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    r_ch, g_ch, b_ch = roi_rgb[:, :, 0], roi_rgb[:, :, 1], roi_rgb[:, :, 2]
    exg = 2 * g_ch - r_ch - b_ch
    ngrdi = (g_ch - r_ch) / (g_ch + r_ch + 1e-6)
    hue_deg = roi_hsv[:, :, 0].astype(np.float32) * 2.0
    hsv_zone = (hue_deg >= 22) & (hue_deg <= 95) & (roi_hsv[:, :, 1] >= 25) & (roi_hsv[:, :, 2] >= 25)
    classic_green = (g_ch > r_ch) & (g_ch > b_ch) & (exg > 0.12) & (ngrdi > 0.18)
    green_mask = (classic_green | (hsv_zone & (exg > 0.05) & (ngrdi > 0.10))) & valid
    algal_pct = float(green_mask.sum() / max(1, int(valid.sum())) * 100) if valid.any() else 0.0
    hsv_algal_pct = float((hsv_zone & valid).sum() / max(1, int(valid.sum())) * 100) if valid.any() else 0.0
    mean_ngrdi = float(ngrdi[valid].mean()) if valid.any() else float(ngrdi.mean())
    mean_exg = float(exg[valid].mean()) if valid.any() else float(exg.mean())
    if algal_pct >= 20:
        algal_risk = "HIGH"
    elif algal_pct > 8 or (mean_ngrdi > 0.12 and mean_exg > 0.05):
        algal_risk = "MODERATE"
    else:
        algal_risk = "LOW"

    # Sheen: high hue variance among saturated darker pixels
    hue_ch = roi_hsv[:, :, 0].astype(np.float32)
    sat_ch = roi_hsv[:, :, 1].astype(np.float32)
    val_ch = roi_hsv[:, :, 2].astype(np.float32)
    sheen_zone = (sat_ch > 80) & (val_ch < 200) & valid
    sheen_pct = float(sheen_zone.mean() * 100) if sheen_zone.size else 0.0
    hue_std = float(hue_ch[sheen_zone].std()) if sheen_zone.sum() > 20 else 0.0
    sheen_score = _clamp(sheen_pct * 1.5 + max(0.0, hue_std - 20) * 1.2) if sheen_pct > 3 else _clamp(sheen_pct * 0.8)

    # Foam: bright low-saturation pixels with local texture (edges), excluding glare
    lap_abs = cv2.Laplacian(gray[y0:y1, x0:x1], cv2.CV_64F).__abs__()
    foam_mask = (val_ch > 190) & (sat_ch < 55) & (lap_abs > 25) & valid
    foam_pct = float(foam_mask.mean() * 100) if foam_mask.size else 0.0

    # CV risk 0-100
    algal_score = {"LOW": 8, "MODERATE": 45, "HIGH": 80, "CRITICAL": 92}[algal_risk]
    cv_risk = _clamp(turbidity * 0.55 + algal_score * 0.25 + sheen_score * 0.10 + min(foam_pct, 50) * 0.10)
    if algal_risk == "HIGH":
        cv_risk = max(cv_risk, 88.0 if algal_pct >= 60 else 80.0)

    # Dark / anoxic sewage & effluent detector: CIE L* luminance, dark-opaque
    # ratio (L* < 45), low-chroma blackwater index, and white foam/turbulence
    # edge contrast adjacent to the dark mass.
    roi_lab_f = lab[y0:y1, x0:x1].astype(np.float32)
    l_star = roi_lab_f[:, :, 0] * 100.0 / 255.0
    chroma = np.sqrt((roi_lab_f[:, :, 1] - 128.0) ** 2 + (roi_lab_f[:, :, 2] - 128.0) ** 2)
    n_valid = max(1, int(valid.sum()))
    dark_mask = (l_star < 45) & valid
    dark_ratio = float(dark_mask.sum() / n_valid)
    blackwater_mask = dark_mask & (chroma < 22.0)
    blackwater_index = float(blackwater_mask.sum() / n_valid)
    mean_l_star = float(l_star[valid].mean()) if valid.any() else float(l_star.mean())
    # Liquid blackwater is optically FLAT (smooth specular surface, very low
    # local Laplacian); shadowed/textured rock is not. Gate the sewage
    # verdict on flat-dark pixels (Laplacian < 25) so rocky clear streams
    # (dark wet stone in frame) do not false-trigger. (Feature definitions
    # above stay as trained; only the risk verdict uses the flat gate.)
    flat_dark_mask = dark_mask & (roi_lap_abs < 25)
    flat_dark_ratio = float(flat_dark_mask.sum() / n_valid)
    flat_blackwater_index = float((flat_dark_mask & (chroma < 22.0)).sum() / n_valid)
    foam_edge_contrast = _clamp(min(foam_pct, 40.0) * 1.2 + edge_density * 55.0)
    sewage_score = _clamp(
        flat_dark_ratio * 55.0
        + flat_blackwater_index * 30.0
        + (foam_edge_contrast if flat_dark_ratio > 0.35 else foam_edge_contrast * 0.3)
        + max(0.0, (50.0 - mean_l_star)) * 0.35
    )
    if sewage_score >= 82 or (flat_dark_ratio >= 0.65 and flat_blackwater_index >= 0.45):
        sewage_risk = "CRITICAL"
    elif sewage_score >= 62 or (flat_dark_ratio >= 0.5 and mean_l_star < 48):
        sewage_risk = "HIGH"
    elif sewage_score >= 38 or flat_dark_ratio >= 0.3:
        sewage_risk = "MODERATE"
    else:
        sewage_risk = "LOW"
    ntu_band = _ntu_band(turbidity)
    if sewage_risk in ("HIGH", "CRITICAL"):
        # Dark effluent is never a "slight turbidity" reading.
        cv_risk = max(cv_risk, 88.0 if sewage_risk == "CRITICAL" else 78.0)
        if turbidity < 25:
            ntu_band = "25-100 NTU High"

    result = {
        "is_blurry": bool(lap_var < 40.0),
        "laplacian_variance": round(lap_var, 2),
        "mean_luminance": round(luminance, 2),
        "underexposed": bool(luminance < 30),
        "overexposed": bool(luminance > 235),
        "glare_fraction_pct": round(float(glare.mean() * 100), 2) if glare.size else 0.0,
        "rock_mask_fraction_pct": round(float(rock.mean() * 100), 2) if rock.size else 0.0,
        "smart_masked_fraction_pct": round(masked_fraction, 2),
        "roi": {"x0": int(x0), "y0": int(y0), "x1": int(x1), "y1": int(y1), "width": int(ww), "height": int(wh)},
        "mean_rgb": [round(v, 2) for v in mean_rgb],
        "median_rgb": [round(v, 2) for v in median_rgb],
        "mean_hsv_opencv": [round(float(v), 2) for v in mean_hsv],
        "mean_lab_cie": {"L": round(cie_l, 2), "a": round(cie_a, 2), "b": round(cie_b, 2)},
        "hue_angle_deg": hue_angle,
        "forel_ule_index": int(fui),
        "forel_ule_label": _fui_label(fui),
        "visual_turbidity_score": round(turbidity, 2),
        "estimated_ntu_band": ntu_band,
        "algal_bloom_risk": algal_risk,
        "algal_area_pct": round(algal_pct, 2),
        "hsv_algal_zone_pct": round(hsv_algal_pct, 2),
        "sewage_effluent_risk": sewage_risk,
        "sewage_score": round(sewage_score, 2),
        "dark_pixel_ratio": round(dark_ratio, 4),
        "blackwater_index": round(blackwater_index, 4),
        "mean_l_star": round(mean_l_star, 2),
        "foam_edge_contrast": round(foam_edge_contrast, 2),
        "excess_green_index": round(mean_exg, 4),
        "ngrdi": round(mean_ngrdi, 4),
        "sheen_score": round(sheen_score, 2),
        "sheen_area_pct": round(sheen_pct, 2),
        "foam_coverage_pct": round(foam_pct, 2),
        "cv_risk_score": round(cv_risk, 2),
        "edge_density": round(edge_density, 4),
    }

    if test_strip_mode:
        result["test_strip_estimates"] = _test_strip_estimates(work, x0, y0, x1, y1)
        result["test_strip_mode"] = True

    feats = _optical_feature_dict(result)
    result["optical_features"] = feats
    result["optical_feature_vector"] = [round(float(feats[name]), 4) for name in OPTICAL_FEATURE_NAMES]

    if render_overlay:
        overlay = _make_overlay(work, x0, y0, x1, y1, result, green_mask, foam_mask, sheen_zone)
        ok, enc = cv2.imencode(".png", overlay)
        result["overlay_base64"] = base64.b64encode(enc.tobytes()).decode() if ok else ""
    else:
        result["overlay_base64"] = ""
    return result


OPTICAL_FEATURE_NAMES = [
    "mean_r", "mean_g", "mean_b",
    "mean_hue_deg", "mean_saturation", "mean_value",
    "cie_l", "cie_a", "cie_b",
    "fui_index", "hue_angle_deg",
    "turbidity_score", "algal_area_pct", "mean_ngrdi", "mean_exg",
    "dark_pixel_ratio", "blackwater_index", "foam_coverage_pct",
]


def _optical_feature_dict(result: dict) -> dict:
    hsv = result.get("mean_hsv_opencv") or [0.0, 0.0, 0.0]
    lab_cie = result.get("mean_lab_cie") or {}
    rgb = result.get("mean_rgb") or [0.0, 0.0, 0.0]
    return {
        "mean_r": float(rgb[0]), "mean_g": float(rgb[1]), "mean_b": float(rgb[2]),
        "mean_hue_deg": float(hsv[0]) * 2.0, "mean_saturation": float(hsv[1]), "mean_value": float(hsv[2]),
        "cie_l": float(lab_cie.get("L", 0.0)), "cie_a": float(lab_cie.get("a", 0.0)), "cie_b": float(lab_cie.get("b", 0.0)),
        "fui_index": float(result.get("forel_ule_index", 0)), "hue_angle_deg": float(result.get("hue_angle_deg", 0.0)),
        "turbidity_score": float(result.get("visual_turbidity_score", 0.0)),
        "algal_area_pct": float(result.get("algal_area_pct", 0.0)),
        "mean_ngrdi": float(result.get("ngrdi", 0.0)), "mean_exg": float(result.get("excess_green_index", 0.0)),
        "dark_pixel_ratio": float(result.get("dark_pixel_ratio", 0.0)),
        "blackwater_index": float(result.get("blackwater_index", 0.0)),
        "foam_coverage_pct": float(result.get("foam_coverage_pct", 0.0)),
    }


def extract_optical_features(image) -> dict:
    """18-feature deterministic optical vector for downstream ML fusion.

    Accepts a BGR numpy array (OpenCV convention) or raw image bytes.
    Returns the named feature dict (keys == OPTICAL_FEATURE_NAMES)."""
    if isinstance(image, (bytes, bytearray)):
        arr = np.frombuffer(bytes(image), dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Could not decode image")
    else:
        img = image
    result = analyze_array(img, render_overlay=False)
    return {name: float(result["optical_features"][name]) for name in OPTICAL_FEATURE_NAMES}


def _fui_label(fui: int) -> str:
    if fui <= 3:
        return "Oligotrophic clear blue"
    if fui <= 9:
        return "Mesotrophic blue-green"
    if fui <= 15:
        return "Eutrophic green / yellow-green"
    return "Humic / turbid brown-yellow"


def _test_strip_estimates(work, x0, y0, x1, y1):
    # Sample 4 horizontal pads across the ROI; nearest-palette value per parameter.
    roi = cv2.cvtColor(work[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)
    rh, rw = roi.shape[:2]
    estimates = {}
    keys = ["ph", "chlorine", "hardness", "nitrate"]
    pad_w = max(1, rw // 4)
    for i, key in enumerate(keys):
        pad = roi[:, i * pad_w:(i + 1) * pad_w] if i < 3 else roi[:, 3 * pad_w:]
        if pad.size == 0:
            continue
        mean_rgb = pad.reshape(-1, 3).mean(axis=0)
        val, dist = _nearest_on_palette(mean_rgb, _STRIP_REFS[key])
        # ΔE in CIE Lab: ~0 = exact pad match, >40 = poor match
        conf = float(max(0.35, min(0.85, 1.0 - dist / 90.0)))
        estimates[key] = {
            "value": round(val, 2),
            "confidence": round(conf, 3),
            "delta_e": round(dist, 2),
            "rgb": [int(round(float(c))) for c in mean_rgb],
        }
    return estimates


def _make_overlay(work, x0, y0, x1, y1, metrics, green_mask, foam_mask, sheen_mask):
    overlay = work.copy()
    cv2.rectangle(overlay, (x0, y0), (x1, y1), (0, 255, 255), 2)
    # Anomaly highlights (downscaled masks are ROI-sized)
    try:
        for mask, color in [(green_mask, (0, 255, 0)), (sheen_mask, (255, 0, 255)), (foam_mask, (255, 255, 0))]:
            m = (mask.astype(np.uint8) * 255)
            if m.size:
                m_resized = cv2.resize(m, (x1 - x0, y1 - y0))
                region = overlay[y0:y1, x0:x1]
                tinted = region.copy()
                tinted[m_resized > 0] = color
                overlay[y0:y1, x0:x1] = cv2.addWeighted(region, 0.6, tinted, 0.4, 0)
    except Exception:
        pass
    # HUD swatch strip (21 FUI colors blue->green->brown)
    wh, ww = overlay.shape[:2]
    strip_y = max(0, wh - 26)
    for i in range(21):
        c = _fui_color(i + 1)
        xs = int(i * ww / 21)
        xe = int((i + 1) * ww / 21)
        cv2.rectangle(overlay, (xs, strip_y), (max(xs + 1, xe), wh), c, -1)
    sel = int(metrics.get("forel_ule_index", 1)) - 1
    xs = int(sel * ww / 21)
    xe = int((sel + 1) * ww / 21)
    cv2.rectangle(overlay, (xs, strip_y), (max(xs + 1, xe), wh), (255, 255, 255), 2)
    # HUD panel: size the box from measured text (never clipped), dynamic
    # font scale from image width, generous padding on all sides.
    wh, ww = overlay.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = float(max(0.34, min(0.62, ww / 1100.0)))
    thickness = max(1, int(round(scale * 2.4)))
    lines = [
        (f"FUI {metrics.get('forel_ule_index')}  Turb {metrics.get('visual_turbidity_score')}", (255, 255, 255)),
        (f"Algae {metrics.get('algal_bloom_risk')}  CVrisk {metrics.get('cv_risk_score')}", (120, 230, 255)),
    ]
    sewage = metrics.get("sewage_effluent_risk")
    if sewage and sewage != "LOW":
        lines.append((f"Sewage {sewage}  score {metrics.get('sewage_score')}", (90, 90, 255)))
    pad = 12
    line_h = int(30 * scale) + 10
    text_w = 0
    for text, _color in lines:
        (tw, _th), _base = cv2.getTextSize(text, font, scale, thickness)
        text_w = max(text_w, tw)
    box_w = min(ww - 12, text_w + pad * 2)
    box_h = min(wh - 12, len(lines) * line_h + pad)
    x_lo, y_lo = 6, 6
    cv2.rectangle(overlay, (x_lo, y_lo), (x_lo + box_w, y_lo + box_h), (11, 17, 32), -1)
    cv2.rectangle(overlay, (x_lo, y_lo), (x_lo + box_w, y_lo + box_h), (255, 255, 255), 1)
    for i, (text, color) in enumerate(lines):
        ty = y_lo + pad + int((i + 1) * line_h * 0.72)
        cv2.putText(overlay, text, (x_lo + pad, min(ty, y_lo + box_h - 4)), font, scale, color, thickness, cv2.LINE_AA)
    return overlay


def _fui_color(fui: int):
    # BGR gradient blue -> cyan -> green -> yellow -> brown
    stops = [(1, (200, 120, 40)), (5, (200, 180, 60)), (9, (80, 200, 90)), (13, (40, 190, 140)), (17, (30, 140, 200)), (21, (30, 90, 140))]
    # stops stored as (fui,(B,G,R)) approx; interpolate
    for (f0, c0), (f1, c1) in zip(stops, stops[1:]):
        if f0 <= fui <= f1:
            t = (fui - f0) / max(1, f1 - f0)
            return tuple(int(c0[i] + t * (c1[i] - c0[i])) for i in range(3))
    return stops[-1][1]

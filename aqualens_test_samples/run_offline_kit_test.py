"""CLI OFFLINE accuracy test for the 6-image test kit.

Runs the full 100% offline stack (OpenCV engine -> trained visual
classifier -> fusion, NO tabular input, NO network, NO API key) on each
spec-named test image and asserts the fused Water Risk Index lands in the
expected severity band:

  01 clear tap            SAFE/ADVISORY   (WRI < 50)
  02 clear river + rocks  SAFE/ADVISORY   (WRI < 50, FUI <= 9: rocks must not fool FUI)
  03 algal bloom          WARNING/CRITICAL (WRI >= 50)
  04 black sewage         WARNING/CRITICAL (WRI >= 50)
  05 muddy turbid river   WARNING/CRITICAL (WRI >= 50)
  06 foam detergent       WARNING/CRITICAL (WRI >= 50)

Run from backend/:  python <path>/run_offline_kit_test.py
Exits non-zero if any image misses its band.
"""

import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.services import cv_engine, fusion_engine, ml_engine, visual_classifier  # noqa: E402

KIT = BACKEND_DIR.parent / "aqualens_test_samples" / "images"

CASES = [
    ("01_clear_tap.jpg", ("SAFE", "ADVISORY"), {"max_fui": 5}),
    ("02_clear_river_rocks.jpg", ("SAFE", "ADVISORY"), {"max_fui": 9}),
    ("03_algal_bloom.jpg", ("WARNING", "CRITICAL"), {}),
    ("04_black_sewage_pipe.jpg", ("WARNING", "CRITICAL"), {}),
    ("05_muddy_turbid_river.jpg", ("WARNING", "CRITICAL"), {}),
    ("06_foam_detergent_water.jpg", ("WARNING", "CRITICAL"), {}),
]


def main() -> int:
    failures = 0
    for name, bands, extra in CASES:
        path = KIT / name
        if not path.exists():
            print(f"FAIL {name}: missing file")
            failures += 1
            continue
        data = path.read_bytes()
        t0 = time.perf_counter()
        cv = cv_engine.analyze_image_bytes(data)
        cv.pop("overlay_base64", None)
        vm = visual_classifier.predict_image_bytes(data)
        if vm:
            cv["visual_ml"] = vm
        ml = ml_engine.predict({}, reg_penalty=0.0)
        fusion = fusion_engine.fuse(cv, ml, {"penalty_score": 0.0, "has_critical_override": False,
                                              "critical_overrides": []}, {})
        wri = fusion["water_risk_index"]
        sev = fusion["severity"]
        ok = sev in bands
        if "max_fui" in extra:
            ok = ok and cv["forel_ule_index"] <= extra["max_fui"]
        status = "PASS" if ok else "FAIL"
        failures += 0 if ok else 1
        print(f"{status} {name:26s} WRI={wri:6.2f} sev={sev:9s} FUI={cv['forel_ule_index']:2d} "
              f"sewage={cv.get('sewage_effluent_risk')}({cv.get('sewage_score')}) "
              f"algae={cv.get('algal_bloom_risk')} foam={cv.get('foam_coverage_pct')}% "
              f"visualML={vm['predicted_class'] if vm else 'n/a'}"
              f"({vm['confidence'] if vm else '-'}, risk {vm['visual_ml_risk'] if vm else '-'}) "
              f"[{time.perf_counter() - t0:.2f}s]")
    print(f"\nOffline kit test: {len(CASES) - failures}/{len(CASES)} in expected band")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

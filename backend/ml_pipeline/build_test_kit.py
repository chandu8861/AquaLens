"""Build the 6-image offline test kit (spec names) from real downloaded
photos + backend samples, converting to JPEG. Idempotent.

Run from backend/:  python -m ml_pipeline.build_test_kit  (or direct path)
"""
import shutil
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE.parent
KIT = BACKEND_DIR.parent / "aqualens_test_samples" / "images"
RAW = HERE / "data" / "vision_raw"
SAMPLES = BACKEND_DIR / "app" / "static" / "samples"

# spec name -> (source path, note)
PICKS = {
    "01_clear_tap.jpg": (SAMPLES / "clear_tap.png", "clear tap water photograph"),
    "02_clear_river_rocks.jpg": (RAW / "clear_water" / "clear_water_08.jpg", "crystal clear stream over rocks"),
    "03_algal_bloom.jpg": (SAMPLES / "algal_lake.png", "dense algal bloom lake surface"),
    "04_black_sewage_pipe.jpg": (RAW / "black_sewage_effluent" / "black_sewage_effluent_11.jpg", "polluted dark river (Bagmati)"),
    "05_muddy_turbid_river.jpg": (SAMPLES / "turbid_river.png", "flood muddy sediment river"),
    "06_foam_detergent_water.jpg": (RAW / "foam_oil_debris" / "foam_oil_debris_02.jpg", "sea foam bubbles on water"),
}


def main():
    KIT.mkdir(parents=True, exist_ok=True)
    for name, (src, note) in PICKS.items():
        dest = KIT / name
        if not src.exists():
            # fall back to any same-class raw image
            cands = sorted(src.parent.glob("*.jpg")) + sorted(src.parent.glob("*.png"))
            if not cands:
                print(f"MISSING source for {name}: {src}")
                continue
            src = cands[0]
        img = cv2.imread(str(src))
        if img is None:
            print(f"UNREADABLE {src}")
            continue
        ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if ok:
            dest.write_bytes(enc.tobytes())
            print(f"{name}  <- {src.name}  ({note}, {dest.stat().st_size // 1024} KB)")
    print("Test kit ready in", KIT)


if __name__ == "__main__":
    main()

"""Vision dataset builder: download 24-36 diverse real public-domain water
photos (Wikimedia Commons) across 6 classes into data/vision_raw/, then
generate a >=1,200-sample physics-augmented corpus in data/vision_augmented/
with a manifest recording the SOURCE GROUP of every sample so downstream
splits can be made strictly by source image (no leakage).

Run: python build_vision_dataset.py [--target 1200] [--force]
"""

import argparse
import io
import json
import re
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
RAW_DIR = HERE / "data" / "vision_raw"
AUG_DIR = HERE / "data" / "vision_augmented"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "AquaLensVisionDatasetBuilder/1.0 (research; contact local)"}

CLASSES = ["clear_water", "mild_turbidity", "heavy_mud_sediment",
           "algal_bloom_scum", "black_sewage_effluent", "foam_oil_debris"]

QUERIES = {
    "clear_water": ["crystal clear water stream", "clear mountain stream water", "clear blue water lake surface", "clear water creek rocks photograph"],
    "mild_turbidity": ["murky brown river water", "cloudy water stream", "silty river water surface", "brownish river water"],
    "heavy_mud_sediment": ["muddy flood sediment river", "sediment laden flood water", "muddy river flood", "thick muddy water"],
    "algal_bloom_scum": ["algae pond surface green", "duckweed pond surface photograph", "green algae water surface", "algal scum pond"],
    "black_sewage_effluent": ["dark polluted river water", "sewage outflow pipe water", "industrial effluent discharge river", "black water drain pollution"],
    "foam_oil_debris": ["sea foam waves water surface", "soapy foam river water", "oil spill water surface photograph", "plastic bottles river pollution water"],
}

TARGET_PER_CLASS = 6
# Reject satellite/diagram/non-photo results: they poison ground-photo classes.
REJECT_SUBSTRINGS = ("modis", "copernicus", "esa", "pfas", "nesdis", "satellite", "chart", "pochard", "exoplanet", "baikal")


def _rejected(title: str) -> bool:
    t = title.lower()
    return any(r in t for r in REJECT_SUBSTRINGS)


def _http_get(url: str, params: dict | None = None, timeout: int = 60) -> bytes:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _commons_search(query: str, limit: int = 12) -> list[str]:
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6,
        "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|size|mime", "iiurlwidth": 1024,
    }
    data = json.loads(_http_get(COMMONS_API, params=params, timeout=30).decode("utf-8", errors="replace"))
    pages = (data.get("query") or {}).get("pages") or {}
    titles = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = info.get("mime", "")
        if mime not in ("image/jpeg", "image/png"):
            continue
        if (info.get("width") or 0) < 400 or (info.get("height") or 0) < 300:
            continue
        titles.append(page.get("title", ""))
    return titles


def _download(title: str, dest: Path) -> bool:
    url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + title.replace("File:", "").replace(" ", "_")
    try:
        content = _http_get(url, params={"width": 1024}, timeout=60)
        if len(content) < 30_000:
            return False
        img = Image.open(io.BytesIO(content))
        img.load()
        if min(img.size) < 300:
            return False
        img.convert("RGB").save(dest, "JPEG", quality=88)
        return True
    except Exception:
        return False


def download_raw(force: bool = False) -> dict:
    manifest = {}
    prior = {}
    prior_path = RAW_DIR / "manifest.json"
    if prior_path.exists() and not force:
        try:
            prior = json.loads(prior_path.read_text(encoding="utf-8"))
        except Exception:
            prior = {}
    for cls in CLASSES:
        cdir = RAW_DIR / cls
        items = []
        if cdir.exists() and not force:
            for item in prior.get(cls, []):
                if _rejected(item.get("source_title", "")):
                    bad = cdir / item["file"]
                    if bad.exists():
                        bad.unlink()
                        print(f"[{cls}] rejected non-photo source: {item['source_title']}")
                    continue
                if (cdir / item["file"]).exists():
                    items.append(item)
            have = {p.stem for p in cdir.glob("*.jpg")}
            items = [it for it in items if Path(it["file"]).stem in have]
        cdir.mkdir(parents=True, exist_ok=True)
        seen = len(items)
        for query in QUERIES[cls]:
            if len(items) >= TARGET_PER_CLASS:
                break
            try:
                titles = _commons_search(query)
            except Exception as exc:
                print(f"[{cls}] search failed '{query}': {exc}")
                continue
            for title in titles:
                if len(items) >= TARGET_PER_CLASS:
                    break
                if _rejected(title):
                    continue
                seen += 1
                dest = cdir / f"{cls}_{seen:02d}.jpg"
                if dest.exists():
                    continue
                if _download(title, dest):
                    items.append({"file": dest.name, "source_title": title})
                    print(f"[{cls}] got {title}")
        manifest[cls] = items
        print(f"[{cls}] {len(items)} raw images")
    (RAW_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _augment(img_bgr: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    h, w = img_bgr.shape[:2]
    # random crop 62-100% of area
    frac = rng.uniform(0.62, 1.0)
    cw, ch = max(64, int(w * frac)), max(64, int(h * frac))
    x0 = int(rng.integers(0, max(1, w - cw + 1)))
    y0 = int(rng.integers(0, max(1, h - ch + 1)))
    out = img_bgr[y0:y0 + ch, x0:x0 + cw]
    if rng.random() < 0.5:
        out = cv2.flip(out, 1)
    out = cv2.resize(out, (w, h)).astype(np.float32)
    # exposure + gamma
    gain = rng.uniform(0.62, 1.38)
    gamma = rng.uniform(0.72, 1.38)
    out = np.clip(out * gain, 0, 255) / 255.0
    out = np.power(out, gamma) * 255.0
    # white-balance per-channel gains + color cast
    wb = rng.uniform(0.84, 1.18, size=(1, 1, 3)).astype(np.float32)
    cast = rng.uniform(-14, 14, size=(1, 1, 3)).astype(np.float32)
    out = out * wb + cast
    # turbidity haze: blend toward a gray/brown/green haze color
    if rng.random() < 0.55:
        haze_color = np.array(rng.choice([
            [150, 150, 150], [165, 150, 120], [130, 150, 110], [170, 160, 140],
        ]), dtype=np.float32).reshape(1, 1, 3)
        alpha = rng.uniform(0.0, 0.32)
        out = out * (1 - alpha) + haze_color * alpha
    # reflection gradient brightening the top band
    if rng.random() < 0.4:
        grad = np.linspace(rng.uniform(0.0, 42.0), 0.0, h, dtype=np.float32).reshape(h, 1, 1)
        out = out + grad
    out = np.clip(out, 0, 255).astype(np.uint8)
    # blur / noise
    k = int(rng.choice([0, 0, 3, 5]))
    if k:
        out = cv2.GaussianBlur(out, (k, k), 0)
    sigma = float(rng.choice([0, 0, 4, 9]))
    if sigma > 0:
        noise = rng.normal(0, sigma, out.shape).astype(np.float32)
        out = np.clip(out.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    return out


def build_augmented(raw_manifest: dict, target: int = 1200, force: bool = False) -> dict:
    sources: list[tuple[str, Path]] = []
    for cls in CLASSES:
        for item in raw_manifest.get(cls, []):
            sources.append((cls, RAW_DIR / cls / item["file"]))
    aug_manifest_path = AUG_DIR / "manifest.json"
    if aug_manifest_path.exists() and not force:
        existing = json.loads(aug_manifest_path.read_text(encoding="utf-8"))
        existing_groups = {s["group"] for s in existing.get("samples", [])}
        current_groups = {p.stem for _c, p in sources}
        if existing.get("n_samples", 0) >= target and existing_groups == current_groups:
            print(f"Augmented corpus exists ({existing['n_samples']} samples); skipping.")
            return existing
    if AUG_DIR.exists():
        shutil.rmtree(AUG_DIR)
    AUG_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    if not sources:
        raise RuntimeError("No raw vision images found — run download first.")
    per_source = max(1, int(np.ceil(target / len(sources))))
    samples = []
    for cls, path in sources:
        img = cv2.imread(str(path))
        if img is None:
            continue
        cdir = AUG_DIR / cls
        cdir.mkdir(parents=True, exist_ok=True)
        # keep the original as sample 0 of its group
        ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if ok:
            name = f"{path.stem}__orig.jpg"
            (cdir / name).write_bytes(enc.tobytes())
            samples.append({"file": f"{cls}/{name}", "class": cls, "group": path.stem})
        for i in range(per_source):
            aug = _augment(img, rng)
            name = f"{path.stem}__aug{i:02d}.jpg"
            ok, enc = cv2.imencode(".jpg", aug, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(58, 92))])
            if ok:
                (cdir / name).write_bytes(enc.tobytes())
                samples.append({"file": f"{cls}/{name}", "class": cls, "group": path.stem})
    manifest = {
        "n_samples": len(samples),
        "n_sources": len(sources),
        "classes": CLASSES,
        "samples": samples,
        "split_policy": "GroupShuffleSplit by source image (group field); never split a source across train/val.",
    }
    aug_manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Augmented corpus: {len(samples)} samples from {len(sources)} sources")
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=1200)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    raw = download_raw(force=args.force)
    total = sum(len(v) for v in raw.values())
    print(f"Raw corpus: {total} images across {len(CLASSES)} classes")
    if total < 24:
        print("WARNING: fewer than 24 raw images downloaded; check Commons queries/connectivity.")
    manifest = build_augmented(raw, target=args.target, force=args.force)
    print(f"Done. Augmented samples: {manifest['n_samples']} (target {args.target})")


if __name__ == "__main__":
    main()

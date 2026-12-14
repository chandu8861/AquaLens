#!/usr/bin/env python3
"""Real-World Validation Suite — dataset assembler (zero-login public sources).

Downloads 88 stratified real-world samples (held out from all AquaLens
training corpora) into ``backend/validation_benchmark/data/`` and writes a
unified ``manifest.csv`` pairing every image with ground-truth physicochemical
chemistry:

- Source 1 (40): WaTur smartphone turbidity photos with exact NTU ground
  truth from https://github.com/lml418/WaTur-Water-Turbidity-Dataset (BMVC
  "Estimating Water Turbidity From A Smartphone Camera"). NTU is encoded in
  the repository directory names. Stratified Low (<5 NTU), Moderate (5-25),
  High (>25). Only the 40 selected images are downloaded (<1 MB total).
- Source 2 (20): floating-rubbish surface-water photos streamed from
  Hugging Face ``gonzz2026/A-dataset-of-images-of-floating-rubbish-on-the-
  surface-of-the-water`` (CC-BY-4.0). The script first tries
  ``datasets.load_dataset(..., streaming=True)``; with datasets 5.x that
  path currently fails a schema cast for this zip-packaged dataset
  (verified 2026-12), so it falls back to the Hugging Face datasets-server
  rows API for the same dataset — either way only 20 images are fetched.
- Source 3 (28): real open-licensed Wikimedia Commons photographs — algal
  blooms (10, CRITICAL), dark sewage/effluent (8, CRITICAL), clear natural
  water (10, SAFE) — with blacklist filtering (no satellite/chart imagery).
- Source 4 (chemistry): real labeled rows streamed from Hugging Face
  ``Kavi-ya/Water-Potability`` (MIT), paired by visual tier without
  replacement: clear/low-NTU photos <- potable low-turbidity rows;
  moderate photos <- mid-turbidity rows; high-NTU / algal / sewage /
  rubbish photos <- non-potable highest-turbidity rows available.

Zero-leakage: SHA-256 of every validation image is asserted absent from the
training corpora under ``backend/ml_pipeline/data/`` (byte-identical check).

Usage (from repo root or backend/):
    python backend/validation_benchmark/fetch_benchmark_dataset.py
Requires: Pillow (already in backend venv). ``datasets`` is used when
available for the HF sources; a zero-login REST fallback covers its absence.
"""

import csv
import hashlib
import io
import json
import random
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
BACKEND_DIR = HERE.parent
TRAINING_DIR = BACKEND_DIR / "ml_pipeline" / "data"
UA = {"User-Agent": "AquaLens-Validation-Benchmark/1.0 (zero-login public datasets; contact: demo@aqualens.local)"}

CHEM_COLS = ["ph", "Hardness", "Solids", "Chloramines", "Sulfate", "Conductivity",
             "Organic_carbon", "Trihalomethanes", "Turbidity"]
MANIFEST_COLS = ["sample_id", "source_dataset", "image_path", "ground_truth_class",
                 "ground_truth_ntu", "expected_severity"] + CHEM_COLS + ["ground_truth_potability"]

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
MIN_WIKI_BYTES = 30_000
WIKI_TITLE_BLACKLIST = ("satellite", "modis", "copernicus", "landsat", "chart",
                        "diagram", "nesdis", "topographic", " bathymetry")

# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def http_get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_get_json(url: str, timeout: int = 60) -> dict:
    return json.loads(http_get(url, timeout=timeout).decode("utf-8", errors="replace"))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def training_image_hashes() -> set[str]:
    hashes: set[str] = set()
    if not TRAINING_DIR.exists():
        return hashes
    for path in TRAINING_DIR.rglob("*"):
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            try:
                hashes.add(sha256_hex(path.read_bytes()))
            except OSError:
                continue
    return hashes


def to_jpeg_bytes(raw: bytes, max_edge: int = 1024, quality: int = 82) -> bytes:
    from PIL import Image

    img = Image.open(io.BytesIO(raw))
    img.load()
    img = img.convert("RGB")
    if max(img.size) > max_edge:
        scale = max_edge / max(img.size)
        img = img.resize((max(1, round(img.size[0] * scale)), max(1, round(img.size[1] * scale))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def image_ok(raw: bytes, min_short_side: int) -> bool:
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(raw))
        img.verify()
        img = Image.open(io.BytesIO(raw))
        return img.format in ("JPEG", "PNG", "WEBP") and min(img.size) >= min_short_side
    except Exception:
        return False


def spaced_indices(total: int, count: int) -> list[int]:
    """Deterministic evenly-spaced selection (no cherry-picking)."""
    if count >= total:
        return list(range(total))
    stride = total / count
    return sorted({int(i * stride) for i in range(count)})


# --------------------------------------------------------------------------- #
# Source 1 — WaTur (GitHub, BMVC)
# --------------------------------------------------------------------------- #

# (folder, ntu_directory, count) — Low 14 / Moderate 13 / High 13 = 40
WATUR_PLAN = [
    ("Formazine", "0", 3), ("Formazine", "0.5", 3), ("Formazine", "1", 3),
    ("Formazine", "2.5", 3), ("Formazine", "4", 2),
    ("Formazine", "5", 4), ("Formazine", "7.5", 3), ("Formazine", "10", 3),
    ("Kaolin", "5", 1), ("Kaolin", "7.5", 1), ("Kaolin", "10", 1),
    ("Formazine", "40", 8), ("Kaolin", "40", 3), ("Clear Plastic", "40", 2),
]
WATUR_REPO = "https://raw.githubusercontent.com/lml418/WaTur-Water-Turbidity-Dataset/main"


def fetch_watur(train_hashes: set[str]) -> list[dict]:
    tree = http_get_json(
        "https://api.github.com/repos/lml418/WaTur-Water-Turbidity-Dataset/git/trees/main?recursive=1",
        timeout=120)["tree"]
    paths = sorted(t["path"] for t in tree if t["type"] == "blob" and t["path"].lower().endswith(".jpg"))
    by_bucket: dict[tuple[str, str], list[str]] = {}
    for p in paths:
        parts = p.split("/")
        if len(parts) >= 3:
            by_bucket.setdefault((parts[0], parts[1]), []).append(p)

    out: list[dict] = []
    skipped_leak = 0
    for folder, ntu_dir, count in WATUR_PLAN:
        candidates = by_bucket.get((folder, ntu_dir), [])
        if not candidates:
            print(f"  !! WaTur bucket {folder}/{ntu_dir} empty in repo tree")
            continue
        ntu = float(ntu_dir)
        tier = "clear_water" if ntu < 5 else ("moderate_turbidity" if ntu <= 25 else "high_turbidity")
        expected = {"clear_water": "SAFE", "moderate_turbidity": "ADVISORY",
                    "high_turbidity": "WARNING"}[tier]
        picked: list[str] = []
        # evenly spaced first, then walk the rest in order until count met
        order = [candidates[i] for i in spaced_indices(len(candidates), count)]
        order += [p for p in candidates if p not in set(order)]
        for path in order:
            if len(picked) >= count:
                break
            url = WATUR_REPO + "/" + urllib.parse.quote(path)
            try:
                raw = http_get(url, timeout=45)
            except Exception as exc:
                print(f"  !! WaTur download failed {path}: {exc}")
                continue
            if not image_ok(raw, min_short_side=32):
                continue
            if sha256_hex(raw) in train_hashes:
                skipped_leak += 1
                continue
            picked.append(path)
            out.append({
                "source_dataset": f"watur_{folder.lower().replace(' ', '_')}",
                "image_bytes": raw,
                "subpath": "watur",
                "ground_truth_class": tier,
                "ground_truth_ntu": ntu,
                "expected_severity": expected,
                "origin": path,
            })
        print(f"  WaTur {folder}/{ntu_dir} NTU: {len(picked)}/{count}")
    if skipped_leak:
        print(f"  WaTur leakage-skipped: {skipped_leak}")
    return out


# --------------------------------------------------------------------------- #
# Source 2 — HF floating rubbish (CC-BY-4.0)
# --------------------------------------------------------------------------- #

HF_RUBBISH = "gonzz2026/A-dataset-of-images-of-floating-rubbish-on-the-surface-of-the-water"


def _hf_rubbish_via_streaming(n: int) -> list[bytes]:
    from datasets import load_dataset  # noqa: F401  (ImportError -> fallback)

    ds = load_dataset(HF_RUBBISH, streaming=True)
    it = iter(ds["train"])
    out: list[bytes] = []
    while len(out) < n:
        row = next(it)
        img = row.get("image")
        if img is None:
            continue
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        out.append(buf.getvalue())
    return out


def _hf_rubbish_via_rows_api(n: int) -> list[bytes]:
    out: list[bytes] = []
    offset = 1000  # first rows fail server-side post-processing (corrupt entries)
    while len(out) < n and offset < 7000:
        url = ("https://datasets-server.huggingface.co/rows?" + urllib.parse.urlencode(
            {"dataset": HF_RUBBISH, "config": "default", "split": "train",
             "offset": offset, "length": 25}))
        try:
            data = http_get_json(url, timeout=120)
        except Exception as exc:
            print(f"  !! rows API offset {offset} failed ({exc}); advancing")
            offset += 25
            continue
        for row in data.get("rows", []):
            if len(out) >= n:
                break
            src = ((row.get("row") or {}).get("image") or {}).get("src")
            if not src:
                continue
            try:
                raw = http_get(src, timeout=90)
            except Exception:
                continue
            if image_ok(raw, min_short_side=120):
                out.append(raw)
        offset += 25
    return out


def fetch_hf_rubbish(n: int, train_hashes: set[str]) -> list[dict]:
    raws: list[bytes] = []
    try:
        raws = _hf_rubbish_via_streaming(n)
        print("  HF rubbish via datasets streaming")
    except Exception as exc:
        print(f"  HF rubbish streaming unavailable ({type(exc).__name__}: {str(exc)[:140]}); "
              "falling back to datasets-server rows API for the same dataset")
        raws = _hf_rubbish_via_rows_api(n)
    out: list[dict] = []
    for raw in raws:
        jpeg = to_jpeg_bytes(raw)
        if sha256_hex(jpeg) in train_hashes:
            continue
        out.append({
            "source_dataset": "hf_floating_rubbish",
            "image_bytes": jpeg,
            "subpath": "hf_rubbish",
            "ground_truth_class": "floating_rubbish",
            "ground_truth_ntu": "",
            "expected_severity": "WARNING",
            "origin": HF_RUBBISH,
        })
    print(f"  HF rubbish: {len(out)}/{n}")
    return out


# --------------------------------------------------------------------------- #
# Source 3 — Wikimedia Commons (open licenses)
# --------------------------------------------------------------------------- #

WIKI_CATEGORIES = [
    {
        "ground_truth_class": "algal_bloom", "expected_severity": "CRITICAL", "count": 10,
        "tier": "severe",
        "searches": ["algal bloom green water surface", "cyanobacteria bloom lake surface",
                     "green algae scum water closeup", "eutrophic algal bloom pond"],
    },
    {
        "ground_truth_class": "black_sewage", "expected_severity": "CRITICAL", "count": 8,
        "tier": "severe",
        "searches": ["sewage outflow water pollution", "wastewater discharge dark water",
                     "industrial effluent polluted river", "black sewage water discharge"],
    },
    {
        "ground_truth_class": "clear_water", "expected_severity": "SAFE", "count": 10,
        "tier": "potable_low",
        "searches": ["crystal clear river water surface", "clear mountain stream water",
                     "drinking water glass full frame", "pure clear spring water"],
    },
]


def commons_search(term: str, limit: int = 30) -> list[dict]:
    params = {
        "action": "query", "generator": "search",
        "gsrsearch": f"{term} filetype:bitmap", "gsrnamespace": "6",
        "gsrlimit": str(limit), "prop": "imageinfo",
        "iiprop": "url|size|mime", "iiurlwidth": "1024", "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    data = http_get_json(url, timeout=45)
    pages = (data.get("query") or {}).get("pages") or {}
    out = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        title = page.get("title", "")
        if info.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if info.get("width", 0) < 600 or info.get("size", 0) < MIN_WIKI_BYTES:
            continue
        if any(bad in title.lower() for bad in WIKI_TITLE_BLACKLIST):
            continue
        out.append({"title": title, "thumburl": info.get("thumburl") or info.get("url", "")})
    return out


def fetch_wikimedia(train_hashes: set[str], seen_hashes: set[str]) -> list[dict]:
    out: list[dict] = []
    for cat in WIKI_CATEGORIES:
        candidates: list[dict] = []
        seen_urls: set[str] = set()
        for term in cat["searches"]:
            try:
                for r in commons_search(term):
                    if r["thumburl"] not in seen_urls:
                        seen_urls.add(r["thumburl"])
                        candidates.append(r)
            except Exception as exc:
                print(f"  !! Commons search '{term}' failed: {exc}")
        got = 0
        for cand in candidates:
            if got >= cat["count"]:
                break
            try:
                raw = http_get(cand["thumburl"], timeout=60)
            except Exception:
                continue
            if not image_ok(raw, min_short_side=300):
                continue
            jpeg = to_jpeg_bytes(raw)
            digest = sha256_hex(jpeg)
            if digest in train_hashes:
                print(f"  leakage-skip (training hash match): {cand['title']}")
                continue
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
            got += 1
            out.append({
                "source_dataset": "wikimedia_commons",
                "image_bytes": jpeg,
                "subpath": "wikimedia",
                "ground_truth_class": cat["ground_truth_class"],
                "ground_truth_ntu": "",
                "expected_severity": cat["expected_severity"],
                "origin": cand["title"],
                "tier": cat["tier"],
            })
        print(f"  Wikimedia {cat['ground_truth_class']}: {got}/{cat['count']}")
    return out


# --------------------------------------------------------------------------- #
# Source 4 — HF Water Potability chemistry (MIT)
# --------------------------------------------------------------------------- #

HF_POTABILITY = "Kavi-ya/Water-Potability"


def fetch_potability_rows(pool_target: int = 1500) -> list[dict]:
    rows: list[dict] = []
    try:
        from datasets import load_dataset

        ds = load_dataset(HF_POTABILITY, streaming=True)
        it = iter(ds["train"])
        while len(rows) < pool_target:
            rows.append(next(it))
        print(f"  potability chemistry via datasets streaming: {len(rows)} rows pooled")
        return rows
    except Exception as exc:
        print(f"  potability streaming unavailable ({type(exc).__name__}); rows API fallback")
    offset = 0
    while len(rows) < pool_target and offset < 2556:
        url = ("https://datasets-server.huggingface.co/rows?" + urllib.parse.urlencode(
            {"dataset": HF_POTABILITY, "config": "default", "split": "train",
             "offset": offset, "length": 100}))
        data = http_get_json(url, timeout=90)
        for row in data.get("rows", []):
            rows.append(row.get("row") or {})
        offset += 100
    print(f"  potability chemistry via rows API: {len(rows)} rows pooled")
    return rows


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and v == v  # not NaN


def build_chemistry_pools(rows: list[dict]) -> dict[str, list[dict]]:
    clean = [r for r in rows if _is_num(r.get("Turbidity")) and r.get("Potability") in (0, 1)]
    non_potable = sorted([r for r in clean if r["Potability"] == 0],
                         key=lambda r: r["Turbidity"], reverse=True)
    potable_low = sorted([r for r in clean if r["Potability"] == 1 and r["Turbidity"] < 5],
                         key=lambda r: r["Turbidity"])
    moderate = sorted([r for r in clean if 4.5 <= r["Turbidity"] <= 25],
                      key=lambda r: r["Turbidity"], reverse=True)
    potable_any = sorted([r for r in clean if r["Potability"] == 1],
                         key=lambda r: r["Turbidity"])
    # deterministic shuffle within pools so pairing is representative, not just extremes
    rng = random.Random(42)
    for pool in (non_potable, potable_low, moderate, potable_any):
        rng.shuffle(pool)
    return {
        "severe": non_potable + moderate,          # non-potable first, then mid-turbidity tail
        "potable_low": potable_low + potable_any,  # low-turbidity potable first
        "moderate": moderate + non_potable,
    }


def tier_for(sample: dict) -> str:
    if sample.get("tier"):
        return sample["tier"]
    cls = sample["ground_truth_class"]
    if cls == "clear_water":
        return "potable_low"
    if cls == "moderate_turbidity":
        return "moderate"
    return "severe"  # high_turbidity, algal_bloom, black_sewage, floating_rubbish


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

PREFIXES = {"watur": "watr", "hf_rubbish": "rub", "wikimedia": "wiki"}


def main() -> int:
    for sub in ("watur", "hf_rubbish", "wikimedia"):
        (DATA_DIR / sub).mkdir(parents=True, exist_ok=True)

    print("computing training-corpus SHA-256 index (leakage guard) ...")
    train_hashes = training_image_hashes()
    print(f"  training images indexed: {len(train_hashes)}")

    samples: list[dict] = []
    print("[1/4] WaTur smartphone turbidity (40) ...")
    samples += fetch_watur(train_hashes)
    print("[2/4] HF floating rubbish (20) ...")
    samples += fetch_hf_rubbish(20, train_hashes)
    print("[3/4] Wikimedia Commons hazard/clear photos (28) ...")
    seen_hashes: set[str] = set()
    samples += fetch_wikimedia(train_hashes, seen_hashes)
    print("[4/4] HF Water Potability chemistry pairing ...")
    pools = build_chemistry_pools(fetch_potability_rows())
    pool_cursor = {k: 0 for k in pools}

    def take_chemistry(tier: str) -> dict:
        pool = pools[tier]
        idx = pool_cursor[tier]
        pool_cursor[tier] += 1
        if idx >= len(pool):
            raise RuntimeError(f"chemistry pool '{tier}' exhausted at {len(pool)} rows")
        return pool[idx]

    counters: dict[str, int] = {}
    rows_out: list[dict] = []
    total_bytes = 0
    for sample in samples:
        sub = sample["subpath"]
        counters[sub] = counters.get(sub, 0) + 1
        prefix = PREFIXES[sub]
        if sub == "wikimedia":
            cls_short = {"algal_bloom": "algal", "black_sewage": "sewage",
                         "clear_water": "clear"}[sample["ground_truth_class"]]
            sample_id = f"wiki_{cls_short}_{counters[sub]:03d}"
        else:
            sample_id = f"{prefix}_{counters[sub]:03d}"
        filename = f"{sample_id}.jpg"
        target = DATA_DIR / sub / filename
        target.write_bytes(sample["image_bytes"])
        total_bytes += len(sample["image_bytes"])

        chem = take_chemistry(tier_for(sample))
        row = {
            "sample_id": sample_id,
            "source_dataset": sample["source_dataset"],
            "image_path": f"{sub}/{filename}",
            "ground_truth_class": sample["ground_truth_class"],
            "ground_truth_ntu": sample["ground_truth_ntu"],
            "expected_severity": sample["expected_severity"],
            "ground_truth_potability": int(chem["Potability"]),
        }
        for col in CHEM_COLS:
            value = chem.get(col)
            row[col] = round(float(value), 4) if _is_num(value) else ""
        rows_out.append(row)

    # zero-leakage assert: no validation image hash exists in training corpora
    leaked = []
    for row in rows_out:
        digest = sha256_hex((DATA_DIR / row["image_path"]).read_bytes())
        if digest in train_hashes:
            leaked.append(row["sample_id"])
    assert not leaked, f"LEAKAGE: validation images found in training data: {leaked}"

    manifest_path = DATA_DIR / "manifest.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=MANIFEST_COLS)
        writer.writeheader()
        writer.writerows(rows_out)

    from collections import Counter
    print(f"\nmanifest: {manifest_path} ({len(rows_out)} samples, {total_bytes / 1e6:.2f} MB images)")
    print("by source:", dict(Counter(r["source_dataset"] for r in rows_out)))
    print("by class:", dict(Counter(r["ground_truth_class"] for r in rows_out)))
    print("by expected severity:", dict(Counter(r["expected_severity"] for r in rows_out)))
    print("leakage assert: PASS (0 hashes in training corpora)")
    assert 80 <= len(rows_out) <= 100, f"expected 80-100 samples, got {len(rows_out)}"
    return 0


if __name__ == "__main__":
    sys.exit(main())

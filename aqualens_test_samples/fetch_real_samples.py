#!/usr/bin/env python3
"""Download 4 real, open-licensed water photographs for AquaLens testing.

Sources: Wikimedia Commons (free licenses) via the Commons API search, with
Special:FilePath direct-name fallbacks. Every download is validated with Pillow
(must open, be JPEG/PNG, > 30 KB, at least 500 px on the short side) before it is
accepted. Photos 01-03 are also synced (PNG-converted, max 1280 px wide) into
backend/app/static/samples/ so the Scanner "Reference Water Samples" cards show
real photography.

Usage:
    python fetch_real_samples.py [--no-sync]
"""

import io
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
IMAGES_DIR = HERE / "images"
BACKEND_SAMPLES = HERE.parent / "backend" / "app" / "static" / "samples"
HEADERS = {"User-Agent": "AquaLensSampleKit/1.0 (local test kit; contact: demo@aqualens.local)"}
MIN_BYTES = 30_000
MIN_DIMENSION = 500

CATEGORIES = [
    {
        "file": "01_clear_drinking_water.jpg",
        "pin": "Crystal clear water.jpg",
        "searches": ["glass of water white background", "clear drinking water glass full frame", "pouring clear water into glass closeup"],
        "fallback_names": ["A glass of water.jpg", "Glass of water.jpg", "Glass of drinking water.jpg"],
        "sync_name": "clear_tap.png",
    },
    {
        "file": "02_algal_bloom_lake.jpg",
        "pin": "Lily-Covered Pond.jpg",
        "searches": ["green algae water surface closeup", "algal bloom green scum surface", "eutrophic green lake water surface"],
        "fallback_names": ["Algal bloom.jpg", "Cyanobacteria bloom.jpg", "Green algae lake.jpg"],
        "sync_name": "algal_lake.png",
    },
    {
        "file": "03_turbid_muddy_river.jpg",
        "pin": "2010 Flooding in Rockhampton Queensland.jpg",
        "searches": ["brown muddy river water surface", "turbid sediment laden river closeup", "muddy flood water brown"],
        "fallback_names": ["Muddy river.jpg", "Turbid water.jpg", "Yellow River.jpg"],
        "sync_name": "turbid_river.png",
    },
    {
        "file": "04_water_test_strip.jpg",
        "pin": "2022 container of 6 in 1 water testing strips by Tetra GmbH Germany.jpg",
        "searches": ["water test strip ph", "test strip dipped in water", "pH test strips"],
        "fallback_names": ["Test strip.jpg", "PH test strip.jpg", "Test strips.jpg"],
        "sync_name": None,
    },
]


def http_get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def commons_search(term: str, limit: int = 20) -> list[dict]:
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"{term} filetype:bitmap",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1600",
        "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    data = json.loads(http_get(url, timeout=45).decode("utf-8", errors="replace"))
    pages = (data.get("query") or {}).get("pages") or {}
    out = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        if info.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if info.get("width", 0) < 800 or info.get("size", 0) < MIN_BYTES:
            continue
        license_name = ""
        try:
            license_name = (info.get("extmetadata") or {}).get("LicenseShortName", {}).get("value", "")
        except Exception:
            license_name = ""
        out.append({
            "title": page.get("title", ""),
            "thumburl": info.get("thumburl") or info.get("url", ""),
            "pageurl": info.get("descriptionurl", ""),
            "license": license_name,
        })
    return out


def validate(data: bytes) -> tuple[bool, str]:
    if len(data) < MIN_BYTES:
        return False, f"only {len(data)} bytes (< {MIN_BYTES})"
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
        img = Image.open(io.BytesIO(data))
    except Exception as exc:
        return False, f"not a valid image ({exc})"
    if img.format not in ("JPEG", "PNG"):
        return False, f"unexpected format {img.format}"
    if min(img.size) < MIN_DIMENSION:
        return False, f"too small {img.size}"
    return True, f"{img.format} {img.size[0]}x{img.size[1]} {len(data) // 1024} KB"


def try_candidates(candidates: list[tuple[str, str]]) -> tuple[bytes, str, str, str] | None:
    """candidates: (url, title). Returns (bytes, source_url, title, detail)."""
    for url, title in candidates:
        try:
            data = http_get(url)
        except Exception as exc:
            print(f"    download failed {url[:90]}... ({exc})")
            continue
        ok, detail = validate(data)
        print(f"    {'OK  ' if ok else 'skip'} {detail}  {title}")
        if ok:
            return data, url, title, detail
    return None


def fetch_category(cat: dict) -> tuple[bytes, str, str] | None:
    candidates: list[tuple[str, str]] = []
    seen: set[str] = set()
    if cat.get("pin"):
        pin_url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(cat["pin"]) + "?width=1600"
        candidates.append((pin_url, f"File:{cat['pin']}"))
        seen.add(pin_url)
    for term in cat["searches"]:
        try:
            results = commons_search(term)
        except Exception as exc:
            print(f"  search '{term}' failed: {exc}")
            continue
        for r in results:
            if r["thumburl"] in seen:
                continue
            seen.add(r["thumburl"])
            candidates.append((r["thumburl"], r["title"]))
        if candidates:
            break
    for name in cat["fallback_names"]:
        url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(name) + "?width=1600"
        candidates.append((url, f"File:{name}"))
    found = try_candidates(candidates)
    if not found:
        return None
    data, url, title, _detail = found
    return data, url, title


def sync_to_backend(jpg_bytes: bytes, sync_name: str) -> None:
    BACKEND_SAMPLES.mkdir(parents=True, exist_ok=True)
    img = Image.open(io.BytesIO(jpg_bytes)).convert("RGB")
    if img.width > 1280:
        img = img.resize((1280, round(img.height * 1280 / img.width)), Image.LANCZOS)
    target = BACKEND_SAMPLES / sync_name
    img.save(target, format="PNG")
    print(f"  synced -> {target} ({target.stat().st_size // 1024} KB PNG)")


def main() -> int:
    sync = "--no-sync" not in sys.argv
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    sources: list[str] = []
    failures: list[str] = []
    for cat in CATEGORIES:
        print(f"[{cat['file']}] searching Wikimedia Commons...")
        found = fetch_category(cat)
        if not found:
            failures.append(cat["file"])
            print(f"  FAILED: no valid image found for {cat['file']}")
            continue
        data, url, title = found
        # Always store as JPEG; convert PNG-winning downloads to JPEG.
        img = Image.open(io.BytesIO(data)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        payload = buf.getvalue()
        target = IMAGES_DIR / cat["file"]
        target.write_bytes(payload)
        print(f"  saved {target} ({len(payload) // 1024} KB) from {title}")
        sources.append(f"{cat['file']}\n  source: {url}\n  file page: {title} (Wikimedia Commons, see page for license)")
        if sync and cat["sync_name"]:
            sync_to_backend(payload, cat["sync_name"])
    (HERE / "SOURCES.txt").write_text(
        "Real photographs downloaded from Wikimedia Commons (free licenses).\n"
        "See each file page for the exact license and author attribution.\n\n" + "\n\n".join(sources) + "\n",
        encoding="utf-8",
    )
    if failures:
        print(f"\nFAILURES: {failures}")
        return 1
    print("\nAll 4 real sample photos downloaded and validated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

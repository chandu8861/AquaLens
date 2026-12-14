# AquaLens Local Sample Kit — How To Test

Everything needed to exercise every AquaLens feature locally with **real**
photographs and realistic CSVs. Start the platform first:

```bat
start_aqualens.bat        :: Windows (or: ./start_aqualens.sh on macOS/Linux)
```

Then open <http://localhost:5173>. Demo logins:

| Role       | Email                        | Password        |
|------------|------------------------------|-----------------|
| Citizen    | citizen@aqualens.local       | Citizen@123     |
| Researcher | researcher@aqualens.local    | Research@123    |
| Admin      | admin@aqualens.local         | Admin@123       |

Regenerate this kit any time:

```powershell
python fetch_real_samples.py     # real photos (Wikimedia Commons, free licenses)
python make_csv_datasets.py      # 3 CSV datasets (deterministic, physico-chemically consistent)
```

Photo credits and source URLs are recorded in `SOURCES.txt` (all Wikimedia
Commons, free licenses — see each file page for exact attribution).

---

## Feature-by-Feature Verification Table

### Photographs — `images/`

| File | Screen to test | Steps | Expected output |
|------|----------------|-------|-----------------|
| `01_clear_drinking_water.jpg` | Citizen/Researcher → **Water Scanner** (Step 1) | Upload photo, add clean chemistry (e.g. pH 7.2, Turbidity 0.8, Solids 312), Run Analysis | FUI **1** · Oligotrophic clear blue, low visual turbidity; Compare tab shows near-clean overlay |
| `01_clear_tap.jpg` | Water Scanner (Step 1) | Upload photo, Run Analysis (image-only) | Clear tap water — low FUI, SAFE/ADVISORY optical verdict depending on chemistry supplied |
| `02_algal_bloom_lake.jpg` | Water Scanner (Step 1–3) | Upload photo, add lake chemistry (pH 7.4, Turbidity 6, Nitrate 38), Run Analysis | FUI **12** · Eutrophic green, **HIGH** algal bloom risk, green overlay in CV Anomaly view; severity rises with nitrate |
| `02_clear_river_rocks.jpg` | Water Scanner (Step 1) | Upload photo, Run Analysis (image-only) | Clear rocky stream — low turbidity/algal indices, clean optical verdict |
| `03_algal_bloom.jpg` | Water Scanner (Step 1–3) | Upload photo, Run Analysis | Dense green algal mat — high ExG algal index, CRITICAL visual override expected |
| `03_turbid_muddy_river.jpg` | Water Scanner (Step 1–3) | Upload photo, add river chemistry (pH 7.0, Turbidity 18), Run Analysis | FUI **21** · Humic/turbid brown-yellow, high visual turbidity; WARNING/CRITICAL depending on chemistry |
| `04_black_sewage_pipe.jpg` | Water Scanner (Step 1–3) | Upload photo, Run Analysis (image-only) | Dark sewage effluent — FUI **16**, dark-sewage detector fires, CRITICAL visual override |
| `04_water_test_strip.jpg` | Water Scanner → **Test-Strip Colorimetry Mode** | Upload photo, enable Test Strip mode, Run Analysis | Step 3 shows detected test-strip pads (pH, chlorine, hardness, nitrate) with sampled RGB swatches and per-pad match confidence |
| `05_muddy_turbid_river.jpg` | Water Scanner (Step 1–3) | Upload photo, Run Analysis | Sediment-laden muddy water — high visual turbidity, WARNING/CRITICAL optical verdict |
| `06_foam_detergent_water.jpg` | Water Scanner (Step 1–3) | Upload photo, Run Analysis | Foamy detergent-rich water — foam/debris indicators elevated in CV overlay |

> The six water-condition photos (01–06) are also synced into
> `backend/app/static/samples/`, so the Scanner's built-in **Reference Water
> Samples** cards and the public landing/mission imagery are real photography too.
> Verified with `cv_engine` directly: 01 → FUI 1, 02 → FUI 12 + HIGH algal
> risk, 03 → FUI 21.

### CSV datasets — `csv/` (Researcher → Batch CSV Field Lab)

| File | Screen to test | Steps | Expected output |
|------|----------------|-------|-----------------|
| `bengaluru_watershed_20_sites.csv` | **Batch CSV Lab** | Drag & drop (or click *Load Sample Field Dataset*), switch Regulatory Standard WHO → BIS → EPA → CPCB | 20 sites scored; **Multi-Standard Compliance Comparison** chart shifts (BIS Turbidity 1.0 NTU / Nitrate 45 mg/L pushes more sites non-compliant); sortable table; hard-override chips on Peenya/Bellandur rows; Export Enriched CSV/JSON downloads |
| `partial_missing_citizen_strips.csv` | **Batch CSV Lab** | Upload, inspect Completeness % column | 12 sites with **42–67% blank cells** still score successfully — completeness % drops per site, ML imputation keeps potability/WRI computed, no row is rejected |
| `critical_arsenic_override_test.csv` | **Batch CSV Lab** | Upload under WHO and BIS | "Crystal-Clear Borewell (Arsenic Belt)" row (clear water, **Arsenic 0.045 mg/L, Nitrate 72 mg/L**) is forced **CRITICAL** by the Hard Regulatory Override in both standards; control tap row stays SAFE |

### Built-in demo data (no files needed)

| Screen | What to verify |
|--------|----------------|
| **Public Landing (`/`)** | Animated hero, capability cards, workspace previews (no login needed) |
| **Mission (`/mission`)** | Editorial page with real sample photography and impact statistics |
| **`/verify/<record-id>`** | Open any record's QR/public link logged-out: chain-verified banner, per-check chips, hashes with copy buttons; tamper with a field and it flips to "Integrity Warning" |
| **Spatial Map** | OSM/Esri/OpenTopoMap basemap switcher; dark mode inverts only Street tiles; researcher/admin **Export Filtered Map Data (CSV)** |
| **Model & Calibration Lab** | ROC-AUC/F1/Brier tiles, imputation-resilience curve (0–80%), calibration diagram; **Data Sources & Methodology** modal documents corpus, standards, citations, record origins |
| **Citizen Water Safety Guide** | Personalized alerts from nearby scans, clickable Forel-Ule decoder, treatment guidance |
| **Admin → AI Vault & Router** | Add a key (stored Fernet-encrypted, shown masked only), **Test Connection** returns latency or a human error; one-click presets (Fast & Free / Balanced Vision / Flagship); pill fallback chain editor |
| **Admin → Model Arena** | Pick any stored inspection + 2–3 models (incl. Built-in Regulatory Engine offline) → parallel cards: latency, tokens, JSON-schema validity, severity, summary. With no key configured, a callout links straight to the vault |
| **Admin → Users & Roles** | Search, role filter, Create User, inline role change, suspend/reactivate (self-demotion/self-suspension blocked) |
| **Admin → Regulatory Policies** | Default standard, hard-override toggle, editable threshold matrix — persisted in SQLite and applied to subsequent scans/simulations |
| **Admin → Audit & Ledger** | **Verify Full SHA-256 Ledger Chain** card (records checked, genesis hash, tip hash, live status); **Export Audit Logs (CSV)** |

Citizen and Researcher accounts must receive **403 Forbidden** on every
`/api/admin/*` route (enforced by RBAC; covered by automated tests).

---

## 3-Minute Competition Live Demo Script

**0:00 — Public Landing (logged out).** Open `/`. Point at the live preview
card (real clear-water photo, FUI 3 sample inspection, SHA-256 sealed).
Click **Why Water Matters →** for 20 seconds on the Mission page stats.

**0:40 — Citizen Scan with real algal photo.** Sign in as Citizen
(`citizen@aqualens.local / Citizen@123`). Water Scanner → upload
`images/02_algal_bloom_lake.jpg`, add pH 7.4 / Turbidity 6 / Nitrate 38,
pick a location on the map pin picker, Run Analysis. Narrate the laser
sweep, then Step 3: split-slider original-vs-overlay, FUI 12 on the scale
bar, HIGH algal risk, regulatory violations under WHO. Generate the PDF —
its QR code points to the public verify page.

**1:40 — QR Verify (logged out).** Open a private/incognito window,
`/verify/<id>` from the PDF QR. Show "Cryptographically Verified ·
Tamper-Free Record", the three check chips, and copyable hashes. *No login
required — that is the point.*

**2:00 — Researcher Batch CSV.** Sign in as Researcher. Batch CSV Field
Lab → upload `csv/bengaluru_watershed_20_sites.csv`. Show the
Multi-Standard Comparison chart, flip WHO → BIS and watch non-compliance
climb (1 NTU turbidity bites). Then upload
`csv/critical_arsenic_override_test.csv`: crystal-clear water, Arsenic
0.045 → **Hard Regulatory Override CRITICAL**. Export Enriched CSV.

**2:40 — Admin Vault & Arena.** Sign in as Admin. AI Vault & Router:
show a masked stored key, hit **Test Connection** (live latency or a
human-readable error — never a stack trace), apply the *Balanced Vision +
Triage* preset. Model Arena: pick the algal inspection from the scan,
benchmark Built-in vs a live model side-by-side — latency, tokens, JSON
validity, severity verdicts. Close on Audit & Ledger: **Verify Full
SHA-256 Ledger Chain** — genesis to tip, intact.

**3:00 — Close.** "Every number was computed live — CV on real photos,
calibrated ML tolerant to 80% missing data, WHO/BIS hard rules, and a
hash-chained ledger anyone can verify from a QR code."

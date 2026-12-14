# AquaLens — Multimodal Water Quality Intelligence & Verifiable Civic Escalation Platform

![UN SDG 6](https://img.shields.io/badge/UN%20SDG%206-Clean%20Water%20%26%20Sanitation-0EA5E9)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![React 18 + TypeScript](https://img.shields.io/badge/React%2018%20%2B%20TypeScript-3178C6)
![OpenCV + Scikit-Learn](https://img.shields.io/badge/OpenCV%20%2B%20Scikit--Learn-F97316)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

A four-stage hybrid water-intelligence platform that fuses deterministic computer vision, a local vision classifier, imputation-tolerant tabular ML, WHO/BIS/EPA/CPCB hard safety rules, and optional free-tier cloud LLM triage — anchored in a SHA-256 hash-chained civic ledger anyone can verify from a QR code.
Runs fully offline out of the box with zero API keys; add free OpenRouter / NVIDIA NIM keys in the Admin Encrypted Vault only when you want live cloud vision and summaries.

---

## Overview & UN SDG 6 Alignment

Accredited laboratory water testing is accurate but slow, expensive, and unavailable at the village, lake-shore, and informal-settlement scale where contamination risk is highest. AquaLens closes that gap with an instant, evidence-first screening layer: a phone photo plus whatever chemistry a citizen or field worker has on hand (often incomplete) produces a calibrated Water Risk Index (WRI), a severity band (SAFE / ADVISORY / WARNING / CRITICAL), regulatory violations, and a tamper-evident public record that authorities can act on.

- **SDG 6.1 — Safe drinking water:** instant potability screening with hard regulatory overrides (e.g. arsenic, nitrate, turbidity) that can never be averaged away by a model.
- **SDG 6.3 — Water quality & wastewater:** sewage/algal optical detectors and civic escalation workflow for polluted water bodies.
- **SDG 6.b — Local participation:** citizen scans, community map, and public zero-login QR verification build accountable, participatory monitoring.
- **SDG 3.9 — Reduce illness from unsafe water:** early WARNING/CRITICAL escalation with treatment guidance before exposure becomes disease.

## 4-Stage Hybrid Architecture

```mermaid
flowchart LR
    subgraph S1["Stage 1 · Deterministic Optical (offline)"]
        CV["OpenCV engine<br/>Forel-Ule 1–21 · ExG/NGRDI algal index<br/>CIE Lab dark-sewage detector · glare masking"]
        VML["Local visual ML classifier<br/>MobileNetV3-Small fusion bundle"]
    end
    subgraph S2["Stage 2 · Optional Cloud Vision (free tier)"]
        LLM1["NVIDIA NIM / OpenRouter free vision LLM<br/>provider-scoped failover chain"]
    end
    subgraph S3["Stage 3 · Tabular ML + Regulatory Rules"]
        ML["Calibrated ensemble<br/>HistGradientBoosting + ExtraTrees + RandomForest"]
        REG["WHO / BIS IS 10500:2012 / US EPA / CPCB<br/>hard safety overrides"]
    end
    subgraph S4["Stage 4 · Triage + Trust"]
        TRI["Grounded triage synthesis<br/>summary LLM or Offline Parity Engine"]
        LED["SHA-256 hash-chained ledger<br/>+ zero-login public QR verification /verify/:id"]
    end
    CV --> VML --> LLM1 --> ML --> REG --> TRI --> LED
    LLM1 -. "unavailable → offline parity" .-> ML
    TRI -. "no key → deterministic expert engine" .-> LED
```

1. **Stage 1 — Deterministic OpenCV optical engine + local visual ML.** Forel-Ule (FUI 1–21) water-colour index, ExG/NGRDI algal indices, CIE Lab dark-sewage detector, glare masking, foam coverage — plus a MobileNetV3-Small visual classifier fused with the optical features. Runs entirely offline.
2. **Stage 2 — Optional free cloud vision LLM.** NVIDIA NIM / OpenRouter free-tier vision models behind a dual-stage router with structured per-stage fallback chains, live-catalog discovery, and an All-Model Live Prober. Any failure degrades honestly to Stage 1 (Offline Parity).
3. **Stage 3 — Imputation-tolerant calibrated tabular ML + regulatory hard rules.** Isotonic-calibrated HistGradientBoosting + ExtraTrees + RandomForest ensemble (native NaN handling + iterative imputation), scored against WHO / BIS IS 10500:2012 / US EPA / CPCB limits. Hard overrides (arsenic, nitrate, E. coli-class hazards) force CRITICAL regardless of model output.
4. **Stage 4 — Grounded triage + verifiable trust.** Free summary LLM or the deterministic Offline Parity Engine produces schema-validated triage JSON; every record is sealed into a SHA-256 hash-chained ledger and publicly verifiable at `/verify/:id` with no login.

## Role-Based Workspaces & Key Features

- **Public** — Landing page with live platform stats, Mission (SDG) page, and zero-login QR verification (`/verify/:id`): chain-valid banner, per-check chips, copyable hashes.
- **Citizen** — Multimodal Scanner (photo + optional chemistry + GPS, step-controlled so uploads never auto-advance), Community Map, My Escalations (civic tickets with PDF + QR proof), Water Safety Guide.
- **Researcher** — Research Overview, Batch CSV Field Lab (multi-standard WHO/BIS/EPA/CPCB comparison), Spatial Analytics, What-If Parameter Simulator, Model & Calibration Lab (live metrics, missingness resilience, external-validation card).
- **Administrator** — AI Vault (Fernet-encrypted keys, masked display, per-key live test), Dual-Stage Model Router (provider-filtered model dropdowns + structured fallback chains), All-Model Live Prober (`working / slow / rate_limited / unavailable / non_chat`), Model Arena, Online-vs-Offline Pipeline Playground, Audit Logs & Ledger, Users & Roles, Regulatory Policies, Civic Governance.

Every result carries an honest execution-mode badge (Cloud / Offline) derived from probe health — the UI never claims cloud AI when no healthy key exists.

## Empirical Validation & Missingness Resilience

Tabular ensemble — WHO/BIS Calibrated Water Quality Corpus, 8,540 samples, 9 features (`backend/ml_pipeline/artifacts/metrics.json`):

| Metric | Value |
|---|---|
| ROC-AUC | 0.8353 |
| F1 | 0.7253 |
| Brier score | 0.1639 |
| Accuracy | 0.7529 |
| Prevalence (potable) | 0.4383 |
| Ensemble weights (HGB / ET / RF) | 0.40 / 0.55 / 0.05 (isotonic-calibrated) |

Missingness resilience (same held-out test split):

| Missing cells | ROC-AUC | F1 | Accuracy |
|---|---|---|---|
| 0% | 0.8353 | 0.7253 | 0.7529 |
| 20% | 0.8229 | 0.7198 | 0.7488 |
| 40% | 0.8040 | 0.7025 | 0.7307 |
| 60% | 0.7755 | 0.6667 | 0.7026 |
| 80% | 0.7103 | 0.5679 | 0.6499 |

Visual classifier — MobileNetV3-Small fusion bundle, 1,260 samples, 6 classes, GroupKFold-by-source OOF (`vision_metrics.json`): **accuracy 0.3746, macro-F1 0.3795**. Per-class F1 ranges from 0.24 (foam/oil/debris) to 0.51 (heavy mud sediment) — reported honestly; the deterministic CV engine and regulatory overrides carry the safety-critical decisions.

Held-out external benchmark — 88 real images, 0 SHA-256 overlap with any training corpus (`backend/validation_benchmark/VALIDATION_SUMMARY.md`):

| Track | Headline results |
|---|---|
| A · Optical-only offline | Band accuracy 50.0% · critical-hazard recall 86.3% (44/51) · false-safe 0.0% · WaTur Spearman ρ 0.3148 (n=40) |
| B · Multimodal, 50% chemistry missing | Band accuracy 56.8% · potability ROC-AUC 0.5393 · hard-override precision 1.0000 (70/70) · schema-valid 100% · P50 1206.8 ms / P95 1468.8 ms |
| C · Online vs offline parity | Agreement 100% (n=18) · mean ΔWRI 0.0 — caveat: online vision actually used 0/18 (free chain unavailable), so this measures honest fallback parity |

Track B's near-chance ROC-AUC is a documented synthetic→real distribution-shift finding, not a tuning bug: retraining on the validation set would leak it, so the held-out benchmark stays held out.

## Technology Stack

| Layer | Versions (as pinned in repo) |
|---|---|
| Frontend | React ^18.3.1 · TypeScript ^5.6.3 · Vite ^5.4.10 · Tailwind CSS ^3.4.14 · framer-motion ^11.11.0 · zustand ^5.0.0 · lucide-react ^0.453.0 · leaflet ^1.9.4 (+ react-leaflet ^4.2.1) · recharts ^2.13.0 |
| Backend | FastAPI >=0.115,<1.0 · uvicorn[standard] >=0.30,<1.0 · SQLAlchemy >=2.0.36,<3.0 · pydantic >=2.9,<3.0 · SQLite (WAL) |
| ML / CV | scikit-learn >=1.7,<1.8 · lightgbm >=4.5,<5.0 · torch >=2.5,<3.0 · torchvision >=0.20,<1.0 · opencv-python-headless >=4.10,<5.0 · numpy / scipy / pandas / pillow |
| Security & PDF | cryptography >=43,<47 · PyJWT >=2.9,<3.0 · argon2-cffi >=23.3,<26 · slowapi · reportlab >=4.2,<5.0 · qrcode |
| Tests | pytest >=8.3,<9.0 (backend suite in `backend/tests/`) |

## Project Structure

```
AquaLens/
├── README.md                        # this file
├── LICENSE                          # MIT
├── .gitignore                       # secrets, DBs, caches, oversized artifacts
├── .env.example                     # safe environment template (copy to .env)
├── start_aqualens.bat               # Windows one-click launcher
├── start_aqualens.sh                # macOS/Linux one-click launcher
├── SDG6_AquaLens_Chandu.pdf         # final submission report
├── backend/
│   ├── requirements.txt
│   ├── app/                         # FastAPI routes, CV/ML/fusion/AI-router/ledger services
│   ├── ml_pipeline/                 # data generation, tabular & vision training + metrics
│   ├── validation_benchmark/        # external benchmark runner + validation summary
│   └── tests/                       # pytest suite
├── frontend/
│   ├── package.json
│   ├── public/                      # robots.txt, llms.txt, ai-catalog.json, favicon
│   └── src/                         # Public, Citizen, Researcher, Admin workspaces
└── aqualens_test_samples/
    ├── README_HOW_TO_TEST.md        # sample-kit guide (10 photos + 3 CSVs)
    ├── images/                      # real water test images
    └── csv/                         # Bengaluru 20-site, partial-missing, arsenic-override CSVs
```

Note: the two largest trained artifacts (`et_pipeline.joblib` ≈182 MB, `rf_pipeline.joblib` ≈70 MB) are gitignored; first boot detects them missing and retrains the ensemble automatically (~2 minutes). The HGB booster and vision bundle (<25 MB) ship in the repo.

## Quick Start (Local Hosting)

Prerequisites: **Python 3.11+** and **Node.js 20+**.

**1. Clone**

```bash
git clone https://github.com/chandu8861/AquaLens.git
cd AquaLens
```

**2. Configure environment (optional but recommended)**

```bash
cp .env.example .env   # Windows: copy .env.example .env
```

Leave `AQUALENS_MASTER_KEY` blank and it is auto-generated on first boot; set `AQUALENS_JWT_SECRET` to a long random value for anything beyond local demos.

**3. Launch (one-click)**

```bash
# Windows
start_aqualens.bat
# macOS/Linux
./start_aqualens.sh
```

The launcher creates `backend/.venv` if missing, installs Python/frontend dependencies only when needed, trains ML artifacts only when missing, then starts backend `http://127.0.0.1:8000` and frontend `http://localhost:5173`.

**Manual alternative**

```bash
cd backend && python -m venv .venv && .venv\Scripts\activate   # Windows; macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# second terminal
cd frontend && npm install && npm run dev
```

On first boot the backend auto-creates the SQLite schema, seeds demo data (18 inspections, 8 civic escalations, 3 users), and auto-trains any missing ML artifacts. A fresh clone with no `.env` and no database works out of the box.

### Seeded Local Demo Accounts

| Role | Email | Password |
|---|---|---|
| Citizen | `citizen@aqualens.local` | `Citizen@123` |
| Researcher | `researcher@aqualens.local` | `Research@123` |
| Admin | `admin@aqualens.local` | `Admin@123` |

### Optional Free AI Keys (Admin Encrypted Vault)

Sign in as Admin → **AI Vault**: add a free [OpenRouter](https://openrouter.ai) and/or [NVIDIA NIM](https://build.nvidia.com) key. Keys are Fernet-encrypted at rest, shown masked only, and tested live against the provider's real model catalog. Then configure the **Dual-Stage Model Router** (vision + summary providers/models with ordered fallbacks) or run the **All-Model Live Prober** to see which free models are actually reachable. With no keys configured, every scan uses the Offline Parity Engine — CV + local ML + regulatory rules + deterministic triage — with identical severity outputs.

## Running Automated Tests & Sample Test Kit

```bash
# Backend tests (from backend/)
python -m pytest tests -q

# Frontend production build (from frontend/)
npm run build
```

For manual end-to-end exercising with real photos and CSVs, follow [`aqualens_test_samples/README_HOW_TO_TEST.md`](aqualens_test_samples/README_HOW_TO_TEST.md) — 10 field photos (clear, river, algal, sewage, muddy, foam, test-strip) and 3 CSV datasets (Bengaluru 20-site, partial-missing citizen strips, critical arsenic override).

## Public Health Disclaimer

AquaLens is a rapid screening and civic-escalation aid for education, research, and community monitoring. Optical image analysis and ML potability scores complement — and do **not** replace — accredited laboratory testing (certified microbiology and full physicochemical panels). Never drink water solely because an app scored it SAFE; follow local health-authority guidance, especially for infants, pregnant people, and immunocompromised users.

## License

MIT License — Copyright (c) 2026 Chandu. See [`LICENSE`](LICENSE). The final submission report is preserved at [`SDG6_AquaLens_Chandu.pdf`](SDG6_AquaLens_Chandu.pdf).

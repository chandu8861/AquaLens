# AquaLens Real-World External Validation — Summary

Generated: 2026-12-13T10:33:18.492732+00:00 · Manifest: `data/manifest.csv` · Report: `validation_report.json`

## Dataset (held out from all training corpora)

| Source | Samples |
|---|---|
| hf_floating_rubbish | 20 |
| watur_clear_plastic | 2 |
| watur_formazine | 32 |
| watur_kaolin | 6 |
| wikimedia_commons | 28 |
| **Total** | **88** |

Leakage assert: PASS — 0 validation image SHA-256 hashes present in backend/ml_pipeline/data training corpora (asserted in fetch_benchmark_dataset.py)  
Chemistry pairing: `Kavi-ya/Water-Potability` rows paired without replacement by visual tier (clear/low-NTU ← potable low-turbidity; moderate ← mid-turbidity; high-NTU/algal/sewage/rubbish ← non-potable).

## Track A — Optical-Only Offline (image only, no internet)

| Metric | Value |
|---|---|
| Samples tested | 88 |
| Severity band accuracy | 50.0% |
| Exact severity accuracy | 15.9% |
| Macro-F1 (4-class) | 0.0714 |
| Critical-hazard recall | 86.3% (44/51 hazardous not missed) |
| False-safe rate | 0.0% |
| WaTur NTU Spearman rho (n=40) | 0.3148 |

Per-source band accuracy:

| Source | n | Band accuracy |
|---|---|---|
| hf_floating_rubbish | 20 | 85.0% |
| watur (all) | 40 | 32.5% |
| wikimedia_commons | 28 | 50.0% |

## Track B — Multimodal Offline, 50% Missing Chemistry

| Metric | Value |
|---|---|
| Samples tested | 88 |
| Severity band accuracy | 56.8% |
| Potability ROC-AUC | 0.5393 |
| Regulatory-penalty ROC-AUC diagnostic (full chem, −penalty) | 0.5000 |
| Regulatory-penalty ROC-AUC diagnostic (masked, −penalty) | 0.5221 |
| Hard-rule override precision | 1.0000 (70/70 predicted) |
| TRIAGE_JSON_SCHEMA validity | 100.0% |
| Latency P50 / P95 | 1206.8 ms / 1468.8 ms |

## Track C — Online vs Offline Parity

| Metric | Value |
|---|---|
| Samples tested | 18 |
| Severity agreement | 100.0% |
| Mean \|WRI online − offline\| | 0.00 |
| Online vision actually used | 0/18 samples |

Note: the free vision chain was unavailable for every Track C sample (upstream 429 rate-limit / non-JSON responses), so the hybrid path degraded honestly to the offline parity engine — agreement above therefore measures fallback parity, not independent online-VLM agreement. Re-run when upstream free-tier capacity allows for a true online comparison.

## Auto-calibration feedback loop

- Triggered: **True** (clear_water band accuracy 0.0% < 50%; overall band accuracy 50.0% < 60%) (recall 86.3% vs ≥85% · false-safe 0.0% vs ≤10% · overall band 50.0% vs ≥60% · clear-water band 0.0% vs ≥50%)
- Failing hazard samples logged: 7 (rub_008, rub_009, rub_014, wiki_algal_006, wiki_algal_008, wiki_sewage_011, wiki_sewage_016)
- Action: `sweep_no_improvement_reverted_none`
- Training sweep (n=120): baseline band 77.5% / macro-F1 0.5302 at cuts [25.0, 50.0, 75.0] → best band 78.3% / macro-F1 0.5216 with cfg `{'safe_max': 25.0, 'advisory_max': 50.0, 'warning_max': 75.0, 'visual_override_min_conf': 0.5, 'sewage_guard_min_turbidity': 15.0, 'sewage_guard_min_fui': 8.0}` (tuned on training corpora only; validation labels never used).

## Worst-case errors (Track A, band misses)

| Sample | Class | Expected | Predicted | WRI | NTU | Source |
|---|---|---|---|---|---|---|
| watr_001 | clear_water | SAFE | CRITICAL | 88.0 | 0.0 | watur_formazine |
| watr_002 | clear_water | SAFE | CRITICAL | 88.0 | 0.0 | watur_formazine |
| watr_003 | clear_water | SAFE | CRITICAL | 88.0 | 0.0 | watur_formazine |
| watr_004 | clear_water | SAFE | CRITICAL | 88.0 | 0.5 | watur_formazine |
| watr_005 | clear_water | SAFE | CRITICAL | 88.0 | 0.5 | watur_formazine |
| watr_006 | clear_water | SAFE | CRITICAL | 88.0 | 0.5 | watur_formazine |
| watr_007 | clear_water | SAFE | CRITICAL | 88.0 | 1.0 | watur_formazine |
| watr_008 | clear_water | SAFE | CRITICAL | 88.0 | 1.0 | watur_formazine |
| watr_009 | clear_water | SAFE | CRITICAL | 88.0 | 1.0 | watur_formazine |
| watr_010 | clear_water | SAFE | CRITICAL | 88.0 | 2.5 | watur_formazine |

## Methodology & limitations

- Band accuracy: predicted severity inside the documented acceptable band for the ground-truth class (clear→SAFE/ADVISORY, moderate→ADVISORY/WARNING, high/algal/sewage/rubbish→WARNING/CRITICAL). Exact accuracy and the full confusion matrix are in `validation_report.json`.
- Track B masks ~50% of each row's *available* chemistry columns (seeded RNG); triage runs the deterministic offline expert engine (`force_offline=True`), validating output against `TRIAGE_JSON_SCHEMA` via `TriageResponse`.
- Chemistry↔image pairing is tier-consistent by construction (see Dataset note); ROC-AUC therefore measures the tabular ensemble on real held-out rows under 50% missingness, not image–chemistry causality.
- WaTur images are laboratory turbidity suspensions photographed on a smartphone (BMVC dataset) — exact NTU ground truth, but a cleaner imaging domain than open-lake photos; Wikimedia/HF subsets cover the messier end. Domain mismatch is material: WaTur vessels are dark, flat-field lab photographs, so luminance/dark-pixel cues that signal sewage in field photos invert on clear WaTur samples (dark background ≠ effluent), which the training-tuned sewage guard is designed to withhold only when visual turbidity and Forel-Ule are both low.
- Track B potability transfer: the tabular ensemble was trained on synthetic corpora, so near-chance ROC-AUC on real held-out Kavi-ya rows (masked ensemble, full-chemistry penalty diagnostic, and penalty baseline all reported above) is a genuine distribution-shift finding, not a tuning bug. Retraining on the validation chemistry would leak the held-out set and is deliberately not done; hard regulatory overrides remain the reliable chemical safety signal (see precision).
- Latency note: the tabular ensemble now forces single-threaded, batched-counterfactual prediction (probabilities unchanged), cutting warm predict time from ~15–19 s to ~0.6 s; Track B P50/P95 therefore reflect the fixed engine, not the earlier threading bottleneck.
- HF rubbish: `datasets` streaming currently fails a schema cast for this zip dataset (verified during dataset assembly); the fetcher falls back to the datasets-server rows API for the same Hugging Face dataset, still downloading only the 20 selected images.
- Sources/licenses: WaTur (BMVC paper repo, public GitHub), HF floating rubbish (CC-BY-4.0), HF Water Potability (MIT), Wikimedia Commons (free licenses per file page). Stored locally for validation only; not redistributed by the application UI.

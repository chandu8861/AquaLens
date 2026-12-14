import json
import logging
import statistics
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.orm import Session

from .core.rate_limit import limiter

from .api import routes_admin, routes_auth, routes_civic, routes_inspect, routes_playground, routes_records
from .core.config import settings
from .core.redaction import SecretRedactionFilter
from .db.database import SessionLocal, get_db, init_db
from .db.seed import seed_if_empty
from .services import ml_engine, record_service

logging.getLogger().addHandler(logging.NullHandler())
logging.getLogger().addFilter(SecretRedactionFilter())
for _name in ("uvicorn", "uvicorn.error", "uvicorn.access", "app"):
    logging.getLogger(_name).addFilter(SecretRedactionFilter())

BACKEND_DIR = Path(__file__).resolve().parents[1]
STATIC_SAMPLES = Path(__file__).resolve().parent / "static" / "samples"
UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
STATIC_SAMPLES.mkdir(parents=True, exist_ok=True)


def _startup_db() -> Session:
    """Resolve the session factory honouring dependency_overrides (test isolation)."""
    override = app.dependency_overrides.get(get_db)
    if override is not None:
        produced = override()
        return next(produced) if hasattr(produced, "__next__") else produced
    return SessionLocal()


def _ensure_ml_artifacts() -> None:
    artifacts_dir = BACKEND_DIR / "ml_pipeline" / "artifacts"
    required = ("metrics.json", "hgb_model.joblib", "et_pipeline.joblib", "rf_pipeline.joblib")
    if all((artifacts_dir / name).exists() for name in required):
        return
    script = BACKEND_DIR / "ml_pipeline" / "train_models.py"
    try:
        subprocess.run([sys.executable, str(script)], cwd=str(script.parent), check=False, timeout=1800)
    except Exception:
        logging.getLogger(__name__).exception("ML auto-training failed; rule-engine fallback remains active")
    ml_engine.reload_artifacts()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = _startup_db()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    _ensure_ml_artifacts()
    try:
        ml_engine.reload_artifacts()  # warm the ensemble at startup so first scans don't pay load cost
    except Exception:
        pass
    yield


app = FastAPI(title="AquaLens SDG Water Intelligence Platform", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_auth.router, prefix="/api")
app.include_router(routes_inspect.router, prefix="/api")
app.include_router(routes_records.router, prefix="/api")
app.include_router(routes_records.public_router, prefix="/api")
app.include_router(routes_civic.router, prefix="/api")
app.include_router(routes_admin.router, prefix="/api")
app.include_router(routes_playground.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "aqualens-backend", "version": "1.0.0"}


@app.get("/api/public/stats")
def public_stats(db: Session = Depends(get_db)):
    from .db.models import ApiVault, Inspection, RouterConfig

    total = db.query(Inspection).count()
    alerts = db.query(Inspection).filter(Inspection.severity.in_(["WARNING", "CRITICAL"])).count()
    critical = db.query(Inspection).filter(Inspection.severity == "CRITICAL").count()
    chain = record_service.verify_chain(db)
    cfg = db.query(RouterConfig).order_by(RouterConfig.id.asc()).first()
    active_model = (
        (getattr(cfg, "summary_model", None) or cfg.primary_model)
        if cfg else "google/gemma-4-31b-it:free"
    )
    active_provider = (
        (getattr(cfg, "summary_provider", None) or cfg.active_provider)
        if cfg else "openrouter"
    ) or "openrouter"
    has_key = db.query(ApiVault).filter(ApiVault.is_active == True).first() is not None  # noqa: E712
    if active_provider not in ("openrouter", "nvidia"):
        # Offline Only (or unconfigured) selected — never claim cloud AI.
        has_key = False
    if has_key:
        # Honesty check for status badges: if the latest all-model probe shows
        # zero working models for the configured summary provider (e.g. the
        # stored key expired), report offline instead of claiming cloud AI.
        try:
            from .services.ai_router import get_probe_health

            _health = get_probe_health(db)
            _prov = [r for (p, _m), r in _health.items() if p == active_provider]
            if _prov and not any(r.get("status") in ("working", "slow") for r in _prov):
                has_key = False
        except Exception:
            pass
    recent = db.query(Inspection).order_by(Inspection.created_at.desc()).limit(6).all()
    from .api.helpers import inspection_dict

    severity_counts = {}
    for sev in ("SAFE", "ADVISORY", "WARNING", "CRITICAL"):
        severity_counts[sev] = db.query(Inspection).filter(Inspection.severity == sev).count()
    metrics = ml_engine.get_metrics()
    # calibration_curve in metrics.json v2 is a list of bins; expose legacy dict shape too
    cc_raw = metrics.get("calibration_curve")
    if isinstance(cc_raw, list):
        calibration_out = {
            "predicted": [float(e.get("bin_mean_predicted", 0) or 0) for e in cc_raw if isinstance(e, dict)],
            "observed": [float(e.get("fraction_of_positives", 0) or 0) for e in cc_raw if isinstance(e, dict)],
        }
    elif isinstance(cc_raw, dict):
        calibration_out = cc_raw
    else:
        calibration_out = {"predicted": [], "observed": []}
    degradation_out = metrics.get("degradation_by_missingness") or {}
    if not degradation_out and isinstance(metrics.get("missingness_resilience"), list):
        degradation_out = {f"{e.get('missing_pct', 0)}pct_missing": e for e in metrics["missingness_resilience"] if isinstance(e, dict)}

    # --- Overview aggregates (14-day trend, top exceedances, deltas) ---
    from datetime import datetime, timedelta, timezone

    from .db.models import AiAuditLog

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    window_start = now - timedelta(days=14)
    window_rows = (
        db.query(Inspection).filter(Inspection.created_at >= window_start)
        .order_by(Inspection.created_at.asc()).all()
    )
    trend_map: dict[str, dict] = {}
    for offset in range(14):
        day = (now - timedelta(days=13 - offset)).date().isoformat()
        trend_map[day] = {"date": day, "avg_wri": 0.0, "alerts": 0, "scans": 0}
    for row in window_rows:
        day = row.created_at.date().isoformat() if row.created_at else None
        if day in trend_map:
            bucket = trend_map[day]
            bucket["scans"] += 1
            bucket["avg_wri"] += float(row.fusion_score or 0)
            if row.severity in ("WARNING", "CRITICAL"):
                bucket["alerts"] += 1
    trend = []
    for bucket in trend_map.values():
        if bucket["scans"]:
            bucket["avg_wri"] = round(bucket["avg_wri"] / bucket["scans"], 2)
        trend.append(bucket)

    last7 = db.query(Inspection).filter(Inspection.created_at >= now - timedelta(days=7)).count()
    prior7 = db.query(Inspection).filter(
        Inspection.created_at >= now - timedelta(days=14),
        Inspection.created_at < now - timedelta(days=7),
    ).count()
    exceed_counts: dict[str, int] = {}
    for row in db.query(Inspection).all():
        reg = record_service.loads(row.regulatory_output_json) if hasattr(record_service, "loads") else {}
        if not reg:
            try:
                reg = json.loads(row.regulatory_output_json or "{}")
            except Exception:
                reg = {}
        for violation in reg.get("violations", []) or []:
            label = violation.get("label") or violation.get("parameter") or "Unknown"
            exceed_counts[label] = exceed_counts.get(label, 0) + 1
    top_exceedances = [
        {"label": label, "count": count}
        for label, count in sorted(exceed_counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
    ]
    latencies = [float(r.latency_ms or 0) for r in db.query(AiAuditLog.latency_ms).all() if r.latency_ms]
    median_latency = round(float(statistics.median(latencies)), 1) if latencies else None
    open_civic = 0
    try:
        from .db.models import CivicEscalation

        open_civic = db.query(CivicEscalation).filter(CivicEscalation.status == "OPEN").count()
    except Exception:
        open_civic = 0
    return {
        "total_scans": total,
        "active_alerts": alerts,
        "critical_alerts": critical,
        "chain_valid": chain["valid"],
        "chain_checked": chain["checked"],
        "active_model": active_model if has_key else "AquaLens Local AI Engine (Offline Parity v2)",
        "active_provider": active_provider if has_key else "offline",
        "active_standard": (cfg.regulatory_standard_default if cfg else "WHO") or "WHO",
        "has_api_key": has_key,
        "severity_counts": severity_counts,
        "recent": [inspection_dict(r) for r in recent],
        "ml_metrics": metrics.get("test_metrics", metrics.get("overall", {})),
        "ml_degradation": degradation_out,
        "calibration_curve": calibration_out,
        "dataset_source": metrics.get("dataset_source", metrics.get("dataset_name", "unknown")),
        "dataset_name": metrics.get("dataset_name", metrics.get("dataset_source", "unknown")),
        "trend_14d": trend,
        "scans_last_7d": last7,
        "scans_prior_7d": prior7,
        "top_exceedances": top_exceedances,
        "open_civic_tickets": open_civic,
        "median_latency_ms": median_latency,
    }


def _num(value, fallback=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(fallback)


@app.get("/api/analytics/model-diagnostics")
def model_diagnostics():
    """Public ML diagnostics: v2 schema normalised from metrics.json (legacy keys tolerated)."""
    m = ml_engine.get_metrics() or {}
    overall_src = m.get("overall") or m.get("test_metrics") or {}
    overall = {
        "roc_auc": _num(overall_src.get("roc_auc")),
        "f1": _num(overall_src.get("f1")),
        "brier_score": _num(overall_src.get("brier_score")),
        "accuracy": _num(overall_src.get("accuracy")),
    }
    # missingness_resilience: spec list schema [{missing_pct,label,roc_auc,f1,brier_score,accuracy}]
    resilience_src = m.get("missingness_resilience")
    resilience: list[dict] = []
    if isinstance(resilience_src, list):
        for e in resilience_src:
            if isinstance(e, dict):
                pct = int(_num(e.get("missing_pct"), 0))
                resilience.append({
                    "missing_pct": pct, "label": e.get("label") or f"{pct}% Missing",
                    "roc_auc": _num(e.get("roc_auc")), "f1": _num(e.get("f1")),
                    "brier_score": _num(e.get("brier_score")), "accuracy": _num(e.get("accuracy")),
                })
    else:
        legacy = resilience_src if isinstance(resilience_src, dict) else (m.get("degradation_by_missingness") or {})
        for pct in (0, 20, 30, 40, 60, 80):
            entry = legacy.get(f"{pct}pct_missing") or legacy.get(f"{pct}%") or {}
            if entry:
                resilience.append({
                    "missing_pct": pct, "label": f"{pct}% Missing",
                    "roc_auc": _num(entry.get("roc_auc")), "f1": _num(entry.get("f1")),
                    "brier_score": _num(entry.get("brier_score")), "accuracy": _num(entry.get("accuracy")),
                })
    if not resilience and overall["roc_auc"]:
        resilience = [{"missing_pct": 0, "label": "0% Missing", **overall}]
    resilience.sort(key=lambda e: e["missing_pct"])
    cc = m.get("calibration_curve") or {}
    if isinstance(cc, dict) and cc.get("predicted") is not None:
        pairs = zip(cc.get("predicted") or [], cc.get("observed") or [])
        curve = [
            {"bin_mean_predicted": _num(p), "fraction_of_positives": _num(o), "ideal": _num(p)}
            for p, o in pairs
        ]
    elif isinstance(cc, list):
        curve = [
            {
                "bin_mean_predicted": _num(e.get("bin_mean_predicted", e.get("predicted"))),
                "fraction_of_positives": _num(e.get("fraction_of_positives", e.get("observed"))),
                "ideal": _num(e.get("ideal", e.get("bin_mean_predicted", e.get("predicted")))),
            }
            for e in cc if isinstance(e, dict)
        ]
    else:
        curve = []
    vision_metrics: dict = {}
    try:
        from pathlib import Path as _Path

        vm_path = _Path(__file__).resolve().parent.parent / "ml_pipeline" / "artifacts" / "vision_metrics.json"
        if vm_path.exists():
            import json as _json

            vision_metrics = _json.loads(vm_path.read_text(encoding="utf-8"))
    except Exception:
        vision_metrics = {}
    return {
        "dataset_name": m.get("dataset_name") or m.get("dataset_source") or "unknown",
        "n_samples": int(_num(m.get("n_samples", m.get("n_rows")), 0)),
        "n_features": int(_num(m.get("n_features", len(m.get("features") or [])), 0)),
        "trained_at": m.get("trained_at") or "",
        "overall": overall,
        "missingness_resilience": resilience,
        "calibration_curve": curve,
        "weights": m.get("weights", {"hgb": 0.65, "rf": 0.35}),
        "raw_booster": m.get("raw_booster", "HistGradientBoostingClassifier"),
        "features": m.get("features", []),
        "vision": vision_metrics,
    }


VALIDATION_REPORT_PATH = BACKEND_DIR / "validation_benchmark" / "validation_report.json"


@app.get("/api/analytics/validation-benchmark")
def validation_benchmark():
    """Real-World External Validation results (Track A/B/C) from
    validation_benchmark/validation_report.json. Degrades gracefully to
    status='missing' before the first runner execution."""
    empty = {
        "status": "missing", "generated_at": None, "n_samples": 0,
        "optical_only_accuracy_pct": None, "multimodal_accuracy_pct": None,
        "critical_hazard_recall_pct": None, "watur_spearman_rho": None,
        "online_offline_parity_pct": None, "track_c_status": "missing",
        "track_c_reason": "Validation report not generated yet — run validation_benchmark/run_full_validation.py.",
        "dataset": {}, "tracks": {}, "calibration": {},
    }
    try:
        if not VALIDATION_REPORT_PATH.exists():
            return empty
        report = json.loads(VALIDATION_REPORT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return empty
    tracks = report.get("tracks") or {}
    a, b, c = tracks.get("A") or {}, tracks.get("B") or {}, tracks.get("C") or {}
    calibration = report.get("calibration") or {}
    return {
        "status": "available",
        "generated_at": report.get("generated_at"),
        "n_samples": (report.get("dataset") or {}).get("n_samples", 0),
        "optical_only_accuracy_pct": a.get("band_accuracy_pct"),
        "multimodal_accuracy_pct": b.get("band_accuracy_pct"),
        "critical_hazard_recall_pct": a.get("critical_hazard_recall_pct"),
        "watur_spearman_rho": a.get("watur_spearman_rho"),
        "online_offline_parity_pct": c.get("agreement_pct"),
        "track_c_status": c.get("status"),
        "track_c_reason": c.get("reason"),
        "dataset": report.get("dataset") or {},
        "tracks": tracks,
        "calibration": {
            "triggered": calibration.get("triggered"),
            "trigger_reasons": calibration.get("trigger_reasons") or [],
            "action": calibration.get("action"),
            "chosen_config": calibration.get("chosen_config"),
        },
    }


if app:
    app.mount("/samples", StaticFiles(directory=str(STATIC_SAMPLES)), name="samples")
    app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

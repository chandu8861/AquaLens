import base64
import csv
import io
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..core.ledger import sha256_hex
from ..core.security import get_current_user_dep, require_roles
from ..db.database import get_db
from ..db.models import AiAuditLog, User
from ..schemas.schemas import SimulateRequest, StandardsCompareRequest
from ..services import ai_router, cv_engine, fusion_engine, ml_engine, policy_store, record_service, regulatory_engine, visual_classifier
from .helpers import inspection_dict

router = APIRouter(prefix="/inspect", tags=["inspect"])

BACKEND_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

_STRIP_MAP = {"ph": "ph", "chlorine": "Chloramines", "hardness": "Hardness", "nitrate": "Nitrate"}


def _parse_tabular(raw: str | None, form) -> dict:
    tabular: dict = {}
    if raw:
        try:
            parsed = json.loads(raw)
        except Exception as exc:
            raise HTTPException(400, f"tabular_json is not valid JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise HTTPException(400, "tabular_json must be a JSON object of parameter values")
        tabular.update(parsed)
    # Also accept individual form fields like ph=7.2
    for key in ("ph", "Hardness", "Solids", "Chloramines", "Sulfate", "Conductivity", "Organic_carbon",
                "Trihalomethanes", "Turbidity", "Nitrate", "Fluoride", "Chloride", "Dissolved_Oxygen",
                "Iron", "Arsenic", "Water_Temp_C"):
        if key in form and form.get(key) not in (None, ""):
            tabular[key] = form.get(key)
    return tabular


def _run_pipeline(tabular_raw: dict, standard: str, cv_metrics: dict | None, db=None) -> dict:
    norm = regulatory_engine.normalize_tabular(tabular_raw)
    eff_standard = policy_store.resolve_standard(db, standard) if db is not None else (standard or "WHO")
    overrides = policy_store.thresholds_for(db, eff_standard) if db is not None else {}
    enforce = policy_store.enforce_hard(db) if db is not None else True
    reg = regulatory_engine.evaluate(norm, eff_standard, overrides=overrides, enforce_hard=enforce)
    ml = ml_engine.predict(norm, reg_penalty=reg["penalty_score"])
    fusion = fusion_engine.fuse(cv_metrics, ml, reg, norm)
    return {"tabular_norm": norm, "regulatory": reg, "ml": ml, "fusion": fusion}


@router.post("/simulate")
def simulate(body: SimulateRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    result = _run_pipeline(body.tabular or {}, body.regulatory_standard or "WHO", body.cv_metrics, db=db)
    return result


@router.post("/standards-compare")
def standards_compare(body: StandardsCompareRequest, user: User = Depends(get_current_user_dep)):
    """Evaluate the same chemical readings against WHO, BIS IS 10500:2012 and
    US EPA simultaneously (researcher multi-standard comparison strip)."""
    norm = regulatory_engine.normalize_tabular(body.tabular or {})
    labels = {"WHO": "WHO Guidelines", "BIS": "BIS IS 10500:2012", "EPA": "US EPA"}
    standards = []
    for code in ("WHO", "BIS", "EPA"):
        reg = regulatory_engine.evaluate(norm, code)
        standards.append({
            "standard": code,
            "label": labels[code],
            "passed": len(reg["violations"]) == 0,
            "penalty_score": reg["penalty_score"],
            "compliant_count": reg["compliant_count"],
            "evaluated_count": reg["evaluated_count"],
            "violations": [
                {"parameter": v["parameter"], "label": v["label"], "value": v["value"],
                 "unit": v["unit"], "limit": v["limit"], "message": v["message"]}
                for v in reg["violations"]
            ],
        })
    return {"standards": standards, "evaluated_parameters": sorted(norm.keys())}


@router.post("/cv-preview")
async def cv_preview(
    image: UploadFile = File(...),
    test_strip_mode: bool = Form(False),
    user: User = Depends(get_current_user_dep),
):
    data = await image.read()
    if not data:
        raise HTTPException(400, "Empty image upload")
    try:
        metrics = cv_engine.analyze_image_bytes(data, test_strip_mode=test_strip_mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    visual_ml = visual_classifier.predict_image_bytes(data)
    if visual_ml:
        metrics["visual_ml"] = visual_ml
    return metrics


@router.post("/scan", status_code=201)
async def scan(
    image: UploadFile | None = File(None),
    tabular_json: str | None = Form(None),
    regulatory_standard: str = Form("WHO"),
    water_type: str = Form("drinking"),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    location_label: str = Form(""),
    source_name: str = Form(""),
    test_strip_mode: bool = Form(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_dep),
):
    form = {}
    tabular_raw = _parse_tabular(tabular_json, form)
    cv_metrics = None
    image_sha = None
    image_path = None
    overlay_path = None
    raw_bytes = b""
    if image is not None:
        raw_bytes = await image.read()
    if raw_bytes:
        image_sha = sha256_hex(raw_bytes)
        try:
            cv_metrics = cv_engine.analyze_image_bytes(raw_bytes, test_strip_mode=test_strip_mode)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        # Trained offline visual classifier (MobileNet embeddings + optical features)
        visual_ml = visual_classifier.predict_image_bytes(raw_bytes)
        if visual_ml and cv_metrics is not None:
            cv_metrics["visual_ml"] = visual_ml
        # Test-strip estimates auto-fill missing tabular fields
        estimates = (cv_metrics or {}).get("test_strip_estimates") or {}
        norm_existing = regulatory_engine.normalize_tabular(tabular_raw)
        for est_key, canon in _STRIP_MAP.items():
            if est_key in estimates and canon not in norm_existing:
                tabular_raw[canon] = estimates[est_key]["value"]
        ext = Path(image.filename or "upload.png").suffix.lower() or ".png"
        if ext not in (".png", ".jpg", ".jpeg", ".webp"):
            ext = ".png"
        stored_name = f"{uuid.uuid4().hex}{ext}"
        (UPLOAD_DIR / stored_name).write_bytes(raw_bytes)
        image_path = f"/uploads/{stored_name}"
        overlay_b64 = (cv_metrics or {}).pop("overlay_base64", "")
        if overlay_b64:
            overlay_name = f"overlay_{uuid.uuid4().hex}.png"
            (UPLOAD_DIR / overlay_name).write_bytes(base64.b64decode(overlay_b64))
            overlay_path = f"/uploads/{overlay_name}"
            cv_metrics["overlay_url"] = overlay_path

    result = _run_pipeline(tabular_raw, regulatory_standard, cv_metrics, db=db)
    ctx = {
        "cv": cv_metrics, "ml": result["ml"], "regulatory": result["regulatory"], "fusion": result["fusion"],
        "tabular_norm": result["tabular_norm"], "water_type": water_type,
        "location_label": location_label or "Unspecified field location",
        "latitude": latitude, "longitude": longitude,
        "regulatory_standard": regulatory_standard,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    triage, meta = await ai_router.generate_triage(ctx, db=db, user_id=user.id, image_bytes=raw_bytes or None)
    model_used = meta.get("model_used", "AquaLens Local AI Engine (Offline Parity v2)")
    row = record_service.create_record(
        db, user_id=user.id, source_name=source_name or (image.filename if image else "tabular-scan"),
        source_origin="live_scan",
        water_type=water_type, latitude=latitude, longitude=longitude,
        location_label=location_label, image_path=image_path, overlay_path=overlay_path,
        image_sha256=image_sha, cv_metrics=cv_metrics or {}, tabular_inputs=result["tabular_norm"],
        ml_output=result["ml"], regulatory_output=result["regulatory"],
        fusion_score=result["fusion"]["water_risk_index"], severity=result["fusion"]["severity"],
        data_completeness=result["ml"].get("data_completeness", 0.0),
        triage=triage, model_used=model_used,
    )
    audit_id = meta.get("audit_log_id")
    if audit_id:
        try:
            log_row = db.query(AiAuditLog).filter(AiAuditLog.id == audit_id).first()
            if log_row:
                log_row.inspection_id = row.id
                db.commit()
        except Exception:
            db.rollback()
    data = inspection_dict(row)
    data["triage_meta"] = {k: v for k, v in meta.items() if k != "error_message"}
    data["fusion"] = result["fusion"]
    if cv_metrics and test_strip_mode:
        data["test_strip_estimates"] = cv_metrics.get("test_strip_estimates")
    return data


_BATCH_ALIASES = {
    "ph": "ph",
    "turbidity": "Turbidity",
    "ntu": "Turbidity",
    "solids": "Solids",
    "tds": "Solids",
    "total_dissolved_solids": "Solids",
    "hardness": "Hardness",
    "chloramines": "Chloramines",
    "chlorine": "Chloramines",
    "sulfate": "Sulfate",
    "sulphate": "Sulfate",
    "conductivity": "Conductivity",
    "ec": "Conductivity",
    "organic_carbon": "Organic_carbon",
    "toc": "Organic_carbon",
    "trihalomethanes": "Trihalomethanes",
    "trihalomethane": "Trihalomethanes",
    "thm": "Trihalomethanes",
    "nitrate": "Nitrate",
    "nitrates": "Nitrate",
    "fluoride": "Fluoride",
    "arsenic": "Arsenic",
    "as": "Arsenic",
    "iron": "Iron",
    "fe": "Iron",
    "dissolved_oxygen": "Dissolved_Oxygen",
    "do": "Dissolved_Oxygen",
    "chloride": "Chloride",
    "water_temp_c": "Water_Temp_C",
    "temperature": "Water_Temp_C",
    "water_temperature": "Water_Temp_C",
    "temp": "Water_Temp_C",
}

_SITE_KEYS = {"site", "site_name", "location", "location_label", "source", "source_name", "name", "water_body"}


@router.post("/batch")
async def batch_analyze(
    file: UploadFile = File(...),
    standard: str = Form("WHO"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("researcher", "admin")),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Empty CSV upload")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "CSV must be UTF-8 encoded text")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(400, "CSV has no header row")

    sites = []
    overrides_total = 0
    completeness_sum = 0.0
    resolved_standard = standard
    for idx, row in enumerate(reader, start=1):
        if row is None:
            continue
        site = ""
        tabular: dict = {}
        for key, val in row.items():
            if key is None:
                continue
            norm_key = key.strip().lower().replace(" ", "_").replace("-", "_")
            if norm_key in _SITE_KEYS and val not in (None, "") and str(val).strip():
                site = str(val).strip()
            canon = _BATCH_ALIASES.get(norm_key)
            if canon and val not in (None, ""):
                try:
                    tabular[canon] = float(str(val).strip())
                except ValueError:
                    pass
        if not tabular:
            continue
        result = _run_pipeline(tabular, standard, None, db=db)
        reg = result["regulatory"]
        ml = result["ml"]
        fusion = result["fusion"]
        resolved_standard = reg.get("standard", resolved_standard)
        violations = [
            v.get("label") or v.get("message") or "Violation" for v in (reg.get("violations") or [])
        ]
        overrides = len(reg.get("critical_overrides") or [])
        overrides_total += overrides
        completeness = round(float(ml.get("data_completeness", 0) or 0) * 100, 1)
        completeness_sum += completeness
        sites.append(
            {
                "site": site or f"Site {idx}",
                "completeness_pct": completeness,
                "potability_pct": round(float(ml.get("potability_percent", 0) or 0), 1),
                "wri_score": round(float(fusion.get("water_risk_index", 0) or 0), 1),
                "violations": violations,
                "violation_count": len(violations),
                "status": "Non-Compliant" if violations else "Compliant",
                "severity": fusion.get("severity", ""),
                "hard_override": overrides > 0,
            }
        )
        if len(sites) >= 1000:
            break

    if not sites:
        raise HTTPException(
            400,
            "No analyzable rows found. Expected numeric columns such as ph, Turbidity, Solids, Hardness, Nitrate, Arsenic.",
        )
    return {
        "standard": resolved_standard,
        "sites": sites,
        "summary": {
            "sites_analyzed": len(sites),
            "mean_completeness_pct": round(completeness_sum / len(sites), 1),
            "non_compliant_sites": sum(1 for s in sites if s["status"] == "Non-Compliant"),
            "hard_rule_overrides": overrides_total,
        },
    }

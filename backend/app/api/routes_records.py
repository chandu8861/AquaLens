import json
from datetime import datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..core.ledger import compute_payload_hash, compute_record_hash
from ..core.security import get_current_user_dep, require_roles
from ..db.database import get_db
from ..db.models import CivicEscalation, Inspection, User
from ..services import record_service, report_generator
from .helpers import inspection_dict

router = APIRouter(prefix="/records", tags=["records"])


def _parse_date_bound(value: str | None, end_of_day: bool) -> datetime | None:
    if not value:
        return None
    try:
        if len(value) == 10:  # YYYY-MM-DD
            d = datetime.strptime(value, "%Y-%m-%d").date()
            return datetime.combine(d, time.max if end_of_day else time.min)
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _apply_filters(q, severity, water_type, date_from, date_to):
    if severity:
        q = q.filter(Inspection.severity == severity)
    if water_type:
        q = q.filter(Inspection.water_type == water_type)
    start = _parse_date_bound(date_from, end_of_day=False)
    if start:
        q = q.filter(Inspection.created_at >= start)
    end = _parse_date_bound(date_to, end_of_day=True)
    if end:
        q = q.filter(Inspection.created_at <= end)
    return q


@router.get("/verify-chain")
def verify_chain(db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    return record_service.verify_chain(db)


@router.get("")
def list_records(
    severity: str | None = Query(None),
    water_type: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    mine: bool = Query(False),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_dep),
):
    q = _apply_filters(db.query(Inspection), severity, water_type, date_from, date_to)
    if mine:
        q = q.filter(Inspection.user_id == user.id)
    rows = q.order_by(Inspection.created_at.desc()).limit(limit).all()
    return [inspection_dict(r) for r in rows]


@router.get("/map")
def map_feed(
    severity: str | None = Query(None),
    water_type: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_dep),
):
    q = _apply_filters(db.query(Inspection).filter(Inspection.latitude.isnot(None), Inspection.longitude.isnot(None)),
                       severity, water_type, date_from, date_to)
    rows = q.order_by(Inspection.created_at.desc()).limit(500).all()
    return [inspection_dict(r) for r in rows]


@router.get("/{record_id}")
def get_record(record_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    row = db.query(Inspection).filter(Inspection.id == record_id).first()
    if not row:
        raise HTTPException(404, "Record not found")
    return inspection_dict(row)


@router.get("/{record_id}/verify")
def verify_record(record_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    chain = record_service.verify_chain(db)
    entry = next((r for r in chain["records"] if r["id"] == record_id), None)
    if entry is None:
        raise HTTPException(404, "Record not found")
    row = db.query(Inspection).filter(Inspection.id == record_id).first()
    return {
        "id": record_id, "verified": bool(entry["valid"]), "valid": bool(entry["valid"]),
        "checks": entry["checks"],
        "record_hash": row.record_hash if row else None,
        "payload_hash": row.payload_hash if row else None,
        "previous_hash": row.previous_hash if row else None,
        "chain_valid": chain["valid"], "chain_checked": chain["checked"],
        "message": "Record hash verified against chain" if entry["valid"] else "Tamper detected for this record",
    }


@router.get("/{record_id}/pdf")
def record_pdf(record_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    row = db.query(Inspection).filter(Inspection.id == record_id).first()
    if not row:
        raise HTTPException(404, "Record not found")
    pdf_bytes = report_generator.generate_pdf(row)
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="aqualens-{record_id}.pdf"'})


@router.delete("/{record_id}")
def delete_record(record_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    row = db.query(Inspection).filter(Inspection.id == record_id).first()
    if not row:
        raise HTTPException(404, "Record not found")
    db.delete(row)
    db.commit()
    return {"deleted": record_id}


public_router = APIRouter(prefix="/public", tags=["public-verify"])


@public_router.get("/verify/{record_id}")
def public_verify(record_id: str, db: Session = Depends(get_db)):
    """Zero-login QR verification: safe public evidence + live hash recompute. Never exposes user PII."""
    row = db.query(Inspection).filter(Inspection.id == record_id).first()
    if not row:
        raise HTTPException(404, "Record not found")

    def _loads(text):
        try:
            return json.loads(text or "{}")
        except Exception:
            return {}

    payload_hash_ok = compute_payload_hash(record_service.payload_from_row(row)) == (row.payload_hash or "")
    record_hash_ok = compute_record_hash(row.previous_hash or "", row.payload_hash or "") == (row.record_hash or "")
    if (row.previous_hash or "GENESIS") == "GENESIS":
        linkage_ok = db.query(Inspection).filter(Inspection.record_hash == row.previous_hash).first() is None
    else:
        linkage_ok = db.query(Inspection).filter(Inspection.record_hash == row.previous_hash).first() is not None
    chain_verified = bool(payload_hash_ok and record_hash_ok and linkage_ok)

    cv = _loads(row.cv_metrics_json)
    reg = _loads(row.regulatory_output_json)
    ticket_row = db.query(CivicEscalation).filter(CivicEscalation.inspection_id == row.id).first()

    return {
        "record_id": row.id,
        "source_origin": getattr(row, "source_origin", None) or "live_scan",
        "source_name": row.source_name or row.location_label or "Water inspection",
        "location_label": row.location_label or "",
        "water_type": row.water_type,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "timestamp": row.created_at.isoformat() if row.created_at else None,
        "wri_score": row.fusion_score,
        "severity": row.severity,
        "forel_ule_index": cv.get("forel_ule_index"),
        "forel_ule_label": cv.get("forel_ule_label"),
        "regulatory_standard": reg.get("standard"),
        "violations": reg.get("violations") or [],
        "model_used": row.model_used,
        "image_sha256": row.image_sha256,
        "payload_hash": row.payload_hash,
        "previous_hash": row.previous_hash,
        "record_hash": row.record_hash,
        "chain_verified": chain_verified,
        "checks": {
            "payload_hash": bool(payload_hash_ok),
            "record_hash": bool(record_hash_ok),
            "previous_hash_linkage": bool(linkage_ok),
        },
        "escalated": ticket_row is not None,
        "civic_ticket": {
            "status": ticket_row.status,
            "priority": ticket_row.priority,
            "target_authority": ticket_row.target_authority,
        } if ticket_row else None,
    }

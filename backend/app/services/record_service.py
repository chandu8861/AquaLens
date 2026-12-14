"""Record payload + SHA-256 hash-chain persistence helpers."""

import json
from datetime import datetime, timezone
from typing import Any

from ..core.ledger import build_hashes
from ..db.models import Inspection


def _iso(dt) -> str:
    if dt is None:
        return ""
    if isinstance(dt, str):
        return dt
    return dt.replace(tzinfo=None).isoformat() if hasattr(dt, "replace") else str(dt)


def build_payload(rec: dict[str, Any]) -> dict[str, Any]:
    """Canonical payload bound by payload_hash. Keys/values must be reproducible
    from the stored Inspection row for verification."""
    return {
        "image_sha256": rec.get("image_sha256"),
        "cv_metrics": rec.get("cv_metrics") or {},
        "tabular_inputs": rec.get("tabular_inputs") or {},
        "ml_output": rec.get("ml_output") or {},
        "regulatory_output": rec.get("regulatory_output") or {},
        "fusion_score": rec.get("fusion_score"),
        "severity": rec.get("severity"),
        "water_type": rec.get("water_type"),
        "latitude": rec.get("latitude"),
        "longitude": rec.get("longitude"),
        "location_label": rec.get("location_label") or "",
        "model_used": rec.get("model_used") or "",
        "created_at": _iso(rec.get("created_at")),
    }


def payload_from_row(row: Inspection) -> dict[str, Any]:
    def _j(text):
        try:
            return json.loads(text or "{}")
        except Exception:
            return {}

    return build_payload({
        "image_sha256": row.image_sha256,
        "cv_metrics": _j(row.cv_metrics_json),
        "tabular_inputs": _j(row.tabular_inputs_json),
        "ml_output": _j(row.ml_output_json),
        "regulatory_output": _j(row.regulatory_output_json),
        "fusion_score": row.fusion_score,
        "severity": row.severity,
        "water_type": row.water_type,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "location_label": row.location_label,
        "model_used": row.model_used,
        "created_at": row.created_at,
    })


def last_record_hash(db) -> str:
    row = db.query(Inspection).order_by(Inspection.created_at.desc()).first()
    return row.record_hash if row and row.record_hash else "GENESIS"


def create_record(db, **fields) -> Inspection:
    """fields: user_id, source_name, source_origin, water_type, latitude, longitude, location_label,
    image_path, overlay_path, image_sha256, cv_metrics, tabular_inputs, ml_output,
    regulatory_output, fusion_score, severity, data_completeness, triage, model_used"""
    created_at = fields.pop("created_at", None) or datetime.now(timezone.utc).replace(tzinfo=None)
    payload_src = {
        "image_sha256": fields.get("image_sha256"),
        "cv_metrics": fields.get("cv_metrics") or {},
        "tabular_inputs": fields.get("tabular_inputs") or {},
        "ml_output": fields.get("ml_output") or {},
        "regulatory_output": fields.get("regulatory_output") or {},
        "fusion_score": fields.get("fusion_score"),
        "severity": fields.get("severity"),
        "water_type": fields.get("water_type"),
        "latitude": fields.get("latitude"),
        "longitude": fields.get("longitude"),
        "location_label": fields.get("location_label") or "",
        "model_used": fields.get("model_used") or "",
        "created_at": created_at,
    }
    payload = build_payload(payload_src)
    previous_hash = last_record_hash(db)
    payload_hash, record_hash = build_hashes(payload, previous_hash)
    row = Inspection(
        user_id=fields.get("user_id"), source_name=fields.get("source_name") or "",
        source_origin=fields.get("source_origin") or "live_scan",
        water_type=fields.get("water_type") or "drinking",
        latitude=fields.get("latitude"), longitude=fields.get("longitude"),
        location_label=fields.get("location_label") or "",
        image_path=fields.get("image_path"), overlay_path=fields.get("overlay_path"),
        image_sha256=fields.get("image_sha256"),
        cv_metrics_json=json.dumps(fields.get("cv_metrics") or {}, default=str),
        tabular_inputs_json=json.dumps(fields.get("tabular_inputs") or {}, default=str),
        ml_output_json=json.dumps(fields.get("ml_output") or {}, default=str),
        regulatory_output_json=json.dumps(fields.get("regulatory_output") or {}, default=str),
        fusion_score=fields.get("fusion_score") or 0.0,
        severity=fields.get("severity") or "SAFE",
        data_completeness=fields.get("data_completeness") or 0.0,
        triage_json=json.dumps(fields.get("triage") or {}, default=str),
        model_used=fields.get("model_used") or "",
        payload_hash=payload_hash, previous_hash=previous_hash, record_hash=record_hash,
        created_at=created_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def ordered_records(db) -> list[Inspection]:
    return db.query(Inspection).order_by(Inspection.created_at.asc()).all()


def verify_chain(db) -> dict:
    from ..core.ledger import verify_records

    recs = []
    for row in ordered_records(db):
        recs.append({
            "id": row.id, "payload_hash": row.payload_hash,
            "previous_hash": row.previous_hash, "record_hash": row.record_hash,
            "payload": payload_from_row(row),
        })
    return verify_records(recs)

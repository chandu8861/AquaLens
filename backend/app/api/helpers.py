import json


def loads(text, default=None):
    if default is None:
        default = {}
    try:
        return json.loads(text or "{}")
    except Exception:
        return default


def user_dict(user) -> dict:
    return {
        "id": user.id, "email": user.email, "full_name": user.full_name,
        "role": user.role, "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def inspection_dict(row, include_overlay: bool = False) -> dict:
    data = {
        "id": row.id,
        "user_id": row.user_id,
        "source_origin": getattr(row, "source_origin", None) or "live_scan",
        "source_name": row.source_name,
        "water_type": row.water_type,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "location_label": row.location_label,
        "image_path": row.image_path,
        "overlay_path": row.overlay_path,
        "image_sha256": row.image_sha256,
        "cv_metrics": loads(row.cv_metrics_json),
        "tabular_inputs": loads(row.tabular_inputs_json),
        "ml_output": loads(row.ml_output_json),
        "regulatory_output": loads(row.regulatory_output_json),
        "fusion_score": row.fusion_score,
        "severity": row.severity,
        "data_completeness": row.data_completeness,
        "triage": loads(row.triage_json),
        "model_used": row.model_used,
        "payload_hash": row.payload_hash,
        "previous_hash": row.previous_hash,
        "record_hash": row.record_hash,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    return data

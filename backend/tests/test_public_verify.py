import json
from pathlib import Path

from app.db.database import get_db
from app.db.models import Inspection
from app.main import app

SAMPLE = Path(__file__).resolve().parents[1] / "app" / "static" / "samples" / "clear_tap.png"


def _scan(client, headers) -> str:
    with open(SAMPLE, "rb") as fh:
        resp = client.post(
            "/api/inspect/scan",
            headers=headers,
            files={"image": ("clear_tap.png", fh, "image/png")},
            data={
                "tabular_json": json.dumps({"ph": 7.2, "Turbidity": 1.0}),
                "regulatory_standard": "WHO",
                "water_type": "drinking",
                "latitude": "12.9716",
                "longitude": "77.5946",
                "location_label": "Verify Portal Test Tap",
                "test_strip_mode": "true",
            },
        )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


def test_public_verify_zero_login_and_safe(client, citizen_headers):
    record_id = _scan(client, citizen_headers)

    resp = client.get(f"/api/public/verify/{record_id}")  # deliberately no auth headers
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["record_id"] == record_id
    assert body["chain_verified"] is True
    assert body["checks"] == {"payload_hash": True, "record_hash": True, "previous_hash_linkage": True}
    assert body["severity"] in ("SAFE", "ADVISORY", "WARNING", "CRITICAL")
    assert body["wri_score"] is not None
    assert body["regulatory_standard"] == "WHO"
    assert body["payload_hash"] and body["record_hash"] and body["previous_hash"]
    assert body["model_used"]
    assert body["escalated"] is False and body["civic_ticket"] is None

    serialized = json.dumps(body).lower()
    assert "user_id" not in body
    assert "citizen@aqualens.local" not in serialized
    assert "password" not in serialized

    assert client.get("/api/public/verify/does-not-exist").status_code == 404


def test_public_verify_tamper_detected(client, citizen_headers):
    record_id = _scan(client, citizen_headers)
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    original = None
    try:
        row = db.query(Inspection).filter(Inspection.id == record_id).first()
        assert row is not None
        original = row.severity
        row.severity = "CRITICAL" if original != "CRITICAL" else "SAFE"
        db.commit()
    finally:
        db.close()

    try:
        resp = client.get(f"/api/public/verify/{record_id}")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["chain_verified"] is False
        assert body["checks"]["payload_hash"] is False
    finally:
        gen2 = app.dependency_overrides[get_db]()
        db2 = next(gen2)
        try:
            row = db2.query(Inspection).filter(Inspection.id == record_id).first()
            row.severity = original
            db2.commit()
        finally:
            db2.close()

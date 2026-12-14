import json
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
SAMPLE = BACKEND_DIR / "app" / "static" / "samples" / "algal_lake.png"


def test_health_and_public_stats(client):
    assert client.get("/api/health").json()["status"] == "ok"
    stats = client.get("/api/public/stats").json()
    assert stats["total_scans"] >= 12
    assert stats["chain_valid"] is True
    curve = stats["calibration_curve"]
    assert len(curve["predicted"]) == len(curve["observed"]) > 0


def test_register_and_login_new_citizen(client):
    import uuid
    email = f"citizen-{uuid.uuid4().hex[:8]}@aqualens.local"
    res = client.post("/api/auth/register", json={"email": email, "password": "Citizen@123", "full_name": "Test Citizen"})
    assert res.status_code == 201, res.text
    assert res.json()["user"]["role"] == "citizen"
    refreshed = client.post("/api/auth/refresh", json={"refresh_token": res.json()["refresh_token"]})
    assert refreshed.status_code == 200


def test_full_scan_verify_pdf_civic_flow(client, citizen_headers, admin_headers):
    image_bytes = SAMPLE.read_bytes()
    tabular = {"ph": 6.8, "Turbidity": 22, "Nitrate": 55, "Solids": 900}
    form = {
        "tabular_json": json.dumps(tabular),
        "regulatory_standard": "WHO",
        "water_type": "surface",
        "latitude": "12.9235",
        "longitude": "77.6572",
        "location_label": "Pytest algal lake scan",
        "source_name": "algal_lake.png",
    }
    res = client.post("/api/inspect/scan", headers=citizen_headers,
                      files={"image": ("algal_lake.png", image_bytes, "image/png")}, data=form)
    assert res.status_code == 201, res.text
    record = res.json()
    assert len(record["record_hash"]) == 64
    assert record["cv_metrics"]["forel_ule_index"] >= 10
    assert record["cv_metrics"]["algal_bloom_risk"] == "HIGH"
    assert record["triage"]["severity"] == record["severity"]
    assert record["triage"]["empirical_citations"]
    assert 0.0 <= record["ml_output"]["potability_probability"] <= 1.0

    verify = client.get(f"/api/records/{record['id']}/verify", headers=citizen_headers)
    assert verify.status_code == 200 and verify.json()["verified"] is True

    pdf = client.get(f"/api/records/{record['id']}/pdf", headers=citizen_headers)
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"

    ticket_res = client.post("/api/civic", headers=citizen_headers, json={"inspection_id": record["id"]})
    assert ticket_res.status_code == 201, ticket_res.text
    ticket = ticket_res.json()
    assert ticket["status"] == "OPEN"

    # Citizen cannot resolve tickets; admin can
    assert client.patch(f"/api/civic/{ticket['id']}", headers=citizen_headers,
                        json={"status": "RESOLVED"}).status_code == 403
    patched = client.patch(f"/api/civic/{ticket['id']}", headers=admin_headers,
                           json={"status": "RESOLVED", "notes": "Pytest resolved"})
    assert patched.status_code == 200 and patched.json()["status"] == "RESOLVED"


def test_simulate_endpoint(client, citizen_headers):
    res = client.post("/api/inspect/simulate", headers=citizen_headers,
                      json={"tabular": {"ph": 7.2, "Turbidity": 1.0, "Arsenic": 0.05}, "regulatory_standard": "WHO"})
    assert res.status_code == 200, res.text
    assert res.json()["fusion"]["severity"] == "CRITICAL"


def test_unauthenticated_rejected(client):
    assert client.get("/api/records").status_code == 401
    assert client.get("/api/admin/vault").status_code == 401


def test_map_date_range_filter(client, citizen_headers):
    future = client.get("/api/records/map?date_from=2999-01-01", headers=citizen_headers).json()
    assert future == []
    past = client.get("/api/records/map?date_from=2000-01-01&date_to=2999-01-01", headers=citizen_headers).json()
    assert len(past) >= 12


def test_model_catalog_nvidia_vision_filter(client, admin_headers):
    res = client.get("/api/admin/model-catalog?provider=nvidia&vision_only=true", headers=admin_headers)
    assert res.status_code == 200, res.text
    models = res.json()["models"]
    assert models and all(m["vision"] for m in models)

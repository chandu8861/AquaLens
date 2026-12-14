"""Admin Playground: 4-stage diagnostic, Online-vs-Offline benchmark,
unified key-tester shape, summary offline_only routing, RBAC."""

import io

import pytest
from PIL import Image

from app.services import ai_router


def _tiny_png():
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (56, 150, 200)).save(buf, "PNG")
    return buf.getvalue()


def test_playground_offline_algal_stages(client, admin_headers):
    res = client.post(
        "/api/admin/playground/run",
        data={"mode": "offline", "sample_id": "algal_bloom"},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["mode"] == "offline"
    # Stage 1: OpenCV optical evidence present
    assert data["stage1_cv"]["forel_ule_index"] is not None
    assert data["stage1_cv"]["latency_ms"] >= 0
    # Stage 2: trained visual ML Top-3
    assert data["stage2_visual_ml"]["status"] == "ok"
    assert len(data["stage2_visual_ml"]["top3"]) == 3
    # Stage 3: skipped offline, honestly labelled
    assert data["stage3_cloud_vlm"]["status"] == "skipped"
    assert "Offline" in data["stage3_cloud_vlm"]["label"]
    # Stage 4: schema-valid triage, severe verdict, precautions present
    stage4 = data["stage4_triage"]
    assert stage4["schema_valid"] is True
    assert stage4["severity"] in ("WARNING", "CRITICAL")
    assert stage4["wri"] >= 50
    assert stage4["precautions"]
    assert "Offline" in stage4["engine"]


def test_playground_offline_clear_river_is_safe(client, admin_headers):
    res = client.post(
        "/api/admin/playground/run",
        data={"mode": "offline", "sample_id": "clear_river_rocks"},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["stage4_triage"]["severity"] in ("SAFE", "ADVISORY")
    assert data["stage4_triage"]["wri"] < 50
    assert data["stage1_cv"]["forel_ule_index"] <= 9


def test_playground_custom_upload_offline(client, admin_headers):
    res = client.post(
        "/api/admin/playground/run",
        data={"mode": "offline"},
        files={"image": ("sky.png", _tiny_png(), "image/png")},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["sample_id"] == "custom"
    assert data["stage1_cv"]["cv_risk_score"] is not None
    assert data["stage4_triage"]["schema_valid"] is True


def test_playground_hybrid_without_keys_degrades_honestly(client, admin_headers, monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "")
    res = client.post(
        "/api/admin/playground/run",
        data={"mode": "hybrid", "sample_id": "clear_tap"},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["stage3_cloud_vlm"]["status"] == "unavailable"
    assert data["stage4_triage"]["schema_valid"] is True
    assert "Offline" in data["stage4_triage"]["engine"]


def test_playground_benchmark_offline_pass_rate(client, admin_headers, monkeypatch):
    monkeypatch.setattr(ai_router, "_active_key", lambda db, provider: "")
    res = client.post("/api/admin/playground/benchmark", data={}, headers=admin_headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert len(data["rows"]) == 6
    assert data["offline_pass_rate_pct"] >= 83.3, data
    for row in data["rows"]:
        assert "parity_match" in row
        assert row["offline"]["severity"] in ("SAFE", "ADVISORY", "WARNING", "CRITICAL")
        assert row["online"]["severity"] == row["offline"]["severity"]  # no keys: hybrid degrades to offline


def test_playground_samples_catalog(client, admin_headers):
    res = client.get("/api/admin/playground/samples", headers=admin_headers)
    assert res.status_code == 200, res.text
    samples = res.json()["samples"]
    assert [s["id"] for s in samples] == [
        "clear_tap", "clear_river_rocks", "algal_bloom",
        "black_sewage_pipe", "muddy_turbid_river", "foam_detergent_water",
    ]
    for sample in samples:
        assert sample["image"].endswith(".jpg")


def test_playground_citizen_forbidden(client, citizen_headers):
    res = client.post(
        "/api/admin/playground/run",
        data={"mode": "offline", "sample_id": "clear_tap"},
        headers=citizen_headers,
    )
    assert res.status_code == 403


def test_unified_test_pipeline_route_shape(client, admin_headers, monkeypatch):
    async def fake_or(api_key):
        return {
            "ok": True, "text_ok": True, "vision_ok": True, "auth_valid": True,
            "latency_ms": 123.0, "model_responded": "google/gemma-4-26b-a4b-it:free", "error": "",
            "message": "OpenRouter key valid — text and vision pings succeeded.",
            "text": {"ok": True, "latency_ms": 40.0, "message": "Text ping succeeded.", "model": "openrouter/free"},
            "vision": {"ok": True, "latency_ms": 80.0, "message": "Vision ping succeeded.", "model": "google/gemma-4-26b-a4b-it:free"},
            "models_count": 3, "free_models_count": 3,
        }

    monkeypatch.setattr(ai_router, "test_openrouter_pipeline", fake_or)
    res = client.post(
        "/api/admin/vault/test-pipeline",
        json={"provider": "openrouter", "api_key": "sk-or-test"},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["provider"] == "openrouter"
    assert data["auth_valid"] is True
    assert data["text"]["latency_ms"] == 40.0
    assert data["vision"]["ok"] is True
    assert data["free_models_count"] == 3
    assert "valid" in data["message"].lower()


def test_summary_provider_offline_only_roundtrip(client, admin_headers):
    put = client.put(
        "/api/admin/router-config",
        json={"summary_provider": "offline_only"},
        headers=admin_headers,
    )
    assert put.status_code == 200, put.text
    assert put.json()["summary_provider"] == "offline_only"
    # Restore a cloud summary provider for later tests sharing this DB.
    restore = client.put(
        "/api/admin/router-config",
        json={"summary_provider": "openrouter", "summary_model": "google/gemma-4-31b-it:free"},
        headers=admin_headers,
    )
    assert restore.status_code == 200, restore.text
    assert restore.json()["summary_provider"] == "openrouter"


@pytest.mark.parametrize("sample_id,expected", [
    ("clear_tap", ("SAFE", "ADVISORY")),
    ("black_sewage_pipe", ("WARNING", "CRITICAL")),
])
def test_playground_offline_expected_bands(client, admin_headers, sample_id, expected):
    res = client.post(
        "/api/admin/playground/run",
        data={"mode": "offline", "sample_id": sample_id},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    assert res.json()["stage4_triage"]["severity"] in expected

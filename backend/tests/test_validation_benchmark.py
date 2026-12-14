"""Tests for GET /api/analytics/validation-benchmark (public, no auth)."""


def test_validation_benchmark_endpoint_shape(client):
    res = client.get("/api/analytics/validation-benchmark")
    assert res.status_code == 200, res.text
    data = res.json()
    for key in (
        "status", "generated_at", "n_samples",
        "optical_only_accuracy_pct", "multimodal_accuracy_pct",
        "critical_hazard_recall_pct", "watur_spearman_rho",
        "online_offline_parity_pct", "track_c_status",
        "dataset", "tracks", "calibration",
    ):
        assert key in data
    assert data["status"] in ("available", "missing")
    if data["status"] == "available":
        assert data["n_samples"] >= 80
        assert data["optical_only_accuracy_pct"] is not None
        assert data["multimodal_accuracy_pct"] is not None
        assert data["critical_hazard_recall_pct"] is not None
        assert set(data["tracks"].keys()) == {"A", "B", "C"}
        assert "triggered" in data["calibration"]
        assert "action" in data["calibration"]


def test_validation_benchmark_does_not_require_auth(client):
    # Public endpoint (same posture as /model-diagnostics): no Authorization header.
    res = client.get("/api/analytics/validation-benchmark")
    assert res.status_code == 200

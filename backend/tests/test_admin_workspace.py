def test_admin_users_create_scans_and_roles(client, admin_headers, citizen_headers):
    resp = client.get("/api/admin/users", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    users = resp.json()
    assert all(isinstance(u["scans_count"], int) for u in users)
    assert any(u["role"] == "admin" for u in users)

    created = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={"email": "field.tech@aqualens.local", "password": "FieldTech@123", "full_name": "Field Tech", "role": "researcher"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["role"] == "researcher" and body["scans_count"] == 0 and body["is_active"] is True

    dup = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={"email": "field.tech@aqualens.local", "password": "FieldTech@123", "role": "citizen"},
    )
    assert dup.status_code == 409

    weak = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={"email": "weak@aqualens.local", "password": "short", "role": "citizen"},
    )
    assert weak.status_code == 400

    patched = client.patch(f"/api/admin/users/{body['id']}", headers=admin_headers, json={"role": "citizen", "is_active": False})
    assert patched.status_code == 200, patched.text
    assert patched.json()["role"] == "citizen" and patched.json()["is_active"] is False

    assert client.get("/api/admin/users", headers=citizen_headers).status_code == 403


def test_admin_policies_matrix_thresholds_and_hard_toggle(client, admin_headers):
    try:
        resp = client.get("/api/admin/policies?standard=EPA", headers=admin_headers)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["standard"] == "EPA" and body["default_standard"] in ("WHO", "BIS", "EPA", "CPCB")
        arsenic = next(r for r in body["matrix"] if r["parameter"] == "Arsenic")
        assert arsenic["acceptable_max"] == 0.01

        put = client.put(
            "/api/admin/policies",
            headers=admin_headers,
            json={"standard": "EPA", "thresholds": {"Arsenic": {"acceptable_max": 0.001, "critical": 0.001}}},
        )
        assert put.status_code == 200, put.text
        arsenic = next(r for r in put.json()["matrix"] if r["parameter"] == "Arsenic")
        assert arsenic["acceptable_max"] == 0.001

        sim = client.post(
            "/api/inspect/simulate",
            headers=admin_headers,
            json={"tabular": {"ph": 7.2, "Arsenic": 0.005}, "regulatory_standard": "EPA"},
        )
        assert sim.status_code == 200, sim.text
        reg = sim.json()["regulatory"]
        assert any(v["parameter"] == "Arsenic" for v in reg["violations"])
        assert reg["overrides_applied"] is True

        off = client.put("/api/admin/policies", headers=admin_headers, json={"standard": "EPA", "enforce_hard_overrides": False})
        assert off.status_code == 200 and off.json()["enforce_hard_overrides"] is False

        sim2 = client.post(
            "/api/inspect/simulate",
            headers=admin_headers,
            json={"tabular": {"ph": 7.2, "Arsenic": 0.5}, "regulatory_standard": "EPA"},
        )
        assert sim2.status_code == 200, sim2.text
        payload = sim2.json()
        assert payload["regulatory"]["critical_overrides"] == []
        assert payload["regulatory"]["hard_rules_enforced"] is False
        assert payload["fusion"]["hard_override"] is False
        assert any(v["parameter"] == "Arsenic" for v in payload["regulatory"]["violations"])
    finally:
        client.put(
            "/api/admin/policies",
            headers=admin_headers,
            json={"standard": "EPA", "enforce_hard_overrides": True, "thresholds": {}, "default_standard": "WHO"},
        )


def test_civic_target_authority_patch(client, admin_headers, citizen_headers):
    records = client.get("/api/records?limit=1", headers=citizen_headers)
    assert records.status_code == 200, records.text
    inspection_id = records.json()[0]["id"]

    created = client.post("/api/civic", headers=citizen_headers, json={"inspection_id": inspection_id})
    assert created.status_code == 201, created.text
    ticket = created.json()

    forbidden = client.patch(f"/api/civic/{ticket['id']}", headers=citizen_headers, json={"target_authority": "X Board"})
    assert forbidden.status_code == 403

    patched = client.patch(
        f"/api/civic/{ticket['id']}",
        headers=admin_headers,
        json={"target_authority": "BWSSB Commissioner Office", "status": "ACKNOWLEDGED"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["target_authority"] == "BWSSB Commissioner Office"
    assert body["letter"]["target_authority"] == "BWSSB Commissioner Office"
    assert body["status"] == "ACKNOWLEDGED"

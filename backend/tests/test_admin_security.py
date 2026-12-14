import logging

from app.core.redaction import SecretRedactionFilter, redact


def test_admin_routes_forbidden_for_citizen_and_researcher(client, citizen_headers, researcher_headers):
    checks = [
        ("GET", "/api/admin/vault", None),
        ("POST", "/api/admin/vault", {"provider": "openrouter", "api_key": "sk-or-v1-fakefake123456"}),
        ("POST", "/api/admin/vault/test", {"provider": "openrouter", "api_key": "sk-or-v1-fakefake123456"}),
        ("POST", "/api/admin/vault/1/test", {}),
        ("POST", "/api/admin/vault/1/activate", {}),
        ("DELETE", "/api/admin/vault/1", None),
        ("GET", "/api/admin/router-config", None),
        ("PUT", "/api/admin/router-config", {"primary_model": "x/y"}),
        ("GET", "/api/admin/model-catalog", None),
        ("POST", "/api/admin/arena", {"models": ["offline:builtin"]}),
        ("GET", "/api/admin/audit-logs", None),
        ("GET", "/api/admin/ledger-health", None),
        ("GET", "/api/admin/users", None),
        ("POST", "/api/admin/users", {"email": "x@aqualens.local", "password": "Password@123", "role": "citizen"}),
        ("PATCH", "/api/admin/users/2", {"role": "admin"}),
        ("GET", "/api/admin/policies", None),
        ("PUT", "/api/admin/policies", {"standard": "WHO", "thresholds": {}}),
    ]
    for headers in (citizen_headers, researcher_headers):
        for method, path, body in checks:
            resp = client.request(method, path, headers=headers, json=body)
            assert resp.status_code == 403, (method, path, resp.status_code, resp.text)


def test_vault_masked_only_and_test_by_id_never_500(client, admin_headers):
    fake = "sk-or-v1-9f2a9f2a9f2a9f2aFAKEKEY123456"
    created = client.post(
        "/api/admin/vault",
        headers=admin_headers,
        json={"provider": "openrouter", "label": "security test key", "api_key": fake},
    )
    assert created.status_code == 201, created.text
    entry = created.json()
    assert fake not in created.text
    assert "encrypted_key" not in entry
    assert "••••" in entry["masked_key"] and entry["masked_key"].endswith(fake[-4:])

    listing = client.get("/api/admin/vault", headers=admin_headers)
    assert listing.status_code == 200
    assert fake not in listing.text

    tested = client.post(f"/api/admin/vault/{entry['id']}/test", headers=admin_headers, json={})
    assert tested.status_code == 200, tested.text
    result = tested.json()
    assert result["ok"] is False
    assert result["latency_ms"] >= 0
    assert result["message"]
    assert "Traceback" not in result["message"] and fake not in result["message"]

    missing = client.post("/api/admin/vault/999999/test", headers=admin_headers, json={})
    assert missing.status_code == 404

    assert client.delete(f"/api/admin/vault/{entry['id']}", headers=admin_headers).status_code == 200


def test_self_demotion_and_self_suspension_blocked(client, admin_headers):
    users = client.get("/api/admin/users", headers=admin_headers).json()
    me = next(u for u in users if u["email"] == "admin@aqualens.local")

    demote = client.patch(f"/api/admin/users/{me['id']}", headers=admin_headers, json={"role": "citizen"})
    assert demote.status_code == 400, demote.text

    suspend = client.patch(f"/api/admin/users/{me['id']}", headers=admin_headers, json={"is_active": False})
    assert suspend.status_code == 400, suspend.text

    noop = client.patch(f"/api/admin/users/{me['id']}", headers=admin_headers, json={"role": "admin", "is_active": True})
    assert noop.status_code == 200, noop.text


def test_ledger_health_includes_genesis_and_tip(client, admin_headers):
    resp = client.get("/api/admin/ledger-health", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["valid"] is True
    assert body["total_records"] == body["checked"]
    assert body["genesis_hash"]
    assert body["tip_hash"]


def test_arena_stored_record_and_offline_spec(client, admin_headers):
    records = client.get("/api/records?limit=1", headers=admin_headers).json()
    assert records, "seeded records expected"
    rid = records[0]["id"]

    resp = client.post(
        "/api/admin/arena",
        headers=admin_headers,
        json={"record_id": rid, "models": ["offline:builtin", "offline:builtin"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["record_id"] == rid
    assert len(body["results"]) == 2
    first = body["results"][0]
    assert first["model"] == "AquaLens Local AI Engine (Offline Parity v2)"
    assert first["schema_valid"] is True
    assert first["latency_ms"] >= 0
    assert first["triage"]["severity"]

    missing = client.post(
        "/api/admin/arena",
        headers=admin_headers,
        json={"record_id": "does-not-exist", "models": ["offline:builtin"]},
    )
    assert missing.status_code == 404


def test_secret_redaction_filter():
    text = "using sk-or-v1-abcdef123456 and nvapi-xyz123456789 key"
    out = redact(text)
    assert "sk-or-v1-abcdef123456" not in out
    assert "nvapi-xyz123456789" not in out

    record = logging.LogRecord("app", logging.INFO, __file__, 1, text, (), None)
    assert SecretRedactionFilter().filter(record) is True
    rendered = record.getMessage()
    assert "sk-or-v1-abcdef123456" not in rendered
    assert "nvapi-xyz123456789" not in rendered

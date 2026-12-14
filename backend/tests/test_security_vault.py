import json

from app.core.vault import decrypt_secret, encrypt_secret, mask_key

FAKE_KEY = "sk-or-v1-abcdef0123456789deadbeefcafe1234"


def test_vault_encryption_roundtrip():
    ciphertext = encrypt_secret(FAKE_KEY)
    assert ciphertext != FAKE_KEY
    assert FAKE_KEY not in ciphertext
    assert decrypt_secret(ciphertext) == FAKE_KEY


def test_mask_never_reveals_full_key():
    masked = mask_key(FAKE_KEY)
    assert FAKE_KEY not in masked
    assert "••••••" in masked
    assert masked.endswith(FAKE_KEY[-4:])


def test_admin_vault_api_never_returns_plaintext(client, admin_headers):
    created = client.post("/api/admin/vault", headers=admin_headers,
                          json={"provider": "openrouter", "label": "pytest-fake", "api_key": FAKE_KEY})
    assert created.status_code == 201, created.text
    body = created.json()
    assert FAKE_KEY not in json.dumps(body)
    assert "encrypted_key" not in body and "api_key" not in body
    assert body["masked_key"].endswith(FAKE_KEY[-4:])
    vault_id = body["id"]
    try:
        listing = client.get("/api/admin/vault", headers=admin_headers)
        assert FAKE_KEY not in listing.text
    finally:
        assert client.delete(f"/api/admin/vault/{vault_id}", headers=admin_headers).status_code == 200


def test_citizen_forbidden_on_admin(client, citizen_headers):
    assert client.get("/api/admin/vault", headers=citizen_headers).status_code == 403
    assert client.post("/api/admin/arena", headers=citizen_headers, json={"models": []}).status_code == 403
    assert client.get("/api/admin/audit-logs", headers=citizen_headers).status_code == 403

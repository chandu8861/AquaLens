import hashlib
import json
from typing import Any


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def compute_payload_hash(payload: dict[str, Any]) -> str:
    return sha256_hex(canonical_json(payload))


def compute_record_hash(previous_hash: str, payload_hash: str) -> str:
    return sha256_hex(f"{previous_hash}|{payload_hash}")


def build_hashes(payload: dict[str, Any], previous_hash: str) -> tuple[str, str]:
    """Return (payload_hash, record_hash) for a record payload."""
    payload_hash = compute_payload_hash(payload)
    return payload_hash, compute_record_hash(previous_hash, payload_hash)


def verify_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify a hash chain.

    Each record dict must contain: id, payload_hash, previous_hash, record_hash,
    and 'payload' (the canonical payload used to derive payload_hash) OR the
    individual fields needed to rebuild it via rebuild_payload().
    Returns {valid, checked, broken_at, message, records:[{id, valid, checks}]}
    """
    results = []
    prev_expected = "GENESIS"
    broken_at = None
    for rec in records:
        checks: dict[str, bool] = {}
        payload = rec.get("payload")
        if payload is not None:
            checks["payload_hash"] = compute_payload_hash(payload) == rec.get("payload_hash")
        else:
            checks["payload_hash"] = rec.get("payload_hash") is not None
        checks["previous_hash"] = rec.get("previous_hash") == prev_expected
        checks["record_hash"] = bool(rec.get("record_hash")) and bool(rec.get("payload_hash")) and (
            compute_record_hash(rec.get("previous_hash") or "", rec.get("payload_hash") or "")
            == rec.get("record_hash")
        )
        valid = all(checks.values())
        if not valid and broken_at is None:
            broken_at = str(rec.get("id"))
        results.append({"id": str(rec.get("id")), "valid": valid, "checks": checks})
        prev_expected = rec.get("record_hash") or prev_expected
    valid_all = broken_at is None
    return {
        "valid": valid_all,
        "verified": valid_all,
        "checked": len(records),
        "broken_at": broken_at,
        "message": "Chain intact" if valid_all else f"Tamper detected at record {broken_at}",
        "records": results,
    }

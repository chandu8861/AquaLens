"""Singleton regulatory policy store (default standard, hard-rule toggle, threshold overrides)."""

import json

from ..db.models import PolicyConfig
from . import regulatory_engine


def get_policy(db) -> PolicyConfig | None:
    if db is None:
        return None
    try:
        row = db.query(PolicyConfig).order_by(PolicyConfig.id.asc()).first()
    except Exception:
        return None
    if not row:
        row = PolicyConfig(default_standard="WHO", enforce_hard_overrides=True, thresholds_json="{}")
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def thresholds_for(db, standard: str) -> dict:
    policy = get_policy(db)
    if not policy:
        return {}
    try:
        all_thresholds = json.loads(policy.thresholds_json or "{}")
    except Exception:
        all_thresholds = {}
    name = regulatory_engine.normalize_standard_name(standard)
    return regulatory_engine.sanitize_overrides(all_thresholds.get(name) or {})


def enforce_hard(db) -> bool:
    policy = get_policy(db)
    return True if not policy else bool(policy.enforce_hard_overrides)


def resolve_standard(db, standard: str | None) -> str:
    if standard:
        return regulatory_engine.normalize_standard_name(standard)
    policy = get_policy(db)
    if policy and policy.default_standard:
        return regulatory_engine.normalize_standard_name(policy.default_standard)
    return "WHO"

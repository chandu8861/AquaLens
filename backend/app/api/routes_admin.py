import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..core.redaction import redact
from ..core.security import get_current_user_dep, hash_password, require_roles
from ..core.vault import decrypt_secret, encrypt_secret, mask_key
from ..db.database import get_db
from ..db.models import AiAuditLog, ApiVault, Inspection, PolicyConfig, RouterConfig, User
from ..schemas.schemas import AdminUserCreate, ArenaRequest, PipelineTest, PolicyUpdate, RouterConfigUpdate, VaultCreate, VaultTest
from ..services import ai_router, policy_store, record_service, regulatory_engine
from .helpers import user_dict

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_roles("admin")


def _vault_dict(row: ApiVault) -> dict:
    return {
        "id": row.id, "provider": row.provider, "label": row.label,
        "masked_key": row.masked_key, "is_active": row.is_active,
        "created_by": row.created_by,
        "last_tested_at": row.last_tested_at.isoformat() if row.last_tested_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _config_dict(row: RouterConfig) -> dict:
    summary_provider = getattr(row, "summary_provider", None) or row.active_provider or "openrouter"
    summary_model = getattr(row, "summary_model", None) or row.primary_model or ai_router.OPENROUTER_SUMMARY_CHAIN[0]
    summary_raw = getattr(row, "summary_fallbacks_json", None) or row.fallback_models_json
    summary_fallbacks = ai_router.parse_structured_fallbacks(summary_raw, summary_provider)
    vision_provider = getattr(row, "vision_provider", None) or "openrouter"
    vision_model = getattr(row, "vision_model", None) or ai_router.OPENROUTER_VISION_CHAIN[0]
    vision_fallbacks = ai_router.parse_structured_fallbacks(
        getattr(row, "vision_fallbacks_json", None), vision_provider)
    return {
        "id": row.id,
        # Legacy keys mirror the summary stage for existing clients
        "active_provider": summary_provider, "primary_model": summary_model,
        "fallback_models": [f["model"] for f in summary_fallbacks],
        "summary_provider": summary_provider, "summary_model": summary_model,
        "summary_fallbacks": summary_fallbacks,
        "summary_fallback_models": [f["model"] for f in summary_fallbacks],
        "vision_provider": vision_provider, "vision_model": vision_model,
        "vision_fallbacks": vision_fallbacks,
        "vision_fallback_models": [f["model"] for f in vision_fallbacks],
        "vision_enabled": row.vision_enabled, "temperature": row.temperature,
        "max_tokens": row.max_tokens, "regulatory_standard_default": row.regulatory_standard_default,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _get_or_create_config(db) -> RouterConfig:
    row = db.query(RouterConfig).order_by(RouterConfig.id.asc()).first()
    if not row:
        row = RouterConfig(
            active_provider="openrouter", primary_model=ai_router.OPENROUTER_SUMMARY_CHAIN[0],
            fallback_models_json=json.dumps(ai_router.OPENROUTER_SUMMARY_CHAIN[1:]),
            vision_provider="openrouter", vision_model=ai_router.OPENROUTER_VISION_CHAIN[0],
            vision_fallbacks_json=json.dumps(ai_router.structured_chain("openrouter", ai_router.OPENROUTER_VISION_CHAIN[1:])),
            summary_provider="openrouter", summary_model=ai_router.OPENROUTER_SUMMARY_CHAIN[0],
            summary_fallbacks_json=json.dumps(ai_router.structured_chain("openrouter", ai_router.OPENROUTER_SUMMARY_CHAIN[1:])),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("/vault")
def list_vault(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    rows = db.query(ApiVault).order_by(ApiVault.id.desc()).all()
    return [_vault_dict(r) for r in rows]


@router.post("/vault", status_code=201)
def create_vault(body: VaultCreate, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    default_label = "OpenRouter Key" if body.provider == "openrouter" else "NVIDIA NIM Key"
    row = ApiVault(
        provider=body.provider, label=(body.label or "").strip() or default_label,
        encrypted_key=encrypt_secret(body.api_key.strip()), masked_key=mask_key(body.api_key.strip()),
        is_active=True, created_by=user.email,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    ai_router.invalidate_probe_provider(db, body.provider)
    return _vault_dict(row)


@router.delete("/vault/{vault_id}")
def delete_vault(vault_id: int, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    row = db.query(ApiVault).filter(ApiVault.id == vault_id).first()
    if not row:
        raise HTTPException(404, "Vault entry not found")
    provider = row.provider
    db.delete(row)
    db.commit()
    ai_router.invalidate_probe_provider(db, provider)
    return {"deleted": vault_id}


@router.post("/vault/{vault_id}/activate")
def activate_vault(vault_id: int, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    row = db.query(ApiVault).filter(ApiVault.id == vault_id).first()
    if not row:
        raise HTTPException(404, "Vault entry not found")
    others = db.query(ApiVault).filter(ApiVault.provider == row.provider).all()
    for o in others:
        o.is_active = (o.id == row.id)
    db.commit()
    db.refresh(row)
    ai_router.invalidate_probe_provider(db, row.provider)
    return _vault_dict(row)


def _touch_vault_tested(db, vault_id) -> None:
    """Stamp last_tested_at via a bulk UPDATE so a key revoked/deleted while
    the (slow) network test was running can never raise StaleDataError."""
    if not vault_id:
        return
    try:
        db.query(ApiVault).filter(ApiVault.id == vault_id).update(
            {"last_tested_at": datetime.now(timezone.utc).replace(tzinfo=None)},
            synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()


def _persist_test_probe_successes(db, provider: str, result: dict) -> None:
    """Record successful text/vision pings as probe health so header status
    and routing reflect the just-tested key immediately (no stale failures)."""
    rows = []
    for category in ("text", "vision"):
        sub = result.get(category) if isinstance(result.get(category), dict) else {}
        if sub.get("ok") and sub.get("model"):
            lat = float(sub.get("latency_ms") or 0)
            rows.append({
                "provider": provider, "model": sub["model"], "category": category,
                "status": "slow" if lat > ai_router.PROBE_SLOW_THRESHOLD_MS else "working",
                "latency_ms": lat,
                "details": f"{category} ping succeeded via vault test",
            })
    if rows:
        ai_router._persist_probe_results(db, rows)


async def _run_vault_test(db, row, provider: str, api_key: str) -> dict:
    result = await ai_router.test_provider_key(provider, api_key)
    _touch_vault_tested(db, row.id if row else None)
    result["provider"] = provider
    result["message"] = redact(result.get("message", ""))
    return result


@router.post("/vault/test")
async def test_vault(body: VaultTest, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    api_key = (body.api_key or "").strip()
    row = None
    if not api_key and body.vault_id:
        row = db.query(ApiVault).filter(ApiVault.id == body.vault_id).first()
        if row:
            api_key = decrypt_secret(row.encrypted_key)
    if not api_key:
        raise HTTPException(400, "No API key to test (provide api_key or vault_id)")
    return await _run_vault_test(db, row, body.provider, api_key)


@router.post("/vault/{vault_id}/test")
async def test_vault_by_id(vault_id: int, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    row = db.query(ApiVault).filter(ApiVault.id == vault_id).first()
    if not row:
        raise HTTPException(404, "Vault entry not found")
    api_key = decrypt_secret(row.encrypted_key)
    if not api_key:
        return {"ok": False, "status_code": 0, "latency_ms": 0,
                "message": "Stored key could not be decrypted — re-add the key to the vault.", "provider": row.provider}
    return await _run_vault_test(db, row, row.provider, api_key)


@router.post("/vault/test-pipeline")
async def test_pipeline(body: PipelineTest, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    """Live dual-stage pipeline health test: OpenRouter catalog + text/vision
    pings, or NVIDIA model list + live VLM image ping."""
    api_key = (body.api_key or "").strip()
    row = None
    if not api_key and body.vault_id:
        row = db.query(ApiVault).filter(ApiVault.id == body.vault_id).first()
        if row:
            api_key = decrypt_secret(row.encrypted_key)
    if not api_key:
        raise HTTPException(400, "No API key to test (provide api_key or vault_id)")
    if body.provider == "openrouter":
        result = await ai_router.test_openrouter_pipeline(api_key)
    else:
        result = await ai_router.test_nvidia_pipeline(api_key, body.model)
    _touch_vault_tested(db, row.id if row else None)
    _persist_test_probe_successes(db, body.provider, result)
    result["provider"] = body.provider
    result["error"] = redact(result.get("error", ""))
    # Unified tester contract for the Admin Playground key cards (legacy
    # tester keys are preserved alongside): auth badge, per-phase pings,
    # detected-model counts, one human-readable message.
    result.setdefault("auth_valid", bool(result.get("ok")))
    for phase in ("text", "vision"):
        sub = result.get(phase) if isinstance(result.get(phase), dict) else {}
        sub.setdefault("ok", False)
        sub.setdefault("latency_ms", 0.0)
        sub.setdefault("message", "")
        result[phase] = sub
    result.setdefault("models_count", 0)
    result.setdefault("free_models_count", result.get("models_count", 0))
    result["message"] = redact(result.get("message") or result.get("error") or "Pipeline test finished.")
    return result


@router.get("/router-config")
def get_config(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    return _config_dict(_get_or_create_config(db))


@router.put("/router-config")
def update_config(body: RouterConfigUpdate, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    row = _get_or_create_config(db)

    def _apply_stage(provider_field, model_value, fallbacks_raw, kind, set_primary, set_fallbacks):
        provider = ai_router._normalize_provider(provider_field, ("openrouter", "nvidia"), "openrouter")
        defaults = (ai_router.VISION_CHAINS if kind == "vision" else ai_router.SUMMARY_CHAINS).get(
            provider, ai_router.OPENROUTER_VISION_CHAIN)
        head, _ = ai_router.sanitize_chain(provider, model_value, [], defaults)
        structured = ai_router.sanitize_structured_fallbacks(
            provider, head, fallbacks_raw,
            ai_router.default_structured_fallbacks(provider, head, kind))
        set_primary(head)
        set_fallbacks(json.dumps(structured))
        return provider, structured

    # Vision stage (Stage A)
    v_fb_in = body.vision_fallbacks if body.vision_fallbacks is not None else body.vision_fallbacks_json
    if (body.vision_provider is not None or body.vision_model is not None
            or v_fb_in is not None):
        v_prov_raw = body.vision_provider if body.vision_provider is not None else (getattr(row, "vision_provider", None) or "openrouter")
        if v_prov_raw == "offline_only":
            row.vision_provider = "offline_only"
        else:
            v_prov, _ = _apply_stage(
                v_prov_raw, body.vision_model or getattr(row, "vision_model", None),
                v_fb_in if v_fb_in is not None else getattr(row, "vision_fallbacks_json", None),
                "vision",
                lambda v: setattr(row, "vision_model", v), lambda v: setattr(row, "vision_fallbacks_json", v))
            row.vision_provider = v_prov
    # Summary stage (Stage B); legacy fields map onto it
    s_provider_in = body.summary_provider if body.summary_provider is not None else body.active_provider
    s_model_in = body.summary_model if body.summary_model is not None else body.primary_model
    s_fb_in = body.summary_fallbacks if body.summary_fallbacks is not None else (
        body.summary_fallbacks_json if body.summary_fallbacks_json is not None else body.fallback_models_json)
    if s_provider_in is not None or s_model_in is not None or s_fb_in is not None:
        s_prov_raw = s_provider_in if s_provider_in is not None else (getattr(row, "summary_provider", None) or row.active_provider or "openrouter")
        if s_prov_raw == "offline_only":
            # Offline Expert Parity Engine: keep the last good chain stored
            # so re-enabling a provider restores it; routing skips Stage B.
            row.summary_provider = "offline_only"
            row.active_provider = "offline_only"
        else:
            s_prov, s_structured = _apply_stage(
                s_prov_raw,
                s_model_in if s_model_in is not None else (getattr(row, "summary_model", None) or row.primary_model),
                s_fb_in if s_fb_in is not None else (getattr(row, "summary_fallbacks_json", None) or row.fallback_models_json),
                "summary",
                lambda v: setattr(row, "summary_model", v), lambda v: setattr(row, "summary_fallbacks_json", v))
            row.summary_provider = s_prov
            row.active_provider = s_prov
            row.primary_model = row.summary_model
            row.fallback_models_json = json.dumps([f["model"] for f in s_structured])
    if body.vision_enabled is not None:
        row.vision_enabled = body.vision_enabled
    if body.temperature is not None:
        row.temperature = body.temperature
    if body.max_tokens is not None:
        row.max_tokens = body.max_tokens
    if body.regulatory_standard_default is not None:
        row.regulatory_standard_default = body.regulatory_standard_default
    db.commit()
    db.refresh(row)
    return _config_dict(row)


@router.get("/model-catalog")
async def model_catalog(provider: str = Query("openrouter"), vision_only: bool = Query(False),
                        structured_only: bool = Query(False), q: str = Query(""),
                        max_prompt_price: float | None = Query(None),
                        db: Session = Depends(get_db), user: User = Depends(admin_only)):
    def _active_key(prov: str):
        key_row = db.query(ApiVault).filter(ApiVault.provider == prov, ApiVault.is_active == True).order_by(ApiVault.id.desc()).first()  # noqa: E712
        return decrypt_secret(key_row.encrypted_key) if key_row else None

    if provider == "nvidia":
        catalog = await ai_router.fetch_nvidia_catalog(_active_key("nvidia"))
        merged = ai_router.merge_catalogs("nvidia", catalog["models"])
        models = ai_router.annotate_catalog_health(
            ai_router.filter_catalog(merged, vision_only, structured_only, q, max_prompt_price), db)
        return {"source": catalog["source"], "models": models, "count": len(models)}
    if provider in ("all", "both"):
        or_catalog = await ai_router.fetch_openrouter_catalog(_active_key("openrouter"))
        or_models = ai_router.merge_catalogs("openrouter", or_catalog["models"])
        nv_catalog = await ai_router.fetch_nvidia_catalog(_active_key("nvidia"))
        nv_models = ai_router.merge_catalogs("nvidia", nv_catalog["models"])
        combined = ai_router.annotate_catalog_health(
            ai_router.filter_catalog(or_models + nv_models, vision_only, structured_only, q, max_prompt_price), db)
        return {"source": f"{or_catalog['source']}+{nv_catalog['source']}", "models": combined, "count": len(combined)}
    catalog = await ai_router.fetch_openrouter_catalog(_active_key("openrouter"))
    merged = ai_router.merge_catalogs("openrouter", catalog["models"])
    models = ai_router.annotate_catalog_health(
        ai_router.filter_catalog(merged, vision_only, structured_only, q, max_prompt_price), db)
    return {"source": catalog["source"], "models": models, "count": len(models)}


@router.post("/vault/probe-models")
async def probe_models(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    """Probe every registered model (13 OpenRouter free + 4 specified NVIDIA
    vision + discovered NVIDIA models) and cache health in SQLite so catalog
    dropdowns show ● status + latency and routing skips flagged models."""
    return await ai_router.probe_all_models(db)


@router.get("/vault/probe-health")
def probe_health(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    health = ai_router.get_probe_health(db)
    return {"results": sorted(health.values(), key=lambda r: (r.get("provider", ""), r.get("model", ""))),
            "count": len(health)}


@router.post("/arena")
async def arena(body: ArenaRequest, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    from time import perf_counter

    from ..services import fusion_engine, ml_engine, regulatory_engine

    record_source_id = None
    if body.record_id:
        row = db.query(Inspection).filter(Inspection.id == body.record_id).first()
        if not row:
            raise HTTPException(404, "Inspection record not found")
        record_source_id = row.id
        norm = json.loads(row.tabular_inputs_json or "{}")
        reg = json.loads(row.regulatory_output_json or "{}")
        ml = json.loads(row.ml_output_json or "{}")
        cv = json.loads(row.cv_metrics_json or "{}") or None
        fusion = {"water_risk_index": row.fusion_score, "severity": row.severity}
        ctx = {"cv": cv, "ml": ml, "regulatory": reg, "fusion": fusion, "tabular_norm": norm,
               "water_type": row.water_type, "location_label": row.location_label,
               "latitude": row.latitude, "longitude": row.longitude,
               "regulatory_standard": reg.get("standard") or body.regulatory_standard,
               "timestamp": row.created_at.isoformat() if row.created_at else "arena-benchmark"}
    else:
        norm = regulatory_engine.normalize_tabular(body.tabular or {})
        reg = regulatory_engine.evaluate(norm, body.regulatory_standard)
        ml = ml_engine.predict(norm, reg_penalty=reg["penalty_score"])
        fusion = fusion_engine.fuse(None, ml, reg, norm)
        ctx = {"cv": None, "ml": ml, "regulatory": reg, "fusion": fusion, "tabular_norm": norm,
               "water_type": "drinking", "location_label": body.location_label,
               "latitude": None, "longitude": None, "regulatory_standard": body.regulatory_standard,
               "timestamp": "arena-benchmark"}
    specs = body.models[:3]
    if not specs:
        cfg = ai_router._router_config(db)
        specs = [f"{cfg.get('summary_provider')}:{cfg.get('summary_model')}"]
        for fb in cfg.get("summary_fallbacks", [])[:2]:
            specs.append(f"{cfg.get('summary_provider')}:{fb}")
    results = []
    for spec in specs:
        if ":" in spec:
            prov, model = spec.split(":", 1)
        else:
            prov, model = "openrouter", spec
        prov = prov.strip().lower()
        if prov in ("offline", "builtin", "built-in"):
            t0 = perf_counter()
            triage = ai_router.deterministic_fallback_triage(ctx)
            meta = {"provider": "offline", "model_used": "AquaLens Local AI Engine (Offline Parity v2)",
                    "latency_ms": round((perf_counter() - t0) * 1000, 1),
                    "prompt_tokens": 0, "completion_tokens": 0, "schema_valid": True,
                    "fallback_used": False, "error_message": ""}
        else:
            triage, meta = await ai_router.generate_triage(ctx, db=db, user_id=user.id, override_provider=prov, override_model=model.strip())
        results.append({
            "spec": spec, "provider": meta.get("provider"), "model": meta.get("model_used"),
            "latency_ms": meta.get("latency_ms"), "prompt_tokens": meta.get("prompt_tokens"),
            "completion_tokens": meta.get("completion_tokens"), "schema_valid": meta.get("schema_valid"),
            "fallback_used": meta.get("fallback_used"), "error": redact(meta.get("error_message", "") or "")[:300],
            "triage": triage,
        })
    return {"payload_summary": body.payload_summary, "record_id": record_source_id, "results": results}


@router.get("/audit-logs")
def audit_logs(q: str = Query(""), limit: int = Query(200, ge=1, le=500),
               db: Session = Depends(get_db), user: User = Depends(admin_only)):
    query = db.query(AiAuditLog)
    if q:
        like = f"%{q}%"
        query = query.filter((AiAuditLog.provider.like(like)) | (AiAuditLog.model_id.like(like)))
    rows = query.order_by(AiAuditLog.id.desc()).limit(limit).all()
    return [{
        "id": r.id, "inspection_id": r.inspection_id, "user_id": r.user_id, "provider": r.provider,
        "model_id": r.model_id, "latency_ms": r.latency_ms, "prompt_tokens": r.prompt_tokens,
        "completion_tokens": r.completion_tokens, "estimated_cost_usd": r.estimated_cost_usd,
        "schema_valid": r.schema_valid, "fallback_used": r.fallback_used,
        "error_message": redact(r.error_message or ""),
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows]


@router.get("/ledger-health")
def ledger_health(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    health = record_service.verify_chain(db)
    rows = record_service.ordered_records(db)
    health["total_records"] = len(rows)
    health["genesis_hash"] = rows[0].previous_hash if rows else "GENESIS"
    health["tip_hash"] = rows[-1].record_hash if rows else None
    return health


@router.get("/users")
def list_users(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    counts = _inspection_counts(db)
    return [{**user_dict(u), "scans_count": counts.get(u.id, 0)} for u in db.query(User).order_by(User.id).all()]


def _inspection_counts(db: Session) -> dict:
    from sqlalchemy import func

    return {uid: n for uid, n in db.query(Inspection.user_id, func.count(Inspection.id)).group_by(Inspection.user_id).all()}


@router.post("/users", status_code=201)
def create_user(body: AdminUserCreate, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    email = (body.email or "").strip().lower()
    if "@" not in email:
        raise HTTPException(400, "A valid email address is required")
    if len(body.password or "") < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if body.role not in ("admin", "researcher", "citizen"):
        raise HTTPException(400, "Role must be admin, researcher, or citizen")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "A user with this email already exists")
    row = User(email=email, full_name=body.full_name or "", password_hash=hash_password(body.password), role=body.role, is_active=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {**user_dict(row), "scans_count": 0}


@router.patch("/users/{user_id}")
def update_user(user_id: int, payload: dict, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == user.id:
        if payload.get("role") in ("admin", "researcher", "citizen") and payload["role"] != "admin":
            raise HTTPException(400, "You cannot demote your own admin account")
        if payload.get("is_active") is False:
            raise HTTPException(400, "You cannot suspend your own account")
    if payload.get("role") in ("admin", "researcher", "citizen"):
        target.role = payload["role"]
    if "is_active" in payload:
        target.is_active = bool(payload["is_active"])
    db.commit()
    db.refresh(target)
    return {**user_dict(target), "scans_count": _inspection_counts(db).get(target.id, 0)}


def _policy_dict(db, standard: str) -> dict:
    policy = policy_store.get_policy(db)
    name = regulatory_engine.normalize_standard_name(standard)
    return {
        "standard": name,
        "standards": ["WHO", "BIS", "EPA", "CPCB"],
        "default_standard": policy.default_standard if policy else "WHO",
        "enforce_hard_overrides": bool(policy.enforce_hard_overrides) if policy else True,
        "matrix": regulatory_engine.policy_matrix(name, policy_store.thresholds_for(db, name)),
    }


@router.get("/policies")
def get_policies(standard: str = Query(""), db: Session = Depends(get_db), user: User = Depends(admin_only)):
    policy = policy_store.get_policy(db)
    name = standard or (policy.default_standard if policy else "WHO")
    return _policy_dict(db, name)


@router.put("/policies")
def update_policies(body: PolicyUpdate, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    name = regulatory_engine.normalize_standard_name(body.standard)
    policy = policy_store.get_policy(db)
    try:
        all_thresholds = json.loads(policy.thresholds_json or "{}")
    except Exception:
        all_thresholds = {}
    all_thresholds[name] = regulatory_engine.sanitize_overrides(body.thresholds or {})
    policy.thresholds_json = json.dumps(all_thresholds)
    if body.enforce_hard_overrides is not None:
        policy.enforce_hard_overrides = bool(body.enforce_hard_overrides)
    if body.default_standard:
        new_default = regulatory_engine.normalize_standard_name(body.default_standard)
        policy.default_standard = new_default
        cfg = _get_or_create_config(db)
        cfg.regulatory_standard_default = new_default
        db.add(cfg)
    db.commit()
    db.refresh(policy)
    return _policy_dict(db, name)

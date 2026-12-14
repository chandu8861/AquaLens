import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text, UniqueConstraint

from .database import Base


def _now():
    return datetime.now(timezone.utc)


def _uuid():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), default="")
    password_hash = Column(String, nullable=False)
    role = Column(String(32), default="citizen", index=True)  # admin|researcher|citizen
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_now)


class ApiVault(Base):
    __tablename__ = "api_vault"
    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(32), index=True, nullable=False)  # openrouter|nvidia
    label = Column(String(255), default="")
    encrypted_key = Column(Text, nullable=False)
    masked_key = Column(String(64), default="")
    is_active = Column(Boolean, default=True)
    created_by = Column(String(255), default="")
    last_tested_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_now)


class RouterConfig(Base):
    __tablename__ = "router_config"
    id = Column(Integer, primary_key=True, index=True)
    active_provider = Column(String(32), default="openrouter")
    primary_model = Column(String(255), default="google/gemma-4-31b-it:free")
    fallback_models_json = Column(Text, default="[]")
    # Dual-stage free pipeline (Stage A vision / Stage B summary)
    vision_provider = Column(String(32), default="openrouter")  # openrouter|nvidia|offline_only
    vision_model = Column(String(255), default="google/gemma-4-26b-a4b-it:free")
    vision_fallbacks_json = Column(Text, default='["google/gemma-4-31b-it:free", "openrouter/free"]')
    summary_provider = Column(String(32), default="openrouter")
    summary_model = Column(String(255), default="google/gemma-4-31b-it:free")
    summary_fallbacks_json = Column(Text, default='["google/gemma-4-26b-a4b-it:free", "openrouter/free"]')
    vision_enabled = Column(Boolean, default=True)
    temperature = Column(Float, default=0.2)
    max_tokens = Column(Integer, default=1400)
    regulatory_standard_default = Column(String(16), default="WHO")
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class ModelProbeResult(Base):
    """Latest live health/latency probe per (provider, model). Flagged
    'unavailable' models are marked [Unavailable] in dropdowns and skipped
    during live routing."""
    __tablename__ = "model_probe_results"
    __table_args__ = (UniqueConstraint("provider", "model_id", name="uq_probe_provider_model"),)
    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(32), index=True, nullable=False)
    model_id = Column(String(255), index=True, nullable=False)
    category = Column(String(32), default="text")  # vision|summary|specialized|text
    status = Column(String(32), default="unknown", index=True)  # working|slow|rate_limited|unavailable|non_chat|error|skipped_no_key
    latency_ms = Column(Float, nullable=True)
    details = Column(Text, default="")
    probed_at = Column(DateTime, default=_now, onupdate=_now)


class PolicyConfig(Base):
    __tablename__ = "policy_config"
    id = Column(Integer, primary_key=True, index=True)
    default_standard = Column(String(16), default="WHO")
    enforce_hard_overrides = Column(Boolean, default=True)
    # {standard: {parameter: {acceptable_max|permissible_max|critical|acceptable_min|acceptable|critical_low|critical_high: number}}}
    thresholds_json = Column(Text, default="{}")
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class Inspection(Base):
    __tablename__ = "inspections"
    id = Column(String(36), primary_key=True, default=_uuid, index=True)
    user_id = Column(Integer, index=True, nullable=True)
    source_origin = Column(String(32), default="live_scan", index=True)  # seeded_baseline | live_scan
    source_name = Column(String(255), default="")
    water_type = Column(String(32), default="drinking")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    location_label = Column(String(500), default="")
    image_path = Column(String, nullable=True)
    overlay_path = Column(String, nullable=True)
    image_sha256 = Column(String(64), nullable=True)
    cv_metrics_json = Column(Text, default="{}")
    tabular_inputs_json = Column(Text, default="{}")
    ml_output_json = Column(Text, default="{}")
    regulatory_output_json = Column(Text, default="{}")
    fusion_score = Column(Float, default=0.0)
    severity = Column(String(16), default="SAFE", index=True)
    data_completeness = Column(Float, default=0.0)
    triage_json = Column(Text, default="{}")
    model_used = Column(String(255), default="AquaLens Local AI Engine (Offline Parity v2)")
    payload_hash = Column(String(64), default="")
    previous_hash = Column(String(64), default="GENESIS")
    record_hash = Column(String(64), default="", index=True)
    created_at = Column(DateTime, default=_now, index=True)


class CivicEscalation(Base):
    __tablename__ = "civic_escalations"
    id = Column(Integer, primary_key=True, index=True)
    inspection_id = Column(String(36), index=True, nullable=False)
    submitted_by = Column(String(255), default="")
    target_authority = Column(String(500), default="")
    status = Column(String(32), default="OPEN", index=True)  # OPEN|ACKNOWLEDGED|INVESTIGATING|RESOLVED
    priority = Column(String(16), default="P2")
    notes = Column(Text, default="")
    letter_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)


class AiAuditLog(Base):
    __tablename__ = "ai_audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    inspection_id = Column(String(36), nullable=True, index=True)
    user_id = Column(Integer, nullable=True)
    provider = Column(String(32), default="")
    model_id = Column(String(255), default="")
    latency_ms = Column(Float, default=0.0)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    estimated_cost_usd = Column(Float, default=0.0)
    schema_valid = Column(Boolean, default=False)
    fallback_used = Column(Boolean, default=False)
    error_message = Column(Text, default="")
    created_at = Column(DateTime, default=_now, index=True)

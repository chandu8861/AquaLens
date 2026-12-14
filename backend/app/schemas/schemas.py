from typing import Any, Literal

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


class SimulateRequest(BaseModel):
    tabular: dict[str, Any] = Field(default_factory=dict)
    regulatory_standard: str = "WHO"
    water_type: str = "drinking"
    has_image: bool = False
    cv_metrics: dict[str, Any] | None = None


class StandardsCompareRequest(BaseModel):
    tabular: dict[str, Any] = Field(default_factory=dict)


class VaultCreate(BaseModel):
    provider: Literal["openrouter", "nvidia"]
    label: str = ""
    api_key: str


class VaultTest(BaseModel):
    provider: Literal["openrouter", "nvidia"]
    vault_id: int | None = None
    api_key: str | None = None


class RouterConfigUpdate(BaseModel):
    active_provider: str | None = None
    primary_model: str | None = None
    # Legacy string storage still accepted; structured [{provider, model}]
    # lists (or JSON strings of them) are the canonical new format.
    fallback_models_json: str | list[Any] | None = None
    vision_provider: str | None = None
    vision_model: str | None = None
    vision_fallbacks_json: str | list[Any] | None = None
    vision_fallbacks: list[Any] | None = None
    summary_provider: str | None = None
    summary_model: str | None = None
    summary_fallbacks_json: str | list[Any] | None = None
    summary_fallbacks: list[Any] | None = None
    vision_enabled: bool | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    regulatory_standard_default: str | None = None


class PipelineTest(BaseModel):
    provider: Literal["openrouter", "nvidia"]
    vault_id: int | None = None
    api_key: str | None = None
    model: str | None = None


class CivicCreate(BaseModel):
    inspection_id: str
    target_authority: str = "Local Municipal Water Board / State Pollution Control Board"
    priority: str = "P2"
    notes: str = ""


class CivicUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None
    priority: str | None = None
    target_authority: str | None = None


class AdminUserCreate(BaseModel):
    email: str
    password: str
    full_name: str = ""
    role: str = "citizen"


class PolicyUpdate(BaseModel):
    standard: str = "WHO"
    default_standard: str | None = None
    enforce_hard_overrides: bool | None = None
    thresholds: dict[str, Any] = Field(default_factory=dict)


class ArenaRequest(BaseModel):
    payload_summary: str = "Groundwater sample near Bengaluru: pH 6.2, turbidity 18 NTU, nitrate 62 mg/L, FUI 13."
    models: list[str] = Field(default_factory=list)  # each "provider:model_id"
    tabular: dict[str, Any] = Field(default_factory=dict)
    regulatory_standard: str = "WHO"
    location_label: str = "Bengaluru test site"
    record_id: str | None = None

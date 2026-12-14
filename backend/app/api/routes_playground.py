"""Admin Pipeline Playground routes: 4-stage diagnostic + Online-vs-Offline
benchmark. Admin-only; no inspection record is persisted."""

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..core.security import require_roles
from ..db.database import get_db
from ..db.models import User
from ..services import playground_service

router = APIRouter(prefix="/admin", tags=["admin-playground"])
admin_only = require_roles("admin")


def _parse_tabular_json(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except Exception:
        raise HTTPException(400, "tabular_json must be a JSON object of chemical overrides")
    if not isinstance(parsed, dict):
        raise HTTPException(400, "tabular_json must be a JSON object of chemical overrides")
    return parsed


@router.get("/playground/samples")
def playground_samples(user: User = Depends(admin_only)):
    return {"samples": playground_service.samples_catalog()}


@router.post("/playground/run")
async def playground_run(
    mode: str = Form("offline"),
    sample_id: str = Form(""),
    tabular_json: str | None = Form(None),
    standard: str = Form("WHO"),
    image: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(admin_only),
):
    tabular = _parse_tabular_json(tabular_json)
    if image is not None:
        data = await image.read()
        if not data:
            raise HTTPException(400, "Empty image upload")
        resolved_id, label = "custom", "Custom upload"
    elif sample_id:
        sample = playground_service.get_sample(sample_id)
        if sample is None:
            raise HTTPException(404, f"Unknown playground sample: {sample_id}")
        data = playground_service.sample_image_bytes(sample_id)
        if data is None:
            raise HTTPException(404, "Playground sample image missing on server")
        resolved_id, label = sample["id"], sample["label"]
    else:
        raise HTTPException(400, "Provide either a playground sample_id or an image upload")
    try:
        return await playground_service.run_diagnostic(
            data, tabular_raw=tabular, standard=standard or "WHO", mode=mode,
            db=db, sample_id=resolved_id, sample_label=label)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/playground/benchmark")
async def playground_benchmark(
    tabular_json: str | None = Form(None),
    standard: str = Form("WHO"),
    db: Session = Depends(get_db),
    user: User = Depends(admin_only),
):
    tabular = _parse_tabular_json(tabular_json)
    return await playground_service.run_benchmark(db=db, tabular_raw=tabular, standard=standard or "WHO")

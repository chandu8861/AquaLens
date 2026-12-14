import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..core.security import get_current_user_dep, require_roles
from ..db.database import get_db
from ..db.models import CivicEscalation, Inspection, User
from ..schemas.schemas import CivicCreate, CivicUpdate
from .helpers import loads

router = APIRouter(prefix="/civic", tags=["civic"])

VALID_STATUSES = ("OPEN", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED")
_STATUS_ALIASES = {"IN_PROGRESS": "INVESTIGATING"}


def ticket_dict(row: CivicEscalation) -> dict:
    return {
        "id": row.id, "inspection_id": row.inspection_id, "submitted_by": row.submitted_by,
        "target_authority": row.target_authority, "status": row.status, "priority": row.priority,
        "notes": row.notes, "letter": loads(row.letter_json),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.post("", status_code=201)
def create_ticket(body: CivicCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    inspection = db.query(Inspection).filter(Inspection.id == body.inspection_id).first()
    if not inspection:
        raise HTTPException(404, "Inspection not found")
    triage = loads(inspection.triage_json)
    letter = triage.get("civic_escalation_letter") or {
        "subject": f"Urgent Water Quality Alert — {inspection.location_label or 'field location'}",
        "target_authority": body.target_authority,
        "formal_body": f"AquaLens verified inspection {inspection.id} recorded severity {inspection.severity} (WRI {inspection.fusion_score}/100). Please investigate.",
    }
    priority = body.priority
    if inspection.severity == "CRITICAL" and priority == "P2":
        priority = "P1"
    row = CivicEscalation(
        inspection_id=inspection.id, submitted_by=user.email,
        target_authority=letter.get("target_authority") or body.target_authority,
        status="OPEN", priority=priority, notes=body.notes,
        letter_json=json.dumps(letter),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ticket_dict(row)


@router.get("")
def list_tickets(db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    rows = db.query(CivicEscalation).order_by(CivicEscalation.created_at.desc()).limit(200).all()
    return [ticket_dict(r) for r in rows]


@router.get("/{ticket_id}")
def get_ticket(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user_dep)):
    row = db.query(CivicEscalation).filter(CivicEscalation.id == ticket_id).first()
    if not row:
        raise HTTPException(404, "Ticket not found")
    return ticket_dict(row)


@router.patch("/{ticket_id}")
def update_ticket(ticket_id: int, body: CivicUpdate, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("admin", "researcher"))):
    row = db.query(CivicEscalation).filter(CivicEscalation.id == ticket_id).first()
    if not row:
        raise HTTPException(404, "Ticket not found")
    if body.status is not None:
        normalized = _STATUS_ALIASES.get(body.status, body.status)
        if normalized not in VALID_STATUSES:
            raise HTTPException(400, f"Status must be one of {VALID_STATUSES}")
        row.status = normalized
    if body.notes is not None:
        row.notes = body.notes
    if body.priority is not None:
        row.priority = body.priority
    if body.target_authority is not None and body.target_authority.strip():
        row.target_authority = body.target_authority.strip()
        letter = loads(row.letter_json)
        letter["target_authority"] = row.target_authority
        row.letter_json = json.dumps(letter)
    db.commit()
    db.refresh(row)
    return ticket_dict(row)

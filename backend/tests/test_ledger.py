from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.ledger import build_hashes, verify_records
from app.db.database import Base
from app.db.models import Inspection  # noqa: F401  (registers tables)
from app.services import record_service


def _payload(i, turbidity):
    return {
        "image_sha256": None, "cv_metrics": {"cv_risk_score": float(i)},
        "tabular_inputs": {"Turbidity": turbidity}, "ml_output": {"potability_probability": 0.5},
        "regulatory_output": {"penalty_score": 0.0}, "fusion_score": float(i * 10),
        "severity": "SAFE", "water_type": "drinking", "latitude": 12.9, "longitude": 77.6,
        "location_label": f"site {i}", "model_used": "test", "created_at": f"2026-01-01T00:0{i}:00",
    }


def test_pure_chain_valid_then_tamper_detected():
    records = []
    prev = "GENESIS"
    for i in (1, 2, 3):
        payload = _payload(i, i * 2)
        payload_hash, record_hash = build_hashes(payload, prev)
        records.append({"id": f"r{i}", "payload": payload, "payload_hash": payload_hash,
                        "previous_hash": prev, "record_hash": record_hash})
        prev = record_hash
    assert verify_records(records)["valid"] is True
    # Mutate one numeric field (payload) without updating stored hashes
    records[1]["payload"]["tabular_inputs"]["Turbidity"] = 999
    result = verify_records(records)
    assert result["valid"] is False
    assert result["broken_at"] == "r2"


def test_db_chain_insert_and_mutation():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    ids = []
    base = datetime(2026, 1, 1, 9, 0, 0)
    for i in (1, 2, 3):
        row = record_service.create_record(
            session, user_id=1, water_type="drinking", latitude=12.9, longitude=77.6,
            location_label=f"ledger site {i}", cv_metrics={"cv_risk_score": float(i)},
            tabular_inputs={"Turbidity": float(i)}, ml_output={"potability_probability": 0.5},
            regulatory_output={"penalty_score": 0.0}, fusion_score=float(i * 10), severity="SAFE",
            data_completeness=0.1, triage={}, model_used="test-model",
            created_at=base + timedelta(minutes=i),
        )
        ids.append(row.id)
    assert record_service.verify_chain(session)["valid"] is True
    victim = session.query(Inspection).filter(Inspection.id == ids[1]).first()
    victim.fusion_score = 999.0  # direct mutation in storage
    session.commit()
    result = record_service.verify_chain(session)
    assert result["valid"] is False
    assert result["broken_at"] == ids[1]
    session.close()

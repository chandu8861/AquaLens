"""Seed demo users (3 roles), router config, 18 hash-chained regional baseline inspections, 8 civic tickets.

Every seeded record is computed live through the real CV, regulatory, ML and fusion
engines and sealed into the SHA-256 ledger from GENESIS. Timestamps are anchored
strictly in the past (never after ``now - 2h``) and spread over the last 14 days.

Usage:
    python -m app.db.seed            seed only if empty (used by app lifespan)
    python -m app.db.seed --reset    wipe all tables and reseed the regional baseline
"""

import argparse
import json
from datetime import datetime, timedelta, timezone

from ..core.security import hash_password
from ..db.database import SessionLocal
from ..db.models import AiAuditLog, ApiVault, CivicEscalation, Inspection, RouterConfig, User
from ..services import cv_engine, fusion_engine, ml_engine, record_service, regulatory_engine

DEMO_USERS = [
    ("admin@aqualens.local", "Admin@123", "AquaLens Administrator", "admin"),
    ("researcher@aqualens.local", "Research@123", "Dr. Meera Rao — Researcher", "researcher"),
    ("citizen@aqualens.local", "Citizen@123", "Community Citizen", "citizen"),
]

STANDARD_LABELS = {
    "WHO": "WHO GDWQ",
    "BIS": "BIS IS 10500:2012",
    "EPA": "US EPA NPDWR",
    "CPCB": "CPCB designated-best-use",
}

# (label, lat, lng, water_type, tabular, cv_kind, standard, domain_note, days_ago, hour, minute)
# Tabular values are physically consistent: Solids is enforced in _seed_all as
# round(0.65 x Conductivity), and pH / DO / Turbidity pair realistically with the CV kind.
SEED_SITES = [
    ("Cauvery Municipal Tap, Indiranagar, Bengaluru", 12.9784, 77.6408, "drinking",
     {"ph": 7.3, "Turbidity": 0.8, "Hardness": 145, "Conductivity": 480, "Chloramines": 1.8, "Dissolved_Oxygen": 6.9},
     "clear", "BIS",
     "BWSSB Cauvery-fed municipal supply with residual chlorination present and turbidity well within the BIS acceptable limit.",
     1, 9, 20),
    ("Municipal Tap, Jayanagar, Bengaluru", 12.9308, 77.5830, "drinking",
     {"ph": 7.2, "Turbidity": 0.6, "Hardness": 135, "Conductivity": 420, "Chloramines": 1.5, "Dissolved_Oxygen": 7.0},
     "clear", "BIS",
     "South Bengaluru BWSSB tap with low mineral load, consistent with treated Cauvery water after distribution.",
     3, 7, 45),
    ("Sankey Tank treated supply, Bengaluru", 13.0115, 77.5730, "surface",
     {"ph": 7.4, "Turbidity": 2.1, "Conductivity": 580, "Hardness": 170, "Dissolved_Oxygen": 6.8, "Nitrate": 12},
     "clear", "WHO",
     "Treated lake supply downstream of Sankey Tank aeration, with healthy dissolved oxygen and low nitrate.",
     6, 11, 10),
    ("Borewell, Whitefield, Bengaluru", 12.9698, 77.7499, "groundwater",
     {"ph": 7.6, "Turbidity": 0.9, "Conductivity": 700, "Hardness": 190, "Fluoride": 1.1, "Dissolved_Oxygen": 6.5},
     "clear", "WHO",
     "Whitefield borewell drawing from a moderately mineralised aquifer; fluoride sits below the WHO guideline value.",
     9, 16, 30),
    ("Hill Spring, Shillong", 25.5788, 91.8933, "surface",
     {"ph": 6.8, "Turbidity": 1.0, "Conductivity": 240, "Hardness": 65, "Dissolved_Oxygen": 7.6, "Nitrate": 4},
     "clear", "CPCB",
     "Forested hill spring near Shillong with very low dissolved solids and no industrial influence.",
     12, 8, 15),
    ("Lake Pichola Shore, Udaipur", 24.5760, 73.6780, "surface",
     {"ph": 7.0, "Turbidity": 5, "Conductivity": 1060, "Hardness": 205, "Dissolved_Oxygen": 5.2, "Nitrate": 38},
     "turbid", "WHO",
     "Pichola shoreline during tourist-season runoff; moderate turbidity and nitrate approaching the WHO guideline.",
     4, 17, 40),
    ("Godavari Ghats, Nashik", 19.9930, 73.8080, "surface",
     {"ph": 7.2, "Turbidity": 4, "Conductivity": 830, "Fluoride": 1.2, "Nitrate": 33, "Dissolved_Oxygen": 5.8},
     "clear", "CPCB",
     "Godavari ghats intake at Nashik after light upstream rain; sediment load elevated but chemistry within CPCB designated-best-use class.",
     10, 6, 50),
    ("Ulsoor Lake North Pier, Bengaluru", 12.9850, 77.6130, "surface",
     {"ph": 7.0, "Turbidity": 4.6, "Conductivity": 980, "Hardness": 200, "Dissolved_Oxygen": 5.4, "Nitrate": 36},
     "turbid", "WHO",
     "Ulsoor Lake north pier with early algal tint and elevated nitrate from surrounding storm drains.",
     2, 15, 25),
    ("Varthur Lake Outflow, Bengaluru", 12.9370, 77.7450, "surface",
     {"ph": 6.6, "Turbidity": 6, "Conductivity": 1075, "Nitrate": 44, "Organic_carbon": 2.6, "Dissolved_Oxygen": 5.1},
     "turbid", "CPCB",
     "Varthur outflow receiving mixed sewage and lake discharge; nitrate is approaching the 45 mg/L BIS limit.",
     7, 13, 5),
    ("Hussain Sagar East Shore, Hyderabad", 17.4230, 78.4740, "surface",
     {"ph": 6.8, "Turbidity": 6, "Conductivity": 1050, "Hardness": 260, "Chloride": 280, "Dissolved_Oxygen": 5.0},
     "turbid", "CPCB",
     "Hussain Sagar east shore with high chloride and hardness from urban inflow and evaporation-driven concentration.",
     5, 10, 35),
    ("Yamuna River, Wazirabad Intake, Delhi", 28.7040, 77.2280, "surface",
     {"ph": 6.9, "Turbidity": 7, "Conductivity": 1100, "Nitrate": 44, "Trihalomethanes": 95, "Dissolved_Oxygen": 4.8},
     "turbid", "CPCB",
     "Yamuna intake at Wazirabad upstream of Delhi; elevated trihalomethanes reflect the chlorinated wastewater load.",
     8, 18, 15),
    ("Bellandur Lake Outflow, Bengaluru", 12.9235, 77.6572, "surface",
     {"ph": 6.7, "Turbidity": 5.5, "Conductivity": 950, "Organic_carbon": 2.4, "Sulfate": 300, "Dissolved_Oxygen": 4.2},
     "algal", "CPCB",
     "Bellandur outflow below the froth zone; algal growth signals nutrient-rich treated-sewage discharge.",
     3, 14, 50),
    ("Bellandur Lake Inflow, Bengaluru", 12.9100, 77.6690, "surface",
     {"ph": 6.1, "Turbidity": 42, "Conductivity": 3300, "Nitrate": 68, "Organic_carbon": 8.5, "Dissolved_Oxygen": 2.1, "Chloride": 420},
     "algal", "CPCB",
     "Bellandur inflow drain carrying untreated sewage and industrial effluent; dissolved oxygen has collapsed and solids are extreme.",
     1, 7, 30),
    ("Borewell, Peenya Industrial Belt, Bengaluru", 13.0550, 77.5200, "groundwater",
     {"ph": 5.8, "Conductivity": 2900, "Arsenic": 0.04, "Iron": 1.8, "Hardness": 520, "Dissolved_Oxygen": 3.9, "Chloride": 310},
     "clear", "BIS",
     "Peenya industrial-belt borewell with acidic pH, arsenic above the 0.01 mg/L no-relaxation limit and iron fouling.",
     4, 9, 10),
    ("Coastal Borewell, Ennore, Chennai", 13.2120, 80.3190, "groundwater",
     {"ph": 7.7, "Turbidity": 9, "Conductivity": 3760, "Chloride": 1250, "Hardness": 640, "Dissolved_Oxygen": 6.2},
     "clear", "BIS",
     "Ennore coastal aquifer with seawater intrusion; chloride and total dissolved solids far beyond BIS permissible limits.",
     6, 16, 45),
    ("Hebbal Lake Inflow, Bengaluru", 13.0450, 77.6000, "surface",
     {"ph": 6.4, "Turbidity": 28, "Conductivity": 2600, "Nitrate": 58, "Organic_carbon": 6.2, "Dissolved_Oxygen": 2.8, "Chloride": 390},
     "algal", "CPCB",
     "Hebbal inflow from the Nagavara valley sewage channel; dense algal bloom with nitrate well above limits.",
     2, 11, 55),
    ("Handpump, Rural Bihar (Alluvial Plain)", 25.5941, 85.1376, "groundwater",
     {"ph": 7.9, "Conductivity": 1170, "Hardness": 340, "Fluoride": 1.8, "Iron": 2.4, "Arsenic": 0.02, "Dissolved_Oxygen": 5.6},
     "clear", "BIS",
     "Rural handpump in the Bihar alluvial plain; fluoride and arsenic both exceed safe limits typical of Ganga-basin aquifers.",
     11, 12, 20),
    ("Industrial Drain, Ludhiana", 30.9000, 75.8570, "surface",
     {"ph": 6.3, "Turbidity": 24, "Conductivity": 2690, "Nitrate": 57, "Organic_carbon": 6.8, "Arsenic": 0.055, "Iron": 1.4, "Dissolved_Oxygen": 3.2},
     "turbid", "CPCB",
     "Industrial drain near Ludhiana carrying dye and metal-bearing effluent; arsenic and organic load are critical.",
     0, 10, 15),
]

# (site_label substring, authority, status, priority, note, created_delay_h, updated_delay_h)
SEED_CIVIC = [
    ("Bellandur Lake Inflow", "Karnataka State Pollution Control Board (KSPCB) / BWSSB Vigilance", "OPEN", "P1",
     "Foaming inflow with sewage odour reported by morning walkers; request source tracing of the inflow drain.", 3, 3),
    ("Peenya Industrial Belt", "Karnataka State Pollution Control Board (KSPCB)", "OPEN", "P1",
     "Arsenic above the critical limit in a drinking-water borewell; restrict use pending lab confirmation.", 5, 5),
    ("Varthur Lake Outflow", "Bangalore Water Supply and Sewerage Board (BWSSB)", "ACKNOWLEDGED", "P2",
     "Authority acknowledged; foam and odour complaints forwarded to the lake-zone enforcement cell.", 2, 26),
    ("Yamuna River, Wazirabad", "Central Pollution Control Board (CPCB) / Delhi Jal Board", "ACKNOWLEDGED", "P2",
     "Escalation acknowledged by the CPCB regional office; confirmatory sampling scheduled.", 4, 50),
    ("Ennore", "Chennai Metropolitan Water Supply and Sewerage Board (Chennai MetroWater)", "INVESTIGATING", "P1",
     "Salinity-intrusion investigation under way; alternative supply tankers requested for affected streets.", 6, 30),
    ("Bellandur Lake Outflow", "Karnataka State Pollution Control Board (KSPCB)", "INVESTIGATING", "P2",
     "Industrial discharge inspection in progress at the outfall drain.", 3, 20),
    ("Hussain Sagar East", "Hyderabad Metropolitan Water Supply and Sewerage Board (HMWSSB)", "RESOLVED", "P2",
     "Illegal drain connection sealed; post-remediation sample returned within limits.", 4, 58),
    ("Godavari Ghats", "Maharashtra Pollution Control Board (MPCB)", "RESOLVED", "P3",
     "Seasonal turbidity spike cleared after upstream rainfall; advisory lifted after re-test.", 3, 91),
]


def _synthetic_image(kind: str):
    """Deterministic BGR test image per CV kind (mirrors static sample generators)."""
    import cv2
    import numpy as np

    img = np.zeros((480, 640, 3), dtype=np.uint8)
    if kind == "clear":
        for y in range(480):
            t = y / 480
            img[y, :] = (235 - int(25 * t), 188 - int(18 * t), 118 - int(12 * t))
        for i in range(40):
            yy = 30 + i * 11
            cv2.ellipse(img, (320, yy), (260, 26), 0, 200, 340, (210, 225, 235), 1)
        cv2.rectangle(img, (0, 430), (640, 480), (190, 210, 225), -1)
    elif kind == "algal":
        rng = np.random.default_rng(7)
        for y in range(480):
            t = y / 480
            img[y, :] = (60 - int(15 * t), 150 - int(20 * t), 45)
        for _ in range(260):
            cx, cy = int(rng.integers(0, 640)), int(rng.integers(0, 480))
            r = int(rng.integers(6, 34))
            color = (int(rng.integers(30, 80)), int(rng.integers(150, 210)), int(rng.integers(30, 80)))
            cv2.circle(img, (cx, cy), r, color, -1)
        noise = rng.normal(0, 8, img.shape)
        img = np.clip(img.astype(float) + noise, 0, 255).astype(np.uint8)
    else:  # turbid
        rng = np.random.default_rng(11)
        for y in range(480):
            t = y / 480
            img[y, :] = (75 + int(40 * t), 110 + int(30 * t), 150 + int(30 * t))
        for _ in range(500):
            cx, cy = int(rng.integers(0, 640)), int(rng.integers(0, 480))
            r = int(rng.integers(2, 10))
            shade = int(rng.integers(90, 180))
            cv2.circle(img, (cx, cy), r, (shade - 30, shade, shade + 35), -1)
        noise = rng.normal(0, 10, img.shape)
        img = np.clip(img.astype(float) + noise, 0, 255).astype(np.uint8)
    return img


def _site_timestamps(anchor: datetime) -> list[datetime]:
    """Past-only timestamps for SEED_SITES, strictly increasing, all before anchor (now - 2h)."""
    stamps = []
    for site in SEED_SITES:
        days_ago, hour, minute = site[8], site[9], site[10]
        day = (anchor - timedelta(days=days_ago)).date()
        stamps.append(datetime(day.year, day.month, day.day, hour, minute))
    cap = anchor - timedelta(hours=1)
    stamps = [min(s, cap) for s in stamps]
    stamps.sort()
    for i in range(len(stamps) - 2, -1, -1):
        if stamps[i] >= stamps[i + 1]:
            stamps[i] = stamps[i + 1] - timedelta(minutes=37)
    return stamps


def _site_summary(label, standard, norm, reg, fusion, note) -> tuple[str, list[str]]:
    def fmt(key, suffix=""):
        v = norm.get(key)
        return f"{v:g}{suffix}" if isinstance(v, (int, float)) else None

    parts = []
    if norm.get("ph") is not None:
        parts.append(f"pH {fmt('ph')}")
    if norm.get("Turbidity") is not None:
        parts.append(f"turbidity {fmt('Turbidity', ' NTU')}")
    ec = norm.get("Conductivity")
    if ec:
        parts.append(f"TDS {fmt('Solids', ' mg/L')} at conductivity {fmt('Conductivity', ' µS/cm')}")
    for key, unit in (("Nitrate", " mg/L"), ("Arsenic", " mg/L"), ("Fluoride", " mg/L"),
                      ("Chloride", " mg/L"), ("Dissolved_Oxygen", " mg/L"), ("Iron", " mg/L")):
        if norm.get(key) is not None:
            parts.append(f"{key.lower()} {fmt(key, unit)}")
    violations = reg.get("violations") or []
    std_label = STANDARD_LABELS.get(standard, standard)
    summary = (
        f"{note} Measured: {', '.join(parts)}. Scored under {std_label}: "
        f"Water Risk Index {fusion['water_risk_index']}/100 ({fusion['severity']}) "
        f"with {len(violations)} regulatory exceedance(s)."
    )
    citations = [
        f"TDS/conductivity ratio {norm.get('Solids', 0) / ec:.2f} for EC {ec:g} µS/cm" if ec else f"{std_label} limit check",
        f"{std_label}: {len(violations)} exceedance(s) at inspection time",
        f"Fusion mode: {fusion.get('mode_label', 'fused analysis')}",
    ]
    return summary, citations


def _seed_all(db) -> dict:
    for email, password, name, role in DEMO_USERS:
        db.add(User(email=email, full_name=name, password_hash=hash_password(password), role=role, is_active=True))
    db.commit()
    if not db.query(RouterConfig).first():
        db.add(RouterConfig(
            active_provider="openrouter", primary_model="google/gemma-4-31b-it:free",
            fallback_models_json=json.dumps(["google/gemma-4-26b-a4b-it:free", "openrouter/free"]),
            vision_provider="openrouter", vision_model="google/gemma-4-26b-a4b-it:free",
            vision_fallbacks_json=json.dumps(["google/gemma-4-31b-it:free", "openrouter/free"]),
            summary_provider="openrouter", summary_model="google/gemma-4-31b-it:free",
            summary_fallbacks_json=json.dumps(["google/gemma-4-26b-a4b-it:free", "openrouter/free"]),
            vision_enabled=True, temperature=0.2, max_tokens=1400, regulatory_standard_default="WHO"))
        db.commit()
    citizen = db.query(User).filter(User.email == "citizen@aqualens.local").first()
    anchor = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
    stamps = _site_timestamps(anchor)
    order = sorted(range(len(SEED_SITES)), key=lambda i: stamps[i])
    created: dict[str, object] = {}
    severity_counts: dict[str, int] = {}
    for idx in order:
        label, lat, lng, wtype, tabular, kind, standard, note = SEED_SITES[idx][:8]
        tabular = dict(tabular)
        ec = tabular.get("Conductivity")
        if ec:
            tabular["Solids"] = int(round(float(ec) * 0.65))
        norm = regulatory_engine.normalize_tabular(tabular)
        reg = regulatory_engine.evaluate(norm, standard)
        ml = ml_engine.predict(norm, reg_penalty=reg["penalty_score"])
        cv = cv_engine.analyze_array(_synthetic_image(kind))
        cv.pop("overlay_base64", None)
        fusion = fusion_engine.fuse(cv, ml, reg, norm)
        severity_counts[fusion["severity"]] = severity_counts.get(fusion["severity"], 0) + 1
        summary, citations = _site_summary(label, standard, norm, reg, fusion, note)
        row = record_service.create_record(
            db, user_id=citizen.id if citizen else None, source_name=f"seed:{kind}",
            source_origin="seeded_baseline",
            water_type=wtype, latitude=lat, longitude=lng, location_label=label,
            image_sha256=None, cv_metrics=cv, tabular_inputs=norm, ml_output=ml,
            regulatory_output=reg, fusion_score=fusion["water_risk_index"], severity=fusion["severity"],
            data_completeness=ml.get("data_completeness", 0.0),
            triage={"severity": fusion["severity"], "executive_summary": summary,
                    "empirical_citations": citations},
            model_used="AquaLens Local AI Engine (Offline Parity v2)", created_at=stamps[idx],
        )
        created[label] = row
    for match, authority, status, priority, note, created_delay_h, updated_delay_h in SEED_CIVIC:
        row = next((r for lbl, r in created.items() if match in lbl), None)
        if row is None:
            continue
        t_created = row.created_at + timedelta(hours=created_delay_h)
        t_updated = row.created_at + timedelta(hours=updated_delay_h)
        db.add(CivicEscalation(
            inspection_id=row.id, submitted_by="citizen@aqualens.local",
            target_authority=authority, status=status, priority=priority, notes=note,
            letter_json=json.dumps({
                "subject": f"Water Quality Escalation — {row.location_label}",
                "target_authority": authority,
                "formal_body": f"AquaLens verified inspection recorded severity {row.severity} "
                               f"(WRI {row.fusion_score}/100). Please investigate and respond.",
            }),
            created_at=t_created,
            updated_at=t_updated,
        ))
    db.commit()
    return severity_counts


def seed_if_empty(db=None) -> None:
    own_session = db is None
    if own_session:
        db = SessionLocal()
    try:
        if db.query(User).first() is not None:
            return
        _seed_all(db)
    finally:
        if own_session:
            db.close()


def reset_and_seed(db) -> dict:
    for model in (CivicEscalation, AiAuditLog, Inspection, ApiVault, RouterConfig, User):
        db.query(model).delete(synchronize_session=False)
    db.commit()
    return _seed_all(db)


if __name__ == "__main__":
    from ..db.database import init_db

    parser = argparse.ArgumentParser(description="AquaLens database seeding")
    parser.add_argument("--reset", action="store_true", help="wipe all tables and reseed the regional baseline")
    args = parser.parse_args()

    init_db()
    session = SessionLocal()
    try:
        if args.reset:
            counts = reset_and_seed(session)
            print(f"Reset + seed complete. Severity distribution: {counts}")
        else:
            seed_if_empty(session)
            print("Seed complete")
    finally:
        session.close()

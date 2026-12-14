#!/usr/bin/env python3
"""Generate the three ready-to-upload AquaLens CSV datasets.

All rows are physically consistent: Solids (TDS) = round(0.65 x Conductivity).
Run:  python make_csv_datasets.py
"""

import csv
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV_DIR = HERE / "csv"

COLUMNS = [
    "site_name", "water_type", "ph", "Turbidity", "Solids", "Hardness", "Chloramines",
    "Sulfate", "Conductivity", "Organic_carbon", "Trihalomethanes", "Nitrate",
    "Fluoride", "Arsenic",
]


def row(site, wtype, ph, turb, ec, hardness="", chlor="", sulfate="", org="",
        thm="", nit="", fluor="", ars=""):
    return {
        "site_name": site, "water_type": wtype, "ph": ph, "Turbidity": turb,
        "Solids": int(round(ec * 0.65)) if ec else "",
        "Hardness": hardness, "Chloramines": chlor, "Sulfate": sulfate,
        "Conductivity": ec, "Organic_carbon": org, "Trihalomethanes": thm,
        "Nitrate": nit, "Fluoride": fluor, "Arsenic": ars,
    }


def write_csv(name: str, rows: list[dict]) -> None:
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    path = CSV_DIR / name
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for r in rows:
            writer.writerow({c: r.get(c, "") for c in COLUMNS})
    print(f"wrote {path} ({len(rows)} sites)")


BENGALURU_20 = [
    row("Indiranagar BWSSB Tap", "drinking", 7.3, 0.8, 480, 145, 1.8, 85, "", "", 9, 1.0, 0.002),
    row("Jayanagar BWSSB Tap", "drinking", 7.2, 0.6, 420, 135, 1.5, 70, "", "", 8, 0.9, ""),
    row("Koramangala Apartment Sump", "municipal", 7.1, 1.2, 630, 180, 0.4, 95, "", "", 11, 1.1, ""),
    row("Whitefield Borewell", "groundwater", 7.6, 0.9, 700, 190, "", 120, "", "", 14, 1.1, 0.005),
    row("Hebbal Lake Outflow", "surface", 6.9, 9, 1450, 240, "", 210, 3.1, "", 41, "", ""),
    row("Bellandur Lake Inflow Drain", "surface", 6.1, 42, 3300, 380, "", 340, 8.5, "", 68, 1.8, 0.012),
    row("Bellandur Lake Outflow", "surface", 6.7, 5.5, 950, 210, "", 300, 2.4, "", 29, "", ""),
    row("Varthur Lake Outflow", "surface", 6.6, 6, 1075, 230, "", 260, 2.6, "", 44, "", ""),
    row("Ulsoor Lake North Pier", "surface", 7.0, 4.6, 980, 200, "", 180, 1.9, "", 36, "", ""),
    row("Sankey Tank Treated Supply", "surface", 7.4, 2.1, 580, 170, "", 110, 1.2, "", 12, "", ""),
    row("Peenya Industrial Borewell", "groundwater", 5.8, 3, 2900, 520, "", 410, "", "", 22, "", 0.04),
    row("Yelahanka Borewell", "groundwater", 7.4, 1.8, 890, 260, "", 150, "", "", 18, 1.3, 0.006),
    row("Kengeri Borewell", "groundwater", 7.8, 2.4, 1050, 300, "", 190, "", "", 27, 1.4, 0.008),
    row("Sarjapur Road Borewell", "groundwater", 7.5, 1.1, 760, 210, "", 130, "", "", 15, 0.8, ""),
    row("Malleswaram BWSSB Tap", "drinking", 7.0, 0.7, 510, 150, 2.0, 80, "", "", 7, 1.2, ""),
    row("HSR Layout Sump Tank", "municipal", 7.2, 1.5, 690, 195, 0.2, 105, "", "", 13, 1.0, ""),
    row("Jakkur Lake Inlet", "surface", 6.8, 7, 1180, 225, "", 230, 2.2, "", 33, "", ""),
    row("Byramangala Reservoir Intake", "surface", 7.3, 3.2, 640, 165, "", 120, 1.4, "", 16, 1.1, ""),
    row("Tavarekere Borewell (Hard Water)", "groundwater", 8.1, 5.8, 1680, 585, "", 320, "", "", 39, "", 0.007),
    row("Dodda Bommasandra Borewell", "groundwater", 7.7, 2.9, 980, 285, "", 175, "", "", 24, 1.2, ""),
]

PARTIAL_12 = [
    row("Citizen Strip - Home Tap (BTM)", "drinking", 7.1, "", 520, "", "", "", "", "", "", "", ""),
    row("Citizen Strip - Overhead Tank (HSR)", "municipal", "", 1.8, "", 210, "", "", "", "", 19, "", ""),
    row("Rain Barrel Sample (Peenya)", "surface", 5.9, "", "", "", "", "", 2.8, "", "", "", 0.003),
    row("Borewell Strip - KR Puram", "groundwater", "", "", 1340, "", "", "", "", "", 31, 1.2, ""),
    row("Lake Edge Dip - Kaikondrahalli", "surface", 6.7, 8, "", "", "", "", 3.4, "", "", "", ""),
    row("Well Water - Attibele", "groundwater", 7.9, "", 1520, 410, "", "", "", "", "", 1.5, ""),
    row("School RO Outlet (Whitefield)", "drinking", 6.8, "", 180, "", 0.1, "", "", "", "", "", ""),
    row("Stream Dip - Turahalli Forest", "surface", "", 3.5, 300, "", "", "", 1.1, "", 6, "", ""),
    row("Apartment Sump (Bellandur)", "municipal", 7.3, "", "", "", 0.6, "", "", "", "", 1.0, ""),
    row("Open Well - Jigani", "groundwater", "", 6, "", 360, "", "", "", "", 28, "", 0.006),
    row("Temple Tank Edge (Basavanagudi)", "surface", 7.6, "", 870, "", "", 240, "", "", "", "", ""),
    row("Home Tap - Rajajinagar", "drinking", "", "", "", 160, 1.9, "", "", "", 10, "", ""),
]

CRITICAL_5 = [
    # Crystal-clear water that is chemically dangerous: Arsenic and Nitrate hard overrides.
    row("Crystal-Clear Borewell (Arsenic Belt)", "groundwater", 7.4, 1.1, 620, 170, "", 120, "", "", 72, 1.2, 0.045),
    row("Safe Municipal Tap (Control)", "drinking", 7.3, 0.8, 470, 145, 1.8, 85, "", "", 9, 1.0, 0.002),
    row("High-Nitrate Farm Borewell", "groundwater", 7.6, 2.2, 980, 260, "", 210, "", "", 88, 1.6, 0.004),
    row("Iron-Rich Well (Orange Cast)", "groundwater", 6.9, 6, 840, 300, "", 150, "", "", 18, "", 0.009),
    row("Saline Coastal Borewell", "groundwater", 7.8, 3.5, 3100, 590, "", 380, "", "", 26, "", ""),
]


def blank_ratio(rows: list[dict]) -> float:
    cells = [r[c] for r in rows for c in COLUMNS[2:]]
    return sum(1 for v in cells if v == "") / len(cells)


def main() -> None:
    rng = random.Random(42)
    # Guarantee 40%-70% missingness per row in the partial dataset by construction:
    # each row starts from a complete Bengaluru-like profile, then a deterministic
    # 40-70% of its measurement cells are blanked.
    base_rows = []
    defaults = {"Hardness": 180, "Chloramines": 0.0, "Sulfate": 140, "Organic_carbon": 1.5,
                "Trihalomethanes": 5, "Nitrate": 15, "Fluoride": 1.0, "Arsenic": 0.004}
    for i, template in enumerate(BENGALURU_20[:12]):
        full = dict(template)
        for col, val in defaults.items():
            if full.get(col, "") == "":
                full[col] = val
        for col in ("ph", "Turbidity", "Solids", "Conductivity"):
            if full.get(col, "") == "":
                full[col] = {"ph": 7.2, "Turbidity": 2.0, "Conductivity": 700, "Solids": 455}[col]
        full["site_name"] = PARTIAL_12[i]["site_name"]
        full["water_type"] = PARTIAL_12[i]["water_type"]
        n_blank = int(round(len(COLUMNS[2:]) * (0.40 + 0.03 * (i % 11))))
        blank_idx = set(rng.sample(range(len(COLUMNS[2:])), n_blank))
        for j, col in enumerate(COLUMNS[2:]):
            if j in blank_idx:
                full[col] = ""
        # Keep pH or Conductivity present on every row for a minimal ML signal floor.
        if full["ph"] == "" and full["Conductivity"] == "":
            full["ph"] = template["ph"]
        base_rows.append(full)

    write_csv("bengaluru_watershed_20_sites.csv", BENGALURU_20)
    write_csv("partial_missing_citizen_strips.csv", base_rows)
    write_csv("critical_arsenic_override_test.csv", CRITICAL_5)

    for name, rows in (("bengaluru_watershed_20_sites.csv", BENGALURU_20),
                       ("partial_missing_citizen_strips.csv", base_rows),
                       ("critical_arsenic_override_test.csv", CRITICAL_5)):
        per_row = [sum(1 for c in COLUMNS[2:] if r.get(c, "") == "") / len(COLUMNS[2:]) for r in rows]
        print(f"{name}: overall blank {blank_ratio(rows):.0%}, per-row blank "
              f"{min(per_row):.0%}-{max(per_row):.0%}, rows={len(rows)}")


if __name__ == "__main__":
    main()

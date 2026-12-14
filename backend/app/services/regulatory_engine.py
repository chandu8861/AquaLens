"""WHO / BIS IS 10500:2012 / US EPA / CPCB regulatory rule evaluator."""

# acceptable_max: limit for SAFE; permissible_max: regulatory max; critical: hard override (exceeds -> CRITICAL)
# For pH range handled specially.
STANDARDS: dict[str, dict[str, dict]] = {
    "WHO": {
        "ph": {"unit": "pH", "acceptable": (6.5, 8.5), "critical_low": 5.0, "critical_high": 9.5, "label": "pH"},
        "Turbidity": {"unit": "NTU", "acceptable_max": 5.0, "critical": 25.0, "label": "Turbidity"},
        "Solids": {"unit": "mg/L", "acceptable_max": 1000.0, "permissible_max": 1000.0, "critical": 2500.0, "label": "TDS (Solids)"},
        "Hardness": {"unit": "mg/L", "acceptable_max": 200.0, "permissible_max": 500.0, "critical": 1000.0, "label": "Hardness"},
        "Chloramines": {"unit": "mg/L", "acceptable_max": 4.0, "critical": 6.0, "label": "Chloramines"},
        "Sulfate": {"unit": "mg/L", "acceptable_max": 200.0, "permissible_max": 400.0, "critical": 600.0, "label": "Sulfate"},
        "Conductivity": {"unit": "µS/cm", "acceptable_max": 400.0, "permissible_max": 1500.0, "critical": 2500.0, "label": "Conductivity"},
        "Organic_carbon": {"unit": "mg/L", "acceptable_max": 2.0, "permissible_max": 4.0, "critical": 10.0, "label": "Organic Carbon"},
        "Trihalomethanes": {"unit": "µg/L", "acceptable_max": 80.0, "permissible_max": 100.0, "critical": 150.0, "label": "Trihalomethanes"},
        "Nitrate": {"unit": "mg/L", "acceptable_max": 50.0, "critical": 50.0, "label": "Nitrate"},
        "Fluoride": {"unit": "mg/L", "acceptable_max": 1.5, "critical": 2.5, "label": "Fluoride"},
        "Chloride": {"unit": "mg/L", "acceptable_max": 250.0, "permissible_max": 250.0, "critical": 1000.0, "label": "Chloride"},
        "Dissolved_Oxygen": {"unit": "mg/L", "acceptable_min": 5.0, "critical_low": 2.0, "acceptable_max": 12.0, "label": "Dissolved Oxygen"},
        "Iron": {"unit": "mg/L", "acceptable_max": 0.3, "critical": 1.0, "label": "Iron"},
        "Arsenic": {"unit": "mg/L", "acceptable_max": 0.01, "critical": 0.01, "label": "Arsenic"},
        "Water_Temp_C": {"unit": "°C", "acceptable_max": 35.0, "critical": 45.0, "label": "Water Temperature"},
    },
    "BIS": {
        "ph": {"unit": "pH", "acceptable": (6.5, 8.5), "critical_low": 5.0, "critical_high": 9.5, "label": "pH"},
        "Turbidity": {"unit": "NTU", "acceptable_max": 1.0, "permissible_max": 5.0, "critical": 25.0, "label": "Turbidity"},
        "Solids": {"unit": "mg/L", "acceptable_max": 500.0, "permissible_max": 2000.0, "critical": 2500.0, "label": "TDS (Solids)"},
        "Hardness": {"unit": "mg/L", "acceptable_max": 200.0, "permissible_max": 600.0, "critical": 1000.0, "label": "Hardness"},
        "Chloramines": {"unit": "mg/L", "acceptable_max": 4.0, "critical": 6.0, "label": "Chloramines"},
        "Sulfate": {"unit": "mg/L", "acceptable_max": 200.0, "permissible_max": 400.0, "critical": 600.0, "label": "Sulfate"},
        "Conductivity": {"unit": "µS/cm", "acceptable_max": 400.0, "permissible_max": 1500.0, "critical": 2500.0, "label": "Conductivity"},
        "Organic_carbon": {"unit": "mg/L", "acceptable_max": 2.0, "permissible_max": 4.0, "critical": 10.0, "label": "Organic Carbon"},
        "Trihalomethanes": {"unit": "µg/L", "acceptable_max": 80.0, "permissible_max": 100.0, "critical": 150.0, "label": "Trihalomethanes"},
        "Nitrate": {"unit": "mg/L", "acceptable_max": 45.0, "critical": 45.0, "label": "Nitrate"},
        "Fluoride": {"unit": "mg/L", "acceptable_max": 1.0, "permissible_max": 1.5, "critical": 2.5, "label": "Fluoride"},
        "Chloride": {"unit": "mg/L", "acceptable_max": 250.0, "permissible_max": 1000.0, "critical": 1000.0, "label": "Chloride"},
        "Dissolved_Oxygen": {"unit": "mg/L", "acceptable_min": 5.0, "critical_low": 2.0, "acceptable_max": 12.0, "label": "Dissolved Oxygen"},
        "Iron": {"unit": "mg/L", "acceptable_max": 0.3, "critical": 1.0, "label": "Iron"},
        "Arsenic": {"unit": "mg/L", "acceptable_max": 0.01, "critical": 0.01, "label": "Arsenic"},
        "Water_Temp_C": {"unit": "°C", "acceptable_max": 35.0, "critical": 45.0, "label": "Water Temperature"},
    },
}

# EPA and CPCB derived from WHO with a few profile tweaks
import copy

STANDARDS["EPA"] = copy.deepcopy(STANDARDS["WHO"])
STANDARDS["EPA"]["Solids"]["acceptable_max"] = 500.0
STANDARDS["EPA"]["Sulfate"]["acceptable_max"] = 250.0  # EPA secondary standard
STANDARDS["EPA"]["Sulfate"]["permissible_max"] = 500.0
STANDARDS["CPCB"] = copy.deepcopy(STANDARDS["BIS"])
STANDARDS["CPCB"]["Dissolved_Oxygen"]["acceptable_min"] = 4.0
STANDARDS["CPCB"]["Turbidity"]["acceptable_max"] = 5.0

ALIASES = {
    "ph": "ph", "PH": "ph", "pH": "ph",
    "hardness": "Hardness", "Hardness": "Hardness",
    "solids": "Solids", "Solids": "Solids", "TDS": "Solids", "tds": "Solids",
    "chloramines": "Chloramines", "Chloramines": "Chloramines", "chlorine": "Chloramines",
    "sulfate": "Sulfate", "Sulfate": "Sulfate",
    "conductivity": "Conductivity", "Conductivity": "Conductivity",
    "organic_carbon": "Organic_carbon", "Organic_carbon": "Organic_carbon", "TOC": "Organic_carbon",
    "trihalomethanes": "Trihalomethanes", "Trihalomethanes": "Trihalomethanes", "THM": "Trihalomethanes",
    "turbidity": "Turbidity", "Turbidity": "Turbidity",
    "nitrate": "Nitrate", "Nitrate": "Nitrate",
    "fluoride": "Fluoride", "Fluoride": "Fluoride",
    "chloride": "Chloride", "Chloride": "Chloride",
    "dissolved_oxygen": "Dissolved_Oxygen", "Dissolved_Oxygen": "Dissolved_Oxygen", "DO": "Dissolved_Oxygen",
    "iron": "Iron", "Iron": "Iron",
    "arsenic": "Arsenic", "Arsenic": "Arsenic",
    "water_temp_c": "Water_Temp_C", "Water_Temp_C": "Water_Temp_C", "temperature": "Water_Temp_C",
}


def normalize_tabular(tabular: dict | None) -> dict[str, float]:
    out: dict[str, float] = {}
    if not tabular:
        return out
    for key, val in tabular.items():
        canon = ALIASES.get(str(key)) or ALIASES.get(str(key).lower())
        if canon is None:
            continue
        if val is None or val == "":
            continue
        try:
            out[canon] = float(val)
        except (TypeError, ValueError):
            continue
    return out


def normalize_standard_name(standard: str | None) -> str:
    name = (standard or "WHO").upper()
    if name.startswith("BIS"):
        return "BIS"
    if name.startswith("EPA"):
        return "EPA"
    if name.startswith("CPCB"):
        return "CPCB"
    return name if name in STANDARDS else "WHO"


_OVERRIDABLE_KEYS = (
    "acceptable_max", "permissible_max", "critical",
    "acceptable_min", "critical_low", "critical_high",
)


def sanitize_overrides(raw) -> dict:
    """Keep only numeric, known-threshold overrides: {param: {key: number}}."""
    clean: dict = {}
    if not isinstance(raw, dict):
        return clean
    for param, rule in raw.items():
        if not isinstance(rule, dict):
            continue
        entry: dict = {}
        for key in _OVERRIDABLE_KEYS:
            val = rule.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                entry[key] = float(val)
        rng = rule.get("acceptable")
        if isinstance(rng, (list, tuple)) and len(rng) == 2:
            try:
                entry["acceptable"] = [float(rng[0]), float(rng[1])]
            except (TypeError, ValueError):
                pass
        if entry:
            clean[str(param)] = entry
    return clean


def merged_profile(standard: str | None, overrides: dict | None = None) -> dict:
    name = normalize_standard_name(standard)
    profile = copy.deepcopy(STANDARDS[name])
    for param, entry in sanitize_overrides(overrides or {}).items():
        if param in profile:
            profile[param].update(entry)
    return profile


def policy_matrix(standard: str | None, overrides: dict | None = None) -> list[dict]:
    profile = merged_profile(standard, overrides)
    rows = []
    for key, rule in profile.items():
        if key == "ph":
            kind = "range"
        elif key == "Dissolved_Oxygen":
            kind = "min"
        else:
            kind = "max"
        rows.append({
            "parameter": key, "label": rule.get("label", key), "unit": rule.get("unit", ""),
            "kind": kind,
            "acceptable_max": rule.get("acceptable_max"),
            "acceptable_range": list(rule["acceptable"]) if rule.get("acceptable") else None,
            "acceptable_min": rule.get("acceptable_min"),
            "permissible_max": rule.get("permissible_max"),
            "critical": rule.get("critical"),
            "critical_low": rule.get("critical_low"),
            "critical_high": rule.get("critical_high"),
        })
    return rows


def evaluate(tabular: dict | None, standard: str = "WHO", overrides: dict | None = None,
             enforce_hard: bool = True) -> dict:
    std_name = normalize_standard_name(standard)
    profile = merged_profile(std_name, overrides)
    values = normalize_tabular(tabular)
    per_parameter = []
    violations = []
    critical_overrides = []
    penalty = 0.0

    for key, rule in profile.items():
        if key not in values:
            continue
        val = values[key]
        label = rule.get("label", key)
        status = "COMPLIANT"
        ratio = 0.0
        if key == "ph":
            lo, hi = rule["acceptable"]
            if val < lo or val > hi:
                status = "VIOLATION"
                ratio = (lo - val) / lo if val < lo else (val - hi) / hi
                violations.append(breakdown(key, label, val, rule["unit"], f"{lo}–{hi}", ratio))
                penalty += 18 + min(30.0, ratio * 80)
            if enforce_hard and (val < rule["critical_low"] or val > rule["critical_high"]):
                critical_overrides.append(breakdown(key, label, val, rule["unit"], f">{rule['critical_low']} & <{rule['critical_high']}", 2.0))
                penalty += 25
        elif key == "Dissolved_Oxygen":
            if val < rule.get("acceptable_min", 5.0):
                status = "VIOLATION"
                ratio = (rule["acceptable_min"] - val) / rule["acceptable_min"]
                violations.append(breakdown(key, label, val, rule["unit"], f">= {rule['acceptable_min']}", ratio))
                penalty += 10 + min(25.0, ratio * 60)
            if enforce_hard and val < rule.get("critical_low", 2.0):
                critical_overrides.append(breakdown(key, label, val, rule["unit"], f">= {rule['critical_low']}", 2.0))
                penalty += 20
        else:
            limit = rule.get("acceptable_max")
            if limit is not None and val > limit:
                status = "VIOLATION"
                ratio = val / limit if limit else 0
                violations.append(breakdown(key, label, val, rule["unit"], f"<= {limit}", ratio))
                penalty += 12 + min(30.0, max(0.0, (ratio - 1) * 25))
            crit = rule.get("critical")
            if enforce_hard and crit is not None and val > crit:
                critical_overrides.append(breakdown(key, label, val, rule["unit"], f"<= {crit}", val / crit if crit else 2))
                penalty += 25
        per_parameter.append({
            "parameter": key, "label": label, "value": val, "unit": rule.get("unit", ""),
            "status": status,
            "acceptable_max": rule.get("acceptable_max"),
            "permissible_max": rule.get("permissible_max"),
            "acceptable_range": rule.get("acceptable"),
            "critical_threshold": rule.get("critical"),
        })

    penalty = max(0.0, min(100.0, penalty))
    return {
        "standard": std_name,
        "per_parameter": per_parameter,
        "violations": violations,
        "critical_overrides": critical_overrides,
        "has_critical_override": len(critical_overrides) > 0,
        "penalty_score": round(penalty, 2),
        "compliant_count": sum(1 for p in per_parameter if p["status"] == "COMPLIANT"),
        "violation_count": len(violations),
        "evaluated_count": len(per_parameter),
        "hard_rules_enforced": bool(enforce_hard),
        "overrides_applied": len(sanitize_overrides(overrides or {})) > 0,
    }


def breakdown(key, label, val, unit, limit, ratio):
    return {
        "parameter": key, "label": label, "value": val, "unit": unit,
        "limit": str(limit), "exceedance_ratio": round(float(ratio), 3),
        "message": f"{label} = {val} {unit} exceeds limit {limit} {unit}",
    }

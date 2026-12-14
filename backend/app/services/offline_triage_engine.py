"""Offline-Parity Expert Triage Engine (WHO/BIS/CDC knowledge base).

Deterministic, network-free synthesizer that emits the exact
TRIAGE_JSON_SCHEMA used by the online LLM pipeline: a 3-sentence clinical
executive summary grounded in measured numbers, hazard-specific citizen
precautions (never recommending boiling for algal/sewage/chemical hazards
where boiling is ineffective or dangerous), multi-signal contamination
drivers, targeted accredited-lab follow-up panels, and a formal municipal
civic escalation letter. Reports are transparently labelled
"AquaLens Local AI Engine (Offline Parity v2)".
"""

OFFLINE_MODEL_LABEL = "AquaLens Local AI Engine (Offline Parity v2)"
OFFLINE_ENGINE_ID = "aqualens-offline-parity-v2"

_HAZARD_ORDER = [
    "high_arsenic", "high_nitrate", "black_sewage", "algal_bloom",
    "foam_oil", "high_salinity", "heavy_mud", "mild_turbidity", "clear_untested",
]
_NO_BOIL_HAZARDS = {"high_arsenic", "high_nitrate", "black_sewage", "algal_bloom", "foam_oil", "high_salinity"}
_HAZARD_LABELS = {
    "high_arsenic": "elevated arsenic",
    "high_nitrate": "elevated nitrate",
    "black_sewage": "black sewage / effluent contamination",
    "algal_bloom": "algal bloom / cyanobacteria",
    "foam_oil": "foam and oil-sheen contamination",
    "high_salinity": "high dissolved solids (salinity/TDS)",
    "heavy_mud": "heavy sediment turbidity",
    "mild_turbidity": "moderate turbidity",
    "clear_untested": "clear but chemically untested water",
}

_HAZARD_ACTIONS = {
    "algal_bloom": [
        "Do NOT boil this water — boiling algal-contaminated water ruptures cyanobacteria cells and releases microcystin toxins that heat cannot destroy.",
        "Do not drink, cook with, or brush teeth with this water; use a verified alternate safe source.",
        "Avoid skin contact and spray inhalation, and keep children and pets out of the water and away from the bank.",
        "Do not rely on household cloth or carbon filters to remove algal toxins; use only water cleared by an accredited laboratory.",
    ],
    "black_sewage": [
        "Do Not Drink, Boil, or Touch this water — treat it as probable sewage/industrial discharge.",
        "Stop all contact: keep children, pets, and livestock away, and avoid wading, washing, or bathing in the source.",
        "If contact already occurred, wash exposed skin thoroughly with soap and a verified safe water source.",
        "Use a verified alternate safe source for drinking, cooking, bathing infants, and brushing teeth until authorities clear the source.",
    ],
    "foam_oil": [
        "Do not drink or touch foamy, sheen-covered water — it may carry detergents, oils, or industrial chemicals that boiling cannot remove.",
        "Avoid inhaling spray or aerosols near the source and keep children and pets away from the bank.",
        "Use a verified alternate safe source until laboratory testing identifies the foaming agent.",
        "Note the discharge colour, odour, and timing and report changes to the water board so the source can be traced.",
    ],
    "high_nitrate": [
        "Do NOT boil this water — boiling concentrates dissolved nitrates instead of removing them.",
        "Do not use it for infant formula, and pregnant women should also use an alternate safe source.",
        "Use a verified alternate source or certified reverse-osmosis/ion-exchange treatment until laboratory re-testing confirms nitrate compliance.",
        "Keep fertiliser storage, septic leakage, and runoff away from the wellhead or intake.",
    ],
    "high_arsenic": [
        "Do NOT boil this water — boiling concentrates dissolved arsenic instead of removing it.",
        "Do not drink or cook with it; switch immediately to a verified alternate safe source from a tested borewell or treated supply.",
        "Use only certified arsenic-removal treatment (adsorption or reverse osmosis); ordinary filters and boiling are ineffective.",
        "Long-term arsenic exposure damages skin, nerves, and organs — seek medical advice if this source has been used for months.",
    ],
    "high_salinity": [
        "Do not boil this water to treat salinity — boiling concentrates dissolved salts further.",
        "Use low-TDS alternate water for drinking and infant formula until the supply is blended or desalinated.",
        "Reverse osmosis or distillation is required to reduce dissolved solids; settling and cloth filtration will not help.",
        "Monitor for sudden salty-taste changes and report them to the water board.",
    ],
    "heavy_mud": [
        "Do not drink turbid water untreated; use an alternate source where possible, especially for infants and immunocompromised people.",
        "If no alternate source exists, let it settle, decant the clearer upper layer, pass it through cloth or a sand filter, then boil for one minute before drinking.",
        "Avoid stirring up bottom sediment when collecting water, and clean storage vessels once the water clears.",
        "Re-test turbidity after the next rainfall, when sediment loads usually peak.",
    ],
    "mild_turbidity": [
        "Treat before drinking: settle and filter turbid water, or boil for one minute, until laboratory testing confirms safety.",
        "Avoid using heavily discoloured water for infant formula while turbidity remains elevated.",
        "Keep storage containers covered and clean to prevent re-contamination after treatment.",
    ],
    "clear_untested": [
        "Clear appearance is not proof of safety — boil for one minute or use a certified purifier before drinking until laboratory results confirm compliance.",
        "Do not use untested water for infant formula until a full physicochemical and bacteriological panel is complete.",
        "If taste, odour, or colour changes, stop drinking it and re-sample immediately.",
    ],
}
_GENERIC_FILLERS = [
    "Continue routine monitoring and re-test after heavy rain or any taste, odour, or colour change.",
    "Keep the source covered and protected from runoff, animals, and waste disposal.",
    "Share this verified report with your local water board so the source stays on the monitoring register.",
]


def _f(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _num(v, digits=1):
    f = _f(v)
    return "not measured" if f is None else f"{f:.{digits}f}"


def _pct(v):
    f = _f(v)
    return "not measured" if f is None else f"{f:.1f}%"


def _severity(fusion: dict) -> str:
    sev = str(fusion.get("severity") or "").upper()
    if sev in ("SAFE", "ADVISORY", "WARNING", "CRITICAL"):
        return sev
    wri = _f(fusion.get("water_risk_index"), 50.0)
    if wri < 25:
        return "SAFE"
    if wri < 50:
        return "ADVISORY"
    if wri < 75:
        return "WARNING"
    return "CRITICAL"


def _detect_hazards(cv: dict, tab: dict, visual: dict | None, vlm: dict | None) -> list[str]:
    flags: set[str] = set()
    vclass = (visual or {}).get("predicted_class")
    vconf = _f((visual or {}).get("confidence"), 0.0)
    vlm_text = " ".join(
        [str((vlm or {}).get("visual_category") or "")]
        + [str(h) for h in ((vlm or {}).get("detected_hazards") or [])]
    ).lower()
    vlm_sev = str((vlm or {}).get("visual_severity") or "").upper()
    vlm_high = vlm_sev in ("WARNING", "CRITICAL")

    nitrate = _f(tab.get("Nitrate"))
    arsenic = _f(tab.get("Arsenic"))
    solids = _f(tab.get("Solids"))
    chloride = _f(tab.get("Chloride"))
    conductivity = _f(tab.get("Conductivity"))

    if nitrate is not None and nitrate > 45.0:
        flags.add("high_nitrate")
    if arsenic is not None and arsenic > 0.01:
        flags.add("high_arsenic")
    if (solids is not None and solids > 1000) or (chloride is not None and chloride > 250) \
            or (conductivity is not None and conductivity > 1500):
        flags.add("high_salinity")

    if str(cv.get("algal_bloom_risk") or "").upper() in ("HIGH", "CRITICAL") \
            or (vclass == "algal_bloom_scum" and vconf >= 0.35) \
            or (_f(cv.get("ngrdi"), 0.0) > 0.15 and (_f(cv.get("forel_ule_index"), 0) or 0) >= 10) \
            or (vlm_high and any(t in vlm_text for t in ("alga", "cyanobacteria", "scum"))):
        flags.add("algal_bloom")
    if str(cv.get("sewage_effluent_risk") or "").upper() in ("HIGH", "CRITICAL") \
            or (vclass == "black_sewage_effluent" and vconf >= 0.35) \
            or (vlm_high and any(t in vlm_text for t in ("sewage", "effluent"))):
        flags.add("black_sewage")
    if (vclass == "foam_oil_debris" and vconf >= 0.35) \
            or (_f(cv.get("foam_coverage_pct"), 0.0) or 0) >= 5.0 \
            or (_f(cv.get("sheen_score"), 0.0) or 0) >= 40.0 \
            or (vlm_high and any(t in vlm_text for t in ("foam", "oil", "sheen", "detergent"))):
        flags.add("foam_oil")
    turb_score = _f(cv.get("visual_turbidity_score"), 0.0) or 0.0
    fui = _f(cv.get("forel_ule_index"), 0) or 0
    if (vclass == "heavy_mud_sediment" and vconf >= 0.35) or fui >= 17 or turb_score >= 60:
        flags.add("heavy_mud")
    elif (vclass == "mild_turbidity" and vconf >= 0.35) or turb_score >= 25 or (_f(tab.get("Turbidity"), 0.0) or 0) > 5:
        flags.add("mild_turbidity")

    if not flags:
        flags.add("clear_untested")
    elif flags == {"mild_turbidity"} and (vclass == "clear_water" or (fui <= 3 and turb_score < 15)):
        flags.add("clear_untested")
    return [h for h in _HAZARD_ORDER if h in flags]


def _citations(ctx: dict, cv: dict, ml: dict, reg: dict, fusion: dict, severity: str) -> list[str]:
    out: list[str] = []
    if cv:
        if cv.get("forel_ule_index") is not None:
            out.append(f"Forel-Ule Index {cv.get('forel_ule_index')}/21 ({cv.get('forel_ule_label')})")
        if cv.get("visual_turbidity_score") is not None:
            out.append(f"Visual turbidity proxy {_num(cv.get('visual_turbidity_score'))}/100, estimated {cv.get('estimated_ntu_band')}")
        if cv.get("algal_area_pct") is not None:
            out.append(f"Algal bloom risk {cv.get('algal_bloom_risk')} ({_num(cv.get('algal_area_pct'))}% surface coverage, NGRDI {_num(cv.get('ngrdi'), 3)})")
        if cv.get("sewage_score") is not None:
            dark = _f(cv.get("dark_pixel_ratio"))
            dark_txt = f"{dark * 100:.1f}%" if dark is not None else "not measured"
            out.append(f"Sewage/effluent detector {cv.get('sewage_effluent_risk')} (score {_num(cv.get('sewage_score'))}/100, dark-pixel mass {dark_txt}, mean Lab L* {_num(cv.get('mean_l_star'))})")
        if cv.get("foam_coverage_pct") is not None:
            out.append(f"Foam coverage {_num(cv.get('foam_coverage_pct'))}% of surface (sheen score {_num(cv.get('sheen_score'))}/100)")
        visual = cv.get("visual_ml")
        if isinstance(visual, dict) and visual.get("predicted_class"):
            out.append(f"Offline visual classifier: {visual.get('predicted_class')} at {_pct(_f(visual.get('confidence'), 0.0) * 100)} confidence (visual risk {_num(visual.get('visual_ml_risk'))}/100)")
        vlm = ctx.get("vlm_inspection") or cv.get("vlm_inspection")
        if isinstance(vlm, dict) and vlm.get("visual_category"):
            out.append(f"Cloud vision inspection: {vlm.get('visual_category')} rated {vlm.get('visual_severity')} (risk {_num(vlm.get('visual_risk_score'), 0)}/100)")
    if ml:
        out.append(f"ML potability probability {_pct(_f(ml.get('potability_probability'), 0.0) * 100)} (95% CI {_pct(_f(ml.get('confidence_interval_low'), 0.0) * 100)}-{_pct(_f(ml.get('confidence_interval_high'), 0.0) * 100)}, {ml.get('confidence_label')})")
        out.append(f"Data completeness {_pct(_f(ml.get('data_completeness'), 0.0) * 100)} ({ml.get('provided_count', len(ctx.get('tabular_norm') or {}))} parameters measured)")
    for v in (reg.get("violations") or [])[:8]:
        out.append(v["message"] + f" [limit {v['limit']} {v['unit']}]")
    for tag in fusion.get("safety_overrides") or []:
        out.append(f"Hard public-health safety override active: {tag}")
    out.append(f"AquaLens Water Risk Index {_num(fusion.get('water_risk_index'), 0)}/100 -> {severity} ({fusion.get('mode_label', 'fused assessment')})")
    return out


def _precautions(hazards: list[str], severity: str) -> list[str]:
    no_boil = any(h in _NO_BOIL_HAZARDS for h in hazards)
    actions: list[str] = []
    for h in hazards:
        for a in _HAZARD_ACTIONS.get(h, []):
            if a not in actions:
                actions.append(a)
    if not actions:
        if severity == "SAFE":
            actions = ["Water appears acceptable on measured parameters; continue routine monitoring and use normal precautions."] \
                + _HAZARD_ACTIONS["clear_untested"][:2]
        elif severity == "ADVISORY":
            actions = _HAZARD_ACTIONS["clear_untested"]
        else:
            actions = ["Do not drink this water untreated; use a verified alternate safe source until authorities clear it.",
                       "Do not use it for infant formula, ice, or uncooked-food preparation."]
    if no_boil:
        actions = [a for a in actions if "boil" not in a.lower() or any(
            n in a.lower() for n in ("do not", "not boil", "never", "concentrates", "cannot remove", "ineffective"))]
    fillers = [f for f in _GENERIC_FILLERS if f not in actions]
    idx = 0
    while len(actions) < 4 and idx < len(fillers):
        actions.append(fillers[idx])
        idx += 1
    return actions[:5]


def _drivers(hazards: list[str], cv: dict, tab: dict, visual: dict | None) -> list[str]:
    out: list[str] = []
    ngrdi = _f(cv.get("ngrdi"), 0.0) or 0.0
    fui = _f(cv.get("forel_ule_index"), 0) or 0
    temp = _f(tab.get("Water_Temp_C"))
    nitrate = _f(tab.get("Nitrate"))
    arsenic = _f(tab.get("Arsenic"))
    mean_l = _f(cv.get("mean_l_star"))
    foam = _f(cv.get("foam_coverage_pct"), 0.0) or 0.0
    foam_edge = _f(cv.get("foam_edge_contrast"), 0.0) or 0.0

    if ngrdi >= 0.12 and fui >= 10 and (temp is not None and temp >= 28):
        out.append(f"Eutrophic nutrient loading and cyanobacteria bloom: high excess-green response (NGRDI {ngrdi:.2f}), elevated Forel-Ule Index {fui:.0f}, and warm water temperature ({_num(temp, 0)}°C) point to fertiliser- and sewage-fed algal growth.")
    if "algal_bloom" in hazards and not any(d.startswith("Eutrophic") for d in out):
        out.append(f"Nutrient-loaded stagnant surface water supporting an algal bloom (algal coverage {_num(cv.get('algal_area_pct'))}%, NGRDI {_num(cv.get('ngrdi'), 2)}).")
    if mean_l is not None and mean_l < 45 and (foam >= 1.0 or foam_edge >= 15.0 or "black_sewage" in hazards):
        out.append(f"Untreated municipal sewage / anoxic effluent discharge: very low Lab L* ({_num(mean_l)}) with adjacent foam ({_num(cv.get('foam_coverage_pct'))}% coverage) indicates oxygen-demanding wastewater rather than natural water colour.")
    if nitrate is not None and nitrate > 45 and fui >= 10:
        out.append(f"Agricultural runoff: elevated nitrate ({_num(nitrate)} mg/L) together with eutrophic green water (Forel-Ule Index {fui:.0f}) fertilises algal growth.")
    elif nitrate is not None and nitrate > 45:
        out.append(f"Fertiliser, septic, or animal-waste nitrate leaching into the source (nitrate {_num(nitrate)} mg/L).")
    if arsenic is not None and arsenic > 0.01:
        out.append(f"Geogenic arsenic leaching from aquifer sediments (arsenic {_num(arsenic, 3)} mg/L), a recognised deltaic groundwater mechanism possibly aggravated by borewell pumping.")
    if "high_salinity" in hazards:
        out.append(f"Saline intrusion or industrial effluent raising dissolved solids (Solids {_num(tab.get('Solids'), 0)} mg/L, Conductivity {_num(tab.get('Conductivity'), 0)} µS/cm, Chloride {_num(tab.get('Chloride'), 0)} mg/L).")
    if "foam_oil" in hazards:
        out.append(f"Detergent-bearing greywater or industrial discharge producing persistent foam and surface sheen (foam coverage {_num(cv.get('foam_coverage_pct'))}%, sheen score {_num(cv.get('sheen_score'))}/100).")
    if "heavy_mud" in hazards or "mild_turbidity" in hazards:
        out.append(f"Sediment and soil erosion after rain or bank disturbance suspending mineral particles (Forel-Ule Index {fui:.0f}, visual turbidity {_num(cv.get('visual_turbidity_score'), 0)}/100).")
    do = _f(tab.get("Dissolved_Oxygen"))
    if do is not None and do < 5.0:
        out.append(f"Low dissolved oxygen ({_num(do)} mg/L) indicates oxygen-demanding organic pollution overwhelming the water body's self-purification.")
    ph = _f(tab.get("ph"))
    if ph is not None and ph < 6.5:
        out.append(f"Acidic ingress or pipe corrosion at pH {_num(ph, 1)} can mobilise metals from distribution lines and sediments.")
    iron = _f(tab.get("Iron"))
    if iron is not None and iron > 0.3:
        out.append(f"Iron-rich groundwater or corroding iron mains causing rusty discoloration (iron {_num(iron, 2)} mg/L).")
    if (visual or {}).get("predicted_class") == "clear_water" and not out:
        out.append("No contamination driver is evident/optically dominant; residual risk is invisible dissolved or microbial contamination, which only laboratory testing can exclude.")
    if not out:
        out.append("No dominant contamination driver can be isolated from the measured signals; source-protection inspection and repeat sampling are advised.")
    return out[:5]


def _lab_followup(hazards: list[str], tab: dict) -> list[str]:
    out: list[str] = []

    def add(items):
        for i in items:
            if i not in out:
                out.append(i)

    if "algal_bloom" in hazards:
        add(["Microcystin-LR cyanotoxin quantification (ELISA/LC-MS) at an accredited laboratory",
             "Chlorophyll-a with phytoplankton identification and cyanobacteria cell counts",
             "Total nitrogen and total phosphorus (nutrient-loading assessment)"])
    if "black_sewage" in hazards:
        add(["BOD5 (5-day biochemical oxygen demand) and COD (chemical oxygen demand)",
             "E. coli / fecal coliform counts with ammonia and a dissolved-oxygen profile"])
    if "foam_oil" in hazards:
        add(["Surfactant screening (MBAS) and oil & grease / petroleum hydrocarbon analysis",
             "COD and BOD5 to quantify detergent and organic-effluent load"])
    if "heavy_mud" in hazards or "mild_turbidity" in hazards:
        add(["Total suspended solids, turbidity (NTU), and true colour after settling",
             "Iron and manganese (sediment-associated metals)"])
    if "high_nitrate" in hazards:
        add(["Nitrate and nitrite by ion chromatography, plus ammonia/TKN",
             "Repeat nitrate sampling after rainfall and after fertiliser application"])
    if "high_arsenic" in hazards:
        add(["ICP-MS arsenic speciation with a full heavy-metals panel (lead, cadmium, chromium)",
             "Iron, manganese, and phosphate (arsenic mobilisation indicators)"])
    if "high_salinity" in hazards:
        add(["TDS, electrical conductivity, chloride, sodium, and hardness panel"])
    add(["E. coli / thermotolerant coliform bacteriological panel (microbial safety cannot be assessed optically)"])
    if tab.get("Arsenic") is None and "high_arsenic" not in hazards:
        add(["Arsenic by ICP-MS — not measured in this inspection"])
    if tab.get("Nitrate") is None and "high_nitrate" not in hazards:
        add(["Nitrate and nitrite — not measured in this inspection"])
    add(["Full BIS IS 10500 / WHO physicochemical panel at an accredited (NABL/ISO 17025) laboratory",
         "Repeat sampling within 48 hours and after the next rainfall event"])
    return out[:8]


def _civic_letter(ctx: dict, hazards: list[str], severity: str, wri, standard: str,
                    citations: list[str], reg: dict) -> dict:
    location = ctx.get("location_label") or "specified location"
    lat, lng = ctx.get("latitude"), ctx.get("longitude")
    gps_text = f" (GPS {lat}, {lng})" if lat is not None and lng is not None else " (GPS not tagged)"
    timestamp = ctx.get("timestamp") or "recorded at inspection"
    hash_raw = ctx.get("record_hash") or ctx.get("image_sha256") or ctx.get("inspection_hash") or ctx.get("sha256") or ""
    if hash_raw:
        prefix = str(hash_raw)[:12] + ("…" if len(str(hash_raw)) > 12 else "")
        hash_line = f"SHA-256 record anchor: {prefix} (full hash recorded in the AquaLens civic ledger)."
    else:
        hash_line = "A SHA-256 ledger anchor is issued automatically when this record is committed to the AquaLens civic ledger."
    primary = _HAZARD_LABELS.get(hazards[0], "water quality hazard") if hazards else "water quality hazard"
    if any(h in hazards for h in ("black_sewage", "foam_oil")):
        authority = "The Executive Engineer, Municipal Sewerage and Water Board (copy: State Pollution Control Board, for discharge-source tracing)"
    else:
        authority = "The Executive Engineer, Local Municipal Water Board (copy: State Pollution Control Board)"
    subject = (f"Urgent Water Quality Escalation — {primary} at {location}"
               if severity in ("WARNING", "CRITICAL")
               else f"Water Quality Inspection Report — {location}")
    violations = reg.get("violations") or []
    violation_text = "; ".join(v["message"] for v in violations[:4]) or \
        "no measured chemical exceedance; this escalation is precautionary, based on optical/visual evidence"
    evidence = "; ".join(citations[:5])
    formal_body = (
        f"From: AquaLens SDG-6 Field Inspection (citizen-submitted, hash-verified)\n"
        f"To: {authority}\n"
        f"Subject: {subject}\n\n"
        f"Respected Sir/Madam,\n"
        f"This formal escalation is submitted through AquaLens for the {ctx.get('water_type', 'water source')} "
        f"at {location}{gps_text}, inspected at {timestamp}. {hash_line}\n\n"
        f"Measured severity is {severity} (Water Risk Index {_num(wri, 0)}/100) under {standard} guidelines. "
        f"The dominant hazard identified is {primary}. Evidence: {evidence}. "
        f"Regulatory exceedances recorded: {violation_text}.\n\n"
        f"We request urgent source inspection, public notification if warranted, discharge-source tracing, "
        f"and remediation, with a confirmation/reference number shared back through the AquaLens civic desk. "
        f"Until clearance, residents are advised to use a verified alternate safe source.\n\n"
        f"Submitted via AquaLens — SDG 6 Clean Water & Sanitation verification platform. "
        f"Full empirical citations are embedded in the attached inspection record."
    )
    return {"subject": subject, "target_authority": authority, "formal_body": formal_body}


def _summary(ctx: dict, hazards: list[str], severity: str, wri, standard: str,
             citations: list[str]) -> str:
    location = ctx.get("location_label") or "the inspected location"
    primary = _HAZARD_LABELS.get(hazards[0], "water quality hazard") if hazards else "water quality hazard"
    s1 = (f"The {ctx.get('water_type', 'water source')} at {location} is classified {severity} "
          f"(Water Risk Index {_num(wri, 0)}/100) under {standard} guidelines, driven primarily by {primary}.")
    evidence = "; ".join(citations[:4]) if citations else "field measurements recorded at inspection"
    s2 = f"Key measurements include {evidence}."
    if any(h in hazards for h in ("black_sewage", "foam_oil")):
        s3 = ("Do not drink, boil, or touch this water; switch immediately to a verified safe source "
              "and await accredited laboratory confirmation and municipal clearance.")
    elif "algal_bloom" in hazards:
        s3 = ("Do not drink this water and do not boil it, because boiling ruptures cyanobacteria cells and releases "
              "heat-stable microcystin toxins; use a verified alternate safe source until laboratory clearance.")
    elif any(h in hazards for h in ("high_nitrate", "high_arsenic", "high_salinity")):
        s3 = ("Do not drink this water and do not boil it, because boiling concentrates dissolved contaminants "
              "instead of removing them; use a verified alternate safe source and certified treatment only.")
    elif "heavy_mud" in hazards or "mild_turbidity" in hazards:
        s3 = ("Do not drink it untreated; use an alternate source where possible, or settle, decant, and filter "
              "before disinfecting, and confirm safety through accredited laboratory testing.")
    else:
        s3 = ("The water appears clear, but appearance cannot prove safety, so boil for one minute or use a certified "
              "purifier before drinking until laboratory testing confirms full compliance.")
    return f"{s1} {s2} {s3}"


def _uncertainty(ctx: dict, hazards: list[str], tab: dict) -> str:
    parts = ["Visual inspection cannot detect colorless dissolved toxins (arsenic, lead, nitrates) or microbial "
             "pathogens; optical clarity must never be read as chemical or bacteriological safety."]
    missing = [name for key, name in (("Arsenic", "arsenic"), ("Nitrate", "nitrate"), ("Fluoride", "fluoride"))
               if tab.get(key) is None]
    if missing:
        parts.append(f"Not measured in this inspection: {', '.join(missing)}.")
    parts.append("Microbial pathogens (bacteria, viruses, protozoa) were not measured by optical or "
                 "physicochemical field methods unless a bacteriological panel is commissioned.")
    if any(h in hazards for h in ("high_nitrate", "high_arsenic")):
        parts.append("Boiling concentrates dissolved nitrate/arsenic and must not be presented as treatment for this hazard.")
    elif "algal_bloom" in hazards:
        parts.append("Boiling does not destroy heat-stable algal toxins and must not be used as treatment.")
    elif "black_sewage" in hazards:
        parts.append("Boiling addresses only some microbes and does not make sewage-contaminated water safe to drink or touch.")
    parts.append(f"Report generated locally by {OFFLINE_MODEL_LABEL} from the verified field measurements; "
                 "no cloud model was required for this assessment.")
    return " ".join(parts)


def build_offline_triage(ctx: dict) -> dict:
    """Synthesize a schema-valid triage report from verified machine outputs."""
    ctx = ctx or {}
    cv = ctx.get("cv") or {}
    ml = ctx.get("ml") or {}
    reg = ctx.get("regulatory") or {}
    fusion = ctx.get("fusion") or {}
    tab = ctx.get("tabular_norm") or {}
    visual = cv.get("visual_ml") if isinstance(cv.get("visual_ml"), dict) else None
    vlm = ctx.get("vlm_inspection") or cv.get("vlm_inspection")
    if not isinstance(vlm, dict):
        vlm = None

    severity = _severity(fusion)
    wri = fusion.get("water_risk_index", 0)
    standard = reg.get("standard") or ctx.get("regulatory_standard") or "WHO"
    hazards = _detect_hazards(cv, tab, visual, vlm)
    citations = _citations(ctx, cv, ml, reg, fusion, severity)
    escalation = severity in ("WARNING", "CRITICAL") or bool(fusion.get("safety_overrides")) or any(
        h in hazards for h in ("black_sewage", "algal_bloom", "foam_oil", "high_nitrate", "high_arsenic"))

    return {
        "severity": severity,
        "executive_summary": _summary(ctx, hazards, severity, wri, standard, citations),
        "empirical_citations": citations,
        "immediate_public_health_actions": _precautions(hazards, severity),
        "likely_contamination_drivers": _drivers(hazards, cv, tab, visual),
        "recommended_lab_followup": _lab_followup(hazards, tab),
        "civic_escalation_required": bool(escalation),
        "civic_escalation_letter": _civic_letter(ctx, hazards, severity, wri, standard, citations, reg),
        "uncertainty_and_limitations": _uncertainty(ctx, hazards, tab),
    }


synthesize_offline_triage = build_offline_triage

import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion, type Variants } from "framer-motion";
import {
  Ban, Camera, Check, ChevronDown, ClipboardCheck, CloudRain, Eye, Filter, Flame, FlaskConical,
  Layers, LayoutGrid, RotateCcw, ScanLine, ShieldCheck, Sparkles, Sun, TriangleAlert, X, Zap,
} from "lucide-react";
import { apiGet } from "../api/client";
import { PageHeader, SurfaceCard } from "../components/ui/primitives";
import { useAuthStore } from "../store/authStore";
import type { InspectionRecord } from "../types";

const reveal: Variants = {
  hidden: { opacity: 0, y: 20 },
  show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: "easeOut" } },
};

function scrollToId(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ---------------------------------- Module 1: Forel-Ule decoder ---------------------------------- */

const FUI_STOPS: [number, string][] = [[1, "#2b6cb0"], [5, "#4299c8"], [9, "#38b2a3"], [13, "#48bb78"], [17, "#d69e2e"], [21, "#975a16"]];

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function fuiColor(fui: number): string {
  for (let i = 0; i < FUI_STOPS.length - 1; i++) {
    const [f0, c0] = FUI_STOPS[i];
    const [f1, c1] = FUI_STOPS[i + 1];
    if (fui >= f0 && fui <= f1) {
      const t = (fui - f0) / (f1 - f0);
      const a = hexToRgb(c0);
      const b = hexToRgb(c1);
      const mix = a.map((v, idx) => Math.round(v + (b[idx] - v) * t));
      return `rgb(${mix[0]}, ${mix[1]}, ${mix[2]})`;
    }
  }
  return "#975a16";
}

interface FuiInfo { type: string; meaning: string; cause: string; guidance: string; caution: boolean }

function fuiInfo(fui: number): FuiInfo {
  if (fui <= 3) return {
    type: "Clear Oceanic Water",
    meaning: "Deep-blue water absorbs most scattered light — the signature of very clean open water.",
    cause: "Very low phytoplankton and dissolved organic matter (oligotrophic conditions).",
    guidance: "Visually excellent — but clarity says nothing about dissolved contaminants. Confirm with a test strip or scan before drinking.",
    caution: false,
  };
  if (fui <= 6) return {
    type: "Clear Coastal Water",
    meaning: "Blue water with slight green scattering as tiny particles and plankton appear.",
    cause: "Low-to-moderate phytoplankton; generally healthy coastal or lake water.",
    guidance: "Usually fine for outdoor use. Run a quick scan or strip test before treating it as drinking water.",
    caution: false,
  };
  if (fui <= 9) return {
    type: "Blue-Green Coastal Water",
    meaning: "Blue-green tint from growing phytoplankton populations scattering green light.",
    cause: "Nutrient-fed plankton growth, often after warm, sunny spells.",
    guidance: "Test before drinking. Filter out sediment and disinfect; recheck turbidity and nitrate.",
    caution: false,
  };
  if (fui <= 12) return {
    type: "Green Productive Water",
    meaning: "Clear green colour — algae are now a major part of what the camera sees.",
    cause: "Algal growth fed by nutrients (nitrate, phosphate) from runoff or stagnation.",
    guidance: "Avoid drinking untreated. Filter, then disinfect; if a surface scum is present, switch source and report it.",
    caution: true,
  };
  if (fui <= 15) return {
    type: "Green-Brown Transition Water",
    meaning: "Green gives way to olive-brown: algae plus dissolved humic matter absorbing blue light.",
    cause: "Dense algal populations mixed with soil-derived organic colour after rain.",
    guidance: "Do not drink untreated. Use a filtered/alternate supply and get turbidity, nitrate and bacterial tests done.",
    caution: true,
  };
  if (fui <= 18) return {
    type: "Brown Coastal / Humic Water",
    meaning: "Strong brown colour from humic substances and fine suspended sediment.",
    cause: "Heavy runoff, wetland drainage, or sediment disturbance washing into the source.",
    guidance: "Avoid untreated use. Settle and sediment-filter first, then disinfect — and lab-test before drinking.",
    caution: true,
  };
  return {
    type: "Humic Brown / Sediment-Laden Water",
    meaning: "Swamp-brown water where dissolved organics and mud dominate the optical signal.",
    cause: "Flood runoff, decaying vegetation, or extreme sediment load.",
    guidance: "Do not drink. Switch to a verified alternate supply until lab results confirm safety after treatment.",
    caution: true,
  };
}

/* ---------------------------------- Module 2: Symptom lookup ---------------------------------- */

interface Symptom { id: string; label: string; cause: string; doNow: string; test: string }

const SYMPTOMS: Symptom[] = [
  {
    id: "green",
    label: "Green / Scummy Surface",
    cause: "An algal bloom is likely — rapid algae growth fed by nutrients. Some blooms are cyanobacteria ('blue-green algae'), which can release toxins.",
    doNow: "Do not drink, cook with, or swim in the water. Keep children and pets away from scum. Brush floating scum aside — never skim and taste. Use an alternate supply and report dense blooms.",
    test: "Take a photo for a Forel-Ule reading, then seek a lab cyanotoxin (microcystin) test — test strips cannot detect algal toxins.",
  },
  {
    id: "muddy",
    label: "Muddy / Cloudy After Rain",
    cause: "Rain has washed soil and runoff into the source, suspending fine sediment — and potentially microbes and chemicals — in the water.",
    doNow: "Let it settle, then strain through a clean cloth and a sediment filter. Disinfect after filtering (boiling or approved chlorination). Avoid drinking the cloudiest first flush.",
    test: "Turbidity strip or meter — aim below 5 NTU (WHO); BIS IS 10500 acceptable limit is 1 NTU. Retest pH and disinfectant after clearing.",
  },
  {
    id: "salty",
    label: "Salty or Metallic Taste",
    cause: "Dissolved salts (high TDS / salinity intrusion) or dissolved metals such as iron — both invisible to a camera.",
    doNow: "Do not rely on boiling: it concentrates salts as water evaporates. Prefer an RO unit or a verified alternate source until the cause is known.",
    test: "TDS/EC meter for salinity; a lab panel for iron and other metals if the taste is metallic or bitter.",
  },
  {
    id: "egg",
    label: "Rotten Egg Odor",
    cause: "Hydrogen sulfide gas from oxygen-starved decay — bacteria breaking down organic matter in wells, tanks, or plumbing.",
    doNow: "Ventilate the area and avoid drinking the water until tested. Do not lean into tanks or confined spaces where gas can collect. Flush lines after ventilation if advised locally.",
    test: "Lab bacterial (E. coli) and sulfide test; check dissolved oxygen if you have a field meter.",
  },
  {
    id: "clearfarm",
    label: "Clear Water Near Farms/Industry",
    cause: "The dangerous trap: nitrate, fluoride, arsenic, pesticides and industrial chemicals can all be present in perfectly clear, normal-tasting water.",
    doNow: "Treat clear-looking water near farms or industry as untested, not safe. Prefer a verified source until results come back.",
    test: "Nitrate test strip now, plus a lab screen for arsenic, fluoride and pesticides — a photo scan alone cannot clear this water.",
  },
];

/* ---------------------------------- Module 3: Treatment matrix ---------------------------------- */

interface Treatment {
  id: string; icon: React.ReactNode; title: string; verdict: string;
  removes: string[]; doesNot: string[]; bestFor: string; watch: string;
}

const TREATMENTS: Treatment[] = [
  {
    id: "boil",
    icon: <Flame size={20} />,
    title: "Rolling Boil (1–3 min)",
    verdict: "Best for microbes only",
    removes: ["Bacteria & viruses", "Most parasites (e.g. Giardia)"],
    doesNot: ["Arsenic — NOT removed", "Nitrate — NOT removed", "TDS / salinity — boiling concentrates them as water evaporates"],
    bestFor: "Clear water with suspected microbial contamination, e.g. after flooding.",
    watch: "Bring to a rolling boil (big, bubbling surface) for 1 minute — up to 3 minutes at high altitude. Boiling never removes dissolved chemicals; it makes them stronger per litre.",
  },
  {
    id: "ro",
    icon: <Filter size={20} />,
    title: "Reverse Osmosis (RO)",
    verdict: "Broadest household removal",
    removes: ["TDS & salinity", "Arsenic", "Fluoride", "Nitrate", "Hardness (calcium & magnesium)"],
    doesNot: ["Bacteria/viruses — unless a UV/UF stage is fitted"],
    bestFor: "High-TDS, brackish, or chemically contaminated groundwater.",
    watch: "Needs water pressure and membrane changes on schedule. RO rejects 25–50% of feed water — plan where the reject line drains.",
  },
  {
    id: "carbon",
    icon: <Layers size={20} />,
    title: "Activated Carbon / Sediment Filter",
    verdict: "Taste, chlorine & cloudiness",
    removes: ["Chlorine taste & odour", "Organic carbon & many organics", "Silt & turbidity"],
    doesNot: ["TDS, nitrate, fluoride, arsenic", "Bacteria/viruses — it is not a disinfectant"],
    bestFor: "Municipal water that looks or tastes off, or as a pre-filter before boiling/UV.",
    watch: "Replace cartridges on schedule — an exhausted carbon filter can itself harbour bacteria and stop working silently.",
  },
  {
    id: "avoid",
    icon: <Ban size={20} />,
    title: "Do Not Use / Alternate Supply",
    verdict: "When in doubt, don't drink it",
    removes: ["The risk itself — you switch source entirely"],
    doesNot: ["Nothing needed: no household method is trusted here"],
    bestFor: "Severe arsenic or industrial spills, and dense cyanobacteria blooms.",
    watch: "Use a verified alternate source (sealed RO plant, tanker, tested neighbour well) and escalate the source so authorities can act.",
  },
];

/* ---------------------------------- Module 4: Contaminant pocket cards ---------------------------------- */

interface Contaminant {
  id: string; name: string; unit: string; who: string; bis: string;
  visible: boolean; health: string; action: string;
}

const CONTAMINANTS: Contaminant[] = [
  {
    id: "ph", name: "pH", unit: "pH units",
    who: "6.5–8.5", bis: "6.5–8.5 (no relaxation)",
    visible: false,
    health: "Outside this range water tastes sour or metallic, corrodes pipes (mobilising lead and copper), and disinfection works poorly. Strong extremes irritate skin and the gut.",
    action: "Correct pH before other treatment, and retest after any plumbing or source change.",
  },
  {
    id: "turbidity", name: "Turbidity", unit: "NTU",
    who: "< 5 NTU (aim < 1 NTU for disinfection)", bis: "1 NTU acceptable · 5 NTU permissible",
    visible: true,
    health: "Cloudiness shields bacteria and viruses from chlorine and UV, and signals runoff that may carry pathogens and chemicals into the supply.",
    action: "Settle, then sediment-filter. Retest until below 5 NTU before disinfecting.",
  },
  {
    id: "tds", name: "TDS (Total Dissolved Solids)", unit: "mg/L",
    who: "< 1,000 mg/L, palatable", bis: "500 mg/L acceptable · 2,000 mg/L permissible",
    visible: false,
    health: "High TDS tastes salty or bitter and can upset digestion; it is also a marker for salinity intrusion and other dissolved contaminants.",
    action: "Boiling won't help — it concentrates salts. Use RO or an alternate source.",
  },
  {
    id: "nitrate", name: "Nitrate", unit: "mg/L as NO₃⁻",
    who: "50 mg/L", bis: "45 mg/L (no relaxation)",
    visible: false,
    health: "Excess nitrate converts to nitrite and blocks oxygen transport in infants' blood ('blue-baby syndrome'). Long-term excess carries further health risks.",
    action: "RO, distillation or ion exchange. For formula-fed babies, use a verified low-nitrate source first.",
  },
  {
    id: "fluoride", name: "Fluoride", unit: "mg/L",
    who: "1.5 mg/L", bis: "1.0 mg/L acceptable · 1.5 mg/L permissible",
    visible: false,
    health: "Too much fluoride over years causes dental and skeletal fluorosis — crippling bone disease. Too little raises tooth-decay risk.",
    action: "RO or activated-alumina filters treat high-fluoride groundwater. Don't over-correct below ~0.5 mg/L.",
  },
  {
    id: "arsenic", name: "Arsenic", unit: "mg/L (µg/L)",
    who: "0.01 mg/L (10 µg/L)", bis: "0.01 mg/L (no relaxation)",
    visible: false,
    health: "Chronic arsenic poisoning damages skin, nerves and organs and increases cancer risk — with no taste, colour, or smell to warn you.",
    action: "Only lab-verified RO or arsenic-adsorption media. Use an alternate source until treatment is proven by test.",
  },
];

/* ---------------------------------- Module 5: Capture checklist ---------------------------------- */

const CHECKLIST = [
  {
    icon: <Camera size={20} />,
    title: "Frame the Water Itself",
    do: ["Water surface or glass fills at least half the frame", "Plain, uncluttered background behind the glass"],
    avoid: ["Fingers, shadows or reflections over the surface", "Coloured cups or bottles tinting the sample"],
  },
  {
    icon: <Sun size={20} />,
    title: "Use Natural Daylight",
    do: ["Shoot near a window or outdoors in daylight", "Hold the phone steady with two hands, tap to focus on the water"],
    avoid: ["Camera flash (it flattens colour)", "Backlighting, sun glare, or yellow room lighting"],
  },
  {
    icon: <LayoutGrid size={20} />,
    title: "Include the Test Strip",
    do: ["Strip lying flat beside the glass, all colour blocks visible", "Wait the full reaction time printed on the strip pack"],
    avoid: ["Wet, curled or expired strips", "Strips photographed before colours fully develop"],
  },
  {
    icon: <RotateCcw size={20} />,
    title: "Retake if Blurry",
    do: ["Take 2–3 quick tries and keep the sharpest", "Wipe the lens first — a smudge ruins colour readings"],
    avoid: ["Rushing one shaky shot", "Digital zoom, which destroys fine detail"],
  },
];

/* ---------------------------------- Personalization ---------------------------------- */

type IssueKey = "algal" | "turbidity" | "nitrate" | "salinity";

interface Issue {
  key: IssueKey; label: string; detail: string; count: number;
  symptomId?: string; cardId?: string; targetId: string;
}

function detectIssues(pool: InspectionRecord[]): Issue[] {
  let algal = 0, turbidity = 0, nitrate = 0, salinity = 0;
  for (const r of pool) {
    const cv = (r.cv_metrics ?? {}) as Record<string, unknown>;
    const fui = Number(cv.forel_ule_index);
    if (Number.isFinite(fui) && fui >= 11) algal++;
    const tab = r.tabular_inputs ?? {};
    if (typeof tab.Turbidity === "number" && tab.Turbidity > 5) turbidity++;
    if (typeof tab.Nitrate === "number" && tab.Nitrate > 45) nitrate++;
    if ((typeof tab.Solids === "number" && tab.Solids > 1000) || (typeof tab.Chloride === "number" && tab.Chloride > 250)) salinity++;
  }
  const issues: Issue[] = [];
  if (algal) issues.push({ key: "algal", label: "Algal Blooms", count: algal, detail: "green-brown Forel-Ule readings (FUI 11+)", symptomId: "green", targetId: "guide-symptoms" });
  if (turbidity) issues.push({ key: "turbidity", label: "High Turbidity", count: turbidity, detail: "cloudy water above 5 NTU", symptomId: "muddy", targetId: "guide-symptoms" });
  if (nitrate) issues.push({ key: "nitrate", label: "High Nitrate", count: nitrate, detail: "nitrate above the 45 mg/L BIS limit", cardId: "nitrate", targetId: "guide-cards" });
  if (salinity) issues.push({ key: "salinity", label: "Coastal Salinity / High TDS", count: salinity, detail: "dissolved solids above 1,000 mg/L", symptomId: "salty", cardId: "tds", targetId: "guide-symptoms" });
  return issues;
}

function ModuleShell({
  id, kicker, title, subtitle, children,
}: {
  id: string; kicker: string; title: string; subtitle: string; children: React.ReactNode;
}) {
  return (
    <motion.section
      id={id}
      variants={reveal}
      initial="hidden"
      whileInView="show"
      viewport={{ once: true, margin: "-60px" }}
      className="scroll-mt-24"
    >
      <SurfaceCard
        title={
          <span className="flex items-center gap-2.5">
            <span className="chip bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25">{kicker}</span>
            {title}
          </span>
        }
        subtitle={subtitle}
      >
        {children}
      </SurfaceCard>
    </motion.section>
  );
}

export function CitizenGuidePage({ goScan }: { goScan: () => void }) {
  const user = useAuthStore((s) => s.user);
  const [records, setRecords] = useState<InspectionRecord[] | null>(null);
  const [fui, setFui] = useState(3);
  const [symptomId, setSymptomId] = useState("green");
  const [treatmentId, setTreatmentId] = useState("boil");
  const [expandedCard, setExpandedCard] = useState<string | null>(null);
  const defaultsApplied = useRef(false);

  useEffect(() => {
    apiGet<InspectionRecord[]>("/api/records?limit=50")
      .then(setRecords)
      .catch(() => setRecords([]));
  }, []);

  const ownScans = useMemo(
    () => (records ?? []).filter((r) => r.user_id === user?.id),
    [records, user?.id],
  );
  const nearbyAlerts = useMemo(
    () => (records ?? []).filter((r) => r.severity === "WARNING" || r.severity === "CRITICAL"),
    [records],
  );
  const issues = useMemo(() => {
    const pool = [...nearbyAlerts, ...ownScans.filter((r) => r.severity !== "SAFE")];
    return detectIssues(pool);
  }, [nearbyAlerts, ownScans]);

  useEffect(() => {
    if (!records || defaultsApplied.current) return;
    defaultsApplied.current = true;
    const algal = issues.find((i) => i.key === "algal");
    if (algal) setFui(13);
    const firstSymptom = issues.find((i) => i.symptomId);
    if (firstSymptom?.symptomId) setSymptomId(firstSymptom.symptomId);
    const firstCard = issues.find((i) => i.cardId && !i.symptomId);
    if (firstCard?.cardId) setExpandedCard(firstCard.cardId);
  }, [records, issues]);

  function jumpToIssue(issue: Issue) {
    if (issue.symptomId) setSymptomId(issue.symptomId);
    if (issue.cardId && issue.targetId === "guide-cards") setExpandedCard(issue.cardId);
    scrollToId(issue.targetId);
  }

  const info = fuiInfo(fui);
  const symptom = SYMPTOMS.find((s) => s.id === symptomId) ?? SYMPTOMS[0];
  const treatment = TREATMENTS.find((t) => t.id === treatmentId) ?? TREATMENTS[0];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Water Safety Guide"
        subtitle="Your personal field handbook — decode water colours, identify problems fast, and treat water safely."
        actions={
          <button type="button" className="btn-primary" onClick={goScan}>
            <ScanLine size={16} /> Scan My Water Now
          </button>
        }
      />

      {/* Personalization banner */}
      {records === null ? (
        <div className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs p-6 text-sm text-slate-500 dark:text-slate-400">
          Checking your neighbourhood readings…
        </div>
      ) : issues.length > 0 ? (
        <motion.section
          variants={reveal}
          initial="hidden"
          animate="show"
          className="rounded-2xl border border-amber-300/70 dark:border-amber-400/30 bg-amber-50 dark:bg-amber-500/[0.08] p-6"
          aria-label="Recommended for your water profile"
        >
          <div className="flex flex-wrap items-center gap-2.5">
            <TriangleAlert size={19} className="text-amber-600 dark:text-amber-400" />
            <h2 className="font-semibold tracking-tight text-slate-950 dark:text-slate-50">Recommended for Your Water Profile</h2>
            <span className="chip bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-400/40">
              Recommended Based on Nearby Alerts
            </span>
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-2.5 leading-relaxed">
            Based on your last {ownScans.length} scan{ownScans.length === 1 ? "" : "s"} and {nearbyAlerts.length} nearby
            advisor{nearbyAlerts.length === 1 ? "y" : "ies"}, these modules match real local issues right now:
          </p>
          <div className="flex flex-wrap gap-2 mt-4">
            {issues.map((issue) => (
              <button
                key={issue.key}
                type="button"
                onClick={() => jumpToIssue(issue)}
                className="inline-flex items-center gap-2 rounded-full border border-amber-400/50 bg-white/80 dark:bg-white/[0.06] px-3.5 py-1.5 text-sm font-medium text-slate-800 dark:text-slate-100 hover:border-amber-500 transition-colors"
              >
                <Sparkles size={14} className="text-amber-600 dark:text-amber-400" />
                {issue.label}
                <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                  {issue.count} reading{issue.count === 1 ? "" : "s"} · {issue.detail}
                </span>
              </button>
            ))}
          </div>
        </motion.section>
      ) : (
        <motion.section
          variants={reveal}
          initial="hidden"
          animate="show"
          className="rounded-2xl border border-emerald-300/70 dark:border-emerald-400/30 bg-emerald-50 dark:bg-emerald-500/[0.08] p-6"
          aria-label="All clear near you"
        >
          <div className="flex flex-wrap items-center gap-2.5">
            <ShieldCheck size={19} className="text-emerald-600 dark:text-emerald-400" />
            <h2 className="font-semibold tracking-tight text-slate-950 dark:text-slate-50">All Clear Near You — Keep It That Way</h2>
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-2.5 leading-relaxed">
            No nearby advisories and nothing flagged in your recent scans. Stay ahead with routine testing: scan monthly,
            retest within 24 hours after heavy rain or flooding, and check again after any plumbing work. Before monsoon
            season, clean storage tanks and verify your backup source.
          </p>
          <div className="flex flex-wrap gap-2 mt-4">
            <button
              type="button"
              onClick={() => scrollToId("guide-capture")}
              className="inline-flex items-center gap-2 rounded-full border border-emerald-400/50 bg-white/80 dark:bg-white/[0.06] px-3.5 py-1.5 text-sm font-medium text-slate-800 dark:text-slate-100 hover:border-emerald-500 transition-colors"
            >
              <CloudRain size={14} className="text-emerald-600 dark:text-emerald-400" /> Monsoon-ready photo tips
            </button>
            <button
              type="button"
              onClick={() => scrollToId("guide-cards")}
              className="inline-flex items-center gap-2 rounded-full border border-emerald-400/50 bg-white/80 dark:bg-white/[0.06] px-3.5 py-1.5 text-sm font-medium text-slate-800 dark:text-slate-100 hover:border-emerald-500 transition-colors"
            >
              <FlaskConical size={14} className="text-emerald-600 dark:text-emerald-400" /> Routine contaminant limits
            </button>
          </div>
        </motion.section>
      )}

      {/* Module 1 — Forel-Ule decoder */}
      <ModuleShell
        id="guide-fui"
        kicker="Module 1"
        title="21-Colour Forel-Ule Water Decoder"
        subtitle="Tap any swatch from deep-ocean blue (FUI 1) to humic brown (FUI 21) to decode what your water's colour is telling you."
      >
        <div className="flex gap-1.5 overflow-x-auto pb-2 pt-1 px-0.5" role="radiogroup" aria-label="Forel-Ule index">
          {Array.from({ length: 21 }, (_, i) => i + 1).map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={fui === n}
              aria-label={`Forel-Ule ${n}`}
              onClick={() => setFui(n)}
              className="flex-none w-11 group"
            >
              <span
                className={`block h-16 rounded-lg border border-slate-900/10 dark:border-white/10 transition-transform ${
                  fui === n ? "ring-2 ring-slate-900 dark:ring-white ring-offset-2 ring-offset-white dark:ring-offset-[#111114] scale-105" : "group-hover:scale-105"
                }`}
                style={{ backgroundColor: fuiColor(n) }}
              />
              <span className={`block mt-1.5 text-center text-[11px] tabular-nums ${fui === n ? "font-bold text-slate-900 dark:text-white" : "text-slate-500 dark:text-slate-400"}`}>
                {n}
              </span>
            </button>
          ))}
        </div>
        <AnimatePresence mode="wait">
          <motion.div
            key={fui}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
            className="grid sm:grid-cols-[112px_1fr] gap-5 mt-4 rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-slate-50/70 dark:bg-white/[0.03] p-5"
          >
            <div
              className="h-28 w-28 rounded-2xl border border-slate-900/10 dark:border-white/10 grid place-items-center"
              style={{ backgroundColor: fuiColor(fui) }}
            >
              <span className="text-white font-bold tracking-tight drop-shadow-[0_1px_2px_rgba(0,0,0,0.45)]">
                FUI {fui}<span className="text-white/70 font-medium">/21</span>
              </span>
            </div>
            <div className="grid sm:grid-cols-2 gap-x-6 gap-y-4">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Water Type</p>
                <p className="font-semibold tracking-tight mt-1 text-slate-900 dark:text-slate-50">{info.type}</p>
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Optical Meaning</p>
                <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 leading-relaxed">{info.meaning}</p>
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Likely Cause</p>
                <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 leading-relaxed">{info.cause}</p>
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Immediate Safety Guidance</p>
                <p className={`text-sm mt-1 leading-relaxed ${info.caution ? "text-amber-700 dark:text-amber-300 font-medium" : "text-slate-600 dark:text-slate-300"}`}>
                  {info.guidance}
                </p>
              </div>
            </div>
          </motion.div>
        </AnimatePresence>
      </ModuleShell>

      {/* Module 2 — Symptom lookup */}
      <ModuleShell
        id="guide-symptoms"
        kicker="Module 2"
        title="Quick Symptom & Emergency Lookup"
        subtitle="Something looks, tastes, or smells off? Pick what you observe to get the likely cause and your next step."
      >
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Water symptoms">
          {SYMPTOMS.map((s) => {
            const selected = symptomId === s.id;
            return (
              <button
                key={s.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setSymptomId(s.id)}
                className={`rounded-full px-4 py-2 text-sm font-medium border transition-colors ${
                  selected
                    ? "bg-[#0F172A] hover:bg-[#1E293B] text-white border-[#0F172A] dark:bg-sky-600 dark:border-sky-600"
                    : "bg-white dark:bg-white/[0.04] text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-sky-500/50"
                }`}
              >
                {s.label}
              </button>
            );
          })}
        </div>
        <AnimatePresence mode="wait">
          <motion.div
            key={symptom.id}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
            className="grid md:grid-cols-3 gap-4 mt-5"
          >
            <div className="rounded-xl border border-slate-200/80 dark:border-white/[0.08] bg-slate-50/70 dark:bg-white/[0.03] p-4">
              <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <FlaskConical size={13} className="text-[#0284C7]" /> Likely Cause
              </p>
              <p className="text-sm text-slate-700 dark:text-slate-200 mt-2 leading-relaxed">{symptom.cause}</p>
            </div>
            <div className="rounded-xl border border-amber-300/60 dark:border-amber-400/25 bg-amber-50 dark:bg-amber-500/[0.07] p-4">
              <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-amber-600 dark:text-amber-400">
                <Zap size={13} /> What to Do Right Now
              </p>
              <p className="text-sm text-slate-700 dark:text-slate-200 mt-2 leading-relaxed">{symptom.doNow}</p>
            </div>
            <div className="rounded-xl border border-slate-200/80 dark:border-white/[0.08] bg-slate-50/70 dark:bg-white/[0.03] p-4">
              <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <ClipboardCheck size={13} className="text-[#0284C7]" /> Test Strip / Lab Check to Run
              </p>
              <p className="text-sm text-slate-700 dark:text-slate-200 mt-2 leading-relaxed">{symptom.test}</p>
            </div>
          </motion.div>
        </AnimatePresence>
      </ModuleShell>

      {/* Module 3 — Treatment decision matrix */}
      <ModuleShell
        id="guide-treatment"
        kicker="Module 3"
        title="Household Treatment Decision Matrix"
        subtitle="Four common responses compared honestly — including what each method cannot do. Tap a card for the fine print."
      >
        <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">
          {TREATMENTS.map((t) => {
            const selected = treatmentId === t.id;
            return (
              <button
                key={t.id}
                type="button"
                aria-pressed={selected}
                onClick={() => setTreatmentId(t.id)}
                className={`rounded-2xl border p-5 text-left bg-white dark:bg-white/[0.03] transition-all ${
                  selected
                    ? "border-sky-500 shadow-[0_0_0_1px_rgba(2,132,199,0.5)]"
                    : "border-slate-200/80 dark:border-white/[0.08] hover:border-sky-400/60"
                }`}
              >
                <span className="grid place-items-center w-11 h-11 rounded-xl bg-sky-500/10 border border-sky-500/25 text-[#0284C7] dark:text-sky-300">
                  {t.icon}
                </span>
                <h3 className="font-semibold tracking-tight mt-3.5 text-slate-900 dark:text-slate-50">{t.title}</h3>
                <p className="text-xs font-medium text-[#0284C7] dark:text-sky-300 mt-1">{t.verdict}</p>
                <ul className="mt-3.5 space-y-1.5">
                  {t.removes.map((item) => (
                    <li key={item} className="flex gap-1.5 text-[13px] text-slate-600 dark:text-slate-300 leading-snug">
                      <Check size={14} className="text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" /> {item}
                    </li>
                  ))}
                  {t.doesNot.map((item) => (
                    <li key={item} className="flex gap-1.5 text-[13px] text-rose-600 dark:text-rose-400 leading-snug font-medium">
                      <X size={14} className="shrink-0 mt-0.5" /> {item}
                    </li>
                  ))}
                </ul>
              </button>
            );
          })}
        </div>
        <AnimatePresence mode="wait">
          <motion.div
            key={treatment.id}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
            className="grid md:grid-cols-2 gap-4 mt-4 rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-slate-50/70 dark:bg-white/[0.03] p-5"
          >
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Best for</p>
              <p className="text-sm text-slate-700 dark:text-slate-200 mt-1.5 leading-relaxed">{treatment.bestFor}</p>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-600 dark:text-amber-400">Watch out</p>
              <p className="text-sm text-slate-700 dark:text-slate-200 mt-1.5 leading-relaxed">{treatment.watch}</p>
            </div>
          </motion.div>
        </AnimatePresence>
      </ModuleShell>

      {/* Module 4 — Contaminant pocket cards */}
      <ModuleShell
        id="guide-cards"
        kicker="Module 4"
        title="Contaminant Pocket Cards"
        subtitle="WHO and BIS IS 10500:2012 limits for the six parameters that matter most. Tap a card for health impact and next steps."
      >
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {CONTAMINANTS.map((c) => {
            const expanded = expandedCard === c.id;
            return (
              <div
                key={c.id}
                className={`rounded-2xl border bg-white dark:bg-white/[0.03] overflow-hidden transition-colors ${
                  expanded ? "border-sky-500 shadow-[0_0_0_1px_rgba(2,132,199,0.5)]" : "border-slate-200/80 dark:border-white/[0.08]"
                }`}
              >
                <button
                  type="button"
                  aria-expanded={expanded}
                  onClick={() => setExpandedCard(expanded ? null : c.id)}
                  className="w-full p-5 text-left"
                >
                  <div className="flex items-start gap-2">
                    <div className="min-w-0 mr-auto">
                      <h3 className="font-semibold tracking-tight text-slate-900 dark:text-slate-50">{c.name}</h3>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{c.unit}</p>
                    </div>
                    <span
                      className={`chip border shrink-0 ${
                        c.visible
                          ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400"
                          : "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-400"
                      }`}
                    >
                      {c.visible ? <><Eye size={11} /> Visible</> : <><FlaskConical size={11} /> Invisible (Needs Strip/Lab)</>}
                    </span>
                  </div>
                  <dl className="mt-4 space-y-1.5 text-sm">
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500 dark:text-slate-400 font-medium">WHO limit</dt>
                      <dd className="font-semibold tabular-nums text-slate-800 dark:text-slate-100 text-right">{c.who}</dd>
                    </div>
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500 dark:text-slate-400 font-medium">BIS IS 10500</dt>
                      <dd className="font-semibold tabular-nums text-slate-800 dark:text-slate-100 text-right">{c.bis}</dd>
                    </div>
                  </dl>
                  <span className="flex items-center gap-1 text-xs font-medium text-[#0284C7] dark:text-sky-300 mt-3.5">
                    {expanded ? "Hide health impact" : "Health impact & what to do"}
                    <ChevronDown size={14} className={`transition-transform ${expanded ? "rotate-180" : ""}`} />
                  </span>
                </button>
                <AnimatePresence initial={false}>
                  {expanded && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.25, ease: "easeOut" }}
                      className="overflow-hidden"
                    >
                      <div className="px-5 pb-5 space-y-3">
                        <div className="border-t border-slate-100 dark:border-white/[0.08] pt-3.5">
                          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Health impact</p>
                          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 leading-relaxed">{c.health}</p>
                        </div>
                        <div>
                          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">What to do if over the limit</p>
                          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 leading-relaxed">{c.action}</p>
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            );
          })}
        </div>
      </ModuleShell>

      {/* Module 5 — Capture checklist */}
      <ModuleShell
        id="guide-capture"
        kicker="Module 5"
        title="4-Step Visual Field Capture Checklist"
        subtitle="Ninety percent of a good scan is a good photo. Four habits that make your readings trustworthy."
      >
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {CHECKLIST.map((step, i) => (
            <div
              key={step.title}
              className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-white/[0.03] p-5"
            >
              <div className="flex items-center justify-between">
                <span className="grid place-items-center w-11 h-11 rounded-xl bg-sky-500/10 border border-sky-500/25 text-[#0284C7] dark:text-sky-300">
                  {step.icon}
                </span>
                <span className="font-mono text-sm text-slate-500 dark:text-slate-400 tabular-nums">{String(i + 1).padStart(2, "0")}</span>
              </div>
              <h3 className="font-semibold tracking-tight mt-3.5 text-slate-900 dark:text-slate-50">{step.title}</h3>
              <ul className="mt-3 space-y-1.5">
                {step.do.map((item) => (
                  <li key={item} className="flex gap-1.5 text-[13px] text-slate-600 dark:text-slate-300 leading-snug">
                    <Check size={14} className="text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" /> {item}
                  </li>
                ))}
                {step.avoid.map((item) => (
                  <li key={item} className="flex gap-1.5 text-[13px] text-rose-600 dark:text-rose-400 leading-snug">
                    <X size={14} className="shrink-0 mt-0.5" /> {item}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-5 rounded-2xl border border-sky-200/80 dark:border-sky-500/25 bg-[#F0F9FF] dark:bg-sky-500/[0.06] p-5">
          <p className="text-sm text-slate-700 dark:text-slate-200 leading-relaxed flex-1 min-w-[240px]">
            Ready to put it into practice? A 30-second scan now teaches you more than any guide — photo, strips, verdict,
            all sealed to the ledger.
          </p>
          <button type="button" className="btn-primary shrink-0" onClick={goScan}>
            <ScanLine size={16} /> Start 30-Second Water Scan
          </button>
        </div>
      </ModuleShell>
    </div>
  );
}

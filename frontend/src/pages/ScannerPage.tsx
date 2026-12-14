import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { Camera, ChevronDown, ChevronsLeftRight, FileImage, Info, Loader2, MapPin, ScanLine, Sparkles, UploadCloud } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiPost, apiUpload, downloadPdf } from "../api/client";
import { WaterRiskGauge } from "../components/analytics/WaterRiskGauge";
import { FuiWheel } from "../components/scanner/FuiWheel";
import { LocationPickMap } from "../components/scanner/LocationPickMap";
import { Meter, SeverityBadge } from "../components/ui";
import { useToast } from "../components/ui/toast";
import { PageHeader, SegmentedControl } from "../components/ui/primitives";
import { CitizenSafetyCard } from "../components/diagnostics/CitizenSafetyCard";
import { ExecutionModeBadge } from "../components/diagnostics/ExecutionModeBadge";
import { ResearcherDiagnosticPanel } from "../components/diagnostics/ResearcherDiagnosticPanel";
import { humanModel, humanMode } from "../lib/format";
import { useAuthStore } from "../store/authStore";
import type { InspectionRecord } from "../types";
import { PARAM_FIELDS, SEVERITY_COLORS } from "../types";

type Tab = "compare" | "fui";
type DossierTab = "visual" | "ml" | "triage";

const PARAM_GROUPS: { title: string; keys: string[] }[] = [
  { title: "Physical", keys: ["ph", "Turbidity", "Water_Temp_C", "Dissolved_Oxygen"] },
  { title: "Minerals & Salinity", keys: ["Solids", "Hardness", "Conductivity", "Sulfate", "Chloride"] },
  { title: "Disinfection & Organics", keys: ["Chloramines", "Organic_carbon", "Trihalomethanes"] },
  { title: "Toxicants & Heavy Metals", keys: ["Arsenic", "Nitrate", "Fluoride", "Iron"] },
];

const PARAM_HINTS: Record<string, string> = {
  ph: "WHO limit: 6.5–8.5", Turbidity: "WHO limit: ≤ 5 NTU", Solids: "WHO TDS ≤ 1000 mg/L",
  Hardness: "WHO ≤ 500 mg/L", Chloramines: "WHO ≤ 3 mg/L", Sulfate: "WHO ≤ 250 mg/L",
  Conductivity: "BIS ≤ 1500 µS/cm", Organic_carbon: "BIS ≤ 4 mg/L", Trihalomethanes: "WHO ≤ 100 µg/L",
  Nitrate: "WHO ≤ 50 mg/L", Fluoride: "WHO ≤ 1.5 mg/L", Chloride: "WHO ≤ 250 mg/L",
  Dissolved_Oxygen: "≥ 5 mg/L healthy", Iron: "WHO ≤ 0.3 mg/L", Arsenic: "WHO ≤ 0.01 mg/L",
  Water_Temp_C: "ambient reference",
};

const SCAN_SESSION_KEY = "aqualens-scanner-session-v1";

const SAMPLES = [
  { file: "clear_tap.jpg", title: "Clear tap water", note: "Clean and clear" },
  { file: "algal_lake.jpg", title: "Algal lake water", note: "Green algae bloom" },
  { file: "turbid_river.jpg", title: "Turbid river water", note: "Muddy, sediment-rich" },
];

function WriRing({ value, color }: { value: number; color: string }) {
  const r = 36;
  const circumference = 2 * Math.PI * r;
  const clamped = Math.min(100, Math.max(0, value));
  return (
    <div className="relative w-[88px] h-[88px] shrink-0" role="img" aria-label={`Water Risk Index ${Math.round(clamped)} of 100`}>
      <svg width="88" height="88" viewBox="0 0 88 88" className="-rotate-90">
        <circle cx="44" cy="44" r={r} fill="none" strokeWidth="8" className="stroke-slate-900/10 dark:stroke-white/15" />
        <motion.circle
          cx="44"
          cy="44"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: circumference * (1 - clamped / 100) }}
          transition={{ duration: 0.9, ease: "easeOut" }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <p className="text-xl font-semibold leading-none tabular-nums">{Math.round(clamped)}</p>
          <p className="text-[9px] uppercase tracking-wide opacity-60 mt-1">WRI / 100</p>
        </div>
      </div>
    </div>
  );
}

function LaserSweep() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      <motion.div
        className="absolute inset-x-0"
        initial={{ top: "2%" }}
        animate={{ top: ["2%", "94%", "2%"] }}
        transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
      >
        <div className="h-14 -translate-y-1/2 bg-gradient-to-b from-transparent via-sky-400/25 to-transparent" />
        <div className="absolute inset-x-0 top-1/2 h-[3px] -translate-y-1/2 bg-sky-400 shadow-[0_0_16px_3px_rgba(56,189,248,0.85)]" />
      </motion.div>
    </div>
  );
}

const FUI_STOPS_21: [number, string][] = [[1, "#2b6cb0"], [5, "#4299c8"], [9, "#38b2a3"], [13, "#48bb78"], [17, "#d69e2e"], [21, "#975a16"]];

function fuiHex(fui: number): string {
  for (let i = 0; i < FUI_STOPS_21.length - 1; i++) {
    const [f0, c0] = FUI_STOPS_21[i];
    const [f1, c1] = FUI_STOPS_21[i + 1];
    if (fui >= f0 && fui <= f1) {
      const t = (fui - f0) / (f1 - f0);
      const parse = (h: string) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
      const a = parse(c0);
      const b = parse(c1);
      return `rgb(${a.map((v, idx) => Math.round(v + (b[idx] - v) * t)).join(", ")})`;
    }
  }
  return "#975a16";
}

function FuiScaleBar({ value }: { value: number }) {
  const clamped = Math.min(21, Math.max(1, Number.isFinite(value) && value > 0 ? Math.round(value) : 1));
  const pct = ((clamped - 0.5) / 21) * 100;
  return (
    <div className="mt-9 px-1">
      <div className="relative">
        <motion.div
          initial={{ left: "0%" }}
          animate={{ left: `${pct}%` }}
          transition={{ type: "spring", stiffness: 110, damping: 18 }}
          className="absolute -top-8 -translate-x-1/2 flex flex-col items-center"
        >
          <span className="chip bg-[#0F172A] text-white border border-[#0F172A] dark:bg-white dark:text-slate-900 dark:border-white tabular-nums shadow-sm">
            FUI {clamped}
          </span>
        </motion.div>
        <div className="flex h-4 rounded-full overflow-hidden border border-slate-900/10 dark:border-white/10" role="img" aria-label={`Forel-Ule colour scale, detected index ${clamped} of 21`}>
          {Array.from({ length: 21 }, (_, i) => i + 1).map((n) => (
            <span key={n} className="flex-1 h-full" style={{ backgroundColor: fuiHex(n) }} />
          ))}
        </div>
        <motion.div
          initial={{ left: "0%" }}
          animate={{ left: `${pct}%` }}
          transition={{ type: "spring", stiffness: 110, damping: 18 }}
          className="absolute top-0 -translate-x-1/2 w-1 h-[22px] -mt-[3px] bg-slate-900 dark:bg-white rounded shadow"
          aria-hidden="true"
        />
      </div>
      <div className="flex justify-between text-[10px] text-slate-500 dark:text-slate-400 mt-1.5 tabular-nums">
        <span>1 · Ocean blue</span>
        <span>Detected FUI {clamped}/21</span>
        <span>21 · Humic brown</span>
      </div>
    </div>
  );
}

function CompareSlider({
  original,
  overlay,
  split,
  onSplit,
}: {
  original: string;
  overlay: string;
  split: number;
  onSplit: (v: number) => void;
}) {
  return (
    <div>
      <div className="relative rounded-xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-black aspect-[4/3] max-h-[420px] select-none touch-none">
        <img src={overlay} alt="OpenCV anomaly and ROI overlay" draggable={false} className="absolute inset-0 h-full w-full object-cover" />
        <img
          src={original}
          alt="Original water photo"
          draggable={false}
          className="absolute inset-0 h-full w-full object-cover"
          style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
        />
        <span className="pointer-events-none absolute top-2.5 left-2.5 chip bg-slate-950/70 text-white border border-white/20 backdrop-blur">Original Photo</span>
        <span className="pointer-events-none absolute top-2.5 right-2.5 chip bg-slate-950/70 text-white border border-white/20 backdrop-blur">OpenCV Anomaly &amp; ROI Overlay</span>
        <div className="pointer-events-none absolute inset-y-0" style={{ left: `${split}%` }}>
          <div className="absolute inset-y-0 -translate-x-1/2 w-[3px] bg-white shadow-[0_0_10px_rgba(0,0,0,0.55)]" />
          <div className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 grid place-items-center w-9 h-9 rounded-full bg-white text-slate-800 shadow-lg border border-slate-200">
            <ChevronsLeftRight size={17} />
          </div>
        </div>
        <input
          type="range"
          min={0}
          max={100}
          value={split}
          onChange={(e) => onSplit(Number(e.target.value))}
          aria-label="Drag to compare original photo (left) with CV overlay (right)"
          className="absolute inset-0 w-full h-full opacity-0 cursor-ew-resize"
        />
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400 mt-2 text-center">Drag the handle to compare before / after — original on the left, OpenCV anomaly &amp; ROI overlay on the right.</p>
    </div>
  );
}

const STRIP_META: Record<string, { label: string; unit: string; decimals: number }> = {
  ph: { label: "pH", unit: "", decimals: 1 },
  chlorine: { label: "Chlorine", unit: "mg/L", decimals: 2 },
  hardness: { label: "Hardness", unit: "mg/L", decimals: 0 },
  nitrate: { label: "Nitrate", unit: "mg/L", decimals: 1 },
};

export function ScannerPage({ openRecord }: { openRecord: (id: string) => void }) {
  const [step, setStep] = useState(1);
  const [maxStep, setMaxStep] = useState(1);
  const [captureTab, setCaptureTab] = useState<"upload" | "camera">("upload");
  const [dossierTab, setDossierTab] = useState<DossierTab>("visual");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [testStrip, setTestStrip] = useState(false);
  const [standard, setStandard] = useState("WHO");
  const [waterType, setWaterType] = useState("drinking");
  const [location, setLocation] = useState("");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<InspectionRecord | null>(null);
  const [tab, setTab] = useState<Tab>("compare");
  const [splitPos, setSplitPos] = useState(55);
  const [escalating, setEscalating] = useState(false);
  const [camOn, setCamOn] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const dragCounter = useRef(0);
  const [dragging, setDragging] = useState(false);
  const role = useAuthStore((s) => s.user?.role);
  const toast = useToast();
  const isCitizen = role === "citizen";
  const [showTech, setShowTech] = useState(false);
  const previewDataRef = useRef<string | null>(null);
  const restoredRef = useRef(false);

  // Restore the current scan session (result survives in-app navigation
  // without a forced rescan). We stay on Step 1 — the user explicitly picks
  // "View Current Safety Report" or Step 3 in the stepper to return.
  useEffect(() => {
    if (restoredRef.current) return;
    restoredRef.current = true;
    try {
      const raw = window.sessionStorage.getItem(SCAN_SESSION_KEY);
      if (!raw) return;
      const saved = JSON.parse(raw) as {
        result?: InspectionRecord; values?: Record<string, string>; standard?: string;
        waterType?: string; location?: string; lat?: string; lng?: string;
        testStrip?: boolean; previewData?: string | null;
      };
      if (!saved.result) return;
      setResult(saved.result);
      setMaxStep(3);
      if (saved.values) setValues(saved.values);
      if (saved.standard) setStandard(saved.standard);
      if (saved.waterType) setWaterType(saved.waterType);
      if (saved.location !== undefined) setLocation(saved.location);
      if (saved.lat !== undefined) setLat(saved.lat);
      if (saved.lng !== undefined) setLng(saved.lng);
      if (saved.testStrip !== undefined) setTestStrip(saved.testStrip);
      if (saved.previewData) {
        previewDataRef.current = saved.previewData;
        setPreview(saved.previewData);
        void fetch(saved.previewData)
          .then((r) => r.blob())
          .then((blob) => setFile(new File([blob], "water-sample.png", { type: blob.type || "image/png" })))
          .catch(() => undefined);
      }
    } catch { /* corrupted/oversized session — start fresh */ }
  }, []);

  function persistSession(res: InspectionRecord) {
    try {
      window.sessionStorage.setItem(SCAN_SESSION_KEY, JSON.stringify({
        result: res, values, standard, waterType, location, lat, lng, testStrip,
        previewData: previewDataRef.current,
      }));
    } catch { /* quota exceeded (large photo) — React state still preserves the scan */ }
  }

  function startNewScan() {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setCamOn(false);
    if (preview && preview.startsWith("blob:")) URL.revokeObjectURL(preview);
    previewDataRef.current = null;
    try { window.sessionStorage.removeItem(SCAN_SESSION_KEY); } catch { /* ignore */ }
    setResult(null); setFile(null); setPreview(null);
    setValues({}); setLocation(""); setLat(""); setLng("");
    setTestStrip(false); setStandard("WHO"); setWaterType("drinking");
    setError(""); setTab("compare"); setDossierTab("visual");
    setMaxStep(1); setStep(1);
  }

  function goToStep(s: number) {
    if (busy) return; // never navigate mid-analysis — the report is still being computed
    if (s <= maxStep) setStep(s);
  }

  function advanceToStep2() {
    setMaxStep((m) => Math.max(m, 2));
    setStep(2);
  }

  function openFilePicker() {
    fileInputRef.current?.click();
  }

const filled = PARAM_FIELDS.filter((f) => values[f.key] !== undefined && values[f.key] !== "").length;

  function setImageFile(f: File) {
    // Load preview ONLY — never auto-advance. The user moves to Step 2
    // exclusively via "Continue to Chemistry & Location →".
    setFile(f);
    if (preview && preview.startsWith("blob:")) URL.revokeObjectURL(preview);
    setPreview(URL.createObjectURL(f));
    const reader = new FileReader();
    reader.onload = () => { previewDataRef.current = typeof reader.result === "string" ? reader.result : null; };
    reader.readAsDataURL(f);
  }

  async function loadSample(name: string) {
    try {
      const res = await fetch(`/samples/${name}`);
      const blob = await res.blob();
      setImageFile(new File([blob], name, { type: "image/png" }));
    } catch { setError("Could not load sample image — backend samples unavailable."); }
  }

  useEffect(() => {
    if (camOn && videoRef.current && streamRef.current) videoRef.current.srcObject = streamRef.current;
  }, [camOn]);

  async function startCamera() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true });
      streamRef.current = stream;
      if (videoRef.current) videoRef.current.srcObject = stream;
      setCamOn(true);
    } catch { setError("Camera permission denied or unavailable."); }
  }

  function capturePhoto() {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth || 640; canvas.height = video.videoHeight || 480;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    streamRef.current?.getTracks().forEach((t) => t.stop());
    setCamOn(false);
    canvas.toBlob((blob) => { if (blob) setImageFile(new File([blob], "webcam-water.png", { type: "image/png" })); }, "image/png");
  }

  function locate() {
    if (!navigator.geolocation) { setError("Geolocation unsupported by this browser."); return; }
    navigator.geolocation.getCurrentPosition(
      (pos) => { setLat(pos.coords.latitude.toFixed(5)); setLng(pos.coords.longitude.toFixed(5)); setLocation(`GPS ${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`); },
      () => setError("GPS fix failed — enter coordinates manually."),
    );
  }

  async function analyze() {
    const hadResult = result !== null;
    setBusy(true); setError("");
    setMaxStep(2); // Step 3 locks until THIS run finishes — no viewing a stale report mid-scan
    try {
      const form = new FormData();
      if (file) form.append("image", file);
      const tabular: Record<string, number> = {};
      for (const f of PARAM_FIELDS) { const v = values[f.key]; if (v !== undefined && v !== "") tabular[f.key] = Number(v); }
      form.append("tabular_json", JSON.stringify(tabular));
      form.append("regulatory_standard", standard);
      form.append("water_type", waterType);
      if (lat) form.append("latitude", lat);
      if (lng) form.append("longitude", lng);
      const effectiveLocation = location.trim() || (lat && lng ? `GPS ${lat}, ${lng}` : "Location not tagged");
      form.append("location_label", effectiveLocation);
      form.append("test_strip_mode", String(testStrip));
      const res = await apiUpload<InspectionRecord>("/api/inspect/scan", form);
      setResult(res);
      persistSession(res);
      setMaxStep(3);
      setStep(3);
      setTab("compare");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed");
      if (hadResult) setMaxStep(3); // prior report remains reachable after a failed re-run
    } finally { setBusy(false); }
  }

  async function escalate() {
    if (!result) return;
    setEscalating(true);
    try {
      await apiPost("/api/civic", { inspection_id: result.id });
      await downloadPdf(result.id);
      toast("Civic escalation filed — verifiable PDF downloaded.");
    } catch (e) { setError(e instanceof Error ? e.message : "Escalation failed"); }
    finally { setEscalating(false); }
  }

  const cv = (result?.cv_metrics || {}) as Record<string, unknown>;
  const ml = (result?.ml_output || {}) as Record<string, unknown>;
  const reg = (result?.regulatory_output || {}) as Record<string, unknown>;
  const perParam = (reg.per_parameter as Record<string, unknown>[] | undefined) || [];
  const attributions = ((ml.feature_attributions as Record<string, unknown>[] | undefined) || []).filter((a) => a.value !== null && a.value !== undefined);
  const coreFields = PARAM_FIELDS.filter((f) => f.core);
  const coreFilled = coreFields.filter((f) => values[f.key] !== undefined && values[f.key] !== "").length;
  const hasCv = result && Object.keys(cv).length > 0;
  const stripEstimates = (cv.test_strip_estimates as Record<string, { value: number; confidence: number; rgb?: [number, number, number] }> | undefined) || {};
  const stripKeys = ["ph", "chlorine", "hardness", "nitrate"].filter((k) => stripEstimates[k]);
  const VERDICTS: Record<string, { label: string; guidance: string; classes: string }> = {
    SAFE: {
      label: "Safe to Drink",
      guidance: "Within safety limits based on the evidence provided.",
      classes: "border-emerald-200 bg-emerald-50 dark:border-emerald-500/25 dark:bg-emerald-500/10",
    },
    ADVISORY: {
      label: "Boil Advisory",
      guidance: "Filter or boil this water before drinking.",
      classes: "border-amber-200 bg-amber-50 dark:border-amber-500/25 dark:bg-amber-500/10",
    },
    WARNING: {
      label: "Do Not Drink",
      guidance: "Avoid drinking this water until it has been retested.",
      classes: "border-orange-200 bg-orange-50 dark:border-orange-500/25 dark:bg-orange-500/10",
    },
    CRITICAL: {
      label: "Do Not Drink",
      guidance: "Do not drink or cook with this water. Use an alternative source.",
      classes: "border-rose-200 bg-rose-50 dark:border-rose-500/25 dark:bg-rose-500/10",
    },
  };
  const verdict = VERDICTS[result?.severity ?? ""] ?? VERDICTS.ADVISORY;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Multimodal Water Scanner"
        subtitle="Take a photo, add a few field readings, and get a plain-language safety report."
      />

      <div className="flex flex-wrap items-center gap-2" role="navigation" aria-label="Scan steps">
        {[1, 2, 3].map((s) => {
          const reached = s <= maxStep;
          const isCurrent = step === s;
          const isDone = s < step || (result !== null && s < 3 && !isCurrent);
          return (
            <span key={s} className="flex items-center gap-2">
              {s > 1 && <span className="text-slate-500 dark:text-slate-400" aria-hidden="true">→</span>}
              <button
                type="button"
                onClick={() => goToStep(s)}
                disabled={busy || !reached}
                aria-current={isCurrent ? "step" : undefined}
                title={busy ? "Analysis running — please wait" : reached ? undefined : s === 2 ? "Available after you continue from Capture" : "Available after you run the analysis"}
                className={`px-4 py-2 rounded-full text-sm font-medium transition-colors ${
                  isCurrent
                    ? "bg-[#0F172A] text-white shadow-sm"
                    : isDone
                      ? "bg-emerald-50 dark:bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-500/30"
                      : reached
                        ? "bg-sky-50 dark:bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-300 dark:border-sky-500/40 hover:border-sky-500"
                        : "bg-slate-100 dark:bg-slate-800 text-slate-400 dark:text-slate-500 cursor-not-allowed opacity-60"
                }`}
              >
                {s === 1 ? "1. Capture" : s === 2 ? "2. Chemistry & Location" : "3. Safety Report"}
              </button>
            </span>
          );
        })}
        {result && (
          <button type="button" className="btn-primary !py-2 ml-auto" disabled={busy} onClick={() => { if (!busy) setStep(3); }}>
            View Current Safety Report →
          </button>
        )}
      </div>

      {error && <p className="text-sm text-rose-500 bg-rose-500/10 border border-rose-400/30 rounded-lg px-3 py-2">{error}</p>}

      {step === 1 && (
        <motion.div initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} className="grid lg:grid-cols-12 gap-6 items-start">
          <div className="card-pad space-y-5 lg:col-span-7">
            <SegmentedControl
              options={[
                { value: "upload", label: <span className="inline-flex items-center gap-1.5"><UploadCloud size={14} /> Upload Photo</span> },
                { value: "camera", label: <span className="inline-flex items-center gap-1.5"><Camera size={14} /> Use Camera</span> },
              ]}
              value={captureTab}
              onChange={setCaptureTab}
              ariaLabel="Capture source"
            />

            {captureTab === "upload" ? (
              <div
                role="button"
                tabIndex={0}
                aria-label="Upload water photo — drag and drop an image or click to browse"
                onClick={openFilePicker}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openFilePicker(); } }}
                onDragEnter={(e) => { e.preventDefault(); e.stopPropagation(); dragCounter.current += 1; setDragging(true); }}
                onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); }}
                onDragLeave={(e) => { e.preventDefault(); e.stopPropagation(); dragCounter.current = Math.max(0, dragCounter.current - 1); if (dragCounter.current === 0) setDragging(false); }}
                onDrop={(e) => {
                  e.preventDefault(); e.stopPropagation();
                  dragCounter.current = 0; setDragging(false);
                  const f = e.dataTransfer.files?.[0];
                  if (f) setImageFile(f);
                }}
                className={`border-2 border-dashed rounded-2xl p-8 flex flex-col items-center gap-2 cursor-pointer transition text-center outline-none ${
                  dragging
                    ? "border-sky-500 bg-sky-500/10 ring-4 ring-sky-400/30 shadow-[0_0_0_2px_rgba(2,132,199,0.35)]"
                    : "border-sky-400/40 hover:bg-sky-500/5"
                }`}
              >
                <FileImage size={36} className="text-sky-500" />
                <span className="font-medium">{dragging ? "Drop the image to analyse" : "Drag & drop or click to choose an image"}</span>
                <span className="text-xs text-slate-500 dark:text-slate-400">PNG / JPG — analysed locally by the OpenCV engine in under 500 ms</span>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  aria-hidden="true"
                  tabIndex={-1}
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) setImageFile(f); }}
                />
              </div>
            ) : camOn ? (
              <div className="space-y-3">
                <video ref={videoRef} autoPlay playsInline muted className="w-full rounded-xl bg-black aspect-video object-cover" />
                <button className="btn-primary w-full justify-center" onClick={capturePhoto}>Capture frame</button>
              </div>
            ) : (
              <div className="rounded-2xl border border-slate-200 dark:border-slate-700 p-6 text-center">
                <video ref={videoRef} className="hidden" />
                <Camera size={28} className="mx-auto text-sky-500 mb-2" />
                <p className="text-sm text-slate-500 dark:text-slate-400 mb-4">Point the camera at a glass of water or the water body. Frames are processed by the backend CV engine.</p>
                <button className="btn-ghost" onClick={() => void startCamera()}><Camera size={16} /> Open camera</button>
              </div>
            )}

            <div>
              <p className="label"><Sparkles size={12} className="inline mr-1" />Reference Water Samples</p>
              <div className="grid grid-cols-3 gap-3">
                {SAMPLES.map((s) => (
                  <button key={s.file} onClick={() => void loadSample(s.file)} className="group text-left rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden hover:border-sky-500/60 hover:shadow-sm transition">
                    <img src={`/samples/${s.file}`} alt={s.title} className="w-full h-24 object-cover group-hover:scale-[1.03] transition" />
                    <span className="block px-2 py-1.5">
                      <span className="block text-[11px] font-bold leading-tight">{s.title}</span>
                      <span className="block text-[10px] text-slate-500 dark:text-slate-400 leading-tight mt-0.5">{s.note}</span>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="card-pad space-y-4 lg:col-span-5">
            <h3 className="font-bold">Live Preview</h3>
            {preview && file ? (
              <div>
                <img src={preview} alt="Water sample preview" className="rounded-xl w-full aspect-video object-cover border border-slate-200 dark:border-slate-800" />
                <p className="label mt-2">Selected: {file.name}</p>
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 aspect-video grid place-items-center text-center p-6">
                <div>
                  <FileImage size={30} className="mx-auto text-slate-300 dark:text-slate-600 mb-2" />
                  <p className="text-sm text-slate-500 dark:text-slate-400">Frame the water sample against a plain background in even light, or align test-strip pads horizontally for colorimetry.</p>
                </div>
              </div>
            )}
            <button type="button" role="switch" aria-checked={testStrip} onClick={() => setTestStrip(!testStrip)}
              className="w-full flex items-center gap-3 rounded-xl border border-slate-200 dark:border-slate-700 px-4 py-3 text-left hover:border-sky-500/50 transition">
              <span className={`relative w-11 h-6 shrink-0 rounded-full transition-colors ${testStrip ? "bg-sky-600" : "bg-slate-300 dark:bg-slate-700"}`}>
                <span className={`absolute top-0.5 w-5 h-5 rounded-full bg-white shadow transition-all ${testStrip ? "left-[22px]" : "left-0.5"}`} />
              </span>
              <span className="text-sm"><b>Test-Strip Auto-Reader</b> <span className="text-slate-500 dark:text-slate-400 block text-xs">Reads pH / chlorine / hardness / nitrate pads from your photo</span></span>
            </button>
            <button className="btn-primary w-full justify-center !py-3" disabled={!file} onClick={advanceToStep2}>
              Continue to Chemistry &amp; Location →
            </button>
            <button className="btn-ghost w-full justify-center" onClick={() => { setFile(null); setPreview(null); previewDataRef.current = null; advanceToStep2(); }}>
              Skip Photo
            </button>
            {result && (
              <div className="flex gap-2 rounded-xl border border-emerald-300 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/10 p-3">
                <button type="button" className="btn-primary flex-1 justify-center" disabled={busy} onClick={() => { if (!busy) setStep(3); }}>
                  View Current Safety Report →
                </button>
                <button type="button" className="btn-ghost" onClick={advanceToStep2}>
                  Re-Run Analysis
                </button>
              </div>
            )}
          </div>
        </motion.div>
      )}

      {step === 2 && (
        <motion.div initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} className="grid lg:grid-cols-3 gap-4">
          <div className="card-pad lg:col-span-2 space-y-5">
            <div className="grid sm:grid-cols-3 gap-4">
              <div><label className="label">Regulatory standard</label>
                <select className="input" value={standard} onChange={(e) => setStandard(e.target.value)}>
                  <option value="WHO">WHO Guidelines</option><option value="BIS">BIS IS 10500:2012</option>
                  <option value="EPA">US EPA</option><option value="CPCB">CPCB Surface Water</option>
                </select></div>
              <div><label className="label">Water source type</label>
                <select className="input" value={waterType} onChange={(e) => setWaterType(e.target.value)}>
                  <option value="drinking">Drinking / Tap</option><option value="surface">Surface (lake/river)</option>
                  <option value="groundwater">Groundwater / Borewell</option><option value="municipal">Municipal supply</option>
                </select></div>
              <div><label className="label">Location label</label>
                <input className="input" placeholder="e.g. Bellandur Lake outfall" value={location} onChange={(e) => setLocation(e.target.value)} /></div>
              <div><label className="label">Quick regional presets</label>
                <select className="input" defaultValue="" onChange={(e) => {
                  const presets: Record<string, [string, string, string]> = {
                    bengaluru: ["12.9716", "77.5946", "Bengaluru"], delhi: ["28.7040", "77.2280", "Yamuna Wazirabad, Delhi"],
                    chennai: ["13.2120", "80.3190", "Ennore, Chennai"], hyderabad: ["17.4230", "78.4740", "Hussain Sagar, Hyderabad"],
                    nashik: ["19.9930", "73.8080", "Godavari Ghats, Nashik"], udaipur: ["24.5760", "73.6780", "Lake Pichola, Udaipur"],
                  };
                  const p = presets[e.target.value];
                  if (p) { setLat(p[0]); setLng(p[1]); setLocation(p[2]); }
                }}>
                  <option value="">Choose a city…</option>
                  <option value="bengaluru">Bengaluru</option><option value="delhi">Delhi (Yamuna)</option>
                  <option value="chennai">Chennai (Ennore)</option><option value="hyderabad">Hyderabad</option>
                  <option value="nashik">Nashik (Godavari)</option><option value="udaipur">Udaipur (Pichola)</option>
                </select></div>
              <div><label className="label">Latitude</label><input className="input font-mono" value={lat} onChange={(e) => setLat(e.target.value)} placeholder="12.9235" /></div>
              <div><label className="label">Longitude</label><input className="input font-mono" value={lng} onChange={(e) => setLng(e.target.value)} placeholder="77.6572" /></div>
              <div className="flex items-end"><button className="btn-ghost w-full justify-center" onClick={locate}><MapPin size={16} /> Use My GPS</button></div>
            </div>

            <div>
              <p className="label">Sampling location — click the map to drop your pin</p>
              <LocationPickMap
                lat={lat}
                lng={lng}
                onPick={(la, lo) => { setLat(la); setLng(lo); }}
              />
              <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1.5">
                Click anywhere to set latitude/longitude — or use GPS / a regional preset above. No manual guessing needed.
              </p>
            </div>

            <div>
              <p className="font-bold mb-1">Field chemistry parameters</p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mb-3">Leave any field blank — the ML model is missingness-aware and the fusion engine reweights accordingly. Extended parameters feed the regulatory engine.</p>
              <div className="space-y-5">
                {PARAM_GROUPS.map((group) => (
                  <div key={group.title}>
                    <p className="text-xs font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400 mb-2">{group.title}</p>
                    <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
                      {group.keys.map((key) => {
                        const f = PARAM_FIELDS.find((p) => p.key === key);
                        if (!f) return null;
                        return (
                          <div key={f.key}>
                            <label className="label">{f.label} {f.unit && <span className="normal-case font-normal">({f.unit})</span>} {f.core && <span className="text-sky-600 dark:text-sky-400 normal-case">· core</span>}</label>
                            <input type="number" className="input" min={f.min} max={f.max} step={f.step} value={values[f.key] || ""}
                              onChange={(e) => setValues({ ...values, [f.key]: e.target.value })} placeholder="not measured" />
                            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">{PARAM_HINTS[f.key]}</p>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="space-y-4">
            <div className="card-pad">
              <h3 className="font-bold mb-3">Data Completeness</h3>
              <div className="flex items-center gap-4">
                <div className="relative w-[76px] h-[76px] shrink-0">
                  <svg viewBox="0 0 76 76" className="w-full h-full -rotate-90">
                    <circle cx="38" cy="38" r="32" fill="none" strokeWidth="7" className="stroke-slate-200 dark:stroke-slate-800" />
                    <circle cx="38" cy="38" r="32" fill="none" strokeWidth="7" strokeLinecap="round"
                      className={coreFilled >= 6 ? "stroke-emerald-500" : coreFilled >= 3 ? "stroke-amber-500" : "stroke-rose-500"}
                      strokeDasharray={2 * Math.PI * 32} strokeDashoffset={2 * Math.PI * 32 * (1 - coreFilled / 9)} />
                  </svg>
                  <div className="absolute inset-0 grid place-items-center text-center">
                    <p className="text-sm font-extrabold leading-none">{coreFilled}<span className="text-slate-500 dark:text-slate-400 font-semibold">/9</span></p>
                  </div>
                </div>
                <div>
                  <p className="font-semibold text-sm">{coreFilled}/9 core parameters — Imputation-tolerant ML active</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{filled} of {PARAM_FIELDS.length} total fields supplied.</p>
                </div>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-3">
                {filled === 0 ? "Image-only mode: potability certainty is explicitly capped and a dissolved-toxin warning will be shown."
                  : filled < 3 ? "Few chemical parameters supplied — visual evidence will be weighted higher."
                  : "Sufficient chemistry for full multimodal fusion."}
              </p>
              {preview && (
                <div className="relative rounded-xl mt-4 overflow-hidden border border-slate-200 dark:border-slate-800">
                  <img src={preview} alt="Selected water" className="w-full h-36 object-cover" />
                  {busy && <LaserSweep />}
                </div>
              )}
            </div>
            <button className="btn-primary w-full justify-center !py-3" disabled={busy} onClick={() => void analyze()}>
              {busy ? <Loader2 className="animate-spin" size={18} /> : <ScanLine size={18} />} {busy ? "Running CV + ML + Regulatory + AI triage…" : result ? "Re-Run Analysis" : "Run Water Analysis"}
            </button>
            {result && (
              <button type="button" className="btn-ghost w-full justify-center" disabled={busy} onClick={() => { if (!busy) setStep(3); }}>
                View Current Safety Report →
              </button>
            )}
            <button className="btn-ghost w-full justify-center" disabled={busy} onClick={() => { if (!busy) setStep(1); }}>← Back to Capture</button>
          </div>
        </motion.div>
      )}

      {step === 3 && result && (
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          {busy && <div className="h-1 bg-sky-600 laser-line rounded" />}
          <div className="flex flex-wrap items-center gap-2">
            <ExecutionModeBadge record={result} />
            {result.record_hash && (
              <span className="chip bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30 mt-3" title={`Record hash ${result.record_hash}`}>
                SHA-256 Verified ✓
              </span>
            )}
            <button type="button" className="btn-ghost mt-3 ml-auto" onClick={startNewScan}>
              Start New Scan
            </button>
          </div>
          {isCitizen ? (
            <CitizenSafetyCard record={result} onReportPdf={() => void downloadPdf(result.id)} />
          ) : (
          <div className={`rounded-2xl border p-6 flex flex-wrap items-center gap-5 ${verdict.classes}`}>
            <div className="flex-1 min-w-[220px]">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Safety Verdict
              </p>
              <p className="text-2xl font-semibold tracking-tight text-slate-950 dark:text-slate-50 mt-1.5">
                {verdict.label}
              </p>
              <p className="text-sm text-slate-600 dark:text-slate-300 mt-1.5">{verdict.guidance}</p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-2.5 capitalize">
                {result.location_label || "Water inspection"} · {result.water_type} ·{" "}
                {humanMode(result.fusion?.mode, result.fusion?.mode_label)}
              </p>
            </div>
            <WriRing value={Number(result.fusion_score)} color={SEVERITY_COLORS[result.severity] || "#0284C7"} />
          </div>
          )}

          {!isCitizen && <ResearcherDiagnosticPanel record={result} includeVisualEvidence={false} />}

          {isCitizen && (
            <button
              type="button"
              aria-expanded={showTech}
              onClick={() => setShowTech((v) => !v)}
              className="w-full flex items-center justify-between gap-3 rounded-2xl border border-slate-200 dark:border-white/[0.08] bg-white dark:bg-[#111114] px-6 py-4 text-left font-semibold text-sm text-slate-800 dark:text-slate-100 shadow-[0_1px_2px_rgba(15,23,42,0.04)]"
            >
              View Technical Details
              <ChevronDown size={18} className={`shrink-0 transition-transform ${showTech ? "rotate-180" : ""}`} aria-hidden="true" />
            </button>
          )}

          <div className={isCitizen && !showTech ? "hidden" : "space-y-4"}>
          <div className="flex gap-1 rounded-full bg-slate-100 dark:bg-slate-800/70 p-1 w-fit max-w-full overflow-x-auto" role="tablist" aria-label="Diagnostic dossier">
            {([["visual", "Visual Inspection"], ["ml", "Water Quality Checks"], ["triage", "Health Advice & Civic Report"]] as [DossierTab, string][]).map(([t, label]) => (
              <button key={t} role="tab" aria-selected={dossierTab === t} onClick={() => setDossierTab(t)}
                className={`px-4 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap transition ${dossierTab === t ? "bg-white dark:bg-slate-900 shadow-sm text-sky-700 dark:text-sky-300" : "text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"}`}>
                {label}
              </button>
            ))}
          </div>

          {dossierTab === "visual" && (
          <div className="card-pad">
              <div className="flex flex-wrap items-center gap-2 mb-4">
                <h3 className="font-bold mr-auto">Visual CV Inspector</h3>
                {([["compare", "Original vs CV Overlay"], ["fui", "Forel-Ule Wheel"]] as [Tab, string][]).map(([t, label]) => (
                  <button key={t} onClick={() => setTab(t)} className={`chip ${tab === t ? "bg-sky-600 text-white" : "bg-slate-200 dark:bg-slate-800"}`}>{label}</button>
                ))}
              </div>
              {tab === "fui" && hasCv ? (
                <div className="flex flex-col items-center py-4"><FuiWheel value={Number(cv.forel_ule_index)} />
                  <p className="text-sm mt-2">{String(cv.forel_ule_label)} &middot; hue angle <span className="font-mono">{String(cv.hue_angle_deg)}°</span></p>
                  <div className="w-full max-w-md mt-2"><FuiScaleBar value={Number(cv.forel_ule_index)} /></div>
                </div>
              ) : (preview || result.overlay_path) ? (
                <>
                  {preview && result.overlay_path ? (
                    <CompareSlider original={preview} overlay={result.overlay_path} split={splitPos} onSplit={setSplitPos} />
                  ) : preview ? (
                    <figure>
                      <figcaption className="label">Original Photo</figcaption>
                      <img src={preview} alt="Original water photo" className="rounded-xl w-full max-h-[360px] object-contain bg-black border border-slate-200 dark:border-slate-800" />
                    </figure>
                  ) : (
                    <figure>
                      <figcaption className="label">CV Anomaly Overlay</figcaption>
                      <img src={result.overlay_path ?? undefined} alt="CV anomaly overlay" className="rounded-xl w-full max-h-[360px] object-contain bg-black border border-slate-200 dark:border-slate-800" />
                    </figure>
                  )}
                  {hasCv && <FuiScaleBar value={Number(cv.forel_ule_index)} />}
                  {hasCv && stripKeys.length > 0 && (
                    <div className="mt-6">
                      <p className="label">Detected Test-Strip Pads</p>
                      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                        {stripKeys.map((k) => {
                          const est = stripEstimates[k];
                          const meta = STRIP_META[k];
                          return (
                            <div key={k} className="rounded-xl border border-slate-200 dark:border-white/[0.08] bg-slate-50/70 dark:bg-white/[0.03] p-3">
                              <span
                                className="block h-10 rounded-lg border border-slate-900/10 dark:border-white/10"
                                style={{ backgroundColor: est.rgb ? `rgb(${est.rgb[0]}, ${est.rgb[1]}, ${est.rgb[2]})` : "#94A3B8" }}
                                aria-hidden="true"
                              />
                              <p className="font-semibold text-sm mt-2 text-slate-900 dark:text-slate-50">{meta.label}</p>
                              <p className="tabular-nums text-slate-800 dark:text-slate-100">
                                {Number(est.value).toFixed(meta.decimals)}
                                {meta.unit && <span className="text-slate-500 dark:text-slate-400 text-xs"> {meta.unit}</span>}
                              </p>
                              <p className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">match confidence {Math.round(Number(est.confidence) * 100)}%</p>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <p className="text-slate-500 dark:text-slate-400 text-sm py-10 text-center">No image supplied — tabular-only diagnostic.</p>
              )}
              {hasCv && (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4 font-mono text-xs">
                  {[
                    ["FUI", `${cv.forel_ule_index}/21`], ["Turbidity proxy", `${cv.visual_turbidity_score}/100`],
                    ["NTU band", cv.estimated_ntu_band], ["Algal risk", cv.algal_bloom_risk],
                    ["Algal area", `${cv.algal_area_pct}%`], ["Foam", `${cv.foam_coverage_pct}%`],
                    ["Sheen score", cv.sheen_score], ["Blurry", cv.is_blurry ? "YES" : "no"],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="rounded-lg bg-slate-100 dark:bg-slate-800/70 px-3 py-2"><span className="block text-[10px] uppercase text-slate-500 dark:text-slate-400">{String(k)}</span><span className="font-semibold">{String(v)}</span></div>
                  ))}
                </div>
              )}
          </div>
          )}

          {dossierTab === "ml" && (
          <div className="grid lg:grid-cols-2 gap-4 items-start">
            <div className="card-pad flex flex-col items-center">
              <h3 className="font-bold self-start mb-2">Unified Risk Assessment</h3>
              <WaterRiskGauge value={result.fusion_score} severity={result.severity} />
              <p className="text-xs font-semibold text-slate-500 dark:text-slate-400 mt-2">{humanMode(result.fusion?.mode, result.fusion?.mode_label)}</p>
              <div className="w-full space-y-3 mt-4">
                <Meter value={Number(ml.potability_percent ?? 0)} label="ML potability probability" color="#10B981" />
                <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                  Confidence band [{String(ml.confidence_interval_low)} – {String(ml.confidence_interval_high)}] · {String(ml.confidence_label)} · completeness {Math.round(Number(ml.data_completeness || 0) * 100)}%
                </p>
                <p className="text-xs text-slate-500 dark:text-slate-400 break-all">Model: {humanModel(result.model_used)} · triage latency {String(result.triage_meta?.latency_ms ?? "—")} ms{result.triage_meta?.fallback_used ? " · offline regulatory fallback" : ""} · SHA-256 {String(result.record_hash || "").slice(0, 16)}… verified</p>
                {(result.fusion?.warnings || []).map((w) => <p key={w} className="text-xs text-amber-600 dark:text-amber-300 bg-amber-500/10 border border-amber-400/30 rounded-lg px-3 py-2">{w}</p>)}
              </div>
            </div>

            <div className="card-pad">
              <h3 className="font-bold mb-3">Regulatory compliance — {String(reg.standard || standard)}</h3>
              <div className="space-y-2">
                {perParam.map((p) => {
                  const lim = (p.permissible_max ?? p.acceptable_max ?? p.critical_threshold) as number | null | undefined;
                  const pct = lim && Number(p.value) >= 0 ? Math.min(100, (Number(p.value) / Number(lim)) * 100) : p.status === "COMPLIANT" ? 65 : 100;
                  const compliant = p.status === "COMPLIANT";
                  return (
                    <div key={String(p.parameter)} className="space-y-1">
                      <div className="flex items-center gap-3 text-sm">
                        <span className="w-36 truncate">{String(p.label)}</span>
                        <span className="flex-1">
                          <span className={`chip ${compliant ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300" : "bg-rose-500/15 text-rose-600 dark:text-rose-300"}`}>{String(p.status)}</span>
                        </span>
                        <span className="font-mono text-xs">{String(p.value)} {String(p.unit)}{lim ? ` / limit ${lim}` : ""}</span>
                      </div>
                      <div className="ml-39 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden" style={{ marginLeft: "9rem" }}>
                        <motion.div className="h-full rounded-full" style={{ background: compliant ? "#10B981" : "#EF4444", width: `${pct}%` }} initial={{ width: 0 }} animate={{ width: `${pct}%` }} transition={{ duration: 0.5 }} />
                      </div>
                    </div>
                  );
                })}
                {perParam.length === 0 && <p className="text-sm text-slate-500 dark:text-slate-400">No chemical parameters measured.</p>}
              </div>
              <h4 className="font-semibold mt-5 mb-2 text-sm">Feature risk contributions</h4>
              <div className="h-52">
                <ResponsiveContainer width="100%" height={208}>
                  <BarChart data={attributions.map((a) => ({ name: String(a.parameter), risk: Number(a.risk_contribution || 0) }))}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.25} /><XAxis dataKey="name" fontSize={10} angle={-30} textAnchor="end" height={50} />
                    <YAxis fontSize={10} /><Tooltip />
                    <Bar dataKey="risk" radius={[5, 5, 0, 0]}>{attributions.map((a) => <Cell key={String(a.parameter)} fill={Number(a.risk_contribution) > 1 ? "#EF4444" : "#10B981"} />)}</Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
          )}

          {dossierTab === "triage" && (
            <div className="card-pad">
              <div className="flex items-center gap-2 mb-3">
                <h3 className="font-bold mr-auto">Grounded AI Triage</h3>
                <SeverityBadge severity={result.triage.severity} />
              </div>
              <p className="text-sm leading-relaxed">{result.triage.executive_summary}</p>
              {result.triage.empirical_citations && result.triage.empirical_citations.length > 0 && (
                <><h4 className="font-semibold text-sm mt-4">Empirical citations</h4><ul className="list-disc ml-5 text-sm text-slate-500 dark:text-slate-400 space-y-1 mt-1">{result.triage.empirical_citations.map((c) => <li key={c}>{c}</li>)}</ul></>
              )}
              {result.triage.immediate_public_health_actions && (
                <><h4 className="font-semibold text-sm mt-4">Immediate public-health actions</h4><ul className="list-disc ml-5 text-sm space-y-1 mt-1">{result.triage.immediate_public_health_actions.map((c) => <li key={c}>{c}</li>)}</ul></>
              )}
              {result.triage.likely_contamination_drivers && (
                <><h4 className="font-semibold text-sm mt-4">Likely contamination drivers</h4><ul className="list-disc ml-5 text-sm text-slate-500 dark:text-slate-400 space-y-1 mt-1">{result.triage.likely_contamination_drivers.map((c) => <li key={c}>{c}</li>)}</ul></>
              )}
              {result.triage.recommended_lab_followup && result.triage.recommended_lab_followup.length > 0 && (
                <><h4 className="font-semibold text-sm mt-4">Recommended lab follow-up</h4><ul className="list-disc ml-5 text-sm text-slate-500 dark:text-slate-400 space-y-1 mt-1">{result.triage.recommended_lab_followup.map((c) => <li key={c}>{c}</li>)}</ul></>
              )}
              {result.triage.uncertainty_and_limitations && <p className="text-xs text-amber-600 dark:text-amber-300 mt-4 bg-amber-500/10 border border-amber-400/20 rounded-lg p-3">{result.triage.uncertainty_and_limitations}</p>}
              <div className="flex flex-wrap gap-2 mt-5">
                <button className="btn-primary" disabled={escalating} onClick={() => void escalate()}>
                  {escalating ? "Generating pack…" : "Generate Civic Escalation Pack (PDF + Ticket)"}
                </button>
                <button className="btn-ghost" onClick={() => void downloadPdf(result.id)}>Download PDF only</button>
                <button className="btn-ghost" onClick={() => openRecord(result.id)}>Open ledger record</button>
                <button className="btn-ghost" onClick={startNewScan}>Start New Scan</button>
              </div>
            </div>
          )}

          <div className="flex gap-3 rounded-2xl border border-[#BAE6FD] dark:border-sky-500/25 bg-[#F0F9FF] dark:bg-sky-500/[0.06] p-5">
            <Info size={18} className="text-[#0284C7] shrink-0 mt-0.5" />
            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              <span className="font-semibold text-slate-800 dark:text-slate-100">Please note:</span> optical
              methods cannot detect dissolved toxins, chemicals, or pathogens. Treat this report as a fast safety
              screen, and always confirm important results with accredited laboratory testing.
            </p>
          </div>
          </div>
        </motion.div>
      )}
    </div>
  );
}

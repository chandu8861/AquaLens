import { Suspense, lazy, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { BrainCircuit, Link2, ScanLine } from "lucide-react";
import { apiGet } from "./api/client";
import { MobileBar, Sidebar } from "./components/layout/Sidebar";
import { humanModel } from "./lib/format";
import { LoginPage } from "./pages/LoginPage";
import { MissionPage } from "./pages/MissionPage";
import { PublicLandingPage } from "./pages/PublicLandingPage";
import { PublicVerifyPage } from "./pages/PublicVerifyPage";
import { useAuthStore } from "./store/authStore";
import type { Page } from "./types";

const AdminOverviewPage = lazy(() => import("./pages/admin/AdminOverviewPage").then((m) => ({ default: m.AdminOverviewPage })));
const AdminConsolePage = lazy(() => import("./pages/admin/AdminConsolePage").then((m) => ({ default: m.AdminConsolePage })));
const PlaygroundPage = lazy(() => import("./pages/admin/PlaygroundPage").then((m) => ({ default: m.PlaygroundPage })));
const RegulatoryPoliciesPage = lazy(() => import("./pages/admin/RegulatoryPoliciesPage").then((m) => ({ default: m.RegulatoryPoliciesPage })));
const UsersAdminPage = lazy(() => import("./pages/admin/UsersAdminPage").then((m) => ({ default: m.UsersAdminPage })));
const CivicDeskPage = lazy(() => import("./pages/CivicDeskPage").then((m) => ({ default: m.CivicDeskPage })));
const CitizenGuidePage = lazy(() => import("./pages/CitizenGuidePage").then((m) => ({ default: m.CitizenGuidePage })));
const CitizenHomePage = lazy(() => import("./pages/CitizenHomePage").then((m) => ({ default: m.CitizenHomePage })));
const OverviewPage = lazy(() => import("./pages/OverviewPage").then((m) => ({ default: m.OverviewPage })));
const BatchLabPage = lazy(() => import("./pages/BatchLabPage").then((m) => ({ default: m.BatchLabPage })));
const MapExplorerPage = lazy(() => import("./pages/MapExplorerPage").then((m) => ({ default: m.MapExplorerPage })));
const RecordDetailPage = lazy(() => import("./pages/RecordDetailPage").then((m) => ({ default: m.RecordDetailPage })));
const ScannerPage = lazy(() => import("./pages/ScannerPage").then((m) => ({ default: m.ScannerPage })));
const SDGImpactPage = lazy(() => import("./pages/SDGImpactPage").then((m) => ({ default: m.SDGImpactPage })));
const SimulatorPage = lazy(() => import("./pages/SimulatorPage").then((m) => ({ default: m.SimulatorPage })));

export default function App() {
  const user = useAuthStore((s) => s.user);
  const [page, setPage] = useState<Page>("landing");
  const [recordId, setRecordId] = useState<string | null>(null);
  const [dark, setDark] = useState(false);
  const [pubRoute, setPubRoute] = useState(() => window.location.pathname);
  useEffect(() => {
    const onPop = () => setPubRoute(window.location.pathname);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  // QR deep link support: civic PDFs link to /records/{id}#{fingerprint}
  const [pendingRecordId, setPendingRecordId] = useState<string | null>(() => {
    const match = window.location.pathname.match(/^\/records\/([^/]+)\/?$/);
    if (match) {
      window.history.replaceState({}, "", "/");
      return match[1];
    }
    return null;
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    if (pendingRecordId && user) {
      setRecordId(pendingRecordId);
      setPage("record");
      setPendingRecordId(null);
    }
  }, [pendingRecordId, user]);

  useEffect(() => { if (!user) { setPage("landing"); setRecordId(null); } }, [user]);

  const verifyMatch = window.location.pathname.match(/^\/verify\/([^/]+)\/?$/);
  if (verifyMatch) return <PublicVerifyPage id={decodeURIComponent(verifyMatch[1])} />;

  if (!user) {
    if (pubRoute === "/mission") return <MissionPage />;
    if (pubRoute === "/login") return <LoginPage />;
    return <PublicLandingPage />;
  }
  if (pubRoute === "/mission") return <MissionPage />;

  function openRecord(id: string) { setRecordId(id); setPage("record"); }
  function go(p: Page) {
    setPage(p); if (p !== "record") setRecordId(null);
    window.scrollTo({ top: 0 });
    document.getElementById("app-scroll")?.scrollTo({ top: 0 });
  }

  const citizenBlocked =
    user.role === "citizen" && (page.startsWith("admin") || page === "simulator" || page === "sdg" || page === "batch");
  const effectivePage = citizenBlocked ? "landing" : page;

  return (
    <div className="h-screen overflow-hidden flex bg-[#F8FAFC] dark:bg-abyss">
      <Sidebar page={page} setPage={go} dark={dark} setDark={setDark} />
      <div id="app-scroll" className="flex-1 min-w-0 flex flex-col overflow-y-auto relative">
        <MobileBar page={page} setPage={go} dark={dark} setDark={setDark} />
        <TopHeader page={page} goScan={() => go("scanner")} />
        <main className="max-w-[1320px] mx-auto px-6 lg:px-10 py-8 space-y-8 w-full flex-1">
          <AnimatePresence mode="wait">
            <motion.div key={page + (recordId || "")} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.22 }}>
              <Suspense fallback={<div className="py-16 text-center text-sm text-slate-500 dark:text-slate-400" role="status">Loading workspace…</div>}>
              {effectivePage === "landing" && (user.role === "citizen"
                ? <CitizenHomePage goScan={() => go("scanner")} goMap={() => go("map")} openRecord={openRecord} />
                : <OverviewPage openRecord={openRecord} />)}
              {effectivePage === "scanner" && <ScannerPage openRecord={openRecord} />}
              {effectivePage === "batch" && <BatchLabPage />}
              {effectivePage === "map" && <MapExplorerPage openRecord={openRecord} />}
              {effectivePage === "record" && recordId && <RecordDetailPage id={recordId} back={() => go("landing")} />}
              {effectivePage === "simulator" && <SimulatorPage />}
              {effectivePage === "civic" && <CivicDeskPage openRecord={openRecord} />}
              {effectivePage === "guide" && <CitizenGuidePage goScan={() => go("scanner")} />}
              {effectivePage === "sdg" && <SDGImpactPage />}
              {effectivePage === "admin-overview" && <AdminOverviewPage go={go} />}
              {effectivePage === "admin-console" && <AdminConsolePage go={go} initialTab="vault" />}
              {effectivePage === "admin-ai" && <AdminConsolePage go={go} initialTab="vault" />}
              {effectivePage === "admin-playground" && <PlaygroundPage />}
              {effectivePage === "admin-arena" && <AdminConsolePage go={go} initialTab="arena" />}
              {effectivePage === "admin-users" && <UsersAdminPage go={go} />}
              {effectivePage === "admin-policies" && <RegulatoryPoliciesPage />}
              {effectivePage === "admin-audit" && <AdminConsolePage go={go} initialTab="audit" />}
              </Suspense>
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
    </div>
  );
}

const PAGE_LABELS: Record<Page, string> = {
  landing: "Overview Dashboard",
  scanner: "Water Scanner",
  batch: "Batch CSV Lab",
  map: "Spatial Water Map",
  record: "Inspection Record",
  simulator: "What-If Simulator",
  civic: "Civic Escalation Desk",
  guide: "Water Safety Guide",
  sdg: "SDG & Diagnostics",
  "admin-overview": "Command Overview",
  "admin-console": "Admin Console",
  "admin-ai": "AI Vault & Router",
  "admin-playground": "Pipeline Playground",
  "admin-arena": "Model Arena",
  "admin-users": "Users & Roles",
  "admin-policies": "Regulatory Policies",
  "admin-audit": "Audit & Ledger",
};

const RESEARCHER_LABELS: Partial<Record<Page, string>> = {
  landing: "Research Overview",
  scanner: "Multimodal Scanner",
  map: "Spatial Analytics",
  civic: "Civic Escalations",
  sdg: "Model & Calibration Lab",
};

const CITIZEN_LABELS: Partial<Record<Page, string>> = {
  landing: "Home",
  scanner: "Scan Water",
  map: "Community Map",
  civic: "My Escalations",
};

const ADMIN_LABELS: Partial<Record<Page, string>> = {
  scanner: "Water Scanner",
  map: "Spatial Map",
  sdg: "Model Lab",
  civic: "Civic Governance",
};

function TopHeader({ page, goScan }: { page: Page; goScan: () => void }) {
  const user = useAuthStore((s) => s.user);
  const citizen = user?.role === "citizen";
  const pageLabel =
    (citizen ? CITIZEN_LABELS[page] : undefined) ??
    (user?.role === "admin" ? ADMIN_LABELS[page] : undefined) ??
    (user?.role === "researcher" || user?.role === "admin" ? RESEARCHER_LABELS[page] : undefined) ??
    PAGE_LABELS[page];
  const [stats, setStats] = useState<{ chain_valid: boolean; active_model: string; has_api_key: boolean; active_provider?: string; active_standard?: string } | null>(null);
  useEffect(() => {
    apiGet<{ chain_valid: boolean; active_model: string; has_api_key: boolean; active_provider?: string; active_standard?: string }>("/api/public/stats")
      .then(setStats).catch(() => undefined);
  }, [page]);
  const aiProviderRaw = (stats?.active_provider || "").toLowerCase();
  const aiOnline = Boolean(stats?.has_api_key) && (aiProviderRaw === "openrouter" || aiProviderRaw === "nvidia");
  const aiProviderLabel = aiProviderRaw === "nvidia" ? "NVIDIA NIM" : "OpenRouter";
  return (
    <header className="hidden md:flex sticky top-0 z-30 h-14 items-center gap-3 px-7 border-b border-slate-200/80 dark:border-slate-800 bg-[#F8FAFC]/80 dark:bg-abyss/80 backdrop-blur">
      <p className="text-sm font-semibold text-slate-500 dark:text-slate-400">
        AquaLens <span className="mx-1 text-slate-300 dark:text-slate-600">/</span>
        <span className="text-slate-800 dark:text-slate-100">{pageLabel}</span>
      </p>
      <div className="ml-auto flex items-center gap-2">
        <span className="chip bg-white dark:bg-[#111114] text-slate-600 dark:text-slate-300 border border-[#E2E8F0] dark:border-white/10">
          {citizen ? `${stats?.active_standard || "WHO"} Standard` : `Standard ${stats?.active_standard || "WHO"}`}
        </span>
        {!citizen && (
          <span className="chip bg-white dark:bg-[#111114] text-slate-600 dark:text-slate-300 border border-[#E2E8F0] dark:border-white/10" title="Every record is SHA-256 hash-chained; run the full verification on the Admin console">
            <Link2 size={12} /> Ledger {stats ? (stats.chain_valid ? "SHA-256 Verified" : "check failed") : "…"}
          </span>
        )}
        {aiOnline && (
          <span
            className="chip bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30 font-semibold"
            title={`Cloud AI connected · ${stats ? humanModel(stats.active_model) : ""}`}
          >
            <span className="relative flex h-2 w-2 shrink-0">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
            </span>
            AI Online · {aiProviderLabel}
          </span>
        )}
        {!citizen && (
          <span className="chip bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25 max-w-[280px]">
            <BrainCircuit size={12} className="shrink-0" />
            <span className="truncate">{stats ? humanModel(stats.active_model) : "AquaLens engine"}</span>
          </span>
        )}
        {!(citizen && page === "landing") && (
          <button className="btn-primary !py-1.5 !px-3.5" onClick={goScan}><ScanLine size={15} /> {citizen ? "New Water Scan" : "New Scan"}</button>
        )}
      </div>
    </header>
  );
}

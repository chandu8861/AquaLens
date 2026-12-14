import { BarChart3, BookOpen, FileSpreadsheet, FlaskConical, Home, KeyRound, LayoutDashboard, Link2, Map as MapIcon, Megaphone, ScanLine, ScrollText, Sun, Moon, Swords, Users } from "lucide-react";
import { useAuthStore } from "../../store/authStore";
import { AquaLensMark } from "../ui/AquaLensLogo";
import type { Page } from "../../types";
import { RoleBadge } from "../ui";

interface NavItem {
  page?: Page;
  section?: string;
  label: string;
  icon?: React.ReactNode;
}

const CITIZEN_ITEMS: NavItem[] = [
  { page: "landing", label: "Home", icon: <Home size={18} /> },
  { page: "scanner", label: "Scan Water", icon: <ScanLine size={18} /> },
  { page: "map", label: "Community Map", icon: <MapIcon size={18} /> },
  { page: "civic", label: "My Escalations", icon: <Megaphone size={18} /> },
  { page: "guide", label: "Water Safety Guide", icon: <BookOpen size={18} /> },
];

const RESEARCHER_ITEMS: NavItem[] = [
  { page: "landing", label: "Research Overview", icon: <LayoutDashboard size={18} /> },
  { page: "scanner", label: "Multimodal Scanner", icon: <ScanLine size={18} /> },
  { page: "batch", label: "Batch CSV Lab", icon: <FileSpreadsheet size={18} /> },
  { page: "map", label: "Spatial Analytics", icon: <MapIcon size={18} /> },
  { page: "simulator", label: "What-If Simulator", icon: <FlaskConical size={18} /> },
  { page: "sdg", label: "Model & Calibration Lab", icon: <BarChart3 size={18} /> },
  { page: "civic", label: "Civic Escalations", icon: <Megaphone size={18} /> },
];

const ADMIN_ITEMS: NavItem[] = [
  { section: "Governance", label: "Governance" },
  { page: "admin-overview", label: "Command Overview", icon: <LayoutDashboard size={18} /> },
  { page: "admin-console", label: "Admin Console", icon: <KeyRound size={18} /> },
  { page: "admin-playground", label: "Pipeline Playground", icon: <FlaskConical size={18} /> },
  { page: "admin-users", label: "Users & Roles", icon: <Users size={18} /> },
  { page: "admin-policies", label: "Regulatory Policies", icon: <ScrollText size={18} /> },
  { page: "civic", label: "Civic Governance", icon: <Megaphone size={18} /> },
  { section: "Field Tools", label: "Field Tools" },
  { page: "scanner", label: "Water Scanner", icon: <ScanLine size={18} /> },
  { page: "map", label: "Spatial Map", icon: <MapIcon size={18} /> },
  { page: "sdg", label: "Model Lab", icon: <BarChart3 size={18} /> },
];

function navItemsFor(role: string | undefined): NavItem[] {
  if (role === "citizen") return CITIZEN_ITEMS;
  if (role === "admin") return ADMIN_ITEMS;
  if (role === "researcher") return RESEARCHER_ITEMS;
  return RESEARCHER_ITEMS;
}

export function Sidebar({ page, setPage, dark, setDark }: { page: Page; setPage: (p: Page) => void; dark: boolean; setDark: (v: boolean) => void }) {
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  return (
    <aside className="hidden md:flex w-64 shrink-0 flex-col justify-between border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0C0C0F] sticky top-0 h-screen p-4">
      <button onClick={() => setPage("landing")} className="flex items-center gap-3 px-2 py-2 text-left">
        <span className="shrink-0"><AquaLensMark className="h-11 w-11" /></span>
        <span>
          <span className="block text-xl font-extrabold leading-none">Aqua<span className="text-sky-600">Lens</span></span>
          <span className="block text-[11px] text-slate-500 dark:text-slate-400 mt-1">SDG 6 Water Intelligence</span>
        </span>
      </button>

      <nav className="mt-6 space-y-1 flex-1 overflow-y-auto">
        {navItemsFor(user?.role).map((item) =>
          item.section ? (
            <p key={item.section} className="px-3 pt-4 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">{item.section}</p>
          ) : (
            <button
              key={item.label}
              onClick={() => item.page && setPage(item.page)}
              className={`nav-item w-full whitespace-nowrap ${item.page && page === item.page ? "nav-item-active" : ""}`}
            >
              {item.icon}<span className="truncate">{item.label}</span>
            </button>
          )
        )}
      </nav>

      <div className="card p-4 space-y-3">
        <div>
          <p className="font-semibold text-sm truncate">{user?.full_name || user?.email}</p>
          <p className="text-xs text-slate-500 truncate">{user?.email}</p>
          <div className="mt-2"><RoleBadge role={user?.role || "citizen"} /></div>
        </div>
        <div className="flex gap-2">
          <button className="btn-ghost flex-1 justify-center !py-2" onClick={() => setDark(!dark)} aria-label="Toggle theme">
            {dark ? <Sun size={16} /> : <Moon size={16} />}<span className="text-xs">{dark ? "Light" : "Dark"}</span>
          </button>
          <button className="btn-ghost flex-1 justify-center !py-2 text-xs" onClick={logout}>Log out</button>
        </div>
      </div>
    </aside>
  );
}

export function MobileBar({ page, setPage, dark, setDark }: { page: Page; setPage: (p: Page) => void; dark?: boolean; setDark?: (v: boolean) => void }) {
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const items = navItemsFor(user?.role);
  return (
    <div className="md:hidden sticky top-0 z-40 bg-white/90 dark:bg-slate-950/90 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-3 py-2 flex items-center gap-1 overflow-x-auto">
      <span className="mr-2 shrink-0"><AquaLensMark className="h-7 w-7" /></span>
      {items.filter((i) => !i.section).map((i) => (
        <button
          key={i.label}
          onClick={() => i.page && setPage(i.page)}
          className={`chip whitespace-nowrap ${i.page && page === i.page ? "bg-sky-600 text-white" : "bg-slate-200 dark:bg-slate-800"}`}
        >
          {i.label.split(" ")[0]}
        </button>
      ))}
      {setDark && (
        <button className="chip bg-slate-200 dark:bg-slate-800 whitespace-nowrap ml-auto" onClick={() => setDark(!dark)} aria-label="Toggle theme">
          {dark ? <Sun size={14} /> : <Moon size={14} />}
        </button>
      )}
      <button className="chip bg-slate-200 dark:bg-slate-800 whitespace-nowrap" onClick={logout}>Log out</button>
    </div>
  );
}

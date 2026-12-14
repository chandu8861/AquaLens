import { useState } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, FileCheck2, Lock, Mail, ScanEye, ShieldCheck, SlidersHorizontal, User as UserIcon } from "lucide-react";
import { apiPost } from "../api/client";
import { AquaLensMark } from "../components/ui/AquaLensLogo";
import { SegmentedControl } from "../components/ui/primitives";
import { navigatePublic } from "../lib/publicRouter";
import { useAuthStore } from "../store/authStore";

interface Tokens {
  access_token: string;
  refresh_token: string;
  user: { id: number; email: string; full_name: string; role: "admin" | "researcher" | "citizen"; is_active: boolean };
}

type RoleKey = "citizen" | "researcher" | "admin";

const ROLE_OPTIONS: { value: RoleKey; label: string }[] = [
  { value: "citizen", label: "Citizen" },
  { value: "researcher", label: "Researcher" },
  { value: "admin", label: "Admin" },
];

const ROLE_DESCRIPTIONS: Record<RoleKey, string> = {
  citizen: "Scan your water and track issues in your area.",
  researcher: "Run scans, simulate scenarios, and audit the evidence ledger.",
  admin: "Manage keys, models, and platform governance.",
};

const DEMO_CREDENTIALS: Record<RoleKey, { email: string; password: string }> = {
  citizen: { email: "citizen@aqualens.local", password: "Citizen@123" },
  researcher: { email: "researcher@aqualens.local", password: "Research@123" },
  admin: { email: "admin@aqualens.local", password: "Admin@123" },
};

function initialRole(): RoleKey {
  const param = new URLSearchParams(window.location.search).get("role")?.toLowerCase();
  return param === "researcher" || param === "admin" ? param : "citizen";
}

function HydroBackdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute inset-0 bg-gradient-to-b from-sky-100/90 via-sky-50/70 to-slate-50 dark:from-[#081826] dark:via-[#0B1520] dark:to-abyss" />
      <svg viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full">
        <defs>
          <radialGradient id="login-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#7DD3FC" stopOpacity="0.30" />
            <stop offset="100%" stopColor="#7DD3FC" stopOpacity="0" />
          </radialGradient>
        </defs>
        <ellipse cx="720" cy="240" rx="520" ry="240" fill="url(#login-glow)" />
        <ellipse cx="120" cy="820" rx="420" ry="210" fill="url(#login-glow)" opacity="0.7" />
        <g fill="none" stroke="#0284C7">
          {[70, 140, 210, 280, 350].map((r, i) => (
            <circle key={`tr-${r}`} cx="1290" cy="90" r={r} strokeWidth="1.2" strokeOpacity={0.20 - i * 0.03} />
          ))}
          {[60, 120, 180, 240].map((r, i) => (
            <circle key={`bl-${r}`} cx="110" cy="820" r={r} strokeWidth="1.2" strokeOpacity={0.16 - i * 0.03} />
          ))}
        </g>
      </svg>
    </div>
  );
}

export function LoginPage() {
  const setSession = useAuthStore((s) => s.setSession);
  const [role, setRole] = useState<RoleKey>(initialRole);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function fillDemoCredentials() {
    const demo = DEMO_CREDENTIALS[role];
    setEmail(demo.email);
    setPassword(demo.password);
    setMode("login");
    setError("");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await apiPost<Tokens>(
        mode === "login" ? "/api/auth/login" : "/api/auth/register",
        mode === "login" ? { email, password } : { email, password, full_name: name },
      );
      setSession(res.access_token, res.refresh_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed — is the backend running on :8000?");
    } finally {
      setBusy(false);
    }
  }

  const roleLabel = ROLE_OPTIONS.find((o) => o.value === role)?.label ?? "Citizen";

  return (
    <div className="relative min-h-screen overflow-hidden">
      <HydroBackdrop />
      <button
        type="button"
        onClick={() => navigatePublic("/")}
        className="absolute top-5 left-5 z-20 inline-flex items-center gap-1.5 text-sm text-slate-500 dark:text-slate-400 hover:text-slate-950 dark:hover:text-white transition-colors"
      >
        <ArrowLeft size={15} /> Back to AquaLens
      </button>

      <div className="relative z-10 grid lg:grid-cols-2 min-h-screen">
        <aside className="hidden lg:flex flex-col justify-between p-12 xl:p-16 pt-20">
          <div>
            <div className="flex items-center gap-3">
              <AquaLensMark className="h-10 w-10" />
              <div>
                <p className="font-display text-lg font-bold tracking-tight text-slate-950 dark:text-slate-50 leading-none">AquaLens</p>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">SDG 6 Water Intelligence</p>
              </div>
            </div>
            <h2 className="mt-14 text-4xl xl:text-5xl font-bold tracking-tight text-slate-950 dark:text-slate-50 leading-[1.08]">
              Know what is in your water, before you trust it.
            </h2>
            <p className="mt-4 max-w-md text-base leading-relaxed text-slate-600 dark:text-slate-400">
              Photo inspection, field chemistry, and WHO/BIS regulatory intelligence — sealed into a verifiable civic record.
            </p>
          </div>
          <ul className="space-y-4">
            {[
              { icon: <ScanEye size={18} />, title: "Photo-based water check", desc: "Optical Forel-Ule and turbidity reading from any phone camera." },
              { icon: <SlidersHorizontal size={18} />, title: "Simple field chemistry", desc: "Test-strip parameters with honest missing-data handling." },
              { icon: <ShieldCheck size={18} />, title: "Regulatory verification", desc: "Every result checked against WHO and BIS IS 10500 limits." },
              { icon: <FileCheck2 size={18} />, title: "Cryptographic proof", desc: "SHA-256 hash-chained records, ready for water-board escalation." },
            ].map((c) => (
              <li key={c.title} className="flex items-start gap-3.5">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/80 dark:bg-white/[0.06] border border-sky-900/10 dark:border-white/[0.08] text-[#0284C7] shadow-sm">{c.icon}</span>
                <span>
                  <span className="block text-sm font-semibold text-slate-900 dark:text-slate-100">{c.title}</span>
                  <span className="block text-sm text-slate-500 dark:text-slate-400 mt-0.5">{c.desc}</span>
                </span>
              </li>
            ))}
          </ul>
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-2 rounded-full bg-[#0284C7] text-white text-xs font-bold px-3 py-1.5">SDG 6</span>
            <p className="text-xs text-slate-500 dark:text-slate-400">Clean Water &amp; Sanitation · verifiable monitoring for communities and authorities</p>
          </div>
        </aside>

        <div className="flex flex-col justify-center items-center px-4 py-16 lg:py-10">
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: "easeOut" }}
        className="relative z-10 w-full max-w-[440px] bg-white/80 dark:bg-[#111114]/80 backdrop-blur-xl rounded-2xl border border-white/70 dark:border-white/[0.08] shadow-xl shadow-sky-900/10 p-8 space-y-6"
      >
        <div className="text-center">
          <span className="mx-auto block w-fit"><AquaLensMark className="h-12 w-12" /></span>
          <h1 className="text-xl font-semibold tracking-tight text-slate-950 dark:text-slate-50 mt-4">
            {mode === "login" ? "Sign in to AquaLens" : "Create your account"}
          </h1>
        </div>

        <div className="space-y-2.5">
          <SegmentedControl
            options={ROLE_OPTIONS}
            value={role}
            onChange={(value) => {
              setRole(value);
              setError("");
            }}
            ariaLabel="Sign-in role"
            className="w-full [&>*]:flex-1"
          />
          <p className="text-sm text-slate-500 dark:text-slate-400 text-center leading-relaxed min-h-[20px]">
            {ROLE_DESCRIPTIONS[role]}
          </p>
        </div>

        <form onSubmit={(e) => void submit(e)} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="label" htmlFor="login-name">
                <UserIcon size={12} className="inline mr-1" /> Full name
              </label>
              <input
                id="login-name"
                className="input h-11 rounded-xl"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="name"
                required
              />
            </div>
          )}
          <div>
            <label className="label" htmlFor="login-email">
              <Mail size={12} className="inline mr-1" /> Email
            </label>
            <input
              id="login-email"
              className="input h-11 rounded-xl"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              placeholder="you@example.com"
              required
            />
          </div>
          <div>
            <label className="label" htmlFor="login-password">
              <Lock size={12} className="inline mr-1" /> Password
            </label>
            <input
              id="login-password"
              className="input h-11 rounded-xl"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              placeholder="••••••••"
              required
            />
          </div>
          {error && (
            <p className="text-sm text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 rounded-xl px-3.5 py-2.5">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={busy}
            className="btn-primary w-full justify-center h-11 rounded-xl"
          >
            {busy ? "Signing in…" : mode === "login" ? "Sign In" : "Register & Sign In"}
          </button>
        </form>

        {mode === "login" && (
          <p className="text-center text-xs text-slate-500 dark:text-slate-400">
            Trying the live demo?{" "}
            <button
              type="button"
              onClick={fillDemoCredentials}
              className="font-medium text-[#0284C7] hover:text-[#0369A1] transition-colors"
            >
              Fill {roleLabel} demo credentials
            </button>
          </p>
        )}

        <p className="text-center">
          <button
            type="button"
            className="text-xs text-slate-500 dark:text-slate-400 hover:text-slate-950 dark:hover:text-white transition-colors"
            onClick={() => {
              setMode(mode === "login" ? "register" : "login");
              setError("");
            }}
          >
            {mode === "login" ? "New here? Create a Citizen account" : "Already have an account? Sign in"}
          </button>
        </p>
      </motion.div>
        </div>
      </div>
    </div>
  );
}

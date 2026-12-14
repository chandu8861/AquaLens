import { useEffect, useRef, useState } from "react";
import { animate, motion, useInView, useReducedMotion, type Variants } from "framer-motion";
import {
  ArrowRight,
  Check,
  FileCheck2,
  FlaskConical,
  Lock,
  Map as MapIcon,
  Megaphone,
  ScanEye,
  ShieldCheck,
} from "lucide-react";
import { PublicFooter, PublicNav } from "../components/public/PublicNav";
import { StatusBadge } from "../components/ui/primitives";
import { navigatePublic } from "../lib/publicRouter";

const CAPABILITIES = [
  {
    icon: <ScanEye size={20} />,
    title: "Photo-based water check",
    body: "Point a phone camera at a glass of water. AquaLens reads colour and clarity on the spot — no lab visit needed.",
  },
  {
    icon: <FlaskConical size={20} />,
    title: "Simple field chemistry",
    body: "Add a few test-strip readings you can measure anywhere. Nothing is invented — missing readings are handled honestly.",
  },
  {
    icon: <ShieldCheck size={20} />,
    title: "A verdict you can trust",
    body: "Results are checked against WHO and BIS safety limits and explained in plain words, with the evidence shown.",
  },
  {
    icon: <FileCheck2 size={20} />,
    title: "Proof that cannot be edited",
    body: "Every result is sealed into a tamper-evident record, so the reading you share is the reading that was taken.",
  },
  {
    icon: <Megaphone size={20} />,
    title: "One-tap escalation",
    body: "Unsafe water can be sent to your local water board as a formal, verifiable pack — ready to act on.",
  },
  {
    icon: <MapIcon size={20} />,
    title: "See your area's water",
    body: "A living map of nearby readings shows patterns across neighbourhoods, lakes, and supply sources.",
  },
];

const WORKSPACES: {
  name: string;
  roleParam: string;
  blurb: string;
  features: string[];
}[] = [
  {
    name: "Citizen",
    roleParam: "citizen",
    blurb: "Check your water at home and get problems fixed faster.",
    features: [
      "Scan water from any phone camera",
      "Understand results in plain language",
      "Escalate problems with verified proof",
    ],
  },
  {
    name: "Researcher",
    roleParam: "researcher",
    blurb: "Investigate sources with the full evidence trail.",
    features: [
      "Explore the map and what-if simulator",
      "Audit every record on the ledger",
      "Export verifiable evidence packs",
    ],
  },
  {
    name: "Administrator",
    roleParam: "admin",
    blurb: "Operate the platform with full oversight.",
    features: [
      "Manage API keys securely",
      "Choose and benchmark AI models",
      "Review every routing decision",
    ],
  },
];

const fadeUp: Variants = {
  hidden: { opacity: 0, y: 16 },
  show: { opacity: 1, y: 0, transition: { duration: 0.45, ease: "easeOut" } },
};

const heroStagger: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.09, delayChildren: 0.05 } },
};

function CountUp({ to, decimals = 0, suffix = "" }: { to: number; decimals?: number; suffix?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const reduceMotion = useReducedMotion();
  const [value, setValue] = useState(reduceMotion ? to : 0);

  useEffect(() => {
    if (!inView || reduceMotion) return;
    const controls = animate(0, to, {
      duration: 1.6,
      ease: "easeOut",
      onUpdate: (v) => setValue(v),
    });
    return () => controls.stop();
  }, [inView, reduceMotion, to]);

  return (
    <span ref={ref} className="tabular-nums">
      {value.toFixed(decimals)}
      {suffix}
    </span>
  );
}

const IMPACT_STATS: { to: number; decimals?: number; suffix: string; unit: string; label: string; source: string }[] = [
  {
    to: 2.1, decimals: 1, suffix: "", unit: "Billion",
    label: "People globally lacking safely managed drinking water",
    source: "Source: WHO/UNICEF JMP, 2025",
  },
  {
    to: 44, suffix: "%", unit: "",
    label: "Global household wastewater discharged without safe treatment",
    source: "Source: WHO & UN-Habitat SDG 6.3.1, 2025",
  },
  {
    to: 56, suffix: "%", unit: "",
    label: "Of 91,000 monitored water bodies worldwide rated good ambient quality",
    source: "Source: UN SDG Report",
  },
];

function CausticBackdrop() {
  const reduceMotion = useReducedMotion();
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute inset-0 bg-gradient-to-b from-sky-100/80 via-sky-50/60 to-white dark:from-sky-950/50 dark:via-[#0B1520]/60 dark:to-abyss" />
      <motion.svg
        viewBox="0 0 1440 700"
        preserveAspectRatio="xMidYMid slice"
        className="absolute inset-0 h-full w-full"
        animate={reduceMotion ? undefined : { y: [0, -10, 0] }}
        transition={reduceMotion ? undefined : { duration: 14, repeat: Infinity, ease: "easeInOut" }}
      >
        <defs>
          <radialGradient id="caustic-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#7DD3FC" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#7DD3FC" stopOpacity="0" />
          </radialGradient>
        </defs>
        <ellipse cx="1120" cy="110" rx="380" ry="180" fill="url(#caustic-glow)" />
        <ellipse cx="260" cy="80" rx="300" ry="150" fill="url(#caustic-glow)" opacity="0.7" />
        <ellipse cx="720" cy="560" rx="420" ry="170" fill="url(#caustic-glow)" opacity="0.55" />
        <g fill="none" stroke="#38BDF8" strokeOpacity="0.22">
          {[42, 84, 126, 168, 210].map((r) => (
            <circle key={`a-${r}`} cx="1160" cy="130" r={r} strokeWidth="1.4" />
          ))}
          {[36, 72, 108, 144].map((r) => (
            <circle key={`b-${r}`} cx="190" cy="520" r={r} strokeWidth="1.4" strokeOpacity="0.16" />
          ))}
          {[30, 60, 90].map((r) => (
            <circle key={`c-${r}`} cx="720" cy="90" r={r} strokeWidth="1.2" strokeOpacity="0.14" />
          ))}
        </g>
      </motion.svg>
      <div className="absolute inset-x-0 bottom-0 h-48 bg-gradient-to-t from-white dark:from-abyss to-transparent" />
    </div>
  );
}

export function PublicLandingPage() {
  useEffect(() => {
    if (window.location.hash) {
      const el = document.getElementById(window.location.hash.replace(/^#/, ""));
      el?.scrollIntoView({ block: "start" });
    }
  }, []);

  return (
    <div className="min-h-screen bg-white dark:bg-abyss text-slate-950 dark:text-slate-50">
      <PublicNav />

      <main>
        <section className="relative overflow-hidden pt-28 pb-24 px-6">
          <CausticBackdrop />
          <div className="relative max-w-5xl mx-auto text-center">
          <motion.div variants={heroStagger} initial="hidden" animate="show">
            <motion.p
              variants={fadeUp}
              className="inline-flex items-center gap-2 rounded-full border border-slate-200 dark:border-white/[0.12] bg-white/80 dark:bg-white/[0.04] backdrop-blur px-3.5 py-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 shadow-xs"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-[#0284C7]" />
              Verifiable Water Intelligence
            </motion.p>
            <motion.h1
              variants={fadeUp}
              className="text-5xl sm:text-6xl font-semibold tracking-tight text-slate-950 dark:text-slate-50 leading-[1.06] mt-7"
            >
              Know what is in your water, before you trust it.
            </motion.h1>
            <motion.p
              variants={fadeUp}
              className="text-lg text-slate-600 dark:text-slate-400 max-w-2xl mx-auto mt-6 leading-relaxed"
            >
              AquaLens combines smartphone optical inspection, chemical test-strip analysis, and WHO/BIS regulatory
              intelligence into one verifiable platform—built for communities, researchers, and water authorities.
            </motion.p>
            <motion.div variants={fadeUp} className="mt-9 flex justify-center gap-3.5">
              <button
                type="button"
                onClick={() => navigatePublic("/login")}
                className="px-6 py-3 rounded-full bg-[#0F172A] hover:bg-[#1E293B] text-white text-sm font-semibold shadow-sm transition-colors"
              >
                Start a Water Scan
              </button>
              <button
                type="button"
                onClick={() => navigatePublic("/mission")}
                className="px-6 py-3 rounded-full bg-white dark:bg-transparent border border-slate-300 dark:border-white/[0.16] hover:border-slate-400 text-slate-800 dark:text-slate-100 text-sm font-semibold transition-colors"
              >
                Read Why It Matters →
              </button>
            </motion.div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.35, ease: "easeOut" }}
            whileHover={{ y: -4 }}
            className="mt-16 rounded-2xl border border-slate-200 dark:border-white/[0.08] bg-white/90 dark:bg-[#111114]/90 backdrop-blur p-6 shadow-xl shadow-slate-900/5 hover:shadow-2xl hover:shadow-sky-900/10 transition-shadow text-left"
          >
            <div className="flex flex-wrap items-center gap-3 pb-5 border-b border-slate-100 dark:border-white/[0.06]">
              <p className="text-sm font-medium text-slate-500 dark:text-slate-400 mr-auto">
                Sample inspection · Municipal tap, Bengaluru
              </p>
              <StatusBadge status="SAFE" />
            </div>
            <div className="grid md:grid-cols-3 gap-6 pt-5">
              <div>
                <p className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  <ScanEye size={14} className="text-[#0284C7]" /> Optical Forel-Ule Reading
                </p>
                <div className="relative mt-3 h-28 rounded-xl overflow-hidden border border-slate-200 dark:border-white/[0.08]">
                  <img
                    src="/samples/clear_tap.jpg"
                    alt="Clear tap water surface photographed for optical inspection"
                    width={1024}
                    height={682}
                    decoding="async"
                    className="absolute inset-0 h-full w-full object-cover"
                  />
                  <span className="absolute bottom-2.5 left-2.5 inline-flex items-center gap-2 rounded-full bg-white/90 dark:bg-[#111114]/90 backdrop-blur px-2.5 py-1 text-xs font-semibold text-slate-800 dark:text-slate-100 shadow-sm">
                    <span className="relative flex h-2 w-2">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#38BDF8] opacity-60" />
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-[#0284C7]" />
                    </span>
                    <span className="w-3.5 h-3.5 rounded-full border-2 border-white shadow-sm" style={{ backgroundColor: "#59B7D9" }} aria-hidden="true" />
                    <span className="tabular-nums">FUI 3 · Clear Surface</span>
                  </span>
                </div>
                <p className="mt-3 text-sm text-slate-500 dark:text-slate-400 tabular-nums">1.2 NTU est. · live optical estimate</p>
              </div>
              <div>
                <p className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  <ShieldCheck size={14} className="text-[#0284C7]" /> Regulatory Verification
                </p>
                <p className="mt-3 text-base font-semibold tracking-tight">
                  WHO &amp; BIS IS 10500 Compliant
                </p>
                <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">WRI 14/100 · Safe</p>
              </div>
              <div>
                <p className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  <Lock size={14} className="text-[#0284C7]" /> Cryptographic Civic Proof
                </p>
                <p className="mt-3 text-base font-semibold tracking-tight">SHA-256 Sealed</p>
                <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
                  Ready for Water Board Escalation
                </p>
              </div>
            </div>
          </motion.div>
          </div>
        </section>

        <section aria-label="Verified global water reality" className="border-y border-sky-100 dark:border-white/[0.08] bg-gradient-to-b from-sky-50/80 to-white dark:from-white/[0.03] dark:to-transparent py-16 px-6">
          <div className="max-w-6xl mx-auto">
            <div className="text-center max-w-2xl mx-auto">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#0284C7]">Verified Global Water Reality</p>
              <h2 className="text-2xl sm:text-3xl font-semibold tracking-tight mt-3">
                Why verifiable monitoring can&apos;t wait
              </h2>
            </div>
            <div className="grid sm:grid-cols-3 gap-10 mt-12 text-center">
              {IMPACT_STATS.map((stat) => (
                <div key={stat.label}>
                  <p className="text-4xl sm:text-5xl font-semibold tracking-tight text-[#0369A1] dark:text-sky-300">
                    <CountUp to={stat.to} decimals={stat.decimals ?? 0} suffix={stat.suffix} />
                    {stat.unit && <span className="text-2xl sm:text-3xl font-medium text-[#0284C7] dark:text-sky-400"> {stat.unit}</span>}
                  </p>
                  <p className="text-sm text-slate-600 dark:text-slate-300 mt-3 leading-relaxed max-w-xs mx-auto">{stat.label}</p>
                  <p className="text-xs italic text-slate-500 dark:text-slate-400 dark:text-slate-500 mt-2">{stat.source}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="capabilities" className="py-24 border-t border-slate-100 dark:border-white/[0.06] scroll-mt-16">
          <div className="max-w-6xl mx-auto px-6">
            <div className="max-w-2xl">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#0284C7]">Capabilities</p>
              <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight mt-3">
                Everything needed to trust a result
              </h2>
              <p className="text-slate-600 dark:text-slate-400 mt-4 leading-relaxed">
                From a single photo to a sealed public record — each step is designed to be understood by the person
                holding the phone.
              </p>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-8 mt-12">
              {CAPABILITIES.map((cap) => (
                <div key={cap.title}>
                  <span className="grid place-items-center w-11 h-11 rounded-xl bg-[#F8FAFC] dark:bg-white/[0.06] border border-slate-200/70 dark:border-white/[0.08] text-[#0284C7]">
                    {cap.icon}
                  </span>
                  <h3 className="text-base font-semibold tracking-tight mt-4">{cap.title}</h3>
                  <p className="text-sm text-slate-600 dark:text-slate-400 mt-1.5 leading-relaxed">{cap.body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="workspaces" className="py-24 bg-slate-50/80 dark:bg-white/[0.02] border-y border-slate-200/70 dark:border-white/[0.08] scroll-mt-16">
          <div className="max-w-6xl mx-auto px-6">
            <div className="max-w-2xl">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#0284C7]">Workspaces</p>
              <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight mt-3">
                One verified ledger. Three purpose-built workspaces.
              </h2>
            </div>
            <div className="grid md:grid-cols-3 gap-6 mt-12">
              {WORKSPACES.map((ws) => (
                <div
                  key={ws.name}
                  className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] p-8 shadow-xs flex flex-col"
                >
                  <h3 className="text-lg font-semibold tracking-tight">{ws.name}</h3>
                  <p className="text-sm text-slate-500 dark:text-slate-400 mt-1.5 leading-relaxed">{ws.blurb}</p>
                  <ul className="space-y-2.5 mt-5 flex-1">
                    {ws.features.map((f) => (
                      <li key={f} className="flex items-start gap-2.5 text-sm text-slate-700 dark:text-slate-300">
                        <Check size={16} className="text-[#0284C7] shrink-0 mt-0.5" />
                        {f}
                      </li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    onClick={() => navigatePublic(`/login?role=${ws.roleParam}`)}
                    className="mt-7 inline-flex items-center gap-1.5 text-sm font-semibold text-[#0284C7] hover:text-[#0369A1] transition-colors self-start"
                  >
                    Preview {ws.name} Workspace <ArrowRight size={15} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}

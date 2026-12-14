import { useEffect, useRef, useState } from "react";
import { AnimatePresence, animate, motion, useInView, useMotionValue, useReducedMotion, type Variants } from "framer-motion";
import { Camera, Check, Eye, FileCheck2, FlaskConical, Megaphone, ShieldCheck, Terminal } from "lucide-react";
import { PublicFooter, PublicNav } from "../components/public/PublicNav";
import { navigatePublic } from "../lib/publicRouter";

const reveal: Variants = {
  hidden: { opacity: 0, y: 24 },
  show: { opacity: 1, y: 0, transition: { duration: 0.55, ease: "easeOut" } },
};

const stagger: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.1 } },
};

function CountUp({ to, decimals = 0, suffix = "" }: { to: number; decimals?: number; suffix?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: "-40px" });
  const reduceMotion = useReducedMotion();
  const [value, setValue] = useState(reduceMotion ? to : 0);

  useEffect(() => {
    if (!inView || reduceMotion) return;
    const controls = animate(0, to, { duration: 1.6, ease: "easeOut", onUpdate: (v) => setValue(v) });
    return () => controls.stop();
  }, [inView, reduceMotion, to]);

  return (
    <span ref={ref} className="tabular-nums">
      {value.toFixed(decimals)}
      {suffix}
    </span>
  );
}

const FACT_CARDS: {
  renderValue: () => React.ReactNode;
  label: string;
  citation: string;
}[] = [
  {
    renderValue: () => (
      <>
        <CountUp to={2.1} decimals={1} /> <span className="text-2xl text-[#0284C7] dark:text-sky-400">Billion</span>
      </>
    ),
    label: "Lack safely managed drinking water services, including 106M drinking untreated surface water",
    citation: "WHO/UNICEF JMP, 2025",
  },
  {
    renderValue: () => <CountUp to={44} suffix="%" />,
    label: "Of global household wastewater is discharged without safe treatment",
    citation: "WHO & UN-Habitat SDG 6.3.1",
  },
  {
    renderValue: () => "Days to Weeks",
    label: "Typical laboratory turnaround delay between field contamination and public action",
    citation: "Field WASH Benchmarks",
  },
];

const VISIBLE_ITEMS = [
  { title: "Turbidity & suspended sediment", body: "Cloudiness that scatters light — measurable from a single photograph." },
  { title: "Algal blooms", body: "Green-blue colour shifts tracked against the Forel-Ule scale." },
  { title: "Oil sheen & surface films", body: "Iridescent patches and floating residues caught by anomaly detection." },
  { title: "Foam & floating debris", body: "Surface texture changes that often signal discharge events." },
];

const INVISIBLE_ITEMS = [
  { title: "Arsenic", body: "Colourless and tasteless at dangerous levels — only chemistry reveals it." },
  { title: "Nitrate contamination", body: "Invisible in the glass; a leading risk from agricultural runoff." },
  { title: "Fluoride above BIS limits", body: "Chronic overexposure with no visible warning sign." },
  { title: "pH extremes", body: "Acidic or alkaline water that looks perfectly clear." },
];

const STEPS = [
  {
    icon: <Camera size={20} />,
    title: "Capture",
    body: "Photograph the water and add simple field readings with test strips.",
    preview: "01 Capture -> OpenCV Forel-Ule & Turbidity in <500ms",
  },
  {
    icon: <ShieldCheck size={20} />,
    title: "Verify",
    body: "Optical and chemical evidence is checked against WHO and BIS safety limits.",
    preview: "02 Verify -> WHO & BIS IS 10500:2012 Hard-Rule Check",
  },
  {
    icon: <FileCheck2 size={20} />,
    title: "Triage",
    body: "The result is explained in plain language, with honest uncertainty stated.",
    preview: "03 Triage -> Grounded AI Public Health Guidance",
  },
  {
    icon: <Megaphone size={20} />,
    title: "Escalate",
    body: "Unsafe water becomes a sealed, shareable pack for the responsible authority.",
    preview: "04 Escalate -> SHA-256 Sealed PDF + Public QR Proof",
  },
];

function WorkflowShowcase() {
  const reduceMotion = useReducedMotion();
  const [active, setActive] = useState(0);
  const [userDriven, setUserDriven] = useState(false);
  const bandRef = useRef<HTMLElement>(null);
  const bandInView = useInView(bandRef, { once: true, margin: "-80px" });
  const drawnLength = useMotionValue(0);

  useEffect(() => {
    if (!bandInView) return;
    const controls = animate(drawnLength, 1, { duration: 1.8, ease: "easeInOut" });
    return () => controls.stop();
  }, [bandInView, drawnLength]);

  useEffect(() => {
    if (userDriven || reduceMotion) return;
    const id = window.setInterval(() => setActive((a) => (a + 1) % STEPS.length), 4000);
    return () => window.clearInterval(id);
  }, [userDriven, reduceMotion]);

  function select(index: number) {
    setActive(index);
    setUserDriven(true);
  }

  return (
    <motion.section
      ref={bandRef}
      variants={reveal}
      initial="hidden"
      whileInView="show"
      viewport={{ once: true, margin: "-80px" }}
      className="relative overflow-hidden rounded-3xl bg-slate-950 text-white p-8 lg:p-12"
      aria-label="From one glass of water to a public record"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <motion.div
          className="absolute -top-32 right-[8%] h-72 w-72 rounded-full bg-sky-500/20 blur-3xl"
          animate={reduceMotion ? undefined : { opacity: [0.6, 1, 0.6], scale: [1, 1.12, 1] }}
          transition={reduceMotion ? undefined : { duration: 7, repeat: Infinity, ease: "easeInOut" }}
        />
        <motion.div
          className="absolute -bottom-40 left-[4%] h-80 w-80 rounded-full bg-cyan-400/15 blur-3xl"
          animate={reduceMotion ? undefined : { opacity: [0.5, 0.9, 0.5], scale: [1.08, 1, 1.08] }}
          transition={reduceMotion ? undefined : { duration: 9, repeat: Infinity, ease: "easeInOut" }}
        />
      </div>

      <div className="relative">
        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-sky-300">The AquaLens Workflow</p>
        <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight mt-3">From One Glass of Water to a Public Record</h2>
        <p className="text-slate-300 mt-3 max-w-2xl leading-relaxed">
          Deliberately ordinary steps — a photo, a few readings, a plain-language verdict. Hover or tap a step to see
          exactly what runs underneath.
        </p>

        <div className="relative mt-10">
          <svg
            aria-hidden="true"
            viewBox="0 0 1200 48"
            preserveAspectRatio="none"
            className="absolute left-0 right-0 top-6 hidden h-12 w-full lg:block"
          >
            <motion.path
              d="M0 24 C 200 4, 400 44, 600 24 S 1000 4, 1200 24"
              fill="none"
              stroke="#38BDF8"
              strokeOpacity="0.35"
              strokeWidth="2"
              style={{ pathLength: drawnLength }}
            />
            <motion.path
              d="M0 24 C 200 4, 400 44, 600 24 S 1000 4, 1200 24"
              fill="none"
              stroke="#7DD3FC"
              strokeWidth="2"
              strokeDasharray="3 9"
              animate={reduceMotion ? undefined : { strokeDashoffset: [0, -48] }}
              transition={reduceMotion ? undefined : { duration: 1.6, repeat: Infinity, ease: "linear" }}
            />
          </svg>

          <div className="relative grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {STEPS.map((step, i) => {
              const isActive = active === i;
              return (
                <button
                  key={step.title}
                  type="button"
                  aria-pressed={isActive}
                  onMouseEnter={() => select(i)}
                  onFocus={() => select(i)}
                  onClick={() => select(i)}
                  className={`rounded-2xl border p-5 text-left backdrop-blur transition-all duration-300 ${
                    isActive
                      ? "border-sky-400/80 bg-white/[0.10] shadow-[0_0_0_1px_rgba(56,189,248,0.55),0_20px_44px_-18px_rgba(14,165,233,0.65)]"
                      : "border-white/10 bg-white/[0.05] hover:border-sky-300/40 hover:bg-white/[0.08]"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className={`grid place-items-center w-11 h-11 rounded-xl border ${isActive ? "border-sky-300/50 bg-sky-400/20 text-sky-200" : "border-white/10 bg-white/[0.06] text-sky-300"}`}>
                      {step.icon}
                    </span>
                    <span className={`font-mono text-sm tabular-nums ${isActive ? "text-sky-300" : "text-slate-500"}`}>
                      {String(i + 1).padStart(2, "0")}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold tracking-tight mt-4">{step.title}</h3>
                  <p className="text-sm text-slate-300 mt-1.5 leading-relaxed">{step.body}</p>
                </button>
              );
            })}
          </div>
        </div>

        <div className="mt-6 rounded-xl border border-white/10 bg-white/[0.04] px-5 py-4">
          <AnimatePresence mode="wait">
            <motion.div
              key={active}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.25, ease: "easeOut" }}
              className="flex flex-wrap items-center gap-x-4 gap-y-2"
            >
              <span className="inline-flex items-center gap-2 font-mono text-sm text-sky-200">
                <Terminal size={15} className="text-sky-400" aria-hidden="true" />
                {STEPS[active].preview}
              </span>
              <span className="ml-auto inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-emerald-300">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                Live preview
              </span>
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </motion.section>
  );
}

export function MissionPage() {
  return (
    <div className="min-h-screen bg-white dark:bg-abyss text-slate-950 dark:text-slate-50">
      <PublicNav />

      <main>
        <section className="relative min-h-[340px] overflow-hidden flex items-end">
          <img
            src="/samples/turbid_river.jpg"
            alt=""
            aria-hidden="true"
            width={1024}
            height={682}
            decoding="async"
            className="absolute inset-0 h-full w-full object-cover scale-105"
          />
          <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-r from-slate-950/85 via-slate-900/65 to-slate-950/85" />
          <div aria-hidden="true" className="absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-slate-950/60 to-transparent" />
          <motion.div
            variants={stagger}
            initial="hidden"
            animate="show"
            className="relative w-full max-w-6xl mx-auto px-6 pt-20 pb-28"
          >
            <motion.p
              variants={reveal}
              className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/10 backdrop-blur px-3.5 py-1.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-sky-100"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-sky-300" />
              UN SDG 6 · Clean Water &amp; Public Health
            </motion.p>
            <motion.h1
              variants={reveal}
              className="text-4xl sm:text-5xl font-semibold tracking-tight leading-[1.08] text-white mt-6 max-w-3xl"
            >
              Why Early, Verifiable Water Monitoring Matters
            </motion.h1>
            <motion.p variants={reveal} className="text-base sm:text-lg text-slate-200 leading-relaxed mt-5 max-w-2xl">
              Most contamination is invisible, and laboratory confirmation arrives days after exposure. AquaLens turns
              a single glass of water into evidence anyone can verify — in minutes, not weeks.
            </motion.p>
          </motion.div>
        </section>

        <div className="max-w-6xl mx-auto px-6">
          <motion.div
            variants={stagger}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-40px" }}
            className="grid sm:grid-cols-3 gap-4 -mt-12 relative z-10"
          >
            {FACT_CARDS.map((card) => (
              <motion.div
                key={card.citation}
                variants={reveal}
                className="rounded-2xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xl shadow-slate-900/10 p-6"
              >
                <p className="text-3xl sm:text-4xl font-semibold tracking-tight tabular-nums text-slate-950 dark:text-slate-50">
                  {card.renderValue()}
                </p>
                <p className="text-sm text-slate-600 dark:text-slate-400 mt-2.5 leading-relaxed">{card.label}</p>
                <p className="text-xs italic text-slate-500 dark:text-slate-400 dark:text-slate-500 mt-2">Source: {card.citation}</p>
              </motion.div>
            ))}
          </motion.div>
        </div>

        <div className="max-w-3xl mx-auto px-6">
          <motion.div
            variants={reveal}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-80px" }}
            className="space-y-6 text-[17px] leading-8 text-slate-700 dark:text-slate-300 mt-16"
          >
            <p>
              Most water risk is invisible. Clear-looking water can carry dissolved contaminants no camera can see, and
              cloudy water can be harmless. Communities have always known this — which is why trust in drinking water
              ultimately rests on evidence, not appearance.
            </p>
            <p>
              The problem is timing. Formal laboratory testing is rigorous, but it is also slow: samples travel,
              queues form, and results arrive days or weeks after the water was drawn. By then, the exposure has
              already happened — and so has the argument about whether anything was wrong at all.
            </p>
          </motion.div>
        </div>

        <div className="max-w-6xl mx-auto px-6 mt-16">
          <motion.section
            variants={reveal}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-80px" }}
            aria-label="Visible versus invisible water risks"
            className="rounded-3xl border border-slate-200/80 dark:border-white/[0.08] bg-white dark:bg-[#111114] shadow-xs overflow-hidden"
          >
            <div className="px-8 pt-8 pb-2 text-center">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#0284C7]">Two kinds of risk</p>
              <h2 className="text-2xl sm:text-3xl font-semibold tracking-tight mt-2.5">Visible vs. Invisible Water Risks</h2>
            </div>
            <div className="grid md:grid-cols-2">
              <div className="p-8 pt-6">
                <div className="relative h-32 rounded-2xl overflow-hidden border border-slate-200 dark:border-white/[0.08]">
                  <img src="/samples/algal_lake.jpg" alt="Algal bloom water surface" width={1024} height={670} loading="lazy" decoding="async" className="absolute inset-0 h-full w-full object-cover" />
                  <span className="absolute bottom-2.5 left-2.5 inline-flex items-center gap-1.5 rounded-full bg-slate-950/70 backdrop-blur px-2.5 py-1 text-[11px] font-semibold text-white">
                    <Eye size={12} className="text-sky-300" /> Optical CV
                  </span>
                </div>
                <h3 className="font-semibold tracking-tight mt-5 flex items-center gap-2">
                  <Eye size={17} className="text-[#0284C7]" /> What Optical CV Detects
                </h3>
                <ul className="mt-4 space-y-3.5">
                  {VISIBLE_ITEMS.map((item) => (
                    <li key={item.title} className="flex gap-3">
                      <span className="grid place-items-center w-6 h-6 rounded-lg bg-sky-500/10 border border-sky-500/25 text-[#0284C7] dark:text-sky-300 shrink-0 mt-0.5">
                        <Check size={13} />
                      </span>
                      <span>
                        <span className="block text-sm font-semibold text-slate-900 dark:text-slate-50">{item.title}</span>
                        <span className="block text-sm text-slate-500 dark:text-slate-400 leading-relaxed mt-0.5">{item.body}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="p-8 pt-6 border-t md:border-t-0 md:border-l border-slate-200/80 dark:border-white/[0.08] bg-slate-50/60 dark:bg-white/[0.02]">
                <div className="relative h-32 rounded-2xl overflow-hidden border border-slate-200 dark:border-white/[0.08]">
                  <img src="/samples/clear_tap.jpg" alt="Perfectly clear tap water that may still carry dissolved contaminants" width={1024} height={682} loading="lazy" decoding="async" className="absolute inset-0 h-full w-full object-cover" />
                  <span className="absolute bottom-2.5 left-2.5 inline-flex items-center gap-1.5 rounded-full bg-slate-950/70 backdrop-blur px-2.5 py-1 text-[11px] font-semibold text-white">
                    <FlaskConical size={12} className="text-sky-300" /> Chemistry + Standards
                  </span>
                </div>
                <h3 className="font-semibold tracking-tight mt-5 flex items-center gap-2">
                  <FlaskConical size={17} className="text-[#0284C7]" /> What Chemistry &amp; Standards Catch
                </h3>
                <ul className="mt-4 space-y-3.5">
                  {INVISIBLE_ITEMS.map((item) => (
                    <li key={item.title} className="flex gap-3">
                      <span className="grid place-items-center w-6 h-6 rounded-lg bg-sky-500/10 border border-sky-500/25 text-[#0284C7] dark:text-sky-300 shrink-0 mt-0.5">
                        <Check size={13} />
                      </span>
                      <span>
                        <span className="block text-sm font-semibold text-slate-900 dark:text-slate-50">{item.title}</span>
                        <span className="block text-sm text-slate-500 dark:text-slate-400 leading-relaxed mt-0.5">{item.body}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <p className="border-t border-slate-200/80 dark:border-white/[0.08] px-8 py-4 text-sm text-slate-500 dark:text-slate-400 text-center">
              Neither method alone is complete — AquaLens fuses optical evidence with chemical telemetry before issuing a verdict.
            </p>
          </motion.section>
        </div>

        <div className="max-w-3xl mx-auto px-6">
          <motion.blockquote
            variants={reveal}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-80px" }}
            className="border-l-4 border-[#0284C7] pl-6 py-1 mt-16"
          >
            <p className="text-2xl leading-snug font-medium tracking-tight text-slate-800 dark:text-slate-100">
              “A reading that cannot be checked is just an opinion. A reading anyone can verify becomes public
              evidence.”
            </p>
          </motion.blockquote>

          <motion.div
            variants={reveal}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-80px" }}
            className="space-y-6 text-[17px] leading-8 text-slate-700 dark:text-slate-300 mt-14"
          >
            <h2 className="text-2xl font-semibold tracking-tight text-slate-950 dark:text-slate-50">
              Speed changes what is possible
            </h2>
            <p>
              Early, field-level signals do not replace laboratory science — they triage it. When a neighbourhood can
              screen its own sources in minutes, laboratories can focus on the samples that matter most, authorities
              can respond while a problem is still small, and residents can make informed choices the same day rather
              than the same month.
            </p>
            <p>
              That only works if the screening evidence is trustworthy. Readings must be tied to the sample they came
              from, methods must state their limits honestly, and records must not be editable after the fact. This is
              why AquaLens seals every inspection into a verifiable chain before it can be shared or escalated.
            </p>
          </motion.div>
        </div>

        <div className="max-w-6xl mx-auto px-6 mt-16">
          <WorkflowShowcase />
        </div>

        <div className="max-w-3xl mx-auto px-6">
          <motion.div
            variants={reveal}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-80px" }}
            className="space-y-6 text-[17px] leading-8 text-slate-700 dark:text-slate-300 mt-16"
          >
            <p>
              Safe water is infrastructure, but it is also information. When communities can produce evidence that
              stands up to scrutiny, conversations with authorities change — from competing claims to shared facts.
              That is the gap AquaLens exists to close: not by replacing laboratories or regulators, but by giving
              everyone else a verified way to show up early.
            </p>
          </motion.div>
        </div>

        <div className="max-w-6xl mx-auto px-6 mt-16 pb-20">
          <motion.section
            variants={reveal}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-80px" }}
            className="rounded-3xl border border-slate-200/80 dark:border-white/[0.08] bg-[#F8FAFC] dark:bg-white/[0.03] px-8 py-12 text-center"
          >
            <h2 className="text-2xl font-semibold tracking-tight">Check your water today</h2>
            <p className="text-slate-600 dark:text-slate-400 mt-3 max-w-xl mx-auto leading-relaxed">
              Run a scan in minutes, or sign in to explore the platform with a live demonstration workspace.
            </p>
            <div className="mt-7 flex justify-center gap-3.5">
              <button
                type="button"
                onClick={() => navigatePublic("/login")}
                className="px-6 py-3 rounded-full bg-[#0F172A] hover:bg-[#1E293B] text-white text-sm font-semibold shadow-sm transition-colors"
              >
                Start a Water Scan
              </button>
              <button
                type="button"
                onClick={() => navigatePublic("/login")}
                className="px-6 py-3 rounded-full bg-white dark:bg-transparent border border-slate-300 dark:border-white/[0.16] hover:border-slate-400 text-slate-800 dark:text-slate-100 text-sm font-semibold transition-colors"
              >
                Sign In
              </button>
            </div>
          </motion.section>
        </div>
      </main>

      <PublicFooter />
    </div>
  );
}

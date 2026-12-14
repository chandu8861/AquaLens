import { AquaLensLogo } from "../ui/AquaLensLogo";
import { navigatePublic } from "../../lib/publicRouter";

export function BrandMark({ compact = false }: { compact?: boolean }) {
  return (
    <button
      type="button"
      onClick={() => navigatePublic("/")}
      className="flex items-center shrink-0"
      aria-label="AquaLens home"
    >
      <AquaLensLogo size="sm" showWordmark={!compact} />
    </button>
  );
}

const CENTER_LINKS: { label: string; target: string }[] = [
  { label: "Capabilities", target: "/#capabilities" },
  { label: "Why Water Matters", target: "/mission" },
  { label: "Workspaces", target: "/#workspaces" },
];

export function PublicNav() {
  return (
    <header className="h-16 sticky top-0 bg-white/85 dark:bg-[#09090B]/85 backdrop-blur-md border-b border-slate-200/70 dark:border-white/[0.08] z-40">
      <div className="max-w-6xl mx-auto h-full px-6 flex items-center gap-8">
        <BrandMark />
        <nav className="hidden md:flex items-center gap-7 mx-auto text-sm text-slate-600 dark:text-slate-400" aria-label="Public">
          {CENTER_LINKS.map((link) => (
            <button
              key={link.label}
              type="button"
              className="hover:text-slate-950 dark:hover:text-white transition-colors"
              onClick={() => navigatePublic(link.target)}
            >
              {link.label}
            </button>
          ))}
        </nav>
        <button
          type="button"
          onClick={() => navigatePublic("/login")}
          className="ml-auto md:ml-0 shrink-0 px-4 py-2 rounded-full bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-200 dark:text-slate-900 text-white text-sm font-semibold shadow-sm transition-colors"
        >
          Sign In
        </button>
      </div>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="border-t border-slate-200/70 dark:border-white/[0.08]">
      <div className="max-w-6xl mx-auto px-6 py-10 flex flex-wrap items-start gap-x-10 gap-y-6 justify-between">
        <div className="space-y-2.5">
          <BrandMark />
          <p className="text-sm text-slate-500 dark:text-slate-400 max-w-xs leading-relaxed">
            Verifiable water intelligence for communities, researchers, and water authorities.
          </p>
        </div>
        <nav className="flex items-center gap-6 text-sm text-slate-500 dark:text-slate-400" aria-label="Footer">
          {CENTER_LINKS.map((link) => (
            <button
              key={link.label}
              type="button"
              className="hover:text-slate-950 dark:hover:text-white transition-colors"
              onClick={() => navigatePublic(link.target)}
            >
              {link.label}
            </button>
          ))}
          <button type="button" className="hover:text-slate-950 dark:hover:text-white transition-colors" onClick={() => navigatePublic("/login")}>
            Sign In
          </button>
        </nav>
        <p className="text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">© 2026 AquaLens</p>
      </div>
    </footer>
  );
}

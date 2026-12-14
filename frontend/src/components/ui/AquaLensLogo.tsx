import { useId } from "react";

const DROPLET_PATH =
  "M24 2.8C24 2.8 12.8 17.2 10.2 27.6C9.6 36.2 16.1 42.8 24 42.8C31.9 42.8 38.4 36.2 37.8 27.6C35.2 17.2 24 2.8 24 2.8Z";

const SIZE_STYLES = {
  sm: { mark: "h-7 w-7", wordmark: "text-[15px]", gap: "gap-2" },
  md: { mark: "h-9 w-9", wordmark: "text-lg", gap: "gap-2.5" },
  lg: { mark: "h-12 w-12", wordmark: "text-2xl", gap: "gap-3" },
} as const;

export type AquaLensLogoSize = keyof typeof SIZE_STYLES;

export function AquaLensMark({ className = "" }: { className?: string }) {
  const uid = useId().replace(/:/g, "");
  const gradientId = `aqualens-drop-${uid}`;
  const clipId = `aqualens-clip-${uid}`;
  return (
    <svg viewBox="0 0 48 48" role="img" aria-label="AquaLens" className={className}>
      <defs>
        <linearGradient id={gradientId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#0369A1" />
          <stop offset="100%" stopColor="#0EA5E9" />
        </linearGradient>
        <clipPath id={clipId}>
          <path d={DROPLET_PATH} />
        </clipPath>
      </defs>
      <path d={DROPLET_PATH} fill={`url(#${gradientId})`} />
      <g clipPath={`url(#${clipId})`}>
        <ellipse cx="16.6" cy="23.2" rx="1.8" ry="3.6" transform="rotate(18 16.6 23.2)" fill="#FFFFFF" opacity="0.28" />
        <ellipse cx="20.4" cy="25.0" rx="1.9" ry="1.1" transform="rotate(-32 20.4 25.0)" fill="#FFFFFF" opacity="0.75" />
      </g>
      <circle cx="24" cy="29.5" r="8.6" fill="none" stroke="#FFFFFF" strokeOpacity="0.92" strokeWidth="2" />
      <circle cx="24" cy="29.5" r="5" fill="none" stroke="#FFFFFF" strokeOpacity="0.45" strokeWidth="1.3" />
      <circle cx="24" cy="29.5" r="3.1" fill="#FFFFFF" />
    </svg>
  );
}

export function AquaLensWordmark({ size = "md" }: { size?: AquaLensLogoSize }) {
  const styles = SIZE_STYLES[size];
  return (
    <span className={`font-bold tracking-tight leading-none ${styles.wordmark}`}>
      <span className="text-slate-950 dark:text-slate-50">Aqua</span>
      <span className="text-[#0284C7] dark:text-[#38BDF8]">Lens</span>
    </span>
  );
}

export function AquaLensLogo({
  size = "md",
  showWordmark = true,
  className = "",
}: {
  size?: AquaLensLogoSize;
  showWordmark?: boolean;
  className?: string;
}) {
  const styles = SIZE_STYLES[size];
  return (
    <span className={`inline-flex items-center ${styles.gap} ${className}`}>
      <AquaLensMark className={`${styles.mark} shrink-0`} />
      {showWordmark && <AquaLensWordmark size={size} />}
    </span>
  );
}

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        abyss: "#09090B",
        aqua: "#0284C7",
        cerulean: "#0284C7",
        hydro: "#0284C7",
        ink: "#0F172A",
        inkhover: "#1E293B",
        surfacemuted: "#F1F5F9",
        sevSafe: "#10B981",
        sevAdvisory: "#F59E0B",
        sevWarning: "#F97316",
        sevCritical: "#EF4444",
      },
      boxShadow: {
        xs: "0 1px 2px rgba(15,23,42,0.04)",
      },
      fontFamily: {
        sans: ["Inter", "Plus Jakarta Sans", "system-ui", "sans-serif"],
        display: ["Plus Jakarta Sans", "Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

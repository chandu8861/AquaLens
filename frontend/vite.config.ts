import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: {
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        manualChunks: {
          react: ["react", "react-dom"],
          recharts: ["recharts"],
          leaflet: ["leaflet", "react-leaflet"],
          "framer-motion": ["framer-motion"],
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/samples": "http://localhost:8000",
      "/uploads": "http://localhost:8000",
    },
  },
  preview: {
    port: 4173,
    proxy: {
      "/api": "http://localhost:8000",
      "/samples": "http://localhost:8000",
      "/uploads": "http://localhost:8000",
    },
  },
});

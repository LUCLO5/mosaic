/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// VITE_BASE is "/mosaic/" when building the GitHub Pages demo.
export default defineConfig({
  base: process.env.VITE_BASE ?? "/",
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.MOSAIC_API ?? "http://127.0.0.1:8000" },
  },
  build: { chunkSizeWarningLimit: 1200 }, // the map chunk loads lazily
  test: { environment: "jsdom" },
});

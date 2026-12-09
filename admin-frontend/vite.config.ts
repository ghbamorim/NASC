import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

const API = process.env.NASC_API_URL ?? "http://127.0.0.1:8000";
const apiPaths = ["/auth", "/users", "/patients", "/chat", "/channel-messages", "/audio", "/health", "/openapi.json"];

// O FastAPI serve o build em /frontend (StaticFiles em backend/app/main.py).
export default defineConfig({
  base: "/frontend/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: Object.fromEntries(apiPaths.map((p) => [p, { target: API, changeOrigin: true }])),
  },
  build: {
    outDir: fileURLToPath(new URL("../backend/frontend", import.meta.url)),
    // Não esvaziar: backend/frontend contém README.md versionado.
    // scripts/clean-dist.mjs remove apenas os artefatos gerados.
    emptyOutDir: false,
  },
});

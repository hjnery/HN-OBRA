import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Em desenvolvimento, a API roda em 127.0.0.1:8765 (uvicorn hnobra.api.app:criar_app --factory --port 8765)
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
});

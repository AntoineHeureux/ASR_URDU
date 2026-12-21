import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, the browser talks to Vite, and Vite forwards API calls to FastAPI.
// This avoids CORS and keeps URLs identical to production (behind nginx).
const API = "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/search": API,
      "/sources": API,
      "/audio": API,
      "/recordings": API,
      "/v1/rag": API,
      "/admin/sources": API,
      "/admin/recorder": API,
    },
  },
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Geliştirme sırasında API isteklerini FastAPI sunucusuna (8000) yönlendir.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/runs": "http://127.0.0.1:8000",
    },
  },
});

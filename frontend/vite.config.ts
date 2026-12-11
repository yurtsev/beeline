import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  // Optional upstream override for local development; no API keys are loaded here.
  const env = loadEnv(mode, ".", "");

  return {
    plugins: [react()],
    server: {
      host: "localhost",
      port: 5173,
      proxy: {
        "/api": { target: env.API_PROXY_TARGET || "http://127.0.0.1:8000" },
        "/dgis-routing": {
          target: env.API_PROXY_TARGET || "http://127.0.0.1:8000",
        },
      },
    },
  };
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    allowedHosts: true,
    port: 5173,
    proxy: {
      "/api": {
        target: "https://nah.sreedevss.in/",
        changeOrigin: true,
      },
      "/ws": {
        target: "wss://nah.sreedevss.in/",
        ws: true,
      },
    },
  },
});

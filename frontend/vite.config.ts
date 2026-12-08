/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The browser always calls the API with a relative path (/api/...); this dev server
// proxies it to the backend, so the app works from any host: localhost, a LAN IP or
// a Tailscale address. In docker-compose the backend is http://backend:8000.
const apiTarget = process.env.HENA_API_PROXY ?? "http://localhost:8000";

// IP addresses and localhost are always accepted. Host *names* (e.g. a Tailscale
// MagicDNS name like hena-pc.tail1234.ts.net) must be listed: comma-separated,
// a leading dot allows sub-domains. Protects the dev server against DNS rebinding.
const allowedHosts = (process.env.HENA_ALLOWED_HOSTS ?? "")
  .split(",")
  .map((h) => h.trim())
  .filter(Boolean);

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "0.0.0.0", // listen on all interfaces (LAN + Tailscale), not only localhost
    port: 5173,
    strictPort: true,
    allowedHosts,
    // xfwd: append the browser's address to X-Forwarded-For, so the API can throttle
    // failed logins per client (it reads only the last entry, the one this proxy adds).
    proxy: { "/api": { target: apiTarget, changeOrigin: false, xfwd: true } },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    globals: true,
  },
});

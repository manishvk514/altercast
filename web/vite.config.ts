import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};

// VITE_EDITION=preview builds the client MVP: neutral name in the page head, its own analytics site.
function clientHead(): Plugin {
  return {
    name: "client-head",
    transformIndexHtml(html) {
      if (env.VITE_EDITION !== "preview") return html;
      const name = env.VITE_CLIENT_LABEL ?? "Voice Changer App";
      return html
        .replace(/Altercast — Live Character Voice/g, name)
        .replace('t.dataset.site = "app"', 't.dataset.site = "client-app"')
        .replace(/\s*<meta property="og:image"[^>]*>/, "")
        .replace(/\s*<link rel="(icon|apple-touch-icon)"[^>]*>/g, "");
    },
  };
}

// Dev server proxies the API and WebSocket to FastAPI on :8000 (docs/02, docs/11).
export default defineConfig({
  // VITE_BASE: the path the app is served under, e.g. "/altercast/" on GitHub Pages (default "/")
  base: env.VITE_BASE ?? "/",
  plugins: [react(), clientHead()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/media": "http://localhost:8000",
      "/ws": { target: "ws://localhost:8000", ws: true },
    },
  },
  test: {
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
  },
});

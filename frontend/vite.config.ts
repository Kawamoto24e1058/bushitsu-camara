import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vite";

const BACKEND = "http://localhost:8000";

// バックエンド未起動時のプロキシエラーを黙らせる共通設定
function proxy(extraOpts: object = {}) {
  return {
    target: BACKEND,
    changeOrigin: true,
    configure: (proxy: any) => {
      proxy.on("error", () => { /* バックエンド未起動時は無視 */ });
    },
    ...extraOpts,
  };
}

export default defineConfig({
  plugins: [sveltekit()],
  server: {
    port: 5173,
    proxy: {
      "/stream":       proxy(),
      "/register":     proxy(),
      "/members":      proxy(),
      "/daemon":       proxy(),
      "/unknown-faces":proxy(),
      "/health":       proxy(),
      "/setup":        proxy(),
    },
  },
});

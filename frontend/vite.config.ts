import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 开发期反代目标由环境变量给出（例如 VITE_API_TARGET=http://api-host:8000）；
// 未设置时不启用 proxy：生产由 FastAPI 直接托管 dist，无需代理。
const apiTarget = process.env.VITE_API_TARGET;

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: apiTarget ? { "/api": apiTarget } : undefined,
  },
  build: { outDir: "dist" },
});

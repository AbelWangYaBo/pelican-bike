import { defineConfig } from "vite";

export default defineConfig({
  // data/ holds film frames and renders: never let the dev server watch it.
  server: { host: "127.0.0.1", watch: { ignored: ["**/data/**"] } },
  preview: { host: "127.0.0.1" },
  build: { target: "es2022" },
});

import { defineConfig } from "vite";

export default defineConfig({
  // Relative addresses: the built site then runs from any folder, e.g. the sub-path that
  // GitHub Pages gives a project (https://<user>.github.io/<repository>/).
  base: "./",
  // data/ holds film frames and renders: never let the dev server watch it.
  server: { host: "127.0.0.1", watch: { ignored: ["**/data/**"] } },
  preview: { host: "127.0.0.1" },
  build: { target: "es2022" },
});

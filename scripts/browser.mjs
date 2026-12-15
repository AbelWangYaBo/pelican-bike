// Shared plumbing for anything that drives the real app in a browser: the Vite dev server
// and a system Chrome through Playwright, with every console error, page error, failed
// request and error response (404 and the like) recorded.
import { spawn } from "node:child_process";
import { chromium } from "playwright";
import { ROOT } from "./blender.mjs";

export { ROOT };

const PORT = 5199;
const BASE = `http://127.0.0.1:${PORT}`;

/** @returns {Promise<() => void>} a function that stops the server */
export async function startServer() {
  const server = spawn("pnpm", ["exec", "vite", "--port", String(PORT), "--strictPort"], {
    cwd: ROOT,
    stdio: ["ignore", "pipe", "pipe"],
  });
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("vite did not start within 20 s")), 20000);
    server.stdout.on("data", (chunk) => {
      if (String(chunk).includes(String(PORT))) {
        clearTimeout(timer);
        resolve();
      }
    });
    server.on("exit", (code) => reject(new Error(`vite exited with code ${code}`)));
  });
  return () => server.kill();
}

/**
 * A headless Chrome with a blank page that reports everything that goes wrong into `errors`.
 * Callers navigate the page themselves.
 */
export async function openBrowser({ width = 1280, height = 720, errors }) {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--use-angle=metal", "--ignore-gpu-blocklist"],
  });
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
  const page = await context.newPage();
  page.on("console", (message) => {
    if (message.type() === "error" || message.type() === "warning") {
      errors.push(`[console.${message.type()}] ${message.text()}`);
    }
  });
  page.on("pageerror", (error) => errors.push(`[pageerror] ${error.message}`));
  page.on("requestfailed", (request) => errors.push(`[requestfailed] ${request.url()}`));
  page.on("response", (response) => {
    if (response.status() >= 400) errors.push(`[http ${response.status()}] ${response.url()}`);
  });
  return { browser, context, page };
}

/**
 * The app served by the Vite dev server, ready to be driven.
 *
 * @param {{ width?: number, height?: number, query?: string, errors: string[] }} options
 */
export async function openPage({ width, height, query = "", errors }) {
  const opened = await openBrowser({ width, height, errors });
  await opened.page.goto(`${BASE}/${query}`, { waitUntil: "load" });
  return { ...opened, base: opened.page.url() };
}

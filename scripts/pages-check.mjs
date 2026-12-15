// Loads the BUILT site the way GitHub Pages serves it - under a sub-path - and drives it once.
//
//     node scripts/pages-check.mjs --dist                 dist/ served locally under /pelican-bike/
//     node scripts/pages-check.mjs https://abelwangyabo.github.io/pelican-bike/    the live site
//
// The sub-path matters: an asset addressed as "/models/x.glb" works on a developer's machine
// and is a 404 on Pages. Fails (non-zero) on any console error, page error, failed request or
// error response, if the start button never unlocks, or if the picture stays blank.

import { createReadStream, existsSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";
import { openBrowser, ROOT } from "./browser.mjs";

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".glb": "model/gltf-binary",
  ".png": "image/png",
  ".wav": "audio/wav",
};

/** Serve `dist` under `prefix`, like a GitHub project site. @returns {Promise<{url, close}>} */
function serveDist(dist, prefix) {
  const server = createServer((request, response) => {
    const pathname = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
    if (!pathname.startsWith(prefix)) {
      response.writeHead(404).end("not here");
      return;
    }
    const relative = pathname.slice(prefix.length);
    const file = path.join(dist, relative === "" || relative.endsWith("/") ? `${relative}index.html` : relative);
    if (!file.startsWith(dist) || !existsSync(file)) {
      response.writeHead(404).end("not found");
      return;
    }
    response.writeHead(200, { "Content-Type": TYPES[path.extname(file)] ?? "application/octet-stream" });
    createReadStream(file).pipe(response);
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve({
    url: `http://127.0.0.1:${server.address().port}${prefix}`,
    close: () => server.close(),
  })));
}

async function main() {
  const argument = process.argv[2];
  if (!argument) {
    console.error("usage: node scripts/pages-check.mjs --dist | <url>");
    process.exit(2);
  }
  const local = await (argument === "--dist" ? serveDist(path.join(ROOT, "dist"), "/pelican-bike/") : null);
  const url = local ? local.url : argument;
  const errors = [];
  const { browser, page } = await openBrowser({ errors });
  try {
    await page.goto(url, { waitUntil: "load" });
    await page.waitForFunction(
      () => !document.getElementById("enter").disabled || document.getElementById("error").textContent,
      null,
      { timeout: 60000 },
    );
    const failure = await page.evaluate(() => document.getElementById("error").textContent);
    if (failure) throw new Error(failure);
    await page.click("#enter");
    await page.waitForTimeout(3500);
    await page.keyboard.press("Space"); // also pulls in the thunder clips
    await page.waitForTimeout(600);
    const picture = await page.evaluate(() => {
      const image = new Image();
      return new Promise((resolve) => {
        image.onload = () => {
          const canvas = document.createElement("canvas");
          canvas.width = 64;
          canvas.height = 36;
          const context = canvas.getContext("2d");
          context.drawImage(image, 0, 0, 64, 36);
          const data = context.getImageData(0, 0, 64, 36).data;
          let sum = 0;
          let squares = 0;
          for (let i = 0; i < data.length; i += 4) {
            const luma = (data[i] + data[i + 1] + data[i + 2]) / 3;
            sum += luma;
            squares += luma * luma;
          }
          const count = data.length / 4;
          resolve({ mean: sum / count, spread: Math.sqrt(squares / count - (sum / count) ** 2) });
        };
        image.src = window.__app.snapshot();
      });
    });
    if (picture.spread < 5) throw new Error(`the picture is blank (spread ${picture.spread.toFixed(1)})`);
    await page.screenshot({ path: path.join(ROOT, "data", "screenshots", "pages.png") });
    console.log(`${url}: entered, picture has content (mean ${picture.mean.toFixed(0)}, spread ${picture.spread.toFixed(0)})`);
  } catch (error) {
    errors.push(`[check] ${error.message.split("\n")[0]}`);
  } finally {
    await browser.close();
    local?.close();
  }
  for (const line of errors) console.log(line);
  const broken = errors.filter((line) => !line.startsWith("[console.warning]"));
  console.log(broken.length ? `PAGES CHECK FAILED: ${broken.length} problem(s) at ${url}` : `PAGES CHECK OK: ${url}`);
  process.exit(broken.length ? 1 : 0);
}

await main();

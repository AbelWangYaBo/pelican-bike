// Tile images into one contact sheet (for reviewing screenshots and film frames at a glance).
//
//     node scripts/sheet.mjs <out.png> <columns> <tile-width> <image> [image ...]
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { chromium } from "playwright";

const [out, columns, tileWidth, ...images] = process.argv.slice(2);
if (!out || !columns || !tileWidth || images.length === 0) {
  console.error("usage: node scripts/sheet.mjs <out.png> <columns> <tile-width> <image> [image ...]");
  process.exit(2);
}

const tiles = images.map((file) => {
  const mime = file.endsWith(".png") ? "image/png" : "image/jpeg";
  return `<figure><img src="data:${mime};base64,${readFileSync(file).toString("base64")}"><figcaption>${path.basename(file)}</figcaption></figure>`;
});
const rows = Math.ceil(images.length / Number(columns));
const html = `<html><body style="margin:0;background:#111;display:grid;grid-template-columns:repeat(${columns},${tileWidth}px);font:12px monospace;color="#9f9">
<style>figure{margin:0;position:relative}img{display:block;width:100%;height:auto}figcaption{position:absolute;left:6px;top:4px;background:#000a;padding:1px 5px}</style>
${tiles.join("")}</body></html>`;

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: Number(columns) * Number(tileWidth), height: 100 } });
await page.setContent(html);
await page.waitForFunction(() => [...document.images].every((img) => img.complete));
await page.screenshot({ path: out, fullPage: true });
await browser.close();
console.log(`sheet ${out}: ${images.length} images, ${columns} x ${rows}`);

// Film pipeline B: grab the film frame by frame from the real three.js scene (`?film=1`) through
// headless Chrome. Every frame is produced by stepping the whole simulation to that film time
// from a fixed seed, so re-running gives the same frames.
//
//     pnpm film:capture                               all 450 frames -> data/frames-threejs
//     pnpm film:capture -- --from 3.2 --to 3.4        only a stretch (seconds)
//
// Frames are numbered from 0001, the same as Blender, so both pipelines share the encoder.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { openPage, startServer, ROOT } from "./browser.mjs";

const args = process.argv.slice(2);
const option = (name, fallback) => (args.includes(name) ? args[args.indexOf(name) + 1] : fallback);

const schedule = JSON.parse(readFileSync(path.join(ROOT, "public", "film.json"), "utf8"));
const fps = schedule.fps;
const first = Math.round(Number(option("--from", 0)) * fps);
const last = Math.min(Math.round(schedule.duration * fps), Math.round(Number(option("--to", schedule.duration)) * fps));
const out = path.resolve(ROOT, option("--out", "data/frames-threejs"));

const errors = [];
mkdirSync(out, { recursive: true });
const stop = await startServer();
let saved = 0;
try {
  const { browser, page } = await openPage({ width: schedule.width, height: schedule.height, query: "?film=1", errors });
  await page.waitForFunction(() => window.__film?.ready === true, null, { timeout: 60000 });
  const started = Date.now();
  for (let frame = first; frame < last; frame++) {
    const url = await page.evaluate((t) => window.__film.renderAt(t), frame / fps);
    writeFileSync(path.join(out, `${String(frame + 1).padStart(4, "0")}.jpg`), Buffer.from(url.split(",")[1], "base64"));
    saved += 1;
    if (saved % 30 === 0 || frame === last - 1) {
      const perFrame = (Date.now() - started) / saved;
      console.log(`capture ${saved}/${last - first} frames, ${perFrame.toFixed(0)} ms/frame`);
    }
  }
  await browser.close();
} finally {
  stop();
}
for (const line of errors) console.log(line);
console.log(errors.length ? `CAPTURE FAILED: ${errors.length} error(s)` : `CAPTURE OK: ${saved} frames in ${out}`);
process.exit(errors.length ? 1 : 0);

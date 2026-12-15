// Do the two films flash and cut on the same frames? Compares the frame sequences of the two
// pipelines where timing is everything: around every lightning strike and every cut.
//
//     node scripts/compare_films.mjs data/frames-threejs data/frames-blender
//
// For a strike, the frame whose brightness jumps most above its predecessor is "the flash
// frame"; for a cut, the frame that differs most from its predecessor is "the cut frame".
// Both pipelines must name the same frame (strikes: within one frame). Exits non-zero if not.

import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { chromium } from "playwright";
import { ROOT } from "./browser.mjs";

const schedule = JSON.parse(readFileSync(path.join(ROOT, "public", "film.json"), "utf8"));
const dirs = process.argv.slice(2).map((dir) => path.resolve(ROOT, dir));
if (dirs.length !== 2) {
  console.error("usage: node scripts/compare_films.mjs <frames dir A> <frames dir B>");
  process.exit(2);
}

const problems = [];
const total = schedule.duration * schedule.fps;
const names = dirs.map((dir) => readdirSync(dir).filter((name) => /\.(png|jpe?g)$/i.test(name)).sort());
names.forEach((list, i) => {
  if (list.length !== total) problems.push(`${dirs[i]}: ${list.length} frames`);
});

const blenderFrame = (n) => n + 1; // three.js frame index n sits on Blender frame n + 1
const strikes = schedule.strikes.map((strike) => Math.ceil(strike.t * schedule.fps - 1e-9));
const cuts = schedule.shots.slice(1).map((shot) => Math.round(shot.start * schedule.fps));

// frame indices to load: a window around every event (one earlier than the earliest compared pair)
const wanted = new Set();
for (const n of strikes) for (let k = -2; k <= 3; k++) wanted.add(n + k);
for (const n of cuts) for (let k = -2; k <= 1; k++) wanted.add(n + k);
const frames = [...wanted].filter((n) => n >= 0 && n < total).sort((a, b) => a - b);

// Luma of a 96x54 copy of each frame, decoded in the browser.
const DECODE = (sources) =>
  Promise.all(
    sources.map(
      (src) =>
        new Promise((resolve) => {
          const image = new Image();
          image.onload = () => {
            const canvas = document.createElement("canvas");
            canvas.width = 96;
            canvas.height = 54;
            const context = canvas.getContext("2d");
            context.drawImage(image, 0, 0, 96, 54);
            const data = context.getImageData(0, 0, 96, 54).data;
            const pixels = [];
            for (let i = 0; i < data.length; i += 16) {
              pixels.push(0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2]);
            }
            resolve(pixels);
          };
          image.onerror = () => resolve(null);
          image.src = src;
        }),
    ),
  );

async function luma(dir, list) {
  const sources = frames.map((n) => {
    const file = list[blenderFrame(n) - 1];
    return `data:image/${file.endsWith(".png") ? "png" : "jpeg"};base64,${readFileSync(path.join(dir, file)).toString("base64")}`;
  });
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage();
    await page.goto("about:blank");
    const result = [];
    // a few at a time: full-size PNG frames are megabytes each and sink the page in one go
    for (let start = 0; start < sources.length; start += 3) {
      result.push(...(await page.evaluate(DECODE, sources.slice(start, start + 3))));
    }
    return result;
  } finally {
    await browser.close();
  }
}

const a = await luma(dirs[0], names[0]); // one browser at a time: two at once proved fragile
const b = await luma(dirs[1], names[1]);
const at = (pixels, n) => pixels[frames.indexOf(n)];
const mean = (pixels) => pixels.reduce((sum, value) => sum + value, 0) / pixels.length;
const pictureChange = (p, q) => p.reduce((sum, value, i) => sum + Math.abs(value - q[i]), 0) / p.length;

const events = [
  ...strikes.map((n) => ({
    label: "strike",
    n,
    find: (pixels) => {
      let best = [-Infinity, n];
      for (let k = -1; k <= 2; k++) {
        const jump = mean(at(pixels, n + k)) - mean(at(pixels, n + k - 1));
        if (jump > best[0]) best = [jump, n + k];
      }
      return best[1];
    },
  })),
  ...cuts.map((n) => ({
    label: "cut",
    n,
    find: (pixels) => {
      let best = [-Infinity, n];
      for (let k = -1; k <= 1; k++) {
        const change = pictureChange(at(pixels, n + k), at(pixels, n + k - 1));
        if (change > best[0]) best = [change, n + k];
      }
      return best[1];
    },
  })),
];

for (const { label, n, find } of events) {
  const first = find(a);
  const second = find(b);
  const same = Math.abs(first - second) <= (label === "strike" ? 1 : 0);
  if (!same) problems.push(`${label} at frame ${blenderFrame(n)}: A=${blenderFrame(first)} B=${blenderFrame(second)}`);
  console.log(
    `${label.padEnd(6)} scheduled ${String(blenderFrame(n)).padStart(3)}  A -> ${String(blenderFrame(first)).padStart(3)}  ` +
      `B -> ${String(blenderFrame(second)).padStart(3)}  ${same ? "same" : "DIFFERENT"}`,
  );
}

for (const problem of problems) console.log(`PROBLEM: ${problem}`);
console.log(
  problems.length ? `FILMS DIFFER: ${problems.length}` : `FILMS AGREE: ${strikes.length} strikes and ${cuts.length} cuts fall on the same frames`,
);
process.exit(problems.length ? 1 : 0);

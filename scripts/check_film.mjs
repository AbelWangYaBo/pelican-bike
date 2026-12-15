// Checks a finished film: container structure, duration, and what is actually on screen.
//
//     node scripts/check_film.mjs <film.mp4> --frames <dir of source frames> [--sheet <out.png>]
//
// - sniffs the MP4 for H.264 (avc1) and AAC (mp4a) tracks
// - plays it in headless Chrome through a tiny range-supporting server, reads duration and size
// - grabs frames across the film (and optionally tiles them into a contact sheet)
// - on the source frames: counts them and measures how well the loop closes
// Exits non-zero if anything is off.

import { execFileSync } from "node:child_process";
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
import { ROOT } from "./browser.mjs";

const args = process.argv.slice(2);
const file = path.resolve(ROOT, args[0]);
const framesDir = args.includes("--frames") ? path.resolve(ROOT, args[args.indexOf("--frames") + 1]) : null;
const sheetAt = args.includes("--sheet") ? path.resolve(ROOT, args[args.indexOf("--sheet") + 1]) : null;
const schedule = JSON.parse(readFileSync(path.join(ROOT, "public", "film.json"), "utf8"));
const expectedFrames = Math.round(schedule.duration * schedule.fps);
const problems = [];

// ---------------------------------------------------------------- container
const bytes = readFileSync(file);
const text = bytes.toString("latin1");
for (const [box, label] of [["ftyp", "MP4 header"], ["moov", "index"], ["avc1", "H.264 video track"], ["mp4a", "AAC audio track"]]) {
  if (!text.includes(box)) problems.push(`missing ${label} ("${box}")`);
}

// ---------------------------------------------------------------- playback
function serve(buffer) {
  // The page has to come from this server too: a document from about:blank is not allowed to
  // fetch from the loopback address, and Chrome drops the video request with ERR_FAILED.
  const page = "<!doctype html><video id='film' muted preload='auto' playsinline src='/film.mp4'></video>";
  const server = createServer((request, response) => {
    if (request.url === "/") {
      response.writeHead(200, { "Content-Type": "text/html", "Content-Length": page.length });
      response.end(page);
      return;
    }
    const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.range ?? "");
    const head = { "Content-Type": "video/mp4", "Accept-Ranges": "bytes" };
    if (!range) {
      response.writeHead(200, { ...head, "Content-Length": buffer.length });
      response.end(buffer);
      return;
    }
    const start = Number(range[1] || 0);
    const end = range[2] ? Number(range[2]) : buffer.length - 1;
    response.writeHead(206, {
      ...head,
      "Content-Range": `bytes ${start}-${end}/${buffer.length}`,
      "Content-Length": end - start + 1,
    });
    response.end(buffer.subarray(start, end + 1));
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

const server = await serve(bytes);
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage();
  await page.goto(`http://127.0.0.1:${server.address().port}/`);

  const info = await page.evaluate(
    () =>
      new Promise((resolve, reject) => {
        const video = document.getElementById("film");
        const read = () => resolve({ duration: video.duration, width: video.videoWidth, height: video.videoHeight });
        if (video.error) reject(new Error(`video error ${video.error.code}`));
        else if (video.readyState >= 1) read(); // it may well have loaded before we got here
        else {
          video.onloadedmetadata = read;
          video.onerror = () => reject(new Error(`video error ${video.error?.code}`));
        }
        setTimeout(() => reject(new Error("video metadata timed out")), 20000);
      }),
  );
  console.log(`${path.basename(file)}: ${info.width}x${info.height}, ${info.duration.toFixed(3)} s, ${(bytes.length / 1048576).toFixed(1)} MB`);
  if (info.width !== schedule.width || info.height !== schedule.height) problems.push(`size ${info.width}x${info.height}`);
  if (Math.abs(info.duration - schedule.duration) > 0.25) {
    problems.push(`duration ${info.duration.toFixed(3)} s, expected ${schedule.duration}`);
  }

  const grab = (time) =>
    page.evaluate(
      (time) =>
        new Promise((resolve) => {
          const video = document.getElementById("film");
          video.onseeked = () => {
            // `seeked` fires before the new picture reaches a canvas in headless Chrome: wait
            // two frames, or two grabs close together read the same picture.
            requestAnimationFrame(() =>
              requestAnimationFrame(() => {
                const frame = document.createElement("canvas");
                frame.width = 640;
                frame.height = 360;
                frame.getContext("2d").drawImage(video, 0, 0, 640, 360);
                const thumb = document.createElement("canvas");
                thumb.width = 64;
                thumb.height = 36;
                const context = thumb.getContext("2d");
                context.drawImage(video, 0, 0, 64, 36);
                resolve({ jpeg: frame.toDataURL("image/jpeg", 0.9), pixels: [...context.getImageData(0, 0, 64, 36).data] });
              }),
            );
          };
          video.currentTime = time;
        }),
      time,
    );
  const lastMoment = info.duration - 1 / schedule.fps;

  const frames = [];
  for (const shot of schedule.shots) {
    const strike = schedule.strikes.find((entry) => entry.t >= shot.start && entry.t < shot.end);
    for (const time of strike ? [(shot.start + shot.end) / 2, strike.t + 0.07] : [(shot.start + shot.end) / 2]) {
      frames.push({ time, ...(await grab(Math.min(time, lastMoment))) });
    }
  }

  // Loop closure is a property of the frames, so it is measured on the frames (decoded as plain
  // images, no video seeking involved): the last frame must lead into the first as smoothly as
  // any frame leads into the next.
  if (framesDir) {
    const files = readdirSync(framesDir)
      .filter((name) => /\.(png|jpe?g)$/i.test(name))
      .sort();
    if (files.length !== expectedFrames) problems.push(`${files.length} frames in ${framesDir}, expected ${expectedFrames}`);
    const thumb = await page.evaluate(
      (sources) =>
        Promise.all(
          sources.map(
            (src) =>
              new Promise((resolve) => {
                const image = new Image();
                image.onload = () => {
                  const canvas = document.createElement("canvas");
                  canvas.width = 64;
                  canvas.height = 36;
                  const context = canvas.getContext("2d");
                  context.drawImage(image, 0, 0, 64, 36);
                  resolve([...context.getImageData(0, 0, 64, 36).data]);
                };
                image.onerror = () => resolve(null);
                image.src = src;
              }),
          ),
        ),
      ["first", "second", "second-last", "last"].map((which) => {
        const file = { first: files[0], second: files[1], "second-last": files.at(-2), last: files.at(-1) }[which];
        return `data:image/${file?.endsWith(".png") ? "png" : "jpeg"};base64,${readFileSync(path.join(framesDir, file)).toString("base64")}`;
      }),
    );
    const difference = (a, b) => a.reduce((sum, value, i) => sum + Math.abs(value - b[i]), 0) / a.length;
    const [first, second, secondLast, last] = thumb;
    const loopGap = difference(last, first);
    const steps = [difference(first, second), difference(secondLast, last)];
    const step = Math.max(...steps);
    console.log(`loop (source frames): last->first difference ${loopGap.toFixed(2)}, normal frame-to-frame steps ${steps.map((n) => n.toFixed(2)).join(" and ")}`);
    if (loopGap > step * 1.5 + 1.5) problems.push(`loop does not close: last->first ${loopGap.toFixed(2)} vs step ${step.toFixed(2)}`);
  }

  if (sheetAt) {
    const dir = path.join(path.dirname(sheetAt), `.check-${path.basename(sheetAt, ".png")}`);
    mkdirSync(dir, { recursive: true });
    const files = frames.map((frame, i) => {
      const label = frame.label ?? `t${frame.time.toFixed(2)}`;
      const out = path.join(dir, `${String(i).padStart(2, "0")}-${label}.jpg`);
      writeFileSync(out, Buffer.from(frame.jpeg.split(",")[1], "base64"));
      return out;
    });
    const columns = Math.min(4, files.length);
    const output = execFileSync("node", [fileURLToPath(new URL("./sheet.mjs", import.meta.url)), sheetAt, String(columns), "480", ...files], {
      encoding: "utf8",
    });
    process.stdout.write(output);
  }
} finally {
  await browser.close();
  server.close();
}

for (const problem of problems) console.log(`PROBLEM: ${problem}`);
console.log(problems.length ? `FILM CHECK FAILED: ${problems.length} problem(s)` : "FILM CHECK OK");
process.exit(problems.length ? 1 : 0);

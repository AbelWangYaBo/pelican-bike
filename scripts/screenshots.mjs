// Drives the real app in headless Chrome, the way a visitor would, and saves screenshots to
// data/screenshots/. Exits non-zero on any console error, page error or failed request.
//
//     pnpm shots

import { mkdirSync } from "node:fs";
import path from "node:path";
import { openPage, startServer, ROOT } from "./browser.mjs";

const OUT = path.join(ROOT, "data", "screenshots");
const errors = [];
const shot = (page, name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });

const stop = await startServer();
try {
  const { browser, page } = await openPage({ errors });
  mkdirSync(OUT, { recursive: true });
  // the playbill unlocks when the model is in; surface a boot failure instead of timing out
  await page.waitForFunction(
    () => !document.getElementById("enter").disabled || document.getElementById("error").textContent,
    null,
    { timeout: 60000 },
  );
  const failure = await page.evaluate(() => document.getElementById("error").textContent);
  if (failure) throw new Error(failure);
  await page.waitForTimeout(1300);
  await shot(page, "01-playbill");

  await page.click("#enter");
  await page.waitForTimeout(5400); // curtain + intro dolly
  await page.waitForFunction(() => window.__app.lightning.flash < 0.02, null, { timeout: 15000 }); // not mid-flash
  await shot(page, "02-showcase");

  await page.evaluate(() => window.__app.strikeCrown());
  await page.waitForTimeout(75);
  await shot(page, "03-crown-strike");

  await page.keyboard.press("Tab");
  await page.keyboard.down("KeyW");
  await page.waitForTimeout(2400);
  await page.keyboard.down("KeyA");
  await page.waitForTimeout(900);
  const state = await page.evaluate(() => ({
    speed: window.__app.ride.speed,
    lean: window.__app.ride.lean,
    mode: document.getElementById("app").dataset.mode,
  }));
  await shot(page, "04-control");
  await page.keyboard.up("KeyA");
  await page.keyboard.up("KeyW");
  console.log(`control mode after 3.3 s: ${(state.speed * 3.6).toFixed(1)} km/h, lean ${(state.lean * 180) / Math.PI}°, mode ${state.mode}`);
  if (state.mode !== "control") throw new Error(`Tab did not switch to control mode (mode "${state.mode}")`);
  if (state.speed * 3.6 < 30) throw new Error(`throttle did not accelerate the bike (${(state.speed * 3.6).toFixed(1)} km/h)`);
  if (Math.abs(state.lean) < 0.05) throw new Error(`steering did not lean the bike (${state.lean} rad)`);

  await page.keyboard.press("Tab");
  await page.waitForTimeout(1600);
  const back = await page.evaluate(() => document.getElementById("app").dataset.mode);
  if (back !== "showcase") throw new Error(`Tab did not switch back to showcase (mode "${back}")`);
  await shot(page, "05-back-to-showcase");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(900);
  await shot(page, "06-phone");

  await browser.close();
} catch (error) {
  errors.push(`[script] ${error.message}`);
} finally {
  stop();
}

const serious = errors.filter((line) => !line.startsWith("[console.warning]"));
for (const line of errors) console.log(line);
console.log(serious.length ? `SHOTS FAILED: ${serious.length} error(s)` : `SHOTS OK: 6 screenshots in ${OUT}`);
process.exit(serious.length ? 1 : 0);

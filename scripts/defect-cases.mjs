// Behaviours the requirement did not spell out. Each case states the assumption I built on and
// runs it against the real app; every parameter is written here, nothing comes from the CLI.
//
//     pnpm cases
//
// PASS means "the app does what I assumed" - not "the assumption is right". Read the
// assumptions and say which ones do not match what you had in mind.

import { openPage, startServer } from "./browser.mjs";

/** Record every strike the app launches from now on (kind, whether it follows the crown). */
async function armStrikeLog(page) {
  await page.evaluate(() => {
    const lightning = window.__app.lightning;
    lightning.__original = lightning.strike.bind(lightning);
    lightning.__log = [];
    lightning.strike = (options) => {
      lightning.__log.push({ kind: options.kind, follows: Boolean(options.follow), target: options.target ? options.target.toArray() : null });
      return lightning.__original(options);
    };
  });
}

async function readStrikeLog(page) {
  return page.evaluate(() => {
    const lightning = window.__app.lightning;
    lightning.strike = lightning.__original;
    const log = lightning.__log;
    delete lightning.__log;
    delete lightning.__original;
    return log;
  });
}

const cases = [
  {
    title: "展演模式长时间稳定",
    assumption: "60 秒后车仍在圆环上（偏差 < 0.1 m），速度保持 17–20 km/h",
    run: (page) =>
      page.evaluate(() => {
        const app = window.__app;
        let worst = 0;
        let low = Infinity;
        let high = 0;
        for (let i = 0; i < 60 * 30; i++) {
          app.step(1 / 30);
          worst = Math.max(worst, Math.abs(Math.hypot(app.ride.x, app.ride.z) - app.params.ringRadius));
          low = Math.min(low, app.ride.speed * 3.6);
          high = Math.max(high, app.ride.speed * 3.6);
        }
        return {
          ok: worst < 0.1 && low >= 17 && high <= 20,
          observed: `偏差最大 ${worst.toFixed(3)} m，速度 ${low.toFixed(1)}–${high.toFixed(1)} km/h`,
        };
      }),
  },
  {
    title: "自动落雷节奏",
    assumption: "展演 40 秒内落雷 10–16 次（间隔 2.5–4 秒）",
    run: (page) =>
      page.evaluate(() => {
        const app = window.__app;
        const strike = app.lightning.strike.bind(app.lightning);
        let count = 0;
        app.lightning.strike = (options) => {
          count += 1;
          return strike(options);
        };
        for (let i = 0; i < 40 * 30; i++) app.step(1 / 30);
        app.lightning.strike = strike;
        return { ok: count >= 10 && count <= 16, observed: `${count} 次` };
      }),
  },
  {
    title: "刹车停稳后不倒车",
    assumption: "操控模式从 28.8 km/h 按住 S 刹车 6 秒：速度单调下降到 0，始终 ≥ 0",
    run: async (page) => {
      await page.keyboard.down("KeyS");
      const result = await page.evaluate(() => {
        const app = window.__app;
        app.setMode("control");
        app.ride.speed = 8;
        let previous = app.ride.speed;
        let monotonic = true;
        let lowest = previous;
        for (let i = 0; i < 6 * 30; i++) {
          app.step(1 / 30);
          monotonic = monotonic && app.ride.speed <= previous + 1e-9;
          lowest = Math.min(lowest, app.ride.speed);
          previous = app.ride.speed;
        }
        const final = app.ride.speed;
        app.setMode("showcase");
        return {
          ok: final === 0 && monotonic && lowest >= 0,
          observed: `终速 ${final} m/s，最低 ${lowest} m/s，单调下降：${monotonic}`,
        };
      });
      await page.keyboard.up("KeyS");
      return result;
    },
  },
  {
    title: "松手只靠风阻滑行",
    assumption: "操控模式 18 km/h 松开所有键 3 秒：减速但不立刻停（仍 > 12 km/h）",
    run: (page) =>
      page.evaluate(() => {
        const app = window.__app;
        app.setMode("control");
        app.ride.speed = 5;
        for (let i = 0; i < 3 * 30; i++) app.step(1 / 30);
        const after = app.ride.speed * 3.6;
        app.setMode("showcase");
        return { ok: after > 12 && after < 18, observed: `3 秒后 ${after.toFixed(1)} km/h` };
      }),
  },
  {
    title: "地面无边界",
    assumption: "操控模式把车放到离环心 40 m 处再骑 2 秒：不被拉回、不报错，距离 ≥ 40 m",
    run: (page) =>
      page.evaluate(() => {
        const app = window.__app;
        app.setMode("control");
        Object.assign(app.ride, { x: 40, z: 0, heading: 0, speed: 5, steer: 0, lean: 0 });
        for (let i = 0; i < 60; i++) app.step(1 / 30);
        const distance = Math.hypot(app.ride.x, app.ride.z);
        Object.assign(app.ride, { x: 0, z: app.params.ringRadius, heading: Math.PI / 2, speed: app.params.nominalSpeed });
        app.setMode("showcase");
        return { ok: distance >= 40, observed: `2 秒后离环心 ${distance.toFixed(1)} m` };
      }),
  },
  {
    title: "切换模式不跳变",
    assumption: "连按 Tab 6 次：每次切换后的第一帧位移 < 0.5 m（最高速一帧也只有 0.37 m）",
    run: async (page) => {
      let worst = 0;
      for (let round = 0; round < 6; round++) {
        await page.keyboard.press("Tab");
        worst = Math.max(
          worst,
          await page.evaluate(() => {
            const app = window.__app;
            const { x, z } = app.ride;
            app.step(1 / 30);
            return Math.hypot(app.ride.x - x, app.ride.z - z);
          }),
        );
      }
      const mode = await page.evaluate(() => document.getElementById("app").dataset.mode);
      return { ok: worst < 0.5, observed: `最大单帧位移 ${worst.toFixed(3)} m，最后处于「${mode}」模式` };
    },
  },
  {
    title: "点击地面在点击处召雷",
    assumption: "点画面 (640, 600) 处：雷落在该点射线与地面的交点上（误差 < 0.5 m）；贴着地平线点下去，离车几十米远的地方也照样落雷，没有距离限制",
    run: async (page) => {
      // Where a click on the canvas lands on the floor, the way the app's Raycaster works it
      // out. The ray starts at the camera MATRIX (not camera.position): during a flash the app
      // renders with a small shake and withdraws it from the position only afterwards, and an
      // origin that is a few centimetres off throws a ray pointed at the horizon way out.
      await page.evaluate(() => {
        window.__groundAt = (x, y) => {
          const camera = window.__app.camera;
          const origin = camera.position.clone().setFromMatrixPosition(camera.matrixWorld);
          const direction = origin
            .clone()
            .set((x / window.innerWidth) * 2 - 1, -(y / window.innerHeight) * 2 + 1, 0.5)
            .applyMatrix4(camera.projectionMatrixInverse)
            .applyMatrix4(camera.matrixWorld)
            .sub(origin)
            .normalize();
          if (direction.y >= 0) return null; // above the horizon there is no floor to hit
          return origin.addScaledVector(direction, -origin.y / direction.y).toArray();
        };
      });
      /** How far the nearest ground strike in `log` landed from `ground`; Infinity if there was none. */
      const miss = (log, ground) => {
        const targets = log.filter((entry) => entry.kind === "ground" && entry.target).map((entry) => entry.target);
        return targets.length ? Math.min(...targets.map((t) => Math.hypot(t[0] - ground[0], t[1] - ground[1], t[2] - ground[2]))) : Infinity;
      };

      // 1. a real mouse click in the lower middle of the picture, like a visitor would make it.
      //    The expected point is worked out just before the click, and the camera travels with
      //    the bike, so allow for the few tenths of a metre it moves before the click lands.
      const nearGround = await page.evaluate(() => window.__groundAt(640, 600));
      await armStrikeLog(page);
      await page.mouse.click(640, 600);
      const nearMiss = miss(await readStrikeLog(page), nearGround);

      // 2. exactness: expected point and click in the same task, so the camera has no time to
      //    move in between - once in the lower middle, once on the highest row that still looks
      //    at the floor (4 px steps), which is far from the bike.
      const clickInTask = async (row) => {
        await armStrikeLog(page);
        const where = await page.evaluate((row) => {
          const ground = window.__groundAt(640, row);
          const canvas = document.getElementById("stage");
          for (const type of ["pointerdown", "pointerup"]) {
            canvas.dispatchEvent(new PointerEvent(type, { clientX: 640, clientY: row, bubbles: true, pointerId: 1 }));
          }
          const ride = window.__app.ride;
          return { ground, fromBike: Math.hypot(ground[0] - ride.x, ground[2] - ride.z) };
        }, row);
        return { ...where, miss: miss(await readStrikeLog(page), where.ground) };
      };
      const exact = await clickInTask(600);
      let farRow = null;
      for (let y = 356; y >= 0; y -= 4) {
        if (!(await page.evaluate(([x, y]) => window.__groundAt(x, y), [640, y]))) break;
        farRow = y;
      }
      const far = await clickInTask(farRow);
      await page.evaluate(() => delete window.__groundAt);
      const shown = (value) => (Number.isFinite(value) ? `${value.toFixed(3)} m` : "没落雷");
      return {
        ok: nearMiss < 3 && exact.miss < 0.5 && far.miss < 0.5 && far.fromBike > 45,
        observed:
          `真实鼠标点击误差 ${shown(nearMiss)}（允许 < 3 m）；同步点击误差 ${shown(exact.miss)}；` +
          `地平线下方一行（y=${farRow}，离车 ${far.fromBike.toFixed(0)} m）点击误差 ${shown(far.miss)}`,
      };
    },
  },
  {
    title: "窗口失焦时清空按键",
    assumption: "按住 W 加速中窗口失焦：之后不再加速，转为减速",
    run: async (page) => {
      await page.keyboard.down("KeyW");
      const result = await page.evaluate(() => {
        const app = window.__app;
        app.setMode("control");
        app.ride.speed = 5;
        for (let i = 0; i < 30; i++) app.step(1 / 30);
        const whileHeld = app.ride.speed;
        window.dispatchEvent(new Event("blur"));
        for (let i = 0; i < 30; i++) app.step(1 / 30);
        const afterBlur = app.ride.speed;
        app.setMode("showcase");
        return {
          ok: whileHeld > 5.1 && afterBlur < whileHeld,
          observed: `按住 1 秒 ${whileHeld.toFixed(2)} m/s，失焦 1 秒后 ${afterBlur.toFixed(2)} m/s`,
        };
      });
      await page.keyboard.up("KeyW");
      return result;
    },
  },
  {
    title: "M 键静音切换",
    assumption: "按 M 静音，再按 M 恢复；连按 4 次后回到未静音",
    run: async (page) => {
      const states = [];
      for (let round = 0; round < 4; round++) {
        await page.keyboard.press("KeyM");
        states.push(await page.evaluate(() => document.getElementById("app").dataset.muted));
      }
      return { ok: states.join() === "true,false,true,false", observed: `四次之后依次 ${states.join(" → ")}` };
    },
  },
  {
    title: "空格劈皇冠",
    assumption: "展演模式按空格：落下一道跟着皇冠走的雷（不是落在地上的雷）",
    run: async (page) => {
      await armStrikeLog(page);
      await page.keyboard.press("Space");
      await page.waitForTimeout(120);
      const log = await readStrikeLog(page);
      const crown = log.some((entry) => entry.kind === "crown" && entry.follows);
      const kinds = log.map((entry) => entry.kind).join(",") || "无";
      return { ok: crown, observed: `触发类型 ${kinds}，其中跟着皇冠的 ${log.filter((entry) => entry.follows).length} 道` };
    },
  },
  {
    title: "屏幕按钮（触屏）",
    assumption: "点右上角「展演」按钮切到操控，再点切回；点 ⚡ 按钮劈皇冠",
    run: async (page) => {
      const mode = () => page.evaluate(() => document.getElementById("app").dataset.mode);
      const seen = [];
      await page.click("#mode");
      seen.push(await mode());
      await page.click("#mode");
      seen.push(await mode());
      await armStrikeLog(page);
      await page.click("#bolt");
      await page.waitForTimeout(120);
      const log = await readStrikeLog(page);
      const kinds = log.map((entry) => entry.kind).join(",") || "无";
      return {
        ok: seen.join() === "control,showcase" && log.some((entry) => entry.kind === "crown"),
        observed: `模式 ${seen.join(" → ")}，⚡ 触发类型 ${kinds}`,
      };
    },
  },
  {
    title: "逐帧接口可重复",
    assumption: "成片模式：先出 t=3.37 s 的帧，乱序出几帧后再出 t=3.37 s，两帧逐字节相同",
    run: async (page, context, base) => {
      const film = await context.newPage();
      try {
        await film.goto(`${base}?film=1`, { waitUntil: "load" });
        const identical = await film.evaluate(async () => {
          while (!window.__film?.ready) await new Promise((resolve) => setTimeout(resolve, 100));
          const first = window.__film.renderAt(3.37);
          window.__film.renderAt(9);
          window.__film.renderAt(0.5);
          return first === window.__film.renderAt(3.37);
        });
        return { ok: identical, observed: identical ? "两帧完全相同" : "两帧不同" };
      } finally {
        await film.close();
      }
    },
  },
  {
    title: "WebGL 不可用时明确报错",
    assumption: "浏览器给不出 WebGL 时：入场按钮禁用并显示「无法开场」，而不是黑屏",
    run: async (page, context, base) => {
      const broken = await context.newPage();
      try {
        await broken.addInitScript(() => {
          const original = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function (type, ...rest) {
            return type === "webgl2" || type === "webgl" ? null : original.call(this, type, ...rest);
          };
        });
        await broken.goto(`${base}?nowebgl=1`, { waitUntil: "load" });
        await broken.waitForFunction(() => document.getElementById("error").textContent, null, { timeout: 20000 });
        const state = await broken.evaluate(() => ({
          text: document.getElementById("error").textContent,
          disabled: document.getElementById("enter").disabled,
        }));
        return {
          ok: state.disabled && state.text.includes("无法开场"),
          observed: `按钮禁用：${state.disabled}，提示「${state.text}」`,
        };
      } finally {
        await broken.close();
      }
    },
  },
];

const errors = [];
const stop = await startServer();
let failed = 0;
try {
  const { browser, page, context, base } = await openPage({ errors });
  await page.waitForFunction(() => Boolean(window.__app), null, { timeout: 60000 });
  await page.click("#enter");
  await page.waitForTimeout(3200);
  for (const [index, item] of cases.entries()) {
    let result;
    try {
      result = await item.run(page, context, base);
    } catch (error) {
      result = { ok: false, observed: `脚本出错：${error.message}` };
    }
    failed += result.ok ? 0 : 1;
    console.log(`CASE ${index + 1} ${item.title}: ${result.ok ? "PASS" : "FAIL"}`);
    console.log(`  假设：${item.assumption}`);
    console.log(`  观测：${result.observed}`);
  }
  await browser.close();
} finally {
  stop();
}
for (const line of errors) console.log(line);
console.log(`\nCASES: ${cases.length - failed} PASS, ${failed} FAIL of ${cases.length}（${errors.length} 条控制台报错）`);
console.log("PASS 只表示程序符合上面的假设；哪条假设不合你的预期，请告诉我。");
process.exit(failed || errors.length ? 1 : 0);

// The chrome around the stage: curtain, playbill, mode chip, speedometer.

const GAUGE_LENGTH = 258; // path length of the gauge arc in the SVG

export function createUi() {
  const app = document.getElementById("app");
  const enter = document.getElementById("enter");
  const mode = document.getElementById("mode");
  const bolt = document.getElementById("bolt");
  const mute = document.getElementById("mute");
  const speed = document.getElementById("speed");
  const gauge = document.getElementById("gauge-fill");
  const error = document.getElementById("error");
  const handlers = { enter: [], mode: [], bolt: [], mute: [] };

  enter.addEventListener("click", () => {
    enter.blur(); // hand the keyboard back to the stage
    handlers.enter.forEach((fn) => fn());
  });
  mode.addEventListener("click", () => handlers.mode.forEach((fn) => fn()));
  bolt.addEventListener("click", () => handlers.bolt.forEach((fn) => fn()));
  mute.addEventListener("click", () => handlers.mute.forEach((fn) => fn()));

  return {
    on(name, fn) {
      handlers[name].push(fn);
    },
    ready() {
      app.dataset.state = "ready";
      enter.disabled = false;
      enter.textContent = "入场";
    },
    open() {
      app.dataset.state = "playing";
      setTimeout(() => {
        app.dataset.curtain = "gone"; // the drapes have finished sliding apart
      }, 1700);
    },
    setMode(name) {
      app.dataset.mode = name;
      mode.textContent = name === "showcase" ? "展演" : "操控";
    },
    setMuted(muted) {
      app.dataset.muted = String(muted);
      mute.setAttribute("aria-pressed", String(muted));
    },
    speed(kmh, topKmh) {
      speed.textContent = kmh.toFixed(0);
      gauge.style.strokeDashoffset = GAUGE_LENGTH * (1 - Math.min(1, kmh / topKmh));
    },
    fail(message) {
      app.dataset.state = "ready";
      enter.disabled = true;
      enter.textContent = "无法开场";
      error.textContent = message;
    },
  };
}

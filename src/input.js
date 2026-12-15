// Keyboard and pointer input. Steering left is positive, the same sign the ride model uses.

export function createInput() {
  const pressed = new Set();
  const listeners = { toggle: [], bolt: [], mute: [], floor: [] };

  const onKey = (event) => {
    const code = event.code;
    if (["Tab", "Space", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(code)) event.preventDefault();
    if (event.type === "keydown" && !event.repeat) { // never on key-up: a toggle would undo itself
      if (code === "Tab") listeners.toggle.forEach((fn) => fn());
      if (code === "Space") listeners.bolt.forEach((fn) => fn());
      if (code === "KeyM") listeners.mute.forEach((fn) => fn());
    }
    if (event.type === "keydown") pressed.add(code);
    else pressed.delete(code);
  };
  window.addEventListener("keydown", onKey);
  window.addEventListener("keyup", onKey);
  window.addEventListener("blur", () => pressed.clear());

  // a click (press and release without dragging) summons lightning where it landed
  let down = null;
  const onDown = (event) => {
    down = { x: event.clientX, y: event.clientY, at: performance.now() };
  };
  const onUp = (event) => {
    if (!down) return;
    const still = Math.hypot(event.clientX - down.x, event.clientY - down.y) < 6;
    const quick = performance.now() - down.at < 450;
    down = null;
    if (still && quick) listeners.floor.forEach((fn) => fn(event));
  };
  const stage = document.getElementById("stage");
  stage.addEventListener("pointerdown", onDown);
  stage.addEventListener("pointerup", onUp);

  return {
    /** @returns {{ throttle: number, steer: number }} each in -1..1 */
    read() {
      const has = (...codes) => codes.some((code) => pressed.has(code));
      return {
        throttle: (has("KeyW", "ArrowUp") ? 1 : 0) - (has("KeyS", "ArrowDown") ? 1 : 0),
        steer: (has("KeyA", "ArrowLeft") ? 1 : 0) - (has("KeyD", "ArrowRight") ? 1 : 0),
      };
    },
    on(name, fn) {
      listeners[name].push(fn);
    },
  };
}

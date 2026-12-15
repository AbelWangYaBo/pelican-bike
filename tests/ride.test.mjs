import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  G,
  autopilot,
  createRide,
  createRideParams,
  filmLapSeconds,
  filmPose,
  leanFor,
  stepKinematics,
  stepRide,
} from "../src/ride.js";

// Same derivation as blender/pelib/params.py: 2.4 wheel turns/s on 0.34 m wheels, one ring lap = 3 ride loops.
const nominalSpeed = 2.4 * 2 * Math.PI * 0.34;
const ringRadius = (3 * nominalSpeed * 2.5) / (2 * Math.PI);
const params = createRideParams({
  wheelbase: 1.1,
  nominal_speed: nominalSpeed,
  ring_radius: ringRadius,
  loop_seconds: 2.5,
});

test("the metadata the asset build writes is enough to build ride params (no undefined, no NaN)", () => {
  // public/models/pelican-bike.json comes from `pnpm asset`; it is the contract between the two sides.
  const meta = JSON.parse(readFileSync(new URL("../public/models/pelican-bike.json", import.meta.url), "utf8"));
  const fromFile = createRideParams(meta);
  for (const [key, value] of Object.entries(fromFile)) assert.ok(Number.isFinite(value), `${key} is ${value}`);
  const ride = createRide(fromFile);
  for (let i = 0; i < 600; i++) stepRide(ride, autopilot(ride, fromFile), 1 / 60, fromFile);
  assert.ok(Number.isFinite(ride.speed) && ride.speed > 4, `speed ${ride.speed}`);
  assert.ok(Number.isFinite(filmPose(7.3, fromFile).x));
});

function run(state, seconds, input, dt = 1 / 120) {
  for (let t = 0; t < seconds - 1e-9; t += dt) {
    stepRide(state, typeof input === "function" ? input(state) : input, dt, params);
  }
  return state;
}

test("full throttle accelerates to the top speed, never past it, in a straight line", () => {
  const state = run(createRide(params), 30, { throttle: 1, steer: 0 });
  assert.ok(Math.abs(state.speed - params.maxSpeed) < 0.05, `speed ${state.speed}`);
  assert.equal(state.heading, 0);
  assert.ok(Math.abs(state.x) < 1e-9);
  assert.ok(state.z > 100, "covered ground");
});

test("braking brings the bike to a standstill and never reverses", () => {
  const state = run(createRide(params, { speed: 8 }), 6, { throttle: -1, steer: 0 });
  assert.equal(state.speed, 0);
  assert.equal(state.lean, 0);
});

test("a held steering angle traces a circle of radius wheelbase / tan(steer)", () => {
  const steer = 0.2;
  const radius = params.wheelbase / Math.tan(steer);
  const state = createRide(params, { speed: 5 });
  const yawRate = (5 * Math.tan(steer)) / params.wheelbase;
  const dt = 1 / 480;
  let worst = 0;
  for (let t = 0; t < (2 * Math.PI) / yawRate; t += dt) {
    stepKinematics(state, steer, dt, params.wheelbase);
    worst = Math.max(worst, Math.abs(Math.hypot(state.x - radius, state.z) - radius));
  }
  assert.ok(worst < 0.01, `left the circle by ${worst}`);
  assert.ok(Math.abs(state.heading - 2 * Math.PI) < 0.01, `heading ${state.heading}`);
});

test("steering left is positive: heading grows and the bike leans left", () => {
  const state = run(createRide(params, { speed: params.nominalSpeed }), 1, { throttle: 0.4, steer: 1 });
  assert.ok(state.heading > 0.1, `heading ${state.heading}`);
  assert.ok(state.lean > 0.05, `lean ${state.lean}`);
});

test("lean is atan(v * yawRate / g), scaled, and capped", () => {
  const steep = leanFor(11, 2.0, params);
  assert.equal(steep, params.leanMax);
  assert.ok(Math.abs(leanFor(5, 0.5, params) - Math.atan((5 * 0.5) / G) * params.leanScale) < 1e-12);
  assert.equal(leanFor(0, 0.5, params), 0);
});

test("the autopilot rides onto the ring from the middle of the stage and stays on it", () => {
  const state = createRide(params, { speed: params.nominalSpeed });
  run(state, 45, () => autopilot(state, params));
  const error = Math.abs(Math.hypot(state.x, state.z) - params.ringRadius);
  assert.ok(error < 0.03, `ring error ${error}`);
  assert.ok(Math.abs(state.speed - params.nominalSpeed) < 0.15, `speed ${state.speed}`);
  assert.ok(state.yawRate > 0, "counter-clockwise, the same way as the film path");
});

test("the autopilot recovers the ring after being shoved off it, riding the wrong way", () => {
  const state = createRide(params, { x: params.ringRadius + 4, z: 3, heading: -2.2, speed: params.nominalSpeed });
  run(state, 45, () => autopilot(state, params));
  const error = Math.abs(Math.hypot(state.x, state.z) - params.ringRadius);
  assert.ok(error < 0.03, `ring error ${error}`);
});

test("the film path circles the ring counter-clockwise at the nominal speed", () => {
  const start = filmPose(0, params);
  assert.ok(Math.abs(start.x) < 1e-12 && Math.abs(start.z - params.ringRadius) < 1e-12);
  assert.ok(Math.abs(start.heading - Math.PI / 2) < 1e-12);
  const quarter = filmPose(filmLapSeconds(params) / 4, params);
  assert.ok(Math.abs(quarter.x - params.ringRadius) < 1e-9 && Math.abs(quarter.z) < 1e-9);
  assert.equal(quarter.speed, params.nominalSpeed);
  const dt = 1 / 30;
  const a = filmPose(3.2, params);
  const b = filmPose(3.2 + dt, params);
  const step = Math.hypot(b.x - a.x, b.z - a.z);
  assert.ok(Math.abs(step - params.nominalSpeed * dt) < 1e-4, `moved ${step} in one frame`);
});

test("one lap is an exact whole number of ride loops and the path closes on itself", () => {
  const lap = filmLapSeconds(params);
  assert.ok(Math.abs(lap / params.loopSeconds - Math.round(lap / params.loopSeconds)) < 1e-6, `lap ${lap}`);
  const p0 = filmPose(0, params);
  const p1 = filmPose(lap, params);
  for (const key of ["x", "z", "lean", "steer"]) assert.ok(Math.abs(p0[key] - p1[key]) < 1e-9, key);
  assert.ok(Math.abs((p1.heading - p0.heading) - 2 * Math.PI) < 1e-9);
});

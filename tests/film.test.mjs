import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { createRideParams, filmLapSeconds, filmPose } from "../src/ride.js";
import { cameraPose, frameTime, shotAt, strikeTarget, thunderFor } from "../src/film.js";

const schedule = JSON.parse(readFileSync(new URL("../public/film.json", import.meta.url), "utf8"));
// Same derivation as blender/pelib/params.py.
const nominalSpeed = 2.4 * 2 * Math.PI * 0.34;
const ringRadius = (3 * nominalSpeed * 2.5) / (2 * Math.PI);
const params = createRideParams({
  wheelbase: 1.1,
  nominal_speed: nominalSpeed,
  ring_radius: ringRadius,
  loop_seconds: 2.5,
});
const pose = (t) => filmPose(t, params);

test("the shots tile the whole film without gaps or overlaps", () => {
  const { shots, duration } = schedule;
  assert.equal(shots[0].start, 0);
  assert.equal(shots.at(-1).end, duration);
  shots.slice(1).forEach((shot, i) => assert.equal(shot.start, shots[i].end));
  for (let t = 0; t < duration; t += 1 / 30) {
    const shot = shotAt(schedule, t);
    assert.ok(shot.start <= t && t < shot.end, `t=${t.toFixed(3)} -> ${shot?.name}`);
  }
  assert.equal(shotAt(schedule, duration).name, shots.at(-1).name);
  assert.ok(Math.abs(filmLapSeconds(params) * 2 - duration) < 1e-9, "the film is exactly two laps");
});

test("a frame's time is frame / fps exactly, so a shot changes on the frame of the cut", () => {
  schedule.shots.forEach((shot, i) => {
    const first = Math.round(shot.start * schedule.fps);          // frame index of the shot's first frame
    assert.equal(shotAt(schedule, frameTime(first, schedule.fps)).name, shot.name, `${shot.name} starts on frame ${first}`);
    if (i > 0) assert.equal(shotAt(schedule, frameTime(first - 1, schedule.fps)).name, schedule.shots[i - 1].name);
  });
  // What went wrong before: adding up 1/30 two hundred times lands just under the cut, and the
  // three.js capture kept the previous shot for one more frame than the Blender render.
  let summed = 0;
  for (let i = 0; i < 225; i++) summed += 1 / schedule.fps;
  assert.ok(summed < 7.5, "the naive sum drifts below the cut");
  assert.equal(shotAt(schedule, summed).name, "chase");
  assert.equal(frameTime(225, schedule.fps), 7.5);
});

test("the film loops: the pullback ends on the opening camera pose", () => {
  const end = cameraPose(schedule, schedule.shots.at(-1), schedule.duration, pose(schedule.duration));
  const start = cameraPose(schedule, schedule.shots[0], 0, pose(0));
  end.position.forEach((v, i) => assert.ok(Math.abs(v - start.position[i]) < 1e-6, `position ${i}`));
  end.target.forEach((v, i) => assert.ok(Math.abs(v - start.target[i]) < 1e-6, `target ${i}`));
  assert.ok(Math.abs(end.fov - start.fov) < 1e-9, "fov");
});

test("the camera never dips below the floor and keeps the rider framed", () => {
  for (let t = 0; t <= schedule.duration; t += 0.1) {
    const here = pose(t);
    const cam = cameraPose(schedule, shotAt(schedule, t), t, here);
    assert.ok(cam.position[1] >= 0.3, `t=${t.toFixed(1)}: camera at y=${cam.position[1].toFixed(2)}`);
    const off = Math.hypot(cam.target[0] - here.x, cam.target[1] - 1.0, cam.target[2] - here.z);
    assert.ok(off < 1.0, `t=${t.toFixed(1)}: looks ${off.toFixed(2)} m away from the rider`);
    assert.ok(cam.fov >= 25 && cam.fov <= 70, "sane lens");
  }
});

test("ground strikes land on the floor beside the rider's line, inside or just outside the ring", () => {
  for (const strike of schedule.strikes.filter((s) => s.kind === "ground")) {
    const [x, y, z] = strikeTarget(strike, pose(strike.t), ringRadius);
    assert.equal(y, 0);
    const off = Math.abs(Math.hypot(x, z) - ringRadius);
    assert.ok(off >= 1.2 && off <= 4.5, `t=${strike.t}: ${off.toFixed(2)} m from the rider's line`);
  }
});

test("ring strikes land exactly on the stage ring, crown strikes ride with the rider", () => {
  for (const strike of schedule.strikes) {
    if (strike.kind === "ring") {
      const [x, y, z] = strikeTarget(strike, pose(strike.t), ringRadius);
      assert.ok(Math.abs(Math.hypot(x, z) - ringRadius) < 1e-9);
      assert.equal(y, 0);
    } else if (strike.kind === "crown") {
      assert.equal(strikeTarget(strike, pose(strike.t), ringRadius), null);
    }
  }
});

test("camera and strike targets match the Blender-side film math", () => {
  const ref = JSON.parse(readFileSync(new URL("./fixtures/film.json", import.meta.url), "utf8"));
  const near = (a, b, label) =>
    a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < 1e-9, `${label}[${i}]: ${v} vs ${b[i]}`));
  assert.equal(ref.samples.length, Math.round(schedule.duration * 4) + 1);
  for (const sample of ref.samples) {
    const here = pose(sample.t);
    const shot = shotAt(schedule, sample.t);
    assert.equal(sample.shot, shot.name, `shot at t=${sample.t}`);
    const cam = cameraPose(schedule, shot, sample.t, here);
    near(cam.position, sample.position, `camera at t=${sample.t}`);
    near(cam.target, sample.target, `target at t=${sample.t}`);
    assert.ok(Math.abs(cam.fov - sample.fov) < 1e-9);
  }
  schedule.strikes.forEach((strike, i) => {
    const target = strikeTarget(strike, pose(strike.t), ringRadius);
    if (target) near(target, ref.targets[i], `strike at t=${strike.t}`);
    else assert.equal(ref.targets[i], null, `crown strike at t=${strike.t} rides with the rider`);
  });
});

test("thunder follows the flash: later and softer the farther away the strike is", () => {
  const strike = schedule.strikes[0];
  const [x, , z] = strikeTarget(strike, pose(strike.t), ringRadius);
  const near = thunderFor(strike, [x, 0, z], [x, 1.8, z + 2]);
  const far = thunderFor(strike, [x, 0, z], [x, 6, z + 30]);
  assert.ok(near.delay >= 0.1 && near.delay < 0.2, `near delay ${near.delay}`);
  assert.ok(far.delay > near.delay);
  assert.ok(far.gain < near.gain && far.gain >= 0.35);
  assert.equal(near.variant, strike.seed % 4);
});

// Electric trails: the crackling streak each wheel leaves behind on the floor.
// World-space samples of the wheel's contact point, re-jagged a few times a second.

import * as THREE from "three";
import { TubePool, tubeMaterial } from "./tubes.js";

const LAYERS = [
  { radius: 0.024, color: [1.0, 1.0, 1.0], power: 0.8 },
  { radius: 0.085, color: [0.65, 0.82, 1.0], power: 1.6 },
  { radius: 0.2, color: [0.38, 0.52, 1.0], power: 3.0 },
];
const MAX_AGE = 0.85; // seconds a sample stays in the trail
const MAX_SAMPLES = 40;
const SPACING = 0.14; // metres between samples

function jitter(seed) {
  const s = Math.sin(seed * 12.9898) * 43758.5453;
  return (s - Math.floor(s)) * 2 - 1;
}

function smoothstep(lo, hi, value) {
  const k = Math.min(1, Math.max(0, (value - lo) / (hi - lo)));
  return k * k * (3 - 2 * k);
}

export class Trails {
  constructor(scene, { count = 2 } = {}) {
    this.group = new THREE.Group();
    scene.add(this.group);
    this.layers = LAYERS.map((layer) => {
      const pool = new TubePool({ maxVertices: MAX_SAMPLES * 6, sides: 6, material: tubeMaterial(layer) });
      this.group.add(pool.mesh);
      return { pool, radius: layer.radius };
    });
    this.histories = Array.from({ length: count }, () => []);
    this.now = 0;
  }

  /** @param index which wheel, @param point contact point in world space */
  push(index, point) {
    const history = this.histories[index];
    const last = history[history.length - 1];
    if (!last || Math.hypot(point.x - last.x, point.z - last.z) >= SPACING) {
      history.push({ x: point.x, y: 0.04, z: point.z, t: this.now });
      if (history.length > MAX_SAMPLES) history.shift();
    } else if (last) {
      last.t = this.now; // standing still: keep the trail from decaying under the wheel
    }
  }

  update(dt, now, speed) {
    this.now = now;
    const strength = smoothstep(1.5, 7.5, speed);
    const crackle = Math.floor(now / 0.05);
    this.histories.forEach((history, wheel) => {
      while (history.length && now - history[0].t > MAX_AGE) history.shift();
      const count = history.length;
      if (count < 2) return;
      const points = [];
      const ages = [];
      for (let k = 0; k < count; k++) {
        const sample = history[k];
        const age = Math.min(1, (now - sample.t) / MAX_AGE);
        const prev = history[Math.max(k - 1, 0)];
        const next = history[Math.min(k + 1, count - 1)];
        const dx = next.x - prev.x;
        const dz = next.z - prev.z;
        const length = Math.hypot(dx, dz) || 1;
        // sideways = horizontal normal of the trail, along the floor
        const sideX = dz / length;
        const sideZ = -dx / length;
        const amp = (0.02 + 0.14 * age) * (0.4 + 0.6 * strength);
        const s1 = jitter(k * 17.31 + crackle * 1.37 + wheel * 101);
        const s2 = jitter(k * 5.77 + crackle * 2.11 + wheel * 53);
        points.push([sample.x + sideX * s1 * amp, sample.y + s2 * amp * 0.5, sample.z + sideZ * s1 * amp]);
        ages.push(age);
      }
      this.layers.forEach((layer) => {
        layer.pool.set([{
          points,
          radius: (t) => layer.radius * (0.6 + 0.8 * ages[Math.min(count - 1, Math.floor(t * count))]),
          weight: (t) => strength * Math.pow(1 - ages[Math.min(count - 1, Math.floor(t * count))], 1.4),
        }]);
      });
    });
  }

  reset() {
    for (const history of this.histories) history.length = 0;
    for (const layer of this.layers) layer.pool.set([]);
  }
}

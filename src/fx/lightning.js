// Lightning: cloud-to-ground strikes, the arcs crawling over the bike, and the flash that goes
// with them. A strike is "re-struck" about every 0.1 s (a new shape from the same seed family),
// which is what real lightning does and keeps a strike on the moving crown anchored to it.

import * as THREE from "three";
import { makeBolt, mulberry32 } from "./boltgen.js";
import { TubePool, tubeMaterial } from "./tubes.js";

const STRIKE_LAYERS = [
  { radius: 0.03, color: [1.0, 1.0, 1.0], power: 0.7 },
  { radius: 0.08, color: [0.7, 0.83, 1.0], power: 1.5 },
  { radius: 0.19, color: [0.4, 0.55, 1.0], power: 2.8 },
];
const LIGHT_CD = 1500;         // the flash of a strike, as seen from 9 m or more
const LIGHT_NEAR = 0.012;      // fraction of that right next to the camera: lights a face, does not white it out
const ARC_LAYERS = [
  { radius: 0.011, color: [1.0, 1.0, 1.0], power: 0.7 },
  { radius: 0.046, color: [0.6, 0.8, 1.0], power: 1.8 },
  { radius: 0.11, color: [0.35, 0.5, 1.0], power: 3.0 },
];
const RESTRIKE = 0.11; // seconds between re-strikes
const RESTRIKES = 4;
const ARC_SLOTS = 12;
const ARC_EVERY = 0.08;

function pools(layers, ringsPerLine, maxLines) {
  return layers.map((layer) => {
    const material = tubeMaterial(layer);
    const pool = new TubePool({ maxVertices: ringsPerLine * 6 * maxLines, sides: 6, material });
    return { material, pool, radius: layer.radius };
  });
}

export class Lightning {
  constructor(scene, { cloudHeight = 13 } = {}) {
    this.cloudHeight = cloudHeight;
    this.strikeGroup = new THREE.Group();
    scene.add(this.strikeGroup);
    this.strikeLayers = pools(STRIKE_LAYERS, 116, 8).map((layer) => (this.strikeGroup.add(layer.pool.mesh), layer));
    this.arcGroup = new THREE.Group(); // the app parents this to the rider
    this.arcLayers = pools(ARC_LAYERS, 40, ARC_SLOTS).map((layer) => (this.arcGroup.add(layer.pool.mesh), layer));

    this.light = new THREE.PointLight(0xcfe0ff, 0, 90, 2);
    scene.add(this.light);
    this.lightAt = new THREE.Vector3();

    const ring = new THREE.RingGeometry(0.9, 1, 80);
    this.waves = Array.from({ length: 4 }, () => {
      const mesh = new THREE.Mesh(ring, new THREE.MeshBasicMaterial({
        color: 0x9fc8ff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
        depthWrite: false, side: THREE.DoubleSide,
      }));
      mesh.rotation.x = -Math.PI / 2;
      mesh.visible = false;
      scene.add(mesh);
      return { mesh, age: 1 };
    });

    this.strikes = [];
    this.arcs = new Array(ARC_SLOTS).fill(null);
    this.arcTimer = 0;
    this.flash = 0;
    this.charge = 0.35;
    this.onImpact = null;
  }

  /**
   * @param {{ seed: number, target?: THREE.Vector3, follow?: THREE.Object3D, weight?: number, kind: string }} options
   *        `target` is a fixed point on the floor; `follow` is an object the bolt chases.
   */
  strike({ seed, target, follow, weight = 1, kind }) {
    this.strikes.push({ seed, target: target?.clone() ?? null, follow, weight, kind, age: 0, since: RESTRIKE, count: 0, bolt: [] });
  }

  /** Ring of light spreading from where a bolt meets the floor. */
  shockwave(point) {
    const wave = this.waves.find((candidate) => candidate.age >= 1) ?? this.waves[0];
    wave.age = 0;
    wave.mesh.position.set(point.x, 0.03, point.z);
    wave.mesh.visible = true;
  }

  /**
   * @param dt seconds, @param time stage time, @param rng seeded random source (so film capture
   *        is repeatable), @param viewer camera position: the flash light is softened when close
   */
  update(dt, time, rng, viewer) {
    for (const strike of this.strikes) {
      strike.age += dt;
      strike.since += dt;
    }
    this.strikes = this.strikes.filter((strike) => strike.age < RESTRIKE * (RESTRIKES + 0.5));

    const lines = [[], [], []];
    let brightest = 0;
    for (const strike of this.strikes) {
      if (strike.since >= RESTRIKE && strike.count < RESTRIKES) {
        strike.since = 0;
        strike.count += 1;
        const rand = mulberry32(strike.seed + strike.count * 7919);
        const end = strike.follow ? strike.follow.getWorldPosition(new THREE.Vector3()) : strike.target;
        strike.bolt = makeBolt(rand, [end.x, end.y, end.z],
          [end.x + (rand() - 0.5) * 5, this.cloudHeight, end.z + (rand() - 0.5) * 5],
          { roughness: 0.19, levels: 6, branches: 3 });
        strike.end = end;
        if (strike.count === 1) this.onImpact?.(end.clone(), strike);
      }
      const phase = strike.since / RESTRIKE;
      const pulse = phase < 1 ? Math.pow(1 - phase, 0.45) : 0;
      // the first stroke is the flash; each re-strike is dimmer, so the scene stays readable
      const decay = Math.pow(0.5, strike.count - 1);
      const level = pulse * (0.8 + 0.2 * Math.sin(strike.count * 37 + time * 190)) * strike.weight * decay;
      strike.bolt.forEach((points, k) => {
        const main = k === 0;
        const weight = level * (main ? 1 : 0.5);
        this.strikeLayers.forEach((layer, i) => {
          lines[i].push({
            points,
            radius: (t) => layer.radius * (main ? 0.8 + 0.5 * t : 1 - 0.7 * t),
            weight,
          });
        });
      });
      if (level > brightest && strike.bolt[0]) {
        brightest = level;
        const low = strike.bolt[0][Math.floor(strike.bolt[0].length * 0.3)];
        this.lightAt.set(low[0], low[1], low[2]);
      }
    }
    this.strikeLayers.forEach((layer, i) => layer.pool.set(lines[i]));
    const reach = viewer ? Math.max(LIGHT_NEAR, Math.min(1, this.lightAt.distanceTo(viewer) / 9)) : 1;
    this.light.intensity = LIGHT_CD * brightest * reach;
    this.light.position.copy(this.lightAt);
    this.flash = Math.max(brightest, this.flash * Math.exp(-dt * 13));

    for (const wave of this.waves) {
      if (wave.age >= 1) continue;
      wave.age = Math.min(1, wave.age + dt / 0.7);
      const spread = 1 - Math.pow(1 - wave.age, 3);
      wave.mesh.scale.setScalar(0.5 + 9 * spread);
      wave.mesh.material.opacity = (1 - wave.age) ** 2 * 0.85;
      wave.mesh.visible = wave.age < 1;
    }
  }

  /**
   * Short arcs jumping between `anchors` (objects on the bike). Drawn in `arcGroup`'s space,
   * so the app must parent that group to the rider before calling this.
   */
  updateArcs(dt, time, rng, anchors, charge) {
    this.charge = charge;
    this.arcTimer -= dt;
    if (this.arcTimer <= 0 && anchors.length > 1) {
      this.arcTimer = ARC_EVERY;
      const local = anchors.map((anchor) => {
        anchor.updateWorldMatrix(true, false);
        return this.arcGroup.worldToLocal(anchor.getWorldPosition(new THREE.Vector3())).toArray();
      });
      for (let slot = 0; slot < ARC_SLOTS; slot++) {
        if (rng() > 0.25 + 0.75 * charge) {
          this.arcs[slot] = null;
          continue;
        }
        const a = Math.floor(rng() * local.length);
        let b = Math.floor(rng() * (local.length - 1));
        if (b >= a) b += 1;
        this.arcs[slot] = {
          bolt: makeBolt(rng, local[a], local[b], { roughness: 0.34, levels: 4, branches: 1, branchRatio: 0.3 }),
          phase: rng() * 6.28,
        };
      }
    }
    const lines = [[], [], []];
    this.arcs.forEach((arc, slot) => {
      if (!arc) return;
      const flicker = charge * (0.55 + 0.45 * Math.sin(time * 120 + slot * 2.1 + arc.phase));
      arc.bolt.forEach((points, k) => {
        const main = k === 0;
        const weight = flicker * (main ? 1 : 0.45);
        this.arcLayers.forEach((layer, i) => {
          lines[i].push({ points, radius: (t) => layer.radius * (main ? 1 : 1 - 0.6 * t), weight });
        });
      });
    });
    this.arcLayers.forEach((layer, i) => layer.pool.set(lines[i]));
  }

  /** Back to film time 0: everything that carries over between frames starts over. */
  reset() {
    this.strikes = [];
    this.arcs.fill(null);
    this.arcTimer = 0; // so the first frame after a reset draws its arcs, exactly like a fresh load
    this.flash = 0;
    this.light.intensity = 0;
    for (const wave of this.waves) {
      wave.age = 1;
      wave.mesh.visible = false;
    }
  }
}

// Gold sparks: one fixed pool of CPU-simulated particles drawn as a single THREE.Points.
// Fed continuously by the wheels (the faster, the more) and in bursts where lightning lands.

import * as THREE from "three";

export class Sparks {
  constructor(scene, { count = 3000 } = {}) {
    this.count = count;
    this.cursor = 0;
    this.pos = new Float32Array(count * 3);
    this.vel = new Float32Array(count * 3);
    this.age = new Float32Array(count).fill(1);
    this.life = new Float32Array(count).fill(1);
    this.alpha = new Float32Array(count);
    this.size = new Float32Array(count);
    this.tint = new Float32Array(count);

    const dynamic = (array, size) => new THREE.BufferAttribute(array, size).setUsage(THREE.DynamicDrawUsage);
    this.geometry = new THREE.BufferGeometry();
    this.geometry.setAttribute("position", dynamic(this.pos, 3));
    this.geometry.setAttribute("aAlpha", dynamic(this.alpha, 1));
    this.geometry.setAttribute("aSize", dynamic(this.size, 1));
    this.geometry.setAttribute("aTint", dynamic(this.tint, 1));
    this.material = new THREE.ShaderMaterial({
      uniforms: {
        uScale: { value: 800 }, // pixels per metre at one metre from the camera
        uCool: { value: new THREE.Vector3(1.0, 0.52, 0.12) },
        uHot: { value: new THREE.Vector3(1.0, 0.94, 0.74) },
      },
      vertexShader: /* glsl */ `
        attribute float aAlpha;
        attribute float aSize;
        attribute float aTint;
        uniform float uScale;
        varying float vAlpha;
        varying float vTint;
        void main() {
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          gl_Position = projectionMatrix * mv;
          gl_PointSize = aSize * uScale / max(-mv.z, 0.2);
          vAlpha = aAlpha;
          vTint = aTint;
        }
      `,
      fragmentShader: /* glsl */ `
        uniform vec3 uCool;
        uniform vec3 uHot;
        varying float vAlpha;
        varying float vTint;
        void main() {
          float d = length(gl_PointCoord - 0.5) * 2.0;
          float a = exp(-d * d * 5.0) * vAlpha;
          gl_FragColor = vec4(mix(uCool, uHot, vTint) * a * 1.6, a);
        }
      `,
      blending: THREE.CustomBlending,
      blendSrc: THREE.OneFactor,
      blendDst: THREE.OneFactor,
      blendEquation: THREE.AddEquation,
      depthWrite: false,
      transparent: true,
    });
    this.points = new THREE.Points(this.geometry, this.material);
    this.points.frustumCulled = false;
    scene.add(this.points);
  }

  /** Keep point sizes in metres: call on resize and whenever the field of view changes. */
  frame(heightPx, fovDeg) {
    this.material.uniforms.uScale.value = heightPx / (2 * Math.tan((fovDeg * Math.PI) / 360));
  }

  emit(x, y, z, vx, vy, vz, life, size, tint) {
    const i = this.cursor;
    this.cursor = (this.cursor + 1) % this.count;
    const at = i * 3;
    this.pos[at] = x;
    this.pos[at + 1] = y;
    this.pos[at + 2] = z;
    this.vel[at] = vx;
    this.vel[at + 1] = vy;
    this.vel[at + 2] = vz;
    this.age[i] = 0;
    this.life[i] = life;
    this.size[i] = size;
    this.tint[i] = tint;
  }

  /** Fountain of sparks where lightning hits the floor. */
  burst(point, rng, { count = 420, speed = 9 } = {}) {
    for (let i = 0; i < count; i++) {
      const azimuth = rng() * Math.PI * 2;
      const up = 0.3 + 0.7 * rng();
      const across = Math.sqrt(1 - up * up);
      const v = speed * (0.3 + 0.7 * rng());
      this.emit(point.x, point.y + 0.05, point.z, Math.cos(azimuth) * across * v, up * v, Math.sin(azimuth) * across * v,
        0.8 + 1.0 * rng(), 0.035 + 0.06 * rng(), rng());
    }
  }

  /**
   * Sparks ground off a wheel: thrown backwards and up. Emits about `amount` particles and
   * returns how many, so a fractional budget can be carried over between frames.
   */
  stream(point, back, rng, amount) {
    let left = amount;
    let emitted = 0;
    while (left > 0) {
      if (left >= 1 || rng() < left) {
        const v = 1.2 + 2.6 * rng();
        this.emit(point.x, point.y + 0.03, point.z,
          back.x * v + (rng() - 0.5) * 2.4, 0.5 + 2.4 * rng(), back.z * v + (rng() - 0.5) * 2.4,
          0.45 + 0.6 * rng(), 0.025 + 0.04 * rng(), rng());
        emitted += 1;
      }
      left -= 1;
    }
    return emitted;
  }

  update(dt) {
    const { pos, vel, age, life, alpha, count } = this;
    const drag = Math.max(0, 1 - 1.4 * dt);
    for (let i = 0; i < count; i++) {
      if (age[i] >= life[i]) {
        alpha[i] = 0;
        continue;
      }
      age[i] += dt;
      const k = age[i] / life[i];
      alpha[i] = k >= 1 ? 0 : Math.pow(1 - k, 1.4);
      const at = i * 3;
      vel[at + 1] -= 9.81 * dt;
      vel[at] *= drag;
      vel[at + 1] *= drag;
      vel[at + 2] *= drag;
      pos[at] += vel[at] * dt;
      pos[at + 1] += vel[at + 1] * dt;
      pos[at + 2] += vel[at + 2] * dt;
      if (pos[at + 1] < 0.02) {          // bounce on the marble
        pos[at + 1] = 0.02;
        vel[at + 1] *= -0.35;
        vel[at] *= 0.6;
        vel[at + 2] *= 0.6;
      }
    }
    this.geometry.attributes.position.needsUpdate = true;
    this.geometry.attributes.aAlpha.needsUpdate = true;
  }

  reset() {
    this.age.fill(1);
    this.alpha.fill(0);
  }
}

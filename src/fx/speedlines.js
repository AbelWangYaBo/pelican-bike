// Speed lines: streaks in the air that rush past the rider once the bike is going fast.
// The lines live in a box that travels with the rider; a vertex shader scrolls them against
// the direction of travel and wraps them around, so the CPU only moves the box.

import * as THREE from "three";
import { mulberry32 } from "./boltgen.js";

const BOX = new THREE.Vector3(34, 9, 34);

export class SpeedLines {
  constructor(scene, { count = 220 } = {}) {
    const base = new Float32Array(count * 2 * 3);
    const end = new Float32Array(count * 2);
    const rand = mulberry32(4242);
    for (let i = 0; i < count; i++) {
      const x = (rand() - 0.5) * BOX.x;
      const y = 0.25 + rand() * (BOX.y - 0.5);
      const z = (rand() - 0.5) * BOX.z;
      for (let vertex = 0; vertex < 2; vertex++) {
        base.set([x, y, z], (i * 2 + vertex) * 3);
      }
      end[i * 2 + 1] = 1;
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(base, 3));
    geometry.setAttribute("aEnd", new THREE.BufferAttribute(end, 1));
    this.uniforms = {
      uShift: { value: new THREE.Vector3() },
      uDir: { value: new THREE.Vector3(0, 0, 1) },
      uBox: { value: BOX.clone() },
      uLength: { value: 1 },
      uAlpha: { value: 0 },
    };
    this.material = new THREE.ShaderMaterial({
      uniforms: this.uniforms,
      vertexShader: /* glsl */ `
        attribute float aEnd;
        uniform vec3 uShift;
        uniform vec3 uDir;
        uniform vec3 uBox;
        uniform float uLength;
        varying float vTail;
        void main() {
          vec3 p = mod(position - uShift + uBox * 0.5, uBox) - uBox * 0.5;
          p += uDir * uLength * aEnd;
          vTail = 1.0 - aEnd;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        uniform float uAlpha;
        varying float vTail;
        void main() {
          float a = uAlpha * vTail;
          gl_FragColor = vec4(vec3(0.72, 0.78, 1.0) * a, a);
        }
      `,
      blending: THREE.CustomBlending,
      blendSrc: THREE.OneFactor,
      blendDst: THREE.OneFactor,
      blendEquation: THREE.AddEquation,
      depthWrite: false,
      transparent: true,
    });
    this.lines = new THREE.LineSegments(geometry, this.material);
    this.lines.frustumCulled = false;
    scene.add(this.lines);
    this.shift = new THREE.Vector3();
    this.strength = 0;
  }

  /** @param position rider position, @param velocity metres per second, @param top maximum speed */
  update(dt, position, velocity, top) {
    this.lines.position.set(position.x, 0, position.z);
    const speed = Math.hypot(velocity.x, velocity.z);
    this.shift.addScaledVector(velocity, dt * 1.7);
    if (speed > 0.05) this.uniforms.uDir.value.set(velocity.x / speed, 0, velocity.z / speed);
    this.uniforms.uShift.value.copy(this.shift);
    const target = Math.min(1, Math.max(0, (speed - 3) / (top - 3)));
    this.strength += (target - this.strength) * Math.min(1, dt * 4);
    this.uniforms.uAlpha.value = this.strength * 0.5;
    this.uniforms.uLength.value = 0.5 + 2.4 * this.strength;
  }

  reset() {
    this.strength = 0;
    this.uniforms.uAlpha.value = 0;
    this.shift.set(0, 0, 0); // how far the lines have scrolled is part of the film's state
    this.uniforms.uShift.value.copy(this.shift);
  }
}

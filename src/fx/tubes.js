// Glow tubes: what lightning, electric arcs and wheel trails are made of.
//
// A TubePool owns one preallocated BufferGeometry and is rebuilt in place every frame from a
// list of polylines (miter frames, the same construction as blender/pelib/geo.py). The shader
// is brightest through the middle of the tube and fades to nothing at its silhouette, so a
// plain tube reads as a volume of light once bloom is added.

import * as THREE from "three";

const UP = [0, 1, 0];
const ALT = [1, 0, 0];

function sub(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function add(a, b) {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
}

function scale(a, s) {
  return [a[0] * s, a[1] * s, a[2] * s];
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}

function unit(a) {
  const length = Math.sqrt(dot(a, a)) || 1;
  return [a[0] / length, a[1] / length, a[2] / length];
}

/** Additive glow shader. `power` is how sharply brightness falls from the core to the edge. */
export function tubeMaterial({ color, power }) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Vector3(...color) },
      uPower: { value: power },
      uIntensity: { value: 1 },
    },
    vertexShader: /* glsl */ `
      attribute float weight;
      varying vec3 vNormal;
      varying vec3 vView;
      varying float vWeight;
      void main() {
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalMatrix * normal;
        vView = -mv.xyz;
        vWeight = weight;
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform vec3 uColor;
      uniform float uPower;
      uniform float uIntensity;
      varying vec3 vNormal;
      varying vec3 vView;
      varying float vWeight;
      void main() {
        float facing = abs(dot(normalize(vNormal), normalize(vView)));
        float a = pow(facing, uPower) * vWeight * uIntensity;
        gl_FragColor = vec4(uColor * a, a);
      }
    `,
    // premultiplied additive: the colour already carries its own alpha
    blending: THREE.CustomBlending,
    blendSrc: THREE.OneFactor,
    blendDst: THREE.OneFactor,
    blendEquation: THREE.AddEquation,
    depthWrite: false,
    transparent: true,
    side: THREE.DoubleSide,
  });
}

export class TubePool {
  /**
   * @param {{ maxVertices: number, sides?: number, material: THREE.Material }} options
   */
  constructor({ maxVertices, sides = 6, material }) {
    this.maxVertices = maxVertices;
    this.sides = sides;
    this.positions = new Float32Array(maxVertices * 3);
    this.normals = new Float32Array(maxVertices * 3);
    this.weights = new Float32Array(maxVertices);
    this.indices = new Uint32Array(maxVertices * 6);
    const dynamic = (array, size) =>
      new THREE.BufferAttribute(array, size).setUsage(THREE.DynamicDrawUsage);
    this.geometry = new THREE.BufferGeometry();
    this.geometry.setAttribute("position", dynamic(this.positions, 3));
    this.geometry.setAttribute("normal", dynamic(this.normals, 3));
    this.geometry.setAttribute("weight", dynamic(this.weights, 1));
    this.geometry.setIndex(dynamic(this.indices, 1));
    this.geometry.setDrawRange(0, 0);
    this.mesh = new THREE.Mesh(this.geometry, material);
    this.mesh.frustumCulled = false; // the bounds change every frame
  }

  /**
   * Replace the pool's contents.
   *
   * @param {{ points: number[][], radius: (t: number) => number, taper?: (t: number) => number,
   *           weight: number | ((t: number) => number) }[]} polylines
   */
  set(polylines) {
    const { sides, positions, normals, weights, indices } = this;
    let vertex = 0;
    let index = 0;
    for (const line of polylines) {
      const { points } = line;
      const count = points.length;
      if (count < 2 || vertex + count * sides > this.maxVertices) continue;

      const dirs = [];
      for (let i = 0; i < count - 1; i++) dirs.push(unit(sub(points[i + 1], points[i])));
      // ring normal = bisector of the neighbouring segments; the miter stretch keeps the radius
      const ringNormal = [];
      const miter = [];
      for (let i = 0; i < count; i++) {
        const tIn = dirs[Math.max(i - 1, 0)];
        const tOut = dirs[Math.min(i, dirs.length - 1)];
        const bis = add(tIn, tOut);
        const normal = dot(bis, bis) < 1e-12 ? tIn : unit(bis);
        ringNormal.push(normal);
        miter.push(1 / Math.max(dot(normal, tIn), 0.35));
      }
      const first = ringNormal[0];
      let u = unit(cross(Math.abs(dot(first, UP)) > 0.98 ? ALT : UP, first));
      const weightAt = typeof line.weight === "function" ? line.weight : () => line.weight;
      const taperAt = line.taper ?? (() => 1);
      const base = vertex;
      for (let i = 0; i < count; i++) {
        const t = i / (count - 1);
        const normal = ringNormal[i];
        u = unit(sub(u, scale(normal, dot(u, normal)))); // parallel transport: no twist
        const v = cross(normal, u);
        const radius = line.radius(t);
        const stretch = miter[i];
        const weight = weightAt(t);
        for (let j = 0; j < sides; j++) {
          const angle = (j / sides) * Math.PI * 2;
          const alongU = Math.cos(angle) * radius;
          const alongV = Math.sin(angle) * radius * stretch;
          const nx = alongU * u[0] + alongV * v[0];
          const ny = alongU * u[1] + alongV * v[1];
          const nz = alongU * u[2] + alongV * v[2];
          const at = vertex * 3;
          positions[at] = points[i][0] + nx;
          positions[at + 1] = points[i][1] + ny;
          positions[at + 2] = points[i][2] + nz;
          normals[at] = nx;
          normals[at + 1] = ny;
          normals[at + 2] = nz;
          weights[vertex] = weight * taperAt(t);
          vertex++;
        }
      }
      for (let i = 0; i < count - 1; i++) {
        for (let j = 0; j < sides; j++) {
          const next = (j + 1) % sides;
          const a = base + i * sides + j;
          const b = base + i * sides + next;
          indices[index++] = a;
          indices[index++] = b;
          indices[index++] = b + sides;
          indices[index++] = a;
          indices[index++] = b + sides;
          indices[index++] = a + sides;
        }
      }
    }
    this.vertexCount = vertex;
    for (const name of ["position", "normal", "weight"]) this.geometry.attributes[name].needsUpdate = true;
    this.geometry.index.needsUpdate = true;
    this.geometry.setDrawRange(0, index / 3);
  }
}

// Lightning bolt generator, the JavaScript twin of blender/pelib/boltgen.py.
// Same seed and arguments give the same bolt on both sides, so the Blender film and the
// three.js scene can share one strike schedule (tests/boltgen.test.mjs checks this).
// Keep the random-draw order and the arithmetic identical to the Python file.

function sub(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function add(a, b) {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
}

function mul(a, s) {
  return [a[0] * s, a[1] * s, a[2] * s];
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function normalize(v) {
  const length = Math.sqrt(dot(v, v));
  if (length === 0) return v;
  return [v[0] / length, v[1] / length, v[2] / length];
}

export function mulberry32(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    const a = state;
    let t = Math.imul(a ^ (a >>> 15), a | 1) >>> 0;
    const v = Math.imul(t ^ (t >>> 7), 61 | t) >>> 0;
    t = ((t + v) ^ t) >>> 0;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function perpendicular(rand, seg) {
  // 3 draws: a random direction, flattened against the segment
  const v = [rand() * 2 - 1, rand() * 2 - 1, rand() * 2 - 1];
  const d = (v[0] * seg[0] + v[1] * seg[1] + v[2] * seg[2]) / (seg[0] * seg[0] + seg[1] * seg[1] + seg[2] * seg[2]);
  return normalize([v[0] - d * seg[0], v[1] - d * seg[1], v[2] - d * seg[2]]);
}

export function displace(rand, points, levels, roughness) {
  // Midpoint displacement: each level halves every segment and kicks the midpoint sideways.
  let pts = points.map((p) => [...p]);
  for (let level = 0; level < levels; level++) {
    const out = [pts[0]];
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i];
      const b = pts[i + 1];
      const seg = sub(b, a);
      const amp = Math.sqrt(dot(seg, seg)) * roughness * (rand() * 2 - 1);
      const n = perpendicular(rand, seg);
      out.push([(a[0] + b[0]) / 2 + n[0] * amp, (a[1] + b[1]) / 2 + n[1] * amp, (a[2] + b[2]) / 2 + n[2] * amp]);
      out.push(b);
    }
    pts = out;
  }
  return pts;
}

/**
 * @returns {[number, number, number][][]} the main polyline first, then its branches
 */
export function makeBolt(rand, start, end, { roughness = 0.22, levels = 6, branches = 3, branchRatio = 0.38 } = {}) {
  const main = displace(rand, [[...start], [...end]], levels, roughness);
  const lines = [main];
  const span = sub(end, start);
  const reach = Math.sqrt(dot(span, span));
  const last = main.length - 1;
  for (let k = 0; k < branches; k++) {
    const i = Math.floor(rand() * last * 0.6) + Math.floor(last * 0.15); // 15% .. 75% of the way down
    const base = main[i];
    const direction = normalize(sub(main[Math.min(i + 3, last)], main[Math.max(i - 3, 0)]));
    const side = perpendicular(rand, direction);
    const d = normalize(add(mul(direction, 0.7), mul(side, 0.9)));
    const tip = add(base, mul(d, reach * branchRatio * (0.35 + 0.65 * rand())));
    lines.push(displace(rand, [base, tip], Math.max(levels - 2, 1), roughness * 1.1));
  }
  return lines;
}

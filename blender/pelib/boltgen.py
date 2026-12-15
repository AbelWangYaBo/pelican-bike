"""Lightning bolt generator, the reference twin of ``src/fx/boltgen.js``.

Same seed and arguments give the same bolt on both sides, so the Blender film and the
three.js scene can share one strike schedule. Pure Python (no bpy, no numpy): the random
stream and the arithmetic are written to be bit-for-bit the same as the JavaScript port.
"""
import math

MASK = 0xFFFFFFFF


def mulberry32(seed):
    state = seed & MASK

    def rand():
        nonlocal state
        state = (state + 0x6D2B79F5) & MASK
        a = state
        t = (((a ^ (a >> 15)) & MASK) * ((a | 1) & MASK)) & MASK
        v = (((t ^ (t >> 7)) & MASK) * ((61 | t) & MASK)) & MASK
        t = ((t + v) & MASK) ^ t
        return ((t ^ (t >> 14)) & MASK) / 4294967296.0

    return rand


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def normalize(v):
    length = math.sqrt(dot(v, v))
    if length == 0.0:
        return v
    return (v[0] / length, v[1] / length, v[2] / length)


def _perpendicular(rand, seg):
    """Random unit vector orthogonal to ``seg`` (3 draws: a direction, flattened against it)."""
    v = (rand() * 2 - 1, rand() * 2 - 1, rand() * 2 - 1)
    d = (v[0] * seg[0] + v[1] * seg[1] + v[2] * seg[2]) / (seg[0] * seg[0] + seg[1] * seg[1] + seg[2] * seg[2])
    return normalize((v[0] - d * seg[0], v[1] - d * seg[1], v[2] - d * seg[2]))


def displace(rand, points, levels, roughness):
    """Midpoint displacement: each level halves every segment and kicks the midpoint sideways."""
    pts = [tuple(p) for p in points]
    for _ in range(levels):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            seg = sub(b, a)
            amp = math.sqrt(dot(seg, seg)) * roughness * (rand() * 2 - 1)
            n = _perpendicular(rand, seg)
            out.append(((a[0] + b[0]) / 2 + n[0] * amp, (a[1] + b[1]) / 2 + n[1] * amp, (a[2] + b[2]) / 2 + n[2] * amp))
            out.append(b)
        pts = out
    return pts


def make_bolt(rand, start, end, roughness=0.22, levels=6, branches=3, branch_ratio=0.38):
    """Return [main polyline, branch polylines...] from ``start`` (cloud) to ``end`` (target)."""
    main = displace(rand, [tuple(start), tuple(end)], levels, roughness)
    lines = [main]
    span = sub(end, start)
    span = math.sqrt(dot(span, span))
    last = len(main) - 1
    for _ in range(branches):
        i = int(rand() * last * 0.6) + int(last * 0.15)          # 15% .. 75% of the way down
        base = main[i]
        direction = normalize(sub(main[min(i + 3, last)], main[max(i - 3, 0)]))
        side = _perpendicular(rand, direction)
        d = normalize(add(mul(direction, 0.7), mul(side, 0.9)))
        tip = add(base, mul(d, span * branch_ratio * (0.35 + 0.65 * rand())))
        lines.append(displace(rand, [base, tip], max(levels - 2, 1), roughness * 1.1))
    return lines

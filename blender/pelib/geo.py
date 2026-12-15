"""Pure-Python geometry generators.

Every function returns ``(verts, faces)``: a list of (x, y, z) tuples and a list of
index tuples with outward-facing winding. No bpy / mathutils dependency, so the
generators can be self-checked (run this file) outside a Blender scene.
"""
import math

TAU = 2.0 * math.pi


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(dot(a, a))


def normalize(a):
    return mul(a, 1.0 / length(a))


def frame(w, hint=(0.0, 0.0, 1.0)):
    """Right-handed basis (u, v, w) with u x v = w."""
    w = normalize(w)
    if abs(dot(w, hint)) > 0.98:
        hint = (1.0, 0.0, 0.0)
    u = normalize(cross(hint, w))
    v = cross(w, u)
    return u, v, w


def catmull(points, per_segment=8, closed=False):
    """Catmull-Rom spline through ``points`` (tuples of any equal length); returns a denser list."""
    pts = [tuple(p) for p in points]
    n = len(pts)
    dims = len(pts[0])
    out = []
    segs = n if closed else n - 1
    for i in range(segs):
        p0 = pts[(i - 1) % n] if closed else pts[max(i - 1, 0)]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n] if closed else pts[min(i + 2, n - 1)]
        last = per_segment if (closed or i == segs - 1) else per_segment - 1
        for k in range(last):
            t = k / per_segment
            out.append(tuple(
                0.5 * (2 * p1[c] + (-p0[c] + p2[c]) * t
                       + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t * t
                       + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t * t * t)
                for c in range(dims)))
    if not closed:
        out.append(pts[-1])
    return out


def _bridge(a, b, faces):
    """Connect ring ``a`` to ring ``b`` (each a list of vertex indices, len 1 = pole)."""
    if len(a) == 1 and len(b) == 1:
        return
    if len(a) == 1:
        n = len(b)
        for j in range(n):
            faces.append((a[0], b[(j + 1) % n], b[j]))
    elif len(b) == 1:
        n = len(a)
        for j in range(n):
            faces.append((a[j], a[(j + 1) % n], b[0]))
    else:
        n = len(a)
        for j in range(n):
            j2 = (j + 1) % n
            faces.append((a[j], a[j2], b[j2], b[j]))


def connect_rings(rings, loop=False, cap_start=False, cap_end=False):
    """Loft equal-length rings that advance along the loft axis.

    Winding is outward when consecutive rings advance along ``w`` and each ring is
    ordered counter-clockwise around ``w`` (right-handed), which all generators below
    guarantee.
    """
    verts = []
    idx = []
    for r in rings:
        idx.append(list(range(len(verts), len(verts) + len(r))))
        verts.extend(r)
    faces = []
    count = len(rings) if loop else len(rings) - 1
    for i in range(count):
        _bridge(idx[i], idx[(i + 1) % len(rings)], faces)
    if cap_start and len(idx[0]) > 2:
        c = [sum(p[k] for p in rings[0]) / len(rings[0]) for k in range(3)]
        ci = len(verts)
        verts.append(tuple(c))
        first = idx[0]
        n = len(first)
        for j in range(n):
            faces.append((ci, first[(j + 1) % n], first[j]))
    if cap_end and len(idx[-1]) > 2:
        c = [sum(p[k] for p in rings[-1]) / len(rings[-1]) for k in range(3)]
        ci = len(verts)
        verts.append(tuple(c))
        last = idx[-1]
        n = len(last)
        for j in range(n):
            faces.append((ci, last[j], last[(j + 1) % n]))
    return verts, faces


def ellipsoid(center, radii, seg=24, rings=12):
    rs = []
    for k in range(rings + 1):
        phi = -math.pi / 2 + math.pi * k / rings
        z = center[2] + radii[2] * math.sin(phi)
        c = math.cos(phi)
        if k == 0 or k == rings:
            rs.append([(center[0], center[1], z)])
        else:
            rs.append([(center[0] + radii[0] * c * math.cos(TAU * j / seg),
                        center[1] + radii[1] * c * math.sin(TAU * j / seg), z)
                       for j in range(seg)])
    return connect_rings(rs)


def lathe(p0, p1, profile, sides=16, hint=(0.0, 0.0, 1.0), caps=False):
    """Surface of revolution about the p0 -> p1 axis. ``profile`` = [(s, r), ...]."""
    u, v, w = frame(sub(p1, p0), hint)
    rs = []
    for s, r in profile:
        if r < 1e-9:
            rs.append([add(p0, mul(w, s))])
        else:
            rs.append([add(add(p0, mul(w, s)),
                           add(mul(u, r * math.cos(TAU * j / sides)), mul(v, r * math.sin(TAU * j / sides))))
                       for j in range(sides)])
    return connect_rings(rs, cap_start=caps, cap_end=caps)


def capsule(p0, p1, r0, r1, cap0=0.5, cap1=0.5, sides=16, cap_seg=4, hint=(0.0, 0.0, 1.0)):
    """Tapered round limb between two joints, with domed ends."""
    span = length(sub(p1, p0))
    prof = []
    for k in range(cap_seg):
        a = -math.pi / 2 + (math.pi / 2) * k / cap_seg
        prof.append((cap0 * r0 * math.sin(a), r0 * math.cos(a)))
    prof.append((0.0, r0))
    prof.append((span, r1))
    for k in range(1, cap_seg + 1):
        a = (math.pi / 2) * k / cap_seg
        prof.append((span + cap1 * r1 * math.sin(a), r1 * math.cos(a)))
    return lathe(p0, p1, prof, sides, hint)


def cylinder(p0, p1, r0, r1=None, sides=16, caps=True, hint=(0.0, 0.0, 1.0)):
    r1 = r0 if r1 is None else r1
    return lathe(p0, p1, [(0.0, r0), (length(sub(p1, p0)), r1)], sides, hint, caps)


def tube(points, radius, sides=8, closed=False, caps=True, hint=(0.0, 0.0, 1.0)):
    """Tube along a polyline using parallel-transport frames (no twisting)."""
    n = len(points)
    seg = [normalize(sub(points[(i + 1) % n], points[i])) for i in range(n if closed else n - 1)]
    tangents = []   # ring normals: bisectors of the adjacent segments (miter joints)
    miters = []     # stretch of the ring along the bend direction, keeps the tube radius
    for i in range(n):
        t_in = seg[(i - 1) % len(seg)] if closed else seg[max(i - 1, 0)]
        t_out = seg[i % len(seg)] if closed else seg[min(i, len(seg) - 1)]
        bis = add(t_in, t_out)
        bis = t_in if length(bis) < 1e-6 else normalize(bis)
        tangents.append(bis)
        miters.append(1.0 / max(dot(bis, t_in), 0.35))
    u, v, _ = frame(tangents[0], hint)
    frames = []
    for t in tangents:
        u = normalize(sub(u, mul(t, dot(u, t))))
        frames.append((u, cross(t, u)))
    if closed:
        # Spread the seam mismatch of the transported frame over the whole loop.
        u_end = normalize(sub(frames[-1][0], mul(tangents[0], dot(frames[-1][0], tangents[0]))))
        u0 = frames[0][0]
        mismatch = math.atan2(dot(cross(u0, u_end), tangents[0]), dot(u0, u_end))
        fixed = []
        for i, (fu, fv) in enumerate(frames):
            ang = -mismatch * i / n
            t = tangents[i]
            u2 = add(mul(fu, math.cos(ang)), mul(fv, math.sin(ang)))
            fixed.append((u2, cross(t, u2)))
        frames = fixed
    rs = []
    for i in range(n):
        fu, fv = frames[i]
        r = radius[i] if isinstance(radius, (list, tuple)) else radius
        rs.append([add(points[i], add(mul(fu, r * math.cos(TAU * j / sides)),
                                      mul(fv, r * miters[i] * math.sin(TAU * j / sides))))
                   for j in range(sides)])
    return connect_rings(rs, loop=closed, cap_start=caps and not closed, cap_end=caps and not closed)


def torus(center, axis, major_r, minor_r, maj=48, minor=12):
    u, v, w = frame(axis)
    rs = []
    for i in range(maj):
        th = TAU * i / maj
        er = add(mul(u, math.cos(th)), mul(v, math.sin(th)))
        c = add(center, mul(er, major_r))
        # (e_r, -w) is right-handed around the path tangent, which the loft winding expects.
        rs.append([add(c, add(mul(er, minor_r * math.cos(TAU * j / minor)),
                              mul(w, -minor_r * math.sin(TAU * j / minor)))) for j in range(minor)])
    return connect_rings(rs, loop=True)


_BOX_FACES = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def box(center, half, rot=None):
    """Axis-aligned box, optionally rotated by ``rot(p) -> p`` applied about the center."""
    verts = []
    for sx, sy, sz in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                       (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)):
        p = (sx * half[0], sy * half[1], sz * half[2])
        if rot:
            p = rot(p)
        verts.append(add(center, p))
    return verts, list(_BOX_FACES)


def belt(c1, r1, c2, r2, n=24):
    """Closed 2D path of an open belt around circles (c1, r1) and (c2, r2)."""
    dx, dy = c2[0] - c1[0], c2[1] - c1[1]
    phi = math.atan2(dy, dx)
    alpha = math.acos(max(-1.0, min(1.0, (r1 - r2) / math.hypot(dx, dy))))
    pts = []

    def arc(c, r, a0, a1, count):
        for k in range(count):
            a = a0 + (a1 - a0) * k / count
            pts.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a)))

    arc(c1, r1, phi + alpha, phi - alpha + TAU, n)   # far side of circle 1
    arc(c2, r2, phi - alpha, phi + alpha, n)         # far side of circle 2
    return pts


def grid(surface, nu, nv, closed_u=False):
    """Quad grid for ``surface(u, v) -> point``, u and v in [0, 1]."""
    verts = [surface(i / (nu - 1), j / (nv - 1)) for j in range(nv) for i in range(nu)]
    faces = []
    cols = nu if closed_u else nu - 1
    for j in range(nv - 1):
        for i in range(cols):
            i2 = (i + 1) % nu
            faces.append((j * nu + i, j * nu + i2, (j + 1) * nu + i2, (j + 1) * nu + i))
    return verts, faces


def signed_volume(verts, faces):
    v = 0.0
    for f in faces:
        p0 = verts[f[0]]
        for k in range(1, len(f) - 1):
            v += dot(p0, cross(verts[f[k]], verts[f[k + 1]])) / 6.0
    return v


if __name__ == "__main__":
    def close(a, b, tol):
        assert abs(a - b) <= tol * b, (a, b)

    vs, fs = ellipsoid((0, 0, 0), (1, 2, 3), seg=48, rings=24)
    close(signed_volume(vs, fs), 4 / 3 * math.pi * 6, 0.02)
    # Tolerances allow for polygonal cross-sections (a 12-gon is ~4.5% smaller than its circle).
    vs, fs = torus((0, 0, 0), (0, 0, 1), 2.0, 0.3)
    close(signed_volume(vs, fs), 2 * math.pi ** 2 * 2.0 * 0.09, 0.06)
    vs, fs = capsule((0, 0, 0), (0, 0, 4), 0.5, 0.3)
    # truncated cone + half-ellipsoid caps with a 0.5 flattening factor
    close(signed_volume(vs, fs), math.pi * 4 / 3 * (0.25 + 0.15 + 0.09) + 2 / 3 * math.pi * (0.125 + 0.027) * 0.5, 0.05)
    vs, fs = cylinder((0, 0, 0), (1, 1, 1), 0.4)
    close(signed_volume(vs, fs), math.pi * 0.16 * math.sqrt(3), 0.05)
    vs, fs = box((0, 0, 0), (1, 2, 3))
    close(signed_volume(vs, fs), 48, 1e-9)
    pts = [(math.cos(TAU * i / 40) * 2, math.sin(TAU * i / 40) * 2, 0) for i in range(40)]
    vs, fs = tube(pts, 0.1, closed=True)
    close(signed_volume(vs, fs), 2 * math.pi ** 2 * 2.0 * 0.01, 0.12)
    pts = [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 2)]
    vs, fs = tube(pts, 0.2, sides=16)
    close(signed_volume(vs, fs), math.pi * 0.04 * 3, 0.05)
    b = belt((0, 0), 1.0, (0, 5), 0.5)
    assert all(abs(math.hypot(*p) - 1.0) < 1e-6 or abs(math.hypot(p[0], p[1] - 5) - 0.5) < 1e-6 for p in b)
    print("geo self-test OK")

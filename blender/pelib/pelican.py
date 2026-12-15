"""Pelican, costume and limbs (geometry only). World rest coordinates unless a builder says
its output is local (joint at the origin)."""
import math

from mathutils import Vector

from . import blib, geo
from .bike import GEMS, gem, table
from .geo import add, mul, normalize, sub

HIP = (0.120, -0.040, 0.860)
THIGH_LEN = 0.41
SHIN_LEN = 0.41
SHOULDER = (0.200, -0.100, 1.150)
ELBOW = (0.415, 0.020, 0.935)
GRIP = (0.240, -0.485, 1.0825)
TAIL_BASE = (0.0, 0.360, 1.020)
BODY_CENTER = (0.0, 0.040, 1.100)      # origin of the animated `pelican` node

# y, half-width, top z, bottom z of the torso
BODY = [(-0.345, 0.020, 1.215, 1.075), (-0.300, 0.120, 1.290, 1.010), (-0.200, 0.215, 1.360, 0.905),
        (-0.060, 0.258, 1.410, 0.845), (0.090, 0.245, 1.405, 0.860), (0.220, 0.195, 1.350, 0.940),
        (0.330, 0.110, 1.250, 1.040), (0.405, 0.035, 1.150, 1.090)]

# neck joints: from the shoulders up to the head, a gentle S-curve
_NECK_ANGLES = (35, 25, 12, 0, -5, 5, 20)          # degrees away from vertical, + = forward
NECK_SEG = 0.060
NECK = [(0.0, -0.200, 1.300)]
for _deg in _NECK_ANGLES:
    NECK.append(add(NECK[-1], (0.0, -NECK_SEG * math.sin(math.radians(_deg)),
                               NECK_SEG * math.cos(math.radians(_deg)))))
NECK_R = (0.118, 0.104, 0.093, 0.086, 0.080, 0.076, 0.074, 0.072)
HEAD_JOINT = NECK[-1]
HEAD_CENTER = (0.0, -0.335, 1.745)
HEAD_RADII = (0.122, 0.160, 0.135)
EYE = (0.085, -0.445, 1.774)
EYE_NORMAL = (0.78, -0.59, 0.22)
BEAK_BASE = (0.0, -0.478, 1.738)
BEAK_DIR = (0.0, -0.98, -0.20)
BEAK_LEN = 0.50
CROWN_CENTER = (0.0, -0.335, 1.808)    # bottom of the band, on top of the head
CROWN_R = 0.104

CAPE_NU, CAPE_NV = 25, 15
CAPE_ORIGIN = (0.0, 0.0, 1.0)
CAPE_SPINE = [(0.0, -0.190, 1.335), (0.0, 0.050, 1.450), (0.0, 0.240, 1.390), (0.0, 0.420, 1.230),
              (0.0, 0.720, 1.130), (0.0, 0.970, 1.105)]
# v, cup radius, half-angle of the cross-section  ->  half-width = radius * sin(angle)
CAPE_SECTION = [(0.0, 0.20, 100), (0.25, 0.26, 82), (0.5, 0.30, 78), (0.8, 0.40, 72), (1.0, 0.46, 68)]
CAPE_KEYS = ("L", "R", "U", "D", "W")


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def frame_xf(center, direction, radii):
    """Ellipsoid stretched along ``direction``: width stays horizontal, thickness is vertical-ish."""
    u, v, w = geo.frame(direction)
    return blib.axes(u, v, w, scale=radii, origin=center)


def feather(part, body, tip, root, direction, length, half_width, thick, seg=16, rings=8):
    """Two-tone feather: a white shaft with a darker tip overlapping its end."""
    unit = geo.ellipsoid((0, 0, 0), (1, 1, 1), seg=seg, rings=rings)
    d = normalize(direction)
    part.add(unit, body, xf=frame_xf(add(root, mul(d, length * 0.34)), d, (half_width, thick, length * 0.47)))
    part.add(unit, tip, xf=frame_xf(add(root, mul(d, length * 0.80)), d,
                                   (half_width * 0.93, thick * 0.96, length * 0.235)))


def loft(base, direction, length, stations, sides=20, droop=0.0):
    """Closed loft along ``direction``. Stations: (t, half_width, top, bottom)."""
    d = normalize(direction)
    rings = []
    for t, w, top, bottom in stations:
        k = max(0.0, (t - 0.86) / 0.14)
        c = add(base, add(mul(d, length * t), (0.0, 0.0, -droop * k * k)))
        if w < 1e-6:
            rings.append([c])
            continue
        ring = []
        for j in range(sides):
            th = 2 * math.pi * j / sides
            h = top if math.cos(th) >= 0 else bottom
            ring.append((c[0] - w * math.sin(th), c[1], c[2] + h * math.cos(th)))
        rings.append(ring)
    return geo.connect_rings(rings, cap_start=True)


def build_body(mats):
    T, names = table("pearl", "gold", "ruby")
    part = blib.Part()
    rings = [[(0.0, -0.352, 1.145)]]
    for y, rx, zt, zb in geo.catmull(BODY, per_segment=6):
        zc, h = 0.5 * (zt + zb), 0.5 * (zt - zb)
        rings.append([(rx * math.sin(2 * math.pi * j / 32), y, zc + h * math.cos(2 * math.pi * j / 32))
                      for j in range(32)])
    rings.append([(0.0, 0.418, 1.118)])
    part.add(geo.connect_rings(rings), T["pearl"])
    # collar that clasps the cape, tilted to follow the shoulders
    tilt = math.degrees(math.atan2(0.55, 0.835))
    part.add(geo.torus((0, 0, 0), (0, 0, 1), 0.132, 0.014, maj=48, minor=12), T["gold"],
             xf=blib.M((0.0, -0.215, 1.332), (tilt, 0, 0)))
    gem(part, T, (0.0, -0.325, 1.259), "ruby", 0.024)
    return part, names


def build_tail(mats):
    T, names = table("pearl", "black")
    part = blib.Part()
    for k in range(7):
        s = (k - 3) / 3.0
        spread = math.radians(44 * s)
        d = (math.sin(spread), 0.883 * math.cos(spread), -0.469)
        feather(part, T["pearl"], T["black"], TAIL_BASE, d, 0.25 - 0.06 * abs(s), 0.040, 0.012)
    return part, names


def build_neck(mats):
    """One smooth tube through the neck joints (world rest coordinates), tapering to the head."""
    T, names = table("pearl")
    part = blib.Part()
    base = sub(NECK[0], mul(normalize(sub(NECK[1], NECK[0])), 0.10))       # start inside the torso
    top = add(NECK[-1], mul(normalize(sub(NECK[-1], NECK[-2])), 0.06))     # end inside the head
    radii = [0.132] + list(NECK_R) + [0.070]
    path = geo.catmull([(p[0], p[1], p[2], r) for p, r in zip([base] + NECK + [top], radii)], per_segment=8)
    part.add(geo.tube([(p[0], p[1], p[2]) for p in path], [p[3] for p in path], sides=32), T["pearl"])
    return part, names


def build_head(mats):
    T, names = table("pearl", "black", "beak", "pouch", "eye", "white", "gold", "velvet", *GEMS, "glass")
    part = blib.Part()
    pearl, g = T["pearl"], T["gold"]

    part.add(geo.ellipsoid(HEAD_CENTER, HEAD_RADII, seg=32, rings=16), pearl)
    for k in range(4):                                        # shaggy crest at the back of the head
        s = (k - 1.5) / 1.5
        feather(part, pearl, pearl, (0.036 * s, -0.255, 1.825), (0.18 * s, 0.82, 0.50), 0.10 + 0.03 * (1 - abs(s)),
                0.018, 0.008)

    upper = [(0.00, 0.062, 0.042, 0.018), (0.14, 0.067, 0.042, 0.016), (0.32, 0.062, 0.039, 0.015),
             (0.52, 0.055, 0.034, 0.014), (0.70, 0.046, 0.029, 0.012), (0.84, 0.037, 0.024, 0.011),
             (0.93, 0.027, 0.020, 0.010), (0.985, 0.014, 0.012, 0.006), (1.0, 0.0, 0.0, 0.0)]
    part.add(loft(BEAK_BASE, BEAK_DIR, BEAK_LEN, upper, droop=0.034), T["beak"])
    pouch = [(0.00, 0.055, 0.004, 0.028), (0.08, 0.065, 0.004, 0.075), (0.20, 0.070, 0.004, 0.122),
             (0.34, 0.067, 0.004, 0.145), (0.48, 0.061, 0.004, 0.140), (0.62, 0.052, 0.004, 0.115),
             (0.76, 0.041, 0.004, 0.078), (0.88, 0.027, 0.004, 0.042), (0.96, 0.014, 0.004, 0.018),
             (1.0, 0.0, 0.004, 0.0)]
    part.add(loft(add(BEAK_BASE, (0.0, 0.0, -0.020)), BEAK_DIR, BEAK_LEN * 0.995, pouch), T["pouch"])

    for side in (1, -1):
        eye = (side * EYE[0], EYE[1], EYE[2])
        n = normalize((side * EYE_NORMAL[0], EYE_NORMAL[1], EYE_NORMAL[2]))
        part.add(geo.ellipsoid(eye, (0.025, 0.025, 0.025), seg=20, rings=10), T["eye"])
        part.add(geo.ellipsoid(add(eye, (side * 0.010, -0.014, 0.012)), (0.0075, 0.0075, 0.0075), seg=10, rings=6),
                 T["white"])
        part.add(geo.torus(eye, n, 0.030, 0.005, maj=32, minor=8), T["beak"])
    # monocle over the left eye, with a chain down to the collar
    n = normalize(EYE_NORMAL)
    part.add(geo.torus(add(EYE, mul(n, 0.016)), n, 0.037, 0.005, maj=32, minor=8), g)
    part.add(geo.cylinder(add(EYE, mul(n, 0.013)), add(EYE, mul(n, 0.015)), 0.034, sides=32), T["glass"])
    chain = geo.catmull([(0.098, -0.455, 1.737), (0.135, -0.385, 1.610), (0.120, -0.290, 1.470),
                         (0.088, -0.240, 1.420), (0.074, -0.262, 1.386)], per_segment=10)
    part.add(geo.tube(chain, 0.0035, sides=6), g)
    gem(part, T, chain[-1], "ruby", 0.010)

    # crown: an open band of velvet between two gold rails, seven points with gems
    crown = blib.M(CROWN_CENTER, (-12, 0, 0))

    def crown_pt(x, y, z):
        return tuple(crown @ Vector((x, y, z)))

    part.add(geo.lathe((0, 0, 0.004), (0, 0, 0.046), [(0.0, CROWN_R), (0.042, CROWN_R)], sides=56),
             T["velvet"], xf=crown)
    for z in (0.004, 0.046):
        part.add(geo.torus((0, 0, z), (0, 0, 1), CROWN_R + 0.003, 0.007, maj=56, minor=10), g, xf=crown)
    for k in range(7):
        a = math.radians(-90 + 30 * k)
        gem(part, T, crown_pt((CROWN_R + 0.004) * math.sin(a), -(CROWN_R + 0.004) * math.cos(a), 0.025),
            GEMS[(k + 1) % 3], 0.013)
    for k, h in enumerate((0.100, 0.082, 0.066, 0.054, 0.054, 0.066, 0.082)):
        a = math.radians(-108 + 36 * k)
        x, y = (CROWN_R - 0.006) * math.sin(a), -(CROWN_R - 0.006) * math.cos(a)
        part.add(geo.cylinder((x, y, 0.046), (x, y, 0.046 + h), 0.016, 0.0, sides=14), g, xf=crown)
        gem(part, T, crown_pt(x, y, 0.046 + h), GEMS[k % 3], 0.015 if k == 0 else 0.011)
    return part, names


def build_wing(mats, side):
    """Wing as an arm reaching from the shoulder to the grip (world rest coordinates)."""
    T, names = table("pearl", "black")
    part = blib.Part()
    pearl, black = T["pearl"], T["black"]
    s_pt = (side * SHOULDER[0], SHOULDER[1], SHOULDER[2])
    e_pt = (side * ELBOW[0], ELBOW[1], ELBOW[2])
    w_pt = (side * GRIP[0], GRIP[1], GRIP[2])
    part.add(geo.ellipsoid(s_pt, (0.105, 0.140, 0.095), seg=24, rings=12), pearl)
    part.add(geo.capsule(s_pt, e_pt, 0.082, 0.062, cap0=0.3, cap1=0.6, sides=20), pearl)
    part.add(geo.capsule(e_pt, w_pt, 0.058, 0.040, cap0=0.5, cap1=0.8, sides=20), pearl)
    part.add(geo.ellipsoid(w_pt, (0.045, 0.050, 0.045), seg=20, rings=10), pearl)
    for k in range(5):                                        # secondaries hanging off the upper arm
        root = add(lerp(s_pt, e_pt, 0.25 + 0.18 * k), (0.0, 0.040, -0.030))
        feather(part, pearl, black, root, (side * (0.25 + 0.05 * k), 0.85, -0.45), 0.24 - 0.02 * abs(k - 2), 0.036, 0.011)
    for k in range(7):                                        # primaries sweeping back from the forearm
        root = add(lerp(e_pt, w_pt, 0.45 + 0.09 * k), (side * 0.020, 0.050, -0.020))
        fan = math.radians(-8 + 11 * k)
        feather(part, pearl, black, root, (side * math.sin(fan), math.cos(fan), -0.28), 0.46 - 0.035 * k, 0.040, 0.012)
    return part, names


def build_thigh(mats):
    """Local coordinates: hip at the origin, leg running down -Z; feathered trousers on top."""
    T, names = table("leg", "pearl")
    part = blib.Part()
    part.add(geo.capsule((0, 0, 0.03), (0, 0, -THIGH_LEN + 0.01), 0.046, 0.038, cap0=0.3, cap1=0.8, sides=18), T["leg"])
    part.add(geo.ellipsoid((0, -0.004, -0.135), (0.094, 0.100, 0.195), seg=24, rings=12), T["pearl"])
    return part, names


def build_shin(mats):
    """Local coordinates: knee at the origin, shin running down -Z."""
    T, names = table("leg")
    part = blib.Part()
    part.add(geo.capsule((0, 0, 0.03), (0, 0, -SHIN_LEN + 0.02), 0.036, 0.030, cap0=0.6, cap1=1.0, sides=18), T["leg"])
    return part, names


def build_foot(mats):
    """Local coordinates: ankle 4 cm above the pedal axle, sole resting on the pedal."""
    T, names = table("leg")
    part = blib.Part()
    part.add(geo.ellipsoid((0, -0.045, -0.008), (0.052, 0.070, 0.022), seg=24, rings=10), T["leg"])
    part.add(geo.ellipsoid((0, 0.018, -0.012), (0.030, 0.030, 0.020), seg=16, rings=8), T["leg"])
    for degrees, length in ((-30, 0.100), (0, 0.125), (30, 0.100)):
        a = math.radians(degrees)
        d = (math.sin(a), -math.cos(a), 0.0)
        center = add((0, -0.082, -0.012), mul(d, length * 0.5 - 0.02))
        part.add(geo.ellipsoid((0, 0, 0), (0.021, 0.011, length * 0.5), seg=16, rings=8), T["leg"],
                 xf=frame_xf(center, d, (1, 1, 1)))
    return part, names


def build_cape(mats):
    """Velvet cape with gold trim and shape keys for flutter. Returns (part, names, key_offsets)."""
    T, names = table("velvet", "gold")
    part = blib.Part()
    spine = geo.catmull(CAPE_SPINE, per_segment=24)
    sections = geo.catmull(CAPE_SECTION, per_segment=24)

    def at(rows, v, pick):
        return rows[min(int(v * (len(rows) - 1)), len(rows) - 1)][pick]

    def outward(v):
        # tangent along the spine, turned into the normal that points up and away from the back
        a, b = max(v - 0.02, 0.0), min(v + 0.02, 1.0)
        t = normalize(sub(spine[min(int(b * (len(spine) - 1)), len(spine) - 1)],
                          spine[min(int(a * (len(spine) - 1)), len(spine) - 1)]))
        return normalize((0.0, -t[2], t[1]))

    def surface(u, v):
        psi = (2 * u - 1) * math.radians(at(sections, v, 2))
        c = spine[min(int(v * (len(spine) - 1)), len(spine) - 1)]
        down = mul(outward(v), -1.0)
        return add(c, add((at(sections, v, 1) * math.sin(psi), 0.0, 0.0),
                          mul(down, at(sections, v, 1) * (1 - math.cos(psi)))))

    verts, faces = geo.grid(surface, CAPE_NU, CAPE_NV)

    def trim(face_index):
        i, j = face_index % (CAPE_NU - 1), face_index // (CAPE_NU - 1)
        return T["gold"] if j >= CAPE_NV - 3 or i in (0, CAPE_NU - 2) else T["velvet"]

    part.add((verts, faces), trim)
    offsets = {key: [] for key in CAPE_KEYS}
    for index in range(len(verts)):
        v = (index // CAPE_NU) / (CAPE_NV - 1)
        u = (index % CAPE_NU) / (CAPE_NU - 1) * 2 - 1
        n = normalize((0.0, 0.35, 0.94))
        offsets["L"].append((0.0, -0.03 * max(u, 0) * v * v, 0.09 * max(u, 0) ** 1.2 * v ** 1.3))
        offsets["R"].append((0.0, -0.03 * max(-u, 0) * v * v, 0.09 * max(-u, 0) ** 1.2 * v ** 1.3))
        offsets["U"].append((0.0, -0.04 * v * v, 0.07 * v * v))
        offsets["D"].append((0.0, 0.06 * v * v, -0.06 * v * v))
        offsets["W"].append(mul(n, 0.035 * math.sin(2 * math.pi * (1.6 * v + 0.7 * u)) * v ** 1.5))
    return part, names, offsets

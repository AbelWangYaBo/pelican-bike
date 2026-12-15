"""Gold chopper: frame, wheels, drivetrain and steering assembly (geometry only)."""
import math

from . import blib, geo
from . import params as P
from .geo import add, mul, normalize, sub

GEMS = ("ruby", "sapphire", "emerald")


def table(*names):
    return {n: i for i, n in enumerate(names)}, list(names)


def mirror(p):
    return (-p[0], p[1], p[2])


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


class Bulbs:
    """Hands out the four chase phases in sequence across every bulb of a mesh."""

    def __init__(self, part, T):
        self.part, self.T, self.count = part, T, 0

    def __call__(self, center, r=0.014):
        self.part.add(geo.ellipsoid(center, (r, r, r), seg=12, rings=8), self.T[f"bulb{self.count % 4}"])
        self.count += 1


def gem(part, T, center, kind, r=0.02):
    part.add(geo.ellipsoid(center, (r, r, r), seg=10, rings=6), T[kind], smooth=False)


def add_fender(part, T, axle, bulb, start_deg, end_deg, bulb_range):
    """Gold fender arching over a wheel, with a row of marquee bulbs on each side."""
    steps = 36
    rings = []
    for k in range(steps + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * k / steps)
        er = (0.0, -math.sin(a), math.cos(a))        # 0 = top of the wheel, + = toward the front
        c = add(axle, mul(er, 0.3785))
        rings.append([add(c, add(mul((1, 0, 0), sx * 0.058), mul(er, st * 0.0065)))
                      for sx, st in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    part.add(geo.connect_rings(rings, cap_start=True, cap_end=True), T["gold"])
    lo, hi = bulb_range
    count = int(round((hi - lo) / 25.0)) + 1
    for k in range(count):
        a = math.radians(lo + (hi - lo) * k / (count - 1))
        er = (0.0, -math.sin(a), math.cos(a))
        for side in (1, -1):
            bulb(add(add(axle, mul(er, 0.3785)), (side * 0.066, 0.0, 0.0)), 0.014)
    for deg in (start_deg, end_deg):                # stays from each dropout to its end of the arch
        a = math.radians(deg)
        er = (0.0, -math.sin(a), math.cos(a))
        for side in (1, -1):
            part.add(geo.cylinder((side * 0.077, *add(axle, mul(er, 0.020))[1:]),
                                  add(add(axle, mul(er, 0.3785)), (side * 0.058, 0.0, 0.0)), 0.005, sides=6),
                     T["gold"])
    gem(part, T, add(axle, (0.0, 0.0, 0.396)), "ruby", 0.022)


def build_frame(mats):
    T, names = table("gold", "velvet", *GEMS, "bulb0", "bulb1", "bulb2", "bulb3")
    part = blib.Part()
    bulb = Bulbs(part, T)
    g = T["gold"]

    def tube(a, b, r, sides=16):
        part.add(geo.cylinder(a, b, r, sides=sides), g)

    tube(P.BB, P.SEAT_POST_TOP, 0.021)                                   # seat tube + post
    tube(P.SEAT_CLUSTER, P.HEAD_TOP, 0.020)                              # top tube
    tube(P.HEAD_BOTTOM, P.BB, 0.024)                                     # down tube
    tube(P.HEAD_BOTTOM, P.HEAD_TOP, 0.031)                               # head tube
    part.add(geo.cylinder((-0.055, P.BB[1], P.BB[2]), (0.055, P.BB[1], P.BB[2]), 0.036, sides=24), g)
    for side in (1, -1):
        tube((side * 0.035, P.BB[1], P.BB[2]), (side * 0.062, *P.REAR_AXLE[1:]), 0.013)      # chain stays
        tube((side * 0.030, P.SEAT_CLUSTER[1], 0.700), (side * 0.060, *P.REAR_AXLE[1:]), 0.012)  # seat stays
        tube((side * 0.060, P.REAR_AXLE[1], P.REAR_AXLE[2]), (side * 0.076, P.REAR_AXLE[1], P.REAR_AXLE[2]),
             0.022, sides=16)                                            # rear dropouts
    part.add(geo.cylinder((-0.048, *P.REAR_AXLE[1:]), (-0.068, *P.REAR_AXLE[1:]), P.COG_R, sides=32), g)

    # chain: closed belt around chainring and cog, on the rider's right
    belt = geo.belt((P.BB[1], P.BB[2]), P.CHAINRING_R + 0.004, (P.REAR_AXLE[1], P.REAR_AXLE[2]), P.COG_R + 0.002, n=32)
    part.add(geo.tube([(-0.060, y, z) for y, z in belt], 0.0075, sides=6, closed=True), g)

    # velvet saddle on a gold pan, studded around the rim
    sx, sy, sz = P.SADDLE
    part.add(geo.ellipsoid((sx, sy, sz - 0.012), (0.128, 0.172, 0.030), seg=32, rings=12), g)
    part.add(geo.ellipsoid((sx, sy, sz), (0.125, 0.169, 0.036), seg=32, rings=12), T["velvet"])
    for k in range(16):
        a = 2 * math.pi * k / 16
        part.add(geo.ellipsoid((sx + 0.126 * math.cos(a), sy + 0.170 * math.sin(a), sz - 0.010),
                               (0.009, 0.009, 0.009), seg=10, rings=6), g)

    # marquee bulbs along the top and down tubes
    top_n = normalize((0.0, P.HEAD_TOP[2] - P.SEAT_CLUSTER[2], P.SEAT_CLUSTER[1] - P.HEAD_TOP[1]))
    down_n = normalize((0.0, P.HEAD_BOTTOM[2] - P.BB[2], P.BB[1] - P.HEAD_BOTTOM[1]))
    for a, b, count, normal, tube_r in ((P.SEAT_CLUSTER, P.HEAD_TOP, 9, top_n, 0.020),
                                        (P.HEAD_BOTTOM, P.BB, 7, down_n, 0.024)):
        for k in range(count):
            c = add(lerp(a, b, (k + 0.5) / count), mul(normal, tube_r + 0.003))
            tube(c, add(c, mul(normal, 0.007)), 0.009, sides=8)
            bulb(add(c, mul(normal, 0.007 + 0.010)), 0.012)

    # gems on the joints and along the top tube
    gem(part, T, add(P.SEAT_CLUSTER, (0.0, -0.030, 0.012)), "ruby", 0.026)
    gem(part, T, add(P.HEAD_TOP, (0.0, -0.040, 0.004)), "sapphire", 0.026)
    gem(part, T, add(P.BB, (0.0, -0.046, 0.0)), "emerald", 0.024)
    for k in range(5):
        c = add(lerp(P.SEAT_CLUSTER, P.HEAD_TOP, (k + 1.5) / 6.5), mul(top_n, 0.016))
        gem(part, T, c, GEMS[k % 3], 0.012)

    add_fender(part, T, P.REAR_AXLE, bulb, -112, 100, (-95, 80))
    return part, names


def build_wheel(mats):
    """Wheel in local coordinates, axle on X through the origin."""
    T, names = table("tire", "gold", "ruby")
    part = blib.Part()
    g = T["gold"]
    part.add(geo.torus((0, 0, 0), (1, 0, 0), 0.305, P.TIRE_R, maj=72, minor=16), T["tire"])
    part.add(geo.torus((0, 0, 0), (1, 0, 0), 0.266, 0.012, maj=72, minor=10), g)
    for k in range(24):
        a = 2 * math.pi * k / 24
        side = 1 if k % 2 == 0 else -1
        lace = a + (0.20 if k % 4 < 2 else -0.20)
        part.add(geo.cylinder((side * 0.026, 0.036 * math.sin(a), 0.036 * math.cos(a)),
                              (0.0, 0.262 * math.sin(lace), 0.262 * math.cos(lace)), 0.0032, sides=6), g)
    part.add(geo.cylinder((-0.05, 0, 0), (0.05, 0, 0), 0.024, sides=20), g)
    for side in (1, -1):
        part.add(geo.cylinder((side * 0.022, 0, 0), (side * 0.030, 0, 0), 0.038, sides=24), g)
        part.add(geo.ellipsoid((side * 0.052, 0, 0), (0.018, 0.020, 0.020), seg=16, rings=8), g)
    gem(part, T, (0.0, 0.0, 0.282), "ruby", 0.011)
    return part, names


def build_crank(mats):
    """Crank arms + chainring in local coordinates around the bottom bracket."""
    T, names = table("gold")
    part = blib.Part()
    g = T["gold"]
    for side, up in ((-1, -1), (1, 1)):             # right arm points down at crank angle 0
        x = side * P.CRANK_X
        part.add(geo.capsule((x, 0, -up * 0.02), (x, 0, up * P.CRANK_LEN), 0.015, 0.012, cap0=0.4, cap1=0.9), g)
        part.add(geo.cylinder((x, 0, up * P.CRANK_LEN), (side * P.PEDAL_X, 0, up * P.CRANK_LEN), 0.007, sides=10), g)
    part.add(geo.cylinder((-P.CRANK_X - 0.008, 0, 0), (P.CRANK_X + 0.008, 0, 0), 0.014, sides=16), g)
    x = -0.058                                      # chainring, inboard of the right arm
    part.add(geo.torus((x, 0, 0), (1, 0, 0), 0.106, 0.007, maj=64, minor=8), g)
    part.add(geo.torus((x, 0, 0), (1, 0, 0), 0.116, 0.0035, maj=64, minor=6), g)
    part.add(geo.cylinder((x - 0.004, 0, 0), (x + 0.004, 0, 0), 0.034, sides=24), g)
    for k in range(5):
        a = 2 * math.pi * k / 5 + math.pi
        part.add(geo.cylinder((x, 0.030 * math.sin(a), 0.030 * math.cos(a)),
                              (x, 0.104 * math.sin(a), 0.104 * math.cos(a)), 0.008, sides=8), g)
    return part, names


def build_pedal(mats):
    """Pedal in local coordinates around its axle; the foot rests on the +Z face."""
    T, names = table("gold", "ruby")
    part = blib.Part()
    part.add(geo.box((0, 0, 0), (0.048, 0.040, 0.009)), T["gold"], smooth=False)
    for y in (-0.040, 0.040):
        part.add(geo.cylinder((0, y - 0.004, 0), (0, y + 0.004, 0), 0.011, sides=12), T["ruby"])
    return part, names


def build_steer(mats):
    """Everything that turns with the handlebar, in world rest coordinates."""
    T, names = table("gold", "velvet", *GEMS, "lamp", "bulb0", "bulb1", "bulb2", "bulb3")
    part = blib.Part()
    bulb = Bulbs(part, T)
    g = T["gold"]

    def tube(a, b, r, sides=16):
        part.add(geo.cylinder(a, b, r, sides=sides), g)

    tube(P.HEAD_BOTTOM, P.BAR_CLAMP, 0.018)                               # steerer + stem
    tilt = blib.M(P.HEAD_BOTTOM, (P.STEER_TILT_DEG, 0, 0))
    part.add(geo.box((0, 0, 0), (0.058, 0.024, 0.015)),
             g, smooth=False, xf=tilt @ blib.M((0, 0, -0.020)))
    for side in (1, -1):
        leg = [(side * 0.050, -0.500, 0.722), (side * 0.058, -0.522, 0.600),
               (side * 0.060, -0.555, 0.470), (side * 0.060, -0.580, 0.345)]
        part.add(geo.tube(geo.catmull(leg, per_segment=6), 0.015, sides=12), g)
        tube((side * 0.046, *P.FRONT_AXLE[1:]), (side * 0.078, *P.FRONT_AXLE[1:]), 0.017)   # dropouts

    half = [P.GRIP_START, (0.170, -0.585, 1.040), (0.100, -0.605, 1.020), P.BAR_CLAMP]
    controls = half + [mirror(p) for p in reversed(half[:-1])]          # symmetric about the clamp
    part.add(geo.tube(geo.catmull(controls, per_segment=6), 0.013, sides=12), g)
    for side in (1, -1):
        start = (side * P.GRIP_START[0], P.GRIP_START[1], P.GRIP_START[2])
        end = (side * P.GRIP_END[0], P.GRIP_END[1], P.GRIP_END[2])
        part.add(geo.capsule(start, end, 0.021, 0.021, cap0=0.15, cap1=0.5, sides=16), T["velvet"])
        part.add(geo.ellipsoid(end, (0.024, 0.024, 0.024), seg=16, rings=8), g)
        axis = normalize(sub(end, start))
        tube(start, add(start, mul(axis, 0.014)), 0.025, 12)

    tube((0.0, -0.556, 0.862), (0.0, -0.590, 0.850), 0.010, 10)          # lamp bracket
    part.add(geo.cylinder((0.0, -0.584, 0.851), (0.0, -0.650, 0.845), 0.058, r1=0.064, sides=32), g)
    part.add(geo.cylinder((0.0, -0.6505, 0.845), (0.0, -0.657, 0.8447), 0.055, sides=32), T["lamp"])
    part.add(geo.torus((0.0, -0.6535, 0.845), (0.0, -1.0, -0.09), 0.0595, 0.0055, maj=48, minor=10), g)
    gem(part, T, (0.0, -0.560, 0.940), "sapphire", 0.02)

    add_fender(part, T, P.FRONT_AXLE, bulb, -112, 112, (-95, 95))
    return part, names

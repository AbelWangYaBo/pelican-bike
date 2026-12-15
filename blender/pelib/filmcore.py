"""Per-frame curves and geometry of the film's lightning, for the EEVEE render.

Pure Python, three.js coordinates, and the same frame timing as src/fx/lightning.js and
src/main.js in film mode, so the Blender film flashes on the same frames as the three.js
capture. Frame numbering: three.js frame index n (film time n / fps) is Blender frame n + 1.
"""
import math

from . import boltgen, film, params as P

FPS = P.FPS
DT = 1.0 / FPS
RESTRIKE = 0.11                      # seconds a stroke glows before the bolt is re-struck
RESTRIKES = 4
STROKE_FRAMES = math.ceil(RESTRIKE * FPS - 1e-9)   # frames per stroke: 4
CLOUD_JITTER = 5.0
WEIGHT = {"crown": 1.0, "ground": 0.85, "ring": 0.6}
LIGHT_CD = 1500                      # flash light of a stroke, as seen from 9 m or more
LIGHT_NEAR = 0.012
RING_BULBS = 288
ARC_SLOTS = 12
ARC_EVERY = 3                        # frames between re-draws of the arcs (0.08 s at 30 fps)
TRAIL_MAX_AGE = 0.85
TRAIL_SPACING = 0.14


def clamp(value, lo, hi):
    return min(hi, max(lo, value))


def jitter(seed):
    s = math.sin(seed * 12.9898) * 43758.5453
    return (s - math.floor(s)) * 2 - 1


def stroke_frame(strike):
    """three.js frame index on which the first stroke of `strike` appears."""
    return math.ceil(strike["t"] * FPS - 1e-9)


def pose_at(frame):
    return film.film_pose(frame / FPS, P.NOMINAL_SPEED, P.RING_RADIUS, P.WHEELBASE)


def plan_strokes(schedule, crown_at):
    """Every stroke of the film: when it is on screen, its bolt, its light and its brightness.

    `crown_at(n)` gives the crown's world position (three.js frame) at frame index n.
    """
    strokes = []
    for strike in schedule["strikes"]:
        first = stroke_frame(strike)
        target = film.strike_target(strike, pose_at(first), P.RING_RADIUS)
        for count in range(1, RESTRIKES + 1):
            frame = first + (count - 1) * STROKE_FRAMES
            rand = boltgen.mulberry32(strike["seed"] + count * 7919)
            end = list(crown_at(frame)) if strike["kind"] == "crown" else list(target)
            start = [end[0] + (rand() - 0.5) * CLOUD_JITTER, schedule["cloudHeight"],
                     end[2] + (rand() - 0.5) * CLOUD_JITTER]
            bolt = boltgen.make_bolt(rand, end, start, roughness=0.19, levels=6, branches=3)
            levels = []
            for step in range(STROKE_FRAMES):
                phase = step * DT / RESTRIKE
                pulse = (1.0 - phase) ** 0.45 if phase < 1.0 else 0.0
                flicker = 0.8 + 0.2 * math.sin(count * 37 + ((frame + step) / FPS) * 190)
                levels.append(pulse * flicker * WEIGHT[strike["kind"]] * 0.5 ** (count - 1))
            strokes.append({
                "kind": strike["kind"], "seed": strike["seed"], "count": count, "frame": frame,
                "bolt": bolt, "levels": levels, "impact": end, "first": count == 1,
                "light_at": bolt[0][math.floor(len(bolt[0]) * 0.3)],
            })
    return strokes


def curves(strokes, frames, camera_at):
    """Per frame index: (flash 0..~1, charge 0.35..1, flash light in candela).

    `camera_at(n)` gives the camera position (three.js frame) at frame index n; the light is
    softened when the camera is close to the bolt, as in the web scene.
    """
    flash, charge = 0.0, 0.35
    out = []
    for frame in range(frames):
        brightest, light_at = 0.0, None
        for stroke in strokes:
            if not stroke["frame"] <= frame < stroke["frame"] + STROKE_FRAMES:
                continue
            level = stroke["levels"][frame - stroke["frame"]]
            if level > brightest:
                brightest, light_at = level, stroke["light_at"]
            if stroke["first"] and stroke["kind"] == "crown" and stroke["frame"] == frame:
                charge = 1.0
        light = 0.0
        if light_at:
            viewer = camera_at(max(frame - 1, 0))
            distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(light_at, viewer)))
            light = LIGHT_CD * brightest * clamp(distance / 9.0, LIGHT_NEAR, 1.0)
        flash = max(brightest, flash * math.exp(-DT * 13))
        charge += (0.35 - charge) * (1 - math.exp(-DT / 0.9))
        out.append((flash, charge, light))
    return out


def ring_bulb(index, time, flash):
    phase = (index / RING_BULBS) * math.pi * 2 * 3 - time * 4.6
    glow = 0.5 + 3.0 * math.pow(0.5 + 0.5 * math.cos(phase), 16)
    return glow * (1 + flash * 2.2)


def bike_bulb(phase, time, flash):
    wave = 0.5 + 0.5 * math.cos((time * 2 - phase / 4) * math.pi * 2)
    return (0.8 + 2.8 * math.pow(wave, 5)) * (1 + flash * 2.2)


def flare(charge, time):
    hot = clamp((charge - 0.35) / 0.65, 0.0, 1.0)
    return hot * hot * (0.75 + 0.25 * math.sin(time * 80))


def trail(history, now, strength, crackle, wheel):
    """One electric trail behind a wheel. `history` = [(x, y, z, t), ...] oldest first.

    Returns (points, weights, radii factors): a jagged copy of the contact points that spreads
    out and fades with age, exactly like src/fx/trails.js.
    """
    count = len(history)
    points, weights, widths = [], [], []
    for k in range(count):
        x, y, z, t = history[k]
        age = min(1.0, (now - t) / TRAIL_MAX_AGE)
        previous, following = history[max(k - 1, 0)], history[min(k + 1, count - 1)]
        dx, dz = following[0] - previous[0], following[2] - previous[2]
        length = math.hypot(dx, dz) or 1.0
        spread = (0.02 + 0.14 * age) * (0.4 + 0.6 * strength)
        sideways = jitter(k * 17.31 + crackle * 1.37 + wheel * 101) * spread
        lift = jitter(k * 5.77 + crackle * 2.11 + wheel * 53) * spread * 0.5
        points.append([x + dz / length * sideways, y + lift, z - dx / length * sideways])
        weights.append(strength * (1 - age) ** 1.4)
        widths.append(0.6 + 0.8 * age)
    return points, weights, widths


class Sparks:
    """CPU particle pool with the behaviour of src/fx/sparks.js (positions in three.js frame)."""

    def __init__(self, count, rng):
        self.count, self.rng, self.cursor = count, rng, 0
        self.pos = [0.0, 0.0, -50.0] * count          # dead particles wait far under the floor
        self.vel = [0.0] * (3 * count)
        self.age = [1.0] * count
        self.life = [1.0] * count

    def _emit(self, x, y, z, vx, vy, vz, life):
        index = self.cursor
        self.cursor = (self.cursor + 1) % self.count
        at = index * 3
        self.pos[at:at + 3] = [x, y, z]
        self.vel[at:at + 3] = [vx, vy, vz]
        self.age[index], self.life[index] = 0.0, life

    def burst(self, point, count=420, speed=9.0):
        rng = self.rng
        for _ in range(count):
            azimuth = rng() * math.pi * 2
            up = 0.3 + 0.7 * rng()
            across = math.sqrt(1 - up * up)
            speed_here = speed * (0.3 + 0.7 * rng())
            self._emit(point[0], point[1] + 0.05, point[2], math.cos(azimuth) * across * speed_here, up * speed_here,
                       math.sin(azimuth) * across * speed_here, 0.8 + rng())

    def stream(self, point, back, amount):
        """Sparks ground off a wheel; emits about `amount` and returns how many."""
        rng, left, emitted = self.rng, amount, 0
        while left > 0:
            if left >= 1 or rng() < left:
                speed = 1.2 + 2.6 * rng()
                self._emit(point[0], point[1] + 0.03, point[2], back[0] * speed + (rng() - 0.5) * 2.4,
                           0.5 + 2.4 * rng(), back[2] * speed + (rng() - 0.5) * 2.4, 0.45 + 0.6 * rng())
                emitted += 1
            left -= 1
        return emitted

    def update(self, dt):
        drag = max(0.0, 1 - 1.4 * dt)
        pos, vel, age, life = self.pos, self.vel, self.age, self.life
        for index in range(self.count):
            if age[index] >= life[index]:
                continue
            age[index] += dt
            at = index * 3
            vel[at + 1] -= 9.81 * dt
            vel[at] *= drag
            vel[at + 1] *= drag
            vel[at + 2] *= drag
            pos[at] += vel[at] * dt
            pos[at + 1] += vel[at + 1] * dt
            pos[at + 2] += vel[at + 2] * dt
            if pos[at + 1] < 0.02:                      # bounce on the marble
                pos[at + 1] = 0.02
                vel[at + 1] *= -0.35
                vel[at] *= 0.6
                vel[at + 2] *= 0.6

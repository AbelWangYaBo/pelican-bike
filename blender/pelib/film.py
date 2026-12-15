"""Film math, the Blender-side twin of ``src/film.js``.

Reads the same public/film.json and turns it into the same rider poses, camera poses, strike
targets and thunder cues, so the EEVEE render shoots the same film as the three.js capture.
Vectors use three.js axes here (x right, y up, z out of the opening camera); convert to Blender
axes at the boundary with ``to_blender``. Pure Python, no bpy.
"""
import json
import math
from pathlib import Path

G = 9.81


def load_schedule(root):
    return json.loads((Path(root) / "public" / "film.json").read_text())


def to_blender(p):
    """three.js (x, y, z) -> Blender (x, y, z) = (x, -z, y)."""
    return (p[0], -p[2], p[1])


def clamp(value, lo, hi):
    return min(hi, max(lo, value))


def film_pose(t, nominal_speed, ring_radius, wheelbase, lean_scale=0.6, lean_max_deg=25.0):
    """Exact pose on the ring at film time ``t`` (counter-clockwise, constant speed)."""
    phi = nominal_speed * t / ring_radius
    lean = clamp(math.atan(nominal_speed * (nominal_speed / ring_radius) / G) * lean_scale,
                 -math.radians(lean_max_deg), math.radians(lean_max_deg))
    return {"x": ring_radius * math.sin(phi), "z": ring_radius * math.cos(phi), "heading": phi + math.pi / 2,
            "speed": nominal_speed, "steer": math.atan(wheelbase / ring_radius), "lean": lean}


def shot_at(schedule, t):
    for shot in schedule["shots"]:
        if t < shot["end"]:
            return shot
    return schedule["shots"][-1]


def strike_target(strike, pose, ring_radius):
    if strike["kind"] == "crown":
        return None
    if strike["kind"] == "ring":
        return [ring_radius * math.sin(strike["angle"]), 0.0, ring_radius * math.cos(strike["angle"])]
    fx, fz = math.sin(pose["heading"]), math.cos(pose["heading"])
    lx, lz = math.cos(pose["heading"]), -math.sin(pose["heading"])
    return [pose["x"] + fx * strike["ahead"] + lx * strike["side"], 0.0,
            pose["z"] + fz * strike["ahead"] + lz * strike["side"]]


def camera_pose(schedule, shot, t, pose):
    u = clamp((t - shot["start"]) / (shot["end"] - shot["start"]), 0.0, 1.0)
    fx, fz = math.sin(pose["heading"]), math.cos(pose["heading"])
    lx, lz = math.cos(pose["heading"]), -math.sin(pose["heading"])

    def at(forward, left, up):
        return [pose["x"] + fx * forward + lx * left, up, pose["z"] + fz * forward + lz * left]

    def span(value, k):          # a number, or [from, to] interpolated across the shot
        return value[0] + (value[1] - value[0]) * k if isinstance(value, list) else value

    rider = [pose["x"], 1.0, pose["z"]]
    name = shot["name"]
    if name == "crane":
        return {"position": [shot["world"][0], shot["world"][1] - shot["drop"] * u, shot["world"][2]],
                "target": rider, "fov": shot["fov"]}
    if name == "chase":
        return {"position": at(-shot["back"], span(shot["left"], u), shot["up"]),
                "target": at(*shot["look"]), "fov": shot["fov"]}
    if name == "closeup":
        return {"position": at(span(shot["front"], u), shot["left"], shot["up"]),
                "target": at(*shot["look"]), "fov": shot["fov"]}
    if name == "pullback":
        k = u * u * (3 - 2 * u)
        to = next(other for other in schedule["shots"] if other["name"] == shot["to"])
        start = at(shot["front"], shot["left"], shot["up"])
        return {"position": [v + (w - v) * k for v, w in zip(start, to["world"])],
                "target": rider, "fov": span(shot["fov"], k)}
    raise ValueError(f'film.json: unknown shot "{name}"')


def thunder_for(strike, position, listener):
    distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(position, listener)))
    return {"variant": strike["seed"] % 4, "delay": 0.1 + distance / 150,
            "gain": clamp(1.1 - distance / 40, 0.35, 1.0)}

"""Write tests/fixtures/bolts.json from the reference generator.

    pnpm fixtures

tests/boltgen.test.mjs checks the JavaScript port against these vectors.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pelib import boltgen  # noqa: E402

CASES = [
    {"seed": 1, "start": [0, 14, 0], "end": [2, 0, 1], "opts": {}},
    {"seed": 42, "start": [-3, 12, 4], "end": [0.5, 1.9, -0.2], "opts": {"roughness": 0.3, "levels": 5, "branches": 4}},
    {"seed": 777, "start": [4, 10, -6], "end": [6.1, 0, 0], "opts": {"roughness": 0.18, "levels": 7, "branches": 2}},
    # arc scale: a short bolt between two points on the bike
    {"seed": 20261215, "start": [0, 1.9, 0], "end": [0.6, 0.3, 0.4], "opts": {"roughness": 0.4, "levels": 4, "branches": 3}},
]
RNG_SEEDS = (0, 1, 42, 123456789, 4294967295)


def main():
    bolts = []
    for case in CASES:
        lines = boltgen.make_bolt(boltgen.mulberry32(case["seed"]), case["start"], case["end"], **case["opts"])
        bolts.append({**case, "lines": lines})
    rng = []
    for seed in RNG_SEEDS:
        rand = boltgen.mulberry32(seed)
        rng.append({"seed": seed, "values": [rand() for _ in range(8)]})
    out = ROOT / "tests" / "fixtures" / "bolts.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"rng": rng, "bolts": bolts}))
    print(f"FIXTURES OK {out.relative_to(ROOT)}: {len(bolts)} bolts, {len(rng)} rng streams")


def export_film():
    """Camera and strike targets every quarter second, for the JS parity test."""
    from pelib import film, params as P

    schedule = film.load_schedule(ROOT)
    samples = []
    for i in range(round(schedule["duration"] * 4) + 1):
        t = i / 4
        pose = film.film_pose(t, P.NOMINAL_SPEED, P.RING_RADIUS, P.WHEELBASE)
        shot = film.shot_at(schedule, t)
        cam = film.camera_pose(schedule, shot, t, pose)
        samples.append({"t": t, "shot": shot["name"], "position": cam["position"],
                        "target": cam["target"], "fov": cam["fov"]})
    targets = [film.strike_target(s, film.film_pose(s["t"], P.NOMINAL_SPEED, P.RING_RADIUS, P.WHEELBASE),
                                  P.RING_RADIUS) for s in schedule["strikes"]]
    out = ROOT / "tests" / "fixtures" / "film.json"
    out.write_text(json.dumps({"samples": samples, "targets": targets}))
    print(f"FIXTURES OK {out.relative_to(ROOT)}: {len(samples)} camera samples, {len(targets)} strike targets")


main()
export_film()

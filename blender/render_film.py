"""Render the EEVEE film scene to frames.

    node scripts/blender.mjs render_film.py --blend data/asset/pelican-film.blend -- --out data/frames-blender
    node scripts/blender.mjs render_film.py --blend data/asset/pelican-film.blend -- --stills 37,136,272 --scale 50 --out data/test-blender

Options: --out <dir>   --from <frame>  --to <frame>   --scale <percent>   --samples <n>
         --view <colour transform>    --stills <frame,frame,...>  single frames instead of the film
Frames that already exist in --out are kept, so an interrupted render resumes where it stopped.
Rendered shot by shot: the first frame after a cut is a still without motion blur.
"""
import json
import math
import sys
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]


def parse(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    out = {"out": None, "from": None, "to": None, "scale": 100, "samples": None, "view": None, "stills": None}
    for index, name in enumerate(args):
        if name == "--out":
            out["out"] = args[index + 1]
        elif name == "--from":
            out["from"] = int(args[index + 1])
        elif name == "--to":
            out["to"] = int(args[index + 1])
        elif name == "--scale":
            out["scale"] = int(args[index + 1])
        elif name == "--samples":
            out["samples"] = int(args[index + 1])
        elif name == "--view":
            out["view"] = args[index + 1]
        elif name == "--stills":
            out["stills"] = [int(value) for value in args[index + 1].split(",")]
    if not out["out"]:
        raise SystemExit("usage: render_film.py -- --out <dir> [--from f] [--to f] [--scale %] [--samples n] [--stills f,f]")
    return out


def main():
    options = parse(sys.argv)
    scene = bpy.context.scene
    out = (ROOT / options["out"]).resolve()
    out.mkdir(parents=True, exist_ok=True)

    render = scene.render
    render.resolution_percentage = options["scale"]
    render.image_settings.media_type = "IMAGE"
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "8"
    render.image_settings.compression = 15
    render.use_file_extension = True
    render.use_overwrite = False            # resume: frames already on disk are left alone
    render.use_placeholder = False
    render.use_sequencer = False
    if options["samples"]:
        scene.eevee.taa_render_samples = options["samples"]
    if options["view"]:
        scene.view_settings.view_transform = options["view"]

    started = time.time()
    schedule = json.loads((ROOT / "public" / "film.json").read_text())
    if options["stills"]:
        for frame in options["stills"]:
            render.use_motion_blur = frame not in shot_starts(schedule)   # same rule as the film
            scene.frame_set(frame)
            render.filepath = str(out / f"{frame:04d}.png")
            bpy.ops.render.render(write_still=True)
            print(f"RENDERED frame {frame} ({time.time() - started:.1f} s in)")
    else:
        render_shots(scene, out, options["from"], options["to"], started, schedule)
    count = len(list(out.glob("*.png")))
    print(f"RENDER OK: {count} frames in {out.relative_to(ROOT)}, {time.time() - started:.0f} s")


def shot_starts(schedule):
    """First frame of every shot (three.js frame index n sits on Blender frame n + 1)."""
    fps = schedule["fps"]
    return [math.ceil(shot["start"] * fps - 1e-9) + 1 for shot in schedule["shots"]]


def render_shots(scene, out, first, last, started, schedule):
    """Render shot by shot. A cut is instantaneous, but motion blur would smear the first frame
    of a shot by interpolating the camera between the old position and the new one, so that one
    frame is rendered as a still with motion blur off; the rest of the shot runs as an animation."""
    render = scene.render
    starts = shot_starts(schedule)
    end = last or scene.frame_end            # read it once: each shot narrows scene.frame_end
    for index, start in enumerate(starts):
        stop = starts[index + 1] - 1 if index + 1 < len(starts) else end
        start, stop = max(start, first or 1), min(stop, end)
        if start > stop:
            continue
        render.use_motion_blur = False
        scene.frame_set(start)
        render.filepath = str(out / f"{start:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"SHOT {schedule['shots'][index]['name']}: frame {start} (cut, no motion blur), {time.time() - started:.0f} s in")
        if stop > start:
            render.use_motion_blur = True
            scene.frame_start, scene.frame_end = start + 1, stop
            render.filepath = f"{out}/"
            bpy.ops.render.render(animation=True)
            print(f"SHOT {schedule['shots'][index]['name']}: frames {start + 1}-{stop} done, {time.time() - started:.0f} s in")


main()

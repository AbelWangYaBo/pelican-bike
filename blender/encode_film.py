"""Encode a frame sequence into the film, with its thunder (Blender sequencer + FFmpeg).

    node scripts/blender.mjs encode_film.py -- --frames data/frames-threejs --out data/out/threejs
    node scripts/blender.mjs encode_film.py -- --frames data/frames-blender --out data/out/blender

Both pipelines end here. The frames are finished, display-referred images, so this pass only
lines them up, lays the thunder clips where the schedule says (the same cues the web app
computes: thunder_for) and encodes H.264 + AAC. Thunder is mixed at 0.8 so overlapping
strikes cannot clip.
"""
import math
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pelib import film, params as P  # noqa: E402

CROWN_LOCAL = (0.345, 1.98)            # where the bolt meets the crown: forward, up (metres, from the bike's origin)
STRIKE_WEIGHT = {"crown": 1.0, "ground": 0.85, "ring": 0.6}
MIX = 0.8


def parse(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    out = {"frames": None, "out": None}
    for index, name in enumerate(args):
        if name == "--frames":
            out["frames"] = Path(args[index + 1])
        if name == "--out":
            out["out"] = Path(args[index + 1])
    if not out["frames"] or not out["out"]:
        raise SystemExit("usage: encode_film.py -- --frames <dir> --out <file without extension>")
    return Path(ROOT / out["frames"]), ROOT / out["out"]


def crown_position(pose):
    """three.js-frame world position of the crown for a rider at `pose`."""
    forward, up = CROWN_LOCAL
    return [pose["x"] + math.sin(pose["heading"]) * forward, up,
            pose["z"] + math.cos(pose["heading"]) * forward]


def main():
    frames_dir, target = parse(sys.argv)
    schedule = film.load_schedule(ROOT)
    files = sorted(p for p in frames_dir.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    if not files:
        raise SystemExit(f"no frames in {frames_dir}")
    fps = schedule["fps"]
    expected = round(schedule["duration"] * fps)
    print(f"ENCODE {len(files)} frames from {frames_dir.relative_to(ROOT)} (schedule: {expected})")

    scene = bpy.data.scenes.new("edit")
    scene.render.fps = fps
    scene.render.resolution_x, scene.render.resolution_y = schedule["width"], schedule["height"]
    scene.render.resolution_percentage = 100
    scene.frame_start, scene.frame_end = 1, len(files)
    scene.view_settings.view_transform = "Standard"        # frames are already graded
    editor = scene.sequence_editor_create()

    picture = editor.strips.new_image("film", str(files[0]), channel=1, frame_start=1)
    for path in files[1:]:
        picture.elements.append(path.name)
    picture.colorspace_settings.name = "sRGB"

    for index, strike in enumerate(schedule["strikes"]):
        pose = film.film_pose(strike["t"], P.NOMINAL_SPEED, P.RING_RADIUS, P.WHEELBASE)
        camera = film.camera_pose(schedule, film.shot_at(schedule, strike["t"]), strike["t"], pose)
        position = crown_position(pose) if strike["kind"] == "crown" else film.strike_target(strike, pose, P.RING_RADIUS)
        cue = film.thunder_for(strike, position, camera["position"])
        variant = strike["seed"] % 2 if strike["kind"] == "crown" else 3 if strike["kind"] == "ring" else cue["variant"]
        start = 1 + round((strike["t"] + cue["delay"]) * fps)
        sound = editor.strips.new_sound(f"thunder_{index}_{strike['kind']}", str(ROOT / "public" / "audio" / f"thunder_{variant}.wav"),
                                        channel=2 + index, frame_start=start)
        sound.volume = cue["gain"] * STRIKE_WEIGHT[strike["kind"]] * MIX
        print(f"  t={strike['t']:>5} {strike['kind']:<6} -> thunder_{variant} at frame {start}, volume {sound.volume:.2f}")

    scene.render.image_settings.media_type = "VIDEO"      # Blender 5: video is a media type of its own
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.gopsize = fps * 2
    scene.render.ffmpeg.audio_codec = "AAC"
    scene.render.ffmpeg.audio_bitrate = 192
    scene.render.ffmpeg.audio_mixrate = 44100
    scene.render.ffmpeg.audio_channels = "STEREO"
    scene.render.use_sequencer = True
    scene.render.filepath = str(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(animation=True, scene=scene.name)
    # Blender stamps the frame range onto the file name: bring it back to the requested one.
    final = target.with_suffix(".mp4")
    for made in sorted(target.parent.glob(f"{target.name}*.mp4")):
        if made != final:
            made.replace(final)
    if not final.exists():
        raise SystemExit(f"nothing was written for {target}")
    print(f"ENCODE OK {final.relative_to(ROOT)} {final.stat().st_size // 1024} KB, {len(files)} frames, "
          f"{len(schedule['strikes'])} thunder strips")


main()

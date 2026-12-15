"""Render look-dev contact sheets of the asset (model check, not the film look).

    node scripts/blender.mjs preview_asset.py --blend data/asset/pelican-bike.blend

Writes data/previews/views.png (six camera angles) and data/previews/pedal.png (side view
across the ride loop) at 640x480 per tile.
"""
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "previews"
TILE = (640, 480)

VIEWS = [  # name, camera position, look-at target, focal length (mm)
    ("hero_34", (2.9, -3.3, 1.8), (0.0, 0.0, 1.0), 45),
    ("side_L", (4.2, -0.05, 1.0), (0.0, 0.05, 1.0), 45),
    ("front", (0.6, -4.2, 1.3), (0.0, -0.10, 1.05), 45),
    ("face", (1.0, -1.95, 1.85), (0.0, -0.40, 1.72), 55),
    ("rear_34", (2.6, 3.2, 1.9), (0.0, 0.15, 1.0), 45),
    ("low_front", (2.0, -2.9, 0.45), (0.0, -0.10, 0.85), 45),
]
PEDAL_FRAMES = (1, 7, 13, 19)


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def studio(scene):
    mesh = bpy.data.meshes.new("preview_floor")
    mesh.from_pydata([(-8, -8, 0), (8, -8, 0), (8, 8, 0), (-8, 8, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    floor = bpy.data.objects.new("preview_floor", mesh)
    scene.collection.objects.link(floor)
    mat = bpy.data.materials.new("preview_floor")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.16, 0.17, 1.0)
    mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
    mesh.materials.append(mat)

    for name, pos, energy, size in (("key", (2.5, -3.0, 3.5), 900, 3.0), ("fill", (-3.5, -2.0, 2.2), 300, 4.0),
                                    ("rim", (-1.0, 3.5, 3.2), 700, 2.0)):
        light = bpy.data.lights.new("preview_" + name, "AREA")
        light.energy, light.size = energy, size
        ob = bpy.data.objects.new("preview_" + name, light)
        ob.location = pos
        scene.collection.objects.link(ob)
        aim(ob, (0.0, 0.0, 1.0))
    world = bpy.data.worlds.new("preview_world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.045, 0.045, 0.055, 1.0)
    scene.world = world

    cam = bpy.data.objects.new("preview_cam", bpy.data.cameras.new("preview_cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def render(scene, cam, path, pos, target, lens):
    cam.location = pos
    aim(cam, target)
    cam.data.lens = lens
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def sheet(paths, out_path, cols):
    """Tile rendered PNGs into one contact sheet."""
    rows = math.ceil(len(paths) / cols)
    w, h = TILE
    canvas = np.ones((rows * h, cols * w, 4), dtype=np.float32)
    for index, path in enumerate(paths):
        img = bpy.data.images.load(str(path))
        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        r, c = divmod(index, cols)
        canvas[r * h:(r + 1) * h, c * w:(c + 1) * w] = buf.reshape(h, w, 4)
        bpy.data.images.remove(img)
    out = bpy.data.images.new("sheet", cols * w, rows * h, alpha=True)
    out.pixels.foreach_set(canvas.ravel())
    out.filepath_raw = str(out_path)
    out.file_format = "PNG"
    out.save()


def main():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24
    scene.render.resolution_x, scene.render.resolution_y = TILE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    OUT.mkdir(parents=True, exist_ok=True)
    cam = studio(scene)

    scene.frame_set(1)
    paths = []
    for name, pos, target, lens in VIEWS:
        path = OUT / f"{name}.png"
        render(scene, cam, path, pos, target, lens)
        paths.append(path)
    sheet(paths, OUT / "views.png", 3)

    paths = []
    for frame in PEDAL_FRAMES:
        scene.frame_set(frame)
        path = OUT / f"pedal_{frame:02d}.png"
        render(scene, cam, path, *VIEWS[1][1:])
        paths.append(path)
    sheet(paths, OUT / "pedal.png", 2)
    print("PREVIEW OK", sorted(p.name for p in OUT.glob("*.png")))


main()

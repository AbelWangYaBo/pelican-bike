"""Build the EEVEE film scene from the asset: ride path, camera shots, stage, lightning,
trails, arcs, sparks, lights and grading, all keyed per frame from the same public/film.json
the three.js capture reads.

    node scripts/blender.mjs build_film.py --blend data/asset/pelican-bike.blend
    node scripts/blender.mjs render_film.py --blend data/asset/pelican-film.blend

Writes data/asset/pelican-film.blend. Effect maths runs in three.js coordinates, exactly like
the web scene (see pelib/filmcore.py), and is converted to Blender's (x, y, z) = (x, -z, y)
where objects are placed.
"""
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pelib import blib, boltgen, film, filmcore, filmstage, geo, params as P  # noqa: E402

FPS = P.FPS
DT = 1.0 / FPS
ANCHORS = ["loc_crown", "loc_beak_tip", "loc_grip_L", "loc_grip_R", "loc_hub_front", "loc_hub_rear",
           "loc_lamp", "loc_back", "loc_pedal_L", "loc_pedal_R", "loc_head"]
# (radius, emission strength, edge power, colour): a thin white core, a glow, a wide faint halo
TRAIL_LAYERS = ((0.024, 2.5, 0.0, (1.0, 1.0, 1.0)), (0.085, 0.5, 1.8, (0.65, 0.82, 1.0)),
                (0.2, 0.14, 3.0, (0.38, 0.52, 1.0)))
# Arcs kink every few centimetres: a wide tube around them folds through itself and shows as
# slabs, so they stay slender and the bloom supplies the halo.
ARC_LAYERS = ((0.009, 6.0, 0.0, (1.0, 1.0, 1.0)), (0.028, 1.4, 1.6, (0.6, 0.8, 1.0)))
STRIKE_LAYERS = ((0.03, 9.0, 0.0, (1.0, 1.0, 1.0)), (0.08, 1.3, 1.5, (0.7, 0.83, 1.0)),
                 (0.19, 0.42, 2.8, (0.4, 0.55, 1.0)))
LAMP_DIR = Vector((0.0, -0.878, -0.479))   # headlamp: forward and 28.6 degrees down, in the steer node's frame
LAMP_CD = 240
SPARK_COUNT = 3000
WATTS_PER_CD = 4 * math.pi               # Blender lights are in watts, three.js in candela
BLOOM = {"Type": "Bloom", "Quality": "High", "Threshold": 1.6, "Smoothness": 0.3, "Strength": 0.5,
         "Size": 0.7, "Clamp": True, "Maximum": 8.0}
# Fill the side of the rider that faces the camera. The web scene gets this from its environment
# map; here two soft spots stand in for it. They do not light the haze (volume_factor 0).
FILL_TOP_CD = 73.0                        # 0.9 W/m2 from 9 m above
FILL_CAMERA_CD = 40.0                     # 0.6 W/m2 from about 8 m, on the camera's side


def B(point):
    """three.js -> Blender axes."""
    return (point[0], -point[2], point[1])


def three(vector):
    """Blender Vector -> three.js tuple."""
    return (vector.x, vector.z, -vector.y)


# ------------------------------------------------------------------ the rider and its path

def loop_ride():
    """The ride loop is keyed on frames 1..75 of the asset: repeat it for the whole film."""
    count = 0
    for owner in list(bpy.data.objects) + list(bpy.data.shape_keys):
        for curve in blib.fcurves_of(owner):
            if not any(mod.type == "CYCLES" for mod in curve.modifiers):
                cycle = curve.modifiers.new("CYCLES")
                cycle.mode_before = cycle.mode_after = "REPEAT"
                count += 1
    print(f"ride loop repeated on {count} curves")


def key_ride(objects, frames):
    root, steer = objects["root"], objects["steer"]
    # lean sits where the bike meets the floor and carries everything that rides with it, so the
    # bike rolls about its own tyre line (as in the web scene). A pivot at the world origin would
    # swing the whole bike up or down by metres depending on where it is on the ring.
    lean = blib.make_empty("lean", blib.M(), root)
    for child in list(root.children):
        if child is not lean:
            child.parent = lean                           # root is at the origin: local transforms stay valid
    rest = steer.rotation_euler.to_quaternion()
    steer.rotation_mode = "QUATERNION"
    for frame in range(1, frames + 1):
        pose = filmcore.pose_at(frame - 1)
        root.location = (pose["x"], -pose["z"], 0.0)
        root.rotation_euler = (0.0, 0.0, pose["heading"])
        root.keyframe_insert("location", frame=frame)
        root.keyframe_insert("rotation_euler", frame=frame)
        lean.rotation_euler = (0.0, pose["lean"], 0.0)      # leaning left = +rotation about the forward axis        lean.keyframe_insert("rotation_euler", frame=frame)
        steer.rotation_quaternion = rest @ Quaternion((0, 0, 1), pose["steer"])   # about the steering axis
        steer.keyframe_insert("rotation_quaternion", frame=frame)
    return lean


def sample_rider(objects, lean, frames):
    """Per frame (three.js frame index): crown position, wheel contact points, arc anchors in
    the leaning frame. Taken while the scene is still small: frame_set gets slower with size."""
    crown, hubs, anchors = [], [], []
    drop = Vector((0.0, 0.0, -P.WHEEL_R))
    for n in range(frames):
        bpy.context.scene.frame_set(n + 1)
        crown.append(three(objects["loc_crown"].matrix_world.translation))
        hubs.append([three(objects[name].matrix_world.translation + drop)
                     for name in ("loc_hub_front", "loc_hub_rear")])
        to_lean = lean.matrix_world.inverted()
        anchors.append([three(to_lean @ objects[name].matrix_world.translation) for name in ANCHORS])
    return crown, hubs, anchors


# ------------------------------------------------------------------ camera and lights

def camera_path(schedule, frames):
    return [film.camera_pose(schedule, film.shot_at(schedule, n / FPS), n / FPS, filmcore.pose_at(n))
            for n in range(frames)]


def build_camera():
    data = bpy.data.cameras.new("film_cam")
    data.sensor_fit, data.sensor_width, data.clip_end = "HORIZONTAL", 36.0, 800.0
    data.dof.aperture_fstop = 8.0             # close-up: face sharp, bulbs behind turned to bokeh
    data.dof.focus_object = bpy.data.objects["loc_head"]
    data.dof.use_dof = False
    cam = bpy.data.objects.new("film_cam", data)
    cam.rotation_mode = "QUATERNION"
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    return cam


def build_lights(objects):
    def spot(name, color, candela, position, angle, blend, shadow, haze=1.0):
        data = bpy.data.lights.new(name, "SPOT")
        data.color, data.energy = color, candela * WATTS_PER_CD
        data.spot_size, data.spot_blend, data.use_shadow = angle * 2, blend, shadow
        data.shadow_soft_size = 0.5
        data.volume_factor = haze
        ob = bpy.data.objects.new(name, data)
        ob.location = position
        ob.rotation_mode = "QUATERNION"
        bpy.context.scene.collection.objects.link(ob)
        return ob

    key = spot("key_spot", blib.rgb("#FFE4B8"), 380.0, (3.5, -2.5, 13.5), 0.21, 0.55, True)
    rim = spot("rim_spot", blib.rgb("#9A86FF"), 280.0, (-5.0, 4.0, 12.5), 0.26, 0.6, False)
    fill_top = spot("fill_top", (1.0, 0.96, 0.9), FILL_TOP_CD, (0.0, 0.0, 9.0), 0.5, 1.0, False, haze=0.0)
    fill_camera = spot("fill_camera", (0.8, 0.85, 1.0), FILL_CAMERA_CD, (0.0, -8.0, 5.0), 0.4, 1.0, False, haze=0.0)

    data = bpy.data.lights.new("lightning", "POINT")
    data.color, data.energy, data.shadow_soft_size = blib.rgb("#CFE0FF"), 0.0, 1.0
    flash = bpy.data.objects.new("lightning", data)
    bpy.context.scene.collection.objects.link(flash)

    data = bpy.data.lights.new("headlamp", "SPOT")
    data.color, data.spot_size, data.spot_blend = blib.rgb("#FFD9A0"), 0.84, 0.75
    data.use_shadow, data.volume_factor = False, 0.6
    head = bpy.data.objects.new("headlamp", data)
    head.rotation_mode = "QUATERNION"
    bpy.context.scene.collection.objects.link(head)
    head.parent = objects["steer"]                       # the lamp rides on the steering assembly
    head.location = objects["loc_lamp"].location
    head.rotation_quaternion = Vector((0.0, 0.0, -1.0)).rotation_difference(LAMP_DIR)
    return key, rim, flash, head, fill_top, fill_camera


def reflection_probe():
    """An exact mirror for the floor (EEVEE's planar reflection probe)."""
    probe = bpy.data.lightprobes.new("floor_reflection", "PLANE")
    ob = bpy.data.objects.new("floor_reflection", probe)
    ob.scale = (40.0, 40.0, 1.0)
    bpy.context.scene.collection.objects.link(ob)


def aim(ob, target):
    ob.rotation_quaternion = (Vector(target) - ob.location).to_track_quat("-Z", "Y")


# ------------------------------------------------------------------ lightning

def in_blender(points):
    return [B(point) for point in points]


def build_strokes(strokes, frames):
    """One object per stroke (main bolt + branches, in three glow layers), on screen 4 frames."""
    for stroke in strokes:
        lines = [(stroke["bolt"][0], lambda t: 0.8 + 0.5 * t, 1.0)]
        lines += [(branch, lambda t: 1 - 0.7 * t, 0.5) for branch in stroke["bolt"][1:]]
        ob = filmstage.tube_object(f"stroke_{stroke['seed']}_{stroke['count']}",
                                   [(in_blender(points), taper, weight) for points, taper, weight in lines], STRIKE_LAYERS)
        first = stroke["frame"] + 1
        filmstage.visible_only(ob, first, first + filmcore.STROKE_FRAMES - 1, frames)
        for slot, (_, strength, _, _) in zip(ob.material_slots, STRIKE_LAYERS):
            tree = slot.material.node_tree
            socket = tree.nodes["strength"].outputs[0]
            for step, level in enumerate(stroke["levels"]):
                socket.default_value = strength * level
                socket.keyframe_insert("default_value", frame=first + step)
            filmstage.set_interpolation(tree, "LINEAR")


def build_arcs(lean, anchors, track, frames):
    """Arcs crawling over the bike, redrawn every 3 frames like in the web scene."""
    rng = boltgen.mulberry32(1312)
    materials = [filmstage.glow_material(f"arc_{layer}", color, strength, power, vertex_weight=True)[0]
                 for layer, (radius, strength, power, color) in enumerate(ARC_LAYERS)]
    for n in range(0, frames, filmcore.ARC_EVERY):
        charge, time = track[n][1], n / FPS
        local = anchors[n]
        for slot in range(filmcore.ARC_SLOTS):
            if rng() > 0.25 + 0.75 * charge:
                continue
            a = int(rng() * len(local))
            b = int(rng() * (len(local) - 1))
            if b >= a:
                b += 1
            bolt = boltgen.make_bolt(rng, local[a], local[b], roughness=0.34, levels=4, branches=1, branch_ratio=0.3)
            phase = rng() * 6.28
            flicker = charge * (0.55 + 0.45 * math.sin(time * 120 + slot * 2.1 + phase))
            lines = [(bolt[0], lambda t: 1.0, flicker)]
            lines += [(branch, lambda t: 1 - 0.6 * t, flicker * 0.45) for branch in bolt[1:]]
            ob = filmstage.tube_object(f"arc_{n:03d}_{slot:02d}",
                                       [(in_blender(points), taper, weight) for points, taper, weight in lines],
                                       ARC_LAYERS, materials=materials, parent=lean)
            filmstage.visible_only(ob, n + 1, n + filmcore.ARC_EVERY, frames)


def build_trails(hubs, frames):
    """The electric streak behind each wheel: one object per wheel per frame."""
    materials = [filmstage.glow_material(f"trail_{layer}", color, strength, power, vertex_weight=True)[0]
                 for layer, (radius, strength, power, color) in enumerate(TRAIL_LAYERS)]
    for wheel in range(2):
        history = []
        for n in range(frames):
            time = n / FPS
            x, _, z = hubs[n][wheel]
            if not history or math.hypot(x - history[-1][0], z - history[-1][2]) >= filmcore.TRAIL_SPACING:
                history.append([x, 0.04, z, time])
            else:
                history[-1][3] = time
            while history and time - history[0][3] > filmcore.TRAIL_MAX_AGE:
                history.pop(0)
            points, weights, widths = filmcore.trail(history, time, 1.0, math.floor(time / 0.05), wheel)
            if len(points) < 2:
                continue
            last = len(points) - 1

            def along(table):
                return lambda t: table[min(last, int(t * len(table)))]

            ob = filmstage.tube_object(f"trail_{wheel}_{n:03d}",
                                       [(in_blender(points), along(widths), along(weights))],
                                       TRAIL_LAYERS, materials=materials)
            filmstage.visible_only(ob, n + 1, n + 1, frames)


def simulate_sparks(strokes, hubs, frames):
    """The web scene's particle pool, frame by frame. Returns positions per frame (three.js axes)."""
    sparks = filmcore.Sparks(SPARK_COUNT, boltgen.mulberry32(9001))
    tracks = np.empty((frames, SPARK_COUNT * 3), dtype=np.float32)
    debt = 0.0
    for n in range(frames):
        for stroke in strokes:
            if stroke["first"] and stroke["frame"] == n:
                if stroke["kind"] == "crown":
                    sparks.burst(stroke["impact"], 160, 4.5)
                else:
                    sparks.burst(stroke["impact"], 420, 9.0)
        pose = filmcore.pose_at(n)
        back = (-math.sin(pose["heading"]), 0.0, -math.cos(pose["heading"]))
        debt += (110.0 * pose["speed"] / P.NOMINAL_SPEED) * DT * 2
        debt -= sparks.stream(hubs[n][0], back, debt / 2)
        debt -= sparks.stream(hubs[n][1], back, debt / 2)
        sparks.update(DT)
        tracks[n] = sparks.pos
    return tracks


def build_sparks(tracks, frames):
    """The particles as one mesh with a shape key per frame, drawn through vertex instancing."""
    mesh = bpy.data.meshes.new("sparks")
    mesh.from_pydata([(0.0, 0.0, -50.0)] * SPARK_COUNT, [], [])
    mesh.update()
    holder = bpy.data.objects.new("sparks", mesh)
    bpy.context.scene.collection.objects.link(holder)
    holder.instance_type = "VERTS"
    holder.show_instancer_for_render = False
    holder.show_instancer_for_viewport = False
    part = blib.Part()
    part.add(geo.ellipsoid((0, 0, 0), (0.014,) * 3, seg=8, rings=6), 0)
    material, _ = filmstage.glow_material("spark", (1.0, 0.72, 0.35), 8.0, solid=True)
    dot = blib.make_object("spark_dot", part, [material], blib.M())
    dot.parent = holder

    holder.shape_key_add(name="Basis", from_mix=False)
    placed = tracks.reshape(frames, SPARK_COUNT, 3)[:, :, [0, 2, 1]] * np.array([1.0, -1.0, 1.0], np.float32)
    keys = holder.data.shape_keys.key_blocks
    for n in range(frames):
        key = holder.shape_key_add(name=f"f{n + 1:03d}", from_mix=False)
        key.data.foreach_set("co", placed[n].ravel())
        block = keys[key.name]
        for frame, value in ((n, 0.0), (n + 1, 1.0), (n + 2, 0.0)):    # linear between frames
            if frame >= 1:
                block.value = value
                block.keyframe_insert("value", frame=frame)


# ------------------------------------------------------------------ per-frame keys and settings

def brightest_light(strokes, n):
    best, at = 0.0, (0.0, 0.0, 0.0)
    for stroke in strokes:
        if stroke["frame"] <= n < stroke["frame"] + filmcore.STROKE_FRAMES:
            level = stroke["levels"][n - stroke["frame"]]
            if level > best:
                best, at = level, stroke["light_at"]
    return at


def emission_socket(material):
    return bpy.data.materials[material].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]


def key_frames(scene, schedule, strokes, track, camera, parts, veil, frames):
    """Flash, charge, bulbs, lights, sky, exposure and the camera, frame by frame."""
    cam, key, rim, flash, head = parts["camera"], parts["key"], parts["rim"], parts["flash"], parts["head"]
    fill_top, fill_camera = parts["fill_top"], parts["fill_camera"]
    sky, bulb_sockets = parts["sky"], parts["bulbs"]
    cloud = schedule["cloudHeight"]
    rng = boltgen.mulberry32(4242)              # Blender's own randomness for the flicker in the clouds
    gems = [emission_socket(name) for name in ("ruby", "sapphire", "emerald")]
    lens = emission_socket("lamp")
    bike = [emission_socket(f"bulb{index}") for index in range(4)]
    ambient, flash_from = 0.0, (0.0, 0.0, 0.0)

    def keyed(socket, value, frame):
        socket.default_value = value
        socket.keyframe_insert("default_value", frame=frame)

    for n in range(frames):
        time, frame = n / FPS, n + 1
        flash_amount, charge, candela = track[n]
        for stroke in strokes:
            if stroke["first"] and stroke["frame"] == n:
                flash_from = stroke["impact"]
        ambient = max(0.0, ambient - DT * 2.4)
        if rng() < DT * 0.22:
            ambient = 0.3 + 0.7 * rng()

        scene.view_settings.exposure = math.log2(1 + 0.12 * flash_amount)
        scene.view_settings.keyframe_insert("exposure", frame=frame)
        keyed(veil, flash_amount * 0.8, frame)
        keyed(sky["flash"], flash_amount * 0.9, frame)
        keyed(sky["ambient"], ambient, frame)
        keyed(sky["flash_x"], flash_from[0] / cloud, frame)
        keyed(sky["flash_z"], flash_from[2] / cloud, frame)

        flare = filmcore.flare(charge, time)
        for socket in gems:
            keyed(socket, 0.5 + 9 * flare, frame)
        keyed(lens, 6 + 26 * flare, frame)
        head.data.energy = LAMP_CD * (1 + 2 * flare) * WATTS_PER_CD
        head.data.keyframe_insert("energy", frame=frame)
        for phase, socket in enumerate(bike):
            keyed(socket, filmcore.bike_bulb(phase, time, flash_amount), frame)
        if n % 2 == 0 or n == frames - 1:        # the chase is slow enough to key every other frame
            for index, socket in enumerate(bulb_sockets):
                keyed(socket, filmcore.ring_bulb(index, time, flash_amount), frame)

        flash.data.energy = candela * WATTS_PER_CD
        flash.data.keyframe_insert("energy", frame=frame)
        flash.location = B(brightest_light(strokes, n))
        flash.keyframe_insert("location", frame=frame)
        pose = filmcore.pose_at(n)
        for spot in (key, rim):
            aim(spot, (pose["x"], -pose["z"], 1.0))
            spot.keyframe_insert("rotation_quaternion", frame=frame)
        fill_top.location = (pose["x"], -pose["z"], 9.0)
        fill_top.keyframe_insert("location", frame=frame)
        aim(fill_top, (pose["x"], -pose["z"], 0.0))
        fill_top.keyframe_insert("rotation_quaternion", frame=frame)

        shot = camera[n]
        shake = min(1.0, flash_amount)
        position = Vector(B(shot["position"]))
        position.x += math.sin(time * 431) * 0.035 * shake
        position.z += math.cos(time * 377) * 0.03 * shake
        roll = Quaternion((0, 0, 1), math.sin(time * 523) * 0.004 * shake)
        cam.location = position
        cam.rotation_quaternion = (Vector(B(shot["target"])) - position).to_track_quat("-Z", "Y") @ roll
        fill_camera.location = position
        fill_camera.keyframe_insert("location", frame=frame)
        aim(fill_camera, (pose["x"], -pose["z"], 1.0))
        fill_camera.keyframe_insert("rotation_quaternion", frame=frame)
        cam.keyframe_insert("location", frame=frame)
        cam.keyframe_insert("rotation_quaternion", frame=frame)
        cam.data.lens = 10.125 / math.tan(math.radians(shot["fov"]) / 2)     # 36 mm sensor, 16:9
        cam.data.keyframe_insert("lens", frame=frame)
        cam.data.dof.use_dof = film.shot_at(schedule, time)["name"] == "closeup"
        cam.data.keyframe_insert("dof.use_dof", frame=frame)


def grade(scene):
    """Render settings: ray tracing for the mirror floor, real volumetrics, bloom, motion blur."""
    ee = scene.eevee
    ee.taa_render_samples = 48
    ee.use_raytracing = True
    ee.ray_tracing_method = "SCREEN"
    ee.ray_tracing_options.resolution_scale = "2"
    ee.ray_tracing_options.screen_trace_quality = 0.5
    ee.ray_tracing_options.trace_max_roughness = 0.5
    ee.use_volumetric_shadows = False        # in the close-up the neck's shadow in the haze read as faceted slabs
    ee.volumetric_start, ee.volumetric_end = 0.1, 70.0
    ee.volumetric_tile_size = "8"
    ee.volumetric_samples = 64
    ee.clamp_surface_direct = 8.0             # one white-hot pixel would smear through the bloom
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    scene.view_settings.view_transform = "Khronos PBR Neutral"   # keeps the gold and the red saturated

    world = bpy.data.worlds.new("storm")
    scene.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    for node in list(nodes):
        nodes.remove(node)
    out = nodes.new("ShaderNodeOutputWorld")
    sky = nodes.new("ShaderNodeBackground")
    sky.inputs["Color"].default_value = (0.0015, 0.0012, 0.0025, 1.0)
    haze = nodes.new("ShaderNodeVolumeScatter")
    haze.inputs["Density"].default_value = 0.025
    haze.inputs["Anisotropy"].default_value = 0.35
    links.new(sky.outputs["Background"], out.inputs["Surface"])
    links.new(haze.outputs["Volume"], out.inputs["Volume"])


def main():
    scene = bpy.context.scene
    schedule = film.load_schedule(ROOT)
    frames = round(schedule["duration"] * FPS)
    scene.frame_start, scene.frame_end = 1, frames
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    objects = {ob.name: ob for ob in bpy.data.objects}

    loop_ride()
    lean = key_ride(objects, frames)
    crown, hubs, anchors = sample_rider(objects, lean, frames)

    strokes = filmcore.plan_strokes(schedule, lambda n: crown[n])
    camera = camera_path(schedule, frames)
    track = filmcore.curves(strokes, frames, lambda n: camera[max(n - 1, 0)]["position"])
    spark_tracks = simulate_sparks(strokes, hubs, frames)

    marble = bpy.data.images.load(str(ROOT / "public" / "textures" / "marble.png"), check_existing=True)
    sky_image = bpy.data.images.load(str(ROOT / "public" / "textures" / "sky.png"), check_existing=True)
    sky_image.alpha_mode = "CHANNEL_PACKED"
    filmstage.build_floor(P.RING_RADIUS, marble)
    _, bulbs, bulb_sockets = filmstage.build_ring(P.RING_RADIUS, filmcore.RING_BULBS, 0.058, 0.075, (1.0, 0.74, 0.36))
    sky = filmstage.build_sky(sky_image)
    key, rim, flash, head, fill_top, fill_camera = build_lights(objects)
    reflection_probe()
    build_strokes(strokes, frames)
    build_arcs(lean, anchors, track, frames)
    build_trails(hubs, frames)
    build_sparks(spark_tracks, frames)

    cam = build_camera()
    veil = filmstage.build_compositor(scene, BLOOM)
    key_frames(scene, schedule, strokes, track, camera,
               {"camera": cam, "key": key, "rim": rim, "flash": flash, "head": head, "sky": sky, "bulbs": bulb_sockets,
                "fill_top": fill_top, "fill_camera": fill_camera},
               veil, frames)
    filmstage.set_interpolation(cam.data, "LINEAR")
    grade(scene)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "data" / "asset" / "pelican-film.blend"))
    print(f"FILM SCENE OK: {frames} frames, {len(strokes)} strokes, {len(bpy.data.objects)} objects, "
          f"{len(bpy.data.materials)} materials")


main()

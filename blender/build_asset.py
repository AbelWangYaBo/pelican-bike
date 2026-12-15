"""Build the pelican-on-a-bike asset: model, ride-loop animation, GLB export.

    node scripts/blender.mjs build_asset.py

Outputs (all relative to the project root):
    data/asset/pelican-bike.blend        editable scene, also the input of the film build
    public/models/pelican-bike.glb       model + one seamless `ride` animation
    public/models/pelican-bike.json      dimensions and locator names consumed by the web app
"""
import json
import math
import struct
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pelib import blib, bike, params as P, pelican  # noqa: E402
from pelib.geo import add, length, mul, normalize, sub  # noqa: E402

IDENT = Matrix.Identity(4)
BLEND = ROOT / "data" / "asset" / "pelican-bike.blend"
GLB = ROOT / "public" / "models" / "pelican-bike.glb"
META = ROOT / "public" / "models" / "pelican-bike.json"


def make_materials():
    m = {}
    m["gold"] = blib.material("gold", blib.rgb("#FFC233"), metallic=1.0, roughness=0.17)
    m["velvet"] = blib.material("velvet", blib.rgb("#7A0A1C"), roughness=0.85, sheen=0.45,
                                sheen_tint=blib.rgb("#FF4D5E"), double_sided=True)
    for name, hx in (("ruby", "#E0143C"), ("sapphire", "#1A5BFF"), ("emerald", "#12C878")):
        m[name] = blib.material(name, blib.rgb(hx), roughness=0.06, coat=1.0,
                                emission=blib.rgb(hx), emission_strength=0.5)
    for k in range(4):
        m[f"bulb{k}"] = blib.material(f"bulb{k}", (0.0, 0.0, 0.0), roughness=0.3,
                                      emission=(1.0, 0.72, 0.36), emission_strength=3.0)
    m["tire"] = blib.material("tire", blib.rgb("#14141A"), roughness=0.30, coat=0.6)
    m["lamp"] = blib.material("lamp", (0.0, 0.0, 0.0), emission=(1.0, 0.85, 0.60), emission_strength=8.0)
    m["pearl"] = blib.material("pearl", blib.rgb("#F4F1EA"), roughness=0.38, coat=0.5)
    m["black"] = blib.material("black_feather", blib.rgb("#17171C"), roughness=0.35, coat=0.7)
    m["beak"] = blib.material("beak", blib.rgb("#FFAE2E"), roughness=0.28, coat=0.9)
    m["pouch"] = blib.material("pouch", blib.rgb("#FF7A1A"), roughness=0.28, coat=0.9)
    m["leg"] = blib.material("leg", blib.rgb("#F08A2E"), roughness=0.5)
    m["eye"] = blib.material("eye", blib.rgb("#0A0A0C"), roughness=0.05, coat=1.0)
    m["white"] = blib.material("eye_glint", (0.0, 0.0, 0.0), emission=(1.0, 1.0, 1.0), emission_strength=2.0)
    m["glass"] = blib.material("glass", (0.9, 0.95, 1.0), roughness=0.05, alpha=0.28, coat=1.0)
    return m


def build():
    mats = make_materials()
    ob = {}

    def mesh(name, built, rest, parent=None, parent_rest=None, local=False):
        part, names = built
        ob[name] = blib.make_object(name, part, [mats[n] for n in names], rest, parent, parent_rest, local)
        return ob[name]

    def locator(name, world, parent, parent_rest):
        ob[name] = blib.make_empty(name, Matrix.Translation(Vector(world)), parent, parent_rest)
        return ob[name]

    ob["root"] = blib.make_empty("root", IDENT)
    root, root_rest = ob["root"], IDENT

    mesh("frame", bike.build_frame(mats), IDENT, root, root_rest)
    rear_rest = Matrix.Translation(Vector(P.REAR_AXLE))
    mesh("wheel_rear", bike.build_wheel(mats), rear_rest, root, root_rest, local=True)
    crank_rest = Matrix.Translation(Vector(P.BB))
    mesh("crank", bike.build_crank(mats), crank_rest, root, root_rest, local=True)
    for name, side in (("pedal_L", 1), ("pedal_R", -1)):
        rest = Matrix.Translation(Vector(add(P.BB, (side * P.PEDAL_X, 0.0, -side * P.CRANK_LEN))))
        mesh(name, bike.build_pedal(mats), rest, ob["crank"], crank_rest, local=True)
        locator("loc_" + name, rest.to_translation(), ob[name], rest)

    steer_rest = blib.M(P.HEAD_BOTTOM, (P.STEER_TILT_DEG, 0, 0))
    ob["steer"] = blib.make_empty("steer", steer_rest, root, root_rest)
    steer = ob["steer"]
    mesh("fork", bike.build_steer(mats), Matrix.Translation(Vector(P.HEAD_BOTTOM)), steer, steer_rest)
    front_rest = Matrix.Translation(Vector(P.FRONT_AXLE))
    mesh("wheel_front", bike.build_wheel(mats), front_rest, steer, steer_rest, local=True)
    locator("loc_hub_front", P.FRONT_AXLE, ob["wheel_front"], front_rest)
    locator("loc_hub_rear", P.REAR_AXLE, ob["wheel_rear"], rear_rest)
    for name, side in (("wing_L", 1), ("wing_R", -1)):
        shoulder = (side * pelican.SHOULDER[0], pelican.SHOULDER[1], pelican.SHOULDER[2])
        mesh(name, pelican.build_wing(mats, side), Matrix.Translation(Vector(shoulder)), steer, steer_rest)
        locator("loc_grip_" + name[-1], (side * pelican.GRIP[0], pelican.GRIP[1], pelican.GRIP[2]), steer, steer_rest)
    locator("loc_lamp", (0.0, -0.665, 0.845), steer, steer_rest)

    pelican_rest = Matrix.Translation(Vector(pelican.BODY_CENTER))
    ob["pelican"] = blib.make_empty("pelican", pelican_rest, root, root_rest)
    body = ob["pelican"]
    mesh("body", pelican.build_body(mats), pelican_rest, body, pelican_rest)
    tail_rest = Matrix.Translation(Vector(pelican.TAIL_BASE))
    mesh("tail", pelican.build_tail(mats), tail_rest, body, pelican_rest)
    locator("loc_back", (0.0, 0.300, 1.430), body, pelican_rest)

    cape_part, cape_names, cape_offsets = pelican.build_cape(mats)
    cape_rest = Matrix.Translation(Vector(pelican.CAPE_ORIGIN))
    cape = mesh("cape", (cape_part, cape_names), cape_rest, body, pelican_rest)

    neck_rest = Matrix.Translation(Vector(pelican.NECK[0]))
    mesh("neck", pelican.build_neck(mats), neck_rest, body, pelican_rest)
    head_rest = Matrix.Translation(Vector(pelican.HEAD_JOINT))
    mesh("head", pelican.build_head(mats), head_rest, ob["neck"], neck_rest)
    crown = blib.M(pelican.CROWN_CENTER, (-12, 0, 0))
    locator("loc_crown", crown @ Vector((0.0, 0.0, 0.150)), ob["head"], head_rest)
    locator("loc_head", add(pelican.HEAD_CENTER, (0.0, 0.0, 0.02)), ob["head"], head_rest)
    locator("loc_beak_tip", add(pelican.BEAK_BASE, (0.0, -0.490, -0.128)), ob["head"], head_rest)

    for name, side in (("L", 1), ("R", -1)):
        hip = (side * pelican.HIP[0], pelican.HIP[1], pelican.HIP[2])
        thigh_rest = Matrix.Translation(Vector(hip))
        mesh("thigh_" + name, pelican.build_thigh(mats), thigh_rest, body, pelican_rest, local=True)
        shin_rest = Matrix.Translation(Vector(add(hip, (0.0, 0.0, -pelican.THIGH_LEN))))
        mesh("shin_" + name, pelican.build_shin(mats), shin_rest, ob["thigh_" + name], thigh_rest, local=True)
        foot_rest = Matrix.Translation(Vector(add(hip, (0.0, 0.0, -pelican.THIGH_LEN - pelican.SHIN_LEN))))
        mesh("foot_" + name, pelican.build_foot(mats), foot_rest, ob["shin_" + name], shin_rest, local=True)

    setup_cape_keys(cape, cape_part, cape_offsets)
    return ob, cape


def setup_cape_keys(cape, part, offsets):
    """Weights sit at 0.5 in the rest pose, so the basis is the surface minus half the sum."""
    basis = cape.shape_key_add(name="Basis", from_mix=False)
    total = [0.5 * sum(offsets[k][i][c] for k in pelican.CAPE_KEYS) for i in range(len(part.verts)) for c in range(3)]
    base = [tuple(v.co[c] - total[i * 3 + c] for c in range(3)) for i, v in enumerate(basis.data)]
    for i, v in enumerate(basis.data):
        v.co = base[i]
    for key in pelican.CAPE_KEYS:
        block = cape.shape_key_add(name=key, from_mix=False)
        for i, v in enumerate(block.data):
            v.co = add(base[i], offsets[key][i])


def rot_x(angle, p):
    c, s = math.cos(angle), math.sin(angle)
    return (p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c)


def solve_leg(hip, ankle, pole, l1, l2):
    """Two-bone IK. Returns (thigh direction, shin direction, reached ankle)."""
    to_target = sub(ankle, hip)
    dist = min(length(to_target), l1 + l2 - 1e-5)
    n = mul(to_target, 1.0 / length(to_target))
    cos_a = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
    a = math.acos(max(-1.0, min(1.0, cos_a)))
    side = normalize(sub(pole, mul(n, sum(pole[c] * n[c] for c in range(3)))))
    thigh_dir = normalize(add(mul(n, math.cos(a)), mul(side, math.sin(a))))
    knee = add(hip, mul(thigh_dir, l1))
    shin_dir = normalize(sub(add(hip, mul(n, dist)), knee))
    return thigh_dir, shin_dir, add(knee, mul(shin_dir, l2))


def pelican_pose(t):
    """Body bob: (offset from the rest position, pitch, roll, yaw) in radians."""
    tau = 2 * math.pi
    return ((0.0, 0.004 * math.sin(tau * P.CRANK_HZ * t + 1.0), 0.011 * math.sin(tau * 2 * P.CRANK_HZ * t)),
            math.radians(0.5) * math.sin(tau * 2 * P.CRANK_HZ * t + 0.7),
            math.radians(1.2) * math.sin(tau * P.CRANK_HZ * t),
            math.radians(0.8) * math.sin(tau * P.CRANK_HZ * t + 1.0))


def animate(ob, cape):
    tau = 2 * math.pi
    down = Vector((0.0, 0.0, -1.0))
    worst = 0.0
    for frame in range(1, P.LOOP_FRAMES + 1):
        t = (frame - 1) / P.FPS
        crank = tau * P.CRANK_HZ * t
        wheel = tau * P.WHEEL_HZ * t
        ob["crank"].rotation_euler = (crank, 0.0, 0.0)
        blib.key_rot(ob["crank"], frame, "x")
        for name in ("wheel_rear", "wheel_front"):
            ob[name].rotation_euler = (wheel, 0.0, 0.0)
            blib.key_rot(ob[name], frame, "x")
        for name, side in (("pedal_L", 1), ("pedal_R", -1)):
            pedal = ob[name]
            pedal.location = rot_x(crank, (side * P.PEDAL_X, 0.0, -side * P.CRANK_LEN))
            pedal.rotation_euler = (-crank, 0.0, 0.0)
            blib.key_loc(pedal, frame)
            blib.key_rot(pedal, frame, "x")

        offset, pitch, roll, yaw = pelican_pose(t)
        body = ob["pelican"]
        body.location = add(pelican.BODY_CENTER, offset)
        body.rotation_euler = (pitch, roll, yaw)
        blib.key_loc(body, frame)
        blib.key_rot(body, frame)
        body_q = Euler((pitch, roll, yaw), "XYZ").to_quaternion()

        neck = ob["neck"]
        neck.rotation_euler = (math.radians(1.5) * math.sin(tau * P.CRANK_HZ * t - 0.3)
                               + math.radians(0.6) * math.sin(tau * 2 * P.CRANK_HZ * t),
                               math.radians(2.5) * math.sin(tau * P.CRANK_HZ * t - 0.4),
                               -math.radians(1.5) * math.sin(tau * P.CRANK_HZ * t - 0.4))
        blib.key_rot(neck, frame)
        head = ob["head"]
        head.rotation_euler = (math.radians(2.0) * math.sin(tau * P.CRANK_HZ * t + 0.8),
                               math.radians(2.0) * math.sin(tau * P.CRANK_HZ * t + 2.0),
                               math.radians(5.0) * math.sin(tau * 0.8 * t))
        blib.key_rot(head, frame)
        tail = ob["tail"]
        tail.rotation_euler = (math.radians(3.0) * math.sin(tau * P.CRANK_HZ * t + 0.5),
                               math.radians(5.0) * math.sin(tau * 0.8 * t), 0.0)
        blib.key_rot(tail, frame)

        for name, side in (("L", 1), ("R", -1)):
            hip_rest = (side * pelican.HIP[0], pelican.HIP[1], pelican.HIP[2])
            hip = Vector(add(pelican.BODY_CENTER, offset)) + body_q @ Vector(sub(hip_rest, pelican.BODY_CENTER))
            phase = crank + (0.0 if side > 0 else math.pi)
            pedal = add(P.BB, rot_x(phase, (side * P.PEDAL_X, 0.0, -side * P.CRANK_LEN)))
            target = add(pedal, (0.0, 0.0, 0.04))
            thigh_dir, shin_dir, reached = solve_leg(hip, target, (side * 0.18, -1.0, 0.0),
                                                     pelican.THIGH_LEN, pelican.SHIN_LEN)
            worst = max(worst, length(sub(reached, target)))
            q_thigh = down.rotation_difference(Vector(thigh_dir))
            q_shin = down.rotation_difference(Vector(shin_dir))
            q_foot = Quaternion((1.0, 0.0, 0.0), math.radians(9.0) * math.sin(phase + 0.5))
            blib.set_quat(ob["thigh_" + name], body_q.inverted() @ q_thigh)
            blib.set_quat(ob["shin_" + name], q_thigh.inverted() @ q_shin)
            blib.set_quat(ob["foot_" + name], q_shin.inverted() @ q_foot)
            for part in ("thigh_", "shin_", "foot_"):
                blib.key_rot(ob[part + name], frame)

        w = tau * 2 / P.LOOP_SECONDS
        weights = {"L": 0.5 + 0.5 * math.sin(w * t), "R": 0.5 + 0.5 * math.sin(w * t + math.pi),
                   "U": 0.5 + 0.35 * math.sin(2 * w * t + 0.6), "D": 0.5 + 0.30 * math.sin(2 * w * t + 2.4),
                   "W": 0.5 + 0.5 * math.sin(3 * w * t)}
        for key, value in weights.items():
            cape.data.shape_keys.key_blocks[key].value = value
            blib.key_shape(cape, key, frame)
    assert worst < 1e-4, f"foot leaves the pedal by {worst:.4f} m"
    return worst


def to_js(p):
    """Blender (x, y, z) -> glTF / three.js (x, z, -y)."""
    return [round(p[0], 5), round(p[2], 5), round(-p[1], 5)]


def export(ob):
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, P.LOOP_FRAMES
    scene.render.fps = P.FPS
    BLEND.parent.mkdir(parents=True, exist_ok=True)
    GLB.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.export_scene.gltf(
        filepath=str(GLB), export_format="GLB", export_yup=True, export_apply=True,
        export_animations=True, export_animation_mode="SCENE", export_anim_scene_split_object=False,
        export_anim_slide_to_zero=True, export_frame_range=True, export_force_sampling=True, export_frame_step=1,
        export_morph=True, export_morph_animation=True, export_morph_normal=True,
        export_materials="EXPORT", export_image_format="AUTO", export_normals=True, export_tangents=False,
        export_texcoords=False, export_cameras=False, export_lights=False, export_extras=True,
        export_gn_mesh=True, export_hierarchy_flatten_objs=False)
    meta = {
        "fps": P.FPS, "loop_seconds": P.LOOP_SECONDS, "loop_frames": P.LOOP_FRAMES,
        "nominal_speed": round(P.NOMINAL_SPEED, 5), "wheel_r": P.WHEEL_R, "wheelbase": P.WHEELBASE,
        "crank_len": P.CRANK_LEN, "gear": P.GEAR, "ring_radius": round(P.RING_RADIUS, 5),
        "steer_tilt_deg": round(P.STEER_TILT_DEG, 4), "head_bottom": to_js(P.HEAD_BOTTOM),
        "front_axle": to_js(P.FRONT_AXLE), "rear_axle": to_js(P.REAR_AXLE), "bb": to_js(P.BB),
        "locators": sorted(name for name in ob if name.startswith("loc_")),
        "bulb_materials": [f"bulb{k}" for k in range(4)],
    }
    META.write_text(json.dumps(meta, indent=2))


def summarize():
    """Print what actually landed in the GLB, so the export can be checked by eye."""
    data = GLB.read_bytes()
    json_len = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + json_len])
    nodes = [n.get("name", "") for n in doc["nodes"]]
    prims = [p for mesh in doc["meshes"] for p in mesh["primitives"]]
    verts = sum(doc["accessors"][p["attributes"]["POSITION"]]["count"] for p in prims)
    print(f"SUMMARY nodes {len(nodes)} | meshes {len(doc['meshes'])} | primitives {len(prims)} | verts {verts} "
          f"| bytes {len(data)}")
    print("SUMMARY materials", [m["name"] for m in doc["materials"]])
    for anim in doc.get("animations", []):
        paths = {}
        for channel in anim["channels"]:
            paths.setdefault(channel["target"]["path"], set()).add(nodes[channel["target"]["node"]])
        seconds = max(doc["accessors"][s["input"]]["max"][0] for s in anim["samplers"])
        print(f"SUMMARY animation {anim.get('name')!r}: {seconds:.4f} s, {len(anim['channels'])} channels")
        for path, names in sorted(paths.items()):
            shown = sorted(names) if path == "weights" else f"{len(names)} nodes"
            print(f"    {path}: {shown}")
    morphs = sorted({n for mesh in doc["meshes"] for n in mesh.get("extras", {}).get("targetNames", [])})
    print("SUMMARY morph targets", morphs)


if __name__ == "__main__":
    blib.clear_scene()
    objects, cape = build()
    worst = animate(objects, cape)
    export(objects)
    print(f"ASSET OK: {len(objects)} nodes, foot/pedal error {worst:.2e} m, ring radius {P.RING_RADIUS:.3f} m, "
          f"nominal speed {P.NOMINAL_SPEED:.3f} m/s")
    try:
        summarize()
    except Exception as error:           # the summary is a convenience; never fail the build on it
        print("SUMMARY skipped:", error)

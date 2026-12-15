"""Blender-side helpers: materials, mesh parts, rest transforms, keyframes."""
import math

import bpy
from mathutils import Euler, Matrix, Vector


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgb(text):
    """'#rrggb' (sRGB) -> linear RGB tuple, which is what shader inputs expect."""
    text = text.lstrip("#")
    return tuple(srgb_to_linear(int(text[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def material(name, color, metallic=0.0, roughness=0.5, emission=None, emission_strength=0.0,
             alpha=1.0, coat=0.0, sheen=0.0, sheen_tint=None, double_sided=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    inputs = mat.node_tree.nodes["Principled BSDF"].inputs
    inputs["Base Color"].default_value = (*color, 1.0)
    inputs["Metallic"].default_value = metallic
    inputs["Roughness"].default_value = roughness
    inputs["Coat Weight"].default_value = coat
    inputs["Sheen Weight"].default_value = sheen
    inputs["Sheen Tint"].default_value = (*(sheen_tint or (1.0, 1.0, 1.0)), 1.0)
    if emission is not None:
        inputs["Emission Color"].default_value = (*emission, 1.0)
        inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        inputs["Alpha"].default_value = alpha
        mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = not double_sided
    return mat


class Part:
    """Accumulates geometry for one mesh object, with a material index per face."""

    def __init__(self):
        self.verts = []
        self.faces = []
        self.fmat = []
        self.fsmooth = []

    def add(self, geo, mat=0, smooth=True, xf=None):
        """Append geometry; ``mat`` is a material index or a function of the face index."""
        verts, faces = geo
        if xf is not None:
            verts = [tuple(xf @ Vector(v)) for v in verts]
        else:
            verts = [tuple(v) for v in verts]
        base = len(self.verts)
        self.verts.extend(verts)
        self.faces.extend(tuple(base + i for i in f) for f in faces)
        if callable(mat):
            self.fmat.extend(mat(i) for i in range(len(faces)))
        else:
            self.fmat.extend([mat] * len(faces))
        self.fsmooth.extend([smooth] * len(faces))


def M(loc=(0, 0, 0), rot_deg=(0, 0, 0)):
    """Translation @ XYZ rotation, the usual rest transform of a node."""
    return Matrix.Translation(Vector(loc)) @ Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()


def axes(u, v, w, scale=(1, 1, 1), origin=(0, 0, 0)):
    """Transform that maps local X/Y/Z onto the orthonormal vectors u, v, w."""
    rot = Matrix((u, v, w)).transposed().to_4x4()
    return Matrix.Translation(Vector(origin)) @ rot @ Matrix.Diagonal((*scale, 1.0))


def z_to(direction):
    """Rotation matrix mapping local +Z onto ``direction``."""
    return Vector((0, 0, 1)).rotation_difference(Vector(direction)).to_matrix().to_4x4()


def _link(ob):
    bpy.context.scene.collection.objects.link(ob)


def set_rest(ob, world_rest, parent=None, parent_rest=None):
    """Place ``ob`` so its world rest matrix is ``world_rest`` (parent chain accounted for)."""
    ob.rotation_mode = "XYZ"
    if parent is not None:
        ob.parent = parent
        local = (parent_rest or Matrix.Identity(4)).inverted() @ world_rest
    else:
        local = world_rest
    ob.matrix_basis = local


def make_object(name, part, materials, world_rest, parent=None, parent_rest=None, local=False):
    """Create a mesh object whose rest matrix is ``world_rest``.

    By default the part's vertices are world coordinates and are re-origined at the node.
    With ``local=True`` the vertices are already relative to the node and are used as-is
    (limbs, wheels, anything built around its own joint).
    """
    origin = Vector((0, 0, 0)) if local else Vector(world_rest.to_translation())
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(Vector(v) - origin) for v in part.verts], [], part.faces)
    me.update()
    assert len(me.polygons) == len(part.faces), f"{name}: {len(part.faces) - len(me.polygons)} faces were dropped"
    for mat in materials:
        me.materials.append(mat)
    for poly, mat, smooth in zip(me.polygons, part.fmat, part.fsmooth):
        poly.material_index = mat
        poly.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    _link(ob)
    set_rest(ob, world_rest, parent, parent_rest)
    return ob


def make_empty(name, world_rest, parent=None, parent_rest=None, size=0.08):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_size = size
    _link(ob)
    set_rest(ob, world_rest, parent, parent_rest)
    return ob


def add_shape_key(ob, name, offsets):
    """New relative shape key holding ``offsets`` (one Vector per vertex)."""
    key = ob.shape_key_add(name=name, from_mix=False)
    for item, off in zip(key.data, offsets):
        item.co += Vector(off)
    return key


def key_shape(ob, name, frame):
    ob.data.shape_keys.key_blocks[name].keyframe_insert("value", frame=frame)


def key_loc(ob, frame, axes="xyz"):
    for axis in axes:
        ob.keyframe_insert("location", index="xyz".index(axis), frame=frame)


def key_rot(ob, frame, axes="xyz"):
    for axis in axes:
        ob.keyframe_insert("rotation_euler", index="xyz".index(axis), frame=frame)


def set_quat(ob, quat):
    ob.rotation_euler = quat.to_euler("XYZ")


def fcurves_of(owner):
    """F-curves of whatever animates `owner` (object, shape keys, node tree...)."""
    data = owner.animation_data
    if not data or not data.action:
        return []
    action = data.action
    try:                                   # Blender 4.4+: slotted actions
        return list(action.layers[0].strips[0].channelbag(data.action_slot).fcurves)
    except Exception:
        return list(action.fcurves)


def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras,
                  bpy.data.actions, bpy.data.worlds):
        for item in list(block):
            block.remove(item)

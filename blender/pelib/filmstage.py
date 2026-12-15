"""Building blocks of the EEVEE film scene: glowing materials, tubes of light, the stage
(floor, bulb ring, sky) and the grading set-up in the compositor. Runs inside Blender."""
import math

import bpy

from . import blib, geo

HORIZON = (0.030, 0.016, 0.052)      # must match blender/make_textures.py
MARBLE_PERIOD = 19.2


def _clear(mat):
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    for node in list(nodes):
        nodes.remove(node)
    return nodes, mat.node_tree.links


def _math(nodes, links, operation, a, b=None, value_b=None):
    node = nodes.new("ShaderNodeMath")
    node.operation = operation
    if hasattr(a, "bl_idname") or not isinstance(a, (int, float)):
        links.new(a, node.inputs[0])
    else:
        node.inputs[0].default_value = a
    if b is not None:
        links.new(b, node.inputs[1])
    elif value_b is not None:
        node.inputs[1].default_value = value_b
    return node.outputs[0]


def _map_range(nodes, links, source, from_min, from_max, to_min, to_max):
    node = nodes.new("ShaderNodeMapRange")
    node.interpolation_type = "SMOOTHSTEP"
    node.clamp = True
    links.new(source, node.inputs["Value"])
    node.inputs["From Min"].default_value = from_min
    node.inputs["From Max"].default_value = from_max
    node.inputs["To Min"].default_value = to_min
    node.inputs["To Max"].default_value = to_max
    return node.outputs["Result"]


def _radial(nodes, links):
    """Distance from the stage centre, in metres (floor and dome both sit at the origin)."""
    coordinate = nodes.new("ShaderNodeTexCoord")
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coordinate.outputs["Object"], split.inputs[0])
    flat = nodes.new("ShaderNodeCombineXYZ")
    links.new(split.outputs["X"], flat.inputs["X"])
    links.new(split.outputs["Y"], flat.inputs["Y"])
    length = nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    links.new(flat.outputs[0], length.inputs[0])
    return length.outputs["Value"]


ADDITIVE_ALPHA = 0.08      # a glow of brightness k covers k / 12 of what is behind it


def glow_material(name, color, strength, edge_power=0.0, vertex_weight=False, solid=False):
    """A glowing surface whose strength is a keyframable node value.

    Tubes of light (`solid=False`) are alpha-blended so that they only ever add light, like the
    web scene's additive glow: a surface of brightness k takes alpha k / 4 and emits k / alpha,
    so the picture becomes background * (1 - k / 4) + k * colour. An opaque emissive tube would
    instead hide whatever is behind it. `edge_power` > 0 fades the glow towards the silhouette
    (|N.V| ** power), so a plain tube reads as a volume of light. `vertex_weight` multiplies in
    the mesh's "weight" colour. Returns (material, socket to keyframe the strength on).
    """
    mat = bpy.data.materials.new(name)
    nodes, links = _clear(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    emit = nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*color, 1.0)
    level = nodes.new("ShaderNodeValue")
    level.name = "strength"                 # look it up with nodes["strength"] to animate it
    level.outputs[0].default_value = strength
    brightness = level.outputs[0]
    if edge_power > 0:
        geometry = nodes.new("ShaderNodeNewGeometry")
        dot = nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        links.new(geometry.outputs["Normal"], dot.inputs[0])
        links.new(geometry.outputs["Incoming"], dot.inputs[1])
        facing = _math(nodes, links, "ABSOLUTE", dot.outputs["Value"])
        brightness = _math(nodes, links, "MULTIPLY", _math(nodes, links, "POWER", facing, value_b=edge_power), brightness)
    if vertex_weight:
        attribute = nodes.new("ShaderNodeAttribute")
        attribute.attribute_name = "weight"
        channel = nodes.new("ShaderNodeSeparateColor")
        links.new(attribute.outputs["Color"], channel.inputs[0])
        brightness = _math(nodes, links, "MULTIPLY", brightness, channel.outputs[0])
    if solid:
        links.new(brightness, emit.inputs["Strength"])
        links.new(emit.outputs["Emission"], out.inputs["Surface"])
        return mat, level.outputs[0]
    alpha = _math(nodes, links, "MINIMUM", _math(nodes, links, "MULTIPLY", brightness, value_b=ADDITIVE_ALPHA), value_b=1.0)
    cover = _math(nodes, links, "MAXIMUM", alpha, value_b=0.002)
    links.new(_math(nodes, links, "DIVIDE", brightness, cover), emit.inputs["Strength"])
    clear = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(alpha, mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(emit.outputs["Emission"], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = True          # one surface per tube: the far wall must not add
    mat.show_transparent_back = False
    mat.use_transparent_shadow = False
    return mat, level.outputs[0]


def tube_object(name, lines, layers, materials=None, parent=None):
    """One mesh holding every polyline once per layer (core, glow, halo), plus a "weight"
    vertex colour = per-line weight x taper along the line.

    lines:  [(points, taper(t), weight), ...]   weight: a number, or a function of t along the line
    layers: [(radius, strength, edge_power, color), ...]
    """
    part = blib.Part()
    layout = []
    for layer, (radius, _, _, _) in enumerate(layers):
        for points, taper, weight in lines:
            count = len(points)
            # smooth shading: the edge falloff (|N.V| ** power) has to fade gradually towards the
            # silhouette, or every facet of the tube shows as a hard-edged slab
            part.add(geo.tube(points, [radius * taper(i / (count - 1)) for i in range(count)], sides=6), layer, smooth=True)
            layout.append((count, taper, weight))
    if materials is None:
        materials = [glow_material(f"{name}_{layer}", color, strength, edge_power, vertex_weight=True)[0]
                     for layer, (radius, strength, edge_power, color) in enumerate(layers)]
    ob = blib.make_object(name, part, materials, blib.M(), parent)
    attribute = ob.data.color_attributes.new(name="weight", type="FLOAT_COLOR", domain="POINT")
    index = 0
    for count, taper, weight in layout:
        for i in range(count):
            value = weight(i / (count - 1)) if callable(weight) else weight
            attribute.data[index].color = (value, value, value, 1.0)
            index += 1
    return ob


def set_interpolation(owner, mode):
    for curve in blib.fcurves_of(owner):
        for point in curve.keyframe_points:
            point.interpolation = mode


def visible_only(ob, first, last, total):
    """`ob` renders on frames first..last (inclusive) and on no other frame."""
    keys = {1: first > 1, first: False, last: False}
    if last < total:
        keys[last + 1] = True
    for frame in sorted(keys):
        ob.hide_render = keys[frame]
        ob.keyframe_insert("hide_render", frame=frame)
    set_interpolation(ob, "CONSTANT")


def build_floor(ring_radius, marble):
    """Polished black marble: sharp reflections near the ring, fading to the horizon colour."""
    mat = bpy.data.materials.new("floor_marble")
    nodes, links = _clear(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    stone = nodes.new("ShaderNodeBsdfPrincipled")
    links.new(stone.outputs["BSDF"], out.inputs["Surface"])
    # softly polished: the bulbs and the rider still mirror in it, but a light source reflects
    # as a sheen instead of a sharp bright spot (roughness 0.08 gave a glaring blob on the floor)
    stone.inputs["Roughness"].default_value = 0.22
    stone.inputs["IOR"].default_value = 1.5
    radius = _radial(nodes, links)

    coordinate = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.0 / MARBLE_PERIOD,) * 3
    links.new(coordinate.outputs["Object"], mapping.inputs["Vector"])
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = marble
    links.new(mapping.outputs[0], texture.inputs["Vector"])

    lit = _map_range(nodes, links, radius, ring_radius + 5.0, ring_radius + 17.0, 1.0, 0.0)
    brightness = _math(nodes, links, "MULTIPLY_ADD", lit, value_b=0.9)
    brightness.node.inputs[2].default_value = 0.1
    tint = nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    links.new(texture.outputs["Color"], tint.inputs[6])
    scalar = nodes.new("ShaderNodeCombineXYZ")
    links.new(brightness, scalar.inputs[0])
    links.new(brightness, scalar.inputs[1])
    links.new(brightness, scalar.inputs[2])
    links.new(scalar.outputs[0], tint.inputs[7])
    links.new(tint.outputs[2], stone.inputs["Base Color"])
    # far out the stone is unlit: it takes the sky's horizon colour, so the stage has no edge
    links.new(_map_range(nodes, links, radius, ring_radius + 10.0, ring_radius + 45.0, 0.0, 1.0), stone.inputs["Emission Strength"])
    stone.inputs["Emission Color"].default_value = (*HORIZON, 1.0)
    me = bpy.data.meshes.new("floor")
    half = 200.0
    me.from_pydata([(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)], [], [(0, 1, 2, 3)])
    me.update()
    me.materials.append(mat)
    floor = bpy.data.objects.new("floor", me)
    bpy.context.scene.collection.objects.link(floor)
    return floor


def build_ring(ring_radius, count, bulb_radius, height, color):
    """Gold inlay plus `count` bulbs, each on its own material so the chase can be animated."""
    segments = 256
    inner, outer = [], []
    for j in range(segments):
        angle = 2 * math.pi * j / segments
        inner.append(((ring_radius - 0.1) * math.cos(angle), (ring_radius - 0.1) * math.sin(angle), 0.012))
        outer.append(((ring_radius + 0.1) * math.cos(angle), (ring_radius + 0.1) * math.sin(angle), 0.012))
    verts, faces = geo.connect_rings([inner, outer])
    me = bpy.data.meshes.new("ring_inlay")
    me.from_pydata(verts, [], faces)
    me.update()
    me.materials.append(bpy.data.materials["gold"])
    ring = bpy.data.objects.new("ring_inlay", me)
    bpy.context.scene.collection.objects.link(ring)

    part = blib.Part()
    part.add(geo.ellipsoid((0, 0, 0), (bulb_radius,) * 3, seg=14, rings=10), 0)
    bulbs, sockets = [], []
    for index in range(count):
        angle = 2 * math.pi * index / count
        material, socket = glow_material(f"ring_bulb_{index:03d}", color, 1.0, solid=True)
        sockets.append(socket)
        ob = blib.make_object(f"ring_bulb_{index:03d}", part, [material], blib.M())
        # same angle for each index as the web scene (three.js x, z -> Blender x, -z), so the
        # comets run the same way round
        ob.location = (ring_radius * math.sin(angle), -ring_radius * math.cos(angle), height)
        bulbs.append(ob)
    return ring, bulbs, sockets


def build_sky(sky_image):
    """Dome with the equirectangular sky texture; clouds light up around `flash_pos`.

    Returns the sockets to keyframe: flash, ambient, flash position (x, z) in cloud-plane units.
    """
    rings, cols = 48, 96
    verts, faces, uvs = [], [], []
    for i in range(rings + 1):
        polar = math.pi * i / rings
        for j in range(cols + 1):                # one extra column: the seam carries u = 0 and u = 1
            longitude = -math.pi + 2 * math.pi * j / cols
            verts.append((math.sin(polar) * math.sin(longitude), -math.sin(polar) * math.cos(longitude), math.cos(polar)))
            uvs.append((j / cols, 1.0 - i / rings))
    for i in range(rings):
        for j in range(cols):
            a = i * (cols + 1) + j
            faces.append((a, a + 1, a + cols + 2, a + cols + 1))
    mat = bpy.data.materials.new("sky")
    nodes, links = _clear(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    emit = nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    links.new(emit.outputs["Emission"], out.inputs["Surface"])
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = sky_image
    texture.extension = "EXTEND"
    uv = nodes.new("ShaderNodeTexCoord")
    links.new(uv.outputs["UV"], texture.inputs["Vector"])

    # where on the cloud plane each direction points: (x, z) / max(height, 0.05)
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(uv.outputs["Object"], split.inputs[0])
    height = _math(nodes, links, "MAXIMUM", split.outputs["Z"], value_b=0.05)
    plane = nodes.new("ShaderNodeCombineXYZ")
    links.new(_math(nodes, links, "DIVIDE", split.outputs["X"], height), plane.inputs["X"])
    links.new(_math(nodes, links, "DIVIDE", _math(nodes, links, "MULTIPLY", split.outputs["Y"], value_b=-1.0), height), plane.inputs["Y"])
    flash_pos = nodes.new("ShaderNodeCombineXYZ")
    flash_pos.inputs["X"].default_value, flash_pos.inputs["Y"].default_value = 0.0, 0.0
    distance = nodes.new("ShaderNodeVectorMath")
    distance.operation = "DISTANCE"
    links.new(plane.outputs[0], distance.inputs[0])
    links.new(flash_pos.outputs[0], distance.inputs[1])
    falloff = _math(nodes, links, "EXPONENT", _math(nodes, links, "MULTIPLY", distance.outputs["Value"], value_b=-0.8))

    def keyed_value(label):
        node = nodes.new("ShaderNodeValue")
        node.label = label
        node.outputs[0].default_value = 0.0
        return node.outputs[0]

    flash, ambient = keyed_value("flash"), keyed_value("ambient")
    near = _math(nodes, links, "MULTIPLY", falloff, flash)
    thickness = _math(nodes, links, "MULTIPLY_ADD", texture.outputs["Alpha"], value_b=0.6)
    thickness.node.inputs[2].default_value = 0.4
    everywhere = _math(nodes, links, "MULTIPLY", thickness, ambient)
    lit = _math(nodes, links, "MINIMUM", _math(nodes, links, "ADD", near, everywhere), value_b=1.5)
    amount = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", lit, texture.outputs["Alpha"]), value_b=1.5)
    glow = nodes.new("ShaderNodeVectorMath")
    glow.operation = "SCALE"
    glow.inputs[0].default_value = (0.95, 0.97, 1.0)
    links.new(amount, glow.inputs["Scale"])
    total = nodes.new("ShaderNodeVectorMath")
    total.operation = "ADD"
    links.new(texture.outputs["Color"], total.inputs[0])
    links.new(glow.outputs[0], total.inputs[1])
    links.new(total.outputs[0], emit.inputs["Color"])

    me = bpy.data.meshes.new("sky_dome")
    me.from_pydata(verts, [], faces)
    me.update()
    layer = me.uv_layers.new(name="UVMap")
    for polygon in me.polygons:
        for loop_index in polygon.loop_indices:
            layer.data[loop_index].uv = uvs[me.loops[loop_index].vertex_index]
    me.materials.append(mat)
    for polygon in me.polygons:
        polygon.use_smooth = True
    dome = bpy.data.objects.new("sky_dome", me)
    dome.scale = (280.0,) * 3
    bpy.context.scene.collection.objects.link(dome)
    return {"flash": flash, "ambient": ambient, "flash_x": flash_pos.inputs["X"], "flash_z": flash_pos.inputs["Y"]}


def build_compositor(scene, bloom):
    """Scene -> veil (the flash) -> bloom -> output. Returns the veil's factor socket."""
    tree = bpy.data.node_groups.new("FilmGrade", "CompositorNodeTree")
    scene.compositing_node_group = tree
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    nodes, links = tree.nodes, tree.links
    layers = nodes.new("CompositorNodeRLayers")
    layers.scene = scene
    veil = nodes.new("ShaderNodeMix")
    veil.data_type = "RGBA"
    veil.blend_type = "ADD"
    veil.clamp_result = False
    veil.inputs[0].default_value = 0.0                      # = flash * 0.8, keyed per frame
    veil.inputs[7].default_value = (0.82 * 0.12, 0.88 * 0.12, 0.12, 1.0)
    glare = nodes.new("CompositorNodeGlare")
    glare.name = "Bloom"
    for name, value in bloom.items():
        try:
            glare.inputs[name].default_value = value
        except (TypeError, KeyError) as error:      # never let a setting name sink the build
            print(f"glare setting {name}={value!r} skipped: {error}")
    out = nodes.new("NodeGroupOutput")
    links.new(layers.outputs["Image"], veil.inputs[6])
    links.new(veil.outputs[2], glare.inputs["Image"])
    links.new(glare.outputs["Image"], out.inputs[0])
    return veil.inputs[0]

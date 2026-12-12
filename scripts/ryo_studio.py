"""Camera-relative lighting and optical surfaces from the approved 12:19 studio."""
import math
from pathlib import Path

import bpy
from mathutils import Vector
from ryo_layout import BEAM_COLORS, DISC_THICKNESS


FLOOR_Z = -.004
BEAM_POWERS = {"gold": 5.0, "gold_arm": 2.45, "violet": 1.65}
HALOS = {"gold": (2.43, .91, .155), "gold_arm": (1.18, .46, .074), "violet": (.32, .19, .78)}


def load_look(scene, hdri):
    path = Path(__file__).resolve().parents[1] / "assets" / "ryo-look.blend"
    with bpy.data.libraries.load(str(path), link=False) as (source, chosen):
        chosen.materials = list(source.materials)
        chosen.worlds = ["Ryo | Studio world"]
        chosen.node_groups = ["Ryo | Optical finish"]
    mats = {m.name.removeprefix("Ryo | "): m for m in chosen.materials}
    scene.world = chosen.worlds[0]
    if hdri is None:
        # Avoid unbound environment textures (magenta). Keep the existing area lights and cards.
        scene.world = bpy.data.worlds.new("Neutral studio")
        scene.world.use_nodes = True
        bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs["Color"].default_value = (.85, .89, .98, 1)
        bg.inputs["Strength"].default_value = .74
        return mats, chosen.node_groups[0]
    image = bpy.data.images.load(str(hdri))
    image.pack()
    for node in scene.world.node_tree.nodes:
        if node.type == "TEX_ENVIRONMENT":
            node.image = image
    return mats, chosen.node_groups[0]


def finish(scene, tree):
    layer = scene.view_layers[0]
    glow = layer.aovs.add()
    glow.name, glow.type = "Optical glow", "COLOR"
    scene.compositing_node_group = tree
    source = next(n for n in tree.nodes if n.type == "R_LAYERS")
    source.scene, source.layer = scene, layer.name
    layer.update_render_passes()
    bpy.context.view_layer.update()
    scale = scene.render.resolution_x * scene.render.resolution_percentage / (100 * 1920)
    for n in tree.nodes:
        if n.type == "BLUR":
            n.inputs["Size"].default_value = tuple(v * scale for v in n.inputs["Size"].default_value)
            if n.label in ("Core bloom", "Outer bloom"):
                tree.links.new(source.outputs["Optical glow"], n.inputs["Image"])
    scene.cycles.filter_width = 1.19
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -.63


def area(collection, name, position, target, width, depth, power, color=(1, 1, 1)):
    light = bpy.data.lights.new(name, "AREA")
    light.shape, light.size, light.size_y = "RECTANGLE", width, depth
    light.energy, light.color = power, color
    obj = bpy.data.objects.new(name, light)
    collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (target-position).to_track_quat("-Z", "Y").to_euler()
    return obj


def stage_lights(collection, floor, center, view, extent, equipment_collections):
    # Keep the optical highlights and the large, empty areas of tabletop separately adjustable.
    table = bpy.data.collections.new("Light receivers | table")
    table.objects.link(floor)
    equipment = bpy.data.collections.new("Light receivers | instruments")
    for group in equipment_collections:
        equipment.children.link(group)
    back = Vector((-view.x, -view.y, 0)).normalized()
    if not back.length:
        back = Vector((0, 1, 0))
    right = Vector((back.y, -back.x, 0))
    scale = max(extent / 8.0, .10)
    for name, x, y, z, width, depth, watts, fraction in (
        ("Key", -2.6, -4.0, 7.0, 5.5, 5.5, 340, .73),
        ("Rim", 3.1, 2.8, 6.0, 6, 6, 510, .40),
        ("Left fill", -4.5, .4, 5.3, 8, 6, 198, 1),
        ("Right fill", 4.8, -1.3, 3.6, 10, 6, 169, 1),
    ):
        pos = center + (right*x + back*y + Vector((0, 0, z))) * scale
        target = center if name in ("Key", "Rim") else Vector((pos.x, pos.y, FLOOR_Z))
        light = area(collection, "Table | "+name, pos, target, width*scale, depth*scale,
                     watts * scale**2 * fraction)
        light.light_linking.receiver_collection = table
        if name in ("Key", "Rim"):
            lamp = area(collection, "Instruments | "+name, pos, target, width*scale, depth*scale,
                        watts * scale**2)
            lamp.light_linking.receiver_collection = equipment


def spill(collection, a, b, shade, rgb):
    length = (b-a).xy.length
    if length < .001:
        return
    mid = (a+b)/2
    lift = max(.02, mid.z-FLOOR_Z)
    blue = shade == "violet"
    power = 4.8 if blue else .22 if shade == "gold_arm" else .46
    tint = (.45, .46, 1) if blue else (1, .44, .24) if shade in ("gold", "gold_arm") else rgb
    obj = area(collection, "Spill | "+shade, mid, mid-Vector((0, 0, 1)),
               length, (.50 if blue else .33)*lift, power*length*(lift/.47), tint)
    obj.rotation_euler = (0, 0, math.atan2(b.y-a.y, b.x-a.x))
    obj.data.specular_factor = 0
    obj.visible_glossy = obj.visible_transmission = False


def card(rig, name, location, width, height, material, rotation, transmitted=False):
    mesh = bpy.data.meshes.new(name)
    w, h = width/2, height/2
    mesh.from_pydata([(-w,-h,0), (w,-h,0), (w,h,0), (-w,h,0)], [], [(0,1,2,3)])
    obj = bpy.data.objects.new(name, mesh)
    rig.objects.link(obj)
    mesh.materials.append(material)
    obj.location, obj.rotation_euler = location, rotation
    obj.display_type = "WIRE"
    obj.visible_camera = obj.visible_shadow = obj.visible_diffuse = obj.visible_volume_scatter = False
    obj.visible_transmission = transmitted
    return obj


def reflection_cards(rig, mats, row, port, axis, view, finish_key):
    key, kind, size = row["id"], row["kind"], row["size"]
    away = Vector((-view.x, -view.y, 0)).normalized()
    if not away.length:
        away = Vector((0, 1, 0))
    right = Vector((away.y, -away.x, 0))
    angle = math.atan2(right.y, right.x)
    if kind == "splitter":
        base = port + away * (.35 * size)
        base.z = max(FLOOR_Z + .001, min(port.z-size*.53, FLOOR_Z+.035*size))
        card(rig, key+" | lower glass gradient", base, 3.3*size, 2.96*size,
             mats["cube base card"], (0, 0, angle), True)
        upper = port + away * (1.6 * size) + Vector((0, 0, 1.76 * size))
        upper_material = "cube light upper card" if row.get("facet") == "light" else "cube upper card"
        card(rig, key+" | upper glass gradient", upper, 4.64*size, 3.8*size,
             mats[upper_material], (0, 0, angle+.33), True)
    elif kind == "dmd":
        ray = (-view).reflect(axis)
        if ray.z < -.01:
            loc = port + ray * ((FLOOR_Z+.025*size-port.z)/ray.z)
            card(rig, key+" | mirror reflection", loc, 1.45*size, 1.24*size,
                 mats["mirror card"], (0, 0, angle))
    elif finish_key:
        tangent = Vector((-axis.y, axis.x, 0))
        if tangent.dot(right) < 0:
            tangent.negate()
        along = {"imaging": .29, "lens": -.88, "waveplate": -.23, "filter": -.70}[finish_key]
        normal = tangent*along + Vector((0, 0, math.sqrt(1-along**2)))
        hit = port + normal*(size/2)
        ray = (-view).reflect(normal)
        distance = .85*size
        if ray.z < -.01:
            distance = min(distance, .73*(hit.z-FLOOR_Z)/-ray.z)
        width = .20 if finish_key == "imaging" else .14
        card(rig, key+" | slender rim reflection", hit+ray*distance, width*distance,
             .76*distance, mats[finish_key+" strip"], (-ray).to_track_quat("Z", "Y").to_euler())


def aperture(owner, material, port, rig, size, beam_color=None):
    # Each mirror samples its own optical hit in world space; moving it moves its reference point.
    mat = material.copy()
    mat.name = owner.name+" | face"
    point = bpy.data.objects.new(owner.name+" | beam contact", None)
    rig.objects.link(point)
    point.empty_display_size = .025*size
    point.parent = owner
    bpy.context.view_layer.update()
    point.location = owner.matrix_world.inverted() @ port
    if beam_color is None:
        tree = mat.node_tree
        for n in list(tree.nodes):
            if n.type == "OUTPUT_AOV":
                tree.nodes.remove(n)
            elif n.type == "BSDF_PRINCIPLED":
                emission = n.inputs["Emission Strength"]
                for link in list(emission.links):
                    tree.links.remove(link)
                emission.default_value = 0
    for n in mat.node_tree.nodes:
        if n.type == "TEX_COORD":
            n.object = point
        if n.type == "MATH" and n.operation == "DIVIDE":
            n.inputs[1].default_value = (.085 if material.name.endswith("slm") else .118)*size
        if n.type == "BSDF_PRINCIPLED" and beam_color:
            n.inputs["Emission Color"].default_value = (*beam_color, 1)
        if n.type == "VECT_MATH" and n.operation == "SCALE" and beam_color:
            n.inputs[0].default_value = tuple(4*v for v in beam_color)
    return mat

"""Open the delivered .blend with Blender -b and run this script after rendering."""
import json
import struct
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ryo_layout import validate


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify():
    root = Path(bpy.data.filepath).parent
    scene = bpy.context.scene
    spec = json.loads(bpy.data.texts["Optical layout.json"].as_string())
    components = spec["components"]
    ports = {key: Vector(p) for key, p in validate(spec).items()}
    check(json.loads((root/"layout.json").read_text(encoding="utf-8-sig")) == spec,
          "Saved layout.json differs from embedded layout")
    if scene.get("model_source") == "library":
        check(any(n.type == "TEX_ENVIRONMENT" and n.image and n.image.packed_file
                  for n in scene.world.node_tree.nodes), "Missing or unpacked environment")
    planned = {}
    for path in spec["paths"]:
        for a, b in zip(path["via"], path["via"][1:]):
            key = (tuple(sorted((a, b))), path["color"])
            if key not in planned:
                planned[key] = (a, b, set())
            planned[key][2].add(path["name"])
    beams = bpy.data.collections["Free-space beams"]
    check(len(beams.objects) == len(planned), "Unexpected beam count")
    # When colors share a pair of ports Blender adds a name suffix; use the assigned material.
    for (_, color), (a, b, routes) in planned.items():
        prefix = f"{a} -> {b}"
        candidates = [o for o in beams.objects if o.name == prefix or
                      (o.name.startswith(prefix+".") and o.name[len(prefix)+1:].isdigit())]
        for beam in candidates:
            if scene.get("model_source") == "builtin":
                if beam.active_material and beam.active_material.name == "Light | "+color:
                    break
                continue
            mod = next(m for m in beam.modifiers if m.type == "NODES")
            socket = next(s for s in mod.node_group.interface.items_tree
                          if s.name == "Material" and getattr(s, "in_out", "") == "INPUT")
            value = (getattr(mod.properties.inputs, socket.identifier).value
                     if hasattr(mod, "properties") else mod[socket.identifier])
            if value.name == "Light | "+color:
                break
        else:
            raise ValueError(f"Missing {color} beam at {a}, {b}")
        check(set(beam["routes"].split(" / ")) == routes, f"Incorrect route at {a}, {b}")
        points = beam.data.splines[0].bezier_points
        for point, key in zip((points[0], points[-1]), (a, b)):
            check((beam.matrix_world @ point.co - ports[key]).length < 1e-4, f"Port mismatch: {key}")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for row in components:
        if row["kind"] != "mirror":
            continue
        key = row["id"]
        suffix = "surface" if scene.get("model_source") == "builtin" else "Mirror"
        mirror = scene.objects[key+" | "+suffix].evaluated_get(depsgraph)
        axis = Vector((*row["axis"], 0)).normalized()
        mesh = mirror.to_mesh()
        try:
            face = max((mirror.matrix_world @ v.co).dot(axis) for v in mesh.vertices)
            check(abs(face - ports[key].dot(axis)) < 1e-4, f"Mirror coating misaligned: {key}")
        finally:
            mirror.to_mesh_clear()
    stage = scene.objects["White cyclorama"]
    floor_z = min((stage.matrix_world @ v.co).z for v in stage.data.vertices)
    for f in spec.get("fibres", []):
        name = f["from"]+" ~ "+f["to"]
        obj = bpy.data.collections["Fibres"].objects[name].evaluated_get(depsgraph)
        mesh = obj.to_mesh()
        try:
            check(len(mesh.vertices) > 0, f"Empty fibre: {name}")
            low = min((obj.matrix_world @ v.co).z for v in mesh.vertices)
            tolerance = .0015
            check(low >= floor_z - tolerance, f"Fibre {name} passes below stage at z={low}")
            original = scene.objects[name]
            points = original.data.splines[0].bezier_points
            key = f["from"]
            socket = scene.objects[key+" | fibre collimator"].matrix_world.translation
            ferrule = scene.objects[f["to"]+" | ferrule"].matrix_world.translation
            for tip, physical in ((points[0], socket), (points[-1], ferrule)):
                check((original.matrix_world @ tip.co-physical).length < .001,
                      f"Detached end of {name}")
            if original.get("draped") or f.get("stage_contact", {}).get("cast_shadow"):
                radius = original.get("sheath_radius", f.get("stage_contact", {}).get("radius", .016))
                rest = floor_z + radius
                check(original.visible_shadow, f"Disabled cast shadows on {name}")
                check(abs(low-floor_z) <= tolerance, f"Jacket is hovering on {name}")
                supported = sum((b.co-a.co).xy.length for a,b in zip(points,points[1:])
                                if all(abs((original.matrix_world @ p).z-rest) < tolerance
                                       for p in (a.co, a.handle_right, b.handle_left, b.co)))
                check(supported > radius*2, f"No supported span on {name}")
                rows = {c["id"]:c for c in components}
                for axis, tangent in ((rows[key]["axis"], points[0].handle_right-points[0].co),
                                      (rows[f["to"]]["axis"], points[-1].co-points[-1].handle_left)):
                    actual = (original.matrix_world.to_3x3() @ tangent).normalized()
                    expected_axis = -Vector((*axis, 0)).normalized()
                    check(actual.dot(expected_axis) > .995, f"Terminal tangent mismatch on {name}")
        finally:
            obj.to_mesh_clear()
    check(scene.camera and scene.camera.name=="Overview", "Saved active camera is incorrect")
    check("Top | alignment" in scene.objects, "Missing top-view camera")
    check(all(obj.library is None and (obj.data is None or obj.data.library is None)
              for obj in scene.objects), "Scene contains linked geometry")
    for img in bpy.data.images:
        if img.source == "FILE" and img.users:
            check(bool(img.packed_file), f"Unpacked image: {img.name}")
    check(len(bpy.data.collections["Labels"].objects) == sum(bool(c.get("label")) for c in components),
          "Label count differs from layout")
    check((scene.render.resolution_x, scene.render.resolution_y) ==
          (spec["render"]["width"], spec["render"]["height"]), "Render size differs from layout")
    expected = tuple(max(1, int(v*scene.render.resolution_percentage/100))
                     for v in (scene.render.resolution_x, scene.render.resolution_y))
    for name in ("render.png", "top.png"):
        with (root/name).open("rb") as file:
            header = file.read(24)
        check(header[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II",header[16:24]) == expected,
              f"Unexpected PNG dimensions: {name}")
    print(f"PASS: {len(components)} components, {len(planned)} unique beam segments, "
          f"{len(spec.get('fibres', []))} fibre paths; both images at {expected}, "
          f"models={scene.get('model_source', 'library')}.")


verify()

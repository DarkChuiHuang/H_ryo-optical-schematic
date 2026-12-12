"""Run in a clean Blender background process. The layout stores optical ports in world space."""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

# Only this isolated renderer imports local skill modules.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ryo_builtin
import ryo_studio as studio
from ryo_fibres import shape_fibre
from ryo_layout import SOURCE, read_layout

Z = Vector((0, 0, 1))


def block(name, position, dims, material, collection, yaw=0, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=position)
    obj = bpy.context.object
    obj.name = name
    for pt in obj.data.vertices:
        for k in range(3):
            pt.co[k] *= dims[k]
    obj.rotation_euler.z = yaw
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("Machined edges", "BEVEL")
        mod.width, mod.segments = bevel, 3
        obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    move(obj, collection)
    return obj


def move(obj, collection):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    collection.objects.link(obj)


def gn(obj, **values):
    mod = next(m for m in obj.modifiers if m.type == "NODES")
    sockets = {s.name: s.identifier for s in mod.node_group.interface.items_tree
               if getattr(s, "in_out", "") == "INPUT"}
    for key, value in values.items():
        identifier = sockets[key]
        if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
            getattr(mod.properties.inputs, identifier).value = value
        else:
            mod[identifier] = value
    obj.update_tag()


def place_asset(original, name, coll, port, normal, scale, local_port=None):
    obj = original.copy()
    coll.objects.link(obj)
    obj.name = name
    obj.rotation_euler = (0, 0, math.atan2(normal.y, normal.x) - math.pi / 2)
    obj.scale = (scale,) * 3
    if local_port is None:
        bpy.context.view_layer.update()
        box = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).bound_box
        local_port = (Vector(box[0]) + Vector(box[6])) / 2
    obj.location = port - obj.rotation_euler.to_matrix() @ (Vector(local_port) * scale)
    return obj


def spline(original, name, points, coll, settings):
    if original is None:
        data = bpy.data.curves.new(name, "CURVE")
        data.dimensions, data.bevel_resolution, data.use_fill_caps = "3D", 4, True
        data.bevel_depth = settings["Radius"] if "Radius" in settings else settings["Width"]/2
        data.materials.append(settings["Material"])
        obj = bpy.data.objects.new(name, data)
    else:
        obj = original.copy()
        obj.data = original.data.copy()
    coll.objects.link(obj)
    obj.name = name
    obj.location, obj.rotation_euler, obj.scale = (0, 0, 0), (0, 0, 0), (1, 1, 1)
    obj.data.splines.clear()
    if points:
        curve = obj.data.splines.new("BEZIER")
        curve.bezier_points.add(len(points)-1)
        for bp, point in zip(curve.bezier_points, points):
            bp.co = point
            bp.handle_left_type = bp.handle_right_type = "VECTOR"
    if original is not None:
        gn(obj, **settings)
    return obj


def shade_emission(name, rgb, strength, halo):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    out = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
    e = tree.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*rgb, 1)
    e.inputs["Strength"].default_value = strength
    tree.links.new(e.outputs[0], out.inputs["Surface"])
    aov = tree.nodes.new("ShaderNodeOutputAOV")
    aov.aov_name = "Optical glow"
    aov.inputs["Color"].default_value = (*halo, 1)
    return mat


def make_camera(name, direction, points, scene, coll, margin):
    cam = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, cam)
    coll.objects.link(obj)
    direction = Vector(direction).normalized()
    q = (-direction).to_track_quat("-Z", "Y") if abs(direction.z) < .9999 else Z.rotation_difference(Z)
    right, up = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0))
    xx, yy = [[p.dot(v) for p in points] for v in (right, up)]
    center = right * ((min(xx) + max(xx)) / 2) + up * ((min(yy) + max(yy)) / 2)
    obj.location, obj.rotation_euler = center + direction * 35, q.to_euler()
    cam.type = "ORTHO"
    aspect = scene.render.resolution_x / scene.render.resolution_y
    cam.ortho_scale = max(max(xx) - min(xx), (max(yy) - min(yy)) * aspect) * margin
    return obj


def build(args):
    if not bpy.app.background:
        raise RuntimeError("Launch a separate background Blender process for this builder")
    cfg, positions = read_layout(args.layout)
    ports = {key: Vector(p) for key, p in positions.items()}
    optics = {r["id"]: (ports[r["id"]], Vector((*r["axis"], 0)).normalized(), r)
              for r in cfg["components"]}
    if bool(args.library) != bool(args.hdri):
        raise ValueError("Provide both --library and --hdri, or omit both for built-in models")
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    outputs = [args.out / n for n in ("optical-setup.blend", "render.png", "top.png")]
    if any(p.exists() for p in [*outputs, args.out / "layout.json"]):
        raise FileExistsError("Choose a fresh output directory for the new revision")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = cfg.get("title", "Optical setup")[:62]
    scene["source"] = cfg.get("source", "")
    scene["model_source"] = "library" if args.library else "builtin"
    scene["credit"] = ("Optical component assets: Ryo Mizuta Graphics. Environment: Brown Photostudio 02, Poly Haven."
                       if args.library else "Procedural schematic models, neutral studio environment.")
    info = bpy.data.texts.new("Optical layout.json")
    info.use_fake_user = True
    info.write(json.dumps(cfg, indent=2, ensure_ascii=False))
    library = {}
    if args.library:
        with bpy.data.libraries.load(str(args.library.resolve()), link=False) as (src, dst):
            names = sorted({SOURCE[r["kind"]] for r in cfg["components"] if r["kind"] in SOURCE} |
                           {"Beam"} | ({"Optical fibre", "Connector"} if cfg.get("fibres") else set()))
            missing = set(names) - set(src.objects)
            if missing:
                raise ValueError(f"Missing library objects: {missing}")
            dst.objects = list(names)
        library = {obj.name: obj for obj in dst.objects}
    col = {}
    for name in ("Optics", "Free-space beams", "Fibres", "Labels", "Studio", "Studio reflections"):
        col[name] = bpy.data.collections.new(name)
        scene.collection.children.link(col[name])
    mat, compositor = studio.load_look(scene, args.hdri.resolve() if args.hdri else None)
    if not library:
        mat.update(ryo_builtin.finishes())
    colors = {**studio.BEAM_COLORS, **cfg.get("colors", {})}
    colors_at_ports = {port: colors[path["color"]] for path in cfg["paths"] for port in path["via"]}
    rig = col["Studio reflections"]
    camera_cfg = cfg["camera"]
    view = Vector(camera_cfg["direction"]).normalized()
    sheath = bpy.data.materials.get("Optical fibre sheath")
    if sheath:
        sheath.user_remap(mat["jacket"])
    for key, (port, axis, r) in optics.items():
        kind, size = r["kind"], r["size"]
        yaw = math.atan2(axis.y, axis.x) - math.pi/2
        finish_key = None
        if kind == "dmd":
            # The specified port is the center of the exposed die.
            for part, depth, dims, material in (
                ("ceramic body", -.055, (size,.11,size*.64), "frame"),
                ("recess lip", .005, (size*.81,.023,size*.47), "lip"),
                ("active array", .020, (size*.68,.012,size*.36), "dmd")):
                panel = block(f"{key} | {part}", port+axis*(depth-.026), dims, mat[material],
                              col["Optics"], yaw, min(.011, size*.012))
                if material == "dmd":
                    panel.data.materials[0] = studio.aperture(panel, mat["dmd"], port, rig, size,
                                                             colors_at_ports.get(key))
        elif not library:
            finish_key = ryo_builtin.instrument(r, port, axis, mat, col["Optics"], block, move,
                                                studio.aperture, rig, colors_at_ports.get(key),
                                                studio.DISC_THICKNESS)
        elif kind == "coupler":
            obj = library["Detector"].copy()
            col["Optics"].objects.link(obj)
            obj.name = key+" | fibre collimator"
            obj.rotation_mode = "QUATERNION"
            obj.rotation_quaternion = (-axis).to_track_quat("Z","Y")
            obj.scale = (size,)*3
            obj.location = port - axis*(.464916*size)
        else:
            native = library[SOURCE[kind]]
            # V1's mirror coating is on the +Y face, not at the center of its substrate.
            anchor = {"mirror":(0,.025,-.06),
                      "laser":(2.41276,.33478,.335), "detector":(1.195,.35149,.234),
                      "slm":(2.1242,-1.0058,.3274)}.get(kind)
            anchor = r.get("socket_local", anchor)
            factor = size
            if kind in ("lens","flat_lens","waveplate","filter","crystal"):
                factor = size/.4
            elif kind == "mirror":
                factor = size/.3
            elif kind == "splitter":
                factor = size/.26
            obj = place_asset(native,key+" | "+SOURCE[kind],col["Optics"],port,axis,factor,anchor)
            if kind in ("flat_lens", "lens", "waveplate", "filter"):
                finish_key = r.get("rim_finish", "lens" if kind in ("flat_lens","lens") else kind)
                gn(obj, Material=mat[finish_key])
                if kind != "lens":
                    gn(obj, **{"Thickness": studio.DISC_THICKNESS[finish_key], "Vertices": 96,
                               "Enable square lens": False})
            elif kind == "crystal":
                gn(obj, **{"Material": mat["crystal"], "Enable square lens": True,
                           "Vertices": 96, "Thickness": .20})
            elif kind == "slm":
                obj.data = obj.data.copy()
                slot = next(s for s in obj.material_slots if s.material and s.material.name == "SLM glass")
                slot.material = studio.aperture(obj, mat["slm"], port, rig, size, colors_at_ports.get(key))
            elif kind == "splitter":
                obj.rotation_euler.z = yaw + math.pi/4
                gn(obj, Material=mat["cube"])
                bevel = obj.modifiers.new("Polished arris", "BEVEL")
                bevel.width, bevel.segments = .0016, 3
                bevel.harden_normals = True
                obj.modifiers.new("Facet normals", "WEIGHTED_NORMAL")
                block(key+" | dividing plane",port,(size*1.38,.0008,size*.985),mat["coating"],col["Optics"],yaw)
        studio.reflection_cards(rig, mat, r, port, axis, view, finish_key)
        if r.get("label"):
            txt = bpy.data.curves.new(key+" label","FONT")
            txt.body, txt.align_x, txt.align_y = r["label"], "CENTER","CENTER"
            txt.size, txt.space_line, txt.extrude = r.get("label_size",cfg.get("label_size",.19)), .90, .0007
            txt.offset = .0016
            txt.materials.append(mat["label"])
            label = bpy.data.objects.new(key+" | label",txt)
            col["Labels"].objects.link(label)
            label.location = (*r["label_xy"], .006)
    strengths = cfg.get("color_strength", {})
    beams = {}
    for k in {path["color"] for path in cfg["paths"]}:
        rgb = colors[k]
        halo = (studio.HALOS[k] if k in studio.HALOS and tuple(rgb)==studio.BEAM_COLORS[k]
                else tuple(1.6*c for c in rgb))
        power = strengths.get(k, cfg.get("beam_strength", studio.BEAM_POWERS.get(k, 3.2)))
        beams[k] = shade_emission("Light | "+k, rgb, power, halo)
    edges = {}
    for path in cfg["paths"]:
        for a,b in zip(path["via"],path["via"][1:]):
            key = (tuple(sorted((a,b))),path["color"])
            if key in edges:
                edges[key]["routes"] += " / "+path["name"]
                continue
            color = path["color"]
            width = cfg.get("beam_width", .012 if color == "gold_arm" else .016)
            start, end = ports[a], ports[b]
            obj = spline(library.get("Beam"), a+" -> "+b, [start, end], col["Free-space beams"],
                         {"Material": beams[color], "Width": width, "Height": width})
            studio.spill(rig, start, end, color, colors[color])
            obj["routes"] = path["name"]
            edges[key] = obj
    for f in cfg.get("fibres",[]):
        a, b = f["from"], f["to"]
        p,n,r = optics[a]
        end,face,_ = optics[b]
        tail = p-n*(.464916*r["size"])
        stem = .13
        radius = f.get("radius", f.get("stage_contact", {}).get("radius", .016))
        if radius <= 0:
            raise ValueError(f"{a} ~ {b}: sheath radius must be positive")
        settings = ({"Radius": radius, "End fitting 1": None, "End fitting 2": None,
                     "Cross-section resolution": 32, "Fibre smoothness": 480} if library
                    else {"Radius": radius, "Material": mat["jacket"]})
        cable = spline(library.get("Optical fibre"), a+" ~ "+b, [], col["Fibres"], settings)
        shape_fibre(cable, f, tail, end+face*stem, -n, -face, studio.FLOOR_Z, radius)
        if library:
            plug = library["Connector"].copy()
            col["Fibres"].objects.link(plug)
            plug.scale = (.95,.95,stem/.17338)
        else:
            bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius*2.5, depth=stem)
            plug = bpy.context.object
            for v in plug.data.vertices:
                v.co.z -= stem/2
            plug.data.materials.append(mat["silver"])
            move(plug, col["Fibres"])
        plug.name,plug.location,plug.rotation_mode = b+" | ferrule",end+face*stem,"QUATERNION"
        plug.rotation_quaternion = face.to_track_quat("Z","Y")
    bpy.context.view_layer.update()
    points = []
    dg = bpy.context.evaluated_depsgraph_get()
    for group in ("Optics","Free-space beams","Fibres","Labels"):
        for obj in col[group].objects:
            ev = obj.evaluated_get(dg)
            if obj.type == "CURVE":
                # Curve bounds can include Blender's unit bevel box. Sample evaluated mesh.
                mesh = ev.to_mesh()
                points.extend(ev.matrix_world @ v.co for v in mesh.vertices)
                ev.to_mesh_clear()
            else:
                points.extend(ev.matrix_world @ Vector(c) for c in ev.bound_box)
    center = Vector(tuple((min(p[i] for p in points) + max(p[i] for p in points))/2 for i in range(3)))
    extent = max(max(p[i] for p in points)-min(p[i] for p in points) for i in (0,1))
    # Continuous section through a matte floor, rounded cove and vertical back wall.
    ys = [(-55.,0.),(18.,0.)]+[(18+5*math.sin(t*math.pi/32),5*(1-math.cos(t*math.pi/32))) for t in range(1,17)]+[(23.,30.)]
    vertices = [(center.x+x,center.y+y,z+studio.FLOOR_Z) for y,z in ys for x in (-60,60)]
    faces = [(j,j+1,j+3,j+2) for j in range(0,len(vertices)-2,2)]
    mesh = bpy.data.meshes.new("Cyclorama")
    mesh.from_pydata(vertices,[],faces)
    floor = bpy.data.objects.new("White cyclorama",mesh)
    col["Studio"].objects.link(floor)
    mesh.materials.append(mat["table"])
    for poly in mesh.polygons:
        poly.use_smooth=True
    studio.stage_lights(col["Studio"], floor, center, view, extent,
                        [col[k] for k in ("Optics","Fibres","Free-space beams","Labels")])
    scene.render.engine = "CYCLES"
    scene.cycles.samples = cfg["render"]["samples"]
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.transmission_bounces = 12
    scene.render.resolution_x,scene.render.resolution_y = cfg["render"]["width"],cfg["render"]["height"]
    scene.render.resolution_percentage = args.percent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    camera = make_camera("Overview",camera_cfg["direction"],points,scene,col["Studio"],camera_cfg.get("margin",1.1))
    top = make_camera("Top | alignment",(0,0,1),points,scene,col["Studio"],1.10)
    scene.camera = camera
    scene.render.filepath = "//render.png"
    studio.finish(scene, compositor)
    (args.out / "layout.json").write_text(info.as_string()+"\n", encoding="utf8")
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.region_3d.view_perspective = "CAMERA"
    # Store portable CPU settings. Optionally accelerate only the current render.
    bpy.ops.wm.save_as_mainfile(filepath=str(outputs[0]),compress=True)
    if args.gpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX","CUDA","HIP","METAL","ONEAPI"):
            try:
                prefs.compute_device_type = backend
                prefs.refresh_devices()
                usable = [d for d in prefs.devices if d.type == backend]
                if usable:
                    for d in prefs.devices:
                        d.use = d.type == backend
                    scene.cycles.device = "GPU"
                    break
            except (TypeError,RuntimeError):
                continue
    for cam, path in ((camera,outputs[1]),(top,outputs[2])):
        scene.camera = cam
        scene.render.filepath = str(path)
        if cam == top:
            scene.cycles.samples = min(24,scene.cycles.samples)
        bpy.ops.render.render(write_still=True)
    print(f"Completed {len(optics)} components, {len(edges)} distinct beam segments, {len(cfg.get('fibres',[]))} fibre routes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("layout","library","hdri","out"):
        parser.add_argument("--"+key, required=key in ("layout", "out"), type=Path)
    parser.add_argument("--gpu",action="store_true")
    parser.add_argument("--percent",type=int,default=100,choices=range(1,101),metavar="1..100")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    build(args)
    # Check the saved file, not just the in-memory scene. Runs only in this background job.
    import runpy
    verifier = Path(__file__).resolve().with_name("verify_scene.py")
    bpy.ops.wm.open_mainfile(filepath=str(args.out/"optical-setup.blend"), load_ui=False, use_scripts=False)
    runpy.run_path(str(verifier), run_name="__main__")

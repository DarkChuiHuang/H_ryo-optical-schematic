"""Procedural stand-ins for agents without the optional optical library."""
import math

import bpy
from mathutils import Vector


def finishes():
    result = {}
    for name, color, roughness in (
        ("graphite", (.052, .067, .092), .32),
        ("silver", (.46, .52, .59), .24),
        ("mirror", (.94, .96, .99), .06),
        ("barrel", (.16, .21, .27), .29),
    ):
        material = bpy.data.materials.new("Instrument | " + name)
        material.use_nodes = True
        bsdf = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Metallic"].default_value = .94
        bsdf.inputs["Roughness"].default_value = roughness
        result[name] = material
    return result


def instrument(row, port, axis, mats, collection, block, move, aperture, rig, color, thickness):
    key, kind, size = row["id"], row["kind"], row["size"]
    yaw = math.atan2(axis.y, axis.x) - math.pi/2

    def disc(part, offset, radius, depth, surface, edge=.003, curved=False):
        center = port + axis*offset
        if curved:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=80, ring_count=40, location=center)
            obj = bpy.context.object
            obj.scale = (radius, radius, depth/2)
        else:
            bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=radius, depth=depth, location=center)
            obj = bpy.context.object
            if edge:
                bevel = obj.modifiers.new("Chamfer", "BEVEL")
                bevel.width, bevel.segments = min(edge, depth*.25), 3
                obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
        obj.name = key+" | "+part
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = axis.to_track_quat("Z", "Y")
        obj.data.materials.append(mats[surface])
        for poly in obj.data.polygons:
            poly.use_smooth = curved or len(poly.vertices) == 4
        move(obj, collection)
        return obj

    def box(part, offset, dims, surface, bevel, angle=yaw):
        return block(key+" | "+part, port+axis*offset, dims, mats[surface], collection, angle, bevel)

    if kind in ("flat_lens", "waveplate", "filter", "lens"):
        finish = row.get("rim_finish", "lens" if kind in ("lens", "flat_lens") else kind)
        depth = size*(.18 if kind == "lens" else thickness[finish]/.4)
        disc(kind, 0, size/2, depth, finish, curved=kind == "lens")
        return finish
    if kind == "crystal":
        box(kind, 0, (size, size*.5, size), "crystal", size*.008)
    elif kind == "splitter":
        box("Prism", 0, (size,)*3, "cube", size*.005, yaw+math.pi/4)
        box("dividing plane", 0, (size*1.38, .0008, size*.985), "coating", 0)
    elif kind == "mirror":
        disc("back", -.065*size, .5*size, .11*size, "silver")
        disc("surface", -.005*size, .49*size, .01*size, "mirror")
    elif kind == "coupler":
        disc("fibre collimator", -.464916*size, .058*size, .042*size, "silver")
        disc("barrel", -.245*size, .086*size, .43*size, "graphite")
        disc("sleeve", -.10*size, .092*size, .045*size, "silver")
        disc("window", -.015*size, .061*size, .03*size, "lens")
    elif kind == "objective":
        for i, (z, r, d, m) in enumerate((
            (-.08, .115, .16, "barrel"), (-.26, .155, .20, "silver"),
            (-.22, .157, .022, "graphite"), (-.385, .135, .05, "barrel"),
            (-.005, .088, .01, "lens"))):
            disc(f"objective {i}", z*size, r*size, d*size, m)
    elif kind == "slm":
        box("housing", -.07*size, (.65*size, .12*size, .43*size), "graphite", .012*size)
        obj = box("active area", -.005*size, (.53*size, .01*size, .32*size), "slm", .001)
        obj.data.materials[0] = aperture(obj, mats["slm"], port, rig, size, color)
    elif kind in ("laser", "camera", "detector"):
        width, length, height = {"laser": (.30, .65, .25), "camera": (.34, .28, .32),
                                 "detector": (.30, .32, .27)}[kind]
        shell = "silver" if kind == "laser" else "graphite"
        box(kind, -(.1+length/2)*size, (width*size, length*size, height*size), shell, .012*size)
        for i, z in enumerate((.11, length+.085)):
            box(f"end cap {i}", -z*size, ((width+.012)*size, .03*size, (height+.012)*size),
                "barrel", .005*size)
        disc("socket", -.056*size, .089*size, .105*size, "silver")
        disc("bezel", -.022*size, .093*size, .032*size, "graphite")
        disc("aperture", -.004*size, .054*size, .008*size, "filter")
    else:
        raise ValueError(f"No procedural model for {key} ({kind})")
    return None

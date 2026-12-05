"""Editable Bézier cables. Layout coordinates describe the two sockets and the path across the bench."""
from bisect import bisect_right
from itertools import accumulate

from mathutils import Vector


def route_handles(start, end, start_dir, end_dir, guide, rest, drape):
    points = [start, *guide, end]
    lengths = [(b.xy-a.xy).length for a, b in zip(points, points[1:])]
    if any(v < 1e-6 for v in lengths):
        raise ValueError("Consecutive fibre guides must be distinct in the bench plane")
    knots = [0., *accumulate(lengths)]
    directions = [(b.xy-a.xy).normalized() for a, b in zip(points, points[1:])]
    tangents = [start_dir.xy.normalized()]
    tangents += [(a+b).normalized() for a, b in zip(directions, directions[1:])]
    tangents += [end_dir.xy.normalized()]
    total = knots[-1]
    # Give higher sockets more room for the free lead; preserve a supported middle span.
    drop = max(0., start.z-rest)*2.2
    rise = max(0., end.z-rest)*3.2
    compression = min(1., .75*total/max(1e-8, drop+rise))
    drop *= compression
    rise *= compression

    def height(s, i, u):
        if not drape:
            dz = points[i+1].z - points[i].z
            return points[i].z+dz*u*u*(3-2*u), dz*6*u*(1-u)/lengths[i]
        for distance, reach, tip, sign in ((s, drop, start.z, 1), (total-s, rise, end.z, -1)):
            if distance < reach:
                u = max(0., distance/reach)
                return rest+(tip-rest)*(1-u*u*(3-2*u)), -sign*(tip-rest)*6*u*(1-u)/reach
        return rest, 0.

    def evaluate(s):
        i = min(len(lengths)-1, bisect_right(knots, s)-1)
        span = lengths[i]
        u = (s-knots[i])/span
        a, b = points[i].xy, points[i+1].xy
        ma, mb = tangents[i]*span, tangents[i+1]*span
        xy = a*(2*u**3-3*u*u+1) + ma*(u**3-2*u*u+u) + b*(3*u*u-2*u**3) + mb*(u**3-u*u)
        dxy = ((b-a)*(6*u*(1-u)) + ma*(3*u*u-4*u+1) + mb*(3*u*u-2*u))/span
        z, dz = height(s, i, u)
        return Vector((*xy, z)), Vector((*dxy, dz))

    stations = sorted(set(knots + ([drop, total-rise] if drape else [])))
    result = []
    for i, s in enumerate(stations):
        p, v = evaluate(s)
        left = p-v*((s-stations[i-1])/3) if i else p
        right = p+v*((stations[i+1]-s)/3) if i+1 < len(stations) else p
        result.append((p, left, right))
    return result


def shape_fibre(obj, record, start, end, start_dir, end_dir, floor_z, radius):
    rest = floor_z + radius
    if min(start.z, end.z) < rest - 1e-5:
        raise ValueError(f"{obj.name}: socket for this sheath is below the bench")
    explicit = record.get("bezier_control_points")
    guides = record.get("via", [])
    drape = record.get("drape", all(len(q) == 2 for q in guides))
    if explicit:
        handles = [tuple(Vector(k[field]) for field in ("p", "left", "right")) for k in explicit]
        if (len(handles) < 2 or (handles[0][0]-start).length > .001
                or (handles[-1][0]-end).length > .001):
            raise ValueError(f"{obj.name}: explicit Bézier endpoints disagree with the sockets")
        drape = bool(record.get("stage_contact")) or bool(record.get("drape"))
    else:
        points = [Vector((*q[:2], rest if drape or len(q)==2 else q[2])) for q in guides]
        handles = route_handles(start, end, start_dir, end_dir, points, rest, drape)
    obj.data.splines.clear()
    spline = obj.data.splines.new("BEZIER")
    spline.resolution_u = 48
    spline.bezier_points.add(len(handles)-1)
    for bp, (p, left, right) in zip(spline.bezier_points, handles):
        bp.handle_left_type = bp.handle_right_type = "FREE"
        bp.co, bp.handle_left, bp.handle_right = p, left, right
    obj.visible_shadow = obj.visible_glossy = True
    obj["sheath_radius"], obj["draped"] = radius, drape

"""Shared JSON preflight. No bpy or third-party packages required."""
import json
import math
from pathlib import Path

SOURCE = {
    "laser": "Laser source", "detector": "Photodetector", "slm": "Spatial light modulator",
    "crystal": "Planar lens", "filter": "Planar lens", "waveplate": "Planar lens",
    "lens": "Biconvex spherical lens", "flat_lens": "Planar lens",
    "mirror": "Mirror", "splitter": "Prism",
    "coupler": "Detector", "objective": "Objective lens", "camera": "CCD Camera",
}
BEAM_COLORS = {"gold": (1, .248, .101), "gold_arm": (1, .375, .058), "violet": (.28, .009, .28)}
DISC_THICKNESS = {"imaging": .032, "lens": .041, "waveplate": .037, "filter": .040}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, field, positive=False):
    require(type(value) in (int, float) and math.isfinite(value)
            and (not positive or value > 0),
            f"{field}: expected a {'positive ' if positive else ''}finite number")
    return value


def vector(value, field, sizes=(2, 3)):
    require(isinstance(value, list) and len(value) in sizes,
            f"{field}: expected a vector of length {' or '.join(map(str, sizes))}")
    return tuple(number(n, field) for n in value)


def string(value, field):
    require(isinstance(value, str) and value.strip(), f"{field}: expected a nonempty string")
    return value


def records(obj, key, optional=False):
    rows = obj.get(key, [] if optional else None)
    require(isinstance(rows, list) and (optional or rows), f"{key}: expected a list of records")
    for i, row in enumerate(rows):
        require(isinstance(row, dict), f"{key}[{i}]: expected an object")
        yield f"{key}[{i}]", row


def mapping(obj, key):
    value = obj.get(key, {})
    require(isinstance(value, dict), f"{key}: expected an object")
    return value


def port_positions(spec):
    """Additional ports are world coordinates on one physical component."""
    ports = {}

    def add(name, xy, z):
        require(name not in ports, f"Duplicate component or port ID: {name}")
        p = vector(xy, f"{name}.p")
        ports[name] = p if len(p) == 3 else (*p, z)

    for field, row in records(spec, "components"):
        key = string(row.get("id"), field+".id")
        add(key, row.get("p"), spec["height"])
        for suffix, point in mapping(row, "ports").items():
            add(key+"."+string(suffix, key+".ports"), point, ports[key][2])
    return ports


def validate(spec):
    require(isinstance(spec, dict), "layout: expected a JSON object")
    number(spec.get("height"), "height")
    ports = port_positions(spec)
    kinds = {}
    for field, row in records(spec, "components"):
        key, kind = row["id"], row.get("kind")
        require(isinstance(kind, str) and (kind in SOURCE or kind == "dmd"),
                f"{field}.kind: unsupported {kind!r} at {key}. Define geometry for custom components first.")
        kinds[key] = kind
        require(math.hypot(*vector(row.get("axis"), key+".axis", (2,))) >= 1e-8,
                f"{key}.axis: zero direction")
        size = number(row.get("size"), key+".size", True)
        if kind == "mirror":
            axis = row["axis"]
            for suffix in row.get("ports", {}):
                ref = key+"."+suffix
                offset = [p-c for p, c in zip(ports[ref], ports[key])]
                distance = abs(sum(a*x for a, x in zip(axis, offset)))/math.hypot(*axis)
                require(distance <= 1e-4 and math.hypot(*offset) <= size/2 + 1e-4,
                        f"{ref}: port outside the mirror's reflective disk")
        if row.get("label"):
            string(row["label"], key+".label")
            vector(row.get("label_xy"), key+".label_xy", (2,))
        if "label_size" in row:
            number(row["label_size"], key+".label_size", True)
        if "socket_local" in row:
            vector(row["socket_local"], key+".socket_local", (3,))
        if "rim_finish" in row:
            require(row["rim_finish"] in tuple(DISC_THICKNESS), f"{key}.rim_finish: unknown finish")
    colors = {**BEAM_COLORS, **mapping(spec, "colors")}
    for key, rgb in mapping(spec, "colors").items():
        require(min(vector(rgb, "colors."+key, (3,))) >= 0, f"colors.{key}: negative RGB")
    for key, power in mapping(spec, "color_strength").items():
        require(key in colors, f"color_strength.{key}: undefined color")
        number(power, "color_strength."+key, True)
    for key in ("label_size", "beam_width", "beam_strength"):
        if key in spec:
            number(spec[key], key, True)
    for field, row in records(spec, "paths"):
        name = string(row.get("name"), field+".name")
        require(" / " not in name, f"{field}.name: ' / ' is reserved for shared routes")
        color = string(row.get("color"), field+".color")
        require(color in colors, f"{field}.color: undefined {color!r}, add it to colors")
        via = row.get("via")
        require(isinstance(via, list) and len(via) >= 2, f"{field}.via: need at least two ports")
        for i, key in enumerate(via):
            require(isinstance(key, str) and key in ports, f"{field}.via[{i}]: unknown port {key!r}")
        for a, b in zip(via, via[1:]):
            require(math.dist(ports[a], ports[b]) >= 1e-6, f"{field}: zero-length segment {a} to {b}")
    for field, row in records(spec, "fibres", True):
        for key, kind in (("from", "coupler"), ("to", "detector")):
            ref = string(row.get(key), field+"."+key)
            require(kinds.get(ref) == kind, f"{field}.{key}: expected a {kind} ID, got {ref!r}")
        contact = mapping(row, "stage_contact")
        number(row.get("radius", contact.get("radius", .016)), field+".radius", True)
        require(isinstance(row.get("drape", True), bool), field+".drape: expected true or false")
        require(isinstance(row.get("via", []), list), field+".via: expected a list of points")
        for i, point in enumerate(row.get("via", [])):
            vector(point, f"{field}.via[{i}]")
        if "bezier_control_points" in row:
            points = row["bezier_control_points"]
            require(isinstance(points, list) and len(points) >= 2,
                    field+".bezier_control_points: need at least two points")
            for i, point in records(row, "bezier_control_points"):
                for key in ("p", "left", "right"):
                    vector(point.get(key), f"{field}.{i}.{key}", (3,))
    camera = mapping(spec, "camera")
    require(math.hypot(*vector(camera.get("direction"), "camera.direction", (3,))) > 1e-8,
            "camera.direction: zero direction")
    number(camera.get("margin", 1.1), "camera.margin", True)
    render = mapping(spec, "render")
    for key in ("width", "height", "samples"):
        n = render.get(key)
        require(type(n) is int and n >= (1 if key == "samples" else 4),
                f"render.{key}: expected an integer >= {1 if key == 'samples' else 4}")
    return ports


def read_layout(path):
    spec = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return spec, validate(spec)

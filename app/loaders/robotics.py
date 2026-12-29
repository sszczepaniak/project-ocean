"""
Pure-Python 3.9 stdlib loader for Marine Robotics (repos/03-marine-robotics).
"""

import math
import os
import re
import struct
import threading
import xml.etree.ElementTree as ET

from app.loaders import REPOS_DIR

ROBO_DIR = os.path.join(REPOS_DIR, "03-marine-robotics")
WS_SRC = os.path.join(ROBO_DIR, "ROV-Ricketts-ros2", "stonefish_ws", "src")

_PKG_PATHS = {
    "ocean_sim": os.path.join(WS_SRC, "ocean_sim"),
    "ricketts_sim": os.path.join(WS_SRC, "RICKETTS", "ricketts_sim"),
    "lrauv_sim": os.path.join(WS_SRC, "LRAUV", "lrauv_sim"),
    "mola_auv_sim": os.path.join(WS_SRC, "MOLA_AUV", "mola_auv_sim"),
}

_LOCK = threading.Lock()
_CACHE = None


def _slugify(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _resolve_find(expr):
    if not expr:
        return ""
    def _repl(m):
        pkg = m.group(1).strip()
        return _PKG_PATHS.get(pkg, m.group(0))
    resolved = re.sub(r"\$\(\s*find\s+([^)]+)\)", _repl, expr)
    if os.path.isabs(resolved):
        return os.path.relpath(resolved, WS_SRC).replace(os.sep, "/")
    return resolved.replace(os.sep, "/")


def _to_float(val, default=None):
    if val is None or val == "":
        return default
    try:
        return float(val)
    except ValueError:
        return default


def _parse_semantic_classes():
    path = os.path.join(WS_SRC, "ocean_sim", "scenarios", "common", "semantic_classes.scn")
    classes = []
    if not os.path.isfile(path):
        return classes
    root = ET.parse(path).getroot()
    for el in root.findall(".//semantic_classes/class"):
        cid = int(el.attrib.get("id", len(classes)))
        name = el.attrib.get("name", f"class_{cid}")
        rgb_str = el.attrib.get("rgb", "0 0 0")
        rgb = [int(float(p)) for p in rgb_str.split()[:3]]
        while len(rgb) < 3:
            rgb.append(0)
        classes.append({"id": cid, "name": name, "rgb": rgb})
    return classes


def _parse_materials():
    path = os.path.join(WS_SRC, "ocean_sim", "scenarios", "common", "materials.scn")
    materials = []
    if not os.path.isfile(path):
        return materials
    root = ET.parse(path).getroot()
    for el in root.findall(".//materials/material"):
        materials.append({
            "name": el.attrib.get("name", ""),
            "density": _to_float(el.attrib.get("density"), 1000.0),
            "restitution": _to_float(el.attrib.get("restitution"), 0.5),
        })
    return materials


def _parse_worlds():
    worlds_dir = os.path.join(WS_SRC, "ocean_sim", "scenarios", "worlds")
    worlds = []
    if not os.path.isdir(worlds_dir):
        return worlds
    for fname in sorted(os.listdir(worlds_dir)):
        if not fname.endswith(".scn"):
            continue
        full = os.path.join(worlds_dir, fname)
        wid = os.path.splitext(fname)[0]
        root = ET.parse(full).getroot()

        ned = root.find(".//ned")
        water = root.find(".//water")
        waves = root.find(".//waves")
        caustics = root.find(".//caustics")

        currents = []
        for cur in root.findall(".//current"):
            vel_el = cur.find("velocity")
            currents.append({
                "type": cur.attrib.get("type", "uniform"),
                "velocity_xyz": vel_el.attrib.get("xyz", "0 0 0") if vel_el is not None else "0 0 0",
            })

        included_objects = []
        for inc in root.findall(".//include"):
            fref = _resolve_find(inc.attrib.get("file", ""))
            if "/objects/" in fref:
                included_objects.append(os.path.splitext(os.path.basename(fref))[0])

        worlds.append({
            "id": wid,
            "name": wid,
            "rel_path": os.path.relpath(full, ROBO_DIR).replace(os.sep, "/"),
            "ned_lat": _to_float(ned.attrib.get("latitude") if ned is not None else None),
            "ned_lon": _to_float(ned.attrib.get("longitude") if ned is not None else None),
            "water_density": _to_float(water.attrib.get("density") if water is not None else None, 1025.0),
            "jerlov": _to_float(water.attrib.get("jerlov") if water is not None else None),
            "water_temperature": _to_float(water.attrib.get("temperature") if water is not None else None),
            "waves_height": _to_float(waves.attrib.get("height") if waves is not None else None, 0.0),
            "waves_motion": waves.attrib.get("motion") if waves is not None else None,
            "caustics": (caustics is not None and caustics.attrib.get("enabled", "false").lower() == "true"),
            "currents": currents,
            "included_objects": included_objects,
        })
    return worlds


def _parse_objects():
    obj_dir = os.path.join(WS_SRC, "ocean_sim", "scenarios", "objects")
    objects = []
    if not os.path.isdir(obj_dir):
        return objects
    for fname in sorted(os.listdir(obj_dir)):
        if not fname.endswith(".scn"):
            continue
        full = os.path.join(obj_dir, fname)
        oid = os.path.splitext(fname)[0]
        root = ET.parse(full).getroot()

        sems = []
        seen_s = set()
        for el in root.iter("semantic"):
            cls = el.attrib.get("class")
            if cls and cls not in seen_s:
                seen_s.add(cls)
                sems.append(cls)

        meshes = []
        seen_m = set()
        for el in root.iter("mesh"):
            fn = _resolve_find(el.attrib.get("filename", ""))
            if fn and fn not in seen_m:
                seen_m.add(fn)
                meshes.append(fn)

        objects.append({
            "id": oid,
            "name": oid,
            "rel_path": os.path.relpath(full, ROBO_DIR).replace(os.sep, "/"),
            "semantic_classes": sems,
            "mesh_refs": meshes,
        })
    return objects


def _parse_robots():
    robot_files = [
        ("ricketts", os.path.join(WS_SRC, "RICKETTS", "ricketts_sim", "scenarios", "ricketts_simple.scn")),
        ("lrauv", os.path.join(WS_SRC, "LRAUV", "lrauv_sim", "scenarios", "lrauv.scn")),
        ("mola_auv", os.path.join(WS_SRC, "MOLA_AUV", "mola_auv_sim", "scenarios", "mola_auv.scn")),
    ]
    robots = []
    for rid, full in robot_files:
        if not os.path.isfile(full):
            continue
        root = ET.parse(full).getroot()
        rob_el = root.find(".//robot")
        name = rob_el.attrib.get("name", rid) if rob_el is not None else rid
        sem_el = rob_el.find("semantic") if rob_el is not None else None
        sem_cls = sem_el.attrib.get("class", "unknown") if sem_el is not None else "unknown"

        parts_count = 0
        for tag in ("external_part", "internal_part", "link"):
            parts_count += len(root.findall(f".//{tag}"))

        mats = []
        seen_mat = set()
        for m in root.iter("material"):
            mn = m.attrib.get("name")
            if mn and mn not in seen_mat:
                seen_mat.add(mn)
                mats.append(mn)

        meshes = []
        seen_mesh = set()
        for m in root.iter("mesh"):
            fn = _resolve_find(m.attrib.get("filename", ""))
            if fn and fn not in seen_mesh:
                seen_mesh.add(fn)
                meshes.append(fn)

        thrusters = [a for a in root.iter("actuator") if a.attrib.get("type") == "thruster"]
        sensors = list(root.iter("sensor"))

        robots.append({
            "id": rid,
            "name": name,
            "semantic_class": sem_cls,
            "rel_path": os.path.relpath(full, ROBO_DIR).replace(os.sep, "/"),
            "parts_count": parts_count,
            "materials_used": mats,
            "mesh_refs": meshes,
            "thruster_count": len(thrusters),
            "sensor_count": len(sensors),
        })
    return robots


def _index_meshes():
    meshes = []
    obj_count = 0
    stl_count = 0
    dae_count = 0
    seen_ids = set()

    for root, dirs, files in os.walk(WS_SRC):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for fname in sorted(files):
            low = fname.lower()
            if low.endswith(".dae"):
                dae_count += 1
                continue
            if not (low.endswith(".obj") or low.endswith(".stl")):
                continue
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, ROBO_DIR).replace(os.sep, "/")
            rel_ws = os.path.relpath(full, WS_SRC).replace(os.sep, "/")
            fmt = "obj" if low.endswith(".obj") else "stl"
            if fmt == "obj":
                obj_count += 1
            else:
                stl_count += 1

            top_cat = rel_ws.split("/", 1)[0]
            stem = os.path.splitext(fname)[0]
            base_id = _slugify(f"{top_cat}_{stem}") or _slugify(stem) or "mesh"
            mid = base_id
            idx = 2
            while mid in seen_ids:
                mid = f"{base_id}_{idx}"
                idx += 1
            seen_ids.add(mid)

            pretty_name = f"{top_cat}: {stem} ({fmt.upper()})"
            meshes.append({
                "id": mid,
                "name": pretty_name,
                "category": top_cat,
                "format": fmt,
                "size_bytes": os.path.getsize(full),
                "rel_path": rel,
                "abs_path": full,
            })

    return meshes, obj_count, stl_count, dae_count


def _parse_awesome_readme():
    path = os.path.join(ROBO_DIR, "Awesome_Marine_Robots", "README.md")
    catalog = []
    total_links = 0
    if not os.path.isfile(path):
        return catalog, total_links

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = [ln.rstrip("\r\n") for ln in fh]

    current_cat = None
    last_item = None
    link_re = re.compile(r"^\s*-\s+(?:\*\*)?\[([^\]]+)\]\((https?://[^)]+)\)(?:\*\*)?\s*(?:[—\-–:]+\s*(.*))?$")

    for line in lines:
        if line.startswith("## "):
            title = re.sub(r"^##\s+", "", line).strip()
            # Clean leading emoji/symbols if followed by space
            cleaned = re.sub(r"^[^\w]+", "", title).strip()
            current_cat = {"category": cleaned or title, "items": []}
            catalog.append(current_cat)
            last_item = None
            continue

        if current_cat is None:
            continue

        m = link_re.match(line)
        if m:
            item = {
                "title": m.group(1).strip(),
                "url": m.group(2).strip(),
                "description": (m.group(3) or "").strip(),
            }
            current_cat["items"].append(item)
            total_links += 1
            last_item = item
        elif last_item is not None and line.startswith("  ") and line.strip() and not line.strip().startswith("-"):
            extra = line.strip()
            if last_item["description"]:
                last_item["description"] += " " + extra
            else:
                last_item["description"] = extra

    non_empty = [c for c in catalog if c["items"]]
    return non_empty, total_links


def _load_all():
    semantic_classes = _parse_semantic_classes()
    materials = _parse_materials()
    worlds = _parse_worlds()
    objects = _parse_objects()
    robots = _parse_robots()
    meshes, obj_count, stl_count, dae_count = _index_meshes()
    awesome_catalog, awesome_links_count = _parse_awesome_readme()

    mesh_by_id = {m["id"]: m for m in meshes}

    overview = {
        "summary": {
            "robots_count": len(robots),
            "worlds_count": len(worlds),
            "objects_count": len(objects),
            "meshes_obj_count": obj_count,
            "meshes_stl_count": stl_count,
            "meshes_dae_count": dae_count,
            "selectable_meshes_count": len(meshes),
            "semantic_classes_count": len(semantic_classes),
            "materials_count": len(materials),
            "awesome_links_count": awesome_links_count,
        },
        "robots": robots,
        "worlds": worlds,
        "objects": objects,
        "semantic_classes": semantic_classes,
        "materials": materials,
        "meshes": [
            {k: v for k, v in m.items() if k != "abs_path"}
            for m in meshes
        ],
        "awesome_catalog": awesome_catalog,
    }
    return {"overview": overview, "mesh_by_id": mesh_by_id}


def _get_data():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    with _LOCK:
        if _CACHE is None:
            _CACHE = _load_all()
        return _CACHE


def get_overview():
    return _get_data()["overview"]


def _parse_obj(path):
    vertices = []
    faces = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line or line[0] == "#":
                continue
            parts = line.split()
            if not parts:
                continue
            tag = parts[0]
            if tag == "v" and len(parts) >= 4:
                vertices.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif tag == "f" and len(parts) >= 4:
                poly = []
                n_v = len(vertices)
                for tok in parts[1:]:
                    v_str = tok.split("/", 1)[0]
                    if not v_str:
                        continue
                    idx = int(v_str)
                    if idx < 0:
                        idx = n_v + idx
                    else:
                        idx -= 1
                    if 0 <= idx < n_v:
                        poly.append(idx)
                for i in range(1, len(poly) - 1):
                    faces.append([poly[0], poly[i], poly[i + 1]])
    return vertices, faces


def _parse_stl(path):
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        data = fh.read()

    is_binary = False
    if size >= 84:
        tri_count = struct.unpack("<I", data[80:84])[0]
        if 84 + tri_count * 50 == size:
            is_binary = True

    vert_map = {}
    vertices = []
    faces = []

    def _get_v(x, y, z):
        key = (round(x, 6), round(y, 6), round(z, 6))
        idx = vert_map.get(key)
        if idx is None:
            idx = len(vertices)
            vert_map[key] = idx
            vertices.append([round(x, 6), round(y, 6), round(z, 6)])
        return idx

    if is_binary:
        tri_count = struct.unpack("<I", data[80:84])[0]
        off = 84
        unpack_tri = struct.Struct("<12fH").unpack_from
        for _ in range(tri_count):
            vals = unpack_tri(data, off)
            off += 50
            i0 = _get_v(vals[3], vals[4], vals[5])
            i1 = _get_v(vals[6], vals[7], vals[8])
            i2 = _get_v(vals[9], vals[10], vals[11])
            faces.append([i0, i1, i2])
    else:
        text = data.decode("utf-8", errors="replace")
        tri = []
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("vertex "):
                parts = s.split()
                if len(parts) >= 4:
                    tri.append(_get_v(float(parts[1]), float(parts[2]), float(parts[3])))
                    if len(tri) == 3:
                        faces.append(tri)
                        tri = []
    return vertices, faces


def _compute_bounds(vertices):
    if not vertices:
        return {"min": [0.0, 0.0, 0.0], "max": [0.0, 0.0, 0.0], "center": [0.0, 0.0, 0.0], "radius": 1.0}
    xs = [v[0] for v in vertices]
    ys = [v[1] for v in vertices]
    zs = [v[2] for v in vertices]
    mn = [min(xs), min(ys), min(zs)]
    mx = [max(xs), max(ys), max(zs)]
    ctr = [(mn[i] + mx[i]) * 0.5 for i in range(3)]
    dx = mx[0] - mn[0]
    dy = mx[1] - mn[1]
    dz = mx[2] - mn[2]
    rad = max(1e-6, 0.5 * math.sqrt(dx * dx + dy * dy + dz * dz))
    return {
        "min": [round(v, 5) for v in mn],
        "max": [round(v, 5) for v in mx],
        "center": [round(v, 5) for v in ctr],
        "radius": round(rad, 5),
    }


def get_mesh(mesh_id, max_faces=1800):
    rec = _get_data()["mesh_by_id"].get(mesh_id)
    if rec is None:
        return None

    max_faces = max(100, min(4000, int(max_faces)))

    if rec["format"] == "obj":
        vertices, faces = _parse_obj(rec["abs_path"])
    else:
        vertices, faces = _parse_stl(rec["abs_path"])

    total_vertices = len(vertices)
    total_faces = len(faces)
    bounds = _compute_bounds(vertices)

    if total_faces > max_faces:
        step = total_faces / float(max_faces)
        decimated = [faces[int(i * step)] for i in range(max_faces)]
    else:
        decimated = faces

    # Vertex compaction
    remap = {}
    compact_vertices = []
    compact_faces = []
    for f in decimated:
        nf = []
        for idx in f:
            nidx = remap.get(idx)
            if nidx is None:
                nidx = len(compact_vertices)
                remap[idx] = nidx
                v = vertices[idx]
                compact_vertices.append([round(v[0], 5), round(v[1], 5), round(v[2], 5)])
            nf.append(nidx)
        compact_faces.append(nf)

    return {
        "id": rec["id"],
        "name": rec["name"],
        "format": rec["format"],
        "total_vertices": total_vertices,
        "total_faces": total_faces,
        "returned_vertices": len(compact_vertices),
        "returned_faces": len(compact_faces),
        "bounds": bounds,
        "vertices": compact_vertices,
        "faces": compact_faces,
    }

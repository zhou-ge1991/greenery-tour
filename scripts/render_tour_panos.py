# -*- coding: utf-8 -*-
"""Render 2:1 equirectangular landscape mock-up panoramas for the 3D tour."""
import bpy, json, math, os, random, re, sys, time
from mathutils import Vector

import sys as _sys
BASE = "./workspace"
for _a in _sys.argv[1:]:
    if _a.startswith("--base="):
        BASE = _a.split("=", 1)[1]
OUT = BASE + "/output/tour_v1"
PANOS = OUT + "/panos"
PREV = BASE + "/output/drawing_preview"
PT_TO_M = 300.0 / 72.0 * 25.4 / 1000.0
OX, OY = 150.0, 100.0

DATA = json.load(open(BASE + "/output/white_model_v2/white_model_data.json", encoding="utf-8"))
NURSERY = json.load(open(BASE + "/output/white_model_v2/nursery_points.json", encoding="utf-8"))
os.makedirs(PANOS, exist_ok=True)

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TEST = "--test" in args
ONLY_ZONE = None
for a in args:
    if a.startswith("--zone="):
        ONLY_ZONE = a.split("=", 1)[1].upper()

def nums(s):
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s or "")]

specs = {}
for r in NURSERY["trees"]:
    sp = r.get("species", "")
    if not sp:
        continue
    s = specs.setdefault(sp, dict(h=[], w=[], n=0))
    s["n"] += 1
    hn, wn = nums(r.get("H", "")), nums(r.get("W", ""))
    if hn: s["h"].append(sum(hn) / len(hn) / 100.0)
    if wn: s["w"].append(sum(wn) / len(wn) / 100.0)
for sp, s in specs.items():
    s["hm"] = sum(s["h"]) / len(s["h"]) if s["h"] else 5.0
    s["wm"] = sum(s["w"]) / len(s["w"]) if s["w"] else 4.0
species_names = [sp for sp, s in specs.items() if s["n"] > 0]
weights = [specs[sp]["n"] for sp in species_names]

PALETTE = {
    "evergreen": (0.19, 0.43, 0.20, 1), "darkgreen": (0.10, 0.35, 0.16, 1),
    "gold": (0.82, 0.62, 0.16, 1), "pink": (0.86, 0.46, 0.60, 1),
    "red": (0.56, 0.14, 0.11, 1), "bluegreen": (0.10, 0.29, 0.20, 1),
}
def class_of(sp):
    if any(k in sp for k in ("红枫", "鸡爪槭", "红叶", "紫叶")): return "red"
    if any(k in sp for k in ("樱", "海棠", "梅", "紫薇", "花石榴")): return "pink"
    if any(k in sp for k in ("银杏", "栾树", "无患子", "乌桕")): return "gold"
    if any(k in sp for k in ("水杉", "落羽杉", "雪松", "柏")): return "bluegreen"
    if any(k in sp for k in ("桂", "香樟", "榉", "朴", "胡柚")): return "darkgreen"
    return "evergreen"

def mat(name, col, rough=0.85):
    m = bpy.data.materials.new(name)
    m.diffuse_color = col
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = col
    bs.inputs["Roughness"].default_value = rough
    return m

def build_zone(zone):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.84, 0.89, 0.94, 1)
    bg.inputs["Strength"].default_value = 0.80
    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = 2.6
    sun_data.angle = math.radians(4)
    sun = bpy.data.objects.new("Sun", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(38), math.radians(15), math.radians(-32))

    d = DATA[zone]
    mat_trunk = mat("trunk", (0.30, 0.23, 0.17, 1))
    mat_water = mat("water", (0.06, 0.55, 0.74, 1), 0.25)
    mat_bldg = mat("building", (0.84, 0.84, 0.82, 1))
    palette = {k: mat("leaf_" + k, v) for k, v in PALETTE.items()}

    W_PT, H_PT, rot = d["W"], d["H"], d["rot"]
    x0 = (0 - OX) * PT_TO_M; x1 = (W_PT - OX) * PT_TO_M
    y0 = (OY - H_PT) * PT_TO_M; y1 = (OY - 0) * PT_TO_M
    mesh = bpy.data.meshes.new("GroundMesh")
    mesh.from_pydata([(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vx, vy, _ = mesh.vertices[mesh.loops[li].vertex_index].co
            u = (vx / PT_TO_M + OX) / W_PT
            v = 1.0 - (OY - vy / PT_TO_M) / H_PT
            uv.data[li].uv = (u, v)
    ground = bpy.data.objects.new("Ground", mesh)
    scene.collection.objects.link(ground)
    mat_g = bpy.data.materials.new("SitePlan")
    mat_g.use_nodes = True
    nt = mat_g.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(PREV + "/LP-1-101" + zone + ".png")
    bs = nt.nodes.get("Principled BSDF")
    nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.95
    ground.data.materials.append(mat_g)

    for i, wp in enumerate(d["water"]):
        if len(wp) < 3: continue
        m = bpy.data.meshes.new("Water%d" % i)
        m.from_pydata([(x, y, 0.06) for x, y in wp], [], [tuple(range(len(wp)))])
        m.update()
        o = bpy.data.objects.new("Water%d" % i, m)
        o.data.materials.append(mat_water)
        scene.collection.objects.link(o)

    for i, bp in enumerate(d["buildings"]):
        if len(bp) < 3: continue
        n = len(bp)
        verts = [(x, y, 0) for x, y in bp] + [(x, y, 3.0) for x, y in bp]
        faces = [tuple(range(n, 2 * n))]
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((k, k2, n + k2, n + k))
        m = bpy.data.meshes.new("Bldg%d" % i)
        m.from_pydata(verts, [], faces)
        m.update()
        o = bpy.data.objects.new("Bldg%d" % i, m)
        o.data.materials.append(mat_bldg)
        scene.collection.objects.link(o)

    rng = random.Random(20261229 + ord(zone))
    assigned = rng.choices(species_names, weights=weights, k=len(d["trees"]))
    tree_objs = []
    for (x, y, r_pt), sp in zip(d["trees"], assigned):
        s = specs[sp]
        H = max(2.0, min(11.0, s["hm"] * rng.uniform(0.9, 1.1)))
        W = max(1.2, min(8.0, s["wm"] * rng.uniform(0.9, 1.1)))
        rad = max(0.6, W / 2.0)
        lm = palette[class_of(sp)]
        tree_objs.append((x, y, H, rad))
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=max(0.08, H * 0.022),
                                            depth=H * 0.55, location=(x, y, H * 0.275))
        bpy.context.object.data.materials.append(mat_trunk)
        for dx, dy, dz, rr in [(0, 0, H * 0.72, rad),
                               (rad * 0.35, rad * 0.2, H * 0.66, rad * 0.68),
                               (-rad * 0.32, -rad * 0.22, H * 0.76, rad * 0.62)]:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rr,
                                                  location=(x + dx, y + dy, dz))
            o = bpy.context.object
            o.scale = (1.0, 1.0, 0.85)
            o.data.materials.append(lm)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = "PANO"
    cam_data.cycles.panorama_type = "EQUIRECTANGULAR"
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 86
    scene.view_settings.view_transform = "Standard"
    return scene, cam, cam_data, d, tree_objs

def in_any_bldg(poly_list, px, py):
    for poly in poly_list:
        inside = False
        n = len(poly)
        for i in range(n):
            x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
            if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-9) + x1):
                inside = not inside
        if inside:
            return True
    return False

def pick_cam(v, d, tree_objs, eye_h=1.70, relaxed=False):
    b = d["bounds"]
    vx = min(max(v["x_m"], b["x0"] + 3), b["x1"] - 3)
    vy = min(max(v["y_m"], b["y0"] + 3), b["y1"] - 3)
    base_yaw = math.radians(v["yaw"])
    best = None
    for dyaw in (-21, -14, -7, 0, 7, 14, 21) if relaxed else (-14, -7, 0, 7, 14):
        yaw = base_yaw + math.radians(dyaw)
        hx, hy = math.sin(yaw), -math.cos(yaw)
        for back in (0, 2, 4, 6, 8, 10) if relaxed else (0, 2, 4, 6, 8):
            for lat in (-7, -5, -2.5, 0, 2.5, 5, 7) if relaxed else (-5, -2.5, 0, 2.5, 5):
                px = vx - hx * back + (-hy) * lat
                py = vy - hy * back + hx * lat
                if not (b["x0"] + 1 < px < b["x1"] - 1 and b["y0"] + 1 < py < b["y1"] - 1):
                    continue
                if relaxed:
                    if in_any_bldg(d["buildings"], px, py):
                        continue
                elif in_any_bldg(d["buildings"], px, py) or in_any_bldg(d["buildings"], px + hx * 1.5, py + hy * 1.5):
                    continue
                body_bad = False
                for tx, ty, H, rad in tree_objs:
                    margin = max(0.35, rad * 0.5) if relaxed else rad + 0.8
                    if H * 0.35 > eye_h - 0.4 and math.hypot(tx - px, ty - py) < margin:
                        body_bad = True; break
                if body_bad:
                    continue
                pen = 0.0
                for tx, ty, H, rad in tree_objs:
                    dx, dy = tx - px, ty - py
                    along = dx * hx + dy * hy
                    if not (1.0 < along < 22.0): continue
                    lat_d = abs(dx * (-hy) + dy * hx)
                    clear = rad + 0.9
                    if lat_d < clear and H * 0.45 > eye_h - 0.6:
                        pen += (clear - lat_d) / (along + 2.0)
                score = pen + 0.004 * math.hypot(px - vx, py - vy)
                if best is None or score < best[0]:
                    best = (score, px, py, yaw)
    return best

meta = []
ONLY_MISSING = "--missing" in args
existing = {}
if os.path.exists(OUT + "/panos_meta.json"):
    for m in json.load(open(OUT + "/panos_meta.json", encoding="utf-8")):
        existing[(m["zone"], m["id"])] = m
zones = [ONLY_ZONE] if ONLY_ZONE else list("ABCDE")
for zone in zones:
    scene, cam, cam_data, d, tree_objs = build_zone(zone)
    print("ZONE", zone, "trees", len(tree_objs), "vps", len(d["viewpoints"]), flush=True)
    vps = d["viewpoints"][:1] if TEST else d["viewpoints"]
    for v in vps:
        if ONLY_MISSING and (zone, v["id"]) in existing:
            continue
        picked = pick_cam(v, d, tree_objs) or pick_cam(v, d, tree_objs, relaxed=True)
        if picked is None:
            print("SKIP_NO_CAM", v["id"], flush=True)
            continue
        pen, px, py, yaw = picked
        hx, hy = math.sin(yaw), -math.cos(yaw)
        cam.location = (px, py, 1.70)
        cam.rotation_euler = (Vector((px + hx * 24, py + hy * 24, 1.70)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        fn = "%s_%s_pano.jpg" % (zone, v["id"])
        scene.render.filepath = os.path.join(PANOS, fn)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        print("DONE", fn, "cam", round(px, 2), round(py, 2), "yaw", round(math.degrees(yaw)),
              "pen", round(pen, 3), "sec", round(dt, 1), "kb", os.path.getsize(scene.render.filepath) // 1024, flush=True)
        meta.append({"zone": zone, "id": v["id"], "name": v["name"], "subject": v["subject"],
                     "file": fn, "x_m": round(px, 2), "y_m": round(py, 2),
                     "yaw": round(math.degrees(yaw), 1), "penalty": round(pen, 3)})
    if TEST:
        break

if os.path.exists(OUT + "/panos_meta.json"):
    old = json.load(open(OUT + "/panos_meta.json", encoding="utf-8"))
    idx = {(m["zone"], m["id"]): m for m in old}
    for m in meta:
        idx[(m["zone"], m["id"])] = m
    meta = sorted(idx.values(), key=lambda m: (m["zone"], m["id"]))
with open(OUT + "/panos_meta.json", "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)
print("META_TOTAL", len(meta), flush=True)

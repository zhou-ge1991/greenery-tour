# -*- coding: utf-8 -*-
"""Guiyuyingyue whole-site (zones A-E) greening white model + viewpoint plan v2."""
import base64, csv, io, json, math, os
from collections import Counter, deque
import fitz
from PIL import Image

import sys as _sys
ROOT = "./blueprint/pdf"
BASE = "./workspace"
for _a in _sys.argv[1:]:
    if _a.startswith("--pdf-root="):
        ROOT = _a.split("=", 1)[1]
    elif _a.startswith("--base="):
        BASE = _a.split("=", 1)[1]
PREVIEW = BASE + "/output/drawing_preview"
OUT = BASE + "/output/white_model_v2"
os.makedirs(OUT, exist_ok=True)

PT_TO_M = 300.0 / 72.0 * 25.4 / 1000.0  # 1:300 -> 0.105833 m/pt
OX, OY = 150.0, 100.0  # unified model origin (pt, display coords)
ZONES = "ABCDE"
STAMP = "v2_20261229"

def near(c, t, tol=0.06):
    return c is not None and all(abs(a - b) <= tol for a, b in zip(c[:3], t))

def zone_geom(pg):
    rot = pg.rotation
    if rot == 270:
        W, H = 1191.0, 1684.0
        tr = lambda x, y: (y, H - x)
        valid = lambda x, y: 20 <= x <= 1171 and 20 <= y <= 1520
    else:
        W, H = 2106.0, 1191.0
        tr = lambda x, y: (x, y)
        valid = lambda x, y: 20 <= x <= 1880 and 20 <= y <= 1160
    return rot, W, H, tr, valid

def mxy(x, y):
    return ((x - OX) * PT_TO_M, (OY - y) * PT_TO_M)

# ---------- 1. Tree crowns from LP-1-701X.pdf ----------
def extract_trees(zone):
    path = os.path.join(ROOT, "LP-1-701%s.pdf" % zone)
    doc = fitz.open(path)
    pg = doc[0]
    rot, W, H, tr, valid = zone_geom(pg)
    circles = []
    arcs4 = 0
    def add_if_circle(pts):
        if len(pts) < 6:
            return
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        w, h = x1 - x0, y1 - y0
        if w < 2 or h < 2 or abs(w - h) / max(w, h) > 0.18:
            return
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        r = (w + h) / 4
        if not (5 <= r <= 45) or not valid(cx, cy):
            return
        ds = [math.hypot(p[0] - cx, p[1] - cy) for p in pts[:-1]]
        if not ds:
            return
        mean = sum(ds) / len(ds)
        if mean < 3 or max(abs(d - mean) for d in ds) / mean > 0.25:
            return
        circles.append((round(cx, 1), round(cy, 1), round(r, 1)))
    for d in pg.get_drawings():
        items = d["items"]
        cs = [it for it in items if it[0] == "c"]
        if len(cs) == 4 and len(items) == 4:
            arcs4 += 1
            add_if_circle([tr(it[j].x, it[j].y) for it in cs for j in (1, 4)])
            continue
        ls = [it for it in items if it[0] == "l"]
        if 8 <= len(ls) <= 80 and len(ls) == len(items):
            first, last = ls[0][1], ls[-1][2]
            if math.hypot(first.x - last.x, first.y - last.y) <= 2.0:
                add_if_circle([tr(it[1].x, it[1].y) for it in ls] + [tr(last.x, last.y)])
    doc.close()
    uniq = []
    for c in sorted(circles, key=lambda t: (t[2], t[0], t[1])):
        if any(abs(c[0]-u[0]) < 2.5 and abs(c[1]-u[1]) < 2.5 and abs(c[2]-u[2]) < 2.5 for u in uniq):
            continue
        uniq.append(c)
    print("  trees", zone, "arcs4", arcs4, "unique", len(uniq), flush=True)
    return uniq

# ---------- 2. Building / structure closed outlines from LP-1-101X.pdf ----------
def extract_buildings(zone, valid):
    path = os.path.join(ROOT, "LP-1-101%s.pdf" % zone)
    doc = fitz.open(path)
    pg = doc[0]
    _, _, _, tr, _ = zone_geom(pg)
    polys = []
    for min_w, min_area in ((0.48, 400), (0.36, 400), (0.48, 180)):
        for d in pg.get_drawings():
            c = d.get("color"); w = d.get("width") or 0
            if c is None or not all(abs(a) <= 0.02 for a in c[:3]) or w < min_w:
                continue
            pts = [tr(it[1].x, it[1].y) for it in d["items"] if it[0] == "l"]
            if len(pts) < 4:
                continue
            if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) > 3.0:
                continue
            area = abs(sum(pts[i][0]*pts[i+1][1] - pts[i+1][0]*pts[i][1] for i in range(len(pts)-1))) / 2
            if area < min_area:
                continue
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            if not valid(cx, cy):
                continue
            # remove duplicate outlines
            if any(abs(cx-p[0]) < 5 and abs(cy-p[1]) < 5 and abs(area-p[2]) < 100 for p in polys):
                continue
            polys.append((cx, cy, area, pts))
        if len(polys) >= 3:
            break
    doc.close()
    result = [p[3] for p in polys]
    print("  buildings", zone, len(result), flush=True)
    return result

# ---------- 3. Water bodies from rendered PNG cyan pixels ----------
def extract_water(zone, W, H, valid):
    png = os.path.join(PREVIEW, "LP-1-101%s.png" % zone)
    im = Image.open(png).convert("RGB")
    sx, sy = im.width / W, im.height / H
    step = 3
    gw, gh = (im.width + step - 1) // step, (im.height + step - 1) // step
    mask = bytearray(gw * gh)
    px = im.load()
    for gy in range(gh):
        py = min(im.height - 1, gy * step)
        for gx in range(gw):
            pxx = min(im.width - 1, gx * step)
            r, g, b = px[pxx, py]
            # saturated blue water fill; excludes low-saturation blue-grey paving (r~120,g~160,b~180)
            if b >= 115 and b - r >= 55 and g - r >= 18 and r < 112:
                mask[gy * gw + gx] = 1
    # connected components (8-neighborhood)
    seen = bytearray(gw * gh)
    comps = []
    for gy in range(gh):
        for gx in range(gw):
            idx = gy * gw + gx
            if not mask[idx] or seen[idx]:
                continue
            q = deque([idx]); seen[idx] = 1; cells = []
            while q:
                k = q.popleft(); cells.append(k)
                kx, ky = k % gw, k // gw
                for dy in (-1, 0, 1):
                    ny = ky + dy
                    if ny < 0 or ny >= gh: continue
                    for dx in (-1, 0, 1):
                        nx = kx + dx
                        if nx < 0 or nx >= gw: continue
                        nk = ny * gw + nx
                        if mask[nk] and not seen[nk]:
                            seen[nk] = 1; q.append(nk)
            if len(cells) >= 30:
                comps.append(cells)
    comps.sort(key=len, reverse=True)
    water_polys = []
    for cells in comps[:4]:
        rows = {}
        for k in cells:
            gy, gx = divmod(k, gw)
            rows.setdefault(gy, []).append(gx)
        ys = sorted(rows)
        left = [(min(rows[y]) * step / sx, y * step / sy) for y in ys]
        right = [(max(rows[y]) * step / sx, y * step / sy) for y in ys]
        outline = left + list(reversed(right))
        cx = sum(p[0] for p in outline) / len(outline)
        cy = sum(p[1] for p in outline) / len(outline)
        if valid(cx, cy):
            water_polys.append(outline)
    print("  water", zone, "components", len(comps), "kept", len(water_polys), flush=True)
    return water_polys

# ---------- 4. Auto viewpoints based on site features ----------
def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-9) + x1):
            inside = not inside
    return inside

def auto_viewpoints(zone, W, H, valid, trees, buildings, water_polys):
    min_dist = 210 if W > H else 180
    cands = []
    wcenters = []
    for wp in water_polys:
        wcenters.append((sum(p[0] for p in wp) / len(wp), sum(p[1] for p in wp) / len(wp)))
    step = 90
    x = 80
    while x < W - 60:
        y = 80
        while y < (1520 if H > W else 1140):
            if valid(x, y):
                blocked = any(point_in_poly(x, y, b) for b in buildings)
                too_close_tree = any(math.hypot(x - t[0], y - t[1]) < 14 for t in trees)
                ntrees = sum(1 for t in trees if math.hypot(x - t[0], y - t[1]) <= 90)
                near_water = min((math.hypot(x - p[0], y - p[1]) for wp in water_polys for p in wp), default=999)
                if not blocked and not too_close_tree:
                    score = ntrees * 1.2 + (25 if 25 <= near_water <= 150 else 0) - near_water * 0.02
                    cands.append((score, x, y, ntrees, near_water))
            y += step
        x += step
    cands.sort(reverse=True)
    chosen = []
    for score, x, y, ntrees, near_water in cands:
        if all(math.hypot(x - c[1], y - c[2]) >= min_dist for c in chosen):
            chosen.append((score, x, y, ntrees, near_water))
        if len(chosen) >= 8:
            break
    vps = []
    for i, (score, x, y, ntrees, near_water) in enumerate(chosen, 1):
        # facing: toward nearest water centroid, else toward drawing center
        if wcenters:
            tx, ty = min(wcenters, key=lambda c: math.hypot(x - c[0], y - c[1]))
        else:
            tx, ty = W / 2, (760 if H > W else H / 2)
        dx, dy = tx - x, ty - y
        yaw = (math.degrees(math.atan2(dx, -dy)) + 360) % 360
        ny = "北侧" if y < H * 0.35 else ("南侧" if y > H * 0.68 else "中部")
        nx = "西侧" if x < W * 0.38 else ("东侧" if x > W * 0.62 else "")
        if near_water <= 60:
            name = ny + "水景节点"
            subject = "水景边缘、周边乔木与铺装"
        elif ntrees >= 8:
            name = ny + nx + "树阵绿地"
            subject = "成片乔木、宅间绿地与园路"
        else:
            name = ny + nx + "园路绿地"
            subject = "主园路、两侧乔木与景观铺装"
        vps.append(dict(id="%s-P%02d" % (zone, i), name=name,
                        x_pt=round(x, 1), y_pt=round(y, 1),
                        x_m=round(mxy(x, y)[0], 2), y_m=round(mxy(x, y)[1], 2),
                        yaw=round(yaw), subject=subject, nearby_trees=ntrees,
                        water_dist_pt=round(near_water, 1), photo="2:1全景/人视"))
    print("  viewpoints", zone, len(vps), flush=True)
    return vps

# ---------- 5. OBJ writer ----------
class ObjBuilder:
    def __init__(self, header):
        self.lines = [header, "# Source: LP-1-101A~E.pdf + LP-1-701A~E.pdf (1:300), GTS Lanyuan",
                      "# Units: meters; schematic heights 3.0m building / 4.0m tree / 0.05m water",
                      "mtllib white_model.mtl"]
        self.v = 0
    def add_poly(self, pts3d, group):
        self.lines.append("g " + group)
        self.lines.append("usemtl " + group)
        idx = []
        for x, y, z in pts3d:
            self.v += 1
            self.lines.append("v %.3f %.3f %.3f" % (x, y, z))
            idx.append(str(self.v))
        self.lines.append("f " + " ".join(idx))
    def add_extruded(self, poly2d, z0, z1, group):
        if len(poly2d) < 3:
            return
        # enforce counter-clockwise 2D order so top face normal points +Z
        signed = sum(poly2d[i][0] * poly2d[(i + 1) % len(poly2d)][1]
                     - poly2d[(i + 1) % len(poly2d)][0] * poly2d[i][1]
                     for i in range(len(poly2d)))
        pts = list(poly2d) if signed > 0 else list(reversed(poly2d))
        self.add_poly([(x, y, z1) for x, y in pts], group)
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            self.add_poly([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], group)
    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")

# ---------- Main ----------
zdata = {}
for z in ZONES:
    print("ZONE", z, flush=True)
    doc = fitz.open(os.path.join(ROOT, "LP-1-101%s.pdf" % z))
    rot, W, H, _, valid = zone_geom(doc[0])
    doc.close()
    trees = extract_trees(z)
    buildings = extract_buildings(z, valid)
    water = extract_water(z, W, H, valid)
    vps = auto_viewpoints(z, W, H, valid, trees, buildings, water)
    zdata[z] = dict(rot=rot, W=W, H=H, trees=trees, buildings=buildings,
                    water=water, viewpoints=vps)
    # per-zone OBJ
    ob = ObjBuilder("# Guiyuyingyue Zone %s greening white model %s" % (z, STAMP))
    gx0, gy0 = mxy(OX, OY)
    gx1, gy1 = mxy(min(W, 1191.0), H)
    xa, xb = sorted((gx0, gx1))
    ya, yb = sorted((gy0, gy1))
    ob.add_poly([(xa, ya, 0), (xb, ya, 0), (xb, yb, 0), (xa, yb, 0)], "ground")
    for wp in water:
        ob.add_poly([(mxy(x, y)[0], mxy(x, y)[1], 0.05) for x, y in wp], "water")
    for bp in buildings:
        ob.add_extruded([mxy(x, y) for x, y in bp], 0.0, 3.0, "building")
    for cx, cy, r in trees:
        xm, ym = mxy(cx, cy)
        rm = max(0.25, min(3.2, r * PT_TO_M * 0.7))
        ring = [(xm + rm * math.cos(2 * math.pi * i / 6), ym + rm * math.sin(2 * math.pi * i / 6)) for i in range(6)]
        ob.add_extruded(ring, 0.0, 4.0, "trees")
    ob.save(os.path.join(OUT, "<项目名>_%s区绿化白模_%s.obj" % (z, STAMP)))

# combined OBJ (all zones in shared coordinate frame)
all_ob = ObjBuilder("# Guiyuyingyue whole site A-E greening white model %s" % STAMP)
gx0, gy0 = mxy(OX, OY)
_allpts = ([mxy(cx, cy) for z in ZONES for cx, cy, _ in zdata[z]["trees"]]
           + [mxy(x, y) for z in ZONES for bp in zdata[z]["buildings"] for x, y in bp]
           + [mxy(x, y) for z in ZONES for wp in zdata[z]["water"] for x, y in wp])
_gx0 = min(p[0] for p in _allpts) - 5
_gx1 = max(p[0] for p in _allpts) + 5
_gy0 = min(p[1] for p in _allpts) - 5
_gy1 = max(p[1] for p in _allpts) + 5
all_ob.add_poly([(_gx0, _gy0, 0), (_gx1, _gy0, 0), (_gx1, _gy1, 0), (_gx0, _gy1, 0)], "ground")
for z in ZONES:
    D = zdata[z]
    for wp in D["water"]:
        all_ob.add_poly([(mxy(x, y)[0], mxy(x, y)[1], 0.05) for x, y in wp], "water")
    for bp in D["buildings"]:
        all_ob.add_extruded([mxy(x, y) for x, y in bp], 0.0, 3.0, "building")
    for cx, cy, r in D["trees"]:
        xm, ym = mxy(cx, cy)
        rm = max(0.25, min(3.2, r * PT_TO_M * 0.7))
        ring = [(xm + rm * math.cos(2 * math.pi * i / 6), ym + rm * math.sin(2 * math.pi * i / 6)) for i in range(6)]
        all_ob.add_extruded(ring, 0.0, 4.0, "trees")
all_ob.save(os.path.join(OUT, "<项目名>_大区绿化白模_%s.obj" % STAMP))
with open(os.path.join(OUT, "white_model.mtl"), "w", encoding="utf-8") as f:
    f.write("newmtl ground\nKd 0.92 0.93 0.92\nnewmtl water\nKd 0.05 0.70 0.90\nnewmtl building\nKd 0.85 0.85 0.85\nnewmtl trees\nKd 0.20 0.65 0.40\n")

# CSV (all viewpoints)
csv_path = os.path.join(OUT, "<项目名>_五区点位规划表_%s.csv" % STAMP)
with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["分区", "机位编号", "机位名称", "图面X(pt)", "图面Y(pt)", "模型X(m)", "模型Y(m)",
                "建议朝向(度,0=图面上方)", "周边90pt乔木数", "距水体(pt)", "主要拍摄对象", "建议照片类型", "拍摄高度说明"])
    for z in ZONES:
        for v in zdata[z]["viewpoints"]:
            w.writerow([z + "区", v["id"], v["name"], v["x_pt"], v["y_pt"], v["x_m"], v["y_m"],
                        v["yaw"], v["nearby_trees"], v["water_dist_pt"], v["subject"], v["photo"],
                        "1.6m人视高度（建议值，非图纸标注）"])

# JSON payload for HTML (compact)
payload = {}
for z in ZONES:
    D = zdata[z]
    im = Image.open(os.path.join(PREVIEW, "LP-1-101%s.png" % z)).convert("RGB")
    im.thumbnail((900, 1300))
    buf = io.BytesIO(); im.save(buf, format="JPEG", quality=76, optimize=True)
    payload[z] = dict(
        W=D["W"], H=D["H"], rot=D["rot"],
        trees=[[round(mxy(cx, cy)[0], 2), round(mxy(cx, cy)[1], 2), round(max(0.25, min(3.2, r * PT_TO_M * 0.7)), 2)] for cx, cy, r in D["trees"]],
        water=[[[round(mxy(x, y)[0], 2), round(mxy(x, y)[1], 2)] for x, y in wp] for wp in D["water"]],
        buildings=[[[round(mxy(x, y)[0], 2), round(mxy(x, y)[1], 2)] for x, y in bp] for bp in D["buildings"]],
        viewpoints=D["viewpoints"],
        bounds=dict(x0=round(gx0, 2), x1=round(gx1, 2), y0=round(gy1, 2), y1=round(gy0, 2)),
        img=base64.b64encode(buf.getvalue()).decode("ascii"),
    )
with open(os.path.join(OUT, "white_model_data.json"), "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":")) if False else f.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
print("JSON saved", flush=True)

html = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>大区绿化白模与点位规划（示范项目版）</title>
<style>
:root{--green:#009B4E;--bg:#f4f7f4;--ink:#1b2a20;--line:#d7e2d9}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei",system-ui,sans-serif}
header{background:var(--green);color:#fff;padding:12px 18px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
header h1{margin:0;font-size:17px;font-weight:600}header span{font-size:12px;opacity:.92}
.tabs{display:flex;flex-wrap:wrap;gap:6px;padding:10px 14px;background:#fff;border-bottom:1px solid var(--line)}
.tabs button{border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:6px;padding:6px 14px;cursor:pointer;font-size:13px}
.tabs button.active{background:var(--green);border-color:var(--green);color:#fff}
main{max-width:1440px;margin:0 auto;padding:14px;display:grid;grid-template-columns:1fr 340px;gap:14px}
@media(max-width:900px){main{grid-template-columns:1fr}}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.card h2{margin:0;padding:10px 14px;font-size:14px;border-bottom:1px solid var(--line);background:#fafcf9}
canvas{display:block;width:100%;height:580px;touch-action:none;cursor:grab}
.ctrl{display:flex;flex-wrap:wrap;gap:10px;padding:10px 14px;border-top:1px solid var(--line);font-size:12px;align-items:center}
.ctrl label{display:flex;gap:4px;align-items:center;cursor:pointer}.ctrl button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:4px 10px;cursor:pointer;color:var(--ink)}
.vplist{max-height:640px;overflow:auto}.vp{padding:9px 14px;border-bottom:1px solid var(--line);cursor:pointer;font-size:12px}
.vp:hover,.vp.active{background:#eaf6ee}.vp b{color:var(--green);font-size:13px}.vp div{color:#54645a;margin-top:3px;line-height:1.5}
.note{padding:10px 14px;font-size:11px;color:#54645a;line-height:1.6}
</style></head><body>
<header><h1>五区绿化白模与点位规划（示范项目版）</h1><span>依据 LP-1-101A~E / LP-1-701A~E（1:300）矢量提取 · 2026-12-29</span></header>
<div class="tabs" id="tabs"></div>
<main>
<div class="card"><h2 id="title">白模轴测预览（拖拽旋转 / 滚轮缩放）</h2><canvas id="cv"></canvas>
<div class="ctrl">
<label><input type="checkbox" id="l_ground" checked>底图</label>
<label><input type="checkbox" id="l_water" checked>水体</label>
<label><input type="checkbox" id="l_building" checked>构筑物</label>
<label><input type="checkbox" id="l_trees" checked>乔木(<span id="tc"></span>)</label>
<label><input type="checkbox" id="l_vp" checked>机位</label>
<button id="reset">复位视角</button><span id="hint" style="color:#54645a"></span>
</div></div>
<div class="card"><h2 id="vptitle">点位规划清单</h2><div class="vplist" id="vplist"></div>
<div class="note">机位由乔木分布、水体与建筑轮廓自动评分推算，朝向以图面上方为 0° 基准；现场以实际可通行位置校准。乔木高度 4.0m、构筑物 3.0m、拍摄高度 1.6m 均为白模示意，非图纸实测值。</div>
</div></main>
<script>
const D = __PAYLOAD__;
const ZONES = ['A','B','C','D','E'];
let zone = 'A', ang=-0.62, pitch=0.52, scale=1.0, active=-1, drag=false, lx=0, ly=0;
const cv=document.getElementById('cv'),ctx=cv.getContext('2d');
const img=new Image();
function resize(){const r=cv.getBoundingClientRect(),d=window.devicePixelRatio||1;cv.width=r.width*d;cv.height=r.height*d;ctx.setTransform(d,0,0,d,0,0);draw();}
function proj(x,y,z){
  const d=D[zone], b=d.bounds, cx=(b.x0+b.x1)/2, cy=(b.y0+b.y1)/2;
  let X=x-cx,Y=y-cy;
  const rx=X*Math.cos(ang)-Y*Math.sin(ang), ry=X*Math.sin(ang)+Y*Math.cos(ang);
  const sx=rx, sy=-ry*Math.sin(pitch)-z*Math.cos(pitch);
  const k=scale*Math.min(cv.clientWidth/(b.x1-b.x0)*0.92, cv.clientHeight/((b.y1-b.y0)*Math.sin(pitch)+60)*0.88);
  return [cv.clientWidth/2+sx*k, cv.clientHeight/2+sy*k+40];
}
function poly(pts,fill,stroke,lw){if(pts.length<3)return;ctx.beginPath();pts.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.closePath();if(fill){ctx.fillStyle=fill;ctx.fill();}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=lw||1;ctx.stroke();}}
function draw(){
  const d=D[zone], b=d.bounds, w=cv.clientWidth,h=cv.clientHeight;ctx.clearRect(0,0,w,h);
  const c0=proj(b.x0,b.y1,0), c1=proj(b.x1,b.y1,0), c2=proj(b.x1,b.y0,0), c3=proj(b.x0,b.y0,0);
  if(document.getElementById('l_ground').checked&&img.complete){
    const ax=(c1[0]-c0[0])/img.width,ay=(c1[1]-c0[1])/img.width,bx=(c3[0]-c0[0])/img.height,by=(c3[1]-c0[1])/img.height;
    ctx.save();ctx.transform(ax,ay,bx,by,c0[0],c0[1]);ctx.drawImage(img,0,0);ctx.restore();
  }
  poly([c0,c1,c2,c3],null,'#b7c9ba',1);
  if(document.getElementById('l_water').checked)d.water.forEach(wp=>poly(wp.map(p=>proj(p[0],p[1],0.05)),'rgba(0,180,230,.72)','#007aa8',1));
  const items=[];
  if(document.getElementById('l_building').checked)d.buildings.forEach(p=>items.push({y:p.reduce((s,q)=>s+q[1],0)/p.length,t:'b',p}));
  if(document.getElementById('l_trees').checked)d.trees.forEach(t=>items.push({y:t[1],t:'t',p:t}));
  items.sort((a,b)=>a.y-b.y);
  for(const it of items){
    if(it.t==='b'){const P=it.p;poly(P.map(q=>proj(q[0],q[1],3)),'rgba(235,238,235,.92)','#6b776d',1);
      for(let i=0;i<P.length;i++){const a=P[i],b=P[(i+1)%P.length];poly([proj(a[0],a[1],0),proj(b[0],b[1],0),proj(b[0],b[1],3),proj(a[0],a[1],3)],'rgba(210,216,210,.85)','#8b968d',.6);}}
    else{const [x,y,r]=it.p;const rad=Math.max(3,r*scale*1.6);const pt=proj(x,y,4),base=proj(x,y,0);
      ctx.strokeStyle='rgba(0,110,55,.55)';ctx.lineWidth=1.2;ctx.beginPath();ctx.moveTo(base[0],base[1]);ctx.lineTo(pt[0],pt[1]);ctx.stroke();
      ctx.beginPath();ctx.arc(pt[0],pt[1],rad,0,Math.PI*2);ctx.fillStyle='rgba(0,155,78,.55)';ctx.fill();ctx.strokeStyle='#007a3d';ctx.stroke();}
  }
  if(document.getElementById('l_vp').checked)d.viewpoints.forEach((v,i)=>{
    const p=proj(v.x_m,v.y_m,0.3), rad=v.yaw*Math.PI/180;
    const dx=Math.sin(rad),dy=Math.cos(rad);
    ctx.beginPath();ctx.moveTo(p[0],p[1]);ctx.lineTo(p[0]+dx*26,p[1]-dy*26);ctx.strokeStyle='#e03a2f';ctx.lineWidth=2;ctx.stroke();
    ctx.beginPath();ctx.arc(p[0],p[1],i===active?11:8,0,Math.PI*2);ctx.fillStyle=i===active?'#e03a2f':'#fff';ctx.fill();ctx.strokeStyle='#e03a2f';ctx.lineWidth=2;ctx.stroke();
    ctx.fillStyle=i===active?'#fff':'#e03a2f';ctx.font='bold 10px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(String(i+1),p[0],p[1]);
  });
}
function setZone(z){
  zone=z;active=-1;ang=-0.62;pitch=0.52;scale=1.0;
  document.getElementById('tabs').querySelectorAll('button').forEach(b=>b.classList.toggle('active',b.dataset.z===z));
  document.getElementById('title').textContent=z+'区白模轴测预览（拖拽旋转 / 滚轮缩放）';
  document.getElementById('vptitle').textContent=z+'区点位规划清单（'+D[z].viewpoints.length+' 个机位）';
  document.getElementById('tc').textContent=D[z].trees.length;
  document.getElementById('hint').textContent='乔木 '+D[z].trees.length+' · 水体 '+D[z].water.length+' · 构筑物 '+D[z].buildings.length;
  img.src='data:image/jpeg;base64,'+D[z].img;
  const list=document.getElementById('vplist');list.innerHTML='';
  D[z].viewpoints.forEach((v,i)=>{const e=document.createElement('div');e.className='vp';e.innerHTML='<b>'+v.id+' '+v.name+'</b><div>模型坐标：('+v.x_m+', '+v.y_m+') m · 朝向 '+v.yaw+'°</div><div>拍摄对象：'+v.subject+'</div><div>周边乔木 '+v.nearby_trees+' 株 · 距水体 '+v.water_dist_pt+' pt · 1.6m 人视</div>';e.onclick=()=>{active=i;list.querySelectorAll('.vp').forEach(x=>x.classList.remove('active'));e.classList.add('active');draw();};list.appendChild(e);});
  draw();
}
const tabs=document.getElementById('tabs');
ZONES.forEach(z=>{const b=document.createElement('button');b.textContent=z+'区';b.dataset.z=z;b.onclick=()=>setZone(z);tabs.appendChild(b);});
cv.addEventListener('pointerdown',e=>{drag=true;lx=e.clientX;ly=e.clientY;cv.setPointerCapture(e.pointerId);});
cv.addEventListener('pointermove',e=>{if(!drag)return;ang+=(e.clientX-lx)*0.008;pitch=Math.max(0.18,Math.min(1.35,pitch+(e.clientY-ly)*0.006));lx=e.clientX;ly=e.clientY;draw();});
cv.addEventListener('pointerup',()=>drag=false);
cv.addEventListener('wheel',e=>{e.preventDefault();scale=Math.max(0.4,Math.min(3.0,scale*(e.deltaY>0?0.9:1.1)));draw();},{passive:false});
document.getElementById('reset').onclick=()=>{ang=-0.62;pitch=0.52;scale=1.0;draw();};
['l_ground','l_water','l_building','l_trees','l_vp'].forEach(id=>document.getElementById(id).onchange=draw);
img.onload=draw;window.addEventListener('resize',resize);resize();setZone('A');
</script></body></html>""".replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
html_path = os.path.join(OUT, "<项目名>_大区白模与点位规划_%s.html" % STAMP)
with open(html_path, "w", encoding="utf-8") as f:
    f.write(html)
print("HTML saved", html_path, round(os.path.getsize(html_path) / 1024 / 1024, 2), "MB", flush=True)

# summary stats
stats = {z: dict(trees=len(zdata[z]["trees"]), buildings=len(zdata[z]["buildings"]),
                 water=len(zdata[z]["water"]), viewpoints=len(zdata[z]["viewpoints"])) for z in ZONES}
with open(os.path.join(OUT, "white_model_stats.json"), "w", encoding="utf-8") as f:
    json.dump(stats, f, ensure_ascii=False, indent=2)
print("STATS", json.dumps(stats), flush=True)

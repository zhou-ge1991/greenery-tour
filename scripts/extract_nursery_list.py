# -*- coding: utf-8 -*-
"""Extract verifiable nursery list (species, count, H/W/D specs) from PL-大区.dxf."""
import csv, json, re, collections
import ezdxf

BASE = "./workspace"
OUT = BASE + "/output/white_model_v2"
DXF = BASE + "/output/plant_dwg/out/pl.dxf"

d = ezdxf.readfile(DXF)
m = d.modelspace()

def attrs(e):
    return {a.dxf.tag: a.dxf.text.strip() for a in e.attribs}

def nums(s):
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s or "")]

tree_species = collections.defaultdict(list)
ball_species = collections.defaultdict(list)
tree_pts, ball_pts = [], []
for e in m:
    if e.dxftype() != "INSERT" or e.dxf.layer not in ("乔木", "球类"):
        continue
    a = attrs(e)
    rec = dict(x=round(e.dxf.insert.x / 1000.0, 3), y=round(e.dxf.insert.y / 1000.0, 3),
               species=a.get("品种", ""), H=a.get("H", ""), W=a.get("W", ""),
               D=a.get("D", ""), note=a.get("备注", ""), block=e.dxf.name)
    if e.dxf.layer == "乔木":
        tree_pts.append(rec)
        tree_species[rec["species"]].append(rec)
    else:
        ball_pts.append(rec)
        ball_species[rec["species"]].append(rec)

shrub = collections.defaultdict(lambda: [0, 0.0])
for e in m:
    if e.dxftype() == "MTEXT" and e.dxf.layer == "00-灌木线标注":
        t = e.plain_text().strip()
        mt = re.match(r"^(.+?)\s+(\d+(?:\.\d+)?)$", t)
        if mt:
            k = mt.group(1).strip()
            shrub[k][0] += 1
            shrub[k][1] += float(mt.group(2))

def spec_range(recs, key):
    vals = []
    for r in recs:
        ns = nums(r.get(key, ""))
        if ns:
            vals.append(sum(ns) / len(ns))
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    return ("%g" % lo) if abs(lo - hi) < 0.01 else ("%g-%g" % (lo, hi))

csv_path = OUT + "/<项目名>_苗木清单核对表_v1_20261229.csv"
with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["类别", "品种", "株数/标注次数", "高度H区间(cm)", "冠幅W区间(cm)", "胸径D区间(cm)", "标注数值合计", "口径说明"])
    for sp, recs in sorted(tree_species.items(), key=lambda t: (-len(t[1]), t[0])):
        w.writerow(["乔木", sp, len(recs), spec_range(recs, "H"), spec_range(recs, "W"), spec_range(recs, "D"), "",
                    "DWG 乔木块属性逐株统计，H/W/D 单位按图纸为 cm"])
    for sp, recs in sorted(ball_species.items(), key=lambda t: (-len(t[1]), t[0])):
        w.writerow(["球类", sp, len(recs), spec_range(recs, "H"), spec_range(recs, "W"), "", "",
                    "DWG 球类块属性逐株统计，H/W 单位按图纸为 cm"])
    for sp, (cnt, tot) in sorted(shrub.items(), key=lambda t: (-t[1][0], t[0])):
        w.writerow(["灌木/地被", sp, cnt, "", "", "", round(tot, 2),
                    "DWG 灌木线引线标注；数值合计单位图纸未统一注明（可能为面积或密度）"])

json.dump(dict(trees=tree_pts, balls=ball_pts,
               tree_species={k: len(v) for k, v in tree_species.items()},
               ball_species={k: len(v) for k, v in ball_species.items()},
               shrub_labels={k: [v[0], round(v[1], 2)] for k, v in shrub.items()}),
          open(OUT + "/nursery_points.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("TREES", len(tree_pts), "species", len(tree_species), "BALLS", len(ball_pts), "species", len(ball_species),
      "SHRUBS", len(shrub), "CSV", csv_path)

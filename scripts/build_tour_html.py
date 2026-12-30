# -*- coding: utf-8 -*-
"""Build a single-file offline 3D tour HTML from equirectangular mock-up panoramas.
WebGL sphere viewer core adapted from digital-tour/scripts/make_pano_viewer.py (MIT-style skill asset).
"""
import base64, io, json, math, os, sys
from PIL import Image, ImageDraw

BASE = "./workspace"
PROJECT, STAMP = "XX", "v1"
for _a in sys.argv[1:]:
    if _a.startswith("--base="):
        BASE = _a.split("=", 1)[1]
    elif _a.startswith("--project="):
        PROJECT = _a.split("=", 1)[1]
    elif _a.startswith("--stamp="):
        STAMP = _a.split("=", 1)[1]
OUT = BASE + "/output/tour_v1"
PREV = BASE + "/output/drawing_preview"
DATA = json.load(open(BASE + "/output/white_model_v2/white_model_data.json", encoding="utf-8"))
META = json.load(open(OUT + "/panos_meta.json", encoding="utf-8"))
META.sort(key=lambda m: (m["zone"], m["id"]))
RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS

def jpeg_data(path, max_w=None, quality=86):
    im = Image.open(path).convert("RGB")
    if max_w and im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), RESAMPLE)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

def compass(deg):
    d = deg % 360
    for name, rng in [("北", (337.5, 22.5)), ("东北", (22.5, 67.5)), ("东", (67.5, 112.5)),
                      ("东南", (112.5, 157.5)), ("南", (157.5, 202.5)), ("西南", (202.5, 247.5)),
                      ("西", (247.5, 292.5)), ("西北", (292.5, 337.5))]:
        if rng[0] > rng[1]:
            if d >= rng[0] or d < rng[1]: return name
        elif rng[0] <= d < rng[1]: return name
    return "北"

def overview_data(zone, pts):
    im = Image.open(PREV + "/LP-1-101" + zone + ".png").convert("RGB")
    w, h = im.size
    im.thumbnail((560, 800), RESAMPLE)
    sx, sy = im.width / w, im.height / h
    dr = ImageDraw.Draw(im)
    d = DATA[zone]
    OX, OY, PT = 150.0, 100.0, 300.0 / 72.0 * 25.4 / 1000.0
    for i, m in enumerate(pts):
        xp = (m["x_m"] / PT + OX) * sx
        yp = (OY - m["y_m"] / PT) * sy
        dr.ellipse((xp - 7, yp - 7, xp + 7, yp + 7), fill=(0, 155, 78), outline=(255, 255, 255), width=2)
        dr.text((xp + 9, yp - 8), m["id"].split("-")[-1], fill=(180, 20, 20))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

scenes = []
for i, m in enumerate(META):
    img = jpeg_data(os.path.join(OUT, "panos", m["file"]))
    scenes.append({
        "idx": i, "zone": m["zone"], "id": m["id"], "name": m["name"],
        "subject": m["subject"], "x_m": m["x_m"], "y_m": m["y_m"],
        "cam_yaw": m["yaw"], "compass": compass(m["yaw"]), "img": img,
    })

# hotspots: 2 nearest viewpoints in the same zone + 1 gateway to the next zone
H_SCALE = -1.0  # horizontal direction calibrated against A-P01 pool bearing
hotspots = []
for s in scenes:
    same = [q for q in scenes if q["zone"] == s["zone"] and q["idx"] != s["idx"]]
    def info(q):
        bearing = math.degrees(math.atan2(q["x_m"] - s["x_m"], -(q["y_m"] - s["y_m"])))
        rel = (bearing - s["cam_yaw"] + 180) % 360 - 180
        dist = math.hypot(q["x_m"] - s["x_m"], q["y_m"] - s["y_m"])
        return (dist, rel * H_SCALE)
    scored = [(info(q), q) for q in same]
    # 1) nearest target within the default 75-degree view cone
    front = [(d, y, q) for (d, y), q in scored if abs(y) <= 32]
    front.sort(key=lambda t: abs(t[1]))
    # 2) nearest overall target
    near = sorted(scored, key=lambda t: t[0][0])
    picks = []
    if front:
        picks.append(front[0][2])
    for (d, y), q in near:
        if q["idx"] not in [p["idx"] for p in picks]:
            picks.append(q)
        if len(picks) >= 2:
            break
    for q in picks:
        dist, rel = info(q)
        # back_yaw: bearing seen FROM the target viewpoint back toward this scene,
        # expressed in the same yaw convention as hotspots (cam_yaw + H_SCALE mirror).
        bearing_back = math.degrees(math.atan2(s["x_m"] - q["x_m"], -(s["y_m"] - q["y_m"])))
        rel_back = (bearing_back - q["cam_yaw"] + 180) % 360 - 180
        hotspots.append({"scene": s["idx"], "yaw": round(rel, 1), "pitch": -8,
                         "label": "前往 " + q["id"].split("-")[-1] + " " + q["name"],
                         "target": q["idx"], "back_yaw": round(rel_back * H_SCALE, 1)})
    others = [q for q in scenes if q["zone"] != s["zone"]]
    others.sort(key=lambda q: (q["zone"], q["id"]))
    gate = [q for q in others if q["id"].endswith("P01")]
    if gate:
        q = gate[0]
        hotspots.append({"scene": s["idx"], "yaw": 155 * H_SCALE, "pitch": -4,
                         "label": "切换到 " + q["zone"] + " 区", "target": q["idx"]})

overviews = {}
for z in "ABCDE":
    zpts = [m for m in META if m["zone"] == z]
    if zpts:
        overviews[z] = overview_data(z, zpts)

for h in hotspots:
    sc = scenes[h["scene"]]
    if "start_yaw" not in sc and h["target"] < 1000:
        sc["start_yaw"] = h["yaw"]

zones = {z: [s["idx"] for s in scenes if s["zone"] == z] for z in "ABCDE"}
payload = {
    "title": PROJECT + "项目绿化定妆照",
    "zones": zones, "scenes": scenes, "hotspots": hotspots, "overviews": overviews,
    "fov": 75, "autorotate": 0,
}

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>__TITLE__</title>
<style>
:root{--brand:#009B4E;--brand-d:#007A3D;--panel:rgba(16,24,20,.90);--line:rgba(255,255,255,.14)}
*{box-sizing:border-box}
html,body{margin:0;height:100%;overflow:hidden;background:#0d1310;font-family:"Microsoft YaHei",system-ui,sans-serif;color:#eef5f0}
#stage{position:fixed;left:304px;right:0;top:0;bottom:0}
#gl{width:100%;height:100%;display:block;cursor:grab;touch-action:none}
#gl.dragging{cursor:grabbing}
#top{position:fixed;left:304px;right:0;top:0;height:52px;display:flex;align-items:center;gap:12px;
  padding:0 18px;background:linear-gradient(180deg,rgba(8,14,11,.88),rgba(8,14,11,.25));z-index:8}
#top h1{font-size:16px;margin:0;font-weight:600;letter-spacing:.3px}
#tag{font-size:11px;padding:3px 9px;border-radius:12px;background:rgba(0,155,78,.28);border:1px solid rgba(0,155,78,.7);color:#9ff0c4;white-space:nowrap}
.spacer{flex:1}
.btn{font-size:12px;color:#fff;background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.28);
  border-radius:6px;padding:6px 11px;cursor:pointer;white-space:nowrap}
.btn:hover{background:rgba(255,255,255,.20)}
.btn.up{background:rgba(0,155,78,.85);border-color:#3dd68c}
#side{position:fixed;left:0;top:0;bottom:0;width:304px;background:var(--panel);border-right:1px solid var(--line);
  display:flex;flex-direction:column;z-index:10;backdrop-filter:blur(8px)}
#brand{padding:14px 16px 10px;border-bottom:1px solid var(--line)}
#brand .sub{font-size:11px;color:#9bb3a3;margin-top:4px}
#ztabs{display:flex;gap:5px;padding:10px 12px;border-bottom:1px solid var(--line)}
.ztab{flex:1;text-align:center;padding:7px 0;border-radius:6px;font-size:13px;font-weight:600;cursor:pointer;
  border:1px solid var(--line);color:#c8d8ce;background:rgba(255,255,255,.04)}
.ztab.on{background:var(--brand);border-color:#44d894;color:#fff}
#vplist{flex:1;overflow-y:auto;padding:8px 10px}
.vp{padding:8px 10px;margin-bottom:5px;border-radius:6px;border:1px solid transparent;cursor:pointer;
  background:rgba(255,255,255,.04)}
.vp:hover{background:rgba(255,255,255,.10)}
.vp.on{background:rgba(0,155,78,.25);border-color:rgba(68,216,148,.6)}
.vp .t{font-size:13px;font-weight:600;color:#f2f8f4}
.vp .s{font-size:11px;color:#9bb3a3;margin-top:3px;line-height:1.35}
#info{padding:10px 14px;border-top:1px solid var(--line);font-size:11px;color:#a9beb1;line-height:1.5;max-height:150px;overflow:auto}
#info b{color:#e8f4ec;font-weight:600}
#ovwrap{padding:8px 12px 12px;border-top:1px solid var(--line);text-align:center}
#ovwrap .cap{font-size:11px;color:#9bb3a3;margin-bottom:5px;text-align:left}
#ov{width:100%;max-height:190px;object-fit:contain;border-radius:6px;border:1px solid var(--line);cursor:zoom-in;background:#fff}
#hint{position:fixed;left:320px;bottom:14px;transform:none;color:#fff;opacity:.82;font-size:12px;
  background:rgba(0,0,0,.5);padding:6px 13px;border-radius:18px;pointer-events:none;z-index:7;white-space:nowrap}
#toast{position:fixed;left:50%;bottom:60px;transform:translateX(-50%);color:#fff;background:rgba(0,0,0,.82);
  padding:8px 15px;border-radius:8px;font-size:12px;z-index:20;display:none;max-width:70vw;text-align:center}
#fade{position:fixed;left:304px;right:0;top:0;bottom:0;background:#000;opacity:0;pointer-events:none;transition:opacity .24s ease-in-out;z-index:6}
.hotspot{position:fixed;transform:translate(-50%,-50%);z-index:5;text-align:center;cursor:pointer;user-select:none}
.hotspot .dot{display:block;width:20px;height:20px;margin:0 auto;border-radius:50%;
  background:rgba(0,155,78,.7);border:2px solid #fff;box-shadow:0 0 10px rgba(0,0,0,.7);animation:pulse 1.8s infinite}
.gate .dot{background:rgba(64,160,255,.75)}
.hotspot .lbl{display:inline-block;margin-top:3px;color:#fff;font-size:11px;background:rgba(0,0,0,.62);
  padding:2px 7px;border-radius:9px;white-space:nowrap}
@keyframes pulse{0%,100%{transform:scale(1)}50%{transform:scale(1.22)}}
#modal{position:fixed;inset:0;background:rgba(0,0,0,.86);z-index:30;display:none;align-items:center;justify-content:center}
#modal img{max-width:92vw;max-height:92vh;object-fit:contain;border-radius:8px}
#modal .close{position:fixed;top:18px;right:24px;font-size:26px;cursor:pointer;color:#fff}
@media(max-width:820px){
  #side{width:100%;height:44vh;top:auto;bottom:0;border-right:none;border-top:1px solid var(--line)}
  #brand,#ovwrap{display:none}
  #stage,#top,#fade{left:0;bottom:44vh}
  #top{height:46px;padding:0 10px;gap:6px}
  #top h1{font-size:13px;max-width:42vw;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#tag{display:none}
  .btn{font-size:11px;padding:5px 7px}
  #uploadBtn{font-size:0}#uploadBtn::after{content:"载入实景";font-size:11px;display:inline-block}
  #resetBtn{display:none}
  #hint{left:12px;bottom:calc(44vh + 10px);font-size:11px}
  #info{max-height:74px}
}
</style>
</head>
<body>
<div id="stage"><canvas id="gl"></canvas></div>
<div id="fade"></div>
<div id="top">
  <h1>__PTITLE__</h1>
  <span id="tag">模拟效果图 · 非实景</span>
  <div class="spacer"></div>
  <button class="btn up" id="uploadBtn">载入实景全景试看</button>
  <button class="btn" id="resetBtn">恢复模拟图</button>
  <input type="file" id="file" accept="image/*" style="display:none">
</div>
<aside id="side">
  <div id="brand"><b>分区与机位选择</b><div class="sub">按区域切换 · 点选机位看细节 · 拖拽环视</div></div>
  <div id="ztabs"></div>
  <div id="vplist"></div>
  <div id="info"></div>
  <div id="ovwrap"><div class="cap">当前分区机位分布（点击放大）</div><img id="ov" alt="分区机位分布"></div>
</aside>
<div id="hint">拖动 360° 环视 · 滚轮缩放 · 双击复位 · 点击热点跳转机位</div>
<div id="toast"></div>
<div id="modal"><span class="close">×</span><img id="modalImg" alt="总览"></div>
<script>
"use strict";
var DATA = __DATA__;
var D2R = Math.PI / 180;
var canvas = document.getElementById("gl");
var gl = canvas.getContext("webgl", { antialias: true });
if (!gl) { document.body.innerHTML = "<p style='color:#fff;padding:2em'>当前浏览器不支持 WebGL,请使用 Chrome 或 Edge。</p>"; throw new Error("no webgl"); }
var VS = "attribute vec3 aPos;attribute vec2 aUV;uniform mat4 uP;uniform mat4 uV;" +
  "varying vec2 vUV;void main(){vUV=aUV;gl_Position=uP*uV*vec4(aPos,1.0);}";
var FS = "precision mediump float;varying vec2 vUV;uniform sampler2D uTex;" +
  "void main(){gl_FragColor=texture2D(uTex,vUV);}";
function shader(t,s){var x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);
  if(!gl.getShaderParameter(x,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(x));return x;}
var prog=gl.createProgram();gl.attachShader(prog,shader(gl.VERTEX_SHADER,VS));
gl.attachShader(prog,shader(gl.FRAGMENT_SHADER,FS));gl.linkProgram(prog);gl.useProgram(prog);
var locPos=gl.getAttribLocation(prog,"aPos"),locUV=gl.getAttribLocation(prog,"aUV"),
  locP=gl.getUniformLocation(prog,"uP"),locV=gl.getUniformLocation(prog,"uV"),locTex=gl.getUniformLocation(prog,"uTex");
var LAT=48,LON=72,verts=[],idx=[];
for(var j=0;j<=LAT;j++){var v=j/LAT;for(var i=0;i<=LON;i++){var u=i/LON;
  var lon=(u-0.5)*2*Math.PI,lat=(0.5-v)*Math.PI,cl=Math.cos(lat);
  verts.push(Math.sin(lon)*cl,Math.sin(lat),-Math.cos(lon)*cl,u,v);}}
for(j=0;j<LAT;j++)for(i=0;i<LON;i++){var a=j*(LON+1)+i,b=a+LON+1;idx.push(a,b,a+1,b,b+1,a+1);}
var vbo=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,vbo);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(verts),gl.STATIC_DRAW);
var ibo=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ibo);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(idx),gl.STATIC_DRAW);
gl.enableVertexAttribArray(locPos);gl.vertexAttribPointer(locPos,3,gl.FLOAT,false,20,0);
gl.enableVertexAttribArray(locUV);gl.vertexAttribPointer(locUV,2,gl.FLOAT,false,20,12);
gl.disable(gl.CULL_FACE);gl.clearColor(0,0,0,1);
function mat4mul(a,b){var o=new Float32Array(16);for(var c=0;c<4;c++)for(var r=0;r<4;r++)
  o[c*4+r]=a[r]*b[c*4]+a[4+r]*b[c*4+1]+a[8+r]*b[c*4+2]+a[12+r]*b[c*4+3];return o;}
function perspective(f,a,n,fa){var t=1/Math.tan(f*D2R/2);return new Float32Array([t/a,0,0,0,0,t,0,0,0,0,(fa+n)/(n-fa),-1,0,0,2*fa*n/(n-fa),0]);}
function viewMat(yd,pd){var y=yd*D2R,p=pd*D2R,cy=Math.cos(y),sy=Math.sin(y),cp=Math.cos(p),sp=Math.sin(p);
  return mat4mul(new Float32Array([1,0,0,0,0,cp,sp,0,0,-sp,cp,0,0,0,0,1]),
                 new Float32Array([cy,0,-sy,0,0,1,0,0,sy,0,cy,0,0,0,0,1]));}
var textures=[],ready=0,cur=DATA.zones.A[0],zone="A";
function makeTexture(src){var tex=gl.createTexture(),img=new Image();
  img.onload=function(){gl.bindTexture(gl.TEXTURE_2D,tex);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);ready++;};
  img.src=src;return tex;}
DATA.scenes.forEach(function(s){textures.push(makeTexture(s.img));});
var yaw=DATA.scenes[cur].start_yaw||0,pitch=0,fov=DATA.fov||75,dragging=false,lastX=0,lastY=0,pinchD=0,lastInteract=0;
var hotLayer=[],toast=document.getElementById("toast"),toastTimer=0;
function showToast(m){toast.textContent=m;toast.style.display="block";clearTimeout(toastTimer);
  toastTimer=setTimeout(function(){toast.style.display="none";},2800);}
function buildHotspots(){hotLayer.forEach(function(o){o.el.remove();});hotLayer=[];
  DATA.hotspots.forEach(function(h){if(h.scene!==cur)return;
    var el=document.createElement("div");el.className="hotspot"+(h.target>=1000?" gate":"");
    el.innerHTML="<span class='dot'></span><span class='lbl'>"+h.label+"</span>";
    el.addEventListener("click",function(e){e.stopPropagation();if(h.target>=0)switchScene(h.target,false,h.back_yaw);});
    document.body.appendChild(el);hotLayer.push({el:el,h:h});});}
var fade=document.getElementById("fade");
function switchScene(i,instant,fromYaw){if(i<0||i>=DATA.scenes.length||i===cur)return;
  var apply=function(){cur=i;zone=DATA.scenes[i].zone;
    yaw=(typeof fromYaw==="number")?fromYaw:(DATA.scenes[i].start_yaw||0);
    pitch=0;fov=DATA.fov||75;
    renderUI();buildHotspots();fade.style.opacity="0";};
  if(instant){apply();return;}
  fade.style.opacity="1";setTimeout(apply,250);}
function renderUI(){
  Array.prototype.forEach.call(document.querySelectorAll(".ztab"),function(b){
    b.classList.toggle("on",b.dataset.z===zone);});
  var list=document.getElementById("vplist");list.innerHTML="";
  DATA.zones[zone].forEach(function(i){var s=DATA.scenes[i];
    var el=document.createElement("div");el.className="vp"+(i===cur?" on":"");
    el.innerHTML="<div class='t'>"+s.id+" · "+s.name+"</div><div class='s'>"+s.subject+"</div>";
    el.addEventListener("click",function(){switchScene(i);});list.appendChild(el);});
  var sc=DATA.scenes[cur];
  document.getElementById("info").innerHTML="<b>当前机位：</b>"+sc.id+" "+sc.name+"<br>"+
    "<b>拍摄对象：</b>"+sc.subject+"<br>"+
    "<b>模型坐标：</b>("+sc.x_m+" m, "+sc.y_m+" m) · 视高 1.70 m · 初始朝向 "+sc.compass+"<br>"+
    "<b>实景替换：</b>现场拍摄 2:1 等距柱状全景后,点右上角按钮可即时试看替换效果。";
  document.getElementById("ov").src=DATA.overviews[zone]||"";
}
var zt=document.getElementById("ztabs");
"ABCDE".split("").forEach(function(z){var b=document.createElement("div");
  b.className="ztab";b.dataset.z=z;b.textContent=z+" 区";
  b.addEventListener("click",function(){var arr=DATA.zones[z];if(arr&&arr.length)switchScene(arr[0]);});
  zt.appendChild(b);});
renderUI();buildHotspots();
document.getElementById("ov").addEventListener("click",function(){
  document.getElementById("modalImg").src=this.src;document.getElementById("modal").style.display="flex";});
document.getElementById("modal").addEventListener("click",function(){this.style.display="none";});
document.getElementById("uploadBtn").addEventListener("click",function(){document.getElementById("file").click();});
document.getElementById("file").addEventListener("change",function(e){
  var f=e.target.files[0];if(!f)return;var r=new FileReader();
  r.onload=function(){var img=new Image();img.onload=function(){
      if(Math.abs(img.width/img.height-2)>0.25)showToast("提示：建议 2:1 全景图,当前比例 "+img.width+":"+img.height);
      var tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
      textures[cur]=tex;showToast("已载入实景试看："+f.name+"（仅本次浏览有效,正式替换请由小八固化到交付文件）");};
    img.src=r.result;};r.readAsDataURL(f);e.target.value="";});
document.getElementById("resetBtn").addEventListener("click",function(){
  textures[cur]=makeTexture(DATA.scenes[cur].img);showToast("已恢复模拟效果图");});
canvas.addEventListener("pointerdown",function(e){dragging=true;lastX=e.clientX;lastY=e.clientY;
  canvas.classList.add("dragging");canvas.setPointerCapture(e.pointerId);lastInteract=performance.now();});
canvas.addEventListener("pointermove",function(e){if(!dragging)return;
  var k=0.11*(fov/75);yaw-=(e.clientX-lastX)*k;pitch+=(e.clientY-lastY)*k;
  lastX=e.clientX;lastY=e.clientY;if(pitch>85)pitch=85;if(pitch<-85)pitch=-85;lastInteract=performance.now();});
canvas.addEventListener("pointerup",function(){dragging=false;canvas.classList.remove("dragging");});
canvas.addEventListener("wheel",function(e){e.preventDefault();fov*=(1+e.deltaY*0.0012);
  if(fov>110)fov=110;if(fov<30)fov=30;lastInteract=performance.now();},{passive:false});
canvas.addEventListener("dblclick",function(){yaw=DATA.scenes[cur].start_yaw||0;pitch=0;fov=DATA.fov||75;});
canvas.addEventListener("touchstart",function(e){if(e.touches.length===2)pinchD=Math.hypot(
  e.touches[0].clientX-e.touches[1].clientX,e.touches[0].clientY-e.touches[1].clientY);},{passive:true});
canvas.addEventListener("touchmove",function(e){if(e.touches.length===2&&pinchD>0){e.preventDefault();
  var d=Math.hypot(e.touches[0].clientX-e.touches[1].clientX,e.touches[0].clientY-e.touches[1].clientY);
  fov*=pinchD/d;if(fov>110)fov=110;if(fov<30)fov=30;pinchD=d;}},{passive:false});
function resize(){var dpr=Math.min(window.devicePixelRatio||1,2);
  canvas.width=canvas.clientWidth*dpr;canvas.height=canvas.clientHeight*dpr;
  gl.viewport(0,0,canvas.width,canvas.height);}
window.addEventListener("resize",resize);resize();
function hotspotDir(y,p){var yw=y*D2R,pp=p*D2R;return [Math.cos(pp)*Math.sin(yw),Math.sin(pp),-Math.cos(pp)*Math.cos(yw)];}
var lastT=performance.now();
function frame(now){var dt=(now-lastT)/1000;lastT=now;
  if(DATA.autorotate>0&&!dragging&&now-lastInteract>2000)yaw+=DATA.autorotate*dt;
  gl.clear(gl.COLOR_BUFFER_BIT);
  if(ready>0){gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,textures[cur]);
    gl.uniform1i(locTex,0);
    gl.uniformMatrix4fv(locP,false,perspective(fov,canvas.width/canvas.height,0.1,100));
    gl.uniformMatrix4fv(locV,false,viewMat(yaw,pitch));
    gl.drawElements(gl.TRIANGLES,idx.length,gl.UNSIGNED_SHORT,0);}
  var M=mat4mul(perspective(fov,canvas.width/canvas.height,0.1,100),viewMat(yaw,pitch));
  var W=canvas.clientWidth,H=canvas.clientHeight;
  hotLayer.forEach(function(o){var d=hotspotDir(o.h.yaw,o.h.pitch);
    var px=d[0]*10,py=d[1]*10,pz=d[2]*10;
    var cx=M[0]*px+M[4]*py+M[8]*pz+M[12],cy=M[1]*px+M[5]*py+M[9]*pz+M[13],cw=M[3]*px+M[7]*py+M[11]*pz+M[15];
    if(cw<0.1){o.el.style.display="none";return;}
    o.el.style.display="block";o.el.style.left=(cx/cw*0.5+0.5)*W+"px";o.el.style.top=(1-(cy/cw*0.5+0.5))*H+"px";});
  requestAnimationFrame(frame);}
requestAnimationFrame(frame);
</script>
</body>
</html>
"""

out_html = OUT + "/" + PROJECT + "项目绿化定妆照_" + STAMP + ".html"
with open(out_html, "w", encoding="utf-8") as f:
    f.write(HTML.replace("__TITLE__", payload["title"]).replace("__PTITLE__", PROJECT + "项目绿化定妆照").replace("__DATA__", json.dumps(payload, ensure_ascii=False)))
print("HTML", out_html, "scenes", len(scenes), "hotspots", len(hotspots),
      "sizeMB", round(os.path.getsize(out_html) / 1048576, 2))

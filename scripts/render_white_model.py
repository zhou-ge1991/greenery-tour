# -*- coding: utf-8 -*-
"""Render whole-site white model OBJ to an axonometric PNG using Blender 3.2 Cycles CPU."""
import bpy, math, os, sys
from mathutils import Vector

OUT = "./workspace/output/white_model_v2"
OBJ = os.path.join(OUT, "<项目名>_大区绿化白模_v2_20261229.obj")
PNG = os.path.join(OUT, "<项目名>_大区白模轴测渲染_v2_20261229.png")

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.obj(filepath=OBJ, axis_forward="Y", axis_up="Z")
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
print("IMPORTED_MESHES", len(objs))

xs, ys, zs = [], [], []
for o in objs:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        xs.append(w.x); ys.append(w.y); zs.append(w.z)
mn = Vector((min(xs), min(ys), min(zs)))
mx = Vector((max(xs), max(ys), max(zs)))
center = (mn + mx) / 2
span = max(mx.x - mn.x, mx.y - mn.y)
print("BOUNDS", tuple(round(v, 2) for v in mn), tuple(round(v, 2) for v in mx))

# White-model materials
for name, col in [("ground", (0.90, 0.92, 0.90, 1)), ("water", (0.25, 0.72, 0.88, 1)),
                  ("building", (0.80, 0.81, 0.80, 1)), ("trees", (0.42, 0.72, 0.50, 1))]:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = col
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = col
        bsdf.inputs["Roughness"].default_value = 0.85

# World ambient
world = bpy.data.worlds.new("WhiteWorld")
bpy.context.scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs["Color"].default_value = (0.95, 0.96, 0.95, 1)
    bg.inputs["Strength"].default_value = 0.8

# Sun
sun_data = bpy.data.lights.new("Sun", type="SUN")
sun_data.energy = 2.2
sun_data.angle = math.radians(6)
sun = bpy.data.objects.new("Sun", sun_data)
bpy.context.scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(42), math.radians(12), math.radians(-35))

# Orthographic axonometric camera
cam_data = bpy.data.cameras.new("Cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = span * 1.15
cam = bpy.data.objects.new("Cam", cam_data)
bpy.context.scene.collection.objects.link(cam)
az, el, dist = math.radians(38), math.radians(52), span * 2.5
cam.location = center + Vector((dist * math.cos(el) * math.cos(az),
                                -dist * math.cos(el) * math.sin(az),
                                dist * math.sin(el)))
direction = center - cam.location
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
bpy.context.scene.camera = cam

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.render.resolution_x = 1400
scene.render.resolution_y = 1000
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = PNG
scene.view_settings.view_transform = "Standard"
bpy.ops.render.render(write_still=True)
print("RENDER_SAVED", PNG, os.path.getsize(PNG))

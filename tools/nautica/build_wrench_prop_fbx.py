import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

"""
Export Nautica's approved 2.06m single-jaw engineering wrench (from nautica_wrench.blend)
as a 1-bone ('COG') FBX aligned precisely to Ratchet's wrench grip coordinate frame:
  - In Unity COG space:
      X = thickness (+/-0.058m)
      Y = jaw width (+/-0.313m, swinging plane!)
      Z = length (pommel at -0.58m, grip at 0.00m, U-jaw tip at +1.48m!)
  - Blender -> Unity FBX export (axis_forward='-Z', axis_up='Y') maps:
      b_x -> -u_x,  b_y -> -u_z,  b_z -> u_y
    Wait: verified in Unity `GraftMeshWithSpec` or directly via Unity `Mesh` importer!
    Even cleaner: export as static OBJ/FBX in exact Unity COG coords (already right-handed,
    so in Unity C# we just read the OBJ/FBX mesh directly with exact axis mapping and
    set 100% weight to bone 0 = COG with Identity bindpose!).
"""

from pathlib import Path
import math
import bpy
from mathutils import Vector

ROOT = Path(r"E:\Agent\TFTF-blender")
IN_BLEND = ROOT / "3rd-party-models" / "Nautica" / "nautica_wrench.blend"
OUT_FBX = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "SP1" / "cha_nautica_wrench.fbx"

# Open nautica_wrench.blend and inspect the wrench object
bpy.ops.wm.open_mainfile(filepath=str(IN_BLEND))

wrench_obj = None
for obj in bpy.data.objects:
    if obj.type == "MESH" and ("wrench" in obj.name.lower() or len(obj.data.vertices) >= 200):
        wrench_obj = obj
        break
assert wrench_obj is not None, f"No wrench mesh found in {IN_BLEND}!"
print(f"[build_wrench_prop_fbx] Found mesh '{wrench_obj.name}' verts={len(wrench_obj.data.vertices)} polys={len(wrench_obj.data.polygons)}")

# Apply any object transforms into mesh vertices first
bpy.ops.object.select_all(action="DESELECT")
wrench_obj.select_set(True)
bpy.context.view_layer.objects.active = wrench_obj
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# Check current bounds in Blender space:
# Current OBJ (from Blender export axis_forward='-Z', axis_up='Y') had:
#   X_obj in [-0.313, +0.313] (jaw width)
#   Y_obj in [0.000, +2.056]  (length, butt=0 -> jaw tip=2.056)
#   Z_obj in [-0.058, +0.058] (thickness)
# In Blender native coords before OBJ export: let's inspect directly!
xs = [v.co.x for v in wrench_obj.data.vertices]
ys = [v.co.y for v in wrench_obj.data.vertices]
zs = [v.co.z for v in wrench_obj.data.vertices]
print(f"  Raw Blender bounds: X=[{min(xs):.4f},{max(xs):.4f}] Y=[{min(ys):.4f},{max(ys):.4f}] Z=[{min(zs):.4f},{max(zs):.4f}]")

# Center grip along the longest axis (Z in Blender, which is 0..2.056m!)
# Verify which axis is longest, which is jaw width, which is thickness:
dx = max(xs) - min(xs)
dy = max(ys) - min(ys)
dz = max(zs) - min(zs)
print(f"  Extents: dx={dx:.4f}, dy={dy:.4f}, dz={dz:.4f}")

# We want Unity COG coordinates:
#   u_x = thickness (+/-0.058)
#   u_y = jaw width (+/-0.313)
#   u_z = length    (-0.58 .. +1.48, grip at 0!)
# Remember Blender FBX export (axis_forward='-Z', axis_up='Y') transforms Blender (bx, by, bz) -> Unity (-bx, bz, -by)
# Wait: verify with Unity's standard FBX importer:
#   In Blender: X_b = right, Y_b = forward, Z_b = up.
#   FBX exporter with axis_forward='-Z', axis_up='Y':
#     fbx_x = bx, fbx_y = bz, fbx_z = -by
#   Unity imports FBX right-handed -> left-handed by flipping X:
#     u_x = -fbx_x = -bx
#     u_y =  fbx_y =  bz
#     u_z =  fbx_z = -by
# Let's check determinant of (u_x, u_y, u_z) = (-bx, bz, -by):
#   [-1, 0, 0; 0, 0, 1; 0, -1, 0] -> det = -1 (expected for RH->LH conversion, Unity flips triangle winding automatically!)
# Therefore, to achieve Unity (u_x = thickness, u_y = jaw_width, u_z = length_from_grip):
#   bx = -u_x
#   by = -u_z
#   bz =  u_y

# Identify raw axes dynamically so it's 100% bulletproof:
# From our build_nautica_wrench.py:
#   X_raw = jaw width (~0.626m)
#   Y_raw = thickness (~0.115m)
#   Z_raw = length    (~2.056m, 0..2.056)
assert dz > 1.5 and dx > 0.4 and dy < 0.25, f"Unexpected raw wrench axes: dx={dx}, dy={dy}, dz={dz}"

GRIP_Z = 0.56  # grip 0.56m from pommel butt (27% up handle -> 0.56m butt below fist, 1.50m shaft+jaw above fist!)
for v in wrench_obj.data.vertices:
    jaw_w = v.co.x       # [-0.313, +0.313]
    thick = v.co.y       # [-0.058, +0.058]
    length = v.co.z - GRIP_Z  # [-0.56, +1.50]

    u_x = thick
    u_y = jaw_w
    u_z = length

    v.co.x = -u_x
    v.co.y = -u_z
    v.co.z = u_y

wrench_obj.data.update()

# Verify transformed Blender bounds
xs2 = [v.co.x for v in wrench_obj.data.vertices]
ys2 = [v.co.y for v in wrench_obj.data.vertices]
zs2 = [v.co.z for v in wrench_obj.data.vertices]
print(f"  Aligned Blender bounds: X=[{min(xs2):.4f},{max(xs2):.4f}] Y=[{min(ys2):.4f},{max(ys2):.4f}] Z=[{min(zs2):.4f},{max(zs2):.4f}]")
print(f"  Expected Unity COG bounds: uX=[{-max(xs2):.4f},{-min(xs2):.4f}] uY=[{min(zs2):.4f},{max(zs2):.4f}] uZ=[{-max(ys2):.4f},{-min(ys2):.4f}]")

# Ensure clean shading & normals
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode="OBJECT")

wrench_obj.name = "cha_nautica_wrench"
wrench_obj.data.name = "cha_nautica_wrench"

OUT_FBX.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action="DESELECT")
wrench_obj.select_set(True)
bpy.context.view_layer.objects.active = wrench_obj

bpy.ops.export_scene.fbx(
    filepath=str(OUT_FBX),
    use_selection=True,
    object_types={"MESH"},
    use_mesh_modifiers=True,
    mesh_smooth_type="FACE",
    use_tspace=True,
    axis_forward="-Z",
    axis_up="Y",
    apply_scale_options="FBX_SCALE_ALL",
)
print(f"[build_wrench_prop_fbx] Exported {OUT_FBX}")

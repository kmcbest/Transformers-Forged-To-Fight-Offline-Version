import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import bpy
from mathutils import Euler, Vector

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
FBX_PATH = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Novastar" / "novastar_chromia_robot.fbx"
TEX_PATH = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Novastar" / "Textures" / "cha_novastar_robot_Diffuse.png"
OUT_DIR = REPO_ROOT / "renders" / "novastar"
OUT_DIR.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(FBX_PATH))

arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
mesh = next(o for o in bpy.data.objects if o.type == "MESH")

# Apply diffuse texture cleanly for clear inspection
mat = bpy.data.materials.new("PreviewMat")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(TEX_PATH))
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.35
nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
mesh.data.materials.clear()
mesh.data.materials.append(mat)

# Lighting & Camera (model faces +Y in Chromia space!)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.eevee.taa_render_samples = 24
scene.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.14, 0.16, 0.20, 1.0)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

for name, loc, energy in [("Key", (5, 8, 10), 400), ("Fill", (-6, 6, 7), 220), ("Back", (0, -8, 8), 320)]:
    ld = bpy.data.lights.new(name, type="AREA")
    ld.energy = energy
    ld.size = 4.0
    lo = bpy.data.objects.new(name, ld)
    lo.location = Vector(loc)
    lo.rotation_euler = (Vector((0, 0, 5.5)) - lo.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(lo)

cd = bpy.data.cameras.new("Cam")
cd.lens = 50
cam = bpy.data.objects.new("Cam", cd)
bpy.context.collection.objects.link(cam)
scene.camera = cam

def shoot(fname, pos, tgt, rx=768, ry=768):
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(OUT_DIR / fname)
    bpy.ops.render.render(write_still=True)

def reset_pose():
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()

# POSE 1: Head turned +35° and nodded down -30° (stress test chin + red collar!)
reset_pose()
arm.pose.bones["Head"].rotation_euler = Euler((math.radians(-30), 0.0, math.radians(35)), "XYZ")
arm.pose.bones["Neck"].rotation_euler = Euler((math.radians(-10), 0.0, math.radians(10)), "XYZ")
bpy.context.view_layer.update()
shoot("pose_test_head.png", (2.2, 3.8, 8.2), (0.0, 0.1, 7.8))

# POSE 2: Arms folded across chest + elbows bent 95° (exact idle stress test from video!)
reset_pose()
# Note: bone local axes in our edit_bone setup: tail = head + (0, +0.18, 0) -> local Y is +world Y, local X is +world X, local Z is -world Z!
# Let's rotate around world X (raise arm forward) & world Z (swing arm inward) using matrix_basis!
def rot_bone_world(bname, rx_deg, ry_deg, rz_deg):
    pb = arm.pose.bones[bname]
    # Convert world euler into bone local space via bone.matrix_local
    b_mat = pb.bone.matrix_local.to_3x3()
    w_rot = Euler((math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)), "XYZ").to_matrix()
    l_rot = b_mat.inverted() @ w_rot @ b_mat
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = l_rot.to_quaternion()

rot_bone_world("RightArm", 45, 0, -35)
rot_bone_world("RightForeArm", 85, 0, -25)
rot_bone_world("LeftArm", 45, 0, 35)
rot_bone_world("LeftForeArm", 85, 0, 25)
bpy.context.view_layer.update()
shoot("pose_test_arms_front.png", (4.5, 7.5, 6.2), (0.0, 0.0, 6.0))
shoot("pose_test_arms_back.png", (-4.8, -7.2, 6.2), (0.0, 0.0, 6.0))

# POSE 3: Extreme Spine Bend + Twist (stress test rigid chest & rigid backpack — zero rubber warping!)
reset_pose()
rot_bone_world("Spine", 12, 14, 18)
rot_bone_world("Spine1", 18, 16, 18)
rot_bone_world("RightArm", 25, 0, -20)
rot_bone_world("RightForeArm", 55, 0, -15)
rot_bone_world("LeftArm", 25, 0, 20)
rot_bone_world("LeftForeArm", 55, 0, 15)
bpy.context.view_layer.update()
shoot("pose_test_spine_bend.png", (-4.5, -7.0, 6.0), (0.0, 0.0, 6.0))
shoot("pose_test_spine_bend_front.png", (1.2, 6.8, 6.0), (0.0, 0.0, 6.0))
print("[✓] Rendered all 5 posed verification shots!")

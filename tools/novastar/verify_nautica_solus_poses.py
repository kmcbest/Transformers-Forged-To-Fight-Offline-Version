import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import bpy
from mathutils import Euler, Vector

ROOT = Path(r"E:\Agent\TFTF-blender")
OUT_DIR = ROOT / "renders" / "rigid_torso_verify"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def verify_bot(label: str, fbx_path: Path, tex_path: Path, faces_pos_y: bool):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(fbx_path))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.data.objects if o.type == "MESH")

    mat = bpy.data.materials.new(f"Mat_{label}")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(tex_path))
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.35
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if len(mesh.data.materials) == 0:
        mesh.data.materials.append(mat)
    else:
        mesh.data.materials[0] = mat

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24
    scene.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("W")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.14, 0.16, 0.20, 1.0)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0

    for lname, loc, energy in [("Key", (5, 8, 10), 400), ("Fill", (-6, -8, 8), 350)]:
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.energy = energy
        ld.size = 4.5
        lo = bpy.data.objects.new(lname, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = (Vector((0, 0, 5.5)) - lo.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(lo)

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 50
    cam = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    def rot_bone_world(bname, rx_deg, ry_deg, rz_deg):
        if bname not in arm.pose.bones:
            return
        pb = arm.pose.bones[bname]
        b_mat = pb.bone.matrix_local.to_3x3()
        w_rot = Euler((math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)), "XYZ").to_matrix()
        l_rot = b_mat.inverted() @ w_rot @ b_mat
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = l_rot.to_quaternion()

    # Extreme Spine Bend + Twist stress test!
    s_fwd = 1.0 if faces_pos_y else -1.0
    rot_bone_world("Spine", 10 * s_fwd, 14, 16)
    rot_bone_world("Spine1", 14 * s_fwd, 16, 16)
    bpy.context.view_layer.update()

    def shoot(fname, pos, tgt):
        scene.render.resolution_x = 768
        scene.render.resolution_y = 768
        cam.location = Vector(pos)
        cam.rotation_euler = (Vector(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(OUT_DIR / fname)
        bpy.ops.render.render(write_still=True)

    fy = 7.2 if faces_pos_y else -7.2
    shoot(f"{label}_bend_front.png", (1.8, fy, 6.2), (0.0, 0.0, 6.0))
    shoot(f"{label}_bend_back.png", (-2.8, -fy, 6.2), (0.0, 0.0, 6.0))
    print(f"[✓] Verified {label} front & back bend renders!")


verify_bot(
    "nautica",
    ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "nautica_chromia_prepared.fbx",
    ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "Textures" / "cha_nautica_chromia_Diffuse.png",
    faces_pos_y=True,
)
verify_bot(
    "solus",
    ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "solus_robot_prepared.fbx",
    ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures_HY" / "cha_solus_rob_Diffuse.png",
    faces_pos_y=False,
)

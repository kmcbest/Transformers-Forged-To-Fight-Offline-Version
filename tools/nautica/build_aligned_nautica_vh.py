import json
import math
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import bpy
import bmesh
from mathutils import Matrix, Vector

VH_GLB = Path(r"c:\Users\Xiangli496\Downloads\Nautica-Vehicle.glb")
BP_JSON = Path(r"E:\Agent\TFTF-blender\tools\nautica\bumblebee_authoritative_bindposes.json")
DIFF_TEX = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\Textures\cha_nautica_vh_Diffuse.png")
OUT_FBX = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\nautica_vehicle_prepared.fbx")
GATE2_VH_PNG = Path(r"E:\Agent\TFTF-blender\renders\nautica\blender_gate2_vehicle.png")
OUT_FBX.parent.mkdir(parents=True, exist_ok=True)
GATE2_VH_PNG.parent.mkdir(parents=True, exist_ok=True)


def main():
    with open(BP_JSON, "r", encoding="utf-8") as f:
        bb_data = json.load(f)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(VH_GLB))

    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    assert len(mesh_objs) == 1
    obj = mesh_objs[0]

    # Weld & recalc normals
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.use_auto_smooth = True
    obj.data.auto_smooth_angle = math.radians(42.0)

    # Rotate 180 deg around Z so nose faces +Y (Unity +Z), scale uniformly to match Bumblebee vehicle length (~8.8m)
    rot_z_180 = Matrix.Rotation(math.pi, 4, "Z")
    raw_len = 0.9784
    scale_factor = 8.60 / raw_len
    M_bake = Matrix.Scale(scale_factor, 4) @ rot_z_180 @ obj.matrix_world
    obj.parent = None
    obj.matrix_world = Matrix.Identity(4)
    obj.data.transform(M_bake)

    # Ground at Z=0.0
    min_z = min(v.co.z for v in obj.data.vertices)
    obj.data.transform(Matrix.Translation((0, 0, -min_z)))
    obj.data.update()

    # Single clean material
    mat = bpy.data.materials.new("M_Nautica_Vh")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = bpy.data.images.load(str(DIFF_TEX))
    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    obj.data.materials.clear()
    obj.data.materials.append(mat)

    obj.name = "cha_nautica_gs_01"
    obj.data.name = "cha_nautica_gs_01"

    # Rig 100% rigidly to COG / BodyBase
    vg = obj.vertex_groups.new(name="COG")
    vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")

    arm_data = bpy.data.armatures.new("Bumblebee_VH_Skeleton")
    arm_obj = bpy.data.objects.new("Bumblebee_VH_Armature", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones.new("COG")
    eb.head = Vector((0, 0, 0))
    eb.tail = Vector((0, 0, 1.0))
    bpy.ops.object.mode_set(mode="OBJECT")

    obj.parent = arm_obj
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.fbx(
        filepath=str(OUT_FBX),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False,
        object_types={"ARMATURE", "MESH"},
        add_leaf_bones=False,
        mesh_smooth_type="FACE",
    )
    print(f"[✓] Exported Vehicle FBX: {OUT_FBX} (verts={len(obj.data.vertices)})")

    # Quick Gate 2 render
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    world = bpy.data.worlds.new("W")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.16, 0.18, 0.22, 1.0)
    for n, e, r in [("K", 3.5, (45, 0, 35)), ("F", 2.0, (55, 0, -40))]:
        ld = bpy.data.lights.new(n, type="SUN")
        ld.energy = e
        lo = bpy.data.objects.new(n, ld)
        scene.collection.objects.link(lo)
        lo.rotation_euler = [math.radians(a) for a in r]
    cd = bpy.data.cameras.new("Cam")
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    co.location = Vector((7.5, 10.5, 4.5))
    co.rotation_euler = (Vector((0, 0, 1.8)) - co.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = co
    scene.render.filepath = str(GATE2_VH_PNG)
    bpy.ops.render.render(write_still=True)
    print(f"[✓] Gate 2 Vehicle render: {GATE2_VH_PNG}")


if __name__ == "__main__":
    main()

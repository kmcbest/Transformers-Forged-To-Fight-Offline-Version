import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import bpy
from mathutils import Vector

WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
FULL_OBJ = WORK_DIR / "nemesis_full_submesh.obj"
MAIN_OBJ = WORK_DIR / "nemesis_main_only.obj"

TEX_MAIN = WORK_DIR / "cha_nemesisprime_gs_voyager2015_main_a.png"
TEX_MAIN_NM = WORK_DIR / "main_NM.png"
TEX_MISC = WORK_DIR / "tform_misc_A.png"
TEX_MISC_NM = WORK_DIR / "tform_misc_NM.png"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_and_normalize(obj_path: Path, name: str, scale_to_height: float = 2.0):
    bpy.ops.wm.obj_import(
        filepath=str(obj_path),
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
    )
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not objs:
        raise RuntimeError(f"No mesh imported from {obj_path}")
    obj = objs[0]
    obj.name = name

    # Apply rotation from OBJ import so Z is up in Blender
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Check bounding box in world space (Blender Z-up)
    bbox = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    xs = [p.x for p in bbox]
    ys = [p.y for p in bbox]
    zs = [p.z for p in bbox]

    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    min_z = min(zs)
    height = max(zs) - min_z

    print(f"[{name}] Raw Blender Z-up bbox: X=[{min(xs):.3f}, {max(xs):.3f}], Y=[{min(ys):.3f}, {max(ys):.3f}], Z=[{min(zs):.3f}, {max(zs):.3f}], H={height:.3f}")

    # Center X, Y and place feet on Z=0
    obj.location = Vector((-cx, -cy, -min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    # Scale cleanly to standard height (2.0m) if requested
    if scale_to_height and height > 0:
        s = scale_to_height / height
        obj.scale = Vector((s, s, s))
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # Inspect final bbox
    bbox2 = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    xs2 = [p.x for p in bbox2]
    ys2 = [p.y for p in bbox2]
    zs2 = [p.z for p in bbox2]
    print(f"[{name}] Normalized bbox: X=[{min(xs2):.3f}, {max(xs2):.3f}], Y=[{min(ys2):.3f}, {max(ys2):.3f}], Z=[{min(zs2):.3f}, {max(zs2):.3f}]")

    # Check which direction (+Y or -Y) is front by checking head/chest vertices
    # In Unity, +Z is forward. With forward_axis='Z', up_axis='Y', Unity +Z maps to Blender -Y (which glTF exports back as +Z forward).
    # Let's check face/chest average Y vs back average Y.
    head_ys = [v.co.y for v in obj.data.vertices if v.co.z > (max(zs2) * 0.85)]
    print(f"[{name}] Head Y range: [{min(head_ys):.3f}, {max(head_ys):.3f}]")
    return obj


def make_clay_material(name: str, base_color=(0.76, 0.77, 0.79, 1.0), nm_path: Path = None):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Roughness"].default_value = 0.80
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.25

    # Subtle Ambient Occlusion for crisp hard-surface crevices without harsh dark bands
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.14
    ao.inputs["Color"].default_value = base_color

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 0.38
    mix.inputs[6].default_value = base_color
    nt.links.new(ao.outputs["AO"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    if nm_path and nm_path.exists():
        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        img_nm = bpy.data.images.load(str(nm_path))
        img_nm.colorspace_settings.name = 'Non-Color'
        tex_nm.image = img_nm

        nm_node = nt.nodes.new("ShaderNodeNormalMap")
        nm_node.inputs["Strength"].default_value = 0.65
        nt.links.new(tex_nm.outputs["Color"], nm_node.inputs["Color"])
        nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_clean_white_export_material(name: str):
    """Simple glTF-safe white PBR material with zero custom nodes."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.85, 0.85, 0.85, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.5
        bsdf.inputs["Metallic"].default_value = 0.0
    return mat


def make_textured_material(name: str, diff_path: Path, nm_path: Path = None):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Metallic"].default_value = 0.25

    if diff_path and diff_path.exists():
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(diff_path))
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if nm_path and nm_path.exists():
        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        img_nm = bpy.data.images.load(str(nm_path))
        img_nm.colorspace_settings.name = 'Non-Color'
        tex_nm.image = img_nm

        nm_node = nt.nodes.new("ShaderNodeNormalMap")
        nm_node.inputs["Strength"].default_value = 0.8
        nt.links.new(tex_nm.outputs["Color"], nm_node.inputs["Color"])
        nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def setup_render_studio():
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.use_gtao = True
    scene.eevee.gtao_distance = 0.25
    scene.eevee.gtao_factor = 1.2
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False

    # Neutral light-grey studio background (ideal for AI image-to-image / ControlNet)
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.86, 0.87, 0.89, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    # View transform Standard to avoid muddy AgX/Filmic desaturation on reference sheets
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'

    # Clean 4-way soft directional lighting so all 4 ortho views are evenly lit without blown-out highlights
    lights = [
        ("Key_Front", (42, 0, -25), 1.45, (1.0, 0.99, 0.97)),
        ("Fill_Back", (42, 0, 155), 1.35, (0.97, 0.98, 1.0)),
        ("Fill_Left", (35, 0, 75), 0.95, (0.96, 0.98, 1.0)),
        ("Fill_Right", (35, 0, -105), 0.95, (1.0, 0.98, 0.96)),
    ]
    for lname, rot_deg, energy, col in lights:
        ldata = bpy.data.lights.new(name=lname, type='SUN')
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(25)
        lobj = bpy.data.objects.new(name=lname, object_data=ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lobj)

    # Create Ortho Camera
    cdata = bpy.data.cameras.new("OrthoCam")
    cdata.type = 'ORTHO'
    cdata.ortho_scale = 2.35  # 2.0m tall character + clean margin
    cdata.clip_start = 0.1
    cdata.clip_end = 50.0
    cobj = bpy.data.objects.new("OrthoCam", cdata)
    scene.collection.objects.link(cobj)
    scene.camera = cobj
    return cobj


def render_4_views(cam_obj, prefix: str, target_z: float = 1.0):
    """Render Front (-Y), Right (+X), Back (+Y), Left (-X) orthographic views."""
    # Note: Let's verify which side is Front in Blender!
    # With obj_import(forward_axis='Z', up_axis='Y'), Unity +Z becomes Blender -Y.
    # So camera at (0, -6, target_z) looking towards +Y sees the FRONT of the robot.
    dist = 6.0
    views = [
        ("front", (0.0, -dist, target_z), (90.0, 0.0, 0.0)),
        ("left",  (-dist, 0.0, target_z), (90.0, 0.0, -90.0)),
        ("right", (dist, 0.0, target_z),  (90.0, 0.0, 90.0)),
        ("back",  (0.0, dist, target_z),  (90.0, 0.0, 180.0)),
    ]
    out_paths = {}
    for vname, loc, rot_deg in views:
        cam_obj.location = Vector(loc)
        cam_obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        out_path = WORK_DIR / f"{prefix}_{vname}.png"
        bpy.context.scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        out_paths[vname] = out_path
        print(f"[OK] Rendered {out_path.name}")
    return out_paths


def assign_materials_by_slot(obj, mat_main, mat_misc):
    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat_main)
        return
    for i, slot in enumerate(obj.material_slots):
        sname = slot.material.name if slot.material else ""
        if "misc" in sname.lower() or i == 1:
            slot.material = mat_misc
        else:
            slot.material = mat_main


def export_glb(obj, out_path: Path):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format='GLB',
        use_selection=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_yup=True,
    )
    print(f"[OK] Exported GLB: {out_path.name} ({out_path.stat().st_size} bytes)")


def export_obj(obj, out_path: Path):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.obj_export(
        filepath=str(out_path),
        export_selected_objects=True,
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
        export_uv=True,
        export_normals=True,
        export_materials=True,
    )
    print(f"[OK] Exported OBJ: {out_path.name} ({out_path.stat().st_size} bytes)")


def main():
    # --- Part 1: Full Model (SubMesh 0 + SubMesh 1) ---
    clear_scene()
    full_obj = import_and_normalize(FULL_OBJ, "Toxitron_Base_Full", scale_to_height=2.0)

    # 1A. Export clean white GLB & OBJ for Tencent Hunyuan 3D
    mat_white_main = make_clean_white_export_material("mat_main")
    mat_white_misc = make_clean_white_export_material("mat_tform_misc")
    assign_materials_by_slot(full_obj, mat_white_main, mat_white_misc)
    export_glb(full_obj, WORK_DIR / "toxitron_base_white_full.glb")
    export_obj(full_obj, WORK_DIR / "toxitron_base_white_full.obj")

    # 1B. Render 4-view Clay (with normal map + AO seams) for AI Contour-Locked Repaint
    cam = setup_render_studio()
    mat_clay_main = make_clay_material("Clay_Main", (0.78, 0.79, 0.81, 1.0), TEX_MAIN_NM)
    mat_clay_misc = make_clay_material("Clay_Misc", (0.58, 0.59, 0.62, 1.0), TEX_MISC_NM)
    assign_materials_by_slot(full_obj, mat_clay_main, mat_clay_misc)
    render_4_views(cam, "ortho_clay", target_z=1.0)

    # 1C. Render 4-view Original Nemesis Prime Textured + Export Textured GLB
    mat_tex_main = make_textured_material("Nemesis_Main", TEX_MAIN, TEX_MAIN_NM)
    mat_tex_misc = make_textured_material("Nemesis_Misc", TEX_MISC, TEX_MISC_NM)
    assign_materials_by_slot(full_obj, mat_tex_main, mat_tex_misc)
    export_glb(full_obj, WORK_DIR / "toxitron_base_nemesis_textured.glb")
    render_4_views(cam, "ortho_nemesis", target_z=1.0)

    # --- Part 2: Main Armor Only (SubMesh 0 only, single material) ---
    clear_scene()
    main_obj = import_and_normalize(MAIN_OBJ, "Toxitron_Base_MainOnly", scale_to_height=2.0)
    mat_white_only = make_clean_white_export_material("mat_main")
    assign_materials_by_slot(main_obj, mat_white_only, mat_white_only)
    export_glb(main_obj, WORK_DIR / "toxitron_base_white_main_only.glb")
    export_obj(main_obj, WORK_DIR / "toxitron_base_white_main_only.obj")

    print("\n=== ALL EXPORTS AND 4-VIEW ORTHO RENDERS COMPLETE ===")


if __name__ == "__main__":
    main()

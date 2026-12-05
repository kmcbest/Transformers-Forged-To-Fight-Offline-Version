import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import bpy
from mathutils import Vector

ROBOT_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
VEH_DIR = ROBOT_DIR / "vehicle"
TRUCK_OBJ = VEH_DIR / "nemesis_truck_submesh.obj"

TEX_MAIN = ROBOT_DIR / "cha_nemesisprime_gs_voyager2015_main_a.png"
TEX_MAIN_NM = ROBOT_DIR / "main_NM.png"
TEX_MISC = ROBOT_DIR / "tform_misc_A.png"
TEX_MISC_NM = ROBOT_DIR / "tform_misc_NM.png"

OUT_GLB = VEH_DIR / "toxitron_truck_white_nonoverlap_uv.glb"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_and_normalize_truck(obj_path: Path):
    bpy.ops.wm.obj_import(
        filepath=str(obj_path),
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
    )
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not objs:
        raise RuntimeError(f"No mesh imported from {obj_path}")
    obj = objs[0]
    obj.name = "Toxitron_Truck_NonOverlapUV"

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Raw bbox
    bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [p.x for p in bbox]
    ys = [p.y for p in bbox]
    zs = [p.z for p in bbox]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    min_z = min(zs)
    max_dim = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

    print(f"[Truck] Raw Blender Z-up bbox: X=[{min(xs):.3f}, {max(xs):.3f}], Y=[{min(ys):.3f}, {max(ys):.3f}], Z=[{min(zs):.3f}, {max(zs):.3f}]")

    # Center X/Y, wheels resting at Z=0, normalize longest dimension (length) to 2.0m for Hunyuan 3D
    obj.location = Vector((-cx, -cy, -min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    s = 2.0 / max_dim
    obj.scale = Vector((s, s, s))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    bbox2 = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs2 = [p.x for p in bbox2]
    ys2 = [p.y for p in bbox2]
    zs2 = [p.z for p in bbox2]
    print(f"[Truck] Normalized bbox: X=[{min(xs2):.3f}, {max(xs2):.3f}], Y=[{min(ys2):.3f}, {max(ys2):.3f}], Z=[{min(zs2):.3f}, {max(zs2):.3f}]")

    # Determine which end (-Y or +Y) has taller cab geometry (front cab vs low trailer hitch)
    # Cab roof vertices have Z > 0.65 * max_z; compare their average Y!
    high_ys = [v.co.y for v in obj.data.vertices if v.co.z > max(zs2) * 0.70]
    avg_high_y = sum(high_ys) / len(high_ys) if high_ys else 0.0
    print(f"[Truck] High-Z (cab roof) avg Y = {avg_high_y:+.4f} (Y<0 means cab is toward -Y front)")
    return obj, bbox2


def make_textured_material(name: str, diff_path: Path, nm_path: Path = None, uv_scale=(1.0, 1.0), uv_offset=(0.0, 0.0)):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Metallic"].default_value = 0.20

    texcoord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (uv_offset[0], uv_offset[1], 0.0)
    mapping.inputs["Scale"].default_value = (uv_scale[0], uv_scale[1], 1.0)
    nt.links.new(texcoord.outputs["UV"], mapping.inputs["Vector"])

    if diff_path and diff_path.exists():
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(diff_path))
        nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if nm_path and nm_path.exists():
        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        img_nm = bpy.data.images.load(str(nm_path))
        img_nm.colorspace_settings.name = 'Non-Color'
        tex_nm.image = img_nm
        nt.links.new(mapping.outputs["Vector"], tex_nm.inputs["Vector"])
        nm_node = nt.nodes.new("ShaderNodeNormalMap")
        nm_node.inputs["Strength"].default_value = 0.80
        nt.links.new(tex_nm.outputs["Color"], nm_node.inputs["Color"])
        nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_clay_material(name: str, base_color=(0.80, 0.81, 0.83, 1.0), nm_path: Path = None, uv_scale=(1.0, 1.0), uv_offset=(0.0, 0.0)):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Roughness"].default_value = 0.78
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.25

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.10
    ao.inputs["Color"].default_value = base_color

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 0.35
    mix.inputs[6].default_value = base_color
    nt.links.new(ao.outputs["AO"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    if nm_path and nm_path.exists():
        texcoord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Location"].default_value = (uv_offset[0], uv_offset[1], 0.0)
        mapping.inputs["Scale"].default_value = (uv_scale[0], uv_scale[1], 1.0)
        nt.links.new(texcoord.outputs["UV"], mapping.inputs["Vector"])

        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        img_nm = bpy.data.images.load(str(nm_path))
        img_nm.colorspace_settings.name = 'Non-Color'
        tex_nm.image = img_nm
        nt.links.new(mapping.outputs["Vector"], tex_nm.inputs["Vector"])
        nm_node = nt.nodes.new("ShaderNodeNormalMap")
        nm_node.inputs["Strength"].default_value = 0.70
        nt.links.new(tex_nm.outputs["Color"], nm_node.inputs["Color"])
        nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def assign_materials(obj, mat_tform, mat_main, mat_extra):
    for slot in obj.material_slots:
        sname = (slot.material.name if slot.material else "").lower()
        if "extra" in sname:
            slot.material = mat_extra
        elif "main" in sname and "misc" not in sname:
            slot.material = mat_main
        else:
            slot.material = mat_tform


def setup_studio(center_z: float):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.use_gtao = True
    scene.eevee.gtao_distance = 0.20
    scene.eevee.gtao_factor = 1.2
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.87, 0.88, 0.90, 1.0)
        bg.inputs["Strength"].default_value = 0.88

    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'

    # 6-way even studio lighting (including top and bottom fill so underside/roof are crisp!)
    lights = [
        ("Key_Front",  (40, 0, -25), 1.25),
        ("Fill_Back",  (40, 0, 155), 1.15),
        ("Fill_Left",  (35, 0, 75),  1.05),
        ("Fill_Right", (35, 0, -105), 1.05),
        ("Fill_Top",   (5, 0, 0),    0.85),
        ("Fill_Bot",   (175, 0, 0),  1.10),
    ]
    for lname, rot_deg, energy in lights:
        ldata = bpy.data.lights.new(name=lname, type='SUN')
        ldata.energy = energy
        ldata.angle = math.radians(30)
        lobj = bpy.data.objects.new(name=lname, object_data=ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lobj)

    cdata = bpy.data.cameras.new("OrthoCam")
    cdata.type = 'ORTHO'
    cdata.ortho_scale = 2.24
    cdata.clip_start = 0.1
    cdata.clip_end = 50.0
    cobj = bpy.data.objects.new("OrthoCam", cdata)
    scene.collection.objects.link(cobj)
    scene.camera = cobj
    return cobj


def render_4_views_fltb(cam_obj, prefix: str, center_z: float):
    """
    Render Front, Left, Top, Bottom (正左顶底) orthographic views:
    - Front (-Y looking toward +Y)
    - Left (-X looking toward +X, truck nose pointing left/right cleanly)
    - Top (+Z looking down -Z, truck nose pointing down or up consistently)
    - Bottom (-Z looking up +Z, undercarriage & tires clear)
    """
    dist = 6.0
    views = [
        ("front",  (0.0, -dist, center_z), (90.0, 0.0, 0.0)),
        ("left",   (-dist, 0.0, center_z), (90.0, 0.0, -90.0)),
        ("top",    (0.0, 0.0, dist + center_z), (0.0, 0.0, 180.0)),
        ("bottom", (0.0, 0.0, -dist + center_z), (180.0, 0.0, 0.0)),
    ]
    for vname, loc, rot_deg in views:
        cam_obj.location = Vector(loc)
        cam_obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        out_path = VEH_DIR / f"{prefix}_{vname}.png"
        bpy.context.scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        print(f"[OK] Rendered {out_path.name}")


def main():
    clear_scene()
    obj, bbox = import_and_normalize_truck(TRUCK_OBJ)
    zs = [p.z for p in bbox]
    center_z = (min(zs) + max(zs)) * 0.5

    # Step 1: Render Nemesis textured 4-view (正/左/顶/底) & Clay matte 4-view (正/左/顶/底)
    cam = setup_studio(center_z)

    mat_clay_tform = make_clay_material("Clay_Tform_609F", (0.80, 0.81, 0.83, 1.0), TEX_MISC_NM, uv_scale=(1.0, 0.5), uv_offset=(0.0, 0.5))
    mat_clay_main = make_clay_material("Clay_Main_8F8E", (0.80, 0.81, 0.83, 1.0), TEX_MAIN_NM, uv_scale=(1.0, 1.0), uv_offset=(0.0, 0.0))
    mat_clay_extra = make_clay_material("Clay_Extra_1885", (0.72, 0.73, 0.75, 1.0), TEX_MISC_NM, uv_scale=(1.0, 0.5), uv_offset=(0.0, 0.0))
    assign_materials(obj, mat_clay_tform, mat_clay_main, mat_clay_extra)
    render_4_views_fltb(cam, "truck_ortho_clay", center_z)

    mat_tex_tform = make_textured_material("Nemesis_Tform_609F", TEX_MISC, TEX_MISC_NM, uv_scale=(1.0, 0.5), uv_offset=(0.0, 0.5))
    mat_tex_main = make_textured_material("Nemesis_Main_8F8E", TEX_MAIN, TEX_MAIN_NM, uv_scale=(1.0, 1.0), uv_offset=(0.0, 0.0))
    mat_tex_extra = make_textured_material("Nemesis_Extra_1885", TEX_MISC, TEX_MISC_NM, uv_scale=(1.0, 0.5), uv_offset=(0.0, 0.0))
    assign_materials(obj, mat_tex_tform, mat_tex_main, mat_tex_extra)
    render_4_views_fltb(cam, "truck_ortho_nemesis", center_z)

    # Step 2: Export Clean Single-Material Non-Overlapping Smart-UV White Model GLB for Hunyuan 3D
    obj.data.materials.clear()
    mat_white = bpy.data.materials.new(name="mat_toxitron_truck_unified")
    mat_white.use_nodes = True
    bsdf = mat_white.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.85, 0.85, 0.85, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.5
        bsdf.inputs["Metallic"].default_value = 0.0
    obj.data.materials.append(mat_white)
    for poly in obj.data.polygons:
        poly.material_index = 0

    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    obj.data.uv_layers.active_index = 0

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(66.0),
        island_margin=0.008,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, margin=0.006)
    bpy.ops.object.mode_set(mode='OBJECT')

    uv_data = obj.data.uv_layers.active.data
    us = [l.uv.x for l in uv_data]
    vs = [l.uv.y for l in uv_data]
    print(f"[Truck UV Check] Loops={len(uv_data)}, U=[{min(us):.4f}, {max(us):.4f}], V=[{min(vs):.4f}, {max(vs):.4f}]")

    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB),
        export_format='GLB',
        use_selection=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_yup=True,
    )
    print(f"[OK] Exported Non-Overlapping UV Truck White GLB: {OUT_GLB} ({OUT_GLB.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

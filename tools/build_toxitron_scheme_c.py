import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
SCHEME_C_DIR = WORK_DIR / "scheme_c"
SCHEME_C_DIR.mkdir(parents=True, exist_ok=True)

UNITY_C_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Toxitron\SchemeC")
UNITY_C_DIR.mkdir(parents=True, exist_ok=True)

FULL_OBJ = WORK_DIR / "nemesis_full_submesh.obj"
HY_GLB = Path(r"O:\dock\HY-Toxitron-textured.glb")

TEX_MAIN_NM = WORK_DIR / "main_NM.png"
TEX_MISC_NM = WORK_DIR / "tform_misc_NM.png"
TEX_RAOE = WORK_DIR / "main_tform_misc_RAOE.png"


def vkey(co: Vector, prec: int = 3):
    return (round(co.x, prec), round(co.y, prec), round(co.z, prec))


def import_target_mesh():
    bpy.ops.wm.obj_import(
        filepath=str(FULL_OBJ),
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
    )
    obj = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
    obj.name = "DualUV_Robot"
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [p.x for p in bbox]
    ys = [p.y for p in bbox]
    zs = [p.z for p in bbox]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    min_z = min(zs)
    h = max(zs) - min_z

    obj.location = Vector((-cx, -cy, -min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    s = 2.0 / h
    obj.scale = Vector((s, s, s))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj, (cx, cy, min_z, h)


def find_basecolor_image(src_obj):
    for mat in src_obj.data.materials:
        if mat and mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type == 'BSDF_PRINCIPLED':
                    bc = node.inputs.get("Base Color")
                    if bc and bc.is_linked:
                        fn = bc.links[0].from_node
                        if fn.type == 'TEX_IMAGE' and fn.image:
                            return fn.image
    for img in bpy.data.images:
        if img.colorspace_settings.name == 'sRGB' and img.size[0] >= 1024:
            return img
    raise RuntimeError("BaseColor image not found in Hunyuan GLB")


def copy_hunyuan_uvs_to_target(target_obj, src_obj):
    src_me = src_obj.data
    src_uv = src_me.uv_layers.active.data
    src_verts = src_me.vertices

    poly_map = {}
    for poly in src_me.polygons:
        corners = []
        keys = []
        for li in poly.loop_indices:
            vi = src_me.loops[li].vertex_index
            co = src_verts[vi].co
            uv = src_uv[li].uv.copy()
            keys.append(vkey(co, 3))
            corners.append((co.copy(), uv))
        poly_map[tuple(sorted(keys))] = corners

    kd = KDTree(len(src_me.polygons))
    src_polys_list = list(src_me.polygons)
    for idx, p in enumerate(src_polys_list):
        kd.insert(p.center, idx)
    kd.balance()

    tgt_me = target_obj.data
    tgt_me.uv_layers[0].name = "UV_Original"
    hy_uv_layer = tgt_me.uv_layers.new(name="UV_Hunyuan")
    hy_uv_data = hy_uv_layer.data
    tgt_verts = tgt_me.vertices

    matched = 0
    fb = 0
    for poly in tgt_me.polygons:
        t_keys = tuple(sorted(vkey(tgt_verts[tgt_me.loops[li].vertex_index].co, 3) for li in poly.loop_indices))
        corners = poly_map.get(t_keys)
        if corners is not None:
            matched += 1
        else:
            _, s_idx, _ = kd.find(poly.center)
            sp = src_polys_list[s_idx]
            corners = [(src_verts[src_me.loops[sli].vertex_index].co.copy(), src_uv[sli].uv.copy()) for sli in sp.loop_indices]
            fb += 1
        for li in poly.loop_indices:
            t_co = tgt_verts[tgt_me.loops[li].vertex_index].co
            best_uv = min(corners, key=lambda c: (c[0] - t_co).length_squared)[1]
            hy_uv_data[li].uv = best_uv

    print(f"[DualUV Transfer] Exact={matched}/{len(tgt_me.polygons)}, Fallback={fb}")


def bake_official_normal_to_hunyuan_uv(target_obj, out_nm_path: Path, size: int = 1024):
    """Properly re-encode official tangent-space Normal Maps (UV_Original) into UV_Hunyuan's exact tangent space."""
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 12
    scene.render.bake.margin_type = 'EXTEND'
    scene.render.bake.normal_space = 'TANGENT'
    scene.render.bake.normal_r = 'POS_X'
    scene.render.bake.normal_g = 'POS_Y'  # OpenGL +Y normal (Unity standard)
    scene.render.bake.normal_b = 'POS_Z'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'

    # Output UV must be UV_Hunyuan (non-overlapping!)
    target_obj.data.uv_layers["UV_Hunyuan"].active = True
    target_obj.data.uv_layers["UV_Hunyuan"].active_render = True

    img_main_nm = bpy.data.images.load(str(TEX_MAIN_NM))
    img_main_nm.colorspace_settings.name = 'Non-Color'
    img_misc_nm = bpy.data.images.load(str(TEX_MISC_NM))
    img_misc_nm.colorspace_settings.name = 'Non-Color'

    bake_nm_img = bpy.data.images.new("Bake_Official_NM", width=size, height=size, alpha=False)
    bake_nm_img.colorspace_settings.name = 'Non-Color'

    for i, slot in enumerate(target_obj.material_slots):
        mat = slot.material
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()

        is_misc = ("misc" in mat.name.lower()) or (i == 1)

        uv_orig = nt.nodes.new("ShaderNodeUVMap")
        uv_orig.uv_map = "UV_Original"

        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        tex_nm.image = img_misc_nm if is_misc else img_main_nm
        tex_nm.interpolation = 'Cubic'

        nm_node = nt.nodes.new("ShaderNodeNormalMap")
        nm_node.space = 'TANGENT'
        nm_node.uv_map = "UV_Original"
        nm_node.inputs["Strength"].default_value = 1.0

        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out_node = nt.nodes.new("ShaderNodeOutputMaterial")

        nt.links.new(uv_orig.outputs["UV"], tex_nm.inputs["Vector"])
        nt.links.new(tex_nm.outputs["Color"], nm_node.inputs["Color"])
        nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])
        nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

        # Bake target node (unconnected, active & selected)
        bake_node = nt.nodes.new("ShaderNodeTexImage")
        bake_node.image = bake_nm_img
        for n in nt.nodes:
            n.select = False
        bake_node.select = True
        nt.nodes.active = bake_node

    bpy.ops.object.select_all(action='DESELECT')
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj

    bpy.ops.object.bake(type='NORMAL')

    bake_nm_img.filepath_raw = str(out_nm_path)
    bake_nm_img.file_format = 'PNG'
    bake_nm_img.save()
    print(f"[OK] Re-baked official tangent-space Normal Map ({size}x{size}): {out_nm_path}")


def bake_official_raoe_to_hunyuan_uv(target_obj, out_raoe_path: Path, size: int = 512):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.render.bake.margin = 8
    scene.render.bake.margin_type = 'EXTEND'

    target_obj.data.uv_layers["UV_Hunyuan"].active = True
    target_obj.data.uv_layers["UV_Hunyuan"].active_render = True

    img_raoe = bpy.data.images.load(str(TEX_RAOE))
    img_raoe.colorspace_settings.name = 'Non-Color'

    bake_raoe_img = bpy.data.images.new("Bake_Official_RAOE", width=size, height=size, alpha=False)
    bake_raoe_img.colorspace_settings.name = 'Non-Color'

    for i, slot in enumerate(target_obj.material_slots):
        mat = slot.material
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()

        uv_orig = nt.nodes.new("ShaderNodeUVMap")
        uv_orig.uv_map = "UV_Original"

        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.image = img_raoe
        tex_r.interpolation = 'Linear'

        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = 1.0
        out_node = nt.nodes.new("ShaderNodeOutputMaterial")

        nt.links.new(uv_orig.outputs["UV"], tex_r.inputs["Vector"])
        nt.links.new(tex_r.outputs["Color"], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out_node.inputs["Surface"])

        bake_node = nt.nodes.new("ShaderNodeTexImage")
        bake_node.image = bake_raoe_img
        for n in nt.nodes:
            n.select = False
        bake_node.select = True
        nt.nodes.active = bake_node

    bpy.ops.object.select_all(action='DESELECT')
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj

    bpy.ops.object.bake(type='EMIT')

    bake_raoe_img.filepath_raw = str(out_raoe_path)
    bake_raoe_img.file_format = 'PNG'
    bake_raoe_img.save()
    print(f"[OK] Re-baked official RAOE ({size}x{size}): {out_raoe_path}")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # 1. Import target dual-material mesh & normalize to match Hunyuan GLB
    target_obj, orig_xform = import_target_mesh()
    orig_cx, orig_cy, orig_min_z, orig_h = orig_xform

    # 2. Import Hunyuan GLB
    bpy.ops.import_scene.gltf(filepath=str(HY_GLB))
    src_obj = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o != target_obj][0]
    bc_img = find_basecolor_image(src_obj)

    # Save raw 4K Albedo (will be cleanly resized to 2048x2048 via Pillow in post-step)
    raw_4k_path = SCHEME_C_DIR / "toxitron_4k_albedo.png"
    bc_img.filepath_raw = str(raw_4k_path)
    bc_img.file_format = 'PNG'
    bc_img.save()
    print(f"[OK] Saved 4K Albedo: {raw_4k_path}")

    # 3. Copy exact non-overlapping UV_Hunyuan onto target_obj (so it has BOTH UV_Original & UV_Hunyuan!)
    copy_hunyuan_uvs_to_target(target_obj, src_obj)

    # Remove src_obj before baking
    bpy.data.objects.remove(src_obj, do_unlink=True)

    # 4. Bake official sharp Normal Maps (main_NM + tform_misc_NM) cleanly into UV_Hunyuan tangent space (1024x1024)
    nm_path = SCHEME_C_DIR / "toxitron_1k_official_nm.png"
    bake_official_normal_to_hunyuan_uv(target_obj, nm_path, size=1024)

    # 5. Bake official RAOE into UV_Hunyuan (512x512)
    raoe_path = SCHEME_C_DIR / "toxitron_512_official_raoe.png"
    bake_official_raoe_to_hunyuan_uv(target_obj, raoe_path, size=512)

    # 6. Export Scheme C mesh (with ONLY UV_Hunyuan, single unified material, restored to exact original Unity scale 10.96m!)
    # Restore exact Unity scale/position so side-by-side comparison in Unity aligns 1:1 with original OBJ!
    scale_back = orig_h / 2.0
    target_obj.scale = Vector((scale_back, scale_back, scale_back))
    target_obj.location = Vector((orig_cx, orig_cy, orig_min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)

    # Remove UV_Original so exported OBJ only contains UV_Hunyuan as primary UV
    me = target_obj.data
    me.uv_layers.remove(me.uv_layers["UV_Original"])
    me.uv_layers[0].name = "UVMap"

    # Unify material slot to single material mat_toxitron_2k
    me.materials.clear()
    mat_uni = bpy.data.materials.new(name="mat_toxitron_2k")
    me.materials.append(mat_uni)
    for p in me.polygons:
        p.material_index = 0

    # Export OBJ with exact same forward_axis='NEGATIVE_Z', up_axis='Y' so Unity imports it facing +Z upright
    out_obj_work = SCHEME_C_DIR / "toxitron_scheme_c_2k.obj"
    out_obj_unity = UNITY_C_DIR / "toxitron_scheme_c_2k.obj"

    bpy.ops.object.select_all(action='DESELECT')
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj

    for p_out in (out_obj_work, out_obj_unity):
        bpy.ops.wm.obj_export(
            filepath=str(p_out),
            export_selected_objects=True,
            forward_axis='NEGATIVE_Z',
            up_axis='Y',
            export_uv=True,
            export_normals=True,
            export_materials=True,
        )
        print(f"[OK] Exported Scheme C OBJ: {p_out}")

    print("\n=== SCHEME C BLENDER BUILD COMPLETE ===")


if __name__ == "__main__":
    main()

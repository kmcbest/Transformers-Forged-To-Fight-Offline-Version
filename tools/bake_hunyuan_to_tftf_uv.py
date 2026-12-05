import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import shutil
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
FULL_OBJ = WORK_DIR / "nemesis_full_submesh.obj"
HY_GLB = Path(r"O:\dock\HY-Toxitron-textured.glb")
UNITY_TOX_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Toxitron")
UNITY_TOX_DIR.mkdir(parents=True, exist_ok=True)


def vkey(co: Vector, prec: int = 3):
    return (round(co.x, prec), round(co.y, prec), round(co.z, prec))


def import_target_mesh():
    bpy.ops.wm.obj_import(
        filepath=str(FULL_OBJ),
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
    )
    obj = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
    obj.name = "Target_OriginalUV"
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
    return obj


def find_basecolor_image(src_obj):
    # Inspect material node tree of src_obj to find the Base Color Image Texture
    for mat in src_obj.data.materials:
        if mat and mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type == 'BSDF_PRINCIPLED':
                    bc = node.inputs.get("Base Color")
                    if bc and bc.is_linked:
                        from_node = bc.links[0].from_node
                        if from_node.type == 'TEX_IMAGE' and from_node.image:
                            return from_node.image
    # Fallback: first sRGB image
    for img in bpy.data.images:
        if img.colorspace_settings.name == 'sRGB' and img.size[0] >= 1024:
            return img
    raise RuntimeError("Could not find BaseColor image in Hunyuan GLB!")


def transfer_hunyuan_uvs(target_obj, src_obj):
    """Match each polygon of target_obj to src_obj by 3D vertex positions and copy UVs to UV_Hunyuan."""
    src_me = src_obj.data
    src_uv = src_me.uv_layers.active.data
    src_verts = src_me.vertices

    # Build lookup: frozenset of rounded 3D vertex coords -> list of (vert_co, uv)
    poly_map = {}
    for poly in src_me.polygons:
        corners = []
        keys = []
        for li in poly.loop_indices:
            vi = src_me.loops[li].vertex_index
            co = src_verts[vi].co
            uv = src_uv[li].uv.copy()
            k = vkey(co, 3)
            keys.append(k)
            corners.append((co.copy(), uv))
        fkey = tuple(sorted(keys))
        poly_map[fkey] = corners

    tgt_me = target_obj.data
    if not tgt_me.uv_layers:
        raise RuntimeError("Target mesh has no original UV layer!")
    tgt_me.uv_layers[0].name = "UV_Original"
    hy_uv_layer = tgt_me.uv_layers.new(name="UV_Hunyuan")
    hy_uv_data = hy_uv_layer.data
    tgt_verts = tgt_me.vertices

    matched = 0
    fallback_matched = 0

    # Also build centroid KDTree fallback in case of 1e-3 rounding boundary
    from mathutils.kdtree import KDTree
    kd = KDTree(len(src_me.polygons))
    src_polys_list = list(src_me.polygons)
    for idx, p in enumerate(src_polys_list):
        kd.insert(p.center, idx)
    kd.balance()

    for poly in tgt_me.polygons:
        t_keys = tuple(sorted(vkey(tgt_verts[tgt_me.loops[li].vertex_index].co, 3) for li in poly.loop_indices))
        corners = poly_map.get(t_keys)
        if corners is not None:
            matched += 1
        else:
            # Nearest polygon center fallback
            _, s_idx, _ = kd.find(poly.center)
            sp = src_polys_list[s_idx]
            corners = [(src_verts[src_me.loops[sli].vertex_index].co.copy(), src_uv[sli].uv.copy()) for sli in sp.loop_indices]
            fallback_matched += 1

        # Match each corner of target poly to nearest corner in matched source poly
        for li in poly.loop_indices:
            t_co = tgt_verts[tgt_me.loops[li].vertex_index].co
            best_uv = min(corners, key=lambda c: (c[0] - t_co).length_squared)[1]
            hy_uv_data[li].uv = best_uv

    print(f"[UV Transfer] Exact matched: {matched}/{len(tgt_me.polygons)}, Fallback matched: {fallback_matched}")


def remove_overlapping_mirror_twins(target_obj, keep_positive_x: bool = True):
    """Delete duplicate mirrored UV polygons on the unwanted X side so symmetrical UVs don't z-fight during bake."""
    me = target_obj.data
    uv_orig = me.uv_layers["UV_Original"].data

    # Group polygons by material_index and quantized UV centroid
    grid = {}
    poly_info = []
    for p in me.polygons:
        uvs = [uv_orig[li].uv for li in p.loop_indices]
        uc = sum(u.x for u in uvs) / len(uvs)
        vc = sum(u.y for u in uvs) / len(uvs)
        cx = p.center.x
        info = (p.index, p.material_index, uc, vc, cx)
        poly_info.append(info)
        # Spatial hash in UV space (cell = 0.01)
        gx = int(uc * 100)
        gy = int(vc * 100)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                grid.setdefault((p.material_index, gx + dx, gy + dy), []).append(info)

    to_delete = set()
    for idx, mi, uc, vc, cx in poly_info:
        if abs(cx) < 0.005:
            continue  # Keep centerline polygons
        # Only consider deleting polygons on the non-preferred side
        is_unpreferred = (cx < 0) if keep_positive_x else (cx > 0)
        if not is_unpreferred:
            continue
        gx = int(uc * 100)
        gy = int(vc * 100)
        candidates = grid.get((mi, gx, gy), [])
        for c_idx, c_mi, c_uc, c_vc, c_cx in candidates:
            if c_idx == idx:
                continue
            # Check if opposite X side and nearly identical UV centroid
            if cx * c_cx < 0 and ((uc - c_uc) ** 2 + (vc - c_vc) ** 2) < (0.012 ** 2):
                to_delete.add(idx)
                break

    print(f"[Mirror Dedup] Removing {len(to_delete)}/{len(me.polygons)} mirrored duplicate faces (keeping {'+X' if keep_positive_x else '-X'} side)")
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    del_faces = [bm.faces[i] for i in to_delete if i < len(bm.faces)]
    bmesh.ops.delete(bm, geom=del_faces, context='FACES')
    bm.to_mesh(me)
    bm.free()
    me.update()


def bake_dual_materials(target_obj, basecolor_img, out_main: Path, out_misc: Path):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = 'EXTEND'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'

    # Target UV layer must be active AND active_render for baking output
    target_obj.data.uv_layers["UV_Original"].active = True
    target_obj.data.uv_layers["UV_Original"].active_render = True

    img_main = bpy.data.images.new("Bake_Main", width=1024, height=1024, alpha=False)
    img_main.colorspace_settings.name = 'sRGB'
    img_misc = bpy.data.images.new("Bake_Misc", width=512, height=512, alpha=False)
    img_misc.colorspace_settings.name = 'sRGB'

    # Configure each material slot to read basecolor_img using UV_Hunyuan -> Emission -> Output,
    # and have its own active unconnected Image Texture node pointing to img_main or img_misc
    for i, slot in enumerate(target_obj.material_slots):
        mat = slot.material
        if mat is None:
            mat = bpy.data.materials.new(name=f"mat_{i}")
            slot.material = mat
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()

        uv_node = nt.nodes.new("ShaderNodeUVMap")
        uv_node.uv_map = "UV_Hunyuan"

        src_tex = nt.nodes.new("ShaderNodeTexImage")
        src_tex.image = basecolor_img
        src_tex.interpolation = 'Cubic'

        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = 1.0

        out_node = nt.nodes.new("ShaderNodeOutputMaterial")

        nt.links.new(uv_node.outputs["UV"], src_tex.inputs["Vector"])
        nt.links.new(src_tex.outputs["Color"], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out_node.inputs["Surface"])

        # Target bake image node (unconnected, selected & active)
        bake_node = nt.nodes.new("ShaderNodeTexImage")
        is_misc = ("misc" in mat.name.lower()) or (i == 1)
        bake_node.image = img_misc if is_misc else img_main
        for n in nt.nodes:
            n.select = False
        bake_node.select = True
        nt.nodes.active = bake_node
        print(f"  Mat slot {i} ({mat.name}) -> baking to {'512x512 Misc' if is_misc else '1024x1024 Main'}")

    bpy.ops.object.select_all(action='DESELECT')
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj

    bpy.ops.object.bake(type='EMIT')

    img_main.filepath_raw = str(out_main)
    img_main.file_format = 'PNG'
    img_main.save()
    print(f"[OK] Saved baked Main texture: {out_main} ({out_main.stat().st_size} bytes)")

    img_misc.filepath_raw = str(out_misc)
    img_misc.file_format = 'PNG'
    img_misc.save()
    print(f"[OK] Saved baked Misc texture: {out_misc} ({out_misc.stat().st_size} bytes)")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # 1. Import target original-UV dual-material mesh
    target_obj = import_target_mesh()

    # 2. Import Hunyuan textured GLB
    bpy.ops.import_scene.gltf(filepath=str(HY_GLB))
    src_objs = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o != target_obj]
    if not src_objs:
        raise RuntimeError("No mesh found in Hunyuan GLB!")
    src_obj = src_objs[0]
    print(f"[Source] {src_obj.name}: polys={len(src_obj.data.polygons)}")

    basecolor_img = find_basecolor_image(src_obj)
    print(f"[Source BaseColor] {basecolor_img.name} ({tuple(basecolor_img.size)})")

    # Save raw 4K Hunyuan basecolor for archival reference
    raw_dir = WORK_DIR / "hy_extracted"
    raw_dir.mkdir(parents=True, exist_ok=True)
    basecolor_img.filepath_raw = str(raw_dir / "hy_basecolor_4k.png")
    basecolor_img.file_format = 'PNG'
    basecolor_img.save()

    # 3. Transfer exact per-polygon UVs from Hunyuan mesh to Target mesh
    transfer_hunyuan_uvs(target_obj, src_obj)

    # Remove source mesh from scene before baking
    bpy.data.objects.remove(src_obj, do_unlink=True)

    # 4. Deduplicate mirrored UV twins (keep +X = viewer's right, which has the cracked windshield!)
    remove_overlapping_mirror_twins(target_obj, keep_positive_x=True)

    # 5. Bake cleanly to TFTF Original UVs (1024x1024 Main + 512x512 Misc)
    out_main = WORK_DIR / "baked_cha_toxitron_main_a.png"
    out_misc = WORK_DIR / "baked_toxitron_tform_misc_A.png"
    bake_dual_materials(target_obj, basecolor_img, out_main, out_misc)

    # 6. Copy directly into Unity Toxitron Assets folder & assets_redeco
    shutil.copy2(out_main, UNITY_TOX_DIR / "cha_toxitron_main_a.png")
    shutil.copy2(out_misc, UNITY_TOX_DIR / "toxitron_tform_misc_A.png")
    # Also copy official nemesis_full_submesh.obj into Unity Assets/Toxitron so Unity renders BOTH materials (Main + Misc tires)!
    shutil.copy2(FULL_OBJ, UNITY_TOX_DIR / "nemesis_full_submesh.obj")
    print(f"[OK] Synced baked textures + dual-material OBJ into {UNITY_TOX_DIR}")


if __name__ == "__main__":
    main()

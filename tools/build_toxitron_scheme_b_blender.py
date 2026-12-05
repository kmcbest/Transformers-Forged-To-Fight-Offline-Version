import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import bpy
import bmesh
from mathutils import Vector
from mathutils.kdtree import KDTree

WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
SCHEME_B_DIR = WORK_DIR / "scheme_b"
SCHEME_B_DIR.mkdir(parents=True, exist_ok=True)
UNITY_B_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Toxitron\SchemeB")
UNITY_B_DIR.mkdir(parents=True, exist_ok=True)

FULL_OBJ = WORK_DIR / "nemesis_full_submesh.obj"
HY_GLB = Path(r"O:\dock\HY-Toxitron-textured.glb")

# Source chest glass patch in 1024x1024 image space (top-left origin):
# Glass pixels are X=[224..315], Y=[509..625].
# Padded source rect: X=[216..328] (W=112), Y=[500..636] (H=136)
# Verified 100% unused target rect (robot 00 + vehicle 01): X=[358..470] (W=112), Y=[524..660] (H=136)
SHIFT_DX_PX = 358 - 216  # +142 px in +X (+U)
SHIFT_DY_PX = 524 - 500  # +24 px in +Y (image down -> -V in Blender UV)
DU = SHIFT_DX_PX / 1024.0
DV = -SHIFT_DY_PX / 1024.0


def vkey(co: Vector, prec: int = 3):
    return (round(co.x, prec), round(co.y, prec), round(co.z, prec))


def import_target_mesh():
    bpy.ops.wm.obj_import(
        filepath=str(FULL_OBJ),
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
    )
    obj = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
    obj.name = "Target_SchemeB"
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


def bake_minus_x_side():
    """Bake the -X (viewer's left) half of HY-Toxitron-textured.glb onto UV_Original so we get the clean/light-crack left window."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    target_obj, _ = import_target_mesh()

    bpy.ops.import_scene.gltf(filepath=str(HY_GLB))
    src_obj = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o != target_obj][0]
    bc_img = find_basecolor_image(src_obj)

    # Match polygons to transfer UV_Hunyuan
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
            keys.append(vkey(co, 3))
            corners.append((co.copy(), src_uv[li].uv.copy()))
        poly_map[tuple(sorted(keys))] = corners

    kd = KDTree(len(src_me.polygons))
    src_polys_list = list(src_me.polygons)
    for idx, p in enumerate(src_polys_list):
        kd.insert(p.center, idx)
    kd.balance()

    tgt_me = target_obj.data
    tgt_me.uv_layers[0].name = "UV_Original"
    hy_uv = tgt_me.uv_layers.new(name="UV_Hunyuan").data
    tgt_verts = tgt_me.vertices

    for poly in tgt_me.polygons:
        t_keys = tuple(sorted(vkey(tgt_verts[tgt_me.loops[li].vertex_index].co, 3) for li in poly.loop_indices))
        corners = poly_map.get(t_keys)
        if corners is None:
            _, s_idx, _ = kd.find(poly.center)
            sp = src_polys_list[s_idx]
            corners = [(src_verts[src_me.loops[sli].vertex_index].co.copy(), src_uv[sli].uv.copy()) for sli in sp.loop_indices]
        for li in poly.loop_indices:
            t_co = tgt_verts[tgt_me.loops[li].vertex_index].co
            hy_uv[li].uv = min(corners, key=lambda c: (c[0] - t_co).length_squared)[1]

    bpy.data.objects.remove(src_obj, do_unlink=True)

    # Delete +X mirror twins so we bake purely from the -X (viewer's left) side
    uv_orig = tgt_me.uv_layers["UV_Original"].data
    grid = {}
    pinfo = []
    for p in tgt_me.polygons:
        uvs = [uv_orig[li].uv for li in p.loop_indices]
        uc = sum(u.x for u in uvs) / len(uvs)
        vc = sum(u.y for u in uvs) / len(uvs)
        cx = p.center.x
        info = (p.index, p.material_index, uc, vc, cx)
        pinfo.append(info)
        gx, gy = int(uc * 100), int(vc * 100)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                grid.setdefault((p.material_index, gx + dx, gy + dy), []).append(info)

    to_del = set()
    for idx, mi, uc, vc, cx in pinfo:
        if cx <= 0.005:
            continue
        for c_idx, _, c_uc, c_vc, c_cx in grid.get((mi, int(uc * 100), int(vc * 100)), []):
            if c_idx != idx and cx * c_cx < 0 and ((uc - c_uc) ** 2 + (vc - c_vc) ** 2) < (0.012 ** 2):
                to_del.add(idx)
                break

    bm = bmesh.new()
    bm.from_mesh(tgt_me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in to_del if i < len(bm.faces)], context='FACES')
    bm.to_mesh(tgt_me)
    bm.free()
    tgt_me.update()

    # Bake mat_main only
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = 'EXTEND'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'

    tgt_me.uv_layers["UV_Original"].active = True
    tgt_me.uv_layers["UV_Original"].active_render = True

    img_main_left = bpy.data.images.new("Bake_Main_Left", width=1024, height=1024, alpha=False)
    img_main_left.colorspace_settings.name = 'sRGB'
    img_dummy = bpy.data.images.new("Bake_Dummy", width=64, height=64, alpha=False)

    for i, slot in enumerate(target_obj.material_slots):
        mat = slot.material
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        uv_node = nt.nodes.new("ShaderNodeUVMap")
        uv_node.uv_map = "UV_Hunyuan"
        src_tex = nt.nodes.new("ShaderNodeTexImage")
        src_tex.image = bc_img
        src_tex.interpolation = 'Cubic'
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = 1.0
        out_node = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(uv_node.outputs["UV"], src_tex.inputs["Vector"])
        nt.links.new(src_tex.outputs["Color"], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out_node.inputs["Surface"])

        bnode = nt.nodes.new("ShaderNodeTexImage")
        is_misc = ("misc" in mat.name.lower()) or (i == 1)
        bnode.image = img_dummy if is_misc else img_main_left
        for n in nt.nodes:
            n.select = False
        bnode.select = True
        nt.nodes.active = bnode

    bpy.ops.object.select_all(action='DESELECT')
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj
    bpy.ops.object.bake(type='EMIT')

    out_left = SCHEME_B_DIR / "baked_main_minus_x.png"
    img_main_left.filepath_raw = str(out_left)
    img_main_left.file_format = 'PNG'
    img_main_left.save()
    print(f"[OK] Saved -X (viewer-left) bake: {out_left}")


def create_scheme_b_micro_uv_obj():
    """Load original dual-material OBJ, shift ONLY the viewer-left (-X) chest glass polygons' UVs by (DU, DV), and export."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj, (orig_cx, orig_cy, orig_min_z, orig_h) = import_target_mesh()
    me = obj.data
    uv_layer = me.uv_layers.active.data

    # Identify ALL polygons belonging to the viewer-left (-X) chest window glass pane by UV centroid:
    # Red glass pane in 1024x1024 image space is X=[224..315], Y=[509..625].
    # Any glass triangle (even long edge triangles whose vertices touch the inner bezel) has its centroid strictly inside!
    u_min, u_max = 224.0 / 1024.0, 315.0 / 1024.0
    v_min, v_max = 1.0 - (625.0 / 1024.0), 1.0 - (509.0 / 1024.0)

    shifted_polys = 0
    shifted_loops = 0
    min_u, max_u, min_v, max_v = 1.0, 0.0, 1.0, 0.0
    for poly in me.polygons:
        if poly.material_index != 0:
            continue
        if poly.center.x >= 0.0:
            continue
        uvs = [uv_layer[li].uv for li in poly.loop_indices]
        uc = sum(uv.x for uv in uvs) / len(uvs)
        vc = sum(uv.y for uv in uvs) / len(uvs)
        if u_min <= uc <= u_max and v_min <= vc <= v_max:
            for li in poly.loop_indices:
                u0, v0 = uv_layer[li].uv.x, uv_layer[li].uv.y
                min_u, max_u = min(min_u, u0), max(max_u, u0)
                min_v, max_v = min(min_v, v0), max(max_v, v0)
                uv_layer[li].uv.x = u0 + DU
                uv_layer[li].uv.y = v0 + DV
                shifted_loops += 1
            shifted_polys += 1

    print(f"[Scheme B Micro-UV] Shifted {shifted_polys} left-chest-glass polys ({shifted_loops} loops)")
    print(f"  Selected orig UV pixel bounds: X=[{min_u*1024:.1f}, {max_u*1024:.1f}], Y=[{(1-max_v)*1024:.1f}, {(1-min_v)*1024:.1f}]")
    print(f"  Shifted target UV pixel bounds: X=[{(min_u+DU)*1024:.1f}, {(max_u+DU)*1024:.1f}], Y=[{(1-(max_v+DV))*1024:.1f}, {(1-(min_v+DV))*1024:.1f}]")

    # Restore exact original Unity scale & location (height=10.96m)
    scale_back = orig_h / 2.0
    obj.scale = Vector((scale_back, scale_back, scale_back))
    obj.location = Vector((orig_cx, orig_cy, orig_min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)

    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    for out_p in (SCHEME_B_DIR / "toxitron_scheme_b_1k.obj", UNITY_B_DIR / "toxitron_scheme_b_1k.obj"):
        bpy.ops.wm.obj_export(
            filepath=str(out_p),
            export_selected_objects=True,
            forward_axis='NEGATIVE_Z',
            up_axis='Y',
            export_uv=True,
            export_normals=True,
            export_materials=True,
        )
        print(f"[OK] Exported Scheme B OBJ: {out_p}")


if __name__ == "__main__":
    bake_minus_x_side()
    create_scheme_b_micro_uv_obj()

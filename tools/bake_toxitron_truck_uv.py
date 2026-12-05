import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import bpy
from mathutils import Vector

ROBOT_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
VEH_DIR = ROBOT_DIR / "vehicle"
TRUCK_OBJ = VEH_DIR / "nemesis_truck_submesh.obj"
HUNYUAN_GLB = Path(r"O:\dock\20261205104523_70be5f2b.glb")

OUT_DIR = VEH_DIR / "baked"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_world_bbox(objs):
    pts = []
    for o in objs:
        if o.type == 'MESH':
            for c in o.bound_box:
                pts.append(o.matrix_world @ Vector(c))
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def import_normalized_target():
    bpy.ops.wm.obj_import(
        filepath=str(TRUCK_OBJ),
        forward_axis='NEGATIVE_Z',
        up_axis='Y',
    )
    tgt = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
    tgt.name = "TFTF_Truck_Target"
    bpy.context.view_layer.objects.active = tgt
    tgt.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    b = get_world_bbox([tgt])
    cx, cy = (b[0] + b[1]) * 0.5, (b[2] + b[3]) * 0.5
    min_z = b[4]
    max_dim = max(b[1] - b[0], b[3] - b[2], b[5] - b[4])
    tgt.location = Vector((-cx, -cy, -min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    s = 2.0 / max_dim
    tgt.scale = Vector((s, s, s))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    print("[Target] BBox:", tuple(round(v, 4) for v in get_world_bbox([tgt])))
    return tgt


def import_hunyuan_glb(target_bbox):
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(HUNYUAN_GLB))
    after = set(bpy.context.scene.objects)
    src_objs = [o for o in (after - before) if o.type == 'MESH']
    assert len(src_objs) >= 1, "No mesh found in Hunyuan GLB!"

    # Join if multiple
    bpy.ops.object.select_all(action='DESELECT')
    for o in src_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = src_objs[0]
    if len(src_objs) > 1:
        bpy.ops.object.join()
    src = bpy.context.view_layer.objects.active
    src.name = "Hunyuan_Truck_Source"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    sb = get_world_bbox([src])
    print("[Hunyuan GLB] Raw BBox:", tuple(round(v, 4) for v in sb))

    # Align source center & scale strictly to target bbox
    sx = (target_bbox[1] - target_bbox[0]) / max(1e-6, sb[1] - sb[0])
    sy = (target_bbox[3] - target_bbox[2]) / max(1e-6, sb[3] - sb[2])
    sz = (target_bbox[5] - target_bbox[4]) / max(1e-6, sb[5] - sb[4])
    s_uni = (sx + sy + sz) / 3.0
    scx, scy, scz = (sb[0]+sb[1])*0.5, (sb[2]+sb[3])*0.5, sb[4]
    tcx, tcy, tcz = (target_bbox[0]+target_bbox[1])*0.5, (target_bbox[2]+target_bbox[3])*0.5, target_bbox[4]

    src.location = Vector((tcx - scx * s_uni, tcy - scy * s_uni, tcz - scz * s_uni))
    src.scale = Vector((s_uni, s_uni, s_uni))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)
    print("[Hunyuan GLB] Aligned BBox:", tuple(round(v, 4) for v in get_world_bbox([src])))

    # Rewire every material's Base Color texture straight into Emission (Strength=1.0) so Cycles bakes pure unlit albedo
    for mat in src.data.materials:
        if not mat or not mat.use_nodes:
            continue
        nt = mat.node_tree
        out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not out or not bsdf:
            continue
        # Save embedded texture copy for inspection
        for n in nt.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                print(f"  [Hunyuan Tex] {n.image.name}: {tuple(n.image.size)}")
        base_in = bsdf.inputs.get("Base Color")
        em_node = nt.nodes.new("ShaderNodeEmission")
        em_node.inputs["Strength"].default_value = 1.0
        if base_in and base_in.is_linked:
            nt.links.new(base_in.links[0].from_socket, em_node.inputs["Color"])
        elif base_in:
            em_node.inputs["Color"].default_value = base_in.default_value
        nt.links.new(em_node.outputs["Emission"], out.inputs["Surface"])

    return src


def bake_submesh0_top_half(src, tgt, keep_side: str, out_path: Path):
    """
    Create a single-side filtered copy of SubMesh 0 triangles so mirrored UV faces don't fight,
    apply Unity 609F UV transform v' = v * 0.5 + 0.5 (top half of tform_misc_A), and bake 1024x1024 EMIT!
    """
    # Duplicate tgt cleanly
    bpy.ops.object.select_all(action='DESELECT')
    tgt.select_set(True)
    bpy.context.view_layer.objects.active = tgt
    bpy.ops.object.duplicate()
    work = bpy.context.view_layer.objects.active
    work.name = f"BakeWork_{keep_side}"

    # Apply UV transform for slot 0 (mat_tform_misc) ONLY, and hide/remove polygons from slot 1 & 2 or opposite mirror!
    # Wait: let's inspect slot indices on tgt:
    # slot 0 = mat_tform_misc, slot 1 = mat_main, slot 2 = mat_tform_misc_extra
    uv_layer = work.data.uv_layers.active.data
    polys_to_remove = []

    # First check face centroids and UV overlaps for SubMesh 0 (material_index == 0)
    # Remove non-SubMesh0 polygons, AND for mirrored overlaps (center seam |x| < 0.02 kept, opposite side removed)
    bpy.ops.object.mode_set(mode='OBJECT')
    mesh = work.data

    # Transform UV0 on material_index == 0 to match Unity 609F: u' = u, v' = v * 0.5 + 0.5
    # Wait: in Blender V=0 is bottom, V=1 is top (exact match to Unity UV!).
    for poly in mesh.polygons:
        if poly.material_index == 0:
            for li in poly.loop_indices:
                uv = uv_layer[li].uv
                uv_layer[li].uv = (uv.x, uv.y * 0.5 + 0.5)

    # Identify mirrored pairs in SubMesh 0 via UV centroid + 3D X sign
    uv_bins = {}
    for poly in mesh.polygons:
        if poly.material_index != 0:
            continue
        uc = sum(uv_layer[li].uv.x for li in poly.loop_indices) / poly.loop_total
        vc = sum(uv_layer[li].uv.y for li in poly.loop_indices) / poly.loop_total
        key = (round(uc * 256), round(vc * 256))
        uv_bins.setdefault(key, []).append((poly.index, poly.center.x))

    drop_indices = set()
    for poly in mesh.polygons:
        if poly.material_index != 0:
            drop_indices.add(poly.index)

    for key, entries in uv_bins.items():
        if len(entries) >= 2:
            # Check if mirrored across X=0
            has_pos = any(cx > 0.03 for _, cx in entries)
            has_neg = any(cx < -0.03 for _, cx in entries)
            if has_pos and has_neg:
                for p_idx, cx in entries:
                    if keep_side == "right_pos_x" and cx < -0.01:
                        drop_indices.add(p_idx)
                    elif keep_side == "left_neg_x" and cx > 0.01:
                        drop_indices.add(p_idx)

    # Delete dropped polygons cleanly via bmesh
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    to_del = [bm.faces[i] for i in drop_indices if i < len(bm.faces)]
    bmesh.ops.delete(bm, geom=to_del, context='FACES')
    bm.to_mesh(mesh)
    bm.free()

    # Assign a single bake material with blank 1024x1024 image target
    img_bake = bpy.data.images.new(f"Bake_{keep_side}", width=1024, height=1024, alpha=False)
    img_bake.generated_color = (0.0, 0.0, 0.0, 1.0)
    mat_bake = bpy.data.materials.new(f"MatBake_{keep_side}")
    mat_bake.use_nodes = True
    nt = mat_bake.node_tree
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = img_bake
    nt.nodes.active = tex_node
    mesh.materials.clear()
    mesh.materials.append(mat_bake)
    for p in mesh.polygons:
        p.material_index = 0

    # Bake Selected (src) to Active (work) via EMIT
    bpy.ops.object.select_all(action='DESELECT')
    src.select_set(True)
    work.select_set(True)
    bpy.context.view_layer.objects.active = work

    bpy.ops.object.bake(
        type='EMIT',
        use_selected_to_active=True,
        cage_extrusion=0.015,
        max_ray_distance=0.04,
        margin=6,
    )
    img_bake.filepath_raw = str(out_path)
    img_bake.file_format = 'PNG'
    img_bake.save()
    print(f"[OK] Baked {out_path.name} (kept {len(mesh.polygons)} faces on {keep_side})")
    bpy.data.objects.remove(work, do_unlink=True)


def locate_cab_regions_uv(tgt):
    """Print exact pixel UV bboxes in 1024x1024 top-half (v'=v*0.5+0.5) for Cab Roof vs Cab Back Wall vs Windshield."""
    mesh = tgt.data
    uv_layer = mesh.uv_layers.active.data
    regions = {
        "Cab_Roof": lambda c, n: n.z > 0.75 and c.z > 0.90 and -0.92 < c.y < -0.25 and abs(c.x) < 0.36,
        "Cab_Back_Wall": lambda c, n: n.y > 0.70 and c.z > 0.45 and -0.40 < c.y < 0.05 and abs(c.x) < 0.36,
        "Windshield": lambda c, n: n.y < -0.55 and c.z > 0.65 and c.y < -0.70,
    }
    print("\n=== TRUCK UV REGION MAPPING (1024x1024 tform_misc_A coords, top half Y in 0..512) ===")
    for rname, pred in regions.items():
        us, vs = [], []
        cnt = 0
        for poly in mesh.polygons:
            if poly.material_index != 0:
                continue
            if pred(poly.center, poly.normal):
                cnt += 1
                for li in poly.loop_indices:
                    uv = uv_layer[li].uv
                    us.append(uv.x * 1024.0)
                    vs.append((1.0 - (uv.y * 0.5 + 0.5)) * 1024.0)
        if cnt:
            print(f"  {rname:16s}: {cnt:4d} polys -> px X=[{min(us):.1f}, {max(us):.1f}], Y=[{min(vs):.1f}, {max(vs):.1f}]")


def main():
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.view_settings.view_transform = 'Standard'

    tgt = import_normalized_target()
    t_bbox = get_world_bbox([tgt])
    src = import_hunyuan_glb(t_bbox)

    locate_cab_regions_uv(tgt)

    # Bake both single-side passes (viewer's left = Blender -X, viewer's right = Blender +X)
    bake_submesh0_top_half(src, tgt, "left_neg_x", OUT_DIR / "truck_sm0_1024_neg_x.png")
    bake_submesh0_top_half(src, tgt, "right_pos_x", OUT_DIR / "truck_sm0_1024_pos_x.png")


if __name__ == "__main__":
    main()

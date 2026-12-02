import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
from pathlib import Path
import numpy as np
import bpy
import bmesh
from mathutils import Matrix, Vector

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
SRC_LOW_GLB = REPO_ROOT / "3rd-party-models" / "Solus Prime" / "HY-Veh-Solus-textured.glb"
SRC_HIGH_GLB = REPO_ROOT / "3rd-party-models" / "Solus Prime" / "HY-Veh-Solus-High.glb"

OUT_TEX_DIR = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures_HY"
OUT_BLEND = REPO_ROOT / "3rd-party-models" / "Solus" / "solus_vehicle_hy_refined.blend"
OUT_FBX = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "solus_vehicle_hy_prepared.fbx"
OUT_RENDER_DIR = REPO_ROOT / "renders" / "solus_veh_hy_refined"

OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
OUT_FBX.parent.mkdir(parents=True, exist_ok=True)
OUT_RENDER_DIR.mkdir(parents=True, exist_ok=True)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def rgb_to_hsv_np(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    h = np.zeros_like(cmax)
    mask = delta > 1e-6
    mr = mask & (cmax == r)
    mg = mask & (cmax == g) & (~mr)
    mb = mask & (~mr) & (~mg)
    h[mr] = ((g[mr] - b[mr]) / delta[mr]) % 6.0
    h[mg] = ((b[mg] - r[mg]) / delta[mg]) + 2.0
    h[mb] = ((r[mb] - g[mb]) / delta[mb]) + 4.0
    h = (h / 6.0) % 1.0
    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    return h, s, cmax


def bl_img_to_np(im):
    w, h = im.size
    arr = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    return arr.reshape((h, w, 4))


def save_rgba_np(arr_u8, path):
    h_i, w_i = arr_u8.shape[:2]
    if arr_u8.ndim == 2:
        rgba = np.stack([arr_u8, arr_u8, arr_u8, np.full_like(arr_u8, 255)], axis=-1)
    elif arr_u8.shape[2] == 3:
        rgba = np.concatenate([arr_u8, np.full((h_i, w_i, 1), 255, dtype=np.uint8)], axis=-1)
    else:
        rgba = arr_u8
    im_out = bpy.data.images.new(path.name, width=w_i, height=h_i, alpha=True)
    im_out.pixels.foreach_set((rgba.astype(np.float32) / 255.0).ravel())
    im_out.filepath_raw = str(path)
    im_out.file_format = "PNG"
    im_out.save()
    bpy.data.images.remove(im_out)


def dist_point_to_segment(p, a, b):
    ab = b - a
    denom = ab.length_squared
    if denom < 1e-12:
        return (p - a).length, 0.0
    t = (p - a).dot(ab) / denom
    t_clamped = max(0.0, min(1.0, t))
    proj = a + ab * t_clamped
    return (p - proj).length, t


def remove_stray_wing_tail_struts(bm):
    """Surgically remove the exact stray needle triangles bridging wing trailing edge (Y<-0.05) to tail tip (Y>0.18)."""
    del_faces = []
    for f in bm.faces:
        ys = [v.co.y for v in f.verts]
        xs = [abs(v.co.x) for v in f.verts]
        if min(ys) < 0.05 and max(ys) > 0.18 and min(xs) > 0.20:
            del_faces.append(f)

    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    loose_edges = [e for e in bm.edges if len(e.link_faces) == 0]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    return len(del_faces)


def get_boundary_loops(bm):
    bnd_edges = set(e for e in bm.edges if len(e.link_faces) == 1)
    visited = set()
    loops = []
    for e in bnd_edges:
        if e in visited:
            continue
        stack = [e]
        visited.add(e)
        cur = []
        while stack:
            ce = stack.pop()
            cur.append(ce)
            for v in ce.verts:
                for ne in v.link_edges:
                    if ne in bnd_edges and ne not in visited:
                        visited.add(ne)
                        stack.append(ne)
        xs = [v.co.x for ce in cur for v in ce.verts]
        ys = [v.co.y for ce in cur for v in ce.verts]
        zs = [v.co.z for ce in cur for v in ce.verts]
        max_dim = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        loops.append((cur, max_dim))
    return loops


def clean_mesh_and_seal_holes(veh):
    """Weld UV-split shells, remove stray struts, clean non-manifold geometry, seal small holes (never bridging wings)."""
    bpy.context.view_layer.objects.active = veh
    veh.select_set(True)
    bpy.ops.mesh.customdata_custom_splitnormals_clear()

    bm = bmesh.new()
    bm.from_mesh(veh.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    uv_layer = bm.loops.layers.uv.active

    v_orig = len(bm.verts)
    f_orig = len(bm.faces)

    # 1. Weld UV-split vertices (eliminates 5,140 disconnected UV island shells)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0006)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Remove zero-area / degenerate faces
    degen = [f for f in bm.faces if f.calc_area() < 1e-10]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")

    # 2. Remove stray wing-to-tail diagonal struts
    strut_deleted = remove_stray_wing_tail_struts(bm)

    # 3. Clean interior non-manifold duplicate faces
    nm_faces = [f for f in bm.faces if all(len(e.link_faces) > 2 for e in f.edges)]
    if nm_faces:
        bmesh.ops.delete(bm, geom=nm_faces, context="FACES")

    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 4. Fill small pinholes + the stabilizer leading-edge & wing trailing-edge loops opened by removing the stray struts
    loops = get_boundary_loops(bm)
    fill_edges = []
    filled_loop_cnt = 0
    for edge_list, max_dim in loops:
        lverts = {v for e in edge_list for v in e.verts}
        xs = [abs(v.co.x) for v in lverts]
        ys = [v.co.y for v in lverts]
        zs = [v.co.z for v in lverts]
        is_small_hole = (max_dim < 0.03 and len(edge_list) <= 16)
        # Stabilizer leading edge (raw: |X| in [0.19, 0.36], Y in [0.07, 0.25], Z in [0.12, 0.16], edges <= 8)
        is_stab_cap = (len(edge_list) <= 8 and min(xs) > 0.18 and max(xs) < 0.37 and min(ys) > 0.06 and max(ys) < 0.26 and min(zs) > 0.11 and max(zs) < 0.17)
        # Wing trailing-edge slot (raw: |X| in [0.25, 0.38], Y in [-0.14, 0.02], Z in [0.10, 0.13], edges <= 8)
        is_wing_cap = (len(edge_list) <= 8 and min(xs) > 0.24 and max(xs) < 0.39 and min(ys) > -0.15 and max(ys) < 0.03 and min(zs) > 0.09 and max(zs) < 0.14)
        if is_small_hole or is_stab_cap or is_wing_cap:
            fill_edges.extend(edge_list)
            filled_loop_cnt += 1

    filled_count = 0
    if fill_edges:
        ret = bmesh.ops.holes_fill(bm, edges=fill_edges, sides=16)
        new_faces = ret.get("faces", [])
        filled_count = len(new_faces)
        new_face_set = set(new_faces)
        # Find a verified clean silver-grey texel from Image_0 so cap faces never stretch across UV islands!
        clean_grey_uv = None
        orig_diff = None
        if veh.data.materials and veh.data.materials[0].use_nodes:
            for n in veh.data.materials[0].node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and n.image.name == "Image_0":
                    orig_diff = n.image
                    break
        if orig_diff is not None and uv_layer:
            iw, ih = orig_diff.size
            pix = np.empty(iw * ih * 4, dtype=np.float32)
            orig_diff.pixels.foreach_get(pix)
            pix = pix.reshape((ih, iw, 4))[..., :3]
            # Search adjacent existing faces of new_faces for a clean uniform grey pixel
            for nf in new_faces:
                fc = nf.calc_center_median()
                if abs(fc.x) < 0.18:
                    continue
                for loop in nf.loops:
                    for ol in loop.vert.link_loops:
                        if ol.face not in new_face_set:
                            u, v = ol[uv_layer].uv.x, ol[uv_layer].uv.y
                            px, py = int(u * iw), int(v * ih)
                            if 3 <= px < iw - 3 and 3 <= py < ih - 3:
                                patch = pix[py-2:py+3, px-2:px+3]
                                p_mean = patch.mean(axis=(0, 1))
                                p_std = patch.std()
                                mx, mn = p_mean.max(), p_mean.min()
                                if 0.35 < mx < 0.65 and (mx - mn) < 0.06 and p_std < 0.04:
                                    clean_grey_uv = Vector((u, v))
                                    break
                    if clean_grey_uv is not None:
                        break
                if clean_grey_uv is not None:
                    break

        if uv_layer and new_faces:
            for nf in new_faces:
                fc = nf.calc_center_median()
                use_solid_grey = (clean_grey_uv is not None and abs(fc.x) > 0.18 and fc.y > -0.15)
                for idx, loop in enumerate(nf.loops):
                    if use_solid_grey:
                        off = 0.0004 * (idx % 3)
                        loop[uv_layer].uv = Vector((clean_grey_uv.x + off, clean_grey_uv.y + off))
                    else:
                        cand_uvs = [ol[uv_layer].uv.copy() for ol in loop.vert.link_loops if ol.face not in new_face_set]
                        if cand_uvs:
                            loop[uv_layer].uv = cand_uvs[0]

    loose_edges = [e for e in bm.edges if len(e.link_faces) == 0]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True

    bnd_after = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    nm_after = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    v_final = len(bm.verts)
    f_final = len(bm.faces)

    bm.to_mesh(veh.data)
    bm.free()

    veh.data.use_auto_smooth = True
    veh.data.auto_smooth_angle = math.radians(40.0)
    veh.data.update()

    print(f"[✓] Mesh cleanup: verts {v_orig}->{v_final}, faces {f_orig}->{f_final}, "
          f"struts_deleted={strut_deleted}, holes_filled={filled_loop_cnt} ({filled_count} faces), "
          f"bnd_remaining={bnd_after}, non_manifold={nm_after}")
    return veh


def get_bbox_center(obj):
    coords = [obj.matrix_world @ v.co for v in obj.data.vertices]
    xs = [c.x for c in coords]
    ys = [c.y for c in coords]
    zs = [c.z for c in coords]
    return Vector((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), 0.5 * (min(zs) + max(zs))))


def build_selective_patched_textures(veh_low):
    """Preserve crisp 1:1 native BaseColor, and selectively patch cockpit cheek bleed using aligned High-Poly bake."""
    S = 2048
    orig_mat = veh_low.data.materials[0]
    orig_diff = orig_orm = orig_nm = None
    for n in orig_mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            if n.image.name == "Image_0":
                orig_diff = n.image
            elif n.image.name == "Image_1":
                orig_orm = n.image
            elif n.image.name == "Image_2":
                orig_nm = n.image

    assert orig_diff is not None and orig_orm is not None and orig_nm is not None

    def get_scaled_np(im, size=S):
        if im.size[0] != size or im.size[1] != size:
            cp = im.copy()
            cp.scale(size, size)
            arr = bl_img_to_np(cp)[..., :3]
            bpy.data.images.remove(cp)
            return arr
        return bl_img_to_np(im)[..., :3]

    low_diff_np = get_scaled_np(orig_diff, S)
    orm_np = get_scaled_np(orig_orm, S)
    nm_np = get_scaled_np(orig_nm, S)

    # Import highpoly and ALIGN its bbox center precisely to veh_low!
    existing_objs = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(SRC_HIGH_GLB))
    high_objs = [o for o in bpy.data.objects if o not in existing_objs and o.type == "MESH"]
    assert len(high_objs) >= 1
    high_obj = high_objs[0]
    bpy.ops.object.select_all(action="DESELECT")
    high_obj.select_set(True)
    bpy.context.view_layer.objects.active = high_obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    c_low = get_bbox_center(veh_low)
    c_high = get_bbox_center(high_obj)
    align_delta = c_low - c_high
    high_obj.data.transform(Matrix.Translation(align_delta))
    high_obj.data.update()
    print(f"[✓] Aligned HighPoly to LowPoly by delta=({align_delta.x:+.5f}, {align_delta.y:+.5f}, {align_delta.z:+.5f})")

    # Remove struts on highpoly too
    bm_h = bmesh.new()
    bm_h.from_mesh(high_obj.data)
    bm_h.verts.ensure_lookup_table()
    remove_stray_wing_tail_struts(bm_h)
    bm_h.to_mesh(high_obj.data)
    bm_h.free()

    # Also build a spatial mask texture on a duplicate/material or bake ONLY the cheek-region faces!
    # Even cleaner: assign material slot 1 to cheek faces on a temporary copy of veh_low, or bake full aligned & only blend cheek region!
    # Let's bake full aligned BaseColor AND create a UV mask for the cockpit-cheek bleed zone:
    # Cockpit cheek zone in raw coords: 0.12 <= |X| <= 0.25, -0.20 <= Y <= +0.04, Z >= 0.08, normal.z > 0.2
    cheek_mask_img = bpy.data.images.new("CheekMask", width=S, height=S, alpha=False)
    cheek_mask_img.pixels.foreach_set(np.zeros(S * S * 4, dtype=np.float32))

    # Paint a white UV mask onto cheek_mask_img via Blender vertex/material emit bake on a temp copy of veh_low!
    tmp_low = veh_low.copy()
    tmp_low.data = veh_low.data.copy()
    bpy.context.collection.objects.link(tmp_low)

    mat_black = bpy.data.materials.new("MaskBlack")
    mat_black.use_nodes = True
    mat_black.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
    mat_black.node_tree.nodes["Principled BSDF"].inputs["Emission"].default_value = (0, 0, 0, 1) if "Emission" in mat_black.node_tree.nodes["Principled BSDF"].inputs else (0, 0, 0, 1)

    mat_white = bpy.data.materials.new("MaskWhite")
    mat_white.use_nodes = True
    nt_w = mat_white.node_tree
    nt_w.nodes.clear()
    ow = nt_w.nodes.new("ShaderNodeOutputMaterial")
    ew = nt_w.nodes.new("ShaderNodeEmission")
    ew.inputs["Color"].default_value = (1, 1, 1, 1)
    nt_w.links.new(ew.outputs["Emission"], ow.inputs["Surface"])

    # Assign white to cheek-bleed faces on tmp_low
    mat_black2 = bpy.data.materials.new("MaskBlackEmit")
    mat_black2.use_nodes = True
    nt_b = mat_black2.node_tree
    nt_b.nodes.clear()
    ob = nt_b.nodes.new("ShaderNodeOutputMaterial")
    eb = nt_b.nodes.new("ShaderNodeEmission")
    eb.inputs["Color"].default_value = (0, 0, 0, 1)
    nt_b.links.new(eb.outputs["Emission"], ob.inputs["Surface"])

    tmp_low.data.materials.clear()
    tmp_low.data.materials.append(mat_black2)
    tmp_low.data.materials.append(mat_white)

    # Mark polygons in the cockpit cheek bleed area: 0.13 <= |X| <= 0.25, -0.14 <= Y <= +0.05, Z >= 0.09
    cheek_poly_cnt = 0
    for p in tmp_low.data.polygons:
        pc = p.center
        if 0.13 <= abs(pc.x) <= 0.25 and -0.14 <= pc.y <= 0.05 and pc.z >= 0.09 and p.normal.z > 0.15:
            p.material_index = 1
            cheek_poly_cnt += 1
        else:
            p.material_index = 0

    # Bake CheekMask via EMIT on tmp_low itself
    tex_m0 = nt_b.nodes.new("ShaderNodeTexImage")
    tex_m0.image = cheek_mask_img
    nt_b.nodes.active = tex_m0
    tex_m1 = nt_w.nodes.new("ShaderNodeTexImage")
    tex_m1.image = cheek_mask_img
    nt_w.nodes.active = tex_m1

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True

    bpy.ops.object.select_all(action="DESELECT")
    tmp_low.select_set(True)
    bpy.context.view_layer.objects.active = tmp_low
    bpy.ops.object.bake(type="EMIT")
    cheek_mask_np = bl_img_to_np(cheek_mask_img)[..., 0:1]
    bpy.data.objects.remove(tmp_low, do_unlink=True)
    bpy.data.images.remove(cheek_mask_img)
    bpy.data.materials.remove(mat_black)
    bpy.data.materials.remove(mat_black2)
    bpy.data.materials.remove(mat_white)
    print(f"[✓] Built cockpit cheek UV mask from {cheek_poly_cnt} faces (coverage={100.0*cheek_mask_np.mean():.2f}%)")

    # Now bake aligned HighPoly BaseColor -> BakeHighAligned
    h_mat = high_obj.data.materials[0]
    h_base = None
    for n in h_mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image and n.image.colorspace_settings.name == "sRGB":
            h_base = n.image
            break
    assert h_base is not None

    bake_img = bpy.data.images.new("BakeHighAligned", width=S, height=S, alpha=True)
    bake_img.pixels.foreach_set(np.zeros(S * S * 4, dtype=np.float32))

    tmp_h_mat = bpy.data.materials.new("TmpHighEmit")
    tmp_h_mat.use_nodes = True
    nt_h = tmp_h_mat.node_tree
    nt_h.nodes.clear()
    out_h = nt_h.nodes.new("ShaderNodeOutputMaterial")
    emi_h = nt_h.nodes.new("ShaderNodeEmission")
    tex_h = nt_h.nodes.new("ShaderNodeTexImage")
    tex_h.image = h_base
    nt_h.links.new(tex_h.outputs["Color"], emi_h.inputs["Color"])
    nt_h.links.new(emi_h.outputs["Emission"], out_h.inputs["Surface"])
    high_obj.data.materials.clear()
    high_obj.data.materials.append(tmp_h_mat)

    tmp_l_mat = bpy.data.materials.new("TmpLowTarget")
    tmp_l_mat.use_nodes = True
    nt_l = tmp_l_mat.node_tree
    tex_l = nt_l.nodes.new("ShaderNodeTexImage")
    tex_l.image = bake_img
    nt_l.nodes.active = tex_l
    veh_low.data.materials.clear()
    veh_low.data.materials.append(tmp_l_mat)

    scene.render.bake.use_selected_to_active = True
    scene.render.bake.cage_extrusion = 0.008
    scene.render.bake.max_ray_distance = 0.015
    scene.render.bake.margin = 6
    scene.render.bake.use_clear = True

    bpy.ops.object.select_all(action="DESELECT")
    high_obj.select_set(True)
    veh_low.select_set(True)
    bpy.context.view_layer.objects.active = veh_low
    bpy.ops.object.bake(type="EMIT")

    baked_rgba = bl_img_to_np(bake_img)
    alpha_mask = (baked_rgba[..., 3:4] > 0.5).astype(np.float32)

    # Blend aligned HighPoly bake ONLY in the cockpit cheek mask where ray succeeded
    patch_w = np.clip(cheek_mask_np * alpha_mask, 0.0, 1.0)
    diff_raw = low_diff_np * (1.0 - patch_w) + baked_rgba[..., :3] * patch_w
    print(f"[✓] Selectively patched cockpit cheek bleed from aligned HighPoly ({100.0*patch_w.mean():.2f}% pixels updated)")

    bpy.data.objects.remove(high_obj, do_unlink=True)
    bpy.data.images.remove(bake_img)
    bpy.data.materials.remove(tmp_h_mat)
    bpy.data.materials.remove(tmp_l_mat)

    return diff_raw, orm_np, nm_np


def build_kabam_pbr_textures(diff_raw, orm_np, nm_np):
    """Build TFTF-compliant 2048x2048 Diffuse, KabamNM, RAOE + Cycles preview maps."""
    S = 2048
    rgb = np.clip(diff_raw, 0.0, 1.0)
    h, s, v = rgb_to_hsv_np(rgb)

    # Gentle albedo lift preserving crisp dark panel lines (v < 0.09)
    line_keep = smoothstep(0.05, 0.14, v)
    lifted = np.power(np.clip(rgb, 1e-4, 1.0), 0.85)
    rgb_cal = rgb * (1.0 - line_keep[..., None]) + lifted * line_keep[..., None]

    h2, s2, v2 = rgb_to_hsv_np(rgb_cal)
    w_purple = smoothstep(0.68, 0.74, h2) * (1.0 - smoothstep(0.86, 0.92, h2)) * smoothstep(0.18, 0.30, s2)
    w_gold = smoothstep(0.06, 0.10, h2) * (1.0 - smoothstep(0.17, 0.22, h2)) * smoothstep(0.35, 0.50, s2) * smoothstep(0.30, 0.50, v2)
    w_silver = (1.0 - smoothstep(0.10, 0.22, s2)) * smoothstep(0.38, 0.58, v2)
    w_dark_mech = (1.0 - smoothstep(0.12, 0.24, s2)) * (1.0 - smoothstep(0.32, 0.48, v2)) * smoothstep(0.08, 0.16, v2)

    rgb_cal = np.clip(rgb_cal * (1.0 + 0.05 * w_purple[..., None] + 0.07 * w_silver[..., None]), 0.0, 1.0)

    # KabamNM Blue = Per-pixel Metallic (purple armor NM.B=0 per Section 8.5 & 11.20)
    hy_metal = np.clip(orm_np[..., 2], 0.0, 1.0)
    hy_rough = np.clip(orm_np[..., 1], 0.0, 1.0)

    metal = np.full((S, S), 0.06, dtype=np.float32)
    metal = metal * (1.0 - w_purple) + 0.0 * w_purple
    metal = metal * (1.0 - w_gold) + 0.05 * w_gold
    metal = metal * (1.0 - w_silver) + np.clip(0.10 + 0.08 * hy_metal, 0.10, 0.18) * w_silver
    metal = metal * (1.0 - w_dark_mech) + np.clip(0.26 + 0.14 * hy_metal, 0.24, 0.38) * w_dark_mech

    # RAOE.R = Aerospace satin-matte roughness (avoiding wet plastic)
    rough = np.clip(0.42 + 0.34 * hy_rough, 0.44, 0.78)
    rough = rough * (1.0 - w_purple) + np.clip(0.44 + 0.20 * hy_rough, 0.46, 0.66) * w_purple
    rough = rough * (1.0 - w_silver) + np.clip(0.38 + 0.22 * hy_rough, 0.40, 0.62) * w_silver
    rough = rough * (1.0 - w_gold) + 0.36 * w_gold
    rough = rough * (1.0 - w_dark_mech) + np.clip(0.56 + 0.22 * hy_rough, 0.56, 0.80) * w_dark_mech

    # RAOE.B = Warm gold energy vents / thruster cores (moderate cap <= 125 to preserve rich golden hue without neon blowout)
    w_glow = w_gold * smoothstep(0.64, 0.84, v2)
    emis_luma = np.clip(w_glow * 120.0, 0, 125).astype(np.uint8)

    diff_path = OUT_TEX_DIR / "cha_solus_veh_hy_Diffuse.png"
    save_rgba_np(np.clip(rgb_cal * 255.0, 0, 255).astype(np.uint8), diff_path)

    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    kabam_nm[..., 0] = np.clip(nm_np[..., 0] * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 1] = np.clip(nm_np[..., 1] * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 2] = np.clip(metal * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 3] = 255
    nm_path = OUT_TEX_DIR / "cha_solus_veh_hy_KabamNM.png"
    save_rgba_np(kabam_nm, nm_path)

    nm_unity = np.zeros((S, S, 4), dtype=np.uint8)
    nm_unity[..., :3] = np.clip(nm_np * 255.0, 0, 255).astype(np.uint8)
    nm_unity[..., 3] = 255
    nm_unity_path = OUT_TEX_DIR / "cha_solus_veh_hy_Normal_unity.png"
    save_rgba_np(nm_unity, nm_unity_path)

    raoe = np.zeros((S, S, 4), dtype=np.uint8)
    raoe[..., 0] = np.clip(rough * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 1] = 235
    raoe[..., 2] = emis_luma
    raoe[..., 3] = 255
    raoe_path = OUT_TEX_DIR / "cha_solus_veh_hy_RAOE.png"
    save_rgba_np(raoe, raoe_path)

    met_path = OUT_TEX_DIR / "cha_solus_veh_hy_Metallic.png"
    rgh_path = OUT_TEX_DIR / "cha_solus_veh_hy_Roughness.png"
    emi_path = OUT_TEX_DIR / "cha_solus_veh_hy_Emissive.png"
    save_rgba_np(kabam_nm[..., 2], met_path)
    save_rgba_np(raoe[..., 0], rgh_path)
    emi_rgb = np.zeros((S, S, 3), dtype=np.uint8)
    emi_rgb[..., 0] = np.clip(w_glow * 240.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 1] = np.clip(w_glow * 180.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 2] = np.clip(w_glow * 24.0, 0, 255).astype(np.uint8)
    save_rgba_np(emi_rgb, emi_path)

    print(f"[✓] Generated 2048x2048 Kabam PBR textures in {OUT_TEX_DIR}")
    return diff_path, nm_unity_path, met_path, rgh_path, emi_path


def make_cycles_material(diff_path, nm_unity_path, met_path, rgh_path, emi_path):
    mat = bpy.data.materials.new("cha_solus_veh_hy_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def add_tex(path, colorspace="sRGB"):
        n = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(str(path), check_existing=True)
        im.colorspace_settings.name = colorspace
        n.image = im
        return n

    nt.links.new(add_tex(diff_path, "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(add_tex(met_path, "Non-Color").outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(add_tex(rgh_path, "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])

    nm_node = nt.nodes.new("ShaderNodeNormalMap")
    nm_node.inputs["Strength"].default_value = 1.0
    nt.links.new(add_tex(nm_unity_path, "Non-Color").outputs["Color"], nm_node.inputs["Color"])
    nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])

    t_emi = add_tex(emi_path, "sRGB")
    if "Emission" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = 0.65
    elif "Emission Color" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.65
    return mat


def remove_hallucinated_ventral_fins_scaled(veh):
    """Remove the 2D-hallucinated downward/L-bent rear ventral fins (1.75<=|X|<=2.75, Y<-3.15, Z<1.28) and seal cleanly."""
    bm = bmesh.new()
    bm.from_mesh(veh.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    uv_layer = bm.loops.layers.uv.active

    # Find a verified clean grey-silver texel from Diffuse for the sealed underside cap
    clean_grey_uv = Vector((0.5, 0.5))
    if veh.data.materials and veh.data.materials[0].use_nodes:
        for n in veh.data.materials[0].node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image and ("Diffuse" in n.image.name or "Image_0" in n.image.name):
                im = n.image
                iw, ih = im.size
                pix = np.empty(iw * ih * 4, dtype=np.float32)
                im.pixels.foreach_get(pix)
                pix = pix.reshape((ih, iw, 4))[..., :3]
                # Sample from existing faces just above the cut (1.80<=|X|<=2.60, Y<-3.20, 1.32<=Z<=1.42)
                for f in bm.faces:
                    fc = f.calc_center_median()
                    if 1.80 <= abs(fc.x) <= 2.60 and fc.y < -3.20 and 1.32 <= fc.z <= 1.42:
                        u = sum(l[uv_layer].uv.x for l in f.loops) / len(f.loops)
                        v = sum(l[uv_layer].uv.y for l in f.loops) / len(f.loops)
                        px, py = int(u * iw), int(v * ih)
                        if 3 <= px < iw - 3 and 3 <= py < ih - 3:
                            patch = pix[py-2:py+3, px-2:px+3]
                            pm = patch.mean(axis=(0, 1))
                            if 0.30 < pm.max() < 0.65 and (pm.max() - pm.min()) < 0.08 and patch.std() < 0.04:
                                clean_grey_uv = Vector((u, v))
                                break
                break

    del_faces = []
    for f in bm.faces:
        # Delete any face that has a vertex in the ventral fin zone (1.78<=|X|<=2.75, Y<-3.15, Z<1.26)
        # while staying strictly bounded inside the ventral fin envelope (|X|<=2.85, Z<=1.38)
        in_vf = any(1.78 <= abs(v.co.x) <= 2.75 and v.co.y < -3.15 and v.co.z < 1.26 for v in f.verts)
        in_env = all(abs(v.co.x) <= 2.85 and v.co.y < -2.90 and v.co.z <= 1.38 for v in f.verts)
        if in_vf and in_env:
            del_faces.append(f)

    # Track existing boundary edges before cut so we ONLY fill the newly created cut seam!
    pre_bnd = {e for e in bm.edges if len(e.link_faces) == 1}
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")

    loose_edges = [e for e in bm.edges if len(e.link_faces) == 0]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    bm.edges.ensure_lookup_table()
    new_bnd = [e for e in bm.edges if len(e.link_faces) == 1 and e not in pre_bnd]
    filled_cnt = 0
    if new_bnd:
        ret = bmesh.ops.holes_fill(bm, edges=new_bnd, sides=64)
        new_faces = ret.get("faces", [])
        filled_cnt = len(new_faces)
        if uv_layer and new_faces:
            for nf in new_faces:
                for idx, loop in enumerate(nf.loops):
                    off = 0.0004 * (idx % 3)
                    loop[uv_layer].uv = Vector((clean_grey_uv.x + off, clean_grey_uv.y + off))

    # Also seal the 2 symmetrical side canopy-to-intake gaps (1.02<=|X|<=1.25, Y in [0.10,1.15], Z>=1.84)
    bm.edges.ensure_lookup_table()
    side_gaps_sealed = 0
    for edge_list, _dim in get_boundary_loops(bm):
        lverts = {v for e in edge_list for v in e.verts}
        xs = [abs(v.co.x) for v in lverts]
        ys = [v.co.y for v in lverts]
        zs = [v.co.z for v in lverts]
        if (
            len(edge_list) <= 14
            and min(xs) >= 1.00 and max(xs) <= 1.28
            and min(ys) >= 0.08 and max(ys) <= 1.18
            and min(zs) >= 1.82
        ):
            ret_g = bmesh.ops.holes_fill(bm, edges=edge_list, sides=16)
            g_faces = ret_g.get("faces", [])
            side_gaps_sealed += len(g_faces)
            if uv_layer and g_faces:
                for nf in g_faces:
                    for idx, loop in enumerate(nf.loops):
                        off = 0.0004 * (idx % 3)
                        loop[uv_layer].uv = Vector((clean_grey_uv.x + off, clean_grey_uv.y + off))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True

    bm.to_mesh(veh.data)
    bm.free()
    veh.data.update()
    print(f"[✓] Removed hallucinated ventral fins: deleted={len(del_faces)} faces, sealed={filled_cnt} faces, side_canopy_gaps_sealed={side_gaps_sealed}")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(SRC_LOW_GLB))

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    assert len(meshes) == 1, f"Expected 1 vehicle mesh, got {len(meshes)}"
    veh = meshes[0]
    bpy.context.view_layer.objects.active = veh
    veh.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Step 1 & 2: Weld UV-split shells, remove stray wing-tail struts, seal small holes (no wing bridging!)
    veh = clean_mesh_and_seal_holes(veh)

    # Step 3: Preserve crisp native BaseColor + selectively patch cockpit cheek bleed from aligned HighPoly + Kabam PBR
    diff_raw, orm_np, nm_np = build_selective_patched_textures(veh)
    diff_p, nm_u_p, met_p, rgh_p, emi_p = build_kabam_pbr_textures(diff_raw, orm_np, nm_np)

    # Step 4: Orient nose toward +Y (Unity +Z forward!), uniform scale to 10.80m (Windblade-matched), ground at Z=0.20
    ys = [v.co.y for v in veh.data.vertices]
    orig_len = max(ys) - min(ys)
    scale_f = 10.80 / orig_len
    veh.data.transform(Matrix.Scale(scale_f, 4) @ Matrix.Rotation(math.pi, 4, "Z"))
    xs = [v.co.x for v in veh.data.vertices]
    ys = [v.co.y for v in veh.data.vertices]
    zs = [v.co.z for v in veh.data.vertices]
    dx = -0.5 * (min(xs) + max(xs))
    dy = -0.5 * (min(ys) + max(ys))
    dz = 0.20 - min(zs)
    veh.data.transform(Matrix.Translation((dx, dy, dz)))
    veh.data.update()

    mat_veh = make_cycles_material(diff_p, nm_u_p, met_p, rgh_p, emi_p)
    veh.data.materials.clear()
    veh.data.materials.append(mat_veh)
    veh.name = "cha_solus_gs_01"
    veh.data.name = "cha_solus_gs_01"

    # Remove the 2D-hallucinated downward/L-bent rear ventral fins & seal cut plane + side canopy gaps cleanly
    remove_hallucinated_ventral_fins_scaled(veh)

    # Compact chunky jet footprint from 10.80m -> 7.00m (0.65x) so transform stays crisp & proportionate
    jet_shrink = 7.00 / 10.80
    veh.data.transform(Matrix.Scale(jet_shrink, 4))
    zs_post = [v.co.z for v in veh.data.vertices]
    veh.data.transform(Matrix.Translation((0.0, 0.0, 0.20 - min(zs_post))))
    veh.data.update()

    xs = [v.co.x for v in veh.data.vertices]
    ys = [v.co.y for v in veh.data.vertices]
    zs = [v.co.z for v in veh.data.vertices]
    print(f"[✓] Final Geometry: verts={len(veh.data.vertices)}, polys={len(veh.data.polygons)}")
    print(f"    BBox X=[{min(xs):+.3f},{max(xs):+.3f}] (W={max(xs)-min(xs):.3f}m), "
          f"Y=[{min(ys):+.3f},{max(ys):+.3f}] (L={max(ys)-min(ys):.3f}m), "
          f"Z=[{min(zs):+.3f},{max(zs):+.3f}] (H={max(zs)-min(zs):.3f}m)")

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))

    bpy.ops.object.select_all(action="DESELECT")
    veh.select_set(True)
    bpy.context.view_layer.objects.active = veh
    bpy.ops.export_scene.fbx(
        filepath=str(OUT_FBX),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False,
        object_types={"MESH"},
        use_mesh_modifiers=False,
        mesh_smooth_type="FACE",
    )
    print(f"[✓] Saved blend -> {OUT_BLEND} & FBX -> {OUT_FBX}")

    # Render 5 studio views (nose at +Y!)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 768
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("StudioHY")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.14, 0.15, 0.19, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.85

    for name, loc, rot, energy in [
        ("Key",   (6,  8, 10),  (math.radians(52), 0, math.radians(142)), 4.0),
        ("Fill",  (-8, 5,  6),  (math.radians(58), 0, math.radians(-125)), 2.0),
        ("Rim",   (0, -9,  7),  (math.radians(50), 0, math.radians(0)),   2.5),
        ("Under", (0,  0, -10), (math.radians(180), 0, 0),                2.2),
    ]:
        ld = bpy.data.lights.new(name, type="SUN")
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 50
    cam = bpy.data.objects.new("Cam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    mid_z = 0.5 * (min(zs) + max(zs))
    c = Vector((0.0, 0.0, mid_z))
    dist = 17.5
    views = [
        ("34_front", (dist * 0.72,  dist * 0.72, mid_z + dist * 0.36)),
        ("top",      (0.0,          0.02,        mid_z + dist * 1.15)),
        ("side",     (dist * 1.02,  0.0,         mid_z + dist * 0.12)),
        ("34_back",  (-dist * 0.72, -dist * 0.72, mid_z + dist * 0.36)),
        ("bottom",   (0.0,          0.02,        mid_z - dist * 1.15)),
    ]
    for vname, pos in views:
        cam.location = Vector(pos)
        d = c - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(OUT_RENDER_DIR / f"solus_veh_hy_{vname}.png")
        bpy.ops.render.render(write_still=True)

    # Close-up render matching user's stabilizer & wing trailing edge inspection angle
    cam.location = Vector((7.5, -0.4, 2.35))
    cam.rotation_euler = (Vector((2.7, -3.3, 1.55)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(OUT_RENDER_DIR / "solus_veh_hy_tail_closeup.png")
    bpy.ops.render.render(write_still=True)

    print(f"[✓] Rendered 6 refined views (incl. tail_closeup) in {OUT_RENDER_DIR}")


if __name__ == "__main__":
    main()

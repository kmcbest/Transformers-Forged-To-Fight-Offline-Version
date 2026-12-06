import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import math
from pathlib import Path
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix

REPO = Path(r"E:\Agent\TFTF-blender")
HI_GLB = REPO / "3rd-party-models" / "Solus Prime" / "HY-Solus-Veh-new-high.glb"
UV_GLB = REPO / "3rd-party-models" / "Solus Prime" / "HY-Solus-Veh-new-UV.glb"
REF_DIR = REPO / "groundbuild-models" / "solus-prime" / "windblade_ref"
WB_BLEND = REF_DIR / "windblade_base.blend"

OUT_TEX_DIR = REPO / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures_VehV2"
OUT_FBX = REPO / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "solus_vehicle_v2_rigged.fbx"
OUT_BLEND = REPO / "3rd-party-models" / "Solus Prime" / "veh-new" / "solus_vehicle_v2_baked.blend"
OUT_RENDERS = REPO / "renders" / "solus_veh_v2"

OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
OUT_RENDERS.mkdir(parents=True, exist_ok=True)

S = 2048  # 2K Kabam PBR maps


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hsv_to_rgb_np(h, s, v):
    h6 = (h % 1.0) * 6.0
    i = np.floor(h6).astype(np.int32) % 6
    f = h6 - np.floor(h6)
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    r = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [v, q, p, p, t, v])
    g = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [t, v, v, q, p, p])
    b = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1).astype(np.float32)


def rgb_to_hsv_np(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    h = np.zeros_like(cmax)
    mask = delta > 1e-6
    r_m = mask & (cmax == r)
    g_m = mask & (cmax == g) & (~r_m)
    b_m = mask & (~r_m) & (~g_m)
    h[r_m] = ((g[r_m] - b[r_m]) / delta[r_m]) % 6.0
    h[g_m] = (b[g_m] - r[g_m]) / delta[g_m] + 2.0
    h[b_m] = (r[b_m] - g[b_m]) / delta[b_m] + 4.0
    h = (h / 6.0) % 1.0
    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    return h, s, cmax


def mesh_bbox(obj):
    cs = [v.co for v in obj.data.vertices]
    mn = Vector((min(c.x for c in cs), min(c.y for c in cs), min(c.z for c in cs)))
    mx = Vector((max(c.x for c in cs), max(c.y for c in cs), max(c.z for c in cs)))
    return mn, mx, (mn + mx) * 0.5, mx - mn


def img_to_np(im):
    w, h = im.size[0], im.size[1]
    arr = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    return arr.reshape((h, w, 4))


def save_np_png(arr, path: Path, colorspace="sRGB", is_rgb=False):
    h, w = arr.shape[0], arr.shape[1]
    im = bpy.data.images.new(path.stem, width=w, height=h, alpha=(not is_rgb))
    im.colorspace_settings.name = colorspace
    if arr.shape[2] == 3:
        rgba = np.ones((h, w, 4), dtype=np.float32)
        rgba[..., :3] = np.clip(arr, 0.0, 1.0)
    else:
        rgba = np.clip(arr, 0.0, 1.0)
    im.pixels.foreach_set(rgba.reshape(-1))
    im.filepath_raw = str(path)
    im.file_format = "PNG"
    bpy.context.scene.render.image_settings.color_mode = "RGB" if is_rgb else "RGBA"
    im.save()
    bpy.data.images.remove(im)


P_U2B = np.array([
    [-1.0, 0.0, 0.0, 0.0],
    [ 0.0, 0.0,-1.0, 0.0],
    [ 0.0, 1.0, 0.0, 0.0],
    [ 0.0, 0.0, 0.0, 1.0],
], dtype=np.float64)


def u2b_pt(p):
    return Vector((-float(p[0]), -float(p[2]), float(p[1])))


def u2b_mat4(m_unity):
    m = np.array(m_unity, dtype=np.float64)
    return Matrix((P_U2B @ m @ P_U2B.T).tolist())


def create_armature_from_bones_json(json_path: Path, arm_name: str, bone_len: float = 0.45):
    with open(json_path, "r", encoding="utf-8") as f:
        bdata = json.load(f)
    bones_list = bdata["bones"]
    by_name = {b["name"]: b for b in bones_list}
    arm_d = bpy.data.armatures.new(arm_name + "_Data")
    arm_o = bpy.data.objects.new(arm_name, arm_d)
    bpy.context.collection.objects.link(arm_o)
    bpy.context.view_layer.objects.active = arm_o
    bpy.ops.object.mode_set(mode="EDIT")

    ebones = {}
    children_map = {b["name"]: [] for b in bones_list}
    for b in bones_list:
        p = b.get("parent")
        if p in children_map:
            children_map[p].append(b["name"])

    for b in bones_list:
        eb = arm_d.edit_bones.new(b["name"])
        m_b = u2b_mat4(b["inv_bindpose_4x4"])
        head = m_b.to_translation()
        eb.head = head
        ch_names = children_map[b["name"]]
        if len(ch_names) == 1:
            ch_pos = u2b_pt(by_name[ch_names[0]]["unity_bindpose_pos"])
            if (ch_pos - head).length > 0.02:
                eb.tail = ch_pos
            else:
                eb.tail = head + Vector((0, 0, bone_len))
        elif len(ch_names) > 1:
            avg = sum((u2b_pt(by_name[c]["unity_bindpose_pos"]) for c in ch_names), Vector((0, 0, 0))) / len(ch_names)
            if (avg - head).length > 0.02:
                eb.tail = avg
            else:
                eb.tail = head + Vector((0, 0, bone_len))
        else:
            eb.tail = head + (m_b.to_3x3() @ Vector((0, bone_len, 0)))
            if (eb.tail - eb.head).length < 0.02:
                eb.tail = head + Vector((0, 0, bone_len))
        ebones[b["name"]] = eb

    for b in bones_list:
        p = b.get("parent")
        if p in ebones:
            ebones[b["name"]].parent = ebones[p]
            ebones[b["name"]].use_connect = False

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_o, bdata


def main():
    print("=== [SolusPrime Veh V2] High-to-Low 2K Bake + Canopy Split + Windblade 27-Bone Rig ===")
    bpy.ops.wm.read_factory_settings(use_empty=True)

    force_bake = "--force-bake" in sys.argv
    required_tex = [
        OUT_TEX_DIR / "cha_solus_veh_v2_Diffuse.png",
        OUT_TEX_DIR / "cha_solus_veh_v2_KabamNM.png",
        OUT_TEX_DIR / "cha_solus_veh_v2_Normal_unity.png",
        OUT_TEX_DIR / "cha_solus_veh_v2_RAOE.png",
        OUT_TEX_DIR / "cha_solus_veh_v2_Emissive.png",
    ]
    need_bake = force_bake or not all(p.exists() for p in required_tex)

    hi = None
    if need_bake:
        # 1. Import HighPoly (2M tris + 3x4K textures) and LowPoly (21k tris + clean Hunyuan UV)
        bpy.ops.import_scene.gltf(filepath=str(HI_GLB))
        hi = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.vertices))
        hi.name = "SolusVeh_HighPoly"
        bpy.context.view_layer.objects.active = hi
        hi.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        hi.select_set(False)

        # Identify HighPoly 4K images from its material
        hi_mat = hi.data.materials[0]
        hi_nt = hi_mat.node_tree
        img_diff, img_orm, img_nm = None, None, None
        for n in hi_nt.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                if n.image.colorspace_settings.name == "sRGB":
                    img_diff = n.image
                else:
                    linked_to = [lk.to_node.type for out in n.outputs for lk in out.links]
                    if "NORMAL_MAP" in linked_to:
                        img_nm = n.image
                    elif "SEPARATE_COLOR" in linked_to or "SEPARATE_RGB" in linked_to:
                        img_orm = n.image
        all_imgs = [im for im in bpy.data.images if im.size[0] >= 1024]
        if img_diff is None and len(all_imgs) >= 1:
            img_diff = all_imgs[0]
        if img_orm is None and len(all_imgs) >= 2:
            img_orm = all_imgs[1]
        if img_nm is None and len(all_imgs) >= 3:
            img_nm = all_imgs[2]
        print(f"[*] HighPoly 4K maps: diff={img_diff.name}, orm={img_orm.name}, nm={img_nm.name}")

    bpy.ops.import_scene.gltf(filepath=str(UV_GLB))
    lo_cands = [o for o in bpy.data.objects if o.type == "MESH" and o != hi]
    lo = max(lo_cands, key=lambda o: len(o.data.vertices))
    lo.name = "cha_solus_gs_vehicle_v2"
    bpy.context.view_layer.objects.active = lo
    lo.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo.select_set(False)

    if need_bake:
        # Align LowPoly bbox center strictly to HighPoly bbox center (eliminates 0.0195 Y drift!)
        _, _, hi_c, hi_s = mesh_bbox(hi)
        _, _, lo_c, lo_s = mesh_bbox(lo)
        delta = hi_c - lo_c
        for v in lo.data.vertices:
            v.co += delta
        lo.data.update()
        print(f"[*] Aligned LowPoly to HighPoly center: delta={tuple(round(v,5) for v in delta)}, hi_size={tuple(round(v,4) for v in hi_s)}, lo_size={tuple(round(v,4) for v in lo_s)}")

    # Weld UV-seam split vertices & seal ALL open boundary holes (watertight!) while preserving per-loop UVs
    bm = bmesh.new()
    bm.from_mesh(lo.data)
    uv_lay = bm.loops.layers.uv.active
    b_raw = sum(1 for e in bm.edges if e.is_boundary)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    b_edges = [e for e in bm.edges if e.is_boundary]
    b_before = len(b_edges)
    if b_edges:
        orig_faces = set(bm.faces)
        bmesh.ops.holes_fill(bm, edges=b_edges, sides=64)
        new_faces = [f for f in bm.faces if f not in orig_faces]
        # Copy UV from an adjacent original face sharing each vertex so filled caps inherit exact local texture!
        if uv_lay is not None and new_faces:
            for f in new_faces:
                for lp in f.loops:
                    copied = False
                    for adj_lp in lp.vert.link_loops:
                        if adj_lp.face in orig_faces:
                            lp[uv_lay].uv = adj_lp[uv_lay].uv.copy()
                            copied = True
                            break
                    if not copied:
                        lp[uv_lay].uv = Vector((0.5, 0.5))
        if new_faces:
            bmesh.ops.triangulate(bm, faces=new_faces)
    b_after = sum(1 for e in bm.edges if e.is_boundary)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(lo.data)
    bm.free()
    lo.data.use_auto_smooth = True
    lo.data.auto_smooth_angle = math.radians(45.0)
    lo.data.update()
    print(f"[✓] Watertight Hole Seal: raw_boundary={b_raw} -> welded_holes={b_before} -> after_fill={b_after} (faces={len(lo.data.polygons)})")

    if not need_bake:
        print(f"[*] Reusing existing 2048x2048 baked maps in {OUT_TEX_DIR} (pass --force-bake to re-bake)")
        import shutil
        ungraded_diff = OUT_TEX_DIR / "cha_solus_veh_v2_Diffuse_ungraded.png"
        ungraded_knm = OUT_TEX_DIR / "cha_solus_veh_v2_KabamNM_ungraded.png"
        ungraded_raoe = OUT_TEX_DIR / "cha_solus_veh_v2_RAOE_ungraded.png"
        if not ungraded_diff.exists():
            shutil.copy2(OUT_TEX_DIR / "cha_solus_veh_v2_Diffuse.png", ungraded_diff)
        if not ungraded_knm.exists():
            shutil.copy2(OUT_TEX_DIR / "cha_solus_veh_v2_KabamNM.png", ungraded_knm)
        if not ungraded_raoe.exists():
            shutil.copy2(OUT_TEX_DIR / "cha_solus_veh_v2_RAOE.png", ungraded_raoe)

        im_d = bpy.data.images.load(str(ungraded_diff), check_existing=True)
        rgb_src = img_to_np(im_d)[..., :3].copy()

        # Re-grade Vehicle V2 palette strictly to match Solus Prime Robot (Heavy Gunmetal + Deep Royal Purple + Forged Gold!)
        h0, s0, v0 = rgb_to_hsv_np(rgb_src)
        w_purple = smoothstep(0.68, 0.74, h0) * (1.0 - smoothstep(0.86, 0.92, h0)) * smoothstep(0.16, 0.30, s0)
        w_gold = smoothstep(0.05, 0.09, h0) * (1.0 - smoothstep(0.16, 0.21, h0)) * smoothstep(0.20, 0.36, s0) * smoothstep(0.30, 0.52, v0)
        w_silver = (1.0 - smoothstep(0.08, 0.18, s0)) * smoothstep(0.35, 0.55, v0) * (1.0 - w_gold)
        w_dark_mech = (1.0 - smoothstep(0.12, 0.24, s0)) * (1.0 - smoothstep(0.28, 0.44, v0))
        w_crystal_vein = w_purple * smoothstep(0.62, 0.80, v0)

        # Target HSV shifts matching Robot Diffuse (Purple: H=0.76, S~0.55, V~0.33; Gunmetal: cool dark grey V~0.36; Gold: H=0.095, S~0.72, V~0.48)
        h_new = h0.copy()
        s_new = s0.copy()
        v_new = v0.copy()

        # 1. Royal Purple (shift away from pink 0.784 -> cool royal violet 0.758, deepen V * 0.56, boost S * 1.38)
        h_purp = h0 * 0.35 + 0.758 * 0.65
        s_purp = np.clip(s0 * 1.38 + 0.04, 0.0, 0.90)
        v_purp = np.clip(v0 * 0.56, 0.0, 0.78)
        # Keep bright crystal fracture veins glowing crisply!
        v_purp = v_purp * (1.0 - w_crystal_vein) + np.clip(v0 * 0.82, 0.0, 0.92) * w_crystal_vein
        h_new = h_new * (1.0 - w_purple) + h_purp * w_purple
        s_new = s_new * (1.0 - w_purple) + s_purp * w_purple
        v_new = v_new * (1.0 - w_purple) + v_purp * w_purple

        # 2. Silver -> Heavy Gunmetal (cool steel hue 0.68, slight cool tint, deepen V * 0.58)
        h_gun = np.full_like(h0, 0.68)
        s_gun = np.clip(s0 * 0.35 + 0.06, 0.04, 0.13)
        v_gun = np.clip(v0 * 0.58, 0.0, 0.62)
        h_new = h_new * (1.0 - w_silver) + h_gun * w_silver
        s_new = s_new * (1.0 - w_silver) + s_gun * w_silver
        v_new = v_new * (1.0 - w_silver) + v_gun * w_silver

        # 3. Pale Champagne -> Rich Forged Gold (H=0.095, S * 2.15, V * 0.62)
        h_gld = np.full_like(h0, 0.095)
        s_gld = np.clip(s0 * 2.15, 0.0, 0.90)
        v_gld = np.clip(v0 * 0.62, 0.0, 0.72)
        h_new = h_new * (1.0 - w_gold) + h_gld * w_gold
        s_new = s_new * (1.0 - w_gold) + s_gld * w_gold
        v_new = v_new * (1.0 - w_gold) + v_gld * w_gold

        # 4. Dark mechanical vents
        v_new = v_new * (1.0 - w_dark_mech) + np.clip(v0 * 0.72, 0.0, 0.36) * w_dark_mech

        rgb_cal = hsv_to_rgb_np(h_new, s_new, v_new)
        save_np_png(rgb_cal, OUT_TEX_DIR / "cha_solus_veh_v2_Diffuse.png", colorspace="sRGB", is_rgb=False)

        # Update KabamNM.B Metallic to match Robot's heavy gunmetal (0.78) & forged gold (0.85)!
        im_k = bpy.data.images.load(str(ungraded_knm), check_existing=True)
        im_k.colorspace_settings.name = "Non-Color"
        knm = img_to_np(im_k).copy()
        metal_new = np.full((knm.shape[0], knm.shape[1]), 0.18, dtype=np.float32)
        metal_new = metal_new * (1.0 - w_purple) + 0.04 * w_purple
        metal_new = metal_new * (1.0 - w_silver) + 0.78 * w_silver
        metal_new = metal_new * (1.0 - w_gold) + 0.85 * w_gold
        metal_new = metal_new * (1.0 - w_dark_mech) + 0.55 * w_dark_mech
        knm[..., 2] = metal_new
        save_np_png(knm, OUT_TEX_DIR / "cha_solus_veh_v2_KabamNM.png", colorspace="Non-Color", is_rgb=False)

        # Update RAOE (tighter emissive so hull never washes pink; crisp crystal veins!)
        im_r = bpy.data.images.load(str(ungraded_raoe), check_existing=True)
        im_r.colorspace_settings.name = "Non-Color"
        raoe = img_to_np(im_r)[..., :3].copy()
        emis_luma = np.clip(w_crystal_vein * 0.52, 0.0, 0.58)
        raoe[..., 0] = np.clip(raoe[..., 0] * 0.92, 0.20, 0.68)
        raoe[..., 2] = emis_luma
        save_np_png(raoe, OUT_TEX_DIR / "cha_solus_veh_v2_RAOE.png", colorspace="Non-Color", is_rgb=True)

        emi_rgb = np.zeros((S, S, 3), dtype=np.float32)
        emi_rgb[..., 0] = np.clip(emis_luma * 0.55, 0.0, 1.0)
        emi_rgb[..., 1] = np.clip(emis_luma * 0.16, 0.0, 1.0)
        emi_rgb[..., 2] = np.clip(emis_luma * 1.00, 0.0, 1.0)
        save_np_png(emi_rgb, OUT_TEX_DIR / "cha_solus_veh_v2_Emissive.png", colorspace="sRGB", is_rgb=True)
        print("[✓] Re-graded Vehicle V2 textures to Robot-matched Heavy Gunmetal + Deep Royal Purple + Forged Gold!")
    else:
        # 2. Setup Cycles CPU Baking (Selected-to-Active: HighPoly -> LowPoly UVMap)
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 16
        scene.cycles.use_adaptive_sampling = False
        scene.render.bake.use_selected_to_active = True
        scene.render.bake.cage_extrusion = 0.025
        scene.render.bake.max_ray_distance = 0.06
        scene.render.bake.margin = 10
        scene.render.bake.use_clear = True

        def bake_pass(hi_source_mode: str, bake_type: str, cs: str, name: str):
            bake_im = bpy.data.images.new(name, width=S, height=S, alpha=True)
            bake_im.colorspace_settings.name = cs
            bake_im.pixels.foreach_set(np.zeros(S * S * 4, dtype=np.float32))

            m_lo = bpy.data.materials.new(f"BakeTarget_{name}")
            m_lo.use_nodes = True
            nt = m_lo.node_tree
            ti = nt.nodes.new("ShaderNodeTexImage")
            ti.image = bake_im
            nt.nodes.active = ti
            lo.data.materials.clear()
            lo.data.materials.append(m_lo)

            if hi_source_mode in ("DIFF", "ORM"):
                m_hi = bpy.data.materials.new(f"HiEmit_{name}")
                m_hi.use_nodes = True
                hnt = m_hi.node_tree
                hnt.nodes.clear()
                om = hnt.nodes.new("ShaderNodeOutputMaterial")
                em = hnt.nodes.new("ShaderNodeEmission")
                ti_h = hnt.nodes.new("ShaderNodeTexImage")
                ti_h.image = img_diff if hi_source_mode == "DIFF" else img_orm
                hnt.links.new(ti_h.outputs["Color"], em.inputs["Color"])
                hnt.links.new(em.outputs["Emission"], om.inputs["Surface"])
                hi.data.materials.clear()
                hi.data.materials.append(m_hi)
            else:
                hi.data.materials.clear()
                hi.data.materials.append(hi_mat)

            bpy.ops.object.select_all(action="DESELECT")
            hi.select_set(True)
            lo.select_set(True)
            bpy.context.view_layer.objects.active = lo
            if bake_type == "NORMAL":
                scene.render.bake.normal_space = "TANGENT"
            bpy.ops.object.bake(type=bake_type)
            arr = img_to_np(bake_im)
            bpy.data.images.remove(bake_im)
            bpy.data.materials.remove(m_lo)
            return arr

        print("[*] Baking 2048x2048 Diffuse (EMIT) from 2M HighPoly...")
        diff_raw = bake_pass("DIFF", "EMIT", "sRGB", "BakeDiff")
        print("[*] Baking 2048x2048 ORM (EMIT) from 2M HighPoly...")
        orm_raw = bake_pass("ORM", "EMIT", "Non-Color", "BakeORM")
        print("[*] Baking 2048x2048 Tangent Normal from 2M HighPoly...")
        nm_raw = bake_pass("NORM", "NORMAL", "Non-Color", "BakeNM")

        # 3. Calibrate Kabam PBR Maps (Diffuse, KabamNM, Normal_unity, RAOE, Emissive)
        rgb = np.clip(diff_raw[..., :3], 0.0, 1.0)
        orm = np.clip(orm_raw[..., :3], 0.0, 1.0)
        nm = np.clip(nm_raw[..., :3], 0.0, 1.0)

        _, _, v0 = rgb_to_hsv_np(rgb)
        line_keep = smoothstep(0.05, 0.14, v0)
        lifted = np.power(np.clip(rgb, 1e-4, 1.0), 0.88)
        rgb_cal = rgb * (1.0 - line_keep[..., None]) + lifted * line_keep[..., None]

        h, s, v = rgb_to_hsv_np(rgb_cal)
        w_purple = smoothstep(0.68, 0.74, h) * (1.0 - smoothstep(0.86, 0.92, h)) * smoothstep(0.18, 0.34, s)
        w_gold = smoothstep(0.06, 0.10, h) * (1.0 - smoothstep(0.16, 0.21, h)) * smoothstep(0.24, 0.42, s) * smoothstep(0.32, 0.55, v)
        w_silver = (1.0 - smoothstep(0.08, 0.18, s)) * smoothstep(0.45, 0.65, v)
        w_dark_mech = (1.0 - smoothstep(0.12, 0.24, s)) * (1.0 - smoothstep(0.28, 0.44, v)) * smoothstep(0.06, 0.14, v)
        w_crystal_vein = w_purple * smoothstep(0.56, 0.76, v)

        hy_rough = orm[..., 1]
        hy_metal = orm[..., 2]

        metal = np.full((S, S), 0.04, dtype=np.float32)
        metal = metal * (1.0 - w_purple) + 0.0 * w_purple
        metal = metal * (1.0 - w_silver) + np.clip(0.14 + 0.10 * hy_metal, 0.12, 0.24) * w_silver
        metal = metal * (1.0 - w_gold) + 0.26 * w_gold
        metal = metal * (1.0 - w_dark_mech) + np.clip(0.28 + 0.14 * hy_metal, 0.25, 0.42) * w_dark_mech

        rough = np.clip(0.42 + 0.26 * hy_rough, 0.38, 0.68)
        rough = rough * (1.0 - w_purple) + np.clip(0.30 + 0.22 * hy_rough, 0.22, 0.54) * w_purple
        rough = rough * (1.0 - w_silver) + np.clip(0.36 + 0.20 * hy_rough, 0.32, 0.56) * w_silver
        rough = rough * (1.0 - w_gold) + 0.28 * w_gold
        rough = rough * (1.0 - w_dark_mech) + np.clip(0.50 + 0.20 * hy_rough, 0.48, 0.72) * w_dark_mech

        emis_luma = np.clip(w_crystal_vein * 0.62, 0.0, 0.68)

        save_np_png(rgb_cal, OUT_TEX_DIR / "cha_solus_veh_v2_Diffuse.png", colorspace="sRGB", is_rgb=False)
        kabam_nm = np.ones((S, S, 4), dtype=np.float32)
        kabam_nm[..., 0] = nm[..., 0]
        kabam_nm[..., 1] = nm[..., 1]
        kabam_nm[..., 2] = metal
        save_np_png(kabam_nm, OUT_TEX_DIR / "cha_solus_veh_v2_KabamNM.png", colorspace="Non-Color", is_rgb=False)
        save_np_png(nm, OUT_TEX_DIR / "cha_solus_veh_v2_Normal_unity.png", colorspace="Non-Color", is_rgb=False)

        raoe = np.zeros((S, S, 3), dtype=np.float32)
        raoe[..., 0] = rough
        raoe[..., 1] = 235.0 / 255.0
        raoe[..., 2] = emis_luma
        save_np_png(raoe, OUT_TEX_DIR / "cha_solus_veh_v2_RAOE.png", colorspace="Non-Color", is_rgb=True)

        emi_rgb = np.zeros((S, S, 3), dtype=np.float32)
        emi_rgb[..., 0] = np.clip(emis_luma * 0.72, 0.0, 1.0)
        emi_rgb[..., 1] = np.clip(emis_luma * 0.22, 0.0, 1.0)
        emi_rgb[..., 2] = np.clip(emis_luma * 1.00, 0.0, 1.0)
        save_np_png(emi_rgb, OUT_TEX_DIR / "cha_solus_veh_v2_Emissive.png", colorspace="sRGB", is_rgb=True)
        print(f"[✓] Saved 2048x2048 V2 Vehicle PBR maps -> {OUT_TEX_DIR}")

    # 4. Separate Front Purple Crystal Canopy (inside user's red circle) into SubMesh 1!
    # Check baked UV color + exact 3D canopy dome bounds (front upper centerline, excluding gold rim & rear dorsal spine!)
    uv_layer = lo.data.uv_layers.active.data
    canopy_flags = [False] * len(lo.data.polygons)
    mn_l, mx_l, ctr_l, sz_l = mesh_bbox(lo)
    for i, p in enumerate(lo.data.polygons):
        c = p.center
        # Normalized coordinates relative to jet bbox:
        # Nose is at y_min (-0.686), tail at y_max (+0.475); canopy dome sits on upper-front centerline
        yn = (c.y - mn_l.y) / max(sz_l.y, 1e-5)  # 0=nose, 1=tail
        zn = (c.z - mn_l.z) / max(sz_l.z, 1e-5)  # 0=bottom, 1=top of dorsal fin
        xn = abs(c.x - ctr_l.x) / max(sz_l.x * 0.5, 1e-5)  # 0=centerline, 1=wingtip
        if not (0.14 <= yn <= 0.46 and zn >= 0.44 and xn <= 0.22 and p.normal.z > 0.05):
            continue
        # Sample polygon center UV in baked rgb_cal
        us = [uv_layer[li].uv.x for li in p.loop_indices]
        vs = [uv_layer[li].uv.y for li in p.loop_indices]
        ux = int(np.clip(sum(us) / len(us), 0.0, 0.9999) * S)
        vy = int(np.clip(sum(vs) / len(vs), 0.0, 0.9999) * S)
        r, g, b = rgb_cal[vy, ux, :3]
        mx_c, mn_c = max(r, g, b), min(r, g, b)
        sat_c = (mx_c - mn_c) / max(mx_c, 1e-5)
        # Strictly purple crystal glass (excludes gold canopy frame r>b & pearl-silver hull sat<0.18!)
        if b > g * 1.18 and r > g * 1.05 and sat_c >= 0.22:
            canopy_flags[i] = True

    # Topological 1-pass hole fill + keep ONLY the single largest connected canopy island (zero shoulder/intake spillover!)
    bm_c = bmesh.new()
    bm_c.from_mesh(lo.data)
    bm_c.faces.ensure_lookup_table()
    add_c = []
    for f in bm_c.faces:
        if canopy_flags[f.index]:
            continue
        c = f.calc_center_median()
        yn = (c.y - mn_l.y) / max(sz_l.y, 1e-5)
        zn = (c.z - mn_l.z) / max(sz_l.z, 1e-5)
        xn = abs(c.x - ctr_l.x) / max(sz_l.x * 0.5, 1e-5)
        if not (0.14 <= yn <= 0.47 and zn >= 0.45 and xn <= 0.24):
            continue
        nbs = [lf.index for e in f.edges for lf in e.link_faces if lf.index != f.index]
        if sum(1 for j in nbs if canopy_flags[j]) >= 2:
            add_c.append(f.index)
    for idx_f in add_c:
        canopy_flags[idx_f] = True

    # Connected components BFS (preserve exact face indices; keep symmetric front canopy dome islands near centerline!)
    visited = set()
    keep_faces = set()
    for f in bm_c.faces:
        if not canopy_flags[f.index] or f.index in visited:
            continue
        comp = []
        q = [f]
        visited.add(f.index)
        while q:
            cur = q.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if canopy_flags[lf.index] and lf.index not in visited:
                        visited.add(lf.index)
                        q.append(lf)
        if len(comp) < 20:
            continue
        avg_c = sum((cf.calc_center_median() for cf in comp), Vector((0, 0, 0))) / len(comp)
        avg_yn = (avg_c.y - mn_l.y) / max(sz_l.y, 1e-5)
        avg_xn = abs(avg_c.x - ctr_l.x) / max(sz_l.x * 0.5, 1e-5)
        if 0.15 <= avg_yn <= 0.45 and avg_xn <= 0.16:
            for cf in comp:
                keep_faces.add(cf.index)
    canopy_flags = [i in keep_faces for i in range(len(canopy_flags))]
    bm_c.free()

    canopy_cnt = sum(canopy_flags)
    print(f"[✓] Isolated Front Crystal Canopy -> SubMesh 1: {canopy_cnt} faces (Hull SubMesh 0: {len(lo.data.polygons) - canopy_cnt} faces)")

    # Build two Blender preview materials (Slot 0: Hull, Slot 1: Crystal Canopy)
    def build_preview_mat(name, rough_mult, coat_w, emi_str):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        td = nt.nodes.new("ShaderNodeTexImage")
        td.image = bpy.data.images.load(str(OUT_TEX_DIR / "cha_solus_veh_v2_Diffuse.png"), check_existing=True)
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = bpy.data.images.load(str(OUT_TEX_DIR / "cha_solus_veh_v2_Normal_unity.png"), check_existing=True)
        tn.image.colorspace_settings.name = "Non-Color"
        nm_n = nt.nodes.new("ShaderNodeNormalMap")
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = bpy.data.images.load(str(OUT_TEX_DIR / "cha_solus_veh_v2_Emissive.png"), check_existing=True)
        nt.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tn.outputs["Color"], nm_n.inputs["Color"])
        nt.links.new(nm_n.outputs["Normal"], bsdf.inputs["Normal"])
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = emi_str
        bsdf.inputs["Roughness"].default_value = rough_mult
        bsdf.inputs["Metallic"].default_value = 0.25 if coat_w < 0.5 else 0.08
        bsdf.inputs["Clearcoat"].default_value = coat_w
        bsdf.inputs["Clearcoat Roughness"].default_value = 0.08
        return m

    mat_hull = build_preview_mat("M_SolusVehV2_Hull", rough_mult=0.38, coat_w=0.15, emi_str=0.8)
    mat_canopy = build_preview_mat("M_SolusVehV2_Canopy", rough_mult=0.12, coat_w=0.95, emi_str=1.6)

    lo.data.materials.clear()
    lo.data.materials.append(mat_hull)
    lo.data.materials.append(mat_canopy)
    for i, p in enumerate(lo.data.polygons):
        p.material_index = 1 if canopy_flags[i] else 0

    # Delete HighPoly before scaling/rigging/saving .blend so .blend stays lightweight (~3MB)
    if hi is not None:
        bpy.data.objects.remove(hi, do_unlink=True)

    # 5. Scale & Ground to Windblade Alt Jet Size (nose ALREADY -Y! Length ~11.2m, z_min = -0.15)
    mn_f, mx_f, ctr_f, sz_f = mesh_bbox(lo)
    # Verify nose is at -Y (width near y_min should be much narrower than width near y_max!)
    front_xs = [abs(v.co.x - ctr_f.x) for v in lo.data.vertices if v.co.y < mn_f.y + sz_f.y * 0.22]
    back_xs = [abs(v.co.x - ctr_f.x) for v in lo.data.vertices if v.co.y > mx_f.y - sz_f.y * 0.25]
    nose_is_neg_y = (max(front_xs) < max(back_xs))
    print(f"[*] Orientation check: front_halfwidth={max(front_xs):.4f}, back_halfwidth={max(back_xs):.4f} -> nose_is_neg_y={nose_is_neg_y}")

    target_len = 11.20
    scale_v = target_len / max(sz_f.y, 1e-5)
    for v in lo.data.vertices:
        p = (v.co - ctr_f) * scale_v
        if not nose_is_neg_y:
            p = Vector((-p.x, -p.y, p.z))
        v.co = p
    # Ground bottom to -0.15 matching Windblade Alt jet
    z_min_v = min(v.co.z for v in lo.data.vertices)
    for v in lo.data.vertices:
        v.co.z += (-0.15 - z_min_v)
    lo.data.update()

    # 6. Rig rigidly to Windblade 27-bone Alt Skeleton ('Backpack' bone = 1.00x scale across all clips!)
    arm_v, vdata = create_armature_from_bones_json(REF_DIR / "cha_windblade_gs_deluxe2014_01_bones.json", "ARM_Solus_Alt_V2", bone_len=0.45)
    for b in vdata["bones"]:
        lo.vertex_groups.new(name=b["name"])
    lo.vertex_groups["Backpack"].add(list(range(len(lo.data.vertices))), 1.0, "REPLACE")
    mod = lo.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_v
    lo.parent = arm_v

    pts = [v.co for v in lo.data.vertices]
    print(
        f"[✓] Rigged Solus Vehicle V2 (nose -Y): verts={len(pts)}, polys={len(lo.data.polygons)}, "
        f"X[{min(p.x for p in pts):.2f},{max(p.x for p in pts):.2f}] "
        f"Y[{min(p.y for p in pts):.2f},{max(p.y for p in pts):.2f}] "
        f"Z[{min(p.z for p in pts):.2f},{max(p.z for p in pts):.2f}]"
    )

    # Save clean standalone .blend + export FBX_SCALE_ALL
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print(f"[✓] Saved {OUT_BLEND}")

    bpy.ops.object.select_all(action="DESELECT")
    arm_v.select_set(True)
    lo.select_set(True)
    bpy.context.view_layer.objects.active = arm_v
    bpy.ops.export_scene.fbx(
        filepath=str(OUT_FBX),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        add_leaf_bones=False,
        bake_anim=False,
        mesh_smooth_type="FACE",
        object_types={"ARMATURE", "MESH"},
    )
    print(f"[✓] Exported {OUT_FBX} ({OUT_FBX.stat().st_size / 1024:.1f} KB)")

    # 7. Render Gate 2 Multi-Angle Textured Previews + Canopy Split Audit + Side-by-Side with Windblade Jet!
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 28
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 768
    scene.world = bpy.data.worlds.new("W_V2")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.14, 0.15, 0.19, 1.0)
        bg.inputs[1].default_value = 0.9

    def add_sun(name, rot, energy):
        bpy.ops.object.light_add(type="SUN")
        l = bpy.context.active_object
        l.name = name
        l.rotation_euler = rot
        l.data.energy = energy

    add_sun("Key", (0.7, 0.2, 0.6), 3.0)
    add_sun("Fill", (0.9, -0.3, -2.2), 1.5)
    add_sun("Bottom", (-1.1, 0.1, 0.3), 1.2)

    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    cam.data.lens = 50
    scene.camera = cam

    def look_at(obj, target):
        direction = Vector(target) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    cz = 1.55
    for fname, pos in [
        ("g2_v2_01_front34.png", (9.0, -11.0, 6.8)),
        ("g2_v2_02_rear34.png",  (-9.5, 11.0, 6.2)),
        ("g2_v2_03_top.png",     (0.0, -0.2, 16.5)),
        ("g2_v2_04_side.png",    (15.5, 0.0, 2.2)),
        ("g2_v2_05_bottom.png",  (2.0, -3.5, -14.5)),
    ]:
        cam.location = Vector(pos)
        look_at(cam, (0, 0, cz))
        scene.render.filepath = str(OUT_RENDERS / fname)
        bpy.ops.render.render(write_still=True)

    # Canopy Split Verification Shot (highlight SubMesh 1 in bright translucent cyan-magenta)
    m_hl = bpy.data.materials.new("CanopyHighlight")
    m_hl.use_nodes = True
    hnt = m_hl.node_tree
    hbs = hnt.nodes["Principled BSDF"]
    hbs.inputs["Base Color"].default_value = (0.05, 0.95, 1.0, 1.0)
    hbs.inputs["Emission"].default_value = (0.05, 0.85, 1.0, 1.0)
    hbs.inputs["Emission Strength"].default_value = 0.8
    lo.data.materials[1] = m_hl
    cam.location = Vector((8.5, -10.5, 6.8))
    look_at(cam, (0, 0, cz))
    scene.render.filepath = str(OUT_RENDERS / "g2_v2_06_canopy_split.png")
    bpy.ops.render.render(write_still=True)
    lo.data.materials[1] = mat_canopy

    # Side-by-Side with Official Windblade Jet
    if WB_BLEND.is_file():
        with bpy.data.libraries.load(str(WB_BLEND), link=False) as (df, dt):
            dt.objects = [n for n in ("ARM_WindBlade_Alt", "cha_windblade_gs_deluxe2014_01") if n in df.objects]
        for o in dt.objects:
            if o:
                bpy.context.collection.objects.link(o)
        wb_arm_v = bpy.data.objects.get("ARM_WindBlade_Alt")
        if wb_arm_v:
            arm_v.location.x = -5.5
            wb_arm_v.location.x = 5.5
            cam.location = Vector((0.0, -18.5, 11.5))
            look_at(cam, (0.0, 0.0, 1.4))
            scene.render.filepath = str(OUT_RENDERS / "g2_v2_07_side_by_side_windblade.png")
            bpy.ops.render.render(write_still=True)
            print("[✓] Rendered g2_v2_07_side_by_side_windblade.png")

    print("=== [SolusPrime Veh V2] Gate 2 Complete! ===")


if __name__ == "__main__":
    main()

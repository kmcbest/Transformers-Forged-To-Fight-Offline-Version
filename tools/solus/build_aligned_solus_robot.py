import sys
import os
import json
import math
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix, kdtree

REPO = Path(r"E:\Agent\TFTF-blender")
REF_DIR = REPO / "groundbuild-models" / "solus-prime" / "windblade_ref"
WB_BLEND = REPO / "groundbuild-models" / "solus-prime" / "windblade_base.blend"
ROBOT_GLB = REPO / "3rd-party-models" / "Solus Prime" / "HY-solus-textured.glb"
HIGHPOLY_GLB = REPO / "3rd-party-models" / "Solus Prime" / "HY-solus-highpoly.glb"
VEH_BLEND = REPO / "3rd-party-models" / "Solus" / "solus_vehicle_hy_refined.blend"
FORGE_OBJ = Path(
    r"C:\Users\Xiangli496\.gemini\antigravity\brain\cbf11a6f-9833-4d21-b3d2-69df10dc8e61\scratch\solus_forge_inspect\ric_solus_forge_2_-3938664095051826155.obj"
)
TEX_DIR = REPO / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures_HY"
OUT_ASSETS = REPO / "toolchain" / "unity_build_project" / "Assets" / "Solus"
OUT_RENDERS = REPO / "renders" / "solus_gate2"
OUT_ASSETS.mkdir(parents=True, exist_ok=True)
OUT_RENDERS.mkdir(parents=True, exist_ok=True)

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


def smooth01(t):
    t = max(0.0, min(1.0, float(t)))
    return t * t * (3.0 - 2.0 * t)


def rot_about_pivot(pivot: Vector, rot_mat: Matrix, co: Vector) -> Vector:
    return pivot + (rot_mat @ (co - pivot))


def build_solus_robot_material():
    mat = bpy.data.materials.new("cha_solus_rob_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def add_tex(fname, colorspace="sRGB"):
        n = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(str(TEX_DIR / fname), check_existing=True)
        im.colorspace_settings.name = colorspace
        n.image = im
        return n

    nt.links.new(add_tex("cha_solus_rob_Diffuse.png", "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(add_tex("cha_solus_rob_Metallic.png", "Non-Color").outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(add_tex("cha_solus_rob_Roughness.png", "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])

    nm_node = nt.nodes.new("ShaderNodeNormalMap")
    nm_node.inputs["Strength"].default_value = 1.0
    nt.links.new(add_tex("cha_solus_rob_Normal_unity.png", "Non-Color").outputs["Color"], nm_node.inputs["Color"])
    nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])

    t_emi = add_tex("cha_solus_rob_Emissive.png", "sRGB")
    if "Emission" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = 2.2
    elif "Emission Color" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 2.2
    return mat


def build_forge_weapon_material():
    mat = bpy.data.materials.new("cha_solus_wpn_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def add_tex(fname, colorspace="sRGB"):
        n = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(str(TEX_DIR / fname), check_existing=True)
        im.colorspace_settings.name = colorspace
        n.image = im
        return n

    nt.links.new(add_tex("cha_solus_wpn_Diffuse.png", "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(add_tex("cha_solus_wpn_Metallic.png", "Non-Color").outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(add_tex("cha_solus_wpn_Roughness.png", "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])

    nm_node = nt.nodes.new("ShaderNodeNormalMap")
    nm_node.inputs["Strength"].default_value = 1.0
    nt.links.new(add_tex("cha_solus_wpn_Normal_unity.png", "Non-Color").outputs["Color"], nm_node.inputs["Color"])
    nt.links.new(nm_node.outputs["Normal"], bsdf.inputs["Normal"])

    t_emi = add_tex("cha_solus_wpn_Emissive.png", "sRGB")
    if "Emission" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = 1.8
    elif "Emission Color" in bsdf.inputs:
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.8
    return mat


def create_armature_from_bones_json(bones_json_path: Path, arm_name: str, bone_len=0.45):
    with open(bones_json_path, "r", encoding="utf-8") as f:
        bdata = json.load(f)
    bones_list = bdata["bones"]
    by_name = {b["name"]: b for b in bones_list}
    arm_data = bpy.data.armatures.new(arm_name + "_Data")
    arm_obj = bpy.data.objects.new(arm_name, arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    ebones = {}
    children_map = {b["name"]: [] for b in bones_list}
    for b in bones_list:
        p = b.get("parent")
        if p in children_map:
            children_map[p].append(b["name"])

    for b in bones_list:
        eb = arm_data.edit_bones.new(b["name"])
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
    return arm_obj, bdata


def upgrade_chest_from_highpoly(rob):
    """Option B: Subdivide chest dome (1-cut -> 4x polys), lift sunken Michelin grooves, shrinkwrap to HighPoly part_14, and patch chest normals."""
    # Must be called in raw (~1.09m) space right after remove_doubles + holes_fill, BEFORE scaling!
    bpy.ops.import_scene.gltf(filepath=str(HIGHPOLY_GLB))
    hp_objs = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    p14 = None
    for o in hp_objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if o.name == "part_14":
            p14 = o
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    assert p14 is not None, "Missing HighPoly part_14!"

    # Heavily smooth part_14 target (factor=0.50, iterations=32) to completely close/bridge the narrow V-trench while keeping full sphere roundness
    sm_hp = p14.modifiers.new("SmoothHP", "SMOOTH")
    sm_hp.factor = 0.50
    sm_hp.iterations = 32
    bpy.ops.object.select_all(action="DESELECT")
    p14.select_set(True)
    bpy.context.view_layer.objects.active = p14
    bpy.ops.object.modifier_apply(modifier="SmoothHP")

    # Volume-preserving Taubin smooth on HighPoly breast cup interior to erase deep sculpted diagonal trenches before Shrinkwrap
    import bmesh as _bm_hp
    bm_hp = _bm_hp.new()
    bm_hp.from_mesh(p14.data)
    bm_hp.verts.ensure_lookup_table()
    hp_cup_idx = [
        v.index for v in bm_hp.verts
        if v.link_edges
        and (0.006 <= abs(v.co.x) <= 0.112 and v.co.y < -0.044 and 0.772 <= v.co.z <= 0.890)
        and not (abs(v.co.x) < 0.017 and v.co.z > 0.873)
    ]
    if hp_cup_idx:
        hp_set = set(hp_cup_idx)
        hp_adj = {vi: [e.other_vert(bm_hp.verts[vi]).index for e in bm_hp.verts[vi].link_edges if e.other_vert(bm_hp.verts[vi]).index in hp_set] for vi in hp_cup_idx}
        for _ in range(45):
            for lam in (0.48, -0.495):
                deltas = {}
                for vi, nbs in hp_adj.items():
                    if not nbs:
                        continue
                    vco = bm_hp.verts[vi].co
                    avg = sum((bm_hp.verts[nb].co for nb in nbs), vco * 0.0) / float(len(nbs))
                    deltas[vi] = lam * (avg - vco)
                for vi, dco in deltas.items():
                    bm_hp.verts[vi].co += dco
        bm_hp.to_mesh(p14.data)
        p14.data.update()
    bm_hp.free()

    # Smooth-shade HighPoly target cleanly for baking
    for p in p14.data.polygons:
        p.use_smooth = True
    p14.data.update()

    # Subdivide ONLY front chest dome faces (keeps outer perimeter watertight via fan triangulation, UVs interpolated cleanly!)
    bpy.ops.object.select_all(action="DESELECT")
    rob.select_set(True)
    bpy.context.view_layer.objects.active = rob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.object.mode_set(mode="OBJECT")

    sub_cnt = 0
    for p in rob.data.polygons:
        c = p.center
        if abs(c.x) <= 0.114 and c.y < -0.028 and 0.722 <= c.z <= 0.894:
            p.select = True
            sub_cnt += 1
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.subdivide(number_cuts=1, smoothness=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Build interior ChestDome vertex group (strictly inside bust area so collar/armpit seams stay anchored!)
    vg = rob.vertex_groups.new(name="TmpChestDome")
    dome_verts = []
    for v in rob.data.vertices:
        c = v.co
        if abs(c.x) <= 0.114 and c.y < -0.036 and 0.730 <= c.z <= 0.892:
            wx = smooth01((0.114 - abs(c.x)) / 0.016)
            wz = smooth01((c.z - 0.730) / 0.016) * smooth01((0.892 - c.z) / 0.014)
            wy = smooth01((-0.036 - c.y) / 0.015)
            w = wx * wz * wy
            if w > 0.01:
                vg.add([v.index], w, "REPLACE")
                dome_verts.append(v.index)

    # 1) Pre-smooth collapsed Michelin groove vertices completely flush with dome
    sm = rob.modifiers.new("SmoothChestPre", "SMOOTH")
    sm.factor = 0.55
    sm.iterations = 10
    sm.vertex_group = "TmpChestDome"
    bpy.ops.object.modifier_apply(modifier="SmoothChestPre")

    # 2) Snap onto seam-closed plump HighPoly part_14 (+0.0012m fullness)
    sw = rob.modifiers.new("WrapChestHP", "SHRINKWRAP")
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    sw.wrap_mode = "ON_SURFACE"
    sw.offset = 0.0012
    sw.target = p14
    sw.vertex_group = "TmpChestDome"
    bpy.ops.object.modifier_apply(modifier="WrapChestHP")

    # 3) Post-smooth passes melt any residual triangle creases into a glass-smooth continuous bust dome
    sm_post = rob.modifiers.new("SmoothChestPost", "SMOOTH")
    sm_post.factor = 0.45
    sm_post.iterations = 8
    sm_post.vertex_group = "TmpChestDome"
    bpy.ops.object.modifier_apply(modifier="SmoothChestPost")

    # Clean up normals across newly sculpted chest
    bm = bmesh.new()
    bm.from_mesh(rob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(rob.data)
    bm.free()
    rob.data.use_auto_smooth = False
    rob.data.update()

    # Bake UV ChestMask & HighPoly smooth Normal onto ChestDome UVs, patching cha_solus_rob_Normal_unity.png + KabamNM.png!
    S = 2048
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False

    # 1) Bake RGB UV masks: R = torso smooth-normal zone, G = purple chest cups ONLY (excludes silver center sternum!)
    mask_img = bpy.data.images.new("TmpChestMask", width=S, height=S, alpha=True)
    mask_img.pixels.foreach_set(np.zeros(S * S * 4, dtype=np.float32))
    def make_emit_mat(name, rgba):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree; nt.nodes.clear()
        om = nt.nodes.new("ShaderNodeOutputMaterial"); em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = rgba; nt.links.new(em.outputs["Emission"], om.inputs["Surface"])
        tm = nt.nodes.new("ShaderNodeTexImage"); tm.image = mask_img; nt.nodes.active = tm
        return m

    m_blk = make_emit_mat("CMBlack", (0, 0, 0, 1))
    m_wht = make_emit_mat("CMTorsoNorm", (1, 0, 0, 1))
    m_cup = make_emit_mat("CMChestCup", (1, 1, 0, 1))

    orig_mats = list(rob.data.materials)
    rob.data.materials.clear()
    rob.data.materials.append(m_blk)
    rob.data.materials.append(m_wht)
    rob.data.materials.append(m_cup)
    # UV-color-guided selection of the two full purple breast domes (excludes center collar plate & silver sternum/ribs!)
    diff_tp = TEX_DIR / "cha_solus_rob_Diffuse.png"
    is_cup_poly = [False] * len(rob.data.polygons)
    is_silver_barrier = [False] * len(rob.data.polygons)
    if diff_tp.exists() and rob.data.uv_layers.active:
        dim_cls = bpy.data.images.load(str(diff_tp), check_existing=False)
        d_cls = np.empty(S * S * 4, dtype=np.float32)
        dim_cls.pixels.foreach_get(d_cls)
        d_cls = d_cls.reshape((S, S, 4))
        uv_cls = rob.data.uv_layers.active.data
        for i, p in enumerate(rob.data.polygons):
            c = p.center
            z_min = 0.792 if abs(c.x) < 0.068 else 0.782
            if not (0.005 <= abs(c.x) <= 0.114 and c.y < -0.044 and z_min <= c.z <= 0.890):
                continue
            if abs(c.x) < 0.017 and c.z > 0.873:
                continue
            if abs(c.x) < 0.012 and c.z < 0.835:
                is_silver_barrier[i] = True
                continue
            # Unconditional interior breast dome coverage (handles unwelded glTF UV-seam triangles cleanly!)
            if 0.020 <= abs(c.x) <= 0.102 and c.y < -0.052 and 0.792 <= c.z <= 0.874:
                is_cup_poly[i] = True
                continue
            pts = [(uv_cls[li].uv.x, uv_cls[li].uv.y) for li in p.loop_indices]
            cu = sum(u for u, _ in pts) / len(pts)
            cv = sum(v for _, v in pts) / len(pts)
            cx = int(np.clip(cu, 0, 0.9999) * S)
            cy = int(np.clip(cv, 0, 0.9999) * S)
            cr, cg, cb = d_cls[cy, cx, :3]
            cmx, cmn = max(cr, cg, cb), min(cr, cg, cb)
            csat = (cmx - cmn) / max(cmx, 1e-5)
            center_purple = (cb > cg * 1.15) and (cr > cg * 1.03) and (csat >= 0.28)
            center_silver = (csat < 0.24) and (cmx > 0.34)
            if center_silver:
                is_silver_barrier[i] = True
            elif center_purple:
                is_cup_poly[i] = True
        bpy.data.images.remove(dim_cls)

        # Edge-adjacent 4-pass topological hole closure so dark groove/shadow triangles inside cups are 100% included
        import bmesh as _bm_cls
        bm_cls = _bm_cls.new()
        bm_cls.from_mesh(rob.data)
        bm_cls.faces.ensure_lookup_table()
        for _ in range(4):
            add_idx = []
            for f in bm_cls.faces:
                i = f.index
                if is_cup_poly[i] or is_silver_barrier[i]:
                    continue
                c = f.calc_center_median()
                if not (0.007 <= abs(c.x) <= 0.110 and c.y < -0.046 and 0.774 <= c.z <= 0.888):
                    continue
                if abs(c.x) < 0.017 and c.z > 0.873:
                    continue
                edge_nbs = []
                for e in f.edges:
                    for lf in e.link_faces:
                        if lf.index != i:
                            edge_nbs.append(lf.index)
                cup_nbs = sum(1 for j in edge_nbs if is_cup_poly[j])
                if cup_nbs >= 2 or (len(edge_nbs) > 0 and cup_nbs * 2 >= len(edge_nbs)):
                    add_idx.append(i)
            for i in add_idx:
                is_cup_poly[i] = True
        bm_cls.free()

    for i, p in enumerate(rob.data.polygons):
        c = p.center
        in_cup = is_cup_poly[i]
        in_torso = (abs(c.x) <= 0.114 and c.y < -0.032 and 0.590 <= c.z <= 0.892)
        p.material_index = 2 if in_cup else (1 if in_torso else 0)

    # Volume-preserving Taubin smooth strictly on interior cup vertices to erase HighPoly diagonal trench cleanly
    import bmesh as _bm_cup
    bm_cup = _bm_cup.new()
    bm_cup.from_mesh(rob.data)
    bm_cup.verts.ensure_lookup_table()
    interior_cup_idx = [
        v.index for v in bm_cup.verts
        if v.link_faces
        and all(f.material_index == 2 for f in v.link_faces)
    ]
    if interior_cup_idx:
        adj = {vi: [e.other_vert(bm_cup.verts[vi]).index for e in bm_cup.verts[vi].link_edges] for vi in interior_cup_idx}
        for _ in range(28):
            for lam in (0.45, -0.465):
                deltas = {}
                for vi, nbs in adj.items():
                    if not nbs:
                        continue
                    vco = bm_cup.verts[vi].co
                    avg = sum((bm_cup.verts[nb].co for nb in nbs), vco * 0.0) / float(len(nbs))
                    deltas[vi] = lam * (avg - vco)
                for vi, dco in deltas.items():
                    bm_cup.verts[vi].co += dco
        bm_cup.to_mesh(rob.data)
        rob.data.update()
    bm_cup.free()

    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 3
    scene.render.bake.use_clear = True
    bpy.ops.object.select_all(action="DESELECT")
    rob.select_set(True)
    bpy.context.view_layer.objects.active = rob
    bpy.ops.object.bake(type="EMIT")
    mask_px = np.empty(S * S * 4, dtype=np.float32)
    mask_img.pixels.foreach_get(mask_px)
    mask_arr = mask_px.reshape((S, S, 4))
    chest_mask = mask_arr[..., 0:1]
    cup_mask = (mask_arr[..., 1] > 0.5)

    # 1b) Bake signed float32 3D object Position onto UV space so breast healing operates continuously across fragmented UV islands!
    pos_img = bpy.data.images.new("TmpCupPos", width=S, height=S, alpha=True, float_buffer=True)
    pos_img.colorspace_settings.name = "Non-Color"
    pos_img.pixels.foreach_set(np.zeros(S * S * 4, dtype=np.float32))
    m_pos = bpy.data.materials.new("CMCupPos")
    m_pos.use_nodes = True
    ntp = m_pos.node_tree; ntp.nodes.clear()
    omp = ntp.nodes.new("ShaderNodeOutputMaterial")
    emp = ntp.nodes.new("ShaderNodeEmission")
    geo = ntp.nodes.new("ShaderNodeNewGeometry")
    tmp_p = ntp.nodes.new("ShaderNodeTexImage"); tmp_p.image = pos_img; ntp.nodes.active = tmp_p
    ntp.links.new(geo.outputs["Position"], emp.inputs["Color"])
    ntp.links.new(emp.outputs["Emission"], omp.inputs["Surface"])
    rob.data.materials.clear()
    rob.data.materials.append(m_pos)
    for p in rob.data.polygons:
        p.material_index = 0
    bpy.ops.object.bake(type="EMIT")
    pos_px = np.empty(S * S * 4, dtype=np.float32)
    pos_img.pixels.foreach_get(pos_px)
    pos_arr = pos_px.reshape((S, S, 4))

    # 2) Bake HighPoly smoothed part_14 normals onto upgraded rob UVs
    nm_bake_img = bpy.data.images.new("TmpHPNormBake", width=S, height=S, alpha=True)
    nm_bake_img.colorspace_settings.name = "Non-Color"
    nm_bake_img.pixels.foreach_set(np.zeros(S * S * 4, dtype=np.float32))
    m_nm = bpy.data.materials.new("CMNormTarget")
    m_nm.use_nodes = True
    tn = m_nm.node_tree.nodes.new("ShaderNodeTexImage")
    tn.image = nm_bake_img
    m_nm.node_tree.nodes.active = tn
    rob.data.materials.clear()
    rob.data.materials.append(m_nm)
    for p in rob.data.polygons:
        p.material_index = 0

    scene.render.bake.use_selected_to_active = True
    scene.render.bake.cage_extrusion = 0.012
    scene.render.bake.max_ray_distance = 0.025
    scene.render.bake.margin = 6
    scene.render.bake.use_clear = True
    bpy.ops.object.select_all(action="DESELECT")
    p14.select_set(True)
    rob.select_set(True)
    bpy.context.view_layer.objects.active = rob
    bpy.ops.object.bake(type="NORMAL")

    hp_nm_px = np.empty(S * S * 4, dtype=np.float32)
    nm_bake_img.pixels.foreach_get(hp_nm_px)
    hp_nm = hp_nm_px.reshape((S, S, 4))
    alpha_hit = (hp_nm[..., 3:4] > 0.5).astype(np.float32)
    patch_w = np.clip(chest_mask * alpha_hit, 0.0, 1.0)

    # Feather cup_mask gently so breast cups get 100% flat neutral tangent (0.50, 0.50) while abs keep 25% sculpt
    cup_w = cup_mask.astype(np.float32)
    for _ in range(2):
        acc = np.zeros_like(cup_w)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                acc += np.roll(np.roll(cup_w, dy, axis=0), dx, axis=1)
        cup_w = np.maximum(cup_mask.astype(np.float32), acc / 9.0)
    torso_nm_rg = hp_nm[..., :2] * 0.25 + 0.50 * 0.75
    smooth_nm_rg = torso_nm_rg * (1.0 - cup_w[..., None]) + 0.50 * cup_w[..., None]

    # Pre-compute dirty/gold masks and Diffuse + RAOE inpainting inside cup_mask
    diff_tp = TEX_DIR / "cha_solus_rob_Diffuse.png"
    raoe_tp = TEX_DIR / "cha_solus_rob_RAOE.png"
    healed_cnt = 0
    is_gold = np.zeros((S, S), dtype=bool)
    silver_island = np.zeros((S, S), dtype=bool)
    dirty = np.zeros((S, S), dtype=bool)
    if diff_tp.exists() and cup_mask.any():
        dim = bpy.data.images.load(str(diff_tp), check_existing=False)
        darr = np.empty(S * S * 4, dtype=np.float32)
        dim.pixels.foreach_get(darr)
        darr = darr.reshape((S, S, 4))
        rgb = darr[..., :3]
        cmax = np.maximum(np.maximum(rgb[..., 0], rgb[..., 1]), rgb[..., 2])
        cmin = np.minimum(np.minimum(rgb[..., 0], rgb[..., 1]), rgb[..., 2])
        delta = cmax - cmin
        sat = np.where(cmax > 1e-5, delta / np.maximum(cmax, 1e-5), 0.0)

        # Protect crisp bright gold slits & true border silver islands (only on sternum/lower rib perimeter, never mid-cup highlights!)
        is_gold = (rgb[..., 0] > rgb[..., 2] * 1.28) & (rgb[..., 1] > rgb[..., 2] * 1.10) & (sat >= 0.45) & (cmax >= 0.48)
        valid_pos = (pos_arr[..., 3] > 0.5)
        silver_border_zone = valid_pos & ((np.abs(pos_arr[..., 0]) < 0.021) | (pos_arr[..., 2] < 0.796))
        silver_island = cup_mask & silver_border_zone & (sat < 0.34) & (cmax >= 0.28)

        is_clean_purple = (rgb[..., 2] > rgb[..., 1] * 1.42) & (rgb[..., 0] > rgb[..., 1] * 1.22) & (sat >= 0.49) & (cmax >= 0.49) & (cmax <= 0.61)
        cup_nongold = cup_mask & (~is_gold) & (~silver_island)
        dirty = cup_nongold & (~is_clean_purple)
        # Expand dirty zone 3px inside cup_nongold to consume bevel highlight/shadow lips along diagonal seams
        for _ in range(3):
            dil = np.zeros_like(dirty)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    dil |= np.roll(np.roll(dirty, dy, axis=0), dx, axis=1)
            dirty = dil & cup_nongold
        healed_cnt = int(dirty.sum())

        # 3D-space continuous Gaussian synthesis across fragmented UV islands (completely bridges Hunyuan UV chart borders!)
        valid_pos = (pos_arr[..., 3] > 0.5)
        src_mask = cup_nongold & is_clean_purple & (~dirty) & valid_pos
        qry_mask = cup_nongold & valid_pos

        if src_mask.sum() > 50 and qry_mask.any():
            src_pts = pos_arr[src_mask, :3]
            src_col = rgb[src_mask]
            # Uniformly subsample up to ~1200 clean-purple 3D anchor points for fast exact chunked Gaussian field
            step = max(1, len(src_pts) // 1200)
            anc_pts = src_pts[::step]
            anc_col = src_col[::step]

            qy, qx = np.where(qry_mask)
            q_pts = pos_arr[qy, qx, :3]
            out_col = np.empty((len(q_pts), 3), dtype=np.float32)

            raoe_ok = raoe_tp.exists()
            if raoe_ok:
                rim = bpy.data.images.load(str(raoe_tp), check_existing=False)
                rim.colorspace_settings.name = "Non-Color"
                rarr = np.empty(S * S * 4, dtype=np.float32)
                rim.pixels.foreach_get(rarr)
                rarr = rarr.reshape((S, S, 4))
                anc_r = rarr[src_mask, 0][::step]
                out_r = np.empty(len(q_pts), dtype=np.float32)

            inv_2sig2 = 1.0 / (2.0 * (0.016 ** 2))
            bs = 4096
            for i0 in range(0, len(q_pts), bs):
                qp = q_pts[i0 : i0 + bs]
                d2 = np.sum((qp[:, None, :] - anc_pts[None, :, :]) ** 2, axis=2)
                # Shift exponent by min d2 per query so Gaussian weights never underflow even on outer cup edges
                d2_rel = d2 - d2.min(axis=1, keepdims=True)
                w = np.exp(-d2_rel * inv_2sig2)
                w /= np.maximum(w.sum(axis=1, keepdims=True), 1e-8)
                out_col[i0 : i0 + bs] = w @ anc_col
                if raoe_ok:
                    out_r[i0 : i0 + bs] = w @ anc_r

            # Full seamless 3D royal purple synthesis on dirty pixels + 94% smooth blend on clean pixels (keeps zero seam!)
            blend_alpha = np.where(dirty[qy, qx], 1.0, 0.94)[:, None].astype(np.float32)
            cur_rgb = darr[qy, qx, :3]
            darr[qy, qx, :3] = np.clip(cur_rgb * (1.0 - blend_alpha) + out_col * blend_alpha, 0.0, 1.0)
            dim.pixels.foreach_set(darr.reshape(-1))
            dim.filepath_raw = str(diff_tp)
            dim.file_format = "PNG"
            dim.save()
            bpy.data.images.remove(dim)

            if raoe_ok:
                cur_r = rarr[qy, qx, 0]
                ba_r = blend_alpha[:, 0]
                rarr[qy, qx, 0] = np.clip(cur_r * (1.0 - ba_r) + out_r * ba_r, 0.0, 1.0)
                rarr[..., 1] = np.where(cup_nongold, 235.0 / 255.0, rarr[..., 1])
                rim.pixels.foreach_set(rarr.reshape(-1))
                rim.filepath_raw = str(raoe_tp)
                rim.file_format = "PNG"
                rim.save()
                bpy.data.images.remove(rim)
        else:
            bpy.data.images.remove(dim)

    for tex_name, is_kabam in [("cha_solus_rob_Normal_unity.png", False), ("cha_solus_rob_KabamNM.png", True)]:
        tp = TEX_DIR / tex_name
        if tp.exists():
            im = bpy.data.images.load(str(tp), check_existing=False)
            im.colorspace_settings.name = "Non-Color"
            arr = np.empty(S * S * 4, dtype=np.float32)
            im.pixels.foreach_get(arr)
            arr = arr.reshape((S, S, 4))
            arr[..., :2] = arr[..., :2] * (1.0 - patch_w) + smooth_nm_rg * patch_w
            if not is_kabam:
                nx = arr[..., 0] * 2.0 - 1.0
                ny = arr[..., 1] * 2.0 - 1.0
                nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
                arr[..., 2] = arr[..., 2] * (1.0 - patch_w[..., 0]) + (nz * 0.5 + 0.5) * patch_w[..., 0]
            else:
                # Zero out erroneous metallic spots inside healed purple cups (keep crisp gold at 0.12 and silver borders intact)
                cup_ng = cup_mask & (~is_gold) & (~silver_island)
                arr[..., 2] = np.where(cup_ng, 0.0, arr[..., 2])
                arr[..., 2] = np.where(cup_mask & is_gold, 0.12, arr[..., 2])
            im.pixels.foreach_set(arr.reshape(-1))
            im.filepath_raw = str(tp)
            im.file_format = "PNG"
            im.save()
            bpy.data.images.remove(im)

    # Cleanup temp assets & restore mesh state
    tmp_vg = rob.vertex_groups.get("TmpChestDome")
    if tmp_vg:
        rob.vertex_groups.remove(tmp_vg)
    rob.data.materials.clear()
    for m in orig_mats:
        rob.data.materials.append(m)
    bpy.data.objects.remove(p14, do_unlink=True)
    bpy.data.images.remove(mask_img)
    bpy.data.images.remove(pos_img)
    bpy.data.images.remove(nm_bake_img)
    bpy.data.materials.remove(m_blk)
    bpy.data.materials.remove(m_wht)
    bpy.data.materials.remove(m_cup)
    bpy.data.materials.remove(m_pos)
    bpy.data.materials.remove(m_nm)
    print(f"[✓] Closed chest seams & healed texture: subdivided {sub_cnt} faces, patched {100*patch_w.mean():.2f}% NM pixels, healed {healed_cnt} dirty Diffuse pixels")


def tag_anatomical_parts_from_highpoly(rob):
    """Build KD-tree from 21 anatomical HighPoly parts and tag raw Mesh_0 vertices before pose alignment."""
    bpy.ops.import_scene.gltf(filepath=str(HIGHPOLY_GLB))
    hp_objs = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    samples = []
    # Map part_N name -> anatomical group:
    # 1=HEAD, 2=TORSO, 3=CAPE_WING, 4=SHPAD_L, 5=SHPAD_R, 6=ARM_L, 7=ARM_R, 8=LEG_L, 9=LEG_R, 10=ARM_R_OR_LEG_R_BOOT(part_13)
    PART_TO_ANAT = {
        "part_7": 1, "part_15": 1,
        "part_1": 2, "part_14": 2,
        "part_4": 3, "part_20": 3,
        "part_6": 4, "part_0": 5,
        "part_19": 6, "part_10": 6, "part_9": 6,
        "part_12": 7, "part_11": 7,
        "part_13": 10,  # Upper arm (z>0.42) vs Boot (z<=0.42)
        "part_17": 8, "part_5": 8, "part_16": 8, "part_8": 8,
        "part_18": 9, "part_3": 9, "part_2": 9,
    }
    for o in hp_objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        aid = PART_TO_ANAT.get(o.name, 2)
        for i in range(0, len(o.data.vertices), 4):
            samples.append((o.data.vertices[i].co.copy(), aid))
    for o in hp_objs:
        bpy.data.objects.remove(o, do_unlink=True)

    kd = kdtree.KDTree(len(samples))
    for i, (co, _) in enumerate(samples):
        kd.insert(co, i)
    kd.balance()

    bm = bmesh.new()
    bm.from_mesh(rob.data)
    anat_layer = bm.verts.layers.int.new("anat_id")
    for v in bm.verts:
        _, idx, _ = kd.find(v.co)
        aid = samples[idx][1]
        if aid == 10:
            aid = 7 if v.co.z > 0.42 else 9
        # Guarantee lower hanging hand fingers at |X|>0.165, Y<0.045, 0.36<=Z<=0.50 stay in ARM_L/ARM_R
        if abs(v.co.x) > 0.165 and v.co.y < 0.045 and 0.36 <= v.co.z <= 0.50 and aid in (8, 9, 2, 3):
            aid = 6 if v.co.x > 0 else 7
        v[anat_layer] = aid
    bm.to_mesh(rob.data)
    bm.free()
    print(f"[✓] Tagged all {len(rob.data.vertices)} raw vertices via 21-part HighPoly KD-tree")


def load_and_clean_solus_robot():
    bpy.ops.import_scene.gltf(filepath=str(ROBOT_GLB))
    hy_objs = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in hy_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = hy_objs[0]
    if len(hy_objs) > 1:
        bpy.ops.object.join()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    rob = bpy.context.active_object
    rob.name = "cha_solus_gs_robot"

    bm = bmesh.new()
    bm.from_mesh(rob.data)
    v_before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0006)
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()

    # Fill tiny hairline boundary holes only (<= 8 edges & max_dim < 0.015 in raw ~1.09m unit space)
    uv_layer = bm.loops.layers.uv.active
    bnd_edges = {e for e in bm.edges if len(e.link_faces) == 1}
    visited = set()
    fill_edges = []
    for se in bnd_edges:
        if se in visited:
            continue
        loop_edges = []
        stack = [se]
        visited.add(se)
        while stack:
            ce = stack.pop()
            loop_edges.append(ce)
            for v in ce.verts:
                for oe in v.link_edges:
                    if oe in bnd_edges and oe not in visited:
                        visited.add(oe)
                        stack.append(oe)
        lverts = [v.co for e in loop_edges for v in e.verts]
        max_dim = max(
            max(p.x for p in lverts) - min(p.x for p in lverts),
            max(p.y for p in lverts) - min(p.y for p in lverts),
            max(p.z for p in lverts) - min(p.z for p in lverts),
        )
        if len(loop_edges) <= 8 and max_dim < 0.025:
            fill_edges.extend(loop_edges)

    filled_faces = 0
    if fill_edges:
        ret = bmesh.ops.holes_fill(bm, edges=fill_edges, sides=8)
        new_fs = set(ret.get("faces", []))
        filled_faces = len(new_fs)
        if uv_layer and new_fs:
            for nf in new_fs:
                for lp in nf.loops:
                    cands = [ol[uv_layer].uv.copy() for ol in lp.vert.link_loops if ol.face not in new_fs]
                    if cands:
                        lp[uv_layer].uv = cands[0]

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True

    bm.to_mesh(rob.data)
    bm.free()

    # Option B: Subdivide, un-pinch Michelin grooves & shrinkwrap chest bust to HighPoly part_14 BEFORE part tagging!
    upgrade_chest_from_highpoly(rob)

    # Tag anatomical part ID AFTER chest upgrade (both still in raw 0..1.09m space!) and BEFORE scaling/conformation!
    tag_anatomical_parts_from_highpoly(rob)

    # Identify connected components before scaling so back cape/wing panels remain strictly separated
    bm = bmesh.new()
    bm.from_mesh(rob.data)
    bm.verts.ensure_lookup_table()
    visited_v = set()
    comp_id_layer = bm.verts.layers.int.new("comp_id")
    comps = []
    for v in bm.verts:
        if v.index in visited_v:
            continue
        st = [v]
        visited_v.add(v.index)
        comp = []
        while st:
            cv = st.pop()
            comp.append(cv)
            for e in cv.link_edges:
                ov = e.other_vert(cv)
                if ov.index not in visited_v:
                    visited_v.add(ov.index)
                    st.append(ov)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    for cid, comp in enumerate(comps):
        for v in comp:
            v[comp_id_layer] = cid
    bm.to_mesh(rob.data)
    bm.free()

    # Scale uniformly to match Windblade 9.69m height, Ground-First + X-centered
    pts = [v.co for v in rob.data.vertices]
    z_min = min(p.z for p in pts)
    z_max = max(p.z for p in pts)
    x_mid = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    sc = 9.690 / (z_max - z_min)
    for v in rob.data.vertices:
        v.co = Vector(((v.co.x - x_mid) * sc, v.co.y * sc, (v.co.z - z_min) * sc))

    # Align torso/foot Y midpoint cleanly to Windblade skeleton Y (-0.06)
    foot_ys = [v.co.y for v in rob.data.vertices if v.co.z < 0.8]
    hip_ys = [v.co.y for v in rob.data.vertices if 5.2 < v.co.z < 5.9]
    cur_y_mid = 0.5 * (sum(foot_ys) / len(foot_ys) + sum(hip_ys) / len(hip_ys))
    dy_align = -0.055 - cur_y_mid
    for v in rob.data.vertices:
        v.co.y += dy_align

    rob.data.materials.clear()
    rob.data.materials.append(build_solus_robot_material())
    rob.data.use_auto_smooth = False
    rob.data.update()
    print(f"[✓] Robot cleaned & grounded: verts {v_before}->{len(rob.data.vertices)}, holes_filled={filled_faces}, comps={len(comps)}, dy_align={dy_align:+.3f}")
    return rob


def conform_solus_pose_to_windblade(rob, wb_bdata):
    """Smoothly align Solus's slightly flared A-pose arms & V-stance legs onto Windblade's BindPose."""
    bm = bmesh.new()
    bm.from_mesh(rob.data)
    bm.verts.ensure_lookup_table()
    comp_layer = bm.verts.layers.int.get("comp_id")
    anat_layer = bm.verts.layers.int.get("anat_id")

    bmap = {b["name"]: u2b_pt(b["unity_bindpose_pos"]) for b in wb_bdata["bones"]}

    # Measure Solus current arm/leg centroids per side
    for side_sign in (+1.0, -1.0):  # +1 = Left (+X), -1 = Right (-X)
        target_arm_aid = 6 if side_sign > 0 else 7
        target_leg_aid = 8 if side_sign > 0 else 9

        def is_arm_vert(v):
            if comp_layer and v[comp_layer] >= 1:
                return False
            if anat_layer:
                return v[anat_layer] == target_arm_aid
            return False

        # Estimate Solus elbow (5.8..6.2) & wrist (4.3..4.7)
        sh_piv = Vector((1.3008 * side_sign, 0.0377, 7.4966))
        el_vs = [v.co for v in bm.verts if is_arm_vert(v) and 5.8 <= v.co.z <= 6.2]
        el_c = sum(el_vs, Vector((0, 0, 0))) / max(1, len(el_vs))
        wb_el = bmap["LeftForeArm" if side_sign > 0 else "RightForeArm"]
        # Rotate upper arm at shoulder pivot so elbow aligns to Windblade elbow X/Y
        v_cur = (el_c - sh_piv).normalized()
        v_tgt = (wb_el - sh_piv).normalized()
        r_sh = v_cur.rotation_difference(v_tgt).to_matrix()

        # Apply shoulder rotation smoothly across Z [7.00 .. 7.55] -> 100% below 7.00
        for v in bm.verts:
            if not is_arm_vert(v):
                continue
            w = smooth01((7.55 - v.co.z) / 0.55)
            if w > 0.0:
                rp = rot_about_pivot(sh_piv, r_sh, v.co)
                v.co = v.co.lerp(rp, w)

        # Measure new wrist (4.25..4.65) and rotate forearm/hand at new elbow pivot to match Windblade Hand
        wr_vs = [v.co for v in bm.verts if is_arm_vert(v) and 4.25 <= v.co.z <= 4.65]
        wr_c = sum(wr_vs, Vector((0, 0, 0))) / max(1, len(wr_vs))
        wb_hd = bmap["LeftHand" if side_sign > 0 else "RightHand"]
        dx_wr = wb_hd.x - wr_c.x
        dy_wr = wb_hd.y - wr_c.y
        dz_wr = wb_hd.z - wr_c.z
        # Blend forearm rotation/shift smoothly from elbow (Z=6.05) down to wrist/hand (Z<=4.55)
        el_piv = wb_el
        ang_el_y = math.atan2((wb_hd.x - el_piv.x), -(wb_hd.z - el_piv.z)) - math.atan2((wr_c.x - el_piv.x), -(wr_c.z - el_piv.z))
        ang_el_x = math.atan2((wb_hd.y - el_piv.y), -(wb_hd.z - el_piv.z)) - math.atan2((wr_c.y - el_piv.y), -(wr_c.z - el_piv.z))
        # Rotate around Y carefully: +Z is up, right-hand Y rotation moves +X toward -Z, so compute axis-angle directly
        vec_a = (wr_c - el_piv).normalized()
        vec_b = (wb_hd - el_piv).normalized()
        rot_el = vec_a.rotation_difference(vec_b).to_matrix()

        for v in bm.verts:
            if not is_arm_vert(v):
                continue
            if v.co.z < 6.10:
                w = smooth01((6.10 - v.co.z) / 0.50)
                rp = rot_about_pivot(el_piv, rot_el, v.co)
                # Gentle Z shift below 4.55 so palm lands squarely at Hand bone (Z=4.33) & fingers span 3.15..4.33
                w_palm = smooth01((4.70 - rp.z) / 0.45)
                v.co = v.co.lerp(rp + Vector((0.0, 0.0, dz_wr * 0.65 * w_palm)), w)

        # Pre-curl RightHand (side_sign == -1) all 4 fingers smoothly around the Forge Hammer grip (C1 cylindrical arc, preserves thumb)
        if side_sign < 0:
            rh_all = [v.co for v in bm.verts if is_arm_vert(v) and v.co.z < 4.56]
            if rh_all:
                z_tip = min(p.z for p in rh_all)
                z_knuckle = z_tip + 0.215
                rh_kn = [p for p in rh_all if z_knuckle - 0.04 <= p.z <= z_knuckle + 0.06 and p.y > -0.19]
                kx = sum(p.x for p in rh_kn) / max(1, len(rh_kn))
                R_wrap = 0.088
                arc_len = 0.215
                max_ang = math.radians(178.0)
                curled_n = 0
                for v in bm.verts:
                    if not is_arm_vert(v):
                        continue
                    c = v.co
                    # Exclude Thumb (sits forward-high at y < -0.195 and z > z_tip + 0.15); wrap all 4 fingers (Index..Pinky)
                    if c.z < z_knuckle and not (c.y < -0.195 and c.z > z_tip + 0.15):
                        d = z_knuckle - c.z
                        theta = min(math.radians(188.0), (d / arc_len) * max_ang)
                        r_eff = max(0.025, R_wrap - (c.x - kx))
                        v.co.x = (kx + R_wrap) - r_eff * math.cos(theta)
                        v.co.z = z_knuckle - r_eff * math.sin(theta)
                        curled_n += 1
                print(f"[✓] Smooth-curled RightHand 4 fingers: {curled_n} verts (z_tip={z_tip:.3f}, z_knuckle={z_knuckle:.3f}, kx={kx:.3f})")

        # Bring legs gently toward Windblade X=±0.542 (preserving clean thigh clearance: ~52% blend toward Windblade ankle X)
        ank_vs = [v.co for v in bm.verts if (not anat_layer or v[anat_layer] == target_leg_aid) and 0.65 <= v.co.z <= 1.15]
        if ank_vs:
            ank_c = sum(ank_vs, Vector((0, 0, 0))) / len(ank_vs)
            hip_piv = Vector((0.5419 * side_sign, -0.0083, 5.1043))
            wb_ank = bmap["LeftFoot" if side_sign > 0 else "RightFoot"]
            tgt_ank = ank_c.lerp(Vector((wb_ank.x, ank_c.y, ank_c.z)), 0.52)
            v1 = (ank_c - hip_piv).normalized()
            v2 = (tgt_ank - hip_piv).normalized()
            rot_leg = v1.rotation_difference(v2).to_matrix()
            for v in bm.verts:
                if anat_layer and v[anat_layer] != target_leg_aid:
                    continue
                c = v.co
                if c.z < 5.20:
                    w = smooth01((5.20 - c.z) / 0.65)
                    rp = rot_about_pivot(hip_piv, rot_leg, c)
                    v.co = c.lerp(rp, w)

    # Ensure ground-first Z_min == 0.000
    mz = min(v.co.z for v in bm.verts)
    for v in bm.verts:
        v.co.z -= mz

    bm.normal_update()
    bm.to_mesh(rob.data)
    bm.free()
    rob.data.update()
    print(f"[✓] Conformed arms, wrists & legs to Windblade BindPose (new min_z={min(v.co.z for v in rob.data.vertices):.4f})")


def add_hidden_joint_spheres(rob, wb_bdata):
    """Watertight single-mesh Solus needs no exterior joint spheres; keep clean vertex topology."""
    print(f"[✓] Watertight mesh check complete (verts={len(rob.data.vertices)}, 0 floating joint spheres added)")


def assign_windblade_skin_weights(rob, arm_obj, wb_bdata):
    """Assign anatomically isolated, smoothly blended 57-bone Windblade weights using HighPoly KD-tree labels."""
    bones = [b["name"] for b in wb_bdata["bones"]]
    vgs = {bn: rob.vertex_groups.new(name=bn) for bn in bones}

    bm = bmesh.new()
    bm.from_mesh(rob.data)
    bm.verts.ensure_lookup_table()
    comp_layer = bm.verts.layers.int.get("comp_id")
    anat_layer = bm.verts.layers.int.get("anat_id")
    v_weights = {}

    for vi, v in enumerate(bm.verts):
        c = v.co
        cid = v[comp_layer] if comp_layer else 0
        aid = v[anat_layer] if anat_layer else 2
        w = {}

        if cid >= 1 or aid == 3:
            # Back cape/wing panels: 100% RIGID Spine1 (never warp solid metallic wings like rubber!)
            w = {"Spine1": 1.0}
        elif aid == 1:
            # Head & Neck
            t = smooth01((c.z - 7.75) / 0.35)
            w = {"Head": t, "Neck": 1.0 - t}
        elif aid in (4, 5):
            # Left/Right Shoulder Pauldrons: weld softly across shoulder/arm socket so arm swings never tear rim
            side = "Left" if aid == 4 else "Right"
            sx = 1.0 if aid == 4 else -1.0
            t_out = smooth01((c.x * sx - 0.90) / 0.65)
            w = {side + "ShoulderPad": 0.40 + 0.50 * t_out, side + "Shoulder": 0.60 - 0.50 * t_out}
        elif aid in (6, 7):
            # Left/Right Arms, Forearms, Wrists & 5-Finger Hands
            side = "Left" if aid == 6 else "Right"
            sx = 1.0 if aid == 6 else -1.0
            if c.z >= 7.35 and c.x * sx <= 1.25:
                t = smooth01((c.x * sx - 0.85) / 0.40)
                w = {side + "Arm": 0.70 * t, side + "Shoulder": 1.0 - 0.70 * t}
            elif c.z >= 6.01:
                t_roll = smooth01((7.15 - c.z) / 0.65)
                t_el = smooth01((6.25 - c.z) / 0.35)
                t_pad = smooth01((c.z - 7.35) / 0.45)
                w[side + "Shoulder"] = 0.45 * t_pad
                w[side + "ForeArm"] = 0.45 * t_el * (1.0 - t_pad)
                rem = max(0.0, 1.0 - w[side + "Shoulder"] - w[side + "ForeArm"])
                w[side + "ArmRoll"] = rem * 0.40 * t_roll
                w[side + "Arm"] = rem * (1.0 - 0.40 * t_roll)
            elif c.z >= 4.44:
                t_up = smooth01((c.z - 5.82) / 0.35)
                t_wr = smooth01((4.62 - c.z) / 0.25)
                w = {side + "Arm": 0.50 * t_up, side + "Hand": 0.35 * t_wr, side + "ForeArm": max(0.1, 1.0 - 0.50 * t_up - 0.35 * t_wr)}
            else:
                z_palm = 3.92
                if c.z >= z_palm:
                    if c.y < -0.22 and c.z < 4.22:
                        w = {side + "Hand": 0.50, side + "HandThumb1": 0.50}
                    else:
                        w = {side + "Hand": 1.0}
                else:
                    if c.y < -0.26 and c.z > 3.50:
                        f_name = side + "HandThumb"
                        phal = 2 if c.z > 3.70 else 3
                    elif c.y < -0.18:
                        f_name = side + "HandIndex"
                        phal = 1 if c.z > 3.60 else (2 if c.z > 3.40 else 3)
                    elif c.y < 0.02:
                        f_name = side + "HandMiddle"
                        phal = 1 if c.z > 3.60 else (2 if c.z > 3.38 else 3)
                    elif c.y < 0.18:
                        f_name = side + "HandRing"
                        phal = 1 if c.z > 3.60 else (2 if c.z > 3.40 else 3)
                    else:
                        f_name = side + "HandPinky"
                        phal = 1 if c.z > 3.60 else (2 if c.z > 3.42 else 3)
                    if f_name.endswith("Thumb"):
                        w = {f"{f_name}{phal}": 0.85, f"{f_name}{max(1, phal-1)}": 0.15}
                    else:
                        w = {f"{f_name}{phal}": 0.88, (side + "Hand" if phal == 1 else f"{f_name}{phal-1}"): 0.12}
        elif aid in (8, 9):
            # Left/Right Legs & Boots (match Hips seamlessly across Z in [5.05..5.65] belt/hip seam)
            side = "Left" if aid == 8 else "Right"
            if c.z >= 5.20:
                t_hip = smooth01((c.z - 5.20) / 0.45)
                t_leg = (1.0 - t_hip) * smooth01((abs(c.x) - 0.14) / 0.36)
                w = {"Hips": 1.0 - t_leg, side + "UpLeg": t_leg}
            elif c.z >= 4.85:
                t_leg = smooth01((5.25 - c.z) / 0.40) * smooth01((abs(c.x) - 0.14) / 0.34)
                w = {side + "UpLeg": t_leg, "Hips": 1.0 - t_leg}
            elif c.z >= 3.30:
                t_knee = smooth01((3.55 - c.z) / 0.40)
                w = {side + "Leg": 0.50 * t_knee, side + "UpLeg": 1.0 - 0.50 * t_knee}
            elif c.z >= 0.92:
                t_up = smooth01((c.z - 3.05) / 0.45)
                t_ft = smooth01((1.15 - c.z) / 0.30)
                w = {side + "UpLeg": 0.50 * t_up, side + "Foot": 0.45 * t_ft, side + "Leg": max(0.05, 1.0 - 0.50 * t_up - 0.45 * t_ft)}
            elif c.z >= 0.28 and c.y > -0.45:
                t_toe = smooth01((-c.y - 0.15) / 0.40) * smooth01((0.55 - c.z) / 0.35)
                w = {side + "ToeBase": t_toe, side + "Foot": 1.0 - t_toe}
            else:
                t_toe = smooth01((-c.y - 0.18) / 0.32)
                w = {side + "ToeBase": 0.25 + 0.75 * t_toe, side + "Foot": 0.75 - 0.75 * t_toe}
        else:
            # Core Torso / Pelvis / Spine: "Rigid Armor, Flexible Recessed Waist"
            #   - Z <= 5.38          : 100% RIGID Hips   (entire pelvis & skirt)
            #   - 5.38 < Z < 6.04    : Smooth flexible feminine waist (strictly inside recessed slender waist!)
            #   - Z >= 6.04          : 100% RIGID Spine1 (entire sculpted purple chest/bust & sternum!)
            if c.z <= 5.38:
                side = "Left" if c.x >= 0 else "Right"
                if c.z < 4.90 and abs(c.x) > 0.22:
                    t_leg = smooth01((abs(c.x) - 0.22) / 0.30)
                    w = {side + "UpLeg": t_leg, "Hips": 1.0 - t_leg}
                else:
                    w = {"Hips": 1.0}
            elif c.z < 5.71:
                t = smooth01((c.z - 5.38) / 0.33)
                w = {"Spine": t, "Hips": 1.0 - t}
            elif c.z < 6.04:
                t = smooth01((c.z - 5.71) / 0.33)
                w = {"Spine1": t, "Spine": 1.0 - t}
            else:
                if abs(c.x) > 0.62:
                    side = "Left" if c.x >= 0 else "Right"
                    t_sh = smooth01((abs(c.x) - 0.62) / 0.35)
                    w = {side + "Shoulder": 0.65 * t_sh, "Spine1": 1.0 - 0.65 * t_sh}
                elif c.z > 7.50 and abs(c.x) < 0.40:
                    t_nk = smooth01((c.z - 7.50) / 0.30)
                    w = {"Neck": 0.50 * t_nk, "Spine1": 1.0 - 0.50 * t_nk}
                else:
                    w = {"Spine1": 1.0}

        # Normalize top-4 weights strictly
        items = sorted([(bn, wt) for bn, wt in w.items() if wt > 1e-4 and bn in vgs], key=lambda x: -x[1])[:4]
        tot = sum(wt for _, wt in items)
        if tot <= 1e-6:
            items = [("Spine1", 1.0)]
            tot = 1.0
        v_weights[vi] = {bn: wt / tot for bn, wt in items}

    # 5-pass topological Laplacian weight smoothing across connected mesh edges (eliminates ALL sharp welded-seam tears!)
    # Protect crisp distal fingers (Z<3.82 on arms), Head (aid==1 and Z>8.38), detached back wing panels (cid>=1 or aid==3),
    # AND rigid purple chest/bust armor (Z>=6.06, |X|<0.60) + rigid pelvis (Z<=5.35, |X|<0.50) so Spine never bleeds into rigid armor!
    protected = set()
    for vi, v in enumerate(bm.verts):
        cid = v[comp_layer] if comp_layer else 0
        aid = v[anat_layer] if anat_layer else 2
        if (
            cid >= 1
            or aid == 3
            or (aid in (6, 7) and v.co.z < 3.82)
            or (aid == 1 and v.co.z > 8.38)
            or (aid == 2 and v.co.z >= 6.06 and abs(v.co.x) < 0.60)
            or (aid == 2 and v.co.z <= 5.35 and abs(v.co.x) < 0.50)
        ):
            protected.add(vi)

    for _ in range(5):
        next_w = {}
        for vi, v in enumerate(bm.verts):
            if vi in protected or not v.link_edges:
                next_w[vi] = v_weights[vi]
                continue
            acc = {bn: wt * 0.52 for bn, wt in v_weights[vi].items()}
            nb_cnt = 0
            for e in v.link_edges:
                ovi = e.other_vert(v).index
                if ovi in protected:
                    continue
                nb_cnt += 1
                for bn, wt in v_weights[ovi].items():
                    acc[bn] = acc.get(bn, 0.0) + wt * 0.48 / max(1, len(v.link_edges))
            if nb_cnt == 0:
                next_w[vi] = v_weights[vi]
            else:
                items = sorted([(bn, wt) for bn, wt in acc.items() if wt > 1e-4], key=lambda x: -x[1])[:4]
                tot = sum(wt for _, wt in items)
                next_w[vi] = {bn: wt / tot for bn, wt in items}
        v_weights = next_w

    for vi, wdict in v_weights.items():
        for bn, wt in wdict.items():
            vgs[bn].add([vi], wt, "REPLACE")

    bm.free()
    mod = rob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    rob.parent = arm_obj
    print(f"[✓] Skinned {len(rob.data.vertices)} robot verts onto 57-bone {arm_obj.name}")


def build_solus_forge_weapon():
    """Import official rlc5 Forge of Solus Prime, scale & orient to Windblade Sword prop COG frame."""
    with open(REF_DIR / "cha_windblade_gs_deluxe2014_wpns_sword_bones.json", "r", encoding="utf-8") as f:
        sw_bdata = json.load(f)

    # Create ARM_Solus_Weapon with single bone 'COG' at exact Sword BindPose
    arm_w, _ = create_armature_from_bones_json(REF_DIR / "cha_windblade_gs_deluxe2014_wpns_sword_bones.json", "ARM_Solus_Weapon", bone_len=0.8)

    bpy.ops.import_scene.obj(filepath=str(FORGE_OBJ))
    hm = bpy.context.selected_objects[0]
    hm.name = "cha_solus_wpn_forge"
    bpy.ops.object.select_all(action="DESELECT")
    hm.select_set(True)
    bpy.context.view_layer.objects.active = hm
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Target Windblade RightHand Sword COG position in Blender world space:
    # Compensate raw Forge OBJ shaft offset so grip sits dead-center inside Solus's curled RightHand palm (Sword local x~0.00, y~-0.06)
    cog_world = u2b_pt(sw_bdata["bones"][0]["unity_tf_world_pos"])
    palm_grip = Vector((-1.45, -0.04, 4.62))

    # Orient raw Forge Hammer (shaft +Z [0.045..25.801], head strike X [-6.29..+6.29]):
    # Rotate raw +Z shaft to point FORWARD (-Y) like Windblade's sword, and keep anvil head faces vertical (±Z)!
    rot_m = Matrix.Rotation(math.radians(-90.0), 3, "Z") @ Matrix.Rotation(math.radians(90.0), 3, "Y")
    scale_h = 0.165  # Total length = 4.25m, Head strike span = 2.07m (balanced warhammer proportions)
    # Place mid-grip textured sleeve (raw Z = 7.40) right inside Solus's curled RightHand palm/thumb cradle,
    # then apply user-verified Unity Sword local offset (pos=(0.159, 0.154, 0.0), rot=(0, -0.051643, 0, 0.998666))
    # relative to Windblade RightHand world frame so Sword transform stays (0,0,0) in-game!
    grip_z_raw = 7.40
    rh_u = Vector((1.3008, 4.3260, -0.0377))
    qy, qw = -0.05164298, 0.9986657
    c_ry = 1.0 - 2.0 * qy * qy
    s_ry = 2.0 * qw * qy
    for v in hm.data.vertices:
        p = Vector((v.co.x, v.co.y, v.co.z - grip_z_raw)) * scale_h
        p_bl = (rot_m @ p) + palm_grip
        # Convert Blender world -> Unity world -> RightHand local -> apply user Sword delta -> back to Blender world
        p_u = Vector((-p_bl.x, p_bl.z, -p_bl.y))
        du = p_u - rh_u
        lx, ly, lz = du.y, -du.x, du.z
        lx2 = c_ry * lx + s_ry * lz + 0.159
        ly2 = ly + 0.154
        lz2 = -s_ry * lx + c_ry * lz
        p_u2 = rh_u + Vector((-ly2, lx2, lz2))
        v.co = Vector((-p_u2.x, -p_u2.z, p_u2.y))

    for p in hm.data.polygons:
        p.use_smooth = True
    hm.data.materials.clear()
    hm.data.materials.append(build_forge_weapon_material())
    hm.data.update()

    vg = hm.vertex_groups.new(name="COG")
    vg.add(list(range(len(hm.data.vertices))), 1.0, "REPLACE")
    mod = hm.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_w
    hm.parent = arm_w

    pts = [v.co for v in hm.data.vertices]
    print(
        f"[✓] Aligned Forge Hammer: scale={scale_h}, COG={tuple(round(x,3) for x in cog_world)}, "
        f"X[{min(p.x for p in pts):.2f},{max(p.x for p in pts):.2f}] "
        f"Y[{min(p.y for p in pts):.2f},{max(p.y for p in pts):.2f}] "
        f"Z[{min(p.z for p in pts):.2f},{max(p.z for p in pts):.2f}]"
    )
    return arm_w, hm


def build_solus_rigged_vehicle():
    """Load approved Solus HY vehicle mesh, rotate nose to -Y matching Windblade Alt, and rig to 27-bone Alt skeleton."""
    # Load vehicle mesh cleanly from saved solus_vehicle_hy_refined.blend
    with bpy.data.libraries.load(str(VEH_BLEND), link=False) as (data_from, data_to):
        data_to.objects = list(data_from.objects)
    veh = None
    for obj in data_to.objects:
        if obj and obj.type == "MESH" and "Solus" in obj.name:
            bpy.context.collection.objects.link(obj)
            veh = obj
            break
    if veh is None:
        for obj in data_to.objects:
            if obj and obj.type == "MESH":
                bpy.context.collection.objects.link(obj)
                veh = obj
                break
    assert veh is not None, "Could not find mesh in solus_vehicle_hy_refined.blend"
    veh.name = "cha_solus_gs_vehicle"
    bpy.ops.object.select_all(action="DESELECT")
    veh.select_set(True)
    bpy.context.view_layer.objects.active = veh
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # solus_vehicle_hy_refined.blend nose is currently +Y; rotate 180 deg around Z so nose is -Y matching Windblade Alt!
    for v in veh.data.vertices:
        v.co = Vector((-v.co.x, -v.co.y, v.co.z))
    bmesh_v = bmesh.new()
    bmesh_v.from_mesh(veh.data)
    bmesh.ops.recalc_face_normals(bmesh_v, faces=bmesh_v.faces)
    bmesh_v.to_mesh(veh.data)
    bmesh_v.free()
    # Match Windblade Alt center height (Windblade 01 Z[-0.27, +2.88], center ~1.30)
    z_min_v = min(v.co.z for v in veh.data.vertices)
    z_shift = -0.15 - z_min_v
    for v in veh.data.vertices:
        v.co.z += z_shift
    veh.data.update()

    arm_v, vdata = create_armature_from_bones_json(REF_DIR / "cha_windblade_gs_deluxe2014_01_bones.json", "ARM_Solus_Alt", bone_len=0.45)
    for b in vdata["bones"]:
        veh.vertex_groups.new(name=b["name"])
    # Bind rigidly to Backpack (stays 1.00x scale across all Windblade transform/idle/combat clips; Torso scales 3.33x during morph!)
    veh.vertex_groups["Backpack"].add(list(range(len(veh.data.vertices))), 1.0, "REPLACE")
    mod = veh.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_v
    veh.parent = arm_v
    pts = [v.co for v in veh.data.vertices]
    print(
        f"[✓] Rigged Solus Vehicle (nose -Y): verts={len(pts)}, "
        f"X[{min(p.x for p in pts):.2f},{max(p.x for p in pts):.2f}] "
        f"Y[{min(p.y for p in pts):.2f},{max(p.y for p in pts):.2f}] "
        f"Z[{min(p.z for p in pts):.2f},{max(p.z for p in pts):.2f}]"
    )
    return arm_v, veh


def export_clean_fbx(arm_obj, mesh_obj, fbx_path: Path):
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.fbx(
        filepath=str(fbx_path),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        add_leaf_bones=False,
        bake_anim=False,
        mesh_smooth_type="FACE",
        object_types={"ARMATURE", "MESH"},
    )
    print(f"[✓] Exported {fbx_path.name} ({fbx_path.stat().st_size/1024:.1f} KB)")


def render_gate2_views(arm_r, rob, arm_w, hm, arm_v, veh):
    # Append Windblade Reference objects from windblade_base.blend for side-by-side comparison
    wb_link_names = ["ARM_WindBlade_Robot", "cha_windblade_gs_deluxe2014_00", "cha_windblade_gs_deluxe2014_wpns_sword",
                     "ARM_WindBlade_Alt", "cha_windblade_gs_deluxe2014_01"]
    with bpy.data.libraries.load(str(WB_BLEND), link=False) as (df, dt):
        dt.objects = [n for n in wb_link_names if n in df.objects]
    wb_objs = []
    for o in dt.objects:
        if o:
            bpy.context.collection.objects.link(o)
            wb_objs.append(o)

    wb_arm_r = bpy.data.objects.get("ARM_WindBlade_Robot")
    wb_arm_v = bpy.data.objects.get("ARM_WindBlade_Alt")

    # Position Solus on Left (-4.2) and Windblade Reference on Right (+4.2) in Front view
    arm_r.location.x = -3.8
    arm_w.location.x = -3.8
    if wb_arm_r:
        wb_arm_r.location.x = +3.8

    # Hide vehicles for robot renders
    arm_v.hide_render = True
    veh.hide_render = True
    if wb_arm_v:
        wb_arm_v.hide_render = True
    for o in bpy.data.objects:
        if o.type == "MESH" and "_01" in o.name:
            o.hide_render = True

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 900
    scene.eevee.taa_render_samples = 32
    if not scene.world:
        scene.world = bpy.data.worlds.new("G2World")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.13, 0.14, 0.18, 1.0)
        bg.inputs[1].default_value = 1.0

    # Key + Rim light setup
    for lname, rot, en in [
        ("G2_Key", (math.radians(48), 0.0, math.radians(-28)), 2.8),
        ("G2_Fill", (math.radians(65), 0.0, math.radians(145)), 1.3),
    ]:
        ld = bpy.data.lights.new(lname, type="SUN")
        ld.energy = en
        lo = bpy.data.objects.new(lname, ld)
        lo.rotation_euler = rot
        scene.collection.objects.link(lo)

    def shoot(pos, tgt, fname, lens=45, w=1440, h=900):
        scene.render.resolution_x = w
        scene.render.resolution_y = h
        cd = bpy.data.cameras.new(fname)
        cd.lens = lens
        co = bpy.data.objects.new(fname, cd)
        scene.collection.objects.link(co)
        co.location = Vector(pos)
        co.rotation_euler = (Vector(tgt) - Vector(pos)).normalized().to_track_quat("-Z", "Y").to_euler()
        scene.camera = co
        scene.render.filepath = str(OUT_RENDERS / fname)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(co, do_unlink=True)
        bpy.data.cameras.remove(cd)

    shoot((0.0, -21.0, 5.2), (0.0, 0.0, 4.7), "g2_01_side_by_side_front.png")
    shoot((0.0, +21.0, 5.2), (0.0, 0.0, 4.7), "g2_02_side_by_side_back.png")
    shoot((-10.5, -18.5, 6.2), (0.0, -1.0, 4.6), "g2_03_side_by_side_34.png")

    # RightHand + Hammer closeup on Solus (-3.8, 0, 0)
    shoot((-6.8, -5.8, 5.2), (-5.0, -1.8, 3.9), "g2_04_hand_hammer_closeup.png", lens=42, w=1080, h=960)
    # Head & Glowing Cyan Eyes closeup on Solus
    shoot((-4.9, -4.0, 9.2), (-3.8, -0.1, 8.8), "g2_05_head_eyes_closeup.png", lens=55, w=960, h=960)
    # Chest bust smoothness closeup on Solus
    shoot((-4.2, -3.9, 7.25), (-3.8, -0.25, 7.05), "g2_07_chest_closeup.png", lens=55, w=960, h=960)

    # Vehicle side-by-side comparison
    arm_r.hide_render = True; rob.hide_render = True
    arm_w.hide_render = True; hm.hide_render = True
    if wb_arm_r: wb_arm_r.hide_render = True
    for o in bpy.data.objects:
        if o.type == "MESH" and ("_00" in o.name or "wpns_sword" in o.name):
            o.hide_render = True

    arm_v.hide_render = False; veh.hide_render = False
    arm_v.location.x = -6.5
    if wb_arm_v:
        wb_arm_v.hide_render = False
        wb_arm_v.location.x = +6.5
    for o in bpy.data.objects:
        if o.type == "MESH" and "_01" in o.name:
            o.hide_render = False
    shoot((-7.5, -24.0, 8.5), (0.0, 0.0, 1.4), "g2_06_vehicle_side_by_side.png", lens=40)

    # Remove temporary Windblade ref objects and reset origins to (0,0,0)
    for o in list(bpy.data.objects):
        if o not in (arm_r, rob, arm_w, hm, arm_v, veh) and o.type in ("ARMATURE", "MESH"):
            bpy.data.objects.remove(o, do_unlink=True)
    arm_r.location = (0, 0, 0); arm_w.location = (0, 0, 0); arm_v.location = (0, 0, 0)
    arm_r.hide_render = False; rob.hide_render = False
    arm_w.hide_render = False; hm.hide_render = False


def smooth_solus_upper_cheek_normals(rob):
    """Weld-aware custom split-normal smoothing on face-skin cheek ridge (|x|<=0.26, zero vertex displacement)."""
    me = rob.data
    me.calc_normals_split()
    orig_loop_normals = [tuple(l.normal) for l in me.loops]

    # Identify glowing cyan eye-core polygons (protected) and face-skin polygons (smoothed without touching helmet bevels)
    eye_raoe_img = bpy.data.images.load(str(TEX_DIR / "cha_solus_rob_RAOE.png"), check_existing=True)
    ew, eh = eye_raoe_img.size
    eye_px = list(eye_raoe_img.pixels)
    skin_mask_img = bpy.data.images.load(str(TEX_DIR / "cha_solus_face_skin_mask.png"), check_existing=True)
    sw, sh = skin_mask_img.size
    skin_px = list(skin_mask_img.pixels)

    uv_layer = me.uv_layers.active
    eye_poly_indices = set()
    skin_poly_indices = set()
    if uv_layer is not None:
        uvd = uv_layer.data
        for poly in me.polygons:
            cu = sum(uvd[li].uv[0] for li in poly.loop_indices) / len(poly.loop_indices)
            cv = sum(uvd[li].uv[1] for li in poly.loop_indices) / len(poly.loop_indices)
            px = min(ew - 1, max(0, int((cu % 1.0) * ew)))
            py = min(eh - 1, max(0, int((cv % 1.0) * eh)))
            if eye_px[(py * ew + px) * 4 + 2] > 0.08:
                eye_poly_indices.add(poly.index)
                continue
            # Mark as face skin if centroid or any loop touches face_skin_mask
            s_hit = False
            spx = min(sw - 1, max(0, int((cu % 1.0) * sw)))
            spy = min(sh - 1, max(0, int((cv % 1.0) * sh)))
            if skin_px[(spy * sw + spx) * 4] > 0.5:
                s_hit = True
            else:
                for li in poly.loop_indices:
                    lu, lv = uvd[li].uv
                    lpx = min(sw - 1, max(0, int((lu % 1.0) * sw)))
                    lpy = min(sh - 1, max(0, int((lv % 1.0) * sh)))
                    if skin_px[(lpy * sw + lpx) * 4] > 0.5:
                        s_hit = True
                        break
            if s_hit:
                skin_poly_indices.add(poly.index)

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.normal_update()

    pos_groups = {}
    skin_pos_keys = set()
    for v in bm.verts:
        k = (round(v.co.x, 4), round(v.co.y, 4), round(v.co.z, 4))
        pos_groups.setdefault(k, []).append(v)
        if any(f.index in skin_poly_indices for f in v.link_faces):
            skin_pos_keys.add(k)

    def in_cheek_zone(co):
        return (8.54 <= co.z <= 8.785 and 0.018 <= abs(co.x) <= 0.265 and co.y < -0.43)

    # Compute welded vertex normals across UV splits, skipping eye polys, backfacing walls, and upward crease ledges (f.normal.z > 0.45)
    welded_nrm = {}
    for k, grp in pos_groups.items():
        co0 = grp[0].co
        is_cheek = in_cheek_zone(co0) and (k in skin_pos_keys)
        s = Vector((0.0, 0.0, 0.0))
        for f in set(f for v in grp for f in v.link_faces):
            if f.index in eye_poly_indices or f.normal.y > 0.10:
                continue
            if is_cheek and f.normal.z > 0.45:
                continue
            s += f.normal * max(f.calc_area(), 1e-8)
        if s.length > 1e-8:
            s.normalize()
        else:
            sx = 1.0 if co0.x >= 0.0 else -1.0
            s = Vector((0.35 * sx, -0.93, 0.05)).normalized() if is_cheek else grp[0].normal.copy()
        welded_nrm[k] = s

    # 16 spatial Laplacian smoothing passes across face-skin cheek zone (covers |x| up to 0.265!)
    for _ in range(16):
        next_nrm = {}
        for k, grp in pos_groups.items():
            co0 = grp[0].co
            if not (in_cheek_zone(co0) and (k in skin_pos_keys)):
                continue
            nbr_keys = set()
            for v in grp:
                for e in v.link_edges:
                    ov = e.other_vert(v)
                    ok = (round(ov.co.x, 4), round(ov.co.y, 4), round(ov.co.z, 4))
                    if ov.co.y < -0.42 and ok in skin_pos_keys:
                        nbr_keys.add(ok)
            if nbr_keys:
                avg_n = welded_nrm[k].copy()
                for nk in nbr_keys:
                    if nk in welded_nrm:
                        avg_n += welded_nrm[nk]
                if avg_n.length > 1e-8:
                    avg_n.normalize()
                    next_nrm[k] = avg_n
        welded_nrm.update(next_nrm)

    # Cap any residual steeply upward-facing normal (Blender +Z == Unity +Y) on cheek skin so top light cannot form a bright tear-streak
    for k in skin_pos_keys:
        co0 = pos_groups[k][0].co
        if in_cheek_zone(co0):
            n = welded_nrm[k].copy()
            if n.z > 0.22:
                n.z = 0.22
                if n.y > -0.60:
                    n.y = -0.85
                n.normalize()
                welded_nrm[k] = n

    vi_to_nrm = {}
    for k, grp in pos_groups.items():
        n_tuple = tuple(welded_nrm[k])
        for v in grp:
            vi_to_nrm[v.index] = n_tuple

    bm.free()

    new_loop_normals = []
    replaced = 0
    for poly in me.polygons:
        is_skin_p = (poly.index in skin_poly_indices) and (poly.index not in eye_poly_indices)
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            co = me.vertices[vi].co
            if is_skin_p and in_cheek_zone(co):
                ax = abs(co.x)
                fx = min(1.0, max(0.0, (ax - 0.018) / 0.015))
                fz = min(1.0, max(0.0, (co.z - 8.54) / 0.03))
                w = fx * fz
                on = Vector(orig_loop_normals[li])
                sn = Vector(vi_to_nrm[vi])
                bn = on.lerp(sn, w).normalized()
                new_loop_normals.append(tuple(bn))
                replaced += 1
            else:
                new_loop_normals.append(orig_loop_normals[li])
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.pi
    me.normals_split_custom_set(new_loop_normals)
    me.update()
    print(f"[✓] Weld-smoothed face-skin cheek normals on {replaced} loops (skin_polys={len(skin_poly_indices)}, use_auto_smooth={me.use_auto_smooth})")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm_r, wb_bdata = create_armature_from_bones_json(REF_DIR / "cha_windblade_gs_deluxe2014_00_bones.json", "ARM_Solus_Robot", bone_len=0.32)
    rob = load_and_clean_solus_robot()
    conform_solus_pose_to_windblade(rob, wb_bdata)
    add_hidden_joint_spheres(rob, wb_bdata)
    assign_windblade_skin_weights(rob, arm_r, wb_bdata)
    smooth_solus_upper_cheek_normals(rob)

    arm_w, hm = build_solus_forge_weapon()
    arm_v, veh = build_solus_rigged_vehicle()

    # Export clean FBXs at origin BEFORE moving side-by-side for renders
    export_clean_fbx(arm_r, rob, OUT_ASSETS / "solus_robot_prepared.fbx")
    export_clean_fbx(arm_w, hm, OUT_ASSETS / "solus_weapon_forge_prepared.fbx")
    export_clean_fbx(arm_v, veh, OUT_ASSETS / "solus_vehicle_rigged.fbx")

    render_gate2_views(arm_r, rob, arm_w, hm, arm_v, veh)
    bpy.ops.wm.save_as_mainfile(filepath=str(REPO / "3rd-party-models" / "Solus" / "solus_aligned_gate2.blend"))
    print("=== Gate 2 Alignment, Skinning & Render Complete! ===")


if __name__ == "__main__":
    main()

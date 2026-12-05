import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import math
from pathlib import Path
import bpy
import bmesh
from mathutils import Matrix, Vector

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
BAKED_BLEND = REPO_ROOT / "3rd-party-models" / "Nautica" / "hy_nautica_baked.blend"
BINDPOSE_JSON = REPO_ROOT / "tools" / "nautica" / "chromia_authoritative_bindposes.json"
TEX_DIR = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "Textures"
OUT_FBX = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "nautica_chromia_prepared.fbx"
OUT_BLEND = REPO_ROOT / "3rd-party-models" / "Nautica" / "hy_nautica_chromia_aligned.blend"
RENDER_DIR = REPO_ROOT / "renders" / "nautica" / "hy_chromia_v1"
TEX_DIR.mkdir(parents=True, exist_ok=True)
RENDER_DIR.mkdir(parents=True, exist_ok=True)


def smoothstep_scalar(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-6:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def build_curved_vnose_visor(mat_visor):
    """Build sleek curved translucent bubble visor covering the nose bridge & nose tip cleanly (Image 2 spec!),
    tapering cleanly inside the cheek/temple helmet cutout with zero overhanging corners.
    """
    v_mesh = bpy.data.meshes.new("Nautica_Visor_Mesh")
    v_obj = bpy.data.objects.new("Nautica_Visor", v_mesh)
    bpy.context.collection.objects.link(v_obj)
    v_obj.data.materials.append(mat_visor)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    nu, nv = 40, 14
    y_center = -0.044
    max_ang = math.radians(68.0)

    grid = []
    uv_grid = []
    for iv in range(nv + 1):
        v_t = iv / nv
        row = []
        uv_row = []
        # Taper width softly from brow (wider, tucked into temples) down to lower cheeks (tucked inside cheek rim!)
        rx = 0.0445 + 0.0055 * (v_t ** 0.8)
        ry = 0.0525 + 0.0020 * (1.0 - v_t)
        for iu in range(nu + 1):
            u_s = (iu / nu) * 2.0 - 1.0  # [-1, +1]
            abs_u = abs(u_s)
            ang = u_s * max_ang

            # Top edge: gentle upward arch tucked cleanly under purple helmet forehead brow
            z_top = 1.0645 - 0.0155 * (abs_u ** 1.75)

            # Bottom edge: sleek V-tip covering the nose bridge & tip cleanly (per Image 2!)
            v_tip = math.sqrt((abs_u ** 2) + 0.006) - math.sqrt(0.006)
            z_bot = 1.0075 + 0.0205 * (v_tip ** 1.02)

            z = z_bot + v_t * (z_top - z_bot)

            # Side profile: sleek aerodynamic forward curve clearing nose tip (-0.0966) cleanly, tucking back into temples
            dome = 0.0065 * math.sin((0.15 + 0.85 * v_t) * math.pi * 0.80) * (1.0 - 0.15 * (abs_u ** 2))
            rake = 0.0065 * (v_t - 0.28)
            side_tuck = 0.0105 * (abs_u ** 2.6)
            nose_clear = -0.0028 * math.exp(-((abs_u / 0.24) ** 2)) * (1.0 - 0.50 * v_t)

            x = rx * math.sin(ang)
            y = y_center - (ry + dome) * math.cos(ang) + rake + side_tuck + nose_clear
            row.append(bm.verts.new((x, y, z)))
            uv_row.append((iu / nu, v_t))
        grid.append(row)
        uv_grid.append(uv_row)

    for iv in range(nv):
        for iu in range(nu):
            f = bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
            coords = (uv_grid[iv][iu], uv_grid[iv][iu + 1], uv_grid[iv + 1][iu + 1], uv_grid[iv + 1][iu])
            for lp, uvc in zip(f.loops, coords):
                lp[uv_layer].uv = uvc
            f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(v_mesh)
    bm.free()

    v_mesh.use_auto_smooth = True
    v_mesh.auto_smooth_angle = math.radians(40.0)

    # Apply thin 0.0018 Solidify shell + Recalculate Outside normals (required for Unity Standard Cull Back glass!)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = v_obj
    v_obj.select_set(True)
    sol = v_obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.0018
    sol.offset = -1.0
    bpy.ops.object.modifier_apply(modifier="Solidify")
    v_obj.select_set(False)

    bm2 = bmesh.new()
    bm2.from_mesh(v_obj.data)
    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
    for f in bm2.faces:
        f.smooth = True
    bm2.to_mesh(v_obj.data)
    bm2.free()

    for p in v_obj.data.polygons:
        p.material_index = 0
        p.use_smooth = True
    print(f"[✓] Built Solidified V-Nose Visor (verts={len(v_obj.data.vertices)}, polys={len(v_obj.data.polygons)}, normals recalculated outside)")
    return v_obj


def bake_visor_face_projection(body_obj, visor_obj):
    """Project Nautica's exact sculpted eyes, eyebrows, nose bridge & face onto the curved visor UV via Cycles,
    so the opaque Android CharacterPBR shader renders an ultra-convincing through-glass translucent icy-cyan visor!
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False

    # Temporary pure-emission material on body_obj reading cha_nautica_chromia_Diffuse.png
    orig_body_mats = list(body_obj.data.materials)
    orig_vis_mats = list(visor_obj.data.materials)

    m_emit = bpy.data.materials.new("_TmpFaceEmit")
    m_emit.use_nodes = True
    nt = m_emit.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(TEX_DIR / "cha_nautica_chromia_Diffuse.png"), check_existing=True)
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    body_obj.data.materials.clear()
    body_obj.data.materials.append(m_emit)

    # Bake target 512x512 on visor_obj
    img = bpy.data.images.new("cha_nautica_visor_FaceProj", width=512, height=512, alpha=False)
    m_tgt = bpy.data.materials.new("_TmpVisorBake")
    m_tgt.use_nodes = True
    tnt = m_tgt.node_tree
    tnode = tnt.nodes.new("ShaderNodeTexImage")
    tnode.image = img
    tnt.nodes.active = tnode
    visor_obj.data.materials.clear()
    visor_obj.data.materials.append(m_tgt)

    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    visor_obj.select_set(True)
    bpy.context.view_layer.objects.active = visor_obj

    scene.render.bake.use_selected_to_active = True
    scene.render.bake.cage_extrusion = 0.002
    scene.render.bake.max_ray_distance = 0.055
    scene.render.bake.margin = 12
    scene.render.bake.use_clear = True
    bpy.ops.object.bake(type="EMIT")

    out_path = TEX_DIR / "cha_nautica_visor_FaceProj.png"
    img.filepath_raw = str(out_path)
    img.file_format = "PNG"
    img.save()
    print(f"[✓] Baked through-glass face projection -> {out_path.name}")

    # Restore materials & apply thin 1.2mm Solidify to visor
    body_obj.data.materials.clear()
    for m in orig_body_mats:
        body_obj.data.materials.append(m)
    visor_obj.data.materials.clear()
    for m in orig_vis_mats:
        visor_obj.data.materials.append(m)

    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = visor_obj
    visor_obj.select_set(True)
    sol = visor_obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.0012
    sol.offset = -1.0
    bpy.ops.object.modifier_apply(modifier="Solidify")
    visor_obj.select_set(False)
    for p in visor_obj.data.polygons:
        p.material_index = 0
        p.use_smooth = True


def collect_arm_verts_and_align_rigid(obj, ch_pos: dict) -> set:
    """Identify arm vertices strictly in unmodified HY space, then apply a 100% PURE RIGID rotation
    around each shoulder ball joint (±1.285, -0.037, 7.404) so hands land dead-on Chromia's Hand bones
    (fixing hands hovering away from waist in idle & missing axe in SP3!) with ZERO leg/hip/torso impact.
    """
    me = obj.data
    arm_verts = set()
    for vi, v in enumerate(me.vertices):
        p = v.co
        ax = abs(p.x)
        if p.z > 7.72 and ax < 0.78:
            continue
        if p.z > 6.10 and p.y < -0.44 and (ax > 0.78 or (p.z <= 7.72 and ax > 0.52)):
            continue
        is_arm = (
            (p.z >= 6.55 and p.z < 7.78 and ax > 0.88 and p.y > -0.44)
            or (5.40 <= p.z < 6.55 and ax > 0.92 and p.y > -0.44)
            or (3.70 < p.z < 5.40 and ax > 1.12)
        )
        if is_arm:
            arm_verts.add(vi)

    # Pure rigid shoulder rotation: inward 5.35 deg (X-Z), backward 3.74 deg (Y-Z)
    for vi in arm_verts:
        p = me.vertices[vi].co
        sign = -1.0 if p.x < 0 else 1.0
        w = smoothstep_scalar(7.45, 7.05, p.z)
        if w <= 1e-4:
            continue
        piv = Vector((sign * 1.285, -0.037, 7.404))
        rel = p - piv
        ax_ang = sign * math.radians(5.35) * w
        ay_ang = math.radians(3.74) * w
        # Rotate X-Z inward
        cx, sx = math.cos(ax_ang), math.sin(ax_ang)
        rx = rel.x * cx + rel.z * sx
        rz = -rel.x * sx + rel.z * cx
        # Rotate Y-Z backward
        cy, sy = math.cos(ay_ang), math.sin(ay_ang)
        ry = rel.y * cy + rz * sy
        rz2 = -rel.y * sy + rz * cy
        p.x = piv.x + rx
        p.y = piv.y + ry
        p.z = piv.z + rz2

    me.update()
    print(f"[✓] Rigidly rotated {len(arm_verts)} arm vertices around shoulder ball joint (+5.35° inward, +3.74° back)")
    return arm_verts


def align_limbs_to_chromia(obj, ch_pos: dict):
    """Smoothly align HY Lowpoly A-pose legs & arms onto Chromia's 63-bone feminine axes without pinching joints."""
    me = obj.data
    # 1. Measure current limb pivots in Chromia-oriented 9.0m space (already rotZ(180) + scaled + grounded!)
    verts = me.vertices

    def band_center(z0, z1, pred):
        pts = [v.co for v in verts if z0 <= v.co.z <= z1 and pred(v.co)]
        return sum(pts, Vector()) / max(1, len(pts))

    for is_left in (True, False):
        prefix = "Left" if is_left else "Right"
        sign = -1.0 if is_left else 1.0
        x_cond = (lambda p, s=sign: p.x * s > 0.20)
        x_arm_cond = (lambda p, s=sign: p.x * s > 0.90)

        # Target Chromia axes
        t_arm = Vector(ch_pos[f"{prefix}Arm"])       # (±1.285, -0.037, 7.404)
        t_elb = Vector(ch_pos[f"{prefix}ForeArm"])   # (±1.285, -0.037, 6.149)
        t_wrs = Vector(ch_pos[f"{prefix}Hand"])      # (±1.285, -0.037, 4.619)

        # Source arm centers
        s_shd = band_center(7.10, 7.55, lambda p, s=sign: 0.95 < p.x * s < 1.50)
        s_elb = band_center(5.85, 6.25, x_arm_cond)
        s_wrs = band_center(4.65, 4.92, x_arm_cond)

        d_elb = Vector((t_elb.x - s_elb.x, t_elb.y - s_elb.y, t_elb.z - s_elb.z))
        d_wrs = Vector((t_wrs.x - s_wrs.x, t_wrs.y - s_wrs.y, t_wrs.z - s_wrs.z))

        # Target leg axes
        t_hip = Vector(ch_pos[f"{prefix}UpLeg"])     # (±0.535, 0.008, 5.041)
        t_kne = Vector(ch_pos[f"{prefix}Leg"])       # (±0.535, 0.140, 3.527)
        t_ank = Vector(ch_pos[f"{prefix}Foot"])      # (±0.535, -0.209, 0.993)

        s_hip = band_center(4.50, 5.10, lambda p, s=sign: 0.25 < p.x * s < 0.95)
        s_ank = band_center(0.55, 0.95, lambda p, s=sign: 0.25 < p.x * s < 1.15)
        d_ank_x = t_ank.x - s_ank.x
        d_hip_x = t_hip.x - s_hip.x

        # Apply smooth displacements
        for v in verts:
            p = v.co
            ax = p.x * sign
            # Arms + hands (outer arm/forearm/hand away from back turbines: Z > 6.35 and Y < -0.32)
            is_turbine = (p.z > 6.35 and p.y < -0.32)
            if not is_turbine and ax > 0.72 and p.z < 7.80:
                if p.z >= s_elb.z:
                    t = smoothstep_scalar(7.72, s_elb.z, p.z)
                    inner = smoothstep_scalar(0.74, 1.15, ax)
                    p += d_elb * (t * inner)
                elif p.z >= s_wrs.z:
                    t = smoothstep_scalar(s_elb.z, s_wrs.z, p.z)
                    p += d_elb.lerp(d_wrs, t)
                else:
                    p += d_wrs
                    if p.z < t_wrs.z:
                        dz = p.z - t_wrs.z
                        p.z = t_wrs.z + dz * 1.15

            # Legs: pure rigid rotation around hip pivot (±0.54, 0, 5.02) by Z ONLY (ZERO cross-section shearing!)
            # For Left leg (sign=-1), bottom is at X=-0.84 (needs +X inward). Since rel.z < 0, x' = x*cos + z*sin needs sin < 0 -> ang = +sign * 3.8 deg!
            if p.z < 5.00 and ax > 0.02 and ax < 1.35:
                w_rot = smoothstep_scalar(5.00, 4.45, p.z)
                ang_rot = sign * math.radians(1.6) * w_rot
                piv = Vector((sign * 0.54, p.y, 5.02))
                rel = p - piv
                ca, sa = math.cos(ang_rot), math.sin(ang_rot)
                p.x = piv.x + (rel.x * ca + rel.z * sa)
                p.z = piv.z + (-rel.x * sa + rel.z * ca)

    me.update()


def assign_chromia_63_weights(obj, ch_bones, ch_pos: dict, arm_verts: set = None):
    """Assign clean anatomical Chromia 63-bone weights (crisp rigid mechanical armor + exact arm_verts set)."""
    me = obj.data
    for b in ch_bones:
        if b["name"] not in obj.vertex_groups:
            obj.vertex_groups.new(name=b["name"])
    vgs = {vg.name: vg for vg in obj.vertex_groups}

    # Precompute Chromia finger X/Y centers for finger assignment
    def add_w(vi, bname, w):
        if w > 0.005 and bname in vgs:
            vgs[bname].add([vi], min(1.0, w), "ADD")

    # Classify each vertex cleanly
    visor_verts = set()
    for poly in me.polygons:
        if poly.material_index == 1:
            for vi in poly.vertices:
                visor_verts.add(vi)

    for vi, v in enumerate(me.vertices):
        p = v.co
        # Visor always 100% Head!
        if vi in visor_verts:
            add_w(vi, "Head", 1.0)
            continue

        ax = abs(p.x)
        side = "Left" if p.x < 0 else "Right"

        # 1. Head, Chin, Helmet & Antenna FIRST! (MUST precede back turbines & keep entire jaw/chin/cheek-guard 100% Head!)
        if p.z > 7.72 and ax < 0.78:
            if p.z > 7.94 or p.y > 0.33 or ax > 0.34:
                add_w(vi, "Head", 1.0)
            else:
                t_neck = smoothstep_scalar(7.72, 7.94, p.z)
                add_w(vi, "Neck", 1.0 - t_neck)
                add_w(vi, "Head", t_neck)
            continue

        # 2. Back turbines + ENTIRE center vertical backpack spine fin (clean Y=-0.44 air gap behind arms!) -> 100% RIGID Spine1!
        if p.z > 6.10 and p.y < -0.44 and (ax > 0.78 or (p.z <= 7.72 and ax > 0.52)):
            add_w(vi, "Spine1", 1.0)
            continue
        if (p.z >= 5.75 and p.y < -0.44 and ax <= 0.45) or (p.z >= 5.36 and p.y < -0.55 and ax <= 0.26):
            add_w(vi, "Spine1", 1.0)
            continue

        # 3. Arms + Forearms + Rigid Mechanical Hands (using exact pre-rotation arm_verts set -> ZERO hip/torso leaks!)
        is_arm_region = (vi in arm_verts) if arm_verts is not None else (
            (p.z >= 6.55 and p.z < 7.78 and ax > 0.88 and p.y > -0.42)
            or (5.40 <= p.z < 6.55 and ax > 0.92 and p.y > -0.42)
            or (3.70 < p.z < 5.40 and ax > 1.12)
        )
        if is_arm_region:
            z_elb = ch_pos[f"{side}ForeArm"][2]   # 6.149
            z_wrs = ch_pos[f"{side}Hand"][2]      # 4.619

            # Crisp rigid Cybertronian metal armor weights (narrow 0.05m inner hinge creases only!)
            if p.z > z_elb + 0.05:
                add_w(vi, f"{side}Arm", 1.0)
            elif p.z >= z_elb - 0.05:
                t = smoothstep_scalar(z_elb + 0.05, z_elb - 0.05, p.z)
                add_w(vi, f"{side}Arm", 1.0 - t)
                add_w(vi, f"{side}ForeArm", t)
            elif p.z >= z_wrs + 0.05:
                add_w(vi, f"{side}ForeArm", 1.0)
            elif p.z >= z_wrs - 0.04:
                t = smoothstep_scalar(z_wrs + 0.05, z_wrs - 0.04, p.z)
                add_w(vi, f"{side}ForeArm", 1.0 - t)
                add_w(vi, f"{side}Hand", t)
            else:
                # Outer forearm blaster barrel (ax > 1.54 after inward rotation) stays rigid on ForeArm; hand stays rigid on Hand!
                if ax > 1.54:
                    add_w(vi, f"{side}ForeArm", 1.0)
                else:
                    add_w(vi, f"{side}Hand", 1.0)
            continue

        # 4. Legs & Boots (Z < 4.92, crisp rigid metal segments!)
        if p.z < 4.92 and ax > 0.08:
            z_leg = ch_pos[f"{side}Leg"][2]   # 3.527
            z_ft = ch_pos[f"{side}Foot"][2]   # 0.993
            if p.z > 4.78:
                t = smoothstep_scalar(4.92, 4.78, p.z)
                add_w(vi, "Hips", 1.0 - t)
                add_w(vi, f"{side}UpLeg", t)
            elif p.z >= z_leg + 0.06:
                add_w(vi, f"{side}UpLeg", 1.0)
            elif p.z >= z_leg - 0.06:
                t = smoothstep_scalar(z_leg + 0.06, z_leg - 0.06, p.z)
                add_w(vi, f"{side}UpLeg", 1.0 - t)
                add_w(vi, f"{side}Leg", t)
            elif p.z >= z_ft + 0.06:
                add_w(vi, f"{side}Leg", 1.0)
            elif p.z >= z_ft - 0.06:
                t = smoothstep_scalar(z_ft + 0.06, z_ft - 0.06, p.z)
                add_w(vi, f"{side}Leg", 1.0 - t)
                add_w(vi, f"{side}Foot", t)
            else:
                add_w(vi, f"{side}Foot", 1.0)
            continue

        # 5. Torso core: Official Chromia-matched anatomical pivot distribution (Hips=5.50, Spine=6.36, Spine1=7.18)
        #    while keeping back turbines & entire backpack 100% RIGID Spine1!
        #    - Z <= 5.50          : 100% RIGID Hips (pelvis armor)
        #    - 5.50 < Z <= 6.25   : 75cm smooth Hips -> Spine ONLY (0% Spine1 in narrow waist -> eliminates 1m lever-arm corkscrew kink!)
        #    - 6.25 < Z < 6.95    : 70cm smooth Spine -> Spine1 across ribcage/chest up to Spine1 pivot (7.18)
        #    - Z >= 6.95          : 100% RIGID Spine1 (upper chest, collar, shoulders, backpack & turbines)
        if p.z <= 5.50:
            add_w(vi, "Hips", 1.0)
        elif p.z <= 6.25:
            t = smoothstep_scalar(5.50, 6.25, p.z)
            add_w(vi, "Hips", 1.0 - t)
            add_w(vi, "Spine", t)
        elif p.z < 6.95:
            t = smoothstep_scalar(6.25, 6.95, p.z)
            add_w(vi, "Spine", 1.0 - t)
            add_w(vi, "Spine1", t)
        else:
            add_w(vi, "Spine1", 1.0)

    # Normalize every vertex weight cleanly to sum = 1.0
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)


def make_cycles_materials():
    # Material 0: Baked HY Nautica PBR + glowing cyan eyes & orange blaster slits
    m_main = bpy.data.materials.new("cha_nautica_chromia_00_mat")
    m_main.use_nodes = True
    nt = m_main.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def add_tex(path, cs="sRGB"):
        n = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(str(path), check_existing=True)
        im.colorspace_settings.name = cs
        n.image = im
        return n

    nt.links.new(add_tex(TEX_DIR / "cha_nautica_chromia_Diffuse.png", "sRGB").outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(add_tex(TEX_DIR / "cha_nautica_chromia_Metallic.png", "Non-Color").outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(add_tex(TEX_DIR / "cha_nautica_chromia_Roughness.png", "Non-Color").outputs["Color"], bsdf.inputs["Roughness"])
    t_em = add_tex(TEX_DIR / "cha_nautica_chromia_Emissive.png", "sRGB")
    if "Emission" in bsdf.inputs:
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = 1.65
    elif "Emission Color" in bsdf.inputs:
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.65
    t_nm = add_tex(TEX_DIR / "hy_nautica_Normal.png", "Non-Color")
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.85
    nt.links.new(t_nm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    # Material 1: Translucent Icy-Cyan Curved Bubble Visor (clear optical glass over sculpted eyes & nose!)
    m_vis = bpy.data.materials.new("cha_nautica_visor_glass")
    m_vis.use_nodes = True
    vnt = m_vis.node_tree
    vnt.nodes.clear()
    vout = vnt.nodes.new("ShaderNodeOutputMaterial")
    vbs = vnt.nodes.new("ShaderNodeBsdfPrincipled")
    vnt.links.new(vbs.outputs["BSDF"], vout.inputs["Surface"])
    vbs.inputs["Base Color"].default_value = (0.28, 0.78, 0.96, 1.0)
    vbs.inputs["Roughness"].default_value = 0.04
    vbs.inputs["Metallic"].default_value = 0.02
    vbs.inputs["IOR"].default_value = 1.45
    if "Transmission" in vbs.inputs:
        vbs.inputs["Transmission"].default_value = 0.65
    elif "Transmission Weight" in vbs.inputs:
        vbs.inputs["Transmission Weight"].default_value = 0.65
    vbs.inputs["Alpha"].default_value = 0.34
    if "Specular" in vbs.inputs:
        vbs.inputs["Specular"].default_value = 0.85
    m_vis.blend_method = "BLEND"
    return m_main, m_vis


def render_showcase(obj):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 8
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("Studio")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.14, 0.15, 0.19, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.85

    # Lighting from +Y (Chromia character front!)
    for name, loc, rot, energy in [
        ("Key",  (4,  8, 10), (math.radians(52), 0, math.radians(150)), 4.0),
        ("Fill", (-6, 6,  6), (math.radians(56), 0, math.radians(-130)), 2.2),
        ("Rim",  (0, -8,  7), (math.radians(50), 0, math.radians(0)),   2.8),
    ]:
        ld = bpy.data.lights.new(name, type="SUN")
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 55
    cam = bpy.data.objects.new("Cam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    def shoot(path, pos, tgt, rx=960, ry=1120):
        scene.render.resolution_x = rx
        scene.render.resolution_y = ry
        cam.location = Vector(pos)
        d = Vector(tgt) - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)

    # Note: model faces +Y in Chromia space!
    shoot(RENDER_DIR / "full_front.png", (0.0, 16.5, 4.7), (0.0, 0.0, 4.55))
    shoot(RENDER_DIR / "full_34.png",    (9.5, 13.5, 5.2), (0.0, 0.0, 4.55))
    shoot(RENDER_DIR / "full_back.png",  (0.0, -16.5, 4.7), (0.0, 0.0, 4.55))
    shoot(RENDER_DIR / "head_front.png", (0.0, 3.8, 8.70), (0.0, 0.20, 8.62), 900, 900)
    shoot(RENDER_DIR / "head_34.png",    (2.25, 3.15, 8.75), (0.0, 0.20, 8.60), 900, 900)
    shoot(RENDER_DIR / "head_side.png",  (-3.8, 0.15, 8.70), (0.0, 0.15, 8.60), 900, 900)
    shoot(RENDER_DIR / "hand_34.png",    (-2.8, 3.0, 4.35), (-1.28, -0.05, 4.25), 900, 900)


def main():
    with open(BINDPOSE_JSON, "r", encoding="utf-8") as f:
        ch_bones = json.load(f)["robot"]
    ch_pos = {b["name"]: b["blender_pos"] for b in ch_bones}

    bpy.ops.wm.open_mainfile(filepath=str(BAKED_BLEND))
    # Clear existing lights/cameras from baked blend
    for o in list(bpy.data.objects):
        if o.name != "HY_Nautica_Low":
            bpy.data.objects.remove(o, do_unlink=True)

    body = bpy.data.objects["HY_Nautica_Low"]
    m_main, m_vis = make_cycles_materials()
    body.data.materials.clear()
    body.data.materials.append(m_main)
    for p in body.data.polygons:
        p.material_index = 0
        p.use_smooth = True

    # Build Solidified V-Nose Curved Bubble Visor in raw HY coordinates (real Alpha Premultiply Standard glass in-game!)
    visor = build_curved_vnose_visor(m_vis)

    # Scale to height 9.0 & rotate 180 deg around Z so Nautica faces +Y (Unity +Z)!
    zs_raw = [v.co.z for v in body.data.vertices]
    scale_f = 9.00 / (max(zs_raw) - min(zs_raw))
    M = Matrix.Scale(scale_f, 4) @ Matrix.Rotation(math.pi, 4, "Z")
    for o in (body, visor):
        o.data.transform(M)
        o.data.update()

    # Ground feet cleanly to Z = 0.0
    min_z = min(v.co.z for v in body.data.vertices)
    if abs(min_z) > 1e-4:
        for o in (body, visor):
            o.data.transform(Matrix.Translation((0.0, 0.0, -min_z)))
            o.data.update()

    # Pure rigid shoulder-ball-joint arm alignment ONLY (ZERO leg/hip/torso warping!)
    arm_verts = collect_arm_verts_and_align_rigid(body, ch_pos)

    # Join Body (slot 0) + Visor (slot 1) into dual-material mesh `cha_nautica_chromia_00`!
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    visor.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    body.name = "cha_nautica_chromia_00"
    body.data.name = "cha_nautica_chromia_00"

    # Re-ground unified mesh (body + visor together!) cleanly to Z = 0.0
    min_z_all = min(v.co.z for v in body.data.vertices)
    if abs(min_z_all) > 1e-4:
        body.data.transform(Matrix.Translation((0.0, 0.0, -min_z_all)))
        body.data.update()

    # Build Chromia 63-bone armature & assign clean weights
    arm_data = bpy.data.armatures.new("Chromia_Skeleton")
    arm_obj = bpy.data.objects.new("Chromia_Armature", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb_map = {}
    for b in ch_bones:
        eb = arm_data.edit_bones.new(b["name"])
        p = Vector(b["blender_pos"])
        eb.head = p
        eb.tail = p + Vector((0.0, 0.18, 0.0))
        eb_map[b["name"]] = eb
    for b in ch_bones:
        pn = b["parent"]
        if pn and pn in eb_map:
            eb_map[b["name"]].parent = eb_map[pn]
    bpy.ops.object.mode_set(mode="OBJECT")

    assign_chromia_63_weights(body, ch_bones, ch_pos, arm_verts=arm_verts)
    body.parent = arm_obj
    amod = body.modifiers.new("Armature", "ARMATURE")
    amod.object = arm_obj

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))

    # Export FBX (FBX_SCALE_ALL!)
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.fbx(
        filepath=str(OUT_FBX),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False,
        object_types={"ARMATURE", "MESH"},
        use_armature_deform_only=False,
        add_leaf_bones=False,
        mesh_smooth_type="FACE",
    )
    print(f"[✓] Exported HY Nautica-Chromia FBX: {OUT_FBX} (verts={len(body.data.vertices)}, polys={len(body.data.polygons)}, mats={len(body.data.materials)})")

    render_showcase(body)
    print(f"[✓] Rendered showcase in {RENDER_DIR}")


if __name__ == "__main__":
    main()

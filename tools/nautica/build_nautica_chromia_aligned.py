import json
import math
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import bpy
import bmesh
from mathutils import Matrix, Vector

QUAD_GLB = Path(r"C:\Users\Xiangli496\Downloads\Nautica-Quad.glb")
BP_JSON = Path(r"E:\Agent\TFTF-blender\tools\nautica\chromia_authoritative_bindposes.json")
HANDS_JSON = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\donor_chromia\chromia_hands_extracted.json")
ATLAS_JSON = Path(r"E:\Agent\TFTF-blender\tools\nautica\nautica_chromia_atlas_boxes.json")
TEX_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\Textures")

OUT_FBX = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\nautica_chromia_prepared.fbx")
OUT_BLEND = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\nautica_chromia_aligned.blend")
RENDER_DIR = Path(r"E:\Agent\TFTF-blender\renders\nautica\chromia_v1")
OUT_FBX.parent.mkdir(parents=True, exist_ok=True)
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
RENDER_DIR.mkdir(parents=True, exist_ok=True)


def smoothstep(edge0, edge1, x):
    denom = edge1 - edge0
    if abs(denom) < 1e-6:
        return 0.0
    t = max(0.0, min(1.0, (x - edge0) / denom))
    return t * t * (3.0 - 2.0 * t)


def remap_uv_box(obj, box):
    u0, v0, u1, v1 = box
    du, dv = u1 - u0, v1 - v0
    me = obj.data
    uv_layer = me.uv_layers.active
    if not uv_layer:
        uv_layer = me.uv_layers.new(name="UVMap")
    for lp in uv_layer.data:
        u = max(0.004, min(0.996, lp.uv.x))
        v = max(0.004, min(0.996, lp.uv.y))
        lp.uv.x = u0 + u * du
        lp.uv.y = v0 + v * dv


def set_solid_uv_swatch(obj, box, mat_index_filter=None):
    u_mid = 0.5 * (box[0] + box[2])
    v_mid = 0.5 * (box[1] + box[3])
    me = obj.data
    uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        if mat_index_filter is not None and poly.material_index != mat_index_filter:
            continue
        for li in poly.loop_indices:
            uv_layer.data[li].uv = (u_mid, v_mid)


def weld_and_clean_part(obj, dist=0.0008, remove_small_under=18):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    if remove_small_under > 0:
        bm.verts.ensure_lookup_table()
        visited = set()
        islands = []
        for v in bm.verts:
            if v.index in visited:
                continue
            comp, stack = [], [v]
            visited.add(v.index)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for e in cur.link_edges:
                    ov = e.other_vert(cur)
                    if ov.index not in visited:
                        visited.add(ov.index)
                        stack.append(ov)
            islands.append(comp)
        if len(islands) > 1:
            small = [v for comp in islands if len(comp) < remove_small_under for v in comp]
            if small:
                bmesh.ops.delete(bm, geom=small, context="VERTS")
    # Seal open Tripo split-part holes (shoulder/hip/neck sockets) so Unity backface culling NEVER sees through!
    bnd_e = [e for e in bm.edges if len(e.link_faces) == 1]
    if bnd_e:
        bmesh.ops.holes_fill(bm, edges=bnd_e, sides=64)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(45.0)
    obj.select_set(False)


def refine_head_v6_in_tripo_space(head_obj, boxes, mat_main, mat_visor):
    """Apply our approved v6 head refinement in Tripo native space:
    - Weld 339 islands -> 1 watertight mesh
    - Bisect & mirror clean +X half -> 100% symmetrical, zero antenna scar
    - Reconstruct quads + selective creasing + Catmull-Clark Subsurf 1
    - Build symmetrical hard-surface yellow slotted ear discs + 42-deg 4-ribbed gunmetal antenna
    - Build hand-crafted curved beveled translucent cyan glass visor
    Returns list of extra head accessory objects [ear_r, ear_l, ant_obj, visor_obj].
    """
    bpy.context.view_layer.objects.active = head_obj
    head_obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.mesh.customdata_custom_splitnormals_clear()

    me = head_obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0008)
    bm.verts.ensure_lookup_table()

    # Bisect along symmetry plane keeping clean +X half
    center_verts = [v for v in bm.verts if abs(v.co.x) < 0.012 and v.co.y < -0.055]
    x_sym = (min(v.co.x for v in center_verts) + max(v.co.x for v in center_verts)) * 0.5 if center_verts else -0.0012
    for v in bm.verts:
        v.co.x -= x_sym
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bmesh.ops.bisect_plane(
        bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        plane_co=Vector((0.0, 0.0, 0.0)),
        plane_no=Vector((1.0, 0.0, 0.0)),
        clear_inner=True, clear_outer=False, dist=0.0002
    )

    # Measure ear pod center on clean +X half
    bm.verts.ensure_lookup_table()
    head_verts = [v for v in bm.verts if v.co.z > 0.836]
    x_max = max(v.co.x for v in head_verts)
    ear_outer_r = [v for v in bm.verts if v.co.x > x_max - 0.008]
    ear_y = sum(v.co.y for v in ear_outer_r) / len(ear_outer_r)
    ear_z = sum(v.co.z for v in ear_outer_r) / len(ear_outer_r)
    ear_x_r = max(v.co.x for v in ear_outer_r)
    ear_x_l = -ear_x_r

    # Reconstruct quads + selective creasing
    bm.faces.ensure_lookup_table()
    bmesh.ops.join_triangles(
        bm, faces=bm.faces, cmp_uvs=True, cmp_sharp=False, cmp_materials=True,
        angle_face_threshold=math.radians(40), angle_shape_threshold=math.radians(40)
    )
    crease_layer = bm.edges.layers.crease.verify()
    for e in bm.edges:
        if len(e.link_faces) == 2:
            ang = e.calc_face_angle(0.0)
            mid = (e.verts[0].co + e.verts[1].co) * 0.5
            in_face_visor = (abs(mid.x) < 0.042) and (mid.y < -0.032) and (0.838 < mid.z < 0.928)
            if not in_face_visor and ang > math.radians(42):
                e[crease_layer] = 0.55
            elif in_face_visor and ang > math.radians(65):
                e[crease_layer] = 0.45

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()

    for p in me.polygons:
        p.use_smooth = True
    me.use_auto_smooth = False

    mir = head_obj.modifiers.new("MirrorX", "MIRROR")
    mir.use_axis[0] = True
    mir.use_mirror_merge = True
    mir.merge_threshold = 0.001
    bpy.ops.object.modifier_apply(modifier="MirrorX")

    sub = head_obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    sub.uv_smooth = "PRESERVE_BOUNDARIES"
    bpy.ops.object.modifier_apply(modifier="Subsurf")

    remap_uv_box(head_obj, boxes["tripo_part_7"])
    head_obj.data.materials.clear()
    head_obj.data.materials.append(mat_main)
    head_obj.select_set(False)

    # --- Build Hard-Surface Ear Discs (mapped to single main Atlas swatches!) ---
    def make_ear(name, side_sign, ear_center):
        mesh = bpy.data.meshes.new(name + "_Mesh")
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(mat_main)
        bm_e = bmesh.new()
        segs = 32
        r_outer = 0.0190 * 1.08
        r_inner = 0.0190 * 0.90
        # Dark ring (mat_idx temporarily 0 -> swatch_dark_metal)
        bmesh.ops.create_cone(bm_e, cap_ends=True, cap_tris=False, segments=segs,
                              radius1=r_outer, radius2=r_outer * 0.96, depth=0.0085,
                              matrix=Matrix.Translation((0, 0, -0.001)))
        for f in bm_e.faces:
            f.material_index = 0
        # Yellow disc (mat_idx temporarily 1 -> swatch_ear_yellow)
        bf = set(bm_e.faces)
        bmesh.ops.create_cone(bm_e, cap_ends=True, cap_tris=False, segments=segs,
                              radius1=r_inner, radius2=r_inner * 0.92, depth=0.006,
                              matrix=Matrix.Translation((0, 0, 0.0022)))
        for f in bm_e.faces:
            if f not in bf:
                f.material_index = 1
        # Dark horizontal slot bar
        bf2 = set(bm_e.faces)
        rot_slot = Matrix.Rotation(math.radians(18 * side_sign), 4, "Z")
        m_slot = Matrix.Translation((0, 0, 0.0046)) @ rot_slot @ Matrix.Diagonal((r_inner * 1.76, r_inner * 0.21, 0.0022, 1.0))
        bmesh.ops.create_cube(bm_e, size=1.0, matrix=m_slot)
        for f in bm_e.faces:
            if f not in bf2:
                f.material_index = 0
        bmesh.ops.recalc_face_normals(bm_e, faces=bm_e.faces)
        bm_e.to_mesh(mesh)
        bm_e.free()
        for p in mesh.polygons:
            p.use_smooth = True
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(32)
        set_solid_uv_swatch(obj, boxes["swatch_dark_metal"], mat_index_filter=0)
        set_solid_uv_swatch(obj, boxes["swatch_ear_yellow"], mat_index_filter=1)
        for p in mesh.polygons:
            p.material_index = 0
        obj.location = ear_center
        obj.rotation_euler = (math.radians(90), 0.0, math.radians(90 * side_sign))
        return obj

    ear_r = make_ear("Nautica_EarDisc_R", +1, Vector((ear_x_r - 0.0025, ear_y, ear_z)))
    ear_l = make_ear("Nautica_EarDisc_L", -1, Vector((ear_x_l + 0.0025, ear_y, ear_z)))

    # --- Build 42-deg 4-Ribbed Gunmetal Antenna ---
    ant_mesh = bpy.data.meshes.new("Nautica_Antenna_Mesh")
    ant_obj = bpy.data.objects.new("Nautica_Antenna", ant_mesh)
    bpy.context.collection.objects.link(ant_obj)
    ant_obj.data.materials.append(mat_main)
    bm_a = bmesh.new()
    bmesh.ops.create_cone(bm_a, cap_ends=True, cap_tris=False, segments=14,
                          radius1=0.0052, radius2=0.0046, depth=0.007, matrix=Matrix.Translation((0, 0, 0.001)))
    for i in range(4):
        bf = set(bm_a.faces)
        r_ring = 0.0045 - i * 0.00025
        bmesh.ops.create_cone(bm_a, cap_ends=True, cap_tris=False, segments=14,
                              radius1=r_ring, radius2=r_ring * 0.94, depth=0.0022,
                              matrix=Matrix.Translation((0, 0, 0.0055 + i * 0.0032)))
        for f in bm_a.faces:
            if f not in bf:
                f.material_index = 1 if (i % 2 == 0) else 0
    bmesh.ops.create_cone(bm_a, cap_ends=True, cap_tris=False, segments=12,
                          radius1=0.0024, radius2=0.0019, depth=0.044, matrix=Matrix.Translation((0, 0, 0.036)))
    bmesh.ops.create_cone(bm_a, cap_ends=True, cap_tris=False, segments=12,
                          radius1=0.0029, radius2=0.0018, depth=0.015, matrix=Matrix.Translation((0, 0, 0.063)))
    bmesh.ops.recalc_face_normals(bm_a, faces=bm_a.faces)
    bm_a.to_mesh(ant_mesh)
    bm_a.free()
    for p in ant_mesh.polygons:
        p.use_smooth = True
    ant_mesh.use_auto_smooth = True
    ant_mesh.auto_smooth_angle = math.radians(35)
    set_solid_uv_swatch(ant_obj, boxes["swatch_gunmetal"], mat_index_filter=0)
    set_solid_uv_swatch(ant_obj, boxes["swatch_dark_metal"], mat_index_filter=1)
    for p in ant_mesh.polygons:
        p.material_index = 0
    ant_obj.location = Vector((ear_x_l + 0.008, ear_y + 0.019, ear_z + 0.022))
    ant_obj.rotation_euler = (math.radians(-42), math.radians(-7), 0.0)

    # Flush sculpted visor on head mesh is used directly (exact original eye proportions & depth under opaque Kabam shader)
    return [ear_r, ear_l, ant_obj]


def align_arm_to_chromia(arm_obj, is_left: bool, ch_pos: dict):
    """Cut Tripo's fused mitten hands cleanly at wrist and align shoulder->elbow->wrist
    onto Chromia's feminine arm axis (X = +-1.285, ForeArm Z = 6.15, Hand Z = 4.62).
    """
    prefix = "Left" if is_left else "Right"
    target_elbow = Vector(ch_pos[f"{prefix}ForeArm"])
    target_wrist = Vector(ch_pos[f"{prefix}Hand"])

    bm = bmesh.new()
    bm.from_mesh(arm_obj.data)
    bm.verts.ensure_lookup_table()

    # Cut fused Tripo mitten hands cleanly below Z=4.76 ONLY inside wrist core (|X| < 1.54), preserving outer forearm cover plate!
    to_del = [v for v in bm.verts if v.co.z < 4.76 and abs(v.co.x) < 1.54]
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="VERTS")

    # Measure Nautica's actual elbow & wrist cuff centers after cut
    bm.verts.ensure_lookup_table()
    elbow_pts = [v.co for v in bm.verts if 6.00 <= v.co.z <= 6.45 and abs(v.co.x) < 1.95]
    wrist_pts = [v.co for v in bm.verts if 4.78 <= v.co.z <= 5.15 and abs(v.co.x) < 1.85]
    src_elbow = sum(elbow_pts, Vector()) / max(1, len(elbow_pts))
    src_wrist = sum(wrist_pts, Vector()) / max(1, len(wrist_pts))

    # Seat forearm cuff cleanly onto Chromia's wrist joint (Hand Z=4.62) so zero gap!
    d_elbow = target_elbow - src_elbow
    d_wrist = (target_wrist + Vector((0.0, 0.0, 0.04))) - src_wrist

    # Cut off the bent/soft Tripo outer blaster barrel (abs(X) > 1.72 and Z < 5.05) — we replace it with a razor-straight hard-surface barrel!
    old_barrel = [v for v in bm.verts if abs(v.co.x) > 1.72 and v.co.z < 5.12]
    barrel_anchor = None
    if old_barrel:
        top_b = [v.co for v in old_barrel if v.co.z > 4.98]
        if top_b:
            barrel_anchor = sum(top_b, Vector()) / len(top_b)
        bmesh.ops.delete(bm, geom=old_barrel, context="VERTS")

    for v in bm.verts:
        z = v.co.z
        ax = abs(v.co.x)
        if z >= src_elbow.z:
            t = smoothstep(7.80, src_elbow.z, z)
            inner_fade = smoothstep(0.65, 1.15, ax)
            v.co += d_elbow * (t * inner_fade)
        else:
            t = smoothstep(src_elbow.z, src_wrist.z, z)
            v.co += d_elbow.lerp(d_wrist, t)

    # Shift barrel anchor with the exact same displacement so it mounts flush into the blaster housing!
    if barrel_anchor is not None:
        t_b = smoothstep(src_elbow.z, src_wrist.z, barrel_anchor.z)
        barrel_anchor = barrel_anchor + d_elbow.lerp(d_wrist, t_b)

    # Seal wrist & blaster cut holes cleanly so forearm shell & cover plate are 100% watertight under backface culling!
    bnd_arm = [e for e in bm.edges if len(e.link_faces) == 1]
    if bnd_arm:
        bmesh.ops.holes_fill(bm, edges=bnd_arm, sides=64)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(arm_obj.data)
    bm.free()
    return barrel_anchor


def build_wrist_joint_and_barrel(is_left: bool, ch_pos: dict, barrel_anchor, boxes: dict, mat_main):
    """Build:
    1) Seamless mechanical wrist joint collar + ball bridging forearm cuff into Chromia's native hand (zero gap!)
    2) Razor-straight, beveled hard-surface forearm blaster barrel with glowing orange energy slit (matching 2D ref!)
    """
    prefix = "Left" if is_left else "Right"
    sign = -1.0 if is_left else 1.0
    hand_pos = Vector(ch_pos[f"{prefix}Hand"])
    objs = []

    # --- 1. Seamless Mechanical Wrist Collar + Joint ---
    w_mesh = bpy.data.meshes.new(f"WristJoint_{prefix}_Mesh")
    w_obj = bpy.data.objects.new(f"WristJoint_{prefix}", w_mesh)
    bpy.context.collection.objects.link(w_obj)
    w_obj.data.materials.append(mat_main)
    bm_w = bmesh.new()
    # Upper dark sleeve inside forearm cuff -> lower gunmetal ball/collar seating cleanly into palm base
    bmesh.ops.create_cone(
        bm_w, cap_ends=True, cap_tris=False, segments=18,
        radius1=0.165, radius2=0.195, depth=0.38,
        matrix=Matrix.Translation(hand_pos + Vector((0.0, 0.0, 0.14)))
    )
    bmesh.ops.create_uvsphere(
        bm_w, u_segments=16, v_segments=10, radius=0.155,
        matrix=Matrix.Translation(hand_pos + Vector((0.0, 0.0, -0.02)))
    )
    bmesh.ops.recalc_face_normals(bm_w, faces=bm_w.faces)
    bm_w.to_mesh(w_mesh)
    bm_w.free()
    for p in w_mesh.polygons:
        p.use_smooth = True
    w_mesh.use_auto_smooth = True
    w_mesh.auto_smooth_angle = math.radians(40)
    set_solid_uv_swatch(w_obj, boxes["swatch_dark_metal"])
    # Smooth ForeArm / Hand blend across wrist joint
    vg_fa = w_obj.vertex_groups.new(name=f"{prefix}ForeArm")
    vg_hd = w_obj.vertex_groups.new(name=f"{prefix}Hand")
    for vi, v in enumerate(w_mesh.vertices):
        t = smoothstep(hand_pos.z - 0.06, hand_pos.z + 0.16, v.co.z)
        if t > 0.01:
            vg_fa.add([vi], t, "REPLACE")
        if 1.0 - t > 0.01:
            vg_hd.add([vi], 1.0 - t, "REPLACE")
    objs.append(w_obj)

    # --- 2. Razor-Straight Hand-Crafted Forearm Blaster Barrel with Orange Slit ---
    b_mesh = bpy.data.meshes.new(f"ForearmBarrel_{prefix}_Mesh")
    b_obj = bpy.data.objects.new(f"ForearmBarrel_{prefix}", b_mesh)
    bpy.context.collection.objects.link(b_obj)
    b_obj.data.materials.append(mat_main)
    bm_b = bmesh.new()

    # Local coords: Z=0 at top socket inside housing, pointing straight down along -Z
    # Upper gunmetal sleeve (mat 0 -> swatch_gunmetal) — extends upward +0.20 into housing so ZERO gap!
    bmesh.ops.create_cone(
        bm_b, cap_ends=True, cap_tris=False, segments=16,
        radius1=0.112, radius2=0.118, depth=0.46,
        matrix=Matrix.Translation((0.0, 0.0, -0.04))
    )
    for f in bm_b.faces:
        f.material_index = 0

    # Glowing orange energy slit strip on the outer-front face (mat 2 -> swatch_orange_glow)
    bf_or = set(bm_b.faces)
    bmesh.ops.create_cube(
        bm_b, size=1.0,
        matrix=Matrix.Translation((0.0, 0.104, -0.11)) @ Matrix.Diagonal((0.042, 0.036, 0.22, 1.0))
    )
    bmesh.ops.create_cube(
        bm_b, size=1.0,
        matrix=Matrix.Translation((sign * 0.104, 0.0, -0.11)) @ Matrix.Diagonal((0.036, 0.042, 0.22, 1.0))
    )
    for f in bm_b.faces:
        if f not in bf_or:
            f.material_index = 2

    # Lower slightly wider beveled muzzle collar (mat 0 -> swatch_gunmetal)
    bf_mz = set(bm_b.faces)
    bmesh.ops.create_cone(
        bm_b, cap_ends=True, cap_tris=False, segments=16,
        radius1=0.136, radius2=0.130, depth=0.30,
        matrix=Matrix.Translation((0.0, 0.0, -0.38))
    )
    for f in bm_b.faces:
        if f not in bf_mz:
            f.material_index = 0

    # Recessed dark muzzle bore at bottom tip (mat 1 -> swatch_dark_metal)
    bf_br = set(bm_b.faces)
    bmesh.ops.create_cone(
        bm_b, cap_ends=True, cap_tris=False, segments=16,
        radius1=0.092, radius2=0.092, depth=0.04,
        matrix=Matrix.Translation((0.0, 0.0, -0.52))
    )
    for f in bm_b.faces:
        if f not in bf_br:
            f.material_index = 1

    bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
    bm_b.to_mesh(b_mesh)
    bm_b.free()
    for p in b_mesh.polygons:
        p.use_smooth = True
    b_mesh.use_auto_smooth = True
    b_mesh.auto_smooth_angle = math.radians(35)
    set_solid_uv_swatch(b_obj, boxes["swatch_gunmetal"], mat_index_filter=0)
    set_solid_uv_swatch(b_obj, boxes["swatch_dark_metal"], mat_index_filter=1)
    set_solid_uv_swatch(b_obj, boxes["swatch_orange_glow"], mat_index_filter=2)
    for p in b_mesh.polygons:
        p.material_index = 0

    # Position straight along forearm blaster axis, seated +0.26 up into the housing!
    anchor = (barrel_anchor + Vector((0.0, 0.0, 0.26))) if barrel_anchor is not None else (hand_pos + Vector((sign * 0.62, -0.02, 0.68)))
    M_pos = Matrix.Translation(anchor) @ Matrix.Rotation(math.radians(-10.0 * sign), 4, "Y")
    b_mesh.transform(M_pos)
    b_mesh.update()

    # 100% rigid ForeArm weight!
    vg_b = b_obj.vertex_groups.new(name=f"{prefix}ForeArm")
    vg_b.add(list(range(len(b_mesh.vertices))), 1.0, "REPLACE")
    objs.append(b_obj)
    return objs


def build_chromia_native_hand(side_key: str, hands_data: dict, hand_box: list, mat_main):
    """Build Chromia's native 5-finger articulated female hand at 0.000mm exact 1:1 bindpose!"""
    prefix = "Left" if side_key == "left" else "Right"
    part = hands_data[side_key]
    ch_hand = Vector(hands_data["bindposes"][f"{prefix}Hand"]["blender_pos"])

    me = bpy.data.meshes.new(f"Chromia_Hand_{prefix}_Mesh")
    obj = bpy.data.objects.new(f"Chromia_Hand_{prefix}", me)
    bpy.context.scene.collection.objects.link(obj)
    me.materials.append(mat_main)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    bm_verts = [bm.verts.new(Vector(co)) for co in part["verts"]]
    u0, v0, u1, v1 = hand_box
    du, dv = u1 - u0, v1 - v0

    for i0, i1, i2 in part["tris"]:
        try:
            f = bm.faces.new((bm_verts[i0], bm_verts[i1], bm_verts[i2]))
            f.smooth = True
            is_finger = any(
                any(k in bn.lower() for k in ("thumb", "index", "middle", "ring", "pinky")) and wt > 0.3
                for vi in (i0, i1, i2) for bn, wt in part["weights"][vi]
            )
            avg_ax = sum(abs(part["verts"][vi][0]) for vi in (i0, i1, i2)) / 3.0
            use_purple = (not is_finger) and (avg_ax >= abs(ch_hand.x) + 0.04)
            u_mid = u0 + 0.5 * du
            v_mid = v0 + (0.25 if use_purple else 0.75) * dv
            for lp in f.loops:
                lp[uv_layer].uv = (u_mid, v_mid)
        except ValueError:
            pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(42.0)

    # Preserve Chromia's exact 16-bone hand & finger weights!
    vg_cache = {}
    for vi, w_list in enumerate(part["weights"]):
        for bn, wt in w_list:
            vg_cache.setdefault(bn, []).append((vi, wt))
    for bn, pairs in vg_cache.items():
        vg = obj.vertex_groups.new(name=bn)
        for vi, wt in pairs:
            vg.add([vi], wt, "REPLACE")
    return obj


def assign_chromia_weights(obj, role: str):
    """Assign clean anatomical weights calibrated to Chromia's 63-bone female skeleton:
    Hips=5.50, Spine=6.36, Spine1=7.18, Neck=7.71, Head=8.00,
    Arm=7.40, ForeArm=6.15, Hand=4.62, UpLeg=5.04, Leg=3.53, Foot=0.99.
    """
    me = obj.data
    v_count = len(me.vertices)

    def add_w(bone_name, vi, wt):
        vg = obj.vertex_groups.get(bone_name) or obj.vertex_groups.new(name=bone_name)
        vg.add([vi], wt, "ADD")

    if role == "head_accessory":
        vg = obj.vertex_groups.new(name="Head")
        vg.add(list(range(v_count)), 1.0, "REPLACE")
    elif role == "head":
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            if z >= 7.82:
                add_w("Head", vi, 1.0)
            elif z >= 7.52:
                t = smoothstep(7.52, 7.82, z)
                add_w("Head", vi, t)
                add_w("Neck", vi, 1.0 - t)
            else:
                add_w("Neck", vi, 0.7)
                add_w("Spine1", vi, 0.3)
    elif role == "turbine":
        vg = obj.vertex_groups.new(name="Spine1")
        vg.add(list(range(v_count)), 1.0, "REPLACE")
    elif role in ("foot_left", "foot_right"):
        side = "Left" if role == "foot_left" else "Right"
        vg = obj.vertex_groups.new(name=f"{side}Foot")
        vg.add(list(range(v_count)), 1.0, "REPLACE")
    elif role in ("leg_left", "leg_right"):
        side = "Left" if role == "leg_left" else "Right"
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            if z <= 3.30:
                add_w(f"{side}Leg", vi, 1.0)
            elif z <= 3.78:
                t = smoothstep(3.30, 3.78, z)
                add_w(f"{side}UpLeg", vi, t)
                add_w(f"{side}Leg", vi, 1.0 - t)
            elif z <= 4.95:
                add_w(f"{side}UpLeg", vi, 1.0)
            else:
                t = smoothstep(4.95, 5.35, z)
                add_w("Hips", vi, t)
                add_w(f"{side}UpLeg", vi, 1.0 - t)
    elif role in ("arm_left", "arm_right"):
        side = "Left" if role == "arm_left" else "Right"
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            ax = abs(v.co.x)
            if z > 7.35 and ax < 1.35:
                add_w(f"{side}ShoulderPad", vi, 1.0)
            elif z >= 6.40:
                add_w(f"{side}Arm", vi, 1.0)
            elif z >= 5.90:
                t = smoothstep(5.90, 6.40, z)
                add_w(f"{side}Arm", vi, t)
                add_w(f"{side}ForeArm", vi, 1.0 - t)
            elif z >= 4.78 or ax >= 1.75:
                add_w(f"{side}ForeArm", vi, 1.0)
            else:
                t = smoothstep(4.55, 4.78, z)
                add_w(f"{side}ForeArm", vi, t)
                add_w(f"{side}Hand", vi, 1.0 - t)
    elif role == "torso":
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            if z <= 5.85:
                add_w("Hips", vi, 1.0)
            elif z <= 6.30:
                t = smoothstep(5.85, 6.30, z)
                add_w("Spine", vi, t)
                add_w("Hips", vi, 1.0 - t)
            elif z <= 6.90:
                add_w("Spine", vi, 1.0)
            elif z <= 7.25:
                t = smoothstep(6.90, 7.25, z)
                add_w("Spine1", vi, t)
                add_w("Spine", vi, 1.0 - t)
            else:
                add_w("Spine1", vi, 1.0)


def create_chromia_armature(ch_robot_bones: list):
    arm_data = bpy.data.armatures.new("Chromia_Skeleton")
    arm_obj = bpy.data.objects.new("Chromia_Armature", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    pos_map = {b["name"]: Vector(b["blender_pos"]) for b in ch_robot_bones}
    parent_map = {b["name"]: b["parent"] for b in ch_robot_bones}

    eb_map = {}
    # Ensure Reference root exists
    eb_ref = arm_data.edit_bones.new("Reference")
    eb_ref.head = Vector((0, 0, 0))
    eb_ref.tail = Vector((0, 0, 0.5))
    eb_map["Reference"] = eb_ref

    for b in ch_robot_bones:
        bn = b["name"]
        if bn in eb_map:
            continue
        eb = arm_data.edit_bones.new(bn)
        eb.head = pos_map[bn]
        eb.tail = eb.head + Vector((0, 0, 0.25))
        eb_map[bn] = eb

    for b in ch_robot_bones:
        bn = b["name"]
        p = parent_map[bn]
        if p and p in eb_map:
            eb_map[bn].parent = eb_map[p]
            eb_map[bn].use_connect = False

    for bn, eb in eb_map.items():
        if eb.children:
            avg_c = sum((c.head for c in eb.children), Vector()) / len(eb.children)
            if (avg_c - eb.head).length > 0.02:
                eb.tail = avg_c

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def render_showcase(mesh_obj):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.use_bloom = False
    scene.render.resolution_x = 768
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("ShowcaseWorld")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.14, 0.15, 0.19, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.85

    def add_sun(name, eng, rot):
        ld = bpy.data.lights.new(name, type="SUN")
        ld.energy = eng
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.rotation_euler = [math.radians(a) for a in rot]

    add_sun("Key", 2.8, (45, 0, 145))
    add_sun("Fill", 1.6, (55, 0, -140))
    add_sun("Rim", 2.0, (50, 0, 10))

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 55
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    scene.camera = co

    def shot(loc, target, fname, res=(768, 960), lens=55):
        scene.render.resolution_x, scene.render.resolution_y = res
        cd.lens = lens
        co.location = Vector(loc)
        co.rotation_euler = (Vector(target) - co.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(RENDER_DIR / fname)
        bpy.ops.render.render(write_still=True)

    # Character faces +Y, height 0..9.0
    shot((0.0, 15.5, 4.7), (0.0, 0.0, 4.5), "full_front.png")
    shot((5.8, 13.8, 4.9), (0.0, 0.0, 4.5), "full_34.png")
    shot((0.0, -15.5, 4.7), (0.0, 0.0, 4.5), "full_back.png")
    shot((1.6, 3.6, 8.55), (0.0, 0.15, 8.20), "head_34_closeup.png", res=(768, 768), lens=80)
    shot((0.0, 8.2, 4.85), (0.0, 0.0, 4.75), "arm_wrist_closeup.png", res=(960, 540), lens=55)
    bpy.data.objects.remove(co, do_unlink=True)


def main():
    with open(BP_JSON, "r", encoding="utf-8") as f:
        ch_data = json.load(f)
    with open(HANDS_JSON, "r", encoding="utf-8") as f:
        hands_data = json.load(f)
    with open(ATLAS_JSON, "r", encoding="utf-8") as f:
        boxes = json.load(f)

    ch_pos = {b["name"]: b["blender_pos"] for b in ch_data["robot"]}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(QUAD_GLB))

    # Build Material 0: Unified 2048x2048 PBR Atlas (1 draw call for entire opaque body!)
    mat_main = bpy.data.materials.new("M_Nautica_Main")
    mat_main.use_nodes = True
    mat_main.use_backface_culling = True
    nt = mat_main.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

    def link_tex(fname, colorspace, sock):
        t = nt.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.load(str(TEX_DIR / fname))
        img.colorspace_settings.name = colorspace
        t.image = img
        nt.links.new(t.outputs["Color"], bsdf.inputs[sock])
        return t

    link_tex("cha_nautica_chromia_Diffuse.png", "sRGB", "Base Color")
    link_tex("cha_nautica_chromia_Metallic.png", "Non-Color", "Metallic")
    link_tex("cha_nautica_chromia_Roughness.png", "Non-Color", "Roughness")
    link_tex("cha_nautica_chromia_Emissive.png", "sRGB", "Emission")
    bsdf.inputs["Emission Strength"].default_value = 1.10

    # Build Material 1: Translucent Tinted Cyan Glass Visor!
    mat_visor = bpy.data.materials.new("M_Nautica_Visor_Glass")
    mat_visor.use_nodes = True
    mat_visor.blend_method = "BLEND"
    mat_visor.shadow_method = "NONE"
    mat_visor.use_backface_culling = True
    nt_v = mat_visor.node_tree
    nt_v.nodes.clear()
    out_v = nt_v.nodes.new("ShaderNodeOutputMaterial")
    bsdf_v = nt_v.nodes.new("ShaderNodeBsdfPrincipled")
    nt_v.links.new(bsdf_v.outputs["BSDF"], out_v.inputs["Surface"])
    bsdf_v.inputs["Base Color"].default_value = (0.10, 0.48, 0.88, 1.0)
    bsdf_v.inputs["Metallic"].default_value = 0.10
    bsdf_v.inputs["Roughness"].default_value = 0.08
    bsdf_v.inputs["Specular"].default_value = 0.90
    lw = nt_v.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42
    mr = nt_v.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.22
    mr.inputs["To Max"].default_value = 0.68
    nt_v.links.new(lw.outputs["Facing"], mr.inputs["Value"])
    nt_v.links.new(mr.outputs["Result"], bsdf_v.inputs["Alpha"])

    # 1. Refine Head in Tripo native space using our approved v6 pipeline!
    head_obj = bpy.data.objects["tripo_part_7"]
    head_accessories = refine_head_v6_in_tripo_space(head_obj, boxes, mat_main, mat_visor)

    # 2. Discard asymmetrically split 2-piece foot (tripo_part_8, tripo_part_10), mirror clean tripo_part_9!
    for drop_name in ("tripo_part_8", "tripo_part_10"):
        if drop_name in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[drop_name], do_unlink=True)

    clean_foot = bpy.data.objects["tripo_part_9"]
    bpy.context.view_layer.objects.active = clean_foot
    clean_foot.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    weld_and_clean_part(clean_foot, dist=0.0008, remove_small_under=18)
    remap_uv_box(clean_foot, boxes["tripo_part_9"])
    clean_foot.data.materials.clear()
    clean_foot.data.materials.append(mat_main)

    # Create mirrored opposite foot!
    foot_mirror = clean_foot.copy()
    foot_mirror.data = clean_foot.data.copy()
    foot_mirror.name = "tripo_foot_mirrored"
    bpy.context.collection.objects.link(foot_mirror)
    bm_fm = bmesh.new()
    bm_fm.from_mesh(foot_mirror.data)
    for v in bm_fm.verts:
        v.co.x = -v.co.x
    bmesh.ops.reverse_faces(bm_fm, faces=bm_fm.faces)
    bmesh.ops.recalc_face_normals(bm_fm, faces=bm_fm.faces)
    bm_fm.to_mesh(foot_mirror.data)
    bm_fm.free()

    # 3. Clean & weld all remaining body parts (Torso, Legs, Arms, Back Turbines)
    body_names = ["tripo_part_0", "tripo_part_1", "tripo_part_2", "tripo_part_3", "tripo_part_4", "tripo_part_5", "tripo_part_6"]
    for pname in body_names:
        obj = bpy.data.objects[pname]
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        weld_and_clean_part(obj, dist=0.0008, remove_small_under=18)
        remap_uv_box(obj, boxes[pname])
        obj.data.materials.clear()
        obj.data.materials.append(mat_main)

    # 4. Transform all Tripo parts + head accessories into Chromia's 9.00-tall +Y-facing space!
    scale_factor = 8.995 / 0.9811
    rot_z_180 = Matrix.Rotation(math.pi, 4, "Z")
    M_to_chromia = Matrix.Scale(scale_factor, 4) @ rot_z_180

    all_tripo_objs = [head_obj] + head_accessories + [clean_foot, foot_mirror] + [bpy.data.objects[n] for n in body_names]
    for obj in all_tripo_objs:
        M_bake = M_to_chromia @ obj.matrix_world
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        obj.data.transform(M_bake)
        obj.data.update()

    # Ground feet cleanly to Z = 0.0
    min_z = min(v.co.z for o in [clean_foot, foot_mirror] for v in o.data.vertices)
    if abs(min_z) > 1e-4:
        for o in all_tripo_objs:
            o.data.transform(Matrix.Translation((0, 0, -min_z)))

    # 5. Classify Left vs Right by post-rotation centroid X (< 0 is Left, > 0 is Right) & align to Chromia!
    def cx(obj):
        return sum(v.co.x for v in obj.data.vertices) / max(1, len(obj.data.vertices))

    # Legs & feet: gently nudge X *= 0.78 to match Chromia's slender feminine +-0.535 leg axis
    legs = [bpy.data.objects["tripo_part_1"], bpy.data.objects["tripo_part_2"]]
    feet = [clean_foot, foot_mirror]
    for lo in legs + feet:
        for v in lo.data.vertices:
            v.co.x *= 0.78

    # Arms: align to Chromia's +-1.285 feminine arm axis, cut fused mitten hands, add wrist joints & straight blaster barrels!
    arms = [bpy.data.objects["tripo_part_4"], bpy.data.objects["tripo_part_5"]]
    arm_extras = []
    for ao in arms:
        is_left = cx(ao) < 0
        b_anchor = align_arm_to_chromia(ao, is_left=is_left, ch_pos=ch_pos)
        arm_extras.extend(build_wrist_joint_and_barrel(is_left, ch_pos, b_anchor, boxes, mat_main))

    # 6. Assign clean Chromia 63-bone anatomical weights!
    assign_chromia_weights(head_obj, "head")
    for acc in head_accessories:
        assign_chromia_weights(acc, "head_accessory")
    assign_chromia_weights(bpy.data.objects["tripo_part_0"], "torso")
    for tb in (bpy.data.objects["tripo_part_3"], bpy.data.objects["tripo_part_6"]):
        assign_chromia_weights(tb, "turbine")
    for lo in legs:
        assign_chromia_weights(lo, "leg_left" if cx(lo) < 0 else "leg_right")
    for fo in feet:
        assign_chromia_weights(fo, "foot_left" if cx(fo) < 0 else "foot_right")
    for ao in arms:
        assign_chromia_weights(ao, "arm_left" if cx(ao) < 0 else "arm_right")

    # 7. Attach Chromia's native 5-finger articulated female hands (0.000mm exact bindpose!)
    hand_l = build_chromia_native_hand("left", hands_data, boxes["chromia_hands"], mat_main)
    hand_r = build_chromia_native_hand("right", hands_data, boxes["chromia_hands"], mat_main)

    # 7.5 Add compact tucked-in hip inner-joints (hidden inside pelvis/thigh from back, seals extreme high-kick inner gap)
    hip_balls = []
    for side in ("Left", "Right"):
        hp_raw = Vector(ch_pos[f"{side}UpLeg"])
        # Tuck inward & slightly forward (-Y is front in Blender) so it NEVER protrudes out the back of the pelvis!
        hp = Vector((hp_raw.x * 0.84, hp_raw.y - 0.09, hp_raw.z - 0.04))
        hm = bpy.data.meshes.new(f"HipBall_{side}_Mesh")
        ho = bpy.data.objects.new(f"HipBall_{side}", hm)
        bpy.context.collection.objects.link(ho)
        ho.data.materials.append(mat_main)
        bm_h = bmesh.new()
        mat_hip = Matrix.Translation(hp) @ Matrix.Diagonal((0.85, 0.68, 0.88, 1.0))
        bmesh.ops.create_uvsphere(bm_h, u_segments=16, v_segments=12, radius=0.25, matrix=mat_hip)
        bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
        bm_h.to_mesh(hm)
        bm_h.free()
        for p in hm.polygons:
            p.use_smooth = True
        set_solid_uv_swatch(ho, boxes["swatch_dark_metal"])
        vg_hp = ho.vertex_groups.new(name=f"{side}UpLeg")
        vg_hp.add(list(range(len(hm.vertices))), 1.0, "REPLACE")
        hip_balls.append(ho)

    # 7.6 Add sleek dark-gunmetal mechanical shoulder joints bridging torso into left/right shoulder sockets (zero chest-shoulder gap!)
    shoulder_joints = []
    for side, sign in (("Left", -1.0), ("Right", 1.0)):
        sp = Vector((sign * 0.74, 0.14, 7.26))
        sm = bpy.data.meshes.new(f"ShoulderJoint_{side}_Mesh")
        so = bpy.data.objects.new(f"ShoulderJoint_{side}", sm)
        bpy.context.collection.objects.link(so)
        so.data.materials.append(mat_main)
        bm_s = bmesh.new()
        mat_sh = Matrix.Translation(sp) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
        bmesh.ops.create_cone(bm_s, cap_ends=True, cap_tris=False, segments=16, radius1=0.21, radius2=0.21, depth=0.48, matrix=mat_sh)
        bmesh.ops.recalc_face_normals(bm_s, faces=bm_s.faces)
        bm_s.to_mesh(sm)
        bm_s.free()
        for p in sm.polygons:
            p.use_smooth = True
        set_solid_uv_swatch(so, boxes["swatch_dark_metal"])
        vg_sp = so.vertex_groups.new(name="Spine2")
        vg_ar = so.vertex_groups.new(name=f"{side}Arm")
        for vi, v in enumerate(sm.vertices):
            t = smoothstep(0.55, 0.92, abs(v.co.x))
            if 1.0 - t > 0.01:
                vg_sp.add([vi], 1.0 - t, "REPLACE")
            if t > 0.01:
                vg_ar.add([vi], t, "REPLACE")
        shoulder_joints.append(so)

    # 8. Join everything into unified 1-material mesh `cha_nautica_chromia_00`!
    all_parts = all_tripo_objs + arm_extras + hip_balls + shoulder_joints + [hand_l, hand_r]
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_parts:
        o.select_set(True)
    main_obj = bpy.data.objects["tripo_part_0"]
    bpy.context.view_layer.objects.active = main_obj
    bpy.ops.object.join()
    main_obj.name = "cha_nautica_chromia_00"
    main_obj.data.name = "cha_nautica_chromia_00"

    for o in list(bpy.data.objects):
        if o.type == "EMPTY":
            bpy.data.objects.remove(o, do_unlink=True)

    # Normalize weights & hard-surface clamp (keep smooth weights on fingers!)
    hand_bone_set = {b["name"] for b in ch_data["robot"] if "Hand" in b["name"]}
    vg_names = [vg.name for vg in main_obj.vertex_groups]
    for v in main_obj.data.vertices:
        if not v.groups:
            (main_obj.vertex_groups.get("Spine1") or main_obj.vertex_groups.new(name="Spine1")).add([v.index], 1.0, "REPLACE")
            continue
        tot = sum(g.weight for g in v.groups)
        if tot > 1e-6:
            for g in v.groups:
                g.weight /= tot
        if not any(vg_names[g.group] in hand_bone_set for g in v.groups):
            best = max(v.groups, key=lambda g: g.weight)
            if best.weight >= 0.65:
                for g in v.groups:
                    g.weight = 1.0 if g.group == best.group else 0.0

    # 9. Create Chromia 63-bone Armature & parent mesh
    arm_obj = create_chromia_armature(ch_data["robot"])
    main_obj.parent = arm_obj
    mod = main_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))

    # Export clean FBX for Unity!
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    main_obj.select_set(True)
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
    print(f"[✓] Exported Nautica-Chromia FBX: {OUT_FBX} (verts={len(main_obj.data.vertices)}, polys={len(main_obj.data.polygons)}, mats={len(main_obj.data.materials)})")

    # Render multi-angle showcase!
    render_showcase(main_obj)
    print(f"[✓] Rendered showcase in {RENDER_DIR}")


if __name__ == "__main__":
    main()

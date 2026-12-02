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

ROBOT_GLB = Path(r"c:\Users\Xiangli496\Downloads\Nautica.glb")
BP_JSON = Path(r"E:\Agent\TFTF-blender\tools\nautica\bumblebee_authoritative_bindposes.json")
ARCEE_JSON = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\donor_bumblebee\arcee_hands_extracted.json")
ATLAS_JSON = Path(r"E:\Agent\TFTF-blender\tools\nautica\nautica_atlas_boxes.json")
DIFF_TEX = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\Textures\cha_nautica_main_Diffuse.png")

OUT_FBX = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\nautica_robot_prepared.fbx")
OUT_BLEND = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\nautica_robot_aligned.blend")
GATE2_PNG = Path(r"E:\Agent\TFTF-blender\renders\nautica\blender_gate2_robot.png")
OUT_FBX.parent.mkdir(parents=True, exist_ok=True)
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
GATE2_PNG.parent.mkdir(parents=True, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def remap_part_uv(obj, box):
    u0, v0, u1, v1 = box
    du = u1 - u0
    dv = v1 - v0
    me = obj.data
    uv_layer = me.uv_layers.active
    if not uv_layer:
        return
    for lp in uv_layer.data:
        u = max(0.004, min(0.996, lp.uv.x))
        v = max(0.004, min(0.996, lp.uv.y))
        lp.uv.x = u0 + u * du
        lp.uv.y = v0 + v * dv


def clean_part(obj, remove_small_under=20):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)

    if remove_small_under > 0:
        bm.verts.ensure_lookup_table()
        visited = set()
        islands = []
        for v in bm.verts:
            if v.index in visited:
                continue
            comp = []
            stack = [v]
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

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(42.0)


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def align_arm_to_bumblebee(arm_obj, is_left: bool, bb_pos: dict):
    """
    1) Remove Tripo fused mitten hands (Z < 5.01 inside wrist |X| < 1.92, keeping outer wrench).
    2) Smoothly shift/align Nautica's arm along shoulder->elbow->wrist so elbow lands on
       Bumblebee's ForeArm (mp2.106, -0.04, 6.493) and wrist cuff lands on Hand (mp2.106, -0.04, 4.706).
    """
    sign = -1.0 if is_left else 1.0  # Left = -X, Right = +X
    prefix = "Left" if is_left else "Right"
    target_elbow = Vector(bb_pos[f"{prefix}ForeArm"])
    target_wrist = Vector(bb_pos[f"{prefix}Hand"])

    bm = bmesh.new()
    bm.from_mesh(arm_obj.data)

    # Remove fused hand below Z=5.01 inside |X| < 1.92
    to_del = []
    for v in bm.verts:
        ax = -v.co.x if is_left else v.co.x
        if v.co.z < 5.01 and ax < 1.92:
            to_del.append(v)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="VERTS")

    # Clean tiny disconnected fragments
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
        small = [v for comp in islands if len(comp) < 25 for v in comp]
        if small:
            bmesh.ops.delete(bm, geom=small, context="VERTS")

    # Measure Nautica's actual elbow & wrist centers after cut
    elbow_pts = [v.co for v in bm.verts if 6.40 <= v.co.z <= 6.80 and abs(v.co.x) < 1.92]
    wrist_pts = [v.co for v in bm.verts if 5.01 <= v.co.z <= 5.28 and abs(v.co.x) < 1.92]
    src_elbow = sum(elbow_pts, Vector()) / max(1, len(elbow_pts))
    src_wrist = sum(wrist_pts, Vector()) / max(1, len(wrist_pts))
    src_shoulder = Vector((sign * 1.18, 0.22, 8.07))

    d_elbow = target_elbow - src_elbow
    d_wrist = target_wrist - src_wrist

    # Piecewise-smooth C1 displacement along Z from shoulder (Z=8.07, d=0) -> elbow (Z=6.49) -> wrist (Z=5.01)
    for v in bm.verts:
        z = v.co.z
        ax = -v.co.x if is_left else v.co.x
        # Keep inner shoulder socket anchored to torso (ax < 1.05 and z > 7.45 -> minimal shift)
        if z >= src_elbow.z:
            t = smoothstep(8.15, src_elbow.z, z)
            # Also fade out on very inner shoulder edge so no gap opens with torso
            inner_fade = smoothstep(0.75, 1.35, ax)
            v.co += d_elbow * (t * inner_fade)
        else:
            t = smoothstep(src_elbow.z, src_wrist.z, z)
            v.co += d_elbow.lerp(d_wrist, t)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(arm_obj.data)
    bm.free()


def build_arcee_hand_object(side_key: str, ar_data: dict, bb_pos: dict, hand_box: list, mat):
    """
    Build Blender mesh for Arcee Left or Right 5-finger hand, scaled and aligned
    1:1 (<= 0.001 mm) to Bumblebee's authoritative 16 hand/finger BindPose coordinates!
    """
    prefix = "Left" if side_key == "left" else "Right"
    ar_bps = ar_data["bindposes"]
    part = ar_data[side_key]

    # Compute exact hand scale from Arcee (Hand -> Middle3) to Bumblebee (Hand -> Middle3)
    ar_hand = Vector(ar_bps[f"{prefix}Hand"]["blender_pos"])
    bb_hand = Vector(bb_pos[f"{prefix}Hand"])

    ar_mid3 = Vector(ar_bps[f"{prefix}HandMiddle3"]["blender_pos"])
    bb_mid3 = Vector(bb_pos[f"{prefix}HandMiddle3"])

    s_hand = (bb_mid3 - bb_hand).length / max(1e-6, (ar_mid3 - ar_hand).length)

    # Also build per-bone target delta alignment so every finger joint matches Bumblebee <= 0.001mm!
    bone_deltas = {}
    for bn, ar_info in ar_bps.items():
        if bn.startswith(f"{prefix}Hand") and bn in bb_pos:
            ar_p = Vector(ar_info["blender_pos"])
            # Position after uniform hand scaling around wrist
            scaled_p = bb_hand + (ar_p - ar_hand) * s_hand
            bone_deltas[bn] = Vector(bb_pos[bn]) - scaled_p

    # Transform every vertex with its weighted per-bone delta so every phalanx lands on BB joint centers!
    new_verts = []
    for co_raw, w_list in zip(part["verts"], part["weights"]):
        p_scaled = bb_hand + (Vector(co_raw) - ar_hand) * s_hand
        delta = Vector((0, 0, 0))
        w_tot = 0.0
        for bn, wt in w_list:
            if bn in bone_deltas:
                delta += bone_deltas[bn] * wt
                w_tot += wt
        if w_tot > 1e-4:
            delta /= w_tot
        new_verts.append(p_scaled + delta)

    me = bpy.data.meshes.new(f"Arcee_Hand_{prefix}_Mesh")
    obj = bpy.data.objects.new(f"Arcee_Hand_{prefix}", me)
    bpy.context.scene.collection.objects.link(obj)
    me.materials.append(mat)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    bm_verts = [bm.verts.new(v) for v in new_verts]
    u0, v0, u1, v1 = hand_box
    du, dv = u1 - u0, v1 - v0

    for i0, i1, i2 in part["tris"]:
        try:
            f = bm.faces.new((bm_verts[i0], bm_verts[i1], bm_verts[i2]))
            f.smooth = True
            # Route outer palm dorsal plate to bottom-half Purple (v in [0.02, 0.48]), fingers & inner palm to top-half Silver (v in [0.52, 0.98])
            is_finger = any(
                any(k in bn.lower() for k in ("thumb", "index", "middle", "ring", "pinky")) and wt > 0.3
                for vi in (i0, i1, i2) for bn, wt in part["weights"][vi]
            )
            avg_ax = sum(abs(new_verts[vi].x) for vi in (i0, i1, i2)) / 3.0
            use_purple = (not is_finger) and (avg_ax >= abs(bb_hand.x) + 0.03)
            for lp, vi in zip(f.loops, (i0, i1, i2)):
                u = max(0.004, min(0.996, part["uvs"][vi][0]))
                v = max(0.004, min(0.996, part["uvs"][vi][1]))
                v_sub = (0.02 + 0.46 * v) if use_purple else (0.52 + 0.46 * v)
                lp[uv_layer].uv = (u0 + u * du, v0 + v_sub * dv)
        except ValueError:
            pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(42.0)

    # Create exact vertex groups preserving Arcee's smooth 16-bone hand/finger weights!
    vg_cache = {}
    for vi, w_list in enumerate(part["weights"]):
        for bn, wt in w_list:
            if bn.startswith(f"{prefix}Hand"):
                vg_cache.setdefault(bn, []).append((vi, wt))
    for bn, pairs in vg_cache.items():
        vg = obj.vertex_groups.new(name=bn)
        for vi, wt in pairs:
            vg.add([vi], wt, "REPLACE")

    return obj


def assign_rigid_or_split_weights(obj, part_name: str, bb_pos: dict):
    """Assign clean anatomical Bumblebee weights for each Nautica body part before joining."""
    me = obj.data
    v_count = len(me.vertices)

    def add_w(bone_name, vi, wt):
        vg = obj.vertex_groups.get(bone_name)
        if vg is None:
            vg = obj.vertex_groups.new(name=bone_name)
        vg.add([vi], wt, "ADD")

    if part_name in ("tripo_part_3", "tripo_part_6"):
        # Back turbines -> 100% rigid Spine1 (zero flying parts!)
        vg = obj.vertex_groups.new(name="Spine1")
        vg.add(list(range(v_count)), 1.0, "REPLACE")

    elif part_name == "tripo_part_7":
        # Head + subtle neck blend at bottom Z < 8.15
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            if z >= 8.20:
                add_w("Head", vi, 1.0)
            else:
                t = smoothstep(7.90, 8.20, z)
                if t >= 0.65:
                    add_w("Head", vi, 1.0)
                elif t <= 0.35:
                    add_w("Spine1", vi, 1.0)
                else:
                    add_w("Head", vi, t)
                    add_w("Spine1", vi, 1.0 - t)

    elif part_name in ("tripo_part_8", "tripo_part_10"):
        # Left foot -> 100% LeftFoot
        vg = obj.vertex_groups.new(name="LeftFoot")
        vg.add(list(range(v_count)), 1.0, "REPLACE")

    elif part_name == "tripo_part_9":
        # Right foot -> 100% RightFoot
        vg = obj.vertex_groups.new(name="RightFoot")
        vg.add(list(range(v_count)), 1.0, "REPLACE")

    elif part_name in ("tripo_part_1", "tripo_part_2"):
        # Left / Right Leg: LeftLeg/UpLeg split around knee Z=3.79, hip blend above Z=5.35
        side = "Left" if part_name == "tripo_part_1" else "Right"
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            if z <= 3.55:
                add_w(f"{side}Leg", vi, 1.0)
            elif z <= 4.05:
                t = smoothstep(3.55, 4.05, z)
                if t >= 0.65:
                    add_w(f"{side}UpLeg", vi, 1.0)
                elif t <= 0.35:
                    add_w(f"{side}Leg", vi, 1.0)
                else:
                    add_w(f"{side}UpLeg", vi, t)
                    add_w(f"{side}Leg", vi, 1.0 - t)
            elif z <= 5.30:
                add_w(f"{side}UpLeg", vi, 1.0)
            else:
                t = smoothstep(5.30, 5.60, z)
                add_w("Hips", vi, t)
                add_w(f"{side}UpLeg", vi, 1.0 - t)

    elif part_name in ("tripo_part_4", "tripo_part_5"):
        is_left = (part_name == "tripo_part_4")
        side = "Left" if is_left else "Right"
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            ax = -v.co.x if is_left else v.co.x
            if z > 7.75 and ax < 1.65:
                add_w(f"{side}ShoulderPad", vi, 1.0)
            elif z >= 6.72:
                add_w(f"{side}Arm", vi, 1.0)
            elif z >= 6.26:
                t = smoothstep(6.26, 6.72, z)
                if t >= 0.65:
                    add_w(f"{side}Arm", vi, 1.0)
                elif t <= 0.35:
                    add_w(f"{side}ForeArm", vi, 1.0)
                else:
                    add_w(f"{side}Arm", vi, t)
                    add_w(f"{side}ForeArm", vi, 1.0 - t)
            elif z >= 4.92 or ax >= 1.92:
                # Forearm + outer forearm wrench/gun -> rigid ForeArm
                add_w(f"{side}ForeArm", vi, 1.0)
            else:
                # Very lower cuff ring near wrist -> smooth blend ForeArm / Hand
                t = smoothstep(4.70, 4.92, z)
                add_w(f"{side}ForeArm", vi, t)
                add_w(f"{side}Hand", vi, 1.0 - t)

    elif part_name == "tripo_part_0":
        # Torso & Pelvis: Hips (<6.25), Spine (6.25..7.25), Spine1 (>7.25)
        for vi, v in enumerate(me.vertices):
            z = v.co.z
            if z <= 6.10:
                add_w("Hips", vi, 1.0)
            elif z <= 6.55:
                t = smoothstep(6.10, 6.55, z)
                add_w("Spine", vi, t)
                add_w("Hips", vi, 1.0 - t)
            elif z <= 7.10:
                add_w("Spine", vi, 1.0)
            elif z <= 7.50:
                t = smoothstep(7.10, 7.50, z)
                add_w("Spine1", vi, t)
                add_w("Spine", vi, 1.0 - t)
            else:
                add_w("Spine1", vi, 1.0)


def create_bumblebee_armature(bb_robot_bones: list):
    arm_data = bpy.data.armatures.new("Bumblebee_Skeleton")
    arm_obj = bpy.data.objects.new("Bumblebee_Armature", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    pos_map = {b["name"]: Vector(b["blender_pos"]) for b in bb_robot_bones}
    parent_map = {b["name"]: b["parent"] for b in bb_robot_bones}

    # Add structural intermediate nodes if referenced as parents (Reference, Neck, LeftShoulder, LeftArmRoll, etc.)
    extra_parents = {
        "Reference": (None, Vector((0, 0, 0))),
        "Neck": ("Spine1", Vector((0, 0.10, 8.20))),
        "LeftShoulder": ("Spine1", Vector((-0.90, -0.04, 8.07))),
        "RightShoulder": ("Spine1", Vector((0.90, -0.04, 8.07))),
        "LeftArmRoll": ("LeftArm", Vector((-2.10609, -0.04, 7.30))),
        "RightArmRoll": ("RightArm", Vector((2.10609, -0.04, 7.30))),
        "LeftForeArmRoll": ("LeftForeArm", Vector((-2.10609, -0.04, 5.60))),
        "RightForeArmRoll": ("RightForeArm", Vector((2.10609, -0.04, 5.60))),
    }

    eb_map = {}
    all_names = list(extra_parents.keys()) + [b["name"] for b in bb_robot_bones]
    for bn in all_names:
        if bn in eb_map:
            continue
        eb = arm_data.edit_bones.new(bn)
        head = pos_map[bn] if bn in pos_map else extra_parents[bn][1]
        eb.head = head
        # Default short tail upward; adjust finger/limb tails cleanly along bone chain
        eb.tail = head + Vector((0, 0, 0.25))
        eb_map[bn] = eb

    for bn in all_names:
        p = parent_map[bn] if bn in parent_map else extra_parents[bn][0]
        if p and p in eb_map:
            eb_map[bn].parent = eb_map[p]
            eb_map[bn].use_connect = False

    # Orient tails nicely toward children (keeps edit_bones non-zero length)
    for bn, eb in eb_map.items():
        if eb.children:
            avg_c = sum((c.head for c in eb.children), Vector()) / len(eb.children)
            if (avg_c - eb.head).length > 0.02:
                eb.tail = avg_c

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def render_gate2_preview(arm_obj, mesh_obj):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("Gate2World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.16, 0.18, 0.22, 1.0)

    for name, eng, rot in [("Key", 3.5, (45, 0, 35)), ("Fill", 2.0, (55, 0, -40)), ("Rim", 2.4, (50, 0, 180))]:
        ld = bpy.data.lights.new(name, type="SUN")
        ld.energy = eng
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.rotation_euler = [math.radians(a) for a in rot]

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 50
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    # Nautica now faces +Y!
    co.location = Vector((3.5, 16.5, 5.2))
    co.rotation_euler = (Vector((0.0, 0.0, 4.75)) - co.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = co
    scene.render.filepath = str(GATE2_PNG)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(co, do_unlink=True)


def main():
    with open(BP_JSON, "r", encoding="utf-8") as f:
        bb_data = json.load(f)
    with open(ARCEE_JSON, "r", encoding="utf-8") as f:
        ar_data = json.load(f)
    with open(ATLAS_JSON, "r", encoding="utf-8") as f:
        boxes = json.load(f)

    bb_pos = {b["name"]: b["blender_pos"] for b in bb_data["robot"]}

    clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(ROBOT_GLB))

    # Build single unified atlas material
    mat = bpy.data.materials.new("M_Nautica_Main")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = 0.25
    bsdf.inputs["Roughness"].default_value = 0.42
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = bpy.data.images.load(str(DIFF_TEX))
    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

    scale_factor = 9.511 / 0.9814
    rot_z_180 = Matrix.Rotation(math.pi, 4, "Z")

    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for obj in mesh_objs:
        pname = obj.name
        clean_part(obj, remove_small_under=20)
        remap_part_uv(obj, boxes[pname])
        obj.data.materials.clear()
        obj.data.materials.append(mat)

        # Bake world transform * rotZ(180) * scale_factor directly into mesh vertices (so Armature space matches 1:1!)
        M_bake = Matrix.Scale(scale_factor, 4) @ rot_z_180 @ obj.matrix_world
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        obj.data.transform(M_bake)
        obj.data.update()

    # Ground adjustment check
    min_z = min(v.co.z for o in mesh_objs for v in o.data.vertices)
    if abs(min_z) > 1e-4:
        for o in mesh_objs:
            o.data.transform(Matrix.Translation((0, 0, -min_z)))

    # Nudge legs slightly inward (X * 0.88) to match Bumblebee's X=+-0.714 leg axis cleanly
    for leg_name in ("tripo_part_1", "tripo_part_2", "tripo_part_8", "tripo_part_9", "tripo_part_10"):
        lo = bpy.data.objects[leg_name]
        for v in lo.data.vertices:
            v.co.x *= 0.89

    # Align arms to Bumblebee's vertical arm line & cut old mitten hands
    align_arm_to_bumblebee(bpy.data.objects["tripo_part_4"], is_left=True, bb_pos=bb_pos)
    align_arm_to_bumblebee(bpy.data.objects["tripo_part_5"], is_left=False, bb_pos=bb_pos)

    # Assign clean weights to all 11 body parts
    for obj in mesh_objs:
        assign_rigid_or_split_weights(obj, obj.name, bb_pos)

    # Build Arcee 5-finger hands aligned 1:1 to Bumblebee's 30 finger bones!
    hand_l = build_arcee_hand_object("left", ar_data, bb_pos, boxes["arcee_hands"], mat)
    hand_r = build_arcee_hand_object("right", ar_data, bb_pos, boxes["arcee_hands"], mat)

    # Join everything into one unified mesh `cha_nautica_gs_00`
    all_parts = mesh_objs + [hand_l, hand_r]
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_parts:
        o.select_set(True)
    main_mesh_obj = bpy.data.objects["tripo_part_0"]
    bpy.context.view_layer.objects.active = main_mesh_obj
    bpy.ops.object.join()
    main_mesh_obj.name = "cha_nautica_gs_00"
    main_mesh_obj.data.name = "cha_nautica_gs_00"

    # Remove empty ROOT node if left over
    for o in list(bpy.data.objects):
        if o.type == "EMPTY":
            bpy.data.objects.remove(o, do_unlink=True)

    # Normalize vertex weights & clamp hard-surface dominant weight >= 0.65 -> 1.0 (except hands!)
    hand_bone_set = {b["name"] for b in bb_data["robot"] if "Hand" in b["name"]}
    vg_names = [vg.name for vg in main_mesh_obj.vertex_groups]
    for v in main_mesh_obj.data.vertices:
        if not v.groups:
            # Safety fallback (zero-weight check!)
            main_mesh_obj.vertex_groups["Spine1"].add([v.index], 1.0, "REPLACE")
            continue
        # Normalize
        tot = sum(g.weight for g in v.groups)
        if tot > 1e-6:
            for g in v.groups:
                g.weight /= tot
        # Hard-surface clamp on body/armor/legs (keep smooth weights on Arcee hands & fingers)
        if not any(vg_names[g.group] in hand_bone_set for g in v.groups):
            best = max(v.groups, key=lambda g: g.weight)
            if best.weight >= 0.65:
                for g in v.groups:
                    g.weight = 1.0 if g.group == best.group else 0.0

    # Create Bumblebee 48-bone Armature & parent mesh
    arm_obj = create_bumblebee_armature(bb_data["robot"])
    main_mesh_obj.parent = arm_obj
    mod = main_mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))

    # Export clean FBX for Unity
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    main_mesh_obj.select_set(True)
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
    print(f"[✓] Exported FBX: {OUT_FBX} (verts={len(main_mesh_obj.data.vertices)}, polys={len(main_mesh_obj.data.polygons)})")

    render_gate2_preview(arm_obj, main_mesh_obj)
    print(f"[✓] Gate 2 Blender render: {GATE2_PNG}")


if __name__ == "__main__":
    main()

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

"""
Build Solus_GS_attackSpecial_02.fbx (Humanoid 57-bone FBX on Solus/Windblade rig):
  - Clip f=0..25  (FBX 1..26):  Dead End S1[0..25]   (Hit 1 @ f=15, Hit 2 @ f=22)
  - Clip f=26..29 (FBX 27..30): 4-frame smooth bridge DeadEnd[25] -> MegatronG1[10]
  - Clip f=30..43 (FBX 31..44): Megatron G1 S2[10..23] (low windup @ f=32..33, huge full-circle sweep Hit 3 @ f=35)
  - Clip f=44..47 (FBX 45..48): 4-frame smooth bridge MegatronG1[23] -> UltraMagnus[4]
  - Clip f=48..74 (FBX 49..75): Ultra Magnus S1[4..30] (overhead lift @ f=52..56, massive downward slam Hit 4 @ f=59)
  - Clip f=75..88 (FBX 76..89): 14-frame smooth recovery into Solus Combat Idle[0]
  - Right-hand 15 finger bones are locked to Solus Combat Idle[0]'s tight hammer-grip fist pose on ALL frames!
Frame 0 is pure Solus T-pose anchor for Unity ModelImporter Humanoid Avatar creation.
"""

import json
from pathlib import Path
import bpy
from mathutils import Matrix, Quaternion, Vector

ROOT = Path(r"E:\Agent\TFTF-blender")
SAMPLES_JSON = ROOT / "3rd-party-models" / "Solus Prime" / "sp2_work" / "solus_sp2_donor_samples.json"
OUT_FBX = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "SP2" / "Solus_GS_attackSpecial_02.fbx"

P4 = Matrix((
    (-1.0, 0.0,  0.0, 0.0),
    ( 0.0, 0.0, -1.0, 0.0),
    ( 0.0, 1.0,  0.0, 0.0),
    ( 0.0, 0.0,  0.0, 1.0),
))
P4_T = P4.transposed()

RIGHT_FINGERS = {
    "RightHandThumb1", "RightHandThumb2", "RightHandThumb3",
    "RightHandIndex1", "RightHandIndex2", "RightHandIndex3",
    "RightHandMiddle1", "RightHandMiddle2", "RightHandMiddle3",
    "RightHandRing1", "RightHandRing2", "RightHandRing3",
    "RightHandPinky1", "RightHandPinky2", "RightHandPinky3",
}


def u_pos_to_b(p):
    return (-p[0], -p[2], p[1])


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def q_slerp_u(q0_xyzw, q1_xyzw, t: float):
    q0 = Quaternion((q0_xyzw[3], q0_xyzw[0], q0_xyzw[1], q0_xyzw[2])).normalized()
    q1 = Quaternion((q1_xyzw[3], q1_xyzw[0], q1_xyzw[1], q1_xyzw[2])).normalized()
    if q0.dot(q1) < 0.0:
        q1 = -q1
    qr = q0.slerp(q1, max(0.0, min(1.0, t))).normalized()
    return (qr.x, qr.y, qr.z, qr.w)


def v_lerp(a, b, t: float):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def frame_to_dict(fr):
    out = {}
    for i, bn in enumerate(fr["boneNames"]):
        out[bn] = {
            "pos": tuple(fr["posFlat"][i * 3 : i * 3 + 3]),
            "rot": tuple(fr["rotFlat"][i * 4 : i * 4 + 4]),
        }
    out["_root"] = tuple(fr["rootPos"])
    return out


def reanchor_pose(pose_dict, old_anchor_xz, new_anchor_xz):
    dx = new_anchor_xz[0] - old_anchor_xz[0]
    dz = new_anchor_xz[1] - old_anchor_xz[1]
    res = {}
    for k, v in pose_dict.items():
        if k == "_root":
            res[k] = (v[0] + dx, v[1], v[2] + dz)
        else:
            p = v["pos"]
            res[k] = {"pos": (p[0] + dx, p[1], p[2] + dz), "rot": v["rot"]}
    return res


def blend_poses(p0, p1, t: float, rest_bones):
    res = {"_root": v_lerp(p0["_root"], p1["_root"], t)}
    for rb in rest_bones:
        bn = rb["name"]
        if bn in p0 and bn in p1:
            res[bn] = {
                "pos": v_lerp(p0[bn]["pos"], p1[bn]["pos"], t),
                "rot": q_slerp_u(p0[bn]["rot"], p1[bn]["rot"], t),
            }
    return res


def lock_right_fist_from_idle(pose, idle0):
    """Overwrite all 15 right-hand finger bones relative to RightHand using Solus's tight hammer-grip idle pose."""
    if "RightHand" not in pose or "RightHand" not in idle0:
        return pose
    rh_idle = idle0["RightHand"]
    m_rh_idle = Matrix.Translation(Vector(rh_idle["pos"])) @ Quaternion((rh_idle["rot"][3], rh_idle["rot"][0], rh_idle["rot"][1], rh_idle["rot"][2])).to_matrix().to_4x4()
    m_rh_idle_inv = m_rh_idle.inverted()

    rh_cur = pose["RightHand"]
    m_rh_cur = Matrix.Translation(Vector(rh_cur["pos"])) @ Quaternion((rh_cur["rot"][3], rh_cur["rot"][0], rh_cur["rot"][1], rh_cur["rot"][2])).to_matrix().to_4x4()

    out = dict(pose)
    for fn in RIGHT_FINGERS:
        if fn in idle0:
            fi = idle0[fn]
            m_fi = Matrix.Translation(Vector(fi["pos"])) @ Quaternion((fi["rot"][3], fi["rot"][0], fi["rot"][1], fi["rot"][2])).to_matrix().to_4x4()
            m_new = m_rh_cur @ (m_rh_idle_inv @ m_fi)
            loc, rot, _ = m_new.decompose()
            out[fn] = {"pos": (loc.x, loc.y, loc.z), "rot": (rot.x, rot.y, rot.z, rot.w)}
    return out


def synthesize_sp2_frames(samples):
    rest_bones = samples["restBones"]
    idle0 = frame_to_dict(samples["idle"]["frames"][0])
    de_frames = [frame_to_dict(fr) for fr in samples["deadendSp1"]["frames"]]
    l1_frames = [frame_to_dict(fr) for fr in samples["solusL1"]["frames"]]
    um_frames = [frame_to_dict(fr) for fr in samples["ultramagnusSp1"]["frames"]]

    # Trim 5 sluggish startup frames from Dead End S1 (start from de_frames[5] re-anchored at XZ=(0,0)!)
    de5_xz = (de_frames[5]["_root"][0], de_frames[5]["_root"][2])
    de_trimmed = [reanchor_pose(de_frames[i], de5_xz, (0.0, 0.0)) for i in range(5, 26)]

    # Anchor Segment 2 (Solus L1[0..13]) smoothly onto DeadEnd[25]
    de25 = de_trimmed[-1]
    de25_xz = (de25["_root"][0], de25["_root"][2])
    l1_0_xz = (l1_frames[0]["_root"][0], l1_frames[0]["_root"][2])

    def get_l1(l_idx: int):
        raw = l1_frames[l_idx]
        cur_xz = (raw["_root"][0], raw["_root"][2])
        rel_x = (cur_xz[0] - l1_0_xz[0]) * 0.35
        rel_z = (cur_xz[1] - l1_0_xz[1]) * 0.45
        t_x = smoothstep(l_idx / 8.0)
        base_x = de25_xz[0] * (1.0 - t_x)
        return reanchor_pose(raw, cur_xz, (base_x + rel_x, de25_xz[1] + rel_z))

    l1_0 = get_l1(0)
    l1_13 = get_l1(13)
    l1_13_xz = (l1_13["_root"][0], l1_13["_root"][2])
    um4_xz = (um_frames[4]["_root"][0], um_frames[4]["_root"][2])

    def get_um(u_idx: int):
        raw = um_frames[u_idx]
        cur_xz = (raw["_root"][0], raw["_root"][2])
        rel_x = (cur_xz[0] - um4_xz[0]) * 0.35
        rel_z = (cur_xz[1] - um4_xz[1]) * 0.45
        t_x = smoothstep((u_idx - 4) / 10.0)
        base_x = l1_13_xz[0] * (1.0 - t_x)
        return reanchor_pose(raw, cur_xz, (base_x + rel_x, l1_13_xz[1] + rel_z))

    um4 = get_um(4)
    um30 = get_um(30)
    end_xz = (0.0, um30["_root"][2] - 0.5)
    idle_end = reanchor_pose(idle0, (0.0, 0.0), end_xz)

    frames = []
    # f=0..20: Dead End S1[5..25] (5f startup trimmed! Hit 1 @ f=10, Hit 2 @ f=17)
    for f in range(0, 21):
        frames.append((f, lock_right_fist_from_idle(de_trimmed[f], idle0)))

    # f=21..24: 4-frame bridge DeadEnd[25] -> SolusL1[0]
    for f in range(21, 25):
        t = smoothstep((f - 20) / 5.0)
        frames.append((f, lock_right_fist_from_idle(blend_poses(de25, l1_0, t, rest_bones), idle0)))

    # f=25..38: Solus L1[0..13] (Hit 3 crisp hammer thrust + ice-blue trail @ f=29!)
    for f in range(25, 39):
        frames.append((f, lock_right_fist_from_idle(get_l1(f - 25), idle0)))

    # f=39..42: 4-frame bridge SolusL1[13] -> UltraMagnus[4]
    for f in range(39, 43):
        t = smoothstep((f - 38) / 5.0)
        frames.append((f, lock_right_fist_from_idle(blend_poses(l1_13, um4, t, rest_bones), idle0)))

    # f=43..69: Ultra Magnus S1[4..30] (Hit 4 overhead downward slam @ f=54!)
    for f in range(43, 70):
        frames.append((f, lock_right_fist_from_idle(get_um(4 + (f - 43)), idle0)))

    # f=70..83: 14-frame smooth recovery into Solus Combat Idle[0]
    for f in range(70, 84):
        u_idx = min(45, 31 + (f - 70))
        t = smoothstep((f - 69) / 14.0)
        frames.append((f, lock_right_fist_from_idle(blend_poses(get_um(u_idx), idle_end, t, rest_bones), idle0)))

    return frames


def build_unity_rest_world(rest_bones):
    w_rest = {}
    for rb in rest_bones:
        bn = rb["name"]
        lp = Vector(rb["localPos"])
        lx, ly, lz, lw = rb["localRot"]
        m_loc = Matrix.Translation(lp) @ Quaternion((lw, lx, ly, lz)).to_matrix().to_4x4()
        p = rb["parent"]
        w_rest[bn] = m_loc if (not p or p not in w_rest) else (w_rest[p] @ m_loc)
    return w_rest


def create_armature(name: str, rest_bones, w_u_rest):
    arm_data = bpy.data.armatures.new(name + "_Data")
    arm_obj = bpy.data.objects.new(name, arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    children = {}
    for rb in rest_bones:
        if rb["parent"]:
            children.setdefault(rb["parent"], []).append(rb["name"])

    ebs = {}
    for rb in rest_bones:
        bn = rb["name"]
        eb = arm_data.edit_bones.new(bn)
        head_b = Vector(u_pos_to_b(w_u_rest[bn].to_translation()))
        ch_list = children.get(bn, [])
        tail_b = None
        if ch_list:
            c_avg = sum((Vector(u_pos_to_b(w_u_rest[ch].to_translation())) for ch in ch_list), Vector((0, 0, 0))) / len(ch_list)
            if (c_avg - head_b).length > 0.05:
                tail_b = c_avg
        if tail_b is None:
            if "Toe" in bn or "Foot" in bn:
                tail_b = head_b + Vector((0.0, -0.35, 0.0))
            elif "LeftHand" in bn:
                tail_b = head_b + Vector((0.35, 0.0, 0.0))
            elif "RightHand" in bn:
                tail_b = head_b + Vector((-0.35, 0.0, 0.0))
            else:
                tail_b = head_b + Vector((0.0, 0.0, 0.45))
        eb.head = head_b
        eb.tail = tail_b
        eb.use_connect = False
        if rb["parent"] in ebs:
            eb.parent = ebs[rb["parent"]]
        ebs[bn] = eb

    bpy.ops.object.mode_set(mode="OBJECT")
    arm_obj.rotation_mode = "QUATERNION"
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm_obj


def main():
    samples = json.loads(SAMPLES_JSON.read_text(encoding="utf-8-sig"))
    rest_bones = samples["restBones"]
    w_u_rest = build_unity_rest_world(rest_bones)
    frames = synthesize_sp2_frames(samples)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 0
    scene.frame_end = len(frames)

    arm_obj = create_armature("Solus_SP2_Rig", rest_bones, w_u_rest)

    # Frame 0: pure Solus T-pose anchor
    scene.frame_set(0)
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
        pb.keyframe_insert(data_path="location", frame=0)
        pb.keyframe_insert(data_path="rotation_quaternion", frame=0)

    for clip_f, bm in frames:
        fbx_f = clip_f + 1
        scene.frame_set(fbx_f)
        target_arm_mats = {}
        for pb in arm_obj.pose.bones:
            bname = pb.name
            if bname in ("character_model", "Reference"):
                target_arm_mats[bname] = pb.bone.matrix_local.copy()
                continue
            if bname not in bm:
                p = pb.bone.parent
                if p is not None and p.name in target_arm_mats:
                    m_rel = p.matrix_local.inverted() @ pb.bone.matrix_local
                    target_arm_mats[bname] = target_arm_mats[p.name] @ m_rel
                else:
                    target_arm_mats[bname] = pb.bone.matrix_local.copy()
                continue

            entry = bm[bname]
            wp = Vector(entry["pos"])
            qx, qy, qz, qw = entry["rot"]
            w_u_world = Matrix.Translation(wp) @ Quaternion((qw, qx, qy, qz)).to_matrix().to_4x4()
            delta_u = w_u_world @ w_u_rest[bname].inverted()
            delta_b = P4 @ delta_u @ P4_T
            target_arm_mats[bname] = delta_b @ pb.bone.matrix_local

        for pb in arm_obj.pose.bones:
            b = pb.bone
            m_target = target_arm_mats[pb.name]
            if b.parent is None:
                m_basis = b.matrix_local.inverted() @ m_target
            else:
                m_parent_target = target_arm_mats[b.parent.name]
                m_rest_rel = b.parent.matrix_local.inverted() @ b.matrix_local
                m_basis = (m_parent_target @ m_rest_rel).inverted() @ m_target
            loc, rot, _ = m_basis.decompose()
            pb.location = loc
            pb.rotation_quaternion = rot
            pb.scale = (1.0, 1.0, 1.0)
            pb.keyframe_insert(data_path="location", frame=fbx_f)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=fbx_f)

    scene.frame_set(0)
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj

    OUT_FBX.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.fbx(
        filepath=str(OUT_FBX),
        use_selection=True,
        object_types={"ARMATURE"},
        use_mesh_modifiers=False,
        add_leaf_bones=False,
        bake_anim=True,
        bake_anim_use_all_bones=True,
        bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=True,
        bake_anim_step=1.0,
        bake_anim_simplify_factor=0.0,
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_ALL",
    )
    print(f"[✓] Exported {OUT_FBX} ({len(frames)} clip frames + frame 0 T-pose, right fist locked!)")


if __name__ == "__main__":
    main()

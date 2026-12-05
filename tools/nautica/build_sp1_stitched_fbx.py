import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

"""
Build Nautica_GS_attackSpecial_01.fbx (Humanoid 57-bone FBX on Chromia/Nautica rig):
  - Frames 1..3   (clip 0..2):   Smooth blend Idle[0] -> Mixmaster SP1[2]
  - Frames 4..31  (clip 3..30):  Mixmaster SP1[3..30] (hands-on-ground double-foot kick, Hit 1 at f=15, feet land at f=30!)
  - Frames 32..37 (clip 31..36): 6-frame Smoothstep Slerp/Lerp bridge Mix[30] -> Ratchet SP1[22] (landing -> coil back with wrench!)
  - Frames 38..68 (clip 37..67): Ratchet SP1[22..52] (step-in windup, huge wrench smash Hit 2 at f=45, follow-through)
  - Frames 69..74 (clip 68..73): Smooth 6-frame recovery Rat[53..58] -> Idle[0] planted at final XZ
Frame 0 is kept as pure Nautica/Chromia T-pose anchor for Unity ModelImporter Humanoid Avatar creation.
"""

import json
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

ROOT = Path(r"E:\Agent\TFTF-blender")
SAMPLES_JSON = ROOT / "3rd-party-models" / "Nautica" / "sp1_donors" / "nautica_sp1_donor_samples.json"
OUT_FBX = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "SP1" / "Nautica_GS_attackSpecial_01.fbx"

# Blender <- Unity coordinate permutation: b = (-u_x, -u_z, u_y)
P4 = Matrix((
    (-1.0, 0.0,  0.0, 0.0),
    ( 0.0, 0.0, -1.0, 0.0),
    ( 0.0, 1.0,  0.0, 0.0),
    ( 0.0, 0.0,  0.0, 1.0),
))
P4_T = P4.transposed()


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
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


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
    res = {}
    res["_root"] = v_lerp(p0["_root"], p1["_root"], t)
    for rb in rest_bones:
        bn = rb["name"]
        if bn in p0 and bn in p1:
            res[bn] = {
                "pos": v_lerp(p0[bn]["pos"], p1[bn]["pos"], t),
                "rot": q_slerp_u(p0[bn]["rot"], p1[bn]["rot"], t),
            }
    return res


def synthesize_sp1_frames(samples):
    rest_bones = samples["restBones"]
    idle0 = frame_to_dict(samples["idle"]["frames"][0])
    mix_frames = [frame_to_dict(fr) for fr in samples["mixmasterSp1"]["frames"]]
    rat_frames = [frame_to_dict(fr) for fr in samples["ratchetSp1"]["frames"]]

    # Mixmaster[0..30]: keep natural athletic root advance (scaled slightly to 0.72x on Z after Hit 1 so total rush stays compact ~ +18.5u and doesn't overshoot opponent!)
    # Wait: let's check Mix[15] root.z = 12.34, Mix[30] root.z = 21.87 (somersault advance = +9.53u).
    # Keeping 0.75x on Mix[0..30] Z gives Mix[15] z=9.26 (close to Ratchet f=15 z=10.48!) and Mix[30] z=16.40.
    def get_mix(m_idx: int):
        raw = mix_frames[m_idx]
        cur_xz = (raw["_root"][0], raw["_root"][2])
        target_xz = (cur_xz[0] * 0.5, cur_xz[1] * 0.75)
        return reanchor_pose(raw, cur_xz, target_xz)

    mix_land = get_mix(30)
    land_xz = (mix_land["_root"][0], mix_land["_root"][2])

    # Ratchet[22..58]: re-anchor Rat[22] smoothly onto land_xz (with X smoothly centered toward 0)
    rat22_xz = (rat_frames[22]["_root"][0], rat_frames[22]["_root"][2])

    def get_rat(r_idx: int):
        raw = rat_frames[r_idx]
        cur_xz = (raw["_root"][0], raw["_root"][2])
        rel_x = (cur_xz[0] - rat22_xz[0]) * 0.65
        rel_z = (cur_xz[1] - rat22_xz[1]) * 0.85
        # Gently pull landing X offset back toward 0 during Ratchet swing
        t_x = smoothstep((r_idx - 22) / 10.0)
        base_x = land_xz[0] * (1.0 - t_x)
        target_xz = (base_x + rel_x, land_xz[1] + rel_z)
        return reanchor_pose(raw, cur_xz, target_xz)

    rat_start = get_rat(22)
    rat_end58 = get_rat(58)
    end_xz = (rat_end58["_root"][0], rat_end58["_root"][2])
    idle_end = reanchor_pose(idle0, (0.0, 0.0), end_xz)

    frames = []
    # Clip f=0..2: blend Idle[0] -> Mix[2]
    mix2 = get_mix(2)
    for f in range(0, 3):
        t = smoothstep(f / 2.0)
        frames.append((f, blend_poses(idle0, mix2, t, rest_bones)))

    # Clip f=3..30: Mix[3..30] (Hit 1 at f=15, feet land at f=30!)
    for f in range(3, 31):
        frames.append((f, get_mix(f)))

    # Clip f=31..36: 6-frame smooth bridge Mix[30] -> Rat[22]
    for f in range(31, 37):
        t = smoothstep((f - 30) / 7.0)
        frames.append((f, blend_poses(mix_land, rat_start, t, rest_bones)))

    # Clip f=37..67: Rat[22..52] (Hit 2 wrench smash at f=45 == Rat[30]!)
    for f in range(37, 68):
        r_idx = 22 + (f - 37)
        frames.append((f, get_rat(r_idx)))

    # Clip f=68..73: 6-frame smooth recovery Rat[53..58] -> Idle[0]
    for f in range(68, 74):
        r_idx = min(58, 22 + (f - 37))
        t = smoothstep((f - 67) / 6.0)
        frames.append((f, blend_poses(get_rat(r_idx), idle_end, t, rest_bones)))

    return frames


def build_unity_rest_world(rest_bones):
    w_rest = {}
    rest_dict = {rb["name"]: rb for rb in rest_bones}
    for rb in rest_bones:
        bn = rb["name"]
        lp = Vector(rb["localPos"])
        lx, ly, lz, lw = rb["localRot"]
        m_loc = Matrix.Translation(lp) @ Quaternion((lw, lx, ly, lz)).to_matrix().to_4x4()
        p = rb["parent"]
        if not p or p not in w_rest:
            w_rest[bn] = m_loc
        else:
            w_rest[bn] = w_rest[p] @ m_loc
    return rest_dict, w_rest


def create_armature(name: str, rest_bones, w_u_rest):
    arm_data = bpy.data.armatures.new(name + "_Data")
    arm_obj = bpy.data.objects.new(name, arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    children = {}
    for rb in rest_bones:
        p = rb["parent"]
        if p:
            children.setdefault(p, []).append(rb["name"])

    ebs = {}
    for rb in rest_bones:
        bn = rb["name"]
        eb = arm_data.edit_bones.new(bn)
        pos_u = w_u_rest[bn].to_translation()
        head_b = Vector(u_pos_to_b(pos_u))
        ch_list = children.get(bn, [])
        tail_b = None
        if ch_list:
            c_avg = Vector((0.0, 0.0, 0.0))
            for ch in ch_list:
                c_avg += Vector(u_pos_to_b(w_u_rest[ch].to_translation()))
            c_avg /= len(ch_list)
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
    _, w_u_rest = build_unity_rest_world(rest_bones)
    frames = synthesize_sp1_frames(samples)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 0
    scene.frame_end = len(frames)  # 0 = T-pose, 1..74 = clip frames 0..73

    arm_obj = create_armature("Nautica_SP1_Rig", rest_bones, w_u_rest)

    # Frame 0: pure Nautica/Chromia T-pose anchor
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
    print(f"[build_sp1_stitched_fbx] Exported {OUT_FBX} ({len(frames)} clip frames + frame 0 T-pose)")


if __name__ == "__main__":
    main()

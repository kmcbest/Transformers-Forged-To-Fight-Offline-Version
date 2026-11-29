import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

"""
Build Swoop_G1_attackSpecial_02.fbx (Humanoid 57-bone FBX):
  - Frames 1..6   (clip 0..5):   Blend Idle -> Kickback crouch windup (f32..37)
  - Frames 7..32  (clip 6..31):  Kickback whirlwind wing-slash cyclone (f38..63)
  - Frames 33..40 (clip 32..39): Hermite+Slerp bridge -> Option B forward-pitched firing stance
  - Frames 41..58 (clip 40..57): Ramjet S1 firing window (f09..26) with Spine/Spine1 forward lean (+65 deg)
                                 and recoil kicks at clip f41 (Shot 1) & f56 (Shot 2)
  - Frames 59..78 (clip 58..77): Smooth pitch-up recovery back to Idle[0]
Frame 0 is kept as pure Ramjet T-pose anchor for Unity ModelImporter Humanoid Avatar creation.
"""

import json
import math
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

SAMPLES_JSON = Path(
    r"C:\Users\Xiangli496\.gemini\antigravity\brain\454519fa-2ae5-4b25-8470-e19e54c1bb6f\scratch\sp2_donor_samples.json"
)
OUT_FBX = Path(
    r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Swoop\SP2\Swoop_G1_attackSpecial_02.fbx"
)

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
    r0 = p0["_root"]
    r1 = p1["_root"]
    res["_root"] = v_lerp(r0, r1, t)
    for rb in rest_bones:
        bn = rb["name"]
        if bn in p0 and bn in p1:
            res[bn] = {
                "pos": v_lerp(p0[bn]["pos"], p1[bn]["pos"], t),
                "rot": q_slerp_u(p0[bn]["rot"], p1[bn]["rot"], t),
            }
    return res


def apply_forward_pitch_world(pose_dict, rest_bones, hips_deg: float, spine_deg: float, spine1_extra_deg: float, neck_comp_deg: float, head_comp_deg: float, hip_lift_y: float = 0.0, hip_shift_z: float = 0.0):
    """
    Rotate in Unity world space around +X_right axis (+angle tilts +Y forward toward +Z).
    Splitting forward pitch across Hips (unclamped RootQ) + Spine + Spine1 avoids Unity
    Humanoid Spine/Chest +/-40 deg muscle clamping, producing an authentic hovering dive salvo!
    """
    res = {k: (v if k == "_root" else {"pos": v["pos"], "rot": v["rot"]}) for k, v in pose_dict.items()}
    if abs(hip_lift_y) > 1e-6 or abs(hip_shift_z) > 1e-6:
        for bn, v in res.items():
            if bn != "_root":
                v["pos"] = (v["pos"][0], v["pos"][1] + hip_lift_y, v["pos"][2] + hip_shift_z)

    parent_of = {rb["name"]: rb["parent"] for rb in rest_bones}

    def is_descendant_of(bn, anc):
        cur = bn
        while cur:
            if cur == anc:
                return True
            cur = parent_of.get(cur, "")
        return False

    def rotate_subtree(anchor_bn, deg_x, axis_u=Vector((1.0, 0.0, 0.0))):
        if abs(deg_x) < 1e-5 or anchor_bn not in res:
            return
        q_delta = Quaternion(axis_u.normalized(), math.radians(deg_x)).normalized()
        pivot = Vector(res[anchor_bn]["pos"])
        for bn in list(res.keys()):
            if bn == "_root":
                continue
            if is_descendant_of(bn, anchor_bn):
                p = Vector(res[bn]["pos"]) - pivot
                p_new = pivot + (q_delta @ p)
                rx, ry, rz, rw = res[bn]["rot"]
                q_old = Quaternion((rw, rx, ry, rz)).normalized()
                q_new = (q_delta @ q_old).normalized()
                res[bn]["pos"] = (p_new.x, p_new.y, p_new.z)
                res[bn]["rot"] = (q_new.x, q_new.y, q_new.z, q_new.w)

    rotate_subtree("Hips", hips_deg)
    rotate_subtree("Spine", spine_deg)
    rotate_subtree("Spine1", spine1_extra_deg)
    rotate_subtree("Neck", neck_comp_deg)
    rotate_subtree("Head", head_comp_deg)
    return res


def synthesize_sp2_frames(samples):
    rest_bones = samples["restBones"]
    idle0 = frame_to_dict(samples["idle"]["frames"][0])
    kb_frames = [frame_to_dict(fr) for fr in samples["kickbackSp2"]["frames"]]
    rj_frames = [frame_to_dict(fr) for fr in samples["ramjetS1"]["frames"]]

    # Re-anchor Kickback f32..66 so f32 starts at (0, 0), and scale XZ advance to 0.30x so total cyclone rush ~ +5.5 units
    kb32_xz = (kb_frames[32]["_root"][0], kb_frames[32]["_root"][2])
    def get_kb_anchored(k_idx: int):
        raw = kb_frames[k_idx]
        cur_xz = (raw["_root"][0], raw["_root"][2])
        # Center X smoothly back toward 0 and advance Z smoothly by 0.30x
        rel_x = cur_xz[0] - kb32_xz[0]
        rel_z = cur_xz[1] - kb32_xz[1]
        if k_idx <= 38:
            target_xz = (rel_x * 0.3, rel_z * 0.3)
        else:
            t_cent = smoothstep((k_idx - 38) / 25.0)
            target_xz = (rel_x * 0.25 * (1.0 - t_cent), rel_z * 0.30)
        return reanchor_pose(raw, cur_xz, target_xz)

    kb_end_64 = get_kb_anchored(64)
    end_xz = (kb_end_64["_root"][0], kb_end_64["_root"][2])  # roughly (0.0, +5.8)

    def get_rj_anchored(r_idx: int, z_shift: float = 0.0):
        raw = rj_frames[r_idx]
        rj_xz = (raw["_root"][0], raw["_root"][2])
        rj0_xz = (rj_frames[9]["_root"][0], rj_frames[9]["_root"][2])
        # Keep Ramjet's subtle recoil motion relative to rj_frames[9], planted at end_xz
        rel_x = (rj_xz[0] - rj0_xz[0]) * 0.6
        rel_z = (rj_xz[1] - rj0_xz[1]) * 0.6 + z_shift
        return reanchor_pose(raw, rj_xz, (end_xz[0] + rel_x, end_xz[1] + rel_z))

    frames = []
    # Clip frames 0..77 (78 total frames -> 2.567s)
    # 0..5: Blend Idle[0] -> KB[37]
    kb37 = get_kb_anchored(37)
    for f in range(0, 6):
        t = smoothstep(f / 5.0)
        pose = blend_poses(idle0, kb37, t, rest_bones)
        frames.append((f, pose))

    # 6..31: KB[38..63] whirlwind (26 frames)
    for f in range(6, 32):
        k_idx = 38 + (f - 6)
        frames.append((f, get_kb_anchored(k_idx)))

    # 32..39: 8-frame bridge KB[64] -> Option-B RJ[09] (hovering forward dive lean ramps 0 -> 1)
    rj09 = get_rj_anchored(9)
    for f in range(32, 40):
        t = smoothstep((f - 31) / 9.0)
        pose = blend_poses(kb_end_64, rj09, t, rest_bones)
        pf = smoothstep((f - 31) / 8.0)
        pose = apply_forward_pitch_world(
            pose, rest_bones,
            hips_deg=34.0 * pf,
            spine_deg=16.0 * pf,
            spine1_extra_deg=20.0 * pf,
            neck_comp_deg=-28.0 * pf,
            head_comp_deg=-26.0 * pf,
            hip_lift_y=0.65 * pf,
            hip_shift_z=0.0,
        )
        frames.append((f, pose))

    # 40..57: RJ[09..26] (Shot 1 at f=41 <-> RJ[10], Shot 2 at f=56 <-> RJ[25])
    # Subtle continuous forward aim (~70 deg total lean) with crisp -9 deg recoil pulses on shots
    for f in range(40, 58):
        r_idx = 9 + (f - 40)
        pose = get_rj_anchored(r_idx)
        recoil = 0.0
        for f_shot in (41, 56):
            dt = f - f_shot
            if 0 <= dt <= 6:
                recoil += -9.0 * math.sin(math.pi * (dt + 1) / 7.0) * math.exp(-0.22 * dt)
        # Compensate Ramjet's slight natural mid-phase pitch wave (f=46..52 leans forward a bit)
        wave_comp = -8.0 * math.sin(math.pi * max(0, min(14, f - 43)) / 14.0) if 43 <= f <= 57 else 0.0
        pose = apply_forward_pitch_world(
            pose, rest_bones,
            hips_deg=34.0 + recoil * 0.25,
            spine_deg=16.0 + (recoil + wave_comp) * 0.30,
            spine1_extra_deg=20.0 + (recoil + wave_comp) * 0.45,
            neck_comp_deg=-28.0 - recoil * 0.25,
            head_comp_deg=-26.0 - recoil * 0.25,
            hip_lift_y=0.65,
            hip_shift_z=0.0,
        )
        frames.append((f, pose))

    # 58..77: Recover cleanly RJ[27..45] (pitch ramps 1 -> 0 over 58..67) -> Idle[0] planted at end_xz
    idle_end = reanchor_pose(idle0, (0.0, 0.0), end_xz)
    for f in range(58, 78):
        if f <= 69:
            r_idx = min(46, 27 + (f - 58))
            base = get_rj_anchored(r_idx)
            if f >= 63:
                base = blend_poses(base, idle_end, smoothstep((f - 62) / 11.0), rest_bones)
        else:
            r_idx = min(55, 27 + (f - 58))
            base = blend_poses(get_rj_anchored(r_idx), idle_end, smoothstep((f - 62) / 14.0), rest_bones)
        pf = 1.0 - smoothstep((f - 57) / 10.0)
        recoil2 = 0.0
        if f - 56 <= 6:
            dt = f - 56
            recoil2 = -9.0 * math.sin(math.pi * (dt + 1) / 7.0) * math.exp(-0.22 * dt)
        pose = apply_forward_pitch_world(
            base, rest_bones,
            hips_deg=34.0 * pf + recoil2 * 0.25,
            spine_deg=16.0 * pf + recoil2 * 0.30,
            spine1_extra_deg=20.0 * pf + recoil2 * 0.45,
            neck_comp_deg=-28.0 * pf,
            head_comp_deg=-26.0 * pf,
            hip_lift_y=0.65 * pf,
            hip_shift_z=0.0,
        )
        if f >= 74:
            pose = blend_poses(pose, idle_end, smoothstep((f - 73) / 4.0), rest_bones)
        frames.append((f, pose))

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
    samples = json.loads(SAMPLES_JSON.read_text(encoding="utf-8"))
    rest_bones = samples["restBones"]
    rest_dict, w_u_rest = build_unity_rest_world(rest_bones)
    frames = synthesize_sp2_frames(samples)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 0
    scene.frame_end = len(frames)  # 0 = T-pose, 1..78 = clip frames 0..77

    arm_obj = create_armature("Swoop_SP2_Rig", rest_bones, w_u_rest)

    # Frame 0: pure Ramjet T-pose so Unity builds exact Avatar (humanScale=6.836)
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
            loc, rot, sca = m_basis.decompose()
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
    print(f"[build_sp2_stitched_fbx] Exported {OUT_FBX} ({len(frames)} clip frames + frame 0 T-pose)")


if __name__ == "__main__":
    main()

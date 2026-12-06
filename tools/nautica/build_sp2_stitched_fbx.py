import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

"""
Build Nautica_GS_attackSpecial_02.fbx (Humanoid 57-bone FBX on Chromia/Nautica rig):
  - Clip f=0..50  (FBX 1..51):  Movie Bumblebee DOTM SP2[0..50]
      * f=15: Hit 1 high kick
      * f=23: Hit 2 mid-air spinning wrench throw (left hand extended forward!)
      * f=29: Hit 3 mid-air spinning kick
      * f=38: Hit 4 sweeping kick
      * f=50: Hit 5 final blued Hot Rod SP2 blast (right arm extended forward, grounded!)
  - Clip f=51..52 (FBX 52..53): Snappy 2-frame recoil bridge Bee[50] -> Waspinator[57]
  - Clip f=53..74 (FBX 54..75): Waspinator SP2[57..78] (comedic backward fly-back & tumble!)
  - Clip f=75..88 (FBX 76..89): Smooth grounded landing into Nautica Combat Idle[0] (fixes Waspinator's y=2.0m hover!)
Frame 0 is kept as pure Nautica/Chromia T-pose anchor for Unity ModelImporter Humanoid Avatar creation.
"""

import json
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

ROOT = Path(r"E:\Agent\TFTF-blender")
SAMPLES_JSON = ROOT / "3rd-party-models" / "Nautica" / "sp2_work" / "donor_samples.json"
OUT_FBX = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "SP2" / "Nautica_GS_attackSpecial_02.fbx"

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


def synthesize_sp2_frames(samples):
    rest_bones = samples["restBones"]
    idle0 = frame_to_dict(samples["idle"]["frames"][0])
    bee_frames = [frame_to_dict(fr) for fr in samples["bumblebeeSp2"]["frames"]]
    wasp_frames = [frame_to_dict(fr) for fr in samples["waspinatorSp2"]["frames"]]

    # Anchor Waspinator's firing frame (wasp[56]) onto Bumblebee's firing frame (bee[50])
    bee50 = bee_frames[50]
    bee50_xz = (bee50["_root"][0], bee50["_root"][2])
    wasp56_xz = (wasp_frames[56]["_root"][0], wasp_frames[56]["_root"][2])

    def get_wasp(w_idx: int):
        raw = wasp_frames[w_idx]
        cur_xz = (raw["_root"][0], raw["_root"][2])
        rel_x = cur_xz[0] - wasp56_xz[0]
        rel_z = cur_xz[1] - wasp56_xz[1]
        # Gently pull Bee[50]'s X (-1.81) back toward 0.0 during the fly-back
        t_x = smoothstep((w_idx - 56) / 14.0)
        base_x = bee50_xz[0] * (1.0 - t_x)
        target_xz = (base_x + rel_x * 0.7, bee50_xz[1] + rel_z)
        return reanchor_pose(raw, cur_xz, target_xz)

    wasp57 = get_wasp(57)
    wasp78 = get_wasp(78)
    end_xz = (0.0, wasp78["_root"][2] - 0.35)
    idle_end = reanchor_pose(idle0, (0.0, 0.0), end_xz)

    frames = []
    # f=0..50: Bumblebee DOTM SP2[0..50]
    for f in range(0, 51):
        frames.append((f, bee_frames[f]))

    # f=51..52: 2-frame snappy recoil bridge Bee[50] -> Wasp[57]
    for f in range(51, 53):
        t = smoothstep((f - 50) / 3.0)
        frames.append((f, blend_poses(bee50, wasp57, t, rest_bones)))

    # f=53..74: Waspinator SP2[57..78] backward fly-back & tumble!
    for f in range(53, 75):
        w_idx = 57 + (f - 53)
        frames.append((f, get_wasp(w_idx)))

    # f=75..88: 14-frame smooth grounded landing into Nautica Combat Idle[0]
    # Uses Wasp[79..85] blended smoothly down to grounded Idle[0] (fixes Waspinator's y=2.0m hover!)
    for f in range(75, 89):
        w_idx = min(88, 79 + (f - 75))
        t = smoothstep((f - 74) / 14.0)
        frames.append((f, blend_poses(get_wasp(w_idx), idle_end, t, rest_bones)))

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
    frames = synthesize_sp2_frames(samples)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 0
    scene.frame_end = len(frames)  # 0 = T-pose, 1..89 = clip frames 0..88

    arm_obj = create_armature("Nautica_SP2_Rig", rest_bones, w_u_rest)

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
    print(f"[build_sp2_stitched_fbx] Exported {OUT_FBX} ({len(frames)} clip frames + frame 0 T-pose)")


if __name__ == "__main__":
    main()

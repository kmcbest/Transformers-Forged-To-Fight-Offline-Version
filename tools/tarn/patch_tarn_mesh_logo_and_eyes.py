import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from collections import Counter
from pathlib import Path
import numpy as np
import bpy

ROOT = Path(r"E:\Agent\TFTF-blender")
TARN_DIR = ROOT / "3rd-party-models" / "Tarn"
RIGGED_BLEND = TARN_DIR / "06_working" / "tarn_rigged_um53.blend"
RAW_EMIT_IMG = TARN_DIR / "06_working" / "unified_textures" / "cha_tarn_main_Emission.png"
TEX_DIR = TARN_DIR / "06_working" / "unified_textures"
FBX_EXPORT_DIR = TARN_DIR / "06_working" / "fbx_exports"
UNITY_TARN_DIR = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Tarn"


def load_img_u8(path: Path):
    im = bpy.data.images.load(str(path), check_existing=True)
    im.colorspace_settings.name = "Non-Color"
    W, H = im.size
    arr = np.empty(W * H * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    arr = arr.reshape((H, W, 4))[:, :, :3]
    return np.clip(arr * 255.0, 0, 255).astype(np.uint8)


def main():
    bpy.ops.wm.open_mainfile(filepath=str(RIGGED_BLEND))
    robot = bpy.data.objects["Tarn_Robot_LowPoly"]
    exp_arm = bpy.data.objects["ARM_Tarn_UM53"]
    me = robot.data
    uv_layer = me.uv_layers.active.data

    # ------------------------------------------------------------------
    # 1. Fix Chest Decepticon Emblem + Front Chest Plate Bone Weights
    #    (was accidentally weighted to 'Head', causing logo to tilt & fly off chest!)
    # ------------------------------------------------------------------
    vg_spine1 = robot.vertex_groups["Spine1"]
    vg_names = {vg.index: vg.name for vg in robot.vertex_groups}
    bad_head_groups = {
        vg.index for vg in robot.vertex_groups if vg.name in ("Head", "Neck")
    }

    reweighted_verts = 0
    for v in me.vertices:
        co = robot.matrix_world @ v.co
        # Front chest plate + Decepticon emblem region (well below chin/head Z>=10.55)
        if abs(co.x) < 0.55 and co.y < -0.68 and 9.35 < co.z < 10.35:
            if any(g.group in bad_head_groups for g in v.groups):
                for vg in robot.vertex_groups:
                    vg.remove([v.index])
                vg_spine1.add([v.index], 1.0, "REPLACE")
                reweighted_verts += 1
    print(f"[✓] Re-weighted {reweighted_verts} front-chest/emblem vertices from Head/Neck -> Spine1")

    # ------------------------------------------------------------------
    # 2. Split Dual SubMesh:
    #    SubMesh 0 = MAT_Tarn_Main (body + magenta energy strips)
    #    SubMesh 1 = MAT_Tarn_Eyes (crimson red eyes)
    # ------------------------------------------------------------------
    emit = load_img_u8(RAW_EMIT_IMG)
    H, W, _ = emit.shape

    mat_main = robot.data.materials[0] if len(robot.data.materials) > 0 else bpy.data.materials.new("MAT_Tarn_Main")
    mat_eyes = bpy.data.materials.get("MAT_Tarn_Eyes") or bpy.data.materials.new("MAT_Tarn_Eyes")
    mat_eyes.use_nodes = True

    robot.data.materials.clear()
    robot.data.materials.append(mat_main)
    robot.data.materials.append(mat_eyes)

    eye_poly_cnt = 0
    for p in me.polygons:
        p.material_index = 0
        c = robot.matrix_world @ p.center
        # Tarn eye sockets sit strictly in X[-0.36,0.36], Y[-0.65,-0.34], Z[10.88,11.22]
        if abs(c.x) < 0.36 and -0.65 < c.y < -0.34 and 10.88 < c.z < 11.22:
            us = [uv_layer[li].uv[0] for li in p.loop_indices]
            vs = [uv_layer[li].uv[1] for li in p.loop_indices]
            px = int(np.clip(np.mean(us) * (W - 1), 0, W - 1))
            py = int(np.clip(np.mean(vs) * (H - 1), 0, H - 1))
            r, g, b = [int(x) for x in emit[py, px]]
            if r > 60 and b < 80:
                p.material_index = 1
                eye_poly_cnt += 1

    print(f"[✓] Assigned Dual SubMesh: SubMesh0(Main)={len(me.polygons)-eye_poly_cnt}, SubMesh1(RedEyes)={eye_poly_cnt}")
    assert eye_poly_cnt > 500, f"Expected >500 eye polygons, got {eye_poly_cnt}"

    # Verify logo region weights
    alb = load_img_u8(TEX_DIR / "cha_tarn_main_a.png")
    ah, aw, _ = alb.shape
    logo_bones = Counter()
    for p in me.polygons:
        c = robot.matrix_world @ p.center
        if abs(c.x) < 0.45 and c.y < -0.70 and 9.50 < c.z < 10.30:
            us = [uv_layer[li].uv[0] for li in p.loop_indices]
            vs = [uv_layer[li].uv[1] for li in p.loop_indices]
            px = int(np.clip(np.mean(us) * (aw - 1), 0, aw - 1))
            py = int(np.clip(np.mean(vs) * (ah - 1), 0, ah - 1))
            r, g, b = [int(x) for x in alb[py, px]]
            if r > 150 and g > 110 and b < 60:
                acc = Counter()
                for vi in p.vertices:
                    for gr in me.vertices[vi].groups:
                        acc[vg_names[gr.group]] += gr.weight
                logo_bones[acc.most_common(1)[0][0]] += 1
    print(f"[✓] Verified Chest Gold Emblem bones after fix: {logo_bones}")

    # Save updated blend & export FBX to both working and Unity Assets/Tarn/
    bpy.ops.wm.save_as_mainfile(filepath=str(RIGGED_BLEND))

    for o in list(bpy.data.objects):
        o.select_set(o in (exp_arm, robot))
    bpy.context.view_layer.objects.active = exp_arm

    for out_fbx in (FBX_EXPORT_DIR / "tarn_robot_prepared.fbx", UNITY_TARN_DIR / "tarn_robot_prepared.fbx"):
        bpy.ops.export_scene.fbx(
            filepath=str(out_fbx),
            use_selection=True,
            object_types={"ARMATURE", "MESH"},
            apply_scale_options="FBX_SCALE_ALL",
            axis_forward="-Y",
            axis_up="Z",
            use_space_transform=False,
            add_leaf_bones=False,
            mesh_smooth_type="FACE",
            bake_anim=False,
        )
        print(f"[✓] Exported Dual-SubMesh FBX: {out_fbx}")


if __name__ == "__main__":
    main()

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
from mathutils import Matrix, Vector

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
WORK_DIR = REPO_ROOT / "3rd-party-models" / "Novastar" / "working"
ROBOT_BLEND = WORK_DIR / "novastar_robot_preview.blend"
VEH_BLEND = WORK_DIR / "novastar_vehicle_assembled.blend"
WPN_BLEND = WORK_DIR / "novastar_weapon_lowpoly.blend"

ROBOT_BINDPOSE_JSON = REPO_ROOT / "tools" / "nautica" / "chromia_authoritative_bindposes.json"
VEH_BINDPOSE_JSON = REPO_ROOT / "tools" / "nautica" / "chromia_vehicle_bindposes.json"

UNITY_DIR = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Novastar"
TEX_DIR = UNITY_DIR / "Textures"
TEX_DIR.mkdir(parents=True, exist_ok=True)


def smoothstep_scalar(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-6:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def smoothstep_np(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load_rgba_np(path: Path, size: int = None) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    if size is not None and (im.size[0] != size or im.size[1] != size):
        im.scale(size, size)
    w, h = im.size
    arr = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    bpy.data.images.remove(im)
    return arr.reshape((h, w, 4))


def save_rgba_np(arr_u8: np.ndarray, path: Path):
    h, w = arr_u8.shape[:2]
    if arr_u8.ndim == 2:
        rgba = np.stack([arr_u8, arr_u8, arr_u8, np.full_like(arr_u8, 255)], axis=-1)
    elif arr_u8.shape[2] == 3:
        rgba = np.concatenate([arr_u8, np.full((h, w, 1), 255, dtype=np.uint8)], axis=-1)
    else:
        rgba = arr_u8
    im = bpy.data.images.new(path.name, width=w, height=h, alpha=True)
    im.pixels.foreach_set((rgba.astype(np.float32) / 255.0).ravel())
    im.filepath_raw = str(path)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


def build_robot_kabam_textures():
    """Convert Novastar robot working textures (4096) into 2048x2048 Kabam PBR (Diffuse, KabamNM, RAOE)."""
    S = 2048
    diff = np.clip(load_rgba_np(WORK_DIR / "novastar_robot_albedo.png", S)[..., :3], 0.0, 1.0)
    met = np.clip(load_rgba_np(WORK_DIR / "novastar_robot_metallic.png", S)[..., 0], 0.0, 1.0)
    rgh = np.clip(load_rgba_np(WORK_DIR / "novastar_robot_roughness.png", S)[..., 0], 0.0, 1.0)
    emi = np.clip(load_rgba_np(WORK_DIR / "novastar_robot_emissive.png", S)[..., :3], 0.0, 1.0)
    nm_path = WORK_DIR / "novastar_robot_normal.png"
    nm = np.clip(load_rgba_np(nm_path, S)[..., :3], 0.0, 1.0) if nm_path.is_file() else None

    # Save Diffuse (2048)
    save_rgba_np(np.clip(diff * 255.0, 0, 255).astype(np.uint8), TEX_DIR / "cha_novastar_robot_Diffuse.png")

    # Save KabamNM: R=Nx, G=Ny, B=Metallic, A=255
    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    if nm is not None:
        kabam_nm[..., 0] = np.clip((nm[..., 0] * 0.8 + 0.5 * 0.2) * 255.0, 0, 255).astype(np.uint8)
        kabam_nm[..., 1] = np.clip((nm[..., 1] * 0.8 + 0.5 * 0.2) * 255.0, 0, 255).astype(np.uint8)
    else:
        kabam_nm[..., 0] = 128
        kabam_nm[..., 1] = 128
    # Boost metallic slightly for crisp Cybertronian in-game shine (keeping face matte at ~0.0!)
    met_game = np.where(met > 0.25, np.clip(met * 1.10, 0.0, 0.94), met * 0.35)
    kabam_nm[..., 2] = np.clip(met_game * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 3] = 255
    save_rgba_np(kabam_nm, TEX_DIR / "cha_novastar_robot_KabamNM.png")

    # Save RAOE: R=Roughness, G=AO=235, B=Emissive_luma (eyes = 255!), A=255
    emi_luma = np.max(emi, axis=-1)
    raoe = np.zeros((S, S, 4), dtype=np.uint8)
    raoe[..., 0] = np.clip(rgh * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 1] = 235
    raoe[..., 2] = np.clip(emi_luma * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 3] = 255
    save_rgba_np(raoe, TEX_DIR / "cha_novastar_robot_RAOE.png")
    save_rgba_np(np.clip(emi * 255.0, 0, 255).astype(np.uint8), TEX_DIR / "cha_novastar_robot_Emissive.png")
    print(f"[✓] Built 2048x2048 Novastar Robot Kabam PBR textures (eye emissive px={int((raoe[...,2]>64).sum())})")


def build_vehicle_and_weapon_kabam_textures():
    """Build 2048x2048 Vehicle Kabam PBR (with tire & hub corner swatches) and 1024x1024 Weapon Kabam PBR."""
    # --- Vehicle (2048) ---
    S = 2048
    vdiff = np.clip(load_rgba_np(WORK_DIR / "novastar_vehicle_albedo.png", S)[..., :3], 0.0, 1.0)
    # Brighten scarlet/orange metallic paint cleanly for TFTF in-game lighting
    r, g, b = vdiff[..., 0], vdiff[..., 1], vdiff[..., 2]
    is_red = smoothstep_np(0.15, 0.30, r - b) * (1.0 - smoothstep_np(0.28, 0.45, g))
    is_org = smoothstep_np(0.15, 0.30, r - b) * smoothstep_np(0.22, 0.40, g)
    is_sil = (1.0 - smoothstep_np(0.08, 0.18, np.max(vdiff, axis=-1) - np.min(vdiff, axis=-1))) * smoothstep_np(0.32, 0.55, r)

    vdiff_b = vdiff.copy()
    vdiff_b[..., 0] = np.clip(vdiff_b[..., 0] * (1.0 + 0.14 * is_red + 0.10 * is_org + 0.08 * is_sil), 0.0, 1.0)
    vdiff_b[..., 1] = np.clip(vdiff_b[..., 1] * (1.0 + 0.06 * is_red + 0.10 * is_org + 0.08 * is_sil), 0.0, 1.0)
    vdiff_b[..., 2] = np.clip(vdiff_b[..., 2] * (1.0 + 0.05 * is_red + 0.05 * is_org + 0.08 * is_sil), 0.0, 1.0)

    vmet = np.full((S, S), 0.55, dtype=np.float32)
    vmet = vmet * (1.0 - is_red) + 0.82 * is_red
    vmet = vmet * (1.0 - is_org) + 0.72 * is_org
    vmet = vmet * (1.0 - is_sil) + 0.88 * is_sil

    vrgh = np.full((S, S), 0.42, dtype=np.float32)
    vrgh = vrgh * (1.0 - is_red) + 0.24 * is_red
    vrgh = vrgh * (1.0 - is_org) + 0.28 * is_org
    vrgh = vrgh * (1.0 - is_sil) + 0.22 * is_sil

    # Stamp clean 64x64 swatches at top-left (UV [0.00..0.03, 0.97..1.00]) for Tire rubber & Hub silver!
    # Note: row 0 = bottom (V=0), row S-1 = top (V=1).
    # Tire swatch: U in [0.00..0.03] (cols 0..64), V in [0.97..1.00] (rows S-64..S)
    vdiff_b[S - 64:S, 0:64] = (0.14, 0.14, 0.15)
    vmet[S - 64:S, 0:64] = 0.08
    vrgh[S - 64:S, 0:64] = 0.78
    # Hub silver swatch: U in [0.04..0.07] (cols 80..144), V in [0.97..1.00] (rows S-64..S)
    vdiff_b[S - 64:S, 80:144] = (0.72, 0.74, 0.78)
    vmet[S - 64:S, 80:144] = 0.88
    vrgh[S - 64:S, 80:144] = 0.22

    save_rgba_np(np.clip(vdiff_b * 255.0, 0, 255).astype(np.uint8), TEX_DIR / "cha_novastar_veh_Diffuse.png")
    vnm = np.zeros((S, S, 4), dtype=np.uint8)
    vnm[..., 0] = 128
    vnm[..., 1] = 128
    vnm[..., 2] = np.clip(vmet * 255.0, 0, 255).astype(np.uint8)
    vnm[..., 3] = 255
    save_rgba_np(vnm, TEX_DIR / "cha_novastar_veh_KabamNM.png")
    vraoe = np.zeros((S, S, 4), dtype=np.uint8)
    vraoe[..., 0] = np.clip(vrgh * 255.0, 0, 255).astype(np.uint8)
    vraoe[..., 1] = 235
    vraoe[..., 2] = 0
    vraoe[..., 3] = 255
    save_rgba_np(vraoe, TEX_DIR / "cha_novastar_veh_RAOE.png")
    print("[✓] Built 2048x2048 Novastar Vehicle Kabam PBR textures (with tire & hub swatches)")

    # --- Weapon (1024) ---
    W = 1024
    wdiff = np.clip(load_rgba_np(WORK_DIR / "novastar_weapon_albedo.png", W)[..., :3], 0.0, 1.0)
    wdiff = np.clip(wdiff * 1.12, 0.0, 1.0)
    wluma = 0.299 * wdiff[..., 0] + 0.587 * wdiff[..., 1] + 0.114 * wdiff[..., 2]
    wmet = np.clip(0.55 + 0.35 * smoothstep_np(0.25, 0.65, wluma), 0.0, 0.92)
    wrgh = np.clip(0.45 - 0.20 * smoothstep_np(0.25, 0.65, wluma), 0.20, 0.55)

    save_rgba_np(np.clip(wdiff * 255.0, 0, 255).astype(np.uint8), TEX_DIR / "cha_novastar_wpn_Diffuse.png")
    wnm = np.zeros((W, W, 4), dtype=np.uint8)
    wnm[..., 0] = 128
    wnm[..., 1] = 128
    wnm[..., 2] = np.clip(wmet * 255.0, 0, 255).astype(np.uint8)
    wnm[..., 3] = 255
    save_rgba_np(wnm, TEX_DIR / "cha_novastar_wpn_KabamNM.png")
    wraoe = np.zeros((W, W, 4), dtype=np.uint8)
    wraoe[..., 0] = np.clip(wrgh * 255.0, 0, 255).astype(np.uint8)
    wraoe[..., 1] = 235
    wraoe[..., 2] = 0
    wraoe[..., 3] = 255
    save_rgba_np(wraoe, TEX_DIR / "cha_novastar_wpn_RAOE.png")
    print("[✓] Built 1024x1024 Novastar Weapon Kabam PBR textures")


def export_robot_fbx():
    """Rig Novastar robot to Chromia's 63-bone armature and export novastar_chromia_robot.fbx."""
    with open(ROBOT_BINDPOSE_JSON, "r", encoding="utf-8") as f:
        ch_bones = json.load(f)["robot"]
    ch_pos = {b["name"]: b["blender_pos"] for b in ch_bones}

    bpy.ops.wm.open_mainfile(filepath=str(ROBOT_BLEND))
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    assert len(meshes) == 1, f"Expected 1 robot mesh, got {[o.name for o in meshes]}"
    body = meshes[0]

    # Rotate 180° around Z so Novastar faces +Y (Unity +Z forward!) and scale to 8.85m (matching Chromia!)
    zs = [v.co.z for v in body.data.vertices]
    cur_h = max(zs) - min(zs)
    scale_f = 8.85 / cur_h
    M = Matrix.Scale(scale_f, 4) @ Matrix.Rotation(math.pi, 4, "Z")
    body.data.transform(M)
    body.data.update()

    # Ground feet cleanly to Z = 0.0 and center X = 0.0
    xs = [v.co.x for v in body.data.vertices]
    zs = [v.co.z for v in body.data.vertices]
    dx = -0.5 * (min(xs) + max(xs))
    dz = -min(zs)
    body.data.transform(Matrix.Translation((dx, 0.0, dz)))
    body.data.update()

    # Sample vertex albedo colors from novastar_robot_albedo.png for 100% exact Chin vs Red Collar separation!
    # (Diagnostic proved: GOLD_FACE chin dips to Z=7.60 while RED_ARMOR collar rises to Z=7.81 — no single Z-plane can split them!)
    me = body.data
    alb_img = bpy.data.images.load(str(WORK_DIR / "novastar_robot_albedo.png"))
    tw_a, th_a = alb_img.size
    alb_arr = np.empty(tw_a * th_a * 4, dtype=np.float32)
    alb_img.pixels.foreach_get(alb_arr)
    alb_arr = alb_arr.reshape((th_a, tw_a, 4))[..., :3]
    bpy.data.images.remove(alb_img)
    uv_lay = me.uv_layers.active
    v_is_red = [False] * len(me.vertices)
    v_is_gold_face = [False] * len(me.vertices)
    if uv_lay is not None:
        seen = [False] * len(me.vertices)
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                if not seen[vi]:
                    seen[vi] = True
                    u, v_uv = uv_lay.data[li].uv
                    px = int(max(0, min(tw_a - 1, (u % 1.0) * (tw_a - 1))))
                    py = int(max(0, min(th_a - 1, (v_uv % 1.0) * (th_a - 1))))
                    cr, cg, cb = float(alb_arr[py, px, 0]), float(alb_arr[py, px, 1]), float(alb_arr[py, px, 2])
                    if cr > 0.38 and cg < 0.25 and (cr - cg) > 0.20 and (cr - cb) > 0.20:
                        v_is_red[vi] = True
                    elif cr > 0.55 and cg > 0.45 and (cr - cb) > 0.22:
                        v_is_gold_face[vi] = True

    # Inspect arm/wrist alignment vs Chromia's Hand bone (±1.285, -0.037, 4.619)
    # CRITICAL FIX:
    #   - Main torso component C00 (7286 verts) ALSO contains both ORANGE upper arms + GREY elbow cylinders!
    #     In C00: upper arm & shoulder joint live at Z in [6.2, 7.45], |X| > 0.86, Y in [-0.42, +0.35] (excluding chest Y>+0.35 & backpack Y<-0.42),
    #     and grey elbow cylinder lives at Z in [5.75, 6.25], |X| > 0.96, Y in [-0.42, +0.25].
    #   - Separate small/medium islands (<2000 verts: shoulder pauldrons C03/C04, forearms C07/C08, elbow fins C21/C22, hands, hip discs C13/C14)
    #     use whole-island consistency so hip discs (|X|<=0.90) stay 100% Hips and pauldrons/forearms stay 100% Arm/ForeArm.
    #   - Giant main body C00 (>=2000 verts) ALWAYS KEEPS its raw_arm_verts (NEVER discard by global fraction <= 0.15!!).
    raw_arm_verts = set()
    for vi, v in enumerate(me.vertices):
        p = v.co
        ax = abs(p.x)
        # Exclude head/neck (Z > 7.55, |X| < 0.66)
        if p.z > 7.55 and ax < 0.66:
            continue
        # Exclude backpack & back wings (Y < -0.42, |X| < 1.10, Z > 6.25) and front chest (Y > +0.36, |X| < 1.05, Z > 6.25)
        if p.z > 6.25 and p.y < -0.42 and ax < 1.10:
            continue
        if p.z > 6.25 and p.y > 0.36 and ax < 1.05:
            continue
        is_arm = (
            (p.z >= 5.72 and p.z < 7.85 and ax > 0.76)
            or (3.50 < p.z < 5.72 and ax > 0.96)
        )
        if is_arm:
            raw_arm_verts.add(vi)

    # Connected-component consistency pass ONLY for separate islands (<2000 verts);
    # keep raw_arm_verts intact on the giant main body component C00 (>=2000 verts)!
    adj = [[] for _ in range(len(me.vertices))]
    for e in me.edges:
        a, b = e.vertices[0], e.vertices[1]
        adj[a].append(b)
        adj[b].append(a)
    visited = [False] * len(me.vertices)
    arm_verts = set()
    c00_arm_count = 0
    for vi in range(len(me.vertices)):
        if visited[vi]:
            continue
        comp = []
        stack = [vi]
        visited[vi] = True
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nb in adj[cur]:
                if not visited[nb]:
                    visited[nb] = True
                    stack.append(nb)
        if len(comp) >= 2000:
            # Main body mesh C00:
            #   - Below Z = 5.65 is 100% pelvis/thighs/legs (forearms C07/C08 & hands are separate islands!).
            #   - All red arm pieces (pauldrons C03/C04, forearms C07/C08, elbow fins C21/C22) are separate islands,
            #     so EVERY red vertex in C00 belongs to torso/chest/collar/backpack!
            for idx in comp:
                if idx in raw_arm_verts:
                    p_c = me.vertices[idx].co
                    if p_c.z < 5.65 or (v_is_red[idx] and p_c.z > 6.32 and abs(p_c.x) < 1.05):
                        continue
                    arm_verts.add(idx)
                    c00_arm_count += 1
        else:
            in_arm = sum(1 for idx in comp if idx in raw_arm_verts)
            frac = in_arm / len(comp)
            if frac >= 0.55:
                arm_verts.update(comp)
            # Hip discs C13/C14 have frac = 0.0 -> excluded 100%!
    print(f"  [ArmIso] raw={len(raw_arm_verts)} -> final arm_verts={len(arm_verts)} (incl. C00 upper-arms/elbows={c00_arm_count})")

    # Two-stage exact arm alignment onto Chromia's ForeArm (±1.285, -0.037, 6.149) and Hand (±1.285, -0.037, 4.619)
    # Measured raw Right Elbow = (1.211, -0.129, 6.040), Right Wrist = (1.505, +0.146, 4.690)
    # Shifting elbow dead-on ForeArm pivot eliminates 100% of elbow separation during 90°+ arm folds!
    s_elb_z = 6.040
    s_wrs_z = 4.690
    for vi in arm_verts:
        p = me.vertices[vi].co
        sign = -1.0 if p.x < 0 else 1.0
        d_elb = Vector((sign * 0.074, +0.092, +0.109))
        d_wrs = Vector((sign * -0.220, -0.183, -0.071))
        if p.z >= s_elb_z:
            # Shoulder (7.40) -> Elbow (6.04)
            t = smoothstep_scalar(7.40, s_elb_z, p.z)
            p += d_elb * t
        elif p.z >= s_wrs_z:
            # Elbow (6.04) -> Wrist (4.69)
            t = smoothstep_scalar(s_elb_z, s_wrs_z, p.z)
            p += d_elb.lerp(d_wrs, t)
        else:
            # Rigid hand & fingers below wrist
            p += d_wrs
    me.update()
    print(f"  [Align] Aligned {len(arm_verts)} arm vertices dead-on Chromia ForeArm (±1.285,-0.037,6.149) & Hand (±1.285,-0.037,4.619)")

    # Build Chromia 63-bone armature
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

    # Assign crisp anatomical Chromia 63-bone weights
    for b in ch_bones:
        if b["name"] not in body.vertex_groups:
            body.vertex_groups.new(name=b["name"])
    vgs = {vg.name: vg for vg in body.vertex_groups}

    def add_w(vi, bname, w):
        if w > 0.005 and bname in vgs:
            vgs[bname].add([vi], min(1.0, w), "ADD")

    for vi, v in enumerate(me.vertices):
        p = v.co
        ax = abs(p.x)
        side = "Left" if p.x < 0 else "Right"

        # 1. Head, Chin, Lips, Helmet & Orange Crest FIRST (COLOR + FACE-BOX AWARE separation:
        #    - Front face box (|X| < 0.28, Y > +0.38, Z > 7.56): ALWAYS 100% Head (protects reddish-orange lips & chin!)
        #    - Above Z = 7.85 & |X| < 0.66: ALWAYS 100% Head (helmet, ears, orange crest)
        #    - Outside face box, RED_ARMOR below Z = 7.85 is NEVER Head/Neck -> chest collar stays 100% rigid Spine1!
        #    - Central grey neck column (Z in [7.48, 7.80], |X| < 0.28, Y in [-0.26, +0.38]): smooth Neck -> Head!)
        if vi not in arm_verts and ax < 0.66:
            in_face_box = (ax < 0.28 and p.y > 0.38 and p.z > 7.56)
            if p.z > 7.85 or in_face_box:
                add_w(vi, "Head", 1.0)
                continue
            elif not v_is_red[vi] and p.z > 7.55 and p.y > -0.38:
                if v_is_gold_face[vi] or p.y > 0.35 or p.z > 7.80:
                    add_w(vi, "Head", 1.0)
                    continue
                elif ax < 0.28 and -0.26 < p.y <= 0.38:
                    t_neck = smoothstep_scalar(7.52, 7.80, p.z)
                    add_w(vi, "Neck", 1.0 - t_neck)
                    add_w(vi, "Head", t_neck)
                    continue

        # 2. Back red fins / backpack + lower grey backpack exhaust vent -> 100% RIGID Spine1
        if vi not in arm_verts:
            if p.z >= 6.12 and p.y < -0.25 and ax < 1.12:
                add_w(vi, "Spine1", 1.0)
                continue

        # 3. Arms + Forearms + Hands
        if vi in arm_verts:
            z_elb = ch_pos[f"{side}ForeArm"][2]
            z_wrs = ch_pos[f"{side}Hand"][2]
            if p.z > z_elb + 0.09:
                add_w(vi, f"{side}Arm", 1.0)
            elif p.z >= z_elb - 0.09:
                t = smoothstep_scalar(z_elb + 0.09, z_elb - 0.09, p.z)
                add_w(vi, f"{side}Arm", 1.0 - t)
                add_w(vi, f"{side}ForeArm", t)
            elif p.z >= z_wrs + 0.05:
                add_w(vi, f"{side}ForeArm", 1.0)
            elif p.z >= z_wrs - 0.04:
                t = smoothstep_scalar(z_wrs + 0.05, z_wrs - 0.04, p.z)
                add_w(vi, f"{side}ForeArm", 1.0 - t)
                add_w(vi, f"{side}Hand", t)
            else:
                add_w(vi, f"{side}Hand", 1.0)
            continue

        # 4. Rigid Red Pelvis/Crotch/Glutes (100% Hips) + Diagonal Anatomical Hip-Socket Crease for Orange Thighs!
        #    - ALL red pelvis/crotch/glutes armor (Z >= 4.52, |X| < 0.96) + inner center crotch (Z >= 4.52, |X| < 0.24)
        #      stay 100% RIGID Hips (zero soft-rubber butt/crotch wobble!).
        #    - Orange thighs emerge cleanly below diagonal crease z_crease = 4.56 + 0.62 * |X| with crisp 14cm socket blend.
        z_crease = 4.56 + 0.62 * ax
        is_rigid_pelvis_shell = (
            (p.z >= 4.52 and p.z >= z_crease - 0.14 and ax < 0.96 and v_is_red[vi])
            or (p.z >= 4.52 and ax < 0.24)
        )
        if not is_rigid_pelvis_shell and p.z < z_crease + 0.08 and ax > 0.08:
            z_leg = ch_pos[f"{side}Leg"][2]
            z_ft = ch_pos[f"{side}Foot"][2]
            if p.z > z_crease - 0.06:
                t = smoothstep_scalar(z_crease + 0.08, z_crease - 0.06, p.z)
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
        #    while keeping entire red backpack, wings & exhaust vent 100% RIGID Spine1!
        #    - Z <= 5.55          : 100% RIGID Hips   (entire red pelvis, crotch, glutes & hip discs)
        #    - 5.55 < Z <= 6.25   : 70cm smooth Hips -> Spine ONLY (0% Spine1 in grey abs -> zero 1m lever-arm corkscrew!)
        #    - 6.25 < Z < 6.95    : 70cm smooth Spine -> Spine1 across chest up to Spine1 pivot (7.18)
        #    - Z >= 6.95          : 100% RIGID Spine1 (upper chest, collar, shoulders, backpack & wings!)
        if p.z <= 5.55:
            add_w(vi, "Hips", 1.0)
        elif p.z <= 6.25:
            t = smoothstep_scalar(5.55, 6.25, p.z)
            add_w(vi, "Hips", 1.0 - t)
            add_w(vi, "Spine", t)
        elif p.z < 6.95:
            t = smoothstep_scalar(6.25, 6.95, p.z)
            add_w(vi, "Spine", 1.0 - t)
            add_w(vi, "Spine1", t)
        else:
            add_w(vi, "Spine1", 1.0)

    bpy.context.view_layer.objects.active = body
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)

    body.name = "cha_novastar_gs_00"
    body.data.name = "cha_novastar_gs_00"
    body.parent = arm_obj
    amod = body.modifiers.new("Armature", "ARMATURE")
    amod.object = arm_obj

    out_fbx = UNITY_DIR / "novastar_chromia_robot.fbx"
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.fbx(
        filepath=str(out_fbx),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False,
        object_types={"ARMATURE", "MESH"},
        use_armature_deform_only=False,
        add_leaf_bones=False,
        mesh_smooth_type="FACE",
    )
    print(f"[✓] Exported Robot FBX -> {out_fbx.name} (verts={len(body.data.vertices)}, polys={len(body.data.polygons)})")


def export_vehicle_fbx():
    """Join Novastar vehicle body + 4 procedural wheels (Submesh 0) + Roof Turret (Submesh 1),
    align to Chromia vehicle 26-bone COG rig, and export novastar_chromia_vehicle.fbx.
    """
    with open(VEH_BINDPOSE_JSON, "r", encoding="utf-8") as f:
        vbones = json.load(f)

    bpy.ops.wm.open_mainfile(filepath=str(VEH_BLEND))
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    body_obj = bpy.data.objects["Novastar_Vehicle_Body"]
    turret_obj = bpy.data.objects["Novastar_Roof_Turret"]
    wheel_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Wheel_")]
    assert len(wheel_objs) == 4, f"Expected 4 wheels, got {[o.name for o in wheel_objs]}"

    # Create 2 clean materials: Slot 0 = VehicleBody+Wheels, Slot 1 = RoofTurret
    mat_veh = bpy.data.materials.new("cha_novastar_veh_mat")
    mat_wpn = bpy.data.materials.new("cha_novastar_wpn_mat")

    # Bisect along X=0 and mirror the spotless +X half onto -X, AND pin both front silver chin lips cleanly to the pure silver swatch UV!
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bm_sym = bmesh.new()
    bm_sym.from_mesh(body_obj.data)
    geom_all = list(bm_sym.verts) + list(bm_sym.edges) + list(bm_sym.faces)
    bmesh.ops.bisect_plane(
        bm_sym, geom=geom_all,
        plane_co=(0.0, 0.0, 0.0), plane_no=(-1.0, 0.0, 0.0),
        clear_inner=False, clear_outer=True, dist=1e-5
    )
    bm_sym.to_mesh(body_obj.data)
    bm_sym.free()
    mir = body_obj.modifiers.new("SymMirror", "MIRROR")
    mir.use_axis = (True, False, False)
    mir.use_mirror_merge = True
    mir.merge_threshold = 0.001
    bpy.ops.object.modifier_apply(modifier="SymMirror")

    # Guarantee 100% pure metallic silver on both front chin splitter lips (no red UV bleed!)
    uv_b = body_obj.data.uv_layers.active
    if uv_b is not None:
        for poly in body_obj.data.polygons:
            c = poly.center
            if c.y < -0.525 and c.z < 0.070 and abs(c.x) > 0.145:
                for li in poly.loop_indices:
                    uv_b.data[li].uv = (0.055, 0.985)

    # Ensure body has UVMap, crisp hard-surface Weighted Normal + 26° EdgeSplit (eliminates fender shading bands!), & assign mat_veh
    body_obj.data.materials.clear()
    body_obj.data.materials.append(mat_veh)
    for p in body_obj.data.polygons:
        p.material_index = 0
        p.use_smooth = True
    body_obj.data.use_auto_smooth = True
    body_obj.data.auto_smooth_angle = math.radians(26.0)
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    wn = body_obj.modifiers.new("HardSurfaceWN", "WEIGHTED_NORMAL")
    wn.weight = 50
    wn.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier="HardSurfaceWN")
    es = body_obj.modifiers.new("HardSurfaceEdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(26.0)
    bpy.ops.object.modifier_apply(modifier="HardSurfaceEdgeSplit")

    # For each procedural wheel: assign UVs to the tire swatch (0.015, 0.985) or hub swatch (0.055, 0.985) based on material slot!
    for wobj in wheel_objs:
        # Apply wheel transforms first
        bpy.ops.object.select_all(action="DESELECT")
        wobj.select_set(True)
        bpy.context.view_layer.objects.active = wobj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

        me = wobj.data
        uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
        uv_layer.name = "UVMap"
        for p in me.polygons:
            is_hub = (p.material_index == 1)
            u_val, v_val = (0.055, 0.985) if is_hub else (0.015, 0.985)
            for li in p.loop_indices:
                uv_layer.data[li].uv = (u_val, v_val)
            p.material_index = 0
        me.materials.clear()
        me.materials.append(mat_veh)

    # Apply turret transforms & assign mat_wpn (Slot 1)
    bpy.ops.object.select_all(action="DESELECT")
    turret_obj.select_set(True)
    bpy.context.view_layer.objects.active = turret_obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if turret_obj.data.uv_layers:
        turret_obj.data.uv_layers.active.name = "UVMap"
    turret_obj.data.materials.clear()
    turret_obj.data.materials.append(mat_wpn)
    for p in turret_obj.data.polygons:
        p.material_index = 0

    # Join body + 4 wheels + turret into one 2-submesh vehicle object!
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    for wobj in wheel_objs:
        wobj.select_set(True)
    turret_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.join()

    veh = body_obj
    veh.name = "cha_novastar_gs_01"
    veh.data.name = "cha_novastar_gs_01"

    # Orient nose toward +Y (was -Y -> rotate 180° around Z) & scale to sleek proportional length (7.30m, -20% vs 9.10m!)
    ys = [v.co.y for v in veh.data.vertices]
    orig_len = max(ys) - min(ys)
    scale_f = 7.30 / orig_len
    M = Matrix.Scale(scale_f, 4) @ Matrix.Rotation(math.pi, 4, "Z")
    veh.data.transform(M)

    xs = [v.co.x for v in veh.data.vertices]
    ys = [v.co.y for v in veh.data.vertices]
    zs = [v.co.z for v in veh.data.vertices]
    dx = -0.5 * (min(xs) + max(xs))
    dy = -0.5 * (min(ys) + max(ys)) - 0.10
    dz = -min(zs)  # Wheels touch ground cleanly at Z = 0.0!
    veh.data.transform(Matrix.Translation((dx, dy, dz)))
    veh.data.update()

    # Build Chromia 26-bone vehicle armature & bind 100% to COG
    arm_data = bpy.data.armatures.new("Chromia_Vehicle_Skeleton")
    arm_obj = bpy.data.objects.new("Chromia_Vehicle_Armature", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb_map = {}
    for b in vbones:
        eb = arm_data.edit_bones.new(b["name"])
        p = Vector(b["blender_pos"])
        eb.head = p
        eb.tail = p + Vector((0.0, 0.18, 0.0))
        eb_map[b["name"]] = eb
    for b in vbones:
        pn = b["parent"]
        if pn and pn in eb_map:
            eb_map[b["name"]].parent = eb_map[pn]
    bpy.ops.object.mode_set(mode="OBJECT")

    for b in vbones:
        veh.vertex_groups.new(name=b["name"])
    cog_vg = veh.vertex_groups["COG"]
    cog_vg.add(list(range(len(veh.data.vertices))), 1.0, "REPLACE")

    veh.parent = arm_obj
    amod = veh.modifiers.new("Armature", "ARMATURE")
    amod.object = arm_obj

    out_fbx = UNITY_DIR / "novastar_chromia_vehicle.fbx"
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    veh.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.fbx(
        filepath=str(out_fbx),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False,
        object_types={"ARMATURE", "MESH"},
        use_armature_deform_only=False,
        add_leaf_bones=False,
        mesh_smooth_type="FACE",
    )
    print(f"[✓] Exported Vehicle FBX -> {out_fbx.name} (verts={len(veh.data.vertices)}, polys={len(veh.data.polygons)}, mats={len(veh.data.materials)})")


def export_pistol_fbxs():
    """Export Novastar Weapon aligned to Chromia's pistol_right and pistol_left (2 bones: COG + FX).
    Chromia pistol Unity mesh-local coords:
      COG (grip)   = (-0.401, +0.150 / -0.156, +0.085)
      FX  (muzzle) = (-2.765, +0.150 /  0.000, +0.638)
      Forward = Unity -X, Up = Unity +Z, Side = Unity Y.
    Wait: Blender FBX -> Unity axis mapping (when grafted via BuildGraftedMesh with AxisSpec):
      Let's export BOTH pistols in exact Unity-compatible orientation directly as simple rigged FBX
      with bones ['COG', 'FX'] so Unity grafts them cleanly!
    """
    for side, y_off, out_name, mesh_name in [
        ("right", +0.150, "novastar_chromia_pistol_right.fbx", "cha_novastar_wpns_pistol_right"),
        ("left",  -0.156, "novastar_chromia_pistol_left.fbx",  "cha_novastar_wpns_pistol_left"),
    ]:
        bpy.ops.wm.open_mainfile(filepath=str(WPN_BLEND))
        for o in list(bpy.data.objects):
            if o.type != "MESH":
                bpy.data.objects.remove(o, do_unlink=True)
        wpn = bpy.data.objects["Novastar_Weapon"]

        # Raw Novastar_Weapon in Blender:
        #   Length along Y (barrel tip at Y_min, stock at Y_max)
        #   Height along Z (grip bottom at Z=0, scope top at Z_max)
        #   Width along X (centered at X=0)
        # Target in Blender space (which Unity FBX importer maps via (-x, z, -y) OR our BuildGraftedMesh AxisSpec):
        # Wait: in Chromia's robot AxisSpec, Blender (x, y, z) -> Unity (-x, z, y)!
        # Let's verify:
        #   Blender +X -> Unity -X  (Forward / Barrel!)
        #   Blender +Y -> Unity +Z  (Up / Scope!)
        #   Blender +Z -> Unity +Y  (Side / Thickness!)
        # Let's check:
        #   Raw weapon barrel is at -Y, up is +Z, side is +X.
        #   Map raw (rx, ry, rz) -> Blender (bx, by, bz) such that Unity (-bx, bz, by) has:
        #     Unity X = -bx -> we want barrel (-ry) to point to Unity -X, so bx = -ry!
        #     Unity Z =  by -> we want up (+rz) to point to Unity +Z, so by = +rz!
        #     Unity Y =  bz -> we want side (+rx) to point to Unity +Y, so bz = +rx!
        #   Check determinant of matrix:
        #     bx = -ry
        #     by =  rz
        #     bz =  rx
        #     det = det([[0,-1,0],[0,0,1],[1,0,0]]) = -1 * (0 - 1) = +1! Pure right-handed rotation!!
        ys = [v.co.y for v in wpn.data.vertices]
        zs = [v.co.z for v in wpn.data.vertices]
        orig_len = max(ys) - min(ys)
        # Chromia pistol length is 2.667m (X from +0.29 to -2.38, muzzle FX at -2.765). Scale Novastar rifle to 2.95m!
        scale_f = 2.95 / orig_len

        # Apply pure right-handed rotation + scale + translation so grip sits at Unity (-0.40, y_off, +0.085)
        # and barrel tip sits near Unity (-2.75, y_off, +0.638)!
        # Raw handle center is roughly at y ≈ +0.32*orig_len (back third), z ≈ +0.18*(max(zs)-min(zs))
        y_min, y_max = min(ys), max(ys)
        z_min, z_max = min(zs), max(zs)
        y_mid_barrel = y_min  # front tip in raw space
        z_barrel = z_min + 0.52 * (z_max - z_min)

        for v in wpn.data.vertices:
            rx, ry, rz = v.co.x * scale_f, (v.co.y - y_min) * scale_f, (v.co.z - z_barrel) * scale_f
            # Now barrel tip is at ry=0, stock at ry=+2.95, barrel centerline at rz=0!
            # Target Unity coords:
            #   ux = -2.75 + ry   (muzzle at -2.75, stock at +0.20, grip around -0.45!)
            #   uy = y_off + rx   (centered on hand Y!)
            #   uz = +0.638 + rz  (barrel centerline aligned dead-on FX muzzle Z = +0.638!)
            ux = -2.75 + ry
            uy = y_off + rx
            uz = 0.638 + rz
            # Convert Unity (ux, uy, uz) -> Blender (bx, by, bz) accounting for Unity FBX importer X-flip + AxisSpec sx=-1 (net +1 on X!):
            v.co.x = ux
            v.co.y = uz
            v.co.z = uy
        wpn.data.update()

        # Build 2-bone armature ['COG', 'FX']
        arm_data = bpy.data.armatures.new(f"Pistol_{side}_Skel")
        arm_obj = bpy.data.objects.new(f"Pistol_{side}_Armature", arm_data)
        bpy.context.collection.objects.link(arm_obj)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="EDIT")
        eb_cog = arm_data.edit_bones.new("COG")
        eb_cog.head = Vector((-0.401, 0.085, y_off))
        eb_cog.tail = Vector((-0.401, 0.285, y_off))
        eb_fx = arm_data.edit_bones.new("FX")
        eb_fx.head = Vector((-2.765, 0.638, y_off))
        eb_fx.tail = Vector((-2.765, 0.838, y_off))
        eb_fx.parent = eb_cog
        bpy.ops.object.mode_set(mode="OBJECT")

        wpn.vertex_groups.new(name="COG").add(list(range(len(wpn.data.vertices))), 1.0, "REPLACE")
        wpn.vertex_groups.new(name="FX")
        wpn.name = mesh_name
        wpn.data.name = mesh_name
        wpn.parent = arm_obj
        amod = wpn.modifiers.new("Armature", "ARMATURE")
        amod.object = arm_obj

        out_fbx = UNITY_DIR / out_name
        bpy.ops.object.select_all(action="DESELECT")
        arm_obj.select_set(True)
        wpn.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.export_scene.fbx(
            filepath=str(out_fbx),
            use_selection=True,
            apply_scale_options="FBX_SCALE_ALL",
            bake_space_transform=False,
            object_types={"ARMATURE", "MESH"},
            use_armature_deform_only=False,
            add_leaf_bones=False,
            mesh_smooth_type="FACE",
        )
        print(f"[✓] Exported Pistol ({side}) FBX -> {out_fbx.name} (verts={len(wpn.data.vertices)}, polys={len(wpn.data.polygons)})")


def main():
    print("=== Building Novastar Chromia FBXs & Kabam PBR Textures ===")
    build_robot_kabam_textures()
    build_vehicle_and_weapon_kabam_textures()
    export_robot_fbx()
    export_vehicle_fbx()
    export_pistol_fbxs()
    print("=== All Novastar FBXs & Textures Ready! ===")


if __name__ == "__main__":
    main()

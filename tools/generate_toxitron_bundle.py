#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_toxitron_bundle.py

End-to-end builder for Decepticon Demolitions Toxitron (荼毒天, bot_id = toxitron_gs):
1. Recolors Nemesis Prime's weapon texture & RAOE into a glowing molten corrosive orange Energon Axe
   (+ dark gunmetal ion rifle).
2. Patches the native cha_nemesisprime_gs_voyager2015_00 Mesh in-place with Scheme B micro-UV shift
   (only the viewer-left chest glass triangles shifted to the unused 1024x1024 empty slot, preserving
   100% of original 60+ bones, BindPoses, BoneWeights, and sharp official normals).
3. Sets PropsController 'axe' InitFlags = -25 and enables axe SkinnedMeshRenderers for permanent wielding.
4. Recolors weapon PBR material & axe slash/lightning VFX materials from Nemesis purple -> corrosive orange.
5. Applies ASSETBUNDLE_SIZE_OPTIMIZATION_GUIDE.md compression (ETC_RGB4 for Albedo, RGB24/RGBA32 for NM/RAOE,
   .resS compaction, LZ4 packer) and unique CAB namespace isolation.
6. Generates standard 4-piece UI portraits from the Unity Scheme B studio renders.
"""

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import math
import struct
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
import UnityPy
from UnityPy.enums import TextureFormat

ROOT = Path(r"E:\Agent\TFTF-blender")
APK_PATH = ROOT / "com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"
BUNDLE_ENTRY = "assets/assetpack/nemesisprime_gs_voyager2015_odr/nemesisprime_gs_voyager2015.assetbundle"

SCHEME_B_DIR = ROOT / "build" / "toxitron_hunyuan" / "scheme_b"
AXE_DIR = ROOT / "build" / "toxitron_hunyuan" / "axe_inspect"
AXE_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_REDECO = ROOT / "assets_redeco"
ASSETS_REDECO.mkdir(parents=True, exist_ok=True)

BOT_ID = "toxitron_gs"
OLD_CAB = "CAB-b410173457409b90fdb6c9c74aebad82"
NEW_CAB = "CAB-70c170c170c170c170c170c170c17001"  # Unique 36-char CAB

# Exact Scheme B micro-UV shift (+142 px in +U, +24 px image-down -> -24/1024 in Unity/Blender V)
DU = 142.0 / 1024.0
DV = -24.0 / 1024.0


def build_corrosive_orange_weapon_textures(wpns_a_orig: Image.Image, wpns_raoe_orig: Image.Image):
    """Recolor Nemesis Prime purple energon axe into molten corrosive orange energon axe."""
    arr = np.array(wpns_a_orig.convert("RGB"), dtype=np.float32)
    H, W, _ = arr.shape
    yy, xx = np.mgrid[0:H, 0:W]
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0

    out = arr.copy()

    # 1. Axe Energy Blade region (lower-right purple energy blade X>=580, Y>=580, plus any bright purple glow pixels)
    is_purple_energy = (b > g + 22) & (r > g + 8) & (yy >= 480)
    is_blade_zone = (xx >= 580) & (yy >= 600) & (is_purple_energy | (b > 110))

    # Molten corrosive orange-gold palette for blade:
    # Darker base = deep fiery orange (220, 62, 4), Brighter cutting edge = incandescent gold-orange (255, 195, 38)
    edge_hot = np.clip((lum - 0.35) / 0.55, 0.0, 1.0)
    blade_r = np.clip(218.0 + 37.0 * edge_hot, 0, 255)
    blade_g = np.clip(58.0 + 138.0 * np.power(edge_hot, 0.85), 0, 255)
    blade_b = np.clip(6.0 + 34.0 * np.power(edge_hot, 1.6), 0, 255)

    out[is_blade_zone, 0] = blade_r[is_blade_zone]
    out[is_blade_zone, 1] = blade_g[is_blade_zone]
    out[is_blade_zone, 2] = blade_b[is_blade_zone]

    # 2. Axe Shaft & Mechanical Housing (lower-left Y>=495, X<620, outside blade):
    # Keep sleek dark weathered gunmetal (matching Nemesis Prime's dark handle in battle),
    # recoloring ONLY the purple energy grooves/accents to glowing molten amber-orange!
    is_shaft_zone = (yy >= 495) & (~is_blade_zone)
    is_shaft_purple = is_shaft_zone & (b > g + 12) & (b > r + 2)
    is_shaft_metal = is_shaft_zone & (~is_shaft_purple)

    # Dark weathered gunmetal steel for handle & axe head housing
    out[is_shaft_metal, 0] = np.clip(arr[is_shaft_metal, 0] * 0.72 + 10.0, 0, 255)
    out[is_shaft_metal, 1] = np.clip(arr[is_shaft_metal, 1] * 0.70 + 8.0, 0, 255)
    out[is_shaft_metal, 2] = np.clip(arr[is_shaft_metal, 2] * 0.65 + 6.0, 0, 255)

    # Glowing molten amber-orange energy channels on shaft/collar
    out[is_shaft_purple, 0] = np.clip(235.0 * (0.55 + 0.45 * lum[is_shaft_purple]), 0, 255)
    out[is_shaft_purple, 1] = np.clip(95.0 * (0.45 + 0.55 * lum[is_shaft_purple]), 0, 255)
    out[is_shaft_purple, 2] = np.clip(10.0 * (0.35 + 0.65 * lum[is_shaft_purple]), 0, 255)

    # 3. Ion Rifle & Pistol (upper half Y<495): keep sleek dark gunmetal, tint small purple dots to glowing orange
    is_gun_purple = (yy < 495) & (b > g + 18) & (r > g + 6)
    out[is_gun_purple, 0] = 245.0
    out[is_gun_purple, 1] = 115.0
    out[is_gun_purple, 2] = 15.0

    wpns_a_new = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))

    # 4. Preserve Nemesis Prime's EXACT official wpns_RAOE (256x256 RGB24):
    # R = Roughness (~65), G = AO (~227), B = Emissive (~7.3, ONLY blade cutting edge & energy veins!).
    # Never flood B across the metal shaft, otherwise Android HDR bloom blows the entire axe into solid neon yellow!
    wpns_raoe_rgb = wpns_raoe_orig.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR)

    wpns_a_new.save(AXE_DIR / "cha_toxitron_wpns_a.png")
    wpns_raoe_rgb.save(AXE_DIR / "cha_toxitron_wpns_RAOE.png")
    wpns_a_new.save(ASSETS_REDECO / "cha_toxitron_wpns_a.png")
    print("[OK] Generated dark-gunmetal + molten-orange-blade axe textures (original official wpns_RAOE preserved!)")
    return wpns_a_new, wpns_raoe_rgb


def build_main_raoe_from_official(orig_main_raoe: Image.Image, custom_eye_raoe: Image.Image) -> Image.Image:
    """
    Build 512x512 RGB24 main_tform_misc_RAOE preserving 100% of Nemesis Prime's official R (Roughness ~71)
    and G (Ambient Occlusion ~187) channels — preventing pitch-black PBR AO collapse!
    Applies Scheme B left-chest-window RAOE copy and replaces ONLY head-region B with cleaned Scheme B almond eyes.
    """
    base = orig_main_raoe.convert("RGB").resize((512, 512), Image.Resampling.BILINEAR)
    # Sync Scheme B viewer-left chest glass smooth roughness & AO patch: (106, 240, 166, 318) -> (177, 252)
    glass_patch = base.crop((106, 240, 166, 318))
    base.paste(glass_patch, (177, 252))

    base_arr = np.array(base, dtype=np.uint8)
    eye_src = custom_eye_raoe.convert("RGB").resize((512, 512), Image.Resampling.BILINEAR)
    eye_b = np.array(eye_src, dtype=np.uint8)[:, :, 2]

    # Replace ONLY head region (X < 100, Y < 200) in B (Emissive) with our crisp isolated almond eyeballs
    base_arr[0:200, 0:100, 2] = eye_b[0:200, 0:100]

    # Ensure zero emissive leak on the pasted Scheme B left chest glass slot
    base_arr[252:330, 177:237, 2] = 0

    fixed = Image.fromarray(base_arr, mode="RGB")
    fixed.save(ASSETS_REDECO / "cha_toxitron_main_RAOE.png")
    print(
        f"[OK] Built official-base main_tform_misc_RAOE (512x512 RGB24): "
        f"mean R={base_arr[:,:,0].mean():.1f}, G(AO)={base_arr[:,:,1].mean():.1f}, B(Emis)={base_arr[:,:,2].mean():.1f}"
    )
    return fixed


def patch_mesh_scheme_b_micro_uv(mesh_tt: dict) -> int:
    """
    In-place Scheme B micro-UV patch on native Unity 5.5 cha_nemesisprime_gs_voyager2015_00 Mesh.
    Duplicates ONLY the vertices used by the viewer-left chest glass triangles (SubMesh 0),
    copies all 3 vertex streams (Pos/Norm/Tangent, UV0/UV1, BoneWeights/BoneIndices) bit-for-bit,
    shifts their UV0 & UV1 by (DU, DV) into the unused 1024x1024 slot, and updates m_IndexBuffer.
    """
    vd = mesh_tt["m_VertexData"]
    vcount = vd["m_VertexCount"]
    raw = bytes(vd["m_DataSize"])
    ib = bytes(mesh_tt["m_IndexBuffer"])
    indices = list(struct.unpack(f"<{len(ib) // 2}H", ib))

    # Verified channel layout for cha_nemesisprime_gs_voyager2015_00:
    # Stream 0 (stride 40): offset 0..495280   (Pos float3, Norm float3, Tang float4)
    # Stream 1 (stride 16): offset 495280..693392 (UV0 float2, UV1 float2)
    # Stream 2 (stride 32): offset 693392..1089616 (BoneWeights float4, BoneIndices int4)
    s0_stride, s1_stride, s2_stride = 40, 16, 32

    def align16(n: int) -> int:
        return (n + 15) & ~15

    s0_off = 0
    s1_off = align16(s0_stride * vcount)
    s2_off = align16(s1_off + s1_stride * vcount)
    assert s2_off + s2_stride * vcount == len(raw), f"Unexpected vertex buffer layout: {s2_off + s2_stride * vcount} != {len(raw)}"

    # Extract streams as mutable bytearrays per vertex
    s0_bytes = bytearray(raw[s0_off : s0_off + s0_stride * vcount])
    s1_bytes = bytearray(raw[s1_off : s1_off + s1_stride * vcount])
    s2_bytes = bytearray(raw[s2_off : s2_off + s2_stride * vcount])

    # Identify SubMesh 0 triangles belonging to viewer-left chest glass:
    # Note: In Unity Left-Handed space (native Mesh), X = -OBJ_X!
    # In OBJ/Blender (-Y front), viewer-left was X < 0; therefore in native Unity (+Z front), viewer-left is X > 0!
    # Verify: standing at +Z looking at character facing +Z, character's RIGHT arm is on viewer's LEFT -> Unity -X or +X?
    # Wait: earlier v0 in OBJ was +3.2872 and v0 in native Unity was -3.2872 (exact negation: Unity_X = -Blender_X!).
    # So Blender X < 0 (viewer's left) == Native Unity X > 0!
    sm0 = mesh_tt["m_SubMeshes"][0]
    tri_start = (sm0["firstByte"] // 2) // 3
    tri_count = sm0["indexCount"] // 3

    u_min, u_max = 224.0 / 1024.0, 315.0 / 1024.0
    v_min, v_max = 1.0 - (625.0 / 1024.0), 1.0 - (509.0 / 1024.0)

    target_tris = []
    for t in range(tri_start, tri_start + tri_count):
        i0, i1, i2 = indices[3 * t], indices[3 * t + 1], indices[3 * t + 2]
        # Read 3D positions & UV0
        xs, us, vs = [], [], []
        for vi in (i0, i1, i2):
            px, py, pz = struct.unpack_from("<3f", s0_bytes, vi * s0_stride)
            u0, v0 = struct.unpack_from("<2f", s1_bytes, vi * s1_stride)
            xs.append(px)
            us.append(u0)
            vs.append(v0)
        cx = sum(xs) / 3.0
        uc = sum(us) / 3.0
        vc = sum(vs) / 3.0
        # Viewer-left in native Unity is cx > 0.0 (equivalent to Blender cx < 0.0)
        if cx > 0.0 and (u_min <= uc <= u_max) and (v_min <= vc <= v_max):
            target_tris.append(t)

    assert len(target_tris) == 28, f"Expected 28 viewer-left chest glass tris, found {len(target_tris)}!"

    # Duplicate vertices referenced by target_tris and shift ONLY their UV0 & UV1
    dup_map = {}
    new_vcount = vcount
    for t in target_tris:
        for k in range(3):
            old_vi = indices[3 * t + k]
            if old_vi not in dup_map:
                new_vi = new_vcount
                new_vcount += 1
                dup_map[old_vi] = new_vi
                # Copy Stream 0 (Pos, Norm, Tangent) & Stream 2 (BoneWeights, BoneIndices) bit-for-bit!
                s0_bytes.extend(s0_bytes[old_vi * s0_stride : (old_vi + 1) * s0_stride])
                s2_bytes.extend(s2_bytes[old_vi * s2_stride : (old_vi + 1) * s2_stride])
                # Copy Stream 1 (UV0, UV1) with micro-shift (DU, DV)
                u0, v0, u1, v1 = struct.unpack_from("<4f", s1_bytes, old_vi * s1_stride)
                s1_bytes.extend(struct.pack("<4f", u0 + DU, v0 + DV, u1 + DU, v1 + DV))
            indices[3 * t + k] = dup_map[old_vi]

    assert new_vcount < 65535, "Vertex count exceeded 16-bit index limit!"

    # Re-pack 16-byte aligned VertexData
    new_raw = bytearray()
    new_raw.extend(s0_bytes)
    while len(new_raw) % 16 != 0:
        new_raw.append(0)
    new_raw.extend(s1_bytes)
    while len(new_raw) % 16 != 0:
        new_raw.append(0)
    new_raw.extend(s2_bytes)

    vd["m_VertexCount"] = new_vcount
    vd["m_DataSize"] = bytes(new_raw)
    mesh_tt["m_VertexData"] = vd
    mesh_tt["m_IndexBuffer"] = list(struct.pack(f"<{len(indices)}H", *indices))
    sm0["vertexCount"] = new_vcount
    print(f"[OK] Native Mesh Scheme B micro-UV patched: {len(target_tris)} tris, +{len(dup_map)} verts ({vcount} -> {new_vcount}), 100% bones preserved!")
    return len(target_tris)


def _quat_to_mat4(q):
    x, y, z, w = q
    return np.array([
        [1 - 2*(y*y + z*z), 2*(x*y - z*w),     2*(x*z + y*w),     0.0],
        [2*(x*y + z*w),     1 - 2*(x*x + z*z), 2*(y*z - x*w),     0.0],
        [2*(x*z - y*w),     2*(y*z + x*w),     1 - 2*(x*x + y*y), 0.0],
        [0.0,               0.0,               0.0,               1.0],
    ], dtype=np.float64)


def _axis_angle_quat(ax, deg):
    rad = math.radians(deg) * 0.5
    s, c = math.sin(rad), math.cos(rad)
    n = math.sqrt(ax[0]**2 + ax[1]**2 + ax[2]**2)
    return (ax[0]/n*s, ax[1]/n*s, ax[2]/n*s, c)


def _quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw*bx + ax*bw + ay*bz - az*by,
        aw*by - ax*bz + ay*bw + az*bx,
        aw*bz + ax*by - ay*bx + az*bw,
        aw*bw - ax*bx - ay*by - az*bz,
    )


def _trs(pos, q):
    M = _quat_to_mat4(q)
    M[0, 3], M[1, 3], M[2, 3] = pos
    return M


def fix_thumb_green_to_purple(img_main_a: Image.Image, mesh_tt: dict, thumb_bone_idxs: set) -> Image.Image:
    """
    Surgically recolor ONLY the acid-green pixels on the thumb UV island (524 tris weighted to
    LeftHandThumb1..3 / RightHandThumb1..3) to match the unified dark weathered purple of the hand/palm.
    """
    vd = mesh_tt["m_VertexData"]
    vcount = vd["m_VertexCount"]
    raw = bytes(vd["m_DataSize"])
    ib = bytes(mesh_tt["m_IndexBuffer"])
    indices = struct.unpack(f"<{len(ib) // 2}H", ib)

    def align16(n): return (n + 15) & ~15
    s1_off = align16(40 * vcount)
    s2_off = align16(s1_off + 16 * vcount)

    thumb_verts = set()
    for vi in range(vcount):
        w0, w1, w2, w3, b0, b1, b2, b3 = struct.unpack_from("<4f4i", raw, s2_off + vi * 32)
        if sum(w for w, b in ((w0, b0), (w1, b1), (w2, b2), (w3, b3)) if b in thumb_bone_idxs) > 0.25:
            thumb_verts.add(vi)

    # Rasterize thumb UV triangles on 1024x1024 mask + 3px dilation for clean mip/seam padding
    mask_im = Image.new("L", (1024, 1024), 0)
    draw = ImageDraw.Draw(mask_im)
    sm0 = mesh_tt["m_SubMeshes"][0]
    tri_start = (sm0["firstByte"] // 2) // 3
    tri_count = sm0["indexCount"] // 3
    drawn = 0
    for t in range(tri_start, tri_start + tri_count):
        i0, i1, i2 = indices[3 * t], indices[3 * t + 1], indices[3 * t + 2]
        if (i0 in thumb_verts) or (i1 in thumb_verts) or (i2 in thumb_verts):
            pts = []
            for vi in (i0, i1, i2):
                u0, v0 = struct.unpack_from("<2f", raw, s1_off + vi * 16)
                pts.append((u0 * 1024.0, (1.0 - v0) * 1024.0))
            draw.polygon(pts, fill=255)
            drawn += 1

    # Dilate by 3px to cover UV seam bleed cleanly
    mask_im = mask_im.filter(ImageFilter.MaxFilter(7))
    mask_arr = np.array(mask_im, dtype=np.uint8) > 128

    arr = np.array(img_main_a.convert("RGB"), dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # Identify acid-green pixels strictly inside the thumb UV mask
    # Smooth greenness weight: where G exceeds B significantly (acid green has high R & G, low B)
    green_excess = np.clip((np.minimum(r, g) - b - 4.0) / 18.0, 0.0, 1.0)
    blend = np.where(mask_arr, green_excess, 0.0)

    # Map local luminance to unified weathered dark purple matching Thumb1/Palm meanRGB (~56, 37, 59)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    target_r = np.clip(lum * 0.52 + 6.0, 0, 255)
    target_g = np.clip(lum * 0.34 + 4.0, 0, 255)
    target_b = np.clip(lum * 0.58 + 9.0, 0, 255)

    out = arr.copy()
    out[:, :, 0] = r * (1.0 - blend) + target_r * blend
    out[:, :, 1] = g * (1.0 - blend) + target_g * blend
    out[:, :, 2] = b * (1.0 - blend) + target_b * blend

    recolored_px = int((blend > 0.1).sum())
    fixed = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")
    fixed.save(ASSETS_REDECO / "cha_toxitron_main_a.png")
    print(f"[OK] Recolored acid-green thumb -> unified dark purple ({drawn} UV tris, {recolored_px} px cleaned)")
    return fixed


def patch_mesh_clench_right_hand_for_axe(mesh_tt: dict, smr_bones: list, bone_names: list, tr_local: dict, tr_parent: dict):
    """
    Bake a tight clenched right-hand fist pose around Toxitron's permanently wielded axe handle
    directly into cha_nemesisprime_gs_voyager2015_00 vertices & normals, and merge right-finger
    skin weights onto RightHand (bone 35) so the right hand stays firmly gripping the axe in
    Showroom, TeamSelect, Battle Idle, Attacks, and Specials (left hand remains 100% animated).
    """
    rh_idx = bone_names.index("RightHand")
    rh_pid = smr_bones[rh_idx]

    # Map bone index -> name & identify the 15 right-hand finger bones
    rf_indices = {}
    for bi, bn in enumerate(bone_names):
        if bn.startswith("RightHand") and any(f in bn for f in ("Thumb", "Index", "Middle", "Ring", "Pinky")):
            rf_indices[bi] = bn
    rf_set = set(rf_indices.keys())
    pid_to_bi = {pid: bi for bi, pid in enumerate(smr_bones)}

    # Build posed transforms in RightHand local space for the 15 right-hand finger bones
    # Four fingers wrap tightly around the axe shaft at (-0.558, +0.331, Z) with radius ~0.13
    # Thumb wraps inward over the shaft & index finger to lock the grip
    finger_curl = (-74.0, -88.0, -72.0)   # deg around local +Z
    thumb_curl = (
        _quat_mul(_axis_angle_quat((0, 1, 0), -18.0), _axis_angle_quat((0, 0, 1), -68.0)),
        _axis_angle_quat((0, 0, 1), -52.0),
        _axis_angle_quat((0, 0, 1), -42.0),
    )

    posed_in_rh = {rh_pid: np.eye(4, dtype=np.float64)}
    name_to_pid = {bn: pid for pid, bn in zip(smr_bones, bone_names) if bn.startswith("RightHand")}

    for fname in ("Index", "Middle", "Ring", "Pinky"):
        for k, ang in enumerate(finger_curl, 1):
            nm = f"RightHand{fname}{k}"
            pid = name_to_pid[nm]
            ppid = tr_parent[pid]
            lp, lr = tr_local[pid]
            q_new = _quat_mul(lr, _axis_angle_quat((0, 0, 1), ang))
            posed_in_rh[pid] = posed_in_rh[ppid] @ _trs(lp, q_new)

    for k, q_rot in enumerate(thumb_curl, 1):
        nm = f"RightHandThumb{k}"
        pid = name_to_pid[nm]
        ppid = tr_parent[pid]
        lp, lr = tr_local[pid]
        q_new = _quat_mul(lr, q_rot)
        posed_in_rh[pid] = posed_in_rh[ppid] @ _trs(lp, q_new)

    # Load BindPoses from Mesh
    bps = mesh_tt["m_BindPose"]
    B = {}
    for bi in range(len(bps)):
        bp = bps[bi]
        B[bi] = np.array([[bp[f"e{r}{c}"] for c in range(4)] for r in range(4)], dtype=np.float64)

    B_rh = B[rh_idx]
    B_rh_inv = np.linalg.inv(B_rh)

    # Precompute delta matrix D[bi] = B_rh_inv @ M_rh_pose(bi) @ B[bi]
    # For non-right-finger bones (e.g. RightHand itself at knuckle seams), D[bi] = Identity!
    D = {}
    for bi in rf_set:
        pid = smr_bones[bi]
        D[bi] = B_rh_inv @ posed_in_rh[pid] @ B[bi]

    # Patch Stream 0 (Pos, Norm, Tangent) and Stream 2 (BoneWeights, BoneIndices)
    vd = mesh_tt["m_VertexData"]
    vcount = vd["m_VertexCount"]
    raw = bytearray(vd["m_DataSize"])

    def align16(n): return (n + 15) & ~15
    s0_off = 0
    s1_off = align16(40 * vcount)
    s2_off = align16(s1_off + 16 * vcount)

    I4 = np.eye(4, dtype=np.float64)
    patched_verts = 0
    for vi in range(vcount):
        w0, w1, w2, w3, b0, b1, b2, b3 = struct.unpack_from("<4f4i", raw, s2_off + vi * 32)
        pairs = [(w0, b0), (w1, b1), (w2, b2), (w3, b3)]
        if not any((w > 0.0 and b in rf_set) for w, b in pairs):
            continue

        # Compute blended 4x4 skinning delta in mesh space
        M = np.zeros((4, 4), dtype=np.float64)
        for w, b in pairs:
            if w <= 0.0:
                continue
            M += w * (D[b] if b in D else I4)

        px, py, pz, nx, ny, nz, tx, ty, tz, tw = struct.unpack_from("<10f", raw, s0_off + vi * 40)
        p_new = M @ np.array([px, py, pz, 1.0], dtype=np.float64)
        R3 = M[:3, :3]
        n_new = R3 @ np.array([nx, ny, nz], dtype=np.float64)
        n_len = np.linalg.norm(n_new)
        if n_len > 1e-8:
            n_new /= n_len
        t_new = R3 @ np.array([tx, ty, tz], dtype=np.float64)
        t_len = np.linalg.norm(t_new)
        if t_len > 1e-8:
            t_new /= t_len

        struct.pack_into(
            "<10f", raw, s0_off + vi * 40,
            float(p_new[0]), float(p_new[1]), float(p_new[2]),
            float(n_new[0]), float(n_new[1]), float(n_new[2]),
            float(t_new[0]), float(t_new[1]), float(t_new[2]), float(tw),
        )

        # Merge all right-finger bone weights into RightHand (rh_idx), preserving any other bones cleanly
        merged = {}
        for w, b in pairs:
            if w <= 0.0:
                continue
            nb = rh_idx if b in rf_set else b
            merged[nb] = merged.get(nb, 0.0) + w
        sorted_items = sorted(merged.items(), key=lambda kv: -kv[1])[:4]
        total_w = sum(w for _, w in sorted_items)
        new_w = [0.0, 0.0, 0.0, 0.0]
        new_b = [0, 0, 0, 0]
        for idx_k, (nb, w) in enumerate(sorted_items):
            new_w[idx_k] = w / total_w if total_w > 0 else 0.0
            new_b[idx_k] = nb
        struct.pack_into("<4f4i", raw, s2_off + vi * 32, new_w[0], new_w[1], new_w[2], new_w[3], new_b[0], new_b[1], new_b[2], new_b[3])
        patched_verts += 1

    vd["m_DataSize"] = bytes(raw)
    mesh_tt["m_VertexData"] = vd
    print(f"[OK] Baked tight axe-gripping right fist into Mesh ({patched_verts} finger verts -> RightHand[{rh_idx}], left hand untouched!)")
    return patched_verts


def replace_str_in_tree(tree_obj, old_s: str, new_s: str):
    if isinstance(tree_obj, dict):
        for k, v in tree_obj.items():
            if isinstance(v, str) and old_s in v:
                tree_obj[k] = v.replace(old_s, new_s)
            else:
                replace_str_in_tree(v, old_s, new_s)
    elif isinstance(tree_obj, list):
        for idx, item in enumerate(tree_obj):
            if isinstance(item, str) and old_s in item:
                tree_obj[idx] = item.replace(old_s, new_s)
            else:
                replace_str_in_tree(item, old_s, new_s)


def replace_texture_compressed(obj, img: Image.Image, target_fmt: TextureFormat, max_size: int = None, keep_alpha: bool = False):
    t = obj.read()
    im = img.copy()
    if max_size and max(im.size) > max_size:
        scale = max_size / float(max(im.size))
        nw = max(4, int(round(im.size[0] * scale / 4.0)) * 4)
        nh = max(4, int(round(im.size[1] * scale / 4.0)) * 4)
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    if keep_alpha or target_fmt in (TextureFormat.RGBA32, TextureFormat.ETC2_RGBA8):
        im = im.convert("RGBA")
    else:
        im = im.convert("RGB")
    t.m_StreamData.offset = 0
    t.m_StreamData.size = 0
    t.m_StreamData.path = ""
    t.set_image(im, target_format=target_fmt, mipmap_count=1)
    t.save()


def compact_ress(env, skip_pids: set):
    """Strip unused legacy Nemesis textures from .resS while keeping referenced ContactShadow/ground slices."""
    bf = list(env.files.values())[0]
    ress_key = None
    for k in bf.files.keys():
        if k.lower().endswith(".ress"):
            ress_key = k
            break
    if not ress_key:
        return

    ress_file = bf.files[ress_key]
    old_bytes = ress_file.bytes if hasattr(ress_file, "bytes") else bytes(ress_file.save())
    new_chunks = bytearray()
    kept = 0

    for obj in env.objects:
        if obj.path_id in skip_pids:
            continue
        if obj.type.name not in ("Texture2D", "Mesh"):
            continue
        tt = obj.read_typetree()
        sd = tt.get("m_StreamData")
        if not isinstance(sd, dict):
            continue
        size = int(sd.get("size", 0) or 0)
        offset = int(sd.get("offset", 0) or 0)
        path = sd.get("path", "") or ""
        if size <= 0 or not path.lower().endswith(".ress"):
            continue
        while len(new_chunks) % 4 != 0:
            new_chunks.append(0)
        new_off = len(new_chunks)
        new_chunks.extend(old_bytes[offset : offset + size])
        sd["offset"] = new_off
        sd["path"] = f"archive:/{NEW_CAB}/{NEW_CAB}.resS"
        tt["m_StreamData"] = sd
        obj.save_typetree(tt)
        kept += 1

    from UnityPy.streams import EndianBinaryReader
    if len(new_chunks) == 0:
        del bf.files[ress_key]
    else:
        new_reader = EndianBinaryReader(bytes(new_chunks))
        new_reader.flags = getattr(ress_file, "flags", 0)
        bf.files[ress_key] = new_reader
    print(f"[OK] Compacted .resS: {len(old_bytes)/1024:.1f} KB -> {len(new_chunks)/1024:.1f} KB ({kept} referenced slices kept)")


def generate_portraits():
    """Generate official 4-piece UI portraits from our crisp Unity Scheme B torso/head render."""
    src_render = SCHEME_B_DIR / "unity_b_torso_closeup.png"
    if not src_render.exists():
        src_render = Path(r"C:\Users\Xiangli496\.gemini\antigravity\brain\76f5ec0f-a15b-490d-aeb0-5237fdbedbfa\toxitron_b_torso_closeup.png")

    im = Image.open(src_render).convert("RGBA")
    w, h = im.size

    # Crop dynamic bust framing (head + glowing red eyes + asymmetric chest + shoulders)
    # Source is 1280x1280; head+chest+shoulders sit cleanly in X=[120..1160], Y=[30..1070]
    bust = im.crop((110, 20, 1170, 1080))
    # Subtle contrast/vibrance boost for crisp mobile UI card pop
    bust = ImageEnhance.Contrast(bust).enhance(1.08)
    bust = ImageEnhance.Color(bust).enhance(1.08)

    # Remove flat studio dark-grey background (RGB ~ 28,31,36) into clean alpha for Large/Quest/Dialogue portraits
    b_arr = np.array(bust, dtype=np.float32)
    bg_ref = np.array([28.0, 31.0, 36.0])
    dist = np.linalg.norm(b_arr[:, :, :3] - bg_ref, axis=2)
    alpha = np.clip((dist - 6.0) / 14.0, 0.0, 1.0) * 255.0
    b_rgba = bust.copy()
    b_arr[:, :, 3] = alpha
    b_rgba = Image.fromarray(b_arr.astype(np.uint8), mode="RGBA")

    # 1. Large portrait (512x512 RGBA transparent cutout)
    p_large = b_rgba.resize((512, 512), Image.Resampling.LANCZOS)
    p_large.save(ASSETS_REDECO / f"portrait_{BOT_ID}_large.png")

    # 2. Dialogue portrait (512x512 RGBA)
    p_large.save(ASSETS_REDECO / f"{BOT_ID}.png")

    # 3. Questboard portrait (512x512 RGBA)
    p_large.save(ASSETS_REDECO / f"portrait_{BOT_ID}_quest.png")

    # 4. Small portrait (256x256 RGB with menacing dark toxic purple/green radial glow background)
    bg_small = Image.new("RGB", (256, 256), (22, 16, 30))
    yy, xx = np.mgrid[0:256, 0:256]
    r_rad = np.sqrt(((xx - 128) / 128.0) ** 2 + ((yy - 110) / 128.0) ** 2)
    glow = np.clip(1.0 - r_rad, 0.0, 1.0)
    bg_arr = np.zeros((256, 256, 3), dtype=np.uint8)
    bg_arr[:, :, 0] = np.clip(24 + 55 * glow, 0, 255)
    bg_arr[:, :, 1] = np.clip(18 + 82 * glow, 0, 255)
    bg_arr[:, :, 2] = np.clip(34 + 28 * glow, 0, 255)
    bg_small = Image.fromarray(bg_arr, mode="RGB")

    # Slightly tighter head+chest crop for small HUD icon
    small_cut = b_rgba.crop((140, 20, 920, 800)).resize((256, 256), Image.Resampling.LANCZOS)
    bg_small.paste(small_cut, (0, 0), small_cut)
    bg_small.save(ASSETS_REDECO / f"portrait_{BOT_ID}_small.jpg", quality=94)

    print(f"[OK] Generated 4-piece UI portraits for {BOT_ID} in {ASSETS_REDECO}")


def main():
    print(f"=== Building Independent AssetBundle: assets_redeco/{BOT_ID}.assetbundle ===")

    with zipfile.ZipFile(APK_PATH, "r") as z:
        bdata = z.read(BUNDLE_ENTRY)

    env = UnityPy.load(bdata)

    # Load our verified Scheme B textures (always read clean SchemeB base for idempotent builds)
    base_main_a_path = SCHEME_B_DIR / "cha_toxitron_main_a.png"
    img_main_a = Image.open(base_main_a_path if base_main_a_path.exists() else (ASSETS_REDECO / "cha_toxitron_main_a.png")).convert("RGB")
    img_main_nm = Image.open(ASSETS_REDECO / "cha_toxitron_main_NM.png").convert("RGB")
    custom_eye_raoe = Image.open(SCHEME_B_DIR / "cha_toxitron_main_RAOE.png").convert("RGB") if (SCHEME_B_DIR / "cha_toxitron_main_RAOE.png").exists() else Image.open(ASSETS_REDECO / "cha_toxitron_main_RAOE.png").convert("RGB")
    img_tform_a = Image.open(ASSETS_REDECO / "cha_toxitron_tform_misc_A.png").convert("RGB")

    # Pre-pass: extract original donor textures, Transform hierarchy, main SMR bones, & axe COG bone Transforms
    orig_main_raoe = None
    orig_wpns_a = None
    orig_wpns_raoe = None
    axe_cog_tr_pids = set()
    go_names = {}
    tr_to_go = {}
    tr_parent = {}
    tr_local = {}
    main_mesh_pid = None
    main_mesh_tt_ref = None
    main_smr_bones = None

    for obj in env.objects:
        if obj.type.name == "GameObject":
            go_names[obj.path_id] = obj.read_typetree().get("m_Name", "")
        elif obj.type.name == "Transform":
            tt = obj.read_typetree()
            tr_to_go[obj.path_id] = tt["m_GameObject"]["m_PathID"]
            tr_parent[obj.path_id] = tt["m_Father"]["m_PathID"]
            lp, lr = tt["m_LocalPosition"], tt["m_LocalRotation"]
            tr_local[obj.path_id] = ((lp["x"], lp["y"], lp["z"]), (lr["x"], lr["y"], lr["z"], lr["w"]))
        elif obj.type.name == "Mesh":
            tt = obj.read_typetree()
            if tt.get("m_Name") == "cha_nemesisprime_gs_voyager2015_00":
                main_mesh_pid = obj.path_id
                main_mesh_tt_ref = tt
        elif obj.type.name == "Texture2D":
            d = obj.read()
            tname = getattr(d, "m_Name", "")
            if tname == "main_tform_misc_RAOE":
                orig_main_raoe = d.image
            elif tname == "cha_nemesisprime_gs_voyager2015_wpns_a":
                orig_wpns_a = d.image
            elif tname == "wpns_RAOE":
                orig_wpns_raoe = d.image

    for obj in env.objects:
        if obj.type.name == "SkinnedMeshRenderer":
            tt = obj.read_typetree()
            mpid = tt.get("m_Mesh", {}).get("m_PathID")
            if mpid == -8782230591020140175:
                rb_pid = tt.get("m_RootBone", {}).get("m_PathID")
                if rb_pid:
                    axe_cog_tr_pids.add(rb_pid)
            elif mpid == main_mesh_pid and main_smr_bones is None:
                main_smr_bones = [b["m_PathID"] for b in tt.get("m_Bones", [])]

    assert orig_main_raoe is not None, "Missing main_tform_misc_RAOE in donor bundle!"
    assert orig_wpns_a is not None and orig_wpns_raoe is not None, "Missing weapon textures in donor bundle!"
    assert len(axe_cog_tr_pids) == 2, f"Expected 2 axe COG bone Transforms (main + lw), found {len(axe_cog_tr_pids)}"
    assert main_smr_bones is not None and main_mesh_tt_ref is not None, "Missing main robot SMR/Mesh!"

    main_bone_names = [go_names.get(tr_to_go.get(bp, 0), "") for bp in main_smr_bones]
    thumb_bone_idxs = {i for i, bn in enumerate(main_bone_names) if "Thumb" in bn}

    # Fix acid-green thumb -> unified dark weathered purple strictly inside thumb UV mask
    img_main_a = fix_thumb_green_to_purple(img_main_a, main_mesh_tt_ref, thumb_bone_idxs)
    img_main_raoe = build_main_raoe_from_official(orig_main_raoe, custom_eye_raoe)
    img_wpns_a, img_wpns_raoe = build_corrosive_orange_weapon_textures(orig_wpns_a, orig_wpns_raoe)

    # Iterate and patch all bundle objects
    replaced_tex_pids = set()
    for obj in env.objects:
        tname_type = obj.type.name

        if tname_type == "Texture2D":
            tt = obj.read_typetree()
            tname = tt.get("m_Name", "")
            if tname == "cha_nemesisprime_gs_voyager2015_main_a":
                replace_texture_compressed(obj, img_main_a, TextureFormat.ETC_RGB4, max_size=1024, keep_alpha=False)
                replaced_tex_pids.add(obj.path_id)
                print("  [Tex] Patched main_a (1024x1024 ETC_RGB4)")
            elif tname == "main_NM":
                replace_texture_compressed(obj, img_main_nm, TextureFormat.RGB24, max_size=512, keep_alpha=False)
                replaced_tex_pids.add(obj.path_id)
                print("  [Tex] Patched main_NM (512x512 RGB24)")
            elif tname == "main_tform_misc_RAOE":
                replace_texture_compressed(obj, img_main_raoe, TextureFormat.RGB24, max_size=512, keep_alpha=False)
                replaced_tex_pids.add(obj.path_id)
                print("  [Tex] Patched main_tform_misc_RAOE (512x512 RGB24, official R/G AO preserved!)")
            elif tname == "tform_misc_A":
                replace_texture_compressed(obj, img_tform_a, TextureFormat.ETC_RGB4, max_size=1024, keep_alpha=False)
                replaced_tex_pids.add(obj.path_id)
                print("  [Tex] Patched tform_misc_A (1024x1024 ETC_RGB4)")
            elif tname == "cha_nemesisprime_gs_voyager2015_wpns_a":
                replace_texture_compressed(obj, img_wpns_a, TextureFormat.ETC_RGB4, max_size=512, keep_alpha=False)
                replaced_tex_pids.add(obj.path_id)
                print("  [Tex] Patched wpns_a -> Dark Gunmetal + Molten Orange Blade (512x512 ETC_RGB4)")
            elif tname == "wpns_RAOE":
                replace_texture_compressed(obj, img_wpns_raoe, TextureFormat.RGB24, max_size=256, keep_alpha=False)
                replaced_tex_pids.add(obj.path_id)
                print("  [Tex] Patched wpns_RAOE (256x256 RGB24, official blade-edge-only emissive preserved!)")
            else:
                replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
                obj.save_typetree(tt)

        elif tname_type == "Transform":
            tt = obj.read_typetree()
            if obj.path_id in axe_cog_tr_pids:
                # Shift axe COG along handle axis (+Y in Reference space = +Z along shaft) from 0.6659 -> 4.1500
                # so the right fist grips the lower slim handle (exact red-box position matching Nemesis SP1/SP2!)
                old_y = tt["m_LocalPosition"]["y"]
                tt["m_LocalPosition"]["y"] = 4.15
                print(f"  [Transform] Shifted axe COG PathID={obj.path_id} localPosition.y: {old_y:.4f} -> 4.1500 (lower handle grip!)")
            replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
            obj.save_typetree(tt)

        elif tname_type == "Mesh":
            tt = obj.read_typetree()
            if tt.get("m_Name") == "cha_nemesisprime_gs_voyager2015_00":
                patch_mesh_scheme_b_micro_uv(tt)
                patch_mesh_clench_right_hand_for_axe(tt, main_smr_bones, main_bone_names, tr_local, tr_parent)
            replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
            obj.save_typetree(tt)

        elif tname_type == "Material":
            tt = obj.read_typetree()
            mname = tt.get("m_Name", "")
            props = tt.get("m_SavedProperties", {})
            floats = props.get("m_Floats", [])
            colors = props.get("m_Colors", [])

            if mname == "D42B5B20BEECA180412E3A084375B0177A86EDD0":
                # Weapon Material -> Balanced Molten Corrosive Orange Blade Glow (matches Nemesis radiance scale, zero yellow blowout!)
                props["m_Floats"] = [
                    (k, 55.0 if k == "_emissive_overbright_range" else v) for k, v in floats
                ]
                props["m_Colors"] = [
                    (k, {"r": 0.48, "g": 0.13, "b": 0.005, "a": 0.0} if k == "_emissive_intensity_col" else v)
                    for k, v in colors
                ]
                print("  [Mat] Recolored Weapon Material -> Molten Corrosive Orange (col=(0.48,0.13,0.005), overbright=55)")

            elif mname == "8F8E8AAC8FF079A2FAF6E9C0996AD2E2A1995AFF":
                # Main Body Material -> Crisp Crimson Red Eye Emissive
                props["m_Floats"] = [
                    (k, 60.0 if k == "_emissive_overbright_range" else v) for k, v in floats
                ]
                props["m_Colors"] = [
                    (k, {"r": 1.0, "g": 0.03, "b": 0.02, "a": 0.0} if k == "_emissive_intensity_col" else v)
                    for k, v in colors
                ]
                print("  [Mat] Configured Main Body Material -> Crisp Crimson Optics Glow (overbright=60)")

            elif mname in ("609F38EECE3A378D70EF815B10658B6C6737D16A", "1885CDD43C9A8818ABBBC06223DC4AAD24ED4889"):
                # tform_misc Material (waist/forearm/foot/headlights) -> Corrosive Amber-Orange instead of Optimus cyan-blue
                target_ob = 20.0 if mname.startswith("609F") else 10.0
                props["m_Floats"] = [
                    (k, target_ob if k == "_emissive_overbright_range" else v) for k, v in floats
                ]
                props["m_Colors"] = [
                    (k, {"r": 0.75, "g": 0.24, "b": 0.01, "a": 0.0} if k == "_emissive_intensity_col" else v)
                    for k, v in colors
                ]
                print(f"  [Mat] Recolored tform_misc Material {mname[:8]} -> Corrosive Amber Lights (overbright={target_ob})")

            elif mname in ("fx_m_trail_nemesis_gs_a", "fx_m_axe_lightning_a_purple", "fx_m_axe_glow_a", "fx_m_axe_scorch_a"):
                # Axe slash trails & lightning VFX -> Molten Corrosive Orange
                props["m_Colors"] = [
                    (k, {"r": 1.0, "g": 0.42, "b": 0.04, "a": 1.0} if k == "_emissive_intensity_col" else v)
                    for k, v in colors
                ]
                print(f"  [Mat] Recolored VFX Material {mname} -> Corrosive Orange")

            tt["m_SavedProperties"] = props
            replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
            obj.save_typetree(tt)

        elif tname_type == "MonoBehaviour":
            try:
                tt = obj.read_typetree()
                if "_props" in tt:
                    props = tt["_props"]
                    keys = props.get("_serializedKeys", [])
                    vals = props.get("_serializedValues", [])
                    for idx, kname in enumerate(keys):
                        if kname == "axe":
                            vals[idx]["InitFlags"] = -25  # Gameplay | Frontend | MatineeReactor (Lifeline permanent weapon!)
                            if "_startActive" in vals[idx]:
                                vals[idx]["_startActive"] = True
                            print(f"  [PropsController] PathID={obj.path_id}: 'axe' InitFlags -> -25 (PERMANENT WIELD!)")
                    props["_serializedValues"] = vals
                    tt["_props"] = props
                replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
                obj.save_typetree(tt)
            except Exception:
                pass

        elif tname_type == "SkinnedMeshRenderer":
            tt = obj.read_typetree()
            # Enable the two axe SkinnedMeshRenderers by default (Mesh PathID = -8782230591020140175)
            mesh_pid = tt.get("m_Mesh", {}).get("m_PathID")
            if mesh_pid == -8782230591020140175:
                tt["m_Enabled"] = 1
                print(f"  [SMR] Enabled permanent axe SkinnedMeshRenderer (PathID={obj.path_id})")
            replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
            obj.save_typetree(tt)

        elif tname_type == "AssetBundle":
            tt = obj.read_typetree()
            tt["m_Name"] = f"data/{BOT_ID}_odr/{BOT_ID}.assetbundle"
            tt["m_AssetBundleName"] = f"data/{BOT_ID}_odr/{BOT_ID}.assetbundle"
            new_container = []
            for k, v in tt.get("m_Container", []):
                new_k = k.replace("nemesisprime_gs_voyager2015", BOT_ID)
                new_container.append((new_k, v))
            tt["m_Container"] = new_container
            replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
            obj.save_typetree(tt)

        elif tname_type == "GameObject":
            tt = obj.read_typetree()
            gname = tt.get("m_Name", "")
            if gname == "NemesisPrime_GS_Voyager2015":
                tt["m_Name"] = "Toxitron_GS"
            elif gname == "NemesisPrime_GS_Voyager2015_lw":
                tt["m_Name"] = "Toxitron_GS_lw"
            replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
            obj.save_typetree(tt)

        else:
            try:
                tt = obj.read_typetree()
                replace_str_in_tree(tt, OLD_CAB, NEW_CAB)
                obj.save_typetree(tt)
            except Exception:
                pass

    # Compact .resS to drop unused legacy Nemesis textures (skip newly replaced inline textures!)
    compact_ress(env, replaced_tex_pids)

    # Rename internal CAB file keys
    bf = list(env.files.values())[0]
    new_files = {}
    for subfname, subf in bf.files.items():
        new_subfname = subfname.replace(OLD_CAB, NEW_CAB)
        if hasattr(subf, "name"):
            subf.name = new_subfname
        new_files[new_subfname] = subf
    bf.files = new_files

    out_bundle = ASSETS_REDECO / f"{BOT_ID}.assetbundle"
    saved_bytes = bf.save(packer="lz4")
    out_bundle.write_bytes(saved_bytes)
    print(f"\n[OK] Saved compressed independent bundle: {out_bundle} ({len(saved_bytes) / (1024*1024):.2f} MB)")

    # Generate 4-piece UI portraits
    generate_portraits()


if __name__ == "__main__":
    main()

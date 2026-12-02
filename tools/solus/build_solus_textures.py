import sys
import os
import io
import json
import struct
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import numpy as np
from PIL import Image, ImageFilter

REPO = Path(r"E:\Agent\TFTF-blender")
ROBOT_GLB = REPO / "3rd-party-models" / "Solus Prime" / "HY-solus-textured.glb"
FORGE_TEX_DIR = Path(
    r"C:\Users\Xiangli496\.gemini\antigravity\brain\cbf11a6f-9833-4d21-b3d2-69df10dc8e61\scratch\solus_forge_inspect"
)
OUT_TEX_DIR = REPO / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures_HY"
OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)


def extract_glb_images(glb_path: Path):
    with open(glb_path, "rb") as f:
        magic, ver, length = struct.unpack("<III", f.read(12))
        assert magic == 0x46546C67
        c0_len, _ = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(c0_len).decode("utf-8"))
        c1_len, _ = struct.unpack("<II", f.read(8))
        bin_data = f.read(c1_len)
    imgs = []
    for info in gltf.get("images", []):
        bv = gltf["bufferViews"][info["bufferView"]]
        off = bv.get("byteOffset", 0)
        raw = bin_data[off : off + bv["byteLength"]]
        imgs.append(Image.open(io.BytesIO(raw)).convert("RGBA"))
    return imgs


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def rgb_to_hsv_np(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    h = np.zeros_like(cmax)
    mask = delta > 1e-6
    r_m = mask & (cmax == r)
    g_m = mask & (cmax == g) & (~r_m)
    b_m = mask & (~r_m) & (~g_m)
    h[r_m] = ((g[r_m] - b[r_m]) / delta[r_m]) % 6.0
    h[g_m] = (b[g_m] - r[g_m]) / delta[g_m] + 2.0
    h[b_m] = (r[b_m] - g[b_m]) / delta[b_m] + 4.0
    h = (h / 6.0) % 1.0
    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    v = cmax
    return h, s, v


def hsv_to_rgb_np(h, s, v):
    h6 = (h * 6.0) % 6.0
    i = np.floor(h6).astype(np.int32)
    f = h6 - i
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    i_mod = i % 6
    r = np.choose(i_mod, [v, q, p, p, t, v])
    g = np.choose(i_mod, [t, v, v, q, p, p])
    b = np.choose(i_mod, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1)


def build_robot_textures():
    S = 2048
    img0, img1, img2 = extract_glb_images(ROBOT_GLB)
    img0 = img0.resize((S, S), Image.Resampling.LANCZOS)
    img1 = img1.resize((S, S), Image.Resampling.LANCZOS)
    img2 = img2.resize((S, S), Image.Resampling.BILINEAR)

    rgb = np.asarray(img0, dtype=np.float32)[..., :3] / 255.0
    orm = np.asarray(img1, dtype=np.float32)[..., :3] / 255.0
    nm = np.asarray(img2, dtype=np.float32)[..., :3] / 255.0

    # Load 3D-verified UV masks for Solus face skin, eyes, and subdivided HighPoly chest domes
    skin_mask_p = OUT_TEX_DIR / "cha_solus_face_skin_mask.png"
    eye_mask_p = OUT_TEX_DIR / "cha_solus_eye_uv_mask.png"
    chest_mask_p = OUT_TEX_DIR / "cha_solus_chest_dome_mask.png"
    if skin_mask_p.is_file() and eye_mask_p.is_file():
        skin_pil = Image.open(skin_mask_p).convert("L").resize((S, S), Image.Resampling.NEAREST)
        eye_pil_mask = Image.open(eye_mask_p).convert("L").resize((S, S), Image.Resampling.NEAREST)
        in_eye_uv = np.asarray(eye_pil_mask, dtype=np.float32) > 128.0
        skin_dil = np.asarray(skin_pil.filter(ImageFilter.MaxFilter(5)), dtype=np.float32) > 128.0
        in_skin_uv = skin_dil & (~in_eye_uv)
    else:
        in_eye_uv = np.zeros((S, S), dtype=bool)
        in_skin_uv = np.zeros((S, S), dtype=bool)

    if chest_mask_p.is_file():
        chest_pil = Image.open(chest_mask_p).convert("L").resize((S, S), Image.Resampling.NEAREST)
        in_chest_uv = np.asarray(chest_pil.filter(ImageFilter.MaxFilter(3)), dtype=np.float32) > 128.0
    else:
        in_chest_uv = np.zeros((S, S), dtype=bool)

    _, s0, v = rgb_to_hsv_np(rgb)
    # 1. Exact Eye Core Mask: strictly inside 3D eye UV polygons AND strictly cyan/white (G >= R - 0.015),
    # NEVER matching lavender/purple skin, tear-duct rim, or within 1px of face skin UV islands!
    r_ch, g_ch, b_ch = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    skin_dilated = (
        np.asarray(skin_pil.filter(ImageFilter.MaxFilter(3)), dtype=np.float32) > 128.0
        if (skin_mask_p.is_file() and eye_mask_p.is_file())
        else np.zeros((S, S), dtype=bool)
    )
    eye_core_bin = (
        in_eye_uv
        & (~skin_dilated)
        & (v > 0.44)
        & (g_ch >= r_ch - 0.015)
        & ((b_ch > r_ch + 0.04) | (v > 0.76))
    )
    w_eye_core = eye_core_bin.astype(np.float32)

    # 2. Material masks on calibrated base
    line_keep = smoothstep(0.05, 0.14, v)
    lifted = np.power(np.clip(rgb, 1e-4, 1.0), 0.86)
    rgb_cal = rgb * (1.0 - line_keep[..., None]) + lifted * line_keep[..., None]

    # Separate Face Skin cleanly from Armor (protecting lips, brows, and dark outlines)
    w_face_skin = in_skin_uv.astype(np.float32) * smoothstep(0.10, 0.22, v)
    w_face_skin = w_face_skin * (1.0 - w_eye_core)

    h2, s2, v2 = rgb_to_hsv_np(rgb_cal)
    w_purple = smoothstep(0.65, 0.72, h2) * (1.0 - smoothstep(0.87, 0.93, h2)) * smoothstep(0.14, 0.28, s2) * (1.0 - w_face_skin)
    w_gold = smoothstep(0.05, 0.10, h2) * (1.0 - smoothstep(0.17, 0.23, h2)) * smoothstep(0.30, 0.46, s2) * smoothstep(0.26, 0.45, v2) * (1.0 - w_face_skin)
    w_silver = (1.0 - smoothstep(0.12, 0.25, s2)) * smoothstep(0.34, 0.54, v2) * (1.0 - w_face_skin) * (1.0 - w_eye_core)
    w_dark_mech = (1.0 - smoothstep(0.14, 0.26, s2)) * (1.0 - smoothstep(0.32, 0.46, v2)) * smoothstep(0.07, 0.16, v2) * (1.0 - w_face_skin)

    # 3. Clean Hunyuan blotchy smudges/dirt on silver, purple armor & face skin (preserving crisp panel seams!)
    rgb_u8 = np.clip(rgb_cal * 255.0, 0, 255).astype(np.uint8)
    rgb_blur = np.asarray(Image.fromarray(rgb_u8, "RGB").filter(ImageFilter.BoxBlur(5)), dtype=np.float32) / 255.0
    luma = 0.299 * rgb_cal[..., 0] + 0.587 * rgb_cal[..., 1] + 0.114 * rgb_cal[..., 2]
    luma_b = 0.299 * rgb_blur[..., 0] + 0.587 * rgb_blur[..., 1] + 0.114 * rgb_blur[..., 2]
    edge_preserve = 1.0 - smoothstep(0.025, 0.085, np.abs(luma - luma_b))

    # Clean face skin subtly & neutralize any cool cyan glare under inner eye corners
    clean_skin_mask = (w_face_skin * edge_preserve * 0.55)[..., None]
    rgb_cal = rgb_cal * (1.0 - clean_skin_mask) + rgb_blur * clean_skin_mask

    # Smooth blotchy grey grain on white/silver panels & purple armor while lifting dull grey -> bright pearl silver
    clean_armor_mask = (np.clip(w_silver * 0.80 + w_purple * 0.45, 0.0, 1.0) * edge_preserve)[..., None]
    rgb_cal = rgb_cal * (1.0 - clean_armor_mask) + rgb_blur * clean_armor_mask
    # Smooth out baked low-poly Michelin chest grooves on the subdivided HighPoly breast domes (keep gold filigree crisp!)
    w_chest_smooth = (in_chest_uv.astype(np.float32) * (1.0 - w_gold) * smoothstep(0.08, 0.22, v2))
    rgb_chest_blur = np.asarray(Image.fromarray(rgb_u8, "RGB").filter(ImageFilter.BoxBlur(9)), dtype=np.float32) / 255.0
    rgb_cal = rgb_cal * (1.0 - w_chest_smooth[..., None] * 0.85) + rgb_chest_blur * (w_chest_smooth[..., None] * 0.85)
    rgb_cal = rgb_cal + w_silver[..., None] * np.array([0.075, 0.075, 0.075], dtype=np.float32)

    # 4. Boost colored armor vibrance (1.14x saturation on purple/gold) & clean crevice AO
    h3, s3, v3 = rgb_to_hsv_np(np.clip(rgb_cal, 0.0, 1.0))
    sat_boost = 1.0 + 0.14 * np.clip(w_purple + w_gold, 0.0, 1.0)
    s3 = np.clip(s3 * sat_boost, 0.0, 0.94)
    v3 = np.clip(v3 * (1.0 + 0.10 * w_purple + 0.06 * w_gold + 0.04 * w_face_skin), 0.0, 0.98)
    rgb_cal = hsv_to_rgb_np(h3, s3, v3)

    # Repaint glowing eye interior to clean uniform luminous icy-cyan
    rgb_eye_clean = np.array([0.56, 0.94, 1.00], dtype=np.float32)
    rgb_cal = rgb_cal * (1.0 - w_eye_core[..., None]) + rgb_eye_clean * w_eye_core[..., None]

    # Clean local-contrast crevice AO (Multiply 0.26 into Diffuse; skip face skin & smoothed chest domes so zero dark cracks!)
    luma_final = 0.299 * rgb_cal[..., 0] + 0.587 * rgb_cal[..., 1] + 0.114 * rgb_cal[..., 2]
    luma_u8 = np.clip(luma_final * 255.0, 0, 255).astype(np.uint8)
    luma_local = np.asarray(Image.fromarray(luma_u8, "L").filter(ImageFilter.BoxBlur(7)), dtype=np.float32) / 255.0
    crevice_ao = np.clip((luma_final - luma_local) * 2.5 + 0.95, 0.72, 1.0)
    ao_skip = np.clip(w_eye_core + w_face_skin + w_chest_smooth, 0.0, 1.0)
    crevice_ao = crevice_ao * (1.0 - ao_skip) + 1.0 * ao_skip
    ao_factor = (1.0 - 0.26) + 0.26 * crevice_ao
    rgb_cal = np.clip(rgb_cal * ao_factor[..., None], 0.0, 1.0)

    # 5. KabamNM.B = True Cybertronian Metallic (0.88~0.94 on armor, 0.00 on face skin & eyes!)
    hy_metal = np.clip(orm[..., 2], 0.0, 1.0)
    hy_rough = np.clip(orm[..., 1], 0.0, 1.0)

    metal = np.full((S, S), 0.78, dtype=np.float32)
    metal = metal * (1.0 - w_purple) + (0.88 + 0.03 * hy_metal) * w_purple
    metal = metal * (1.0 - w_gold) + 0.94 * w_gold
    metal = metal * (1.0 - w_silver) + (0.89 + 0.04 * hy_metal) * w_silver
    metal = metal * (1.0 - w_dark_mech) + 0.72 * w_dark_mech
    eye_liner_zone = np.asarray(eye_pil_mask.filter(ImageFilter.MaxFilter(3)), dtype=np.float32) > 128.0 if (skin_mask_p.is_file() and eye_mask_p.is_file()) else in_eye_uv
    metal = metal * (1.0 - np.maximum(w_face_skin, eye_liner_zone.astype(np.float32)))
    metal = np.clip(metal, 0.0, 0.96)

    # 6. RAOE.R = Glossy Armor Roughness (0.23~0.30 matching Chromia/Windblade; 0.86 matte face skin)
    rough = np.clip(0.27 + 0.06 * (hy_rough - 0.5), 0.23, 0.34)
    rough = rough * (1.0 - w_purple) + np.clip(0.26 + 0.06 * (hy_rough - 0.5), 0.23, 0.31) * w_purple
    rough = rough * (1.0 - w_silver) + np.clip(0.25 + 0.05 * (hy_rough - 0.5), 0.22, 0.30) * w_silver
    rough = rough * (1.0 - w_gold) + 0.22 * w_gold
    rough = rough * (1.0 - w_dark_mech) + 0.42 * w_dark_mech
    rough = rough * (1.0 - w_face_skin) + 0.86 * w_face_skin
    rough = np.where(eye_liner_zone & (w_eye_core < 0.25), 0.82, rough)
    rough = rough * (1.0 - w_eye_core) + 0.14 * w_eye_core

    # 7. RAOE.B = Pure zero-spill eye emissive (force zero outside eroded eye core)!
    emis_luma = np.clip(w_eye_core * 235.0, 0, 240).astype(np.uint8)

    diff_rgba = np.zeros((S, S, 4), dtype=np.uint8)
    diff_rgba[..., :3] = np.clip(rgb_cal * 255.0, 0, 255).astype(np.uint8)
    diff_rgba[..., 3] = 255
    Image.fromarray(diff_rgba, "RGBA").save(OUT_TEX_DIR / "cha_solus_rob_Diffuse.png")

    # Neutralize harsh baked tangent normal creases on face skin AND subdivided chest domes!
    nm_skin_flatten = np.clip(w_face_skin * 0.94 + w_chest_smooth * 0.92, 0.0, 0.94)
    nm_clean = nm.copy()
    nm_clean[..., 0] = nm[..., 0] * (1.0 - nm_skin_flatten) + 0.5 * nm_skin_flatten
    nm_clean[..., 1] = nm[..., 1] * (1.0 - nm_skin_flatten) + 0.5 * nm_skin_flatten

    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    kabam_nm[..., 0] = np.clip(nm_clean[..., 0] * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 1] = np.clip(nm_clean[..., 1] * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 2] = np.clip(metal * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 3] = 255
    Image.fromarray(kabam_nm, "RGBA").save(OUT_TEX_DIR / "cha_solus_rob_KabamNM.png")

    nm_unity = np.zeros((S, S, 4), dtype=np.uint8)
    nm_unity[..., :3] = np.clip(nm_clean * 255.0, 0, 255).astype(np.uint8)
    nm_unity[..., 3] = 255
    Image.fromarray(nm_unity, "RGBA").save(OUT_TEX_DIR / "cha_solus_rob_Normal_unity.png")

    raoe = np.zeros((S, S, 3), dtype=np.uint8)
    raoe[..., 0] = np.clip(rough * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 1] = np.clip(crevice_ao * 255.0, 180, 255).astype(np.uint8)
    raoe[..., 2] = emis_luma
    Image.fromarray(raoe, "RGB").save(OUT_TEX_DIR / "cha_solus_rob_RAOE.png")

    Image.fromarray(kabam_nm[..., 2], "L").save(OUT_TEX_DIR / "cha_solus_rob_Metallic.png")
    Image.fromarray(raoe[..., 0], "L").save(OUT_TEX_DIR / "cha_solus_rob_Roughness.png")

    emi_rgb = np.zeros((S, S, 3), dtype=np.uint8)
    emi_rgb[..., 0] = np.clip(w_eye_core * 120.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 1] = np.clip(w_eye_core * 225.0, 0, 255).astype(np.uint8)
    emi_rgb[..., 2] = np.clip(w_eye_core * 255.0, 0, 255).astype(np.uint8)
    Image.fromarray(emi_rgb, "RGB").save(OUT_TEX_DIR / "cha_solus_rob_Emissive.png")

    print(
        f"[✓] Robot PBR 2048x2048 saved -> {OUT_TEX_DIR}\n"
        f"    purple={100*w_purple.mean():.1f}%, gold={100*w_gold.mean():.1f}%, "
        f"silver={100*w_silver.mean():.1f}%, face_skin={100*w_face_skin.mean():.2f}%, "
        f"metal_mean={kabam_nm[...,2].mean():.1f}, rough_mean={raoe[...,0].mean():.1f}, "
        f"ao_mean={raoe[...,1].mean():.1f}, eye_px={int((emis_luma>20).sum())}"
    )


def build_forge_weapon_textures():
    """Convert official Kabam rlc5 Forge of Solus Prime textures into Unity + Kabam PBR maps."""
    diff_src = Image.open(FORGE_TEX_DIR / "rlc_solus_forge_2_01_a_7997522771652678771.png").convert("RGBA")
    knm_src = Image.open(FORGE_TEX_DIR / "rlc_solus_forge_2_01_n_84959580591541277.png").convert("RGBA")
    raoe_src = Image.open(FORGE_TEX_DIR / "9BBF849018F2C7BAE6C2C5154F0DA451CF1B9834_7650715917249827960.png").convert("RGBA")

    # Save exact 512x512 Kabam maps for runtime bundle
    diff_arr = np.asarray(diff_src, dtype=np.uint8).copy()
    diff_arr[..., 3] = 255
    Image.fromarray(diff_arr, "RGBA").save(OUT_TEX_DIR / "cha_solus_wpn_Diffuse.png")

    knm_arr = np.asarray(knm_src, dtype=np.uint8).copy()
    knm_arr[..., 3] = 255
    Image.fromarray(knm_arr, "RGBA").save(OUT_TEX_DIR / "cha_solus_wpn_KabamNM.png")

    # Reconstruct OpenGL unit-Z normal map for Unity Standard inspection
    nx = (knm_arr[..., 0].astype(np.float32) / 255.0) * 2.0 - 1.0
    ny = (knm_arr[..., 1].astype(np.float32) / 255.0) * 2.0 - 1.0
    nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
    nm_u = np.zeros_like(knm_arr)
    nm_u[..., 0] = knm_arr[..., 0]
    nm_u[..., 1] = knm_arr[..., 1]
    nm_u[..., 2] = np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    nm_u[..., 3] = 255
    Image.fromarray(nm_u, "RGBA").save(OUT_TEX_DIR / "cha_solus_wpn_Normal_unity.png")

    raoe_up = raoe_src.resize(diff_src.size, Image.Resampling.BILINEAR)
    raoe_arr = np.asarray(raoe_up, dtype=np.uint8)
    Image.fromarray(raoe_arr[..., :3], "RGB").save(OUT_TEX_DIR / "cha_solus_wpn_RAOE.png")
    Image.fromarray(knm_arr[..., 2], "L").save(OUT_TEX_DIR / "cha_solus_wpn_Metallic.png")
    Image.fromarray(raoe_arr[..., 0], "L").save(OUT_TEX_DIR / "cha_solus_wpn_Roughness.png")

    # Emissive RGB for Blender/Unity Standard preview (Diffuse * EmissiveMask)
    em_mask = (raoe_arr[..., 2].astype(np.float32) / 255.0)[..., None]
    emi_rgb = np.clip(diff_arr[..., :3].astype(np.float32) * em_mask, 0, 255).astype(np.uint8)
    Image.fromarray(emi_rgb, "RGB").save(OUT_TEX_DIR / "cha_solus_wpn_Emissive.png")
    print(f"[✓] Forge Weapon PBR saved -> {OUT_TEX_DIR} ({diff_src.size}, emit_pix={100*(raoe_arr[...,2]>20).mean():.1f}%)")


if __name__ == "__main__":
    build_robot_textures()
    build_forge_weapon_textures()

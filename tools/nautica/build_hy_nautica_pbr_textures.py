import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

REPO_ROOT = Path(r"E:\Agent\TFTF-blender")
TEX_DIR = REPO_ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "Textures"
TEX_DIR.mkdir(parents=True, exist_ok=True)


def smoothstep_np(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def rgb_to_hsv_np(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    h = np.zeros_like(cmax)
    mask = delta > 1e-6
    mr = mask & (cmax == r)
    mg = mask & (cmax == g) & (~mr)
    mb = mask & (~mr) & (~mg)
    h[mr] = ((g[mr] - b[mr]) / delta[mr]) % 6.0
    h[mg] = ((b[mg] - r[mg]) / delta[mg]) + 2.0
    h[mb] = ((r[mb] - g[mb]) / delta[mb]) + 4.0
    h = (h / 6.0) % 1.0
    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    return h, s, cmax


def hsv_to_rgb_np(h, s, v):
    i = np.floor(h * 6.0).astype(np.int32) % 6
    f = (h * 6.0) - np.floor(h * 6.0)
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    rgb = np.zeros(h.shape + (3,), dtype=np.float32)
    m0 = (i == 0); m1 = (i == 1); m2 = (i == 2); m3 = (i == 3); m4 = (i == 4); m5 = (i == 5)
    rgb[m0] = np.stack([v[m0], t[m0], p[m0]], axis=-1)
    rgb[m1] = np.stack([q[m1], v[m1], p[m1]], axis=-1)
    rgb[m2] = np.stack([p[m2], v[m2], t[m2]], axis=-1)
    rgb[m3] = np.stack([p[m3], q[m3], v[m3]], axis=-1)
    rgb[m4] = np.stack([t[m4], p[m4], v[m4]], axis=-1)
    rgb[m5] = np.stack([v[m5], p[m5], q[m5]], axis=-1)
    return rgb


def main():
    S = 2048
    diff_im = Image.open(TEX_DIR / "hy_nautica_Diffuse.png").convert("RGB").resize((S, S), Image.LANCZOS)
    norm_im = Image.open(TEX_DIR / "hy_nautica_Normal.png").convert("RGB").resize((S, S), Image.LANCZOS)
    met_im = Image.open(TEX_DIR / "hy_nautica_Metallic.png").convert("L").resize((S, S), Image.LANCZOS)
    rgh_im = Image.open(TEX_DIR / "hy_nautica_Roughness.png").convert("L").resize((S, S), Image.LANCZOS)

    rgb = np.array(diff_im, dtype=np.float32) / 255.0
    norm = np.array(norm_im, dtype=np.float32) / 255.0
    rgh_raw = np.array(rgh_im, dtype=np.float32) / 255.0

    h, s, v = rgb_to_hsv_np(rgb)

    # 1. Identify eyes cleanly (cyan eye core + inner white/pupil enclosed inside dark eyeliner, ZERO human sclera/pupil look!)
    cyan_seed = smoothstep_np(0.45, 0.50, h) * (1.0 - smoothstep_np(0.60, 0.66, h)) * smoothstep_np(0.14, 0.34, s) * smoothstep_np(0.54, 0.72, v)
    eye_seed_u8 = (cyan_seed > 0.12).astype(np.uint8) * 255
    eye_dil_u8 = np.array(Image.fromarray(eye_seed_u8, mode="L").filter(ImageFilter.MaxFilter(5)), dtype=np.float32) / 255.0
    # Restrict expansion strictly to bright eye interior (stop at dark eyeliner border where v < 0.48!)
    w_eyes_raw = eye_dil_u8 * smoothstep_np(0.45, 0.62, v)
    w_eyes = np.array(Image.fromarray((np.clip(w_eyes_raw, 0.0, 1.0) * 255.0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    w_eyes = np.clip(np.maximum(w_eyes, cyan_seed), 0.0, 1.0)

    # 2. Identify porcelain face skin, gold/yellow trim, silver/white armor, purple armor, and dark inner frame
    w_pink = np.maximum(smoothstep_np(0.80, 0.88, h), 1.0 - smoothstep_np(0.06, 0.12, h))
    w_face = (1.0 - w_eyes) * smoothstep_np(0.46, 0.60, v) * (1.0 - smoothstep_np(0.28, 0.42, s)) * w_pink
    w_gold = (1.0 - w_eyes) * (1.0 - w_face) * smoothstep_np(0.04, 0.07, h) * (1.0 - smoothstep_np(0.14, 0.18, h)) * smoothstep_np(0.45, 0.65, s) * smoothstep_np(0.40, 0.58, v)
    w_silver = (1.0 - w_eyes) * (1.0 - w_face) * (1.0 - smoothstep_np(0.12, 0.24, s)) * smoothstep_np(0.36, 0.50, v)
    w_bright_armor = (1.0 - w_eyes) * (1.0 - w_face) * smoothstep_np(0.20, 0.34, v)
    w_dark_frame = (1.0 - w_eyes) * (1.0 - w_face) * (1.0 - w_bright_armor)

    # 3. Clean mottled dirt smudges on satin silver/white panels (preserving dark panel seams!)
    silver_only = rgb * (w_silver > 0.35)[..., None]
    silver_blur = np.array(Image.fromarray(np.clip(silver_only * 255.0, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4.0)), dtype=np.float32) / 255.0
    silver_w_blur = np.array(Image.fromarray(((w_silver > 0.35).astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(4.0)), dtype=np.float32) / 255.0
    silver_smooth = np.where(silver_w_blur[..., None] > 0.15, silver_blur / np.maximum(silver_w_blur[..., None], 0.15), rgb)
    clean_silver_mask = w_silver * smoothstep_np(0.36, 0.48, v)  # keep dark seam lines untouched!
    rgb = rgb * (1.0 - clean_silver_mask[..., None] * 0.55) + silver_smooth * (clean_silver_mask[..., None] * 0.55)
    # Brighten clean satin silver slightly so thighs don't look grey/muddy
    rgb = np.clip(rgb + clean_silver_mask[..., None] * 0.055, 0.0, 1.0)

    # 4. Saturation boost 1.12x on painted armor (skip face skin & silver)
    h2, s2, v2 = rgb_to_hsv_np(rgb)
    w_colored_armor = w_bright_armor * (1.0 - w_silver)
    s2 = np.clip(s2 * (1.0 + 0.12 * w_colored_armor), 0.0, 1.0)
    rgb = hsv_to_rgb_np(h2, s2, v2)

    # 5. Clean image-space Crevice AO (zero Monte Carlo grain/triangles!) + Multiply 0.30 into Base Color
    luma = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    luma_blur = np.array(Image.fromarray(np.clip(luma * 255.0, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(6.0)), dtype=np.float32) / 255.0
    crevice = np.clip((luma_blur - luma) * 2.4, 0.0, 0.28)
    ao_clean = np.clip(1.0 - crevice, 0.72, 1.0)
    ao_clean = ao_clean * (1.0 - np.maximum(w_face, w_eyes)) + 1.0 * np.maximum(w_face, w_eyes)
    rgb_clean = np.clip(rgb * (1.0 - 0.30 * (1.0 - ao_clean[..., None])), 0.0, 1.0)

    # 6. Repaint eyeballs smoothly to uniform glowing robotic icy-cyan (#5AD8FF edge -> #9CF6FF core, Figure 3 spec!)
    eye_uniform = np.array([0.52, 0.94, 1.0], dtype=np.float32)
    rgb_clean = np.clip(rgb_clean * (1.0 - w_eyes[..., None]) + eye_uniform[None, None, :] * w_eyes[..., None], 0.0, 1.0)

    # 7. High-luster Cybertronian Metallic (0.88~0.94 armor / 0.0 face) & Glossy Roughness (0.24~0.32 armor / 0.78 face)
    met_out = (
        w_bright_armor * 0.89
        + w_gold * 0.05
        + w_dark_frame * 0.72
    )
    met_out = np.clip(met_out, 0.0, 0.94)
    met_out = met_out * (1.0 - w_face) * (1.0 - w_eyes)

    # Preserve subtle texture micro-variation (±0.03) centered around Chromia's glossy 0.26~0.31 armor roughness!
    rgh_var = (rgh_raw - 0.66) * 0.10
    rgh_out = (
        w_bright_armor * (0.28 - w_gold * 0.04 + w_silver * 0.03 + rgh_var)
        + w_dark_frame * 0.42
        + w_face * 0.78
        + w_eyes * 0.14
    )
    rgh_out = np.clip(rgh_out, 0.14, 0.84)

    # 8. Emissive: uniform strong cyan optics glow (RAOE.B = 245 on eyes!)
    emis_luma = np.clip(w_eyes * 245.0, 0.0, 255.0).astype(np.uint8)
    emis_rgb = np.zeros((S, S, 3), dtype=np.uint8)
    emis_rgb[..., 0] = np.clip(w_eyes * 110.0, 0, 255).astype(np.uint8)
    emis_rgb[..., 1] = np.clip(w_eyes * 235.0, 0, 255).astype(np.uint8)
    emis_rgb[..., 2] = np.clip(w_eyes * 255.0, 0, 255).astype(np.uint8)

    # Save main character maps
    Image.fromarray(np.clip(rgb_clean * 255.0, 0, 255).astype(np.uint8), mode="RGB").save(TEX_DIR / "cha_nautica_chromia_Diffuse.png")
    Image.fromarray(np.clip(met_out * 255.0, 0, 255).astype(np.uint8), mode="L").save(TEX_DIR / "cha_nautica_chromia_Metallic.png")
    Image.fromarray(np.clip(rgh_out * 255.0, 0, 255).astype(np.uint8), mode="L").save(TEX_DIR / "cha_nautica_chromia_Roughness.png")
    Image.fromarray(emis_rgb, mode="RGB").save(TEX_DIR / "cha_nautica_chromia_Emissive.png")

    # Kabam Normal Map: R=Nx, G=Ny, B=Metallic, A=255
    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    kabam_nm[..., 0] = np.clip(norm[..., 0] * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 1] = np.clip(norm[..., 1] * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 2] = np.clip(met_out * 255.0, 0, 255).astype(np.uint8)
    kabam_nm[..., 3] = 255
    Image.fromarray(kabam_nm, mode="RGBA").save(TEX_DIR / "cha_nautica_chromia_KabamNM.png")

    # Kabam RAOE: R=Roughness, G=AO, B=Emissive_luma, A=255
    raoe = np.zeros((S, S, 4), dtype=np.uint8)
    raoe[..., 0] = np.clip(rgh_out * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 1] = np.clip(ao_clean * 255.0, 0, 255).astype(np.uint8)
    raoe[..., 2] = emis_luma
    raoe[..., 3] = 255
    Image.fromarray(raoe, mode="RGBA").save(TEX_DIR / "cha_nautica_chromia_RAOE.png")

    # Build Through-Glass Icy-Cyan Visor Texture (512x512)
    # Since TFTF's SkinnedMeshRenderer CharacterPBR shader is opaque-only, we composite Cycles' exact
    # face-behind-visor projection (cha_nautica_visor_FaceProj.png) under 46% translucent icy-cyan glass
    # + glowing cyan eyes in RAOE.B so her eyes & nose bridge shine right through the glossy curved glass!
    VS = 512
    yy, xx = np.mgrid[0:VS, 0:VS].astype(np.float32) / (VS - 1)
    edge_d = np.minimum(np.minimum(xx, 1.0 - xx), np.minimum(yy, 1.0 - yy))
    w_rim = 1.0 - smoothstep_np(0.012, 0.048, edge_d)

    glass_tint = np.array([92.0, 224.0, 255.0], dtype=np.float32) / 255.0
    face_proj_path = TEX_DIR / "cha_nautica_visor_FaceProj.png"
    if face_proj_path.is_file():
        fp = np.array(Image.open(face_proj_path).convert("RGB").resize((VS, VS), Image.LANCZOS), dtype=np.float32) / 255.0
        fh, fs, fv = rgb_to_hsv_np(fp)
        # Detect glowing cyan eyes inside the visor projection (pure RGB cyan-over-red check -> crisp eye glow!)
        fp_eyes = smoothstep_np(0.08, 0.22, fp[..., 2] - fp[..., 0]) * smoothstep_np(0.55, 0.72, fp[..., 2]) * smoothstep_np(0.50, 0.68, fp[..., 1])
        # Blend real sculpted face/nose/brow underneath 46% icy-cyan translucent glass + crisp cyan glass rim
        # Slightly brighten face underneath so it reads clearly even in dark showroom lighting
        fp_lit = np.clip(fp * 1.18 + 0.04, 0.0, 1.0)
        v_rgb = fp_lit * 0.54 + glass_tint[None, None, :] * 0.46
        # Boost glowing cyan eyes shining right through the glass!
        eye_col = np.array([0.45, 0.96, 1.0], dtype=np.float32)
        v_rgb = v_rgb * (1.0 - fp_eyes[..., None] * 0.72) + eye_col[None, None, :] * (fp_eyes[..., None] * 0.72)
        # Subtle bright glass rim highlight along bezel edge
        rim_col = np.array([0.62, 0.95, 1.0], dtype=np.float32)
        v_rgb = np.clip(v_rgb * (1.0 - w_rim[..., None] * 0.35) + rim_col[None, None, :] * (w_rim[..., None] * 0.35), 0.0, 1.0)
        vis_emis = np.clip(fp_eyes * 215.0 + w_rim * 38.0 + 14.0, 0.0, 255.0).astype(np.uint8)
        print("  [Visor] Composited through-glass face + glowing eyes from cha_nautica_visor_FaceProj.png!")
    else:
        v_rgb = np.broadcast_to(glass_tint, (VS, VS, 3)).copy()
        vis_emis = np.clip(w_rim * 45.0 + 18.0, 0.0, 255.0).astype(np.uint8)

    v_rgba = np.zeros((VS, VS, 4), dtype=np.uint8)
    v_rgba[..., :3] = np.clip(v_rgb * 255.0, 0, 255).astype(np.uint8)
    v_rgba[..., 3] = 255
    Image.fromarray(v_rgba, mode="RGBA").save(TEX_DIR / "cha_nautica_visor_Diffuse.png")

    v_nm = np.zeros((VS, VS, 4), dtype=np.uint8)
    v_nm[..., 0] = 128
    v_nm[..., 1] = 128
    v_nm[..., 2] = 28   # slight metallic glass sheen
    v_nm[..., 3] = 255
    Image.fromarray(v_nm, mode="RGBA").save(TEX_DIR / "cha_nautica_visor_NM.png")

    v_raoe = np.zeros((VS, VS, 3), dtype=np.uint8)
    v_raoe[..., 0] = 26        # smooth glossy glass roughness
    v_raoe[..., 1] = 255       # FULL AO = 1.0
    v_raoe[..., 2] = vis_emis  # glowing cyan eyes + subtle glass rim shining through!
    Image.fromarray(v_raoe, mode="RGB").save(TEX_DIR / "cha_nautica_visor_RAOE.png")
    print("[✓] Built Kabam 2K PBR maps + Translucent Visor maps!")


if __name__ == "__main__":
    main()

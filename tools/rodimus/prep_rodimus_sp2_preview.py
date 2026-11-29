import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import shutil, UnityPy
from pathlib import Path

ROOT = Path(r"E:\Agent\TFTF-blender")
TFTF_ROOT = Path(r"E:\Agent\TFTF")
OUT_DIR = ROOT / "toolchain" / "unity_build_project" / "Assets" / "RodimusSP2Preview"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 1. Extract Rodimus Prime main diffuse texture
rd_bundle = TFTF_ROOT / "extracted_apk/assets/assetpack/rodimusprime_gs_mp09_odr/rodimusprime_gs_mp09.assetbundle"
env_rd = UnityPy.load(str(rd_bundle))
for obj in env_rd.objects:
    if obj.type.name == "Texture2D":
        tex = obj.read()
        if "rodimus" in tex.m_Name.lower() and ("main_a" in tex.m_Name.lower() or "diffuse" in tex.m_Name.lower() or "_a" in tex.m_Name.lower()):
            out_p = OUT_DIR / f"{tex.m_Name}.png"
            tex.image.save(str(out_p))
            print(f"[✓] Extracted Rodimus tex: {out_p.name} ({tex.image.size})")

# 2. Extract Tantrum fireball texture & Shockwave ring textures from fx_textures / tools/fx_preview/textures
fx_preview_tex = ROOT / "tools" / "fx_preview" / "textures"
for fname in (
    "fx_t_explosion_fireball_ANIM.png",
    "fx_t_fireball_explosion_ANIM.png",
    "fx_t_Shockwave.png",
    "fx_t_flareRings.png",
    "fx_t_gradient_circle.png",
    "fx_t_noise_wave.png",
    "fx_t_soft_glow.png",
    "fx_t_glow_spark_orange.png",
):
    src = fx_preview_tex / fname
    if src.is_file():
        shutil.copy2(src, OUT_DIR / fname)
        print(f"[✓] Copied FX tex: {fname}")

# Also check external texture names in tantrum & character_fx by loading fx_textures if present
for fx_cand in (
    TFTF_ROOT / "extracted_apk/assets/assetpack/fx_textures_odr/fx_textures.assetbundle",
    TFTF_ROOT / "extracted_apk/assets/assetpack/fx/fx_textures.assetbundle",
    ROOT / "assets_redeco/fx_textures.assetbundle",
):
    if fx_cand.is_file():
        print(f"[*] Found fx_textures bundle: {fx_cand}")
        env_fx = UnityPy.load(str(fx_cand))
        for obj in env_fx.objects:
            if obj.path_id in (5552837585950512482, 4111907626491324471, 7193210686169886349, 1289080815591961113, -5355233879053566383):
                tex = obj.read()
                out_p = OUT_DIR / f"{tex.m_Name}.png"
                tex.image.save(str(out_p))
                print(f"  [PID {obj.path_id}] -> {out_p.name} ({tex.image.size})")

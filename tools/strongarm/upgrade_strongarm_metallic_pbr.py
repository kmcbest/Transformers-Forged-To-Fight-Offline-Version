import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import numpy as np
from PIL import Image, ImageFilter
import UnityPy
from UnityPy.enums import TextureFormat

sys.path.insert(0, r"E:\Agent\TFTF-blender\tools")
from compress_character_bundle import compress_bundle

BACKUP_BUNDLE = Path(r"E:\Agent\TFTF-blender\build\backup_uncompressed\strongarm_gs.assetbundle.bak")
OUT_BUNDLE = Path(r"E:\Agent\TFTF-blender\assets_redeco\strongarm_gs.assetbundle")
TEMP_UNCOMP = Path(r"E:\Agent\TFTF-blender\build\strongarm_metallic_tmp.assetbundle")

# Character & vehicle Kabam PBR material PIDs in Strongarm (Prowl donor)
CHAR_MAT_PIDS = (
    -7118460493794104175,  # Robot main
    7500203752916154549,   # Vehicle / secondary
    8471270994157717165,   # Robot lw / secondary
)


def classify_strongarm_regions(alb_rgb: np.ndarray):
    """Return smooth region weights for Strongarm's police-car palette."""
    a = alb_rgb.astype(np.float32)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = (mx - mn) / np.maximum(mx, 1.0)

    # 1. Police blue metallic paint (strong blue dominance)
    w_blue = np.clip((b - r - 18.0) / 30.0, 0.0, 1.0) * np.clip((sat - 0.18) / 0.18, 0.0, 1.0)
    # 2. Gold/yellow crest & accents
    w_gold = np.clip((r - b - 25.0) / 30.0, 0.0, 1.0) * np.clip((g - b - 15.0) / 25.0, 0.0, 1.0)
    # 3. Red lightbar / Autobot emblem
    w_red = np.clip((r - b - 35.0) / 35.0, 0.0, 1.0) * np.clip((r - g - 25.0) / 30.0, 0.0, 1.0) * (1.0 - w_gold)
    # 4. Glossy white ceramic police paint (bright + low saturation)
    w_white = np.clip((0.20 - sat) / 0.10, 0.0, 1.0) * np.clip((lum - 145.0) / 35.0, 0.0, 1.0)
    # 5. Silver/steel mechanical trim (mid-bright + low saturation)
    w_silver = np.clip((0.22 - sat) / 0.10, 0.0, 1.0) * np.clip((lum - 60.0) / 25.0, 0.0, 1.0) * (1.0 - w_white)
    # 6. Dark gunmetal inner frame / tires
    w_dark = np.clip(1.0 - w_blue - w_gold - w_red - w_white - w_silver, 0.0, 1.0)

    return w_blue, w_gold, w_red, w_white, w_silver, w_dark


def add_subtle_bevel_normal(nm_rgb: np.ndarray, alb_rgb: np.ndarray, strength: float = 0.16) -> np.ndarray:
    """Enhance flat cartoon normal map with subtle panel-seam bevel normals from Albedo luminance."""
    h, w, _ = nm_rgb.shape
    lum = np.array(Image.fromarray(alb_rgb).convert("L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32)
    # Mild blur so pixel noise doesn't turn into noisy normal bumps
    lum_s = np.array(Image.fromarray(lum.astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32)

    gx = np.zeros_like(lum_s)
    gy = np.zeros_like(lum_s)
    gx[:, 1:-1] = (lum_s[:, 2:] - lum_s[:, :-2]) * 0.5
    gy[1:-1, :] = (lum_s[2:, :] - lum_s[:-2, :]) * 0.5

    out = nm_rgb.astype(np.float32).copy()
    out[:, :, 0] = np.clip(out[:, :, 0] - gx * strength, 30.0, 225.0)
    out[:, :, 1] = np.clip(out[:, :, 1] + gy * strength, 30.0, 225.0)
    return np.round(out).astype(np.uint8)


def enhance_albedo_vibrancy(alb_rgb: np.ndarray) -> np.ndarray:
    """Lift overly-dark navy blue into rich metallic cobalt & clean up white armor slightly."""
    w_blue, w_gold, w_red, w_white, w_silver, w_dark = classify_strongarm_regions(alb_rgb)
    a = alb_rgb.astype(np.float32)

    # Richer metallic cobalt blue (lift dark shadows slightly & boost blue vibrancy)
    blue_lifted = np.stack([
        np.clip(a[:, :, 0] * 0.96 + 6.0, 0, 255),
        np.clip(a[:, :, 1] * 1.08 + 10.0, 0, 255),
        np.clip(a[:, :, 2] * 1.18 + 16.0, 0, 255),
    ], axis=-1)

    # Slightly cleaner silver metal trim
    silver_lifted = np.clip(a * 1.12 + 8.0, 0, 255)

    out = (
        a * (1.0 - w_blue[:, :, None] - w_silver[:, :, None])
        + blue_lifted * w_blue[:, :, None]
        + silver_lifted * w_silver[:, :, None]
    )
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def build_metallic_nm_and_raoe(alb_rgb: np.ndarray, nm_rgb: np.ndarray, raoe_rgb: np.ndarray):
    """Build automotive clearcoat + metallic NM (with NM.B=Metallic) and glossy RAOE."""
    # Align albedo to NM size
    nh, nw, _ = nm_rgb.shape
    alb_nm = np.array(Image.fromarray(alb_rgb).resize((nw, nh), Image.Resampling.BILINEAR))
    w_blue, w_gold, w_red, w_white, w_silver, w_dark = classify_strongarm_regions(alb_nm)

    nm_enh = add_subtle_bevel_normal(nm_rgb, alb_rgb, strength=0.14)

    # Kabam NM.B = per-pixel Metallic:
    # - Police blue paint: 145 (sleek metallic automotive blue!)
    # - Gold crest: 195 (bright metallic gold)
    # - Red lightbar/emblem: 120 (glossy metallic crimson)
    # - White police armor: 38 (keep bright ceramic white — high metallic turns white grey!)
    # - Silver mechanical trim: 180 (gleaming brushed steel)
    # - Dark gunmetal joints/tires: 115 (metallic gunmetal)
    metal_b = (
        w_blue * 145.0
        + w_gold * 195.0
        + w_red * 120.0
        + w_white * 38.0
        + w_silver * 180.0
        + w_dark * 115.0
    )
    nm_enh[:, :, 2] = np.clip(np.round(metal_b), 0, 255).astype(np.uint8)

    # Align albedo to RAOE size
    rh, rw, _ = raoe_rgb.shape
    alb_r = np.array(Image.fromarray(alb_rgb).resize((rw, rh), Image.Resampling.BILINEAR))
    wb, wg, wr, ww, ws, wd = classify_strongarm_regions(alb_r)

    raoe_out = raoe_rgb.copy()
    # Kabam RAOE.R = Roughness (official Prowl median = 32..55! Old Strongarm was 160 = matte vinyl!)
    rough_r = (
        wb * 50.0     # glossy metallic blue car paint
        + wg * 44.0   # polished gold crest
        + wr * 48.0   # glossy red emblem/lightbar
        + ww * 46.0   # glossy white police car clearcoat
        + ws * 62.0   # sleek brushed silver metal
        + wd * 95.0   # satin gunmetal inner frame / tires
    )
    # Preserve slight micro-variation from original RAOE.R so it doesn't look sterile
    orig_r = raoe_rgb[:, :, 0].astype(np.float32)
    delta_r = (orig_r - orig_r.mean()) * 0.22
    raoe_out[:, :, 0] = np.clip(np.round(rough_r + delta_r), 28, 165).astype(np.uint8)

    # Keep AO crisp (slightly deepen crevice contrast while keeping bright panels airy)
    orig_ao = raoe_rgb[:, :, 1].astype(np.float32)
    raoe_out[:, :, 1] = np.clip(np.round(150.0 + ((orig_ao / 255.0) ** 1.15) * 105.0), 120, 255).astype(np.uint8)
    # Keep B (Emissive) 100% untouched!

    print(
        f"    [PBR] NM.B metallic mean={nm_enh[:,:,2].mean():.1f} (was {nm_rgb[:,:,2].mean():.1f}) | "
        f"RAOE.R rough mean={raoe_out[:,:,0].mean():.1f} (was {raoe_rgb[:,:,0].mean():.1f})"
    )
    return nm_enh, raoe_out


def main():
    assert BACKUP_BUNDLE.is_file(), f"Missing backup: {BACKUP_BUNDLE}"
    print(f"[*] Loading uncompressed backup: {BACKUP_BUNDLE.name}")
    env = UnityPy.load(str(BACKUP_BUNDLE))

    tex_objs = {}
    for obj in env.objects:
        if obj.type.name == "Texture2D":
            t = obj.read()
            tex_objs[t.m_Name] = obj

    # 1. Enhance Robot Main (cha_prowl_gs_deluxe2016_main_a + main_NM + main_tform_misc_RAOE)
    alb_main_obj = tex_objs["cha_prowl_gs_deluxe2016_main_a"]
    nm_main_obj = tex_objs["main_NM"]
    raoe_main_obj = tex_objs["main_tform_misc_RAOE"]

    alb_main = np.array(alb_main_obj.read().image.convert("RGB"))
    nm_main = np.array(nm_main_obj.read().image.convert("RGB"))
    raoe_main = np.array(raoe_main_obj.read().image.convert("RGB"))

    print("[*] Enhancing Strongarm Robot PBR (Cobalt Metallic Blue + Glossy Police White + Clearcoat)...")
    alb_main_enh = enhance_albedo_vibrancy(alb_main)
    nm_main_enh, raoe_main_enh = build_metallic_nm_and_raoe(alb_main_enh, nm_main, raoe_main)

    # 2. Enhance Vehicle (tform_misc_A + tform_misc_NM)
    alb_veh_obj = tex_objs["tform_misc_A"]
    nm_veh_obj = tex_objs["tform_misc_NM"]
    alb_veh = np.array(alb_veh_obj.read().image.convert("RGB"))
    nm_veh = np.array(nm_veh_obj.read().image.convert("RGB"))

    print("[*] Enhancing Strongarm Vehicle PBR...")
    alb_veh_enh = enhance_albedo_vibrancy(alb_veh)
    nm_veh_enh, _ = build_metallic_nm_and_raoe(alb_veh_enh, nm_veh, raoe_main)

    # Write enhanced textures back as RGB24 (then compress_character_bundle handles ETC1/RGB24 + .resS cleanly)
    for obj, arr, label in [
        (alb_main_obj, alb_main_enh, "cha_prowl_gs_deluxe2016_main_a"),
        (nm_main_obj, nm_main_enh, "main_NM"),
        (raoe_main_obj, raoe_main_enh, "main_tform_misc_RAOE"),
        (alb_veh_obj, alb_veh_enh, "tform_misc_A"),
        (nm_veh_obj, nm_veh_enh, "tform_misc_NM"),
    ]:
        t = obj.read()
        t.m_StreamData.offset = 0
        t.m_StreamData.size = 0
        t.m_StreamData.path = ""
        t.set_image(Image.fromarray(arr, "RGB"), target_format=TextureFormat.RGB24, mipmap_count=1)
        t.save()
        print(f"  [Write] {label} {arr.shape[1]}x{arr.shape[0]}")

    # 3. Restore official Prowl automotive clearcoat & roughness range on Strongarm materials
    obj_map = {o.path_id: o for o in env.objects}
    for pid in CHAR_MAT_PIDS:
        if pid not in obj_map:
            continue
        tt = obj_map[pid].read_typetree()
        floats = tt["m_SavedProperties"]["m_Floats"]
        overrides = {
            "_roughness_range": 1.0,
            "_clearcoat_reflectance_range": 0.10,
            "_metallic_range": 0.25,
        }
        tt["m_SavedProperties"]["m_Floats"] = [
            (k, overrides[k] if k in overrides else v) for k, v in floats
        ]
        obj_map[pid].save_typetree(tt)
        print(f"  [Mat] {pid} updated: roughness_range=1.0, clearcoat=0.10, metallic_range=0.25")

    TEMP_UNCOMP.write_bytes(env.file.save(packer="lz4"))

    # 4. Run standard lossless-RAOE/NM + ETC_RGB4 Albedo + .resS compaction
    compress_bundle(TEMP_UNCOMP, OUT_BUNDLE, brighten_silver=False)
    TEMP_UNCOMP.unlink(missing_ok=True)
    print(f"[✓] Strongarm metallic PBR upgrade complete -> {OUT_BUNDLE} ({OUT_BUNDLE.stat().st_size/1048576:.2f} MB)")


if __name__ == "__main__":
    main()

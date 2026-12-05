import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import shutil
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")
SCHEME_B_DIR = WORK_DIR / "scheme_b"
UNITY_B_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Toxitron\SchemeB")
UNITY_B_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_REDECO = Path(r"E:\Agent\TFTF-blender\assets_redeco")


def find_exact_official_eyeball(nem_arr: np.ndarray) -> np.ndarray:
    """Isolate the exact almond eyeball island from official cha_nemesisprime_gs_voyager2015_main_a.png."""
    H, W, _ = nem_arr.shape
    # Look inside ROI X=[30..90], Y=[140..185]
    x0, x1, y0, y1 = 30, 90, 140, 185
    sub = nem_arr[y0:y1, x0:x1, :]
    lum = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
    # The official eyeball is dark interior + dark-red thin outline (lum < 120) completely surrounded by bright socket (lum > 150)
    dark = lum < 125

    h_roi, w_roi = dark.shape
    visited = np.zeros_like(dark, dtype=bool)
    best_comp = None

    for r in range(h_roi):
        for c in range(w_roi):
            if dark[r, c] and not visited[r, c]:
                q = deque([(r, c)])
                visited[r, c] = True
                comp = []
                touches_border = False
                while q:
                    cr, cc = q.popleft()
                    comp.append((cr, cc))
                    if cr == 0 or cr == h_roi - 1 or cc == 0 or cc == w_roi - 1:
                        touches_border = True
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nr, nc = cr + dr, cc + dc
                        if 0 <= nr < h_roi and 0 <= nc < w_roi and dark[nr, nc] and not visited[nr, nc]:
                            visited[nr, nc] = True
                            q.append((nr, nc))
                # The true eyeball is an interior island that does NOT touch the ROI border and has ~150-600 pixels
                if not touches_border and 80 <= len(comp) <= 800:
                    if best_comp is None or len(comp) > len(best_comp):
                        best_comp = comp

    if best_comp is None:
        raise RuntimeError("Could not isolate exact official eyeball island in Nemesis texture!")

    mask = np.zeros((H, W), dtype=bool)
    for cr, cc in best_comp:
        mask[y0 + cr, x0 + cc] = True

    ey, ex = np.where(mask)
    print(f"[Official Eyeball Isolated] Pixels={len(ey)}, X=[{ex.min()}, {ex.max()}], Y=[{ey.min()}, {ey.max()}]")
    return mask


def dilate_mask(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    im = Image.fromarray((mask.astype(np.uint8) * 255))
    im_d = im.filter(ImageFilter.MaxFilter(2 * radius + 1))
    return np.array(im_d) > 128


def erode_mask(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    im = Image.fromarray((mask.astype(np.uint8) * 255))
    im_e = im.filter(ImageFilter.MinFilter(2 * radius + 1))
    return np.array(im_e) > 128


def main():
    # 1. Load +X base (crisp spiderweb right window) and -X left-window bake (subtle light crack)
    base_img = Image.open(WORK_DIR / "baked_cha_toxitron_main_a.png").convert("RGB")
    left_img = Image.open(SCHEME_B_DIR / "baked_main_minus_x.png").convert("RGB")
    nem_img = Image.open(WORK_DIR / "cha_nemesisprime_gs_voyager2015_main_a.png").convert("RGB")
    nm_img = Image.open(WORK_DIR / "main_NM.png").convert("RGB")

    # 2. Paste left-chest-window patch X=[212..332], Y=[480..636] (120x156) into empty slot X=[354..474], Y=[504..660]
    # Exact same pixel shift (+142, +24) as build_toxitron_scheme_b_blender.py, with >=10px margin on all 4 sides!
    src_box = (212, 480, 332, 636)
    dst_pos = (354, 504)

    left_win_patch = left_img.crop(src_box)
    base_img.paste(left_win_patch, dst_pos)
    print(f"[Window Patch] Pasted -X left window {src_box} -> {dst_pos} inside 1024x1024")

    # Copy matching normal map glass rectangle into same slot (auto-scaled to nm_img's native size, e.g. 512x512!)
    nm_w, nm_h = nm_img.size
    sx, sy = nm_w / 1024.0, nm_h / 1024.0
    nm_src_box = (int(round(src_box[0] * sx)), int(round(src_box[1] * sy)), int(round(src_box[2] * sx)), int(round(src_box[3] * sy)))
    nm_dst_pos = (int(round(dst_pos[0] * sx)), int(round(dst_pos[1] * sy)))
    nm_out = nm_img.copy()
    nm_patch = nm_img.crop(nm_src_box)
    nm_out.paste(nm_patch, nm_dst_pos)
    print(f"[NM Patch] Native NM size={nm_img.size}, pasted {nm_src_box} -> {nm_dst_pos}")

    # 3. Surgical Eye Socket Cleanup & Crisp Crimson Eyeball
    out_arr = np.array(base_img, dtype=np.float32)
    nem_arr = np.array(nem_img, dtype=np.float32)
    H, W, _ = out_arr.shape
    yy, xx = np.mgrid[0:H, 0:W]

    eye_mask = find_exact_official_eyeball(nem_arr)
    eye_rim = dilate_mask(eye_mask, 1) & (~eye_mask)
    eye_core = erode_mask(eye_mask, 2)

    # Identify the entire eye-socket/bridge surround region in official Nemesis texture:
    # In crop_head.png, the eye surround is X=[0..130], Y=[122..188] where Nemesis is bright silver/grey (lum > 120)
    # OR where Hunyuan accidentally painted red stain (R > G + 12) outside the true eyeball!
    nem_lum = (0.299 * nem_arr[:, :, 0] + 0.587 * nem_arr[:, :, 1] + 0.114 * nem_arr[:, :, 2]) / 255.0
    head_band = (xx >= 0) & (xx <= 135) & (yy >= 118) & (yy <= 192)
    is_red_bleed = head_band & (out_arr[:, :, 0] > out_arr[:, :, 1] + 10.0) & (out_arr[:, :, 0] > out_arr[:, :, 2] + 6.0)
    # Also include the bright eye-socket band around the eye so the entire surround is uniformly dark charcoal-grey matching the faceplate!
    is_eye_socket_band = head_band & (nem_lum > 0.45) & (yy >= 130) & (yy <= 178) & (xx <= 115)

    clean_socket_mask = (is_red_bleed | is_eye_socket_band) & (~eye_mask) & (~eye_rim)
    print(f"[Eye Socket Cleanup] Cleaning {int(clean_socket_mask.sum())} pixels around eye socket to dark charcoal-grey mask tone")

    # Dark charcoal-grey/lilac metallic tone matching the faceplate shadow (user: "眼球外面用口罩一样的灰黑就好")
    # Preserve Nemesis natural shading so nose bridge & socket bevels keep crisp 3D depth!
    shade = np.clip(0.45 + 0.55 * nem_lum[clean_socket_mask], 0.30, 1.0)
    target_socket_rgb = np.array([76.0, 68.0, 80.0])  # dark lilac-charcoal grey matching faceplate
    for c in range(3):
        out_arr[clean_socket_mask, c] = np.clip(target_socket_rgb[c] * shade, 0, 255)

    # Darken recessed cavity immediately around eyeball (2..4 px ring) slightly for extra sharp mechanical depth
    recess_ring = dilate_mask(eye_mask, 3) & (~eye_mask) & (~eye_rim) & head_band
    out_arr[recess_ring] *= 0.72

    # Crisp dark charcoal eyeliner rim (1px)
    out_arr[eye_rim] = np.array([22.0, 18.0, 24.0])

    # Vivid crimson red eyeball (with hot bright crimson inner core)
    out_arr[eye_mask] = np.array([228.0, 24.0, 18.0])
    out_arr[eye_core] = np.array([255.0, 52.0, 34.0])

    final_main = Image.fromarray(np.clip(out_arr, 0, 255).astype(np.uint8))

    # 4. Build clean Emissive map for Unity preview + RAOE (only true eyeball glows!)
    emis_arr = np.zeros((H, W, 3), dtype=np.uint8)
    emis_arr[eye_mask] = np.array([220, 25, 18], dtype=np.uint8)
    emis_arr[eye_core] = np.array([255, 65, 38], dtype=np.uint8)
    emis_img = Image.fromarray(emis_arr)

    # Also build TFTF RGBA32 RAOE (copy official RAOE, replicate glass patch, set B=A=255 strictly on true eyeball!)
    raoe_orig = Image.open(WORK_DIR / "main_tform_misc_RAOE.png").convert("RGB").resize((1024, 1024), Image.Resampling.BILINEAR)
    raoe_patch = raoe_orig.crop(src_box)
    raoe_orig.paste(raoe_patch, dst_pos)
    r_ch, g_ch, b_ch = raoe_orig.split()
    b_arr = np.array(b_ch, dtype=np.uint8)
    # Zero out any stray eye-band glow, then turn on crisp 255 strictly inside true eyeball
    b_arr[118:192, 0:135] = 0
    b_arr[eye_mask] = 255
    b_new = Image.fromarray(b_arr)
    # Dual-channel B=A per TFTF PBR rule
    raoe_rgba = Image.merge("RGBA", (r_ch, g_ch, b_new, b_new))

    # 5. Save all final Scheme B outputs
    out_main_b = SCHEME_B_DIR / "cha_toxitron_main_a.png"
    out_nm_b = SCHEME_B_DIR / "cha_toxitron_main_NM.png"
    out_raoe_b = SCHEME_B_DIR / "cha_toxitron_main_RAOE.png"
    out_emis_b = SCHEME_B_DIR / "cha_toxitron_eye_emission.png"

    final_main.save(out_main_b)
    nm_out.save(out_nm_b)
    raoe_rgba.save(out_raoe_b)
    emis_img.save(out_emis_b)

    # Sync to Unity SchemeB & assets_redeco
    for dst_dir in (UNITY_B_DIR,):
        shutil.copy2(out_main_b, dst_dir / "cha_toxitron_main_a.png")
        shutil.copy2(out_nm_b, dst_dir / "cha_toxitron_main_NM.png")
        shutil.copy2(out_emis_b, dst_dir / "cha_toxitron_eye_emission.png")
        shutil.copy2(WORK_DIR / "baked_toxitron_tform_misc_A.png", dst_dir / "toxitron_tform_misc_A.png")
        shutil.copy2(WORK_DIR / "tform_misc_NM.png", dst_dir / "tform_misc_NM.png")

    shutil.copy2(out_main_b, ASSETS_REDECO / "cha_toxitron_main_a.png")
    shutil.copy2(out_nm_b, ASSETS_REDECO / "cha_toxitron_main_NM.png")
    shutil.copy2(out_raoe_b, ASSETS_REDECO / "cha_toxitron_main_RAOE.png")
    shutil.copy2(WORK_DIR / "baked_toxitron_tform_misc_A.png", ASSETS_REDECO / "cha_toxitron_tform_misc_A.png")

    # Save head crop preview of cleaned texture for instant inspection
    final_main.crop((0, 0, 260, 260)).save(SCHEME_B_DIR / "debug_cleaned_head_tex.png")
    print(f"[OK] Scheme B textures composed & synced to Unity and assets_redeco!")


if __name__ == "__main__":
    main()

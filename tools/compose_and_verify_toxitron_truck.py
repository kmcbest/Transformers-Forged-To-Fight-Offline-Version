import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(r"E:\Agent\TFTF-blender")
VEH_DIR = ROOT / "build" / "toxitron_hunyuan" / "vehicle"
BAKED_NEG = VEH_DIR / "baked" / "truck_sm0_1024_neg_x.png"
BAKED_POS = VEH_DIR / "baked" / "truck_sm0_1024_pos_x.png"
MAIN_TEX = ROOT / "assets_redeco" / "cha_toxitron_main_a.png"
ROBOT_MISC_TEX = ROOT / "build" / "toxitron_hunyuan" / "scheme_b" / "cha_toxitron_tform_misc_A.png"
if not ROBOT_MISC_TEX.exists():
    ROBOT_MISC_TEX = ROOT / "assets_redeco" / "cha_toxitron_tform_misc_A.png"

OUT_FINAL_MISC = ROOT / "assets_redeco" / "cha_toxitron_tform_misc_A.png"
OUT_TOP_1024 = VEH_DIR / "baked" / "truck_sm0_1024_fixed.png"


def extract_crisp_decepticon_emblem() -> Image.Image:
    """
    Extract clean purple Decepticon insignia directly from cha_toxitron_main_a.png inside
    the yellow shoulder crest, using tight connected-component filtering to drop stray side edges.
    """
    main_im = Image.open(MAIN_TEX).convert("RGB")
    m_arr = np.array(main_im, dtype=np.float32)

    rx0, ry0, rx1, ry1 = 740, 280, 845, 385
    sub = m_arr[ry0:ry1, rx0:rx1]
    is_yellow = (sub[:, :, 0] > 160) & (sub[:, :, 1] > 110) & (sub[:, :, 2] < 85)
    yy, yx = np.where(is_yellow)
    yy0, yy1 = int(yy.min()), int(yy.max()) + 1

    inside_shield = np.zeros_like(is_yellow)
    for row in range(yy0, yy1):
        xs_row = np.where(is_yellow[row])[0]
        if len(xs_row) >= 2:
            # Shrink inward by 2px so zero shield rim or outer diagonal stripe can leak in
            l_edge = int(xs_row.min()) + 3
            r_edge = int(xs_row.max()) - 2
            if r_edge > l_edge:
                inside_shield[row, l_edge:r_edge] = True

    is_purple = (sub[:, :, 2] > sub[:, :, 1] + 12) & (sub[:, :, 0] > sub[:, :, 1] + 2)
    mask = is_purple & inside_shield

    # Keep only bounding box of pixels inside [32:-32] center (or all mask inside shrunk shield)
    hy, hx = np.where(mask)
    hx0, hx1 = int(hx.min()), int(hx.max()) + 1
    hy0, hy1 = int(hy.min()), int(hy.max()) + 1
    m_crop = mask[hy0:hy1, hx0:hx1]
    # Symmetrize cleanly across horizontal center so it's 100% symmetrical!
    cw = m_crop.shape[1]
    half_l = m_crop[:, : cw // 2]
    sym = np.zeros_like(m_crop)
    sym[:, : cw // 2] = half_l
    sym[:, cw - (cw // 2) :] = half_l[:, ::-1]
    # Merge with original so center column (odd width) stays solid
    m_sym = sym | m_crop

    # Connected components: keep ONLY the main Decepticon head (>50 px), dropping any tiny stray border dots!
    H, W = m_sym.shape
    vis = np.zeros_like(m_sym, dtype=bool)
    clean_mask = np.zeros_like(m_sym, dtype=bool)
    for y in range(H):
        for x in range(W):
            if m_sym[y, x] and not vis[y, x]:
                stack = [(y, x)]
                vis[y, x] = True
                pts = []
                while stack:
                    cy, cx = stack.pop()
                    pts.append((cy, cx))
                    for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < H and 0 <= nx < W and m_sym[ny, nx] and not vis[ny, nx]:
                            vis[ny, nx] = True
                            stack.append((ny, nx))
                if len(pts) >= 40:
                    for py, px in pts:
                        clean_mask[py, px] = True

    # Crop tightly around cleaned mask
    cy_idx, cx_idx = np.where(clean_mask)
    m_tight = clean_mask[cy_idx.min():cy_idx.max()+1, cx_idx.min():cx_idx.max()+1]

    # Render sharp vivid Decepticon purple decal (R=136, G=46, B=172)
    rgba = np.zeros((m_tight.shape[0] + 4, m_tight.shape[1] + 4, 4), dtype=np.float32)
    soft = np.array(Image.fromarray((m_tight * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.35)))
    rgba[2:-2, 2:-2, 0] = 136.0
    rgba[2:-2, 2:-2, 1] = 46.0
    rgba[2:-2, 2:-2, 2] = 172.0
    rgba[2:-2, 2:-2, 3] = np.clip(soft * 1.15, 0, 255)
    im_badge = Image.fromarray(rgba.astype(np.uint8), mode="RGBA")
    print(f"[OK] Extracted crisp stray-free purple Decepticon head ({im_badge.size}, {int(m_tight.sum())} px)")
    return im_badge


def main():
    neg = np.array(Image.open(BAKED_NEG).convert("RGB"), dtype=np.float32)
    pos = np.array(Image.open(BAKED_POS).convert("RGB"), dtype=np.float32)

    # Combine best pixels (prefer neg where lit, fill any missed texels from pos)
    arr = np.where(neg.sum(axis=2, keepdims=True) > 10, neg, pos)

    # 1. Erase misplaced purple Decepticon badge on Cab Back Wall:
    # Earlier inspect showed purple half-badge inside X=[590..668], Y=[365..438]
    y0, y1, x0, x1 = 368, 438, 592, 669
    roi = arr[y0:y1, x0:x1]
    is_purple = (roi[:, :, 2] > roi[:, :, 1] + 2) & ((roi[:, :, 1] - roi[:, :, 2]) < 95.0)
    # Dilate generously by 5px to remove purple anti-aliased fringe completely
    heal_mask = np.array(Image.fromarray((is_purple * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9))) > 128
    # Sample clean nearby cab-wall green from left of badge [568..590] per scanline
    for ry in range(y1 - y0):
        # Use local horizontal band average from [565..592] (clean green wall at identical height!)
        ref_band = arr[y0 + ry, 565:592]
        good = (ref_band[:, 1] > ref_band[:, 2] + 80) & (ref_band[:, 0] > 140)
        base_col = ref_band[good].mean(axis=0) if good.any() else np.array([185.0, 208.0, 32.0])
        for rx in range(x1 - x0):
            if heal_mask[ry, rx]:
                grain = ((ry * 31 + rx * 19) % 7 - 3) * 0.8
                arr[y0 + ry, x0 + rx] = np.clip(base_col + grain, 0, 255)
    erased_px = int(heal_mask.sum())
    print(f"[OK] Erased misplaced rear-wall Decepticon badge ({erased_px} px inside X=[{x0},{x1}], Y=[{y0},{y1}])")

    # 2. Stamp crisp symmetrical purple Decepticon badge onto FLAT CAB ROOF!
    # Verified roof geometry -> UV mapping (in 1024x1024 top-half coords):
    #   - Roof centerline 3D X=0 runs horizontally along Y = 287.1
    #   - Front-to-Back (3D Y=-0.784 -> -0.225) runs along X = 180.0 -> 406.0 (404 px / unit)
    #   - Center-to-SideEdge (3D |X|=0 -> 0.302) runs downward along Y = 287.1 -> 344.5 (190 px / unit)
    #   - Therefore U scale = 404 / 190 = 2.126x V scale!
    #   - Since badge sits centered on 3D X=0 with Top facing Front (-U = left in image) and Chin facing Back (+U = right):
    #     1) Rotate upright badge +90 deg CCW so head TOP faces LEFT (X=180 Front) and CHIN faces RIGHT (X=406 Back)!
    #     2) Take the RIGHT HALF of the rotated image? Wait: after 90° CCW, image TOP moved to LEFT; image RIGHT (was right side, mapped to TOP? Wait check carefully!):
    #        Actually since badge is 100% left-right symmetrical, rotating 90° CCW makes top-half == bottom-half identically across horizontal midline!
    #     3) Stretch width (U axis, front-to-back) by 2.126x relative to height (V axis, left-to-right)!
    #     4) Crop the bottom half of that rotated symmetrical badge (from horizontal midline downward) and paste with its top edge on Y = 287.1!
    badge = extract_crisp_decepticon_emblem()
    badge_rot = badge.rotate(90, expand=True)  # Top -> Left (Front of truck!)
    # Target physical size on roof: ~0.24 units wide across cab roof!
    # Along U (front-to-back): 0.24 * 404 = 96 px
    # Along V (left-to-right mirrored): 0.24 * 190 = 46 px (half-height pasted from Y=287 downward = 23 px)
    bw_u = 96
    bh_v = 48  # total height before slicing bottom half (~24px half-height -> 48px total width on roof!)
    badge_aniso = badge_rot.resize((bw_u, bh_v), Image.Resampling.LANCZOS)
    # Take bottom half [bh_v//2 : bh_v] so horizontal centerline sits cleanly at Y = 287
    half_badge = badge_aniso.crop((0, bh_v // 2, bw_u, bh_v))

    out_1024 = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    # Center cleanly on flat cab roof panel (X = 278 -> 3D Y = -0.54, dead center of cab roof!)
    paste_x = 278 - bw_u // 2
    paste_y = 287
    out_1024.paste(half_badge, (paste_x, paste_y), half_badge)
    out_1024.save(OUT_TOP_1024)
    print(f"[OK] Stamped roof Decepticon half-badge ({half_badge.size}, 2.126:1 aspect-compensated) @ ({paste_x}, {paste_y}) -> {OUT_TOP_1024.name}")

    # 3. Merge into final 1024x1024 assets_redeco/cha_toxitron_tform_misc_A.png (4x sharper truck details, only 0.50 MB ETC_RGB4!):
    #    - Top half (Y in 0..512): Native 1024x512 crisp truck bake!
    #    - Bottom half (Y in 512..1024): Untouched Robot cha_toxitron_tform_misc_A.png bottom half (cleanly Lanczos-scaled 512x256 -> 1024x512)
    top_1024 = out_1024.crop((0, 0, 1024, 512))
    robot_misc = Image.open(ROBOT_MISC_TEX).convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
    bot_1024 = robot_misc.crop((0, 256, 512, 512)).resize((1024, 512), Image.Resampling.LANCZOS)

    final_1024 = Image.new("RGB", (1024, 1024))
    final_1024.paste(top_1024, (0, 0))
    final_1024.paste(bot_1024, (0, 512))
    final_1024.save(OUT_FINAL_MISC)
    print(f"[OK] Merged Vehicle top-half (1024x512) + Untouched Robot bottom-half (1024x512) -> {OUT_FINAL_MISC} (1024x1024!)")


if __name__ == "__main__":
    main()

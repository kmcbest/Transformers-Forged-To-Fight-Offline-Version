#!/usr/bin/env python3
"""Patch 3.1.0 UI atlas PNGs with 9.2.0 vivid 5-star portrait frames (HD & SD)."""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import io
import shutil
from pathlib import Path
import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parent.parent
ATLAS_310_DIR = REPO / "build" / "standalone_work" / "output" / "tftf" / "base" / "assets" / "ui" / "bundles" / "uitextures" / "fte" / "atlases"
ATLAS_BAK_DIR = REPO / "build" / "standalone_work" / "atlas_310_bak"
ATLAS_920_MAIN = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\ui\bundles\uitextures\fte\atlases\mainuiatlashdprefab.png")
ATLAS_920_HUD  = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\ui\bundles\uitextures\fte\atlases\huduiatlashd.png")


def backup_once(p: Path) -> Path:
    ATLAS_BAK_DIR.mkdir(parents=True, exist_ok=True)
    bak = ATLAS_BAK_DIR / (p.name + ".310bak")
    if not bak.exists():
        shutil.copy2(p, bak)
    return bak


def tight_bbox(im: Image.Image, thresh: int = 16):
    arr = np.array(im)
    a = arr[..., 3] > thresh
    ys, xs = np.where(a)
    if len(ys) == 0:
        return (0, 0, im.width, im.height)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def fit_sprite_into_slot(src_crop: Image.Image, dst_slot_orig: Image.Image) -> Image.Image:
    """Fit src_crop's non-empty content into dst_slot_orig's exact non-empty bounding box."""
    sb = tight_bbox(src_crop)
    db = tight_bbox(dst_slot_orig)
    src_tight = src_crop.crop(sb)
    dw, dh = db[2] - db[0], db[3] - db[1]
    resized = src_tight.resize((dw, dh), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", dst_slot_orig.size, (0, 0, 0, 0))
    out.paste(resized, (db[0], db[1]))
    return out


def paste_replace(atlas: Image.Image, rect, patch: Image.Image):
    x, y, w, h = rect
    if patch.size != (w, h):
        patch = patch.resize((w, h), Image.Resampling.LANCZOS)
    # Clear destination rect first so old pixels never bleed through
    atlas.paste(Image.new("RGBA", (w, h), (0, 0, 0, 0)), (x, y))
    atlas.paste(patch, (x, y))


def main():
    if not ATLAS_920_MAIN.is_file():
        raise FileNotFoundError(f"Missing 9.2.0 MainUIAtlasHdPrefab: {ATLAS_920_MAIN}")

    im92_main = Image.open(ATLAS_920_MAIN).convert("RGBA")

    # 9.2.0 source crops (verified against 9.2.0 assets_common.assetbundle UIAtlas)
    # frame_portrait_rarity_5: (494, 531, 186, 246)
    # frame_hud_portrait_rarity_5: (257, 796, 236, 228)
    # btnMain: (215, 522, 40, 40)
    src_roster_5 = im92_main.crop((494, 531, 494 + 186, 531 + 246))
    src_hud_hex_5 = im92_main.crop((257, 796, 257 + 236, 796 + 228))
    src_btn_main = im92_main.crop((215, 522, 215 + 40, 522 + 40))

    # Print base64 of 40x40 btnMain PNG for C# fallback
    buf = io.BytesIO()
    src_btn_main.save(buf, format="PNG", optimize=True)
    b64_btn = base64.b64encode(buf.getvalue()).decode("ascii")
    print(f"BTN_MAIN_PNG_B64 ({len(buf.getvalue())} bytes):\n{b64_btn}")

    # 1. Patch MainUIAtlasHdPrefab.png
    p_main_hd = ATLAS_310_DIR / "MainUIAtlasHdPrefab.png"
    bak_main_hd = backup_once(p_main_hd)
    im_main_hd = Image.open(bak_main_hd).convert("RGBA")
    # 3.1.0 MainUIAtlasHdPrefab rects:
    # frame_portrait_rarity_5: (560, 552, 186, 246)
    # frame_hud_portrait_rarity_5: (320, 332, 236, 225)
    paste_replace(im_main_hd, (560, 552, 186, 246), src_roster_5)
    orig_main_hex5 = im_main_hd.crop((320, 332, 320 + 236, 332 + 225))
    paste_replace(im_main_hd, (320, 332, 236, 225), fit_sprite_into_slot(src_hud_hex_5, orig_main_hex5))
    im_main_hd.save(p_main_hd, format="PNG", optimize=True)
    print(f"Patched {p_main_hd}")

    # 2. Patch MainUIAtlasSdPrefab.png
    p_main_sd = ATLAS_310_DIR / "MainUIAtlasSdPrefab.png"
    bak_main_sd = backup_once(p_main_sd)
    im_main_sd = Image.open(bak_main_sd).convert("RGBA")
    # 3.1.0 MainUIAtlasSdPrefab rects:
    # frame_portrait_rarity_5: (283, 25, 93, 123)
    # frame_hud_portrait_rarity_5: (161, 47, 118, 113)
    paste_replace(im_main_sd, (283, 25, 93, 123), src_roster_5.resize((93, 123), Image.Resampling.LANCZOS))
    orig_main_sd_hex5 = im_main_sd.crop((161, 47, 161 + 118, 47 + 113))
    paste_replace(im_main_sd, (161, 47, 118, 113), fit_sprite_into_slot(src_hud_hex_5, orig_main_sd_hex5))
    im_main_sd.save(p_main_sd, format="PNG", optimize=True)
    print(f"Patched {p_main_sd}")

    # 3. Patch HudUIAtlasHd.png
    p_hud_hd = ATLAS_310_DIR / "HudUIAtlasHd.png"
    bak_hud_hd = backup_once(p_hud_hd)
    im_hud_hd = Image.open(bak_hud_hd).convert("RGBA")
    # 3.1.0 HudUIAtlasHd rects:
    # frame_hud_portrait_rarity_5: (470, 141, 258, 220)
    # frame_portrait_rarity_5: (0, 778, 240, 246)
    orig_hud_hex5 = im_hud_hd.crop((470, 141, 470 + 258, 141 + 220))
    patched_hud_hex5 = fit_sprite_into_slot(src_hud_hex_5, orig_hud_hex5)
    paste_replace(im_hud_hd, (470, 141, 258, 220), patched_hud_hex5)

    orig_hud_roster5 = im_hud_hd.crop((0, 778, 240, 778 + 246))
    patched_hud_roster5 = fit_sprite_into_slot(src_roster_5, orig_hud_roster5)
    paste_replace(im_hud_hd, (0, 778, 240, 246), patched_hud_roster5)
    im_hud_hd.save(p_hud_hd, format="PNG", optimize=True)
    print(f"Patched {p_hud_hd}")

    # 4. Patch HudUIAtlasSd.png
    p_hud_sd = ATLAS_310_DIR / "HudUIAtlasSd.png"
    bak_hud_sd = backup_once(p_hud_sd)
    im_hud_sd = Image.open(bak_hud_sd).convert("RGBA")
    # 3.1.0 HudUIAtlasSd rects:
    # frame_hud_portrait_rarity_5: (236, 69, 129, 110)
    # frame_portrait_rarity_5: (0, 389, 120, 123)
    paste_replace(im_hud_sd, (236, 69, 129, 110), patched_hud_hex5.resize((129, 110), Image.Resampling.LANCZOS))
    paste_replace(im_hud_sd, (0, 389, 120, 123), patched_hud_roster5.resize((120, 123), Image.Resampling.LANCZOS))
    im_hud_sd.save(p_hud_sd, format="PNG", optimize=True)
    print(f"Patched {p_hud_sd}")

    # 5. Extract native 9.2.0 128x72 HD rarity health bar frame PNGs from huduiatlashd.png
    if ATLAS_920_HUD.is_file():
        im92_hud = Image.open(ATLAS_920_HUD).convert("RGBA")
        arr = np.array(im92_hud)
        hh, ww = arr.shape[:2]
        mask = arr[..., 3] > 4
        hp_seeds = [
            ("hp_frame_rarity_1", 715, 535),
            ("hp_frame_rarity_2", 295,  45),
            ("hp_frame_rarity_3", 925, 445),
            ("hp_frame_rarity_4", 700, 340),
            ("hp_frame_rarity_5", 835, 535),
            ("hp_frame_rarity_0", 790, 445),
        ]
        for fname, sx, sy in hp_seeds:
            vis = np.zeros((hh, ww), dtype=bool)
            stack = [(sy, sx)]
            vis[sy, sx] = True
            y0 = y1 = sy
            x0 = x1 = sx
            while stack:
                cy, cx = stack.pop()
                if cy < y0: y0 = cy
                if cy > y1: y1 = cy
                if cx < x0: x0 = cx
                if cx > x1: x1 = cx
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < hh and 0 <= nx < ww and mask[ny, nx] and not vis[ny, nx]:
                        vis[ny, nx] = True
                        stack.append((ny, nx))
            sub = arr[y0:y1 + 1, x0:x1 + 1].copy()
            sub[~vis[y0:y1 + 1, x0:x1 + 1]] = 0
            out_hp = ATLAS_310_DIR / f"{fname}.png"
            Image.fromarray(sub, "RGBA").save(out_hp, format="PNG", optimize=True)
            print(f"Extracted {out_hp.name} ({x1 - x0 + 1}x{y1 - y0 + 1})")


if __name__ == "__main__":
    main()

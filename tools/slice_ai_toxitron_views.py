import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

SRC_IMG = Path(r"C:\Users\Xiangli496\Downloads\Gemini_Generated_Image_5opuiw5opuiw5opu.jpg")
OUT_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan\toxitron_ai_views")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def extract_and_center_view(strip_img: Image.Image, bg_color: tuple, out_size: int = 1024, target_fill_h: float = 0.855) -> Image.Image:
    """Find non-background bounding box of character in strip, scale cleanly to match ortho framing, center on square canvas."""
    arr = np.array(strip_img, dtype=np.float32)
    bg = np.array(bg_color, dtype=np.float32)
    diff = np.linalg.norm(arr - bg, axis=2)
    mask = diff > 14.0

    ys, xs = np.where(mask)
    if len(ys) == 0:
        raise RuntimeError("No foreground found in slice!")

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    crop = strip_img.crop((x0, y0, x1, y1))

    cw, ch = crop.size
    scale = (out_size * target_fill_h) / ch
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))

    resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (out_size, out_size), bg_color)
    px = (out_size - nw) // 2
    py = (out_size - nh) // 2
    canvas.paste(resized, (px, py))
    return canvas


def main():
    im = Image.open(SRC_IMG).convert("RGB")
    w, h = im.size
    print(f"Input image size: {w}x{h}")

    # Sample background color from top-left corner
    arr = np.array(im)
    bg_med = np.median(arr[:20, :20, :].reshape(-1, 3), axis=0)
    bg_color = tuple(int(round(c)) for c in bg_med)
    print(f"Detected background RGB: {bg_color}")

    # Split into 3 equal vertical bands: Front, Side (facing right), Back
    third = w // 3
    s_front = im.crop((0, 0, third, h))
    s_side_r = im.crop((third, 0, third * 2, h))
    s_back = im.crop((third * 2, 0, w, h))

    # Measure original ortho_nemesis_front fill height ratio so framing matches 1:1
    orig_front_path = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan\ortho_nemesis_front.png")
    target_fill = 0.851
    if orig_front_path.exists():
        oim = np.array(Image.open(orig_front_path).convert("RGB"), dtype=np.float32)
        obg = oim[5, 5]
        oys, _ = np.where(np.linalg.norm(oim - obg, axis=2) > 10.0)
        if len(oys) > 0:
            target_fill = (oys.max() - oys.min() + 1) / oim.shape[0]
            print(f"Matched original Blender ortho fill ratio: {target_fill:.4f}")

    # Choose output square resolution cleanly matching or preserving full native height
    out_size = 2048 if h >= 1200 else (1536 if h >= 900 else 1024)
    print(f"Using output square resolution: {out_size}x{out_size}")

    front_sq = extract_and_center_view(s_front, bg_color, out_size, target_fill)
    side_right_facing_sq = extract_and_center_view(s_side_r, bg_color, out_size, target_fill)
    side_left_facing_sq = ImageOps.mirror(side_right_facing_sq)
    back_sq = extract_and_center_view(s_back, bg_color, out_size, target_fill)

    front_sq.save(OUT_DIR / "1_front.png")
    side_right_facing_sq.save(OUT_DIR / "2_side_facing_right.png")
    side_left_facing_sq.save(OUT_DIR / "3_side_facing_left_mirrored.png")
    back_sq.save(OUT_DIR / "4_back.png")

    print(f"[OK] Saved 4 aligned {out_size}x{out_size} PNGs in: {OUT_DIR}")


if __name__ == "__main__":
    main()

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

SRC_IMG = Path(r"C:\Users\Xiangli496\Downloads\Gemini_Generated_Image_sn5zvxsn5zvxsn5z.jpg")
VEH_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan\vehicle")
OUT_DIR = VEH_DIR / "ai_views"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def get_fg_bbox(im: Image.Image, thresh: float = 14.0):
    arr = np.array(im.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    # Sample clean background from corners
    corners = np.concatenate([
        arr[8:24, 8:24].reshape(-1, 3),
        arr[8:24, w-24:w-8].reshape(-1, 3),
        arr[h-24:h-8, 8:24].reshape(-1, 3),
        arr[h-24:h-8, w-24:w-8].reshape(-1, 3),
    ], axis=0)
    bg = np.median(corners, axis=0)
    bg_tuple = tuple(int(round(c)) for c in bg)
    diff = np.linalg.norm(arr - bg, axis=2)
    ys, xs = np.where(diff > thresh)
    if len(ys) == 0:
        raise RuntimeError("No foreground detected!")
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1), bg_tuple


def align_quadrant_to_ortho(quad: Image.Image, ortho_ref_path: Path, out_size: int = 2048) -> Image.Image:
    q_box, bg_col = get_fg_bbox(quad, thresh=14.0)
    crop = quad.crop(q_box)
    cw, ch = crop.size

    o_im = Image.open(ortho_ref_path).convert("RGB")
    o_box, _ = get_fg_bbox(o_im, thresh=10.0)
    ow = o_box[2] - o_box[0]
    oh = o_box[3] - o_box[1]
    ocx = (o_box[0] + o_box[2]) / 2.0 / o_im.width
    ocy = (o_box[1] + o_box[3]) / 2.0 / o_im.height

    # Fit using Blender's exact ortho width/height ratios
    target_w = (ow / o_im.width) * out_size
    target_h = (oh / o_im.height) * out_size
    # Preserve AI's exact natural aspect ratio while matching max span (or exact per-axis if within 3%)
    aspect_diff = abs((cw / ch) - (ow / oh)) / (ow / oh)
    scale = (target_w / cw + target_h / ch) * 0.5
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))

    resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (out_size, out_size), bg_col)
    px = int(round(ocx * out_size - nw / 2.0))
    py = int(round(ocy * out_size - nh / 2.0))
    canvas.paste(resized, (px, py))
    print(f"  {ortho_ref_path.name:28s}: AI=({cw}x{ch}), RefRatio=({ow/o_im.width:.3f}x{oh/o_im.height:.3f}), AspectDiff={aspect_diff*100:.2f}%, Placed=({nw}x{nh})@({px},{py})")
    return canvas


def main():
    im = Image.open(SRC_IMG).convert("RGB")
    w, h = im.size
    print(f"Input AI 2x2 image size: {w}x{h}")

    hw, hh = w // 2, h // 2
    pad = max(6, int(round(w * 0.005)))  # trim central cross divider line cleanly
    quads = {
        "front":  im.crop((0, 0, hw - pad, hh - pad)),
        "left":   im.crop((hw + pad, 0, w, hh - pad)),
        "top":    im.crop((0, hh + pad, hw - pad, h)),
        "bottom": im.crop((hw + pad, hh + pad, w, h)),
    }

    out_size = 2048
    front_sq  = align_quadrant_to_ortho(quads["front"],  VEH_DIR / "truck_ortho_nemesis_front.png",  out_size)
    left_sq   = align_quadrant_to_ortho(quads["left"],   VEH_DIR / "truck_ortho_nemesis_left.png",   out_size)
    right_sq  = ImageOps.mirror(left_sq)
    top_sq    = align_quadrant_to_ortho(quads["top"],    VEH_DIR / "truck_ortho_nemesis_top.png",    out_size)
    bottom_sq = align_quadrant_to_ortho(quads["bottom"], VEH_DIR / "truck_ortho_nemesis_bottom.png", out_size)

    front_sq.save(OUT_DIR / "1_front.png")
    left_sq.save(OUT_DIR / "2_left_side.png")
    right_sq.save(OUT_DIR / "3_right_side_mirrored.png")
    top_sq.save(OUT_DIR / "4_top.png")
    bottom_sq.save(OUT_DIR / "5_bottom.png")

    # Build a compact 50% overlay check image (50% Blender Nemesis + 50% AI) to verify pixel-level contour lock!
    check = Image.new("RGB", (512 * 4, 512), (223, 225, 230))
    for i, (vname, ai_im) in enumerate([("front", front_sq), ("left", left_sq), ("top", top_sq), ("bottom", bottom_sq)]):
        ref = Image.open(VEH_DIR / f"truck_ortho_nemesis_{vname}.png").convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
        ai_512 = ai_im.resize((512, 512), Image.Resampling.LANCZOS)
        blend = Image.blend(ref, ai_512, 0.55)
        check.paste(blend, (i * 512, 0))
    check.save(VEH_DIR / "truck_ai_vs_ortho_overlay_check.png")

    print(f"\n[OK] Saved 5 aligned {out_size}x{out_size} multi-view PNGs in: {OUT_DIR}")
    print(f"[OK] Saved overlay alignment check: {VEH_DIR / 'truck_ai_vs_ortho_overlay_check.png'}")


if __name__ == "__main__":
    main()

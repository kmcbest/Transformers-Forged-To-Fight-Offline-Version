import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

VEH_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan\vehicle")


def build_2x2_and_strip(prefix: str):
    views = ["front", "left", "top", "bottom"]
    imgs = [Image.open(VEH_DIR / f"{prefix}_{v}.png").convert("RGB") for v in views]
    w, h = imgs[0].size  # 1024x1024

    # 1. Clean 2x2 grid (2048x2048, ideal 1:1 ratio for Gemini / GPT-Image / Seedream!)
    # Top-Left: Front, Top-Right: Left, Bottom-Left: Top, Bottom-Right: Bottom
    grid = Image.new("RGB", (w * 2, h * 2), (223, 225, 230))
    positions = [(0, 0), (w, 0), (0, h), (w, h)]
    for im, (px, py) in zip(imgs, positions):
        grid.paste(im, (px, py))

    # Draw subtle 2px light divider lines so AI respects quadrant boundaries without bleeding
    draw = ImageDraw.Draw(grid)
    draw.line([(w, 0), (w, h * 2)], fill=(195, 198, 204), width=2)
    draw.line([(0, h), (w * 2, h)], fill=(195, 198, 204), width=2)

    out_grid = VEH_DIR / f"{prefix}_4view_2x2.png"
    grid.save(out_grid)

    # Also build 1x4 horizontal strip (4096x1024) just in case user prefers 1x4
    strip = Image.new("RGB", (w * 4, h), (223, 225, 230))
    for i, im in enumerate(imgs):
        strip.paste(im, (i * w, 0))
    out_strip = VEH_DIR / f"{prefix}_4view_1x4.png"
    strip.save(out_strip)

    print(f"[OK] Saved {out_grid.name} ({grid.size}) and {out_strip.name} ({strip.size})")


if __name__ == "__main__":
    build_2x2_and_strip("truck_ortho_nemesis")
    build_2x2_and_strip("truck_ortho_clay")

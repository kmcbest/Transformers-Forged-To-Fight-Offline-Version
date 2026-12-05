import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
from PIL import Image

WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")


def make_sheets(prefix: str):
    views = ["front", "left", "right", "back"]
    imgs = [Image.open(WORK_DIR / f"{prefix}_{v}.png").convert("RGB") for v in views]
    w, h = imgs[0].size

    # Crop horizontal margins tightly (keep center 720px width per 1024px panel)
    crop_w = 720
    margin = (w - crop_w) // 2
    cropped = [im.crop((margin, 0, margin + crop_w, h)) for im in imgs]

    # 4-view sheet (Front, Left, Right, Back) -> 2880x1024
    sheet4 = Image.new("RGB", (crop_w * 4, h))
    for i, im in enumerate(cropped):
        sheet4.paste(im, (i * crop_w, 0))
    out4 = WORK_DIR / f"{prefix}_4view_sheet.png"
    sheet4.save(out4)

    # 3-view sheet (Front, Left Side, Back) -> 2160x1024 (classic turnaround for AI)
    sheet3 = Image.new("RGB", (crop_w * 3, h))
    for i, idx in enumerate([0, 1, 3]):
        sheet3.paste(cropped[idx], (i * crop_w, 0))
    out3 = WORK_DIR / f"{prefix}_3view_sheet.png"
    sheet3.save(out3)

    # Preview scaled down for quick inspection
    prev = sheet4.resize((1440, 512), Image.Resampling.LANCZOS)
    prev_path = WORK_DIR / f"{prefix}_preview_4view.png"
    prev.save(prev_path)
    print(f"[OK] Saved {out4.name} ({sheet4.size}), {out3.name} ({sheet3.size}), {prev_path.name}")


if __name__ == "__main__":
    make_sheets("ortho_clay")
    make_sheets("ortho_nemesis")

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
from PIL import Image, ImageDraw

RDIR = Path(r"E:\Agent\TFTF-blender\renders\nautica\sp1_verify")
ART_DIR = Path(r"C:\Users\Xiangli496\.gemini\antigravity\brain\ac05e930-549d-44cc-9a42-3670996a0b27")

# 1. 4x2 contact sheet of full motion sequence
seq = [
    ("sp1_f08_handplant.png", "f08: Hand-Plant (Mixmaster)"),
    ("sp1_f15_doublekick.png", "f15: Double-Foot Kick HIT 1"),
    ("sp1_f30_landing.png", "f30: Feet Land on Ground"),
    ("sp1_f34_bridge_draw.png", "f34: Bridge & Draw Wrench"),
    ("sp1_f41_windup.png", "f41: Wrench Windup (Ratchet)"),
    ("sp1_f45_smash_hit2.png", "f45: Wrench SMASH HIT 2"),
    ("sp1_f50_followthrough.png", "f50: Follow-through Sweep"),
    ("sp1_f41_hand_closeup.png", "f41: RightHand Grip Closeup"),
]
tw, th = 640, 480
sheet = Image.new("RGB", (tw * 4, th * 2), (24, 28, 36))
draw = ImageDraw.Draw(sheet)
for idx, (fname, label) in enumerate(seq):
    im = Image.open(RDIR / fname).convert("RGB").resize((tw, th), Image.LANCZOS)
    x = (idx % 4) * tw
    y = (idx // 4) * th
    sheet.paste(im, (x, y))
    draw.rectangle([x, y, x + tw, y + 28], fill=(15, 18, 26))
    draw.text((x + 10, y + 6), label, fill=(240, 245, 255))

out_seq = RDIR / "sp1_sequence_sheet.png"
sheet.save(out_seq)
sheet.save(ART_DIR / "nautica_sp1_sequence.png")

# 2. 2x1 closeup sheet of grip at f41 & f45
grip = Image.new("RGB", (960 * 2, 720), (24, 28, 36))
gdraw = ImageDraw.Draw(grip)
for idx, (fname, label) in enumerate([
    ("sp1_f41_hand_closeup.png", "f41 Windup Grip Closeup"),
    ("sp1_f45_hand_closeup.png", "f45 Smash Hit 2 Grip Closeup"),
]):
    im = Image.open(RDIR / fname).convert("RGB")
    x = idx * 960
    grip.paste(im, (x, 0))
    gdraw.rectangle([x, 0, x + 960, 32], fill=(15, 18, 26))
    gdraw.text((x + 12, 8), label, fill=(255, 230, 120))

out_grip = RDIR / "sp1_grip_closeups.png"
grip.save(out_grip)
grip.save(ART_DIR / "nautica_sp1_grip.png")
print(f"[✓] Saved {out_seq} and {out_grip}")

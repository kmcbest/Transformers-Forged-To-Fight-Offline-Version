import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import subprocess
from pathlib import Path
from PIL import Image

ROOT = Path(r"E:\Agent\TFTF-blender")
UNITY_EXE = ROOT / "toolchain" / "Unity_2020.3.31f1" / "Editor" / "Unity.exe"

UNITY_PROJ = ROOT / "toolchain" / "unity_build_project"
LOG_FILE = ROOT / "scratch" / "rodimus_sp2_flame_unity.log"
FRAMES_DIR = ROOT / "renders" / "rodimusprime" / "sp2_flame_frames"
OUT_DIR = ROOT / "renders" / "rodimusprime"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main():
    print(f"[*] Running Unity batchmode RenderRodimusFlameSP2Video ({UNITY_EXE})...")
    cmd = [
        str(UNITY_EXE),
        "-batchmode",
        "-projectPath", str(UNITY_PROJ),
        "-executeMethod", "RenderRodimusFlameSP2Video.Build",
        "-logFile", str(LOG_FILE),
        "-quit",
    ]
    res = subprocess.run(cmd)
    if res.returncode != 0:
        print(f"[!] Unity exited with code {res.returncode}. Check {LOG_FILE}")
        tail = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
        for line in tail:
            print("  " + line)
        sys.exit(res.returncode)

    frames = sorted(FRAMES_DIR.glob("frame_*.png"))
    assert len(frames) >= 60, f"Expected >=60 frames, got {len(frames)}"
    print(f"[✓] Unity rendered {len(frames)} frames.")

    mp4_path = OUT_DIR / "rodimus_sp2_flame_preview.mp4"
    gif_path = OUT_DIR / "rodimus_sp2_flame_preview.gif"

    subprocess.run([
        "ffmpeg", "-y", "-framerate", "30",
        "-i", str(FRAMES_DIR / "frame_%03d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
        str(mp4_path),
    ], check=True)
    print(f"[✓] Encoded MP4: {mp4_path}")

    subprocess.run([
        "ffmpeg", "-y", "-framerate", "24",
        "-i", str(FRAMES_DIR / "frame_%03d.png"),
        "-vf", "scale=720:-1:flags=lanczos",
        str(gif_path),
    ], check=True)
    print(f"[✓] Encoded GIF: {gif_path}")

    # Build 3x2 keyframe contact sheet (f=14, 18, 44, 50, 56, 62)
    idxs = [14, 18, 44, 50, 56, 62]
    imgs = [Image.open(FRAMES_DIR / f"frame_{i:03d}.png").resize((640, 360)) for i in idxs]
    sheet = Image.new("RGB", (640 * 3, 360 * 2))
    for k, im in enumerate(imgs):
        sheet.paste(im, ((k % 3) * 640, (k // 3) * 360))
    sheet_path = OUT_DIR / "rodimus_sp2_keyframes.png"
    sheet.save(sheet_path)
    print(f"[✓] Saved keyframe contact sheet: {sheet_path}")


if __name__ == "__main__":
    main()

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SRC_PNG = Path(r"C:\Users\Xiangli496\Downloads\Gemini_Generated_Image_hm7c9khm7c9khm7c.jpeg")
REPO = Path(r"E:\Agent\TFTF-upstream")
APK_PATH = REPO / "build" / "tftf-revival-1.0-standalone-arm64.apk"
SHELL_ICON = Path(r"C:\tftf_nvme_cache\ShellProject\Assets\Icons\revival-icon.png")
SHELL_SA_ICON = Path(r"C:\tftf_nvme_cache\ShellProject\Assets\StreamingAssets\revival-icon.png")
OUT_PREVIEW = REPO / "build" / "revival-icon-botchip-512.png"

ZIPALIGN = Path(r"E:\Agent\TFTF\toolchain\android-sdk\build-tools\34.0.0\zipalign.exe")
APKSIGNER = Path(r"E:\Agent\TFTF\toolchain\android-sdk\build-tools\34.0.0\apksigner.bat")
KEYSTORE = REPO / "tools" / "standalone" / "debug.keystore"


def build_master_icon(size=512):
    # Full-bleed center-square crop from pre-composed Gemini background image (no border lines)
    img = Image.open(SRC_PNG).convert("RGBA")
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    img = img.crop((left, top, left + side, top + side))
    return img.resize((size, size), Image.LANCZOS)


def patch_apk_icons(master_img):
    if not APK_PATH.exists():
        print(f"WARN: APK not found at {APK_PATH}")
        return
    work_dir = REPO / "build" / "standalone_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    tmp_unsigned = work_dir / "icon_unsigned.apk"
    tmp_aligned = work_dir / "icon_aligned.apk"
    if tmp_unsigned.exists():
        tmp_unsigned.unlink()
    if tmp_aligned.exists():
        tmp_aligned.unlink()

    replaced = []
    with zipfile.ZipFile(APK_PATH, "r") as zin, zipfile.ZipFile(tmp_unsigned, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            fn = info.filename
            if fn.startswith("META-INF/"):
                continue
            if (fn.startswith("res/mipmap") and fn.endswith(".png") and "icon" in fn.lower()) or fn == "assets/revival-icon.png":
                # Read original dimensions so every mipmap keeps exact native resolution
                from io import BytesIO
                orig = Image.open(BytesIO(data))
                w, h = orig.size
                resized = master_img.resize((w, h), Image.LANCZOS)
                buf = BytesIO()
                resized.save(buf, format="PNG", optimize=True)
                data = buf.getvalue()
                replaced.append(f"{fn} ({w}x{h})")
            # Preserve store vs deflate compression (critical for resources.arsc / .so / assets)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zout.writestr(zi, data)

    print(f"Replaced {len(replaced)} icon entries:")
    for r in replaced:
        print(f"  - {r}")

    subprocess.run([str(ZIPALIGN), "-p", "-f", "4", str(tmp_unsigned), str(tmp_aligned)], check=True)
    subprocess.run([
        str(APKSIGNER), "sign",
        "--ks", str(KEYSTORE),
        "--ks-pass", "pass:android",
        "--key-pass", "pass:android",
        "--ks-key-alias", "androiddebugkey",
        "--out", str(APK_PATH),
        str(tmp_aligned),
    ], check=True)
    subprocess.run([str(APKSIGNER), "verify", str(APK_PATH)], check=True)
    print(f"SUCCESS: updated & re-signed {APK_PATH} ({APK_PATH.stat().st_size / 1048576:.2f} MB)")


def main():
    master = build_master_icon(512)
    OUT_PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    master.save(OUT_PREVIEW, format="PNG")
    for dst in (SHELL_ICON, SHELL_SA_ICON):
        if dst.parent.exists():
            master.save(dst, format="PNG")
            print(f"Saved: {dst}")
    patch_apk_icons(master)


if __name__ == "__main__":
    main()

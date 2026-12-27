import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import subprocess
from pathlib import Path

BOT_ID = sys.argv[1] if len(sys.argv) > 1 else "shadowstriker_gs"
PKG = sys.argv[2] if len(sys.argv) > 2 else "com.tftf.revival.beta"
SRC = Path(r"E:\Agent\TFTF-upstream\Server\data\sp3_scripts") / f"{BOT_ID}.json"
DST = f"/sdcard/Android/data/{PKG}/files/tftf/Server/data/sp3_scripts/{BOT_ID}.json"

assert SRC.is_file(), f"Missing SP3 script: {SRC}"

out = subprocess.check_output(["adb", "devices"], text=True)
serials = []
for line in out.splitlines()[1:]:
    parts = line.strip().split()
    if len(parts) >= 2 and parts[1] == "device":
        serials.append(parts[0])

assert serials, "No online ADB devices found"
pushed = 0
for s in serials:
    chk = subprocess.run(["adb", "-s", s, "shell", "pm", "path", PKG], capture_output=True, text=True)
    if chk.returncode != 0 or not chk.stdout.strip():
        print(f"  [Skip] {s}: {PKG} not installed")
        continue
    subprocess.run(["adb", "-s", s, "shell", f"mkdir -p /sdcard/Android/data/{PKG}/files/tftf/Server/data/sp3_scripts"], check=True)
    subprocess.run(["adb", "-s", s, "push", str(SRC), DST], check=True)
    print(f"  [OK] {s}: hot-pushed {SRC.name} -> {DST}")
    pushed += 1

assert pushed > 0, f"No connected device had {PKG} installed"
print(f"\nDone! Pushed to {pushed} device(s). Click SP3 in Showcase immediately (no restart needed)!")

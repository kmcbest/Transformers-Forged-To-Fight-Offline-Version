import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import subprocess
from pathlib import Path

UNITY_EXE = r"E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1\Editor\Unity.exe"
PROJ_DIR = r"E:\Agent\TFTF-blender\toolchain\unity_build_project"
LOG_FILE = Path(r"E:\Agent\TFTF-blender\tools\nautica\unity_nautica_build.log")

cmd = [
    UNITY_EXE,
    "-batchmode",
    "-quit",
    "-projectPath", PROJ_DIR,
    "-executeMethod", "BuildNauticaInspectionScene.Build",
    "-logFile", str(LOG_FILE),
]

print("[*] Running Unity batchmode for Nautica vs Bumblebee inspection scene & renders...")
res = subprocess.run(cmd)
print(f"[*] Unity exited with code: {res.returncode}")

if LOG_FILE.exists():
    txt = LOG_FILE.read_text(encoding="utf-8", errors="replace")
    for line in txt.splitlines():
        if any(k in line for k in [
            "[Nautica]", "[Avatars]", "[AxisSpec]", "[BuildGraftedMesh]",
            "[FingerAudit]", "[ClipAudit]", "[VehClipAudit]", "[VehBoneAudit]",
            "[VehBoneWinner]", "[VehRebind]", "[PeakPose]", "[BakedVeh",
            "[✓]", "Error", "Exception", "Compilation failed", "CS0", "error CS"
        ]):
            print(" ", line)

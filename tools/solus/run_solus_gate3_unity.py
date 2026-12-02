import sys
import subprocess
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

UNITY_EXE = r"E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1\Editor\Unity.exe"
PROJ_DIR = r"E:\Agent\TFTF-blender\toolchain\unity_build_project"
LOG_FILE = Path(r"C:\Users\Xiangli496\.gemini\antigravity\brain\cbf11a6f-9833-4d21-b3d2-69df10dc8e61\scratch\unity_solus_gate3.log")

cmd = [
    UNITY_EXE,
    "-batchmode",
    "-quit",
    "-projectPath", PROJ_DIR,
    "-executeMethod", "BuildSolusInspectionScene.Build",
    "-logFile", str(LOG_FILE),
]
print("[*] Running Unity batchmode BuildSolusInspectionScene...")
res = subprocess.run(cmd)
print(f"[*] Unity exited with code: {res.returncode}")

if LOG_FILE.exists():
    txt = LOG_FILE.read_text(encoding="utf-8", errors="replace")
    for line in txt.splitlines():
        if any(k in line for k in ["[SolusPrime]", "[AxisSpec]", "[BuildGraftedMesh]", "[FingerAudit]", "[ClipAudit]", "[✓]", "Error", "Exception", "error CS"]):
            print(" ", line)
if res.returncode != 0:
    sys.exit(res.returncode)

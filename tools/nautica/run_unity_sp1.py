import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import subprocess
from pathlib import Path

UNITY_EXE = r"E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1\Editor\Unity.exe"
PROJ_DIR = r"E:\Agent\TFTF-blender\toolchain\unity_build_project"
method = sys.argv[1] if len(sys.argv) > 1 else "NauticaSp1Pipeline.SampleDonors"
log_file = Path(r"E:\Agent\TFTF-blender\tools\nautica\unity_sp1.log")

cmd = [
    UNITY_EXE,
    "-batchmode",
    "-quit",
    "-projectPath", PROJ_DIR,
    "-executeMethod", method,
    "-logFile", str(log_file),
]
print(f"[*] Running Unity: {method}")
res = subprocess.run(cmd)
print(f"[*] Unity exit code: {res.returncode}")
if log_file.exists():
    txt = log_file.read_text(encoding="utf-8", errors="replace")
    for line in txt.splitlines():
        if any(k in line for k in (
            "[NauticaSp1", "Error", "Exception", "error CS", "Compilation failed", "Exiting batchmode"
        )):
            print(" ", line)
sys.exit(res.returncode)

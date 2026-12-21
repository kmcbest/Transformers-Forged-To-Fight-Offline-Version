import shutil
import sys
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SRC_ZIP = Path(r"C:\tftf_nvme_cache\ShellProject\Assets\StreamingAssets\tftf_server.zip")
DST_ZIP = Path(r"E:\Agent\TFTF-upstream\build\TFTF-Revival-Win64\TFTF_Data\StreamingAssets\tftf_server.zip")
REPO_SRV = Path(r"E:\Agent\TFTF-upstream\Server")

UPDATES = {
    "responses/GET__bcg_getLoginData_museum.json": REPO_SRV / "responses/GET__bcg_getLoginData_museum.json",
    "data/stat_modifiers.json": REPO_SRV / "data/stat_modifiers.json",
    "data/stat_mod_appears.json": REPO_SRV / "data/stat_mod_appears.json",
    "data/bot_names.json": REPO_SRV / "data/bot_names.json",
    "data/bot_stats.json": REPO_SRV / "data/bot_stats.json",
    "data/ui_profiles.json": REPO_SRV / "data/ui_profiles.json",
    "data/museum_custom_strings.txt": REPO_SRV / "data/museum_custom_strings.txt",
}

tmp_zip = DST_ZIP.with_suffix(".zip.tmp")
with zipfile.ZipFile(SRC_ZIP, "r") as zin, zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zout:
    replaced = set()
    for item in zin.infolist():
        norm = item.filename.replace("\\", "/")
        matched_key = None
        for k in UPDATES:
            if norm == k or norm.endswith("/" + k):
                matched_key = k
                break
        if matched_key:
            zout.writestr(item.filename, UPDATES[matched_key].read_bytes())
            replaced.add(matched_key)
        else:
            zout.writestr(item, zin.read(item.filename))
    for k, p in UPDATES.items():
        if k not in replaced:
            zout.writestr(k, p.read_bytes())
            replaced.add(k)

shutil.move(str(tmp_zip), str(DST_ZIP))
print(f"OK: Updated {len(replaced)} files in {DST_ZIP}")

import shutil
import sys
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(r"E:\Agent\TFTF-upstream")
SERVER_DIR = REPO / "Server"
SHELL_ZIP = Path(r"C:\tftf_nvme_cache\ShellProject\Assets\StreamingAssets\tftf_server.zip")
WIN64_ZIP = REPO / r"build\TFTF-Revival-Win64\TFTF_Data\StreamingAssets\tftf_server.zip"
BASE_APK = Path(r"C:\tftf_nvme_cache\ShellProject\tftf-launcher-arm64-unity.apk")


def rebuild_server_zip(zip_path: Path) -> None:
    tmp = zip_path.with_suffix(".zip.tmp")
    with zipfile.ZipFile(zip_path, "r") as zin:
        old_entries = {}
        for info in zin.infolist():
            name = info.filename.replace("\\", "/")
            if not name.startswith("Server/"):
                # Drop any stray root entries like data/base_relics.json
                continue
            if name == "Server/data/custom_stories.json" or name.startswith("Server/data/stories_compiled/"):
                continue
            old_entries[name] = zin.read(info.filename)

    # Refresh all .lbl files and data/ + responses/ files from repo Server/
    for p in sorted(SERVER_DIR.glob("*.lbl")):
        old_entries[f"Server/{p.name}"] = p.read_bytes()
    for sub in ("data", "responses"):
        sub_dir = SERVER_DIR / sub
        if sub_dir.is_dir():
            for p in sorted(sub_dir.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(SERVER_DIR).as_posix()
                    old_entries[f"Server/{rel}"] = p.read_bytes()

    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for name in sorted(old_entries.keys()):
            zout.writestr(name, old_entries[name])

    tmp.replace(zip_path)

    # Hard verification
    with zipfile.ZipFile(zip_path, "r") as zchk:
        names = set(zchk.namelist())
        bad = [n for n in names if not n.startswith("Server/")]
        assert not bad, f"Unexpected non-Server entries: {bad}"
        for req in (
            "Server/fakeserver.lbl",
            "Server/raid_network.lbl",
            "Server/data/base_relics.json",
            "Server/data/base_sockets.json",
            "Server/data/base_active_template.json",
            "Server/data/base_placements.json",
            "Server/responses/_base_active.json",
        ):
            assert req in names, f"Missing required entry: {req}"
    print(f"OK: {zip_path} ({len(names)} entries, all under Server/)")


def patch_base_apk(apk_path: Path, server_zip: Path) -> None:
    tmp = apk_path.with_suffix(".apk.tmp")
    zip_bytes = server_zip.read_bytes()
    replaced = False
    with zipfile.ZipFile(apk_path, "r") as zin, zipfile.ZipFile(tmp, "w") as zout:
        for info in zin.infolist():
            if info.filename == "assets/tftf_server.zip":
                new_info = zipfile.ZipInfo("assets/tftf_server.zip")
                new_info.compress_type = zipfile.ZIP_STORED
                zout.writestr(new_info, zip_bytes)
                replaced = True
            else:
                zout.writestr(info, zin.read(info.filename))
    assert replaced, "assets/tftf_server.zip not found in base APK!"
    tmp.replace(apk_path)
    print(f"OK: patched assets/tftf_server.zip ({len(zip_bytes)} bytes) in {apk_path}")


def main() -> None:
    rebuild_server_zip(SHELL_ZIP)
    if WIN64_ZIP.parent.is_dir():
        shutil.copy2(SHELL_ZIP, WIN64_ZIP)
        print(f"OK: copied to {WIN64_ZIP}")
    patch_base_apk(BASE_APK, SHELL_ZIP)


if __name__ == "__main__":
    main()

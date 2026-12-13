import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import io
from pathlib import Path
import UnityPy

BUNDLE_PATH = Path("assets_redeco/sideswipe_cin_rotf.assetbundle")
TARGET_MB_PID = 4228534640897794890
EXPECTED_EXT_CAB = "CAB-ab43fd15c150476227e8346a96b20ca7"
MEGATRON_CIN_VICTORY_STAGE_PID = -3953366189556855135


def main():
    env = UnityPy.load(str(BUNDLE_PATH))
    patched = False

    for sf_name, sf in env.file.files.items():
        if not hasattr(sf, "externals"):
            continue
        stage_fid = None
        for idx, ext in enumerate(sf.externals, start=1):
            if EXPECTED_EXT_CAB in ext.path:
                stage_fid = idx
                break
        if stage_fid is None:
            continue

        obj = sf.objects.get(TARGET_MB_PID)
        if obj is None or obj.type.name != "MonoBehaviour":
            continue

        tt = obj.read_typetree()
        old_vsp = tt.get("VictoryStagePrefab")
        new_vsp = {"m_FileID": stage_fid, "m_PathID": MEGATRON_CIN_VICTORY_STAGE_PID}
        print(f"[*] Found Character Root MonoBehaviour PID={TARGET_MB_PID} in {sf_name}")
        print(f"    Before: VictoryStagePrefab = {old_vsp}")
        tt["VictoryStagePrefab"] = new_vsp
        obj.save_typetree(tt)
        print(f"    After:  VictoryStagePrefab = {new_vsp}")
        patched = True
        break

    if not patched:
        print("[ERROR] Target MonoBehaviour or stage external CAB not found!")
        sys.exit(1)

    print("[*] Saving bundle with two-stage LZ4 compression (packer='lz4')...")
    raw_saved = env.file.save(packer="none")
    env_reload = UnityPy.load(io.BytesIO(raw_saved))
    with open(BUNDLE_PATH, "wb") as f:
        f.write(env_reload.file.save(packer="lz4"))

    size_mb = BUNDLE_PATH.stat().st_size / (1024 * 1024)
    print(f"[+] Saved {BUNDLE_PATH} ({size_mb:.2f} MB)")

    # Verify reload
    env_v = UnityPy.load(str(BUNDLE_PATH))
    for sf_name, sf in env_v.file.files.items():
        if not hasattr(sf, "objects"):
            continue
        if TARGET_MB_PID in sf.objects:
            tt_v = sf.objects[TARGET_MB_PID].read_typetree()
            actual = tt_v.get("VictoryStagePrefab")
            assert actual == {"m_FileID": 8, "m_PathID": MEGATRON_CIN_VICTORY_STAGE_PID}, f"Mismatch: {actual}"
            print(f"[OK] Verified reload: VictoryStagePrefab = {actual} (CAB={EXPECTED_EXT_CAB})")
            return
    print("[ERROR] Verification failed!")
    sys.exit(1)


if __name__ == "__main__":
    main()

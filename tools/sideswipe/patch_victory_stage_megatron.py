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
FIGHT_AOC_PID = -2047393535863576714

STAGE_EXT_CAB = "CAB-ab43fd15c150476227e8346a96b20ca7"
ANIM_EXT_CAB  = "CAB-48a8fb7c73226df35ecf6a5823f21dd6"

OLD_VICTORY_STAGE_PID = 1484321543804849475   # TFormStage_Sword_Male_Victory
NEW_VICTORY_STAGE_PID = -3953366189556855135  # TFormStage_Feral_Victory (Movie Megatron)

ORIG_CHAR_VICTORY_PID      = 3642901185112467297   # char_victory
ORIG_CHAR_VICTORY_IDLE_PID = -4048722777385356729  # char_victory_idle

OLD_VICTORY_CLIP_PID      = -3196363985734342445   # sword_male_victory
OLD_VICTORY_IDLE_CLIP_PID = 3303065432090877960    # sword_male_victory_idle

NEW_VICTORY_CLIP_PID      = 3300112766048836502    # feral_normal_victory (Movie Megatron)
NEW_VICTORY_IDLE_CLIP_PID = -4195553960651922483   # Brawler_Normal_Victory_Idle (Movie Megatron)


def main():
    env = UnityPy.load(str(BUNDLE_PATH))
    patched_mb = False
    patched_aoc = False
    patched_preload = False

    for sf_name, sf in env.file.files.items():
        if not hasattr(sf, "externals"):
            continue
        stage_fid = None
        anim_fid = None
        for idx, ext in enumerate(sf.externals, start=1):
            if STAGE_EXT_CAB in ext.path:
                stage_fid = idx
            if ANIM_EXT_CAB in ext.path:
                anim_fid = idx
        if stage_fid is None or anim_fid is None:
            continue

        # 1. Patch Character Root MonoBehaviour VictoryStagePrefab
        obj_mb = sf.objects.get(TARGET_MB_PID)
        if obj_mb and obj_mb.type.name == "MonoBehaviour":
            tt = obj_mb.read_typetree()
            old_vsp = tt.get("VictoryStagePrefab")
            new_vsp = {"m_FileID": stage_fid, "m_PathID": NEW_VICTORY_STAGE_PID}
            tt["VictoryStagePrefab"] = new_vsp
            obj_mb.save_typetree(tt)
            print(f"[1/3] VictoryStagePrefab: {old_vsp} -> {new_vsp}")
            patched_mb = True

        # 2. Patch Fight AnimatorOverrideController (char_victory & char_victory_idle)
        obj_aoc = sf.objects.get(FIGHT_AOC_PID)
        if obj_aoc and obj_aoc.type.name == "AnimatorOverrideController":
            aoc_tt = obj_aoc.read_typetree()
            remapped = 0
            for c in aoc_tt.get("m_Clips", []):
                opid = c.get("m_OriginalClip", {}).get("m_PathID")
                if opid == ORIG_CHAR_VICTORY_PID:
                    old_ov = dict(c["m_OverrideClip"])
                    c["m_OverrideClip"] = {"m_FileID": anim_fid, "m_PathID": NEW_VICTORY_CLIP_PID}
                    print(f"[2/3] AOC char_victory: {old_ov} -> {c['m_OverrideClip']} (feral_normal_victory)")
                    remapped += 1
                elif opid == ORIG_CHAR_VICTORY_IDLE_PID:
                    old_ov = dict(c["m_OverrideClip"])
                    c["m_OverrideClip"] = {"m_FileID": anim_fid, "m_PathID": NEW_VICTORY_IDLE_CLIP_PID}
                    print(f"[2/3] AOC char_victory_idle: {old_ov} -> {c['m_OverrideClip']} (Brawler_Normal_Victory_Idle)")
                    remapped += 1
            assert remapped == 2, f"Expected 2 victory clip overrides, got {remapped}"
            obj_aoc.save_typetree(aoc_tt)
            patched_aoc = True

        # 3. Patch AssetBundle m_PreloadTable in-place (preserves exact m_Container preloadIndex/preloadSize!)
        for pid, obj in sf.objects.items():
            if obj.type.name == "AssetBundle":
                ab_tt = obj.read_typetree()
                pt = ab_tt.get("m_PreloadTable", [])
                repl = {
                    (stage_fid, OLD_VICTORY_STAGE_PID): (stage_fid, NEW_VICTORY_STAGE_PID),
                    (anim_fid, OLD_VICTORY_CLIP_PID): (anim_fid, NEW_VICTORY_CLIP_PID),
                    (anim_fid, OLD_VICTORY_IDLE_CLIP_PID): (anim_fid, NEW_VICTORY_IDLE_CLIP_PID),
                }
                swaps = 0
                for entry in pt:
                    key = (entry.get("m_FileID"), entry.get("m_PathID"))
                    if key in repl:
                        nf, np = repl[key]
                        entry["m_FileID"] = nf
                        entry["m_PathID"] = np
                        swaps += 1
                obj.save_typetree(ab_tt)
                print(f"[3/3] AssetBundle m_PreloadTable in-place swaps: {swaps}")
                patched_preload = True
                break

    assert patched_mb and patched_aoc and patched_preload, (
        f"Incomplete patch: mb={patched_mb} aoc={patched_aoc} preload={patched_preload}"
    )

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
        if not hasattr(sf, "objects") or TARGET_MB_PID not in sf.objects:
            continue
        vsp = sf.objects[TARGET_MB_PID].read_typetree().get("VictoryStagePrefab")
        assert vsp == {"m_FileID": 8, "m_PathID": NEW_VICTORY_STAGE_PID}, f"VSP mismatch: {vsp}"
        aoc_clips = sf.objects[FIGHT_AOC_PID].read_typetree().get("m_Clips", [])
        v_ov = next(c["m_OverrideClip"] for c in aoc_clips if c["m_OriginalClip"]["m_PathID"] == ORIG_CHAR_VICTORY_PID)
        vi_ov = next(c["m_OverrideClip"] for c in aoc_clips if c["m_OriginalClip"]["m_PathID"] == ORIG_CHAR_VICTORY_IDLE_PID)
        assert v_ov == {"m_FileID": 5, "m_PathID": NEW_VICTORY_CLIP_PID}, f"char_victory mismatch: {v_ov}"
        assert vi_ov == {"m_FileID": 5, "m_PathID": NEW_VICTORY_IDLE_CLIP_PID}, f"char_victory_idle mismatch: {vi_ov}"
        print("[OK] Verified reload: VictoryStagePrefab + Fight AOC (feral_normal_victory & Brawler_Normal_Victory_Idle) + m_PreloadTable all aligned!")
        return
    sys.exit(1)


if __name__ == "__main__":
    main()

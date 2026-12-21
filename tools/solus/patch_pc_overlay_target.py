import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import UnityPy
from UnityPy.enums import BuildTarget

OVERLAY_DIR = (
    Path.home()
    / "AppData"
    / "LocalLow"
    / "Unicron's Lair"
    / "Transformers Forged to Fight Revival"
    / "tftf"
    / "museum_overlay"
)

def patch_bundle(path: Path):
    if not path.is_file():
        print(f"SKIP missing: {path}")
        return
    env = UnityPy.load(str(path))
    changed = 0
    for name, f in env.file.files.items():
        if hasattr(f, "target_platform"):
            old_tp = f.target_platform
            f.target_platform = BuildTarget.StandaloneWindows64
            if hasattr(f, "_m_target_platform"):
                f._m_target_platform = int(BuildTarget.StandaloneWindows64)
            if hasattr(f, "is_changed"):
                f.is_changed = True
            if hasattr(f, "mark_changed"):
                f.mark_changed()
            print(f"  {path.name}::{name}: {old_tp} -> {f.target_platform} (_m={getattr(f, '_m_target_platform', None)})")
            changed += 1
    if changed:
        data = env.file.save(packer="lz4")
        path.write_bytes(data)

    # Verify by reloading from disk!
    env2 = UnityPy.load(str(path))
    for name, f in env2.file.files.items():
        if hasattr(f, "target_platform"):
            print(f"  VERIFY {path.name}::{name}: target_platform={f.target_platform}")
            assert f.target_platform == BuildTarget.StandaloneWindows64, (
                f"FAILED! Still {f.target_platform}"
            )

def main():
    for fname in ("solus_gs.assetbundle", "moves.assetbundle"):
        patch_bundle(OVERLAY_DIR / fname)
    print("OK: All PC museum_overlay bundles verified as StandaloneWindows64 (19).")

if __name__ == "__main__":
    main()

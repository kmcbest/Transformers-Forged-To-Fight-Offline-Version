#!/usr/bin/env python3
"""Build and sign offline APK for Transformers Forged to Fight.
Dynamically sets output APK name based on current git branch.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
BUILD_DIR.mkdir(exist_ok=True)
SSD_OUT_DIR = Path(r"C:\TFTF_blender_build_out")


def ensure_out_dir(build_dir: Path) -> Path:
    """Ensure build/out is an NTFS junction to C: SSD (C:\\TFTF_blender_build_out) to avoid HDD I/O bottlenecks."""
    out_link = build_dir / "out"
    if out_link.exists():
        resolved = out_link.resolve()
        # Already a junction/symlink pointing to another drive (e.g. C:\...)
        if resolved != out_link.absolute() or str(resolved).upper().startswith("C:"):
            resolved.mkdir(parents=True, exist_ok=True)
            return resolved
        # Regular folder on HDD: migrate small reusable assets (.tools, debug.keystore) to SSD and replace with junction
        if Path("C:/").exists():
            SSD_OUT_DIR.mkdir(parents=True, exist_ok=True)
            for item_name in (".tools", "debug.keystore"):
                src = out_link / item_name
                dst = SSD_OUT_DIR / item_name
                if src.exists() and not dst.exists():
                    shutil.move(str(src), str(dst))
            try:
                shutil.rmtree(out_link)
            except Exception as e:
                print(f"[!] Could not remove HDD build/out ({e}); using {out_link}")
                return out_link.resolve()
    if Path("C:/").exists() and not out_link.exists():
        SSD_OUT_DIR.mkdir(parents=True, exist_ok=True)
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(out_link), str(SSD_OUT_DIR)],
            capture_output=True, text=True,
        )
        if res.returncode == 0:
            print(f"[SSD Junction] Linked {out_link} -> {SSD_OUT_DIR}")
            return SSD_OUT_DIR
        print(f"[!] mklink /J failed ({res.stderr.strip()}); using local build/out")
    out_link.mkdir(parents=True, exist_ok=True)
    return out_link.resolve()


OUT_DIR = ensure_out_dir(BUILD_DIR)


def sync_tools_to_out(out_dir: Path, root: Path) -> tuple[Path, Path]:
    """Sync zipalign and apksigner (~2MB) to C: SSD out/.tools to ensure 100% silent, zero-HDD steps 4 & 5."""
    tools_dir = out_dir / ".tools"
    tools_dir.mkdir(exist_ok=True)
    (tools_dir / "lib").mkdir(exist_ok=True)

    candidates = [
        root / "toolchain" / "android-13",
        root / "toolchain" / "android-sdk" / "build-tools" / "34.0.0",
        root / "toolchain" / "android-sdk" / "build-tools" / "36.0.0",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "build-tools" / "34.0.0",
        Path("D:/Android/Sdk/build-tools/36.0.0"),
        Path(r"C:\TFTF_build_out\.tools"),
        tools_dir,
    ]
    src_bt = None
    for cand in candidates:
        if (cand / "zipalign.exe").exists() and (cand / "apksigner.bat").exists():
            src_bt = cand
            break
    if src_bt is None:
        found = list((root / "toolchain").glob("**/zipalign.exe"))
        if found:
            src_bt = found[0].parent
        else:
            raise FileNotFoundError("Could not find Android build-tools with zipalign.exe")

    if src_bt.resolve() != tools_dir.resolve():
        for fname in ["zipalign.exe", "apksigner.bat"]:
            sf = src_bt / fname
            df = tools_dir / fname
            if sf.exists() and (not df.exists() or df.stat().st_size != sf.stat().st_size):
                shutil.copy2(sf, df)

        sf_jar = src_bt / "lib" / "apksigner.jar"
        df_jar = tools_dir / "lib" / "apksigner.jar"
        if sf_jar.exists() and (not df_jar.exists() or df_jar.stat().st_size != sf_jar.stat().st_size):
            shutil.copy2(sf_jar, df_jar)

    zipalign = tools_dir / "zipalign.exe" if (tools_dir / "zipalign.exe").exists() else (src_bt / "zipalign.exe")
    apksigner = tools_dir / "apksigner.bat" if (tools_dir / "apksigner.bat").exists() else (src_bt / "apksigner.bat")
    return zipalign, apksigner


def get_git_branch() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        branch = res.stdout.strip().replace("/", "-")
        return branch if branch else "custom"
    except Exception:
        return "custom"


def main():
    parser = argparse.ArgumentParser(description="Build offline TFTF APK")
    parser.add_argument("--autotest", action="store_true", help="Build dedicated -DTFTF_AUTOTEST=1 self-test APK")
    parser.add_argument("--reuse-payload", action="store_true", help="Reuse cached build/payload_test.bin & build/classes3.dex if present")
    args = parser.parse_args()

    branch = get_git_branch()
    if args.autotest:
        output_apk_name = "Transformers-9.2-autotest.apk"
    elif branch == "redeco":
        output_apk_name = "Transformers-9.2-offline-redeco-edition.apk"
    else:
        output_apk_name = f'Transformers-9.2-offline-{branch}.apk'
    output_apk_path = OUT_DIR / output_apk_name
    print(f"=== Building {'AUTOTEST ' if args.autotest else ''}Offline APK for branch [{branch}] ===")
    print(f"OUT_DIR (resolved): {OUT_DIR}")
    print(f"Target APK: {output_apk_path}")

    # 1. Compile native hook
    hook_cmd = [sys.executable, "tools/build_hook.py"]
    if args.autotest:
        hook_cmd.append("--autotest")
    print(f"\n[1/5] Compiling {'libdothook-autotest.so' if args.autotest else 'libdothook.so'}...")
    subprocess.run(hook_cmd, check=True, cwd=ROOT)

    # 2. Export offline payload
    payload_bin = BUILD_DIR / "payload_test.bin"
    if args.reuse_payload and payload_bin.exists():
        print(f"\n[2/5] Reusing cached payload: {payload_bin}")
    else:
        print("\n[2/5] Regenerating responses and exporting offline payload...")
        subprocess.run([sys.executable, "Server/gamedata.py"], check=True, cwd=ROOT)
        subprocess.run([
            sys.executable, "Server/export_payload.py", "--out", str(payload_bin)
        ], check=True, cwd=ROOT)

    # 2.5. Build launcher DEX
    dex_path = BUILD_DIR / "classes3.dex"
    if args.reuse_payload and dex_path.exists():
        print(f"\n[2.5/5] Reusing cached launcher DEX: {dex_path}")
    else:
        print("\n[2.5/5] Building launcher DEX (classes3.dex)...")
        subprocess.run([
            sys.executable, "tools/build_launcher_dex.py", str(dex_path)
        ], check=True, cwd=ROOT)

    # 3. Build phone unsigned APK
    print("\n[3/5] Packaging unsigned APK...")
    base_apk = ROOT / "com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"
    unsigned_apk = OUT_DIR / "phone-unsigned.apk"
    patched_il2cpp = BUILD_DIR / "libil2cpp-arm64-patched.so"

    pack_cmd = [
        sys.executable, "Server/build_phone_apk.py",
        str(base_apk), str(unsigned_apk),
        "--scheme", "http",
        "--server-host", "127.0.0.1",
        "--server-port", "8080",
        "--bundle-server",
        "--payload-bin", str(payload_bin),
        "--patched-il2cpp", str(patched_il2cpp),
    ]
    if args.autotest:
        pack_cmd.extend(["--hook-path", str(ROOT / "tools" / "nativehook" / "libdothook-autotest.so")])
    subprocess.run(pack_cmd, check=True, cwd=ROOT)

    # Prepare tools and keystore on C: SSD to ensure 100% silent, zero-HDD steps 4 & 5
    zipalign, apksigner = sync_tools_to_out(OUT_DIR, ROOT)
    keystore = OUT_DIR / "debug.keystore"
    src_ks = BUILD_DIR / "debug.keystore"
    if src_ks.exists() and (not keystore.exists() or keystore.stat().st_size != src_ks.stat().st_size):
        shutil.copy2(src_ks, keystore)

    # 4. Zipalign
    print("\n[4/5] Aligning APK (zipalign)...")
    aligned_apk = OUT_DIR / "phone-aligned.apk"
    subprocess.run([
        str(zipalign), "-f", "-p", "4",
        str(unsigned_apk), str(aligned_apk)
    ], check=True, cwd=OUT_DIR)

    # 5. Sign with apksigner
    print("\n[5/5] Signing APK (apksigner)...")
    env = os.environ.copy()
    # Prioritize C: SSD JDK to prevent HDD random I/O during JVM startup
    jdk_candidates = [
        Path("C:/Program Files/Java/jdk-17"),
        Path("C:/Program Files/Microsoft/jdk-17.0.20.8-hotspot"),
        ROOT / "toolchain" / "jdk-21",
        ROOT / "toolchain" / "jdk-17",
    ]
    for cand in jdk_candidates:
        if cand.exists():
            env["JAVA_HOME"] = str(cand)
            env["PATH"] = f"{cand}\\bin;{env.get('PATH', '')}"
            break

    subprocess.run([
        str(apksigner), "sign",
        "--ks", str(keystore),
        "--ks-pass", "pass:android",
        "--out", str(output_apk_path),
        str(aligned_apk)
    ], check=True, cwd=OUT_DIR, env=env)

    # 6. Clean up temporary unsigned and aligned APKs
    print("\n[6/6] Cleaning up temporary APK files...")
    unsigned_apk.unlink(missing_ok=True)
    aligned_apk.unlink(missing_ok=True)
    for p in OUT_DIR.glob("*unsigned*.apk"):
        p.unlink(missing_ok=True)
    for p in OUT_DIR.glob("*aligned*.apk"):
        p.unlink(missing_ok=True)
    for p in BUILD_DIR.glob("*unsigned*.apk"):
        p.unlink(missing_ok=True)
    for p in BUILD_DIR.glob("*aligned*.apk"):
        p.unlink(missing_ok=True)

    print(f"\n[OK] Successfully generated: {output_apk_path} ({output_apk_path.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == '__main__':
    main()

# UTF-8
import os
import sys
import subprocess
import shutil
import zipfile
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

def main():
    print("=== Packaging Perfect Darabat Launcher 0.7.3 APK (Image 2 Authentic Studio Lighting) ===")
    
    build_dir = Path(r"D:\Agent\tftf-darabat\build")
    src_apk = build_dir / "unicronslair_base.apk"
    server_zip = build_dir / "tftf_server.zip"
    
    # Toolchain paths
    zipalign_exe = Path(r"D:\Agent\tftf\toolchain\android-13\zipalign.exe")
    apksigner_bat = Path(r"D:\Agent\tftf\toolchain\android-13\apksigner.bat")
    keystore = Path(r"D:\Agent\tftf\build\debug.keystore")
    java_home = Path(r"D:\Agent\tftf\toolchain\jdk-17")
    
    # Output paths
    temp_unsigned = build_dir / "temp_unsigned_studio.apk"
    temp_aligned = build_dir / "temp_aligned_studio.apk"
    final_apk = build_dir / "tftf-revival-launcher-latest.apk"
    
    for p in [src_apk, server_zip, zipalign_exe, apksigner_bat, keystore]:
        if not p.exists():
            print(f"ERROR: Missing prerequisite: {p}")
            sys.exit(1)
            
    with zipfile.ZipFile(src_apk, "r") as zin:
        raw_il2cpp = zin.read("lib/arm64-v8a/libil2cpp.so")
        
    so_data = bytearray(raw_il2cpp)
    
    arm64_ret = bytes.fromhex("c0 03 5f d6")
    mov_zero_nop = bytes.fromhex("0a 00 80 52 1f 20 03 d5")
    branch_continue = bytes.fromhex("80 1d 01 37")

    patches = [
        ("EnsureSun (No 2.8x sun blast)", 0x1E5D860, bytes.fromhex("ff 43 01 d1"), arm64_ret),
        ("AimSun (No artificial directional light override)", 0x1E5F910, bytes.fromhex("ff 03 03 d1"), arm64_ret),
        ("TftfBloom.Amount (Zero bloom glow)", 0x1E5D278, bytes.fromhex("aa 99 99 52 8a f1 a7 72"), mov_zero_nop),
        ("SwapPbr (Protect Hidden/PBR from swap)", 0x1E61D38, bytes.fromhex("20 02 00 37"), branch_continue),
        ("SetupHipShadow (No crotch shadow card)", 0xF871C8, bytes.fromhex("ff 43 02 d1"), arm64_ret),
        ("TftfMaterialFixer.Update (No GC frame spikes)", 0x1E70B34, bytes.fromhex("f4 4f be a9"), arm64_ret),
    ]

    for name, off, orig, rep in patches:
        cur = so_data[off : off + len(orig)]
        if cur != orig and cur != rep:
            print(f"ERROR on {name} at 0x{off:X}! Expected {orig.hex()}, got {cur.hex()}")
            sys.exit(1)
        so_data[off : off + len(rep)] = rep
        print(f"  [APPLIED] {name}")
        
    server_data = server_zip.read_bytes()
    
    # Pack into APK
    if temp_unsigned.exists():
        temp_unsigned.unlink()
    if temp_aligned.exists():
        temp_aligned.unlink()
    if final_apk.exists():
        final_apk.unlink()
        
    print("\n--- Writing unsigned APK ---")
    with zipfile.ZipFile(src_apk, "r") as zin, zipfile.ZipFile(temp_unsigned, "w") as zout:
        for item in zin.infolist():
            if item.filename.startswith("META-INF/") and (
                item.filename.endswith(".SF") or item.filename.endswith(".RSA") or item.filename.endswith(".MF")
            ):
                continue
            if item.filename == "lib/arm64-v8a/libil2cpp.so":
                print("  Writing patched lib/arm64-v8a/libil2cpp.so...")
                zout.writestr(item.filename, so_data, compress_type=zipfile.ZIP_DEFLATED)
            elif item.filename == "assets/tftf_server.zip":
                print("  Writing updated assets/tftf_server.zip...")
                zout.writestr(item.filename, server_data, compress_type=zipfile.ZIP_STORED)
            else:
                data = zin.read(item.filename)
                zout.writestr(item, data)
                
    print(f"Unsigned APK created: {temp_unsigned.stat().st_size} bytes")
    
    # Zipalign
    print("\n--- Running zipalign ---")
    subprocess.run([str(zipalign_exe), "-f", "-p", "4", str(temp_unsigned), str(temp_aligned)], check=True)
    print(f"Aligned APK created: {temp_aligned.stat().st_size} bytes")
    
    # Apksigner
    print("\n--- Signing APK with apksigner ---")
    env = os.environ.copy()
    env["JAVA_HOME"] = str(java_home)
    env["PATH"] = f"{java_home / 'bin'};{env.get('PATH', '')}"

    cmd_sign = [
        str(apksigner_bat), "sign",
        "--ks", str(keystore),
        "--ks-pass", "pass:android",
        "--out", str(final_apk),
        str(temp_aligned)
    ]
    subprocess.run(cmd_sign, env=env, check=True)
    print(f"Signed APK created: {final_apk} ({final_apk.stat().st_size} bytes)")
    
    temp_unsigned.unlink(missing_ok=True)
    temp_aligned.unlink(missing_ok=True)
    
    print("\n=================================================================")
    print("=== STUDIO-LIGHTING AUTHENTIC 0.7.3 LAUNCHER APK READY! ===")
    print(f"Path: {final_apk}")
    print("=================================================================")

if __name__ == "__main__":
    main()

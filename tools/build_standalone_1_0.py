#!/usr/bin/env python3
"""Package Darabat Launcher 1.0 ARM64 APK + pre-converted offline assets into a standalone all-in-one APK."""
import argparse
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent
PAYLOAD_DIR = REPO / "build" / "standalone_work" / "output"
_NVME_CACHE = Path(r"C:\tftf_nvme_cache")
WORK = (
    Path(os.environ["TFTF_STANDALONE_WORK"])
    if os.environ.get("TFTF_STANDALONE_WORK")
    else (_NVME_CACHE / "standalone_work" if _NVME_CACHE.exists() else (REPO / "build" / "standalone_work"))
)
def _first_existing(*candidates) -> Path:
    for p in candidates:
        if p is not None and p.exists():
            return p
    return next(p for p in candidates if p is not None)


BASE_APK = _first_existing(
    Path(os.environ["TFTF_BASE_APK"]) if os.environ.get("TFTF_BASE_APK") else None,
    REPO / "build" / "mono310" / "ShellProject" / "tftf-launcher-arm64-unity.apk",
    Path(r"d:\DLS\tftf-revival-launcher-1.0-arm64-release.apk"),
)
OUT_APK = Path(os.environ["TFTF_OUT_APK"]) if os.environ.get("TFTF_OUT_APK") else (REPO / "build" / "tftf-revival-1.0-standalone-arm64.apk")
OLD_PKG = "unicronslair.bigrobot"
NEW_PKG = "com.tftf.revival"
BETA_PKG = "com.tftf.revival.beta"
IS_BETA = False
IS_UNIVERSAL = False
BETA_ONLY_BOTS = ("novastar_gs", "springer_gs", "shadowstriker_gs")
DEFAULT_APP_LABEL = "Transformers Forged to Fight Revival"
APP_LABEL = ""
ICON_OVERRIDE: Path = None


def _first_existing_sdk(*candidates) -> Path:
    for p in candidates:
        if p is not None and (p / "platforms").exists() and any((p / "platforms").glob("android-*/android.jar")) and (p / "build-tools").exists():
            return p
    return _first_existing(*candidates)


JDK_BIN = _first_existing(
    (Path(os.environ["JAVA_HOME"]) / "bin") if os.environ.get("JAVA_HOME") else None,
    Path(r"C:\Program Files\Java\jdk-17\bin"),
    Path(r"E:\Agent\TFTF\toolchain\jdk-21\bin"),
    Path(r"d:\Agent\tftf\toolchain\jdk-17\bin"),
)
ANDROID_SDK = _first_existing_sdk(
    Path(os.environ["ANDROID_HOME"]) if os.environ.get("ANDROID_HOME") else None,
    Path(r"E:\Agent\TFTF\toolchain\android-sdk"),
    Path.home() / "AppData" / "Local" / "Android" / "Sdk",
)
ANDROID_JAR = _first_existing(
    ANDROID_SDK / "platforms" / "android-35" / "android.jar",
    ANDROID_SDK / "platforms" / "android-34" / "android.jar",
    *sorted((ANDROID_SDK / "platforms").glob("android-*/android.jar"), reverse=True),
)
UNITY_ROOT = _first_existing(
    Path(os.environ["UNITY_2020_ROOT"]) if os.environ.get("UNITY_2020_ROOT") else None,
    Path(r"E:\Agent\TFTF-blender\toolchain\Unity_2020.3.31f1"),
    Path(r"d:\Agent\tftf\toolchain\Unity_2020.3.31f1"),
)
UNITY_CLASSES_JAR = (
    UNITY_ROOT / "Editor" / "Data" / "PlaybackEngines" / "AndroidPlayer" / "Variations" / "il2cpp" / "Release" / "Classes" / "classes.jar"
)
BUILD_TOOLS = _first_existing(
    ANDROID_SDK / "build-tools" / "34.0.0",
    ANDROID_SDK / "build-tools" / "36.0.0",
)
KEYSTORE = _first_existing(
    Path(os.environ["TFTF_KEYSTORE"]) if os.environ.get("TFTF_KEYSTORE") else None,
    REPO / "tools" / "standalone" / "debug.keystore",
    Path.home() / ".android" / "debug.keystore",
)

STORED_EXTS = {".wad", ".bundle", ".assetbundle", ".so", ".arsc", ".ogg", ".mp3", ".wav", ".png", ".jpg"}


def run(cmd):
    print(">", " ".join(str(c) for c in cmd))
    subprocess.check_call([str(c) for c in cmd])


def ensure_keystore():
    if KEYSTORE.exists():
        return
    KEYSTORE.parent.mkdir(parents=True, exist_ok=True)
    run([
        JDK_BIN / "keytool.exe", "-genkey", "-v",
        "-keystore", KEYSTORE,
        "-storepass", "android", "-keypass", "android",
        "-alias", "androiddebugkey",
        "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
        "-dname", "CN=Android Debug,O=Android,C=US",
    ])


def compile_dex() -> Path:
    java_root = REPO / "tools" / "standalone" / "java"
    java_srcs = sorted(java_root.rglob("*.java"))
    classes_dir = WORK / "java_classes"
    dex_out = WORK / "dex_out"
    shutil.rmtree(classes_dir, ignore_errors=True)
    shutil.rmtree(dex_out, ignore_errors=True)
    classes_dir.mkdir(parents=True)
    dex_out.mkdir(parents=True)

    cp = f"{ANDROID_JAR};{UNITY_CLASSES_JAR}"
    run([
        JDK_BIN / "javac.exe",
        "--release", "8",
        "-encoding", "UTF-8",
        "-cp", cp,
        "-d", classes_dir,
        *java_srcs,
    ])

    class_files = sorted(classes_dir.rglob("*.class"))
    run([
        BUILD_TOOLS / "d8.bat",
        "--min-api", "21",
        "--lib", ANDROID_JAR,
        "--lib", UNITY_CLASSES_JAR,
        "--output", dex_out,
        *class_files,
    ])
    dex_file = dex_out / "classes.dex"
    if not dex_file.exists():
        raise FileNotFoundError(f"d8 did not produce {dex_file}")
    print(f"Compiled new classes.dex ({dex_file.stat().st_size} bytes)")
    return dex_file


def _read_utf8_len(buf: bytes, pos: int):
    v = buf[pos]
    if v & 0x80:
        return ((v & 0x7F) << 8) | buf[pos + 1], pos + 2
    return v, pos + 1


def _encode_utf8_len(val: int) -> bytes:
    if val >= 0x80:
        return bytes([0x80 | ((val >> 8) & 0x7F), val & 0xFF])
    return bytes([val])


def _read_utf16_len(buf: bytes, pos: int):
    v = struct.unpack_from("<H", buf, pos)[0]
    if v & 0x8000:
        lo = struct.unpack_from("<H", buf, pos + 2)[0]
        return ((v & 0x7FFF) << 16) | lo, pos + 4
    return v, pos + 2


def _encode_utf16_len(val: int) -> bytes:
    if val >= 0x8000:
        return struct.pack("<HH", 0x8000 | ((val >> 16) & 0x7FFF), val & 0xFFFF)
    return struct.pack("<H", val)


def patch_axml_package(data: bytes, old_pkg: str, new_pkg: str) -> bytes:
    """Safely replace package string inside binary AndroidManifest.xml string pool."""
    xml_type, xml_hdr, xml_size = struct.unpack_from("<HHI", data, 0)
    if xml_type != 0x0003:
        raise ValueError(f"Not binary AXML (type=0x{xml_type:04x})")

    sp_off = xml_hdr
    sp_type, sp_hdr, sp_size = struct.unpack_from("<HHI", data, sp_off)
    if sp_type != 0x0001:
        raise ValueError(f"Expected string pool chunk (type=0x{sp_type:04x})")

    string_count, style_count, flags, strings_start, styles_start = struct.unpack_from("<IIIII", data, sp_off + 8)
    is_utf8 = bool(flags & 0x100)

    offsets_base = sp_off + sp_hdr
    offsets = list(struct.unpack_from(f"<{string_count}I", data, offsets_base))
    style_offsets_bytes = data[offsets_base + string_count * 4 : sp_off + strings_start]

    str_data_base = sp_off + strings_start
    styles_data_bytes = data[sp_off + styles_start : sp_off + sp_size] if styles_start != 0 else b""
    rest_of_xml = data[sp_off + sp_size :]

    new_offsets = []
    new_str_blob = bytearray()
    replaced = 0

    for off in offsets:
        pos = str_data_base + off
        if is_utf8:
            _char_len, pos = _read_utf8_len(data, pos)
            byte_len, pos = _read_utf8_len(data, pos)
            s = data[pos : pos + byte_len].decode("utf-8")
        else:
            char_len, pos = _read_utf16_len(data, pos)
            s = data[pos : pos + char_len * 2].decode("utf-16-le")

        if s == old_pkg:
            s = new_pkg
            replaced += 1

        new_offsets.append(len(new_str_blob))
        if is_utf8:
            utf8_b = s.encode("utf-8")
            new_str_blob += _encode_utf8_len(len(s))
            new_str_blob += _encode_utf8_len(len(utf8_b))
            new_str_blob += utf8_b + b"\x00"
        else:
            utf16_b = s.encode("utf-16-le")
            new_str_blob += _encode_utf16_len(len(utf16_b) // 2)
            new_str_blob += utf16_b + b"\x00\x00"

    while len(new_str_blob) % 4 != 0:
        new_str_blob.append(0)

    new_styles_start = (strings_start + len(new_str_blob)) if styles_start != 0 else 0
    new_sp_size = strings_start + len(new_str_blob) + len(styles_data_bytes)
    delta = new_sp_size - sp_size
    new_xml_size = xml_size + delta

    out = bytearray()
    out += struct.pack("<HHI", xml_type, xml_hdr, new_xml_size)
    out += data[8:sp_off]
    out += struct.pack("<HHI", sp_type, sp_hdr, new_sp_size)
    out += struct.pack("<IIIII", string_count, style_count, flags, strings_start, new_styles_start)
    out += data[sp_off + 28 : offsets_base]
    out += struct.pack(f"<{string_count}I", *new_offsets)
    out += style_offsets_bytes
    out += new_str_blob
    out += styles_data_bytes
    out += rest_of_xml

    if replaced == 0:
        raise RuntimeError(f"Did not find '{old_pkg}' in AndroidManifest.xml string pool")
    print(f"Patched AndroidManifest.xml: '{old_pkg}' -> '{new_pkg}' ({replaced} pool entries, size delta={delta:+d})")
    return bytes(out)


def patch_arsc_package(data: bytes, old_pkg: str, new_pkg: str) -> bytes:
    """Replace fixed 256-byte UTF-16LE ResTable_package.name inside resources.arsc."""
    old_b = old_pkg.encode("utf-16-le").ljust(256, b"\x00")
    new_b = new_pkg.encode("utf-16-le").ljust(256, b"\x00")
    if len(old_b) != 256 or len(new_b) != 256:
        raise ValueError("Package name too long for ResTable_package")
    count = data.count(old_b)
    if count == 0:
        raise RuntimeError(f"Did not find '{old_pkg}' in resources.arsc")
    print(f"Patched resources.arsc: '{old_pkg}' -> '{new_pkg}' ({count} ResTable_package entries)")
    return data.replace(old_b, new_b)


def patch_arsc_app_label(data: bytes, old_label: str, new_label: str) -> bytes:
    """Safely replace app_name string inside resources.arsc global string pool."""
    tbl_type, tbl_hdr, tbl_size, pkg_cnt = struct.unpack_from("<HHII", data, 0)
    if tbl_type != 0x0002:
        raise ValueError(f"Not binary ARSC (type=0x{tbl_type:04x})")
    sp_off = tbl_hdr
    sp_type, sp_hdr, sp_size = struct.unpack_from("<HHI", data, sp_off)
    if sp_type != 0x0001:
        raise ValueError(f"Expected ARSC string pool chunk (type=0x{sp_type:04x})")
    string_count, style_count, flags, strings_start, styles_start = struct.unpack_from("<IIIII", data, sp_off + 8)
    is_utf8 = bool(flags & 0x100)
    offsets_base = sp_off + sp_hdr
    offsets = list(struct.unpack_from(f"<{string_count}I", data, offsets_base))
    style_offsets_bytes = data[offsets_base + string_count * 4 : sp_off + strings_start]
    str_data_base = sp_off + strings_start
    styles_data_bytes = data[sp_off + styles_start : sp_off + sp_size] if styles_start != 0 else b""
    rest_of_arsc = data[sp_off + sp_size :]

    new_offsets = []
    new_str_blob = bytearray()
    replaced = 0
    for off in offsets:
        pos = str_data_base + off
        if is_utf8:
            _char_len, pos = _read_utf8_len(data, pos)
            byte_len, pos = _read_utf8_len(data, pos)
            s = data[pos : pos + byte_len].decode("utf-8")
        else:
            char_len, pos = _read_utf16_len(data, pos)
            s = data[pos : pos + char_len * 2].decode("utf-16-le")
        if s == old_label:
            s = new_label
            replaced += 1
        new_offsets.append(len(new_str_blob))
        if is_utf8:
            utf8_b = s.encode("utf-8")
            new_str_blob += _encode_utf8_len(len(s))
            new_str_blob += _encode_utf8_len(len(utf8_b))
            new_str_blob += utf8_b + b"\x00"
        else:
            utf16_b = s.encode("utf-16-le")
            new_str_blob += _encode_utf16_len(len(utf16_b) // 2)
            new_str_blob += utf16_b + b"\x00\x00"

    while len(new_str_blob) % 4 != 0:
        new_str_blob.append(0)
    new_styles_start = (strings_start + len(new_str_blob)) if styles_start != 0 else 0
    new_sp_size = strings_start + len(new_str_blob) + len(styles_data_bytes)
    delta = new_sp_size - sp_size
    new_tbl_size = tbl_size + delta

    out = bytearray()
    out += struct.pack("<HHII", tbl_type, tbl_hdr, new_tbl_size, pkg_cnt)
    out += struct.pack("<HHI", sp_type, sp_hdr, new_sp_size)
    out += struct.pack("<IIIII", string_count, style_count, flags, strings_start, new_styles_start)
    out += data[sp_off + 28 : offsets_base]
    out += struct.pack(f"<{string_count}I", *new_offsets)
    out += style_offsets_bytes
    out += new_str_blob
    out += styles_data_bytes
    out += rest_of_arsc
    if replaced == 0:
        print(f"WARN: app label '{old_label}' not found in resources.arsc")
    else:
        print(f"Patched resources.arsc app_name: '{old_label}' -> '{new_label}' ({replaced} entries, delta={delta:+d})")
    return bytes(out)


def render_override_icon(orig_png: bytes, icon_path: Path) -> bytes:
    """Resize custom icon PNG to match the target mipmap slot size on a dark cyber backdrop."""
    from PIL import Image
    with Image.open(io.BytesIO(orig_png)) as orig:
        w, h = orig.size
    with Image.open(icon_path).convert("RGBA") as src:
        canvas = Image.new("RGBA", (w, h), (18, 16, 36, 255))
        pad = max(2, int(min(w, h) * 0.08))
        avail = max(1, min(w, h) - pad * 2)
        src.thumbnail((avail, avail), Image.LANCZOS)
        ox = (w - src.width) // 2
        oy = (h - src.height) // 2
        canvas.alpha_composite(src, (ox, oy))
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        return buf.getvalue()


def patch_il2cpp_120fps(data: bytes) -> bytes:
    """Patch UnityEngine.Application.set_targetFrameRate(int) tail-call arg to 120 FPS.

    Verified from 1.0 arm64 dump.cs (RVA 0x19C9338):
      0x19C936C: 2a1303e0  mov w0, w19  ->  52800f00  mov w0, #120
    """
    off = 0x19C936C
    orig_insn = b"\xe0\x03\x13\x2a"  # mov w0, w19
    new_insn = b"\x00\x0f\x80\x52"   # mov w0, #120
    if len(data) <= off + 4 or data[off : off + 4] != orig_insn:
        print("WARN: libil2cpp.so offset 0x19C936C did not match expected mov w0, w19; skipping 120 FPS patch")
        return data
    buf = bytearray(data)
    buf[off : off + 4] = new_insn
    print("Patched libil2cpp.so @ 0x19C936C: Application.set_targetFrameRate -> 120 FPS")
    return bytes(buf)


def _is_beta_only_name(name: str) -> bool:
    low = name.lower()
    return any(b in low for b in BETA_ONLY_BOTS)


def _filter_release_server_json(rel: str, raw: bytes) -> bytes:
    """In non-beta release builds, strip BETA_ONLY_BOTS from museum login & kitbash JSON in-memory."""
    if IS_BETA:
        return raw
    if rel == "responses/GET__bcg_getLoginData_museum.json":
        data = json.loads(raw.decode("utf-8"))
        res = data.get("result", data)
        removed = 0
        for sec in ("blueprints", "characters", "bot_roster", "heroes"):
            d = res.get(sec)
            if isinstance(d, dict):
                for k in [k for k in list(d.keys()) if _is_beta_only_name(k)]:
                    del d[k]
                    removed += 1
            elif isinstance(d, list):
                before = len(d)
                res[sec] = [
                    item for item in d
                    if not (isinstance(item, dict) and _is_beta_only_name(str(item.get("id") or item.get("bid") or item.get("m") or "")))
                ]
                removed += before - len(res[sec])
        print(f"Release filter: stripped {removed} beta-only bot entries from {rel}")
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if rel in ("data/runtime_kitbash.json", "data/bot_stats.json", "data/bot_names.json", "data/ui_profiles.json"):
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict):
            removed = 0
            for k in [k for k in list(data.keys()) if _is_beta_only_name(k)]:
                del data[k]
                removed += 1
            if removed:
                print(f"Release filter: stripped {removed} beta-only entries from {rel}")
        return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    return raw


def build_fresh_server_zip() -> bytes:
    """Build a fresh tftf_server.zip from REPO/Server so server edits never go stale."""
    server_dir = REPO / "Server"
    buf = io.BytesIO()
    n = 0
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(server_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(server_dir).as_posix()
            top = rel.split("/", 1)[0]
            if top in ("logs", "__pycache__", ".pytest_cache"):
                continue
            if "/" not in rel:
                if p.name.startswith("test_") or p.suffix != ".json":
                    continue
            elif top not in ("data", "responses", "fixtures"):
                continue
            if not IS_BETA and rel in (
                "responses/GET__bcg_getLoginData_museum.json",
                "data/runtime_kitbash.json",
                "data/bot_stats.json",
                "data/bot_names.json",
                "data/ui_profiles.json",
            ):
                filtered = _filter_release_server_json(rel, p.read_bytes())
                zf.writestr(f"Server/{rel}", filtered, compress_type=zipfile.ZIP_DEFLATED)
            else:
                zf.write(p, f"Server/{rel}", compress_type=zipfile.ZIP_DEFLATED)
            n += 1
    data = buf.getvalue()
    print(f"Built fresh assets/tftf_server.zip from REPO/Server ({n} files, {len(data) / 1024:.1f} KB)")
    return data


def build_apk(new_dex: Path):
    t0 = time.time()
    WORK.mkdir(parents=True, exist_ok=True)
    OUT_APK.parent.mkdir(parents=True, exist_ok=True)
    unsigned_apk = WORK / "unsigned.apk"
    aligned_apk = WORK / "aligned.apk"
    signed_apk = WORK / "signed.apk"
    for p in (unsigned_apk, aligned_apk, signed_apk, OUT_APK):
        if p.exists():
            p.unlink()

    payload_tftf = PAYLOAD_DIR / "tftf"
    payload_odr = PAYLOAD_DIR / "odr_cache"

    print(f"Packing base 1.0 APK + embedded payload (scratch={WORK})...")
    with zipfile.ZipFile(BASE_APK, "r") as zin, zipfile.ZipFile(unsigned_apk, "w", allowZip64=True) as zout:
        # 1. Write new classes.dex first (overrides com.unity3d.player.UnityPlayerActivity)
        zi = zipfile.ZipInfo("classes.dex", (2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zout.writestr(zi, new_dex.read_bytes())

        go_server_so = REPO / "build" / "go_server" / "android-arm64" / "libtftf_server.so"
        go_server_armv7_so = REPO / "build" / "go_server" / "android-armv7" / "libtftf_server.so"
        go_server_x64_so = REPO / "build" / "go_server" / "android-x64" / "libtftf_server_x64.so"
        has_armv7 = any(n.startswith("lib/armeabi-v7a/") for n in zin.namelist())
        if IS_UNIVERSAL and not has_armv7:
            raise RuntimeError(
                f"--universal requested, but base APK {BASE_APK} has no lib/armeabi-v7a/ entries. "
                "Build Unity with TFTF_ANDROID_ABI=universal first."
            )
        if has_armv7 and not go_server_armv7_so.is_file():
            raise RuntimeError(
                f"Base APK contains lib/armeabi-v7a/, but {go_server_armv7_so} is missing. "
                "Run `python tools/build_go_server.py` first."
            )

        # 1b. Guard against Unity 2020.3 multi-arch IL2CPP stale global-metadata.dat bug:
        # verify the APK's global-metadata.dat matches the freshly linked libil2cpp.so cache.
        fresh_metadata_bytes = None
        proj_root = BASE_APK.parent
        il2cpp_cache_root = proj_root / "Library" / "Il2cppBuildCache" / "Android"
        if il2cpp_cache_root.is_dir():
            apk_arm64_so = zin.read("lib/arm64-v8a/libil2cpp.so") if "lib/arm64-v8a/libil2cpp.so" in zin.namelist() else None
            apk_armv7_so = zin.read("lib/armeabi-v7a/libil2cpp.so") if "lib/armeabi-v7a/libil2cpp.so" in zin.namelist() else None
            for arch, apk_so in (("arm64-v8a", apk_arm64_so), ("armeabi-v7a", apk_armv7_so)):
                if not apk_so:
                    continue
                cached_so = il2cpp_cache_root / arch / "Native" / arch / "libil2cpp.so"
                cached_md = il2cpp_cache_root / arch / "Native" / arch / "Data" / "Metadata" / "global-metadata.dat"
                if cached_so.is_file() and cached_md.is_file() and cached_so.read_bytes() == apk_so:
                    fresh_metadata_bytes = cached_md.read_bytes()
                    break

        # 2. Copy all entries from base 1.0 APK (rename original classes.dex -> classes2.dex, patch AndroidManifest.xml, strip META-INF/)
        for item in zin.infolist():
            name = item.filename
            if name.startswith("META-INF/"):
                continue
            if name == "lib/arm64-v8a/libtftf_server.so" and go_server_so.is_file():
                continue
            if name == "lib/arm64-v8a/libtftf_server_x64.so" and go_server_x64_so.is_file():
                continue
            if name in ("lib/armeabi-v7a/liblegible.so", "lib/armeabi-v7a/libtftf_server.so") and has_armv7:
                continue
            target_name = "classes2.dex" if name == "classes.dex" else name
            data = zin.read(name)
            if name == "lib/arm64-v8a/liblegible.so":
                continue
            elif name == "assets/bin/Data/Managed/Metadata/global-metadata.dat" and fresh_metadata_bytes is not None and data != fresh_metadata_bytes:
                print(
                    f"FIXED stale global-metadata.dat from Unity multi-arch cache: "
                    f"{len(data)}B -> {len(fresh_metadata_bytes)}B"
                )
                data = fresh_metadata_bytes
            elif name == "AndroidManifest.xml":
                data = patch_axml_package(data, OLD_PKG, NEW_PKG)
            elif name == "resources.arsc":
                data = patch_arsc_package(data, OLD_PKG, NEW_PKG)
                if APP_LABEL:
                    data = patch_arsc_app_label(data, DEFAULT_APP_LABEL, APP_LABEL)
            elif ICON_OVERRIDE and ICON_OVERRIDE.is_file() and name.startswith("res/mipmap-") and name.endswith("/app_icon.png"):
                data = render_override_icon(data, ICON_OVERRIDE)
            elif name == "lib/arm64-v8a/libil2cpp.so":
                data = patch_il2cpp_120fps(data)
            elif name == "assets/tftf_server.zip":
                data = build_fresh_server_zip()
            out_info = zipfile.ZipInfo(target_name, item.date_time)
            out_info.compress_type = item.compress_type
            out_info.external_attr = item.external_attr
            zout.writestr(out_info, data)

        # 2b. Embed Go server binaries (STORED under lib/<abi>/ for Android 11+ page alignment; no lib/x86_64/ dir).
        # Stage 4: Go binary replaces liblegible.so in-place (zero Legible shipped, zero Unity rebuild needed).
        server_bins = [
            (go_server_so, "lib/arm64-v8a/liblegible.so"),
            (go_server_x64_so, "lib/arm64-v8a/libtftf_server_x64.so"),
        ]
        if has_armv7:
            server_bins.append((go_server_armv7_so, "lib/armeabi-v7a/liblegible.so"))
        for src_so, arc_name in server_bins:
            if src_so.is_file():
                so_info = zipfile.ZipInfo(arc_name, (2026, 1, 1, 0, 0, 0))
                so_info.compress_type = zipfile.ZIP_STORED
                so_info.external_attr = 0o100755 << 16
                zout.writestr(so_info, src_so.read_bytes())
                print(f"Embedded Go server binary: {arc_name} ({src_so.stat().st_size / 1048576:.2f} MB)")
            else:
                print(f"INFO: Go server binary not found at {src_so}")

        # 3. Embed pre-converted tftf/ payload
        arena_pack_root_early = Path(os.environ.get("TFTF_ARENA_PACK_SRC", r"E:\Agent\TFTF\extracted_apk\assets\assetpack"))
        karnak_920_path = arena_pack_root_early / "karnak" / "karnak_merged.assetbundle"
        count = 0
        for p in sorted(payload_tftf.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(payload_tftf).as_posix()
            arcname = f"assets/tftf_payload/tftf/{rel}"
            src_file = p
            if rel == "base/assets/karnak/karnak_merged.assetbundle" and karnak_920_path.is_file():
                src_file = karnak_920_path
                print(f"Replaced legacy 3.1.0 base/assets/karnak/karnak_merged.assetbundle with 9.2.0 ({src_file.stat().st_size / 1048576:.2f} MB)")
            ctype = zipfile.ZIP_STORED if src_file.suffix.lower() in STORED_EXTS else zipfile.ZIP_DEFLATED
            zout.write(src_file, arcname, compress_type=ctype)
            count += 1

        # 4. Embed pre-converted asset_cache/odr/ WAD
        for p in sorted(payload_odr.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(payload_odr).as_posix()
            arcname = f"assets/tftf_payload/asset_cache/odr/{rel}"
            ctype = zipfile.ZIP_STORED if p.suffix.lower() in STORED_EXTS else zipfile.ZIP_DEFLATED
            zout.write(p, arcname, compress_type=ctype)
            count += 1

        # 5. Read-only embed Museum Edition overlay bundles (never copied into git repo)
        overlay_src = Path(os.environ.get("TFTF_MUSEUM_OVERLAY_SRC", r"E:\Agent\TFTF\assets_redeco"))
        blender_overlay_src = Path(os.environ.get("TFTF_BLENDER_OVERLAY_SRC", r"E:\Agent\TFTF-blender\assets_redeco"))
        embedded_overlay_names = set()
        embedded_portrait_names = set()

        # 5a00. Highest-priority local assets_custom/ (bundles + portraits)
        custom_bundles_src = REPO / "assets_custom" / "bundles"
        custom_portraits_src = REPO / "assets_custom" / "portraits"
        if custom_bundles_src.is_dir() or custom_portraits_src.is_dir():
            cb_cnt = 0
            cp_cnt = 0
            if custom_bundles_src.is_dir():
                for bp in sorted(custom_bundles_src.glob("*.assetbundle")):
                    if not bp.is_file() or bp.name.lower() in embedded_overlay_names:
                        continue
                    if not IS_BETA and _is_beta_only_name(bp.name):
                        print(f"Release filter: skipping beta-only bundle {bp.name}")
                        continue
                    zout.write(bp, f"assets/tftf_payload/tftf/museum_overlay/{bp.name}", compress_type=zipfile.ZIP_STORED)
                    embedded_overlay_names.add(bp.name.lower())
                    cb_cnt += 1
                    count += 1
            if custom_portraits_src.is_dir():
                for pat in ("*.png", "*.jpg"):
                    for p in sorted(custom_portraits_src.glob(pat)):
                        if not p.is_file() or p.name.lower() in embedded_portrait_names:
                            continue
                        if not IS_BETA and _is_beta_only_name(p.name):
                            continue
                        zout.write(p, f"assets/tftf_payload/tftf/museum_overlay/portraits/{p.name}", compress_type=zipfile.ZIP_STORED)
                        embedded_portrait_names.add(p.name.lower())
                        cp_cnt += 1
                        count += 1
            if cb_cnt or cp_cnt:
                print(f"Embedded {cb_cnt} custom bundles + {cp_cnt} custom portraits from {REPO / 'assets_custom'}")

        # 5a0. Priority embed local build/overlay_overrides/*.assetbundle (e.g. patched starsaber heavy)
        local_override_src = REPO / "build" / "overlay_overrides"
        if local_override_src.is_dir():
            local_cnt = 0
            for bp in sorted(local_override_src.glob("*.assetbundle")):
                if not bp.is_file() or bp.name.lower() in embedded_overlay_names:
                    continue
                zout.write(bp, f"assets/tftf_payload/tftf/museum_overlay/{bp.name}", compress_type=zipfile.ZIP_STORED)
                embedded_overlay_names.add(bp.name.lower())
                local_cnt += 1
                count += 1
            if local_cnt:
                print(f"Embedded {local_cnt} local override bundles from {local_override_src}")

        # 5a. Priority read-only embed Solus Prime, Nautica & updated moves.assetbundle from TFTF-blender/assets_redeco
        if blender_overlay_src.is_dir():
            blender_bundles = 0
            for bname in ("solus_gs.assetbundle", "nautica_gs.assetbundle", "moves.assetbundle"):
                bp = blender_overlay_src / bname
                if bp.is_file() and bp.name.lower() not in embedded_overlay_names:
                    zout.write(bp, f"assets/tftf_payload/tftf/museum_overlay/{bp.name}", compress_type=zipfile.ZIP_STORED)
                    embedded_overlay_names.add(bp.name.lower())
                    blender_bundles += 1
                    count += 1
            blender_portraits = 0
            for pat in ("portrait_solus*.png", "portrait_solus*.jpg", "solus*.png",
                        "portrait_nautica*.png", "portrait_nautica*.jpg", "nautica*.png"):
                for p in sorted(blender_overlay_src.glob(pat)):
                    if not p.is_file() or p.name.lower() in embedded_portrait_names:
                        continue
                    zout.write(p, f"assets/tftf_payload/tftf/museum_overlay/portraits/{p.name}", compress_type=zipfile.ZIP_STORED)
                    embedded_portrait_names.add(p.name.lower())
                    blender_portraits += 1
                    count += 1
            print(f"Embedded {blender_bundles} priority blender bundles + {blender_portraits} Solus/Nautica portraits (read-only from {blender_overlay_src})")

        if overlay_src.is_dir():
            overlay_count = 0
            for p in sorted(overlay_src.glob("*.assetbundle")):
                if not p.is_file() or p.name.lower() in embedded_overlay_names:
                    continue
                arcname = f"assets/tftf_payload/tftf/museum_overlay/{p.name}"
                zout.write(p, arcname, compress_type=zipfile.ZIP_STORED)
                embedded_overlay_names.add(p.name.lower())
                overlay_count += 1
                count += 1
            print(f"Embedded {overlay_count} Museum overlay bundles (read-only from {overlay_src})")
            portrait_count = 0
            for pat in ("portrait_*.png", "portrait_*.jpg", "poster_*.png", "poster_*.jpg"):
                for p in sorted(overlay_src.glob(pat)):
                    if not p.is_file() or p.name.lower() in embedded_portrait_names:
                        continue
                    arcname = f"assets/tftf_payload/tftf/museum_overlay/portraits/{p.name}"
                    zout.write(p, arcname, compress_type=zipfile.ZIP_STORED)
                    embedded_portrait_names.add(p.name.lower())
                    portrait_count += 1
                    count += 1
            print(f"Embedded {portrait_count} Museum overlay portraits & posters (read-only from {overlay_src})")
        else:
            print(f"WARN: Museum overlay source not found at {overlay_src}; skipping museum_overlay/")

        # 5b. Read-only embed 9.2.0 arena bundles (chicago, hongkong, karnak, mine) into museum_overlay
        arena_pack_root = Path(os.environ.get("TFTF_ARENA_PACK_SRC", r"E:\Agent\TFTF\extracted_apk\assets\assetpack"))
        extra_arenas = 0
        for arena_name in ("chicago", "hongkong", "karnak", "mine"):
            ab_name = f"{arena_name}_merged.assetbundle"
            if ab_name.lower() in embedded_overlay_names:
                continue
            ab_path = arena_pack_root / arena_name / ab_name
            if ab_path.is_file():
                arcname = f"assets/tftf_payload/tftf/museum_overlay/{ab_name}"
                zout.write(ab_path, arcname, compress_type=zipfile.ZIP_STORED)
                embedded_overlay_names.add(ab_name.lower())
                extra_arenas += 1
                count += 1
            else:
                print(f"WARN: Arena bundle not found at {ab_path}")
        if extra_arenas:
            print(f"Embedded {extra_arenas} extra 9.2.0 arena bundles (chicago/hongkong/karnak/mine) into museum_overlay/")

        # 5b2. Read-only embed Netflix superset character_anim_procedural.assetbundle (519 clips, strict
        # superset of 9.2.0's 500 clips with identical CAB) so Chromia M1 and Dead End idle/victory never sink.
        nf_anim_path = Path(os.environ.get(
            "TFTF_NETFLIX_ANIM_BUNDLE",
            r"E:\Agent\TFTF\assets_netflix\character_anim_procedural.assetbundle",
        ))
        if "character_anim_procedural.assetbundle" not in embedded_overlay_names and nf_anim_path.is_file():
            zout.write(
                nf_anim_path,
                "assets/tftf_payload/tftf/museum_overlay/character_anim_procedural.assetbundle",
                compress_type=zipfile.ZIP_STORED,
            )
            embedded_overlay_names.add("character_anim_procedural.assetbundle")
            count += 1
            print(f"Embedded Netflix superset character_anim_procedural.assetbundle ({nf_anim_path.stat().st_size / 1048576:.2f} MB) into museum_overlay/")
        elif not nf_anim_path.is_file():
            print(f"WARN: Netflix character_anim_procedural.assetbundle not found at {nf_anim_path}")

        # 5c. Embed custom redeemer icons (e.g. generic awaken/signature program icons) into odr/redeemers/
        redeemer_src = REPO / "mono310" / "launcher" / "shell" / "resources" / "redeemers"
        if redeemer_src.is_dir():
            rc = 0
            for p in sorted(redeemer_src.glob("*.png")):
                if p.is_file():
                    zout.write(p, f"assets/tftf_payload/odr/redeemers/{p.name}", compress_type=zipfile.ZIP_STORED)
                    rc += 1
                    count += 1
            if rc:
                print(f"Embedded {rc} custom redeemer icons into odr/redeemers/")

        # 5d. Embed custom fightlanding posters (e.g. Act1Poster, Act2Poster) into odr/fightlanding/
        fl_src = REPO / "mono310" / "launcher" / "shell" / "resources" / "fightlanding"
        if fl_src.is_dir():
            fc = 0
            for p in sorted(fl_src.glob("*.jpg")):
                if p.is_file():
                    zout.write(p, f"assets/tftf_payload/odr/fightlanding/{p.name}", compress_type=zipfile.ZIP_STORED)
                    fc += 1
                    count += 1
            if fc:
                print(f"Embedded {fc} custom fightlanding posters into odr/fightlanding/")

    print(f"Packed {count} payload files into unsigned.apk ({unsigned_apk.stat().st_size / 1048576:.2f} MB) in {time.time() - t0:.1f}s")

    # 5. zipalign (-p aligns .so to 4096-byte page boundary for Android 11+)
    run([BUILD_TOOLS / "zipalign.exe", "-p", "-f", "4", unsigned_apk, aligned_apk])

    # 6. apksigner sign (v1+v2+v3) on fast scratch disk
    ensure_keystore()
    run([
        BUILD_TOOLS / "apksigner.bat", "sign",
        "--ks", KEYSTORE,
        "--ks-pass", "pass:android",
        "--key-pass", "pass:android",
        "--ks-key-alias", "androiddebugkey",
        "--out", signed_apk,
        aligned_apk,
    ])

    # 7. apksigner verify on fast scratch disk, then single sequential copy to OUT_APK
    run([BUILD_TOOLS / "apksigner.bat", "verify", "--verbose", signed_apk])
    shutil.copy2(signed_apk, OUT_APK)

    # Cleanup intermediates
    unsigned_apk.unlink(missing_ok=True)
    aligned_apk.unlink(missing_ok=True)
    signed_apk.unlink(missing_ok=True)
    print(f"SUCCESS: {OUT_APK} ({OUT_APK.stat().st_size / 1048576:.2f} MB) total={time.time() - t0:.1f}s")


def main():
    global NEW_PKG, BASE_APK, OUT_APK, APP_LABEL, ICON_OVERRIDE, IS_BETA, IS_UNIVERSAL
    parser = argparse.ArgumentParser(description="Package TFTF standalone ARM64 or universal (ARM64+ARMv7) APK.")
    parser.add_argument("--apk-only", action="store_true", help="Repack APK using existing payload (default behavior).")
    parser.add_argument("--beta", action="store_true", help="Build beta side-by-side package (com.tftf.revival.beta).")
    parser.add_argument("--universal", action="store_true", help="Build universal ARM64 + ARMv7 APK (requires universal Unity base APK).")
    parser.add_argument("--base-apk", default="", help="Override Unity base APK path.")
    parser.add_argument("--package-id", default="", help="Override Android applicationId/package name.")
    parser.add_argument("--app-label", default="", help="Override launcher app display name.")
    parser.add_argument("--icon", default="", help="Override launcher icon PNG path.")
    parser.add_argument("--out", default="", help="Override output APK path.")
    args = parser.parse_args()
    IS_BETA = bool(args.beta)
    IS_UNIVERSAL = bool(args.universal)

    if args.base_apk:
        BASE_APK = Path(args.base_apk)
    elif args.universal and not os.environ.get("TFTF_BASE_APK"):
        BASE_APK = REPO / "build" / "mono310" / "ShellProject" / "tftf-launcher-universal-unity.apk"

    if args.package_id:
        NEW_PKG = args.package_id.strip()
    elif args.beta:
        NEW_PKG = BETA_PKG

    if args.app_label:
        APP_LABEL = args.app_label.strip()
    elif args.beta:
        APP_LABEL = "TFTFBETA"

    if args.icon:
        ICON_OVERRIDE = Path(args.icon)
    elif args.beta:
        default_beta_icon = REPO / "tools" / "standalone" / "beta_icon.png"
        if default_beta_icon.is_file():
            ICON_OVERRIDE = default_beta_icon

    if args.out:
        OUT_APK = Path(args.out)
    elif not os.environ.get("TFTF_OUT_APK"):
        if args.universal and args.beta:
            OUT_APK = REPO / "build" / "tftf-revival-1.0-standalone-universal-beta.apk"
        elif args.universal:
            OUT_APK = REPO / "build" / "tftf-revival-1.0-standalone-universal.apk"
        elif args.beta:
            OUT_APK = REPO / "build" / "tftf-revival-1.0-standalone-arm64-beta.apk"

    abi_mode = "universal(arm64+armv7)" if IS_UNIVERSAL else "arm64"
    print(f"Target package: {NEW_PKG} (abi={abi_mode}, base={BASE_APK.name}, label={APP_LABEL or DEFAULT_APP_LABEL}, icon={ICON_OVERRIDE or 'default'}) -> {OUT_APK}")
    new_dex = compile_dex()
    build_apk(new_dex)


if __name__ == "__main__":
    main()

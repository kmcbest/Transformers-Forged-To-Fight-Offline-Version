#!/usr/bin/env python3
"""Inject Kabam 9.2.0 native Unity 2020.3.31f1 compiled Shaders into resources.bundle.

Creates a dedicated Format-22 (2020.3.31f1) SerializedFile node 'cab-shaders92' inside
resources.bundle containing all dependency-free 9.2.0 compiled Shaders (PBR, EBG/UI/*,
ContactShadow, EBRB Sparks, Sky, Terrain, Crystal, PostFX, etc.), rewires:
  1. CAB-tftf-main AssetBundle m_Container & m_PreloadTable to point to cab-shaders92
  2. Material m_Shader PPtrs to point to cab-shaders92 and strips 'TFTF_SHADER=' keywords
  3. shadermap.txt to omit injected shaders so TftfResources.Load falls through to resources.bundle
"""
import io
import os
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import UnityPy
from UnityPy.files.SerializedFile import FileIdentifier

def _first_existing(*candidates) -> Path:
    for p in candidates:
        if p is not None and p.exists():
            return p
    return next(p for p in candidates if p is not None)


REPO = Path(__file__).resolve().parent.parent.parent
APK92 = _first_existing(
    Path(os.environ["TFTF_APK92"]) if os.environ.get("TFTF_APK92") else None,
    Path(r"E:\Agent\TFTF\com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"),
    Path(r"d:\Agent\tftf\com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"),
)
WORK_DIR = REPO / "build" / "standalone_work"
TFTF_DIR = WORK_DIR / "output" / "tftf"
RES_BUNDLE = TFTF_DIR / "resources.bundle"
RES_BUNDLE_ORIG = WORK_DIR / "resources.bundle.orig"
SHADERMAP = TFTF_DIR / "shadermap.txt"
SHADERMAP_ORIG = WORK_DIR / "shadermap.txt.orig"

SHADER_NODE_NAME = "cab-shaders92"
SHADER_EXTERNAL_PATH = f"archive:/cab-tftf-main/{SHADER_NODE_NAME}"

# Keep dynamic font / text shaders on Darabat's Alpha8-safe TFTF/Text fallback
SKIP_PREFIXES = (
    "Unlit/Text",
    "Unlit/Dynamic Font",
    "Hidden/Unlit/Text",
    "EBG/UI/AdditiveText",
    "EBG/UI/HologramText",
)


def should_skip(shader_name: str) -> bool:
    for p in SKIP_PREFIXES:
        if shader_name.startswith(p):
            return True
    return False


def detect_base_unity_version():
    """Detect exact Unity version (e.g. 2020.3.31f1 vs 2020.3.31f1c1) from base APK's globalgamemanagers."""
    base_apk = _first_existing(
        Path(os.environ["TFTF_BASE_APK"]) if os.environ.get("TFTF_BASE_APK") else None,
        REPO / "build" / "mono310" / "ShellProject" / "tftf-launcher-arm64-unity.apk",
    )
    if not base_apk.exists():
        return None
    try:
        with zipfile.ZipFile(base_apk, "r") as z:
            data = z.read("assets/bin/Data/globalgamemanagers")
        m = re.search(rb"2020\.3\.\d+f\d+(?:c\d+)?", data[:256])
        if m:
            return m.group(0)
    except Exception:
        pass
    return None


def build_format22_shader_sf(template_sf_bytes: bytes, shader_raw_list: list[bytes], version_override: bytes = None) -> bytes:
    """Build a Unity 2020.3.31f1 Format-22 SerializedFile (HasTypeTree=false) holding ClassID=48 Shaders.

    Clones the exact ClassID=48 type hash (16 bytes) and version/platform header from a real 9.2.0 shader file.
    """
    # Parse template Format-22 header to extract version string, target_platform, and ClassID=48 old_type_hash
    r = io.BytesIO(template_sf_bytes)
    _hdr_meta, _hdr_file, ver_fmt, _data_off_old = struct.unpack(">IIII", r.read(16))
    assert ver_fmt == 22, f"Expected Format 22, got {ver_fmt}"
    _endian, _r1, _r2, _r3 = struct.unpack("BBBB", r.read(4))
    _meta32, _file64, _data64, _unk64 = struct.unpack(">IQQQ", r.read(28))

    # Version string (null-terminated)
    ver_bytes = bytearray()
    while True:
        b = r.read(1)
        if b == b"\x00":
            break
        ver_bytes += b
    target_platform = struct.unpack("<i", r.read(4))[0]
    enable_typetree = struct.unpack("B", r.read(1))[0]
    assert enable_typetree == 0, "Expected template with HasTypeTree=false"

    type_count = struct.unpack("<i", r.read(4))[0]
    shader_type_entry = None
    for _ in range(type_count):
        start_pos = r.tell()
        class_id = struct.unpack("<i", r.read(4))[0]
        is_stripped = struct.unpack("B", r.read(1))[0]
        script_type_idx = struct.unpack("<h", r.read(2))[0]
        if class_id == 114:
            r.read(16)
        old_type_hash = r.read(16)
        end_pos = r.tell()
        if class_id == 48:
            shader_type_entry = template_sf_bytes[start_pos:end_pos]
            break
    assert shader_type_entry is not None, "Template file did not contain ClassID=48"

    # Build metadata block (little-endian body)
    if version_override:
        ver_bytes = bytearray(version_override)
    meta = bytearray()
    meta += ver_bytes + b"\x00"
    meta += struct.pack("<i", target_platform)
    meta += struct.pack("B", 0)  # enable_type_tree = false
    meta += struct.pack("<i", 1)  # type_count = 1 (Shader)
    meta += shader_type_entry

    # Object table + object data blob (8-byte aligned per object)
    data_blob = bytearray()
    meta += struct.pack("<i", len(shader_raw_list))
    for idx, raw in enumerate(shader_raw_list, start=1):
        # 4-byte align object entry in metadata
        while len(meta) % 4 != 0:
            meta.append(0)
        # 8-byte align object payload in data_blob
        while len(data_blob) % 8 != 0:
            data_blob.append(0)
        byte_start = len(data_blob)
        byte_size = len(raw)
        data_blob += raw
        # Format 22 ObjectInfo: path_id (i64), byte_start (u64), byte_size (u32), type_id (i32)
        meta += struct.pack("<qQII", idx, byte_start, byte_size, 0)

    # script_types (0), externals (0), ref_types (0), user_information ("")
    meta += struct.pack("<iii", 0, 0, 0)
    meta += b"\x00"

    # Header (48 bytes for Format 22)
    header_size = 48
    meta_size = len(meta)
    data_offset = (header_size + meta_size + 15) & ~15
    if data_offset < 4096:
        data_offset = 4096
    pad_len = data_offset - (header_size + meta_size)
    file_size = data_offset + len(data_blob)

    header = struct.pack(
        ">IIIIBBBBIQQQ",
        0, 0, 22, 0,          # legacy fields (0 for Format 22)
        0, 0, 0, 0,           # endianness=0 (little), reserved
        meta_size,            # metadata_size (u32)
        file_size,            # file_size (u64)
        data_offset,          # data_offset (u64)
        0,                    # unknown (u64)
    )
    assert len(header) == 48
    return bytes(header) + bytes(meta) + (b"\x00" * pad_len) + bytes(data_blob)


def extract_920_shaders(wanted_names: set[str]):
    """Extract raw binary ClassID=48 Shaders from 9.2.0 APK matching wanted_names."""
    found_raw = {}  # shader_name -> raw_bytes
    template_bytes = None

    with zipfile.ZipFile(APK92, "r") as z:
        ggm = UnityPy.load(z.read("assets/bin/Data/globalgamemanagers"))
        sf = list(ggm.files.values())[0]
        externals = [e.path for e in sf.externals]

        cand_files = set()
        for obj in ggm.objects:
            if obj.type.name == "ResourceManager":
                for k, v in obj.read_typetree().get("m_Container", []):
                    fid = v.get("m_FileID", 0)
                    if 0 < fid <= len(externals):
                        cand_files.add(externals[fid - 1])
            elif obj.type.name == "GraphicsSettings":
                for item in obj.read_typetree().get("m_AlwaysIncludedShaders", []):
                    fid = item.get("m_FileID", 0)
                    if 0 < fid <= len(externals):
                        cand_files.add(externals[fid - 1])

        print(f"Scanning {len(cand_files)} 9.2.0 asset files for native compiled shaders...")
        for fname in sorted(cand_files):
            zp = f"assets/bin/Data/{fname}"
            if zp not in z.namelist():
                continue
            raw_sf = z.read(zp)
            # Quick check: must be Format 22 and likely contain Shader
            if len(raw_sf) < 64 or struct.unpack_from(">I", raw_sf, 8)[0] != 22:
                continue
            try:
                env = UnityPy.load(raw_sf)
                for o in env.objects:
                    if o.type.name != "Shader":
                        continue
                    d = o.read()
                    pf = getattr(d, "m_ParsedForm", None)
                    sname = pf.m_Name if pf else getattr(d, "m_Name", "")
                    if sname not in wanted_names or should_skip(sname):
                        continue
                    deps = getattr(d, "m_Dependencies", [])
                    nonmod = getattr(d, "m_NonModifiableTextures", {})
                    if deps or nonmod:
                        continue
                    if sname not in found_raw:
                        found_raw[sname] = o.get_raw_data()
                        if template_bytes is None:
                            template_bytes = raw_sf
            except Exception:
                pass
    return found_raw, template_bytes


def add_external(sf, path: str) -> int:
    """Add an External FileIdentifier to a SerializedFile if not present; return 1-based fileID."""
    low = path.lower()
    for i, ext in enumerate(sf.externals):
        if ext.path.lower() == low:
            return i + 1
    fi = FileIdentifier.__new__(FileIdentifier)
    fi.temp_empty = ""
    fi.guid = b"\x00" * 16
    fi.type = 0
    fi.path = path
    sf.externals.append(fi)
    return len(sf.externals)


def main():
    # Backup originals on first run so script is idempotent
    if not RES_BUNDLE_ORIG.exists():
        shutil.copy2(RES_BUNDLE, RES_BUNDLE_ORIG)
    if not SHADERMAP_ORIG.exists():
        shutil.copy2(SHADERMAP, SHADERMAP_ORIG)

    # Read shadermap.txt.orig
    path_to_name = {}
    name_to_paths = {}
    orig_lines = SHADERMAP_ORIG.read_text(encoding="utf-8").splitlines()
    for line in orig_lines:
        if "\t" not in line:
            continue
        p, n = line.split("\t", 1)
        pl = p.strip().lower()
        path_to_name[pl] = n
        name_to_paths.setdefault(n, []).append(pl)

    found_raw, template_bytes = extract_920_shaders(set(name_to_paths.keys()))
    print(f"Extracted {len(found_raw)} dependency-free 9.2.0 native Shaders (total {sum(len(b) for b in found_raw.values())/1048576:.2f} MB)")

    # Assign deterministic PathIDs 1..N
    ordered_names = sorted(found_raw.keys())
    name_to_pid = {n: idx for idx, n in enumerate(ordered_names, start=1)}
    ver_override = detect_base_unity_version()
    shader_sf_bytes = build_format22_shader_sf(template_bytes, [found_raw[n] for n in ordered_names], version_override=ver_override)
    ver_label = ver_override.decode("ascii") if ver_override else "2020.3.31f1"
    print(f"Built {SHADER_NODE_NAME} (Format 22, {ver_label}): {len(shader_sf_bytes)/1048576:.2f} MB")

    # Quick self-verify cab-shaders92 before injecting
    test_env = UnityPy.load(shader_sf_bytes)
    test_objs = [o for o in test_env.objects if o.type.name == "Shader"]
    assert len(test_objs) == len(ordered_names), f"Expected {len(ordered_names)} shaders, got {len(test_objs)}"
    sample_check = test_objs[0].read().m_ParsedForm.m_Name
    print(f"Verified {SHADER_NODE_NAME} standalone load: {len(test_objs)} shaders (first='{sample_check}')")

    # Open resources.bundle.orig in UnityPy AND capture raw untouched bytes of every inner node
    print("Loading resources.bundle.orig...", flush=True)
    env = UnityPy.load(str(RES_BUNDLE_ORIG))
    bundle = env.file
    orig_node_bytes = {}
    for fn, fobj in bundle.files.items():
        if hasattr(fobj, "reader") and fobj.reader is not None and hasattr(fobj.reader, "bytes"):
            orig_node_bytes[fn] = bytes(fobj.reader.bytes)
    print(f"Captured raw bytes for {len(orig_node_bytes)} nodes", flush=True)

    # Attach cab-shaders92 as a new SerializedFile node in the bundle
    from UnityPy.files.SerializedFile import SerializedFile
    from UnityPy.streams import EndianBinaryReader
    sh_sf = SerializedFile(EndianBinaryReader(shader_sf_bytes), bundle, name=SHADER_NODE_NAME)
    sh_sf.flags = 4
    # Preserve exact Format-22 bytes we built
    sh_sf.save = lambda *a, **kw: shader_sf_bytes
    bundle.files[SHADER_NODE_NAME] = sh_sf

    modified_nodes = {SHADER_NODE_NAME}

    # 1. Find the AssetBundle main SerializedFile node dynamically
    main_sf = None
    main_node_name = None
    for fn, sf in bundle.files.items():
        if fn == SHADER_NODE_NAME or not hasattr(sf, "objects"):
            continue
        if any(o.type.name == "AssetBundle" for o in sf.objects.values()):
            main_sf = sf
            main_node_name = fn
            break
    assert main_sf is not None, "Could not find AssetBundle main node in resources.bundle"
    modified_nodes.add(main_node_name)
    shader_ext_path = f"archive:/{main_node_name}/{SHADER_NODE_NAME}".lower()
    print(f"Found main AssetBundle node: {main_node_name} -> external path: {shader_ext_path}")
    main_ext_fid = add_external(main_sf, shader_ext_path)

    rewired_container = 0
    for o in main_sf.objects.values():
        if o.type.name == "AssetBundle":
            tree = o.read_typetree()
            preload = tree["m_PreloadTable"]
            container = tree["m_Container"]
            # Map old shader (fileID, pathID) -> new (main_ext_fid, new_pid)
            old_to_new_preload = {}
            for idx, (cpath, cinfo) in enumerate(container):
                cl = cpath.lower()
                sname = path_to_name.get(cl)
                if sname and sname in name_to_pid:
                    old_fid = cinfo["asset"]["m_FileID"]
                    old_pid = cinfo["asset"]["m_PathID"]
                    new_pid = name_to_pid[sname]
                    old_to_new_preload[(old_fid, old_pid)] = (main_ext_fid, new_pid)
                    cinfo["asset"]["m_FileID"] = main_ext_fid
                    cinfo["asset"]["m_PathID"] = new_pid
                    rewired_container += 1
            # Update preload table entries pointing to old stub shaders
            rewired_preload = 0
            for pr in preload:
                key = (pr["m_FileID"], pr["m_PathID"])
                if key in old_to_new_preload:
                    nf, np = old_to_new_preload[key]
                    pr["m_FileID"] = nf
                    pr["m_PathID"] = np
                    rewired_preload += 1
            o.save_typetree(tree)
            print(f"Rewired CAB-tftf-main: container={rewired_container}, preload={rewired_preload}")

    # 2. Rewire Material objects ONLY in pure Material nodes (zero MonoBehaviours) so Prefabs are 100% untouched
    rewired_mats = 0
    kept_fallback_mats = 0
    skipped_mixed = 0
    for fn, sf in list(bundle.files.items()):
        if fn == SHADER_NODE_NAME or fn == main_node_name or not hasattr(sf, "objects"):
            continue
        if any(o.type.name == "MonoBehaviour" for o in sf.objects.values()):
            skipped_mixed += 1
            continue
        ext_fid = None
        node_touched = False
        for o in sf.objects.values():
            if o.type.name != "Material":
                continue
            tree = o.read_typetree()
            kws = tree.get("m_ShaderKeywords", "")
            if "TFTF_SHADER=" not in kws:
                continue
            tokens = kws.split()
            matched_name = None
            new_tokens = []
            for tok in tokens:
                if tok.startswith("TFTF_SHADER="):
                    cand = tok[len("TFTF_SHADER="):]
                    if cand in name_to_pid:
                        matched_name = cand
                    else:
                        new_tokens.append(tok)
                else:
                    new_tokens.append(tok)
            if matched_name is not None:
                if ext_fid is None:
                    ext_fid = add_external(sf, shader_ext_path)
                tree["m_Shader"]["m_FileID"] = ext_fid
                tree["m_Shader"]["m_PathID"] = name_to_pid[matched_name]
                tree["m_ShaderKeywords"] = " ".join(new_tokens)
                o.save_typetree(tree)
                rewired_mats += 1
                node_touched = True
            else:
                kept_fallback_mats += 1
        if node_touched:
            modified_nodes.add(fn)

    # Byte-for-byte passthrough for all unmodified nodes (100% preserves MonoBehaviour/Prefab serialization)
    passthrough_cnt = 0
    for fn, fobj in bundle.files.items():
        if fn not in modified_nodes and fn in orig_node_bytes:
            raw_b = orig_node_bytes[fn]
            fobj.save = (lambda b: (lambda *a, **kw: b))(raw_b)
            passthrough_cnt += 1

    print(f"Rewired Materials: {rewired_mats} -> 9.2.0 native shaders ({kept_fallback_mats} fallback, {skipped_mixed} MonoBehaviour nodes untouched, {passthrough_cnt} nodes byte-identical passthrough)")

    # 3. Write updated shadermap.txt (only keep shaders NOT injected, e.g. Text/Dynamic Font)
    kept_lines = []
    for line in orig_lines:
        if "\t" not in line:
            continue
        p, n = line.split("\t", 1)
        if n not in name_to_pid:
            kept_lines.append(line)
    SHADERMAP.write_text("\n".join(kept_lines) + ("\n" if kept_lines else ""), encoding="utf-8")
    print(f"Updated shadermap.txt: {len(orig_lines)} -> {len(kept_lines)} fallback entries")

    # 4. Save resources.bundle with LZ4 compression (mandatory!)
    print("Saving resources.bundle with packer='lz4'...")
    out_bytes = bundle.save(packer="lz4")
    RES_BUNDLE.write_bytes(out_bytes)
    print(f"Saved {RES_BUNDLE} ({len(out_bytes)/1048576:.2f} MB, orig was {RES_BUNDLE_ORIG.stat().st_size/1048576:.2f} MB)")

    # 5. Final round-trip verification
    verify_env = UnityPy.load(str(RES_BUNDLE))
    assert SHADER_NODE_NAME in verify_env.file.files, "cab-shaders92 missing after save!"
    v_shaders = [o for o in verify_env.file.files[SHADER_NODE_NAME].objects.values() if o.type.name == "Shader"]
    print(f"FINAL VERIFY: {SHADER_NODE_NAME} reloaded cleanly with {len(v_shaders)} native 9.2.0 Shaders!")


if __name__ == "__main__":
    main()

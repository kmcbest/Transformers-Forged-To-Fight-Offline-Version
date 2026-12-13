import binascii
import json
import os
import shutil
import struct
import sys
import zipfile
from pathlib import Path
import UnityPy

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(r"E:\Agent\TFTF-upstream")
PREV_APK = REPO / "build" / "tftf-revival-1.0-standalone-arm64.apk"
DONOR_920 = Path(r"E:\Agent\TFTF\com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk")
OUT_WAD = REPO / "build" / "standalone_work" / "output" / "odr_cache" / "EAC011835656A43F907C26C42789C06A0C8B7EB8.wad"
OUT_MAN = REPO / "build" / "standalone_work" / "output" / "tftf" / "odr" / "manifest.json"
ZIP_DATE = (1980, 1, 1, 0, 0, 0)


def data_offset(wad_path: Path, header_offset: int) -> int:
    with open(wad_path, "rb") as f:
        f.seek(header_offset)
        hdr = f.read(30)
        sig, _, _, _, _, _, _, _, _, nlen, elen = struct.unpack("<IHHHHHIIIHH", hdr)
        assert sig == 0x04034B50, f"bad local header sig {hex(sig)}"
        return header_offset + 30 + nlen + elen


def build_toc(bundle_name: str, bundle_bytes: bytes, prefix_strip: str) -> bytes:
    env = UnityPy.load(bundle_bytes)
    paths = {}
    for o in env.objects:
        if o.type.name == "AssetBundle":
            ab = o.read()
            for k, _ in ab.m_Container:
                kl = k.lower()
                short = kl
                if short.startswith(prefix_strip):
                    short = short[len(prefix_strip):]
                if short.endswith(".prefab"):
                    short = short[:-len(".prefab")]
                paths[short] = k
            break
    crc = binascii.crc32(bundle_bytes) & 0xFFFFFFFF
    hash_i32 = crc - 0x100000000 if crc >= 0x80000000 else crc
    toc = {
        "bundles": {
            bundle_name: {
                "hash": hash_i32,
                "mount": "None",
                "deterministic": False,
                "file": f"{bundle_name}_odr/{bundle_name}.assetbundle",
                "ts": 637933504070000000,
                "manifest": "manifest_main",
                "directory": "odr",
                "typetreehash": None,
                "compression": "LZ4",
                "deps": [],
                "crc": crc,
                "contenthash": None,
                "size": len(bundle_bytes),
                "paths": paths,
                "parent": "",
            }
        },
        "files": [],
        "tags": [],
        "version": "9.2.0",
        "scenes": {},
    }
    return json.dumps(toc, indent=2).encode("utf-8"), len(paths)


def main():
    tmp_wad = OUT_WAD.with_suffix(".wad.tmp")
    # 1. Copy clean base WAD entries (stripping any previous towers_odr/ or relics_odr/) + manifest
    src_wad = OUT_WAD.with_suffix(".wad.src")
    with zipfile.ZipFile(PREV_APK, "r") as z:
        with z.open("assets/tftf_payload/asset_cache/odr/EAC011835656A43F907C26C42789C06A0C8B7EB8.wad") as src, open(src_wad, "wb") as dst:
            shutil.copyfileobj(src, dst, 4 * 1024 * 1024)
        man = json.loads(z.read("assets/tftf_payload/tftf/odr/manifest.json").decode("utf-8"))

    # 2. Extract towers.assetbundle & relics.assetbundle from 9.2.0 donor APK
    with zipfile.ZipFile(DONOR_920, "r") as dz:
        towers_bytes = dz.read("assets/assetpack/towers_odr/towers.assetbundle")
        relics_bytes = dz.read("assets/assetpack/relics_odr/relics.assetbundle")

    towers_toc, n_towers = build_toc("towers", towers_bytes, "assets/bundles/quest/")
    relics_toc, n_relics = build_toc("relics", relics_bytes, "assets/bundles/quest/")
    print(f"Synthesized TOCs: towers={n_towers} paths ({len(towers_bytes)/1048576:.2f} MB), relics={n_relics} paths ({len(relics_bytes)/1048576:.2f} MB)")

    # 3. Rebuild WAD preserving all base entries and appending clean towers_odr + relics_odr
    with zipfile.ZipFile(src_wad, "r") as zin, zipfile.ZipFile(tmp_wad, "w", compression=zipfile.ZIP_STORED) as zw:
        for info in zin.infolist():
            if info.filename.startswith(("towers_odr/", "relics_odr/")):
                continue
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type = zipfile.ZIP_STORED
            zi.flag_bits |= 0x800
            zw.writestr(zi, zin.read(info.filename))
        for arc, data in [
            ("towers_odr/towers.assetbundle", towers_bytes),
            ("towers_odr/toc.txt", towers_toc),
            ("relics_odr/relics.assetbundle", relics_bytes),
            ("relics_odr/toc.txt", relics_toc),
        ]:
            zi = zipfile.ZipInfo(arc, ZIP_DATE)
            zi.compress_type = zipfile.ZIP_STORED
            zi.flag_bits |= 0x800
            zw.writestr(zi, data)
    src_wad.unlink(missing_ok=True)

    # 3b. Python zipfile resets flag_bits to 0x0 on pure-ASCII filenames; patch UTF-8 flag (0x0800)
    # directly in both Local File Headers (PK\x03\x04) and Central Directory Headers (PK\x01\x02)
    # so SharpZipLib on Chinese Android IL2CPP never attempts Encoding 936.
    with zipfile.ZipFile(tmp_wad, "r") as zw:
        lh_offsets = [zi.header_offset for zi in zw.infolist()]
        cd_offset = zw.start_dir
    with open(tmp_wad, "r+b") as f:
        for off in lh_offsets:
            f.seek(off)
            sig = f.read(4)
            assert sig == b"PK\x03\x04", f"bad LH at {off}"
            f.seek(off + 6)
            flags = struct.unpack("<H", f.read(2))[0] | 0x0800
            f.seek(off + 6)
            f.write(struct.pack("<H", flags))
        pos = cd_offset
        f.seek(pos)
        while True:
            sig = f.read(4)
            if sig != b"PK\x01\x02":
                break
            f.seek(pos + 8)
            flags = struct.unpack("<H", f.read(2))[0] | 0x0800
            f.seek(pos + 8)
            f.write(struct.pack("<H", flags))
            f.seek(pos + 28)
            nlen, elen, clen = struct.unpack("<HHH", f.read(6))
            pos += 46 + nlen + elen + clen
            f.seek(pos)
    with zipfile.ZipFile(tmp_wad, "r") as zw:
        bad = [zi.filename for zi in zw.infolist() if not (zi.flag_bits & 0x0800)]
        assert not bad, f"Entries missing 0x0800 UTF-8 flag: {bad[:5]}"
        print(f"Verified UTF-8 flag (0x0800) on ALL {len(zw.infolist())} WAD entries!")

    # 4. Recompute exact data offsets for ALL bundles & update manifest.json
    w = man["result"]["build"][0]["manifest"][0]
    w["tocs"] = [t for t in w["tocs"] if not t["name"].startswith(("towers_odr/", "relics_odr/"))]
    w["tocs"].append({"name": "towers_odr/toc.txt"})
    w["tocs"].append({"name": "relics_odr/toc.txt"})
    w["bundles"] = [b for b in w["bundles"] if b["name"] not in ("towers", "relics")]
    with zipfile.ZipFile(tmp_wad, "r") as zw:
        byname = {}
        for zi in zw.infolist():
            if zi.filename.endswith(".assetbundle"):
                bn = os.path.basename(zi.filename)[:-len(".assetbundle")].lower()
                byname[bn] = zi
        for b in w["bundles"]:
            zi = byname[b["name"].lower()]
            b["offset"] = data_offset(tmp_wad, zi.header_offset)
        for bname, arc in (("towers", "towers_odr/towers.assetbundle"), ("relics", "relics_odr/relics.assetbundle")):
            zi = zw.getinfo(arc)
            off = data_offset(tmp_wad, zi.header_offset)
            with open(tmp_wad, "rb") as f:
                f.seek(off)
                sig = f.read(7)
            assert sig == b"UnityFS", f"{bname} offset {off} does not start with UnityFS ({sig!r})"
            w["bundles"].append({"name": bname, "offset": off, "deps": []})
            print(f"Added bundle {bname}: offset={off} (UnityFS OK)")

    # Update WAD size & CRC32
    size = tmp_wad.stat().st_size
    crc = 0
    with open(tmp_wad, "rb") as f:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            crc = binascii.crc32(chunk, crc)
    w["size"] = size
    w["crc"] = crc & 0xFFFFFFFF

    shutil.move(str(tmp_wad), str(OUT_WAD))
    OUT_MAN.write_text(json.dumps(man, separators=(",", ":")), encoding="utf-8")
    print(f"SUCCESS: {OUT_WAD} ({size/1048576:.2f} MB, bundles={len(w['bundles'])}, tocs={len(w['tocs'])})")


if __name__ == "__main__":
    main()

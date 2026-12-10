#!/usr/bin/env python3
"""Scan 9.2.0 APK and Netflix 3.0.1 XAPK bundles to generate tftf/proj_movemap.txt.

Maps (GameObjectName, MoveInfo._name) -> TextAsset.name for all projectiles/entities
whose MoveSet references moves92.bundle or moves301.bundle under a short alias
(e.g. 'fire' -> 'move_primal_bullet_fire', 'explode' -> 'move_primal_bullet_explode').
"""
import io
import os
import sys
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import UnityPy


def _first_existing(*candidates) -> Path:
    for p in candidates:
        if p is not None and p.exists():
            return p
    return next(p for p in candidates if p is not None)


REPO = Path(__file__).resolve().parent.parent.parent
WORK_DIR = REPO / "build" / "standalone_work"
TFTF_DIR = WORK_DIR / "output" / "tftf"
OUT_FILE = TFTF_DIR / "proj_movemap.txt"

APK92 = _first_existing(
    Path(os.environ["TFTF_APK92"]) if os.environ.get("TFTF_APK92") else None,
    Path(r"E:\Agent\TFTF\com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"),
    Path(r"d:\Agent\tftf\com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"),
)
XAPK301 = _first_existing(
    Path(os.environ["TFTF_XAPK301"]) if os.environ.get("TFTF_XAPK301") else None,
    Path(r"E:\Agent\TFTF\transformers-forged-to-fight-3-0-1.xapk"),
    Path(r"d:\Agent\tftf\transformers-forged-to-fight-3-0-1.xapk"),
)


def load_moves_map(bundle_path: Path):
    if not bundle_path.exists():
        return "", {}
    env = UnityPy.load(str(bundle_path))
    sf = list(env.file.files.values())[0]
    pid_map = {}
    for pid, obj in sf.objects.items():
        if obj.type.name == "TextAsset":
            pid_map[pid] = obj.read().m_Name
    return sf.name.lower(), pid_map


def scan_bundle_bytes(data: bytes, moves_cabs: dict, out_map: dict):
    try:
        env = UnityPy.load(data)
    except Exception:
        return
    if not env.file.files:
        return
    sf = list(env.file.files.values())[0]
    if not hasattr(sf, "externals"):
        return
    fid_to_pidmap = {}
    for idx, ext in enumerate(sf.externals, start=1):
        ep = ext.path.lower()
        for cab, pidmap in moves_cabs.items():
            if cab and cab in ep:
                fid_to_pidmap[idx] = pidmap
                break
    if not fid_to_pidmap:
        return

    by_pid = {o.path_id: o for o in env.objects}
    for obj in env.objects:
        if obj.type.name != "GameObject":
            continue
        go = obj.read()
        go_name = go.m_Name
        for cref in go.m_Component:
            cobj = by_pid.get(cref.component.path_id)
            if not cobj or cobj.type.name != "MonoBehaviour":
                continue
            try:
                tree = cobj.read_typetree()
            except Exception:
                continue
            moves = tree.get("_moves")
            if not isinstance(moves, list):
                continue
            for mv in moves:
                if not isinstance(mv, dict):
                    continue
                alias = mv.get("_name", "")
                asset = mv.get("_asset", {})
                if not alias or not isinstance(asset, dict):
                    continue
                fid = asset.get("m_FileID", 0)
                pid = asset.get("m_PathID", 0)
                pidmap = fid_to_pidmap.get(fid)
                if not pidmap:
                    continue
                real_name = pidmap.get(pid)
                if real_name and real_name.lower() != alias.lower():
                    key = (go_name, alias)
                    if key not in out_map:
                        out_map[key] = real_name


def main():
    moves_cabs = {}
    for bname in ("moves92.bundle", "moves301.bundle"):
        cab, pidmap = load_moves_map(TFTF_DIR / bname)
        if cab:
            moves_cabs[cab] = pidmap
            print(f"Loaded {bname}: {len(pidmap)} moves (CAB={cab})")

    out_map = {}

    if APK92.exists():
        print(f"Scanning 9.2.0 APK: {APK92.name} ...")
        with zipfile.ZipFile(APK92, "r") as z:
            bundles = [
                n for n in z.namelist()
                if n.startswith("assets/assetpack/") and n.endswith(".assetbundle")
                and "_lw" not in n and "portrait" not in n and "dialogue" not in n
                and "questboard" not in n and "arena" not in n
            ]
            for bn in bundles:
                scan_bundle_bytes(z.read(bn), moves_cabs, out_map)
        print(f"  After 9.2.0 scan: {len(out_map)} mapped alias moves")

    if XAPK301.exists():
        print(f"Scanning Netflix 3.0.1 XAPK: {XAPK301.name} ...")
        with zipfile.ZipFile(XAPK301, "r") as xz:
            for inner_name in xz.namelist():
                if inner_name.endswith(".apk"):
                    with zipfile.ZipFile(io.BytesIO(xz.read(inner_name)), "r") as z:
                        for bn in z.namelist():
                            if bn.endswith(".assetbundle") and any(k in bn.lower() for k in ("chromia", "deadend")):
                                scan_bundle_bytes(z.read(bn), moves_cabs, out_map)
        print(f"  After 3.0.1 scan: {len(out_map)} mapped alias moves")

    lines = [f"{go}\t{alias}\t{real}" for (go, alias), real in sorted(out_map.items())]
    OUT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {OUT_FILE} ({len(lines)} entries)")


if __name__ == "__main__":
    main()

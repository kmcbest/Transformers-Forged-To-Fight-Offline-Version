import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

"""
Master all-in-one upgrade for Nautica (nautica_gs):
  1. Ranged 01/02/03: Starscream procedural clips + blued Hot Rod projectile_hotrod_ranged + Hot Rod audio
  2. Melee 6-move custom stitch:
       M1: Hot Rod M1  (agile3_normal_attackMedium_01_flykick_L)
       L1: Bee DOTM L1 (agile2_normal_attackLight_01_uppercut_R)
       L2: Hot Rod L1  (agile3_normal_attackLight_01_punch_body_L)
       L3: Hot Rod L3  (agile3_normal_attackLight_03_frontkick_L)
       L4: Dead End M2 (tactical2_normal_attackMedium_02_kick_l)
       M2: Bee DOTM M2 (agile2_normal_attackMedium_02_doublekick)
  3. SP3: Borrow Hot Rod SP3 Stage (TFormStage_Hotrod_cin_Special03 + Matinee + audio + 3 clips)
  4. SP2: Stitched Bumblebee DOTM SP2 + Waspinator fly-back recoil (Nautica_GS_attackSpecial_02)
       + Hit 2 (f=23): spinning 3D cha_nautica_wrench projectile (projectile_nautica_wrench)
       + Hit 5 (f=50): blued Hot Rod SP2 final bullet (projectile_hotrod_bullet)
"""

import copy
import io
import json
import math
import shutil
import struct
from pathlib import Path
import numpy as np
import UnityPy
from UnityPy.streams import EndianBinaryReader
from UnityPy.files.ObjectReader import ObjectReader

ROOT = Path(r"E:\Agent\TFTF-blender")
sys.path.insert(0, str(ROOT / "tools"))
from generate_bugbite_assets import (
    collect_closure,
    _build_ext_file_id_map,
    _find_matching_dst_type_id,
    commit_obj_typetree,
    iter_pptrs_in_tree,
)


def _default_for_node(node):
    t = node.m_Type
    if t in ("bool",):
        return False
    if t in ("SInt8", "UInt8", "char", "SInt16", "UInt16", "int", "SInt32", "UInt32", "unsigned int", "SInt64", "UInt64", "Type*"):
        return 0
    if t in ("float", "double"):
        return 0.0
    if t == "string":
        return ""
    if t in ("vector", "Array", "set", "staticvector") or (node.m_Children and node.m_Children[0].m_Type == "Array"):
        return []
    out = {}
    for ch in node.m_Children:
        out[ch.m_Name] = _default_for_node(ch)
    return out


def _reconcile_dict_to_node(d, node):
    """Fill any missing fields required by dst_sf's Unity 2021 TypeTree node."""
    if not isinstance(d, dict) or not node.m_Children:
        return d
    for ch in node.m_Children:
        nm = ch.m_Name
        if nm not in d:
            d[nm] = _default_for_node(ch)
        elif isinstance(d[nm], dict):
            _reconcile_dict_to_node(d[nm], ch)
        elif isinstance(d[nm], list) and ch.m_Children:
            arr_node = ch.m_Children[0] if ch.m_Children[0].m_Type == "Array" else ch
            elem_node = arr_node.m_Children[1] if len(arr_node.m_Children) >= 2 else None
            if elem_node is not None:
                for item in d[nm]:
                    if isinstance(item, dict):
                        _reconcile_dict_to_node(item, elem_node)
    return d


def clone_closure_into_sf(src_sf, dst_sf, root_pids):
    """Clone reachable local objects from src_sf into dst_sf, reusing identical-class shared assets
    (MonoScript, Shader, Texture2D, Material, Mesh, AudioClip, etc.) if already present in dst_sf."""
    local_pids, _ = collect_closure(src_sf, root_pids)
    ext_map = _build_ext_file_id_map(src_sf, dst_sf)

    existing_tp_script_keys = {}
    mb_type_map = {}
    non_mb_type_map = {}
    for idx, tp in enumerate(dst_sf.types):
        if tp.class_id == 114 and tp.script_type_index >= 0:
            sref = dst_sf.script_types[tp.script_type_index]
            k = (sref.local_serialized_file_index, sref.local_identifier_in_file)
            existing_tp_script_keys[idx] = k
            mb_type_map.setdefault(k, idx)
        elif tp.class_id != 114:
            non_mb_type_map.setdefault((tp.class_id, tp.is_stripped_type, bytes(tp.old_type_hash) if tp.old_type_hash is not None else b""), idx)

    existing_script_keys = {
        (sref.local_serialized_file_index, sref.local_identifier_in_file)
        for sref in dst_sf.script_types
    }

    src_obj_to_dst_type_id = {}
    for pid in sorted(local_pids):
        src_obj = src_sf.objects[pid]
        src_tp = src_obj.serialized_type
        if pid in dst_sf.objects:
            if dst_sf.objects[pid].class_id == src_obj.class_id:
                continue  # identical shared asset already present in dst_sf!
            raise RuntimeError(f"PID collision with different class at {pid}: src={src_obj.type.name}, dst={dst_sf.objects[pid].type.name}")

        remapped_script_key = None
        if src_tp.class_id == 114:
            src_sref = src_sf.script_types[src_tp.script_type_index]
            orig_fid = src_sref.local_serialized_file_index
            remapped_fid = 0 if orig_fid == 0 else ext_map[orig_fid]
            remapped_script_key = (remapped_fid, src_sref.local_identifier_in_file)
            if remapped_script_key not in existing_script_keys:
                new_sref = copy.copy(src_sref)
                new_sref.local_serialized_file_index = remapped_script_key[0]
                new_sref.local_identifier_in_file = remapped_script_key[1]
                dst_sf.script_types.append(new_sref)
                existing_script_keys.add(remapped_script_key)
            dst_type_id = mb_type_map.get(remapped_script_key)
        else:
            dst_type_id = non_mb_type_map.get((src_tp.class_id, src_tp.is_stripped_type, bytes(src_tp.old_type_hash) if src_tp.old_type_hash is not None else b""))

        if dst_type_id is None:
            new_tp = copy.copy(src_tp)
            dst_type_id = len(dst_sf.types)
            dst_sf.types.append(new_tp)
            if src_tp.class_id == 114 and remapped_script_key is not None:
                existing_tp_script_keys[dst_type_id] = remapped_script_key
                mb_type_map[remapped_script_key] = dst_type_id
            elif src_tp.class_id != 114:
                non_mb_type_map[(src_tp.class_id, src_tp.is_stripped_type, bytes(src_tp.old_type_hash) if src_tp.old_type_hash is not None else b"")] = dst_type_id
        elif remapped_script_key is not None:
            existing_tp_script_keys[dst_type_id] = remapped_script_key

        src_obj_to_dst_type_id[pid] = dst_type_id

    dst_sf.script_types.sort(key=lambda s: (s.local_serialized_file_index, s.local_identifier_in_file))
    script_key_to_idx = {
        (sref.local_serialized_file_index, sref.local_identifier_in_file): idx
        for idx, sref in enumerate(dst_sf.script_types)
    }
    for tp_idx, key in existing_tp_script_keys.items():
        dst_sf.types[tp_idx].script_type_index = script_key_to_idx[key]

    cloned_pids = []
    for pid in sorted(local_pids):
        if pid in dst_sf.objects:
            continue
        src_obj = src_sf.objects[pid]
        dst_type_id = src_obj_to_dst_type_id[pid]
        dst_tp = dst_sf.types[dst_type_id]

        raw_bytes = src_obj.get_raw_data()
        reader = EndianBinaryReader(raw_bytes, endian=dst_sf.header.endian)
        new_obj = ObjectReader(
            assets_file=dst_sf,
            reader=reader,
            path_id=pid,
            type_id=dst_type_id,
            serialized_type=dst_tp,
            class_id=src_obj.class_id,
            type=src_obj.type,
            byte_start=0,
            byte_size=len(raw_bytes),
            is_destroyed=src_obj.is_destroyed,
            is_stripped=src_obj.is_stripped,
        )

        tree = src_obj.read_typetree()
        changed = False
        for pptr in iter_pptrs_in_tree(tree):
            fid = pptr.get("m_FileID", 0)
            target_pid = pptr.get("m_PathID", 0)
            if fid > 0 and target_pid != 0:
                new_fid = ext_map[fid]
                if new_fid != fid:
                    pptr["m_FileID"] = new_fid
                    changed = True

        need_reencode = changed or (src_obj.serialized_type.old_type_hash != dst_tp.old_type_hash)
        if need_reencode:
            if dst_tp.node is not None:
                _reconcile_dict_to_node(tree, dst_tp.node)
            commit_obj_typetree(new_obj, tree)
        else:
            new_obj.set_raw_data(raw_bytes)

        dst_sf.objects[pid] = new_obj
        cloned_pids.append(pid)

    return cloned_pids

DONOR_DIR = ROOT / "3rd-party-models/Nautica/upgrade_donors"
BACKUP_PATH = ROOT / "3rd-party-models/Nautica/backups/nautica_gs_pre_upgrade.assetbundle"
NAUTICA_AB = ROOT / "assets_redeco/nautica_gs.assetbundle"
MOVES_AB = ROOT / "assets_redeco/moves.assetbundle"
SP2_ASSETS_AB = ROOT / "toolchain/unity_build_project/AssetBundles/nautica_sp2_assets.assetbundle"
HEAVY_VEH_AB = ROOT / "tools/nautica/nautica_heavy_veh.assetbundle"
CLIFFJUMPER_AB = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\cliffjumper_gs_kabam_odr\cliffjumper_gs_kabam.assetbundle")
FX_PROC_AB = ROOT / "assets_redeco/character_fx_procedural.assetbundle"

# Stable custom PathIDs for new Nautica moves in moves.assetbundle
PID_MOVE_RANGED_01 = -7777777777777777731
PID_MOVE_RANGED_02 = -7777777777777777732
PID_MOVE_RANGED_03 = -7777777777777777733
PID_MOVE_LIGHT_04  = -7777777777777777734
PID_MOVE_SP2       = -7777777777777777722
PID_MOVE_HEAVY_SHOOT = -7777777777777777725

# Existing Nautica wrench Mesh & Material PIDs inside nautica_gs.assetbundle
PID_WRENCH_MESH = -777777777777770101
PID_WRENCH_MAT  = -777777777777770102


def ensure_externals(src_sf, dst_sf):
    """Ensure every FileIdentifier in src_sf.externals exists in dst_sf.externals."""
    existing = {e.path for e in dst_sf.externals}
    added = 0
    for ext in src_sf.externals:
        if ext.path not in existing:
            dst_sf.externals.append(copy.copy(ext))
            existing.add(ext.path)
            added += 1
    if added:
        print(f"  [+] Appended {added} missing externals from {src_sf.name} to {dst_sf.name}")


def tint_particle_systems(sf, root_go_pid, rgba, force_all=True):
    """Tint all ParticleSystems in a GameObject hierarchy toward rgba=(r,g,b,a)."""
    r, g, b, a = rgba
    # Walk transforms starting from root_go_pid
    tr_by_go = {}
    tr_children = {}
    for pid, o in sf.objects.items():
        if o.type.name == "Transform":
            tt = o.read_typetree()
            gpid = tt["m_GameObject"]["m_PathID"]
            tr_by_go[gpid] = pid
            tr_children[pid] = (gpid, [c["m_PathID"] for c in tt.get("m_Children", [])])

    if root_go_pid not in tr_by_go:
        return 0
    count = 0
    stack = [tr_by_go[root_go_pid]]
    while stack:
        tpid = stack.pop()
        gpid, ch = tr_children[tpid]
        stack.extend(ch)
        gtt = sf.objects[gpid].read_typetree()
        for cr in gtt.get("m_Component", []):
            cpid = cr["component"]["m_PathID"]
            co = sf.objects.get(cpid)
            if co and co.type.name == "Light":
                ltt = co.read_typetree()
                if "m_Color" in ltt and isinstance(ltt["m_Color"], dict):
                    ltt["m_Color"] = {"r": r, "g": g, "b": b, "a": a}
                    commit_obj_typetree(co, ltt)
                    count += 1
            elif co and co.type.name == "ParticleSystem":
                ptt = co.read_typetree()
                sc = ptt.get("InitialModule", {}).get("startColor", {})
                if "maxColor" in sc:
                    sc["maxColor"] = {"r": r, "g": g, "b": b, "a": a}
                if "minColor" in sc and force_all:
                    sc["minColor"] = {"r": r * 0.85, "g": g * 0.9, "b": b, "a": a}
                # Also shift ColorModule gradient keys if enabled
                cm = ptt.get("ColorModule", {})
                if cm.get("enabled") and "gradient" in cm:
                    for gk in ("maxGradient", "minGradient"):
                        gr = cm["gradient"].get(gk, {})
                        for k_idx in range(8):
                            ck = f"key{k_idx}"
                            if ck in gr and isinstance(gr[ck], dict) and "r" in gr[ck]:
                                orig = gr[ck]
                                # Preserve luminance/alpha, shift hue strongly toward cool blue
                                lum = max(0.35, 0.3 * orig["r"] + 0.59 * orig["g"] + 0.11 * orig["b"])
                                gr[ck] = {
                                    "r": min(1.0, r * lum * 1.15),
                                    "g": min(1.0, g * lum * 1.15),
                                    "b": min(1.0, b * max(0.8, lum * 1.25)),
                                    "a": orig.get("a", 1.0),
                                }
                commit_obj_typetree(co, ptt)
                count += 1
    return count


def append_audio_streams(src_bf, src_sf, dst_bf, dst_sf, cloned_pids):
    """For any cloned AudioClip in cloned_pids, copy its audio bytes from src .resource into dst .resource."""
    src_res_name = f"{src_sf.name}.resource"
    dst_res_name = f"{dst_sf.name}.resource"
    if src_res_name not in src_bf.files:
        return 0
    src_bytes = bytes(src_bf.files[src_res_name].bytes)
    dst_buf = bytearray(bytes(dst_bf.files[dst_res_name].bytes))
    expected_src = f"archive:/{dst_sf.name}/{dst_res_name}"
    copied = 0
    for pid in cloned_pids:
        obj = dst_sf.objects.get(pid)
        if obj and obj.type.name == "AudioClip":
            tt = obj.read_typetree()
            res = tt.get("m_Resource", {})
            off = res.get("m_Offset", 0)
            sz = res.get("m_Size", 0)
            if sz > 0:
                chunk = src_bytes[off : off + sz]
                new_off = len(dst_buf)
                dst_buf.extend(chunk)
                res["m_Offset"] = new_off
                res["m_Size"] = sz
                res["m_Source"] = expected_src
                commit_obj_typetree(obj, tt)
                copied += 1
    if copied:
        old_flags = getattr(dst_bf.files[dst_res_name], "flags", 0)
        new_r = EndianBinaryReader(bytes(dst_buf))
        new_r.flags = old_flags
        dst_bf.files[dst_res_name] = new_r
    return copied


def append_ress_streams(src_bf, src_sf, dst_bf, dst_sf, cloned_pids):
    """For any cloned Texture2D/Mesh in cloned_pids using .resS streaming, copy its exact bytes
    from src .resS into dst .resS and rewrite m_StreamData offset and path."""
    src_ress_name = f"{src_sf.name}.resS"
    dst_ress_name = f"{dst_sf.name}.resS"
    if src_ress_name not in src_bf.files or dst_ress_name not in dst_bf.files:
        return 0
    src_bytes = bytes(src_bf.files[src_ress_name].bytes)
    dst_buf = bytearray(bytes(dst_bf.files[dst_ress_name].bytes))
    expected_path = f"archive:/{dst_sf.name}/{dst_ress_name}"
    copied = 0
    for pid in cloned_pids:
        obj = dst_sf.objects.get(pid)
        if obj and obj.type.name in ("Texture2D", "Mesh"):
            tt = obj.read_typetree()
            sd = tt.get("m_StreamData")
            if isinstance(sd, dict):
                off = int(sd.get("offset", 0) or 0)
                sz = int(sd.get("size", 0) or 0)
                p = sd.get("path", "") or ""
                if sz > 0 and p.lower().endswith(".ress"):
                    assert off + sz <= len(src_bytes), (
                        f"{obj.type.name} {tt.get('m_Name')} stream {off}+{sz} > {src_ress_name} len {len(src_bytes)}"
                    )
                    while len(dst_buf) % 4 != 0:
                        dst_buf.append(0)
                    new_off = len(dst_buf)
                    dst_buf.extend(src_bytes[off : off + sz])
                    sd["offset"] = new_off
                    sd["path"] = expected_path
                    commit_obj_typetree(obj, tt)
                    copied += 1
    if copied:
        old_flags = getattr(dst_bf.files[dst_ress_name], "flags", 0)
        new_r = EndianBinaryReader(bytes(dst_buf))
        new_r.flags = old_flags
        dst_bf.files[dst_ress_name] = new_r
    return copied


def clone_single_clip_safe(src_sf, dst_sf, clip_pid):
    """Clone a standalone AnimationClip from src_sf into dst_sf (safe across Unity versions via raw bytes)."""
    if clip_pid in dst_sf.objects:
        return clip_pid
    ensure_externals(src_sf, dst_sf)
    cloned = clone_closure_into_sf(src_sf, dst_sf, [clip_pid])
    return clip_pid


def rebind_nautica_fingers(sf):
    """Map and smoothly rebind Nautica's LeftHand/RightHand vertices onto Chromia's
    exact 30-finger-bone pivots while keeping Avatar, Transforms, and m_BindPose 100% intact.
    """
    MESH_PID = 6444482403747495048
    MAIN_SMR_PID = 6501781400811148896
    smr_tt = sf.objects[MAIN_SMR_PID].read_typetree()
    bnames = [sf.objects[sf.objects[b["m_PathID"]].read_typetree()["m_GameObject"]["m_PathID"]].read().m_Name for b in smr_tt["m_Bones"]]
    bidx = {bn: i for i, bn in enumerate(bnames)}

    mesh_obj = sf.objects[MESH_PID]
    mtt = mesh_obj.read_typetree()
    bps = mtt["m_BindPose"]

    def bp_world_pos(i):
        b = bps[i]
        R = np.array([
            [b["e00"], b["e01"], b["e02"]],
            [b["e10"], b["e11"], b["e12"]],
            [b["e20"], b["e21"], b["e22"]],
        ], dtype=np.float64)
        t = np.array([b["e03"], b["e13"], b["e23"]], dtype=np.float64)
        return -R.T @ t

    def smooth01(e0, e1, x):
        if abs(e1 - e0) < 1e-6:
            return 1.0 if x >= e1 else 0.0
        t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
        return t * t * (3.0 - 2.0 * t)

    def make_seg_frame(a, b, s_side, is_thumb=False):
        t = (b - a)
        t = t / max(np.linalg.norm(t), 1e-8)
        if is_thumb:
            # B along +Y (upward), N = T x B
            up = np.array([0.0, 1.0, 0.0])
            n = np.cross(t, up)
            n = n / max(np.linalg.norm(n), 1e-8)
            bvec = np.cross(n, t)
        else:
            # Z is lateral axis between fingers; N = outward back-of-hand (~ +/-X)
            lat = np.array([0.0, 0.0, 1.0])
            n = np.cross(lat, t)
            n = n / max(np.linalg.norm(n), 1e-8)
            if n[0] * s_side < 0:
                n = -n
            bvec = np.cross(t, n)
        return t, n, bvec

    def eval_spine_at(pts, s_side, s_param, is_thumb=False):
        lens = [0.0]
        for a, b in zip(pts[:-1], pts[1:]):
            lens.append(lens[-1] + float(np.linalg.norm(b - a)))
        k = len(pts) - 2
        for idx_s in range(len(pts) - 1):
            if s_param <= lens[idx_s + 1] or idx_s == len(pts) - 2:
                k = idx_s
                break
        seg_len = max(lens[k + 1] - lens[k], 1e-8)
        u = (s_param - lens[k]) / seg_len
        origin = pts[k] + u * (pts[k + 1] - pts[k])
        t, n, b = make_seg_frame(pts[k], pts[k + 1], s_side, is_thumb=is_thumb)
        return origin, t, n, b, lens

    def proj_spine(pt, pts, s_side, is_thumb=False):
        lens = [0.0]
        for a, b in zip(pts[:-1], pts[1:]):
            lens.append(lens[-1] + float(np.linalg.norm(b - a)))
        best_d2 = 1e9
        best_res = None
        for k, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
            ab = b - a
            ab2 = float(np.dot(ab, ab))
            u = float(np.dot(pt - a, ab) / max(ab2, 1e-8))
            u_c = min(1.0, u) if k == 0 else (max(0.0, u) if k == len(pts) - 2 else max(0.0, min(1.0, u)))
            q = a + u_c * ab
            d2 = float(np.dot(pt - q, pt - q))
            if d2 < best_d2:
                best_d2 = d2
                t, n, bv = make_seg_frame(a, b, s_side, is_thumb=is_thumb)
                diff = pt - q
                best_res = (lens[k] + u_c * (lens[k + 1] - lens[k]), float(np.dot(diff, n)), float(np.dot(diff, bv)), t, n, bv, lens)
        return best_res

    vc = mtt["m_VertexData"]["m_VertexCount"]
    vd = bytearray(bytes(mtt["m_VertexData"]["m_DataSize"]))
    strides = {}
    for ch in mtt["m_VertexData"]["m_Channels"]:
        if ch["dimension"] > 0:
            s = ch["stream"]
            bsz = {0: 4, 1: 2, 2: 1, 3: 1, 4: 2, 5: 2, 6: 1, 7: 1, 8: 2, 9: 2, 10: 4, 11: 4}.get(ch["format"], 4)
            strides[s] = max(strides.get(s, 0), ch["offset"] + ch["dimension"] * bsz)
    stream_offs = {}
    cur = 0
    for s in sorted(strides):
        cur = (cur + 15) & ~15
        stream_offs[s] = cur
        cur += strides[s] * vc

    ch12, ch13 = mtt["m_VertexData"]["m_Channels"][12], mtt["m_VertexData"]["m_Channels"][13]
    off0, st0 = stream_offs[0], strides[0]
    offw, stw = stream_offs[ch12["stream"]], strides[ch12["stream"]]

    rebound_counts = {}
    moved_verts = 0
    for side, s_side in (("Left", -1.0), ("Right", 1.0)):
        hand_bn = f"{side}Hand"
        hand_bi = bidx[hand_bn]
        w_pos = bp_world_pos(hand_bi)  # (±1.285, 4.619, -0.037)

        # Source Nautica finger splines & Target Chromia authoritative finger spines
        src_spines = {
            "Index":  [np.array([s_side * 1.290, 4.395,  0.088]), np.array([s_side * 1.220, 4.290,  0.090]), np.array([s_side * 1.140, 4.200,  0.075]), np.array([s_side * 1.080, 4.115,  0.068])],
            "Middle": [np.array([s_side * 1.310, 4.385, -0.007]), np.array([s_side * 1.250, 4.270, -0.006]), np.array([s_side * 1.180, 4.180, -0.008]), np.array([s_side * 1.110, 4.100, -0.010])],
            "Ring":   [np.array([s_side * 1.320, 4.395, -0.140]), np.array([s_side * 1.260, 4.295, -0.144]), np.array([s_side * 1.200, 4.215, -0.142]), np.array([s_side * 1.130, 4.148, -0.142])],
            "Pinky":  [np.array([s_side * 1.290, 4.405, -0.248]), np.array([s_side * 1.220, 4.330, -0.254]), np.array([s_side * 1.190, 4.285, -0.258]), np.array([s_side * 1.140, 4.260, -0.262])],
            "Thumb":  [np.array([s_side * 1.155, 4.545,  0.135]), np.array([s_side * 1.140, 4.555,  0.172]), np.array([s_side * 1.125, 4.558,  0.208]), np.array([s_side * 1.125, 4.545,  0.238])],
        }
        tip_offsets = {
            "Index":  np.array([0.0, -0.125, 0.0]),
            "Middle": np.array([0.0, -0.135, 0.0]),
            "Ring":   np.array([0.0, -0.115, 0.0]),
            "Pinky":  np.array([0.0, -0.075, 0.0]),
            "Thumb":  np.array([0.0,  0.000, 0.085]),
        }
        dst_spines = {}
        for fn in ("Index", "Middle", "Ring", "Pinky", "Thumb"):
            p1 = bp_world_pos(bidx[f"{hand_bn}{fn}1"])
            p2 = bp_world_pos(bidx[f"{hand_bn}{fn}2"])
            p3 = bp_world_pos(bidx[f"{hand_bn}{fn}3"])
            dst_spines[fn] = [p1, p2, p3, p3 + tip_offsets[fn]]

        # Precompute source & target cumulative arc lengths
        def arc_lens(pts):
            L = [0.0]
            for a, b in zip(pts[:-1], pts[1:]):
                L.append(L[-1] + float(np.linalg.norm(b - a)))
            return L

        src_lens = {fn: arc_lens(src_spines[fn]) for fn in src_spines}
        dst_lens = {fn: arc_lens(dst_spines[fn]) for fn in dst_spines}

        for vi in range(vc):
            bw_off = offw + vi * stw
            b0 = struct.unpack_from("<I", vd, bw_off + ch13["offset"])[0]
            w0 = struct.unpack_from("<f", vd, bw_off + ch12["offset"])[0]
            if b0 != hand_bi or w0 < 0.5:
                continue

            pt = np.array(struct.unpack_from("<3f", vd, off0 + vi * st0), dtype=np.float64)
            nrm = np.array(struct.unpack_from("<3f", vd, off0 + vi * st0 + 12), dtype=np.float64)
            px, py, pz = pt[0], pt[1], pt[2]

            # Classify Thumb vs 4 Fingers vs Palm
            if pz >= 0.132 and abs(px) < 1.24 and py >= 4.435:
                fn = "Thumb"
                s_src, dn, db, t_s, n_s, b_s, ls = proj_spine(pt, src_spines[fn], s_side, is_thumb=True)
                ld = dst_lens[fn]
                # Piecewise map arc length [0, ls1, ls2, ls3] -> [0, ld1, ld2, ld3]
                if s_src <= 0.0:
                    s_dst = s_src * (ld[1] / max(ls[1], 1e-6))
                elif s_src <= ls[1]:
                    s_dst = s_src / ls[1] * ld[1]
                elif s_src <= ls[2]:
                    s_dst = ld[1] + (s_src - ls[1]) / (ls[2] - ls[1]) * (ld[2] - ld[1])
                else:
                    s_dst = ld[2] + (s_src - ls[2]) / max(ls[3] - ls[2], 1e-6) * (ld[3] - ld[2])
                # Clamp palm-side thumb flare cleanly
                if s_dst < 0.0:
                    blend_p = smooth01(-0.08, 0.0, s_dst)
                    orig_d, t_d, n_d, b_d, _ = eval_spine_at(dst_spines[fn], s_side, 0.0, is_thumb=True)
                    pt_thumb = orig_d + t_d * s_dst + n_d * (dn * 1.15) + b_d * (db * 1.15)
                    pt_new = pt * (1.0 - blend_p) + pt_thumb * blend_p
                    nrm_new = nrm
                else:
                    orig_d, t_d, n_d, b_d, _ = eval_spine_at(dst_spines[fn], s_side, s_dst, is_thumb=True)
                    pt_new = orig_d + n_d * (dn * 1.15) + b_d * (db * 1.15)
                    c_n = float(np.dot(nrm, n_s)); c_b = float(np.dot(nrm, b_s)); c_t = float(np.dot(nrm, t_s))
                    nrm_new = c_t * t_d + c_n * n_d + c_b * b_d
                    nrm_new /= max(np.linalg.norm(nrm_new), 1e-8)

                # Weight assignment along Chromia Thumb Z (0.174 -> 0.319 -> 0.468)
                tz = pt_new[2]
                if tz <= 0.135:
                    weights = [(hand_bi, 1.0)]
                elif tz < 0.205:
                    t = smooth01(0.135, 0.205, tz)
                    weights = [(bidx[f"{hand_bn}Thumb1"], t), (hand_bi, 1.0 - t)]
                elif tz <= 0.285:
                    weights = [(bidx[f"{hand_bn}Thumb1"], 1.0)]
                elif tz < 0.355:
                    t = smooth01(0.285, 0.355, tz)
                    weights = [(bidx[f"{hand_bn}Thumb2"], t), (bidx[f"{hand_bn}Thumb1"], 1.0 - t)]
                elif tz <= 0.435:
                    weights = [(bidx[f"{hand_bn}Thumb2"], 1.0)]
                elif tz < 0.505:
                    t = smooth01(0.435, 0.505, tz)
                    weights = [(bidx[f"{hand_bn}Thumb3"], t), (bidx[f"{hand_bn}Thumb2"], 1.0 - t)]
                else:
                    weights = [(bidx[f"{hand_bn}Thumb3"], 1.0)]

            elif py < 4.425:
                # 4 Fingers cleanly un-curved & stretched onto Chromia's downward pivots
                if pz >= 0.037:
                    fn = "Index"
                elif pz >= -0.077:
                    fn = "Middle"
                elif pz >= -0.200:
                    fn = "Ring"
                else:
                    fn = "Pinky"
                s_src, dn, db, t_s, n_s, b_s, ls = proj_spine(pt, src_spines[fn], s_side, is_thumb=False)
                ld = dst_lens[fn]
                if s_src <= 0.0:
                    s_dst = s_src * 1.45
                elif s_src <= ls[1]:
                    s_dst = s_src / ls[1] * ld[1]
                elif s_src <= ls[2]:
                    s_dst = ld[1] + (s_src - ls[1]) / (ls[2] - ls[1]) * (ld[2] - ld[1])
                else:
                    s_dst = ld[2] + (s_src - ls[2]) / max(ls[3] - ls[2], 1e-6) * (ld[3] - ld[2])
                orig_d, t_d, n_d, b_d, _ = eval_spine_at(dst_spines[fn], s_side, max(0.0, s_dst), is_thumb=False)
                if s_dst < 0.0:
                    orig_d = dst_spines[fn][0] + t_d * s_dst
                pt_new = orig_d + n_d * (dn * 1.15) + b_d * (db * 1.08)
                c_n = float(np.dot(nrm, n_s)); c_b = float(np.dot(nrm, b_s)); c_t = float(np.dot(nrm, t_s))
                nrm_new = c_t * t_d + c_n * n_d + c_b * b_d
                nrm_new /= max(np.linalg.norm(nrm_new), 1e-8)

                # Smooth joint weights around Chromia's exact Y pivots
                y1, y2, y3 = dst_spines[fn][0][1], dst_spines[fn][1][1], dst_spines[fn][2][1]
                vy = pt_new[1]
                b_half = 0.055
                if vy >= y1 + b_half:
                    weights = [(hand_bi, 1.0)]
                elif vy > y1 - b_half:
                    t = smooth01(y1 + b_half, y1 - b_half, vy)
                    weights = [(bidx[f"{hand_bn}{fn}1"], t), (hand_bi, 1.0 - t)]
                elif vy >= y2 + b_half:
                    weights = [(bidx[f"{hand_bn}{fn}1"], 1.0)]
                elif vy > y2 - b_half:
                    t = smooth01(y2 + b_half, y2 - b_half, vy)
                    weights = [(bidx[f"{hand_bn}{fn}2"], t), (bidx[f"{hand_bn}{fn}1"], 1.0 - t)]
                elif vy >= y3 + b_half:
                    weights = [(bidx[f"{hand_bn}{fn}2"], 1.0)]
                elif vy > y3 - b_half:
                    t = smooth01(y3 + b_half, y3 - b_half, vy)
                    weights = [(bidx[f"{hand_bn}{fn}3"], t), (bidx[f"{hand_bn}{fn}2"], 1.0 - t)]
                else:
                    weights = [(bidx[f"{hand_bn}{fn}3"], 1.0)]
            else:
                # Palm (Y >= 4.425, excluding Thumb): smoothly bridge wrist (Y=4.619 -> 0 displacement) down to knuckles (Y=4.425 -> Y=4.086)!
                u_palm = max(0.0, min(1.0, (4.619 - py) / (4.619 - 4.425)))
                y_target = 4.619 - u_palm * (4.619 - 4.086)
                z_src_c = -0.075
                z_dst_c = -0.005
                z_stretch = 1.0 + 0.24 * (u_palm ** 1.4)
                pt_new = np.array([px, y_target, (pz - z_src_c) * z_stretch + (z_src_c + u_palm * (z_dst_c - z_src_c))])
                nrm_new = nrm
                weights = [(hand_bi, 1.0)]

            struct.pack_into("<3f", vd, off0 + vi * st0, float(pt_new[0]), float(pt_new[1]), float(pt_new[2]))
            struct.pack_into("<3f", vd, off0 + vi * st0 + 12, float(nrm_new[0]), float(nrm_new[1]), float(nrm_new[2]))
            weights.sort(key=lambda x: -x[1])
            while len(weights) < 4:
                weights.append((0, 0.0))
            struct.pack_into("<4f", vd, bw_off + ch12["offset"], *[x[1] for x in weights[:4]])
            struct.pack_into("<4I", vd, bw_off + ch13["offset"], *[x[0] for x in weights[:4]])
            rebound_counts[bnames[weights[0][0]]] = rebound_counts.get(bnames[weights[0][0]], 0) + 1
            moved_verts += 1

    mtt["m_VertexData"]["m_DataSize"] = bytes(vd)
    commit_obj_typetree(mesh_obj, mtt)
    non_palm = {k: v for k, v in rebound_counts.items() if k not in ("LeftHand", "RightHand")}
    assert len(non_palm) == 30, f"Expected all 30 finger bones to get vertices, got {len(non_palm)}: {sorted(non_palm.keys())}"
    print(f"  [+] Pivot-aligned & rebound {moved_verts} hand verts across all 30 finger bones ({sum(non_palm.values())} finger verts; Avatar/Transform untouched)")


def patch_moves_bundle():
    print("\n=== PATCHING assets_redeco/moves.assetbundle ===")
    env = UnityPy.load(str(MOVES_AB))
    sf = list(env.assets)[0]
    by_name = {}
    template_obj = None
    for pid, o in sf.objects.items():
        if o.type.name == "TextAsset":
            d = o.read()
            by_name[d.m_Name] = (pid, o, d.m_Script)
            if template_obj is None:
                template_obj = o

    def upsert_move(pid, name, move_dict):
        raw_str = json.dumps(move_dict, indent=4, ensure_ascii=False)
        if pid in sf.objects:
            obj = sf.objects[pid]
            tt = obj.read_typetree()
            tt["m_Name"] = name
            tt["m_Script"] = raw_str
            commit_obj_typetree(obj, tt)
            print(f"  [~] Updated move {name} (PID={pid})")
        else:
            raw_bytes = template_obj.get_raw_data()
            reader = EndianBinaryReader(raw_bytes, endian=sf.header.endian)
            new_obj = ObjectReader(
                assets_file=sf,
                reader=reader,
                path_id=pid,
                type_id=template_obj.type_id,
                serialized_type=template_obj.serialized_type,
                class_id=template_obj.class_id,
                type=template_obj.type,
                byte_start=0,
                byte_size=len(raw_bytes),
                is_destroyed=False,
                is_stripped=False,
            )
            tt = template_obj.read_typetree()
            tt["m_Name"] = name
            tt["m_Script"] = raw_str
            commit_obj_typetree(new_obj, tt)
            sf.objects[pid] = new_obj
            # Also register in AssetBundle m_Container so UnityPy/runtime lookup sees it
            for o in sf.objects.values():
                if o.type.name == "AssetBundle":
                    ab_tt = o.read_typetree()
                    key = f"assets/bundles/movedata/{name}.txt"
                    container = [c for c in ab_tt["m_Container"] if name not in c[0]]
                    container.append((key, {"preloadIndex": 0, "preloadSize": 0, "asset": {"m_FileID": 0, "m_PathID": pid}}))
                    ab_tt["m_Container"] = container
                    commit_obj_typetree(o, ab_tt)
                    break
            print(f"  [+] Created move {name} (PID={pid})")

    # 1. Ranged 01/02/03: Starscream burst timing + Hot Rod projectile_hotrod_ranged + blue muzzle flash
    for idx, (src_nm, dst_nm, dst_pid) in enumerate([
        ("move_attackRanged_starscream_burst_01", "move_nautica_gs_ranged_01", PID_MOVE_RANGED_01),
        ("move_attackRanged_starscream_burst_02", "move_nautica_gs_ranged_02", PID_MOVE_RANGED_02),
        ("move_attackRanged_starscream_burst_03", "move_nautica_gs_ranged_03", PID_MOVE_RANGED_03),
    ], start=1):
        md = json.loads(by_name[src_nm][2])
        md["moves"]["id"] = dst_nm
        for ev in md["moves"]["events"]:
            if ev.get("mn") == src_nm:
                ev["mn"] = dst_nm
            if ev.get("type") == "ProjectileMoveEvent":
                ev["pn"] = "projectile_hotrod_ranged"
                ranged_proj_pos = {
                    1: {"x": 0.51, "y": 6.99, "z": 3.94},
                    2: {"x": 0.68, "y": 6.19, "z": 3.45},
                    3: {"x": 0.74, "y": 6.37, "z": 3.52},
                }
                ev["po"] = {"o": ranged_proj_pos[idx], "s": 1}
            elif ev.get("type") == "ParticleMoveEvent" and "muzzle" in str(ev.get("pn", "")).lower():
                ev["pn"] = "fx_p_hotrod_muzzle_blue_flash"
                if idx in (1, 3):
                    ev["ref"] = {"r": "character_model/Reference/Hips/Spine/Spine1/LeftShoulder/LeftArm/LeftArmRoll/LeftForeArm", "t": 1}
                    ev["po"] = {"o": {"x": -1.392, "y": 0.765, "z": -0.055}, "s": 1}
                else:
                    ev["ref"] = {"r": "character_model/Reference/Hips/Spine/Spine1/RightShoulder/RightArm/RightArmRoll/RightForeArm", "t": 1}
                    ev["po"] = {"o": {"x": -1.392, "y": -0.765, "z": -0.055}, "s": 1}
                ev["ro"] = {"o": {"x": 0.0, "y": 0.0, "z": 0.0}, "s": 1}
        upsert_move(dst_pid, dst_nm, md)

    # 2. LightAttack04: Agile L4 windows + hit frame aligned to Dead End M2 (f=5)
    l4_md = json.loads(by_name["move_agile_attack_light_04"][2])
    l4_md["moves"]["id"] = "move_nautica_gs_attack_light_04"
    for ev in l4_md["moves"]["events"]:
        if ev.get("mn") == "move_agile_attack_light_04":
            ev["mn"] = "move_nautica_gs_attack_light_04"
        if ev.get("type") == "HitMoveEvent" and ev.get("f") == 4:
            ev["f"] = 5
    upsert_move(PID_MOVE_LIGHT_04, "move_nautica_gs_attack_light_04", l4_md)

    # 3. SpecialAttack02: Bumblebee DOTM SP2 -> Hit 2 spinning wrench (f=23) + Hit 5 blued Hot Rod SP2 bullet (f=50)
    sp2_md = json.loads(by_name["move_bumblebee_special_02"][2])
    sp2_md["moves"]["id"] = "move_nautica_gs_special_02"
    new_events = []
    for ev in sp2_md["moves"]["events"]:
        if ev.get("mn") == "move_bumblebee_special_02":
            ev["mn"] = "move_nautica_gs_special_02"
        et = ev.get("type")
        f = ev.get("f", ev.get("sf"))
        if et == "ProjectileMoveEvent":
            if f == 23:
                # Hit 2: Spinning 3D Wrench Throw!
                ev["pn"] = "projectile_nautica_wrench"
                ev["spd"] = 105
                ev["po"] = {"o": {"x": 0.0, "y": 8.2, "z": 6.0}, "s": 1}
                ev["hd"]["dam"] = 0.1
                ev["hd"]["db"] = False
                ev["hd"]["kb"] = 8
            elif f == 50:
                # Hit 5: Blued Hot Rod SP2 Final Shot!
                ev["pn"] = "projectile_hotrod_bullet"
                ev["spd"] = 120
                ev["po"] = {"o": {"x": 0.0, "y": 5.2, "z": 5.8}, "s": 1}
                ev["hd"]["dam"] = 0.3
                ev["hd"]["db"] = True
                ev["hd"]["kb"] = 22
        elif et == "ParticleMoveEvent" and f == 50 and "muzzle" in str(ev.get("pn", "")).lower():
            ev["pn"] = "fx_p_hotrod_muzzle_blue_flash"
        new_events.append(ev)

    # Add crisp blue muzzle flash + Hot Rod fire sound at f=50 if not already present
    has_f50_audio = any(e.get("type") == "CharacterAudioMoveEvent" and e.get("f") == 50 for e in new_events)
    if not has_f50_audio:
        new_events.append({
            "sc": [], "inf": False, "type": "CharacterAudioMoveEvent",
            "tar": 0, "mn": "move_nautica_gs_special_02", "fl": 1,
            "dn": "CharacterAudioMoveEvent-nautica-sp2-f50", "en": "gen_projectile_fire",
            "cc": 0, "id": -77775001, "f": 50
        })
    sp2_md["moves"]["events"] = new_events
    upsert_move(PID_MOVE_SP2, "move_nautica_gs_special_02", sp2_md)

    # 4. Ranged Heavy Cannon (Mode 0 default): derived from move_heavy_cliffjumper_gs_shoot
    # Aligned to Nautica submarine dorsal turret cannon muzzle (0.00, 3.63, -1.03) in Character Root space
    hv_md = json.loads(by_name["move_heavy_cliffjumper_gs_shoot"][2])
    hv_md["moves"]["id"] = "move_heavy_nautica_shoot"
    hv_events = []
    for ev in hv_md["moves"]["events"]:
        if ev.get("mn") == "move_heavy_cliffjumper_gs_shoot":
            ev["mn"] = "move_heavy_nautica_shoot"
        et = ev.get("type")
        if et == "PropMoveEvent" and ev.get("p") == "sword":
            continue
        elif et == "PlayPropAnimatorStateMoveEvent" and ev.get("pn") == "transformed":
            ev["sn"] = "SpecialAttack01"
        elif et == "TransformMoveEvent":
            ev["State"] = "HeavyAttack"
        elif et == "ParticleMoveEvent" and ev.get("pn") == "fx_p_heavy_projectile_ignition":
            ev["pn"] = "fx_p_nautica_heavy_ignition"
            ev["ref"] = {"r": "", "t": 2}
            ev["atr"] = {"r": "", "t": 2}
            ev["po"] = {"o": {"x": 0.0, "y": 3.63, "z": -1.03}, "s": 1}
            ev["ro"] = {"o": {"x": 0.0, "y": 0.0, "z": 0.0}, "s": 1}
        elif et == "ProjectileMoveEvent":
            ev["pn"] = "projectile_nautica_heavy_cannon"
            ev["dn"] = "projectile_nautica_heavy_cannon"
            ev["ref"] = {"r": "", "t": 2}
            ev["po"] = {"o": {"x": 0.0, "y": 3.63, "z": -1.03}, "s": 1}
        hv_events.append(ev)
    hv_md["moves"]["events"] = hv_events
    upsert_move(PID_MOVE_HEAVY_SHOOT, "move_heavy_nautica_shoot", hv_md)

    total_moves = sum(1 for o in sf.objects.values() if o.type.name == "TextAsset")
    assert total_moves >= 945, f"Moves count dropped below 945: {total_moves}"
    MOVES_AB.write_bytes(env.file.save(packer="lz4"))
    print(f"  [OK] Saved {MOVES_AB.name} (total moves = {total_moves}, >= 945 verified!)")


def upgrade_nautica_bundle():
    print("\n=== UPGRADING assets_redeco/nautica_gs.assetbundle ===")
    BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not BACKUP_PATH.exists():
        shutil.copy2(NAUTICA_AB, BACKUP_PATH)
        print(f"  [+] Saved clean backup -> {BACKUP_PATH.name}")
    else:
        print(f"  [*] Loading from clean backup -> {BACKUP_PATH.name}")

    env_n = UnityPy.load(str(BACKUP_PATH))
    n_bf = env_n.file
    n_sf = list(env_n.assets)[0]

    env_hr = UnityPy.load(str(DONOR_DIR / "hotrod_cin_tlk.assetbundle"))
    hr_bf, hr_sf = env_hr.file, list(env_hr.assets)[0]

    env_bee = UnityPy.load(str(DONOR_DIR / "bumblebee_cin_dotm.assetbundle"))
    bee_bf, bee_sf = env_bee.file, list(env_bee.assets)[0]

    env_de = UnityPy.load(str(ROOT / "assets_netflix/deadend_gs_deluxe2015.assetbundle"))
    de_bf, de_sf = env_de.file, list(env_de.assets)[0]

    env_dr = UnityPy.load(str(DONOR_DIR / "drift_cin_aoe.assetbundle"))
    dr_bf, dr_sf = env_dr.file, list(env_dr.assets)[0]

    env_fx = UnityPy.load(str(DONOR_DIR / "character_fx.assetbundle"))
    fx_bf, fx_sf = env_fx.file, list(env_fx.assets)[0]

    RHINOX_AB = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\rhinox_gs_voyager2014_odr\rhinox_gs_voyager2014.assetbundle")
    env_rh = UnityPy.load(str(RHINOX_AB))
    rh_bf, rh_sf = env_rh.file, list(env_rh.assets)[0]

    env_sp2 = UnityPy.load(str(SP2_ASSETS_AB))
    sp2_sf = list(env_sp2.assets)[0]

    env_cj = UnityPy.load(str(CLIFFJUMPER_AB))
    cj_bf, cj_sf = env_cj.file, list(env_cj.assets)[0]

    env_fxp = UnityPy.load(str(FX_PROC_AB))
    fxp_bf, fxp_sf = env_fxp.file, list(env_fxp.assets)[0]

    env_hveh = UnityPy.load(str(HEAVY_VEH_AB))
    hveh_sf = list(env_hveh.assets)[0]

    # Ensure all needed externals exist on nautica_gs
    for donor_sf in (hr_sf, bee_sf, de_sf, dr_sf, fx_sf, rh_sf, cj_sf, fxp_sf):
        ensure_externals(donor_sf, n_sf)

    # ------------------------------------------------------------------
    # 1. CLONE BLUED HOT ROD FX LOCALLY FROM character_fx.assetbundle
    # ------------------------------------------------------------------
    print("\n[1] Cloning & blue-tinting Hot Rod projectile FX...")
    fx_pids = [
        1714986706103269831,  # fx_p_hotrod_projectile_thin
        2749388565190703513,  # fx_p_blue_projectile_impact
        -1005456743748603157, # fx_p_megatron_projectile (used by projectile_hotrod_bullet)
        -3529158365714988485, # fx_p_hotrod_time_gun_impact
    ]
    cloned_fx = clone_closure_into_sf(fx_sf, n_sf, fx_pids)
    fx_ress = append_ress_streams(fx_bf, fx_sf, n_bf, n_sf, cloned_fx)
    print(f"  [+] Cloned {len(cloned_fx)} local FX objects from character_fx (copied {fx_ress} .resS streams)")
    c1 = tint_particle_systems(n_sf, 1714986706103269831, (0.22, 0.72, 1.00, 1.00))
    c2 = tint_particle_systems(n_sf, 2749388565190703513, (0.25, 0.75, 1.00, 1.00))
    c3 = tint_particle_systems(n_sf, -1005456743748603157, (0.18, 0.66, 1.00, 1.00))
    c4 = tint_particle_systems(n_sf, -3529158365714988485, (0.30, 0.78, 1.00, 1.00))
    print(f"  [+] Blue-tinted ParticleSystems: ranged_thin={c1}, ranged_imp={c2}, sp2_orb={c3}, sp2_imp={c4}")

    # ------------------------------------------------------------------
    # 2. CLONE HOT ROD PROJECTILES, AUDIO, SP3 STAGE & CLIPS
    # ------------------------------------------------------------------
    print("\n[2] Cloning Hot Rod projectiles, audio, SP3 Stage, and clips...")
    hr_roots = [
        3683253808204892110,   # projectile_hotrod_ranged
        -8172610782387618255,  # projectile_hotrod_bullet
        -8488315327849496351,  # hotrod_projectile_fire GO
        -6267365813540021940,  # hotrod_projectile_impact GO
        -363317434699148162,   # TFormStage_Hotrod_cin_Special03
        2633305636561924460,   # Matinee_Hotrod_cin_Special03
        -4477103387377590904,  # hotrod_special_3 audio GO
        3153426709880647842,   # hotrod_cin_attackSpecial_03
        -8788389767652311756,  # hotrod_cin_attackSpecial_03_hitReaction
        9034912434185197894,   # hotrod_cin_attackSpecial_03_transformed
        -3457439496828779819,  # Hot Rod M1: agile3_normal_attackMedium_01_flykick_L
        -6461697018364290422,  # Hot Rod L1 (for Nautica L2): agile3_normal_attackLight_01_punch_body_L
    ]
    cloned_hr = clone_closure_into_sf(hr_sf, n_sf, hr_roots)
    n_audio = append_audio_streams(hr_bf, hr_sf, n_bf, n_sf, cloned_hr)
    hr_ress = append_ress_streams(hr_bf, hr_sf, n_bf, n_sf, cloned_hr)
    print(f"  [+] Cloned {len(cloned_hr)} objects from hotrod_cin_tlk (audio={n_audio}, .resS={hr_ress})")

    # Redirect projectile_hotrod_ranged & projectile_hotrod_bullet PrefabLists to our LOCAL blued FX!
    fx_local_set = set(fx_pids)
    for proj_go_pid in (3683253808204892110, -8172610782387618255):
        gtt = n_sf.objects[proj_go_pid].read_typetree()
        for cr in gtt["m_Component"]:
            co = n_sf.objects.get(cr["component"]["m_PathID"])
            if co and co.type.name == "MonoBehaviour":
                mtt = co.read_typetree()
                if "PrefabList" in mtt:
                    for item in mtt["PrefabList"]:
                        if item["Prefab"]["m_PathID"] in fx_local_set:
                            item["Prefab"]["m_FileID"] = 0
                    commit_obj_typetree(co, mtt)
                    print(f"  [+] Redirected {gtt['m_Name']} PrefabList to local blued FX")

    # Find fx_p_hotrod_muzzle_blue_flash GO inside TFormStage_Hotrod_cin_Special03 (or clone/reference it)
    n_gos = {pid: o.read().m_Name for pid, o in n_sf.objects.items() if o.type.name == "GameObject"}
    muzzle_pid = next((pid for pid, nm in n_gos.items() if nm == "fx_p_hotrod_muzzle_blue_flash"), None)
    print(f"  [*] Found fx_p_hotrod_muzzle_blue_flash GO PID={muzzle_pid}")

    # Remap all cloned particle Materials' Shaders -> character_fx (m_FileID=1) & deepen cool-blue projectile colors
    CFX_PARTICLE_SHADERS = {
        -6819097818903621761,  # EB/Particle/PBR/Base (358KB in fid=1)
        -4980342622372807555,  # EB/Particle/Warp/PBR/Base (29KB in fid=1)
        2706278084874911607,   # EB/Particle/PBR/Trail (95KB in fid=1)
        -8453841813291881953,  # EB/Particle/Uber/Front (11KB in fid=1)
    }
    BLUE_MAT_PIDS = {
        7986116701241355685,   # fx_m_blue_flare_large_a
        9095202836852390626,   # fx_m_hotrod_impact_color
        -4005654312356236932,  # fx_m_hotrod_impact_warp
        -3810795935175368622,  # fx_m_hit_master_flare_hotrod_a_ANIM
    }
    remapped_mats = 0
    blued_mats = 0
    for pid in set(cloned_fx) | set(cloned_hr):
        mo = n_sf.objects.get(pid)
        if not mo or mo.type.name != "Material":
            continue
        mtt = mo.read_typetree()
        sh = mtt.get("m_Shader", {})
        spid = int(sh.get("m_PathID", 0))
        changed = False
        if spid in CFX_PARTICLE_SHADERS and (sh.get("m_FileID", 0) != 1):
            mtt["m_Shader"] = {"m_FileID": 1, "m_PathID": spid}
            remapped_mats += 1
            changed = True
        if pid in BLUE_MAT_PIDS:
            for col_entry in mtt.get("m_SavedProperties", {}).get("m_Colors", []):
                cname, cval = col_entry[0], col_entry[1]
                if cname in ("_EmissiveColor", "_TintColor", "_Color", "_emissive_intensity_col"):
                    cval["r"] = min(float(cval["r"]) * 0.25, 0.22)
                    cval["g"] = min(max(float(cval["g"]) * 0.90, 0.45), 0.85)
                    cval["b"] = max(float(cval["b"]), 1.0)
            blued_mats += 1
            changed = True
        if changed:
            commit_obj_typetree(mo, mtt)
    if muzzle_pid is not None:
        c_muz = tint_particle_systems(n_sf, muzzle_pid, (0.22, 0.72, 1.00, 1.00))
        print(f"  [+] Remapped {remapped_mats} cloned particle Materials -> fid=1 (character_fx), blue-tinted {blued_mats} mats & {c_muz} muzzle PS")
    else:
        print(f"  [+] Remapped {remapped_mats} cloned particle Materials -> fid=1 (character_fx), blue-tinted {blued_mats} mats")

    # ------------------------------------------------------------------
    # 2b. CLONE CLIFFJUMPER HEAVY CANNON (ICE-BLUE) & BAKED SUB HEAVY CLIP
    # ------------------------------------------------------------------
    print("\n[2b] Cloning Cliffjumper Ranged Heavy clip, projectile & ice-blue FX...")
    CJ_HEAVY_FX_PIDS = [
        -8940876399507600666,  # fx_p_megatron_gs_purple_projectile
        6123249395202083419,   # fx_p_megatron_gs_projectile_impact
        3400280426095454335,   # fx_l_hit_small_perceptual_purple
        -1408646010089090896,  # fx_p_heavy_projectile_ignition
    ]
    cloned_cj_fx = clone_closure_into_sf(fxp_sf, n_sf, CJ_HEAVY_FX_PIDS)
    cj_fx_ress = append_ress_streams(fxp_bf, fxp_sf, n_bf, n_sf, cloned_cj_fx)

    # Rename ignition FX locally so it doesn't collide with global ignition FX
    ign_go = n_sf.objects[-1408646010089090896]
    ign_tt = ign_go.read_typetree()
    ign_tt["m_Name"] = "fx_p_nautica_heavy_ignition"
    commit_obj_typetree(ign_go, ign_tt)

    # Ice-blue tint all 4 heavy FX ParticleSystems & Lights
    ice_ps = 0
    for fpid in CJ_HEAVY_FX_PIDS:
        ice_ps += tint_particle_systems(n_sf, fpid, (0.28, 0.86, 1.00, 1.00))

    # Clone Cliffjumper Heavy robot clip + projectile_megatron_gs_bullet
    CJ_HEAVY_ROB_CLIP_PID = -2721040065330547388  # Ironhide_Normal_attackHeavy
    CJ_HEAVY_PROJ_PID = 9003878510878022874       # projectile_megatron_gs_bullet
    cloned_cj = clone_closure_into_sf(cj_sf, n_sf, [CJ_HEAVY_ROB_CLIP_PID, CJ_HEAVY_PROJ_PID])
    cj_ress = append_ress_streams(cj_bf, cj_sf, n_bf, n_sf, cloned_cj)

    # Rename projectile GO -> projectile_nautica_heavy_cannon and redirect its PrefabList to local ice-blue FX
    proj_h_go = n_sf.objects[CJ_HEAVY_PROJ_PID]
    proj_h_tt = proj_h_go.read_typetree()
    proj_h_tt["m_Name"] = "projectile_nautica_heavy_cannon"
    commit_obj_typetree(proj_h_go, proj_h_tt)
    cj_fx_set = set(CJ_HEAVY_FX_PIDS)
    for cr in proj_h_tt["m_Component"]:
        co = n_sf.objects.get(cr["component"]["m_PathID"])
        if co and co.type.name == "MonoBehaviour":
            mtt = co.read_typetree()
            if "PrefabList" in mtt:
                for item in mtt["PrefabList"]:
                    if item["Prefab"]["m_PathID"] in cj_fx_set:
                        item["Prefab"]["m_FileID"] = 0
                commit_obj_typetree(co, mtt)

    # Remap particle Material Shaders -> fid=1 (character_fx) & ice-blue tint all cloned heavy cannon FX Materials
    cj_remap_mats = 0
    cj_ice_mats = 0
    for pid in set(cloned_cj_fx) | set(cloned_cj):
        mo = n_sf.objects.get(pid)
        if not mo or mo.type.name != "Material":
            continue
        mtt = mo.read_typetree()
        sh = mtt.get("m_Shader", {})
        spid = int(sh.get("m_PathID", 0))
        changed = False
        if spid in CFX_PARTICLE_SHADERS and (sh.get("m_FileID", 0) != 1):
            mtt["m_Shader"] = {"m_FileID": 1, "m_PathID": spid}
            cj_remap_mats += 1
            changed = True
        for col_entry in mtt.get("m_SavedProperties", {}).get("m_Colors", []):
            cname, cval = col_entry[0], col_entry[1]
            if cname in ("_EmissiveColor", "_TintColor", "_Color", "_emissive_intensity_col"):
                cval["r"] = min(float(cval["r"]) * 0.22, 0.28)
                cval["g"] = min(max(float(cval["g"]) * 0.95, 0.65), 0.95)
                cval["b"] = max(float(cval["b"]), 1.0)
                changed = True
        if changed:
            cj_ice_mats += 1
            commit_obj_typetree(mo, mtt)

    # Clone Unity-baked upright submarine heavy vehicle clip
    HEAVY_VEH_CLIP_PID = 7042326096058717696  # nautica_heavy_shoot_transformed
    clone_single_clip_safe(hveh_sf, n_sf, HEAVY_VEH_CLIP_PID)
    print(f"  [+] Cloned CJ heavy cannon ({len(cloned_cj_fx)} FX, {len(cloned_cj)} CJ, .resS={cj_fx_ress + cj_ress}), ice-blue tinted {ice_ps} PS/Lights & {cj_ice_mats} Mats (remapped {cj_remap_mats} -> fid=1), + baked nautica_heavy_shoot_transformed")

    # Remove newly cloned Warp/Trail Shader objects no longer referenced after fid=1 remap
    for dead_spid in (-4980342622372807555, 2706278084874911607):
        so = n_sf.objects.get(dead_spid)
        if so and so.type.name == "Shader":
            n_sf.objects.pop(dead_spid, None)

    # Rewrite Hot Rod SP3 Stage actorInfoList + MatineeData jSONData -> Chromia_GS_Kabam (Nautica)
    stage_mb = n_sf.objects[2358348290110229240]
    stree = stage_mb.read_typetree()
    if stree.get("actorInfoList"):
        stree["actorInfoList"][0]["actor_id"] = "Chromia_GS_Kabam"
    commit_obj_typetree(stage_mb, stree)

    matinee_mb = n_sf.objects[-5535520596808053280]
    mtree = matinee_mb.read_typetree()
    js = mtree.get("jSONData", "")
    for old_s, new_s in [
        ("cha_hotrod_cin_tlk_wpns_gun_right|gunRight", "cha_chromia_gs_kabam_wpns_pistol_right 1|rightPistol"),
        ("cha_hotrod_cin_tlk_wpns_gun_right", "cha_chromia_gs_kabam_wpns_pistol_right 1"),
        ("cha_hotrod_cin_tlk_01", "cha_chromia_gs_kabam_01 1"),
        ("cha_hotrod_cin_tlk_00", "cha_chromia_gs_kabam_00_mesh"),
        ("HotRod_Cin_TLK", "Chromia_GS_Kabam"),
    ]:
        js = js.replace(old_s, new_s)
    mjson = json.loads(js)
    tracks = mjson.get("TRACKS", {})
    for tk, tv in tracks.items():
        if isinstance(tv, dict):
            if tv.get("enp") == "gunRight":
                tv["enp"] = "rightPistol"
    def fix_attach_nodes(obj):
        if isinstance(obj, dict):
            tn = obj.get("tn")
            pn = obj.get("pn")
            if tn in ("WheelFrontLeft_T", "WheelFrontRight_T", "WheelRearLeft_T", "WheelRearRight_T"):
                obj["tn"] = "COG"
            elif pn == "RightShoulder" and tn == "FX":
                obj["pn"] = "RightHand"
                obj["tn"] = "FX"
            elif pn == "Actor0_locator" and tn == "FX":
                obj["tn"] = "COG"
            for v in obj.values():
                fix_attach_nodes(v)
        elif isinstance(obj, list):
            for item in obj:
                fix_attach_nodes(item)
    fix_attach_nodes(tracks)
    mtree["jSONData"] = json.dumps(mjson, separators=(",", ":"), ensure_ascii=False)
    commit_obj_typetree(matinee_mb, mtree)
    print("  [+] Remapped TFormStage_Hotrod_cin_Special03 & MatineeData to Chromia_GS_Kabam (01 1 / 00_mesh / rightPistol / COG)")

    # ------------------------------------------------------------------
    # 3. CLONE BUMBLEBEE DOTM (L1, M2), RHINOX (L3) & DEAD END (M2) MELEE CLIPS
    # ------------------------------------------------------------------
    print("\n[3] Cloning Bumblebee DOTM (L1, M2), Rhinox (L3) & Dead End (M2) melee clips...")
    clone_single_clip_safe(bee_sf, n_sf, -3329321873568843560)  # Bee L1
    clone_single_clip_safe(rh_sf, n_sf, 93276785253583668)      # Rhinox L3 (right lowkick)
    clone_single_clip_safe(bee_sf, n_sf, 7044086071998085677)   # Bee M2
    clone_single_clip_safe(de_sf, n_sf, -6442010242213229130)   # Dead End M2 (for Nautica L4)
    print("  [+] Cloned Bee L1, Rhinox L3, Bee M2, Dead End M2 AnimationClips")

    # 3b. Rebind Nautica's 30 Finger Bones + Pivots + BindPose on cha_nautica_gs_00_mesh
    print("\n[3b] Rebinding Nautica 30 finger bones & joint pivots...")
    rebind_nautica_fingers(n_sf)

    # ------------------------------------------------------------------
    # 4. BUILD SPINNING 3D WRENCH PROJECTILE (projectile_nautica_wrench)
    # ------------------------------------------------------------------
    print("\n[4] Building spinning 3D wrench projectile (cloned from projectile_drift_sword)...")
    PROJ_WRENCH_PID = -2780792703895754341
    cloned_dr = clone_closure_into_sf(dr_sf, n_sf, [PROJ_WRENCH_PID])
    dr_ress = append_ress_streams(dr_bf, dr_sf, n_bf, n_sf, cloned_dr)
    print(f"  [+] Cloned {len(cloned_dr)} objects from drift_cin_aoe (.resS={dr_ress})")

    # Rename root GO to projectile_nautica_wrench
    pw_go = n_sf.objects[PROJ_WRENCH_PID]
    pw_tt = pw_go.read_typetree()
    pw_tt["m_Name"] = "projectile_nautica_wrench"
    commit_obj_typetree(pw_go, pw_tt)

    def find_cog_tr_in_subtree(root_go_pid):
        queue = [root_go_pid]
        seen = set()
        while queue:
            gpid = queue.pop(0)
            if gpid in seen or gpid not in n_sf.objects:
                continue
            seen.add(gpid)
            gtt = n_sf.objects[gpid].read_typetree()
            gn = gtt.get("m_Name", "")
            for cr in gtt.get("m_Component", []):
                co = n_sf.objects.get(cr["component"]["m_PathID"])
                if not co or co.type.name != "Transform":
                    continue
                ttt = co.read_typetree()
                if gn == "Reference":
                    ttt["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
                    ttt["m_LocalRotation"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
                    commit_obj_typetree(co, ttt)
                elif gn == "COG":
                    ttt["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
                    ttt["m_LocalRotation"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
                    commit_obj_typetree(co, ttt)
                    return co.path_id
                for ch in ttt.get("m_Children", []):
                    ch_tr = n_sf.objects.get(ch["m_PathID"])
                    if ch_tr:
                        queue.append(ch_tr.read_typetree()["m_GameObject"]["m_PathID"])
        return None

    for pid in cloned_dr:
        o = n_sf.objects[pid]
        if o.type.name == "GameObject" and o.read().m_Name == "daggerPivot":
            gtt = o.read_typetree()
            for cr in gtt["m_Component"]:
                co = n_sf.objects.get(cr["component"]["m_PathID"])
                if co and co.type.name == "Transform":
                    ttt = co.read_typetree()
                    ttt["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": -0.46}
                    ttt["m_LocalRotation"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
                    ttt["m_LocalScale"] = {"x": 1.0, "y": 1.0, "z": 1.0}
                    commit_obj_typetree(co, ttt)
        elif o.type.name == "MonoBehaviour":
            mtt = o.read_typetree()
            if "_angularVelocity" in mtt:
                mtt["_aboutAxis"] = {"x": 1.0, "y": 0.0, "z": 0.0}
                mtt["_angularVelocity"] = 1080.0
                commit_obj_typetree(o, mtt)
                print("  [+] Configured RotateObject: axis=(1,0,0), angularVelocity=1080 deg/s")

    rebound_wrench_smrs = 0
    for holder_pid in (-2806082077763811937, -657172085540237120):
        own_cog_tr = find_cog_tr_in_subtree(holder_pid)
        assert own_cog_tr is not None, f"Missing COG Transform under {holder_pid}"
        queue = [holder_pid]
        while queue:
            gpid = queue.pop(0)
            gtt = n_sf.objects[gpid].read_typetree()
            for cr in gtt.get("m_Component", []):
                co = n_sf.objects.get(cr["component"]["m_PathID"])
                if not co:
                    continue
                if co.type.name == "SkinnedMeshRenderer":
                    smr_tt = co.read_typetree()
                    smr_tt["m_Mesh"] = {"m_FileID": 0, "m_PathID": PID_WRENCH_MESH}
                    smr_tt["m_Materials"] = [{"m_FileID": 0, "m_PathID": PID_WRENCH_MAT}]
                    smr_tt["m_Bones"] = [{"m_FileID": 0, "m_PathID": own_cog_tr}]
                    smr_tt["m_RootBone"] = {"m_FileID": 0, "m_PathID": own_cog_tr}
                    smr_tt["m_UpdateWhenOffscreen"] = True
                    commit_obj_typetree(co, smr_tt)
                    rebound_wrench_smrs += 1
                elif co.type.name == "Transform":
                    for ch in co.read_typetree().get("m_Children", []):
                        ch_tr = n_sf.objects.get(ch["m_PathID"])
                        if ch_tr:
                            queue.append(ch_tr.read_typetree()["m_GameObject"]["m_PathID"])
    assert rebound_wrench_smrs == 2, f"Expected 2 wrench SMRs ([Instance] & _SP2), rebound {rebound_wrench_smrs}"
    for dead_drift in (1120310793879201257, 3434193358425223444, -7382211583905183590):
        n_sf.objects.pop(dead_drift, None)
    print(f"  [+] Rebound ALL {rebound_wrench_smrs} projectile_nautica_wrench SMRs -> cha_nautica_wrench & cleaned Drift sword assets")

    # ------------------------------------------------------------------
    # 5. INJECT COMPILED SP2 ANIMATIONCLIP (Nautica_GS_attackSpecial_02)
    # ------------------------------------------------------------------
    print("\n[5] Injecting compiled Humanoid SP2 AnimationClip...")
    sp2_clip_src = next(o for o in sp2_sf.objects.values() if o.type.name == "AnimationClip" and o.read().m_Name == "Nautica_GS_attackSpecial_02")
    sp2_dst_obj = n_sf.objects[6906513185641471413]  # Chromia_GS_attackSpecial_02 slot
    sp2_dst_obj.set_raw_data(sp2_clip_src.get_raw_data())
    print(f"  [+] Replaced PID=6906513185641471413 with Nautica_GS_attackSpecial_02 ({len(sp2_clip_src.get_raw_data())} bytes)")

    # ------------------------------------------------------------------
    # 6. REWIRE FIGHT AOC, CAR AOC, REFS, AUDIO, PREFABLIST, MOVESET
    # ------------------------------------------------------------------
    print("\n[6] Rewiring Fight AOC, Car AOC, Refs, Audio, PrefabList, MoveSet...")

    # 6a. Fight AOC (PID=5425939485597163935)
    proc_anim = UnityPy.load(str(ROOT / "assets_netflix/character_anim_procedural.assetbundle"))
    proc_clips = {o.path_id: o.read().m_Name for o in proc_anim.objects if o.type.name == "AnimationClip"}

    fight_aoc = n_sf.objects[5425939485597163935]
    ftt = fight_aoc.read_typetree()
    aoc_overrides = {
        "char_attackRanged_01": (3, -3808958119067196885),  # Starscream Ranged 01 (proc)
        "char_attackRanged_02": (3, -2666936042169085774),  # Starscream Ranged 02 (proc)
        "char_attackRanged_03": (3, 7141512272200904650),   # Starscream Ranged 03 (proc)
        "char_attackMedium_01": (0, -3457439496828779819),  # Hot Rod M1
        "char_attackLight_01":  (0, -3329321873568843560),  # Bee DOTM L1
        "char_attackLight_02":  (0, -6461697018364290422),  # Hot Rod L1 -> L2
        "char_attackLight_03":  (0, 93276785253583668),     # Rhinox L3 (tactical2_normal_attackLight_03_lowkick_R)
        "char_attackLight_04":  (0, -6442010242213229130),  # Dead End M2 -> L4
        "char_attackMedium_02": (0, 7044086071998085677),   # Bee DOTM M2
        "char_misc_01":         (0, CJ_HEAVY_ROB_CLIP_PID), # Ironhide_Normal_attackHeavy (Ranged Heavy Cannon Mode)
    }
    aoc_pid_overrides = {
        1238132665975540792:  (0, 3153426709880647842),   # Hot Rod SP3
        -1754835243131194270: (0, -8788389767652311756),  # Hot Rod SP3 HitReact
    }
    hit_aoc = set()
    hit_aoc_pids = set()
    for c in ftt["m_Clips"]:
        opid = c["m_OriginalClip"]["m_PathID"]
        oname = proc_clips.get(opid, "")
        if oname in aoc_overrides:
            fid, pid = aoc_overrides[oname]
            c["m_OverrideClip"] = {"m_FileID": fid, "m_PathID": pid}
            hit_aoc.add(oname)
        elif opid in aoc_pid_overrides:
            fid, pid = aoc_pid_overrides[opid]
            c["m_OverrideClip"] = {"m_FileID": fid, "m_PathID": pid}
            hit_aoc_pids.add(opid)
    missing_aoc = set(aoc_overrides.keys()) - hit_aoc
    assert not missing_aoc, f"Missed Fight AOC slots: {missing_aoc}"
    assert hit_aoc_pids == set(aoc_pid_overrides.keys()), f"Missed Fight AOC SP3 PIDs: {set(aoc_pid_overrides.keys()) - hit_aoc_pids}"
    commit_obj_typetree(fight_aoc, ftt)
    print(f"  [+] Rewired {len(hit_aoc) + len(hit_aoc_pids)} Fight AOC slots")

    # 6b. Car AOC (PID=-6661575350418186197) -> Hot Rod SP3 transformed + Submarine Heavy Cannon transformed
    car_aoc = n_sf.objects[-6661575350418186197]
    ctt = car_aoc.read_typetree()
    car_wired_sp3 = False
    car_wired_hvy = False
    for c in ctt["m_Clips"]:
        if c["m_OriginalClip"]["m_PathID"] == 5620803938405291589:
            c["m_OverrideClip"] = {"m_FileID": 0, "m_PathID": 9034912434185197894}
            car_wired_sp3 = True
        elif c["m_OriginalClip"]["m_PathID"] == -131870695485524161:
            c["m_OverrideClip"] = {"m_FileID": 0, "m_PathID": HEAVY_VEH_CLIP_PID}
            car_wired_hvy = True
    assert car_wired_sp3, "Failed to rewire Car AOC SP3 transformed slot!"
    assert car_wired_hvy, "Failed to rewire Car AOC prop_attackSpecial_01 -> nautica_heavy_shoot_transformed!"
    commit_obj_typetree(car_aoc, ctt)
    print("  [+] Rewired Car AOC SP3 transformed & prop_attackSpecial_01 -> nautica_heavy_shoot_transformed")

    # 6b2. MatineeAOC (PID=-1079621593631148976) -> match Fight AOC clips & SP3 clips
    maoc_mb = n_sf.objects[-1079621593631148976]
    maoc_tt = maoc_mb.read_typetree()
    maoc_clip_map = {
        -1999902196: "agile3_normal_attackMedium_01_flykick_L",
        63823763:    "agile2_normal_attackLight_01_uppercut_R",
        -1698394583: "agile3_normal_attackLight_01_punch_body_L",
        -305938753:  "tactical2_normal_attackLight_03_lowkick_R",
        1940335388:  "tactical2_normal_attackMedium_02_kick_l",
        297974710:   "agile2_normal_attackMedium_02_doublekick",
        1259928788:  "armMount_L_attackRanged_burst_01",
        -770593426:  "armMount_L_attackRanged_burst_02",
        -1525244424: "armMount_L_attackRanged_burst_03",
        -90944565:   "Nautica_GS_attackSpecial_02",
        -1919714467: "hotrod_cin_attackSpecial_03",
        966217297:   "hotrod_cin_attackSpecial_03_hitReaction",
        -1891226162: "Ironhide_Normal_attackHeavy",
    }
    hit_maoc = set()
    for entry in maoc_tt.get("_overrideControllerList", []):
        sh = entry.get("StateHash")
        if sh in maoc_clip_map:
            entry["OverrideClipName"] = maoc_clip_map[sh]
            hit_maoc.add(sh)
    assert hit_maoc == set(maoc_clip_map.keys()), f"Missed MatineeAOC StateHashes: {set(maoc_clip_map.keys()) - hit_maoc}"
    commit_obj_typetree(maoc_mb, maoc_tt)
    print(f"  [+] Rewired {len(hit_maoc)} MatineeAOC overrides (incl. SP2 & SP3)")

    # 6c. Refs MB (PID=-1342805377795818308) -> TFormStage_Hotrod_cin_Special03
    refs_mb = n_sf.objects[-1342805377795818308]
    rtt = refs_mb.read_typetree()
    rtt["SpecialStagePrefab"] = {"m_FileID": 0, "m_PathID": -363317434699148162}
    commit_obj_typetree(refs_mb, rtt)
    print("  [+] Rewired SpecialStagePrefab -> TFormStage_Hotrod_cin_Special03")

    # 6d. CharacterAudio (PID=-6313812162807264983) -> Hot Rod ranged fire/impact + SP3
    ca_mb = n_sf.objects[-6313812162807264983]
    catt = ca_mb.read_typetree()
    ev_map = {
        "gen_projectile_fire": "hotrod_projectile_fire",
        "gen_projectile_impact": "hotrod_projectile_impact",
        "gen_special_3": "hotrod_special_3",
    }
    for ev in catt["_events"]:
        if ev["_genEvent"] in ev_map:
            ev["_override"] = ev_map[ev["_genEvent"]]
    audio_pid_swaps = {
        -4955104642126828072: 4162346649294901975,   # arcee_projectile_fire -> hotrod_projectile_fire
        5423442972496577387:  -7369775614425117403,  # arcee_projectile_impact -> hotrod_projectile_impact
        7324319161775549831:  -4967653057390048596,  # chromia_special_3 -> hotrod_special_3
    }
    for item in catt["_specialCharacterAudio"]:
        if item["m_PathID"] in audio_pid_swaps:
            item["m_FileID"] = 0
            item["m_PathID"] = audio_pid_swaps[item["m_PathID"]]
    commit_obj_typetree(ca_mb, catt)
    print("  [+] Rewired CharacterAudio -> hotrod_projectile_fire / impact / hotrod_special_3")

    # 6e. Main PrefabList (PID=-7616269000810337686) -> register new projectiles & muzzle FX
    pl_mb = n_sf.objects[-7616269000810337686]
    pltt = pl_mb.read_typetree()
    existing_pl = {(x["Prefab"]["m_FileID"], x["Prefab"]["m_PathID"]) for x in pltt["PrefabList"]}
    to_add = [
        (0, 3683253808204892110, 3),     # projectile_hotrod_ranged
        (0, -8172610782387618255, 1),    # projectile_hotrod_bullet
        (0, PROJ_WRENCH_PID, 1),         # projectile_nautica_wrench
        (0, CJ_HEAVY_PROJ_PID, 2),       # projectile_nautica_heavy_cannon
        (0, -1408646010089090896, 2),    # fx_p_nautica_heavy_ignition
    ]
    if muzzle_pid is not None:
        to_add.append((0, muzzle_pid, 2))  # fx_p_hotrod_muzzle_blue_flash
    for fid, pid, amt in to_add:
        if (fid, pid) not in existing_pl:
            pltt["PrefabList"].append({"Prefab": {"m_FileID": fid, "m_PathID": pid}, "Amount": amt})
    commit_obj_typetree(pl_mb, pltt)
    print(f"  [+] Added {len(to_add)} prefabs to Chromia_GS_Kabam PrefabList")

    # 6f. MoveSet MB (PID=2387745343086865483)
    ms_mb = n_sf.objects[2387745343086865483]
    mstt = ms_mb.read_typetree()
    move_updates = {
        "Base.MediumAttack01": ("move_hotrod_attack_medium_01", 2385476443166228595),
        "Base.LightAttack01":  ("move_agile_2_attack_light_01", -2009344165906158576),
        "Base.LightAttack02":  ("move_agile_attack_light_01", -306486581277672494),
        "Base.LightAttack03":  ("move_military_attack_light_03", 2319864737932337275),
        "Base.LightAttack04":  ("move_nautica_gs_attack_light_04", PID_MOVE_LIGHT_04),
        "Base.MediumAttack02": ("move_agile_2_attack_medium_02", 3610551125361468600),
        "Base.SpecialAttack02": ("move_nautica_gs_special_02", PID_MOVE_SP2),
        "Base.RangedAttack01": ("move_nautica_gs_ranged_01", PID_MOVE_RANGED_01),
        "Base.RangedAttack02": ("move_nautica_gs_ranged_02", PID_MOVE_RANGED_02),
        "Base.RangedAttack03": ("move_nautica_gs_ranged_03", PID_MOVE_RANGED_03),
    }
    hit_ms = set()
    for m in mstt["_moves"]:
        st = m.get("_animStateName", "")
        if st in move_updates:
            nm, pid = move_updates[st]
            m["_name"] = nm
            m["_asset"] = {"m_FileID": 7, "m_PathID": pid}
            hit_ms.add(st)
    missing_ms = set(move_updates.keys()) - hit_ms
    assert not missing_ms, f"Missed MoveSet states: {missing_ms}"
    # Upsert Base.Misc01 -> move_heavy_nautica_shoot
    misc01_entry = {"_name": "move_heavy_nautica_shoot", "_animStateName": "Base.Misc01", "_asset": {"m_FileID": 7, "m_PathID": PID_MOVE_HEAVY_SHOOT}}
    replaced_misc01 = False
    for m in mstt["_moves"]:
        if m.get("_animStateName") == "Base.Misc01":
            m.update(misc01_entry)
            replaced_misc01 = True
            break
    if not replaced_misc01:
        mstt["_moves"].append(misc01_entry)
    commit_obj_typetree(ms_mb, mstt)
    print(f"  [+] Rewired {len(hit_ms)} MoveSet entries + Base.Misc01 -> move_heavy_nautica_shoot")

    # ------------------------------------------------------------------
    # 7. REBUILD EXACT m_PreloadTable & SAVE WITH LZ4
    # ------------------------------------------------------------------
    print("\n[7] Rebuilding exact AssetBundle m_PreloadTable...")
    raw_saved = n_bf.save(packer="none")
    env_re = UnityPy.load(io.BytesIO(raw_saved))
    re_bf = env_re.file
    re_sf = next(f for f in re_bf.files.values() if hasattr(f, "objects"))
    ab_obj = next(o for o in re_sf.objects.values() if o.type.name == "AssetBundle")
    ab_tree = ab_obj.read_typetree()

    orig_preload = ab_tree.get("m_PreloadTable", [])
    new_preload = []
    for cname, cinfo in ab_tree.get("m_Container", []):
        rpid = int(cinfo["asset"]["m_PathID"])
        orig_slice = {
            (int(p["m_FileID"]), int(p["m_PathID"]))
            for p in orig_preload[cinfo["preloadIndex"] : cinfo["preloadIndex"] + cinfo["preloadSize"]]
        }
        _, closure_pptrs = collect_closure(re_sf, [rpid])
        sorted_pptrs = sorted(orig_slice | closure_pptrs)
        cinfo["preloadIndex"] = len(new_preload)
        cinfo["preloadSize"] = len(sorted_pptrs)
        for fid, pid in sorted_pptrs:
            new_preload.append({"m_FileID": fid, "m_PathID": pid})
        print(f"  [Preload] {cname}: orig={len(orig_slice)} -> rebuilt={len(sorted_pptrs)} (index={cinfo['preloadIndex']})")
    ab_tree["m_PreloadTable"] = new_preload
    commit_obj_typetree(ab_obj, ab_tree)

    NAUTICA_AB.write_bytes(re_bf.save(packer="lz4"))
    print(f"  [OK] Saved {NAUTICA_AB} ({NAUTICA_AB.stat().st_size / 1024 / 1024:.2f} MB)")


def verify_nautica_bundle():
    print("\n=== VERIFYING nautica_gs.assetbundle INTEGRITY ===")
    env = UnityPy.load(str(NAUTICA_AB))
    bf = env.file
    sf = list(env.assets)[0]
    res_name = f"{sf.name}.resource"
    res_bytes = bytes(bf.files[res_name].bytes)
    expected_src = f"archive:/{sf.name}/{res_name}"
    ress_name = f"{sf.name}.resS"
    ress_bytes = bytes(bf.files[ress_name].bytes)
    expected_ress = f"archive:/{sf.name}/{ress_name}"

    skeys = [(s.local_serialized_file_index, s.local_identifier_in_file) for s in sf.script_types]
    assert skeys == sorted(skeys), "script_types NOT sorted!"

    seen_tp = set()
    for idx, tp in enumerate(sf.types):
        k = (tp.class_id, tp.is_stripped_type, tp.script_id.hex() if tp.script_id else "", tp.old_type_hash.hex() if tp.old_type_hash else "")
        assert k not in seen_tp, f"Duplicate SerializedType at index {idx}: {k}"
        seen_tp.add(k)

    dangling = 0
    audio_checked = 0
    ress_checked = 0
    bad_mats = 0
    cfx_valid_shaders = {-6819097818903621761, -4980342622372807555, 2706278084874911607, -8453841813291881953}
    for pid, obj in sf.objects.items():
        tt = obj.read_typetree()
        if obj.type.name == "Material":
            mn = tt.get("m_Name", "")
            if mn.startswith("fx_m_") and "chromia" not in mn.lower():
                sh = tt.get("m_Shader", {})
                kw = tt.get("m_ShaderKeywords") if "m_ShaderKeywords" in tt else " ".join(tt.get("m_ValidKeywords", []))
                if sh.get("m_PathID") in cfx_valid_shaders and sh.get("m_FileID") != 1:
                    print(f"  [ERR] FX Material {mn} ({pid}) still points to fid={sh.get('m_FileID')} instead of fid=1!")
                    bad_mats += 1
                if not kw or not str(kw).strip():
                    print(f"  [ERR] FX Material {mn} ({pid}) missing shader keywords (type mismatch)!")
                    bad_mats += 1
        for pptr in iter_pptrs_in_tree(tt):
            fid = pptr.get("m_FileID", 0)
            tpid = pptr.get("m_PathID", 0)
            if not tpid:
                continue
            if fid == 0:
                if tpid not in sf.objects:
                    print(f"  [ERR] Dangling local PPtr in {pid} ({obj.type.name}) -> {tpid}")
                    dangling += 1
            else:
                assert 1 <= fid <= len(sf.externals), f"Bad ext fid={fid} in {pid}"
        if obj.type.name == "AudioClip":
            res = tt.get("m_Resource", {})
            sz = res.get("m_Size", 0)
            if sz > 0:
                assert res.get("m_Source") == expected_src, f"Bad AudioClip source: {tt.get('m_Name')} -> {res.get('m_Source')}"
                assert res.get("m_Offset", 0) + sz <= len(res_bytes), f"AudioClip OOB: {tt.get('m_Name')}"
                audio_checked += 1
        elif obj.type.name in ("Texture2D", "Mesh"):
            sd = tt.get("m_StreamData", {})
            sz = int(sd.get("size", 0) or 0)
            off = int(sd.get("offset", 0) or 0)
            if sz > 0:
                assert sd.get("path") == expected_ress, f"Bad .resS path on {obj.type.name} {tt.get('m_Name')}: {sd.get('path')}"
                assert off + sz <= len(ress_bytes), f".resS OOB on {obj.type.name} {tt.get('m_Name')}: {off}+{sz} > {len(ress_bytes)}"
                ress_checked += 1

    assert dangling == 0, f"Found {dangling} dangling local PPtrs!"
    assert bad_mats == 0, f"Found {bad_mats} broken FX Materials!"
    # Verify MatineeData track names & MatineeAOC overrides
    mt_json = json.loads(sf.objects[-5535520596808053280].read_typetree()["jSONData"])
    t5 = mt_json["TRACKS"]["track_5"]
    t6 = mt_json["TRACKS"]["track_6"]
    t8 = mt_json["TRACKS"]["track_8"]
    assert t5["en"] == "cha_chromia_gs_kabam_01 1" and "HotRod_Cin_TLK" not in t5["eid"], f"Bad track_5: {t5}"
    assert t6["en"] == "cha_chromia_gs_kabam_00_mesh" and "HotRod_Cin_TLK" not in t6["eid"], f"Bad track_6: {t6}"
    assert t8["enp"] == "rightPistol" and t8["en"] == "cha_chromia_gs_kabam_wpns_pistol_right 1", f"Bad track_8: {t8}"
    maoc_entries = {e["StateHash"]: e["OverrideClipName"] for e in sf.objects[-1079621593631148976].read_typetree()["_overrideControllerList"]}
    assert maoc_entries[-1919714467] == "hotrod_cin_attackSpecial_03", f"Bad MatineeAOC SP3: {maoc_entries[-1919714467]}"
    assert maoc_entries[966217297] == "hotrod_cin_attackSpecial_03_hitReaction", f"Bad MatineeAOC SP3HR: {maoc_entries[966217297]}"
    assert maoc_entries[-90944565] == "Nautica_GS_attackSpecial_02", f"Bad MatineeAOC SP2: {maoc_entries[-90944565]}"
    assert maoc_entries[-305938753] == "tactical2_normal_attackLight_03_lowkick_R", f"Bad MatineeAOC L3: {maoc_entries[-305938753]}"
    assert maoc_entries[-1891226162] == "Ironhide_Normal_attackHeavy", f"Bad MatineeAOC Misc01: {maoc_entries.get(-1891226162)}"
    assert 1120310793879201257 not in sf.objects, "Drift sword Mesh should be removed!"
    print(f"  [PASS] 0 dangling PPtrs, 0 broken FX Mats, SP3 tracks+MatineeAOC OK, 0 dup types, script_types sorted, {audio_checked} AudioClips & {ress_checked} .resS streams verified, {len(sf.objects)} total objects!")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--verify-only":
        verify_nautica_bundle()
    else:
        patch_moves_bundle()
        upgrade_nautica_bundle()
        verify_nautica_bundle()

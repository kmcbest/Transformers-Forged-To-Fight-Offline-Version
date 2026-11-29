import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import io
import json
from pathlib import Path

import UnityPy
from UnityPy.files.SerializedFile import LocalSerializedObjectIdentifier
from UnityPy.streams import EndianBinaryReader

ROOT = Path(r"E:\Agent\TFTF-blender")
TFTF_ROOT = Path(r"E:\Agent\TFTF")
sys.path.insert(0, str(ROOT))

from tools.tarn.generate_tarn_bundle import (
    clone_closure_into_sf,
    collect_closure,
    commit_obj_typetree,
    iter_pptrs_in_tree,
)

MOVE_ID_NEW = 992002
MOVE_NAME_NEW = "move_rodimus_flame_special_02"


def find_ps_go_pid(sf, name: str) -> int:
    for pid, obj in sf.objects.items():
        if obj.type.name == "GameObject":
            tt = obj.read_typetree()
            if tt.get("m_Name") == name:
                for cr in tt.get("m_Component", []):
                    cpid = cr["component"]["m_PathID"]
                    if cpid in sf.objects and sf.objects[cpid].type.name == "ParticleSystem":
                        return pid
    raise RuntimeError(f"Cannot find ParticleSystem GameObject '{name}'")


def find_light_go_pid(sf, name: str) -> int:
    for pid, obj in sf.objects.items():
        if obj.type.name == "GameObject":
            tt = obj.read_typetree()
            if tt.get("m_Name") == name:
                for cr in tt.get("m_Component", []):
                    cpid = cr["component"]["m_PathID"]
                    if cpid in sf.objects and sf.objects[cpid].type.name == "Light":
                        return pid
    raise RuntimeError(f"Cannot find Light GameObject '{name}'")


def ensure_external(dst_sf, ext_path: str):
    if any(ext.path == ext_path for ext in dst_sf.externals):
        return
    # Clone an existing FileIdentifier structure cleanly
    sample = copy.copy(dst_sf.externals[0])
    sample.path = ext_path
    dst_sf.externals.append(sample)


def recolor_particle_tree(sf, root_pid: int, rgb: tuple[float, float, float]):
    local_pids, _ = collect_closure(sf, [root_pid])
    r, g, b = rgb
    for pid in local_pids:
        obj = sf.objects[pid]
        if obj.type.name == "ParticleSystem":
            tt = obj.read_typetree()
            im = tt.get("InitialModule", {})
            if "startColor" in im:
                for ck in ("maxColor", "minColor"):
                    if ck in im["startColor"]:
                        im["startColor"][ck]["r"] = r
                        im["startColor"][ck]["g"] = g
                        im["startColor"][ck]["b"] = b
            cm = tt.get("ColorModule", {})
            if "gradient" in cm:
                for gk in ("maxGradient", "minGradient"):
                    grad = cm["gradient"].get(gk)
                    if grad:
                        for i in range(4):
                            k = f"key{i}"
                            if k in grad and grad[k].get("a", 0) > 0.01:
                                grad[k]["r"] = r
                                grad[k]["g"] = g
                                grad[k]["b"] = b
            commit_obj_typetree(obj, tt)
        elif obj.type.name == "Material":
            tt = obj.read_typetree()
            cols = tt.get("m_SavedProperties", {}).get("m_Colors", [])
            new_cols = []
            for k, v in cols:
                if k in ("_emissive_intensity_col", "_TintColor", "_Color", "_EmissionColor"):
                    nv = dict(v)
                    nv["r"], nv["g"], nv["b"] = r, g, b
                    new_cols.append((k, nv))
                else:
                    new_cols.append((k, v))
            tt["m_SavedProperties"]["m_Colors"] = new_cols
            flts = tt.get("m_SavedProperties", {}).get("m_Floats", [])
            new_flts = []
            for k, v in flts:
                if k == "EB_PARTICLE_TINT_EMISSIVE":
                    new_flts.append((k, 1.0))
                else:
                    new_flts.append((k, v))
            tt["m_SavedProperties"]["m_Floats"] = new_flts
            commit_obj_typetree(obj, tt)


def tune_flamethrower_ps(sf, root_pid: int):
    local_pids, _ = collect_closure(sf, [root_pid])
    for pid in local_pids:
        obj = sf.objects[pid]
        if obj.type.name == "ParticleSystem":
            tt = obj.read_typetree()
            im = tt["InitialModule"]
            im["startSpeed"]["scalar"] = 86.0
            im["startSpeed"]["minScalar"] = 76.0
            im["startLifetime"]["scalar"] = 0.72
            im["startLifetime"]["minScalar"] = 0.62
            im["startSize"]["scalar"] = 4.2
            im["startSize"]["minScalar"] = 3.4
            im["maxNumParticles"] = 600
            em = tt["EmissionModule"]
            em["enabled"] = True
            em["rateOverTime"]["scalar"] = 240.0
            sm = tt["ShapeModule"]
            sm["enabled"] = True
            sm["type"] = 4  # Cone
            sm["angle"] = 5.5
            sm["radius"]["value"] = 0.25
            lv = tt.get("LimitVelocityModule")
            if lv:
                lv["enabled"] = False
            vm = tt.get("VelocityModule")
            if vm:
                vm["enabled"] = False
            commit_obj_typetree(obj, tt)
        elif obj.type.name == "ParticleSystemRenderer":
            tt = obj.read_typetree()
            tt["m_LengthScale"] = -0.85
            tt["m_VelocityScale"] = -0.32
            tt["m_MaxParticleSize"] = 0.9
            commit_obj_typetree(obj, tt)


def patch_moves_bundle():
    moves_path = ROOT / "assets_redeco" / "moves.assetbundle"
    assert moves_path.is_file(), f"Missing {moves_path}"
    env = UnityPy.load(str(moves_path))
    sf = [f for f in env.file.files.values() if hasattr(f, "objects")][0]

    # Locate move_shockwave_special_02 template & check total moves count
    tmpl_obj = None
    existing_new_obj = None
    move_count = 0
    for pid, obj in sf.objects.items():
        if obj.type.name == "TextAsset":
            name = obj.read_typetree().get("m_Name", "")
            if name.startswith("move_"):
                move_count += 1
            if name == "move_shockwave_special_02":
                tmpl_obj = obj
            elif name == MOVE_NAME_NEW or pid == MOVE_ID_NEW:
                existing_new_obj = obj

    assert tmpl_obj is not None, "Missing move_shockwave_special_02 in moves.assetbundle"
    assert move_count >= 945, f"Unsafe moves.assetbundle count={move_count} < 945!"

    tmpl_ta = tmpl_obj.read()
    raw_txt = tmpl_ta.m_Script.decode("utf-8") if isinstance(tmpl_ta.m_Script, bytes) else str(tmpl_ta.m_Script)
    data = json.loads(raw_txt)
    m = data["moves"]
    m["_name"] = MOVE_NAME_NEW

    # Transform Shockwave SP2 events into Rodimus Flame SP2 (Fire Ring + Long Flamethrower)
    new_events = []
    for ev in m.get("events", []):
        ev = copy.deepcopy(ev)
        ev["mn"] = MOVE_NAME_NEW
        et = ev.get("type")
        f = ev.get("f")

        if et == "ParticleMoveEvent":
            pn = ev.get("pn", "")
            if pn == "fx_p_shockwave_powerup":
                ev["pn"] = "fx_p_rodimus_fire_powerup"
            elif pn == "fx_p_shockwave_shockwave":
                ev["pn"] = "fx_p_rodimus_fire_ring"
            elif pn == "fx_p_shockwave_muzzle_flash_beam":
                ev["pn"] = "fx_p_rodimus_flame_thrower"
                ev["inf"] = False
                ev["cos"] = True
                ev["ref"] = {"r": "LeftHand", "t": 0}
                ev["atr"] = {"r": "LeftHand", "t": 0}
                ev["po"] = {"o": {"x": -1.1, "y": 0.0, "z": 0.0}, "s": 1}
                ev["ro"] = {"o": {"x": 0.0, "y": 270.0, "z": 0.0}, "s": 1}
            elif pn == "fx_p_shockwave_sp_projectile_impact":
                ev["pn"] = "fx_p_char_on_fire"
                ev["inf"] = False
                ev["lp"] = 0
                ev["tar"] = 1
                ev["ref"] = {"r": "Hips", "t": 0}
                ev["atr"] = {"r": "", "t": 3}
                ev["po"] = {"o": {"x": 0.0, "y": 0.0, "z": -0.3}, "s": 1}
                ev["d"] = 24
        elif et == "LightMoveEvent":
            ev["pn"] = "fx_l_grimlock_flame"
            ev["cg"] = {
                "ak": [{"t": 0, "a": 1}, {"t": 1, "a": 1}],
                "ck": [{"c": {"a": 65025, "r": 255, "g": 105, "b": 15}, "t": 0}, {"c": {"a": 65025, "r": 255, "g": 45, "b": 0}, "t": 1}],
            }
            if f >= 40:
                ev["ref"] = {"r": "LeftHand", "t": 0}
                ev["atr"] = {"r": "LeftHand", "t": 0}
                ev["po"] = {"o": {"x": -1.2, "y": 0.0, "z": 0.0}, "s": 1}
        elif et == "HitMoveEvent":
            hd = ev["hd"]
            if f == 15:
                hd["dam"] = 0.2
                hd["m"] = 0.2
            elif f == 44:
                hd["dam"] = 0.4
                hd["m"] = 0.4
                hd["db"] = False
            elif f == 52:
                hd["dam"] = 0.4
                hd["m"] = 0.4
                hd["db"] = True
        new_events.append(ev)

    m["events"] = new_events
    new_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    if existing_new_obj is not None:
        ta = existing_new_obj.read()
        ta.m_Name = MOVE_NAME_NEW
        ta.m_Script = new_json
        ta.save()
        target_pid = existing_new_obj.path_id
    else:
        new_obj = copy.copy(tmpl_obj)
        new_obj.path_id = MOVE_ID_NEW
        sf.objects[MOVE_ID_NEW] = new_obj
        ta = new_obj.read()
        ta.m_Name = MOVE_NAME_NEW
        ta.m_Script = new_json
        ta.save()
        target_pid = MOVE_ID_NEW

        # Register in AssetBundle container & preload table
        ab_obj = next(o for o in sf.objects.values() if o.type.name == "AssetBundle")
        ab_tt = ab_obj.read_typetree()
        cname = f"assets/bundles/characters/moves/{MOVE_NAME_NEW}.json"
        if not any(c[0] == cname for c in ab_tt["m_Container"]):
            pidx = len(ab_tt["m_PreloadTable"])
            ab_tt["m_PreloadTable"].append({"m_FileID": 0, "m_PathID": target_pid})
            ab_tt["m_Container"].append((cname, {
                "preloadIndex": pidx,
                "preloadSize": 1,
                "asset": {"m_FileID": 0, "m_PathID": target_pid},
            }))
            ab_obj.save_typetree(ab_tt)

    moves_path.write_bytes(env.file.save(packer="lz4"))
    print(f"[✓] Updated {moves_path} with '{MOVE_NAME_NEW}' (PID={target_pid}, total_moves={move_count + (0 if existing_new_obj else 1)})")
    return target_pid


def build_rodimus_bundle(move_pid: int):
    rd_src = TFTF_ROOT / "extracted_apk/assets/assetpack/rodimusprime_gs_mp09_odr/rodimusprime_gs_mp09.assetbundle"
    ta_src = TFTF_ROOT / "extracted_apk/assets/assetpack/tantrum_gs_kabam_odr/tantrum_gs_kabam.assetbundle"
    cfx_src = ROOT / "assets_redeco/character_fx.assetbundle"

    env_rd = UnityPy.load(str(rd_src))
    env_ta = UnityPy.load(str(ta_src))
    env_cfx = UnityPy.load(str(cfx_src))

    dst_sf = [f for f in env_rd.file.files.values() if hasattr(f, "objects")][0]
    ta_sf = [f for f in env_ta.file.files.values() if hasattr(f, "objects")][0]
    cfx_sf = [f for f in env_cfx.file.files.values() if hasattr(f, "objects")][0]

    ensure_external(dst_sf, "Library/unity default resources")

    # 1. Clone standalone Shockwave powerup & ring from character_fx -> fiery orange-red, and Tantrum flamethrower -> long full-screen flame
    pid_sw_pwr = find_ps_go_pid(cfx_sf, "fx_p_shockwave_powerup")
    pid_sw_ring = find_ps_go_pid(cfx_sf, "fx_p_shockwave_shockwave")
    pid_ta_flame = find_ps_go_pid(ta_sf, "fx_p_tantrum_flame_thrower")

    clone_specs = [
        ("fire_powerup", cfx_sf, pid_sw_pwr, "fx_p_rodimus_fire_powerup", (1.0, 0.36, 0.05), False, 1),
        ("fire_ring", cfx_sf, pid_sw_ring, "fx_p_rodimus_fire_ring", (1.0, 0.36, 0.05), False, 1),
        ("flame_thrower", ta_sf, pid_ta_flame, "fx_p_rodimus_flame_thrower", None, True, 2),
    ]
    injected_vfx = []
    for label, src_sf, root_pid, new_name, recolor, is_flame, amount in clone_specs:
        if root_pid not in dst_sf.objects:
            shared_mats = {
                pid for pid, o in src_sf.objects.items()
                if o.class_id in (21, 28, 43, 48, 115) and pid in dst_sf.objects and dst_sf.objects[pid].class_id == o.class_id
                and o.read_typetree().get("m_Name") == dst_sf.objects[pid].read_typetree().get("m_Name")
            }
            clone_closure_into_sf(src_sf, dst_sf, [root_pid], skip_pids=shared_mats)
        go_obj = dst_sf.objects[root_pid]
        go_tt = go_obj.read_typetree()
        go_tt["m_Name"] = new_name
        commit_obj_typetree(go_obj, go_tt)
        # Ensure clean root transform (no parent, zero local offset/rotation)
        for cr in go_tt.get("m_Component", []):
            cpid = cr["component"]["m_PathID"]
            cobj = dst_sf.objects.get(cpid)
            if cobj and cobj.type.name == "Transform":
                ctt = cobj.read_typetree()
                ctt["m_Father"] = {"m_FileID": 0, "m_PathID": 0}
                ctt["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
                ctt["m_LocalRotation"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
                commit_obj_typetree(cobj, ctt)
        if recolor:
            recolor_particle_tree(dst_sf, root_pid, recolor)
        if is_flame:
            tune_flamethrower_ps(dst_sf, root_pid)
        injected_vfx.append((root_pid, amount, new_name))
        print(f"  [Cloned VFX] {label} -> '{new_name}' (PID={root_pid}, amt={amount})")

    # 2. Patch MAIN Fighter Fight AOC (override_RodimusPrime_GS_MP09_fight) char_attackSpecial_02 -> shockwave_gs_attackSpecial_02 (7142993212488886715)
    patched_aocs = []
    for obj in dst_sf.objects.values():
        if obj.type.name == "AnimatorOverrideController":
            tt = obj.read_typetree()
            aname = tt.get("m_Name", "")
            if "fight" in aname.lower() or "chest" in aname.lower():
                found = False
                for cl in tt.get("m_Clips", []):
                    if cl["m_OriginalClip"]["m_PathID"] == 4730099292729452391:
                        cl["m_OverrideClip"] = {"m_FileID": 2, "m_PathID": 7142993212488886715}
                        found = True
                if found:
                    commit_obj_typetree(obj, tt)
                    patched_aocs.append(aname)
                    print(f"  [Fight AOC] Patched char_attackSpecial_02 -> shockwave_gs_attackSpecial_02 on {aname} (PID={obj.path_id})")
    assert any("fight" in n.lower() for n in patched_aocs), f"Did not patch main fight AOC! patched={patched_aocs}"

    # 3. Update Main & _lw Prefab _moves (Base.SpecialAttack02 -> move_rodimus_flame_special_02) and main PrefabList
    prefablib_updated = False
    moves_updated = 0
    for obj in dst_sf.objects.values():
        if obj.type.name == "MonoBehaviour":
            tt = obj.read_typetree()
            changed = False
            if "_moves" in tt:
                for mv in tt["_moves"]:
                    if mv.get("_animStateName") == "Base.SpecialAttack02":
                        mv["_name"] = MOVE_NAME_NEW
                        mv["_asset"] = {"m_FileID": 8, "m_PathID": move_pid}
                        changed = True
                        moves_updated += 1
            if "PrefabList" in tt and len(tt["PrefabList"]) > 10:
                existing_refs = {
                    (p["Prefab"]["m_FileID"], p["Prefab"]["m_PathID"])
                    for p in tt["PrefabList"]
                    if "Prefab" in p
                }
                for vpid, amt, vname in injected_vfx:
                    if (0, vpid) not in existing_refs:
                        tt["PrefabList"].append({"Prefab": {"m_FileID": 0, "m_PathID": vpid}, "Amount": amt})
                        existing_refs.add((0, vpid))
                        changed = True
                        print(f"  [PrefabList] Registered {vname} (PID={vpid}, Amount={amt}) on MB {obj.path_id}")
                prefablib_updated = True
            if changed:
                commit_obj_typetree(obj, tt)
    assert moves_updated >= 1, "Did not update any _moves Base.SpecialAttack02!"
    assert prefablib_updated, "Did not find main PrefabList MonoBehaviour!"

    # 4. Rebuild m_PreloadTable cleanly across Main & _lw
    raw_saved = env_rd.file.save(packer="none")
    env_rd = UnityPy.load(io.BytesIO(raw_saved))
    dst_sf = [f for f in env_rd.file.files.values() if hasattr(f, "objects")][0]
    ab_obj = next(o for o in dst_sf.objects.values() if o.type.name == "AssetBundle")
    ab_tt = ab_obj.read_typetree()
    new_preload = []
    for cname, cinfo in ab_tt.get("m_Container", []):
        rpid = int(cinfo["asset"]["m_PathID"])
        _, closure_pptrs = collect_closure(dst_sf, [rpid])
        sorted_pptrs = sorted(closure_pptrs)
        cinfo["preloadIndex"] = len(new_preload)
        cinfo["preloadSize"] = len(sorted_pptrs)
        for fid, pid in sorted_pptrs:
            new_preload.append({"m_FileID": fid, "m_PathID": pid})
        print(f"  [Preload Slice] {cname}: size={len(sorted_pptrs)} (index={cinfo['preloadIndex']})")
    ab_tt["m_PreloadTable"] = new_preload
    commit_obj_typetree(ab_obj, ab_tt)

    out_bundle = ROOT / "assets_redeco" / "rodimusprime_gs_mp09.assetbundle"
    out_bundle.write_bytes(env_rd.file.save(packer="lz4"))
    size_mb = out_bundle.stat().st_size / (1024 * 1024)
    print(f"[✓] Saved {out_bundle} ({size_mb:.2f} MB, packer='lz4')")


def main():
    move_pid = patch_moves_bundle()
    build_rodimus_bundle(move_pid)


if __name__ == "__main__":
    main()

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import io
import json
import shutil
from pathlib import Path
import UnityPy
from UnityPy.files.ObjectReader import ObjectReader
from UnityPy.streams import EndianBinaryReader

ROOT = Path(r"E:\Agent\TFTF-blender")
sys.path.insert(0, str(ROOT / "tools" / "nautica"))
from upgrade_nautica_all import (
    clone_closure_into_sf,
    ensure_externals,
    append_ress_streams,
    tint_particle_systems,
    commit_obj_typetree,
    collect_closure,
)

SOLUS_AB = ROOT / "assets_redeco" / "solus_gs.assetbundle"
MOVES_AB = ROOT / "assets_redeco" / "moves.assetbundle"
BACKUP_DIR = ROOT / "assets_redeco" / "backups"
SP2_ASSETS_AB = ROOT / "toolchain" / "unity_build_project" / "AssetBundles" / "solus_sp2_assets.assetbundle"
TANTRUM_AB = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\tantrum_gs_kabam_odr\tantrum_gs_kabam.assetbundle")
CHAR_FX_AB = ROOT / "assets_redeco" / "character_fx.assetbundle"

# Verified Solus_GS PIDs
PID_SOLUS_SP2_CLIP = -2626501024704866973
PID_SOLUS_MATINEE_AOC = 6717372687862759119
PID_SOLUS_MOVESET = -858663464435641780
PID_SOLUS_PREFABLIST = 6442060965863095279
PID_MOVE_SOLUS_SP2 = 5015025015025015021

# Verified Tantrum SP2 Lightning & Ground Explosion FX PIDs + Ice-Blue Trail template
PID_FX_ELEC_PROJ = 8960003249544076480        # fx_p_tantrum_elec_projectile (in tantrum_gs_kabam)
PID_FX_GROUND_ELEC = -3020486130746782439     # fx_p_tantrum_sword_ground_elec (in tantrum_gs_kabam)
PID_FX_PROJ_IMPACT = 6405278897831901         # fx_p_tantrum_projectile_impact (in character_fx)
PID_FX_TRAIL_TEMPLATE = -8945042623528056720  # fx_r_trail_jazz (in character_fx, local material!)

# Dedicated Solus Moves with Ice-Blue Weapon Trail (100% isolated from Windblade!)
SOLUS_TRAIL_MOVES = [
    ("Base.LightAttack01",   "move_sword_attack_light_01",  "move_solus_light_01",   5015025015025015011),
    ("Base.LightAttack02",   "move_sword_attack_light_02",  "move_solus_light_02",   5015025015025015012),
    ("Base.LightAttack03",   "move_sword_attack_light_03",  "move_solus_light_03",   5015025015025015013),
    ("Base.MediumAttack01",  "move_sword_attack_medium_01", "move_solus_medium_01",  5015025015025015014),
    ("Base.MediumAttack02",  "move_sword_attack_medium_02", "move_solus_medium_02",  5015025015025015015),
    ("Base.SpecialAttack01", "move_windblade_special_01",   "move_solus_special_01", 5015025015025015016),
]

# Shared character_fx.assetbundle particle shaders (m_FileID = 1 in solus_gs!)
CFX_PARTICLE_SHADERS = {
    -6819097818903621761,  # EB/Particle/PBR/Base (358KB)
    -4980342622372807555,  # EB/Particle/Warp/PBR/Base (29KB)
    2706278084874911607,   # EB/Particle/PBR/Trail (95KB)
    -8453841813291881953,  # EB/Particle/Uber/Front (11KB)
}


def backup_originals():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    b_sol = BACKUP_DIR / "solus_gs_v2_pre_sp2.assetbundle"
    b_mov = BACKUP_DIR / "moves_pre_solus_sp2.assetbundle"
    if not b_sol.exists():
        shutil.copy2(SOLUS_AB, b_sol)
        print(f"[✓] Backed up {SOLUS_AB.name} -> {b_sol}")
    else:
        print(f"[*] Backup already exists: {b_sol}")
    if not b_mov.exists():
        shutil.copy2(MOVES_AB, b_mov)
        print(f"[✓] Backed up {MOVES_AB.name} -> {b_mov}")
    else:
        print(f"[*] Backup already exists: {b_mov}")


def patch_moves_bundle():
    print("\n=== [1/2] Patching assets_redeco/moves.assetbundle -> move_solus_special_02 ===")
    env = UnityPy.load(str(MOVES_AB))
    sf = list(env.assets)[0]
    by_name = {}
    template_obj = None
    total_before = 0
    for pid, o in sf.objects.items():
        if o.type.name == "TextAsset":
            total_before += 1
            d = o.read()
            by_name[d.m_Name] = (pid, o, d.m_Script)
            if template_obj is None:
                template_obj = o

    assert "move_deadend_special_01" in by_name, "Missing move_deadend_special_01 (must base on Netflix moves.assetbundle!)"
    assert total_before >= 945, f"Moves count {total_before} < 945!"

    # Build clean 4-hit move_solus_special_02 from Dead End S1's authentic melee Hit/Audio/Shake/Bloom template!
    de_md = json.loads(by_name["move_deadend_special_01"][2])
    md = copy.deepcopy(de_md)
    md["moves"]["id"] = "move_solus_special_02"

    # Extract clean HitMoveEvent, Audio, CameraShake, Bloom, and Particle templates from Dead End S1
    src_events = de_md["moves"]["events"]
    hit_tmpl = copy.deepcopy(next(e for e in src_events if e.get("type") == "HitMoveEvent" and e.get("f") == 15))
    hit_heavy_tmpl = copy.deepcopy(next(e for e in src_events if e.get("type") == "HitMoveEvent" and e.get("f") == 33))
    audio_tmpl = copy.deepcopy(next(e for e in src_events if e.get("type") == "CharacterAudioMoveEvent" and e.get("f") == 33))
    shake_tmpl = copy.deepcopy(next(e for e in src_events if e.get("type") == "CameraShakeMoveEvent" and e.get("f") == 33))
    bloom_tmpl = copy.deepcopy(next(e for e in src_events if e.get("type") == "PostFxBloomMoveEvent" and e.get("f") == 33))
    part_tmpl = copy.deepcopy(next(e for e in src_events if e.get("type") == "ParticleMoveEvent" and e.get("f") == 15))

    new_events = []
    # Keep non-hit/non-particle window/state events & extend AttackWindow to 88 frames
    for ev in src_events:
        et = ev.get("type", "")
        if et in ("HitMoveEvent", "ParticleMoveEvent", "CharacterAudioMoveEvent", "CameraShakeMoveEvent", "PostFxBloomMoveEvent", "RBParticleMoveEvent"):
            continue
        ev2 = copy.deepcopy(ev)
        if ev2.get("mn") == "move_deadend_special_01":
            ev2["mn"] = "move_solus_special_02"
        if et == "AttackWindowMoveEvent":
            ev2["d"] = 83
        new_events.append(ev2)

    def make_hit_bundle(
        frame: int, hit_id: int, hit_idx: int, is_finisher: bool,
        dam: float, hr: str, hs: int, kb: int, reach: float,
    ):
        h = copy.deepcopy(hit_heavy_tmpl if is_finisher else hit_tmpl)
        h["mn"] = "move_solus_special_02"
        h["f"] = frame
        h["id"] = hit_id
        h["dn"] = f"HitMoveEvent-{hit_id}"
        if isinstance(h.get("di"), dict):
            h["di"]["r"] = reach
        if isinstance(h.get("hd"), dict):
            h["hd"]["al"] = 32
            h["hd"]["idx"] = hit_idx
            h["hd"]["dam"] = dam
            h["hd"]["m"] = dam
            h["hd"]["hr"] = hr
            h["hd"]["hs"] = hs
            h["hd"]["kb"] = kb
            h["hd"]["db"] = is_finisher
            h["hd"]["u"] = False  # Standard blockable SP2 (true combo via Hit 3 hs=45!)
        new_events.append(h)

        # Impact audio
        au = copy.deepcopy(audio_tmpl)
        au["mn"] = "move_solus_special_02"
        au["f"] = frame
        au["id"] = hit_id - 10
        au["dn"] = f"Audio-{hit_id}"
        au["en"] = "gen_special_2_hit" if (is_finisher or hit_idx == 2) else "gen_special_1_hit"
        au["sc"] = [{"hei": hit_id, "type": "MoveEventCondition_HitEvent", "res": 1, "inv": False}]
        new_events.append(au)

        # Camera shake
        sh = copy.deepcopy(shake_tmpl)
        sh["mn"] = "move_solus_special_02"
        sh["f"] = frame
        sh["id"] = hit_id - 20
        sh["dn"] = f"Shake-{hit_id}"
        sh["sc"] = [{"hei": hit_id, "type": "MoveEventCondition_HitEvent", "res": 1, "inv": False}]
        new_events.append(sh)

        # Bloom flash on Hits 3 & 4
        if is_finisher or hit_idx == 2:
            bl = copy.deepcopy(bloom_tmpl)
            bl["mn"] = "move_solus_special_02"
            bl["f"] = frame
            bl["id"] = hit_id - 30
            bl["dn"] = f"Bloom-{hit_id}"
            bl["sc"] = [{"type": "MoveEventCondition_LastHitResult", "hr": 1, "inv": False}]
            new_events.append(bl)

        # Standard hit spark on Hits 1..3 — anchored dead-center on opponent Chest (ZERO Dead End -8 offset!)
        if frame < 50:
            pt = copy.deepcopy(part_tmpl)
            pt["mn"] = "move_solus_special_02"
            pt["f"] = frame
            pt["id"] = hit_id - 40
            pt["dn"] = f"fx_p_hit_large_no_local_{frame}"
            pt["pn"] = "fx_p_hit_large_no_local"
            pt["tar"] = 1
            pt["ref"] = {"r": "Chest", "t": 0}
            pt["atr"] = {"r": "", "t": 3}
            pt["po"] = {"o": {"x": 0.0, "y": 0.0, "z": 0.0}, "s": 1}
            new_events.append(pt)

    # 4 Hits (5f startup trimmed! Hit 3 uses Megatron G1 S2 Hit 1 style hs=45 stagger-in-place -> Hit 4 finisher slam + Sky Lightning!):
    make_hit_bundle(10, -5010100, 0, False, 0.15, "HitReactionMediumLeftHigh",  20,  6, 11.0)
    make_hit_bundle(17, -5010200, 1, False, 0.15, "HitReactionMediumRightHigh", 20,  6, 11.0)
    make_hit_bundle(29, -5010300, 2, False, 0.25, "HitReactionMediumLeftHigh",  45, 10, 12.0)
    make_hit_bundle(54, -5010400, 3, True,  0.45, "HitReactionHeavyBack",       21, 37, 18.0)

    # Carry Solus L1's weapon slash trail onto Hit 3 (f=26, d=6) in ICE-BLUE!
    if "move_sword_attack_light_01" in by_name:
        l1_md = json.loads(by_name["move_sword_attack_light_01"][2])
        l1_trail = next((e for e in l1_md["moves"]["events"] if e.get("type") == "TrailMoveEvent"), None)
        if l1_trail is not None:
            tr = copy.deepcopy(l1_trail)
            tr["mn"] = "move_solus_special_02"
            tr["f"] = 26
            tr["d"] = 6
            tr["id"] = -5010350
            tr["dn"] = "fx_r_trail_solus_ice_hit3"
            tr["pn"] = "fx_r_trail_solus_ice"
            new_events.append(tr)

    # Ice-blue Sky Lightning & Ground Explosion VFX at Hit 4 Slam (f=53..54) on opponent (tar=1)!
    # Short crisp burst + cos=True so lightning vanishes cleanly BEFORE opponent hits the ground!
    def make_vfx(frame: int, dur: int, eid: int, pname: str, pos_y: float = 0.0, rot_x: float = 0.0):
        pv = copy.deepcopy(part_tmpl)
        pv["mn"] = "move_solus_special_02"
        pv["f"] = frame
        pv["d"] = dur
        pv["id"] = eid
        pv["dn"] = pname
        pv["pn"] = pname
        pv["cos"] = True
        pv["sc"] = []
        pv["tar"] = 1  # Opponent position!
        pv["ref"] = {"r": "", "t": 2}
        pv["atr"] = {"r": "", "t": 2}
        pv["po"] = {"o": {"x": 0.0, "y": pos_y, "z": 0.0}, "s": 1}
        pv["ro"] = {"o": {"x": rot_x, "y": 0.0, "z": 0.0}, "s": 1}
        new_events.append(pv)

    # Start sky lightning 4f before impact (f=50) so full bolt descends from sky on slam (f=54)
    # and clears cleanly at f=61 right before opponent hits the ground (f=62)!
    make_vfx(50, 11, -5010501, "fx_p_solus_sp2_sky_lightning", pos_y=4.5, rot_x=90.0)
    make_vfx(54, 10, -5010502, "fx_p_solus_sp2_impact", pos_y=0.2, rot_x=0.0)
    make_vfx(54, 10, -5010503, "fx_p_solus_sp2_ground_elec", pos_y=0.0, rot_x=270.0)

    md["moves"]["events"] = new_events

    def upsert_move_text(move_pid: int, move_name: str, script_str: str):
        if move_pid in sf.objects:
            obj = sf.objects[move_pid]
            tt = obj.read_typetree()
            tt["m_Name"] = move_name
            tt["m_Script"] = script_str
            commit_obj_typetree(obj, tt)
            print(f"  [~] Updated {move_name} (PID={move_pid})")
        else:
            raw_bytes = template_obj.get_raw_data()
            reader = EndianBinaryReader(raw_bytes, endian=sf.header.endian)
            new_obj = ObjectReader(
                assets_file=sf, reader=reader, path_id=move_pid,
                type_id=template_obj.type_id, serialized_type=template_obj.serialized_type,
                class_id=template_obj.class_id, type=template_obj.type,
                byte_start=0, byte_size=len(raw_bytes), is_destroyed=False, is_stripped=False,
            )
            tt = template_obj.read_typetree()
            tt["m_Name"] = move_name
            tt["m_Script"] = script_str
            commit_obj_typetree(new_obj, tt)
            sf.objects[move_pid] = new_obj
            for o in sf.objects.values():
                if o.type.name == "AssetBundle":
                    ab_tt = o.read_typetree()
                    key = f"assets/bundles/movedata/{move_name}.txt"
                    container = [c for c in ab_tt["m_Container"] if move_name not in c[0]]
                    container.append((key, {"preloadIndex": 0, "preloadSize": 0, "asset": {"m_FileID": 0, "m_PathID": move_pid}}))
                    ab_tt["m_Container"] = container
                    commit_obj_typetree(o, ab_tt)
                    break
            print(f"  [+] Created {move_name} (PID={move_pid})")

    upsert_move_text(PID_MOVE_SOLUS_SP2, "move_solus_special_02", json.dumps(md, indent=4, ensure_ascii=False))

    # Upsert Solus's own Basic + SP1 moves with ICE-BLUE weapon trail (isolated from Windblade!)
    for _state, src_name, dst_name, dst_pid in SOLUS_TRAIL_MOVES:
        if src_name not in by_name:
            continue
        smd = copy.deepcopy(json.loads(by_name[src_name][2]))
        smd["moves"]["id"] = dst_name
        for ev in smd["moves"]["events"]:
            if ev.get("mn") == src_name:
                ev["mn"] = dst_name
            if ev.get("type") == "TrailMoveEvent":
                ev["pn"] = "fx_r_trail_solus_ice"
                ev["dn"] = "fx_r_trail_solus_ice"
        upsert_move_text(dst_pid, dst_name, json.dumps(smd, indent=4, ensure_ascii=False))

    total_after = sum(1 for o in sf.objects.values() if o.type.name == "TextAsset")
    assert total_after >= 945, f"Total moves {total_after} < 945!"
    MOVES_AB.write_bytes(env.file.save(packer="lz4"))
    print(f"  [✓] Saved {MOVES_AB} (total moves={total_after}, LZ4 OK!)")


def patch_solus_bundle():
    print("\n=== [2/2] Injecting SP2 Clip + Ice-Blue Tantrum Sky Lightning VFX into solus_gs.assetbundle ===")
    b_sol = BACKUP_DIR / "solus_gs_v2_pre_sp2.assetbundle"
    if b_sol.exists():
        shutil.copy2(b_sol, SOLUS_AB)
        print(f"  [*] Restored clean baseline from {b_sol.name}")
    env_sol = UnityPy.load(str(SOLUS_AB))
    s_bf = env_sol.file
    s_sf = next(f for f in s_bf.files.values() if hasattr(f, "objects"))

    env_sp2 = UnityPy.load(str(SP2_ASSETS_AB))
    sp2_sf = next(f for f in env_sp2.file.files.values() if hasattr(f, "objects"))

    env_tan = UnityPy.load(str(TANTRUM_AB))
    t_bf = env_tan.file
    t_sf = next(f for f in t_bf.files.values() if hasattr(f, "objects"))

    env_fx = UnityPy.load(str(CHAR_FX_AB))
    fx_bf = env_fx.file
    fx_sf = next(f for f in fx_bf.files.values() if hasattr(f, "objects"))

    ensure_externals(t_sf, s_sf)
    ensure_externals(fx_sf, s_sf)

    # 1. Clone Tantrum sky lightning & ground elec + character_fx projectile impact + ice-blue weapon trail locally
    cloned_tan = clone_closure_into_sf(t_sf, s_sf, [PID_FX_ELEC_PROJ, PID_FX_GROUND_ELEC])
    r1 = append_ress_streams(t_bf, t_sf, s_bf, s_sf, cloned_tan)
    cloned_fx = clone_closure_into_sf(fx_sf, s_sf, [PID_FX_PROJ_IMPACT, PID_FX_TRAIL_TEMPLATE])
    r2 = append_ress_streams(fx_bf, fx_sf, s_bf, s_sf, cloned_fx)
    print(f"  [+] Cloned Tantrum FX ({len(cloned_tan)} objs, {r1} .resS) + Impact & Trail FX ({len(cloned_fx)} objs, {r2} .resS)")

    # Rename root FX GameObjects cleanly for Solus Prime
    rename_map = {
        PID_FX_ELEC_PROJ: "fx_p_solus_sp2_sky_lightning",
        PID_FX_PROJ_IMPACT: "fx_p_solus_sp2_impact",
        PID_FX_GROUND_ELEC: "fx_p_solus_sp2_ground_elec",
        PID_FX_TRAIL_TEMPLATE: "fx_r_trail_solus_ice",
    }
    for gpid, new_nm in rename_map.items():
        gobj = s_sf.objects[gpid]
        gtt = gobj.read_typetree()
        gtt["m_Name"] = new_nm
        commit_obj_typetree(gobj, gtt)

    # Tint ALL ParticleSystems + disable looping so sky lightning vanishes cleanly before opponent lands!
    ice_rgba = (0.22, 0.85, 1.00, 1.00)
    c_sky = tint_particle_systems(s_sf, PID_FX_ELEC_PROJ, ice_rgba)
    c_imp = tint_particle_systems(s_sf, PID_FX_PROJ_IMPACT, ice_rgba)
    c_gnd = tint_particle_systems(s_sf, PID_FX_GROUND_ELEC, ice_rgba)
    # Keep original ParticleSystem lengthInSec & startLifetime so full sky-to-ground bolt renders cleanly;
    # duration cutoff is controlled cleanly by MoveEvent d=11 + cos=True!
    # Also tint cloned weapon trail MonoBehaviour trailConfig.Color -> ice-blue!
    for pid in cloned_fx:
        co = s_sf.objects.get(pid)
        if not co or co.type.name != "MonoBehaviour":
            continue
        ctt = co.read_typetree()
        if "trailConfig" in ctt and isinstance(ctt["trailConfig"], dict):
            ctt["trailConfig"]["Color"] = {"r": 0.22, "g": 0.85, "b": 1.00, "a": 1.00}
            commit_obj_typetree(co, ctt)
    print(f"  [+] Ice-blue tinted ParticleSystems: sky={c_sky}, impact={c_imp}, ground={c_gnd} (full sky bolt preserved!)")

    remapped_sh = 0
    tinted_mats = 0
    for pid in set(cloned_tan) | set(cloned_fx):
        mo = s_sf.objects.get(pid)
        if not mo or mo.type.name != "Material":
            continue
        mtt = mo.read_typetree()
        sh = mtt.get("m_Shader", {})
        spid = int(sh.get("m_PathID", 0))
        if spid in CFX_PARTICLE_SHADERS and sh.get("m_FileID", 0) != 1:
            mtt["m_Shader"] = {"m_FileID": 1, "m_PathID": spid}
            remapped_sh += 1
        for col_entry in mtt.get("m_SavedProperties", {}).get("m_Colors", []):
            cname, cval = col_entry[0], col_entry[1]
            if cname in ("_EmissiveColor", "_TintColor", "_Color", "_emissive_intensity_col", "_EmissionColor"):
                cval["r"] = min(float(cval.get("r", 1.0)) * 0.25, 0.25)
                cval["g"] = max(min(float(cval.get("g", 1.0)), 0.90), 0.78)
                cval["b"] = max(float(cval.get("b", 1.0)), 1.00)
        tinted_mats += 1
        commit_obj_typetree(mo, mtt)
    print(f"  [+] Anti-magenta shader redirect (m_FileID=1): {remapped_sh} mats; ice-blue tinted {tinted_mats} mats")

    # 2. Replace SP2 AnimationClip in-place (Fight AOC automatically points to it!)
    sp2_clip_src = next(o for o in sp2_sf.objects.values() if o.type.name == "AnimationClip" and o.read().m_Name == "Solus_GS_attackSpecial_02")
    s_sf.objects[PID_SOLUS_SP2_CLIP].set_raw_data(sp2_clip_src.get_raw_data())
    print(f"  [+] Replaced PID={PID_SOLUS_SP2_CLIP} with Solus_GS_attackSpecial_02 ({len(sp2_clip_src.get_raw_data())} bytes)")

    # 3. Sync MatineeAOC (StateHash -90944565 -> Solus_GS_attackSpecial_02)
    maoc = s_sf.objects[PID_SOLUS_MATINEE_AOC]
    mtt = maoc.read_typetree()
    hit_m = False
    for e in mtt.get("_overrideControllerList", []):
        if e.get("StateHash") == -90944565:
            e["OverrideClipName"] = "Solus_GS_attackSpecial_02"
            hit_m = True
    assert hit_m, "Missed MatineeAOC SpecialAttack02 entry!"
    commit_obj_typetree(maoc, mtt)
    print("  [+] Synced MatineeAOC Base.SpecialAttack02 -> Solus_GS_attackSpecial_02")

    # 4. Sync MoveSet (SP2 + all Solus ice-blue trail basic/SP1 moves in m_FileID=2!)
    ms = s_sf.objects[PID_SOLUS_MOVESET]
    mstt = ms.read_typetree()
    state_map = {"Base.SpecialAttack02": ("move_solus_special_02", PID_MOVE_SOLUS_SP2)}
    for st_nm, _src, dst_nm, dst_pid in SOLUS_TRAIL_MOVES:
        state_map[st_nm] = (dst_nm, dst_pid)
    synced_cnt = 0
    for m in mstt.get("_moves", []):
        st = m.get("_animStateName")
        if st in state_map:
            dst_nm, dst_pid = state_map[st]
            m["_name"] = dst_nm
            m["_asset"] = {"m_FileID": 2, "m_PathID": dst_pid}
            synced_cnt += 1
    assert synced_cnt == len(state_map), f"Synced {synced_cnt}/{len(state_map)} MoveSet entries!"
    commit_obj_typetree(ms, mstt)
    print(f"  [+] Synced {synced_cnt} MoveSet entries (SP2 + ice-blue Basic/SP1 trails)")

    # 5. Register all 4 ice-blue VFX & weapon trail prefabs in solus_gs PrefabList
    pl = s_sf.objects[PID_SOLUS_PREFABLIST]
    pltt = pl.read_typetree()
    existing_pl = {(int(x["Prefab"]["m_FileID"]), int(x["Prefab"]["m_PathID"])) for x in pltt["PrefabList"]}
    for gpid in (PID_FX_ELEC_PROJ, PID_FX_PROJ_IMPACT, PID_FX_GROUND_ELEC, PID_FX_TRAIL_TEMPLATE):
        if (0, gpid) not in existing_pl:
            pltt["PrefabList"].append({"Prefab": {"m_FileID": 0, "m_PathID": gpid}, "Amount": 2})
    commit_obj_typetree(pl, pltt)
    print("  [+] Registered 4 ice-blue lightning/impact/trail prefabs in solus_gs PrefabList")

    # 6. Rebuild exact AssetBundle m_PreloadTable & save with LZ4!
    raw_saved = s_bf.save(packer="none")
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
        print(f"  [Preload] {cname}: orig={len(orig_slice)} -> rebuilt={len(sorted_pptrs)}")
    ab_tree["m_PreloadTable"] = new_preload
    commit_obj_typetree(ab_obj, ab_tree)

    SOLUS_AB.write_bytes(re_bf.save(packer="lz4"))
    print(f"  [✓] Saved {SOLUS_AB} ({SOLUS_AB.stat().st_size / 1048576:.2f} MB, LZ4 OK!)")


if __name__ == "__main__":
    backup_originals()
    patch_moves_bundle()
    patch_solus_bundle()
    print("\n=== [SolusPrime SP2] Injection Complete! ===")

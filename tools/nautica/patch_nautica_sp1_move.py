import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
from pathlib import Path
import UnityPy

ROOT = Path(r"E:\Agent\TFTF-blender")
MOVES_BUNDLE = ROOT / "assets_redeco" / "moves.assetbundle"
NAUTICA_SP1_PID = -7777777777777777711
MOVE_NAME = "move_nautica_gs_special_01"

WRENCH_COG_PATH = (
    "character_model/Reference/Hips/Spine/Spine1/"
    "RightShoulder/RightArm/RightArmRoll/RightForeArm/RightForeArmRoll/RightHand/"
    "secondaxe/Reference/COG"
)


def _clone(ev):
    e = copy.deepcopy(ev)
    e["mn"] = MOVE_NAME
    return e


def patch_nautica_sp1():
    print(f"Loading {MOVES_BUNDLE}...")
    env = UnityPy.load(str(MOVES_BUNDLE))
    moves_file = list(env.assets)[0]

    text_assets = [o for o in moves_file.objects.values() if o.type.name == "TextAsset"]
    initial_count = len(text_assets)
    print(f"Initial TextAssets count: {initial_count}")
    assert initial_count >= 945, f"CRITICAL: moves count {initial_count} < 945!"

    by_name = {}
    for o in text_assets:
        try:
            d = o.read_typetree()
            by_name[d.get("m_Name")] = o
        except Exception:
            pass

    for req in ("move_mixmaster_special_01", "move_ratchet_special_01", "move_chromia_gs_special_01", "move_lifeline_special_01", "move_lifeline_special_02"):
        assert req in by_name, f"Missing required move '{req}'!"

    mix_tt = by_name["move_mixmaster_special_01"].read_typetree()
    mix_scr = json.loads(mix_tt["m_Script"])
    mix_evs = mix_scr["moves"]["events"]

    rat_tt = by_name["move_ratchet_special_01"].read_typetree()
    rat_scr = json.loads(rat_tt["m_Script"])
    rat_evs = rat_scr["moves"]["events"]

    chr_tt = by_name["move_chromia_gs_special_01"].read_typetree()
    chr_scr = json.loads(chr_tt["m_Script"])
    chr_evs = chr_scr["moves"]["events"]

    def find_first(evs, f_val, tp, extra=None):
        for e in evs:
            if e.get("f") == f_val and e.get("type") == tp and (extra is None or extra(e)):
                return _clone(e)
        raise KeyError(f"Missing event f={f_val} type={tp}")

    new_events = []
    next_id = 9001001

    def add_ev(e):
        nonlocal next_id
        e["mn"] = MOVE_NAME
        if "id" in e:
            e["id"] = next_id
            next_id += 1
        new_events.append(e)

    # 0. Move envelope (74-frame clip: f=0..73)
    aw = find_first(mix_evs, 0, "AttackWindowMoveEvent")
    aw["d"] = 69
    add_ev(aw)

    add_ev(find_first(mix_evs, 0, "CharacterAudioMoveEvent"))

    inv = find_first(mix_evs, 0, "InvulnerabilityMoveEvent")
    inv["d"] = 48
    add_ev(inv)

    tint = find_first(mix_evs, 0, "SpecialColorTintMoveEvent")
    tint["d"] = 56
    add_ev(tint)

    vig = find_first(mix_evs, 0, "SpecialVignetteMoveEvent")
    vig["d"] = 56
    add_ev(vig)

    # 1. Segment A: Mixmaster SP1 Action 1 (Hands-on-ground double-foot kick, f=0..30, Hit 1 at f=15)
    add_ev(find_first(mix_evs, 4, "LookAtOpponentEvent"))
    add_ev(find_first(mix_evs, 7, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_foot_drag_sparks"))
    add_ev(find_first(mix_evs, 9, "ActionFlagsMoveEvent"))
    add_ev(find_first(mix_evs, 9, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_foot_drag_sparks"))

    slide1 = find_first(mix_evs, 10, "SlideMoveEvent")
    slide1["sd"] = 16
    slide1["d"] = 5
    add_ev(slide1)

    # Cyan foot-kick trail using Chromia's PrefabLib trail (fx_r_trail_ultramagnus)
    kick_trail = find_first(chr_evs, 10, "TrailMoveEvent")
    kick_trail["f"] = 10
    kick_trail["d"] = 7
    kick_trail["dn"] = "nautica_kick_trail"
    kick_trail["ref"] = {"r": "RightUpperLeg", "t": 0}
    kick_trail["atr"] = {"r": "RightUpperLeg", "t": 0}
    kick_trail["po"] = {"o": {"x": 0.45, "y": 0.0, "z": -0.4}, "s": 1}
    kick_trail["o1"] = {"x": -0.20, "y": 0.09, "z": 3.40}
    kick_trail["o2"] = {"x": -0.10, "y": -0.25, "z": -1.80}
    add_ev(kick_trail)

    # Hit 1 at f=15 (MUST keep db=False and moderate kb=18 so enemy stays standing in wrench range!)
    add_ev(find_first(mix_evs, 15, "CameraShakeMoveEvent"))
    add_ev(find_first(mix_evs, 15, "CharacterAudioMoveEvent"))
    add_ev(find_first(mix_evs, 15, "PostFxBloomMoveEvent"))

    hit1 = find_first(mix_evs, 15, "HitMoveEvent")
    hit1["hd"]["idx"] = 0
    hit1["hd"]["dam"] = 0.40
    hit1["hd"]["m"] = 0.40
    hit1["hd"]["db"] = False
    hit1["hd"]["kb"] = 18
    hit1["hd"]["hs"] = 35
    add_ev(hit1)

    # Use Chromia PrefabLib verified light + hit burst FX for Hit 1
    light1 = find_first(chr_evs, 22, "LightMoveEvent")
    light1["f"] = 15
    light1["d"] = 3
    light1["dn"] = "hit1_light"
    light1["ref"] = {"r": "", "t": 2}
    light1["atr"] = {"r": "", "t": 2}
    light1["att"] = 1
    light1["po"] = {"o": {"x": 0.0, "y": 5.2, "z": 7.5}, "s": 1}
    add_ev(light1)

    vfx1 = find_first(chr_evs, 15, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_ultramagnus_axe_hit")
    vfx1["f"] = 15
    vfx1["d"] = 8
    vfx1["dn"] = "hit1_impact"
    vfx1["po"] = {"o": {"x": 2.5, "y": 5.8, "z": 7.2}, "s": 1}
    add_ev(vfx1)

    # 2. Landing & Wrench Materialize (f=31..68 -> PropMoveEvent p="secondaxe" enables cha_nautica_wrench!)
    prop_ev = find_first(chr_evs, 0, "PropMoveEvent")
    prop_ev["f"] = 31
    prop_ev["d"] = 37
    prop_ev["p"] = "secondaxe"
    prop_ev["en"] = True
    prop_ev["dn"] = "PropMoveEvent-nautica-wrench"
    add_ev(prop_ev)

    # Crisp cyan materialize glow right on wrench COG at f=31..39
    glow_ev = find_first(chr_evs, 0, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_axe_grow_glow")
    glow_ev["f"] = 31
    glow_ev["d"] = 8
    glow_ev["dn"] = "wrench_materialize_glow"
    glow_ev["ref"] = {"r": WRENCH_COG_PATH, "t": 1}
    glow_ev["atr"] = {"r": WRENCH_COG_PATH, "t": 1}
    glow_ev["po"] = {"o": {"x": 0.0, "y": 0.0, "z": 0.65}, "s": 1}
    glow_ev["ro"] = {"o": {"x": 0.0, "y": 0.0, "z": 0.0}, "s": 1}
    add_ev(glow_ev)

    # 3. Segment B: Ratchet SP1 Action 2 (Step-in overhead wrench smash, Rat[22..52] -> f=37..67, shift=+15!)
    SHIFT_RAT = 15

    look2 = find_first(rat_evs, 19, "LookAtOpponentEvent")
    look2["f"] = 34
    look2["d"] = 5
    add_ev(look2)

    sparks_step = find_first(rat_evs, 22, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_foot_drag_sparks")
    sparks_step["f"] = 22 + SHIFT_RAT  # f=37
    sparks_step["d"] = 9
    add_ev(sparks_step)

    af2 = find_first(rat_evs, 24, "ActionFlagsMoveEvent")
    af2["f"] = 24 + SHIFT_RAT  # f=39
    add_ev(af2)

    slide2 = find_first(rat_evs, 25, "SlideMoveEvent")
    slide2["f"] = 25 + SHIFT_RAT  # f=40
    slide2["sd"] = 16
    slide2["d"] = 5
    add_ev(slide2)

    # Wrench swing arc trail attached to Nautica's wrench COG (jaw tip z=1.50 -> grip z=0.20!)
    wrench_trail = find_first(chr_evs, 10, "TrailMoveEvent")
    wrench_trail["f"] = 42
    wrench_trail["d"] = 7
    wrench_trail["dn"] = "nautica_wrench_smash_trail"
    wrench_trail["ref"] = {"r": WRENCH_COG_PATH, "t": 1}
    wrench_trail["atr"] = {"r": WRENCH_COG_PATH, "t": 1}
    wrench_trail["po"] = {"o": {"x": 0.0, "y": 0.0, "z": 0.0}, "s": 1}
    wrench_trail["o1"] = {"x": 0.0, "y": 0.0, "z": 1.50}
    wrench_trail["o2"] = {"x": 0.0, "y": 0.0, "z": 0.20}
    add_ev(wrench_trail)

    # Hit 2 at f=45 (Ratchet f=30 + 15): BIG WRENCH SMASH knocking opponent flying (db=True, kb=34!)
    shake2 = find_first(rat_evs, 30, "CameraShakeMoveEvent")
    shake2["f"] = 45
    add_ev(shake2)

    aud2 = find_first(rat_evs, 30, "CharacterAudioMoveEvent")
    aud2["f"] = 45
    add_ev(aud2)

    bloom2 = find_first(rat_evs, 30, "PostFxBloomMoveEvent")
    bloom2["f"] = 45
    add_ev(bloom2)

    rbp2 = find_first(rat_evs, 30, "RBParticleMoveEvent")
    rbp2["f"] = 45
    add_ev(rbp2)

    hit2 = find_first(rat_evs, 30, "HitMoveEvent")
    hit2["f"] = 45
    hit2["hd"]["idx"] = 1
    hit2["hd"]["dam"] = 0.60
    hit2["hd"]["m"] = 0.60
    hit2["hd"]["db"] = True
    hit2["hd"]["kb"] = 34
    hit2["hd"]["hs"] = 21
    add_ev(hit2)

    light2 = find_first(chr_evs, 22, "LightMoveEvent")
    light2["f"] = 45
    light2["d"] = 4
    light2["dn"] = "hit2_wrench_light"
    light2["ref"] = {"r": "", "t": 2}
    light2["atr"] = {"r": "", "t": 2}
    light2["att"] = 1
    light2["po"] = {"o": {"x": 2.5, "y": 5.8, "z": 6.8}, "s": 1}
    add_ev(light2)

    vfx2 = find_first(chr_evs, 15, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_ultramagnus_axe_hit")
    vfx2["f"] = 45
    vfx2["d"] = 10
    vfx2["dn"] = "hit2_wrench_impact"
    vfx2["po"] = {"o": {"x": 2.2, "y": 5.5, "z": 6.5}, "s": 1}
    add_ev(vfx2)

    # Follow-through foot drag sparks (f=47..60)
    sparks_ft = find_first(rat_evs, 32, "ParticleMoveEvent", lambda e: e.get("dn") == "left_foot_sparks_two")
    sparks_ft["f"] = 47
    sparks_ft["d"] = 14
    add_ev(sparks_ft)

    # Validate total damage & meter == 1.00
    tot_dam = sum(e["hd"]["dam"] for e in new_events if e.get("type") in ("HitMoveEvent", "ProjectileMoveEvent"))
    tot_m = sum(e["hd"]["m"] for e in new_events if e.get("type") in ("HitMoveEvent", "ProjectileMoveEvent"))
    assert abs(tot_dam - 1.0) < 1e-5, f"Total dam {tot_dam} != 1.0"
    assert abs(tot_m - 1.0) < 1e-5, f"Total meter {tot_m} != 1.0"

    naut_tt = copy.deepcopy(mix_tt)
    naut_tt["m_Name"] = MOVE_NAME
    naut_scr = copy.deepcopy(mix_scr)
    naut_scr["moves"]["id"] = MOVE_NAME
    naut_scr["moves"]["events"] = sorted(new_events, key=lambda e: (e.get("f", 0), e.get("type", "")))
    naut_tt["m_Script"] = json.dumps(naut_scr, indent=2)

    # Insert or update in moves_file
    naut_reader = copy.copy(by_name["move_mixmaster_special_01"])
    naut_reader.path_id = NAUTICA_SP1_PID
    moves_file.objects[NAUTICA_SP1_PID] = naut_reader
    naut_reader.save_typetree(naut_tt)

    # Update AssetBundle container
    ab_obj = next((o for o in moves_file.objects.values() if o.type.name == "AssetBundle"), None)
    if ab_obj:
        ab_tree = ab_obj.read_typetree()
        container = [c for c in ab_tree.get("m_Container", []) if MOVE_NAME not in c[0]]
        container.append([
            f"assets/bundles/movedata/{MOVE_NAME}.txt",
            {"preloadIndex": 0, "preloadSize": 0, "asset": {"m_FileID": 0, "m_PathID": NAUTICA_SP1_PID}},
        ])
        ab_tree["m_Container"] = container
        ab_obj.save_typetree(ab_tree)

    with open(MOVES_BUNDLE, "wb") as f:
        f.write(env.file.save(packer="lz4"))

    # Verify saved bundle on disk
    v_env = UnityPy.load(str(MOVES_BUNDLE))
    v_sf = list(v_env.assets)[0]
    v_names = {o.read_typetree().get("m_Name") for o in v_sf.objects.values() if o.type.name == "TextAsset"}
    assert len(v_names) >= 945, f"Post-save moves count {len(v_names)} < 945!"
    for req in ("move_lifeline_special_01", "move_lifeline_special_02", "move_swoop_special_02", "move_chromia_gs_special_01", MOVE_NAME):
        assert req in v_names, f"Missing {req} after save!"
    v_scr = json.loads(v_sf.objects[NAUTICA_SP1_PID].read_typetree()["m_Script"])
    print(f"[✓] Injected {MOVE_NAME} (PID={NAUTICA_SP1_PID}, {len(v_scr['moves']['events'])} events, total moves={len(v_names)}, dam={tot_dam:.2f}, m={tot_m:.2f})!")


if __name__ == "__main__":
    patch_nautica_sp1()

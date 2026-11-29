import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
from pathlib import Path
import UnityPy

MOVES_BUNDLE = Path(r"E:\Agent\TFTF-blender\assets_redeco\moves.assetbundle")
SWOOP_SP2_PID = -7777777777777777702

# Spine1 local unfolded wingtip positions measured on cha_swoop_gs_wpns_wings at f=15
WINGTIP_R_LOCAL = {"x": 1.323, "y": 8.663, "z": -3.940}
WINGTIP_L_LOCAL = {"x": 1.323, "y": -8.663, "z": -3.940}

# Spine1 local shoulder missile pod muzzle positions
POD_R_LOCAL = {"x": -3.085, "y": 3.679, "z": -0.887}
POD_L_LOCAL = {"x": -3.085, "y": -3.679, "z": -0.885}

# Root-space projectile spawn points measured on compiled Swoop_G1_attackSpecial_02 (lockRootHeightY=true)
PROJ_R_POS_f41 = {"x": 3.49, "y": 12.36, "z": 2.59}
PROJ_L_POS_f56 = {"x": -3.88, "y": 11.14, "z": 3.62}


def _clone_ev(ev):
    e = copy.deepcopy(ev)
    e["mn"] = "move_swoop_special_02"
    return e


def patch_swoop_sp2():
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

    kb_obj = by_name.get("move_kickback_special_02")
    rj_obj = by_name.get("move_ramjet_special_01")
    assert kb_obj is not None, "Missing move_kickback_special_02!"
    assert rj_obj is not None, "Missing move_ramjet_special_01!"

    kb_tt = kb_obj.read_typetree()
    kb_scr = json.loads(kb_tt["m_Script"])
    kb_evs = kb_scr["moves"]["events"]

    rj_tt = rj_obj.read_typetree()
    rj_scr = json.loads(rj_tt["m_Script"])
    rj_evs = rj_scr["moves"]["events"]

    # Extract archetype templates from Kickback SP2 & Ramjet S1
    def find_first(evs, f_val, tp, extra_pred=None):
        for e in evs:
            if e.get("f") == f_val and e.get("type") == tp and (extra_pred is None or extra_pred(e)):
                return _clone_ev(e)
        raise KeyError(f"Missing event f={f_val} type={tp}")

    new_events = []

    # 0. Envelope (f=0..74)
    aw = find_first(kb_evs, 0, "AttackWindowMoveEvent")
    aw["d"] = 74
    new_events.append(aw)

    new_events.append(find_first(kb_evs, 0, "CharacterAudioMoveEvent"))

    inv = find_first(kb_evs, 0, "InvulnerabilityMoveEvent")
    inv["d"] = 60
    new_events.append(inv)

    tint = find_first(kb_evs, 0, "SpecialColorTintMoveEvent")
    tint["d"] = 66
    new_events.append(tint)

    vig = find_first(kb_evs, 0, "SpecialVignetteMoveEvent")
    vig["d"] = 66
    new_events.append(vig)

    look0 = find_first(kb_evs, 4, "LookAtOpponentEvent")
    look0["f"] = 1
    look0["d"] = 4
    new_events.append(look0)

    af0 = find_first(kb_evs, 9, "ActionFlagsMoveEvent")
    af0["f"] = 5
    new_events.append(af0)

    # Trigger dynamic wing unfolding on chest prop AnimatorController (weaponAnim11 -> Swoop_Wings_SP2)
    prop_ev = find_first(rj_evs, 0, "PlayPropAnimatorStateMoveEvent")
    prop_ev["f"] = 0
    prop_ev["d"] = 0
    prop_ev["pn"] = "chest"
    prop_ev["sn"] = "weaponAnim11"
    prop_ev["dn"] = "PlayPropAnimatorStateMoveEvent-wings-sp2"
    new_events.append(prop_ev)

    # 1. Segment A: Kickback f=38..63 -> Swoop f=6..31 (delta = -32)
    # Dual wingtip trails on Spine1
    trail_tpl = find_first(kb_evs, 11, "TrailMoveEvent")
    for side, dn, pt in [("R", "wing_trail_right", WINGTIP_R_LOCAL), ("L", "wing_trail_left", WINGTIP_L_LOCAL)]:
        tr = _clone_ev(trail_tpl)
        tr["f"] = 6
        tr["d"] = 27
        tr["dn"] = dn
        tr["id"] = tr["id"] + (101 if side == "R" else 102)
        tr["ref"] = {"r": "character_model/Reference/Hips/Spine/Spine1", "t": 1}
        tr["po"] = {"o": dict(pt), "s": 1}
        new_events.append(tr)

    # Copy Kickback f=38..63 events (Slides, 8 cyclone HitMoveEvents, CameraShake, Audio, Light, Particles, Bloom, RBParticle)
    SHIFT_KB = -32
    for ev in kb_evs:
        f_orig = ev.get("f", 0)
        tp = ev.get("type", "")
        if f_orig < 37 or f_orig > 63:
            continue
        if tp == "ActionFlagsMoveEvent":
            continue
        ce = _clone_ev(ev)
        ce["f"] = f_orig + SHIFT_KB
        if tp == "HitMoveEvent":
            hd = ce["hd"]
            hd["idx"] = hd["idx"] - 2  # re-index 2..9 -> 0..7
            hd["dam"] = 0.06
            hd["m"] = 0.06
            if hd["idx"] == 7:
                # CRITICAL: Final cyclone spin hit MUST NOT knock opponent down (keeps target standing for 2 missiles!)
                hd["db"] = False
                hd["kb"] = 18
                hd["hr"] = "HitReactionMediumBackHigh"
        new_events.append(ce)

    # 2. Segment B: Aerial Jet-Hover & Twin Shoulder Missile Pod Salvo (f=35..60)
    # Leg jetfire during hovering forward dive (f=35..62)
    for jet_ev in rj_evs:
        if jet_ev.get("type") == "ParticleMoveEvent" and jet_ev.get("pn") == "fx_p_ramjet_jetfire_leg_sm":
            je = _clone_ev(jet_ev)
            je["f"] = 35
            je["d"] = 28
            new_events.append(je)

    # Re-lock enemy at f=36 before Shot 1 & f=51 before Shot 2
    look1 = find_first(rj_evs, 2, "LookAtOpponentEvent")
    look1["f"] = 36
    look1["d"] = 4
    new_events.append(look1)

    look2 = find_first(rj_evs, 20, "LookAtOpponentEvent")
    look2["f"] = 51
    look2["d"] = 4
    new_events.append(look2)

    cam = find_first(rj_evs, 4, "CameraModifierEvent")
    cam["f"] = 36
    cam["d"] = 28
    new_events.append(cam)

    # Shot 1 (Right Shoulder Pod +X, f=41): burst smoke at f=40 + projectile at f=41
    smoke1 = find_first(rj_evs, 9, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_burst_smoke")
    smoke1["f"] = 40
    smoke1["d"] = 4
    smoke1["dn"] = "fx_p_burst_smoke_right"
    smoke1["ref"] = {"r": "character_model/Reference/Hips/Spine/Spine1", "t": 1}
    smoke1["po"] = {"o": dict(POD_R_LOCAL), "s": 1}
    new_events.append(smoke1)

    af1 = find_first(rj_evs, 7, "ActionFlagsMoveEvent")
    af1["f"] = 41
    new_events.append(af1)

    aud1 = find_first(rj_evs, 10, "CharacterAudioMoveEvent")
    aud1["f"] = 41
    new_events.append(aud1)

    proj1 = find_first(rj_evs, 10, "ProjectileMoveEvent")
    proj1["f"] = 41
    proj1["po"] = {"o": dict(PROJ_R_POS_f41), "s": 1}
    proj1["atr"] = {"r": "Hips", "t": 0}
    proj1["ro"] = {"o": {"x": 8, "y": 0, "z": 0}, "s": 0}
    proj1["di"]["ar"] = True
    proj1["di"]["sp"] = {"r": "Hips", "t": 0}
    proj1["hd"]["idx"] = 100
    proj1["hd"]["dam"] = 0.22
    proj1["hd"]["m"] = 0.22
    proj1["hd"]["db"] = False
    proj1["hd"]["kb"] = 12
    proj1["hd"]["hr"] = "HitReactionLightBackHigh"
    new_events.append(proj1)

    # Shot 2 (Left Shoulder Pod -X, f=56): burst smoke at f=55 + projectile at f=56
    smoke2 = find_first(rj_evs, 24, "ParticleMoveEvent", lambda e: e.get("pn") == "fx_p_burst_smoke")
    smoke2["f"] = 55
    smoke2["d"] = 4
    smoke2["dn"] = "fx_p_burst_smoke_left"
    smoke2["ref"] = {"r": "character_model/Reference/Hips/Spine/Spine1", "t": 1}
    smoke2["po"] = {"o": dict(POD_L_LOCAL), "s": 1}
    new_events.append(smoke2)

    af2 = find_first(rj_evs, 25, "ActionFlagsMoveEvent")
    af2["f"] = 56
    new_events.append(af2)

    aud2 = find_first(rj_evs, 25, "CharacterAudioMoveEvent")
    aud2["f"] = 56
    new_events.append(aud2)

    proj2 = find_first(rj_evs, 25, "ProjectileMoveEvent")
    proj2["f"] = 56
    proj2["po"] = {"o": dict(PROJ_L_POS_f56), "s": 1}
    proj2["atr"] = {"r": "Hips", "t": 0}
    proj2["ro"] = {"o": {"x": 8, "y": 0, "z": 0}, "s": 0}
    proj2["di"]["ar"] = True
    proj2["di"]["sp"] = {"r": "Hips", "t": 0}
    proj2["hd"]["idx"] = 101
    proj2["hd"]["dam"] = 0.30
    proj2["hd"]["m"] = 0.30
    proj2["hd"]["db"] = True
    proj2["hd"]["kb"] = 20
    proj2["hd"]["hr"] = "HitReactionHeavyBack"
    new_events.append(proj2)

    # Verify total damage & meter
    tot_dam = sum(e["hd"]["dam"] for e in new_events if e.get("type") in ("HitMoveEvent", "ProjectileMoveEvent"))
    tot_m = sum(e["hd"]["m"] for e in new_events if e.get("type") in ("HitMoveEvent", "ProjectileMoveEvent"))
    assert abs(tot_dam - 1.0) < 1e-5, f"Total dam {tot_dam} != 1.0"
    assert abs(tot_m - 1.0) < 1e-5, f"Total meter {tot_m} != 1.0"

    swoop_tt = copy.deepcopy(kb_tt)
    swoop_tt["m_Name"] = "move_swoop_special_02"
    swoop_scr = copy.deepcopy(kb_scr)
    swoop_scr["moves"]["id"] = "move_swoop_special_02"
    swoop_scr["moves"]["events"] = sorted(new_events, key=lambda e: (e.get("f", 0), e.get("type", "")))
    swoop_tt["m_Script"] = json.dumps(swoop_scr, indent=2)

    # Insert or update in moves_file
    swoop_reader = copy.copy(kb_obj)
    swoop_reader.path_id = SWOOP_SP2_PID
    moves_file.objects[SWOOP_SP2_PID] = swoop_reader
    swoop_reader.save_typetree(swoop_tt)

    # Update AssetBundle container
    ab_obj = next((o for o in moves_file.objects.values() if o.type.name == "AssetBundle"), None)
    if ab_obj:
        ab_tree = ab_obj.read_typetree()
        container = [c for c in ab_tree.get("m_Container", []) if "move_swoop_special_02" not in c[0]]
        container.append([
            "assets/bundles/movedata/move_swoop_special_02.txt",
            {"preloadIndex": 0, "preloadSize": 0, "asset": {"m_FileID": 0, "m_PathID": SWOOP_SP2_PID}},
        ])
        ab_tree["m_Container"] = container
        ab_obj.save_typetree(ab_tree)

    print("Saving patched moves.assetbundle with packer='lz4'...")
    with open(MOVES_BUNDLE, "wb") as f:
        f.write(env.file.save(packer="lz4"))

    # Verify reload
    env_v = UnityPy.load(str(MOVES_BUNDLE))
    v_assets = [o for o in list(env_v.assets)[0].objects.values() if o.type.name == "TextAsset"]
    print(f"Final TextAssets count: {len(v_assets)}")
    assert len(v_assets) >= 945, f"CRITICAL: moves count {len(v_assets)} < 945!"
    found = [o for o in v_assets if o.path_id == SWOOP_SP2_PID]
    assert len(found) == 1
    v_scr = json.loads(found[0].read_typetree()["m_Script"])
    hits = [e for e in v_scr["moves"]["events"] if e.get("type") == "HitMoveEvent"]
    projs = [e for e in v_scr["moves"]["events"] if e.get("type") == "ProjectileMoveEvent"]
    assert len(hits) == 8 and hits[-1]["hd"]["db"] is False
    assert len(projs) == 2 and projs[0]["hd"]["db"] is False and projs[1]["hd"]["db"] is True
    print(f"✅ [PASS] move_swoop_special_02 injected ({len(v_scr['moves']['events'])} events, 8 spin hits + 2 missiles, dam=1.00)!")


if __name__ == "__main__":
    patch_swoop_sp2()

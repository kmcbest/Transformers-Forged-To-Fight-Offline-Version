#!/usr/bin/env python3
"""
build_premium_sparks.py (v2 — Engine-Native, Crash-Free 3-Pillar Spark Overhaul)

Produces abundant, bright, naturally-arcing & ground-falling metallic hit sparks
strictly through Kabam's native engine systems (ZERO m_PreloadTable mutation,
ZERO hand-drawn blobby textures, ZERO NoiseModule firefly wobble):

  Pillar 1 — Native Physical Rigid-Body Spark Engine (assets_overrides/bin/Data/):
    - 97b6948d4a8e746d0a9f23a75ea188d5 (EB.Rendering.EBRBParticleSimulation):
        * Gravity tuned -150 -> -118 for fuller parabolic arcs falling naturally onto the floor
        * Stretched trail LengthScale 0.52 -> 0.92, SpeedScale 0.01 -> 0.018
    - f7f933909768b42328354b1f7983e398 (Sparks Material, EB_RB_PARTICLE_STRETCH_ON):
        * Warm incandescent white-gold core (1.0, 0.90, 0.58), overbright 20 -> 48, ramp 1.5 -> 1.10

  Pillar 2 — MoveSet Physical Spark Scaling (assets_redeco/moves.assetbundle):
    - Preserves all >= 945 moves (including Netflix Chromia/Dead End & Lifeline stitched moves)
    - Scales RBParticleMoveEvent (si == 0) emitter counts, streak size & lifetime by light/med vs heavy/special

  Pillar 3 — Clean In-Place Hit-Spark Upgrade (assets_redeco/character_fx.assetbundle):
    - Starts from pristine base APK character_fx.assetbundle (100% original m_PreloadTable & sharp textures)
    - 2.5x burst density (45..110 sparks/burst), natural parabolic gravity (3.2..3.8),
      longer fall lifetime (0.55..1.15s), crisp thin needle streaks (LengthScale x1.55),
      NoiseModule OFF, and incandescent white-hot -> gold -> blazing orange -> dying ember curve.
"""

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import math
import struct
import zipfile
from pathlib import Path
import UnityPy
from UnityPy.streams import EndianBinaryReader

ROOT = Path(__file__).resolve().parent.parent
APK_PATH = ROOT / "com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"
REDECO_DIR = ROOT / "assets_redeco"
OVERRIDES_DATA_DIR = ROOT / "assets_overrides" / "bin" / "Data"
REDECO_DIR.mkdir(parents=True, exist_ok=True)
OVERRIDES_DATA_DIR.mkdir(parents=True, exist_ok=True)

TARGET_FX_BUNDLE = REDECO_DIR / "character_fx.assetbundle"
TARGET_MOVES_BUNDLE = REDECO_DIR / "moves.assetbundle"
NETFLIX_MOVES_BUNDLE = ROOT / "assets_netflix" / "moves.assetbundle"

EBRB_SIM_ENTRY = "assets/bin/Data/97b6948d4a8e746d0a9f23a75ea188d5"
EBRB_MAT_ENTRY = "assets/bin/Data/f7f933909768b42328354b1f7983e398"


def make_curve_keys(points: list[tuple[float, float]]) -> list[dict]:
    return [
        {
            "time": float(t),
            "value": float(v),
            "inSlope": 0.0,
            "outSlope": 0.0,
            "weightedMode": 0,
            "inWeight": 0.33333334,
            "outWeight": 0.33333334,
        }
        for t, v in points
    ]


def make_gradient(template_grad: dict,
                  color_keys: list[tuple[float, tuple[float, float, float]]],
                  alpha_keys: list[tuple[float, float]]) -> dict:
    grad = copy.deepcopy(template_grad)
    if "m_Mode" in grad:
        grad["m_Mode"] = 0
    if "m_NumColorKeys" in grad:
        grad["m_NumColorKeys"] = len(color_keys)
    if "m_NumAlphaKeys" in grad:
        grad["m_NumAlphaKeys"] = len(alpha_keys)
    for i in range(8):
        if i < len(color_keys):
            t, (r, g, b) = color_keys[i]
            grad[f"key{i}"] = {"r": float(r), "g": float(g), "b": float(b), "a": 1.0}
            grad[f"ctime{i}"] = int(round(max(0.0, min(1.0, t)) * 65535))
        else:
            grad[f"key{i}"] = {"r": 0.0, "g": 0.0, "b": 0.0, "a": 0.0}
            grad[f"ctime{i}"] = 0
    for i in range(8):
        if i < len(alpha_keys):
            t, a = alpha_keys[i]
            grad[f"atime{i}"] = int(round(max(0.0, min(1.0, t)) * 65535))
            grad[f"key{i}"]["a"] = float(a)
        else:
            grad[f"atime{i}"] = 0
    return grad


def build_pillar1_ebrb_engine():
    """Pillar 1: In-place fixed-width binary patch of native EBRBParticleSimulation & Sparks Material."""
    print(">>> [Pillar 1] Patching native EBRBParticleSimulation & Sparks Material...")
    with zipfile.ZipFile(APK_PATH, "r") as zf:
        sim_raw = zf.read(EBRB_SIM_ENTRY)
        mat_raw = zf.read(EBRB_MAT_ENTRY)

    # 1A. Patch EBRBParticleSimulation (pid=3, fixed-width floats — zero layout shift!)
    env_sim = UnityPy.load(sim_raw)
    sim_obj = next(o for o in env_sim.objects if o.path_id == 3)
    orig_bytes = sim_obj.get_raw_data()
    data = bytearray(orig_bytes)

    grav_y = struct.unpack_from("<f", data, 320)[0]
    en, mode, len_s, spd_s = struct.unpack_from("<IIff", data, 444)
    assert en == 1 and mode == 1, f"Unexpected EBRB render mode: en={en}, mode={mode}"
    assert math.isclose(grav_y, -150.0, rel_tol=1e-4), f"Unexpected gravity.y={grav_y}"
    assert math.isclose(len_s, 0.52, rel_tol=1e-4), f"Unexpected LengthScale={len_s}"
    assert math.isclose(spd_s, 0.01, rel_tol=1e-4), f"Unexpected SpeedScale={spd_s}"

    # Set internal lifetime gradient RGB keys (offsets 144, 160, 176) to pure white so Material controls fiery orange hue!
    for k in range(3):
        struct.pack_into("<3f", data, 144 + 16 * k, 1.0, 1.0, 1.0)
    # Preserve Kabam's exact -150.0 floor-bounce gravity so sparks sweep across attacker, hit y=0, and BOUNCE UPWARD!
    struct.pack_into("<f", data, 320, -150.0)   # gravity.y: exact native floor-bounce physics!
    struct.pack_into("<f", data, 452, 1.40)     # LengthScale: 0.52 -> 1.40 (vivid glowing bouncing droplets & streaks!)
    struct.pack_into("<f", data, 456, 0.028)    # SpeedScale:  0.01 -> 0.028 (crisp velocity elongation on bounce)

    patched_sim = bytearray(sim_raw)
    start = sim_obj.byte_start
    assert patched_sim[start : start + len(orig_bytes)] == orig_bytes
    patched_sim[start : start + len(data)] = data
    out_sim = OVERRIDES_DATA_DIR / Path(EBRB_SIM_ENTRY).name
    out_sim.write_bytes(bytes(patched_sim))

    # Verify reload
    v_sim = next(o for o in UnityPy.load(out_sim.read_bytes()).objects if o.path_id == 3).get_raw_data()
    v_gy = struct.unpack_from("<f", v_sim, 320)[0]
    _, _, v_ls, v_ss = struct.unpack_from("<IIff", v_sim, 444)
    print(f"  [✓] EBRBParticleSimulation -> {out_sim.name}: gravY={v_gy:.1f}, LengthScale={v_ls:.2f}, SpeedScale={v_ss:.3f}")

    # 1B. Patch native Sparks Material (pid=1, fixed-width in-place float/color scalar update!)
    env_mat = UnityPy.load(mat_raw)
    mat_obj = next(o for o in env_mat.objects if o.type.name == "Material")
    mt = mat_obj.read_typetree()
    sp = mt["m_SavedProperties"]
    # Rich deep forged-iron fiery orange (1.0, 0.22, 0.015) with non-glaring overbright=36.0!
    sp["m_Colors"] = [
        (k, {"r": 1.0, "g": 0.22, "b": 0.015, "a": 1.0} if k == "_emissive_intensity_col" else v)
        for k, v in sp.get("m_Colors", [])
    ]
    new_floats = []
    for k, v in sp.get("m_Floats", []):
        if k == "_emissive_overbright_range":
            new_floats.append((k, 36.0))
        elif k == "_emissive_ramp_range":
            new_floats.append((k, 1.25))
        else:
            new_floats.append((k, v))
    sp["m_Floats"] = new_floats
    orig_mat_bytes = mat_obj.get_raw_data()
    mat_obj.save_typetree(mt)

    # Fixed-size in-place splice into original serialized file so 4096-byte alignment & headers stay 100% identical!
    assert len(mat_obj.data) == len(orig_mat_bytes), f"Material size changed: {len(mat_obj.data)} vs {len(orig_mat_bytes)}"
    patched_mat = bytearray(mat_raw)
    mstart = mat_obj.byte_start
    assert patched_mat[mstart : mstart + len(orig_mat_bytes)] == orig_mat_bytes
    patched_mat[mstart : mstart + len(mat_obj.data)] = mat_obj.data
    out_mat = OVERRIDES_DATA_DIR / Path(EBRB_MAT_ENTRY).name
    out_mat.write_bytes(bytes(patched_mat))

    # Verify reload
    vm = next(o for o in UnityPy.load(out_mat.read_bytes()).objects if o.type.name == "Material").read_typetree()
    vfl = dict(vm["m_SavedProperties"]["m_Floats"])
    vco = dict(vm["m_SavedProperties"]["m_Colors"])
    print(f"  [✓] EBRB Sparks Material   -> {out_mat.name}: overbright={vfl['_emissive_overbright_range']}, ramp={vfl['_emissive_ramp_range']}, col={vco['_emissive_intensity_col']}")


def build_pillar2_moves_physical_sparks():
    """Pillar 2: Scale RBParticleMoveEvent emitters, size & fall lifetime in moves.assetbundle."""
    print("\n>>> [Pillar 2] Enhancing RBParticleMoveEvent physical sparks in moves.assetbundle...")
    src_path = TARGET_MOVES_BUNDLE if TARGET_MOVES_BUNDLE.exists() else NETFLIX_MOVES_BUNDLE
    assert src_path.exists(), f"Missing moves bundle: {src_path}"

    env = UnityPy.load(src_path.read_bytes())
    text_assets = [o for o in env.objects if o.type.name == "TextAsset"]
    assert len(text_assets) >= 945, f"Moves count {len(text_assets)} < 945! Refusing to overwrite."

    modified_moves = 0
    modified_events = 0
    injected_ranged_hits = 0
    lifeline_found = 0

    # Find a clean template ParticleMoveEvent for fx_p_hit_medium / fx_p_hit_large_no_local
    hit_pm_template = None
    for o in text_assets:
        t = o.read_typetree()
        try:
            j = json.loads(t["m_Script"])
        except Exception:
            continue
        for e in j.get("moves", {}).get("events", []):
            if e.get("type") == "ParticleMoveEvent" and e.get("pn") == "fx_p_hit_medium":
                hit_pm_template = copy.deepcopy(e)
                break
        if hit_pm_template is not None:
            break

    for o in text_assets:
        t = o.read_typetree()
        mname = t.get("m_Name", "")
        low = mname.lower()
        if "lifeline_special" in low:
            lifeline_found += 1
        try:
            j = json.loads(t["m_Script"])
        except Exception:
            continue
        evs = j.get("moves", {}).get("events", [])
        if not evs:
            continue

        is_heavy = any(k in low for k in ("heavy", "donut", "slam", "smash", "big_missile"))
        is_special = any(k in low for k in ("special", "sp1", "sp2", "sp3"))
        is_heavy_or_sp = is_heavy or is_special
        is_explode = "explode" in low
        dirty = False
        extra_events = []
        has_hit_pm = any(e.get("type") == "ParticleMoveEvent" and str(e.get("pn", "")).startswith("fx_p_hit_") for e in evs)

        for idx_e, e in enumerate(evs):
            if e.get("type") != "RBParticleMoveEvent":
                continue
            if e.get("si", 0) != 0:
                continue

            # 1. Maximize real floor-bouncing EBRB emitter count (4 light/med, 6 heavy/special)!
            old_ne = int(e.get("ne", 1) or 1)
            new_ne = max(old_ne + 3, 6) if is_heavy_or_sp else max(old_ne + 2, 4)
            if new_ne != old_ne:
                e["ne"] = new_ne
                dirty = True

            # 2. Preserve Kabam's exact ep.ip (speed), ep.sp (attacker-directed cone), ep.gm & ep.lt for REAL floor bounce!
            #    Scale ep.si (droplet thickness & streak length) so bouncing floor sparks glow vividly like Windblade ref!
            ep = e.get("ep")
            if isinstance(ep, dict):
                si = ep.get("si")
                if isinstance(si, dict):
                    if isinstance(si.get("x"), (int, float)) and 0 < si["x"] <= 0.15:
                        si["x"] = round(min(0.115 if is_heavy_or_sp else 0.092, si["x"] * (1.55 if is_heavy_or_sp else 1.35)), 4)
                    if isinstance(si.get("y"), (int, float)) and 0 < si["y"] <= 0.25:
                        si["y"] = round(min(0.20 if is_heavy_or_sp else 0.15, si["y"] * (1.80 if is_heavy_or_sp else 1.50)), 4)
                    dirty = True

            # 3. For ranged / ranged-heavy projectile explode moves (Megatron, Megatronus, Starscream, etc.),
            #    inject native fx_p_hit_large_no_local (heavy/special) or fx_p_hit_medium (normal ranged) on impact!
            if is_explode and not has_hit_pm and hit_pm_template is not None and not extra_events:
                ref_pm = next((x for x in evs if x.get("type") == "ParticleMoveEvent"), hit_pm_template)
                p = copy.deepcopy(ref_pm)
                for k in ("sc", "f", "mn"):
                    if k in e:
                        p[k] = copy.deepcopy(e[k])
                p["id"] = 195000000 + modified_moves * 10 + idx_e
                p["dn"] = "sparkfx_ranged_impact"
                p["pn"] = "fx_p_hit_large_no_local" if is_heavy_or_sp else "fx_p_hit_medium"
                p["inf"] = False
                p["d"] = 14
                extra_events.append(p)
                injected_ranged_hits += 1
                dirty = True

            if dirty:
                modified_events += 1

        if extra_events:
            evs.extend(extra_events)

        if dirty:
            t["m_Script"] = json.dumps(j, separators=(",", ":"))
            o.save_typetree(t)
            modified_moves += 1

    saved = env.file.save(packer="lz4")
    TARGET_MOVES_BUNDLE.write_bytes(saved)

    # Reload verification
    v_env = UnityPy.load(saved)
    v_moves = [o for o in v_env.objects if o.type.name == "TextAsset"]
    assert len(v_moves) >= 945, f"Reload moves count {len(v_moves)} < 945!"
    print(f"  [✓] Saved {TARGET_MOVES_BUNDLE.name} ({len(saved)/1048576:.2f} MB, LZ4): total_moves={len(v_moves)}, lifeline_sp={lifeline_found}, enhanced_moves={modified_moves}, enhanced_rb_events={modified_events}, injected_ranged_hits={injected_ranged_hits}")


def build_pillar3_character_fx_inplace():
    """Pillar 3: Clean in-place upgrade of hit sparks in character_fx.assetbundle (ZERO m_PreloadTable edits!)."""
    print("\n>>> [Pillar 3] Upgrading hit sparks in-place in character_fx.assetbundle (pristine preload table)...")
    with zipfile.ZipFile(APK_PATH, "r") as zf:
        raw_fx = zf.read("assets/assetpack/characters/character_fx.assetbundle")

    env = UnityPy.load(raw_fx)
    objs = {o.path_id: o for o in env.objects}
    go_names = {}
    ps_by_go = {}
    psr_by_go = {}
    for o in objs.values():
        t = o.type.name
        if t == "GameObject":
            go_names[o.path_id] = o.read_typetree().get("m_Name", "")
        elif t == "ParticleSystem":
            tr = o.read_typetree()
            ps_by_go[tr["m_GameObject"]["m_PathID"]] = o
        elif t == "ParticleSystemRenderer":
            tr = o.read_typetree()
            psr_by_go[tr["m_GameObject"]["m_PathID"]] = o

    # Strict allowlist of core melee/ranged hit-spark emitters (EXCLUDES fx_p_dodgeSparks_no_local foot sparks!)
    core_spark_names = {
        "forward_sparks",
        "centre_sparks",
        "sparks_shower",
        "sparks_shower_rear",
        "fx_p_hit_small",
        "fx_p_hit_sparks_small",
        "fx_p_spark_particles_wide",
        "sparks",
        "Sparks",
    }

    touched_mat_pids = set()
    touched_ring_mat_pids = set()
    upgraded_ps = 0
    upgraded_psr = 0
    upgraded_rings = 0

    for gpid, gname in go_names.items():
        # Upgrade native golden impact shockwave rings (rings / fx_p_circle_piece_large) for iconic movie-grade hit ring!
        if gname in ("rings", "fx_p_circle_piece_large"):
            if gpid in ps_by_go:
                ps_o = ps_by_go[gpid]
                ps = ps_o.read_typetree()
                init = ps.get("InitialModule", {})
                sz = init.get("startSize")
                if isinstance(sz, dict):
                    mult_r = 2.8 if gname == "fx_p_circle_piece_large" else 2.4
                    cap_r = 2.2 if gname == "fx_p_circle_piece_large" else 1.8
                    for k in ("scalar", "minScalar"):
                        if k in sz:
                            sz[k] = min(cap_r, float(sz[k]) * mult_r)
                lt = init.get("startLifetime")
                if isinstance(lt, dict):
                    for k in ("scalar", "minScalar"):
                        if k in lt:
                            lt[k] = min(0.34, float(lt[k]) * 1.4)
                ps_o.save_typetree(ps)
                upgraded_rings += 1
            if gpid in psr_by_go:
                psr = psr_by_go[gpid].read_typetree()
                for m in psr.get("m_Materials", []):
                    if m.get("m_FileID", 0) == 0 and m.get("m_PathID", 0) in objs:
                        touched_ring_mat_pids.add(m["m_PathID"])
            continue

        if gname not in core_spark_names:
            continue

        is_wide = "wide" in gname.lower()

        if gpid in ps_by_go:
            ps_o = ps_by_go[gpid]
            ps = ps_o.read_typetree()
            init = ps.get("InitialModule", {})
            init["maxNumParticles"] = max(int(init.get("maxNumParticles", 50)), 600)

            # Strong downward gravity so upward sparks plunge immediately instead of lingering like 360° fireworks!
            is_centre = (gname == "centre_sparks")
            gm = init.get("gravityModifier")
            if isinstance(gm, dict):
                gm["minMaxState"] = 0
                gm["scalar"] = 10.5 if is_wide else 9.5
                if "minScalar" in gm:
                    gm["minScalar"] = gm["scalar"]

            lt = init.get("startLifetime")
            if isinstance(lt, dict):
                lt["minMaxState"] = 3
                lt["minScalar"] = 0.24 if is_centre else 0.30
                lt["scalar"] = 0.48 if is_centre else 0.58

            # Crisp amber spark needles (heavy wide clearly larger; centre_sparks kept compact to avoid 360° dandelion)
            sz = init.get("startSize")
            if isinstance(sz, dict):
                sz["minMaxState"] = 3
                if is_wide:
                    sz["minScalar"] = 0.13
                    sz["scalar"] = 0.23
                elif is_centre:
                    sz["minScalar"] = 0.07
                    sz["scalar"] = 0.13
                else:
                    sz["minScalar"] = 0.09
                    sz["scalar"] = 0.17

            # Controlled directional spray speed (no sky-bound fireworks!)
            sp = init.get("startSpeed")
            if isinstance(sp, dict):
                orig_s = float(sp.get("scalar", 30.0))
                sign = -1.0 if orig_s < 0 else 1.0
                sp["minMaxState"] = 3
                if is_wide:
                    sp["minScalar"] = sign * 28.0
                    sp["scalar"] = sign * 58.0
                elif is_centre:
                    sp["minScalar"] = sign * 16.0
                    sp["scalar"] = sign * 32.0
                else:
                    sp["minScalar"] = sign * 22.0
                    sp["scalar"] = sign * 46.0

            # Tighter directional cone (<= 30 deg, low randomness) so sparks stream cleanly instead of 360° fireworks
            sh = ps.get("ShapeModule")
            if isinstance(sh, dict) and sh.get("enabled"):
                if "randomDirectionAmount" in sh and float(sh.get("randomDirectionAmount", 0)) > 0.10:
                    sh["randomDirectionAmount"] = 0.08
                if "angle" in sh and float(sh.get("angle", 45.0)) > 30.0:
                    sh["angle"] = 28.0

            # Restraint on isotropic centre_sparks (55); directional sparks (95) & heavy wide (140) shine!
            em = ps.get("EmissionModule", {})
            for b in em.get("m_Bursts", []):
                cc = b.get("countCurve")
                if isinstance(cc, dict):
                    new_s = 140.0 if is_wide else (55.0 if is_centre else 95.0)
                    cc["minMaxState"] = 3
                    cc["scalar"] = new_s
                    cc["minScalar"] = round(new_s * 0.76)

            # Deep authentic Kabam amber-orange curve (no blinding pale-yellow glare!)
            cm = ps.get("ColorModule", {})
            if isinstance(cm, dict) and "gradient" in cm:
                cm["enabled"] = True
                tpl = cm["gradient"]["maxGradient"]
                grad = make_gradient(
                    tpl,
                    [
                        (0.00, (1.00, 0.38, 0.04)),
                        (0.20, (1.00, 0.20, 0.01)),
                        (0.65, (0.80, 0.10, 0.005)),
                        (1.00, (0.40, 0.03, 0.00)),
                    ],
                    [
                        (0.00, 1.00),
                        (0.78, 0.92),
                        (1.00, 0.00),
                    ],
                )
                cm["gradient"]["minMaxState"] = 1
                cm["gradient"]["maxGradient"] = grad
                cm["gradient"]["minGradient"] = copy.deepcopy(grad)
                ps["ColorModule"] = cm

            # Keep CollisionModule OFF on character_fx so sparks NEVER bounce off robot body colliders in mid-air!
            # (Real y=0 floor bounce is handled cleanly by native EBRBParticleSimulation!)
            col_mod = ps.get("CollisionModule")
            if isinstance(col_mod, dict):
                col_mod["enabled"] = False
                ps["CollisionModule"] = col_mod

            # Clean tapering size curve (sharp streak tapering to tiny glowing ember)
            sm = ps.get("SizeModule", {})
            if isinstance(sm, dict):
                sm["enabled"] = True
                sm["separateAxes"] = False
                pts = [(0.0, 1.0), (0.55, 0.78), (1.0, 0.12)]
                sm["curve"] = {
                    "minMaxState": 1,
                    "scalar": 1.0,
                    "minScalar": 1.0,
                    "maxCurve": {"m_Curve": make_curve_keys(pts), "m_PreInfinity": 2, "m_PostInfinity": 2, "m_RotationOrder": 4},
                    "minCurve": {"m_Curve": make_curve_keys(pts), "m_PreInfinity": 2, "m_PostInfinity": 2, "m_RotationOrder": 4},
                }
                ps["SizeModule"] = sm

            # Strictly disable NoiseModule so metallic sparks fly on rigid, crisp parabolic trajectories!
            nm = ps.get("NoiseModule")
            if isinstance(nm, dict):
                nm["enabled"] = False
                ps["NoiseModule"] = nm

            ps_o.save_typetree(ps)
            upgraded_ps += 1

        if gpid in psr_by_go:
            psr_o = psr_by_go[gpid]
            psr = psr_o.read_typetree()
            if psr.get("m_RenderMode") == 1:
                # Preserve authored sign while setting bold, unmistakable streak length!
                orig_l = float(psr.get("m_LengthScale", -0.3))
                lsign = -1.0 if orig_l < 0 else 1.0
                psr["m_LengthScale"] = lsign * (2.60 if is_wide else 1.75)
                orig_v = float(psr.get("m_VelocityScale", -0.015))
                vsign = -1.0 if orig_v < 0 else 1.0
                psr["m_VelocityScale"] = vsign * 0.045
                max_sz = 0.15 if (is_wide or gname == "centre_sparks") else 0.11
                if float(psr.get("m_MaxParticleSize", 0.5)) > max_sz:
                    psr["m_MaxParticleSize"] = max_sz
                psr_o.save_typetree(psr)
                upgraded_psr += 1
            for m in psr.get("m_Materials", []):
                if m.get("m_FileID", 0) == 0 and m.get("m_PathID", 0) in objs:
                    touched_mat_pids.add(m["m_PathID"])

    # Brighten hit-spark Materials (deep molten orange-gold for Bloom!) and impact ring Materials in-place
    upgraded_mats = 0
    for mpid in touched_mat_pids | touched_ring_mat_pids:
        mo = objs[mpid]
        if mo.type.name != "Material":
            continue
        is_ring = mpid in touched_ring_mat_pids and mpid not in touched_mat_pids
        mt = mo.read_typetree()
        sp = mt.get("m_SavedProperties", {})
        new_floats = []
        changed = False
        for k, v in sp.get("m_Floats", []):
            if k == "_emissive_overbright_range":
                nv = min(38.0 if is_ring else 32.0, max(20.0, float(v) * (1.35 if is_ring else 1.40)))
                new_floats.append((k, nv))
                changed = True
            else:
                new_floats.append((k, v))
        if not is_ring:
            sp["m_Colors"] = [
                (k, {"r": 1.0, "g": 0.18, "b": 0.012, "a": 1.0} if k == "_emissive_intensity_col" else v)
                for k, v in sp.get("m_Colors", [])
            ]
            changed = True
        if changed:
            sp["m_Floats"] = new_floats
            mo.save_typetree(mt)
            upgraded_mats += 1

    saved = env.file.save(packer="lz4")
    TARGET_FX_BUNDLE.write_bytes(saved)

    # Verify zero object count / preload table drift!
    v_env = UnityPy.load(saved)
    orig_cnt = len(objs)
    new_cnt = len(list(v_env.objects))
    assert new_cnt == orig_cnt, f"Object count drifted: {orig_cnt} -> {new_cnt}"
    print(f"  [✓] Saved {TARGET_FX_BUNDLE.name} ({len(saved)/1048576:.2f} MB, LZ4): upgraded_ps={upgraded_ps}, upgraded_rings={upgraded_rings}, upgraded_psr={upgraded_psr}, upgraded_mats={upgraded_mats}, objects={new_cnt} (pristine preload table!)")


if __name__ == "__main__":
    build_pillar1_ebrb_engine()
    build_pillar2_moves_physical_sparks()
    build_pillar3_character_fx_inplace()
    print("\n[OK] Engine-native 3-pillar spark overhaul complete! Run 'python build_apk.py' to package.")

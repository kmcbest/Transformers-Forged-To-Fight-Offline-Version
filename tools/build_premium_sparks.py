#!/usr/bin/env python3
"""
build_premium_sparks.py

Builds a multi-layer, HDR-emissive golden hit-spark VFX overhaul into:
  - assets_redeco/character_fx.assetbundle
  - assets_redeco/character_fx_procedural.assetbundle

Architecture:
  1. Generates a self-contained 256x256 RGBA32 soft-halo warm-core Texture2D
     with full mipmap chain (9 mip levels, 349524 bytes, Clamp wrap, sRGB).
  2. Creates 3 HDR-overbright emissive Materials (ordinary, heavy, flash) with
     explicit Unity shader keywords and properly updated m_Floats tuples.
  3. Upgrades existing spark ParticleSystems with ColorOverLifetime, SizeOverLifetime,
     NoiseModule turbulence, and Stretched Billboard rendering.
  4. Clones & attaches 2 extra child ParticleSystem layers onto root hit prefabs:
     - premium_spark_spray: wide high-velocity golden spark streaks
     - premium_spark_flash: instant impact core halo flash
  5. Rebuilds AssetBundle.m_PreloadTable slices for every prefab so Unity loads
     all new child components, materials, and texture dependencies cleanly.
  6. Saves with LZ4 compression and runs a full UnityPy reload verification.
"""

import sys
import math
import copy
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

try:
    import UnityPy
except ImportError:
    print("UnityPy is required: pip install UnityPy lz4")
    sys.exit(1)

ROOT = Path(__file__).resolve().parent.parent
APK_PATH = ROOT / "com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk"
REDECO_DIR = ROOT / "assets_redeco"
REDECO_DIR.mkdir(exist_ok=True)

TARGET_FX_BUNDLE = REDECO_DIR / "character_fx.assetbundle"
TARGET_PROCEDURAL_BUNDLE = REDECO_DIR / "character_fx_procedural.assetbundle"

TEX_HALO_PID = 1900000000000000001
MAT_ORDINARY_PID = 1900000000000000011
MAT_HEAVY_PID = 1900000000000000012
MAT_FLASH_PID = 1900000000000000013


def generate_soft_halo_rgba_mipchain(base_size: int = 256) -> tuple[bytes, int]:
    """Generate a 256x256 RGBA32 warm-core broad soft-halo texture with full mipmap chain."""
    # Level 0
    level = bytearray(base_size * base_size * 4)
    half = (base_size - 1) * 0.5
    inv_half = 1.0 / half
    idx = 0
    for y in range(base_size):
        dy = (y - half) * inv_half
        for x in range(base_size):
            dx = (x - half) * inv_half
            r = math.sqrt(dx * dx + dy * dy)
            if r >= 1.0:
                level[idx : idx + 4] = b"\x00\x00\x00\x00"
            else:
                edge = (1.0 - r * r) ** 2
                core = math.exp(-(r * r) / (0.12 * 0.12))
                halo = 0.65 * math.exp(-(r * r) / (0.38 * 0.38))
                intensity = min(1.0, (core + halo) * edge)
                cr = 255
                cg = int(min(255, 210 + 45 * core))
                cb = int(min(255, 110 + 145 * core))
                ca = int(max(0, min(255, intensity * 255.0)))
                level[idx] = cr
                level[idx + 1] = cg
                level[idx + 2] = cb
                level[idx + 3] = ca
            idx += 4

    out = bytearray(level)
    w = base_size
    prev = level
    mip_count = 1
    while w > 1:
        nw = w // 2
        nxt = bytearray(nw * nw * 4)
        for y in range(nw):
            for x in range(nw):
                p00 = ((2 * y) * w + (2 * x)) * 4
                p01 = ((2 * y) * w + (2 * x + 1)) * 4
                p10 = ((2 * y + 1) * w + (2 * x)) * 4
                p11 = ((2 * y + 1) * w + (2 * x + 1)) * 4
                di = (y * nw + x) * 4
                for c in range(4):
                    nxt[di + c] = (prev[p00 + c] + prev[p01 + c] + prev[p10 + c] + prev[p11 + c]) // 4
        out.extend(nxt)
        prev = nxt
        w = nw
        mip_count += 1
    return bytes(out), mip_count


def make_curve_keys(points: list[tuple[float, float]]) -> list[dict]:
    keys = []
    for t, v in points:
        keys.append({
            "time": float(t),
            "value": float(v),
            "inSlope": 0.0,
            "outSlope": 0.0,
            "weightedMode": 0,
            "inWeight": 0.33333334,
            "outWeight": 0.33333334,
        })
    return keys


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


def apply_golden_lifetime_curves(ps_tree: dict, is_flash: bool = False) -> None:
    cm = ps_tree.get("ColorModule", {})
    if isinstance(cm, dict) and "gradient" in cm:
        cm["enabled"] = True
        tpl_grad = cm["gradient"]["maxGradient"]
        if is_flash:
            grad = make_gradient(
                tpl_grad,
                [(0.0, (1.0, 0.96, 0.80)), (0.35, (1.0, 0.78, 0.25)), (1.0, (1.0, 0.45, 0.05))],
                [(0.0, 0.95), (0.30, 0.70), (1.0, 0.0)],
            )
        else:
            grad = make_gradient(
                tpl_grad,
                [(0.0, (1.0, 0.96, 0.78)), (0.30, (1.0, 0.76, 0.20)), (0.75, (1.0, 0.48, 0.06)), (1.0, (0.95, 0.25, 0.02))],
                [(0.0, 1.0), (0.65, 0.90), (1.0, 0.0)],
            )
        cm["gradient"]["minMaxState"] = 1
        cm["gradient"]["maxColor"] = {"r": 1.0, "g": 0.85, "b": 0.35, "a": 1.0}
        cm["gradient"]["minColor"] = {"r": 1.0, "g": 0.85, "b": 0.35, "a": 1.0}
        cm["gradient"]["maxGradient"] = grad
        cm["gradient"]["minGradient"] = copy.deepcopy(grad)
        ps_tree["ColorModule"] = cm

    sm = ps_tree.get("SizeModule", {})
    if isinstance(sm, dict):
        sm["enabled"] = True
        sm["separateAxes"] = False
        curve_pts = [(0.0, 0.65), (0.20, 1.0), (1.0, 0.05)] if is_flash else [(0.0, 1.0), (0.45, 0.72), (1.0, 0.05)]
        sm["curve"] = {
            "minMaxState": 1,
            "scalar": 1.0,
            "minScalar": 1.0,
            "maxCurve": {"m_Curve": make_curve_keys(curve_pts), "m_PreInfinity": 2, "m_PostInfinity": 2, "m_RotationOrder": 4},
            "minCurve": {"m_Curve": make_curve_keys(curve_pts), "m_PreInfinity": 2, "m_PostInfinity": 2, "m_RotationOrder": 4},
        }
        ps_tree["SizeModule"] = sm

    nm = ps_tree.get("NoiseModule", {})
    if isinstance(nm, dict) and not is_flash:
        nm["enabled"] = True
        if "strength" in nm and isinstance(nm["strength"], dict):
            nm["strength"]["minMaxState"] = 0
            nm["strength"]["scalar"] = 2.0
        if "frequency" in nm:
            nm["frequency"] = 1.5
        if "quality" in nm:
            nm["quality"] = 1
        ps_tree["NoiseModule"] = nm


def set_material_props(mat_tree: dict, name: str, tex_pid: int,
                       col_rgba: tuple[float, float, float, float],
                       overbright: float, ramp_range: float) -> None:
    """Configure Material with custom texture, clean additive keywords, and updated m_Floats tuples."""
    mat_tree["m_Name"] = name
    mat_tree["m_ShaderKeywords"] = (
        "EB_DECAY_ON EB_PARTICLE_ALPHA_FROM_EMISSIVE_ON "
        "EB_PARTICLE_TINT_EMISSIVE_ON EB_POSTFX_COLOR_NONE _EMISSIVE_TEX _MODE_EMISSIVE"
    )
    mat_tree["m_CustomRenderQueue"] = 3100
    sp = mat_tree.get("m_SavedProperties", {})

    # Bind _emissive_tex
    new_tex_envs = []
    for k, v in sp.get("m_TexEnvs", []):
        if k in ("_emissive_tex", "_MainTex"):
            v["m_Texture"] = {"m_FileID": 0, "m_PathID": tex_pid}
            v["m_Scale"] = {"x": 1.0, "y": 1.0}
            v["m_Offset"] = {"x": 0.0, "y": 0.0}
        new_tex_envs.append((k, v))
    sp["m_TexEnvs"] = new_tex_envs

    # Colors
    r, g, b, a = col_rgba
    new_colors = []
    for k, v in sp.get("m_Colors", []):
        if k == "_emissive_intensity_col":
            v = {"r": r, "g": g, "b": b, "a": a}
        elif k in ("_Color", "_TintColor"):
            v = {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0}
        new_colors.append((k, v))
    sp["m_Colors"] = new_colors

    # Floats (note: UnityPy stores m_Floats as list of (key, float) tuples!)
    float_overrides = {
        "EB_DECAY": 1.0,
        "EB_PARTICLE_ALPHA_FROM_EMISSIVE": 1.0,
        "EB_PARTICLE_HEIGHT_FADE": 0.0,
        "EB_PARTICLE_TINT_EMISSIVE": 1.0,
        "EB_POSTFX_COLOR": 2.0,
        "_BlendOp": 0.0,
        "_SrcFactor": 5.0,
        "_DstFactor": 1.0,
        "_DepthTest": 8.0,
        "_DepthSoftness": 5.0,
        "_GroundHeight": 0.0,
        "_HeightFade": 0.1,
        "_HueShift": 0.0,
        "_Mode": 1.0,
        "_Sat": 1.0,
        "_Value": 1.0,
        "_emissive_none": 0.0,
        "_emissive_overbright_range": float(overbright),
        "_emissive_ramp_range": float(ramp_range),
    }
    existing_keys = set()
    new_floats = []
    for k, v in sp.get("m_Floats", []):
        existing_keys.add(k)
        new_floats.append((k, float_overrides.get(k, v)))
    for k, v in float_overrides.items():
        if k not in existing_keys:
            new_floats.append((k, v))
    sp["m_Floats"] = new_floats


def clone_child_particle_layer(
    sf,
    template_go_reader,
    template_tr_reader,
    template_ps_reader,
    template_psr_reader,
    parent_tr_pid: int,
    parent_tr_tree: dict,
    child_name: str,
    next_pid_fn,
    mat_pid: int,
    is_flash: bool,
    is_heavy: bool,
) -> list[int]:
    """Create GameObject + Transform + ParticleSystem + ParticleSystemRenderer child."""
    go_pid = next_pid_fn()
    tr_pid = next_pid_fn()
    ps_pid = next_pid_fn()
    psr_pid = next_pid_fn()

    # 1. GameObject
    go_tree = copy.deepcopy(template_go_reader.read_typetree())
    go_tree["m_Name"] = child_name
    go_tree["m_IsActive"] = True
    go_tree["m_Component"] = [
        {"component": {"m_FileID": 0, "m_PathID": tr_pid}},
        {"component": {"m_FileID": 0, "m_PathID": ps_pid}},
        {"component": {"m_FileID": 0, "m_PathID": psr_pid}},
    ]
    go_r = copy.copy(template_go_reader)
    go_r.path_id = go_pid
    go_r.save_typetree(go_tree)
    sf.objects[go_pid] = go_r

    # 2. Transform
    tr_tree = copy.deepcopy(template_tr_reader.read_typetree())
    tr_tree["m_GameObject"] = {"m_FileID": 0, "m_PathID": go_pid}
    tr_tree["m_Father"] = {"m_FileID": 0, "m_PathID": parent_tr_pid}
    tr_tree["m_Children"] = []
    tr_tree["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
    tr_tree["m_LocalRotation"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
    tr_tree["m_LocalScale"] = {"x": 1.0, "y": 1.0, "z": 1.0}
    tr_r = copy.copy(template_tr_reader)
    tr_r.path_id = tr_pid
    tr_r.save_typetree(tr_tree)
    sf.objects[tr_pid] = tr_r

    parent_tr_tree.setdefault("m_Children", []).append({"m_FileID": 0, "m_PathID": tr_pid})

    # 3. ParticleSystem
    ps_tree = copy.deepcopy(template_ps_reader.read_typetree())
    ps_tree["m_GameObject"] = {"m_FileID": 0, "m_PathID": go_pid}
    ps_tree["playOnAwake"] = True
    ps_tree["looping"] = False
    ps_tree["lengthInSec"] = 1.0

    init = ps_tree.get("InitialModule", {})
    init["maxNumParticles"] = 12 if is_flash else 400
    if is_flash:
        init["startSpeed"]["minMaxState"] = 0
        init["startSpeed"]["scalar"] = 0.0
        init["startSpeed"]["minScalar"] = 0.0
        init["startSize"]["minMaxState"] = 3
        init["startSize"]["scalar"] = 1.35 if is_heavy else 0.85
        init["startSize"]["minScalar"] = 0.90 if is_heavy else 0.55
        init["startLifetime"]["minMaxState"] = 0
        init["startLifetime"]["scalar"] = 0.28
        init["startLifetime"]["minScalar"] = 0.22
        init["gravityModifier"]["minMaxState"] = 0
        init["gravityModifier"]["scalar"] = 0.0
    else:
        init["startSpeed"]["minMaxState"] = 3
        init["startSpeed"]["scalar"] = 45.0 if is_heavy else 32.0
        init["startSpeed"]["minScalar"] = 14.0 if is_heavy else 10.0
        init["startSize"]["minMaxState"] = 3
        init["startSize"]["scalar"] = 0.14 if is_heavy else 0.10
        init["startSize"]["minScalar"] = 0.045
        init["startLifetime"]["minMaxState"] = 3
        init["startLifetime"]["scalar"] = 0.72
        init["startLifetime"]["minScalar"] = 0.34
        init["gravityModifier"]["minMaxState"] = 0
        init["gravityModifier"]["scalar"] = 10.0

    col = {"r": 1.0, "g": 0.92, "b": 0.55, "a": 1.0}
    sc = init.get("startColor", {})
    if isinstance(sc, dict):
        sc["minMaxState"] = 0
        sc["minColor"] = col
        sc["maxColor"] = col

    sh = ps_tree.get("ShapeModule", {})
    if isinstance(sh, dict):
        sh["enabled"] = True
        sh["type"] = 4  # Sphere 360-degree burst
        sh["radius"]["value"] = 0.15 if is_flash else 0.35

    em = ps_tree.get("EmissionModule", {})
    if isinstance(em, dict):
        em["enabled"] = True
        if "rateOverTime" in em and isinstance(em["rateOverTime"], dict):
            em["rateOverTime"]["scalar"] = 0.0
        burst_cnt = (2 if is_heavy else 1) if is_flash else (65 if is_heavy else 38)
        em["m_Bursts"] = [{
            "time": 0.0,
            "countCurve": {
                "minMaxState": 3 if not is_flash else 0,
                "scalar": float(burst_cnt),
                "minScalar": float(max(1, int(burst_cnt * 0.7))),
                "maxCurve": {"m_Curve": [], "m_PreInfinity": 2, "m_PostInfinity": 2, "m_RotationOrder": 4},
                "minCurve": {"m_Curve": [], "m_PreInfinity": 2, "m_PostInfinity": 2, "m_RotationOrder": 4},
            },
            "cycleCount": 1,
            "repeatInterval": 0.01,
            "probability": 1.0,
        }]

    apply_golden_lifetime_curves(ps_tree, is_flash=is_flash)
    ps_r = copy.copy(template_ps_reader)
    ps_r.path_id = ps_pid
    ps_r.save_typetree(ps_tree)
    sf.objects[ps_pid] = ps_r

    # 4. ParticleSystemRenderer
    psr_tree = copy.deepcopy(template_psr_reader.read_typetree())
    psr_tree["m_GameObject"] = {"m_FileID": 0, "m_PathID": go_pid}
    psr_tree["m_Materials"] = [{"m_FileID": 0, "m_PathID": mat_pid}]
    if is_flash:
        psr_tree["m_RenderMode"] = 0  # Billboard
        psr_tree["m_LengthScale"] = 1.0
        psr_tree["m_VelocityScale"] = 0.0
    else:
        psr_tree["m_RenderMode"] = 1  # Stretched Billboard
        psr_tree["m_LengthScale"] = -1.10 if is_heavy else -0.80
        psr_tree["m_VelocityScale"] = -0.03
    psr_r = copy.copy(template_psr_reader)
    psr_r.path_id = psr_pid
    psr_r.save_typetree(psr_tree)
    sf.objects[psr_pid] = psr_r

    return [go_pid, tr_pid, ps_pid, psr_pid]


def collect_go_subtree_deps(root_go_pid: int, comps_by_go, children_by_go, mats_by_go, mat_to_shader) -> list[int]:
    """Walk in-memory GameObject hierarchy and collect all custom dependency PathIDs."""
    deps = []
    seen = set()

    def add(pid: int):
        if pid and pid not in seen:
            seen.add(pid)
            deps.append(pid)

    stack = [root_go_pid]
    while stack:
        gpid = stack.pop()
        add(gpid)
        for cpid in comps_by_go.get(gpid, []):
            add(cpid)
        for mpid in mats_by_go.get(gpid, []):
            if mpid in (MAT_ORDINARY_PID, MAT_HEAVY_PID, MAT_FLASH_PID):
                add(mpid)
                add(TEX_HALO_PID)
                if mpid in mat_to_shader:
                    add(mat_to_shader[mpid])
        for ch_gpid in children_by_go.get(gpid, []):
            stack.append(ch_gpid)
    return deps


def build_character_fx():
    print(">>> Building premium golden hit sparks in character_fx.assetbundle...")
    with zipfile.ZipFile(APK_PATH, "r") as zf:
        raw_data = zf.read("assets/assetpack/characters/character_fx.assetbundle")

    env = UnityPy.load(raw_data)
    sf = list(env.file.files.values())[0]

    # 1. Inject self-contained 256x256 soft-halo Texture2D with full mipmap chain
    tex_template = next(o for o in env.objects if o.type.name == "Texture2D")
    tex_tree = copy.deepcopy(tex_template.read_typetree())
    rgba_bytes, mip_count = generate_soft_halo_rgba_mipchain(256)
    tex_tree["m_Name"] = "fx_t_premium_warm_halo"
    tex_tree["m_Width"] = 256
    tex_tree["m_Height"] = 256
    tex_tree["m_CompleteImageSize"] = len(rgba_bytes)
    tex_tree["m_MipsStripped"] = 0
    tex_tree["m_TextureFormat"] = 4  # RGBA32
    tex_tree["m_MipCount"] = mip_count
    tex_tree["m_IsReadable"] = False
    tex_tree["m_ColorSpace"] = 1  # sRGB
    tex_tree["m_TextureSettings"] = {"m_FilterMode": 1, "m_Aniso": 1, "m_MipBias": 0.0, "m_WrapU": 1, "m_WrapV": 1, "m_WrapW": 1}
    tex_tree["m_StreamData"] = {"offset": 0, "size": 0, "path": ""}
    tex_tree["image data"] = rgba_bytes

    tex_r = copy.copy(tex_template)
    tex_r.path_id = TEX_HALO_PID
    tex_r.save_typetree(tex_tree)
    sf.objects[TEX_HALO_PID] = tex_r
    print(f"  [+] Injected Texture2D: fx_t_premium_warm_halo (256x256 RGBA32, {mip_count} mips, {len(rgba_bytes)} bytes)")

    # 2. Inject 3 HDR Emissive Materials
    mat_template = next(
        o for o in env.objects
        if o.type.name == "Material" and "sparks" in o.read_typetree().get("m_Name", "").lower()
    )
    mat_specs = [
        (MAT_ORDINARY_PID, "fx_m_premium_spark_ordinary", (1.0, 0.80, 0.28, 0.90), 14.0, 0.6),
        (MAT_HEAVY_PID, "fx_m_premium_spark_heavy", (1.0, 0.88, 0.38, 1.0), 28.0, 0.85),
        (MAT_FLASH_PID, "fx_m_premium_spark_flash", (1.0, 0.78, 0.25, 0.92), 48.0, 1.6),
    ]
    mat_to_shader = {}
    for mpid, mname, col, ob, ramp in mat_specs:
        mt = copy.deepcopy(mat_template.read_typetree())
        set_material_props(mt, mname, TEX_HALO_PID, col, ob, ramp)
        mr = copy.copy(mat_template)
        mr.path_id = mpid
        mr.save_typetree(mt)
        sf.objects[mpid] = mr
        mat_to_shader[mpid] = mt["m_Shader"]["m_PathID"]
        print(f"  [+] Injected Material: {mname} (overbright={ob}, shader={mat_to_shader[mpid]})")

    # 3. Map objects & build clean in-memory hierarchy graph
    go_map = {}
    go_names = {}
    comps_by_go = {}
    tr_by_go = {}
    tr_to_go = {}
    raw_children_tr = {}
    ps_by_go = {}
    psr_by_go = {}
    mats_by_go = {}
    for o in list(sf.objects.values()):
        t = o.type.name
        if t == "GameObject":
            gtr = o.read_typetree()
            go_map[o.path_id] = o
            go_names[o.path_id] = gtr.get("m_Name", "")
            comps_by_go[o.path_id] = [c["component"]["m_PathID"] for c in gtr.get("m_Component", [])]
        elif t == "Transform":
            tr = o.read_typetree()
            gpid = tr["m_GameObject"]["m_PathID"]
            tr_by_go[gpid] = o
            tr_to_go[o.path_id] = gpid
            raw_children_tr[gpid] = [ch["m_PathID"] for ch in tr.get("m_Children", [])]
        elif t == "ParticleSystem":
            tr = o.read_typetree()
            ps_by_go[tr["m_GameObject"]["m_PathID"]] = o
        elif t == "ParticleSystemRenderer":
            tr = o.read_typetree()
            gpid = tr["m_GameObject"]["m_PathID"]
            psr_by_go[gpid] = o
            mats_by_go[gpid] = [m.get("m_PathID", 0) for m in tr.get("m_Materials", [])]

    children_by_go = {
        gpid: [tr_to_go[ch_tr] for ch_tr in ch_trs if ch_tr in tr_to_go]
        for gpid, ch_trs in raw_children_tr.items()
    }

    # Upgrade existing spark ParticleSystems & Renderers
    target_spark_names = {
        "fx_p_spark_particles_wide", "centre_sparks", "sparks_shower",
        "sparks_shower_rear", "forward_sparks", "fx_p_hit_small", "fx_p_hit_sparks_small",
        "fx_p_dodgeSparks_no_local", "sparks", "Sparks",
    }
    upgraded_ps = 0
    upgraded_psr = 0
    for gpid, go_r in go_map.items():
        gname = go_names[gpid]
        if gname in target_spark_names or "spark" in gname.lower():
            if gpid in ps_by_go:
                ps_r = ps_by_go[gpid]
                ps_tree = ps_r.read_typetree()
                ps_tree["playOnAwake"] = True
                ps_tree["looping"] = False
                init = ps_tree.get("InitialModule", {})
                init["maxNumParticles"] = max(init.get("maxNumParticles", 40), 600)
                if isinstance(init.get("startSpeed"), dict):
                    init["startSpeed"]["scalar"] = 32.0
                    if "minScalar" in init["startSpeed"]:
                        init["startSpeed"]["minScalar"] = 10.0
                if isinstance(init.get("startSize"), dict):
                    init["startSize"]["scalar"] = max(float(init["startSize"].get("scalar", 0.08)), 0.11)
                    if "minScalar" in init["startSize"]:
                        init["startSize"]["minScalar"] = max(float(init["startSize"].get("minScalar", 0.04)), 0.05)
                if isinstance(init.get("startLifetime"), dict):
                    init["startLifetime"]["scalar"] = 0.65
                    if "minScalar" in init["startLifetime"]:
                        init["startLifetime"]["minScalar"] = 0.28
                if isinstance(init.get("gravityModifier"), dict):
                    init["gravityModifier"]["scalar"] = 11.0
                    if "minScalar" in init["gravityModifier"]:
                        init["gravityModifier"]["minScalar"] = 11.0
                em = ps_tree.get("EmissionModule", {})
                for b in em.get("m_Bursts", []):
                    cc = b.get("countCurve", {})
                    if "scalar" in cc:
                        cc["scalar"] = max(float(cc["scalar"]), 75.0)
                    if "minScalar" in cc:
                        cc["minScalar"] = max(float(cc["minScalar"]), 50.0)
                apply_golden_lifetime_curves(ps_tree, is_flash=False)
                ps_r.save_typetree(ps_tree)
                upgraded_ps += 1

            if gpid in psr_by_go:
                psr_r = psr_by_go[gpid]
                psr_tree = psr_r.read_typetree()
                psr_tree["m_RenderMode"] = 1
                psr_tree["m_LengthScale"] = -0.85
                psr_tree["m_VelocityScale"] = -0.025
                assigned_mat = MAT_HEAVY_PID if ("wide" in gname.lower() or "centre" in gname.lower()) else MAT_ORDINARY_PID
                psr_tree["m_Materials"] = [{"m_FileID": 0, "m_PathID": assigned_mat}]
                mats_by_go[gpid] = [assigned_mat]
                psr_r.save_typetree(psr_tree)
                upgraded_psr += 1

    print(f"  [+] Upgraded {upgraded_ps} existing spark ParticleSystems and {upgraded_psr} Renderers")

    # 4. Attach multi-layer child ParticleSystems to root hit prefabs
    root_hit_prefabs = {
        "fx_p_hit_small": False,
        "fx_p_hit_sparks_small": False,
        "fx_p_dodgeSparks_no_local": False,
        "fx_p_hit_medium": True,
        "fx_p_hit_medium_no_local": True,
        "fx_p_hit_large_no_local": True,
        "fx_p_hit_large_lite": True,
        "fx_p_hit_special": True,
        "fx_p_hit_punch_sparks_special": True,
    }
    tpl_go = go_map[next(gpid for gpid, gname in go_names.items() if gname == "forward_sparks")]
    tpl_tr = tr_by_go[tpl_go.path_id]
    tpl_ps = ps_by_go[tpl_go.path_id]
    tpl_psr = psr_by_go[tpl_go.path_id]

    pid_counter = [1900000000000001000]
    def next_pid() -> int:
        pid_counter[0] += 1
        return pid_counter[0]

    attached_roots = 0
    for gpid in list(go_map.keys()):
        gname = go_names[gpid]
        if gname in root_hit_prefabs and gpid in tr_by_go:
            is_heavy = root_hit_prefabs[gname]
            parent_tr_r = tr_by_go[gpid]
            parent_tr_tree = parent_tr_r.read_typetree()

            for cname, is_flash, mpid in [
                ("premium_spark_spray", False, MAT_HEAVY_PID if is_heavy else MAT_ORDINARY_PID),
                ("premium_spark_flash", True, MAT_FLASH_PID),
            ]:
                new_pids = clone_child_particle_layer(
                    sf, tpl_go, tpl_tr, tpl_ps, tpl_psr,
                    parent_tr_r.path_id, parent_tr_tree,
                    cname, next_pid, mpid,
                    is_flash=is_flash, is_heavy=is_heavy,
                )
                c_go, c_tr, c_ps, c_psr = new_pids
                go_map[c_go] = sf.objects[c_go]
                go_names[c_go] = cname
                comps_by_go[c_go] = [c_tr, c_ps, c_psr]
                children_by_go.setdefault(gpid, []).append(c_go)
                mats_by_go[c_go] = [mpid]

            parent_tr_r.save_typetree(parent_tr_tree)
            attached_roots += 1

    print(f"  [+] Attached 2-layer child emitters (spray + flash) to {attached_roots} root hit prefabs")

    # 5. Rebuild AssetBundle m_PreloadTable slices & register custom assets in m_Container
    for o in sf.objects.values():
        if o.type.name == "AssetBundle":
            ab = o.read_typetree()
            old_pt = ab.get("m_PreloadTable", [])
            old_ct = ab.get("m_Container", [])
            new_pt = []
            new_ct = []

            for c_path, c_info in old_ct:
                idx = c_info["preloadIndex"]
                sz = c_info["preloadSize"]
                asset_pid = c_info["asset"]["m_PathID"]
                slice_entries = list(old_pt[idx : idx + sz])
                existing_pids = {e["m_PathID"] for e in slice_entries if e.get("m_FileID", 0) == 0}

                if asset_pid in go_map:
                    extra_pids = collect_go_subtree_deps(asset_pid, comps_by_go, children_by_go, mats_by_go, mat_to_shader)
                    for epid in extra_pids:
                        if epid not in existing_pids:
                            slice_entries.append({"m_FileID": 0, "m_PathID": epid})
                            existing_pids.add(epid)

                new_idx = len(new_pt)
                new_pt.extend(slice_entries)
                new_ct.append((c_path, {
                    "preloadIndex": new_idx,
                    "preloadSize": len(slice_entries),
                    "asset": c_info["asset"],
                }))

            # Append Texture & Materials to m_Container with their own preload slices
            tex_idx = len(new_pt)
            new_pt.append({"m_FileID": 0, "m_PathID": TEX_HALO_PID})
            new_ct.append(("assets/bundles/characters_fx/textures/fx_t_premium_warm_halo.png", {
                "preloadIndex": tex_idx, "preloadSize": 1,
                "asset": {"m_FileID": 0, "m_PathID": TEX_HALO_PID},
            }))

            for mpid, mname, *_ in mat_specs:
                m_idx = len(new_pt)
                new_pt.append({"m_FileID": 0, "m_PathID": mpid})
                new_pt.append({"m_FileID": 0, "m_PathID": TEX_HALO_PID})
                new_pt.append({"m_FileID": 0, "m_PathID": mat_to_shader[mpid]})
                new_ct.append((f"assets/bundles/characters_fx/materials/{mname}.mat", {
                    "preloadIndex": m_idx, "preloadSize": 3,
                    "asset": {"m_FileID": 0, "m_PathID": mpid},
                }))

            ab["m_PreloadTable"] = new_pt
            ab["m_Container"] = new_ct
            o.save_typetree(ab)
            print(f"  [+] Rebuilt AssetBundle m_PreloadTable ({len(old_pt)} -> {len(new_pt)} entries) & m_Container ({len(new_ct)} assets)")

    saved_bytes = env.file.save(packer="lz4")
    TARGET_FX_BUNDLE.write_bytes(saved_bytes)
    print(f"  [+] Saved {TARGET_FX_BUNDLE} ({len(saved_bytes) / 1024 / 1024:.2f} MB, LZ4)")

    # Verification
    v_env = UnityPy.load(saved_bytes)
    v_objs = {o.path_id: o for o in v_env.objects}
    assert TEX_HALO_PID in v_objs, "Texture2D missing after reload!"
    for mpid, *_ in mat_specs:
        assert mpid in v_objs, f"Material {mpid} missing after reload!"
        m_tr = v_objs[mpid].read_typetree()
        fdict = dict(m_tr["m_SavedProperties"]["m_Floats"])
        assert fdict.get("EB_PARTICLE_ALPHA_FROM_EMISSIVE") == 1.0, f"Float override failed on {mpid}!"
        assert fdict.get("_HueShift") == 0.0, f"HueShift override failed on {mpid}!"
    ab_tr = next(o.read_typetree() for o in v_env.objects if o.type.name == "AssetBundle")
    hit_small_entry = next(info for p, info in ab_tr["m_Container"] if "fx_p_hit_small.prefab" in p)
    hit_small_slice = {e["m_PathID"] for e in ab_tr["m_PreloadTable"][hit_small_entry["preloadIndex"] : hit_small_entry["preloadIndex"] + hit_small_entry["preloadSize"]]}
    assert TEX_HALO_PID in hit_small_slice and MAT_ORDINARY_PID in hit_small_slice, "PreloadTable missing custom tex/mat on fx_p_hit_small!"
    print(f"  [+] Reload verification passed: {len(v_objs)} objects intact, fx_p_hit_small preloadSize={hit_small_entry['preloadSize']}")


def patch_procedural_sparks_in_place():
    if not TARGET_PROCEDURAL_BUNDLE.exists():
        print("\n>>> Skipping character_fx_procedural (not present in assets_redeco)")
        return
    print("\n>>> Updating spark materials in character_fx_procedural.assetbundle (in-place)...")
    env = UnityPy.load(TARGET_PROCEDURAL_BUNDLE.read_bytes())
    target_names = ("flat_sparks", "hit_sparks", "cyclonus_flat", "grimlock_flat_sparks")
    patched = 0
    for o in env.objects:
        if o.type.name == "Material":
            tr = o.read_typetree()
            mname = tr.get("m_Name", "")
            if any(k in mname for k in target_names):
                sp = tr.get("m_SavedProperties", {})
                sp["m_Colors"] = [
                    (k, {"r": 1.0, "g": 0.80, "b": 0.28, "a": 1.0} if k in ("_emissive_intensity_col", "_TintColor", "_Color") else v)
                    for k, v in sp.get("m_Colors", [])
                ]
                sp["m_Floats"] = [
                    (k, max(float(v), 14.0) if k == "_emissive_overbright_range" else v)
                    for k, v in sp.get("m_Floats", [])
                ]
                o.save_typetree(tr)
                patched += 1
    saved = env.file.save(packer="lz4")
    TARGET_PROCEDURAL_BUNDLE.write_bytes(saved)
    print(f"  [+] Patched {patched} spark materials in {TARGET_PROCEDURAL_BUNDLE.name} ({len(saved)/1024/1024:.2f} MB, LZ4)")


if __name__ == "__main__":
    build_character_fx()
    patch_procedural_sparks_in_place()
    print("\n🎉 Done! Run 'python build_apk.py' when ready to package into an APK.")

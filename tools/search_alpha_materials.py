import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
import UnityPy

BLEND_MODE_NAMES = {
    0: "Zero",
    1: "One",
    2: "DstColor",
    3: "SrcColor",
    4: "OneMinusDstColor",
    5: "SrcAlpha",
    6: "OneMinusSrcColor",
    7: "DstAlpha",
    8: "OneMinusDstAlpha",
    9: "SrcAlphaSaturate",
    10: "OneMinusSrcAlpha",
}

SHADER_KEYWORDS_MATCH = (
    "transparent", "alpha", "glass", "visor", "cockpit", "shield", "vfx", "particle"
)

MESH_GLASS_KEYWORDS = (
    "glass", "visor", "cockpit", "windshield", "canopy", "window", "lens",
    "optic", "shield", "barrier", "forcefield", "holo", "crystal", "gem",
    "ice", "water", "screen", "display", "dome", "translucent", "cyan", "blue",
    "refractor", "indicator", "gate", "decal", "lambert4"
)

NOISE_PARTICLE_KEYWORDS = (
    "smoke", "dust", "puff", "explosion", "muzzle", "fire", "spark", "trail",
    "rocket", "flame", "debris", "blastmark", "cloud", "steam", "dirt", "blood",
    "mud", "impact", "slash", "swipe", "burn", "ash", "chunk", "splatter",
    "acid", "lava", "exhaust", "missile", "grenade", "shotgun", "bullet",
    "hit_master", "hit_cyclonus", "hit_rocket"
)


def parse_queue_tag(tags_list):
    """Parse Unity Shader QUEUE tag like 'Transparent', 'Transparent+100', 'Geometry-10'."""
    for k, v in tags_list:
        if str(k).upper() == "QUEUE":
            val = str(v).strip()
            base_map = {
                "Background": 1000,
                "Geometry": 2000,
                "AlphaTest": 2450,
                "Transparent": 3000,
                "Overlay": 4000,
            }
            m = re.match(r"^([A-Za-z]+)\s*([+-]\s*\d+)?$", val)
            if m:
                base = base_map.get(m.group(1), -1)
                if base >= 0:
                    offset = int(m.group(2).replace(" ", "")) if m.group(2) else 0
                    return base + offset, val
            return -1, val
    return -1, ""


def extract_shader_meta(shader_obj):
    """Extract name, default queue, render type, cull, zwrite, and declared properties from a Shader object."""
    tt = shader_obj.read_typetree()
    pf = tt.get("m_ParsedForm", {})
    name = pf.get("m_Name") or tt.get("m_Name") or ""
    subshaders = pf.get("m_SubShaders", [])
    tags = []
    cull = None
    zwrite = None
    render_type = ""
    if subshaders:
        tags = subshaders[0].get("m_Tags", {}).get("tags", [])
        for k, v in tags:
            if str(k).lower() == "rendertype":
                render_type = str(v)
        passes = subshaders[0].get("m_Passes", [])
        if passes:
            st = passes[0].get("m_State", {})
            cull_d = st.get("culling", {})
            zw_d = st.get("zWrite", {})
            cull = cull_d.get("val") if isinstance(cull_d, dict) else None
            zwrite = zw_d.get("val") if isinstance(zw_d, dict) else None
    default_rq, queue_tag = parse_queue_tag(tags)
    prop_names = {
        pr.get("m_Name", "")
        for pr in pf.get("m_PropInfo", {}).get("m_Props", [])
        if pr.get("m_Name")
    }
    blob_size = len(tt.get("compressedBlob", b"") or b"")
    return {
        "name": name,
        "default_rq": default_rq,
        "queue_tag": queue_tag,
        "render_type": render_type,
        "cull": cull,
        "zwrite": zwrite,
        "prop_names": prop_names,
        "blob_size": blob_size,
    }


def fmt_blend(val):
    if val is None:
        return "N/A"
    iv = int(round(val))
    return f"{iv}({BLEND_MODE_NAMES.get(iv, '?')})"


def fmt_color(c):
    if not c:
        return None
    return (round(c.get("r", 0.0), 3), round(c.get("g", 0.0), 3), round(c.get("b", 0.0), 3), round(c.get("a", 0.0), 3))


def classify_blend(shader_name, keywords, floats, shader_props, effective_rq):
    """Distinguish Alpha Blended vs Additive vs Opaque/Cutout/Other."""
    sname_l = (shader_name or "").lower()
    kw_set = set((keywords or "").split())

    has_factor_props = ("_SrcFactor" in floats or "_SrcFactor" in shader_props) and (
        "_DstFactor" in floats or "_DstFactor" in shader_props
    )
    has_std_blend = ("_SrcBlend" in floats and "_DstBlend" in floats)

    src_f = floats.get("_SrcFactor")
    dst_f = floats.get("_DstFactor")
    src_b = floats.get("_SrcBlend")
    dst_b = floats.get("_DstBlend")
    eb_add = floats.get("EB_ADDITIVE", 0.0)
    mode = floats.get("_Mode")

    if has_factor_props and src_f is not None and dst_f is not None:
        active_src, active_dst, active_pair_src = int(round(src_f)), int(round(dst_f)), "_SrcFactor/_DstFactor"
    elif has_std_blend and src_b is not None and dst_b is not None:
        active_src, active_dst, active_pair_src = int(round(src_b)), int(round(dst_b)), "_SrcBlend/_DstBlend"
    else:
        active_src, active_dst, active_pair_src = None, None, "ShaderHardcoded"

    if eb_add >= 0.5 or "EB_ADDITIVE_ON" in kw_set:
        return "Additive", active_src, active_dst, active_pair_src, "EB_ADDITIVE"

    if sname_l.startswith("eb/light/"):
        return "Light/Additive", active_src, active_dst, active_pair_src, "LightShader"

    if active_src is not None and active_dst is not None:
        if active_dst == 1 and active_src in (1, 5, 4, 3):
            return "Additive", active_src, active_dst, active_pair_src, f"{BLEND_MODE_NAMES.get(active_src)}+One"
        if active_dst == 10 and active_src in (5, 1):
            label = "AlphaBlended(Premul)" if active_src == 1 else "AlphaBlended"
            return label, active_src, active_dst, active_pair_src, f"{BLEND_MODE_NAMES.get(active_src)}+OneMinusSrcAlpha"
        if active_dst == 0 and active_src == 1:
            if any(k in sname_l for k in (
                "transparent/blend", "alpha blended", "unlit/transparent", "lowres/pbr/blend",
                "lowres/uber/blend", "ui/blend", "pbrtransparent"
            )):
                pass
            else:
                return "Opaque/Cutout", active_src, active_dst, active_pair_src, "One+Zero"

    if any(k in sname_l for k in ("additive", "/add", "hudspecialglow")):
        return "Additive", active_src, active_dst, active_pair_src, "ShaderNameAdd"
    if any(k in sname_l for k in (
        "alpha blended", "transparent/blend", "unlit/transparent", "pbr/blend",
        "uber/blend", "ui/blend", "pbrtransparent", "blendcolored", "blendhologram"
    )):
        return "AlphaBlended", active_src, active_dst, active_pair_src, "ShaderNameBlend"
    if mode is not None and int(round(mode)) in (2, 3) and effective_rq >= 3000:
        return "AlphaBlended", active_src, active_dst, active_pair_src, f"Mode={int(round(mode))}"

    if effective_rq >= 3000:
        return "Transparent(UnknownBlend)", active_src, active_dst, active_pair_src, "Queue>=3000"
    return "Other", active_src, active_dst, active_pair_src, "NonTransparent"


def score_candidate(rec):
    """Score Alpha Blended materials for suitability as a 3D colored-glass visor material."""
    score = 0.0
    blend_cls = rec["blend_class"]
    sname_l = rec["shader_name"].lower()
    mname_l = rec["mat_name"].lower()
    bpath_l = rec["bundle_rel"].lower()

    if blend_cls.startswith("AlphaBlended"):
        score += 100.0
    else:
        score -= 100.0

    # Proven 3D MeshRenderer / SkinnedMeshRenderer usage in game
    if rec["mesh_users"]:
        score += 45.0

    # Shader suitability for 3D character mesh (Standard > PBRTransparent non-static > EB/Particle/PBR/Base > UI Blend)
    if sname_l == "standard":
        score += 65.0
    elif "pbrtransparent" in sname_l:
        score += 40.0 if "__static" not in sname_l else 22.0
    elif sname_l == "eb/particle/pbr/base":
        score += 20.0
    elif "eb/ui/ember/transparent/blend" in sname_l:
        score += 18.0
    elif "ebg/ui/blendhologram" in sname_l:
        score += 15.0
    elif "lowres/pbr/blend" in sname_l or "uber/base" in sname_l or "particle" in sname_l:
        score += 8.0

    # Keyword bonuses & particle-noise penalties
    if any(k in mname_l for k in MESH_GLASS_KEYWORDS):
        score += 25.0
    if any(k in mname_l for k in NOISE_PARTICLE_KEYWORDS):
        score -= 40.0
    if any(k in mname_l for k in ("font", "atlas", "button", "frame", "panel", "text", "bosscard_selected", "bosscard_modicon", "chest_stars")):
        score -= 20.0

    # Cyan/Blue tint bonus
    for cname in ("_emissive_intensity_col", "_Color", "_base_col", "_TintColor", "_HorizontalWarpColor"):
        c = rec["colors"].get(cname)
        if c and c[2] >= 0.5 and c[1] >= 0.4 and c[2] > c[0]:
            score += 10.0
            break

    # Dynamic vs static lightmap penalty
    if "__static" in sname_l or "lightmap_on" in sname_l:
        score -= 10.0
    if "EB_DECAY_ON" in rec["keywords"]:
        score -= 8.0

    # Bundle accessibility bonus
    if "character_fx_procedural" in bpath_l or "bin/data" in bpath_l or "common" in bpath_l:
        score += 5.0

    return score


def main():
    parser = argparse.ArgumentParser(description="Scan extracted_apk for Alpha Blended materials and shaders.")
    parser.add_argument("--root", default=r"d:\Agent\tftf\extracted_apk", help="Path to extracted_apk directory")
    parser.add_argument("--top", type=int, default=15, help="Number of top candidates to display")
    parser.add_argument("--json-out", default="", help="Optional path to dump full JSON report")
    args = parser.parse_args()

    root = Path(args.root)
    if not root.exists():
        print(f"[ERROR] Root directory not found: {root}")
        sys.exit(1)

    sources = []
    bin_data = root / "assets" / "bin" / "Data"
    if bin_data.is_dir():
        sources.append(("assets/bin/Data", bin_data))
    for bp in sorted(root.rglob("*.assetbundle")):
        rel = bp.relative_to(root).as_posix()
        sources.append((rel, bp))

    print(f"[INFO] Scanning {len(sources)} Unity asset sources under: {root}")

    global_shaders_by_name = {}
    global_shaders_by_cab_pid = {}
    global_textures_by_cab_pid = {}
    envs_cache = []

    for rel, path in sources:
        try:
            env = UnityPy.load(str(path))
        except Exception as e:
            print(f"[WARN] Failed to load {rel}: {e}")
            continue

        local_shaders = {}
        local_textures = {}
        mesh_mat_users = defaultdict(list)
        go_names = {}

        for o in env.objects:
            sf_key = (getattr(o.assets_file, "name", "") or "").lower()
            if o.type.name == "GameObject":
                try:
                    go_names[(sf_key, o.path_id)] = o.read_typetree().get("m_Name", "")
                except Exception:
                    pass

        for o in env.objects:
            sf_key = (getattr(o.assets_file, "name", "") or "").lower()
            if o.type.name == "Shader":
                try:
                    meta = extract_shader_meta(o)
                    local_shaders[(sf_key, o.path_id)] = meta
                    global_shaders_by_cab_pid[(sf_key, o.path_id)] = meta
                    if meta["name"] and meta["name"] not in global_shaders_by_name:
                        global_shaders_by_name[meta["name"]] = meta
                except Exception:
                    pass
            elif o.type.name == "Texture2D":
                try:
                    name = o.peek_name() if hasattr(o, "peek_name") else o.read_typetree().get("m_Name", "")
                    local_textures[(sf_key, o.path_id)] = name
                    global_textures_by_cab_pid[(sf_key, o.path_id)] = name
                except Exception:
                    pass
            elif o.type.name in ("MeshRenderer", "SkinnedMeshRenderer"):
                try:
                    tt = o.read_typetree()
                    go_pid = tt.get("m_GameObject", {}).get("m_PathID", 0)
                    gname = go_names.get((sf_key, go_pid), f"GO#{go_pid}")
                    for m in tt.get("m_Materials", []):
                        if m.get("m_FileID", 0) == 0 and m.get("m_PathID", 0) != 0:
                            mesh_mat_users[(sf_key, m["m_PathID"])].append(f"{o.type.name}:{gname}")
                except Exception:
                    pass

        envs_cache.append((rel, env, local_shaders, local_textures, mesh_mat_users))

    print(f"[INFO] Indexed {len(global_shaders_by_name)} unique Shaders, {len(global_textures_by_cab_pid)} Texture2D entries.")

    def resolve_pptr(assets_file, pptr, local_map, global_map):
        fid = pptr.get("m_FileID", 0)
        pid = pptr.get("m_PathID", 0)
        if pid == 0:
            return None, ""
        if fid == 0:
            sf_key = (getattr(assets_file, "name", "") or "").lower()
            return local_map.get((sf_key, pid)) or global_map.get((sf_key, pid)), sf_key
        exts = getattr(assets_file, "externals", [])
        if 0 < fid <= len(exts):
            ext_path = exts[fid - 1].path.replace("\\", "/")
            ext_base = ext_path.split("/")[-1].lower()
            val = global_map.get((ext_base, pid))
            if val is not None:
                return val, ext_base
            return None, ext_path
        return None, f"ext#{fid}"

    all_candidates = []
    shader_stats = defaultdict(int)
    blend_stats = defaultdict(int)
    total_mats = 0

    for rel, env, local_shaders, local_textures, mesh_mat_users in envs_cache:
        for o in env.objects:
            if o.type.name != "Material":
                continue
            total_mats += 1
            try:
                tt = o.read_typetree()
            except Exception:
                continue

            sf_key = (getattr(o.assets_file, "name", "") or "").lower()
            mat_name = tt.get("m_Name", "")
            custom_rq = tt.get("m_CustomRenderQueue", -1)
            keywords = tt.get("m_ShaderKeywords", "")
            sh_pptr = tt.get("m_Shader", {})

            sh_meta, sh_src = resolve_pptr(o.assets_file, sh_pptr, local_shaders, global_shaders_by_cab_pid)
            if sh_meta is None:
                sh_name = f"<External:{sh_src or 'None'} pid={sh_pptr.get('m_PathID', 0)}>"
                default_rq = -1
                queue_tag = ""
                shader_props = set()
                cull = None
                zwrite_shader = None
                sh_blob_size = 0
            else:
                sh_name = sh_meta["name"]
                default_rq = sh_meta["default_rq"]
                queue_tag = sh_meta["queue_tag"]
                shader_props = sh_meta["prop_names"]
                cull = sh_meta["cull"]
                zwrite_shader = sh_meta["zwrite"]
                sh_blob_size = sh_meta["blob_size"]

            effective_rq = custom_rq if custom_rq >= 0 else default_rq

            sname_l = sh_name.lower()
            mname_l = mat_name.lower()
            kw_match_shader = any(k in sname_l for k in SHADER_KEYWORDS_MATCH)
            kw_match_mat = any(k in mname_l for k in MESH_GLASS_KEYWORDS)
            rq_match = (custom_rq >= 3000) or (effective_rq >= 3000)

            if not (rq_match or kw_match_shader or kw_match_mat):
                continue

            sp = tt.get("m_SavedProperties", {})
            floats = {k: v for k, v in sp.get("m_Floats", [])}
            colors = {k: fmt_color(v) for k, v in sp.get("m_Colors", [])}
            tex_refs = {}
            for k, v in sp.get("m_TexEnvs", []):
                tpptr = v.get("m_Texture", {})
                if tpptr.get("m_PathID", 0) != 0:
                    tname, tsrc = resolve_pptr(o.assets_file, tpptr, local_textures, global_textures_by_cab_pid)
                    tex_refs[k] = {
                        "name": tname or f"<ext:{tsrc} pid={tpptr.get('m_PathID')}>",
                        "m_FileID": tpptr.get("m_FileID", 0),
                        "m_PathID": tpptr.get("m_PathID", 0),
                    }

            blend_cls, active_src, active_dst, pair_src, reason = classify_blend(
                sh_name, keywords, floats, shader_props, effective_rq
            )

            shader_stats[sh_name] += 1
            blend_stats[blend_cls] += 1

            users = sorted(set(mesh_mat_users.get((sf_key, o.path_id), [])))

            rec = {
                "mat_name": mat_name,
                "bundle_rel": rel,
                "sf_name": getattr(o.assets_file, "name", ""),
                "path_id": o.path_id,
                "shader_name": sh_name,
                "shader_pptr": sh_pptr,
                "shader_blob_size": sh_blob_size,
                "custom_rq": custom_rq,
                "default_rq": default_rq,
                "effective_rq": effective_rq,
                "queue_tag": queue_tag,
                "blend_class": blend_cls,
                "blend_reason": reason,
                "blend_pair_source": pair_src,
                "active_src": active_src,
                "active_dst": active_dst,
                "src_blend": floats.get("_SrcBlend"),
                "dst_blend": floats.get("_DstBlend"),
                "src_factor": floats.get("_SrcFactor"),
                "dst_factor": floats.get("_DstFactor"),
                "mode": floats.get("_Mode"),
                "zwrite": floats.get("_ZWrite", zwrite_shader),
                "cull": cull,
                "eb_additive": floats.get("EB_ADDITIVE"),
                "keywords": keywords,
                "colors": colors,
                "tex_refs": tex_refs,
                "floats": floats,
                "mesh_users": users[:5],
            }
            rec["score"] = score_candidate(rec)
            all_candidates.append(rec)

    print(f"\n[SUMMARY] Total Materials scanned: {total_mats}")
    print(f"[SUMMARY] Materials matching RQ>=3000 or Shader/Mesh Keywords: {len(all_candidates)}")
    print("\n--- Blend Mode Distribution ---")
    for k, v in sorted(blend_stats.items(), key=lambda x: -x[1]):
        print(f"  {k:28s}: {v}")

    print("\n--- Top Shaders among Matched Materials ---")
    for k, v in sorted(shader_stats.items(), key=lambda x: -x[1])[:20]:
        print(f"  {v:4d}x  {k}")

    alpha_blended = [r for r in all_candidates if r["blend_class"].startswith("AlphaBlended")]
    alpha_blended.sort(key=lambda r: (-r["score"], r["mat_name"]))

    seen_key = set()
    top_unique = []
    for r in alpha_blended:
        k = (r["mat_name"], r["shader_name"])
        if k not in seen_key:
            seen_key.add(k)
            top_unique.append(r)

    print(f"\n==================================================================")
    print(f"TOP {args.top} ALPHA BLENDED CANDIDATES (Unique Material+Shader: {len(top_unique)}, Total: {len(alpha_blended)})")
    print(f"==================================================================")

    for idx, r in enumerate(top_unique[:args.top], 1):
        print(f"\n[{idx}] Material: {r['mat_name']}  (Score={r['score']:.1f})")
        print(f"    AssetBundle / File : {r['bundle_rel']} (SF={r['sf_name']})")
        print(f"    Material PathID    : {r['path_id']}")
        print(f"    Shader             : {r['shader_name']}  (PPtr={r['shader_pptr']}, Blob={r['shader_blob_size']}B)")
        print(f"    RenderQueue        : custom={r['custom_rq']}, shader_default={r['default_rq']} ({r['queue_tag']}), effective={r['effective_rq']}")
        print(f"    Blend Mode         : {r['blend_class']} [{r['blend_reason']}] via {r['blend_pair_source']}")
        print(f"      _SrcBlend/_DstBlend   : {fmt_blend(r['src_blend'])} / {fmt_blend(r['dst_blend'])}")
        print(f"      _SrcFactor/_DstFactor : {fmt_blend(r['src_factor'])} / {fmt_blend(r['dst_factor'])}")
        print(f"      _Mode / _ZWrite / Cull: {r['mode']} / {r['zwrite']} / {r['cull']}")
        if r["mesh_users"]:
            print(f"    3D Mesh Users      : {r['mesh_users']}")
        if r["keywords"]:
            print(f"    ShaderKeywords     : {r['keywords']}")
        key_colors = {k: v for k, v in r["colors"].items() if k in ("_Color", "_TintColor", "_base_col", "_emissive_intensity_col", "_EmissionColor", "_HorizontalWarpColor")}
        if key_colors:
            print(f"    Key Colors         : {key_colors}")
        if r["tex_refs"]:
            tex_str = {k: f"{v['name']} (fid={v['m_FileID']}, pid={v['m_PathID']})" for k, v in r["tex_refs"].items()}
            print(f"    Textures           : {tex_str}")

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(alpha_blended, f, ensure_ascii=False, indent=2)
        print(f"\n[INFO] Wrote {len(alpha_blended)} AlphaBlended entries to {out_p}")


if __name__ == "__main__":
    main()

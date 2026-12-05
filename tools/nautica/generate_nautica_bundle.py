import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from collections import deque
import copy
import io
from pathlib import Path
import json
from PIL import Image
import UnityPy
from UnityPy.enums import TextureFormat

print("=== [Nautica] Generating assets_redeco/nautica_gs.assetbundle (Donor: Chromia_GS_Kabam) ===")

ROOT = Path(r"E:\Agent\TFTF-blender")
DONOR_BUNDLE = ROOT / "assets_netflix" / "chromia_gs_kabam.assetbundle"
FX_PROC_CANDIDATES = (
    ROOT / "extracted_apk" / "assets" / "assetpack" / "characters_fx_procedural_odr" / "character_fx_procedural.assetbundle",
    ROOT / "assets_redeco" / "character_fx_procedural.assetbundle",
    ROOT / "assets_netflix" / "character_fx_procedural.assetbundle",
)
STANDARD_SHADER_PID = -4850512016903265157
LAMBERT4_MAT_PID = 839096929152319332
MESH_BUNDLE = ROOT / "toolchain" / "unity_build_project" / "AssetBundles" / "nautica_mesh.assetbundle"
TEX_DIR = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Nautica" / "Textures"
HEAD_RENDER = ROOT / "renders" / "nautica" / "hy_chromia_v1" / "head_34.png"
CUSTOM_IDLE_JSON = ROOT / "tools" / "nautica" / "nautica_custom_idle_clip.json"
SP1_ASSETS_BUNDLE = ROOT / "toolchain" / "unity_build_project" / "AssetBundles" / "nautica_sp1_assets.assetbundle"
OUT_BUNDLE = ROOT / "assets_redeco" / "nautica_gs.assetbundle"
CLIP_IDLE_PID = 807675994726628539
CLIP_SP1_PID = -3380510205146366042
OCLIST_PID = -1079621593631148976
MOVESET_PID = 2387745343086865483
NAUTICA_SP1_MOVE_PID = -7777777777777777711

# Dedicated PathIDs for Nautica's 2.06m Single-Jaw Engineering Wrench (bound to `secondaxe` SP1 prop)
MESH_AXE_DONOR_PID = -1665463727836385625
MESH_WRENCH_PID = -777777777777770101
MAT_WRENCH_PID = -777777777777770102
TEX_WRENCH_DIFF_PID = -777777777777770103
TEX_WRENCH_NM_PID = -777777777777770104
TEX_WRENCH_RAOE_PID = -777777777777770105

# `secondaxe` PropController + SMR + Transform PathIDs (Main + _lw)
PROPS_CTRL_PIDS = (-4636897312730599404, -4164531308969083230)
SECONDAXE_SMR_PIDS = (3029795424055058874, -4825007249418902993)
SECONDAXE_TR_PIDS = (-3973117781106930500, 730964110884729769, 3054586143241102050, 3812859045484259238)
SECONDAXE_REF_TR_PIDS = (-8540210667222388642, -7953894425389302535, -6987328539729592687, -2522940189751274571)
SECONDAXE_COG_TR_PIDS = (8459728417869501012, 1229887807637658415, 3759165334338367058, 3918939287443450243)
WRENCH_GRIP_POS = {"x": -0.285, "y": 0.130, "z": 0.080}
WRENCH_GRIP_ROT = {"x": 0.0, "y": 0.0, "z": -0.70710678, "w": 0.70710678}

NEW_CAB = "CAB-7a071ca07a071ca07a071ca07a071ca1"
BOT_ID = "nautica_gs"

# Verified Chromia donor PathIDs (Robot + Real Alpha-Premultiply Visor + Vehicle)
MESH_ROBOT_PID = 6444482403747495048
SMR_ROBOT_PIDS = (-1220243082159354264, 6501781400811148896)
MAT_ROBOT_PID = -5460504202778114800
TEX_ROBOT_DIFF_PID = 3991408860514730181
TEX_ROBOT_NM_PID = -8028065113622071724
TEX_ROBOT_RAOE_PID = -3827865094429201632

# Free donor Material (was duplicate vehicle mat) + 4x4 pure white RGBA32 Texture2D for Translucent Visor (Submesh 1)
MAT_VISOR_PID = 2797813745517067863
TEX_VISOR_WHITE_PID = 7477154155467019563

MESH_VEH_PID = -7367088041117200473
SMR_VEH_PIDS = (-1936684473501076067, -854672045244280364)
MAT_VEH_PID = 5822027465645199640
TEX_VEH_DIFF_PID = 7133747904476210902
TEX_VEH_NM_PID = 3213259163015266866
TEX_VEH_RAOE_PID = -9127602367306282163


def iter_pptrs_in_tree(node):
    if isinstance(node, dict):
        if "m_FileID" in node and "m_PathID" in node:
            yield node
        else:
            for v in node.values():
                yield from iter_pptrs_in_tree(v)
    elif isinstance(node, (list, tuple)):
        for x in node:
            yield from iter_pptrs_in_tree(x)


def collect_closure(sf, root_pids):
    visited = set()
    all_pptrs = set()
    queue = deque()
    for r in root_pids:
        all_pptrs.add((0, r))
        visited.add(r)
        queue.append(r)
    while queue:
        cur = queue.popleft()
        obj = sf.objects.get(cur)
        if obj is None:
            continue
        try:
            tree = obj.read_typetree()
        except Exception:
            continue
        for pptr in iter_pptrs_in_tree(tree):
            fid, tpid = int(pptr.get("m_FileID", 0)), int(pptr.get("m_PathID", 0))
            if tpid == 0:
                continue
            all_pptrs.add((fid, tpid))
            if fid == 0 and tpid not in visited:
                visited.add(tpid)
                queue.append(tpid)
    return visited, all_pptrs


def replace_str_in_tree(tree_obj, old_s, new_s):
    if isinstance(tree_obj, dict):
        for k, v in tree_obj.items():
            if isinstance(v, str) and (old_s in v or old_s.lower() in v.lower()):
                tree_obj[k] = v.replace(old_s, new_s).replace(old_s.lower(), new_s.lower())
            else:
                replace_str_in_tree(v, old_s, new_s)
    elif isinstance(tree_obj, list):
        for idx, item in enumerate(tree_obj):
            if isinstance(item, str) and (old_s in item or old_s.lower() in item.lower()):
                tree_obj[idx] = item.replace(old_s, new_s).replace(old_s.lower(), new_s.lower())
            else:
                replace_str_in_tree(item, old_s, new_s)


def patch_kabam_character_mat(mat_tt: dict, tex_overrides: dict):
    old_envs = mat_tt.get("m_SavedProperties", {}).get("m_TexEnvs", [])
    new_envs = []
    for item in old_envs:
        if isinstance(item, (tuple, list)) and len(item) == 2:
            prop_name, prop_data = item
            if prop_name in tex_overrides:
                override_pid = tex_overrides[prop_name]
                if override_pid is not None:
                    prop_data["m_Texture"] = {"m_FileID": 0, "m_PathID": override_pid}
                prop_data["m_Scale"] = {"x": 1.0, "y": 1.0}
                prop_data["m_Offset"] = {"x": 0.0, "y": 0.0}
            new_envs.append((prop_name, prop_data))
    mat_tt["m_SavedProperties"]["m_TexEnvs"] = new_envs

    float_overrides = {
        "_Mode": 3.0,
        "_ZWrite": 1.0,
        "_metallic_range": 0.0,            # Let KabamNM.B (0.89~0.94 armor / 0.00 face) drive metallic natively (Chromia/Blitzwing standard!)
        "_metallic_toggle": 0.0,
        "_roughness_range": 0.92,          # Driven by RAOE.R (~0.27 glossy armor / 0.78 matte face)
        "_clearcoat_reflectance_range": 0.14,  # Crisp metallic clearcoat specular highlights!
        "_emissive_range": 1.0,            # Enable glowing cyan optics behind translucent visor!
        "_emissive_none": 0.0,
        "_emissive_overbright_range": 28.0,
    }
    floats = mat_tt["m_SavedProperties"]["m_Floats"]
    existing_keys = {k for k, _ in floats}
    new_floats = [(k, float_overrides[k] if k in float_overrides else v) for k, v in floats]
    for k, v in float_overrides.items():
        if k not in existing_keys:
            new_floats.append((k, v))
    mat_tt["m_SavedProperties"]["m_Floats"] = new_floats

    color_overrides = {
        "_Color": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
        "_base_col": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
        "_emissive_intensity_col": {"r": 0.36, "g": 0.92, "b": 1.0, "a": 1.0},  # a=1.0 so eyes actually glow cyan!
    }
    colors = mat_tt["m_SavedProperties"]["m_Colors"]
    mat_tt["m_SavedProperties"]["m_Colors"] = [
        (k, dict(color_overrides[k]) if k in color_overrides else v) for k, v in colors
    ]


def build_nautica_bundle():
    assert DONOR_BUNDLE.is_file(), f"Missing donor bundle: {DONOR_BUNDLE}"
    assert MESH_BUNDLE.is_file(), f"Missing mesh bundle: {MESH_BUNDLE}"

    env_mesh = UnityPy.load(str(MESH_BUNDLE))
    nautica_meshes = {}
    for obj in env_mesh.objects:
        if obj.type.name == "Mesh":
            tt = obj.read_typetree()
            nautica_meshes[tt["m_Name"]] = tt
    assert "cha_nautica_chromia_00" in nautica_meshes, f"Missing cha_nautica_chromia_00 in {list(nautica_meshes.keys())}"

    env = UnityPy.load(str(DONOR_BUNDLE))
    obj_map = {o.path_id: o for o in env.objects}

    cab_files = [k for k in env.file.files.keys() if k.lower().startswith("cab-") and "." not in k]
    assert cab_files, "No CAB file found in Chromia donor bundle!"
    old_cab = cab_files[0]
    old_cab_low = old_cab.lower()
    new_cab_low = NEW_CAB.lower()
    print(f"[*] Remapping CAB: {old_cab} -> {NEW_CAB}")

    # 1. Rewrite AssetBundle container & m_AssetBundleName
    ab_objs = [o for o in env.objects if o.type.name == "AssetBundle"]
    assert len(ab_objs) == 1
    ab_tt = ab_objs[0].read_typetree()
    ab_tt["m_Name"] = f"data/{BOT_ID}_odr/{BOT_ID}.assetbundle"
    ab_tt["m_AssetBundleName"] = f"data/{BOT_ID}_odr/{BOT_ID}.assetbundle"
    new_container = []
    for k, v in ab_tt["m_Container"]:
        nk = k.replace("chromia_gs_kabam", BOT_ID).replace("Chromia_GS_Kabam", BOT_ID)
        new_container.append([nk, v])
        print(f"  [Container] '{k}' -> '{nk}'")
    ab_tt["m_Container"] = new_container
    ab_objs[0].save_typetree(ab_tt)

    # 2. Remap external stream paths on untouched objects
    replaced_pids = {
        MESH_ROBOT_PID, TEX_ROBOT_DIFF_PID, TEX_ROBOT_NM_PID, TEX_ROBOT_RAOE_PID,
        TEX_VISOR_WHITE_PID,
        MESH_VEH_PID, TEX_VEH_DIFF_PID, TEX_VEH_NM_PID, TEX_VEH_RAOE_PID,
    }
    remapped_streams = 0
    for o in env.objects:
        if o.path_id in replaced_pids:
            continue
        if o.type.name in ("AudioClip", "Texture2D", "Mesh"):
            tt = o.read_typetree()
            dirty = False
            sd = tt.get("m_StreamData")
            if isinstance(sd, dict) and isinstance(sd.get("path"), str) and old_cab_low in sd["path"].lower():
                sd["path"] = sd["path"].replace(old_cab, NEW_CAB).replace(old_cab_low, new_cab_low)
                dirty = True
            res = tt.get("m_Resource")
            if isinstance(res, dict) and isinstance(res.get("m_Source"), str) and old_cab_low in res["m_Source"].lower():
                res["m_Source"] = res["m_Source"].replace(old_cab, NEW_CAB).replace(old_cab_low, new_cab_low)
                dirty = True
            if dirty:
                o.save_typetree(tt)
                remapped_streams += 1
    print(f"[*] Remapped external stream paths on {remapped_streams} objects")

    # 3. Graft Robot Mesh into MESH_ROBOT_PID (preserving Chromia's 63 m_BoneNameHashes!)
    src_tt = nautica_meshes["cha_nautica_chromia_00"]
    dst_obj = obj_map[MESH_ROBOT_PID]
    dst_tt = dst_obj.read_typetree()
    keep_hashes = list(dst_tt["m_BoneNameHashes"])
    keep_root_hash = int(dst_tt["m_RootBoneNameHash"])
    assert len(src_tt["m_BindPose"]) == len(keep_hashes), (
        f"BindPose len {len(src_tt['m_BindPose'])} != Chromia hashes len {len(keep_hashes)}"
    )
    vcount = src_tt["m_VertexData"]["m_VertexCount"]
    c_y = src_tt["m_LocalAABB"]["m_Center"]["y"]
    assert vcount > 5000 and c_y > 3.0, f"Sanity guard failed: verts={vcount}, centerY={c_y}"

    dst_tt["m_Name"] = "cha_nautica_gs_00_mesh"
    for field in (
        "m_SubMeshes", "m_Shapes", "m_BindPose", "m_BonesAABB",
        "m_VariableBoneCountWeights", "m_MeshCompression", "m_IndexFormat",
        "m_IndexBuffer", "m_VertexData", "m_CompressedMesh",
        "m_LocalAABB", "m_StreamData",
    ):
        dst_tt[field] = src_tt[field]
    dst_tt["m_BoneNameHashes"] = keep_hashes
    dst_tt["m_RootBoneNameHash"] = keep_root_hash
    dst_tt["m_IsReadable"] = True
    dst_tt["m_KeepVertices"] = True
    dst_tt["m_KeepIndices"] = True
    dst_tt["m_MeshUsageFlags"] = 1
    dst_obj.save_typetree(dst_tt)
    print(f"[✓] Grafted Robot Mesh: verts={vcount}, submeshes={len(dst_tt['m_SubMeshes'])}, bones={len(keep_hashes)}, centerY={c_y:.3f}")

    # 4. Update both Robot SMRs (main + _lw): Submesh 0 = Body, Submesh 1 = Translucent Visor!
    has_visor_submesh = len(dst_tt["m_SubMeshes"]) >= 2
    robot_mats = [{"m_FileID": 0, "m_PathID": MAT_ROBOT_PID}]
    if has_visor_submesh:
        robot_mats.append({"m_FileID": 0, "m_PathID": MAT_VISOR_PID})
    for smr_pid in SMR_ROBOT_PIDS:
        smr_obj = obj_map[smr_pid]
        smr_tt = smr_obj.read_typetree()
        smr_tt["m_Materials"] = list(robot_mats)
        smr_obj.save_typetree(smr_tt)
        print(f"[✓] Updated SMR {smr_pid} -> {len(robot_mats)} material(s): {[m['m_PathID'] for m in robot_mats]}")

    # 5. Inject 2048x2048 Diffuse, KabamNM (with per-pixel Metallic in B), and RGB24 RAOE (+ Visor RGBA32)
    def set_texture(obj, img_path: Path, name: str, is_raoe: bool = False, preserve_alpha: bool = False):
        assert img_path.is_file(), f"Missing texture: {img_path}"
        t = obj.read()
        img = Image.open(img_path)
        if is_raoe:
            img = img.convert("RGB")
            target_fmt = TextureFormat.RGB24
        else:
            img = img.convert("RGBA")
            if not preserve_alpha:
                r, g, b, _ = img.split()
                img = Image.merge("RGBA", (r, g, b, Image.new("L", img.size, 255)))
            target_fmt = TextureFormat.RGBA32
        t.m_Name = name
        t.m_StreamData.offset = 0
        t.m_StreamData.size = 0
        t.m_StreamData.path = ""
        t.set_image(img, target_format=target_fmt, mipmap_count=1)
        t.save()
        print(f"  [Tex] {obj.path_id}: '{name}' {img.size[0]}x{img.size[1]} fmt={int(target_fmt)} alpha={'keep' if preserve_alpha else 'opaque'}")

    set_texture(obj_map[TEX_ROBOT_DIFF_PID], TEX_DIR / "cha_nautica_chromia_Diffuse.png", "cha_nautica_gs_main_a", is_raoe=False)
    set_texture(obj_map[TEX_ROBOT_NM_PID], TEX_DIR / "cha_nautica_chromia_KabamNM.png", "cha_nautica_gs_main_NM", is_raoe=False)
    set_texture(obj_map[TEX_ROBOT_RAOE_PID], TEX_DIR / "cha_nautica_chromia_RAOE.png", "cha_nautica_gs_main_RAOE", is_raoe=True)

    # 6. Patch Robot PBR Material
    r_mat_tt = obj_map[MAT_ROBOT_PID].read_typetree()
    patch_kabam_character_mat(r_mat_tt, {
        "_base_tex": TEX_ROBOT_DIFF_PID,
        "_normal_tex": TEX_ROBOT_NM_PID,
        "_pbr_composite_tex": TEX_ROBOT_RAOE_PID,
    })
    obj_map[MAT_ROBOT_PID].save_typetree(r_mat_tt)
    print(f"[✓] Patched Robot Kabam PBR Material {MAT_ROBOT_PID}")

    # 6.2 Real Alpha-Premultiply Translucent Glass Visor (Submesh 1) per TRANSPARENT_VISOR_AND_GLASS_MATERIAL_GUIDE.md §3!
    # Cross-bundle clone Standard (-4850512016903265157) + lambert4 (839096929152319332) from character_fx_procedural!
    if has_visor_submesh:
        fx_path = next((p for p in FX_PROC_CANDIDATES if p.is_file()), None)
        assert fx_path is not None, f"Missing character_fx_procedural.assetbundle in {FX_PROC_CANDIDATES}"
        env_fx = UnityPy.load(str(fx_path))
        sf_fx = next(f for f in env_fx.file.files.values() if hasattr(f, "objects"))
        fx_sh = sf_fx.objects[STANDARD_SHADER_PID]
        fx_lam = sf_fx.objects[LAMBERT4_MAT_PID]

        sf = next(f for f in env.file.files.values() if hasattr(f, "objects"))
        if STANDARD_SHADER_PID not in sf.objects:
            new_tid = len(sf.types)
            fx_stype = copy.copy(sf_fx.types[fx_sh.type_id])
            sf.types.append(fx_stype)
            tpl_sh = next(o for o in sf.objects.values() if o.type.name == "Shader")
            cloned_sh = copy.copy(tpl_sh)
            cloned_sh.path_id = STANDARD_SHADER_PID
            cloned_sh.type_id = new_tid
            cloned_sh.serialized_type = fx_stype
            cloned_sh.set_raw_data(fx_sh.get_raw_data())
            sf.objects[STANDARD_SHADER_PID] = cloned_sh
            print(f"[+] Cloned Standard Shader {STANDARD_SHADER_PID} ({len(fx_sh.get_raw_data())} B) from {fx_path.name}")

        # Replace TEX_VISOR_WHITE_PID with a crisp 4x4 pure white (255,255,255,255) RGBA32 Texture2D (no beam streaks!)
        tw = obj_map[TEX_VISOR_WHITE_PID].read()
        tw.m_Name = "nautica_visor_white_4x4"
        tw.m_StreamData.offset = 0
        tw.m_StreamData.size = 0
        tw.m_StreamData.path = ""
        tw.set_image(Image.new("RGBA", (4, 4), (255, 255, 255, 255)), target_format=TextureFormat.RGBA32, mipmap_count=1)
        tw.save()
        print(f"  [Tex] {TEX_VISOR_WHITE_PID}: 'nautica_visor_white_4x4' 4x4 RGBA32 (255,255,255,255)")

        # CRITICAL: Base APK is Unity 2020.3.31f1 (reads `m_ShaderKeywords` string, IGNORES 2021+ `m_ValidKeywords` list!).
        # Replace MAT_VISOR_PID's SerializedType with fx_lam's native 2020.3.31f1 Material TypeTree so `_ALPHAPREMULTIPLY_ON` actually activates!
        new_mat_tid = len(sf.types)
        fx_mat_stype = copy.copy(sf_fx.types[fx_lam.type_id])
        sf.types.append(fx_mat_stype)
        mat_obj = sf.objects[MAT_VISOR_PID]
        mat_obj.type_id = new_mat_tid
        mat_obj.serialized_type = fx_mat_stype

        lam_tt = fx_lam.read_typetree()
        vis_tt = copy.deepcopy(lam_tt)
        vis_tt["m_Name"] = "nautica_visor_glass"
        vis_tt["m_Shader"] = {"m_FileID": 0, "m_PathID": STANDARD_SHADER_PID}
        vis_tt["m_ShaderKeywords"] = "_ALPHAPREMULTIPLY_ON"
        vis_tt["m_CustomRenderQueue"] = 3000
        vis_tt["stringTagMap"] = [("RenderType", "Transparent")]

        vis_envs = []
        for prop_name, prop_data in lam_tt["m_SavedProperties"]["m_TexEnvs"]:
            pd = copy.deepcopy(prop_data)
            if prop_name == "_MainTex":
                pd["m_Texture"] = {"m_FileID": 0, "m_PathID": TEX_VISOR_WHITE_PID}
            else:
                pd["m_Texture"] = {"m_FileID": 0, "m_PathID": 0}
            pd["m_Scale"] = {"x": 1.0, "y": 1.0}
            pd["m_Offset"] = {"x": 0.0, "y": 0.0}
            vis_envs.append((prop_name, pd))
        vis_tt["m_SavedProperties"]["m_TexEnvs"] = vis_envs

        vis_float_overrides = {
            "_Mode": 3.0,
            "_SrcBlend": 1.0,
            "_DstBlend": 10.0,
            "_ZWrite": 0.0,
            "_Metallic": 0.08,
            "_Glossiness": 0.85,
            "_SpecularHighlights": 1.0,
            "_GlossyReflections": 1.0,
        }
        vis_tt["m_SavedProperties"]["m_Floats"] = [
            (k, vis_float_overrides[k] if k in vis_float_overrides else v)
            for k, v in lam_tt["m_SavedProperties"]["m_Floats"]
        ]

        vis_color_overrides = {
            "_Color": {"r": 0.14, "g": 0.82, "b": 1.0, "a": 0.30},
            "_EmissionColor": {"r": 0.0, "g": 0.0, "b": 0.0, "a": 1.0},
        }
        vis_tt["m_SavedProperties"]["m_Colors"] = [
            (k, dict(vis_color_overrides[k]) if k in vis_color_overrides else v)
            for k, v in lam_tt["m_SavedProperties"]["m_Colors"]
        ]
        mat_obj.save_typetree(vis_tt)
        print(f"[✓] Configured Real Translucent Glass Visor {MAT_VISOR_PID} (2020.3 native Material TypeTree, m_ShaderKeywords='_ALPHAPREMULTIPLY_ON', RQ=3000, Color=(0.14,0.82,1.0,0.35))")

    # 6.5 Graft Vehicle Mesh + dedicated 2048x2048 Vehicle PBR Material (if present in nautica_mesh.assetbundle)
    if "cha_nautica_chromia_01" in nautica_meshes:
        v_src_tt = nautica_meshes["cha_nautica_chromia_01"]
        v_dst_obj = obj_map[MESH_VEH_PID]
        v_dst_tt = v_dst_obj.read_typetree()
        v_keep_hashes = list(v_dst_tt["m_BoneNameHashes"])
        v_keep_root_hash = int(v_dst_tt["m_RootBoneNameHash"])
        assert len(v_src_tt["m_BindPose"]) == len(v_keep_hashes), (
            f"Vehicle BindPose len {len(v_src_tt['m_BindPose'])} != Chromia vehicle hashes len {len(v_keep_hashes)}"
        )
        v_vcount = v_src_tt["m_VertexData"]["m_VertexCount"]
        v_ext_z = v_src_tt["m_LocalAABB"]["m_Extent"]["z"]
        assert v_vcount > 3000 and v_ext_z > 2.5, f"Vehicle mesh sanity guard failed: verts={v_vcount}, extZ={v_ext_z:.3f}"

        v_dst_tt["m_Name"] = "cha_nautica_gs_01"
        for field in (
            "m_SubMeshes", "m_Shapes", "m_BindPose", "m_BonesAABB",
            "m_VariableBoneCountWeights", "m_MeshCompression", "m_IndexFormat",
            "m_IndexBuffer", "m_VertexData", "m_CompressedMesh",
            "m_LocalAABB", "m_StreamData",
        ):
            v_dst_tt[field] = v_src_tt[field]
        v_dst_tt["m_BoneNameHashes"] = v_keep_hashes
        v_dst_tt["m_RootBoneNameHash"] = v_keep_root_hash
        v_dst_tt["m_IsReadable"] = True
        v_dst_tt["m_KeepVertices"] = True
        v_dst_tt["m_KeepIndices"] = True
        v_dst_tt["m_MeshUsageFlags"] = 1
        v_dst_obj.save_typetree(v_dst_tt)
        print(f"[✓] Grafted Vehicle Mesh: verts={v_vcount}, submeshes={len(v_dst_tt['m_SubMeshes'])}, bones={len(v_keep_hashes)}")

        for smr_pid in SMR_VEH_PIDS:
            smr_obj = obj_map[smr_pid]
            smr_tt = smr_obj.read_typetree()
            smr_tt["m_Materials"] = [{"m_FileID": 0, "m_PathID": MAT_VEH_PID}]
            smr_obj.save_typetree(smr_tt)
            print(f"[✓] Updated Vehicle SMR {smr_pid} -> single unified material {MAT_VEH_PID}")

        set_texture(obj_map[TEX_VEH_DIFF_PID], TEX_DIR / "cha_nautica_veh_Diffuse.png", "cha_nautica_gs_veh_a", is_raoe=False)
        set_texture(obj_map[TEX_VEH_NM_PID], TEX_DIR / "cha_nautica_veh_KabamNM.png", "cha_nautica_gs_veh_NM", is_raoe=False)
        set_texture(obj_map[TEX_VEH_RAOE_PID], TEX_DIR / "cha_nautica_veh_RAOE.png", "cha_nautica_gs_veh_RAOE", is_raoe=True)

        v_mat_tt = obj_map[MAT_VEH_PID].read_typetree()
        patch_kabam_character_mat(v_mat_tt, {
            "_base_tex": TEX_VEH_DIFF_PID,
            "_normal_tex": TEX_VEH_NM_PID,
            "_pbr_composite_tex": TEX_VEH_RAOE_PID,
        })
        obj_map[MAT_VEH_PID].save_typetree(v_mat_tt)
        print(f"[✓] Patched Vehicle Kabam PBR Material {MAT_VEH_PID}")

    # 6.8 Inject custom 576-frame living showroom idle (TeamSelect_Female_idle) in-place per custom_idle_animation_guide.md
    if CUSTOM_IDLE_JSON.is_file() and CLIP_IDLE_PID in obj_map:
        with open(CUSTOM_IDLE_JSON, "r", encoding="utf-8") as f:
            idle_data = json.load(f)
        clip_obj = obj_map[CLIP_IDLE_PID]
        clip_tt = clip_obj.read_typetree()
        mc = clip_tt["m_MuscleClip"]
        mc["m_StartTime"] = idle_data["m_StartTime"]
        mc["m_StopTime"] = idle_data["m_StopTime"]
        mc["m_StartX"] = idle_data["m_StartX"]
        mc["m_StopX"] = idle_data["m_StopX"]
        mc["m_LeftFootStartX"] = idle_data["m_LeftFootStartX"]
        mc["m_RightFootStartX"] = idle_data["m_RightFootStartX"]
        mc["m_AverageSpeed"] = idle_data["m_AverageSpeed"]
        mc["m_ValueArrayDelta"] = idle_data["m_ValueArrayDelta"]
        clip_data = mc["m_Clip"]["data"]
        clip_data["m_StreamedClip"] = idle_data["m_StreamedClip"]
        clip_data["m_DenseClip"] = idle_data["m_DenseClip"]
        clip_data["m_ConstantClip"] = idle_data["m_ConstantClip"]
        clip_obj.save_typetree(clip_tt)
        dc = idle_data["m_DenseClip"]
        print(f"[✓] Injected Custom Showroom Idle '{clip_tt['m_Name']}' ({dc['m_FrameCount']}f, {dc['m_CurveCount']}c, {mc['m_StopTime']:.3f}s)")

    # 6.9 Inject Stitched SP1 Humanoid Clip (Nautica_GS_attackSpecial_01) + 2.06m Single-Jaw Wrench on `secondaxe`!
    has_sp1_custom = SP1_ASSETS_BUNDLE.is_file()
    if has_sp1_custom:
        env_sp1 = UnityPy.load(str(SP1_ASSETS_BUNDLE))
        sp1_clip_tt = next(o.read_typetree() for o in env_sp1.objects if o.type.name == "AnimationClip")
        sp1_wrench_tt = next(o.read_typetree() for o in env_sp1.objects if o.type.name == "Mesh")
        sf = next(f for f in env.file.files.values() if hasattr(f, "objects"))

        # 6.9a Replace CLIP_SP1_PID in-place with Humanoid typeID=95 Nautica_GS_attackSpecial_01
        sp1_dst_obj = obj_map[CLIP_SP1_PID]
        sp1_dst_tt = copy.deepcopy(sp1_clip_tt)
        sp1_dst_tt["m_Name"] = "Nautica_GS_attackSpecial_01"
        sp1_dst_obj.save_typetree(sp1_dst_tt)
        print(f"[✓] Injected Stitched Humanoid SP1 '{sp1_dst_tt['m_Name']}' into {CLIP_SP1_PID} (dur={sp1_dst_tt['m_MuscleClip']['m_StopTime']:.3f}s, curves={sp1_dst_tt['m_MuscleClip']['m_Clip']['data']['m_StreamedClip']['curveCount']})")

        # 6.9b Update OverrideControllerList & MoveSet slot[6] -> move_nautica_gs_special_01
        ocl_obj = obj_map[OCLIST_PID]
        ocl_tt = ocl_obj.read_typetree()
        for entry in ocl_tt.get("_overrideControllerList", []):
            if entry.get("StateUniqueName") == "Base.SpecialAttack01":
                entry["OverrideClipName"] = "Nautica_GS_attackSpecial_01"
        ocl_obj.save_typetree(ocl_tt)

        ms_obj = obj_map[MOVESET_PID]
        ms_tt = ms_obj.read_typetree()
        assert ms_tt["_moves"][6]["_animStateName"] == "Base.SpecialAttack01"
        ms_tt["_moves"][6]["_name"] = "move_nautica_gs_special_01"
        ms_tt["_moves"][6]["_asset"] = {"m_FileID": 7, "m_PathID": NAUTICA_SP1_MOVE_PID}
        ms_obj.save_typetree(ms_tt)
        print(f"[✓] Wired OverrideControllerList & MoveSet[6] -> move_nautica_gs_special_01 ({NAUTICA_SP1_MOVE_PID})")

        # 6.9c Clone dedicated Wrench Mesh + 3 Textures + CharacterPBR Material (never pollutes pistols/axe!)
        def clone_local_obj(tpl_pid: int, new_pid: int):
            tpl = sf.objects[tpl_pid]
            cl = copy.copy(tpl)
            cl.path_id = new_pid
            sf.objects[new_pid] = cl
            obj_map[new_pid] = cl
            return cl

        w_mesh_obj = clone_local_obj(MESH_AXE_DONOR_PID, MESH_WRENCH_PID)
        axe_tpl_tt = obj_map[MESH_AXE_DONOR_PID].read_typetree()
        w_mesh_tt = copy.deepcopy(axe_tpl_tt)
        w_mesh_tt["m_Name"] = "cha_nautica_wrench"
        for field in (
            "m_SubMeshes", "m_Shapes", "m_BindPose", "m_BonesAABB",
            "m_VariableBoneCountWeights", "m_MeshCompression", "m_IndexFormat",
            "m_IndexBuffer", "m_VertexData", "m_CompressedMesh",
            "m_LocalAABB", "m_StreamData",
        ):
            w_mesh_tt[field] = sp1_wrench_tt[field]
        # Keep Chromia's exact 1-bone COG hash (239972378)
        w_mesh_tt["m_BoneNameHashes"] = list(axe_tpl_tt["m_BoneNameHashes"])
        w_mesh_tt["m_RootBoneNameHash"] = int(axe_tpl_tt["m_RootBoneNameHash"])
        w_mesh_tt["m_IsReadable"] = True
        w_mesh_tt["m_KeepVertices"] = True
        w_mesh_tt["m_KeepIndices"] = True
        w_mesh_tt["m_MeshUsageFlags"] = 1
        w_mesh_obj.save_typetree(w_mesh_tt)

        w_diff_obj = clone_local_obj(TEX_ROBOT_DIFF_PID, TEX_WRENCH_DIFF_PID)
        w_nm_obj = clone_local_obj(TEX_ROBOT_NM_PID, TEX_WRENCH_NM_PID)
        w_raoe_obj = clone_local_obj(TEX_ROBOT_RAOE_PID, TEX_WRENCH_RAOE_PID)
        set_texture(w_diff_obj, TEX_DIR / "cha_nautica_wrench_Diffuse.png", "cha_nautica_wrench_a", is_raoe=False)
        set_texture(w_nm_obj, TEX_DIR / "cha_nautica_wrench_KabamNM.png", "cha_nautica_wrench_NM", is_raoe=False)
        set_texture(w_raoe_obj, TEX_DIR / "cha_nautica_wrench_RAOE.png", "cha_nautica_wrench_RAOE", is_raoe=True)

        w_mat_obj = clone_local_obj(MAT_ROBOT_PID, MAT_WRENCH_PID)
        w_mat_tt = copy.deepcopy(obj_map[MAT_ROBOT_PID].read_typetree())
        w_mat_tt["m_Name"] = "cha_nautica_wrench_mat"
        patch_kabam_character_mat(w_mat_tt, {
            "_base_tex": TEX_WRENCH_DIFF_PID,
            "_normal_tex": TEX_WRENCH_NM_PID,
            "_pbr_composite_tex": TEX_WRENCH_RAOE_PID,
        })
        # Pure metallic titanium-steel wrench: disable emissive glow!
        w_mat_tt["m_SavedProperties"]["m_Floats"] = [
            (k, 0.0 if k == "_emissive_range" else (1.0 if k == "_emissive_none" else v))
            for k, v in w_mat_tt["m_SavedProperties"]["m_Floats"]
        ]
        w_mat_obj.save_typetree(w_mat_tt)
        print(f"[✓] Cloned dedicated Wrench Mesh ({MESH_WRENCH_PID}, verts={w_mesh_tt['m_VertexData']['m_VertexCount']}), Material ({MAT_WRENCH_PID}), & 3 PBR Textures")

        # 6.9d Bind both active `secondaxe` SMRs (Main + _lw) to cha_nautica_wrench & align grip inside RightHand palm!
        for smr_pid in SECONDAXE_SMR_PIDS:
            s_obj = obj_map[smr_pid]
            s_tt = s_obj.read_typetree()
            s_tt["m_Mesh"] = {"m_FileID": 0, "m_PathID": MESH_WRENCH_PID}
            s_tt["m_Materials"] = [{"m_FileID": 0, "m_PathID": MAT_WRENCH_PID}]
            s_tt["m_AABB"] = copy.deepcopy(w_mesh_tt["m_LocalAABB"])
            s_tt["m_Enabled"] = False  # Hidden until SP1 PropMoveEvent enables `secondaxe`!
            s_obj.save_typetree(s_tt)

        for pc_pid in PROPS_CTRL_PIDS:
            pc_obj = obj_map[pc_pid]
            pc_tt = pc_obj.read_typetree()
            keys = pc_tt["_props"]["_serializedKeys"]
            vals = pc_tt["_props"]["_serializedValues"]
            for idx_k, kname in enumerate(keys):
                if kname == "secondaxe":
                    vals[idx_k]["PositionOffset"] = {"x": 0.0, "y": 0.0, "z": 0.0}
                    vals[idx_k]["RotationOffset"] = {"x": 0.0, "y": 0.0, "z": 0.0}
            pc_obj.save_typetree(pc_tt)

        for tr_pid in SECONDAXE_TR_PIDS:
            t_obj = obj_map[tr_pid]
            t_tt = t_obj.read_typetree()
            t_tt["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
            t_tt["m_LocalRotation"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
            t_obj.save_typetree(t_tt)

        for tr_pid in SECONDAXE_REF_TR_PIDS:
            t_obj = obj_map[tr_pid]
            t_tt = t_obj.read_typetree()
            t_tt["m_LocalPosition"] = dict(WRENCH_GRIP_POS)
            t_tt["m_LocalRotation"] = dict(WRENCH_GRIP_ROT)
            t_obj.save_typetree(t_tt)

        for tr_pid in SECONDAXE_COG_TR_PIDS:
            t_obj = obj_map[tr_pid]
            t_tt = t_obj.read_typetree()
            t_tt["m_LocalPosition"] = {"x": 0.0, "y": 0.0, "z": 0.0}
            t_tt["m_LocalRotation"] = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
            t_obj.save_typetree(t_tt)
        print(f"[✓] Mounted cha_nautica_wrench on `secondaxe` (Main+_lw) with palm-seated grip {WRENCH_GRIP_POS}")

    # 7. Flush in memory & rebuild exact AssetBundle m_PreloadTable & m_Container slices across Main & _lw Prefabs!
    print("[*] Rebuilding exact AssetBundle m_PreloadTable & CAB filenames...")
    raw_saved = env.file.save(packer="none")
    env = UnityPy.load(io.BytesIO(raw_saved))
    sf = next(f for f in env.file.files.values() if hasattr(f, "objects"))
    ab_obj = next(o for o in sf.objects.values() if o.type.name == "AssetBundle")
    ab_tree = ab_obj.read_typetree()

    orig_preload = ab_tree.get("m_PreloadTable", [])
    new_preload = []
    for cname, cinfo in ab_tree.get("m_Container", []):
        rpid = int(cinfo["asset"]["m_PathID"])
        orig_slice = {
            (int(p["m_FileID"]), int(p["m_PathID"]))
            for p in orig_preload[cinfo["preloadIndex"] : cinfo["preloadIndex"] + cinfo["preloadSize"]]
        }
        _, closure_pptrs = collect_closure(sf, [rpid])
        # Union preserves external fid!=0 MonoScript PPtrs from donor while adding all new/cloned Shader/Mat/Tex PPtrs!
        sorted_pptrs = sorted(orig_slice | closure_pptrs)
        cinfo["preloadIndex"] = len(new_preload)
        cinfo["preloadSize"] = len(sorted_pptrs)
        for fid, pid in sorted_pptrs:
            new_preload.append({"m_FileID": fid, "m_PathID": pid})
        print(f"  [Preload Slice] {cname}: orig={len(orig_slice)} -> union={len(sorted_pptrs)} (index={cinfo['preloadIndex']})")
    ab_tree["m_PreloadTable"] = new_preload
    ab_obj.save_typetree(ab_tree)

    # Rename CAB files in bundle container & save with LZ4 compression!
    new_files = {}
    for k, v in env.file.files.items():
        nk = k.replace(old_cab, NEW_CAB).replace(old_cab_low, new_cab_low)
        if hasattr(v, "name") and isinstance(v.name, str):
            v.name = v.name.replace(old_cab, NEW_CAB).replace(old_cab_low, new_cab_low)
        new_files[nk] = v
    env.file.files = new_files

    OUT_BUNDLE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_BUNDLE, "wb") as f:
        f.write(env.file.save(packer="lz4"))
    print(f"[✓] Saved LZ4 bundle: {OUT_BUNDLE} ({OUT_BUNDLE.stat().st_size / (1024*1024):.2f} MB)")

    # 7.5 Post-save integrity check on saved bundle on disk
    chk_env = UnityPy.load(str(OUT_BUNDLE))
    chk_sf = next(f for f in chk_env.file.files.values() if hasattr(f, "objects"))
    chk_ab = next(o for o in chk_sf.objects.values() if o.type.name == "AssetBundle").read_typetree()
    chk_pt = chk_ab["m_PreloadTable"]
    for cname, cinfo in chk_ab["m_Container"]:
        sl = [(p["m_FileID"], p["m_PathID"]) for p in chk_pt[cinfo["preloadIndex"] : cinfo["preloadIndex"] + cinfo["preloadSize"]]]
        if has_visor_submesh:
            for req_pid, req_name in (
                (STANDARD_SHADER_PID, "Standard Shader"),
                (MAT_VISOR_PID, "Visor Material"),
                (TEX_VISOR_WHITE_PID, "Visor 4x4 White Tex"),
            ):
                assert (0, req_pid) in sl, f"Missing {req_name} ({req_pid}) in PreloadTable slice '{cname}'!"
    if has_visor_submesh:
        vm = chk_sf.objects[MAT_VISOR_PID].read_typetree()
        assert vm["m_CustomRenderQueue"] == 3000
        assert vm.get("m_ShaderKeywords") == "_ALPHAPREMULTIPLY_ON", f"Bad 2020.3 m_ShaderKeywords: {vm.get('m_ShaderKeywords')}"
        assert vm["m_Shader"] == {"m_FileID": 0, "m_PathID": STANDARD_SHADER_PID}
        for spid in SMR_ROBOT_PIDS:
            ms = [m["m_PathID"] for m in chk_sf.objects[spid].read_typetree()["m_Materials"]]
            assert ms == [MAT_ROBOT_PID, MAT_VISOR_PID], f"SMR {spid} materials mismatch: {ms}"
        print(f"[✓] Verified m_PreloadTable slices, Standard Shader, native 2020.3 m_ShaderKeywords='_ALPHAPREMULTIPLY_ON' & dual SMRs on disk!")
    if has_sp1_custom:
        chk_sp1 = chk_sf.objects[CLIP_SP1_PID].read_typetree()
        assert chk_sp1["m_Name"] == "Nautica_GS_attackSpecial_01"
        assert chk_sp1["m_MuscleClip"]["m_StopTime"] > 2.3
        chk_ms = chk_sf.objects[MOVESET_PID].read_typetree()
        assert chk_ms["_moves"][6]["_name"] == "move_nautica_gs_special_01"
        assert chk_ms["_moves"][6]["_asset"]["m_PathID"] == NAUTICA_SP1_MOVE_PID
        for cname, cinfo in chk_ab["m_Container"]:
            sl = [(p["m_FileID"], p["m_PathID"]) for p in chk_pt[cinfo["preloadIndex"] : cinfo["preloadIndex"] + cinfo["preloadSize"]]]
            for req_pid, req_name in (
                (MESH_WRENCH_PID, "Wrench Mesh"),
                (MAT_WRENCH_PID, "Wrench Material"),
                (TEX_WRENCH_DIFF_PID, "Wrench Diffuse"),
                (TEX_WRENCH_NM_PID, "Wrench KabamNM"),
                (TEX_WRENCH_RAOE_PID, "Wrench RAOE"),
            ):
                assert (0, req_pid) in sl, f"Missing {req_name} ({req_pid}) in PreloadTable slice '{cname}'!"
        print(f"[✓] Verified SP1 Clip, MoveSet[6] -> move_nautica_gs_special_01, Wrench Mesh/Mat/Tex & PreloadTable on disk!")

    # 8. Generate crisp game portraits in assets_redeco/ ONLY if missing (never overwrite polished portraits!)
    if HEAD_RENDER.is_file():
        im = Image.open(HEAD_RENDER).convert("RGBA")
        for fname, sz, is_jpg in (
            (f"{BOT_ID}.png", (256, 256), False),
            (f"portrait_{BOT_ID}_large.png", (512, 512), False),
            (f"portrait_{BOT_ID}_small.jpg", (128, 128), True),
        ):
            out_p = ROOT / "assets_redeco" / fname
            if not out_p.exists():
                if is_jpg:
                    im.convert("RGB").resize(sz, Image.LANCZOS).save(out_p, quality=92)
                else:
                    im.resize(sz, Image.LANCZOS).save(out_p)
        print(f"[✓] Verified Nautica portraits in assets_redeco/ (existing polished portraits preserved)")


if __name__ == "__main__":
    build_nautica_bundle()

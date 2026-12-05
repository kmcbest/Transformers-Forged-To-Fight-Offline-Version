import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from collections import deque
import io
import json
import subprocess
from pathlib import Path
from PIL import Image
import UnityPy
from UnityPy.enums import TextureFormat

print("=== [Novastar] Generating assets_redeco/novastar_gs.assetbundle (Donor: Chromia_GS_Kabam) ===")

ROOT = Path(r"E:\Agent\TFTF-blender")
DONOR_BUNDLE = ROOT / "assets_netflix" / "chromia_gs_kabam.assetbundle"
MESH_BUNDLE = ROOT / "toolchain" / "unity_build_project" / "AssetBundles" / "novastar_mesh.assetbundle"
TEX_DIR = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Novastar" / "Textures"
HEAD_RENDER = ROOT / "renders" / "novastar" / "novastar_robot_head_closeup.png"
CUSTOM_IDLE_JSON = ROOT / "tools" / "nautica" / "nautica_custom_idle_clip.json"
OUT_BUNDLE = ROOT / "assets_redeco" / "novastar_gs.assetbundle"
CLIP_IDLE_PID = 807675994726628539

NEW_CAB = "CAB-90a57a0090a57a0090a57a0090a57a01"
BOT_ID = "novastar_gs"

# Chromia donor PathIDs
MESH_ROBOT_PID = 6444482403747495048
SMR_ROBOT_PIDS = (-1220243082159354264, 6501781400811148896)
MAT_ROBOT_PID = -5460504202778114800
TEX_ROBOT_DIFF_PID = 3991408860514730181
TEX_ROBOT_NM_PID = -8028065113622071724
TEX_ROBOT_RAOE_PID = -3827865094429201632

MESH_VEH_PID = -7367088041117200473
SMR_VEH_PIDS = (-1936684473501076067, -854672045244280364)
MAT_VEH_PID = 5822027465645199640
TEX_VEH_DIFF_PID = 7133747904476210902
TEX_VEH_NM_PID = 3213259163015266866
TEX_VEH_RAOE_PID = -9127602367306282163

# Dual Pistols + Roof Turret (dedicated free Material 5363102012143072554 + free Diffuse 7477154155467019563!)
MESH_PR_PID = -4960631826438244649
MESH_PL_PID = 3925530967476189945
SMR_PISTOL_PIDS = (-4297115945370230117, 3545827544060494497, -1677532851637783802, 2529651955895554494)
MAT_PISTOL_PID = 5363102012143072554
TEX_WPN_DIFF_PID = 7477154155467019563
TEX_WPN_NM_PID = 6502597419290551953
TEX_WPN_RAOE_PID = 1960605972323353209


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


def patch_kabam_character_mat(mat_tt: dict, tex_overrides: dict, emissive_on: bool = False):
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
        "_metallic_range": 0.0,            # Per-pixel KabamNM.B drives metallic (glossy armor / matte face)
        "_metallic_toggle": 0.0,
        "_roughness_range": 0.90,
        "_clearcoat_reflectance_range": 0.16,
        "_emissive_range": 1.0 if emissive_on else 0.0,
        "_emissive_none": 0.0 if emissive_on else 1.0,
        "_emissive_overbright_range": 26.0 if emissive_on else 0.0,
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
        "_emissive_intensity_col": (
            {"r": 0.25, "g": 0.92, "b": 1.0, "a": 1.0} if emissive_on
            else {"r": 0.0, "g": 0.0, "b": 0.0, "a": 0.0}
        ),
    }
    colors = mat_tt["m_SavedProperties"]["m_Colors"]
    mat_tt["m_SavedProperties"]["m_Colors"] = [
        (k, dict(color_overrides[k]) if k in color_overrides else v) for k, v in colors
    ]


def graft_mesh(obj_map, dst_pid: int, src_tt: dict, new_name: str):
    dst_obj = obj_map[dst_pid]
    dst_tt = dst_obj.read_typetree()
    keep_hashes = list(dst_tt["m_BoneNameHashes"])
    keep_root_hash = int(dst_tt["m_RootBoneNameHash"])
    assert len(src_tt["m_BindPose"]) == len(keep_hashes), (
        f"{new_name}: BindPose len {len(src_tt['m_BindPose'])} != donor hashes len {len(keep_hashes)}"
    )
    dst_tt["m_Name"] = new_name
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
    vc = src_tt["m_VertexData"]["m_VertexCount"]
    print(f"[✓] Grafted {new_name}: verts={vc}, submeshes={len(dst_tt['m_SubMeshes'])}, bones={len(keep_hashes)}")


def build_novastar_bundle():
    assert DONOR_BUNDLE.is_file(), f"Missing donor bundle: {DONOR_BUNDLE}"
    assert MESH_BUNDLE.is_file(), f"Missing mesh bundle: {MESH_BUNDLE}"

    env_mesh = UnityPy.load(str(MESH_BUNDLE))
    src_meshes = {}
    for obj in env_mesh.objects:
        if obj.type.name == "Mesh":
            tt = obj.read_typetree()
            src_meshes[tt["m_Name"]] = tt
    for req in ("cha_novastar_gs_00", "cha_novastar_gs_01", "cha_novastar_wpns_pistol_right", "cha_novastar_wpns_pistol_left"):
        assert req in src_meshes, f"Missing {req} in {list(src_meshes.keys())}"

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
        MESH_VEH_PID, TEX_VEH_DIFF_PID, TEX_VEH_NM_PID, TEX_VEH_RAOE_PID,
        MESH_PR_PID, MESH_PL_PID, TEX_WPN_DIFF_PID, TEX_WPN_NM_PID, TEX_WPN_RAOE_PID,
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

    # 3. Graft all 4 Meshes (Robot, Vehicle+Turret, Pistol Right, Pistol Left)
    graft_mesh(obj_map, MESH_ROBOT_PID, src_meshes["cha_novastar_gs_00"], "cha_novastar_gs_00_mesh")
    graft_mesh(obj_map, MESH_VEH_PID, src_meshes["cha_novastar_gs_01"], "cha_novastar_gs_01")
    graft_mesh(obj_map, MESH_PR_PID, src_meshes["cha_novastar_wpns_pistol_right"], "cha_novastar_gs_wpns_pistol_right")
    graft_mesh(obj_map, MESH_PL_PID, src_meshes["cha_novastar_wpns_pistol_left"], "cha_novastar_gs_wpns_pistol_left")

    # 4. Update SMRs
    for smr_pid in SMR_ROBOT_PIDS:
        smr_obj = obj_map[smr_pid]
        smr_tt = smr_obj.read_typetree()
        smr_tt["m_Materials"] = [{"m_FileID": 0, "m_PathID": MAT_ROBOT_PID}]
        smr_obj.save_typetree(smr_tt)
    for smr_pid in SMR_VEH_PIDS:
        smr_obj = obj_map[smr_pid]
        smr_tt = smr_obj.read_typetree()
        # Submesh 0 = Vehicle Body + 4 Wheels (MAT_VEH_PID), Submesh 1 = Roof Turret (MAT_PISTOL_PID)
        smr_tt["m_Materials"] = [
            {"m_FileID": 0, "m_PathID": MAT_VEH_PID},
            {"m_FileID": 0, "m_PathID": MAT_PISTOL_PID},
        ]
        smr_obj.save_typetree(smr_tt)
    for smr_pid in SMR_PISTOL_PIDS:
        smr_obj = obj_map[smr_pid]
        smr_tt = smr_obj.read_typetree()
        smr_tt["m_Materials"] = [{"m_FileID": 0, "m_PathID": MAT_PISTOL_PID}]
        smr_obj.save_typetree(smr_tt)
    print("[✓] Updated Robot, Vehicle (Body+Turret), and Dual Pistol SMR material slots")

    # 5. Inject Textures
    def set_texture(obj, img_path: Path, name: str, is_raoe: bool = False):
        assert img_path.is_file(), f"Missing texture: {img_path}"
        t = obj.read()
        img = Image.open(img_path)
        if is_raoe:
            img = img.convert("RGB")
            target_fmt = TextureFormat.RGB24
        else:
            img = img.convert("RGBA")
            r, g, b, _ = img.split()
            img = Image.merge("RGBA", (r, g, b, Image.new("L", img.size, 255)))
            target_fmt = TextureFormat.RGBA32
        t.m_Name = name
        t.m_StreamData.offset = 0
        t.m_StreamData.size = 0
        t.m_StreamData.path = ""
        t.set_image(img, target_format=target_fmt, mipmap_count=1)
        t.save()
        print(f"  [Tex] {obj.path_id}: '{name}' {img.size[0]}x{img.size[1]} fmt={int(target_fmt)}")

    set_texture(obj_map[TEX_ROBOT_DIFF_PID], TEX_DIR / "cha_novastar_robot_Diffuse.png", "cha_novastar_gs_main_a", is_raoe=False)
    set_texture(obj_map[TEX_ROBOT_NM_PID], TEX_DIR / "cha_novastar_robot_KabamNM.png", "cha_novastar_gs_main_NM", is_raoe=False)
    set_texture(obj_map[TEX_ROBOT_RAOE_PID], TEX_DIR / "cha_novastar_robot_RAOE.png", "cha_novastar_gs_main_RAOE", is_raoe=True)

    set_texture(obj_map[TEX_VEH_DIFF_PID], TEX_DIR / "cha_novastar_veh_Diffuse.png", "cha_novastar_gs_veh_a", is_raoe=False)
    set_texture(obj_map[TEX_VEH_NM_PID], TEX_DIR / "cha_novastar_veh_KabamNM.png", "cha_novastar_gs_veh_NM", is_raoe=False)
    set_texture(obj_map[TEX_VEH_RAOE_PID], TEX_DIR / "cha_novastar_veh_RAOE.png", "cha_novastar_gs_veh_RAOE", is_raoe=True)

    set_texture(obj_map[TEX_WPN_DIFF_PID], TEX_DIR / "cha_novastar_wpn_Diffuse.png", "cha_novastar_gs_wpn_a", is_raoe=False)
    set_texture(obj_map[TEX_WPN_NM_PID], TEX_DIR / "cha_novastar_wpn_KabamNM.png", "cha_novastar_gs_wpn_NM", is_raoe=False)
    set_texture(obj_map[TEX_WPN_RAOE_PID], TEX_DIR / "cha_novastar_wpn_RAOE.png", "cha_novastar_gs_wpn_RAOE", is_raoe=True)

    # 6. Patch Materials
    r_mat_tt = obj_map[MAT_ROBOT_PID].read_typetree()
    patch_kabam_character_mat(r_mat_tt, {
        "_base_tex": TEX_ROBOT_DIFF_PID,
        "_normal_tex": TEX_ROBOT_NM_PID,
        "_pbr_composite_tex": TEX_ROBOT_RAOE_PID,
    }, emissive_on=True)
    obj_map[MAT_ROBOT_PID].save_typetree(r_mat_tt)

    v_mat_tt = obj_map[MAT_VEH_PID].read_typetree()
    patch_kabam_character_mat(v_mat_tt, {
        "_base_tex": TEX_VEH_DIFF_PID,
        "_normal_tex": TEX_VEH_NM_PID,
        "_pbr_composite_tex": TEX_VEH_RAOE_PID,
    }, emissive_on=False)
    obj_map[MAT_VEH_PID].save_typetree(v_mat_tt)

    # CRITICAL: Clone live CharacterPBR shader & structure from MAT_ROBOT_PID (m_FileID=5, m_PathID=-7396015257959012681)
    # because orphan MAT_PISTOL_PID (5363102012143072554) pointed to stripped internal stub shader (FileID=0) -> MAGENTA!
    import copy
    w_mat_tt = copy.deepcopy(r_mat_tt)
    w_mat_tt["m_Name"] = "cha_novastar_gs_wpn_mat"
    patch_kabam_character_mat(w_mat_tt, {
        "_base_tex": TEX_WPN_DIFF_PID,
        "_normal_tex": TEX_WPN_NM_PID,
        "_pbr_composite_tex": TEX_WPN_RAOE_PID,
    }, emissive_on=False)
    obj_map[MAT_PISTOL_PID].save_typetree(w_mat_tt)
    print("[✓] Patched Robot, Vehicle, and Pistol/Turret Kabam PBR materials (live FileID=5 CharacterPBR shader)")

    # 7. Inject custom living showroom idle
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
        print(f"[✓] Injected Custom Showroom Idle '{clip_tt['m_Name']}'")

    # 8. Rebuild exact m_PreloadTable & CAB filenames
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
        sorted_pptrs = sorted(orig_slice | closure_pptrs)
        cinfo["preloadIndex"] = len(new_preload)
        cinfo["preloadSize"] = len(sorted_pptrs)
        for fid, pid in sorted_pptrs:
            new_preload.append({"m_FileID": fid, "m_PathID": pid})
        print(f"  [Preload Slice] {cname}: orig={len(orig_slice)} -> union={len(sorted_pptrs)}")
    ab_tree["m_PreloadTable"] = new_preload
    ab_obj.save_typetree(ab_tree)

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
    print(f"[✓] Saved raw LZ4 bundle: {OUT_BUNDLE} ({OUT_BUNDLE.stat().st_size / (1024*1024):.2f} MB)")

    # 9. Compress with standard Plan 1+2 (ETC_RGB4 Diffuse + lossless RGB24 RAOE/NM + .resS compaction)
    comp_script = ROOT / "tools" / "compress_character_bundle.py"
    if comp_script.is_file():
        print("[*] Running compress_character_bundle.py (Plan 1+2)...")
        subprocess.run([sys.executable, str(comp_script), str(OUT_BUNDLE)], check=True)
        print(f"[✓] Final compressed bundle size: {OUT_BUNDLE.stat().st_size / (1024*1024):.2f} MB")

    # 10. Generate crisp game portraits in assets_redeco/ ONLY if missing (never overwrite polished portraits!)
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
        print("[✓] Verified Novastar portraits in assets_redeco/ (existing polished portraits preserved)")


if __name__ == "__main__":
    build_novastar_bundle()

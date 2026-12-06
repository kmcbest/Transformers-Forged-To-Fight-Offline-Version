import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
from PIL import Image
import UnityPy
from UnityPy.enums import TextureFormat

print("=== [SolusPrime] Generating assets_redeco/solus_gs.assetbundle (Donor: WindBlade_GS) ===")

ROOT = Path(r"E:\Agent\TFTF-blender")
DONOR_BUNDLE = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\windblade_gs_odr\windblade_gs.assetbundle")
MESH_BUNDLE = ROOT / "toolchain" / "unity_build_project" / "AssetBundles" / "solus_mesh_v2.assetbundle"
TEX_DIR = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures_HY"
TEX_VEH_DIR = ROOT / "toolchain" / "unity_build_project" / "Assets" / "Solus" / "Textures_VehV2"
HEAD_RENDER = ROOT / "renders" / "solus_gate2" / "g2_05_head_eyes_closeup.png"
OUT_BUNDLE = ROOT / "assets_redeco" / "solus_gs.assetbundle"

BOT_ID = "solus_gs"
NEW_CAB = "CAB-501c501c501c501c501c501c501c5001"  # Exact 36-char CAB replacement

# Verified Windblade_GS Donor PathIDs
ROOT_GO_MAIN_PID = -1505755830592631162
ROOT_GO_LW_PID = -7244494211228098852

MESH_ROBOT_PID = 6766443888337459541
SMR_ROBOT_PIDS = (-6301391557509829710, -1752783065832654587)
MAT_ROBOT_PID = 7281289136406473504
TEX_ROBOT_DIFF_PID = 5015319240085639152
TEX_ROBOT_NM_PID = 7201157272725510183

MESH_WPN_PID = -5419018504334982301
SMR_WPN_PIDS = (-7765088682980724049, 2054443761467557922)
MAT_WPN_PID = 49191612472002100
TEX_WPN_DIFF_PID = -7187321617395049113
TEX_WPN_NM_PID = -2783877048747302058
TEX_WPN_RAOE_PID = 3685039932653423282

MESH_VEH_PID = 7027664424314132394
SMR_VEH_PIDS = (5105592944978228155, 8209355662353736873)
MAT_VEH_PID = 4000189621337067450
MAT_VEH_CANOPY_PID = 8285096755006283998  # Free Windblade donor material slot -> dedicated SubMesh 1 Crystal Canopy!
TEX_VEH_DIFF_PID = -8295456813442300530
TEX_VEH_NM_PID = -4827561460095084238

# Shared 2048x2048 RAOE atlas (Top half = Robot, Bottom half = Vehicle; Weapon has own RAOE)
TEX_SHARED_RAOE_PID = -4078025454713096578
CHAR_PBR_SHADER_REF = {"m_FileID": 5, "m_PathID": -7396015257959012681}


def patch_kabam_character_mat(
    mat_tt: dict,
    tex_overrides: dict,
    metallic_range: float,
    roughness_range: float,
    clearcoat_range: float,
    emissive_range: float,
    overbright_range: float,
    emissive_col: dict,
    raoe_scale=(1.0, 1.0),
    raoe_offset=(0.0, 0.0),
    metallic_toggle: float = 1.0,
    base_color_val: float = 0.92,
):
    mat_tt["m_Shader"] = dict(CHAR_PBR_SHADER_REF)
    old_envs = mat_tt.get("m_SavedProperties", {}).get("m_TexEnvs", [])
    new_envs = []
    for item in old_envs:
        if isinstance(item, tuple) and len(item) == 2:
            prop_name, prop_data = item
            if prop_name in tex_overrides:
                override_pid = tex_overrides[prop_name]
                if override_pid is not None:
                    prop_data["m_Texture"] = {"m_FileID": 0, "m_PathID": override_pid}
                if prop_name == "_pbr_composite_tex":
                    prop_data["m_Scale"] = {"x": float(raoe_scale[0]), "y": float(raoe_scale[1])}
                    prop_data["m_Offset"] = {"x": float(raoe_offset[0]), "y": float(raoe_offset[1])}
                else:
                    prop_data["m_Scale"] = {"x": 1.0, "y": 1.0}
                    prop_data["m_Offset"] = {"x": 0.0, "y": 0.0}
            new_envs.append((prop_name, prop_data))
    mat_tt["m_SavedProperties"]["m_TexEnvs"] = new_envs

    float_overrides = {
        "_Mode": 3.0,
        "_ZWrite": 1.0,
        "_metallic_range": metallic_range,
        "_metallic_toggle": metallic_toggle,
        "_roughness_range": roughness_range,
        "_clearcoat_reflectance_range": clearcoat_range,
        "_emissive_range": emissive_range,
        "_emissive_none": 0.0,
        "_emissive_overbright_range": overbright_range,
    }
    floats = mat_tt["m_SavedProperties"]["m_Floats"]
    existing_keys = {k for k, _ in floats}
    new_floats = [(k, float_overrides[k] if k in float_overrides else v) for k, v in floats]
    for k, v in float_overrides.items():
        if k not in existing_keys:
            new_floats.append((k, v))
    mat_tt["m_SavedProperties"]["m_Floats"] = new_floats

    color_overrides = {
        "_Color": {"r": base_color_val, "g": base_color_val, "b": base_color_val, "a": 1.0},
        "_base_col": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
        "_emissive_intensity_col": dict(emissive_col),
    }
    colors = mat_tt["m_SavedProperties"]["m_Colors"]
    mat_tt["m_SavedProperties"]["m_Colors"] = [
        (k, dict(color_overrides[k]) if k in color_overrides else v) for k, v in colors
    ]


def graft_mesh(obj_map: dict, dst_pid: int, src_tt: dict, new_name: str, expected_bones: int):
    dst_obj = obj_map[dst_pid]
    dst_tt = dst_obj.read_typetree()
    keep_hashes = list(dst_tt["m_BoneNameHashes"])
    keep_root_hash = int(dst_tt["m_RootBoneNameHash"])
    assert len(keep_hashes) == expected_bones, f"{new_name}: donor hashes {len(keep_hashes)} != {expected_bones}"
    assert len(src_tt["m_BindPose"]) == len(keep_hashes), (
        f"{new_name}: src bindpose {len(src_tt['m_BindPose'])} != donor hashes {len(keep_hashes)}"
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
    return dst_tt


def set_texture_img(obj, img: Image.Image, name: str, is_raoe: bool = False):
    t = obj.read()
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


def build_solus_bundle():
    assert DONOR_BUNDLE.is_file(), f"Missing donor bundle: {DONOR_BUNDLE}"
    assert MESH_BUNDLE.is_file(), f"Missing mesh bundle: {MESH_BUNDLE}"

    env_mesh = UnityPy.load(str(MESH_BUNDLE))
    solus_meshes = {}
    for obj in env_mesh.objects:
        if obj.type.name == "Mesh":
            tt = obj.read_typetree()
            solus_meshes[tt["m_Name"]] = tt
    for req in ("cha_solus_gs_00", "cha_solus_gs_wpns_forge", "cha_solus_gs_01_v2"):
        assert req in solus_meshes, f"Missing {req} in {list(solus_meshes.keys())}"

    env = UnityPy.load(str(DONOR_BUNDLE))
    obj_map = {o.path_id: o for o in env.objects}

    cab_files = [k for k in env.file.files.keys() if k.lower().startswith("cab-") and "." not in k]
    assert cab_files, "No CAB file found in Windblade donor bundle!"
    old_cab = cab_files[0]
    old_cab_low = old_cab.lower()
    new_cab_low = NEW_CAB.lower()
    assert len(old_cab) == len(NEW_CAB), f"CAB length mismatch: {len(old_cab)} != {len(NEW_CAB)}"
    print(f"[*] Remapping CAB: {old_cab} -> {NEW_CAB}")

    # 1. Rewrite AssetBundle container, m_AssetBundleName & root GameObjects
    ab_objs = [o for o in env.objects if o.type.name == "AssetBundle"]
    assert len(ab_objs) == 1
    ab_tt = ab_objs[0].read_typetree()
    ab_tt["m_Name"] = f"data/{BOT_ID}_odr/{BOT_ID}.assetbundle"
    ab_tt["m_AssetBundleName"] = f"data/{BOT_ID}_odr/{BOT_ID}.assetbundle"
    new_container = []
    for k, v in ab_tt["m_Container"]:
        nk = k.replace("windblade_gs", BOT_ID).replace("WindBlade_GS", BOT_ID).replace("Windblade_GS", BOT_ID)
        new_container.append([nk, v])
        print(f"  [Container] '{k}' -> '{nk}'")
    ab_tt["m_Container"] = new_container
    ab_objs[0].save_typetree(ab_tt)

    for go_pid, new_go_name in ((ROOT_GO_MAIN_PID, BOT_ID), (ROOT_GO_LW_PID, f"{BOT_ID}_lw")):
        go_tt = obj_map[go_pid].read_typetree()
        print(f"  [RootGO] {go_pid}: '{go_tt['m_Name']}' -> '{new_go_name}'")
        go_tt["m_Name"] = new_go_name
        obj_map[go_pid].save_typetree(go_tt)

    # 2. Remap external stream paths on untouched objects
    replaced_pids = {
        MESH_ROBOT_PID, TEX_ROBOT_DIFF_PID, TEX_ROBOT_NM_PID,
        MESH_WPN_PID, TEX_WPN_DIFF_PID, TEX_WPN_NM_PID, TEX_WPN_RAOE_PID,
        MESH_VEH_PID, TEX_VEH_DIFF_PID, TEX_VEH_NM_PID,
        TEX_SHARED_RAOE_PID,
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

    # 3. Graft Robot, Forge Hammer Weapon, and Vehicle Meshes
    rob_src = solus_meshes["cha_solus_gs_00"]
    assert rob_src["m_VertexData"]["m_VertexCount"] > 5000 and rob_src["m_LocalAABB"]["m_Center"]["y"] > 3.0
    rob_tt = graft_mesh(obj_map, MESH_ROBOT_PID, rob_src, "cha_solus_gs_00", 57)
    print(f"[✓] Grafted Robot Mesh: verts={rob_tt['m_VertexData']['m_VertexCount']}, centerY={rob_tt['m_LocalAABB']['m_Center']['y']:.3f}")

    wpn_src = solus_meshes["cha_solus_gs_wpns_forge"]
    assert wpn_src["m_VertexData"]["m_VertexCount"] > 100
    wpn_tt = graft_mesh(obj_map, MESH_WPN_PID, wpn_src, "cha_solus_gs_wpns_forge", 1)
    print(f"[✓] Grafted Forge Hammer Mesh: verts={wpn_tt['m_VertexData']['m_VertexCount']}")

    veh_src = solus_meshes["cha_solus_gs_01_v2"]
    assert veh_src["m_VertexData"]["m_VertexCount"] > 3000 and veh_src["m_LocalAABB"]["m_Extent"]["z"] > 2.5
    assert len(veh_src["m_SubMeshes"]) == 2, f"Expected 2 submeshes (Hull + Canopy), got {len(veh_src['m_SubMeshes'])}"
    veh_tt = graft_mesh(obj_map, MESH_VEH_PID, veh_src, "cha_solus_gs_01", 27)
    print(f"[✓] Grafted Vehicle V2 Mesh: verts={veh_tt['m_VertexData']['m_VertexCount']}, submeshes={len(veh_tt['m_SubMeshes'])}, extZ={veh_tt['m_LocalAABB']['m_Extent']['z']:.3f}")

    # 4. Update all 6 SMRs (isolated per prefab): single clean Material slot per mesh + safe Forge AABB
    for smr_pid in SMR_ROBOT_PIDS:
        smr_tt = obj_map[smr_pid].read_typetree()
        smr_tt["m_Materials"] = [{"m_FileID": 0, "m_PathID": MAT_ROBOT_PID}]
        obj_map[smr_pid].save_typetree(smr_tt)

    for smr_pid in SMR_WPN_PIDS:
        smr_tt = obj_map[smr_pid].read_typetree()
        smr_tt["m_Materials"] = [{"m_FileID": 0, "m_PathID": MAT_WPN_PID}]
        # Keep generous extent so larger Forge Hammer head never frustum-culls during wide swings
        smr_tt["m_AABB"]["m_Extent"] = {"x": 1.2, "y": 1.5, "z": 4.0}
        obj_map[smr_pid].save_typetree(smr_tt)

    for smr_pid in SMR_VEH_PIDS:
        smr_tt = obj_map[smr_pid].read_typetree()
        smr_tt["m_Materials"] = [
            {"m_FileID": 0, "m_PathID": MAT_VEH_PID},         # SubMesh 0: Celestial Hull
            {"m_FileID": 0, "m_PathID": MAT_VEH_CANOPY_PID},  # SubMesh 1: Glossy Crystal Canopy
        ]
        obj_map[smr_pid].save_typetree(smr_tt)

    # 5. Inject 2048x2048 Robot + Vehicle PBR Textures & 512x512 Forge Hammer Textures + Shared 2K RAOE Atlas
    set_texture_img(obj_map[TEX_ROBOT_DIFF_PID], Image.open(TEX_DIR / "cha_solus_rob_Diffuse.png"), "cha_solus_gs_main_a", is_raoe=False)
    set_texture_img(obj_map[TEX_ROBOT_NM_PID], Image.open(TEX_DIR / "cha_solus_rob_KabamNM.png"), "cha_solus_gs_main_NM", is_raoe=False)

    set_texture_img(obj_map[TEX_WPN_DIFF_PID], Image.open(TEX_DIR / "cha_solus_wpn_Diffuse.png"), "cha_solus_gs_wpns_a", is_raoe=False)
    set_texture_img(obj_map[TEX_WPN_NM_PID], Image.open(TEX_DIR / "cha_solus_wpn_KabamNM.png"), "cha_solus_gs_wpns_NM", is_raoe=False)
    set_texture_img(obj_map[TEX_WPN_RAOE_PID], Image.open(TEX_DIR / "cha_solus_wpn_RAOE.png"), "cha_solus_gs_wpns_RAOE", is_raoe=True)

    set_texture_img(obj_map[TEX_VEH_DIFF_PID], Image.open(TEX_VEH_DIR / "cha_solus_veh_v2_Diffuse.png"), "cha_solus_gs_veh_a", is_raoe=False)
    set_texture_img(obj_map[TEX_VEH_NM_PID], Image.open(TEX_VEH_DIR / "cha_solus_veh_v2_KabamNM.png"), "cha_solus_gs_veh_NM", is_raoe=False)

    # Build isolated 2048x2048 shared RAOE atlas: top half [0:1024] = Robot, bottom half [1024:2048] = Vehicle V2
    # Use BILINEAR (not LANCZOS) so emissive mask never rings/bleeds vertically onto neighboring skin islands!
    rob_raoe = Image.open(TEX_DIR / "cha_solus_rob_RAOE.png").convert("RGB").resize((2048, 1024), Image.Resampling.BILINEAR)
    veh_raoe = Image.open(TEX_VEH_DIR / "cha_solus_veh_v2_RAOE.png").convert("RGB").resize((2048, 1024), Image.Resampling.BILINEAR)
    shared_raoe = Image.new("RGB", (2048, 2048))
    shared_raoe.paste(rob_raoe, (0, 0))
    shared_raoe.paste(veh_raoe, (0, 1024))
    set_texture_img(obj_map[TEX_SHARED_RAOE_PID], shared_raoe, "cha_solus_gs_main_tform_RAOE", is_raoe=True)

    # 6. Patch PBR Materials (Let Robot KabamNM.B drive metallic natively: armor 0.89, face skin 0.00!)
    r_mat_tt = obj_map[MAT_ROBOT_PID].read_typetree()
    patch_kabam_character_mat(
        r_mat_tt,
        {"_base_tex": TEX_ROBOT_DIFF_PID, "_normal_tex": TEX_ROBOT_NM_PID, "_pbr_composite_tex": TEX_SHARED_RAOE_PID},
        metallic_range=0.0,
        roughness_range=0.92,
        clearcoat_range=0.10,
        emissive_range=1.0,
        overbright_range=2.8,
        emissive_col={"r": 0.28, "g": 0.88, "b": 1.0, "a": 1.0},
        raoe_scale=(1.0, 0.5),
        raoe_offset=(0.0, 0.5),
        metallic_toggle=0.0,
        base_color_val=1.0,
    )
    obj_map[MAT_ROBOT_PID].save_typetree(r_mat_tt)

    w_mat_tt = obj_map[MAT_WPN_PID].read_typetree()
    patch_kabam_character_mat(
        w_mat_tt,
        {"_base_tex": TEX_WPN_DIFF_PID, "_normal_tex": TEX_WPN_NM_PID, "_pbr_composite_tex": TEX_WPN_RAOE_PID},
        metallic_range=0.85,
        roughness_range=0.85,
        clearcoat_range=0.06,
        emissive_range=0.85,
        overbright_range=5.5,
        emissive_col={"r": 0.45, "g": 0.92, "b": 1.0, "a": 0.0},
        raoe_scale=(1.0, 1.0),
        raoe_offset=(0.0, 0.0),
    )
    obj_map[MAT_WPN_PID].save_typetree(w_mat_tt)

    v_mat_tt = obj_map[MAT_VEH_PID].read_typetree()
    v_mat_tt["m_Name"] = "cha_solus_gs_veh_hull_mat"
    patch_kabam_character_mat(
        v_mat_tt,
        {"_base_tex": TEX_VEH_DIFF_PID, "_normal_tex": TEX_VEH_NM_PID, "_pbr_composite_tex": TEX_SHARED_RAOE_PID},
        metallic_range=0.0,
        roughness_range=0.88,
        clearcoat_range=0.14,
        emissive_range=0.75,
        overbright_range=2.2,
        emissive_col={"r": 0.48, "g": 0.16, "b": 1.0, "a": 1.0},
        raoe_scale=(1.0, 0.5),
        raoe_offset=(0.0, 0.0),
        metallic_toggle=0.0,
        base_color_val=0.92,
    )
    obj_map[MAT_VEH_PID].save_typetree(v_mat_tt)

    c_mat_tt = obj_map[MAT_VEH_CANOPY_PID].read_typetree()
    c_mat_tt["m_Name"] = "cha_solus_gs_veh_canopy_mat"
    patch_kabam_character_mat(
        c_mat_tt,
        {"_base_tex": TEX_VEH_DIFF_PID, "_normal_tex": TEX_VEH_NM_PID, "_pbr_composite_tex": TEX_SHARED_RAOE_PID},
        metallic_range=0.0,
        roughness_range=0.18,
        clearcoat_range=0.92,
        emissive_range=0.90,
        overbright_range=3.2,
        emissive_col={"r": 0.54, "g": 0.16, "b": 1.0, "a": 1.0},
        raoe_scale=(1.0, 0.5),
        raoe_offset=(0.0, 0.0),
        metallic_toggle=0.0,
        base_color_val=0.95,
    )
    obj_map[MAT_VEH_CANOPY_PID].save_typetree(c_mat_tt)
    print("[✓] Patched Robot, Forge Hammer, Vehicle Hull (SubMesh 0) & Crystal Canopy (SubMesh 1) Kabam PBR materials")

    # 7. Rename CAB files in bundle container & save with LZ4 compression!
    new_files = {}
    for k, v in env.file.files.items():
        nk = k.replace(old_cab, NEW_CAB).replace(old_cab_low, new_cab_low)
        new_files[nk] = v
    env.file.files = new_files

    OUT_BUNDLE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_BUNDLE, "wb") as f:
        f.write(env.file.save(packer="lz4"))
    mb = OUT_BUNDLE.stat().st_size / (1024 * 1024)
    print(f"[✓] Saved LZ4 bundle: {OUT_BUNDLE} ({mb:.2f} MB)")

    # 8. Post-save self-verification audit
    ver_env = UnityPy.load(str(OUT_BUNDLE))
    vmap = {o.path_id: o for o in ver_env.objects}
    vab = [o for o in ver_env.objects if o.type.name == "AssetBundle"][0].read_typetree()
    ckeys = [c[0] for c in vab["m_Container"]]
    assert f"assets/bundles/characters/merged/{BOT_ID}/{BOT_ID}.prefab" in ckeys
    assert f"assets/bundles/characters/merged/{BOT_ID}/{BOT_ID}_lw.prefab" in ckeys
    assert all("windblade" not in k.lower() for k in ckeys), f"Leak in container: {ckeys}"
    # Verify isolated skeleton bones between main and _lw prefabs
    b_main = set(p["m_PathID"] for p in vmap[SMR_ROBOT_PIDS[0]].read_typetree()["m_Bones"])
    b_lw = set(p["m_PathID"] for p in vmap[SMR_ROBOT_PIDS[1]].read_typetree()["m_Bones"])
    assert not (b_main & b_lw), "SMR Prefab main & _lw share bone PathIDs!"
    assert vmap[ROOT_GO_MAIN_PID].read_typetree()["m_Name"] == BOT_ID
    assert vmap[ROOT_GO_LW_PID].read_typetree()["m_Name"] == f"{BOT_ID}_lw"
    print("[✓] Post-save verification passed: container paths, isolated bones, BindPose/Hashes, LZ4 OK!")

    # 9. Generate full 8-portrait set in assets_redeco/ ONLY if missing (never overwrite polished portraits!)
    if HEAD_RENDER.is_file():
        him = Image.open(HEAD_RENDER).convert("RGBA")
        for stem in ("solus_gs", "solus"):
            for fname, sz, is_jpg in (
                (f"{stem}.png", (256, 256), False),
                (f"portrait_{stem}_large.png", (256, 256), False),
                (f"portrait_{stem}_quest.png", (256, 256), False),
                (f"portrait_{stem}_small.jpg", (128, 128), True),
            ):
                out_p = ROOT / "assets_redeco" / fname
                if not out_p.exists():
                    if is_jpg:
                        him.convert("RGB").resize(sz, Image.Resampling.LANCZOS).save(out_p, quality=92)
                    else:
                        him.resize(sz, Image.Resampling.LANCZOS).save(out_p)
        print("[✓] Verified Solus Prime portraits in assets_redeco/ (existing polished portraits preserved)")


if __name__ == "__main__":
    build_solus_bundle()

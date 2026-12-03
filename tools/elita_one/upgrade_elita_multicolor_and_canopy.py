import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import UnityPy
from UnityPy.enums import TextureFormat
from UnityPy.files import ObjectReader
from UnityPy.streams import EndianBinaryReader
from UnityPy.helpers.MeshHelper import MeshHandler

sys.path.insert(0, r"E:\Agent\TFTF-blender\tools")
from compress_character_bundle import compress_bundle

BACKUP_BUNDLE = Path(r"E:\Agent\TFTF-blender\build\backup_uncompressed\elita_one_gs.assetbundle.bak")
OUT_BUNDLE = Path(r"E:\Agent\TFTF-blender\assets_redeco\elita_one_gs.assetbundle")
TEMP_UNCOMP = Path(r"E:\Agent\TFTF-blender\build\elita_upgrade_tmp.assetbundle")

# Exact PIDs from elita_one_gs.assetbundle
MESH_ROBOT_PID = 5260487394226442925
MESH_VEH_PID = 8812986522665902312
SMR_ROBOT_PIDS = (3949589716393965935, 8283545308434878436)
SMR_VEH_PIDS = (-4178002549372221558, -990971635626090465)

MAT_ROBOT_MAIN_PID = -737396187749761411
MAT_ROBOT_LIMB_PID = 5182645448333425879
MAT_VEH_BODY_PID = 6920099848281342549

TEX_MAIN_A_PID = -3085775592610684094
TEX_MAIN_NM_PID = -3175316959618918867
TEX_RAOE_PID = 8360017372349858707

# New deterministic PathIDs for cloned materials (guaranteed unique in bundle)
MAT_YELLOW_PID = 7100000000000001001
MAT_GREEN_PID = 7100000000000001002
MAT_CANOPY_PID = 7100000000000001003


def clone_material(sf, src_obj, new_pid: int, new_name: str):
    """Clone an existing Material inside the same SerializedFile."""
    raw = src_obj.get_raw_data()
    reader = EndianBinaryReader(raw, endian=sf.header.endian)
    new_obj = ObjectReader(
        assets_file=sf,
        reader=reader,
        path_id=new_pid,
        type_id=src_obj.type_id,
        serialized_type=src_obj.serialized_type,
        class_id=src_obj.class_id,
        type=src_obj.type,
        byte_start=0,
        byte_size=len(raw),
        is_destroyed=src_obj.is_destroyed,
        is_stripped=src_obj.is_stripped,
    )
    sf.objects[new_pid] = new_obj
    tt = new_obj.read_typetree()
    tt["m_Name"] = new_name
    new_obj.save_typetree(tt)
    return new_obj


def patch_mat_emissive(obj, emissive_col: dict, overbright: float, em_range: float = 1.0,
                       base_col: dict = None, rough_range: float = None,
                       clearcoat: float = None, metallic_range: float = None,
                       tex_overrides: dict = None):
    tt = obj.read_typetree()
    if tex_overrides:
        for k, entry in tt["m_SavedProperties"]["m_TexEnvs"]:
            if k in tex_overrides:
                entry["m_Texture"] = {"m_FileID": 0, "m_PathID": tex_overrides[k]}
                entry["m_Scale"] = {"x": 1.0, "y": 1.0}
                entry["m_Offset"] = {"x": 0.0, "y": 0.0}

    f_ovr = {"_emissive_overbright_range": overbright, "_emissive_range": em_range}
    if rough_range is not None:
        f_ovr["_roughness_range"] = rough_range
    if clearcoat is not None:
        f_ovr["_clearcoat_reflectance_range"] = clearcoat
    if metallic_range is not None:
        f_ovr["_metallic_range"] = metallic_range

    floats = tt["m_SavedProperties"]["m_Floats"]
    keys = {k for k, _ in floats}
    new_floats = [(k, f_ovr[k] if k in f_ovr else v) for k, v in floats]
    for k, v in f_ovr.items():
        if k not in keys:
            new_floats.append((k, v))
    tt["m_SavedProperties"]["m_Floats"] = new_floats

    c_ovr = {"_emissive_intensity_col": dict(emissive_col)}
    if base_col is not None:
        c_ovr["_base_col"] = dict(base_col)
        c_ovr["_Color"] = dict(base_col)
    tt["m_SavedProperties"]["m_Colors"] = [
        (k, c_ovr[k] if k in c_ovr else v) for k, v in tt["m_SavedProperties"]["m_Colors"]
    ]
    obj.save_typetree(tt)


def paint_blue_purple_canopy(main_a_img: Image.Image, main_nm_img: Image.Image, raoe_img: Image.Image,
                             canopy_uv_tris: np.ndarray):
    """Paint translucent-look blue-purple cockpit glass with subtle interior detail
    onto the exact back-canopy UV polygon mask in main_a / main_NM / top half of RAOE.
    """
    W, H = main_a_img.size  # 1024x1024
    mask_img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(mask_img)
    for t_uv in canopy_uv_tris:
        pts = [(float(u % 1.0) * (W - 1), (1.0 - float(v % 1.0)) * (H - 1)) for u, v in t_uv]
        draw.polygon(pts, fill=255)

    # Slight 2px clean feather at glass frame border
    mask_arr = np.array(mask_img.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0

    # Restrict strictly to the right-side canopy trapezoid (x > 680, y in [440, 845])
    yy, xx = np.mgrid[0:H, 0:W]
    bbox = (xx >= 700) & (xx <= 960) & (yy >= 440) & (yy <= 845)
    m = mask_arr * bbox.astype(np.float32)

    # Synthesize sleek translucent blue-purple glass with dark metallic cockpit interior depth
    # (matching original Elita-One reference: periwinkle blue-purple glass over dark console ribs)
    u_rel = np.clip((xx - 765.0) / 150.0, 0.0, 1.0)
    v_rel = np.clip((yy - 470.0) / 345.0, 0.0, 1.0)

    # Edge-to-center glass curvature gradient (deeper violet-blue at edges, glossy periwinkle-blue center)
    edge_curve = 1.0 - 0.35 * ((u_rel - 0.5) * 2.0) ** 2
    vert_grad = 0.85 + 0.25 * (1.0 - v_rel)
    # Subtle interior cockpit mechanical ribs / frame silhouette seen through tinted glass
    rib_h = 0.88 + 0.12 * np.cos(v_rel * np.pi * 8.0)
    rib_v = 0.90 + 0.10 * np.cos((u_rel - 0.5) * np.pi * 6.0)
    interior = rib_h * rib_v
    # Diagonal specular sky reflection streak across glass
    streak = np.exp(-(((u_rel - 0.38) + 0.35 * (v_rel - 0.35)) / 0.18) ** 2) * 32.0

    glass_r = np.clip(62.0 * edge_curve * vert_grad * interior + streak * 0.75, 28, 170)
    glass_g = np.clip(74.0 * edge_curve * vert_grad * interior + streak * 0.85, 34, 185)
    glass_b = np.clip(162.0 * edge_curve * vert_grad * interior + streak * 1.10, 75, 235)
    glass_rgb = np.stack([glass_r, glass_g, glass_b], axis=-1)

    a_arr = np.array(main_a_img.convert("RGB"), dtype=np.float32)
    a_out = a_arr * (1.0 - m[:, :, None]) + glass_rgb * m[:, :, None]
    main_a_out = Image.fromarray(np.clip(np.round(a_out), 0, 255).astype(np.uint8), "RGB")

    # Update main_NM.B (metallic reflectance for tinted glass)
    nm_arr = np.array(main_nm_img.convert("RGB"), dtype=np.float32)
    nm_m = np.array(Image.fromarray((m * 255).astype(np.uint8)).resize((nm_arr.shape[1], nm_arr.shape[0]), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    nm_arr[:, :, 2] = nm_arr[:, :, 2] * (1.0 - nm_m) + 120.0 * nm_m
    main_nm_out = Image.fromarray(np.clip(np.round(nm_arr), 0, 255).astype(np.uint8), "RGB")

    # Update top half of RAOE (1024x2048 -> top 1024x1024 is main_a!) to glossy glass roughness (26)
    raoe_arr = np.array(raoe_img.convert("RGB"), dtype=np.float32)
    rh, rw, _ = raoe_arr.shape
    half_h = rh // 2
    rm = np.array(Image.fromarray((m * 255).astype(np.uint8)).resize((rw, half_h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    raoe_arr[:half_h, :, 0] = raoe_arr[:half_h, :, 0] * (1.0 - rm) + 26.0 * rm
    raoe_out = Image.fromarray(np.clip(np.round(raoe_arr), 0, 255).astype(np.uint8), "RGB")

    print(f"  [Canopy] Painted blue-purple cockpit glass ({int((m>0.5).sum())} px on main_a)")
    return main_a_out, main_nm_out, raoe_out


def main():
    assert BACKUP_BUNDLE.is_file(), f"Missing backup: {BACKUP_BUNDLE}"
    print(f"[*] Loading Elita-One backup: {BACKUP_BUNDLE.name}")
    env = UnityPy.load(str(BACKUP_BUNDLE))
    sf = next(f for f in env.file.files.values() if hasattr(f, "objects"))
    om = {o.path_id: o for o in env.objects}

    # 1. Read robot mesh & split SubMesh 0 into:
    #    SM0: Main + Ice Blue Eyes & Waist lights
    #    SM1: Limbs + Wheels (unchanged)
    #    SM2: Yellow lights (Forehead bar + Chest 2 lights)
    #    SM3: Green lights (Back-of-head 2 lights)
    m_obj = om[MESH_ROBOT_PID]
    m_read = m_obj.read()
    m_tt = m_obj.read_typetree()
    mh = MeshHandler(m_read)
    mh.process()
    verts = np.array(mh.m_Vertices, dtype=np.float32)
    uv0 = np.array(mh.m_UV0, dtype=np.float32)
    indices = np.frombuffer(bytes(m_tt["m_IndexBuffer"]), dtype=np.uint16)

    tex_main_img = om[TEX_MAIN_A_PID].read().image.convert("RGB")
    tex_nm_img = om[TEX_MAIN_NM_PID].read().image.convert("RGB")
    tex_raoe_img = om[TEX_RAOE_PID].read().image.convert("RGB")

    tex_main = np.array(tex_main_img)
    tex_raoe = np.array(tex_raoe_img)
    th, tw, _ = tex_main.shape
    rh, rw, _ = tex_raoe.shape

    sm0 = m_tt["m_SubMeshes"][0]
    sm1 = m_tt["m_SubMeshes"][1]
    tris0 = indices[sm0["firstByte"] // 2 : sm0["firstByte"] // 2 + sm0["indexCount"]].reshape(-1, 3)
    tris1 = indices[sm1["firstByte"] // 2 : sm1["firstByte"] // 2 + sm1["indexCount"]].reshape(-1, 3)

    tri_uv = uv0[tris0].mean(axis=1)
    tri_pos = verts[tris0].mean(axis=1)
    u_c = np.clip(tri_uv[:, 0] % 1.0, 0.0, 0.9999)
    v_c = np.clip(tri_uv[:, 1] % 1.0, 0.0, 0.9999)
    rgb = tex_main[((1.0 - v_c) * (th - 1)).astype(int), (u_c * (tw - 1)).astype(int)]

    # Top half of RAOE (scale y=0.5, offset y=0.5)
    rv = np.clip((tri_uv[:, 1] * 0.5 + 0.5) % 1.0, 0.0, 0.9999)
    em = tex_raoe[((1.0 - rv) * (rh - 1)).astype(int), (u_c * (rw - 1)).astype(int), 2]

    r, g, b = rgb[:, 0].astype(int), rgb[:, 1].astype(int), rgb[:, 2].astype(int)

    # Yellow lights: Forehead bar + Chest 2 lights (em>20 & yellow on main_a)
    is_yellow = (em > 20) & (r > 170) & (g > 140) & (b < 115)
    # Green lights: Back-of-head 2 dots (em>20 & Z < 0 & Y in [7.8, 8.3] & |X| < 0.5)
    is_green = (em > 20) & (tri_pos[:, 2] < 0.0) & (tri_pos[:, 1] > 7.75) & (tri_pos[:, 1] < 8.35) & (np.abs(tri_pos[:, 0]) < 0.55)
    is_main0 = (~is_yellow) & (~is_green)

    t_main0 = tris0[is_main0]
    t_yel = tris0[is_yellow]
    t_grn = tris0[is_green]
    print(f"  [SubMesh Split] SM0(Blue)={len(t_main0)}, SM1(Limbs)={len(tris1)}, SM2(Yellow)={len(t_yel)}, SM3(Green)={len(t_grn)}")
    assert len(t_yel) >= 60 and len(t_grn) >= 4

    # Collect exact back-canopy glass triangles for painting
    canopy_mask = (np.abs(tri_pos[:, 0]) < 0.36) & (tri_pos[:, 1] > 5.15) & (tri_pos[:, 1] < 7.15) & (tri_pos[:, 2] < -0.58)
    canopy_uv_tris = uv0[tris0[canopy_mask]]

    # Rebuild IndexBuffer + 4 SubMeshes cleanly
    new_ib = np.concatenate([t_main0.ravel(), tris1.ravel(), t_yel.ravel(), t_grn.ravel()]).astype(np.uint16)
    m_tt["m_IndexBuffer"] = list(new_ib.tobytes())

    def make_sm(template_sm, first_idx, idx_cnt):
        sm = dict(template_sm)
        sm["firstByte"] = first_idx * 2
        sm["indexCount"] = idx_cnt
        return sm

    c0 = len(t_main0) * 3
    c1 = len(tris1) * 3
    c2 = len(t_yel) * 3
    c3 = len(t_grn) * 3
    m_tt["m_SubMeshes"] = [
        make_sm(sm0, 0, c0),
        make_sm(sm1, c0, c1),
        make_sm(sm0, c0 + c1, c2),
        make_sm(sm0, c0 + c1 + c2, c3),
    ]
    m_obj.save_typetree(m_tt)
    print(f"  [Mesh] Saved 4-SubMesh cha_arcee_gs_deluxe2014_00 (total indices={len(new_ib)})")

    # 2. Paint blue-purple cockpit canopy glass onto main_a + main_NM + RAOE
    main_a_out, main_nm_out, raoe_out = paint_blue_purple_canopy(
        tex_main_img, tex_nm_img, tex_raoe_img, canopy_uv_tris
    )
    for pid, im, fmt in [
        (TEX_MAIN_A_PID, main_a_out, TextureFormat.RGB24),
        (TEX_MAIN_NM_PID, main_nm_out, TextureFormat.RGB24),
        (TEX_RAOE_PID, raoe_out, TextureFormat.RGB24),
    ]:
        t = om[pid].read()
        t.m_StreamData.offset = 0
        t.m_StreamData.size = 0
        t.m_StreamData.path = ""
        t.set_image(im, target_format=fmt, mipmap_count=1)
        t.save()

    # 3. Clone 3 Materials (Yellow Lights, Green Lights, Blue-Purple Vehicle Canopy Roof)
    mat_yel = clone_material(sf, om[MAT_ROBOT_MAIN_PID], MAT_YELLOW_PID, "mat_elita_yellow_glow")
    mat_grn = clone_material(sf, om[MAT_ROBOT_MAIN_PID], MAT_GREEN_PID, "mat_elita_green_glow")
    mat_can = clone_material(sf, om[MAT_VEH_BODY_PID], MAT_CANOPY_PID, "mat_elita_veh_canopy_glass")

    # Patch colors & restrained overbright (no 40x white blowout!)
    # SubMesh 0: Ice Cyan-Blue (Eyes + Waist 2 dots)
    patch_mat_emissive(om[MAT_ROBOT_MAIN_PID], {"r": 0.06, "g": 0.72, "b": 1.0, "a": 0.0}, overbright=14.0)
    # SubMesh 1: Cool Ice Blue (Limbs + Shoulder Wheels)
    patch_mat_emissive(om[MAT_ROBOT_LIMB_PID], {"r": 0.22, "g": 0.76, "b": 1.0, "a": 0.0}, overbright=12.0)
    # SubMesh 2: Vivid Gold-Yellow (Forehead bar + Chest 2 lights)
    patch_mat_emissive(mat_yel, {"r": 1.0, "g": 0.78, "b": 0.02, "a": 0.0}, overbright=14.0)
    # SubMesh 3: Vivid Emerald Green (Back-of-head 2 lights)
    patch_mat_emissive(mat_grn, {"r": 0.04, "g": 1.0, "b": 0.16, "a": 0.0}, overbright=14.0)
    # Vehicle Body: Cool Ice Blue headlights
    patch_mat_emissive(om[MAT_VEH_BODY_PID], {"r": 0.25, "g": 0.78, "b": 1.0, "a": 0.0}, overbright=12.0)
    # Vehicle Roof Windshield (VEH_01 SubMesh 2): glossy periwinkle blue-purple tinted glass!
    # Scale UV (0.573, 0.922) -> point _base_tex to main_a with UV offset landing right on the painted canopy glass!
    patch_mat_emissive(
        mat_can,
        {"r": 0.0, "g": 0.0, "b": 0.0, "a": 0.0},
        overbright=0.0,
        em_range=0.0,
        base_col={"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
        rough_range=0.18,
        clearcoat=0.10,
        metallic_range=0.45,
    )
    # Make vehicle roof canopy sample bright neutral-white area on main_a so _base_col renders pure glossy blue-purple!
    can_tt = mat_can.read_typetree()
    for k, entry in can_tt["m_SavedProperties"]["m_TexEnvs"]:
        if k == "_base_tex":
            entry["m_Texture"] = {"m_FileID": 0, "m_PathID": TEX_MAIN_A_PID}
            # On main_a, (0.82, 0.35) is dead-center of our painted blue-purple canopy glass!
            entry["m_Scale"] = {"x": 0.0, "y": 0.0}
            entry["m_Offset"] = {"x": 0.82, "y": 0.35}
    mat_can.save_typetree(can_tt)

    # 4. Wire materials on Robot & Vehicle SMRs (both Main and _lw)
    for pid in SMR_ROBOT_PIDS:
        smr = om[pid].read_typetree()
        smr["m_Materials"] = [
            {"m_FileID": 0, "m_PathID": MAT_ROBOT_MAIN_PID},
            {"m_FileID": 0, "m_PathID": MAT_ROBOT_LIMB_PID},
            {"m_FileID": 0, "m_PathID": MAT_YELLOW_PID},
            {"m_FileID": 0, "m_PathID": MAT_GREEN_PID},
        ]
        om[pid].save_typetree(smr)

    for pid in SMR_VEH_PIDS:
        smr = om[pid].read_typetree()
        smr["m_Materials"] = [
            {"m_FileID": 0, "m_PathID": MAT_VEH_BODY_PID},
            {"m_FileID": 0, "m_PathID": MAT_VEH_BODY_PID},
            {"m_FileID": 0, "m_PathID": MAT_CANOPY_PID},
        ]
        om[pid].save_typetree(smr)

    # 5. Add cloned materials to AssetBundle m_PreloadTable so Unity preloads them cleanly
    for o in env.objects:
        if o.type.name == "AssetBundle":
            ab = o.read_typetree()
            pt = ab["m_PreloadTable"]
            new_entries = [
                {"m_FileID": 0, "m_PathID": MAT_YELLOW_PID},
                {"m_FileID": 0, "m_PathID": MAT_GREEN_PID},
                {"m_FileID": 0, "m_PathID": MAT_CANOPY_PID},
            ]
            # Append to each container slice by inserting at the end and extending size
            for cname, info in ab["m_Container"]:
                if cname.lower().endswith(".prefab"):
                    idx = info["preloadIndex"]
                    sz = info["preloadSize"]
                    # Append to end of preload table? Keep slices contiguous: rebuild slices cleanly!
            # Cleanly rebuild contiguous preload slices for all container entries
            old_pt = list(pt)
            new_pt = []
            for cname, info in ab["m_Container"]:
                s_idx = info["preloadIndex"]
                s_sz = info["preloadSize"]
                slice_items = old_pt[s_idx : s_idx + s_sz]
                if cname.lower().endswith(".prefab"):
                    existing = {x["m_PathID"] for x in slice_items if x["m_FileID"] == 0}
                    for ne in new_entries:
                        if ne["m_PathID"] not in existing:
                            slice_items.append(dict(ne))
                info["preloadIndex"] = len(new_pt)
                info["preloadSize"] = len(slice_items)
                new_pt.extend(slice_items)
            ab["m_PreloadTable"] = new_pt
            o.save_typetree(ab)
            print(f"  [PreloadTable] Updated cleanly (total={len(new_pt)})")

    TEMP_UNCOMP.write_bytes(env.file.save(packer="lz4"))
    del env

    # 6. Compress cleanly (ETC_RGB4 Albedo + lossless RGB24 RAOE/NM + .resS compaction)
    compress_bundle(TEMP_UNCOMP, OUT_BUNDLE, brighten_silver=False)
    TEMP_UNCOMP.unlink(missing_ok=True)
    print(f"[✓] Elita-One multi-color emission + blue-purple canopy upgrade complete -> {OUT_BUNDLE} ({OUT_BUNDLE.stat().st_size/1048576:.2f} MB)")


if __name__ == "__main__":
    main()

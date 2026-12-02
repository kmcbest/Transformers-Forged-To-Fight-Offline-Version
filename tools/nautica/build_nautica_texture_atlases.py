import io
import json
import struct
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import numpy as np
from PIL import Image
import UnityPy

ROBOT_GLB = Path(r"c:\Users\Xiangli496\Downloads\Nautica.glb")
VEHICLE_GLB = Path(r"c:\Users\Xiangli496\Downloads\Nautica-Vehicle.glb")
ARCEE_BUNDLE = Path(r"E:\Agent\TFTF-blender\extracted_apk\assets\assetpack\arcee_gs_deluxe2014_odr\arcee_gs_deluxe2014.assetbundle")

OUT_TEX_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\Textures")
OUT_META_DIR = Path(r"E:\Agent\TFTF-blender\tools\nautica")
OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
OUT_META_DIR.mkdir(parents=True, exist_ok=True)


def load_glb_images(glb_path: Path):
    with open(glb_path, "rb") as f:
        magic, version, length = struct.unpack("<III", f.read(12))
        assert magic == 0x46546C67
        c_len, c_type = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(c_len).decode("utf-8"))
        b_len, b_type = struct.unpack("<II", f.read(8))
        bin_data = f.read(b_len)

    bvs = gltf["bufferViews"]
    imgs = []
    for im in gltf.get("images", []):
        bv = bvs[im["bufferView"]]
        off = bv.get("byteOffset", 0)
        ln = bv["byteLength"]
        pil = Image.open(io.BytesIO(bin_data[off : off + ln])).convert("RGBA")
        imgs.append((im.get("name", f"img_{len(imgs)}"), pil))

    # Map mesh/node name -> (basecolor_img, normal_img, rm_img)
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    mats = gltf.get("materials", [])
    texs = gltf.get("textures", [])
    part_maps = {}
    for nd in nodes:
        if "mesh" not in nd:
            continue
        m = meshes[nd["mesh"]]
        mat_idx = m["primitives"][0]["material"]
        mat = mats[mat_idx]
        pbr = mat.get("pbrMetallicRoughness", {})
        bc_i = pbr.get("baseColorTexture", {}).get("index")
        nm_i = mat.get("normalTexture", {}).get("index")
        mr_i = pbr.get("metallicRoughnessTexture", {}).get("index")
        part_maps[nd["name"]] = {
            "base": imgs[texs[bc_i]["source"]][1] if bc_i is not None else None,
            "normal": imgs[texs[nm_i]["source"]][1] if nm_i is not None else None,
            "mr": imgs[texs[mr_i]["source"]][1] if mr_i is not None else None,
        }
    return part_maps


def extract_arcee_recolored_hand_textures():
    """Extract Arcee's main diffuse & normal textures and recolor pink->Nautica purple, white->satin silver."""
    env = UnityPy.load(str(ARCEE_BUNDLE))
    ar_diff, ar_nm = None, None
    for obj in env.objects:
        if obj.type.name == "Texture2D":
            t = obj.read()
            nl = t.m_Name.lower()
            if "arcee" in nl and "main_a" in nl:
                ar_diff = t.image.convert("RGBA")
            elif "main_nm" in nl:
                ar_nm = t.image.convert("RGBA")
    assert ar_diff is not None, "Arcee main diffuse not found"

    # Recolor Arcee diffuse into Nautica's rich purple + satin grey-silver
    arr = np.array(ar_diff, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    # Pink/magenta armor on Arcee has R significantly > G and R > B*0.95
    pink_mask = (r - g > 22.0) & (r > 90.0)
    lum = (0.30 * r + 0.59 * g + 0.11 * b) / 255.0

    # Nautica purple target ~ RGB(130, 52, 145) scaled by luminance shading
    # Nautica silver target ~ RGB(145, 148, 155) scaled by luminance shading
    out = np.zeros_like(arr)
    # Non-pink (hands/fingers/joints): satin grey-silver
    sil_scale = np.clip(lum * 0.72 + 0.08, 0.12, 0.85)
    silver_only = np.zeros_like(arr)
    silver_only[:, :, 0] = np.clip(sil_scale * 205.0, 0, 255)
    silver_only[:, :, 1] = np.clip(sil_scale * 208.0, 0, 255)
    silver_only[:, :, 2] = np.clip(sil_scale * 218.0, 0, 255)
    silver_only[:, :, 3] = 255.0

    # Purple armor version (all hand regions shaded with Nautica violet)
    pur_scale = np.clip(lum * 1.15, 0.20, 1.25)
    purple_only = np.zeros_like(arr)
    purple_only[:, :, 0] = np.clip(pur_scale * 138.0, 0, 255)
    purple_only[:, :, 1] = np.clip(pur_scale * 54.0, 0, 255)
    purple_only[:, :, 2] = np.clip(pur_scale * 152.0, 0, 255)
    purple_only[:, :, 3] = 255.0

    # Split 512x512 swatch: top half (y 0..256 in PIL = v 0.5..1.0) is Silver, bottom half (y 256..512 = v 0.0..0.5) is Purple
    swatch = Image.new("RGBA", (512, 512), (0, 0, 0, 255))
    sil_pil = Image.fromarray(silver_only.astype(np.uint8), mode="RGBA").resize((512, 256), Image.Resampling.LANCZOS)
    pur_pil = Image.fromarray(purple_only.astype(np.uint8), mode="RGBA").resize((512, 256), Image.Resampling.LANCZOS)
    swatch.paste(sil_pil, (0, 0))
    swatch.paste(pur_pil, (0, 256))
    recolored_diff = swatch

    if ar_nm is not None:
        narr = np.array(ar_nm, dtype=np.float32)
        nx = (narr[:, :, 0] / 255.0) * 2.0 - 1.0
        ny = (narr[:, :, 1] / 255.0) * 2.0 - 1.0
        nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
        narr[:, :, 2] = np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255)
        narr[:, :, 3] = 255.0
        recolored_nm = Image.fromarray(narr.astype(np.uint8), mode="RGBA")
    else:
        recolored_nm = Image.new("RGBA", recolored_diff.size, (128, 128, 255, 255))

    return recolored_diff, recolored_nm


def make_robot_emission(diff_img: Image.Image, boxes: dict) -> Image.Image:
    """Extract luminous cyan eyes/visor highlights and warm yellow energy grilles cleanly."""
    arr = np.array(diff_img.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    em = np.zeros((h, w, 3), dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # Only allow cyan glow in head cell (tripo_part_7) so blue/purple shadows don't glow elsewhere
    u0, v0, u1, v1 = boxes["tripo_part_7"]
    # PIL Y=0 is top -> v=1 is top!
    y_top = int((1.0 - v1) * h)
    y_bot = int((1.0 - v0) * h)
    x_lft = int(u0 * w)
    x_rgt = int(u1 * w)
    head_mask = np.zeros((h, w), dtype=bool)
    head_mask[y_top:y_bot, x_lft:x_rgt] = True

    # Bright icy cyan pixels on visor/eyes in head
    cyan_eyes = head_mask & (b > 175.0) & (g > 150.0) & (b - r > 35.0)
    em[cyan_eyes, 0] = r[cyan_eyes] * 0.75
    em[cyan_eyes, 1] = g[cyan_eyes] * 0.95
    em[cyan_eyes, 2] = b[cyan_eyes] * 1.00

    # Small warm yellow chest/core highlight (very selective high-brightness yellow only)
    u0t, v0t, u1t, v1t = boxes["tripo_part_0"]
    torso_mask = np.zeros((h, w), dtype=bool)
    torso_mask[int((1.0 - v1t) * h) : int((1.0 - v0t) * h), int(u0t * w) : int(u1t * w)] = True
    gold_core = torso_mask & (r > 220.0) & (g > 180.0) & (b < 80.0)
    em[gold_core, 0] = r[gold_core] * 0.35
    em[gold_core, 1] = g[gold_core] * 0.30
    em[gold_core, 2] = 0.0

    return Image.fromarray(np.clip(em, 0, 255).astype(np.uint8), mode="RGB")


def make_vehicle_emission(diff_img: Image.Image) -> Image.Image:
    arr = np.array(diff_img.convert("RGB"), dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    em = np.zeros_like(arr)
    # Bright golden-yellow vents / headlights
    glow = (r > 195.0) & (g > 145.0) & (b < 75.0)
    em[glow, 0] = r[glow] * 0.55
    em[glow, 1] = g[glow] * 0.45
    em[glow, 2] = 0.0
    return Image.fromarray(np.clip(em, 0, 255).astype(np.uint8), mode="RGB")


def main():
    print("[1/3] Loading Nautica.glb textures...")
    robot_parts = load_glb_images(ROBOT_GLB)
    ar_diff, ar_nm = extract_arcee_recolored_hand_textures()

    # Pack 12 tiles into 4x4 grid (512x512 per cell = 2048x2048 total)
    # Note: tripo_part_8 and tripo_part_10 are separate parts in original GLB, keep each in its own cell!
    ordered_keys = [f"tripo_part_{i}" for i in range(11)] + ["arcee_hands"]
    atlas_size = 2048
    cell = 512
    diff_atlas = Image.new("RGBA", (atlas_size, atlas_size), (0, 0, 0, 255))
    norm_atlas = Image.new("RGBA", (atlas_size, atlas_size), (128, 128, 255, 255))

    boxes = {}
    for idx, key in enumerate(ordered_keys):
        col = idx % 4
        row = idx // 4  # 0=top row in PIL
        px0 = col * cell
        py0 = row * cell
        if key == "arcee_hands":
            d_img, n_img = ar_diff, ar_nm
        else:
            d_img = robot_parts[key]["base"]
            n_img = robot_parts[key]["normal"]

        d_resized = d_img.resize((cell, cell), Image.Resampling.LANCZOS)
        # Ensure Alpha=255 opaque
        d_arr = np.array(d_resized)
        d_arr[:, :, 3] = 255
        diff_atlas.paste(Image.fromarray(d_arr, mode="RGBA"), (px0, py0))

        if n_img is not None:
            n_resized = n_img.resize((cell, cell), Image.Resampling.LANCZOS)
            n_arr = np.array(n_resized)
            n_arr[:, :, 3] = 255
            norm_atlas.paste(Image.fromarray(n_arr, mode="RGBA"), (px0, py0))

        # UV coordinates (V=0 is bottom in OpenGL/Blender/Unity!)
        u0 = px0 / atlas_size
        u1 = (px0 + cell) / atlas_size
        v1 = 1.0 - (py0 / atlas_size)
        v0 = 1.0 - ((py0 + cell) / atlas_size)
        boxes[key] = [u0, v0, u1, v1]
        print(f"  Cell[{idx:2d}] {key:14s}: UV=[{u0:.3f},{v0:.3f}]..[{u1:.3f},{v1:.3f}]")

    em_atlas = make_robot_emission(diff_atlas, boxes)

    diff_atlas.save(OUT_TEX_DIR / "cha_nautica_main_Diffuse.png")
    norm_atlas.save(OUT_TEX_DIR / "cha_nautica_main_Normal_unity.png")
    em_atlas.save(OUT_TEX_DIR / "cha_nautica_main_Emission.png")

    with open(OUT_META_DIR / "nautica_atlas_boxes.json", "w", encoding="utf-8") as f:
        json.dump(boxes, f, indent=2)

    print("[2/3] Processing Nautica-Vehicle.glb 8K->2K textures...")
    vh_parts = load_glb_images(VEHICLE_GLB)
    vh_key = next(iter(vh_parts.keys()))
    vh_d = vh_parts[vh_key]["base"].resize((2048, 2048), Image.Resampling.LANCZOS)
    vh_d_arr = np.array(vh_d)
    vh_d_arr[:, :, 3] = 255
    vh_d = Image.fromarray(vh_d_arr, mode="RGBA")
    vh_d.save(OUT_TEX_DIR / "cha_nautica_vh_Diffuse.png")

    vh_n = vh_parts[vh_key]["normal"].resize((2048, 2048), Image.Resampling.LANCZOS)
    vh_n_arr = np.array(vh_n)
    vh_n_arr[:, :, 3] = 255
    Image.fromarray(vh_n_arr, mode="RGBA").save(OUT_TEX_DIR / "cha_nautica_vh_Normal_unity.png")

    vh_em = make_vehicle_emission(vh_d)
    vh_em.save(OUT_TEX_DIR / "cha_nautica_vh_Emission.png")
    print("[3/3] All Nautica 2048x2048 atlases saved to", OUT_TEX_DIR)


if __name__ == "__main__":
    main()

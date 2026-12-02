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

QUAD_GLB = Path(r"C:\Users\Xiangli496\Downloads\Nautica-Quad.glb")
OUT_TEX_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\Textures")
OUT_META_DIR = Path(r"E:\Agent\TFTF-blender\tools\nautica")
OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
OUT_META_DIR.mkdir(parents=True, exist_ok=True)


def rgb_to_hsv_np(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    v = maxc
    deltac = maxc - minc
    s = np.where(maxc > 1e-6, deltac / np.maximum(maxc, 1e-6), 0.0)
    h = np.zeros_like(maxc)
    mask = deltac > 1e-6
    rm = mask & (maxc == r)
    gm = mask & (maxc == g) & (~rm)
    bm = mask & (~rm) & (~gm)
    h[rm] = ((g[rm] - b[rm]) / deltac[rm]) % 6.0
    h[gm] = ((b[gm] - r[gm]) / deltac[gm]) + 2.0
    h[bm] = ((r[bm] - g[bm]) / deltac[bm]) + 4.0
    h = (h / 6.0) % 1.0
    return h, s, v


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load_glb_part_basecolors(glb_path: Path):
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
        imgs.append(pil)

    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    mats = gltf.get("materials", [])
    texs = gltf.get("textures", [])
    part_imgs = {}
    for nd in nodes:
        if "mesh" not in nd:
            continue
        m = meshes[nd["mesh"]]
        mat = mats[m["primitives"][0]["material"]]
        bc_i = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture", {}).get("index")
        if bc_i is not None:
            part_imgs[nd["name"]] = imgs[texs[bc_i]["source"]]
    return part_imgs


def synthesize_part_pbr(pil_img: Image.Image, tile_px: int, is_head: bool = False):
    """Return (diff_u8, metal_u8, rough_u8, emis_u8) of shape (tile_px, tile_px, ...)."""
    im = pil_img.convert("RGB").resize((tile_px, tile_px), Image.LANCZOS)
    rgb = np.array(im, dtype=np.float32) / 255.0
    hue, sat, val = rgb_to_hsv_np(rgb)

    # Subtle clean midtone lift (keeps original colors faithful, no harsh shift)
    rgb_clean = np.power(np.clip(rgb, 0.0, 1.0), 0.96)

    w_yellow = smoothstep(0.07, 0.10, hue) * (1.0 - smoothstep(0.18, 0.22, hue)) * smoothstep(0.28, 0.40, sat) * smoothstep(0.25, 0.35, val)
    w_purple = smoothstep(0.70, 0.75, hue) * (1.0 - smoothstep(0.92, 0.96, hue)) * smoothstep(0.16, 0.26, sat) * smoothstep(0.12, 0.22, val)
    w_dark = 1.0 - smoothstep(0.14, 0.28, val)
    w_silver = (1.0 - w_dark) * (1.0 - smoothstep(0.12, 0.22, sat))

    metal = np.full((tile_px, tile_px), 0.22, dtype=np.float32)
    metal = metal * (1.0 - w_purple) + 0.28 * w_purple
    metal = metal * (1.0 - w_yellow) + 0.52 * w_yellow
    metal = metal * (1.0 - w_silver) + 0.55 * w_silver
    metal = metal * (1.0 - w_dark) + 0.08 * w_dark

    rough = np.full((tile_px, tile_px), 0.50, dtype=np.float32)
    rough = rough * (1.0 - w_purple) + 0.46 * w_purple
    rough = rough * (1.0 - w_yellow) + 0.34 * w_yellow
    rough = rough * (1.0 - w_silver) + 0.44 * w_silver
    rough = rough * (1.0 - w_dark) + 0.82 * w_dark

    emis = np.zeros((tile_px, tile_px, 3), dtype=np.float32)

    if is_head:
        w_visor = smoothstep(0.46, 0.50, hue) * (1.0 - smoothstep(0.64, 0.68, hue)) * smoothstep(0.14, 0.22, sat) * smoothstep(0.22, 0.32, val)
        w_eyes = w_visor * smoothstep(0.68, 0.80, val) * (1.0 - smoothstep(0.22, 0.42, sat))
        w_pink_hue = np.maximum(smoothstep(0.76, 0.84, hue), 1.0 - smoothstep(0.08, 0.16, hue))
        w_face = (1.0 - w_visor) * smoothstep(0.52, 0.64, val) * (1.0 - smoothstep(0.18, 0.28, sat)) * w_pink_hue
        # Dry matte porcelain faceplate (zero oily glare!) + crisp glossy sky-blue sculpted visor
        metal = metal * (1.0 - w_face) + 0.00 * w_face
        rough = rough * (1.0 - w_face) + 0.82 * w_face
        metal = metal * (1.0 - w_visor) + 0.16 * w_visor
        rough = rough * (1.0 - w_visor) + 0.16 * w_visor
        # Subtle glowing cyan eyes only (zero milky washout on the rest of the blue visor!)
        emis[..., 0] = w_eyes * 0.22
        emis[..., 1] = w_eyes * 0.55
        emis[..., 2] = w_eyes * 0.78

    diff_u8 = np.clip(rgb_clean * 255.0, 0, 255).astype(np.uint8)
    metal_u8 = np.clip(metal * 255.0, 0, 255).astype(np.uint8)
    rough_u8 = np.clip(rough * 255.0, 0, 255).astype(np.uint8)
    emis_u8 = np.clip(emis * 255.0, 0, 255).astype(np.uint8)
    return diff_u8, metal_u8, rough_u8, emis_u8


def main():
    part_imgs = load_glb_part_basecolors(QUAD_GLB)
    print(f"Loaded {len(part_imgs)} parts from {QUAD_GLB.name}: {sorted(part_imgs.keys())}")

    S = 2048
    diff_atlas = np.zeros((S, S, 3), dtype=np.uint8)
    metal_atlas = np.zeros((S, S), dtype=np.uint8)
    rough_atlas = np.full((S, S), 128, dtype=np.uint8)
    emis_atlas = np.zeros((S, S, 3), dtype=np.uint8)

    # 4x4 grid of 512x512 tiles (clean, zero overlap, plenty of room for head/body/hands/swatches!)
    # Note: PIL Y=0 is top; Blender UV V=0 is bottom -> V0 = 1 - (row+1)/4, V1 = 1 - row/4
    tile_layout = [
        ("tripo_part_7", 0, 0),   # Head
        ("tripo_part_0", 0, 1),   # Torso
        ("tripo_part_3", 0, 2),   # Back Turbine R
        ("tripo_part_6", 0, 3),   # Back Turbine L
        ("tripo_part_4", 1, 0),   # Arm R
        ("tripo_part_5", 1, 1),   # Arm L
        ("tripo_part_1", 1, 2),   # Leg R
        ("tripo_part_2", 1, 3),   # Leg L
        ("tripo_part_9", 2, 0),   # Clean Foot (mirrored to both feet!)
        ("tripo_part_8", 2, 1),   # Foot fallback
        ("tripo_part_10", 2, 2),  # Foot fallback
    ]

    boxes = {}
    T = 512
    for pname, r, c in tile_layout:
        if pname not in part_imgs:
            continue
        d, m, rg, em = synthesize_part_pbr(part_imgs[pname], T, is_head=(pname == "tripo_part_7"))
        y0, y1 = r * T, (r + 1) * T
        x0, x1 = c * T, (c + 1) * T
        diff_atlas[y0:y1, x0:x1] = d
        metal_atlas[y0:y1, x0:x1] = m
        rough_atlas[y0:y1, x0:x1] = rg
        emis_atlas[y0:y1, x0:x1] = em
        # Blender UV box [u0, v0, u1, v1]
        u0, u1 = x0 / S, x1 / S
        v0, v1 = 1.0 - (y1 / S), 1.0 - (y0 / S)
        boxes[pname] = [u0, v0, u1, v1]

    # Tile (2, 1): Crisp Visor+Eyes tile from Nautica-Character.jpg Front visor (for Android-safe 1-material curved visor!)
    ref_char_path = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\Nautica-Character.jpg")
    if ref_char_path.is_file():
        ref_im = Image.open(ref_char_path).convert("RGB")
        # Tight pure-glass visor region in 2400x1792 turnaround (excludes dark purple helmet rim)
        v_crop = ref_im.crop((418, 202, 556, 259)).resize((T, T), Image.LANCZOS)
        v_rgb = np.array(v_crop, dtype=np.float32) / 255.0
        vh, vs, vv = rgb_to_hsv_np(v_rgb)
        # Soft translucent cyan glass tint: lift dark navy shadows and veil bright eyes behind glass
        glass_tint = np.array([0.46, 0.78, 0.96], dtype=np.float32)
        v_rgb = np.clip(v_rgb * 0.72 + glass_tint * 0.28, 0.0, 1.0)
        # Subtle eye-core mask (soft falloff, never harsh neon dots)
        v_eyes = smoothstep(0.46, 0.52, vh) * (1.0 - smoothstep(0.64, 0.70, vh)) * smoothstep(0.64, 0.82, vv) * (1.0 - smoothstep(0.26, 0.50, vs))
        # Unified gentle sci-fi visor glow: entire glass glows softly (~68), eyes subtly brighter (~128)
        v_glow = 0.27 + 0.24 * v_eyes
        r, c = 2, 1
        y0, y1, x0, x1 = r * T, (r + 1) * T, c * T, (c + 1) * T
        diff_atlas[y0:y1, x0:x1] = np.clip(v_rgb * 255.0, 0, 255).astype(np.uint8)
        metal_atlas[y0:y1, x0:x1] = 28
        rough_atlas[y0:y1, x0:x1] = 34   # Crisp glossy glass specular!
        emis_atlas[y0:y1, x0:x1, 0] = np.clip(v_glow * 120.0, 0, 255).astype(np.uint8)
        emis_atlas[y0:y1, x0:x1, 1] = np.clip(v_glow * 210.0, 0, 255).astype(np.uint8)
        emis_atlas[y0:y1, x0:x1, 2] = np.clip(v_glow * 255.0, 0, 255).astype(np.uint8)
        boxes["visor_front"] = [x0 / S, 1.0 - (y1 / S), x1 / S, 1.0 - (y0 / S)]

    # Tile (2, 3): Chromia Hands (bottom half = Nautica purple dorsal armor, top half = satin metallic silver fingers/palm)
    r, c = 2, 3
    y0, y1, x0, x1 = r * T, (r + 1) * T, c * T, (c + 1) * T
    # Top half in PIL (higher V in Blender -> v in [0.5, 1.0]): satin silver fingers
    diff_atlas[y0 : y0 + T // 2, x0:x1] = (175, 178, 188)
    metal_atlas[y0 : y0 + T // 2, x0:x1] = 155
    rough_atlas[y0 : y0 + T // 2, x0:x1] = 105
    # Bottom half in PIL (lower V in Blender -> v in [0.0, 0.5]): Nautica purple dorsal plates
    diff_atlas[y0 + T // 2 : y1, x0:x1] = (145, 58, 156)
    metal_atlas[y0 + T // 2 : y1, x0:x1] = 72
    rough_atlas[y0 + T // 2 : y1, x0:x1] = 115
    boxes["chromia_hands"] = [x0 / S, 1.0 - (y1 / S), x1 / S, 1.0 - (y0 / S)]

    # Row 3: Crisp solid-color swatches for hand-crafted hard-surface mechanical parts!
    swatches = [
        ("swatch_ear_yellow", 3, 0, (240, 184, 20), 125, 86),
        ("swatch_dark_metal", 3, 1, (22, 24, 30), 150, 122),
        ("swatch_gunmetal", 3, 2, (78, 82, 92), 185, 92),
        ("swatch_orange_glow", 3, 3, (245, 130, 28), 60, 80),
    ]
    for sname, r, c, col, met, rgh in swatches:
        y0, y1, x0, x1 = r * T, (r + 1) * T, c * T, (c + 1) * T
        diff_atlas[y0:y1, x0:x1] = col
        metal_atlas[y0:y1, x0:x1] = met
        rough_atlas[y0:y1, x0:x1] = rgh
        if sname == "swatch_orange_glow":
            emis_atlas[y0:y1, x0:x1] = (230, 110, 18)
        boxes[sname] = [x0 / S, 1.0 - (y1 / S), x1 / S, 1.0 - (y0 / S)]

    # Save Atlas textures
    Image.fromarray(diff_atlas, mode="RGB").save(OUT_TEX_DIR / "cha_nautica_chromia_Diffuse.png")
    Image.fromarray(metal_atlas, mode="L").save(OUT_TEX_DIR / "cha_nautica_chromia_Metallic.png")
    Image.fromarray(rough_atlas, mode="L").save(OUT_TEX_DIR / "cha_nautica_chromia_Roughness.png")
    Image.fromarray(emis_atlas, mode="RGB").save(OUT_TEX_DIR / "cha_nautica_chromia_Emissive.png")

    # Also build TFTF RAOE composite (R=Roughness, G=AO=235, B=Emissive_luma, A=255)
    raoe = np.zeros((S, S, 4), dtype=np.uint8)
    raoe[..., 0] = rough_atlas
    raoe[..., 1] = 235
    raoe[..., 2] = np.clip(emis_atlas.max(axis=-1), 0, 255).astype(np.uint8)
    raoe[..., 3] = 255
    Image.fromarray(raoe, mode="RGBA").save(OUT_TEX_DIR / "cha_nautica_chromia_RAOE.png")

    # Kabam Normal Map (R=128 flat Nx, G=128 flat Ny, B=Metallic per-pixel!, A=255)
    kabam_nm = np.zeros((S, S, 4), dtype=np.uint8)
    kabam_nm[..., 0] = 128
    kabam_nm[..., 1] = 128
    kabam_nm[..., 2] = metal_atlas
    kabam_nm[..., 3] = 255
    Image.fromarray(kabam_nm, mode="RGBA").save(OUT_TEX_DIR / "cha_nautica_chromia_KabamNM.png")

    with open(OUT_META_DIR / "nautica_chromia_atlas_boxes.json", "w", encoding="utf-8") as f:
        json.dump(boxes, f, indent=2)
    print(f"[✓] Built 2048x2048 Nautica-Chromia Atlases (incl. Visor tile & KabamNM) in {OUT_TEX_DIR}")


if __name__ == "__main__":
    main()

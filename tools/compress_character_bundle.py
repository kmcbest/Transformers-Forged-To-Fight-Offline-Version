import sys
import argparse
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import numpy as np
from PIL import Image
import UnityPy
from UnityPy.enums import TextureFormat
from UnityPy.streams import EndianBinaryReader


def choose_policy(tex_name: str, w: int, h: int, has_alpha: bool):
    """Return (max_size, target_fmt, keep_alpha) for a character texture.

    Strict Kabam-aligned channel-safety rules:
      - Albedo (_a): ETC_RGB4 (34) 4 bpp hardware compressed (correlated RGB colors).
      - RAOE (_RAOE): NEVER use ETC1/ETC_RGB4 (shared luminance causes severe R/G/B
        channel crosstalk between Roughness, AO, and Emission!). Always lossless RGB24.
      - Normal (_NM): Always lossless RGB24 (1024x1024 for main robot to preserve crisp
        metallic bevels, 512x512 for vehicle, 256x256 for weapons).
      - Alpha textures: ETC2_RGBA8 (47) only when alpha channel actually varies.
    """
    low = tex_name.lower()
    if has_alpha:
        return (1024, TextureFormat.ETC2_RGBA8, True)

    is_wpns = ("wpns" in low) or ("weapon" in low)
    is_veh = ("veh" in low) or ("_vh_" in low) or low.endswith("_vh") or ("tform_misc" in low and "main" not in low)

    if "_nm" in low or "normal" in low:
        if is_wpns:
            return (256, TextureFormat.RGB24, False)
        if is_veh:
            return (512, TextureFormat.RGB24, False)
        return (1024, TextureFormat.RGB24, False)

    # RAOE and standalone emission/roughness/metallic maps must NEVER use ETC1
    if "raoe" in low or low.endswith("_e") or low.endswith("_r") or low.endswith("_m"):
        if is_wpns:
            return (256, TextureFormat.RGB24, False)
        if "springer_gs_00" in low:
            return (1024, TextureFormat.RGB24, False)
        return (512, TextureFormat.RGB24, False)

    if is_wpns:
        return (512, TextureFormat.ETC_RGB4, False)

    if is_veh:
        return (1024, TextureFormat.ETC_RGB4, False)

    if "main" in low or "springer_gs_00_a" in low:
        return (2048, TextureFormat.ETC_RGB4, False)

    return (1024, TextureFormat.ETC_RGB4, False)


def brighten_silver_albedo(img: Image.Image) -> Image.Image:
    """Brighten dark gunmetal/grey silver armor pixels into crisp bright silver
    while preserving purple armor, gold accents, cyan eyes, and dark panel-line crevices.
    """
    arr = np.array(img.convert("RGB"), dtype=np.float32)
    mx = arr.max(axis=2)
    mn = arr.min(axis=2)
    sat = (mx - mn) / (mx + 1e-5)

    # Smooth feather mask for low-saturation silver/grey pixels:
    # - sat <= 0.22: weight 1.0; sat >= 0.34: weight 0.0 (protects purple/gold/cyan)
    w_sat = np.clip((0.34 - sat) / 0.12, 0.0, 1.0)
    # - mx <= 20: weight 0.0; mx >= 48: weight 1.0 (protects black crevices/panel seams)
    w_val = np.clip((mx - 20.0) / 28.0, 0.0, 1.0)
    w = (w_sat * w_val)[..., None]

    # Lift dark gunmetal (p50 ~77) to bright clean Cybertronian silver (p50 ~155)
    # using a smooth gamma + gain curve + subtle cool-silver tint
    norm = np.clip(arr / 255.0, 0.0, 1.0)
    lifted = np.power(norm, 0.62) * 1.15 + 0.06
    cool_tint = np.array([0.99, 1.00, 1.03], dtype=np.float32)
    lifted = np.clip(lifted * cool_tint * 255.0, 0.0, 255.0)

    out = arr * (1.0 - w) + lifted * w
    out_u8 = np.clip(np.round(out), 0, 255).astype(np.uint8)

    # Log before/after stats on silver pixels
    m = (sat < 0.28) & (mx > 30)
    if m.any():
        print(
            f"    [SilverLift] Albedo silver mean: {arr[m].mean():.1f} -> {out[m].mean():.1f}, "
            f"p50: {np.median(arr[m]):.1f} -> {np.median(out[m]):.1f}"
        )
    return Image.fromarray(out_u8, mode="RGB")


def smooth_silver_raoe(raoe_img: Image.Image, albedo_img: Image.Image) -> Image.Image:
    """Slightly unify blotchy roughness on silver armor regions so metallic reflections
    look smooth and cohesive rather than patchy/muddy.
    """
    r_arr = np.array(raoe_img.convert("RGB"), dtype=np.float32)
    a_resized = albedo_img.convert("RGB").resize(raoe_img.size, Image.Resampling.BILINEAR)
    a_arr = np.array(a_resized, dtype=np.float32)

    mx = a_arr.max(axis=2)
    mn = a_arr.min(axis=2)
    sat = (mx - mn) / (mx + 1e-5)
    w_sat = np.clip((0.30 - sat) / 0.10, 0.0, 1.0)
    w_val = np.clip((mx - 25.0) / 25.0, 0.0, 1.0)
    w = w_sat * w_val

    # Pull extreme roughness spikes on silver gently toward a sleek metallic sheen (~88)
    rough = r_arr[:, :, 0]
    target_rough = 88.0
    new_rough = rough * (1.0 - 0.35 * w) + target_rough * (0.35 * w)
    # Also ensure silver AO doesn't crush too dark in dim quest maps (floor gently at 238)
    ao = r_arr[:, :, 1]
    new_ao = np.maximum(ao, ao * (1.0 - w) + np.maximum(ao, 238.0) * w)

    r_arr[:, :, 0] = np.clip(new_rough, 0, 255)
    r_arr[:, :, 1] = np.clip(new_ao, 0, 255)
    return Image.fromarray(np.round(r_arr).astype(np.uint8), mode="RGB")


def compact_ress(env):
    """Compact .resS to keep only byte ranges actively referenced by live objects."""
    ress_key = None
    cab_name = None
    for k in env.file.files.keys():
        if k.lower().endswith(".ress"):
            ress_key = k
            cab_name = k[:-5]
            break
    if not ress_key:
        return

    ress_file = env.file.files[ress_key]
    old_bytes = ress_file.bytes if hasattr(ress_file, "bytes") else bytes(ress_file.save())
    new_chunks = bytearray()
    kept_refs = []

    for obj in env.objects:
        if obj.type.name not in ("Texture2D", "Mesh"):
            continue
        tt = obj.read_typetree()
        sd = tt.get("m_StreamData")
        if not isinstance(sd, dict):
            continue
        size = int(sd.get("size", 0) or 0)
        offset = int(sd.get("offset", 0) or 0)
        path = sd.get("path", "") or ""
        if size <= 0 or not path.lower().endswith(".ress"):
            continue

        while len(new_chunks) % 4 != 0:
            new_chunks.append(0)
        new_offset = len(new_chunks)
        new_chunks.extend(old_bytes[offset : offset + size])

        sd["offset"] = new_offset
        sd["path"] = f"archive:/{cab_name}/{cab_name}.resS"
        obj.save_typetree(tt)
        kept_refs.append((obj.type.name, tt.get("m_Name", ""), size))

    if len(new_chunks) == 0:
        del env.file.files[ress_key]
    else:
        new_reader = EndianBinaryReader(bytes(new_chunks))
        new_reader.flags = getattr(ress_file, "flags", 0)
        env.file.files[ress_key] = new_reader

    print(
        f"  [Compact .resS] {len(old_bytes)/1048576:.2f} MB -> "
        f"{len(new_chunks)/1048576:.2f} MB (kept {len(kept_refs)} live refs: "
        f"{', '.join(f'{n}({s//1024}KB)' for _, n, s in kept_refs)})"
    )


def compress_bundle(src_path: Path, dst_path: Path, brighten_silver: bool = False):
    before_mb = src_path.stat().st_size / 1048576.0
    print("=" * 72)
    print(f"Compressing: {src_path.name} ({before_mb:.2f} MB) -> {dst_path.name}")
    env = UnityPy.load(str(src_path))

    # Pre-grab original main albedo if needed for RAOE silver masking
    orig_main_albedo = None
    if brighten_silver:
        for obj in env.objects:
            if obj.type.name == "Texture2D":
                t = obj.read()
                if "main_a" in t.m_Name.lower():
                    orig_main_albedo = t.image.copy()
                    break

    for obj in env.objects:
        if obj.type.name != "Texture2D":
            continue
        t = obj.read()
        fmt = TextureFormat(t.m_TextureFormat)
        w, h = t.m_Width, t.m_Height

        if max(w, h) <= 128 or fmt not in (TextureFormat.RGBA32, TextureFormat.RGB24, TextureFormat.ARGB32):
            print(f"  [Skip] {t.m_Name:34s} {w:4d}x{h:<4d} {fmt.name}")
            continue

        img = t.image
        has_alpha = False
        if img.mode == "RGBA":
            a_min, _ = img.getchannel("A").getextrema()
            has_alpha = a_min < 250

        low = t.m_Name.lower()
        if brighten_silver and "main_a" in low:
            img = brighten_silver_albedo(img)
        elif brighten_silver and "main" in low and "raoe" in low and orig_main_albedo is not None:
            img = smooth_silver_raoe(img, orig_main_albedo)

        max_size, target_fmt, keep_alpha = choose_policy(t.m_Name, w, h, has_alpha)

        if max(w, h) > max_size:
            scale = max_size / float(max(w, h))
            nw = max(4, int(round(w * scale / 4.0)) * 4)
            nh = max(4, int(round(h * scale / 4.0)) * 4)
            if "raoe" in low:
                # Preserve crisp zero-bleed emission mask (B channel) across tight Smart-UV gutters
                rgb = img.convert("RGB")
                r_ch, g_ch, b_ch = rgb.split()
                r_ch = r_ch.resize((nw, nh), Image.Resampling.LANCZOS)
                g_ch = g_ch.resize((nw, nh), Image.Resampling.LANCZOS)
                b_ch = b_ch.resize((nw, nh), Image.Resampling.BILINEAR if "springer_gs_00" in low else Image.Resampling.NEAREST)
                img = Image.merge("RGB", (r_ch, g_ch, b_ch))
            else:
                img = img.resize((nw, nh), Image.Resampling.LANCZOS)
        else:
            nw, nh = w, h

        img = img.convert("RGBA") if keep_alpha else img.convert("RGB")

        t.m_StreamData.offset = 0
        t.m_StreamData.size = 0
        t.m_StreamData.path = ""
        t.set_image(img, target_format=target_fmt, mipmap_count=1)
        t.save()

        new_len = len(t.image_data) if t.image_data else 0
        print(
            f"  [Comp] {t.m_Name:34s} {w:4d}x{h:<4d} {fmt.name:8s} -> "
            f"{nw:4d}x{nh:<4d} {target_fmt.name:10s} ({new_len/1048576:.2f} MB raw)"
        )

    compact_ress(env)

    out_bytes = env.file.save(packer="lz4")
    dst_path.write_bytes(out_bytes)
    after_mb = dst_path.stat().st_size / 1048576.0
    ratio = (1.0 - after_mb / before_mb) * 100.0
    print(f"  => Saved {dst_path.name}: {before_mb:.2f} MB -> {after_mb:.2f} MB (-{ratio:.1f}%)")


def main():
    parser = argparse.ArgumentParser(description="Compress character AssetBundles (Plan 1 + Plan 2).")
    parser.add_argument("src", help="Input .assetbundle path")
    parser.add_argument("dst", nargs="?", help="Output .assetbundle path (defaults to in-place)")
    parser.add_argument("--brighten-silver", action="store_true", help="Brighten dark gunmetal silver & smooth silver roughness")
    args = parser.parse_args()
    src = Path(args.src)
    dst = Path(args.dst) if args.dst else src
    compress_bundle(src, dst, brighten_silver=args.brighten_silver)


if __name__ == "__main__":
    main()

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import shutil
from pathlib import Path
import UnityPy

BUNDLE = Path(r"E:\Agent\TFTF-blender\assets_redeco\toxitron_gs.assetbundle")
AXE_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan\axe_inspect")
UNITY_B = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Toxitron\SchemeB")

env = UnityPy.load(str(BUNDLE))
bf = list(env.files.values())[0]
print("Bundle subfiles:", list(bf.files.keys()))

for obj in env.objects:
    if obj.type.name == "AssetBundle":
        tt = obj.read_typetree()
        print("AB Name:", tt.get("m_Name"))
        for k, v in tt.get("m_Container", []):
            if "toxitron" in k.lower() or "prefab" in k.lower():
                print("  Container:", k)
    elif obj.type.name == "Mesh":
        tt = obj.read_typetree()
        if tt.get("m_Name") in ("cha_nemesisprime_gs_voyager2015_00", "cha_nemesisprime_gs_voyager2015_wpns_axe"):
            print(f"Mesh {tt['m_Name']}: verts={tt['m_VertexData']['m_VertexCount']}, submeshes={len(tt['m_SubMeshes'])}")
    elif obj.type.name == "Texture2D":
        d = obj.read()
        import numpy as np
        arr = np.array(d.image.convert("RGB"))
        means = tuple(round(float(arr[:, :, c].mean()), 1) for c in range(3))
        print(f"Tex {d.m_Name}: size=({d.m_Width}x{d.m_Height}), fmt={d.m_TextureFormat}, stream_size={d.m_StreamData.size}, meanRGB={means}")
        if d.m_Name == "main_tform_misc_RAOE":
            assert d.m_TextureFormat == 3, f"main_tform_misc_RAOE must be RGB24 (3), got {d.m_TextureFormat}"
            assert means[1] >= 150.0, f"FATAL: main_tform_misc_RAOE G(AO) too dark ({means[1]} < 150) — causes pitch-black body!"
        elif d.m_Name == "wpns_RAOE":
            assert d.m_TextureFormat == 3, f"wpns_RAOE must be RGB24 (3), got {d.m_TextureFormat}"
            assert means[1] >= 180.0, f"FATAL: wpns_RAOE G(AO) too dark ({means[1]} < 180)!"
            assert means[2] <= 20.0, f"FATAL: wpns_RAOE B(Emissive) flooded ({means[2]} > 20) — causes blinding neon-yellow axe!"
    elif obj.type.name == "SkinnedMeshRenderer":
        tt = obj.read_typetree()
        if tt.get("m_Mesh", {}).get("m_PathID") == -8782230591020140175:
            rb_pid = tt.get("m_RootBone", {}).get("m_PathID")
            print(f"Axe SMR({obj.path_id}): m_Enabled={tt.get('m_Enabled')}, RootBone={rb_pid}")
            for o2 in env.objects:
                if o2.path_id == rb_pid:
                    tr_tt = o2.read_typetree()
                    lp = tr_tt["m_LocalPosition"]
                    print(f"  Axe COG localPosition = ({lp['x']:.4f}, {lp['y']:.4f}, {lp['z']:.4f})")
                    assert lp["y"] >= 4.0, f"FATAL: Axe COG localPosition.y={lp['y']} not shifted to lower handle grip!"

# Check nemesis_axe.obj bounds & copy axe assets to Unity SchemeB for visual preview
axe_obj = AXE_DIR / "nemesis_axe.obj"
xs, ys, zs = [], [], []
for line in axe_obj.read_text(encoding="utf-8").splitlines():
    if line.startswith("v "):
        _, x, y, z = line.split()
        xs.append(float(x)); ys.append(float(y)); zs.append(float(z))
print(f"\nAxe OBJ bounds: X=[{min(xs):.2f}, {max(xs):.2f}], Y=[{min(ys):.2f}, {max(ys):.2f}], Z=[{min(zs):.2f}, {max(zs):.2f}]")

shutil.copy2(axe_obj, UNITY_B / "nemesis_axe.obj")
shutil.copy2(AXE_DIR / "cha_toxitron_wpns_a.png", UNITY_B / "cha_toxitron_wpns_a.png")
shutil.copy2(AXE_DIR / "wpns_NM.png", UNITY_B / "wpns_NM.png")
# Build bright orange emission map from wpns_RAOE.B * cha_toxitron_wpns_a for Unity Standard Shader preview
import numpy as np
from PIL import Image
wpn_a = np.array(Image.open(AXE_DIR / "cha_toxitron_wpns_a.png").convert("RGB"), dtype=np.float32)
wpn_r = np.array(Image.open(AXE_DIR / "cha_toxitron_wpns_RAOE.png").convert("RGBA").resize((wpn_a.shape[1], wpn_a.shape[0]), Image.Resampling.BILINEAR), dtype=np.float32)
mask = (wpn_r[:, :, 2] / 255.0) ** 2  # Exact TFTF B^2 shader law!
emis = np.zeros_like(wpn_a)
emis[:, :, 0] = np.clip(wpn_a[:, :, 0] * mask * 1.4, 0, 255)
emis[:, :, 1] = np.clip(wpn_a[:, :, 1] * mask * 1.1, 0, 255)
emis[:, :, 2] = np.clip(wpn_a[:, :, 2] * mask * 0.5, 0, 255)
Image.fromarray(emis.astype(np.uint8)).save(UNITY_B / "cha_toxitron_wpns_emission.png")
print("[OK] Copied axe OBJ + orange textures + B^2 emission map to Unity SchemeB")

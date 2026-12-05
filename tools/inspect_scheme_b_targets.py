import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import UnityPy

APK_PATH = Path(r"E:\Agent\TFTF-blender\com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk")
BUNDLE_ENTRY = "assets/assetpack/nemesisprime_gs_voyager2015_odr/nemesisprime_gs_voyager2015.assetbundle"
WORK_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan")

# 1. Inspect official eye mask in cha_nemesisprime_gs_voyager2015_main_a.png (top-left 0..300)
nem_img = Image.open(WORK_DIR / "cha_nemesisprime_gs_voyager2015_main_a.png").convert("RGB")
nem_arr = np.array(nem_img, dtype=np.float32)

# Official Nemesis Prime eye is dark black with crimson rim inside white/light-grey eye surround around X=[30..90], Y=[140..185]
H, W, _ = nem_arr.shape
yy, xx = np.mgrid[0:H, 0:W]
eye_roi = (xx >= 25) & (xx <= 95) & (yy >= 135) & (yy <= 185)
# In crop_head.png earlier, the eye interior is very dark (R<60, G<35, B<35) surrounded by a thin dark-red border (R>G+15) inside white socket (R>180, G>180, B>180)
lum = 0.299 * nem_arr[:, :, 0] + 0.587 * nem_arr[:, :, 1] + 0.114 * nem_arr[:, :, 2]
is_eye_core = eye_roi & (lum < 95)
ey, ex = np.where(is_eye_core)
print(f"[Eye Core] Pixels={len(ey)}, X=[{ex.min()}, {ex.max()}], Y=[{ey.min()}, {ey.max()}]")

# Also check the red-stained eye band in our baked Toxitron texture
tox_img = Image.open(WORK_DIR / "baked_cha_toxitron_main_a.png").convert("RGB")
tox_arr = np.array(tox_img, dtype=np.float32)
# Sample faceplate color around X=[20..110], Y=[195..255]
fp_patch = tox_arr[195:255, 20:100, :]
fp_med = np.median(fp_patch.reshape(-1, 3), axis=0)
print(f"[Toxitron Faceplate Median RGB]: ({fp_med[0]:.1f}, {fp_med[1]:.1f}, {fp_med[2]:.1f})")

# Check red pixels in eye band (X=[0..120], Y=[125..195])
band_roi = (xx >= 0) & (xx <= 130) & (yy >= 120) & (yy <= 195)
is_red_stain = band_roi & (tox_arr[:, :, 0] > tox_arr[:, :, 1] + 20) & (tox_arr[:, :, 0] > tox_arr[:, :, 2] + 15)
ry, rx = np.where(is_red_stain)
print(f"[Red Stain in Eye Band] Pixels={len(ry)}, X=[{rx.min()}, {rx.max()}], Y=[{ry.min()}, {ry.max()}]")

# 2. Check UV occupancy of BOTH robot 00 (SubMesh 0 = mat_main) and vehicle 01 (SubMesh 1 = mat_main)
occ = Image.new("L", (1024, 1024), 0)
draw = ImageDraw.Draw(occ)

with zipfile.ZipFile(APK_PATH, "r") as z:
    bdata = z.read(BUNDLE_ENTRY)
env = UnityPy.load(bdata)

for obj in env.objects:
    if obj.type.name == "Mesh":
        tree = obj.read_typetree()
        mname = tree.get("m_Name", "")
        if mname in ("cha_nemesisprime_gs_voyager2015_00", "cha_nemesisprime_gs_voyager2015_01"):
            m = obj.read()
            raw = m.export()
            uvs = []
            faces = []
            for line in raw.splitlines():
                if line.startswith("vt "):
                    p = line.split()
                    uvs.append((float(p[1]), float(p[2])))
                elif line.startswith("f "):
                    idxs = [int(tok.split("/")[1]) - 1 for tok in line.split()[1:]]
                    faces.append(idxs)
            submeshes = tree.get("m_SubMeshes", [])
            # For 00: SubMesh 0 is mat_main; For 01: SubMesh 1 is mat_main (from our earlier inspect_nemesis_hierarchy!)
            target_sm_idx = 0 if mname.endswith("_00") else 1
            sm = submeshes[target_sm_idx]
            bpi = 4 if tree.get("m_IndexFormat", 0) == 1 else 2
            s_tri = (sm.get("firstByte", 0) // bpi) // 3
            n_tri = sm.get("indexCount", 0) // 3
            print(f"[Occupancy] {mname} SubMesh {target_sm_idx}: {n_tri} tris")
            for f in faces[s_tri:s_tri + n_tri]:
                pts = [(int(round(uvs[i][0] * 1023)), int(round((1.0 - uvs[i][1]) * 1023))) for i in f]
                draw.polygon(pts, fill=255)

occ_arr = np.array(occ) > 0
free_pct = 100.0 * (1.0 - occ_arr.mean())
print(f"[UV Occupancy] Free space in 1024x1024 main_a: {free_pct:.1f}%")

# Search for largest empty rectangle >= 110x135 (window is ~92x117 + margin)
# Use integral image to find any completely empty 112x136 block
integ = np.pad(occ_arr.astype(np.int32), ((1, 0), (1, 0))).cumsum(axis=0).cumsum(axis=1)
bh, bw = 136, 112
block_sum = integ[bh:, bw:] - integ[:-bh, bw:] - integ[bh:, :-bw] + integ[:-bh, :-bw]
free_spots = np.argwhere(block_sum == 0)
print(f"[Empty 112x136 Spots] Found {len(free_spots)} positions")
if len(free_spots) > 0:
    y0, x0 = free_spots[len(free_spots) // 2]
    print(f"  Sample free spot: X=[{x0}, {x0 + bw}], Y=[{y0}, {y0 + bh}]")
else:
    # Try smaller 100x124
    bh2, bw2 = 124, 100
    bs2 = integ[bh2:, bw2:] - integ[:-bh2, bw2:] - integ[bh2:, :-bw2] + integ[:-bh2, :-bw2]
    fs2 = np.argwhere(bs2 == 0)
    print(f"[Empty 100x124 Spots] Found {len(fs2)} positions")
    if len(fs2) > 0:
        y0, x0 = fs2[len(fs2) // 2]
        print(f"  Sample free spot: X=[{x0}, {x0 + bw2}], Y=[{y0}, {y0 + bh2}]")

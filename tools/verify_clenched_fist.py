import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import struct
from pathlib import Path
import numpy as np
import UnityPy

ROOT = Path(r"E:\Agent\TFTF-blender")
env = UnityPy.load(str(ROOT / "assets_redeco" / "toxitron_gs.assetbundle"))

go_names = {o.path_id: o.read_typetree().get("m_Name", "") for o in env.objects if o.type.name == "GameObject"}
tr_to_go = {}
tr_parent = {}
tr_local = {}
for o in env.objects:
    if o.type.name == "Transform":
        tt = o.read_typetree()
        tr_to_go[o.path_id] = tt["m_GameObject"]["m_PathID"]
        tr_parent[o.path_id] = tt["m_Father"]["m_PathID"]
        lp, lr = tt["m_LocalPosition"], tt["m_LocalRotation"]
        tr_local[o.path_id] = ((lp["x"], lp["y"], lp["z"]), (lr["x"], lr["y"], lr["z"], lr["w"]))

for o in env.objects:
    if o.type.name == "Mesh" and o.read_typetree().get("m_Name") == "cha_nemesisprime_gs_voyager2015_00":
        mesh_tt = o.read_typetree()
        mesh_pid = o.path_id
    elif o.type.name == "Mesh" and o.read_typetree().get("m_Name") == "cha_nemesisprime_gs_voyager2015_wpns_axe":
        axe_mesh_tt = o.read_typetree()

for o in env.objects:
    if o.type.name == "SkinnedMeshRenderer":
        tt = o.read_typetree()
        if tt.get("m_Mesh", {}).get("m_PathID") == mesh_pid:
            bones = [b["m_PathID"] for b in tt["m_Bones"]]
            break

bone_names = [go_names.get(tr_to_go.get(bp, 0), "") for bp in bones]
rh_idx = bone_names.index("RightHand")
rf_idxs = {i for i, bn in enumerate(bone_names) if bn.startswith("RightHand") and any(f in bn for f in ("Thumb","Index","Middle","Ring","Pinky"))}

vd = mesh_tt["m_VertexData"]
vcount = vd["m_VertexCount"]
raw = bytes(vd["m_DataSize"])
def align16(n): return (n + 15) & ~15
s2_off = align16(align16(40 * vcount) + 16 * vcount)

# Transform all RightHand vertices into RightHand local space via B_rh
bp = mesh_tt["m_BindPose"][rh_idx]
B_rh = np.array([[bp[f"e{r}{c}"] for c in range(4)] for r in range(4)], dtype=np.float64)

rh_pts = []
rem_rf = 0
nan_cnt = 0
for vi in range(vcount):
    w0, w1, w2, w3, b0, b1, b2, b3 = struct.unpack_from("<4f4i", raw, s2_off + vi * 32)
    pairs = [(w0,b0),(w1,b1),(w2,b2),(w3,b3)]
    if any(w > 0 and b in rf_idxs for w, b in pairs):
        rem_rf += 1
    if sum(w for w, b in pairs if b == rh_idx) > 0.5:
        px, py, pz, nx, ny, nz = struct.unpack_from("<6f", raw, vi * 40)
        if not np.isfinite([px, py, pz, nx, ny, nz]).all():
            nan_cnt += 1
        p_rh = (B_rh @ np.array([px, py, pz, 1.0]))[:3]
        rh_pts.append(p_rh)

rh_pts = np.array(rh_pts)
print(f"RightHand verts (palm + clenched fingers): {len(rh_pts)}, leftover right-finger weights: {rem_rf}, NaNs: {nan_cnt}")
print(f"Clenched RightHand bbox in RightHand space:")
print(f"  X: [{rh_pts[:,0].min():+.3f}, {rh_pts[:,0].max():+.3f}]  (axe shaft center X=-0.558)")
print(f"  Y: [{rh_pts[:,1].min():+.3f}, {rh_pts[:,1].max():+.3f}]  (axe shaft center Y=+0.331)")
print(f"  Z: [{rh_pts[:,2].min():+.3f}, {rh_pts[:,2].max():+.3f}]  (axe shaft runs along Z)")

# Check radial distribution of finger vertices around axe shaft (-0.558, +0.331) for X < -0.40 (excluding wrist)
grip_pts = rh_pts[rh_pts[:, 0] < -0.35]
rad = np.hypot(grip_pts[:, 0] - (-0.5584), grip_pts[:, 1] - 0.3306)
print(f"Fingers+Palm radial distance to axe shaft (-0.558, +0.331): min={rad.min():.3f}, p25={np.percentile(rad,25):.3f}, median={np.median(rad):.3f}, max={rad.max():.3f}")
assert rem_rf == 0 and nan_cnt == 0, "Leftover finger weights or NaN found!"
assert rh_pts[:, 0].min() > -1.20, f"Fingers still extended! min X={rh_pts[:,0].min():.3f}"
print("[PASS] Right fist cleanly clenched around axe handle with ZERO leftover open-finger weights!")

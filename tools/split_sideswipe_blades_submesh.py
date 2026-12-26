import sys
import os
import shutil
import struct
from collections import defaultdict
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import UnityPy

BUNDLE_PATH = r"E:\Agent\TFTF-upstream\assets_custom\bundles\sideswipe_cin_rotf.assetbundle"
BACKUP_PATH = r"C:\Users\Xiangli496\.gemini\antigravity\brain\7a7a313c-fd15-4f04-96a0-b7f0829b8742\scratch\sideswipe_cin_rotf.assetbundle.bak"

# Verified left & right arm blade island bounding signatures (symmetric pairs):
# 1) Back blade half:  tris=72, |X| in [1.35, 2.25], Y in [1.25, 5.40], Z in [-0.35, 0.35]
# 2) Front blade half: tris=72, |X| in [1.35, 2.25], Y in [1.25, 5.40], Z in [0.35, 1.02]
# 3) Center spine:     tris=32, |X| in [1.65, 2.15], Y in [3.15, 5.10], Z in [0.27, 0.38]
# 4) Center pivot pin: tris=32, |X| in [1.74, 1.92], Y in [4.68, 4.92], Z in [0.25, 0.44]
def is_blade_island(cnt, x0, x1, y0, y1, z0, z1):
    ax0, ax1 = min(abs(x0), abs(x1)), max(abs(x0), abs(x1))
    if cnt == 72 and 1.30 <= ax0 <= 1.45 and 2.15 <= ax1 <= 2.28 and 1.20 <= y0 <= 1.35 and 5.25 <= y1 <= 5.45:
        return True
    if cnt == 32 and 1.63 <= ax0 <= 1.73 and 2.06 <= ax1 <= 2.16 and 3.10 <= y0 <= 3.25 and 5.00 <= y1 <= 5.15:
        return True
    if cnt == 32 and 1.72 <= ax0 <= 1.80 and 1.86 <= ax1 <= 1.94 and 4.65 <= y0 <= 4.76 and 4.85 <= y1 <= 4.95:
        return True
    return False

if not os.path.exists(BACKUP_PATH):
    shutil.copy2(BUNDLE_PATH, BACKUP_PATH)
    print("Backed up original bundle to:", BACKUP_PATH)

env = UnityPy.load(BUNDLE_PATH)
target_mesh_path_id = None
mesh_obj = None

for o in env.objects:
    if o.type.name == "Mesh":
        m = o.read()
        if m.m_Name == "cha_sideswipe_cin_rotf_00":
            mesh_obj = o
            target_mesh_path_id = o.path_id
            break

assert mesh_obj is not None, "cha_sideswipe_cin_rotf_00 mesh not found!"
m = mesh_obj.read()
tr = mesh_obj.read_typetree()

if len(tr["m_SubMeshes"]) >= 3:
    if not tr.get("m_IsReadable", False):
        tr["m_IsReadable"] = True
        mesh_obj.save_typetree(tr)
        data = env.file.save(packer="lz4")
        with open(BUNDLE_PATH, "wb") as f:
            f.write(data)
        print("Enabled m_IsReadable=True on already-split mesh and saved with packer='lz4'.")
    else:
        print("Already split into", len(tr["m_SubMeshes"]), "submeshes with m_IsReadable=True! Exiting.")
    sys.exit(0)

obj_str = m.export()
verts = []
for line in obj_str.splitlines():
    if line.startswith("v "):
        p = line.split()
        verts.append((float(p[1]), float(p[2]), float(p[3])))

ib = bytes(tr["m_IndexBuffer"])
idx_fmt = tr.get("m_IndexFormat", 0)
assert idx_fmt == 0, f"Unexpected index format: {idx_fmt}"

sm0 = tr["m_SubMeshes"][0]
sm1 = tr["m_SubMeshes"][1]
sm0_bytes = ib[sm0["firstByte"] : sm0["firstByte"] + sm0["indexCount"] * 2]
sm1_indices = [struct.unpack_from("<H", ib, sm1["firstByte"] + i * 2)[0] for i in range(sm1["indexCount"])]

# Weld by rounded position
pos_to_id = {}
v_to_pid = {}
for vi in set(sm1_indices):
    x, y, z = verts[vi]
    key = (round(x, 3), round(y, 3), round(z, 3))
    if key not in pos_to_id:
        pos_to_id[key] = len(pos_to_id)
    v_to_pid[vi] = pos_to_id[key]

parent = list(range(len(pos_to_id)))
def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[ra] = rb

tris = []
for i in range(0, len(sm1_indices), 3):
    a, b, c = sm1_indices[i], sm1_indices[i+1], sm1_indices[i+2]
    union(v_to_pid[a], v_to_pid[b])
    union(v_to_pid[b], v_to_pid[c])
    tris.append((a, b, c))

comp_tris = defaultdict(list)
for ti, (a, b, c) in enumerate(tris):
    comp_tris[find(v_to_pid[a])].append(ti)

blade_tri_set = set()
matched_islands = 0
for cid, tlist in comp_tris.items():
    xs, ys, zs = [], [], []
    for ti in tlist:
        for vi in tris[ti]:
            x, y, z = verts[vi]
            xs.append(x); ys.append(y); zs.append(z)
    x0, x1, y0, y1, z0, z1 = min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)
    if is_blade_island(len(tlist), x0, x1, y0, y1, z0, z1):
        matched_islands += 1
        print(f"  [BLADE ISLAND] cid={cid} tris={len(tlist)} X=[{x0:.2f},{x1:.2f}] Y=[{y0:.2f},{y1:.2f}] Z=[{z0:.2f},{z1:.2f}]")
        blade_tri_set.update(tlist)

assert matched_islands == 8, f"Expected 8 symmetric blade islands (4 left + 4 right), got {matched_islands}!"
assert len(blade_tri_set) == 416, f"Expected 416 blade tris, got {len(blade_tri_set)}!"

body_indices = []
blade_indices = []
for ti, (a, b, c) in enumerate(tris):
    if ti in blade_tri_set:
        blade_indices.extend((a, b, c))
    else:
        body_indices.extend((a, b, c))

def calc_aabb(idxs):
    xs = [verts[i][0] for i in idxs]
    ys = [verts[i][1] for i in idxs]
    zs = [verts[i][2] for i in idxs]
    cx, cy, cz = (min(xs)+max(xs))/2.0, (min(ys)+max(ys))/2.0, (min(zs)+max(zs))/2.0
    ex, ey, ez = (max(xs)-min(xs))/2.0, (max(ys)-min(ys))/2.0, (max(zs)-min(zs))/2.0
    return {
        "m_Center": {"x": cx, "y": cy, "z": cz},
        "m_Extent": {"x": ex, "y": ey, "z": ez},
    }

new_sm1_first_byte = len(sm0_bytes)
new_sm1 = {
    "firstByte": new_sm1_first_byte,
    "indexCount": len(body_indices),
    "topology": 0,
    "baseVertex": 0,
    "firstVertex": min(body_indices),
    "vertexCount": max(body_indices) - min(body_indices) + 1,
    "localAABB": calc_aabb(body_indices),
}

new_sm2_first_byte = new_sm1_first_byte + len(body_indices) * 2
new_sm2 = {
    "firstByte": new_sm2_first_byte,
    "indexCount": len(blade_indices),
    "topology": 0,
    "baseVertex": 0,
    "firstVertex": min(blade_indices),
    "vertexCount": max(blade_indices) - min(blade_indices) + 1,
    "localAABB": calc_aabb(blade_indices),
}

new_ib = sm0_bytes + struct.pack(f"<{len(body_indices)}H", *body_indices) + struct.pack(f"<{len(blade_indices)}H", *blade_indices)
assert len(new_ib) == len(ib), f"IndexBuffer length mismatch: {len(new_ib)} vs {len(ib)}"

tr["m_SubMeshes"] = [sm0, new_sm1, new_sm2]
tr["m_IndexBuffer"] = list(new_ib)
tr["m_IsReadable"] = True
mesh_obj.save_typetree(tr)
print(f"Updated Mesh cha_sideswipe_cin_rotf_00: SubMesh 1={len(body_indices)//3} tris, SubMesh 2={len(blade_indices)//3} tris")

# Update all SkinnedMeshRenderers referencing this mesh so m_Materials has 3 slots
smr_updated = 0
for o in env.objects:
    if o.type.name == "SkinnedMeshRenderer":
        str_tree = o.read_typetree()
        if str_tree.get("m_Mesh", {}).get("m_PathID", 0) == target_mesh_path_id:
            mats = str_tree.get("m_Materials", [])
            if len(mats) == 2:
                mats.append(dict(mats[1]))
                str_tree["m_Materials"] = mats
                o.save_typetree(str_tree)
                smr_updated += 1
print(f"Updated {smr_updated} SkinnedMeshRenderer(s) to 3 material slots.")
assert smr_updated >= 1, "No SkinnedMeshRenderer updated!"

# Save bundle with LZ4 compression
data = env.file.save(packer="lz4")
with open(BUNDLE_PATH, "wb") as f:
    f.write(data)
print(f"Saved {BUNDLE_PATH} ({len(data)/1024/1024:.2f} MB) with packer='lz4'")

# Re-open and verify
env2 = UnityPy.load(BUNDLE_PATH)
for o in env2.objects:
    if o.type.name == "Mesh" and o.read().m_Name == "cha_sideswipe_cin_rotf_00":
        t2 = o.read_typetree()
        print("VERIFY Mesh submeshes:", len(t2["m_SubMeshes"]), [s["indexCount"]//3 for s in t2["m_SubMeshes"]], "platform:", getattr(o.assets_file, "target_platform", "?"))
    elif o.type.name == "SkinnedMeshRenderer":
        t2 = o.read_typetree()
        if t2.get("m_Mesh", {}).get("m_PathID", 0) == target_mesh_path_id:
            print("VERIFY SMR m_Materials count:", len(t2["m_Materials"]))

import json
import sys
from pathlib import Path
import numpy as np
import UnityPy
from UnityPy.helpers.MeshHelper import MeshHandler

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

CHROMIA_BUNDLE = Path(r"E:\Agent\TFTF-blender\assets_netflix\chromia_gs_kabam.assetbundle")
TOOLS_DIR = Path(r"E:\Agent\TFTF-blender\tools\nautica")
DONOR_DIR = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\donor_chromia")
TOOLS_DIR.mkdir(parents=True, exist_ok=True)
DONOR_DIR.mkdir(parents=True, exist_ok=True)

env = UnityPy.load(str(CHROMIA_BUNDLE))

# Find robot SMR (cha_chromia_gs_kabam_00_mesh, 63 bones) and vehicle SMR (cha_chromia_gs_kabam_01, 26 bones)
robot_smr, robot_mesh = None, None
veh_smr, veh_mesh = None, None
for o in env.objects:
    if o.type.name == "SkinnedMeshRenderer":
        smr = o.read()
        if not smr.m_Mesh.path_id:
            continue
        mesh = smr.m_Mesh.read()
        if mesh.m_Name == "cha_chromia_gs_kabam_00_mesh" and robot_smr is None:
            robot_smr, robot_mesh = smr, mesh
        elif mesh.m_Name == "cha_chromia_gs_kabam_01" and veh_smr is None:
            veh_smr, veh_mesh = smr, mesh

assert robot_smr is not None, "Chromia robot SMR (cha_chromia_gs_kabam_00_mesh) not found!"
print(f"Found Chromia robot SMR: {robot_mesh.m_Name}, bones={len(robot_smr.m_Bones)}, mats={len(robot_smr.m_Materials)}")

# Inspect Chromia's 2 materials!
for mi, mptr in enumerate(robot_smr.m_Materials):
    if mptr.path_id:
        mat = mptr.read()
        try:
            sh_name = mat.m_Shader.read().m_Name if mat.m_Shader.path_id else "None"
        except Exception:
            sh_name = f"external({mat.m_Shader.path_id})"
        print(f"  Mat[{mi}] name='{mat.m_Name}' shader='{sh_name}'")
        for tname, tenv in mat.m_SavedProperties.m_TexEnvs:
            tn = tenv.m_Texture.read().m_Name if tenv.m_Texture.path_id else None
            if tn:
                print(f"    tex {tname}: '{tn}'")

def extract_bindposes(smr, mesh):
    bones = []
    for i, bptr in enumerate(smr.m_Bones):
        tr = bptr.read()
        go = tr.m_GameObject.read()
        bp = mesh.m_BindPose[i]
        M = np.array([
            [bp.e00, bp.e01, bp.e02, bp.e03],
            [bp.e10, bp.e11, bp.e12, bp.e13],
            [bp.e20, bp.e21, bp.e22, bp.e23],
            [bp.e30, bp.e31, bp.e32, bp.e33],
        ], dtype=np.float64)
        Minv = np.linalg.inv(M)
        pos = Minv[:3, 3].tolist()
        parent_name = None
        if tr.m_Father.path_id:
            parent_name = tr.m_Father.read().m_GameObject.read().m_Name
        bones.append({
            "index": i,
            "name": go.m_Name,
            "parent": parent_name,
            "unity_pos": [round(x, 5) for x in pos],
            "blender_pos": [round(pos[0], 5), round(pos[2], 5), round(pos[1], 5)],
            "bindpose": M.tolist(),
        })
    return bones

robot_bones = extract_bindposes(robot_smr, robot_mesh)
veh_bones = extract_bindposes(veh_smr, veh_mesh) if veh_smr else []

with open(TOOLS_DIR / "chromia_authoritative_bindposes.json", "w", encoding="utf-8") as f:
    json.dump({"robot": robot_bones, "vehicle": veh_bones}, f, indent=2)
print(f"Saved authoritative Chromia bindposes: robot={len(robot_bones)}, vehicle={len(veh_bones)}")

# Extract Chromia's native Left & Right 5-finger articulated hands!
bone_names = [b["name"] for b in robot_bones]
mh = MeshHandler(robot_mesh)
mh.process()

vcount = mh.m_VertexCount
verts = mh.m_Vertices
uvs = mh.m_UV0
b_idx = mh.m_BoneIndices
b_wgt = mh.m_BoneWeights
sub_tris = mh.get_triangles()

# Flatten all submesh triangles
all_tris = []
for st in sub_tris:
    if len(st) > 0 and isinstance(st[0], (list, tuple)):
        for t in st:
            all_tris.append((int(t[0]), int(t[1]), int(t[2])))
    else:
        for k in range(0, len(st), 3):
            all_tris.append((int(st[k]), int(st[k+1]), int(st[k+2])))

weights = []
for vi in range(vcount):
    wl = []
    for bi, wt in zip(b_idx[vi], b_wgt[vi]):
        bi, wt = int(bi), float(wt)
        if wt > 1e-4 and 0 <= bi < len(bone_names):
            wl.append((bone_names[bi], wt))
    weights.append(wl)

def extract_hand(side_prefix):
    hand_v_set = set()
    for vi, wl in enumerate(weights):
        hand_w = sum(wt for bn, wt in wl if bn.startswith(f"{side_prefix}Hand"))
        if hand_w >= 0.45:
            hand_v_set.add(vi)
    # Keep triangles where at least 2 vertices belong to hand
    kept_tris = [t for t in all_tris if sum(1 for vi in t if vi in hand_v_set) >= 2]
    used_vs = sorted({vi for t in kept_tris for vi in t})
    remap = {old: new for new, old in enumerate(used_vs)}
    out_verts = []
    out_uvs = []
    out_weights = []
    for old in used_vs:
        vx, vy, vz = verts[old][0], verts[old][1], verts[old][2]
        # Unity (x, y, z) -> Blender (x, z, y)
        out_verts.append([round(float(vx), 5), round(float(vz), 5), round(float(vy), 5)])
        out_uvs.append([round(float(uvs[old][0]), 5), round(float(uvs[old][1]), 5)])
        out_weights.append(weights[old])
    out_tris = [[remap[a], remap[b], remap[c]] for a, b, c in kept_tris]
    print(f"  Chromia {side_prefix}Hand: verts={len(out_verts)}, tris={len(out_tris)}")
    return {"verts": out_verts, "uvs": out_uvs, "weights": out_weights, "tris": out_tris}

hands_data = {
    "bindposes": {b["name"]: {"unity_pos": b["unity_pos"], "blender_pos": b["blender_pos"]}
                  for b in robot_bones if "Hand" in b["name"] or "ForeArm" in b["name"]},
    "left": extract_hand("Left"),
    "right": extract_hand("Right"),
}
with open(DONOR_DIR / "chromia_hands_extracted.json", "w", encoding="utf-8") as f:
    json.dump(hands_data, f)
print(f"Saved Chromia hands to {DONOR_DIR / 'chromia_hands_extracted.json'}")

# Also save Chromia main textures for reference
for o in env.objects:
    if o.type.name == "Texture2D":
        t = o.read()
        if any(k in t.m_Name.lower() for k in ("chromia", "main_nm", "raoe")):
            img = t.image.convert("RGBA")
            img.save(DONOR_DIR / f"{t.m_Name}.png")
            print(f"  Saved donor tex: {t.m_Name}.png ({img.size})")

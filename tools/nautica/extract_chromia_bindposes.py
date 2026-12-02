import json
import sys
from pathlib import Path
import numpy as np
import UnityPy

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

chromia_path = Path(r"E:\Agent\TFTF-blender\assets_netflix\chromia_gs_kabam.assetbundle")
out_dir = Path(r"E:\Agent\TFTF-blender\tools\nautica")
out_dir.mkdir(parents=True, exist_ok=True)

env = UnityPy.load(str(chromia_path))
obj_by_pid = {o.path_id: o for o in env.objects}

print(f"Loaded {chromia_path.name}: {len(env.objects)} objects")

smrs = []
for o in env.objects:
    if o.type.name == "SkinnedMeshRenderer":
        smr = o.read()
        mesh = smr.m_Mesh.read() if smr.m_Mesh.path_id else None
        mname = mesh.m_Name if mesh else "None"
        nbones = len(smr.m_Bones)
        print(f"  SMR pid={o.path_id} mesh='{mname}' bones={nbones}")
        smrs.append((o.path_id, mname, nbones, smr, mesh))

def dump_smr(smr, mesh, label):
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
            pt = tr.m_Father.read()
            parent_name = pt.m_GameObject.read().m_Name
        bones.append({
            "index": i,
            "name": go.m_Name,
            "parent": parent_name,
            "unity_pos": [round(x, 5) for x in pos],
            "blender_pos": [round(pos[0], 5), round(pos[2], 5), round(pos[1], 5)],
            "bindpose": M.tolist(),
        })
    print(f"\n=== {label}: {mesh.m_Name} ({len(bones)} bones) ===")
    for b in bones:
        if any(k in b["name"] for k in ("Hips", "Spine", "Neck", "Head", "Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "Toe", "Wing", "Back")):
            print(f"  [{b['index']:2d}] {b['name']:32s} parent={str(b['parent']):24s} blender={b['blender_pos']}")
    aabb = mesh.m_LocalAABB
    c, e = aabb.m_Center, aabb.m_Extent
    print(f"  Mesh LocalAABB center=({c.x:.3f},{c.y:.3f},{c.z:.3f}) extent=({e.x:.3f},{e.y:.3f},{e.z:.3f}) -> Y=[{c.y-e.y:.3f}, {c.y+e.y:.3f}]")
    for mi, mptr in enumerate(smr.m_Materials):
        if mptr.path_id:
            mat = mptr.read()
            print(f"  Mat[{mi}] '{mat.m_Name}'")
    return bones

result = {}
for pid, mname, nbones, smr, mesh in smrs:
    lname = mname.lower()
    if "alt" in lname or "veh" in lname or "car" in lname or "moto" in lname:
        result["vehicle"] = dump_smr(smr, mesh, f"VEHICLE ({mname})")
    elif nbones >= 20 and "robot" not in result:
        result["robot"] = dump_smr(smr, mesh, f"ROBOT ({mname})")
    else:
        result[mname] = dump_smr(smr, mesh, f"OTHER ({mname})")

out_json = out_dir / "chromia_authoritative_bindposes.json"
with open(out_json, "w", encoding="utf-8") as f:
    json.dump(result, f, indent=2)
print(f"\nSaved Chromia bindposes to {out_json}")

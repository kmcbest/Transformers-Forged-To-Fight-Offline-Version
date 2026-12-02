import json
import sys
from pathlib import Path
import numpy as np
import UnityPy

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

bb_path = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\bumblebee_gs_kabam_odr\bumblebee_gs_kabam.assetbundle")
env = UnityPy.load(str(bb_path))

out_dir = Path(r"E:\Agent\TFTF-blender\tools\nautica")
out_dir.mkdir(parents=True, exist_ok=True)

# Find main prefab & SMRs
obj_by_pid = {o.path_id: o for o in env.objects}
prefab_pid = -4178259269510828426  # bumblebee_gs_kabam.prefab

def dump_smr(smr_pid, label):
    smr = obj_by_pid[smr_pid].read()
    mesh = smr.m_Mesh.read()
    bones = []
    # Build transform parent map
    for i, bptr in enumerate(smr.m_Bones):
        tr = bptr.read()
        go = tr.m_GameObject.read()
        bp = mesh.m_BindPose[i]
        # Unity Matrix4x4 row-major in UnityPy: e00..e33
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
            # Blender Z-up mapping (consistent with pipeline: x=X, y=Z, z=Y)
            "blender_pos": [round(pos[0], 5), round(pos[2], 5), round(pos[1], 5)],
            "bindpose": M.tolist(),
        })
    print(f"\n=== {label}: {mesh.m_Name} ({len(bones)} bones) ===")
    for b in bones:
        print(f"  [{b['index']:2d}] {b['name']:32s} parent={str(b['parent']):24s} unity={b['unity_pos']} blender={b['blender_pos']}")
    # Mesh vertex Y range
    # Compute local bounds from m_LocalAABB
    aabb = mesh.m_LocalAABB
    c = aabb.m_Center
    e = aabb.m_Extent
    print(f"  Mesh LocalAABB center=({c.x:.3f},{c.y:.3f},{c.z:.3f}) extent=({e.x:.3f},{e.y:.3f},{e.z:.3f}) -> Y=[{c.y-e.y:.3f}, {c.y+e.y:.3f}], Z=[{c.z-e.z:.3f}, {c.z+e.z:.3f}]")
    # Print materials
    for mi, mptr in enumerate(smr.m_Materials):
        mat = mptr.read()
        print(f"  Mat[{mi}] '{mat.m_Name}' pid={mptr.path_id}")
        for tex_name, tex_env in mat.m_SavedProperties.m_TexEnvs:
            tname = tex_env.m_Texture.read().m_Name if tex_env.m_Texture.path_id else None
            sc = (round(tex_env.m_Scale.x, 3), round(tex_env.m_Scale.y, 3))
            of = (round(tex_env.m_Offset.x, 3), round(tex_env.m_Offset.y, 3))
            print(f"    {tex_name}: '{tname}' scale={sc} offset={of}")
    return bones

robot_bones = dump_smr(5530873738398381494, "ROBOT")
vh_bones = dump_smr(925643722338830141, "VEHICLE")

with open(out_dir / "bumblebee_authoritative_bindposes.json", "w", encoding="utf-8") as f:
    json.dump({"robot": robot_bones, "vehicle": vh_bones}, f, indent=2)
print(f"\nSaved bindposes to {out_dir / 'bumblebee_authoritative_bindposes.json'}")

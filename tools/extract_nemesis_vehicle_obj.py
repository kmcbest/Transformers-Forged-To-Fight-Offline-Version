import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import zipfile
from pathlib import Path
import UnityPy

APK_PATH = Path(r"E:\Agent\TFTF-blender\com.kabam.bigrobot_9.2.0-123129100_minAPI23(arm64-v8a,armeabi-v7a)(nodpi)_apkmirror.com.apk")
BUNDLE_ENTRY = "assets/assetpack/nemesisprime_gs_voyager2015_odr/nemesisprime_gs_voyager2015.assetbundle"
OUT_DIR = Path(r"E:\Agent\TFTF-blender\build\toxitron_hunyuan\vehicle")
OUT_DIR.mkdir(parents=True, exist_ok=True)

with zipfile.ZipFile(APK_PATH, "r") as z:
    bdata = z.read(BUNDLE_ENTRY)

env = UnityPy.load(bdata)
objs_by_pid = {o.path_id: o for o in env.objects}

print("=== ALL MESHES IN NEMESIS BUNDLE ===")
for o in env.objects:
    if o.type.name == "Mesh":
        tt = o.read_typetree()
        print(f"  Mesh '{tt.get('m_Name')}' pid={o.path_id} verts={tt['m_VertexData']['m_VertexCount']} submeshes={len(tt.get('m_SubMeshes', []))}")

print("\n=== TRUCK SMR & MATERIALS ===")
for o in env.objects:
    if o.type.name == "SkinnedMeshRenderer":
        tt = o.read_typetree()
        mpid = tt.get("m_Mesh", {}).get("m_PathID")
        if mpid in objs_by_pid:
            mname = objs_by_pid[mpid].read_typetree().get("m_Name", "")
            if "_01" in mname or "truck" in mname.lower():
                mats = []
                for mp in tt.get("m_Materials", []):
                    pid = mp.get("m_PathID")
                    if pid in objs_by_pid:
                        mats.append(objs_by_pid[pid].read_typetree().get("m_Name", str(pid)))
                print(f"  SMR pid={o.path_id} mesh='{mname}' mats={mats}")

print("\n=== EXTRACTING cha_nemesisprime_gs_voyager2015_01 ===")
for o in env.objects:
    if o.type.name == "Mesh":
        tt = o.read_typetree()
        if tt.get("m_Name") == "cha_nemesisprime_gs_voyager2015_01":
            m = o.read()
            raw_obj = m.export()
            v_lines, vt_lines, vn_lines, f_lines = [], [], [], []
            for line in raw_obj.splitlines():
                if line.startswith("v "): v_lines.append(line)
                elif line.startswith("vt "): vt_lines.append(line)
                elif line.startswith("vn "): vn_lines.append(line)
                elif line.startswith("f "): f_lines.append(line)

            submeshes = tt.get("m_SubMeshes", [])
            idx_fmt = tt.get("m_IndexFormat", 0)
            bpi = 4 if idx_fmt == 1 else 2
            # Verify SMR material assignment for _01: SubMesh 0=609F(tform_misc_A), SubMesh 1=8F8E(main_a), SubMesh 2=1885(tform_misc_A)
            mat_names = ["mat_tform_misc", "mat_main", "mat_tform_misc_extra"]
            submesh_ranges = []
            for i, sm in enumerate(submeshes):
                first_tri = (sm.get("firstByte", 0) // bpi) // 3
                tri_count = sm.get("indexCount", 0) // 3
                mname = mat_names[i] if i < len(mat_names) else f"mat_{i}"
                submesh_ranges.append((mname, first_tri, first_tri + tri_count))
                print(f"  SubMesh {i} ({mname}): first_tri={first_tri}, tri_count={tri_count}")

            out_obj = OUT_DIR / "nemesis_truck_submesh.obj"
            with out_obj.open("w", encoding="utf-8") as f:
                f.write("# Extracted vehicle mesh with SubMesh groups\n")
                f.write("o cha_nemesisprime_gs_voyager2015_01\n")
                for l in v_lines: f.write(l + "\n")
                for l in vt_lines: f.write(l + "\n")
                for l in vn_lines: f.write(l + "\n")
                for mname, start, end in submesh_ranges:
                    f.write(f"g {mname}\nusemtl {mname}\n")
                    for face in f_lines[start:end]:
                        f.write(face + "\n")
            print(f"[OK] Saved {out_obj} (verts={len(v_lines)}, faces={len(f_lines)})")
            break

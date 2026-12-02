import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import numpy as np
from PIL import Image
import UnityPy
from UnityPy.helpers.MeshHelper import MeshHandler

BB_BUNDLE = Path(r"E:\Agent\TFTF\extracted_apk\assets\assetpack\bumblebee_gs_kabam_odr\bumblebee_gs_kabam.assetbundle")
ARCEE_BUNDLE = Path(r"E:\Agent\TFTF-blender\extracted_apk\assets\assetpack\arcee_gs_deluxe2014_odr\arcee_gs_deluxe2014.assetbundle")

DONOR_DIR = Path(r"E:\Agent\TFTF-blender\3rd-party-models\Nautica\donor_bumblebee")
UNITY_BB_DIR = Path(r"E:\Agent\TFTF-blender\toolchain\unity_build_project\Assets\Nautica\Bumblebee")
DONOR_DIR.mkdir(parents=True, exist_ok=True)
UNITY_BB_DIR.mkdir(parents=True, exist_ok=True)


def kabam_nm_to_unity_nm(img: Image.Image) -> Image.Image:
    """Convert Kabam (Nx, Ny, Metallic, 255) to standard OpenGL normal (Nx, Ny, Nz, 255)."""
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    nx = (arr[:, :, 0] / 255.0) * 2.0 - 1.0
    ny = (arr[:, :, 1] / 255.0) * 2.0 - 1.0
    nz_sq = np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0)
    nz = np.sqrt(nz_sq)
    arr[:, :, 2] = np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255)
    arr[:, :, 3] = 255.0
    return Image.fromarray(arr.astype(np.uint8), mode="RGBA")


def extract_bumblebee_textures():
    env = UnityPy.load(str(BB_BUNDLE))
    wanted = {
        "cha_bumblebee_gs_kabam_main_a",
        "main_NM",
        "tform_misc_A",
        "tform_misc_NM",
        "main_tform_misc_RAOE",
    }
    saved = {}
    for obj in env.objects:
        if obj.type.name == "Texture2D":
            tex = obj.read()
            if tex.m_Name in wanted:
                img = tex.image.convert("RGBA")
                out_p = UNITY_BB_DIR / f"{tex.m_Name}.png"
                img.save(out_p)
                img.save(DONOR_DIR / f"{tex.m_Name}.png")
                saved[tex.m_Name] = img.size
                print(f"[BB Tex] {tex.m_Name}: {img.size} -> {out_p}")
                if tex.m_Name in ("main_NM", "tform_misc_NM"):
                    u_nm = kabam_nm_to_unity_nm(img)
                    u_nm.save(UNITY_BB_DIR / f"{tex.m_Name}_unity.png")
                    print(f"[BB Tex] {tex.m_Name}_unity: {u_nm.size}")
    return saved


def extract_arcee_hands():
    """Extract Arcee's Left & Right 5-finger articulated hands + exact vertex weights + hand-bone BindPoses."""
    env = UnityPy.load(str(ARCEE_BUNDLE))
    target_smr = None
    for obj in env.objects:
        if obj.type.name == "SkinnedMeshRenderer":
            smr = obj.read()
            m = smr.m_Mesh.read()
            if m.m_Name == "cha_arcee_gs_deluxe2014_00":
                target_smr = smr
                break
    assert target_smr is not None, "Arcee _00 SMR not found"
    mesh = target_smr.m_Mesh.read()

    bone_names = [b.read().m_GameObject.read().m_Name for b in target_smr.m_Bones]
    mh = MeshHandler(mesh)
    mh.process()

    vcount = mh.m_VertexCount
    verts = mh.m_Vertices
    norms = mh.m_Normals
    uvs = mh.m_UV0
    b_idx = mh.m_BoneIndices
    b_wgt = mh.m_BoneWeights
    sub_tris = mh.get_triangles()  # list of submesh triangle index lists (flat or nested)

    print(f"Arcee mesh '{mesh.m_Name}': vcount={vcount}, bones={len(bone_names)}, sub_tris_len={len(sub_tris)}")

    # Parse bone weights per vertex
    weights = []
    for vi in range(vcount):
        idxs = b_idx[vi]
        wgts = b_wgt[vi]
        w_list = []
        for bi, wt in zip(idxs, wgts):
            bi = int(bi)
            wt = float(wt)
            if wt > 1e-4 and 0 <= bi < len(bone_names):
                w_list.append((bone_names[bi], wt))
        weights.append(w_list)

    # Extract Arcee hand bone BindPoses
    arcee_hand_bps = {}
    for i, bn in enumerate(bone_names):
        bl = bn.lower()
        if bl.startswith("lefthand") or bl.startswith("righthand") or bn in ("LeftForeArm", "RightForeArm"):
            bp = mesh.m_BindPose[i]
            M = np.array([
                [bp.e00, bp.e01, bp.e02, bp.e03],
                [bp.e10, bp.e11, bp.e12, bp.e13],
                [bp.e20, bp.e21, bp.e22, bp.e23],
                [bp.e30, bp.e31, bp.e32, bp.e33],
            ], dtype=np.float64)
            Minv = np.linalg.inv(M)
            p = Minv[:3, 3].tolist()
            arcee_hand_bps[bn] = {
                "unity_pos": p,
                "blender_pos": [p[0], p[2], p[1]],
            }

    # Normalize triangle list from sub_tris
    flat_tris = []
    for sm in sub_tris:
        if isinstance(sm[0], (list, tuple)):
            for tri in sm:
                flat_tris.append((int(tri[0]), int(tri[1]), int(tri[2])))
        else:
            for t in range(0, len(sm), 3):
                flat_tris.append((int(sm[t]), int(sm[t + 1]), int(sm[t + 2])))

    def extract_side(side_prefix):
        keep_tris = []
        used_verts = set()
        for (i0, i1, i2) in flat_tris:
            ok = True
            for vi in (i0, i1, i2):
                wsum = sum(wt for bn, wt in weights[vi] if bn.lower().startswith(side_prefix))
                if wsum < 0.45:
                    ok = False
                    break
            if ok:
                keep_tris.append((i0, i1, i2))
                used_verts.update((i0, i1, i2))
        old_to_new = {}
        out_verts, out_norms, out_uvs, out_weights = [], [], [], []
        for ni, oi in enumerate(sorted(used_verts)):
            old_to_new[oi] = ni
            vx, vy, vz = float(verts[oi][0]), float(verts[oi][1]), float(verts[oi][2])
            nx, ny, nz = float(norms[oi][0]), float(norms[oi][1]), float(norms[oi][2])
            u, v = float(uvs[oi][0]), float(uvs[oi][1])
            out_verts.append([vx, vz, vy])
            out_norms.append([nx, nz, ny])
            out_uvs.append([u, v])
            out_weights.append(weights[oi])
        # Reverse winding (a, c, b) to compensate (x, y, z)->(x, z, y) det=-1!
        out_tris = [[old_to_new[a], old_to_new[c], old_to_new[b]] for (a, b, c) in keep_tris]
        print(f"  Arcee '{side_prefix}' extracted: verts={len(out_verts)}, tris={len(out_tris)}")
        return {
            "verts": out_verts,
            "norms": out_norms,
            "uvs": out_uvs,
            "weights": out_weights,
            "tris": out_tris,
        }

    left_hand = extract_side("lefthand")
    right_hand = extract_side("righthand")

    out_json = DONOR_DIR / "arcee_hands_extracted.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({
            "bindposes": arcee_hand_bps,
            "left": left_hand,
            "right": right_hand,
        }, f)
    print(f"[✓] Saved Arcee hands to {out_json}")


if __name__ == "__main__":
    extract_bumblebee_textures()
    extract_arcee_hands()

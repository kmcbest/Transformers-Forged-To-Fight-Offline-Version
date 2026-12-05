using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

public static class BuildNovastarChromiaBundle {
    private const string CHROMIA_BUNDLE_PATH = @"E:\Agent\TFTF-blender\assets_netflix\chromia_gs_kabam.assetbundle";
    private const string ROBOT_FBX = "Assets/Novastar/novastar_chromia_robot.fbx";
    private const string VEH_FBX = "Assets/Novastar/novastar_chromia_vehicle.fbx";
    private const string PR_FBX = "Assets/Novastar/novastar_chromia_pistol_right.fbx";
    private const string PL_FBX = "Assets/Novastar/novastar_chromia_pistol_left.fbx";

    private const string ROBOT_ASSET = "Assets/Novastar/cha_novastar_gs_00.asset";
    private const string VEH_ASSET = "Assets/Novastar/cha_novastar_gs_01.asset";
    private const string PR_ASSET = "Assets/Novastar/cha_novastar_wpns_pistol_right.asset";
    private const string PL_ASSET = "Assets/Novastar/cha_novastar_wpns_pistol_left.asset";

    struct AxisSpec {
        public bool zIsHeight;
        public float sx;
        public float sz;
        public float det;
    }

    [MenuItem("TFTF/Build Novastar Chromia Mesh Bundle")]
    public static void Build() {
        Debug.Log("=== [NovastarChromia] Building Android Mesh Bundle (Robot + Vehicle + Dual Pistols) ===");
        AssetDatabase.Refresh(ImportAssetOptions.ForceUpdate);

        foreach (string fbxPath in new[] { ROBOT_FBX, VEH_FBX, PR_FBX, PL_FBX }) {
            var mi = AssetImporter.GetAtPath(fbxPath) as ModelImporter;
            if (mi != null) {
                mi.isReadable = true;
                mi.useFileScale = true;
                mi.globalScale = 1.0f;
                mi.importNormals = ModelImporterNormals.Import;
                mi.importTangents = ModelImporterTangents.CalculateMikk;
                mi.animationType = ModelImporterAnimationType.Generic;
                mi.SaveAndReimport();
            }
        }

        foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) b.Unload(false);
        AssetBundle chBundle = AssetBundle.LoadFromFile(CHROMIA_BUNDLE_PATH);
        if (chBundle == null) {
            Debug.LogError("[NovastarChromia] Missing Chromia bundle: " + CHROMIA_BUNDLE_PATH);
            if (Application.isBatchMode) EditorApplication.Exit(1);
            return;
        }

        GameObject chPrefab = null;
        foreach (var g in chBundle.LoadAllAssets<GameObject>()) {
            string nl = g.name.ToLower();
            if (nl.Contains("chromia_gs_kabam") && !nl.Contains("_lw")) {
                chPrefab = g;
                break;
            }
        }
        if (chPrefab == null) {
            Debug.LogError("[NovastarChromia] Missing Chromia prefab!");
            if (Application.isBatchMode) EditorApplication.Exit(1);
            return;
        }

        SkinnedMeshRenderer chSmr00 = null;
        SkinnedMeshRenderer chSmr01 = null;
        SkinnedMeshRenderer chSmrPR = null;
        SkinnedMeshRenderer chSmrPL = null;
        foreach (var smr in chPrefab.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
            if (smr.sharedMesh == null) continue;
            string mn = smr.sharedMesh.name;
            if (mn == "cha_chromia_gs_kabam_00_mesh") chSmr00 = smr;
            else if (mn == "cha_chromia_gs_kabam_01") chSmr01 = smr;
            else if (mn == "cha_chromia_gs_kabam_wpns_pistol_right") chSmrPR = smr;
            else if (mn == "cha_chromia_gs_kabam_wpns_pistol_left") chSmrPL = smr;
        }

        if (chSmr00 == null || chSmr01 == null || chSmrPR == null || chSmrPL == null) {
            Debug.LogError($"[NovastarChromia] Missing donor SMR! 00={chSmr00!=null} 01={chSmr01!=null} PR={chSmrPR!=null} PL={chSmrPL!=null}");
            if (Application.isBatchMode) EditorApplication.Exit(1);
            return;
        }

        AxisSpec spec = DetectAxisSpec(ROBOT_FBX, chSmr00);

        Mesh mRobot = BuildGraftedMesh(ROBOT_FBX, chSmr00, spec, "cha_novastar_gs_00", "Spine1");
        SaveOrReplaceMeshAsset(mRobot, ROBOT_ASSET);
        Debug.Log($"[✓] Grafted Robot: verts={mRobot.vertexCount} sub={mRobot.subMeshCount} bounds={mRobot.bounds}");

        Mesh mVeh = BuildGraftedMesh(VEH_FBX, chSmr01, spec, "cha_novastar_gs_01", "COG");
        SaveOrReplaceMeshAsset(mVeh, VEH_ASSET);
        Debug.Log($"[✓] Grafted Vehicle: verts={mVeh.vertexCount} sub={mVeh.subMeshCount} bounds={mVeh.bounds}");

        Mesh mPR = BuildGraftedMesh(PR_FBX, chSmrPR, spec, "cha_novastar_wpns_pistol_right", "COG");
        SaveOrReplaceMeshAsset(mPR, PR_ASSET);
        Debug.Log($"[✓] Grafted Pistol Right: verts={mPR.vertexCount} bounds={mPR.bounds} (donor={chSmrPR.sharedMesh.bounds})");

        Mesh mPL = BuildGraftedMesh(PL_FBX, chSmrPL, spec, "cha_novastar_wpns_pistol_left", "COG");
        SaveOrReplaceMeshAsset(mPL, PL_ASSET);
        Debug.Log($"[✓] Grafted Pistol Left: verts={mPL.vertexCount} bounds={mPL.bounds} (donor={chSmrPL.sharedMesh.bounds})");

        AssetDatabase.SaveAssets();
        chBundle.Unload(false);

        string outAbDir = @"E:\Agent\TFTF-blender\toolchain\unity_build_project\AssetBundles";
        Directory.CreateDirectory(outAbDir);
        AssetBundleBuild[] builds = new AssetBundleBuild[1];
        builds[0].assetBundleName = "novastar_mesh.assetbundle";
        builds[0].assetNames = new[] { ROBOT_ASSET, VEH_ASSET, PR_ASSET, PL_ASSET };
        var manifest = BuildPipeline.BuildAssetBundles(
            outAbDir,
            builds,
            BuildAssetBundleOptions.ForceRebuildAssetBundle | BuildAssetBundleOptions.ChunkBasedCompression,
            BuildTarget.Android
        );
        if (manifest != null) {
            Debug.Log("[✓] Packed Android mesh bundle: novastar_mesh.assetbundle");
        } else {
            Debug.LogError("[NovastarChromia] BuildAssetBundles failed!");
            if (Application.isBatchMode) EditorApplication.Exit(1);
        }
    }

    static AxisSpec DetectAxisSpec(string fbxPath, SkinnedMeshRenderer donorSmr) {
        GameObject fbx = AssetDatabase.LoadAssetAtPath<GameObject>(fbxPath);
        SkinnedMeshRenderer srcSmr = fbx.GetComponentInChildren<SkinnedMeshRenderer>(true);
        Mesh raw = srcSmr.sharedMesh;
        Bounds b = raw.bounds;
        bool zIsHeight = b.size.z > b.size.y * 1.2f;

        Dictionary<string, Vector3> donorPos = new Dictionary<string, Vector3>();
        Matrix4x4[] dBps = donorSmr.sharedMesh.bindposes;
        for (int i = 0; i < donorSmr.bones.Length && i < dBps.Length; i++) {
            if (donorSmr.bones[i] != null) donorPos[donorSmr.bones[i].name] = dBps[i].inverse.MultiplyPoint3x4(Vector3.zero);
        }
        Dictionary<string, Vector3> srcPos = new Dictionary<string, Vector3>();
        Matrix4x4[] sBps = raw.bindposes;
        for (int i = 0; i < srcSmr.bones.Length && i < sBps.Length; i++) {
            if (srcSmr.bones[i] != null) srcPos[srcSmr.bones[i].name] = sBps[i].inverse.MultiplyPoint3x4(Vector3.zero);
        }

        float sx = 1f, sz = 1f;
        if (donorPos.ContainsKey("LeftArm") && srcPos.ContainsKey("LeftArm")) {
            if (Mathf.Sign(donorPos["LeftArm"].x) != Mathf.Sign(srcPos["LeftArm"].x)) sx = -1f;
        }
        if (donorPos.ContainsKey("RightToe") && srcPos.ContainsKey("RightToe")) {
            float srcFwd = zIsHeight ? srcPos["RightToe"].y : srcPos["RightToe"].z;
            if (Mathf.Abs(srcFwd) > 0.05f && Mathf.Sign(donorPos["RightToe"].z) != Mathf.Sign(srcFwd)) sz = -1f;
        }
        float det = zIsHeight ? (-sx * sz) : (sx * sz);
        Debug.Log($"[AxisSpec] zIsHeight={zIsHeight} sx={sx} sz={sz} det={det} fbxBounds={b.size}");
        return new AxisSpec { zIsHeight = zIsHeight, sx = sx, sz = sz, det = det };
    }

    static Mesh BuildGraftedMesh(string fbxPath, SkinnedMeshRenderer donorSmr, AxisSpec spec, string meshName, string fallbackBone) {
        GameObject fbx = AssetDatabase.LoadAssetAtPath<GameObject>(fbxPath);
        SkinnedMeshRenderer srcSmr = fbx.GetComponentInChildren<SkinnedMeshRenderer>(true);
        Mesh raw = srcSmr.sharedMesh;

        Vector3[] rv = raw.vertices;
        Vector3[] rn = raw.normals;
        Vector4[] rt = raw.tangents;
        Vector3[] nv = new Vector3[rv.Length];
        Vector3[] nn = new Vector3[rn.Length];
        Vector4[] nt = rt != null ? new Vector4[rt.Length] : null;

        for (int i = 0; i < rv.Length; i++) {
            Vector3 v = rv[i];
            nv[i] = spec.zIsHeight ? new Vector3(spec.sx * v.x, v.z, spec.sz * v.y) : new Vector3(spec.sx * v.x, v.y, spec.sz * v.z);
        }
        for (int i = 0; i < rn.Length; i++) {
            Vector3 n = rn[i];
            nn[i] = (spec.zIsHeight ? new Vector3(spec.sx * n.x, n.z, spec.sz * n.y) : new Vector3(spec.sx * n.x, n.y, spec.sz * n.z)).normalized;
        }
        if (rt != null) {
            for (int i = 0; i < rt.Length; i++) {
                Vector4 t = rt[i];
                float tw = (spec.det < 0f) ? -t.w : t.w;
                nt[i] = spec.zIsHeight ? new Vector4(spec.sx * t.x, t.z, spec.sz * t.y, tw) : new Vector4(spec.sx * t.x, t.y, spec.sz * t.z, tw);
            }
        }

        Transform[] dBones = donorSmr.bones;
        Dictionary<string, int> dMap = new Dictionary<string, int>();
        for (int i = 0; i < dBones.Length; i++) if (dBones[i] != null) dMap[dBones[i].name] = i;
        int fbIdx = dMap.ContainsKey(fallbackBone) ? dMap[fallbackBone] : 0;

        int[] remap = new int[srcSmr.bones.Length];
        int matched = 0;
        for (int j = 0; j < srcSmr.bones.Length; j++) {
            string bn = srcSmr.bones[j] != null ? srcSmr.bones[j].name : "";
            if (dMap.TryGetValue(bn, out int idx)) { remap[j] = idx; matched++; }
            else remap[j] = fbIdx;
        }

        BoneWeight[] origBw = raw.boneWeights;
        BoneWeight[] newBw = new BoneWeight[rv.Length];
        for (int i = 0; i < origBw.Length; i++) {
            BoneWeight bw = origBw[i];
            bw.boneIndex0 = (bw.boneIndex0 >= 0 && bw.boneIndex0 < remap.Length) ? remap[bw.boneIndex0] : fbIdx;
            bw.boneIndex1 = (bw.boneIndex1 >= 0 && bw.boneIndex1 < remap.Length) ? remap[bw.boneIndex1] : fbIdx;
            bw.boneIndex2 = (bw.boneIndex2 >= 0 && bw.boneIndex2 < remap.Length) ? remap[bw.boneIndex2] : fbIdx;
            bw.boneIndex3 = (bw.boneIndex3 >= 0 && bw.boneIndex3 < remap.Length) ? remap[bw.boneIndex3] : fbIdx;
            newBw[i] = bw;
        }

        Mesh outMesh = new Mesh { name = meshName };
        if (nv.Length > 65535) outMesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
        outMesh.vertices = nv;
        outMesh.normals = nn;
        if (rt != null && nt.Length == nv.Length) outMesh.tangents = nt;
        outMesh.uv = raw.uv;
        outMesh.boneWeights = newBw;
        outMesh.bindposes = donorSmr.sharedMesh.bindposes;

        outMesh.subMeshCount = raw.subMeshCount;
        for (int s = 0; s < raw.subMeshCount; s++) {
            int[] tris = raw.GetTriangles(s);
            double dotSum = 0.0;
            for (int t = 0; t + 2 < tris.Length; t += 3) {
                Vector3 c = Vector3.Cross(nv[tris[t + 1]] - nv[tris[t]], nv[tris[t + 2]] - nv[tris[t]]);
                if (c.sqrMagnitude > 1e-12f) dotSum += Vector3.Dot(c.normalized, nn[tris[t]]);
            }
            if (dotSum < 0.0) {
                for (int t = 0; t + 2 < tris.Length; t += 3) {
                    int tmp = tris[t + 1]; tris[t + 1] = tris[t + 2]; tris[t + 2] = tmp;
                }
            }
            Debug.Log($"[BuildGraftedMesh] {meshName} sub={s} matched={matched}/{srcSmr.bones.Length} flipped={(dotSum < 0.0)} verts={rv.Length}");
            outMesh.SetTriangles(tris, s);
        }
        outMesh.RecalculateBounds();
        return outMesh;
    }

    static void SaveOrReplaceMeshAsset(Mesh m, string assetPath) {
        if (File.Exists(Path.Combine(Directory.GetCurrentDirectory(), assetPath))) {
            AssetDatabase.DeleteAsset(assetPath);
        }
        AssetDatabase.CreateAsset(m, assetPath);
    }
}

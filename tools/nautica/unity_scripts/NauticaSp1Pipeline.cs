using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;

public static class NauticaSp1Pipeline {
    static readonly string ROOT = @"E:\Agent\TFTF-blender";

    static readonly string[] KEEP_BONES = new[] {
        "character_model", "Reference", "Hips",
        "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase",
        "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase",
        "Spine", "Spine1", "Neck", "Head",
        "LeftShoulder", "LeftArm", "LeftArmRoll", "LeftForeArm", "LeftForeArmRoll", "LeftHand",
        "LeftHandIndex1", "LeftHandIndex2", "LeftHandIndex3",
        "LeftHandMiddle1", "LeftHandMiddle2", "LeftHandMiddle3",
        "LeftHandPinky1", "LeftHandPinky2", "LeftHandPinky3",
        "LeftHandRing1", "LeftHandRing2", "LeftHandRing3",
        "LeftHandThumb1", "LeftHandThumb2", "LeftHandThumb3",
        "RightShoulder", "RightArm", "RightArmRoll", "RightForeArm", "RightForeArmRoll", "RightHand",
        "RightHandIndex1", "RightHandIndex2", "RightHandIndex3",
        "RightHandMiddle1", "RightHandMiddle2", "RightHandMiddle3",
        "RightHandPinky1", "RightHandPinky2", "RightHandPinky3",
        "RightHandRing1", "RightHandRing2", "RightHandRing3",
        "RightHandThumb1", "RightHandThumb2", "RightHandThumb3",
    };

    static readonly Dictionary<string, string> HUMAN_BONE_MAP = new Dictionary<string, string> {
        {"Hips", "Hips"}, {"Spine", "Spine"}, {"Chest", "Spine1"}, {"Neck", "Neck"}, {"Head", "Head"},
        {"LeftUpperLeg", "LeftUpLeg"}, {"LeftLowerLeg", "LeftLeg"}, {"LeftFoot", "LeftFoot"}, {"LeftToes", "LeftToeBase"},
        {"RightUpperLeg", "RightUpLeg"}, {"RightLowerLeg", "RightLeg"}, {"RightFoot", "RightFoot"}, {"RightToes", "RightToeBase"},
        {"LeftShoulder", "LeftShoulder"}, {"LeftUpperArm", "LeftArm"}, {"LeftLowerArm", "LeftForeArm"}, {"LeftHand", "LeftHand"},
        {"RightShoulder", "RightShoulder"}, {"RightUpperArm", "RightArm"}, {"RightLowerArm", "RightForeArm"}, {"RightHand", "RightHand"},
        {"Left Thumb Proximal", "LeftHandThumb1"}, {"Left Thumb Intermediate", "LeftHandThumb2"}, {"Left Thumb Distal", "LeftHandThumb3"},
        {"Left Index Proximal", "LeftHandIndex1"}, {"Left Index Intermediate", "LeftHandIndex2"}, {"Left Index Distal", "LeftHandIndex3"},
        {"Left Middle Proximal", "LeftHandMiddle1"}, {"Left Middle Intermediate", "LeftHandMiddle2"}, {"Left Middle Distal", "LeftHandMiddle3"},
        {"Left Ring Proximal", "LeftHandRing1"}, {"Left Ring Intermediate", "LeftHandRing2"}, {"Left Ring Distal", "LeftHandRing3"},
        {"Left Little Proximal", "LeftHandPinky1"}, {"Left Little Intermediate", "LeftHandPinky2"}, {"Left Little Distal", "LeftHandPinky3"},
        {"Right Thumb Proximal", "RightHandThumb1"}, {"Right Thumb Intermediate", "RightHandThumb2"}, {"Right Thumb Distal", "RightHandThumb3"},
        {"Right Index Proximal", "RightHandIndex1"}, {"Right Index Intermediate", "RightHandIndex2"}, {"Right Index Distal", "RightHandIndex3"},
        {"Right Middle Proximal", "RightHandMiddle1"}, {"Right Middle Intermediate", "RightHandMiddle2"}, {"Right Middle Distal", "RightHandMiddle3"},
        {"Right Ring Proximal", "RightHandRing1"}, {"Right Ring Intermediate", "RightHandRing2"}, {"Right Ring Distal", "RightHandRing3"},
        {"Right Little Proximal", "RightHandPinky1"}, {"Right Little Intermediate", "RightHandPinky2"}, {"Right Little Distal", "RightHandPinky3"},
    };

    static Dictionary<string, Transform> BuildBoneMap(Transform root) {
        var map = new Dictionary<string, Transform>();
        map[root.name] = root;
        Transform cm = root.Find("character_model");
        if (cm != null) {
            map["character_model"] = cm;
            foreach (var t in cm.GetComponentsInChildren<Transform>(true)) {
                if (!map.ContainsKey(t.name)) map[t.name] = t;
            }
        } else {
            foreach (var t in root.GetComponentsInChildren<Transform>(true)) {
                if (!map.ContainsKey(t.name)) map[t.name] = t;
            }
        }
        return map;
    }

    static Dictionary<string, AnimationClip> CollectClips(AssetBundle bundle, GameObject prefab) {
        var map = new Dictionary<string, AnimationClip>();
        foreach (string ap in bundle.GetAllAssetNames()) {
            foreach (var sub in bundle.LoadAssetWithSubAssets(ap)) {
                if (sub is AnimationClip ac) map[ac.name] = ac;
                if (sub is AnimatorOverrideController aoc) {
                    var pairs = new List<KeyValuePair<AnimationClip, AnimationClip>>();
                    aoc.GetOverrides(pairs);
                    foreach (var kv in pairs) {
                        if (kv.Key != null) map[kv.Key.name] = kv.Key;
                        if (kv.Value != null) map[kv.Value.name] = kv.Value;
                    }
                    foreach (var c in aoc.animationClips) if (c != null) map[c.name] = c;
                }
            }
        }
        if (prefab != null) {
            foreach (var anim in prefab.GetComponentsInChildren<Animator>(true)) {
                var rc = anim.runtimeAnimatorController;
                if (rc != null) {
                    foreach (var c in rc.animationClips) if (c != null) map[c.name] = c;
                    if (rc is AnimatorOverrideController aoc) {
                        var pairs = new List<KeyValuePair<AnimationClip, AnimationClip>>();
                        aoc.GetOverrides(pairs);
                        foreach (var kv in pairs) {
                            if (kv.Key != null) map[kv.Key.name] = kv.Key;
                            if (kv.Value != null) map[kv.Value.name] = kv.Value;
                        }
                    }
                }
            }
        }
        return map;
    }

    [Serializable]
    class RestBone {
        public string name;
        public string parent;
        public float[] localPos;
        public float[] localRot;
    }

    [Serializable]
    class FramePose {
        public int frame;
        public float[] rootPos;
        public float[] rootRot;
        public List<string> boneNames = new List<string>();
        public List<float> posFlat = new List<float>();
        public List<float> rotFlat = new List<float>();
    }

    [Serializable]
    class ClipDump {
        public string name;
        public float length;
        public int frameCount;
        public List<FramePose> frames = new List<FramePose>();
    }

    [Serializable]
    class WrenchFrame {
        public int frame;
        public float[] cogPosInHand;
        public float[] cogRotInHand;
    }

    [Serializable]
    class DonorSamplesJson {
        public float humanScale;
        public List<RestBone> restBones = new List<RestBone>();
        public ClipDump idle;
        public ClipDump mixmasterSp1;
        public ClipDump ratchetSp1;
        public List<WrenchFrame> ratchetWrenchFrames = new List<WrenchFrame>();
    }

    static GameObject FindMainPrefab(AssetBundle b) {
        GameObject fallback = null;
        foreach (var go in b.LoadAllAssets<GameObject>()) {
            if (go.GetComponent<Animator>() != null && go.transform.Find("character_model/Reference/Hips") != null) {
                if (!go.name.EndsWith("_lw")) return go;
                fallback = go;
            }
        }
        return fallback;
    }

    static ClipDump SampleClipAllBones(string name, GameObject prefab, AnimationClip clip, int maxFrames, StringBuilder tel) {
        var dump = new ClipDump { name = name, length = clip.length, frameCount = maxFrames + 1 };
        GameObject inst = UnityEngine.Object.Instantiate(prefab);
        inst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
        var anim = inst.GetComponentInChildren<Animator>();
        anim.applyRootMotion = true;
        anim.cullingMode = AnimatorCullingMode.AlwaysAnimate;
        var bmap = BuildBoneMap(anim.transform);

        var graph = PlayableGraph.Create("Dump_" + name);
        graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
        var play = AnimationClipPlayable.Create(graph, clip);
        var outp = AnimationPlayableOutput.Create(graph, "AnimOut", anim);
        outp.SetSourcePlayable(play);

        tel.AppendLine($"\n=== CLIP TELEMETRY: {name} (len={clip.length:F3}s) ===");
        graph.Evaluate(0f);
        float dt = 1f / 30f;
        for (int f = 0; f <= maxFrames; f++) {
            if (f > 0) graph.Evaluate(dt);
            var fp = new FramePose {
                frame = f,
                rootPos = new[] { anim.transform.position.x, anim.transform.position.y, anim.transform.position.z },
                rootRot = new[] { anim.transform.rotation.x, anim.transform.rotation.y, anim.transform.rotation.z, anim.transform.rotation.w },
            };
            foreach (string bn in KEEP_BONES) {
                if (bmap.TryGetValue(bn, out var tr)) {
                    fp.boneNames.Add(bn);
                    fp.posFlat.Add(tr.position.x); fp.posFlat.Add(tr.position.y); fp.posFlat.Add(tr.position.z);
                    fp.rotFlat.Add(tr.rotation.x); fp.rotFlat.Add(tr.rotation.y); fp.rotFlat.Add(tr.rotation.z); fp.rotFlat.Add(tr.rotation.w);
                }
            }
            dump.frames.Add(fp);

            Vector3 rp = anim.transform.position;
            Vector3 hp = bmap.ContainsKey("Hips") ? bmap["Hips"].position : Vector3.zero;
            Vector3 lf = bmap.ContainsKey("LeftFoot") ? bmap["LeftFoot"].position : Vector3.zero;
            Vector3 rf = bmap.ContainsKey("RightFoot") ? bmap["RightFoot"].position : Vector3.zero;
            Vector3 lh = bmap.ContainsKey("LeftHand") ? bmap["LeftHand"].position : Vector3.zero;
            Vector3 rh = bmap.ContainsKey("RightHand") ? bmap["RightHand"].position : Vector3.zero;
            Vector3 s1e = bmap.ContainsKey("Spine1") ? bmap["Spine1"].rotation.eulerAngles : Vector3.zero;
            tel.AppendLine(
                $"f={f:D2} | root=({rp.x:F2},{rp.y:F2},{rp.z:F2}) | hips=({hp.x:F2},{hp.y:F2},{hp.z:F2})" +
                $" | LF.y={lf.y:F2} RF.y={rf.y:F2} | LH.y={lh.y:F2} RH=({rh.x:F2},{rh.y:F2},{rh.z:F2}) | s1Eul=({s1e.x:F0},{s1e.y:F0},{s1e.z:F0})"
            );
        }
        graph.Destroy();
        UnityEngine.Object.DestroyImmediate(inst);
        return dump;
    }

    public static void SampleDonors() {
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) b.Unload(false);
        AssetBundle procBundle = AssetBundle.LoadFromFile(Path.Combine(ROOT, @"assets_netflix\character_anim_procedural.assetbundle"));
        AssetBundle nautBundle = AssetBundle.LoadFromFile(Path.Combine(ROOT, @"assets_redeco\nautica_gs.assetbundle"));
        AssetBundle mixBundle = AssetBundle.LoadFromFile(Path.Combine(ROOT, @"3rd-party-models\Nautica\sp1_donors\mixmaster_cin_rotf.assetbundle"));
        AssetBundle ratBundle = AssetBundle.LoadFromFile(Path.Combine(ROOT, @"3rd-party-models\Nautica\sp1_donors\ratchet_gs_kabam.assetbundle"));

        try {
            GameObject nautPrefab = FindMainPrefab(nautBundle);
            GameObject mixPrefab = FindMainPrefab(mixBundle);
            GameObject ratPrefab = FindMainPrefab(ratBundle);
            if (nautPrefab == null) throw new Exception("nautPrefab null");
            if (mixPrefab == null) throw new Exception("mixPrefab null");
            if (ratPrefab == null) throw new Exception("ratPrefab null");

            var nautClips = CollectClips(nautBundle, nautPrefab);
            var mixClips = CollectClips(mixBundle, mixPrefab);
            var ratClips = CollectClips(ratBundle, ratPrefab);

            var data = new DonorSamplesJson();
            var tel = new StringBuilder();

            // 1. Capture Nautica REST bones
            GameObject restInst = UnityEngine.Object.Instantiate(nautPrefab);
            restInst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var animRest = restInst.GetComponentInChildren<Animator>();
            data.humanScale = animRest.humanScale;
            var rmap = BuildBoneMap(animRest.transform);
            foreach (string bn in KEEP_BONES) {
                if (!rmap.TryGetValue(bn, out var tr)) continue;
                string pname = tr.parent != null ? tr.parent.name : "";
                if (Array.IndexOf(KEEP_BONES, pname) < 0) pname = "";
                data.restBones.Add(new RestBone {
                    name = bn,
                    parent = pname,
                    localPos = new[] { tr.localPosition.x, tr.localPosition.y, tr.localPosition.z },
                    localRot = new[] { tr.localRotation.x, tr.localRotation.y, tr.localRotation.z, tr.localRotation.w },
                });
            }
            tel.AppendLine($"Nautica humanScale={data.humanScale:F4}, restBones={data.restBones.Count}");
            UnityEngine.Object.DestroyImmediate(restInst);

            // 2. Sample Nautica Combat Idle, Mixmaster SP1, Ratchet SP1 on Nautica's Chromia Avatar!
            AnimationClip idleClip = nautClips["tactical_normal_idle_03"];
            AnimationClip mixSp1 = mixClips["Mixmaster_Cin_attackSpecial_01"];
            AnimationClip ratSp1 = ratClips["ratchet_gs_attackSpecial_01"];
            AnimationClip ratWrenchClip = ratClips["ratchet_gs_attackSpecial_01_wrench"];

            data.idle = SampleClipAllBones("tactical_normal_idle_03", nautPrefab, idleClip, 4, tel);
            data.mixmasterSp1 = SampleClipAllBones("Mixmaster_Cin_attackSpecial_01", nautPrefab, mixSp1, 65, tel);
            data.ratchetSp1 = SampleClipAllBones("ratchet_gs_attackSpecial_01", nautPrefab, ratSp1, 65, tel);

            // 3. Sample Ratchet's wrench prop COG relative to Ratchet's RightHand during ratchet_gs_attackSpecial_01_wrench
            GameObject ratInst = UnityEngine.Object.Instantiate(ratPrefab);
            ratInst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            Transform ratRHand = ratInst.transform.Find("character_model/Reference/Hips/Spine/Spine1/RightShoulder/RightArm/RightArmRoll/RightForeArm/RightForeArmRoll/RightHand");
            Transform ratWrench = ratRHand != null ? ratRHand.Find("wrench") : null;
            Transform ratWrenchCog = ratWrench != null ? ratWrench.Find("Reference/COG") : null;
            if (ratWrenchCog == null && ratWrench != null) {
                foreach (var t in ratWrench.GetComponentsInChildren<Transform>(true)) {
                    if (t.name == "COG") { ratWrenchCog = t; break; }
                }
            }
            if (ratWrench != null && ratWrenchCog != null) {
                tel.AppendLine($"\n=== RATCHET WRENCH RELATIVE TO RIGHTHAND (wrench={ratWrench.name}, cog={ratWrenchCog.name}) ===");
                var wAnim = ratWrench.GetComponent<Animator>();
                for (int f = 0; f <= 65; f++) {
                    ratWrenchClip.SampleAnimation(ratWrench.gameObject, f / 30f);
                    Vector3 pInHand = ratRHand.InverseTransformPoint(ratWrenchCog.position);
                    Quaternion rInHand = Quaternion.Inverse(ratRHand.rotation) * ratWrenchCog.rotation;
                    data.ratchetWrenchFrames.Add(new WrenchFrame {
                        frame = f,
                        cogPosInHand = new[] { pInHand.x, pInHand.y, pInHand.z },
                        cogRotInHand = new[] { rInHand.x, rInHand.y, rInHand.z, rInHand.w },
                    });
                    if (f % 2 == 0 || (f >= 20 && f <= 40)) {
                        Vector3 e = rInHand.eulerAngles;
                        tel.AppendLine($"f={f:D2} | cogPosInHand=({pInHand.x:F3},{pInHand.y:F3},{pInHand.z:F3}) | cogEulInHand=({e.x:F1},{e.y:F1},{e.z:F1})");
                    }
                }
            }
            UnityEngine.Object.DestroyImmediate(ratInst);

            string outJson = Path.Combine(ROOT, @"3rd-party-models\Nautica\sp1_donors\nautica_sp1_donor_samples.json");
            File.WriteAllText(outJson, JsonUtility.ToJson(data, false), Encoding.UTF8);
            string outTel = Path.Combine(ROOT, @"tools\nautica\sp1_donor_telemetry.txt");
            File.WriteAllText(outTel, tel.ToString(), Encoding.UTF8);
            Debug.Log("[NauticaSp1Pipeline] SampleDonors COMPLETE -> " + outJson);
        } finally {
            nautBundle?.Unload(true);
            mixBundle?.Unload(true);
            ratBundle?.Unload(true);
            procBundle?.Unload(true);
        }
    }

    public static void CompileAndRenderSP1() {
        string sp1Dir = "Assets/Nautica/SP1";
        string fbxPath = $"{sp1Dir}/Nautica_GS_attackSpecial_01.fbx";
        string animPath = $"{sp1Dir}/Nautica_GS_attackSpecial_01.anim";
        string wrenchFbxPath = $"{sp1Dir}/cha_nautica_wrench.fbx";
        string wrenchMeshPath = $"{sp1Dir}/cha_nautica_wrench.asset";
        int totalFrames = 73; // FBX frames 1..74 => clip frames 0..73 (2.433s)

        // 1. Import Stitched SP1 FBX as Humanoid (typeID=95 MuscleClip!)
        AssetDatabase.ImportAsset(fbxPath, ImportAssetOptions.ForceUpdate);
        var mi = AssetImporter.GetAtPath(fbxPath) as ModelImporter;
        if (mi == null) throw new Exception("ModelImporter null for " + fbxPath);

        mi.importCameras = false;
        mi.importLights = false;
        mi.globalScale = 1.0f;
        mi.useFileScale = true;
        mi.animationType = ModelImporterAnimationType.Human;
        mi.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;

        var hd = mi.humanDescription;
        hd.skeleton = new SkeletonBone[0];
        var hList = new List<HumanBone>();
        foreach (var kv in HUMAN_BONE_MAP) {
            hList.Add(new HumanBone {
                humanName = kv.Key,
                boneName = kv.Value,
                limit = new HumanLimit { useDefaultValues = true }
            });
        }
        hd.human = hList.ToArray();
        hd.hasTranslationDoF = false;
        hd.armStretch = 0.05f;
        hd.legStretch = 0.05f;
        mi.humanDescription = hd;
        mi.animationCompression = ModelImporterAnimationCompression.Off;

        var clips = mi.clipAnimations;
        if (clips == null || clips.Length == 0) clips = mi.defaultClipAnimations;
        if (clips == null || clips.Length == 0) clips = new[] { new ModelImporterClipAnimation() };
        var c = clips[0];
        c.name = "Nautica_GS_attackSpecial_01";
        c.takeName = clips[0].takeName;
        c.firstFrame = 1;
        c.lastFrame = 1 + totalFrames;
        c.loopTime = false;
        c.keepOriginalOrientation = true;
        c.keepOriginalPositionY = true;
        c.keepOriginalPositionXZ = false;
        c.lockRootRotation = true;
        c.lockRootHeightY = true;
        c.lockRootPositionXZ = false;
        c.heightFromFeet = false;
        mi.clipAnimations = new[] { c };
        mi.SaveAndReimport();

        AnimationClip srcClip = null;
        foreach (var obj in AssetDatabase.LoadAllAssetsAtPath(fbxPath)) {
            if (obj is AnimationClip ac && !ac.name.StartsWith("__preview__") && ac.name == "Nautica_GS_attackSpecial_01") {
                srcClip = ac; break;
            }
        }
        if (srcClip == null) throw new Exception("Failed loading compiled Nautica_GS_attackSpecial_01 clip from FBX!");

        if (File.Exists(animPath)) AssetDatabase.DeleteAsset(animPath);
        AnimationClip outClip = UnityEngine.Object.Instantiate(srcClip);
        outClip.name = "Nautica_GS_attackSpecial_01";
        AssetDatabase.CreateAsset(outClip, animPath);

        // 2. Import Wrench FBX & build 1-bone ('COG') SkinnedMesh with Identity bindpose!
        AssetDatabase.ImportAsset(wrenchFbxPath, ImportAssetOptions.ForceUpdate);
        var wmi = AssetImporter.GetAtPath(wrenchFbxPath) as ModelImporter;
        if (wmi == null) throw new Exception("ModelImporter null for " + wrenchFbxPath);
        wmi.isReadable = true;
        wmi.globalScale = 1.0f;
        wmi.useFileScale = true;
        wmi.importNormals = ModelImporterNormals.Import;
        wmi.importTangents = ModelImporterTangents.CalculateMikk;
        wmi.animationType = ModelImporterAnimationType.None;
        wmi.SaveAndReimport();

        GameObject wFbx = AssetDatabase.LoadAssetAtPath<GameObject>(wrenchFbxPath);
        MeshFilter wMf = wFbx.GetComponentInChildren<MeshFilter>(true);
        if (wMf == null || wMf.sharedMesh == null) throw new Exception("No MeshFilter in " + wrenchFbxPath);
        Mesh rawW = wMf.sharedMesh;

        Mesh wMesh = new Mesh { name = "cha_nautica_wrench" };
        Vector3[] wv = rawW.vertices;
        Vector3[] wn = rawW.normals;
        Vector4[] wt = rawW.tangents;
        Vector2[] wuv = rawW.uv;
        // Apply any node local matrix (Unity FBX sometimes puts -90 X on root node)
        Matrix4x4 nodeM = wMf.transform.localToWorldMatrix;
        for (int i = 0; i < wv.Length; i++) {
            wv[i] = nodeM.MultiplyPoint3x4(wv[i]);
            wn[i] = nodeM.MultiplyVector(wn[i]).normalized;
            if (wt != null && i < wt.Length) {
                Vector3 td = nodeM.MultiplyVector(new Vector3(wt[i].x, wt[i].y, wt[i].z)).normalized;
                wt[i] = new Vector4(td.x, td.y, td.z, wt[i].w);
            }
        }
        wMesh.vertices = wv;
        wMesh.normals = wn;
        if (wt != null && wt.Length == wv.Length) wMesh.tangents = wt;
        wMesh.uv = wuv;

        var bws = new BoneWeight[wv.Length];
        for (int i = 0; i < wv.Length; i++) {
            bws[i] = new BoneWeight { boneIndex0 = 0, weight0 = 1.0f };
        }
        wMesh.boneWeights = bws;
        wMesh.bindposes = new[] { Matrix4x4.identity };

        int[] wTris = rawW.GetTriangles(0);
        // Check outward normal consistency
        double dotSum = 0.0;
        for (int t = 0; t + 2 < wTris.Length; t += 3) {
            Vector3 cr = Vector3.Cross(wv[wTris[t + 1]] - wv[wTris[t]], wv[wTris[t + 2]] - wv[wTris[t]]);
            if (cr.sqrMagnitude > 1e-12f) dotSum += Vector3.Dot(cr.normalized, wn[wTris[t]]);
        }
        if (dotSum < 0.0) {
            for (int t = 0; t + 2 < wTris.Length; t += 3) {
                int tmp = wTris[t + 1]; wTris[t + 1] = wTris[t + 2]; wTris[t + 2] = tmp;
            }
            Debug.Log("[NauticaSp1Pipeline] Flipped wrench winding to match outward normals");
        }
        wMesh.SetTriangles(wTris, 0);
        wMesh.RecalculateBounds();
        Debug.Log($"[NauticaSp1Pipeline] Built cha_nautica_wrench: verts={wv.Length} tris={wTris.Length / 3} bounds={wMesh.bounds.min:F3}..{wMesh.bounds.max:F3}");

        if (File.Exists(wrenchMeshPath)) AssetDatabase.DeleteAsset(wrenchMeshPath);
        AssetDatabase.CreateAsset(wMesh, wrenchMeshPath);
        AssetDatabase.SaveAssets();

        // 3. Pack both SP1 AnimationClip & Wrench Mesh into nautica_sp1_assets.assetbundle
        string abOutDir = Path.Combine(Directory.GetCurrentDirectory(), "AssetBundles");
        Directory.CreateDirectory(abOutDir);
        BuildPipeline.BuildAssetBundles(
            abOutDir,
            new[] {
                new AssetBundleBuild {
                    assetBundleName = "nautica_sp1_assets.assetbundle",
                    assetNames = new[] { animPath, wrenchMeshPath }
                }
            },
            BuildAssetBundleOptions.ChunkBasedCompression,
            BuildTarget.Android
        );
        Debug.Log($"[NauticaSp1Pipeline] Packed nautica_sp1_assets.assetbundle (clip={outClip.length:F3}s, legacy={outClip.legacy})");

        // 4. Live Runtime Render Verification on Nautica Prefab + Wrench in RightHand!
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) b.Unload(false);
        AssetBundle nautBundle = AssetBundle.LoadFromFile(Path.Combine(ROOT, @"assets_redeco\nautica_gs.assetbundle"));
        try {
            GameObject nautPrefab = FindMainPrefab(nautBundle);
            GameObject inst = UnityEngine.Object.Instantiate(nautPrefab);
            inst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);

            AnimationClip compiledSp1 = AssetDatabase.LoadAssetAtPath<AnimationClip>(animPath);
            Mesh compiledWrench = AssetDatabase.LoadAssetAtPath<Mesh>(wrenchMeshPath);

            Texture2D bodyDiff = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Nautica/Textures/cha_nautica_chromia_Diffuse.png");
            Material bodyMat = new Material(Shader.Find("Standard")) { mainTexture = bodyDiff };
            bodyMat.SetFloat("_Metallic", 0.35f); bodyMat.SetFloat("_Glossiness", 0.55f);

            Material visorMat = new Material(Shader.Find("Standard"));
            visorMat.SetFloat("_Mode", 3f);
            visorMat.color = new Color(0.14f, 0.82f, 1.0f, 0.35f);
            visorMat.SetFloat("_Glossiness", 0.85f);

            Texture2D wrenchDiff = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Nautica/Textures/cha_nautica_wrench_Diffuse.png");
            Material wrenchMat = new Material(Shader.Find("Standard")) { mainTexture = wrenchDiff };
            wrenchMat.SetFloat("_Metallic", 0.72f); wrenchMat.SetFloat("_Glossiness", 0.65f);

            Transform rHand = inst.transform.Find("character_model/Reference/Hips/Spine/Spine1/RightShoulder/RightArm/RightArmRoll/RightForeArm/RightForeArmRoll/RightHand");
            // Find the secondaxe that has the active SMR (the one with non-zero localPos originally, or last secondaxe)
            Transform secondAxe = null;
            foreach (Transform ch in rHand) {
                if (ch.name == "secondaxe") secondAxe = ch;
            }
            // Align secondaxe to Nautica's RightHand grip center (exact Ratchet grip orientation!)
            secondAxe.localPosition = Vector3.zero;
            secondAxe.localRotation = Quaternion.identity;
            Transform saRef = secondAxe.Find("Reference");
            saRef.localPosition = new Vector3(-0.401f, 0.165f, 0.080f);
            saRef.localRotation = new Quaternion(0f, 0f, -0.7071068f, 0.7071068f);
            Transform saCog = saRef.Find("COG");
            saCog.localPosition = Vector3.zero;
            saCog.localRotation = Quaternion.identity;

            SkinnedMeshRenderer wrenchSmr = null;
            foreach (var smr in inst.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                if (smr.name.Contains("00_mesh")) {
                    smr.sharedMaterials = (smr.sharedMesh != null && smr.sharedMesh.subMeshCount >= 2) ? new[] { bodyMat, visorMat } : new[] { bodyMat };
                    smr.enabled = true; smr.updateWhenOffscreen = true;
                    smr.forceMatrixRecalculationPerRender = true;
                } else if (smr.transform.parent == secondAxe) {
                    smr.sharedMesh = compiledWrench;
                    smr.bones = new[] { saCog };
                    smr.rootBone = saCog;
                    smr.sharedMaterials = new[] { wrenchMat };
                    smr.enabled = false; smr.updateWhenOffscreen = true;
                    smr.forceMatrixRecalculationPerRender = true;
                    wrenchSmr = smr;
                } else {
                    smr.enabled = false;
                }
            }

            // Ground reference plane so foot landing & hand plant are super obvious!
            GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
            ground.transform.position = new Vector3(0f, 0f, 15f);
            ground.transform.localScale = new Vector3(8f, 1f, 8f);
            Material gMat = new Material(Shader.Find("Standard")) { color = new Color(0.20f, 0.22f, 0.26f, 1f) };
            ground.GetComponent<Renderer>().sharedMaterial = gMat;

            var anim = inst.GetComponent<Animator>();
            anim.applyRootMotion = true;
            anim.cullingMode = AnimatorCullingMode.AlwaysAnimate;

            Transform hips = inst.transform.Find("character_model/Reference/Hips");
            Transform lf = inst.transform.Find("character_model/Reference/Hips/LeftUpLeg/LeftLeg/LeftFoot");
            Transform rf = inst.transform.Find("character_model/Reference/Hips/RightUpLeg/RightLeg/RightFoot");

            var graph = PlayableGraph.Create("VerifyNauticaSP1");
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var play = AnimationClipPlayable.Create(graph, compiledSp1);
            var outp = AnimationPlayableOutput.Create(graph, "AnimOut", anim);
            outp.SetSourcePlayable(play);

            GameObject lightGo = new GameObject("KeyLight");
            Light l = lightGo.AddComponent<Light>();
            l.type = LightType.Directional; l.intensity = 1.5f;
            lightGo.transform.rotation = Quaternion.Euler(35f, -135f, 0f);

            GameObject fillGo = new GameObject("FillLight");
            Light lfL = fillGo.AddComponent<Light>();
            lfL.type = LightType.Directional; lfL.intensity = 0.7f;
            fillGo.transform.rotation = Quaternion.Euler(20f, 45f, 0f);

            GameObject camGo = new GameObject("VerifyCam");
            Camera cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.11f, 0.13f, 0.17f, 1f);
            int w = 960, h = 720;
            RenderTexture rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32);
            Texture2D tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            cam.targetTexture = rt;

            string rendersDir = Path.Combine(ROOT, @"renders\nautica\sp1_verify");
            Directory.CreateDirectory(rendersDir);

            void Snap(string fname, Vector3 pos, Vector3 lookAt, float fov = 36f) {
                cam.fieldOfView = fov;
                camGo.transform.position = pos;
                camGo.transform.LookAt(lookAt);
                cam.Render();
                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
                tex.Apply();
                RenderTexture.active = null;
                File.WriteAllBytes(Path.Combine(rendersDir, fname), tex.EncodeToPNG());
            }

            var shots = new Dictionary<int, string> {
                { 8,  "sp1_f08_handplant.png" },
                { 15, "sp1_f15_doublekick.png" },
                { 30, "sp1_f30_landing.png" },
                { 34, "sp1_f34_bridge_draw.png" },
                { 41, "sp1_f41_windup.png" },
                { 45, "sp1_f45_smash_hit2.png" },
                { 50, "sp1_f50_followthrough.png" },
            };

            var sb = new StringBuilder();
            sb.AppendLine($"Compiled Clip={compiledSp1.name}, len={compiledSp1.length:F3}s, scale={anim.humanScale:F3}");
            graph.Evaluate(0f);
            float dt = 1f / 30f;
            for (int f = 0; f <= totalFrames; f++) {
                if (f > 0) graph.Evaluate(dt);
                if (wrenchSmr != null) wrenchSmr.enabled = (f >= 31 && f < 68);

                Vector3 rp = anim.transform.position;
                Vector3 hp = hips.position;
                Vector3 wGrip = saCog.position;
                Vector3 wTip = saCog.TransformPoint(new Vector3(0f, 0f, 1.49f));
                sb.AppendLine($"f={f:D2} | root=({rp.x:F2},{rp.y:F2},{rp.z:F2}) | hips=({hp.x:F2},{hp.y:F2},{hp.z:F2}) | LF.y={lf.position.y:F2} RF.y={rf.position.y:F2} | wrenchOn={(wrenchSmr != null && wrenchSmr.enabled)} grip=({wGrip.x:F2},{wGrip.y:F2},{wGrip.z:F2}) tip=({wTip.x:F2},{wTip.y:F2},{wTip.z:F2})");

                if (shots.TryGetValue(f, out string pngName)) {
                    Vector3 focus = hp + new Vector3(0f, 0.4f, 0f);
                    // Side-3/4 fighting-game camera angle (+X side, slight front +Z)
                    Snap(pngName, focus + new Vector3(13.0f, 2.8f, 6.0f), focus, 36f);
                }
                if (f == 41) {
                    // Tight closeup on RightHand gripping the wrench during windup!
                    Snap("sp1_f41_hand_closeup.png", wGrip + new Vector3(3.8f, 1.0f, 3.2f), wGrip + (wTip - wGrip) * 0.25f, 32f);
                }
                if (f == 45) {
                    // Tight closeup on RightHand gripping the wrench at Hit 2 smash!
                    Snap("sp1_f45_hand_closeup.png", wGrip + new Vector3(4.2f, 1.2f, 2.5f), wGrip + (wTip - wGrip) * 0.25f, 32f);
                }
            }
            File.WriteAllText(Path.Combine(ROOT, @"tools\nautica\sp1_compiled_verify.txt"), sb.ToString(), Encoding.UTF8);

            graph.Destroy();
            cam.targetTexture = null;
            rt.Release();
            UnityEngine.Object.DestroyImmediate(inst);
            UnityEngine.Object.DestroyImmediate(ground);
            UnityEngine.Object.DestroyImmediate(camGo);
            UnityEngine.Object.DestroyImmediate(lightGo);
            UnityEngine.Object.DestroyImmediate(fillGo);
            Debug.Log("[NauticaSp1Pipeline] CompileAndRenderSP1 COMPLETE -> " + rendersDir);
        } finally {
            nautBundle?.Unload(true);
        }
    }

    public static void VerifyFinalBundle() {
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) b.Unload(false);
        AssetBundle procBundle = AssetBundle.LoadFromFile(Path.Combine(ROOT, @"assets_netflix\character_anim_procedural.assetbundle"));
        AssetBundle nautBundle = AssetBundle.LoadFromFile(Path.Combine(ROOT, @"assets_redeco\nautica_gs.assetbundle"));
        try {
            GameObject nautPrefab = FindMainPrefab(nautBundle);
            if (nautPrefab == null) throw new Exception("Failed loading nautPrefab from final bundle!");
            var clips = CollectClips(nautBundle, nautPrefab);
            if (!clips.TryGetValue("Nautica_GS_attackSpecial_01", out var sp1Clip))
                throw new Exception("Nautica_GS_attackSpecial_01 missing from final bundle! Keys=" + string.Join(", ", clips.Keys));

            GameObject inst = UnityEngine.Object.Instantiate(nautPrefab);
            inst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);

            Texture2D bodyDiff = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Nautica/Textures/cha_nautica_chromia_Diffuse.png");
            Material bodyMat = new Material(Shader.Find("Standard")) { mainTexture = bodyDiff };
            bodyMat.SetFloat("_Metallic", 0.35f); bodyMat.SetFloat("_Glossiness", 0.55f);
            Material visorMat = new Material(Shader.Find("Standard"));
            visorMat.SetFloat("_Mode", 3f); visorMat.color = new Color(0.14f, 0.82f, 1.0f, 0.35f);
            Texture2D wrenchDiff = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Nautica/Textures/cha_nautica_wrench_Diffuse.png");
            Material wrenchMat = new Material(Shader.Find("Standard")) { mainTexture = wrenchDiff };
            wrenchMat.SetFloat("_Metallic", 0.72f); wrenchMat.SetFloat("_Glossiness", 0.65f);

            // Use the ALREADY-BAKED cha_nautica_wrench mesh & ALREADY-BAKED secondaxe transforms directly from nautica_gs.assetbundle!
            SkinnedMeshRenderer wrenchSmr = null;
            Transform saCog = null;
            foreach (var smr in inst.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                if (smr.name.Contains("00_mesh")) {
                    smr.sharedMaterials = (smr.sharedMesh != null && smr.sharedMesh.subMeshCount >= 2) ? new[] { bodyMat, visorMat } : new[] { bodyMat };
                    smr.enabled = true; smr.updateWhenOffscreen = true; smr.forceMatrixRecalculationPerRender = true;
                } else if (smr.sharedMesh != null && smr.sharedMesh.name == "cha_nautica_wrench") {
                    smr.sharedMaterials = new[] { wrenchMat };
                    smr.enabled = false; smr.updateWhenOffscreen = true; smr.forceMatrixRecalculationPerRender = true;
                    wrenchSmr = smr;
                    saCog = smr.rootBone != null ? smr.rootBone : smr.bones[0];
                    Debug.Log($"[NauticaSp1Final] Found baked wrench SMR={smr.name}, mesh={smr.sharedMesh.name} ({smr.sharedMesh.vertexCount} verts), rootBone={saCog.name}");
                } else {
                    smr.enabled = false;
                }
            }
            if (wrenchSmr == null) throw new Exception("cha_nautica_wrench SMR not found on final nautica_gs prefab!");

            var anim = inst.GetComponent<Animator>();
            anim.applyRootMotion = true; anim.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            Transform hips = inst.transform.Find("character_model/Reference/Hips");

            var graph = PlayableGraph.Create("VerifyFinalSP1");
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var play = AnimationClipPlayable.Create(graph, sp1Clip);
            var outp = AnimationPlayableOutput.Create(graph, "AnimOut", anim);
            outp.SetSourcePlayable(play);

            GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
            ground.transform.position = new Vector3(0f, 0f, 15f); ground.transform.localScale = new Vector3(8f, 1f, 8f);
            ground.GetComponent<Renderer>().sharedMaterial = new Material(Shader.Find("Standard")) { color = new Color(0.20f, 0.22f, 0.26f, 1f) };
            GameObject lightGo = new GameObject("L1"); var l = lightGo.AddComponent<Light>(); l.type = LightType.Directional; l.intensity = 1.5f; lightGo.transform.rotation = Quaternion.Euler(35f, -135f, 0f);
            GameObject fillGo = new GameObject("L2"); var lf = fillGo.AddComponent<Light>(); lf.type = LightType.Directional; lf.intensity = 0.7f; fillGo.transform.rotation = Quaternion.Euler(20f, 45f, 0f);
            GameObject camGo = new GameObject("C"); var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = new Color(0.11f, 0.13f, 0.17f, 1f);
            int w = 960, h = 720;
            var rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32);
            var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            cam.targetTexture = rt;

            string rendersDir = Path.Combine(ROOT, @"renders\nautica\sp1_verify");
            void Snap(string fname, Vector3 pos, Vector3 lookAt, float fov = 34f) {
                cam.fieldOfView = fov; camGo.transform.position = pos; camGo.transform.LookAt(lookAt);
                cam.Render();
                RenderTexture.active = rt; tex.ReadPixels(new Rect(0, 0, w, h), 0, 0); tex.Apply(); RenderTexture.active = null;
                File.WriteAllBytes(Path.Combine(rendersDir, fname), tex.EncodeToPNG());
            }

            graph.Evaluate(0f);
            for (int f = 0; f <= 55; f++) {
                if (f > 0) graph.Evaluate(1f / 30f);
                wrenchSmr.enabled = (f >= 31 && f < 68);
                Vector3 wGrip = saCog.position;
                Vector3 wTip = saCog.TransformPoint(new Vector3(0f, 0f, 1.49f));
                if (f == 41) {
                    Snap("sp1_f41_hand_closeup.png", wGrip + new Vector3(3.6f, 0.8f, 3.0f), wGrip + (wTip - wGrip) * 0.25f, 30f);
                } else if (f == 45) {
                    Vector3 focus = hips.position + new Vector3(0f, 0.4f, 0.5f);
                    Snap("sp1_f45_smash_hit2.png", focus + new Vector3(13.0f, 2.8f, 6.0f), focus, 36f);
                    Snap("sp1_f45_hand_closeup.png", wGrip + new Vector3(4.0f, 1.0f, 2.2f), wGrip + (wTip - wGrip) * 0.25f, 30f);
                }
            }
            graph.Destroy(); cam.targetTexture = null; rt.Release();
            UnityEngine.Object.DestroyImmediate(inst); UnityEngine.Object.DestroyImmediate(ground);
            UnityEngine.Object.DestroyImmediate(camGo); UnityEngine.Object.DestroyImmediate(lightGo); UnityEngine.Object.DestroyImmediate(fillGo);
            Debug.Log("[NauticaSp1Final] VerifyFinalBundle COMPLETE (100% live from assets_redeco/nautica_gs.assetbundle)!");
        } finally {
            nautBundle?.Unload(true);
            procBundle?.Unload(true);
        }
    }
}

using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;

public static class SwoopSp2Pipeline {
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
    class DonorSamplesJson {
        public float humanScale;
        public List<RestBone> restBones = new List<RestBone>();
        public ClipDump idle;
        public ClipDump kickbackSp2;
        public ClipDump ramjetS1;
    }

    static ClipDump SampleClipAllBones(string name, GameObject prefab, AnimationClip clip, int maxFrames) {
        var dump = new ClipDump { name = name, length = clip.length, frameCount = maxFrames + 1 };
        GameObject inst = UnityEngine.Object.Instantiate(prefab);
        inst.transform.position = Vector3.zero;
        inst.transform.rotation = Quaternion.identity;
        var anim = inst.GetComponentInChildren<Animator>();
        anim.applyRootMotion = true;
        var bmap = BuildBoneMap(anim.transform);

        var graph = PlayableGraph.Create("Dump_" + name);
        graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
        var play = AnimationClipPlayable.Create(graph, clip);
        var outp = AnimationPlayableOutput.Create(graph, "AnimOut", anim);
        outp.SetSourcePlayable(play);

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
        }
        graph.Destroy();
        UnityEngine.Object.DestroyImmediate(inst);
        return dump;
    }

    public static void SampleDonors() {
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) b.Unload(false);
        AssetBundle procBundle = AssetBundle.LoadFromFile(@"E:\Agent\TFTF\assets_netflix\character_anim_procedural.assetbundle");
        AssetBundle swBundle = AssetBundle.LoadFromFile(@"E:\Agent\TFTF\assets_redeco\swoop_gs_deluxe2008.assetbundle");
        AssetBundle kbBundle = AssetBundle.LoadFromFile(@"E:\Agent\TFTF\extracted_apk\assets\assetpack\kickback_gs_kabam_odr\kickback_gs_kabam.assetbundle");
        try {
            GameObject swPrefab = null;
            foreach (var go in swBundle.LoadAllAssets<GameObject>()) {
                if (go.GetComponent<Animator>() != null && go.transform.Find("character_model/Reference/Hips") != null) {
                    swPrefab = go; break;
                }
            }
            GameObject kbPrefab = null;
            foreach (var go in kbBundle.LoadAllAssets<GameObject>()) {
                if (go.GetComponent<Animator>() != null && go.transform.Find("character_model/Reference/Hips") != null) {
                    kbPrefab = go; break;
                }
            }
            var swClips = CollectClips(swBundle, swPrefab);
            var kbClips = CollectClips(kbBundle, kbPrefab);

            var data = new DonorSamplesJson();
            GameObject restInst = UnityEngine.Object.Instantiate(swPrefab);
            restInst.transform.position = Vector3.zero;
            restInst.transform.rotation = Quaternion.identity;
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
            UnityEngine.Object.DestroyImmediate(restInst);

            AnimationClip idleClip = null;
            foreach (var kv in swClips) {
                if (kv.Key.ToLower().Contains("idle") && !kv.Key.ToLower().Contains("transform") && !kv.Key.ToLower().Contains("prop")) {
                    idleClip = kv.Value;
                    if (kv.Key.ToLower().EndsWith("idle")) break;
                }
            }
            if (idleClip == null) throw new Exception("No idle clip found in swClips: " + string.Join(", ", swClips.Keys));
            Debug.Log("[SwoopSp2Pipeline] Selected idleClip=" + idleClip.name);
            data.idle = SampleClipAllBones(idleClip.name, swPrefab, idleClip, 4);
            data.kickbackSp2 = SampleClipAllBones("kickback_gs_attackSpecial_02", swPrefab, kbClips["kickback_gs_attackSpecial_02"], 92);
            data.ramjetS1 = SampleClipAllBones("Ramjet_G1_attackSpecial_01", swPrefab, swClips["Ramjet_G1_attackSpecial_01"], 55);

            string outJson = @"C:\Users\Xiangli496\.gemini\antigravity\brain\454519fa-2ae5-4b25-8470-e19e54c1bb6f\scratch\sp2_donor_samples.json";
            File.WriteAllText(outJson, JsonUtility.ToJson(data, false));
            Debug.Log("[SwoopSp2Pipeline] SampleDonors wrote " + outJson);
        } finally {
            swBundle?.Unload(true);
            kbBundle?.Unload(true);
            procBundle?.Unload(true);
        }
    }

    public static void CompileAndRenderSP2() {
        string sp2Dir = "Assets/Swoop/SP2";
        string fbxPath = $"{sp2Dir}/Swoop_G1_attackSpecial_02.fbx";
        string animPath = $"{sp2Dir}/Swoop_G1_attackSpecial_02.anim";
        int totalFrames = 77; // frames 1..78 of FBX => 0..77 clip frames (2.567s)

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
        c.name = "Swoop_G1_attackSpecial_02";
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
            if (obj is AnimationClip ac && !ac.name.StartsWith("__preview__") && ac.name == "Swoop_G1_attackSpecial_02") {
                srcClip = ac; break;
            }
        }
        if (srcClip == null) throw new Exception("Failed loading compiled Swoop_G1_attackSpecial_02 clip from FBX!");

        if (File.Exists(animPath)) AssetDatabase.DeleteAsset(animPath);
        AnimationClip outClip = UnityEngine.Object.Instantiate(srcClip);
        outClip.name = "Swoop_G1_attackSpecial_02";
        AssetDatabase.CreateAsset(outClip, animPath);
        AssetDatabase.SaveAssets();
        outClip = AssetDatabase.LoadAssetAtPath<AnimationClip>(animPath);

        string abOutDir = Path.Combine(Directory.GetCurrentDirectory(), "AssetBundles");
        Directory.CreateDirectory(abOutDir);
        BuildPipeline.BuildAssetBundles(
            abOutDir,
            new[] { new AssetBundleBuild { assetBundleName = "swoop_sp2_clips.assetbundle", assetNames = new[] { animPath } } },
            BuildAssetBundleOptions.ChunkBasedCompression,
            BuildTarget.Android
        );
        Debug.Log($"[CompileSP2] Built swoop_sp2_clips.assetbundle, len={outClip.length:F3}s, legacy={outClip.legacy}");

        // Sample & Render on Swoop Robot Mesh
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) b.Unload(false);
        AssetBundle swBundle = AssetBundle.LoadFromFile(@"E:\Agent\TFTF\assets_redeco\swoop_gs_deluxe2008.assetbundle");
        try {
            GameObject swPrefab = null;
            foreach (var go in swBundle.LoadAllAssets<GameObject>()) {
                if (go.GetComponent<Animator>() != null && go.transform.Find("character_model/Reference/Hips") != null) {
                    swPrefab = go; break;
                }
            }
            GameObject inst = UnityEngine.Object.Instantiate(swPrefab);
            inst.transform.position = Vector3.zero;
            inst.transform.rotation = Quaternion.identity;

            Mesh swMesh = AssetDatabase.LoadAssetAtPath<Mesh>("Assets/Swoop/cha_swoop_gs_00.asset");
            Texture2D swTex = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Swoop/Textures/cha_swoop_main_Diffuse.png");
            Material swMat = new Material(Shader.Find("Standard"));
            swMat.mainTexture = swTex;
            swMat.SetFloat("_Metallic", 0.35f);
            swMat.SetFloat("_Glossiness", 0.5f);

            SkinnedMeshRenderer activeSmr = null;
            foreach (var smr in inst.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                if (smr.name == "cha_ramjet_gs_deluxe2008_00") {
                    if (swMesh != null) smr.sharedMesh = swMesh;
                    smr.sharedMaterials = (smr.sharedMesh != null && smr.sharedMesh.subMeshCount >= 2) ? new[] { swMat, swMat } : new[] { swMat };
                    smr.enabled = true;
                    smr.updateWhenOffscreen = true;
                    activeSmr = smr;
                } else {
                    smr.enabled = false;
                    smr.gameObject.SetActive(false);
                }
            }
            foreach (var mr in inst.GetComponentsInChildren<MeshRenderer>(true)) {
                mr.enabled = false;
                mr.gameObject.SetActive(false);
            }

            var anim = inst.GetComponent<Animator>();
            anim.applyRootMotion = true;
            anim.cullingMode = AnimatorCullingMode.AlwaysAnimate;

            Transform hips = inst.transform.Find("character_model/Reference/Hips");
            Transform spine1 = inst.transform.Find("character_model/Reference/Hips/Spine/Spine1");
            Transform head = inst.transform.Find("character_model/Reference/Hips/Spine/Spine1/Neck/Head");

            // Local Spine1 coordinates of Swoop missile pod tips & wingtips
            Vector3 podPosXLoc = new Vector3(-3.085f, 3.679f, -0.887f);
            Vector3 podNegXLoc = new Vector3(-3.085f, -3.679f, -0.885f);
            Vector3 lWingLoc = new Vector3(0.183f, 4.659f, -2.910f);
            Vector3 rWingLoc = new Vector3(0.183f, -4.659f, -2.910f);

            var graph = PlayableGraph.Create("VerifySP2");
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var play = AnimationClipPlayable.Create(graph, outClip);
            var outp = AnimationPlayableOutput.Create(graph, "AnimOut", anim);
            outp.SetSourcePlayable(play);

            string sampleOut = @"C:\Users\Xiangli496\.gemini\antigravity\brain\454519fa-2ae5-4b25-8470-e19e54c1bb6f\scratch\sp2_compiled_verify.txt";
            string rendersDir = @"E:\Agent\TFTF-blender\renders\swoop";
            Directory.CreateDirectory(rendersDir);

            // Lighting & Camera for crisp preview shots
            GameObject lightGo = new GameObject("KeyLight");
            Light l = lightGo.AddComponent<Light>();
            l.type = LightType.Directional;
            l.intensity = 1.4f;
            lightGo.transform.rotation = Quaternion.Euler(35f, -145f, 0f);

            GameObject fillGo = new GameObject("FillLight");
            Light lf = fillGo.AddComponent<Light>();
            lf.type = LightType.Directional;
            lf.intensity = 0.6f;
            fillGo.transform.rotation = Quaternion.Euler(20f, 35f, 0f);

            GameObject camGo = new GameObject("VerifyCam");
            Camera cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.12f, 0.14f, 0.18f, 1f);
            int w = 960, h = 720;
            RenderTexture rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32);
            Texture2D tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            cam.targetTexture = rt;

            var renderFrames = new Dictionary<int, string> {
                { 15, "sp2_f15_cyclone.png" },
                { 35, "sp2_f35_bridge.png" },
                { 41, "sp2_f41_shot1.png" },
                { 56, "sp2_f56_shot2.png" },
            };

            using (var sw = new StreamWriter(sampleOut, false, System.Text.Encoding.UTF8)) {
                sw.WriteLine($"Clip={outClip.name}, len={outClip.length:F3}s, scale={anim.humanScale:F3}");
                graph.Evaluate(0f);
                float dt = 1f / 30f;
                for (int f = 0; f <= totalFrames; f++) {
                    if (f > 0) graph.Evaluate(dt);
                    Vector3 rp = anim.transform.position;
                    Vector3 hp = hips != null ? hips.position : Vector3.zero;
                    Vector3 s1e = spine1 != null ? spine1.rotation.eulerAngles : Vector3.zero;
                    Vector3 he = head != null ? head.rotation.eulerAngles : Vector3.zero;
                    Vector3 podP = spine1 != null ? spine1.TransformPoint(podPosXLoc) : Vector3.zero;
                    Vector3 podN = spine1 != null ? spine1.TransformPoint(podNegXLoc) : Vector3.zero;
                    Vector3 podDir = spine1 != null ? spine1.TransformDirection(new Vector3(-1f, 0f, 0f)) : Vector3.forward;
                    Vector3 lw = spine1 != null ? spine1.TransformPoint(lWingLoc) : Vector3.zero;
                    Vector3 rw = spine1 != null ? spine1.TransformPoint(rWingLoc) : Vector3.zero;

                    if (f == 0 || f == 5 || f == 6 || f == 15 || f == 25 || f == 31 || (f >= 32 && f <= 62) || f == 70 || f == 77) {
                        Vector3 podP_rel = podP - rp;
                        Vector3 podN_rel = podN - rp;
                        sw.WriteLine(
                            $"f={f:D2} | root=({rp.x:F2},{rp.y:F2},{rp.z:F2}) hips=({hp.x:F2},{hp.y:F2},{hp.z:F2})" +
                            $" | s1Eul=({s1e.x:F0},{s1e.y:F0},{s1e.z:F0}) headEul=({he.x:F0},{he.y:F0},{he.z:F0})" +
                            $" | podDir=({podDir.x:F2},{podDir.y:F2},{podDir.z:F2})" +
                            $" | pod+X_rel=({podP_rel.x:F2},{podP_rel.y:F2},{podP_rel.z:F2}) pod-X_rel=({podN_rel.x:F2},{podN_rel.y:F2},{podN_rel.z:F2})"
                        );
                    }
                    if (renderFrames.TryGetValue(f, out string pngName)) {
                        Vector3 focus = hp + new Vector3(0f, 1.0f, 0f);
                        camGo.transform.position = focus + new Vector3(13.5f, 3.0f, 9.0f);
                        camGo.transform.LookAt(focus);
                        cam.Render();
                        RenderTexture.active = rt;
                        tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
                        tex.Apply();
                        RenderTexture.active = null;
                        File.WriteAllBytes(Path.Combine(rendersDir, pngName), tex.EncodeToPNG());
                    }
                }
            }
            graph.Destroy();
            cam.targetTexture = null;
            rt.Release();
            UnityEngine.Object.DestroyImmediate(inst);
            UnityEngine.Object.DestroyImmediate(camGo);
            UnityEngine.Object.DestroyImmediate(lightGo);
            UnityEngine.Object.DestroyImmediate(fillGo);
        } finally {
            swBundle?.Unload(true);
        }
    }

    struct AxisSpec {
        public bool zIsHeight;
        public float sx, sz, det;
    }

    static AxisSpec DetectRobotAxisSpec(string fbxPath) {
        GameObject fbx = AssetDatabase.LoadAssetAtPath<GameObject>(fbxPath);
        if (fbx == null) throw new Exception("Missing FBX: " + fbxPath);
        SkinnedMeshRenderer smr = fbx.GetComponentInChildren<SkinnedMeshRenderer>(true);
        Mesh raw = smr.sharedMesh;
        bool zIsHeight = raw.bounds.size.z > 5.0f || raw.bounds.size.z > raw.bounds.size.y;

        Vector3 CentroidOf(string boneName) {
            int bi = -1;
            for (int i = 0; i < smr.bones.Length; i++) if (smr.bones[i].name == boneName) { bi = i; break; }
            if (bi < 0) return Vector3.zero;
            Vector3 sum = Vector3.zero; int count = 0;
            Vector3[] v = raw.vertices; BoneWeight[] bw = raw.boneWeights;
            for (int i = 0; i < bw.Length; i++) {
                if ((bw[i].boneIndex0 == bi && bw[i].weight0 > 0.4f) || (bw[i].boneIndex1 == bi && bw[i].weight1 > 0.4f)) {
                    sum += v[i]; count++;
                }
            }
            return count > 0 ? sum / count : Vector3.zero;
        }
        Vector3 cLH = CentroidOf("LeftHand");
        if (cLH == Vector3.zero) cLH = CentroidOf("LeftArm");
        Vector3 cToe = CentroidOf("LeftToeBase");
        if (cToe == Vector3.zero) cToe = CentroidOf("LeftLeg");
        float sx = (cLH.x <= 0f) ? 1f : -1f;
        float sz = zIsHeight ? -sx : ((cToe.z >= 0f) ? 1f : -1f);
        float det = (zIsHeight ? -1f : 1f) * sx * sz;
        return new AxisSpec { zIsHeight = zIsHeight, sx = sx, sz = sz, det = det };
    }

    static Mesh GraftMeshWithSpec(string fbxPath, Transform[] refBones, Matrix4x4[] refBindposes, AxisSpec spec, string meshName, string fallbackBone, bool forceFlipNormals, bool forceFlipWinding) {
        GameObject fbx = AssetDatabase.LoadAssetAtPath<GameObject>(fbxPath);
        SkinnedMeshRenderer srcSmr = fbx.GetComponentInChildren<SkinnedMeshRenderer>(true);
        Mesh raw = srcSmr.sharedMesh;

        Vector3[] rv = raw.vertices, rn = raw.normals; Vector4[] rt = raw.tangents;
        Vector3[] nv = new Vector3[rv.Length], nn = new Vector3[rn.Length];
        Vector4[] nt = new Vector4[rt != null ? rt.Length : 0];
        bool useZHeight = spec.zIsHeight;
        float useSx = spec.sx, useSz = spec.sz;
        for (int i = 0; i < rv.Length; i++) nv[i] = useZHeight ? new Vector3(useSx * rv[i].x, rv[i].z, useSz * rv[i].y) : new Vector3(useSx * rv[i].x, rv[i].y, useSz * rv[i].z);
        for (int i = 0; i < rn.Length; i++) nn[i] = (useZHeight ? new Vector3(useSx * rn[i].x, rn[i].z, useSz * rn[i].y) : new Vector3(useSx * rn[i].x, rn[i].y, useSz * rn[i].z)).normalized;
        if (rt != null) {
            for (int i = 0; i < rt.Length; i++) {
                float tw = (spec.det < 0f) ? -rt[i].w : rt[i].w;
                nt[i] = useZHeight ? new Vector4(useSx * rt[i].x, rt[i].z, useSz * rt[i].y, tw) : new Vector4(useSx * rt[i].x, rt[i].y, useSz * rt[i].z, tw);
            }
        }
        if (forceFlipNormals) {
            for (int i = 0; i < nn.Length; i++) nn[i] = -nn[i];
        } else if (!forceFlipWinding) {
            Bounds tmpB = new Bounds(nv[0], Vector3.zero);
            for (int i = 1; i < nv.Length; i++) tmpB.Encapsulate(nv[i]);
            double outerDot = 0.0;
            for (int i = 0; i < nv.Length; i++) {
                Vector3 d = nv[i] - tmpB.center;
                if (d.sqrMagnitude > 0.25f * tmpB.extents.sqrMagnitude) outerDot += Vector3.Dot(d.normalized, nn[i]);
            }
            if (outerDot < 0.0) for (int i = 0; i < nn.Length; i++) nn[i] = -nn[i];
        }

        var refMap = new Dictionary<string, int>();
        for (int i = 0; i < refBones.Length; i++) if (refBones[i] != null) refMap[refBones[i].name] = i;
        int fbIdx = refMap.ContainsKey(fallbackBone) ? refMap[fallbackBone] : 0;
        int[] remap = new int[srcSmr.bones.Length];
        for (int j = 0; j < srcSmr.bones.Length; j++) {
            string bn = srcSmr.bones[j] != null ? srcSmr.bones[j].name : "";
            remap[j] = refMap.TryGetValue(bn, out int idx) ? idx : fbIdx;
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
        outMesh.bindposes = refBindposes;
        outMesh.subMeshCount = raw.subMeshCount;
        for (int s = 0; s < raw.subMeshCount; s++) {
            int[] tris = raw.GetTriangles(s);
            bool flipW = forceFlipWinding;
            if (!forceFlipWinding) {
                double dotSum = 0.0;
                for (int t = 0; t + 2 < tris.Length; t += 3) {
                    Vector3 cr = Vector3.Cross(nv[tris[t + 1]] - nv[tris[t]], nv[tris[t + 2]] - nv[tris[t]]);
                    if (cr.sqrMagnitude > 1e-12f) dotSum += Vector3.Dot(cr.normalized, nn[tris[t]]);
                }
                flipW = (dotSum < 0.0);
            }
            if (flipW) {
                for (int t = 0; t + 2 < tris.Length; t += 3) {
                    int tmp = tris[t + 1]; tris[t + 1] = tris[t + 2]; tris[t + 2] = tmp;
                }
            }
            outMesh.SetTriangles(tris, s);
        }
        outMesh.RecalculateBounds();
        return outMesh;
    }

    [Serializable]
    class WingFrameFlat {
        public int frame;
        public float[] hr_p, hr_r, rr_p, rr_r, hl_p, hl_r, rl_p, rl_r;
    }
    [Serializable]
    class WingAnimFlatJson {
        public List<WingFrameFlat> frames;
        public float[] tip_l_u, tip_r_u;
    }
    [Serializable]
    class CogRestBoneOut {
        public string name;
        public float[] localPos;
        public float[] localRot;
    }
    [Serializable]
    class WingCogRestJson {
        public List<CogRestBoneOut> bones = new List<CogRestBoneOut>();
        public float[] tip_l_spine1, tip_r_spine1;
    }

    static Vector3 V3(float[] a) => new Vector3(a[0], a[1], a[2]);
    static Quaternion Q4(float[] a) => new Quaternion(a[0], a[1], a[2], a[3]).normalized;

    public static void BuildWingsAndCompileSP2() {
        string bodyFbx = "Assets/Swoop/swoop_prepared.fbx";
        string wingsFbx = "Assets/Swoop/SP2/swoop_wings_prop.fbx";
        string sp2Fbx = "Assets/Swoop/SP2/Swoop_G1_attackSpecial_02.fbx";

        foreach (string fp in new[] { bodyFbx, wingsFbx }) {
            AssetDatabase.ImportAsset(fp, ImportAssetOptions.ForceUpdate);
            var mImp = AssetImporter.GetAtPath(fp) as ModelImporter;
            if (mImp == null) throw new Exception("Missing ModelImporter: " + fp);
            mImp.isReadable = true;
            mImp.useFileScale = true;
            mImp.globalScale = 1.0f;
            mImp.importNormals = ModelImporterNormals.Import;
            mImp.importTangents = ModelImporterTangents.CalculateMikk;
            mImp.animationType = ModelImporterAnimationType.Generic;
            mImp.SaveAndReimport();
        }

        // Load SP2 FBX as Humanoid
        int totalFrames = 77;
        AssetDatabase.ImportAsset(sp2Fbx, ImportAssetOptions.ForceUpdate);
        var sp2Mi = AssetImporter.GetAtPath(sp2Fbx) as ModelImporter;
        sp2Mi.importCameras = false; sp2Mi.importLights = false; sp2Mi.globalScale = 1.0f; sp2Mi.useFileScale = true;
        sp2Mi.animationType = ModelImporterAnimationType.Human; sp2Mi.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
        var hd = sp2Mi.humanDescription; hd.skeleton = new SkeletonBone[0];
        var hList = new List<HumanBone>();
        foreach (var kv in HUMAN_BONE_MAP) hList.Add(new HumanBone { humanName = kv.Key, boneName = kv.Value, limit = new HumanLimit { useDefaultValues = true } });
        hd.human = hList.ToArray(); hd.hasTranslationDoF = false; hd.armStretch = 0.05f; hd.legStretch = 0.05f;
        sp2Mi.humanDescription = hd; sp2Mi.animationCompression = ModelImporterAnimationCompression.Off;
        var sp2ClipsArr = sp2Mi.clipAnimations;
        if (sp2ClipsArr == null || sp2ClipsArr.Length == 0) sp2ClipsArr = sp2Mi.defaultClipAnimations;
        var c0 = sp2ClipsArr[0];
        c0.name = "Swoop_G1_attackSpecial_02"; c0.firstFrame = 1; c0.lastFrame = 1 + totalFrames;
        c0.loopTime = false; c0.keepOriginalOrientation = true; c0.keepOriginalPositionY = true; c0.keepOriginalPositionXZ = false;
        c0.lockRootRotation = true; c0.lockRootHeightY = true; c0.lockRootPositionXZ = false; c0.heightFromFeet = false;
        sp2Mi.clipAnimations = new[] { c0 };
        sp2Mi.SaveAndReimport();

        AnimationClip srcSp2 = null;
        foreach (var o in AssetDatabase.LoadAllAssetsAtPath(sp2Fbx)) {
            if (o is AnimationClip ac && !ac.name.StartsWith("__preview__") && ac.name == "Swoop_G1_attackSpecial_02") { srcSp2 = ac; break; }
        }
        string sp2AnimPath = "Assets/Swoop/SP2/Swoop_G1_attackSpecial_02.anim";
        if (File.Exists(sp2AnimPath)) AssetDatabase.DeleteAsset(sp2AnimPath);
        AnimationClip sp2Clip = UnityEngine.Object.Instantiate(srcSp2);
        sp2Clip.name = "Swoop_G1_attackSpecial_02";
        AssetDatabase.CreateAsset(sp2Clip, sp2AnimPath);

        // Load Ramjet donor bundle to extract exact Robot & chest skeletons
        foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) b.Unload(false);
        AssetBundle ramBundle = AssetBundle.LoadFromFile(@"E:\Agent\TFTF\extracted_apk\assets\assetpack\ramjet_gs_deluxe2008_odr\ramjet_gs_deluxe2008.assetbundle");
        try {
            GameObject ramPrefab = null;
            foreach (var go in ramBundle.LoadAllAssets<GameObject>()) {
                if (go.GetComponent<Animator>() != null && go.transform.Find("character_model/Reference/Hips") != null) { ramPrefab = go; break; }
            }
            GameObject inst = UnityEngine.Object.Instantiate(ramPrefab);
            inst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);

            SkinnedMeshRenderer ramBodySmr = null, ramChestSmr = null;
            foreach (var smr in inst.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                if (smr.name == "cha_ramjet_gs_deluxe2008_00") ramBodySmr = smr;
                else if (smr.name == "cha_ramjet_gs_deluxe2008_wpns_chest") ramChestSmr = smr;
            }
            AxisSpec spec = DetectRobotAxisSpec(bodyFbx);

            // 1. Rebuild wing-free body Mesh (cha_swoop_gs_00.asset)
            Mesh bodyMesh = GraftMeshWithSpec(bodyFbx, ramBodySmr.bones, ramBodySmr.sharedMesh.bindposes, spec, "cha_swoop_gs_00", "Spine1", false, false);
            string bodyAssetPath = "Assets/Swoop/cha_swoop_gs_00.asset";
            if (File.Exists(bodyAssetPath)) AssetDatabase.DeleteAsset(bodyAssetPath);
            AssetDatabase.CreateAsset(bodyMesh, bodyAssetPath);

            // 2. Load flat 78-frame wing animation JSON & set f=0 REST transforms on chest/Reference/COG/{hinge_r, rocket_r, hinge_l, rocket_l}
            string flatJsonPath = @"E:\Agent\TFTF-blender\tools\swoop\swoop_wings_sp2_anim_flat.json";
            WingAnimFlatJson wJson = JsonUtility.FromJson<WingAnimFlatJson>(File.ReadAllText(flatJsonPath));
            Transform spine1Tr = inst.transform.Find("character_model/Reference/Hips/Spine/Spine1");
            Transform chestTr = spine1Tr.Find("chest");
            Transform cogTr = chestTr.Find("Reference/COG");
            Transform[] chestBones = ramChestSmr.bones; // ['hinge_r', 'COG', 'rocket_r', 'hinge_l', 'rocket_l']

            WingFrameFlat f0 = wJson.frames[0];
            void ApplyChestWorldPose(WingFrameFlat fr) {
                var map = new Dictionary<string, (Vector3 p, Quaternion r)> {
                    {"hinge_r", (V3(fr.hr_p), Q4(fr.hr_r))},
                    {"rocket_r", (V3(fr.rr_p), Q4(fr.rr_r))},
                    {"hinge_l", (V3(fr.hl_p), Q4(fr.hl_r))},
                    {"rocket_l", (V3(fr.rl_p), Q4(fr.rl_r))},
                };
                foreach (Transform bt in chestBones) {
                    if (bt != null && map.TryGetValue(bt.name, out var pr)) {
                        bt.position = pr.p;
                        bt.rotation = pr.r;
                    }
                }
            }
            ApplyChestWorldPose(f0);

            // Export COG-local REST transforms + Spine1-local open wingtip coords
            WingCogRestJson restOut = new WingCogRestJson();
            foreach (Transform bt in chestBones) {
                if (bt.name == "COG") continue;
                restOut.bones.Add(new CogRestBoneOut {
                    name = bt.name,
                    localPos = new[] { bt.localPosition.x, bt.localPosition.y, bt.localPosition.z },
                    localRot = new[] { bt.localRotation.x, bt.localRotation.y, bt.localRotation.z, bt.localRotation.w },
                });
            }
            Vector3 tipLS1 = spine1Tr.InverseTransformPoint(V3(wJson.tip_l_u));
            Vector3 tipRS1 = spine1Tr.InverseTransformPoint(V3(wJson.tip_r_u));
            restOut.tip_l_spine1 = new[] { tipLS1.x, tipLS1.y, tipLS1.z };
            restOut.tip_r_spine1 = new[] { tipRS1.x, tipRS1.y, tipRS1.z };
            File.WriteAllText(@"E:\Agent\TFTF-blender\tools\swoop\swoop_wings_cog_rest.json", JsonUtility.ToJson(restOut, true));
            Debug.Log($"[Wings] Spine1 open wingtips: L={tipLS1:F3} R={tipRS1:F3}");

            // Compute exact chest bindposes at REST pose!
            Matrix4x4[] chestBps = new Matrix4x4[chestBones.Length];
            for (int i = 0; i < chestBones.Length; i++) {
                chestBps[i] = chestBones[i].worldToLocalMatrix * ramChestSmr.transform.localToWorldMatrix;
            }
            // Note: inspect swoop_prepared.fbx dotSum winding check parity (body had flipped=(det<0) or false; wings inherit same winding!)
            // Wait: verify wings normals/winding by checking one raw vertex normal vs triangle cross on body:
            // In BuildGraftedMesh: Swoop_pbr had positive outerDot with spec.sx=-1, sz=1, zIsHeight=true => det=+1 => flipped=false!
            Mesh wingsMesh = GraftMeshWithSpec(wingsFbx, chestBones, chestBps, spec, "cha_swoop_gs_wpns_wings", "COG", false, false);
            string wingsAssetPath = "Assets/Swoop/SP2/cha_swoop_gs_wpns_wings.asset";
            if (File.Exists(wingsAssetPath)) AssetDatabase.DeleteAsset(wingsAssetPath);
            AssetDatabase.CreateAsset(wingsMesh, wingsAssetPath);

            // 3. Build Generic AnimationClips (typeID=4) for chest Prop: Swoop_Wings_Idle & Swoop_Wings_SP2
            AnimationClip BuildGenericClip(string clipName, List<WingFrameFlat> framesList, bool loop) {
                var clip = new AnimationClip { name = clipName, frameRate = 30f };
                string[] bnames = { "hinge_r", "rocket_r", "hinge_l", "rocket_l" };
                var curves = new Dictionary<string, AnimationCurve[]>();
                foreach (var bn in bnames) {
                    curves[bn] = new[] {
                        new AnimationCurve(), new AnimationCurve(), new AnimationCurve(),
                        new AnimationCurve(), new AnimationCurve(), new AnimationCurve(), new AnimationCurve()
                    };
                }
                foreach (var fr in framesList) {
                    float t = fr.frame / 30f;
                    var map = new Dictionary<string, (Vector3 p, Quaternion r)> {
                        {"hinge_r", (cogTr.InverseTransformPoint(V3(fr.hr_p)), Quaternion.Inverse(cogTr.rotation) * Q4(fr.hr_r))},
                        {"rocket_r", (cogTr.InverseTransformPoint(V3(fr.rr_p)), Quaternion.Inverse(cogTr.rotation) * Q4(fr.rr_r))},
                        {"hinge_l", (cogTr.InverseTransformPoint(V3(fr.hl_p)), Quaternion.Inverse(cogTr.rotation) * Q4(fr.hl_r))},
                        {"rocket_l", (cogTr.InverseTransformPoint(V3(fr.rl_p)), Quaternion.Inverse(cogTr.rotation) * Q4(fr.rl_r))},
                    };
                    foreach (var bn in bnames) {
                        var pr = map[bn];
                        var cs = curves[bn];
                        cs[0].AddKey(t, pr.p.x); cs[1].AddKey(t, pr.p.y); cs[2].AddKey(t, pr.p.z);
                        cs[3].AddKey(t, pr.r.x); cs[4].AddKey(t, pr.r.y); cs[5].AddKey(t, pr.r.z); cs[6].AddKey(t, pr.r.w);
                    }
                }
                foreach (var bn in bnames) {
                    string rel = "Reference/COG/" + bn;
                    var cs = curves[bn];
                    clip.SetCurve(rel, typeof(Transform), "localPosition.x", cs[0]);
                    clip.SetCurve(rel, typeof(Transform), "localPosition.y", cs[1]);
                    clip.SetCurve(rel, typeof(Transform), "localPosition.z", cs[2]);
                    clip.SetCurve(rel, typeof(Transform), "localRotation.x", cs[3]);
                    clip.SetCurve(rel, typeof(Transform), "localRotation.y", cs[4]);
                    clip.SetCurve(rel, typeof(Transform), "localRotation.z", cs[5]);
                    clip.SetCurve(rel, typeof(Transform), "localRotation.w", cs[6]);
                }
                clip.EnsureQuaternionContinuity();
                var st = AnimationUtility.GetAnimationClipSettings(clip);
                st.loopTime = loop;
                AnimationUtility.SetAnimationClipSettings(clip, st);
                return clip;
            }

            WingFrameFlat f0b = new WingFrameFlat { frame = 30, hr_p = f0.hr_p, hr_r = f0.hr_r, rr_p = f0.rr_p, rr_r = f0.rr_r, hl_p = f0.hl_p, hl_r = f0.hl_r, rl_p = f0.rl_p, rl_r = f0.rl_r };
            AnimationClip wingsIdleClip = BuildGenericClip("Swoop_Wings_Idle", new List<WingFrameFlat> { f0, f0b }, true);
            string wingsIdlePath = "Assets/Swoop/SP2/Swoop_Wings_Idle.anim";
            if (File.Exists(wingsIdlePath)) AssetDatabase.DeleteAsset(wingsIdlePath);
            AssetDatabase.CreateAsset(wingsIdleClip, wingsIdlePath);

            AnimationClip wingsSp2Clip = BuildGenericClip("Swoop_Wings_SP2", wJson.frames, false);
            string wingsSp2Path = "Assets/Swoop/SP2/Swoop_Wings_SP2.anim";
            if (File.Exists(wingsSp2Path)) AssetDatabase.DeleteAsset(wingsSp2Path);
            AssetDatabase.CreateAsset(wingsSp2Clip, wingsSp2Path);

            AssetDatabase.SaveAssets();

            // Clean up first Ramjet instance & bundle BEFORE BuildAssetBundles (BuildAssetBundles unloads/invalidates open AssetBundles!)
            UnityEngine.Object.DestroyImmediate(inst);
            ramBundle.Unload(true);
            ramBundle = null;

            // Pack all 5 assets into swoop_sp2_clips.assetbundle
            string abOutDir = Path.Combine(Directory.GetCurrentDirectory(), "AssetBundles");
            Directory.CreateDirectory(abOutDir);
            BuildPipeline.BuildAssetBundles(
                abOutDir,
                new[] {
                    new AssetBundleBuild {
                        assetBundleName = "swoop_sp2_clips.assetbundle",
                        assetNames = new[] { bodyAssetPath, wingsAssetPath, sp2AnimPath, wingsIdlePath, wingsSp2Path }
                    }
                },
                BuildAssetBundleOptions.ChunkBasedCompression,
                BuildTarget.Android
            );
            Debug.Log("[BuildWingsAndCompileSP2] Packed all 5 SP2 body+wings+anim assets into swoop_sp2_clips.assetbundle!");

            // Render Combined Body + Dynamic Unfolding Wings Preview Shots using fresh bundle load (simulating runtime!)
            AssetBundle ramRenderBundle = AssetBundle.LoadFromFile(@"E:\Agent\TFTF\extracted_apk\assets\assetpack\ramjet_gs_deluxe2008_odr\ramjet_gs_deluxe2008.assetbundle");
            GameObject renderPrefab = null;
            foreach (var go in ramRenderBundle.LoadAllAssets<GameObject>()) {
                if (go.GetComponent<Animator>() != null && go.transform.Find("character_model/Reference/Hips") != null) { renderPrefab = go; break; }
            }
            GameObject rInst = UnityEngine.Object.Instantiate(renderPrefab);
            rInst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);

            Texture2D swTex = AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Swoop/Textures/cha_swoop_main_Diffuse.png");
            Material swMat = new Material(Shader.Find("Standard")) { mainTexture = swTex };
            swMat.SetFloat("_Metallic", 0.35f); swMat.SetFloat("_Glossiness", 0.5f);

            Mesh compiledBody = AssetDatabase.LoadAssetAtPath<Mesh>(bodyAssetPath);
            Mesh compiledWings = AssetDatabase.LoadAssetAtPath<Mesh>(wingsAssetPath);
            AnimationClip compiledSp2 = AssetDatabase.LoadAssetAtPath<AnimationClip>(sp2AnimPath);
            AnimationClip compiledWingsSp2 = AssetDatabase.LoadAssetAtPath<AnimationClip>(wingsSp2Path);

            foreach (var smr in rInst.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                if (smr.name == "cha_ramjet_gs_deluxe2008_00") {
                    smr.sharedMesh = compiledBody;
                    smr.sharedMaterials = (compiledBody.subMeshCount >= 2) ? new[] { swMat, swMat } : new[] { swMat };
                    smr.enabled = true; smr.updateWhenOffscreen = true;
                } else if (smr.name == "cha_ramjet_gs_deluxe2008_wpns_chest") {
                    smr.sharedMesh = compiledWings;
                    smr.sharedMaterials = new[] { swMat };
                    smr.gameObject.SetActive(true); smr.enabled = true; smr.updateWhenOffscreen = true;
                } else {
                    smr.enabled = false; smr.gameObject.SetActive(false);
                }
            }
            foreach (var mr in rInst.GetComponentsInChildren<MeshRenderer>(true)) { mr.enabled = false; mr.gameObject.SetActive(false); }

            // Apply COG-local rest transforms from restOut onto render instance chest bones
            Transform rChestTr = rInst.transform.Find("character_model/Reference/Hips/Spine/Spine1/chest");
            Transform rCogTr = rChestTr.Find("Reference/COG");
            foreach (var rb in restOut.bones) {
                Transform bt = rCogTr.Find(rb.name);
                if (bt != null) {
                    bt.localPosition = new Vector3(rb.localPos[0], rb.localPos[1], rb.localPos[2]);
                    bt.localRotation = new Quaternion(rb.localRot[0], rb.localRot[1], rb.localRot[2], rb.localRot[3]);
                }
            }

            var anim = rInst.GetComponent<Animator>();
            anim.applyRootMotion = true; anim.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            var chestAnim = rChestTr.GetComponent<Animator>();
            if (chestAnim != null) chestAnim.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            Transform hips = rInst.transform.Find("character_model/Reference/Hips");

            var graph = PlayableGraph.Create("VerifyCombinedSP2");
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var playBody = AnimationClipPlayable.Create(graph, compiledSp2);
            var outBody = AnimationPlayableOutput.Create(graph, "BodyAnimOut", anim);
            outBody.SetSourcePlayable(playBody);
            if (chestAnim != null) {
                var playChest = AnimationClipPlayable.Create(graph, compiledWingsSp2);
                var outChest = AnimationPlayableOutput.Create(graph, "ChestAnimOut", chestAnim);
                outChest.SetSourcePlayable(playChest);
            }

            GameObject lightGo = new GameObject("KeyLight"); Light l = lightGo.AddComponent<Light>(); l.type = LightType.Directional; l.intensity = 1.4f; lightGo.transform.rotation = Quaternion.Euler(35f, -145f, 0f);
            GameObject fillGo = new GameObject("FillLight"); Light lf = fillGo.AddComponent<Light>(); lf.type = LightType.Directional; lf.intensity = 0.6f; fillGo.transform.rotation = Quaternion.Euler(20f, 35f, 0f);
            GameObject camGo = new GameObject("VerifyCam"); Camera cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = new Color(0.12f, 0.14f, 0.18f, 1f);
            int w = 960, h = 720;
            RenderTexture rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32);
            Texture2D tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            cam.targetTexture = rt;
            string rendersDir = @"E:\Agent\TFTF-blender\renders\swoop";
            var shots = new Dictionary<int, string> {
                { 0,  "sp2_dyn_f00_folded.png" },
                { 15, "sp2_dyn_f15_cyclone_open.png" },
                { 35, "sp2_dyn_f35_foldback.png" },
                { 41, "sp2_dyn_f41_shot1.png" },
            };
            graph.Evaluate(0f);
            for (int f = 0; f <= totalFrames; f++) {
                if (f > 0) graph.Evaluate(1f / 30f);
                if (chestAnim == null) compiledWingsSp2.SampleAnimation(rChestTr.gameObject, f / 30f);
                if (shots.TryGetValue(f, out string pngName)) {
                    Vector3 focus = hips.position + new Vector3(0f, 1.2f, 0f);
                    camGo.transform.position = focus + new Vector3(16.0f, 4.5f, 12.0f);
                    camGo.transform.LookAt(focus);
                    cam.Render();
                    RenderTexture.active = rt; tex.ReadPixels(new Rect(0, 0, w, h), 0, 0); tex.Apply(); RenderTexture.active = null;
                    File.WriteAllBytes(Path.Combine(rendersDir, pngName), tex.EncodeToPNG());
                }
            }
            graph.Destroy(); cam.targetTexture = null; rt.Release();
            UnityEngine.Object.DestroyImmediate(rInst); UnityEngine.Object.DestroyImmediate(camGo);
            UnityEngine.Object.DestroyImmediate(lightGo); UnityEngine.Object.DestroyImmediate(fillGo);
            ramRenderBundle.Unload(true);
        } finally {
            if (ramBundle != null) ramBundle.Unload(true);
        }
    }
}

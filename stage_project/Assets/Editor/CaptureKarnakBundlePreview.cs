using System;
using System.IO;
using UnityEngine;
using UnityEditor;
using UnityEditor.SceneManagement;

public class CaptureKarnakBundlePreview {
    public static void Capture() {
        string bundlePath = @"d:\Agent\tftf\assets_redeco\karnak_merged.assetbundle";
        string outDir = @"C:\Users\lenovo\.gemini\antigravity\brain\431c26b9-f281-480d-a795-4a6e0cf68518";

        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

        AssetBundle.UnloadAllAssetBundles(true);
        AssetBundle ab = AssetBundle.LoadFromFile(bundlePath);
        if (ab == null) {
            Debug.LogError("[Preview] Failed to load bundle: " + bundlePath);
            return;
        }

        GameObject prefab = ab.LoadAsset<GameObject>("assets/bundles/scenes/karnak_merged/karnak_merged.prefab");
        if (prefab == null) {
            Debug.LogError("[Preview] Failed to load karnak_merged.prefab!");
            ab.Unload(true);
            return;
        }

        GameObject root = UnityEngine.Object.Instantiate(prefab);
        root.name = "karnak_merged_instance";

        // Disable all bundled lights to avoid stacked overexposure
        foreach (Light l in root.GetComponentsInChildren<Light>(true)) {
            l.enabled = false;
        }

        // Single balanced desert sunlight
        GameObject lightGo = new GameObject("PreviewSun");
        Light light = lightGo.AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = 0.85f;
        light.color = new Color(1.0f, 0.94f, 0.84f);
        lightGo.transform.rotation = Quaternion.Euler(45f, -35f, 0f);
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(0.28f, 0.25f, 0.21f);

        // Remap Android GLES shaders to clean Desktop Standard materials
        Shader stdShader = Shader.Find("Standard");
        foreach (Renderer r in root.GetComponentsInChildren<Renderer>(true)) {
            string goName = r.gameObject.name.ToLower();
            Material[] mats = r.sharedMaterials;
            if (mats == null) continue;
            Material[] newMats = new Material[mats.Length];
            for (int i = 0; i < mats.Length; i++) {
                Material m = mats[i];
                if (m == null) continue;
                Texture mainTex = null;
                if (m.HasProperty("_base_tex")) mainTex = m.GetTexture("_base_tex");
                if (mainTex == null && m.HasProperty("_MainTex")) mainTex = m.GetTexture("_MainTex");

                Material nm = new Material(stdShader);
                nm.name = m.name + "_Preview";
                if (mainTex != null) {
                    nm.SetTexture("_MainTex", mainTex);
                    nm.color = new Color(0.88f, 0.85f, 0.80f);
                } else if (goName.Contains("floor") || goName.Contains("metal")) {
                    nm.color = new Color(0.45f, 0.42f, 0.38f);
                } else if (goName.Contains("trrn") || goName.Contains("sand") || goName.Contains("dune")) {
                    nm.color = new Color(0.72f, 0.58f, 0.40f);
                } else {
                    nm.color = new Color(0.58f, 0.50f, 0.40f);
                }
                nm.SetFloat("_Metallic", 0.1f);
                nm.SetFloat("_Glossiness", 0.22f);
                newMats[i] = nm;
            }
            r.sharedMaterials = newMats;
        }

        // Disable particle systems for clean geometry preview
        foreach (ParticleSystem ps in root.GetComponentsInChildren<ParticleSystem>(true)) {
            ps.gameObject.SetActive(false);
        }

        // Add MeshColliders ONLY to ground/terrain/floor meshes (not pillars/buildings)
        foreach (MeshFilter mf in root.GetComponentsInChildren<MeshFilter>(true)) {
            string n = mf.gameObject.name.ToLower();
            if ((n.Contains("trrn") || n.Contains("terrain") || n.Contains("ground") || n.Contains("floor") || n.Contains("sand")) &&
                !n.Contains("pillar") && !n.Contains("wall") && !n.Contains("arch") && !n.Contains("ruin")) {
                if (mf.GetComponent<Collider>() == null && mf.sharedMesh != null) {
                    mf.gameObject.AddComponent<MeshCollider>();
                }
            }
        }

        // Reference fighters at center (9m tall)
        CreateFighterRef("P1_Ref", new Vector3(-3.0f, 4.5f, 0.0f), new Color(0.18f, 0.52f, 0.95f));
        CreateFighterRef("P2_Ref", new Vector3(3.0f, 4.5f, 0.0f), new Color(0.92f, 0.22f, 0.22f));

        // Find Volcanicus & Victorion
        Transform volc = FindDeepChild(root.transform, "Volcanicus_Colossus");
        Transform vic = FindDeepChild(root.transform, "Victorion_Colossus");
        if (volc == null || vic == null) {
            Debug.LogError("[Preview] Could not find Volcanicus_Colossus or Victorion_Colossus!");
            ab.Unload(true);
            return;
        }

        // Move both outside camera_wall (~77.5m) to R ~= 99m, avoiding left pillar
        Vector3 volcTargetXZ = new Vector3(-62.0f, 0.0f, 78.0f); // R = 99.64m
        Vector3 vicTargetXZ  = new Vector3( 68.0f, 0.0f, 72.0f); // R = 99.04m

        float volcGroundY = SampleGroundY(volcTargetXZ.x, volcTargetXZ.z, 1.5f);
        float vicGroundY  = SampleGroundY(vicTargetXZ.x, vicTargetXZ.z, 1.5f);

        volc.localPosition = new Vector3(volcTargetXZ.x, volcGroundY, volcTargetXZ.z);
        Vector3 dirVolc = (Vector3.zero - volc.position); dirVolc.y = 0;
        volc.rotation = Quaternion.LookRotation(dirVolc.normalized, Vector3.up);

        vic.localPosition = new Vector3(vicTargetXZ.x, vicGroundY + 2.63f, vicTargetXZ.z);
        Vector3 dirVic = (Vector3.zero - vic.position); dirVic.y = 0;
        vic.rotation = Quaternion.LookRotation(dirVic.normalized, Vector3.up);

        // Fine-tune feet grounding via SMR bounds
        float volcMinY = GetMinSkinnedY(volc.gameObject);
        if (!float.IsNaN(volcMinY)) {
            volc.position += new Vector3(0f, volcGroundY - volcMinY, 0f);
        }
        float vicMinY = GetMinSkinnedY(vic.gameObject);
        if (!float.IsNaN(vicMinY)) {
            vic.position += new Vector3(0f, vicGroundY - vicMinY, 0f);
        }

        Debug.Log($"[Preview] NEW Volcanicus: pos=({volc.localPosition.x:F2}, {volc.localPosition.y:F2}, {volc.localPosition.z:F2}), rot=({volc.localRotation.x:F5}, {volc.localRotation.y:F5}, {volc.localRotation.z:F5}, {volc.localRotation.w:F5}), scale={volc.localScale}, groundY={volcGroundY:F2}");
        Debug.Log($"[Preview] NEW Victorion : pos=({vic.localPosition.x:F2}, {vic.localPosition.y:F2}, {vic.localPosition.z:F2}), rot=({vic.localRotation.x:F5}, {vic.localRotation.y:F5}, {vic.localRotation.z:F5}, {vic.localRotation.w:F5}), scale={vic.localScale}, groundY={vicGroundY:F2}");

        // Render 1: Combat Camera View (exact TFTF combat framing)
        GameObject camGo = new GameObject("PreviewCamera");
        Camera cam = camGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.70f, 0.60f, 0.45f, 1.0f);
        cam.farClipPlane = 1500f;
        cam.fieldOfView = 56.0f;
        cam.cullingMask = ~0;

        camGo.transform.position = new Vector3(0.0f, 3.2f, -13.0f);
        camGo.transform.LookAt(new Vector3(0.0f, 4.0f, 20.0f));
        RenderToPng(cam, 1280, 720, Path.Combine(outDir, "karnak_preview_combat_99m.png"));

        // Draw reference rings for player_wall (R=65.5m, red) and camera_wall (R=77m, yellow) ONLY for overview shot
        CreateRing("PlayerWallRing", 65.5f, 1.8f, new Color(0.95f, 0.20f, 0.20f));
        CreateRing("CameraWallRing", 77.0f, 1.8f, new Color(0.95f, 0.85f, 0.15f));

        // Render 2: High overview showing arena floor, rings & both colossi
        cam.fieldOfView = 60.0f;
        camGo.transform.position = new Vector3(0.0f, 92.0f, -92.0f);
        camGo.transform.LookAt(new Vector3(0.0f, 4.0f, 35.0f));
        RenderToPng(cam, 1280, 720, Path.Combine(outDir, "karnak_preview_overview_99m.png"));

        Debug.Log("[Preview] DONE capturing both PNGs!");
        ab.Unload(true);
    }

    public static void CaptureRustDevastator() {
        string bundlePath = @"d:\Agent\tftf\assets_redeco\rust_merged.assetbundle";
        string outDir = @"C:\Users\lenovo\.gemini\antigravity\brain\431c26b9-f281-480d-a795-4a6e0cf68518";

        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

        AssetBundle.UnloadAllAssetBundles(true);
        AssetBundle ab = AssetBundle.LoadFromFile(bundlePath);
        if (ab == null) {
            Debug.LogError("[Preview] Failed to load bundle: " + bundlePath);
            return;
        }

        GameObject prefab = ab.LoadAsset<GameObject>("assets/bundles/scenes/rust_merged/rust_merged.prefab");
        if (prefab == null) {
            Debug.LogError("[Preview] Failed to load rust_merged.prefab!");
            ab.Unload(true);
            return;
        }

        GameObject root = UnityEngine.Object.Instantiate(prefab);
        root.name = "rust_merged_instance";

        foreach (Light l in root.GetComponentsInChildren<Light>(true)) {
            l.enabled = false;
        }

        GameObject lightGo = new GameObject("PreviewSun");
        Light light = lightGo.AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = 0.85f;
        light.color = new Color(1.0f, 0.90f, 0.78f);
        lightGo.transform.rotation = Quaternion.Euler(45f, -35f, 0f);
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(0.28f, 0.23f, 0.19f);

        Shader stdShader = Shader.Find("Standard");
        foreach (Renderer r in root.GetComponentsInChildren<Renderer>(true)) {
            string goName = r.gameObject.name.ToLower();
            Material[] mats = r.sharedMaterials;
            if (mats == null) continue;
            Material[] newMats = new Material[mats.Length];
            for (int i = 0; i < mats.Length; i++) {
                Material m = mats[i];
                if (m == null) continue;
                Texture mainTex = null;
                if (m.HasProperty("_base_tex")) mainTex = m.GetTexture("_base_tex");
                if (mainTex == null && m.HasProperty("_MainTex")) mainTex = m.GetTexture("_MainTex");

                Material nm = new Material(stdShader);
                nm.name = m.name + "_Preview";
                if (mainTex != null) {
                    nm.SetTexture("_MainTex", mainTex);
                    nm.color = new Color(0.88f, 0.84f, 0.78f);
                } else if (goName.Contains("devastator")) {
                    nm.color = new Color(0.45f, 0.72f, 0.28f);
                } else if (goName.Contains("floor") || goName.Contains("ground") || goName.Contains("trrn") || goName.Contains("sand") || goName.Contains("rust")) {
                    nm.color = new Color(0.55f, 0.36f, 0.24f);
                } else {
                    nm.color = new Color(0.46f, 0.35f, 0.28f);
                }
                nm.SetFloat("_Metallic", 0.12f);
                nm.SetFloat("_Glossiness", 0.22f);
                newMats[i] = nm;
            }
            r.sharedMaterials = newMats;
        }

        foreach (ParticleSystem ps in root.GetComponentsInChildren<ParticleSystem>(true)) {
            ps.gameObject.SetActive(false);
        }

        foreach (MeshFilter mf in root.GetComponentsInChildren<MeshFilter>(true)) {
            string n = mf.gameObject.name.ToLower();
            if ((n.Contains("trrn") || n.Contains("terrain") || n.Contains("ground") || n.Contains("floor") || n.Contains("sand") || n.Contains("rust")) &&
                !n.Contains("pillar") && !n.Contains("wall") && !n.Contains("arch") && !n.Contains("pipe")) {
                if (mf.GetComponent<Collider>() == null && mf.sharedMesh != null) {
                    mf.gameObject.AddComponent<MeshCollider>();
                }
            }
        }

        CreateFighterRef("P1_Ref", new Vector3(-3.0f, 4.5f, 0.0f), new Color(0.18f, 0.52f, 0.95f));
        CreateFighterRef("P2_Ref", new Vector3(3.0f, 4.5f, 0.0f), new Color(0.92f, 0.22f, 0.22f));

        Transform dev = FindDeepChild(root.transform, "Devastator_Colossus");
        if (dev == null) {
            Debug.LogError("[Preview] Could not find Devastator_Colossus!");
            ab.Unload(true);
            return;
        }

        // Sample combined robot pose (~7.0s in PingPong clip, or mid-clip)
        AnimationClip[] clips = ab.LoadAllAssets<AnimationClip>();
        if (clips != null && clips.Length > 0) {
            AnimationClip targetClip = clips[0];
            float sampleT = Mathf.Min(7.0f, targetClip.length * 0.5f);
            Animator anim = dev.GetComponentInChildren<Animator>(true);
            GameObject sampleTarget = anim != null ? anim.gameObject : dev.gameObject;
            targetClip.SampleAnimation(sampleTarget, sampleT);
            Debug.Log($"[Preview] Sampled Devastator clip '{targetClip.name}' (len={targetClip.length:F2}s) at t={sampleT:F2}s");
        }

        // Move Devastator to R = 99m (straight behind arena center, slightly offset or centered)
        Vector3 devTargetXZ = new Vector3(0.0f, 0.0f, 99.0f);
        float devGroundY = SampleGroundY(devTargetXZ.x, devTargetXZ.z, 0.0f);

        dev.localPosition = new Vector3(devTargetXZ.x, devGroundY, devTargetXZ.z);
        dev.localScale = new Vector3(650.0f, 650.0f, 650.0f);
        Vector3 dirDev = (Vector3.zero - dev.position); dirDev.y = 0;
        dev.rotation = Quaternion.LookRotation(dirDev.normalized, Vector3.up);

        float devMinY = GetMinSkinnedY(dev.gameObject);
        if (!float.IsNaN(devMinY)) {
            dev.position += new Vector3(0f, devGroundY - devMinY, 0f);
        }

        Debug.Log($"[Preview] NEW Devastator: pos=({dev.localPosition.x:F2}, {dev.localPosition.y:F2}, {dev.localPosition.z:F2}), rot=({dev.localRotation.x:F5}, {dev.localRotation.y:F5}, {dev.localRotation.z:F5}, {dev.localRotation.w:F5}), scale={dev.localScale}, groundY={devGroundY:F2}");

        GameObject camGo = new GameObject("PreviewCamera");
        Camera cam = camGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.58f, 0.42f, 0.30f, 1.0f);
        cam.farClipPlane = 1500f;
        cam.fieldOfView = 56.0f;
        cam.cullingMask = ~0;

        camGo.transform.position = new Vector3(0.0f, 3.2f, -13.0f);
        camGo.transform.LookAt(new Vector3(0.0f, 4.0f, 20.0f));
        RenderToPng(cam, 1280, 720, Path.Combine(outDir, "rust_preview_combat_99m.png"));

        CreateRing("PlayerWallRing", 65.5f, 1.8f, new Color(0.95f, 0.20f, 0.20f));

        cam.fieldOfView = 60.0f;
        camGo.transform.position = new Vector3(0.0f, 92.0f, -92.0f);
        camGo.transform.LookAt(new Vector3(0.0f, 4.0f, 35.0f));
        RenderToPng(cam, 1280, 720, Path.Combine(outDir, "rust_preview_overview_99m.png"));

        Debug.Log("[Preview] DONE capturing Rust Devastator PNGs!");
        ab.Unload(true);
    }

    static Transform FindDeepChild(Transform parent, string name) {
        if (parent.name == name) return parent;
        for (int i = 0; i < parent.childCount; i++) {
            Transform r = FindDeepChild(parent.GetChild(i), name);
            if (r != null) return r;
        }
        return null;
    }

    static void CreateFighterRef(string name, Vector3 pos, Color col) {
        GameObject g = GameObject.CreatePrimitive(PrimitiveType.Capsule);
        g.name = name;
        g.transform.position = pos;
        g.transform.localScale = new Vector3(2.2f, 4.5f, 2.2f);
        Material m = new Material(Shader.Find("Standard"));
        m.color = col;
        g.GetComponent<Renderer>().sharedMaterial = m;
    }

    static void CreateRing(string name, float radius, float y, Color col) {
        GameObject ring = new GameObject(name);
        LineRenderer lr = ring.AddComponent<LineRenderer>();
        lr.useWorldSpace = true;
        lr.loop = true;
        lr.positionCount = 72;
        lr.startWidth = 1.2f;
        lr.endWidth = 1.2f;
        Material m = new Material(Shader.Find("Unlit/Color"));
        m.color = col;
        lr.sharedMaterial = m;
        for (int i = 0; i < 72; i++) {
            float a = i * Mathf.PI * 2.0f / 72.0f;
            lr.SetPosition(i, new Vector3(Mathf.Cos(a) * radius, y, Mathf.Sin(a) * radius));
        }
    }

    static float SampleGroundY(float x, float z, float fallbackY) {
        Ray ray = new Ray(new Vector3(x, 60.0f, z), Vector3.down);
        RaycastHit[] hits = Physics.RaycastAll(ray, 100.0f);
        float bestY = float.NegativeInfinity;
        foreach (var h in hits) {
            if (h.point.y > bestY && h.point.y < 8.0f && h.point.y > -5.0f) {
                bestY = h.point.y;
            }
        }
        return float.IsNegativeInfinity(bestY) ? fallbackY : bestY;
    }

    static float GetMinSkinnedY(GameObject go) {
        float minY = float.PositiveInfinity;
        foreach (var smr in go.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
            if (smr.bounds.min.y < minY) minY = smr.bounds.min.y;
        }
        return float.IsPositiveInfinity(minY) ? float.NaN : minY;
    }

    static void RenderToPng(Camera cam, int width, int height, string outPath) {
        RenderTexture rt = new RenderTexture(width, height, 24);
        cam.targetTexture = rt;
        Texture2D tex = new Texture2D(width, height, TextureFormat.RGB24, false);
        cam.Render();
        RenderTexture.active = rt;
        tex.ReadPixels(new Rect(0, 0, width, height), 0, 0);
        tex.Apply();
        cam.targetTexture = null;
        RenderTexture.active = null;
        UnityEngine.Object.DestroyImmediate(rt);
        File.WriteAllBytes(outPath, tex.EncodeToPNG());
        UnityEngine.Object.DestroyImmediate(tex);
        Debug.Log("[Preview] Saved: " + outPath);
    }
}

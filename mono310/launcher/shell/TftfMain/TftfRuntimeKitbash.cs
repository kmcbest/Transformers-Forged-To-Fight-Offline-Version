using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using EB;
using EB.MoveEditor;
using UnityEngine;

/// <summary>
/// Runtime AssetBundle-free kitbashing engine.
/// Reads Server/data/runtime_kitbash.json and dynamically:
///   1) Loads donor character prefabs via TFormAssetManager and registers their PrefabLib pools;
///   2) Clones &amp; tints donor projectile/FX prefabs (prefab_clones) into isolated pools without mutating donors;
///   3) Swaps target MoveInfo definitions &amp; AnimatorOverrideController clips (supports cross-slot target_anim_match/donor_anim_match);
///   4) Swaps PrefabMoveEvent / ProjectileMoveEvent PrefabNames (prefab_swaps) and overrides spawn ReferencePoint/Offsets (event_overrides).
/// Works identically in both live combat (BattleArbiterInitState) and Bot Showcase (TftfBotShowcase).
/// </summary>
public static class TftfRuntimeKitbash
{
    private static bool _configLoaded;
    private static Hashtable _configRoot;
    private static readonly Dictionary<string, GameObject> _clonedPrefabs = new Dictionary<string, GameObject>(StringComparer.OrdinalIgnoreCase);
    private static readonly Dictionary<string, GameObject> _clonedSp3Stages = new Dictionary<string, GameObject>(StringComparer.OrdinalIgnoreCase);

    public static GameObject GetClonedPrefab(string name)
    {
        if (string.IsNullOrEmpty(name)) return null;
        GameObject go;
        return _clonedPrefabs.TryGetValue(name, out go) ? go : null;
    }

    private static Hashtable GetBotConfig(string modelId)
    {
        if (string.IsNullOrEmpty(modelId)) return null;
        if (!_configLoaded)
        {
            _configLoaded = true;
            try
            {
                string path = Path.Combine(Application.persistentDataPath, "tftf/Server/data/runtime_kitbash.json");
                if (File.Exists(path))
                {
                    _configRoot = EB.JSON.Parse(File.ReadAllText(path)) as Hashtable;
                    EB.Debug.Log("[TftfKitbash] Loaded runtime_kitbash.json entries=" + (_configRoot != null ? _configRoot.Count : 0));
                }
            }
            catch (Exception e)
            {
                EB.Debug.LogWarning("[TftfKitbash] Failed to load runtime_kitbash.json: " + e.Message);
            }
        }
        if (_configRoot == null) return null;
        if (_configRoot.ContainsKey(modelId)) return _configRoot[modelId] as Hashtable;
        string lower = modelId.ToLowerInvariant();
        if (_configRoot.ContainsKey(lower)) return _configRoot[lower] as Hashtable;
        foreach (DictionaryEntry kv in _configRoot)
        {
            string k = kv.Key as string;
            if (k != null && string.Equals(k, modelId, StringComparison.OrdinalIgnoreCase))
            {
                return kv.Value as Hashtable;
            }
        }
        return null;
    }

    public static bool HasConfig(string modelId)
    {
        return GetBotConfig(modelId) != null;
    }

    private static float ToFloat(object val, float fallback)
    {
        if (val == null) return fallback;
        try { return Convert.ToSingle(val); } catch { return fallback; }
    }

    private static int ToInt(object val, int fallback)
    {
        if (val == null) return fallback;
        try { return Convert.ToInt32(val); } catch { return fallback; }
    }

    private static bool ToBool(object val)
    {
        if (val == null) return false;
        try { return Convert.ToBoolean(val); } catch { return false; }
    }

    private static string FindFirstChildMeshName(Transform parent)
    {
        if (parent == null) return null;
        for (int i = 0; i < parent.childCount; i++)
        {
            Transform c = parent.GetChild(i);
            if (c == null) continue;
            if (c.GetComponent<SkinnedMeshRenderer>() != null || c.GetComponent<MeshRenderer>() != null)
            {
                return c.name;
            }
        }
        return null;
    }

    private static string ReplaceIgnoreCase(string src, string oldVal, string newVal)
    {
        if (string.IsNullOrEmpty(src) || string.IsNullOrEmpty(oldVal) || newVal == null) return src;
        if (string.Equals(oldVal, newVal, StringComparison.OrdinalIgnoreCase)) return src;
        int idx = src.IndexOf(oldVal, StringComparison.OrdinalIgnoreCase);
        if (idx < 0) return src;
        var sb = new System.Text.StringBuilder(src.Length + 64);
        int pos = 0;
        while (idx >= 0)
        {
            sb.Append(src, pos, idx - pos);
            sb.Append(newVal);
            pos = idx + oldVal.Length;
            idx = src.IndexOf(oldVal, pos, StringComparison.OrdinalIgnoreCase);
        }
        sb.Append(src, pos, src.Length - pos);
        return sb.ToString();
    }

    private static GameObject CloneAndRetargetSp3Stage(GameObject donorStagePrefab, GameObject donorBotPrefab, GameObject targetGo, string modelId)
    {
        if (donorStagePrefab == null || donorBotPrefab == null || targetGo == null) return donorStagePrefab;
        string cacheKey = modelId + "|" + targetGo.name + "|" + donorStagePrefab.name;
        GameObject cached;
        if (_clonedSp3Stages.TryGetValue(cacheKey, out cached) && cached != null)
        {
            TFormMatineeStage cst = cached.GetComponent<TFormMatineeStage>();
            if (cst != null && cst.matineeData != null && !string.IsNullOrEmpty(cst.matineeData.jSONData))
            {
                MirrorMissingSp3AttachBones(donorBotPrefab, targetGo, cst.matineeData.jSONData);
            }
            return cached;
        }

        GameObject stageClone = UnityEngine.Object.Instantiate(donorStagePrefab);
        stageClone.name = donorStagePrefab.name + "_kb_" + modelId;
        stageClone.SetActive(false);
        UnityEngine.Object.DontDestroyOnLoad(stageClone);

        TFormMatineeStage st = stageClone.GetComponent<TFormMatineeStage>();
        if (st != null && st.matineeData != null && !string.IsNullOrEmpty(st.matineeData.jSONData))
        {
            st.matineeData = UnityEngine.Object.Instantiate(st.matineeData);
            string json = st.matineeData.jSONData;

            string donorRoot = donorBotPrefab.name;
            string targetRoot = targetGo.name;
            json = ReplaceIgnoreCase(json, "|" + donorRoot + "|Actor0_locator", "|" + targetRoot + "|Actor0_locator");

            Transform dCharModel = donorBotPrefab.transform.Find("character_model");
            Transform tCharModel = targetGo.transform.Find("character_model");
            string dRobotMesh = FindFirstChildMeshName(dCharModel);
            string tRobotMesh = FindFirstChildMeshName(tCharModel);
            if (!string.IsNullOrEmpty(dRobotMesh) && !string.IsNullOrEmpty(tRobotMesh))
            {
                json = ReplaceIgnoreCase(json, dRobotMesh, tRobotMesh);
            }

            Animator dVeh = FindVehiclePropAnimator(donorBotPrefab);
            Animator tVeh = FindVehiclePropAnimator(targetGo);
            string dVehMesh = FindFirstChildMeshName(dVeh != null ? dVeh.transform : null);
            string tVehMesh = FindFirstChildMeshName(tVeh != null ? tVeh.transform : null);
            if (!string.IsNullOrEmpty(dVehMesh) && !string.IsNullOrEmpty(tVehMesh))
            {
                json = ReplaceIgnoreCase(json, dVehMesh, tVehMesh);
            }

            st.matineeData.jSONData = json;
            EB.Debug.Log("[TftfKitbash] Retargeted SP3 stage '" + stageClone.name + "' root=" + donorRoot + "->" + targetRoot +
                         " robotMesh=" + (dRobotMesh ?? "?") + "->" + (tRobotMesh ?? "?") +
                         " vehMesh=" + (dVehMesh ?? "?") + "->" + (tVehMesh ?? "?"));

            MirrorMissingSp3AttachBones(donorBotPrefab, targetGo, json);
        }

        _clonedSp3Stages[cacheKey] = stageClone;
        return stageClone;
    }

    private static Transform FindDescendantByName(Transform root, string exactName)
    {
        if (root == null || string.IsNullOrEmpty(exactName)) return null;
        if (string.Equals(root.name, exactName, StringComparison.OrdinalIgnoreCase)) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            Transform r = FindDescendantByName(root.GetChild(i), exactName);
            if (r != null) return r;
        }
        return null;
    }

    // Mirrors donor-exclusive FX attach bones (e.g. Ramjet's chop1_gun_FX) onto targetGo under the nearest shared ancestor bone (e.g. COG)
    private static void MirrorMissingSp3AttachBones(GameObject donorBotPrefab, GameObject targetGo, string matineeJson)
    {
        if (donorBotPrefab == null || targetGo == null || string.IsNullOrEmpty(matineeJson)) return;
        try
        {
            Hashtable root = EB.JSON.Parse(matineeJson) as Hashtable;
            Hashtable tracks = root != null ? root["TRACKS"] as Hashtable : null;
            if (tracks == null) return;

            HashSet<string> needed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (DictionaryEntry tk in tracks)
            {
                Hashtable tv = tk.Value as Hashtable;
                if (tv == null) continue;
                foreach (DictionaryEntry ek in tv)
                {
                    Hashtable ev = ek.Value as Hashtable;
                    if (ev == null) continue;
                    string tt = ev["tt"] as string;
                    if (string.IsNullOrEmpty(tt) || tt.IndexOf("AttachToTransform", StringComparison.OrdinalIgnoreCase) < 0) continue;
                    string pn = ev["pn"] as string;
                    string tn = ev["tn"] as string;
                    if (string.Equals(pn, "Actor0_locator", StringComparison.OrdinalIgnoreCase) && !string.IsNullOrEmpty(tn))
                    {
                        needed.Add(tn);
                    }
                }
            }

            foreach (string boneName in needed)
            {
                if (FindDescendantByName(targetGo.transform, boneName) != null) continue;
                Transform dNode = FindDescendantByName(donorBotPrefab.transform, boneName);
                if (dNode == null) continue;

                // Walk up donor hierarchy to find nearest shared ancestor bone on targetGo
                Transform dAnc = dNode.parent;
                Transform tAnc = null;
                while (dAnc != null)
                {
                    tAnc = FindDescendantByName(targetGo.transform, dAnc.name);
                    if (tAnc != null) break;
                    dAnc = dAnc.parent;
                }
                if (dAnc == null || tAnc == null) continue;

                GameObject proxy = new GameObject(boneName);
                proxy.transform.SetParent(tAnc, false);
                proxy.transform.localPosition = dAnc.InverseTransformPoint(dNode.position);
                proxy.transform.localRotation = Quaternion.Inverse(dAnc.rotation) * dNode.rotation;
                proxy.transform.localScale = Vector3.one;
                EB.Debug.Log("[TftfKitbash] Mirrored SP3 attach bone '" + boneName + "' under shared ancestor '" + tAnc.name + "'");
            }
        }
        catch (Exception ex)
        {
            EB.Debug.LogWarning("[TftfKitbash] MirrorMissingSp3AttachBones failed: " + ex.Message);
        }
    }

    private static Animator FindVehiclePropAnimator(GameObject root)
    {
        if (root == null) return null;
        Animator[] anims = root.GetComponentsInChildren<Animator>(true);
        for (int i = 0; i < anims.Length; i++)
        {
            Animator a = anims[i];
            if (a == null || a.gameObject == root) continue;
            string n = a.gameObject.name;
            if (string.Equals(n, "transformed", StringComparison.OrdinalIgnoreCase) ||
                n.IndexOf("vehicle", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                return a;
            }
        }
        return null;
    }

    private static void SwapVehiclePropClips(GameObject targetGo, GameObject donorPrefab, string animMatch)
    {
        if (targetGo == null || donorPrefab == null || string.IsNullOrEmpty(animMatch)) return;
        Animator tVeh = FindVehiclePropAnimator(targetGo);
        Animator dVeh = FindVehiclePropAnimator(donorPrefab);
        if (tVeh == null || dVeh == null) return;
        AnimatorOverrideController tOrig = tVeh.runtimeAnimatorController as AnimatorOverrideController;
        AnimatorOverrideController dOrig = dVeh.runtimeAnimatorController as AnimatorOverrideController;
        if (tOrig == null || dOrig == null) return;

        List<KeyValuePair<AnimationClip, AnimationClip>> dOv = new List<KeyValuePair<AnimationClip, AnimationClip>>(dOrig.overridesCount);
        dOrig.GetOverrides(dOv);
        AnimationClip donorClip = null;
        for (int i = 0; i < dOv.Count; i++)
        {
            AnimationClip dk = dOv[i].Key;
            AnimationClip dv = dOv[i].Value;
            AnimationClip eff = dv != null ? dv : dk;
            if (eff == null) continue;
            string kn = dk != null ? dk.name : string.Empty;
            if (kn.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0 ||
                eff.name.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
            if (kn.IndexOf(animMatch, StringComparison.OrdinalIgnoreCase) >= 0 ||
                eff.name.IndexOf(animMatch, StringComparison.OrdinalIgnoreCase) >= 0)
            {
                donorClip = eff;
                break;
            }
        }
        if (donorClip == null) return;

        AnimatorOverrideController cloned = new AnimatorOverrideController(tOrig.runtimeAnimatorController);
        List<KeyValuePair<AnimationClip, AnimationClip>> tOv = new List<KeyValuePair<AnimationClip, AnimationClip>>(tOrig.overridesCount);
        tOrig.GetOverrides(tOv);
        bool dirty = false;
        for (int i = 0; i < tOv.Count; i++)
        {
            AnimationClip tk = tOv[i].Key;
            AnimationClip tv = tOv[i].Value;
            string tkn = tk != null ? tk.name : string.Empty;
            string tvn = tv != null ? tv.name : string.Empty;
            if (tkn.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0 ||
                tvn.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
            if (tkn.IndexOf(animMatch, StringComparison.OrdinalIgnoreCase) >= 0 ||
                tvn.IndexOf(animMatch, StringComparison.OrdinalIgnoreCase) >= 0)
            {
                tOv[i] = new KeyValuePair<AnimationClip, AnimationClip>(tk, donorClip);
                dirty = true;
                EB.Debug.Log("[TftfKitbash] Swapped Vehicle AnimClip [" + tkn + "] -> " + donorClip.name);
            }
        }
        if (dirty)
        {
            cloned.ApplyOverrides(tOv);
            tVeh.runtimeAnimatorController = cloned;
            tVeh.Rebind();
        }
    }

    private static bool TryParseVec3(object obj, out Vector3 v)
    {
        v = Vector3.zero;
        ArrayList arr = obj as ArrayList;
        if (arr == null || arr.Count < 3) return false;
        v = new Vector3(ToFloat(arr[0], 0f), ToFloat(arr[1], 0f), ToFloat(arr[2], 0f));
        return true;
    }

    private static EB.MoveEditor.Space ParseSpace(object obj, EB.MoveEditor.Space fallback)
    {
        if (obj == null) return fallback;
        string s = obj as string;
        if (!string.IsNullOrEmpty(s))
        {
            if (string.Equals(s, "Root", StringComparison.OrdinalIgnoreCase)) return EB.MoveEditor.Space.Root;
            if (string.Equals(s, "Local", StringComparison.OrdinalIgnoreCase)) return EB.MoveEditor.Space.Local;
            if (string.Equals(s, "World", StringComparison.OrdinalIgnoreCase)) return EB.MoveEditor.Space.World;
            if (string.Equals(s, "Camera", StringComparison.OrdinalIgnoreCase)) return EB.MoveEditor.Space.Camera;
        }
        int iv = ToInt(obj, (int)fallback);
        if (iv >= 0 && iv <= 3) return (EB.MoveEditor.Space)iv;
        return fallback;
    }

    private static ReferenceType ParseRefType(object obj, ReferenceType fallback)
    {
        if (obj == null) return fallback;
        string s = obj as string;
        if (!string.IsNullOrEmpty(s))
        {
            if (string.Equals(s, "HumanBodyBones", StringComparison.OrdinalIgnoreCase)) return ReferenceType.HumanBodyBones;
            if (string.Equals(s, "Custom", StringComparison.OrdinalIgnoreCase)) return ReferenceType.Custom;
            if (string.Equals(s, "Root", StringComparison.OrdinalIgnoreCase)) return ReferenceType.Root;
            if (string.Equals(s, "SpawnReference", StringComparison.OrdinalIgnoreCase)) return ReferenceType.SpawnReference;
            if (string.Equals(s, "HitPoint", StringComparison.OrdinalIgnoreCase)) return ReferenceType.HitPoint;
            if (string.Equals(s, "SteadyHips", StringComparison.OrdinalIgnoreCase)) return ReferenceType.SteadyHips;
        }
        int iv = ToInt(obj, (int)fallback);
        if (iv >= 0 && iv <= 5) return (ReferenceType)iv;
        return fallback;
    }

    private static GameObject FindPrefabInSources(string prefabName, Dictionary<string, GameObject> donorPrefabs, GameObject targetGo)
    {
        if (string.IsNullOrEmpty(prefabName)) return null;
        GameObject cached;
        if (_clonedPrefabs.TryGetValue(prefabName, out cached) && cached != null)
        {
            return cached;
        }
        HashSet<GameObject> visited = new HashSet<GameObject>();
        foreach (KeyValuePair<string, GameObject> kv in donorPrefabs)
        {
            GameObject found = FindPrefabInGo(kv.Value, prefabName, visited);
            if (found != null) return found;
        }
        if (targetGo != null)
        {
            GameObject found = FindPrefabInGo(targetGo, prefabName, visited);
            if (found != null) return found;
        }
        return null;
    }

    private static GameObject FindPrefabInGo(GameObject root, string prefabName, HashSet<GameObject> visited)
    {
        if (root == null || !visited.Add(root)) return null;
        PrefabLib[] libs = root.GetComponentsInChildren<PrefabLib>(true);
        for (int i = 0; i < libs.Length; i++)
        {
            if (libs[i] == null || libs[i].PrefabList == null) continue;
            for (int j = 0; j < libs[i].PrefabList.Count; j++)
            {
                PrefabLib.PrefabItem item = libs[i].PrefabList[j];
                if (item == null || item.Prefab == null) continue;
                if (string.Equals(item.Prefab.name, prefabName, StringComparison.OrdinalIgnoreCase))
                {
                    return item.Prefab;
                }
                GameObject nested = FindPrefabInGo(item.Prefab, prefabName, visited);
                if (nested != null) return nested;
            }
        }
        return null;
    }

    private static Color TintPreservingAlpha(Color orig, Color tint, float boost)
    {
        float luma = Mathf.Clamp01(0.299f * orig.r + 0.587f * orig.g + 0.114f * orig.b);
        float strength = Mathf.Max(0.75f, luma);
        return new Color(tint.r * strength * boost, tint.g * strength * boost, tint.b * strength * boost, orig.a);
    }

    private static Gradient TintGradient(Gradient orig, Color tint, float boost)
    {
        if (orig == null) return null;
        Gradient g = new Gradient();
        GradientColorKey[] ckeys = orig.colorKeys;
        GradientColorKey[] nkeys = new GradientColorKey[ckeys.Length];
        for (int i = 0; i < ckeys.Length; i++)
        {
            Color c = TintPreservingAlpha(ckeys[i].color, tint, boost);
            nkeys[i] = new GradientColorKey(new Color(c.r, c.g, c.b, 1f), ckeys[i].time);
        }
        g.SetKeys(nkeys, orig.alphaKeys);
        return g;
    }

    private static void ApplyTintRecursive(GameObject root, Color tint, float emissiveBoost)
    {
        if (root == null) return;

        // 1. ParticleSystems
        ParticleSystem[] pss = root.GetComponentsInChildren<ParticleSystem>(true);
        for (int i = 0; i < pss.Length; i++)
        {
            ParticleSystem ps = pss[i];
            if (ps == null) continue;
            ParticleSystem.MainModule main = ps.main;
            ParticleSystem.MinMaxGradient sc = main.startColor;
            switch (sc.mode)
            {
                case ParticleSystemGradientMode.Color:
                    main.startColor = new ParticleSystem.MinMaxGradient(TintPreservingAlpha(sc.color, tint, 1f));
                    break;
                case ParticleSystemGradientMode.TwoColors:
                    main.startColor = new ParticleSystem.MinMaxGradient(
                        TintPreservingAlpha(sc.colorMin, tint, 1f),
                        TintPreservingAlpha(sc.colorMax, tint, 1f));
                    break;
                case ParticleSystemGradientMode.Gradient:
                    main.startColor = new ParticleSystem.MinMaxGradient(TintGradient(sc.gradient, tint, 1f));
                    break;
                case ParticleSystemGradientMode.TwoGradients:
                    main.startColor = new ParticleSystem.MinMaxGradient(
                        TintGradient(sc.gradientMin, tint, 1f),
                        TintGradient(sc.gradientMax, tint, 1f));
                    break;
            }
            ParticleSystem.ColorOverLifetimeModule col = ps.colorOverLifetime;
            if (col.enabled)
            {
                ParticleSystem.MinMaxGradient cg = col.color;
                if (cg.mode == ParticleSystemGradientMode.Gradient)
                {
                    col.color = new ParticleSystem.MinMaxGradient(TintGradient(cg.gradient, tint, 1f));
                }
                else if (cg.mode == ParticleSystemGradientMode.TwoGradients)
                {
                    col.color = new ParticleSystem.MinMaxGradient(
                        TintGradient(cg.gradientMin, tint, 1f),
                        TintGradient(cg.gradientMax, tint, 1f));
                }
            }
        }

        // 2. Renderers (clone sharedMaterials so donor assets are never mutated)
        Renderer[] renderers = root.GetComponentsInChildren<Renderer>(true);
        Dictionary<Material, Material> matCache = new Dictionary<Material, Material>();
        for (int i = 0; i < renderers.Length; i++)
        {
            Renderer r = renderers[i];
            if (r == null) continue;
            Material[] shared = r.sharedMaterials;
            if (shared == null || shared.Length == 0) continue;
            Material[] cloned = new Material[shared.Length];
            bool changed = false;
            for (int m = 0; m < shared.Length; m++)
            {
                Material src = shared[m];
                if (src == null) continue;
                Material dst;
                if (!matCache.TryGetValue(src, out dst))
                {
                    dst = new Material(src);
                    dst.name = src.name + "_tinted";
                    if (dst.HasProperty("_emissive_intensity_col"))
                    {
                        Color c = dst.GetColor("_emissive_intensity_col");
                        dst.SetColor("_emissive_intensity_col", new Color(tint.r * emissiveBoost, tint.g * emissiveBoost, tint.b * emissiveBoost, c.a));
                    }
                    if (dst.HasProperty("_TintColor"))
                    {
                        Color c = dst.GetColor("_TintColor");
                        dst.SetColor("_TintColor", new Color(tint.r, tint.g, tint.b, c.a));
                    }
                    if (dst.HasProperty("_Color"))
                    {
                        Color c = dst.GetColor("_Color");
                        dst.SetColor("_Color", new Color(tint.r, tint.g, tint.b, c.a));
                    }
                    if (dst.HasProperty("_EmissionColor"))
                    {
                        Color c = dst.GetColor("_EmissionColor");
                        if (c.r + c.g + c.b > 0.01f)
                        {
                            dst.SetColor("_EmissionColor", new Color(tint.r * emissiveBoost, tint.g * emissiveBoost, tint.b * emissiveBoost, c.a));
                        }
                    }
                    matCache[src] = dst;
                }
                cloned[m] = dst;
                changed = true;
            }
            if (changed) r.sharedMaterials = cloned;
        }

        // 3. Lights
        Light[] lights = root.GetComponentsInChildren<Light>(true);
        for (int i = 0; i < lights.Length; i++)
        {
            if (lights[i] != null) lights[i].color = tint;
        }

        // 4. TrailRenderers
        TrailRenderer[] trails = root.GetComponentsInChildren<TrailRenderer>(true);
        for (int i = 0; i < trails.Length; i++)
        {
            TrailRenderer tr = trails[i];
            if (tr == null) continue;
            tr.startColor = new Color(tint.r, tint.g, tint.b, tr.startColor.a);
            tr.endColor = new Color(tint.r, tint.g, tint.b, tr.endColor.a);
        }
    }

    private static void ProcessPrefabClones(ArrayList prefabClones, Dictionary<string, GameObject> donorPrefabs, GameObject targetGo)
    {
        if (prefabClones == null || prefabClones.Count == 0) return;
        for (int i = 0; i < prefabClones.Count; i++)
        {
            Hashtable pc = prefabClones[i] as Hashtable;
            if (pc == null) continue;
            string newName = pc["name"] as string;
            string srcName = pc["source"] as string;
            if (string.IsNullOrEmpty(newName) || string.IsNullOrEmpty(srcName)) continue;

            int amount = ToInt(pc["amount"], 3);
            if (amount < 1) amount = 1;

            GameObject clone;
            if (_clonedPrefabs.TryGetValue(newName, out clone) && clone != null)
            {
                PrefabLib.RegisterPrefab(clone, amount, string.Empty);
                continue;
            }

            GameObject srcPrefab = FindPrefabInSources(srcName, donorPrefabs, targetGo);
            if (srcPrefab == null)
            {
                EB.Debug.LogWarning("[TftfKitbash] prefab_clone source not found: " + srcName + " (for " + newName + ")");
                continue;
            }

            clone = UnityEngine.Object.Instantiate(srcPrefab);
            clone.name = newName;
            clone.SetActive(false);
            UnityEngine.Object.DontDestroyOnLoad(clone);

            bool hideMeshes = pc.ContainsKey("hide_meshes") && ToBool(pc["hide_meshes"]);
            if (hideMeshes)
            {
                TftfHideMeshesRuntime.HideNow(clone);
                if (clone.GetComponent<TftfHideMeshesRuntime>() == null)
                {
                    clone.AddComponent<TftfHideMeshesRuntime>();
                }
            }

            string tintHex = pc["tint"] as string;
            if (!string.IsNullOrEmpty(tintHex))
            {
                Color tintColor;
                if (ColorUtility.TryParseHtmlString(tintHex, out tintColor))
                {
                    float boost = ToFloat(pc["emissive_boost"], 1.3f);
                    ApplyTintRecursive(clone, tintColor, boost);
                }
            }

            Hashtable subSwaps = pc["sub_prefab_swaps"] as Hashtable;
            if (subSwaps != null && subSwaps.Count > 0)
            {
                MoveSet cloneMs = clone.GetComponent<MoveSet>();
                if (cloneMs != null && cloneMs._moves != null)
                {
                    int patchedCount = 0;
                    for (int m = 0; m < cloneMs._moves.Count; m++)
                    {
                        MoveInfo mi = cloneMs._moves[m];
                        if (mi == null || mi._asset == null) continue;
                        string json = mi._asset.text;
                        if (string.IsNullOrEmpty(json)) continue;
                        bool changed = false;
                        foreach (DictionaryEntry kv in subSwaps)
                        {
                            string from = kv.Key as string;
                            string to = kv.Value as string;
                            if (!string.IsNullOrEmpty(from) && !string.IsNullOrEmpty(to) && json.IndexOf(from, StringComparison.Ordinal) >= 0)
                            {
                                json = json.Replace(from, to);
                                changed = true;
                            }
                        }
                        if (changed)
                        {
                            TextAsset patchedTa = new TextAsset(json);
                            patchedTa.name = mi._asset.name + "_kitbash";
                            mi._asset = patchedTa;
                            patchedCount++;
                        }
                    }
                    if (patchedCount > 0)
                    {
                        cloneMs.LoadMoves(force: true);
                        EB.Debug.Log("[TftfKitbash] Patched " + patchedCount + " sub-moves on cloned prefab " + newName);
                    }
                }
            }

            _clonedPrefabs[newName] = clone;
            PrefabLib.RegisterPrefab(clone, amount, string.Empty);
            EB.Debug.Log("[TftfKitbash] Cloned & registered prefab: " + srcName + " -> " + newName + " (tint=" + (tintHex ?? "none") + ")");
        }
    }

    private static AnimationClip FindDonorClip(GameObject donorPrefab, string donorAnimMatch)
    {
        if (donorPrefab == null || string.IsNullOrEmpty(donorAnimMatch)) return null;
        Animator donorAnim = donorPrefab.GetComponent<Animator>();
        if (donorAnim == null) donorAnim = donorPrefab.GetComponentInChildren<Animator>(true);
        AnimatorOverrideController donorAoc = donorAnim != null ? donorAnim.runtimeAnimatorController as AnimatorOverrideController : null;
        if (donorAoc == null) return null;

        List<KeyValuePair<AnimationClip, AnimationClip>> donorOverrides = new List<KeyValuePair<AnimationClip, AnimationClip>>(donorAoc.overridesCount);
        donorAoc.GetOverrides(donorOverrides);
        bool allowHitReact = donorAnimMatch.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0;

        // Pass 1: match Key clip name
        for (int d = 0; d < donorOverrides.Count; d++)
        {
            AnimationClip dk = donorOverrides[d].Key;
            AnimationClip dv = donorOverrides[d].Value;
            AnimationClip eff = dv != null ? dv : dk;
            if (dk == null || eff == null) continue;
            if (!allowHitReact && dk.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
            if (dk.name.IndexOf(donorAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
            {
                return eff;
            }
        }
        // Pass 2: match Value clip name
        for (int d = 0; d < donorOverrides.Count; d++)
        {
            AnimationClip dv = donorOverrides[d].Value;
            if (dv == null) continue;
            if (!allowHitReact && dv.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
            if (dv.name.IndexOf(donorAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
            {
                return dv;
            }
        }
        return null;
    }

    private static bool IsEnvelopeEventType(string typeName)
    {
        return string.Equals(typeName, "AttackWindowMoveEvent", StringComparison.Ordinal) ||
               string.Equals(typeName, "InvulnerabilityMoveEvent", StringComparison.Ordinal) ||
               string.Equals(typeName, "SpecialColorTintMoveEvent", StringComparison.Ordinal) ||
               string.Equals(typeName, "SpecialVignetteMoveEvent", StringComparison.Ordinal) ||
               string.Equals(typeName, "PlayPropAnimatorStateMoveEvent", StringComparison.Ordinal);
    }

    private static void ProcessStitchedMoves(
        GameObject targetGo,
        string modelId,
        MoveSet moveSet,
        ArrayList stitchedMoves,
        Dictionary<string, GameObject> donorPrefabs,
        AnimatorOverrideController clonedAoc,
        List<KeyValuePair<AnimationClip, AnimationClip>> targetOverrides,
        ref bool aocDirty,
        ref bool moveSetDirty)
    {
        TftfStitchedMovePlayer player = targetGo.GetComponent<TftfStitchedMovePlayer>();
        if (player == null) player = targetGo.AddComponent<TftfStitchedMovePlayer>();

        for (int i = 0; i < stitchedMoves.Count; i++)
        {
            Hashtable sm = stitchedMoves[i] as Hashtable;
            if (sm == null) continue;
            string animState = sm["anim_state"] as string;
            string targetAnimMatch = sm["target_anim_match"] as string;
            string baseDonorId = sm["base_donor"] as string;
            string baseDonorAnimMatch = sm["base_donor_anim_match"] as string;
            string moveName = sm["move_name"] as string;
            int attackLevel = ToInt(sm["attack_level"], 0);
            int blendFrames = ToInt(sm["blend_frames"], 4);
            ArrayList segs = sm["segments"] as ArrayList;
            if (string.IsNullOrEmpty(animState) || string.IsNullOrEmpty(moveName) || segs == null || segs.Count == 0) continue;

            // 1. Set base AOC slot clip (provides state duration & fallback)
            if (clonedAoc != null && targetOverrides != null && !string.IsNullOrEmpty(targetAnimMatch) && !string.IsNullOrEmpty(baseDonorId) && !string.IsNullOrEmpty(baseDonorAnimMatch))
            {
                GameObject baseDonorPrefab;
                if (donorPrefabs.TryGetValue(baseDonorId, out baseDonorPrefab) && baseDonorPrefab != null)
                {
                    AnimationClip baseClip = FindDonorClip(baseDonorPrefab, baseDonorAnimMatch);
                    if (baseClip != null)
                    {
                        bool allowHitReact = targetAnimMatch.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0;
                        for (int ti = 0; ti < targetOverrides.Count; ti++)
                        {
                            AnimationClip tk = targetOverrides[ti].Key;
                            if (tk == null) continue;
                            if (!allowHitReact && tk.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                            if (tk.name.IndexOf(targetAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
                            {
                                targetOverrides[ti] = new KeyValuePair<AnimationClip, AnimationClip>(tk, baseClip);
                                aocDirty = true;
                                EB.Debug.Log("[TftfKitbash] Stitched base slot [" + tk.name + "] -> " + baseClip.name);
                            }
                        }
                    }
                }
            }

            // 2. Build PlayableGraph StitchedAnimDef & merged MoveData JSON
            TftfStitchedMovePlayer.StitchedAnimDef animDef = new TftfStitchedMovePlayer.StitchedAnimDef();
            animDef.MoveName = moveName;
            animDef.BlendSec = blendFrames / 30f;

            ArrayList mergedEvents = new ArrayList();
            Hashtable templateMovesObj = null;
            int cursorFrame = 0;
            int lastHitFrame = 0;

            for (int s = 0; s < segs.Count; s++)
            {
                Hashtable seg = segs[s] as Hashtable;
                if (seg == null) continue;
                string donorId = seg["donor"] as string;
                string donorAnimMatch = seg["donor_anim_match"] as string;
                string donorMoveName = seg["donor_move"] as string;
                int startFrame = ToInt(seg["start_frame"], 0);
                int endFrame = ToInt(seg["end_frame"], 60);
                int segLen = Math.Max(1, endFrame - startFrame);
                int segOffset = s == 0 ? 0 : Math.Max(0, cursorFrame - blendFrames);

                bool nonKnockdown = seg.ContainsKey("non_knockdown") && Convert.ToBoolean(seg["non_knockdown"]);
                int hitStunOverride = ToInt(seg["hit_stun"], 45);
                int knockbackOverride = ToInt(seg["knockback"], 6);
                bool slideToTarget = seg.ContainsKey("slide_to_target") && Convert.ToBoolean(seg["slide_to_target"]);
                int slideExtendBefore = ToInt(seg["slide_extend_before"], 0);
                int nonFinisherKb = ToInt(seg["non_finisher_kb"], -1);
                float hitRadiusOverride = ToFloat(seg["hit_radius"], 0f);
                float hitAngleOverride = ToFloat(seg["hit_angle"], 0f);
                Hashtable propRenames = seg["prop_renames"] as Hashtable;
                Hashtable segPrefabSwaps = seg["prefab_swaps"] as Hashtable;
                HashSet<string> excludePrefabs = null;
                ArrayList exArr = seg["exclude_prefabs"] as ArrayList;
                if (exArr != null && exArr.Count > 0)
                {
                    excludePrefabs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    for (int xi = 0; xi < exArr.Count; xi++)
                    {
                        string xpn = exArr[xi] as string;
                        if (!string.IsNullOrEmpty(xpn)) excludePrefabs.Add(xpn);
                    }
                }

                // 2a. Animation clip segment
                GameObject donorPrefab;
                if (!string.IsNullOrEmpty(donorId) && donorPrefabs.TryGetValue(donorId, out donorPrefab) && donorPrefab != null)
                {
                    AnimationClip clip = FindDonorClip(donorPrefab, donorAnimMatch);
                    if (clip != null)
                    {
                        TftfStitchedMovePlayer.SegmentDef sd = new TftfStitchedMovePlayer.SegmentDef();
                        sd.Clip = clip;
                        sd.StartSec = startFrame / 30f;
                        sd.DurationSec = segLen / 30f;
                        sd.TimelineStartSec = segOffset / 30f;
                        animDef.Segments.Add(sd);
                        EB.Debug.Log("[TftfKitbash] Stitched " + moveName + " seg[" + s + "]: " + clip.name + " f=" + startFrame + ".." + endFrame + " @t=" + sd.TimelineStartSec.ToString("F2") + "s");
                    }
                    else
                    {
                        EB.Debug.LogWarning("[TftfKitbash] Stitched clip not found: " + donorId + ":" + donorAnimMatch);
                    }
                }

                // 2b. MoveData events slice
                if (!string.IsNullOrEmpty(donorMoveName))
                {
                    TextAsset donorTa = TftfResources.ResolveDonorMove(targetGo.name, donorMoveName);
                    if (donorTa == null) donorTa = TftfResources.Load<TextAsset>("movedata92/" + donorMoveName);
                    if (donorTa != null && !string.IsNullOrEmpty(donorTa.text))
                    {
                        Hashtable parsed = EB.JSON.Parse(donorTa.text) as Hashtable;
                        Hashtable mv = parsed != null ? parsed["moves"] as Hashtable : null;
                        ArrayList evs = mv != null ? mv["events"] as ArrayList : null;
                        if (mv != null && templateMovesObj == null)
                        {
                            templateMovesObj = new Hashtable();
                            templateMovesObj["id"] = moveName;
                            if (mv.ContainsKey("meta")) templateMovesObj["meta"] = mv["meta"];
                        }
                        if (evs != null)
                        {
                            for (int e = 0; e < evs.Count; e++)
                            {
                                Hashtable ev = evs[e] as Hashtable;
                                if (ev == null) continue;
                                string tp = ev["type"] as string;
                                if (s > 0 && IsEnvelopeEventType(tp)) continue;
                                if (excludePrefabs != null && ev.ContainsKey("pn"))
                                {
                                    string rawPn = ev["pn"] as string;
                                    if (!string.IsNullOrEmpty(rawPn) && excludePrefabs.Contains(rawPn)) continue;
                                }

                                int f = ToInt(ev["f"], 0);
                                int d = ToInt(ev["d"], 0);

                                bool inside = f >= startFrame && f < endFrame;
                                bool spanningProp = !inside && f < startFrame && (f + d) > startFrame &&
                                    string.Equals(tp, "PropMoveEvent", StringComparison.Ordinal);
                                if (!inside && !spanningProp) continue;

                                int newF;
                                int newD = d;
                                if (spanningProp)
                                {
                                    newF = segOffset;
                                    newD = Math.Min(f + d, endFrame) - startFrame;
                                }
                                else
                                {
                                    newF = segOffset + (f - startFrame);
                                    if (d > 0 && (f + d) > endFrame && !IsEnvelopeEventType(tp))
                                    {
                                        newD = Math.Max(1, endFrame - f);
                                    }
                                }

                                ev["f"] = newF;
                                if (ev.ContainsKey("d")) ev["d"] = newD;
                                ev["mn"] = moveName;

                                // Apply prop_renames
                                if (propRenames != null && ev.ContainsKey("p"))
                                {
                                    string pName = ev["p"] as string;
                                    if (!string.IsNullOrEmpty(pName) && propRenames.ContainsKey(pName))
                                    {
                                        ev["p"] = propRenames[pName];
                                    }
                                }

                                // Apply per-segment prefab_swaps
                                if (segPrefabSwaps != null && ev.ContainsKey("pn"))
                                {
                                    string pn = ev["pn"] as string;
                                    if (!string.IsNullOrEmpty(pn) && segPrefabSwaps.ContainsKey(pn))
                                    {
                                        ev["pn"] = segPrefabSwaps[pn];
                                    }
                                }

                                // Apply SlideMoveEvent tracking override
                                if (slideToTarget && string.Equals(tp, "SlideMoveEvent", StringComparison.Ordinal))
                                {
                                    ev["tt"] = true;
                                    if (slideExtendBefore > 0 && newF > segOffset + slideExtendBefore)
                                    {
                                        ev["f"] = newF - slideExtendBefore;
                                        ev["d"] = newD + slideExtendBefore;
                                    }
                                }

                                // Apply HitDetectionInfo radius/angle override
                                if ((hitRadiusOverride > 0f || hitAngleOverride > 0f) && string.Equals(tp, "HitMoveEvent", StringComparison.Ordinal))
                                {
                                    Hashtable di = ev["di"] as Hashtable;
                                    if (di != null)
                                    {
                                        if (hitRadiusOverride > 0f) di["r"] = hitRadiusOverride;
                                        if (hitAngleOverride > 0f) di["aa"] = hitAngleOverride;
                                    }
                                }

                                // Normalize HitData (attack level & non_knockdown true-combo override)
                                Hashtable hd = ev["hd"] as Hashtable;
                                if (hd != null)
                                {
                                    if (newF > lastHitFrame) lastHitFrame = newF;
                                    if (attackLevel > 0) hd["al"] = attackLevel;
                                    if (nonKnockdown)
                                    {
                                        hd["db"] = false;
                                        hd["hr"] = "HitReactionMediumLeftHigh";
                                        hd["hs"] = hitStunOverride;
                                        hd["kb"] = knockbackOverride;
                                    }
                                    else if (nonFinisherKb >= 0 && hd.ContainsKey("db") && !Convert.ToBoolean(hd["db"]))
                                    {
                                        hd["kb"] = nonFinisherKb;
                                    }
                                }

                                mergedEvents.Add(ev);
                            }
                        }
                    }
                    else
                    {
                        EB.Debug.LogWarning("[TftfKitbash] Stitched donor move not found: " + donorMoveName);
                    }
                }

                cursorFrame = segOffset + segLen;
            }

            int totalFrames = cursorFrame;
            animDef.TotalSec = totalFrames / 30f;

            // 3. Renumber unique event IDs, normalize hit indices & damage weights, and extend envelope events
            int hitCount = 0;
            for (int e = 0; e < mergedEvents.Count; e++)
            {
                Hashtable ev = mergedEvents[e] as Hashtable;
                if (ev != null && ev["hd"] is Hashtable) hitCount++;
            }
            float evenShare = hitCount > 0 ? (1f / hitCount) : 1f;
            int hitIdx = 0;
            for (int e = 0; e < mergedEvents.Count; e++)
            {
                Hashtable ev = mergedEvents[e] as Hashtable;
                if (ev == null) continue;
                ev["id"] = e + 1;
                Hashtable hd = ev["hd"] as Hashtable;
                if (hd != null)
                {
                    hd["idx"] = hitIdx++;
                    hd["dam"] = evenShare;
                    hd["m"] = evenShare;
                }
                string tp = ev["type"] as string;
                if (string.Equals(tp, "AttackWindowMoveEvent", StringComparison.Ordinal))
                {
                    ev["d"] = Math.Max(20, totalFrames * 2);
                }
                else if (string.Equals(tp, "InvulnerabilityMoveEvent", StringComparison.Ordinal))
                {
                    ev["d"] = Math.Max(20, (lastHitFrame + 10) * 2);
                }
                else if (string.Equals(tp, "SpecialColorTintMoveEvent", StringComparison.Ordinal) ||
                         string.Equals(tp, "SpecialVignetteMoveEvent", StringComparison.Ordinal))
                {
                    ev["d"] = Math.Max(20, totalFrames * 2);
                }
            }

            // 4. Register PlayableGraph stitch definition & replace MoveInfo._asset
            if (animDef.Segments.Count > 0)
            {
                player.RegisterStitchedAnim(animState, animDef);
            }

            if (moveSet != null && templateMovesObj != null && mergedEvents.Count > 0)
            {
                templateMovesObj["events"] = mergedEvents;
                Hashtable mergedRoot = new Hashtable();
                mergedRoot["moves"] = templateMovesObj;
                string json = EB.JSON.Stringify(mergedRoot);
                TextAsset mergedTa = new TextAsset(json);
                mergedTa.name = moveName;

                bool replaced = false;
                for (int m = 0; m < moveSet._moves.Count; m++)
                {
                    MoveInfo mi = moveSet._moves[m];
                    if (mi != null && string.Equals(mi._animStateName, animState, StringComparison.OrdinalIgnoreCase))
                    {
                        mi._name = moveName;
                        mi._asset = mergedTa;
                        replaced = true;
                        moveSetDirty = true;
                        break;
                    }
                }
                if (!replaced)
                {
                    moveSet._moves.Add(new MoveInfo(moveName, animState, mergedTa));
                    moveSetDirty = true;
                }
                EB.Debug.Log("[TftfKitbash] Built stitched MoveInfo " + moveName + " (" + animState + ") events=" + mergedEvents.Count + " totalFrames=" + totalFrames + " lastHit=" + lastHitFrame);
            }
        }
    }

    public static IEnumerator ApplyCoroutine(GameObject targetGo, string modelId)
    {
        if (targetGo == null || string.IsNullOrEmpty(modelId)) yield break;
        Hashtable cfg = GetBotConfig(modelId);
        if (cfg == null) yield break;

        Dictionary<string, GameObject> donorPrefabs = new Dictionary<string, GameObject>(StringComparer.OrdinalIgnoreCase);

        // 1. Collect all donor model IDs
        HashSet<string> donorIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        ArrayList donorsArr = cfg["donors"] as ArrayList;
        if (donorsArr != null)
        {
            for (int i = 0; i < donorsArr.Count; i++)
            {
                string d = donorsArr[i] as string;
                if (!string.IsNullOrEmpty(d)) donorIds.Add(d);
            }
        }
        string victoryDonor = cfg["victory_stage_donor"] as string;
        string specialDonor = cfg["special_stage_donor"] as string;
        if (!string.IsNullOrEmpty(victoryDonor)) donorIds.Add(victoryDonor);
        ArrayList propClones = cfg["prop_clones"] as ArrayList;
        if (propClones != null)
        {
            for (int i = 0; i < propClones.Count; i++)
            {
                Hashtable pc = propClones[i] as Hashtable;
                string d = pc != null ? pc["donor"] as string : null;
                if (!string.IsNullOrEmpty(d)) donorIds.Add(d);
            }
        }
        ArrayList audioSwaps = cfg["audio_swaps"] as ArrayList;
        if (audioSwaps != null)
        {
            for (int i = 0; i < audioSwaps.Count; i++)
            {
                Hashtable aSwap = audioSwaps[i] as Hashtable;
                string d = aSwap != null ? aSwap["donor"] as string : null;
                if (!string.IsNullOrEmpty(d)) donorIds.Add(d);
            }
        }
        ArrayList moveSwaps = cfg["move_swaps"] as ArrayList;
        if (moveSwaps != null)
        {
            for (int i = 0; i < moveSwaps.Count; i++)
            {
                Hashtable ms = moveSwaps[i] as Hashtable;
                string d = ms != null ? ms["donor"] as string : null;
                if (!string.IsNullOrEmpty(d)) donorIds.Add(d);
            }
        }
        ArrayList stitchedMoves = cfg["stitched_moves"] as ArrayList;
        if (stitchedMoves != null)
        {
            for (int i = 0; i < stitchedMoves.Count; i++)
            {
                Hashtable sm = stitchedMoves[i] as Hashtable;
                if (sm == null) continue;
                string bd = sm["base_donor"] as string;
                if (!string.IsNullOrEmpty(bd)) donorIds.Add(bd);
                ArrayList segs = sm["segments"] as ArrayList;
                if (segs != null)
                {
                    for (int s = 0; s < segs.Count; s++)
                    {
                        Hashtable seg = segs[s] as Hashtable;
                        string sd = seg != null ? seg["donor"] as string : null;
                        if (!string.IsNullOrEmpty(sd)) donorIds.Add(sd);
                    }
                }
            }
        }

        // 2. Load each donor prefab (without instantiating the 3D bot into scene) and register its PrefabLib
        foreach (string donorId in donorIds)
        {
            bool done = false;
            GameObject loadedPrefab = null;
            TFormAssetManager.Instance.Load(donorId, TFormAssetManager.eASSET_TYPE.Character, delegate (object obj)
            {
                loadedPrefab = obj as GameObject;
                done = true;
            }, hold: true);

            float waited = 0f;
            while (!done && waited < 10f)
            {
                waited += UnityEngine.Time.unscaledDeltaTime;
                yield return null;
            }

            if (loadedPrefab != null)
            {
                donorPrefabs[donorId] = loadedPrefab;
                PrefabLib[] libs = loadedPrefab.GetComponentsInChildren<PrefabLib>(true);
                int regCount = 0;
                for (int li = 0; li < libs.Length; li++)
                {
                    if (libs[li] != null)
                    {
                        libs[li].RegisterAll(string.Empty);
                        regCount += libs[li].PrefabList != null ? libs[li].PrefabList.Count : 0;
                    }
                }
                EB.Debug.Log("[TftfKitbash] Donor loaded: " + donorId + " registeredPrefabs=" + regCount);
            }
            else
            {
                EB.Debug.LogWarning("[TftfKitbash] Failed to load donor prefab: " + donorId);
            }
        }

        if (targetGo == null) yield break;

        // 2.5 Process prefab_clones (tinted / remapped copies registered in isolated ObjectPool slots)
        ProcessPrefabClones(cfg["prefab_clones"] as ArrayList, donorPrefabs, targetGo);

        // 2.6 Process prop_clones (clone donor weapon/prop meshes onto target bones & PropsController)
        ProcessPropClones(propClones, donorPrefabs, targetGo);

        // 2.65 Process hide_submesh_on_props (hide specific mesh submesh while watched weapon props are active)
        ProcessHideSubmeshOnProps(cfg["hide_submesh_on_props"] as ArrayList, targetGo);

        // 2.68 Process audio_swaps (swap specific CharacterAudio special events from donor Fabric components)
        ProcessAudioSwaps(audioSwaps, donorPrefabs, targetGo);

        // 2.7 Optional victory_stage_donor (swap PlayerReferences.VictoryStagePrefab for full Matinee outro)
        if (!string.IsNullOrEmpty(victoryDonor))
        {
            GameObject vDonorPrefab;
            if (donorPrefabs.TryGetValue(victoryDonor, out vDonorPrefab) && vDonorPrefab != null)
            {
                PlayerReferences tRef = targetGo.GetComponent<PlayerReferences>();
                if (tRef == null) tRef = targetGo.GetComponentInChildren<PlayerReferences>(true);
                PlayerReferences dRef = vDonorPrefab.GetComponent<PlayerReferences>();
                if (dRef == null) dRef = vDonorPrefab.GetComponentInChildren<PlayerReferences>(true);
                if (tRef != null && dRef != null && dRef.VictoryStagePrefab != null)
                {
                    tRef.VictoryStagePrefab = dRef.VictoryStagePrefab;
                    EB.Debug.Log("[TftfKitbash] Swapped VictoryStagePrefab -> " + victoryDonor + " (" + dRef.VictoryStagePrefab.name + ")");
                }
            }
        }

        // 2.75 Optional special_stage_donor (clone & retarget SpecialStagePrefab + vehicle Special_03 clip)
        if (!string.IsNullOrEmpty(specialDonor))
        {
            GameObject sDonorPrefab;
            if (donorPrefabs.TryGetValue(specialDonor, out sDonorPrefab) && sDonorPrefab != null)
            {
                PlayerReferences tRef = targetGo.GetComponent<PlayerReferences>();
                if (tRef == null) tRef = targetGo.GetComponentInChildren<PlayerReferences>(true);
                PlayerReferences dRef = sDonorPrefab.GetComponent<PlayerReferences>();
                if (dRef == null) dRef = sDonorPrefab.GetComponentInChildren<PlayerReferences>(true);
                if (tRef != null && dRef != null && dRef.SpecialStagePrefab != null)
                {
                    tRef.SpecialStagePrefab = CloneAndRetargetSp3Stage(dRef.SpecialStagePrefab, sDonorPrefab, targetGo, modelId);
                    EB.Debug.Log("[TftfKitbash] Swapped SpecialStagePrefab -> " + specialDonor + " (" + tRef.SpecialStagePrefab.name + ")");
                }
                SwapVehiclePropClips(targetGo, sDonorPrefab, "Special_03");
            }
        }

        MoveSet moveSet = targetGo.GetComponent<MoveSet>();
        Animator targetAnim = targetGo.GetComponent<Animator>();
        if (targetAnim == null) targetAnim = targetGo.GetComponentInChildren<Animator>();

        // 3. Apply move_swaps & stitched_moves (MoveInfo + AnimatorOverrideController clip replacement + PlayableGraph stitcher)
        bool moveSetDirty = false;
        AnimatorOverrideController clonedAoc = null;
        List<KeyValuePair<AnimationClip, AnimationClip>> targetOverrides = null;
        bool aocDirty = false;

        if (((moveSwaps != null && moveSwaps.Count > 0) || (stitchedMoves != null && stitchedMoves.Count > 0) || !string.IsNullOrEmpty(specialDonor))
            && targetAnim != null && targetAnim.runtimeAnimatorController is AnimatorOverrideController origAoc)
        {
            clonedAoc = new AnimatorOverrideController(origAoc.runtimeAnimatorController);
            targetOverrides = new List<KeyValuePair<AnimationClip, AnimationClip>>(origAoc.overridesCount);
            origAoc.GetOverrides(targetOverrides);
            clonedAoc.ApplyOverrides(targetOverrides);
        }

        if (!string.IsNullOrEmpty(specialDonor) && clonedAoc != null && targetOverrides != null)
        {
            GameObject sDonorPrefab;
            if (donorPrefabs.TryGetValue(specialDonor, out sDonorPrefab) && sDonorPrefab != null)
            {
                Animator dAnim = sDonorPrefab.GetComponent<Animator>();
                if (dAnim == null) dAnim = sDonorPrefab.GetComponentInChildren<Animator>(true);
                AnimatorOverrideController dAoc = dAnim != null ? dAnim.runtimeAnimatorController as AnimatorOverrideController : null;
                if (dAoc != null)
                {
                    List<KeyValuePair<AnimationClip, AnimationClip>> dOv = new List<KeyValuePair<AnimationClip, AnimationClip>>(dAoc.overridesCount);
                    dAoc.GetOverrides(dOv);
                    AnimationClip donorSp3Atk = null;
                    AnimationClip donorSp3React = null;
                    for (int d = 0; d < dOv.Count; d++)
                    {
                        AnimationClip dk = dOv[d].Key;
                        AnimationClip dv = dOv[d].Value;
                        AnimationClip eff = dv != null ? dv : dk;
                        if (eff == null) continue;
                        string kn = dk != null ? dk.name : string.Empty;
                        string en = eff.name;
                        bool isSp3 = kn.IndexOf("Special_03", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                     en.IndexOf("Special_03", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                     en.IndexOf("Special03", StringComparison.OrdinalIgnoreCase) >= 0;
                        if (!isSp3) continue;
                        bool isReact = kn.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                       en.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0;
                        if (isReact)
                        {
                            if (donorSp3React == null) donorSp3React = eff;
                        }
                        else
                        {
                            if (donorSp3Atk == null) donorSp3Atk = eff;
                        }
                    }
                    for (int ti = 0; ti < targetOverrides.Count; ti++)
                    {
                        AnimationClip tk = targetOverrides[ti].Key;
                        if (tk == null) continue;
                        bool isSp3 = tk.name.IndexOf("Special_03", StringComparison.OrdinalIgnoreCase) >= 0;
                        if (!isSp3) continue;
                        bool isReact = tk.name.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0;
                        if (!isReact && donorSp3Atk != null)
                        {
                            targetOverrides[ti] = new KeyValuePair<AnimationClip, AnimationClip>(tk, donorSp3Atk);
                            aocDirty = true;
                            EB.Debug.Log("[TftfKitbash] Swapped SP3 Attacker AnimClip [" + tk.name + "] -> " + donorSp3Atk.name);
                        }
                        else if (isReact && donorSp3React != null)
                        {
                            targetOverrides[ti] = new KeyValuePair<AnimationClip, AnimationClip>(tk, donorSp3React);
                            aocDirty = true;
                            EB.Debug.Log("[TftfKitbash] Swapped SP3 Reaction AnimClip [" + tk.name + "] -> " + donorSp3React.name);
                        }
                    }
                }
            }
        }

        if (moveSwaps != null && moveSwaps.Count > 0)
        {

            for (int i = 0; i < moveSwaps.Count; i++)
            {
                Hashtable ms = moveSwaps[i] as Hashtable;
                if (ms == null) continue;
                string targetMoveName = ms["target_move"] as string;
                string donorId = ms["donor"] as string;
                string donorMoveName = ms["donor_move"] as string;
                string animState = ms["anim_state"] as string;
                string animKeyMatch = ms["anim_key_match"] as string;
                string targetAnimMatch = (ms["target_anim_match"] as string) ?? animKeyMatch;
                string donorAnimMatch = (ms["donor_anim_match"] as string) ?? animKeyMatch;

                // 3a. Replace MoveInfo in target MoveSet (only if donor_move is specified)
                if (moveSet != null && !string.IsNullOrEmpty(donorMoveName))
                {
                    TextAsset donorTa = TftfResources.ResolveDonorMove(targetGo.name, donorMoveName);
                    if (donorTa == null) donorTa = TftfResources.Load<TextAsset>("movedata92/" + donorMoveName);
                    if (donorTa != null)
                    {
                        bool replaced = false;
                        for (int m = 0; m < moveSet._moves.Count; m++)
                        {
                            MoveInfo mi = moveSet._moves[m];
                            if (mi == null) continue;
                            bool matchName = !string.IsNullOrEmpty(targetMoveName) && string.Equals(mi._name, targetMoveName, StringComparison.OrdinalIgnoreCase);
                            bool matchState = !string.IsNullOrEmpty(animState) && string.Equals(mi._animStateName, animState, StringComparison.OrdinalIgnoreCase);
                            if (matchName || matchState)
                            {
                                mi._name = donorMoveName;
                                mi._asset = donorTa;
                                replaced = true;
                                moveSetDirty = true;
                                EB.Debug.Log("[TftfKitbash] Swapped MoveInfo slot[" + m + "] (" + mi._animStateName + ") -> " + donorMoveName);
                                break;
                            }
                        }
                        if (!replaced && !string.IsNullOrEmpty(animState))
                        {
                            moveSet._moves.Add(new MoveInfo(donorMoveName, animState, donorTa));
                            moveSetDirty = true;
                        }
                    }
                    else
                    {
                        EB.Debug.LogWarning("[TftfKitbash] Donor move TextAsset not found: " + donorMoveName);
                    }
                }

                // 3b. Replace AnimationClip in cloned AnimatorOverrideController
                if (clonedAoc != null && targetOverrides != null && !string.IsNullOrEmpty(donorId) && !string.IsNullOrEmpty(targetAnimMatch) && !string.IsNullOrEmpty(donorAnimMatch))
                {
                    GameObject donorPrefab;
                    if (donorPrefabs.TryGetValue(donorId, out donorPrefab) && donorPrefab != null)
                    {
                        Animator donorAnim = donorPrefab.GetComponent<Animator>();
                        if (donorAnim == null) donorAnim = donorPrefab.GetComponentInChildren<Animator>(true);
                        AnimatorOverrideController donorAoc = donorAnim != null ? donorAnim.runtimeAnimatorController as AnimatorOverrideController : null;
                        if (donorAoc != null)
                        {
                            List<KeyValuePair<AnimationClip, AnimationClip>> donorOverrides = new List<KeyValuePair<AnimationClip, AnimationClip>>(donorAoc.overridesCount);
                            donorAoc.GetOverrides(donorOverrides);

                            bool isCrossSlot = !string.Equals(targetAnimMatch, donorAnimMatch, StringComparison.OrdinalIgnoreCase);
                            bool allowHitReact = targetAnimMatch.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0;

                            // Build lookup by base Key clip and by key clip name (using effective clip: dv ?? dk)
                            Dictionary<AnimationClip, AnimationClip> donorByKey = new Dictionary<AnimationClip, AnimationClip>();
                            Dictionary<string, AnimationClip> donorByKeyName = new Dictionary<string, AnimationClip>(StringComparer.OrdinalIgnoreCase);
                            for (int d = 0; d < donorOverrides.Count; d++)
                            {
                                AnimationClip dk = donorOverrides[d].Key;
                                AnimationClip dv = donorOverrides[d].Value;
                                AnimationClip eff = dv != null ? dv : dk;
                                if (dk != null && eff != null)
                                {
                                    donorByKey[dk] = eff;
                                    donorByKeyName[dk.name] = eff;
                                }
                            }

                            // Resolve cross-slot donor clip once if needed
                            AnimationClip crossDonorClip = null;
                            if (isCrossSlot)
                            {
                                bool donorAllowHitReact = donorAnimMatch.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0;
                                // Pass 1: match donor Key clip name
                                for (int d = 0; d < donorOverrides.Count; d++)
                                {
                                    AnimationClip dk = donorOverrides[d].Key;
                                    AnimationClip dv = donorOverrides[d].Value;
                                    AnimationClip eff = dv != null ? dv : dk;
                                    if (dk == null || eff == null) continue;
                                    if (!donorAllowHitReact && dk.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                                    if (dk.name.IndexOf(donorAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
                                    {
                                        crossDonorClip = eff;
                                        break;
                                    }
                                }
                                // Pass 2: fallback match donor Value clip name
                                if (crossDonorClip == null)
                                {
                                    for (int d = 0; d < donorOverrides.Count; d++)
                                    {
                                        AnimationClip dv = donorOverrides[d].Value;
                                        if (dv == null) continue;
                                        if (!donorAllowHitReact && dv.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                                        if (dv.name.IndexOf(donorAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
                                        {
                                            crossDonorClip = dv;
                                            break;
                                        }
                                    }
                                }
                            }

                            // Find matching target slots (prefer Key name match first to avoid false positives)
                            List<int> matchedIndices = new List<int>();
                            for (int ti = 0; ti < targetOverrides.Count; ti++)
                            {
                                AnimationClip tk = targetOverrides[ti].Key;
                                if (tk == null) continue;
                                if (!allowHitReact && tk.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                                if (tk.name.IndexOf(targetAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
                                {
                                    matchedIndices.Add(ti);
                                }
                            }
                            if (matchedIndices.Count == 0)
                            {
                                for (int ti = 0; ti < targetOverrides.Count; ti++)
                                {
                                    AnimationClip tk = targetOverrides[ti].Key;
                                    AnimationClip tv = targetOverrides[ti].Value;
                                    if (tk == null || tv == null) continue;
                                    if (!allowHitReact && tv.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                                    if (tv.name.IndexOf(targetAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
                                    {
                                        matchedIndices.Add(ti);
                                    }
                                }
                            }

                            int clipSwapped = 0;
                            for (int miIdx = 0; miIdx < matchedIndices.Count; miIdx++)
                            {
                                int ti = matchedIndices[miIdx];
                                AnimationClip tk = targetOverrides[ti].Key;
                                AnimationClip tv = targetOverrides[ti].Value;

                                AnimationClip newClip = isCrossSlot ? crossDonorClip : null;
                                if (newClip == null && !isCrossSlot)
                                {
                                    if (!donorByKey.TryGetValue(tk, out newClip))
                                    {
                                        donorByKeyName.TryGetValue(tk.name, out newClip);
                                    }
                                    if (newClip == null)
                                    {
                                        for (int d = 0; d < donorOverrides.Count; d++)
                                        {
                                            AnimationClip dk = donorOverrides[d].Key;
                                            AnimationClip dv = donorOverrides[d].Value;
                                            AnimationClip eff = dv != null ? dv : dk;
                                            if (eff == null) continue;
                                            if (!allowHitReact && ((dk != null && dk.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0) ||
                                                                   eff.name.IndexOf("HitReaction", StringComparison.OrdinalIgnoreCase) >= 0)) continue;
                                            if ((dk != null && dk.name.IndexOf(donorAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0) ||
                                                eff.name.IndexOf(donorAnimMatch, StringComparison.OrdinalIgnoreCase) >= 0)
                                            {
                                                newClip = eff;
                                                break;
                                            }
                                        }
                                    }
                                }
                                if (newClip != null)
                                {
                                    targetOverrides[ti] = new KeyValuePair<AnimationClip, AnimationClip>(tk, newClip);
                                    aocDirty = true;
                                    clipSwapped++;
                                    EB.Debug.Log("[TftfKitbash] Swapped AnimClip [" + tk.name + "] (" + donorId + ":" + donorAnimMatch + "): " + (tv != null ? tv.name : "base") + " -> " + newClip.name);
                                }
                            }
                            if (clipSwapped == 0)
                            {
                                EB.Debug.LogWarning("[TftfKitbash] No AnimationClip matched target='" + targetAnimMatch + "' donor='" + donorId + ":" + donorAnimMatch + "' on " + modelId);
                            }
                            if (ms.ContainsKey("swap_vehicle_anim") && ToBool(ms["swap_vehicle_anim"]))
                            {
                                SwapVehiclePropClips(targetGo, donorPrefab, donorAnimMatch);
                            }
                        }
                    }
                }
            }
        }

        // 3.5 Apply stitched_moves (runtime multi-segment PlayableGraph + merged MoveData JSON)
        if (stitchedMoves != null && stitchedMoves.Count > 0)
        {
            ProcessStitchedMoves(targetGo, modelId, moveSet, stitchedMoves, donorPrefabs, clonedAoc, targetOverrides, ref aocDirty, ref moveSetDirty);
        }

        if (aocDirty && clonedAoc != null && targetAnim != null)
        {
            clonedAoc.ApplyOverrides(targetOverrides);
            targetAnim.runtimeAnimatorController = clonedAoc;
            targetAnim.Rebind();
        }

        // Reload MoveSet if move_swaps mutated _moves
        if (moveSet != null && moveSetDirty)
        {
            moveSet.LoadMoves(force: true);
        }

        // 4. Apply prefab_swaps & event_overrides across all loaded MoveEvents
        Hashtable prefabSwaps = cfg["prefab_swaps"] as Hashtable;
        ArrayList eventOverrides = cfg["event_overrides"] as ArrayList;
        if (moveSet != null && ((prefabSwaps != null && prefabSwaps.Count > 0) || (eventOverrides != null && eventOverrides.Count > 0)))
        {
            Dictionary<string, string> swapMap = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (prefabSwaps != null)
            {
                foreach (DictionaryEntry kv in prefabSwaps)
                {
                    string from = kv.Key as string;
                    string to = kv.Value as string;
                    if (!string.IsNullOrEmpty(from) && !string.IsNullOrEmpty(to))
                    {
                        swapMap[from] = to;
                    }
                }
            }

            int totalSwapped = 0;
            int totalOverridden = 0;
            for (int m = 0; m < moveSet._moves.Count; m++)
            {
                MoveInfo mi = moveSet._moves[m];
                if (mi == null || mi.Events == null) continue;
                bool miDirty = false;
                for (int e = 0; e < mi.Events.Count; e++)
                {
                    PrefabMoveEvent pme = mi.Events[e] as PrefabMoveEvent;
                    if (pme == null || string.IsNullOrEmpty(pme.PrefabName)) continue;

                    string replacement;
                    if (swapMap.TryGetValue(pme.PrefabName, out replacement))
                    {
                        EB.Debug.Log("[TftfKitbash] Swapped PrefabEvent in " + mi._name + ": " + pme.PrefabName + " -> " + replacement);
                        pme.PrefabName = replacement;
                        miDirty = true;
                        totalSwapped++;
                    }

                    if (eventOverrides != null)
                    {
                        for (int oi = 0; oi < eventOverrides.Count; oi++)
                        {
                            Hashtable ov = eventOverrides[oi] as Hashtable;
                            if (ov == null) continue;
                            string moveMatch = ov["move_match"] as string;
                            string prefabMatch = ov["prefab_match"] as string;
                            if (!string.IsNullOrEmpty(moveMatch) && (mi._name == null || mi._name.IndexOf(moveMatch, StringComparison.OrdinalIgnoreCase) < 0))
                            {
                                continue;
                            }
                            if (!string.IsNullOrEmpty(prefabMatch) && pme.PrefabName.IndexOf(prefabMatch, StringComparison.OrdinalIgnoreCase) < 0)
                            {
                                continue;
                            }

                            if (ov.ContainsKey("ref_type") || ov.ContainsKey("ref_path"))
                            {
                                ReferencePoint rp = pme.ReferencePoint;
                                if (ov.ContainsKey("ref_type")) rp.Type = ParseRefType(ov["ref_type"], rp.Type);
                                if (ov.ContainsKey("ref_path")) rp.Reference = (ov["ref_path"] as string) ?? string.Empty;
                                pme.ReferencePoint = rp;
                            }
                            if (ov.ContainsKey("pos_space"))
                            {
                                pme.PositionOffset.Space = ParseSpace(ov["pos_space"], pme.PositionOffset.Space);
                            }
                            Vector3 posOff;
                            if (ov.ContainsKey("pos_offset") && TryParseVec3(ov["pos_offset"], out posOff))
                            {
                                pme.PositionOffset.Offset = posOff;
                            }
                            if (ov.ContainsKey("rot_space"))
                            {
                                pme.RotationOffset.Space = ParseSpace(ov["rot_space"], pme.RotationOffset.Space);
                            }
                            Vector3 rotOff;
                            if (ov.ContainsKey("rot_offset") && TryParseVec3(ov["rot_offset"], out rotOff))
                            {
                                pme.RotationOffset.Offset = rotOff;
                            }
                            miDirty = true;
                            totalOverridden++;
                            EB.Debug.Log("[TftfKitbash] Overrode PrefabEvent in " + mi._name + " (" + pme.PrefabName + "): ref=" + pme.ReferencePoint.Type + ":" + pme.ReferencePoint.Reference + " po=" + pme.PositionOffset.Offset + " (" + pme.PositionOffset.Space + ")");
                        }
                    }
                }
                if (miDirty)
                {
                    mi.SetupPools();
                    mi.InitOwner(targetGo);
                }
            }
            EB.Debug.Log("[TftfKitbash] Completed kitbash for " + modelId + " (prefabSwaps=" + totalSwapped + ", eventOverrides=" + totalOverridden + ", moveSetDirty=" + moveSetDirty + ")");
        }
    }

    private static Transform FindTransformByNameRecursive(Transform root, string exactName)
    {
        if (root == null || string.IsNullOrEmpty(exactName)) return null;
        if (string.Equals(root.name, exactName, StringComparison.OrdinalIgnoreCase)) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            Transform found = FindTransformByNameRecursive(root.GetChild(i), exactName);
            if (found != null) return found;
        }
        return null;
    }

    private static void ProcessPropClones(ArrayList propClones, Dictionary<string, GameObject> donorPrefabs, GameObject targetGo)
    {
        if (propClones == null || propClones.Count == 0 || targetGo == null) return;
        PropsController targetProps = targetGo.GetComponent<PropsController>();
        if (targetProps == null) targetProps = targetGo.GetComponentInChildren<PropsController>(true);
        if (targetProps == null) return;

        FieldInfo propsField = typeof(PropsController).GetField("_props", BindingFlags.Instance | BindingFlags.NonPublic);
        if (propsField == null) return;
        PropDict targetDict = propsField.GetValue(targetProps) as PropDict;
        if (targetDict == null) return;

        FieldInfo fInstance = typeof(PropData).GetField("_instance", BindingFlags.Instance | BindingFlags.NonPublic);
        FieldInfo fAnimator = typeof(PropData).GetField("_animator", BindingFlags.Instance | BindingFlags.NonPublic);
        FieldInfo fRenderers = typeof(PropData).GetField("_renderers", BindingFlags.Instance | BindingFlags.NonPublic);

        for (int i = 0; i < propClones.Count; i++)
        {
            Hashtable pc = propClones[i] as Hashtable;
            if (pc == null) continue;
            string targetPropName = pc["target_prop"] as string;
            if (string.IsNullOrEmpty(targetPropName)) continue;

            // Optional: silence an existing prop slot (e.g. prevent old "gun" from overlapping new dual guns)
            if (pc["disable"] is bool && (bool)pc["disable"])
            {
                PropData oldPd;
                if (targetDict.TryGetValue(targetPropName, out oldPd) && oldPd != null)
                {
                    if (oldPd.Instance != null)
                    {
                        Renderer[] rs = oldPd.Instance.GetComponentsInChildren<Renderer>(true);
                        for (int r = 0; r < rs.Length; r++) if (rs[r] != null) rs[r].enabled = false;
                    }
                    if (fRenderers != null) fRenderers.SetValue(oldPd, new Renderer[0]);
                    EB.Debug.Log("[TftfKitbash] Disabled legacy prop slot: " + targetPropName);
                }
                continue;
            }

            string donorId = pc["donor"] as string;
            string donorPropName = pc["donor_prop"] as string;
            string attachBone = pc["attach_bone"] as string;
            bool mirrorX = (pc["mirror_x"] is bool) && (bool)pc["mirror_x"];

            GameObject donorPrefab;
            if (string.IsNullOrEmpty(donorId) || string.IsNullOrEmpty(donorPropName) || !donorPrefabs.TryGetValue(donorId, out donorPrefab) || donorPrefab == null)
            {
                EB.Debug.LogWarning("[TftfKitbash] prop_clone skipped (donor missing): " + donorId + ":" + donorPropName);
                continue;
            }

            PropsController donorProps = donorPrefab.GetComponent<PropsController>();
            if (donorProps == null) donorProps = donorPrefab.GetComponentInChildren<PropsController>(true);
            PropDict donorDict = donorProps != null ? propsField.GetValue(donorProps) as PropDict : null;
            PropData donorPd = null;
            if (donorDict != null) donorDict.TryGetValue(donorPropName, out donorPd);
            if (donorPd == null || donorPd.Instance == null)
            {
                EB.Debug.LogWarning("[TftfKitbash] prop_clone skipped (donor prop instance missing): " + donorId + ":" + donorPropName);
                continue;
            }

            Transform attachTf = FindTransformByNameRecursive(targetGo.transform, attachBone);
            if (attachTf == null && !string.IsNullOrEmpty(attachBone))
            {
                string fallback = attachBone.IndexOf("Left", StringComparison.OrdinalIgnoreCase) >= 0 ? "LeftHand" : "RightHand";
                attachTf = FindTransformByNameRecursive(targetGo.transform, fallback);
            }
            if (attachTf == null) attachTf = targetGo.transform;

            GameObject cloned = UnityEngine.Object.Instantiate(donorPd.Instance);
            cloned.name = "kitbash_prop_" + targetPropName;
            cloned.transform.SetParent(attachTf, false);

            Vector3 pos = donorPd.PositionOffset;
            Vector3 rot = donorPd.RotationOffset;
            Vector3 scl = donorPd.Scale;
            if (scl.sqrMagnitude < 0.0001f) scl = Vector3.one;

            Vector3 vTmp;
            if (pc.ContainsKey("pos_offset") && TryParseVec3(pc["pos_offset"], out vTmp)) pos += vTmp;
            if (pc.ContainsKey("rot_offset") && TryParseVec3(pc["rot_offset"], out vTmp)) rot += vTmp;
            if (pc.ContainsKey("scale") && TryParseVec3(pc["scale"], out vTmp)) scl = Vector3.Scale(scl, vTmp);

            if (mirrorX)
            {
                pos.x = -pos.x;
                scl.x = -Mathf.Abs(scl.x);
            }

            cloned.transform.localPosition = pos;
            cloned.transform.localRotation = Quaternion.Euler(rot);
            cloned.transform.localScale = scl;

            Renderer[] clonedRenderers = cloned.GetComponentsInChildren<Renderer>(true);
            for (int r = 0; r < clonedRenderers.Length; r++)
            {
                if (clonedRenderers[r] != null) clonedRenderers[r].enabled = false;
            }

            PropData newPd = new PropData();
            newPd.Name = targetPropName;
            newPd.PropType = donorPd.PropType;
            newPd.InitFlags = (PropInitFlags)0;
            newPd.PositionOffset = pos;
            newPd.RotationOffset = rot;
            newPd.Scale = scl;
            if (fInstance != null) fInstance.SetValue(newPd, cloned);
            if (fAnimator != null) fAnimator.SetValue(newPd, cloned.GetComponentInChildren<Animator>(true));
            if (fRenderers != null) fRenderers.SetValue(newPd, clonedRenderers);

            // Disable previous instance if target slot already existed
            PropData existingPd;
            if (targetDict.TryGetValue(targetPropName, out existingPd) && existingPd != null && existingPd.Instance != null)
            {
                Renderer[] oldRs = existingPd.Instance.GetComponentsInChildren<Renderer>(true);
                for (int r = 0; r < oldRs.Length; r++) if (oldRs[r] != null) oldRs[r].enabled = false;
            }

            targetDict[targetPropName] = newPd;
            EB.Debug.Log("[TftfKitbash] Cloned prop " + donorId + ":" + donorPropName + " -> " + targetPropName + " on bone " + attachTf.name + " (renderers=" + clonedRenderers.Length + ", mirrorX=" + mirrorX + ")");
        }
    }

    private static void ProcessHideSubmeshOnProps(ArrayList rules, GameObject targetGo)
    {
        if (rules == null || rules.Count == 0 || targetGo == null) return;
        PropsController targetProps = targetGo.GetComponent<PropsController>();
        if (targetProps == null) targetProps = targetGo.GetComponentInChildren<PropsController>(true);
        if (targetProps == null) return;

        FieldInfo propsField = typeof(PropsController).GetField("_props", BindingFlags.Instance | BindingFlags.NonPublic);
        PropDict targetDict = propsField != null ? propsField.GetValue(targetProps) as PropDict : null;
        if (targetDict == null) return;

        SkinnedMeshRenderer[] smrs = targetGo.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        for (int i = 0; i < rules.Count; i++)
        {
            Hashtable rule = rules[i] as Hashtable;
            if (rule == null) continue;
            string meshMatch = rule["mesh_match"] as string;
            if (string.IsNullOrEmpty(meshMatch) || !rule.ContainsKey("submesh_index")) continue;
            int submeshIdx = Convert.ToInt32(rule["submesh_index"]);
            ArrayList propNames = rule["when_props_visible"] as ArrayList;
            if (propNames == null || propNames.Count == 0) continue;

            List<Renderer> watched = new List<Renderer>();
            for (int p = 0; p < propNames.Count; p++)
            {
                string pn = propNames[p] as string;
                if (string.IsNullOrEmpty(pn)) continue;
                PropData pd;
                if (targetDict.TryGetValue(pn, out pd) && pd != null && pd.Instance != null)
                {
                    Renderer[] rs = pd.Instance.GetComponentsInChildren<Renderer>(true);
                    for (int r = 0; r < rs.Length; r++)
                    {
                        if (rs[r] != null) watched.Add(rs[r]);
                    }
                }
            }
            if (watched.Count == 0) continue;

            int attached = 0;
            for (int s = 0; s < smrs.Length; s++)
            {
                SkinnedMeshRenderer smr = smrs[s];
                if (smr == null || smr.sharedMesh == null) continue;
                if (smr.sharedMesh.name.IndexOf(meshMatch, StringComparison.OrdinalIgnoreCase) < 0) continue;
                if (submeshIdx < 0 || submeshIdx >= smr.sharedMesh.subMeshCount) continue;

                TftfSubmeshHider hider = targetGo.AddComponent<TftfSubmeshHider>();
                hider.Init(smr, submeshIdx, watched.ToArray());
                attached++;
            }
            EB.Debug.Log("[TftfKitbash] Attached TftfSubmeshHider mesh=" + meshMatch + " submesh=" + submeshIdx + " watchedRenderers=" + watched.Count + " smrs=" + attached);
        }
    }

    private static void ProcessAudioSwaps(ArrayList audioSwaps, Dictionary<string, GameObject> donorPrefabs, GameObject targetGo)
    {
        if (audioSwaps == null || audioSwaps.Count == 0 || targetGo == null) return;
        CharacterAudio targetAudio = targetGo.GetComponent<CharacterAudio>();
        if (targetAudio == null) targetAudio = targetGo.GetComponentInChildren<CharacterAudio>(true);
        if (targetAudio == null) return;

        FieldInfo fTranslator = typeof(CharacterAudio).GetField("_audioEventTranslator", BindingFlags.Instance | BindingFlags.NonPublic);
        Dictionary<string, string[]> translator = fTranslator != null ? fTranslator.GetValue(targetAudio) as Dictionary<string, string[]> : null;

        for (int i = 0; i < audioSwaps.Count; i++)
        {
            Hashtable sw = audioSwaps[i] as Hashtable;
            if (sw == null) continue;
            string genEvent = sw["gen_event"] as string;
            string donorId = sw["donor"] as string;
            string donorEvent = (sw["donor_event"] as string) ?? genEvent;
            if (string.IsNullOrEmpty(genEvent) || string.IsNullOrEmpty(donorId)) continue;

            GameObject donorPrefab;
            if (!donorPrefabs.TryGetValue(donorId, out donorPrefab) || donorPrefab == null) continue;
            CharacterAudio donorAudio = donorPrefab.GetComponent<CharacterAudio>();
            if (donorAudio == null) donorAudio = donorPrefab.GetComponentInChildren<CharacterAudio>(true);
            if (donorAudio == null || donorAudio._events == null) continue;

            string donorOverride = null;
            for (int e = 0; e < donorAudio._events.Length; e++)
            {
                if (donorAudio._events[e] != null && string.Equals(donorAudio._events[e]._genEvent, donorEvent, StringComparison.OrdinalIgnoreCase))
                {
                    donorOverride = donorAudio._events[e]._override;
                    break;
                }
            }
            if (string.IsNullOrEmpty(donorOverride)) continue;

            // Find matching Fabric.Component in donor's _specialCharacterAudio and register it
            Fabric.Component donorSpec = null;
            if (donorAudio._specialCharacterAudio != null)
            {
                for (int s = 0; s < donorAudio._specialCharacterAudio.Count; s++)
                {
                    Fabric.Component fc = donorAudio._specialCharacterAudio[s];
                    if (fc != null && string.Equals(fc.name, donorOverride, StringComparison.OrdinalIgnoreCase))
                    {
                        donorSpec = fc;
                        break;
                    }
                }
            }
            if (donorSpec != null && donorSpec.gameObject != null)
            {
                if (targetAudio.SpecAudioLoaded && FabricControl.FabricManagerInstance != null)
                {
                    FabricControl.EnsureCharAudioHierarchy();
                    GameObject comp = FabricControl.CreateFabricComponent(donorSpec.gameObject);
                    FabricControl.FabricManagerInstance.LoadAsset(comp, "Fabric_GroupSFX_Characters_Spec");
                }
                else if (targetAudio._specialCharacterAudio != null && !targetAudio._specialCharacterAudio.Contains(donorSpec))
                {
                    targetAudio._specialCharacterAudio.Add(donorSpec);
                }
            }

            if (targetAudio._events != null)
            {
                for (int e = 0; e < targetAudio._events.Length; e++)
                {
                    if (targetAudio._events[e] != null && string.Equals(targetAudio._events[e]._genEvent, genEvent, StringComparison.OrdinalIgnoreCase))
                    {
                        targetAudio._events[e]._override = donorOverride;
                        break;
                    }
                }
            }
            if (translator != null)
            {
                translator[genEvent] = new string[] { donorOverride };
            }
            EB.Debug.Log("[TftfKitbash] Swapped CharacterAudio " + genEvent + " -> " + donorId + ":" + donorOverride + " (specFound=" + (donorSpec != null) + ", specLoaded=" + targetAudio.SpecAudioLoaded + ")");
        }
    }
}

/// <summary>
/// Dynamically hides a specific submesh (e.g. ROTF Sideswipe arm blades) whenever any watched weapon prop renderer is enabled.
/// Uses zero-GC SetTriangles on an instanced runtime Mesh copy, transitioning only when prop visibility changes.
/// </summary>
public class TftfSubmeshHider : MonoBehaviour
{
    private static readonly int[] EmptyTris = new int[0];

    private SkinnedMeshRenderer _smr;
    private Mesh _runtimeMesh;
    private int _submeshIndex;
    private int[] _savedTris;
    private Renderer[] _watched;
    private bool _isHidden;
    private bool _ready;

    public void Init(SkinnedMeshRenderer smr, int submeshIndex, Renderer[] watchedRenderers)
    {
        _smr = smr;
        _submeshIndex = submeshIndex;
        _watched = watchedRenderers;
        if (_smr == null || _smr.sharedMesh == null || _watched == null || _watched.Length == 0) return;
        if (!_smr.sharedMesh.isReadable)
        {
            EB.Debug.LogWarning("[TftfSubmeshHider] Mesh is not readable: " + _smr.sharedMesh.name);
            return;
        }
        _runtimeMesh = UnityEngine.Object.Instantiate(_smr.sharedMesh);
        _runtimeMesh.name = _smr.sharedMesh.name + "_kitbash_rt";
        _savedTris = _runtimeMesh.GetTriangles(_submeshIndex);
        _smr.sharedMesh = _runtimeMesh;
        _ready = true;
    }

    private void LateUpdate()
    {
        if (!_ready || _runtimeMesh == null || _watched == null) return;
        bool shouldHide = false;
        for (int i = 0; i < _watched.Length; i++)
        {
            Renderer r = _watched[i];
            if (r != null && r.enabled && r.gameObject.activeInHierarchy)
            {
                shouldHide = true;
                break;
            }
        }
        if (shouldHide != _isHidden)
        {
            _isHidden = shouldHide;
            _runtimeMesh.SetTriangles(_isHidden ? EmptyTris : _savedTris, _submeshIndex, false);
        }
    }

    private void OnDestroy()
    {
        if (_runtimeMesh != null)
        {
            UnityEngine.Object.Destroy(_runtimeMesh);
            _runtimeMesh = null;
        }
    }
}

/// <summary>
/// Keeps all MeshRenderer / SkinnedMeshRenderer components hidden on a cloned projectile/FX prefab
/// (even when ObjectPool or Prop components re-enable renderers on spawn), while leaving
/// ParticleSystemRenderer intact (e.g., Mixmaster acid trail without the grenade canister mesh).
/// </summary>
public class TftfHideMeshesRuntime : MonoBehaviour
{
    public static void HideNow(GameObject go)
    {
        if (go == null) return;
        MeshRenderer[] mrs = go.GetComponentsInChildren<MeshRenderer>(true);
        for (int i = 0; i < mrs.Length; i++)
        {
            if (mrs[i] != null)
            {
                mrs[i].forceRenderingOff = true;
                mrs[i].enabled = false;
            }
        }
        SkinnedMeshRenderer[] smrs = go.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        for (int i = 0; i < smrs.Length; i++)
        {
            if (smrs[i] != null)
            {
                smrs[i].forceRenderingOff = true;
                smrs[i].enabled = false;
            }
        }
    }

    private void OnEnable()
    {
        HideNow(gameObject);
    }

    private void LateUpdate()
    {
        HideNow(gameObject);
    }
}

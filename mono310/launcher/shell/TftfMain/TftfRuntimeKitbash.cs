using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using EB;
using EB.MoveEditor;
using UnityEngine;

/// <summary>
/// Runtime AssetBundle-free kitbashing engine.
/// Reads Server/data/runtime_kitbash.json and dynamically:
///   1) Loads donor character prefabs via TFormAssetManager and registers their PrefabLib pools;
///   2) Swaps target MoveInfo definitions & AnimatorOverrideController clips (e.g. SP1/SP2/Heavy);
///   3) Swaps PrefabMoveEvent / ProjectileMoveEvent PrefabNames (e.g. bullets, muzzle flashes, FX).
/// Works identically in both live combat (BattleArbiterInitState) and Bot Showcase (TftfBotShowcase).
/// </summary>
public static class TftfRuntimeKitbash
{
    private static bool _configLoaded;
    private static Hashtable _configRoot;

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

        MoveSet moveSet = targetGo.GetComponent<MoveSet>();
        Animator targetAnim = targetGo.GetComponent<Animator>();
        if (targetAnim == null) targetAnim = targetGo.GetComponentInChildren<Animator>();

        // 3. Apply move_swaps (MoveInfo + AnimatorOverrideController clip replacement)
        bool moveSetDirty = false;
        if (moveSwaps != null && moveSwaps.Count > 0)
        {
            AnimatorOverrideController clonedAoc = null;
            List<KeyValuePair<AnimationClip, AnimationClip>> targetOverrides = null;
            bool aocDirty = false;

            if (targetAnim != null && targetAnim.runtimeAnimatorController is AnimatorOverrideController origAoc)
            {
                clonedAoc = new AnimatorOverrideController(origAoc.runtimeAnimatorController);
                targetOverrides = new List<KeyValuePair<AnimationClip, AnimationClip>>(origAoc.overridesCount);
                origAoc.GetOverrides(targetOverrides);
                clonedAoc.ApplyOverrides(targetOverrides);
            }

            for (int i = 0; i < moveSwaps.Count; i++)
            {
                Hashtable ms = moveSwaps[i] as Hashtable;
                if (ms == null) continue;
                string targetMoveName = ms["target_move"] as string;
                string donorId = ms["donor"] as string;
                string donorMoveName = ms["donor_move"] as string;
                string animState = ms["anim_state"] as string;
                string animKeyMatch = ms["anim_key_match"] as string;

                // 3a. Replace MoveInfo in target MoveSet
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
                if (clonedAoc != null && targetOverrides != null && !string.IsNullOrEmpty(donorId) && !string.IsNullOrEmpty(animKeyMatch))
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

                            // Build lookup by base Key clip and by key clip name
                            Dictionary<AnimationClip, AnimationClip> donorByKey = new Dictionary<AnimationClip, AnimationClip>();
                            Dictionary<string, AnimationClip> donorByKeyName = new Dictionary<string, AnimationClip>(StringComparer.OrdinalIgnoreCase);
                            for (int d = 0; d < donorOverrides.Count; d++)
                            {
                                AnimationClip dk = donorOverrides[d].Key;
                                AnimationClip dv = donorOverrides[d].Value;
                                if (dk != null && dv != null)
                                {
                                    donorByKey[dk] = dv;
                                    donorByKeyName[dk.name] = dv;
                                }
                            }

                            int clipSwapped = 0;
                            for (int ti = 0; ti < targetOverrides.Count; ti++)
                            {
                                AnimationClip tk = targetOverrides[ti].Key;
                                AnimationClip tv = targetOverrides[ti].Value;
                                if (tk == null) continue;
                                bool keyHit = tk.name.IndexOf(animKeyMatch, StringComparison.OrdinalIgnoreCase) >= 0;
                                bool valHit = tv != null && tv.name.IndexOf(animKeyMatch, StringComparison.OrdinalIgnoreCase) >= 0;
                                if (!keyHit && !valHit) continue;

                                AnimationClip newClip = null;
                                if (!donorByKey.TryGetValue(tk, out newClip))
                                {
                                    donorByKeyName.TryGetValue(tk.name, out newClip);
                                }
                                if (newClip == null)
                                {
                                    // Fallback: find any donor override whose key or value matches animKeyMatch
                                    for (int d = 0; d < donorOverrides.Count; d++)
                                    {
                                        AnimationClip dk = donorOverrides[d].Key;
                                        AnimationClip dv = donorOverrides[d].Value;
                                        if (dv != null && ((dk != null && dk.name.IndexOf(animKeyMatch, StringComparison.OrdinalIgnoreCase) >= 0) ||
                                                           dv.name.IndexOf(animKeyMatch, StringComparison.OrdinalIgnoreCase) >= 0))
                                        {
                                            newClip = dv;
                                            break;
                                        }
                                    }
                                }
                                if (newClip != null)
                                {
                                    targetOverrides[ti] = new KeyValuePair<AnimationClip, AnimationClip>(tk, newClip);
                                    aocDirty = true;
                                    clipSwapped++;
                                    EB.Debug.Log("[TftfKitbash] Swapped AnimClip [" + tk.name + "]: " + (tv != null ? tv.name : "null") + " -> " + newClip.name);
                                }
                            }
                            if (clipSwapped == 0)
                            {
                                EB.Debug.LogWarning("[TftfKitbash] No AnimationClip matched '" + animKeyMatch + "' on " + modelId);
                            }
                        }
                    }
                }
            }

            if (aocDirty && clonedAoc != null && targetAnim != null)
            {
                clonedAoc.ApplyOverrides(targetOverrides);
                targetAnim.runtimeAnimatorController = clonedAoc;
                targetAnim.Rebind();
            }
        }

        // Reload MoveSet if move_swaps mutated _moves
        if (moveSet != null && moveSetDirty)
        {
            moveSet.LoadMoves(force: true);
        }

        // 4. Apply prefab_swaps across all loaded MoveEvents (bullets, muzzle flashes, FX)
        Hashtable prefabSwaps = cfg["prefab_swaps"] as Hashtable;
        if (moveSet != null && prefabSwaps != null && prefabSwaps.Count > 0)
        {
            Dictionary<string, string> swapMap = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (DictionaryEntry kv in prefabSwaps)
            {
                string from = kv.Key as string;
                string to = kv.Value as string;
                if (!string.IsNullOrEmpty(from) && !string.IsNullOrEmpty(to))
                {
                    swapMap[from] = to;
                }
            }

            int totalSwapped = 0;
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
                }
                if (miDirty)
                {
                    // Rebuild pooled copies of MoveEvents so runtime pooled instances pick up the new PrefabName
                    mi.SetupPools();
                    mi.InitOwner(targetGo);
                }
            }
            EB.Debug.Log("[TftfKitbash] Completed kitbash for " + modelId + " (prefabSwaps=" + totalSwapped + ", moveSetDirty=" + moveSetDirty + ")");
        }
    }
}

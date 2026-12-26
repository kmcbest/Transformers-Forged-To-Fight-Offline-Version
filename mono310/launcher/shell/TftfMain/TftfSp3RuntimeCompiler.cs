using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using EB;
using EB.Animation.Matinee;
using EB.MoveEditor;
using UnityEngine;

/// <summary>
/// Runtime SP3 Director Script Compiler & 680-FX Block Mounter.
/// Reads Server/data/sp3_scripts/&lt;bot_id&gt;.json (hot-reloaded on every SP3 trigger) and applies:
///   1) Continuous director curves (speed/slow-mo, camera_lookat_roll, shake amplitude/frequency,
///      Vignette_Mix, Bloom_Mix, Bloom_Ramp, ColorTint_Mix, fieldOfView, etc.) directly into MatineeData.trackList;
///   2) Optional frameCount (fc) and MatineeHitEvent damage-percent (dp) overrides in MatineeData.jSONData;
///   3) AssetBundle-free runtime mounting of any of the 680 official FX blocks from donor character prefabs/stages.
/// If no script exists for a bot, returns immediately with zero impact on vanilla SP3 stages.
/// </summary>
public static class TftfSp3RuntimeCompiler
{
    public static string GetScriptPath(string modelId)
    {
        if (string.IsNullOrEmpty(modelId)) return null;
        string dir = Path.Combine(Application.persistentDataPath, "tftf/Server/data/sp3_scripts");
        string exact = Path.Combine(dir, modelId + ".json");
        if (File.Exists(exact)) return exact;
        string lower = Path.Combine(dir, modelId.ToLowerInvariant() + ".json");
        if (File.Exists(lower)) return lower;
        return null;
    }

    public static bool HasScript(string modelId)
    {
        return !string.IsNullOrEmpty(GetScriptPath(modelId));
    }

    public static IEnumerator ApplyCoroutine(TFormMatineeStage stage, string modelId)
    {
        if (stage == null || string.IsNullOrEmpty(modelId)) yield break;
        string path = GetScriptPath(modelId);
        if (string.IsNullOrEmpty(path)) yield break;

        Hashtable script = null;
        try
        {
            script = EB.JSON.Parse(File.ReadAllText(path)) as Hashtable;
        }
        catch (Exception e)
        {
            EB.Debug.LogWarning("[TftfSp3] Failed to parse script " + path + ": " + e.Message);
            yield break;
        }
        if (script == null) yield break;

        EB.Debug.Log("[TftfSp3] Applying director script for " + modelId + " from " + path);

        // 1. Apply continuous curves to stage.matineeData.trackList
        MatineeData md = stage.matineeData;
        if (md != null)
        {
            Hashtable curvesCfg = script["curves"] as Hashtable;
            if (curvesCfg != null && curvesCfg.Count > 0)
            {
                ApplyCurves(md, curvesCfg);
            }

            // 2. Apply optional duration/frameCount & hit damage overrides to jSONData
            ApplyJsonOverrides(md, script);
        }

        // 3. Dynamically mount extra FX blocks from donor bots (zero AssetBundle repack!)
        ArrayList extraFx = script["extra_fx"] as ArrayList;
        if (extraFx != null && extraFx.Count > 0)
        {
            yield return stage.StartCoroutine(MountExtraFxCoroutine(stage, extraFx));
        }
    }

    private static void ApplyCurves(MatineeData md, Hashtable curvesCfg)
    {
        if (md == null || md.trackList == null) return;
        int patched = 0;

        foreach (DictionaryEntry entry in curvesCfg)
        {
            string propName = entry.Key as string;
            ArrayList kfList = entry.Value as ArrayList;
            if (string.IsNullOrEmpty(propName) || kfList == null || kfList.Count == 0) continue;

            AnimationCurve curve = BuildCurve(kfList);
            if (curve == null) continue;

            bool found = false;
            for (int ti = 0; ti < md.trackList.Count; ti++)
            {
                MatineeData.TrackDataInfo tdi = md.trackList[ti];
                if (tdi == null || tdi.propertyList == null) continue;
                for (int pi = 0; pi < tdi.propertyList.Count; pi++)
                {
                    MatineeData.MatineePropertyDataInfo pdi = tdi.propertyList[pi];
                    if (pdi == null || pdi.propInfo == null) continue;
                    if (string.Equals(pdi.propInfo.infoName, propName, StringComparison.OrdinalIgnoreCase))
                    {
                        if (pdi.curves == null) pdi.curves = new List<AnimationCurve>();
                        if (pdi.curves.Count == 0) pdi.curves.Add(curve);
                        else pdi.curves[0] = curve;
                        found = true;
                        patched++;
                    }
                }
            }
            if (!found)
            {
                EB.Debug.Log("[TftfSp3] Curve property '" + propName + "' not pre-existing on stage trackList (skipped)");
            }
        }
        EB.Debug.Log("[TftfSp3] Patched " + patched + " MatineeData curves");
    }

    private static AnimationCurve BuildCurve(ArrayList kfList)
    {
        List<Keyframe> kfs = new List<Keyframe>(kfList.Count);
        for (int i = 0; i < kfList.Count; i++)
        {
            ArrayList pair = kfList[i] as ArrayList;
            if (pair != null && pair.Count >= 2)
            {
                float t = ToFloat(pair[0], 0f);
                float v = ToFloat(pair[1], 0f);
                kfs.Add(new Keyframe(t, v));
            }
            else if (kfList[i] is Hashtable ht)
            {
                float t = ToFloat(ht["t"], 0f);
                float v = ToFloat(ht["v"], 0f);
                kfs.Add(new Keyframe(t, v));
            }
        }
        if (kfs.Count == 0) return null;
        return new AnimationCurve(kfs.ToArray());
    }

    private static void ApplyJsonOverrides(MatineeData md, Hashtable script)
    {
        if (string.IsNullOrEmpty(md.jSONData)) return;
        bool hasHits = script["hits"] is ArrayList hitsArr && hitsArr.Count > 0;
        bool hasFc = script.ContainsKey("frame_count");
        if (!hasHits && !hasFc) return;

        Hashtable root = EB.JSON.Parse(md.jSONData) as Hashtable;
        if (root == null) return;

        if (hasFc)
        {
            int fc = (int)ToFloat(script["frame_count"], 0f);
            if (fc > 0) root["fc"] = fc;
        }

        if (hasHits)
        {
            ArrayList hitsCfg = script["hits"] as ArrayList;
            ArrayList tracks = root["tl"] as ArrayList;
            if (tracks != null)
            {
                // Replace existing MatineeHitEvent entries on first track that owns hit events
                for (int ti = 0; ti < tracks.Count; ti++)
                {
                    Hashtable tr = tracks[ti] as Hashtable;
                    ArrayList evs = tr != null ? tr["el"] as ArrayList : null;
                    if (evs == null) continue;
                    bool hadHit = false;
                    for (int ei = evs.Count - 1; ei >= 0; ei--)
                    {
                        Hashtable ev = evs[ei] as Hashtable;
                        string typeName = ev != null ? ev["$type"] as string : null;
                        if (typeName != null && typeName.IndexOf("MatineeHitEvent", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            evs.RemoveAt(ei);
                            hadHit = true;
                        }
                    }
                    if (hadHit)
                    {
                        for (int hi = 0; hi < hitsCfg.Count; hi++)
                        {
                            Hashtable hc = hitsCfg[hi] as Hashtable;
                            if (hc == null) continue;
                            Hashtable newEv = new Hashtable();
                            newEv["$type"] = "MatineeHitEvent, Assembly-CSharp";
                            newEv["t"] = ToFloat(hc["t"], 1f);
                            newEv["dp"] = ToFloat(hc["dp"], 1f / hitsCfg.Count);
                            newEv["db"] = hc.ContainsKey("db") && Convert.ToBoolean(hc["db"]);
                            evs.Add(newEv);
                        }
                        EB.Debug.Log("[TftfSp3] Replaced MatineeHitEvents count=" + hitsCfg.Count);
                        break;
                    }
                }
            }
        }

        md.jSONData = EB.JSON.Stringify(root);
    }

    private static IEnumerator MountExtraFxCoroutine(TFormMatineeStage stage, ArrayList extraFx)
    {
        // Collect unique donor bots
        HashSet<string> donors = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < extraFx.Count; i++)
        {
            Hashtable item = extraFx[i] as Hashtable;
            string donor = item != null ? item["donor"] as string : null;
            if (!string.IsNullOrEmpty(donor)) donors.Add(donor);
        }

        Dictionary<string, GameObject> donorPrefabs = new Dictionary<string, GameObject>(StringComparer.OrdinalIgnoreCase);
        foreach (string donorId in donors)
        {
            bool done = false;
            GameObject loaded = null;
            TFormAssetManager.Instance.Load(donorId, TFormAssetManager.eASSET_TYPE.Character, delegate (object obj)
            {
                loaded = obj as GameObject;
                done = true;
            }, hold: true);

            float waited = 0f;
            while (!done && waited < 10f)
            {
                waited += UnityEngine.Time.unscaledDeltaTime;
                yield return null;
            }
            if (loaded != null) donorPrefabs[donorId] = loaded;
        }

        if (stage == null) yield break;
        TftfSp3ExtraFxRunner runner = stage.gameObject.GetComponent<TftfSp3ExtraFxRunner>();
        if (runner == null) runner = stage.gameObject.AddComponent<TftfSp3ExtraFxRunner>();
        runner.Init(stage);

        int mounted = 0;
        for (int i = 0; i < extraFx.Count; i++)
        {
            Hashtable item = extraFx[i] as Hashtable;
            if (item == null) continue;
            string donorId = item["donor"] as string;
            string fxName = item["fx"] as string;
            if (string.IsNullOrEmpty(fxName)) continue;

            GameObject fxPrefab = FindFxPrefab(donorPrefabs, donorId, fxName);
            if (fxPrefab == null)
            {
                EB.Debug.LogWarning("[TftfSp3] Extra FX not found: " + fxName + " (donor=" + donorId + ")");
                continue;
            }

            float startTime = ToFloat(item["t"], 0f);
            float duration = ToFloat(item["duration"], 2.0f);
            string targetKind = (item["target"] as string) ?? "stage";
            string boneName = (item["bone"] as string) ?? string.Empty;
            Vector3 offset = ParseVec3(item["offset"], Vector3.zero);
            Vector3 euler = ParseVec3(item["rot"], Vector3.zero);
            float scale = ToFloat(item["scale"], 1f);

            runner.AddCue(fxPrefab, startTime, duration, targetKind, boneName, offset, euler, scale);
            mounted++;
        }
        EB.Debug.Log("[TftfSp3] Mounted " + mounted + " extra FX cues on " + stage.name);
    }

    private static GameObject FindFxPrefab(Dictionary<string, GameObject> donorPrefabs, string donorId, string fxName)
    {
        GameObject donorPrefab;
        if (!string.IsNullOrEmpty(donorId) && donorPrefabs.TryGetValue(donorId, out donorPrefab) && donorPrefab != null)
        {
            // 1. Search donor PrefabLib
            PrefabLib[] libs = donorPrefab.GetComponentsInChildren<PrefabLib>(true);
            for (int li = 0; li < libs.Length; li++)
            {
                if (libs[li] == null || libs[li].PrefabList == null) continue;
                for (int pi = 0; pi < libs[li].PrefabList.Count; pi++)
                {
                    GameObject p = libs[li].PrefabList[pi] != null ? libs[li].PrefabList[pi].Prefab : null;
                    if (p != null && string.Equals(p.name, fxName, StringComparison.OrdinalIgnoreCase)) return p;
                }
            }

            // 2. Search donor SpecialStagePrefab hierarchy (where most of the 680 SP3 FX blocks live!)
            PlayerReferences refs = donorPrefab.GetComponent<PlayerReferences>();
            if (refs != null && refs.SpecialStagePrefab != null)
            {
                Transform found = FindChildRecursive(refs.SpecialStagePrefab.transform, fxName);
                if (found != null) return found.gameObject;
            }

            // 3. Search donor root hierarchy
            Transform rootFound = FindChildRecursive(donorPrefab.transform, fxName);
            if (rootFound != null) return rootFound.gameObject;
        }
        return null;
    }

    private static Transform FindChildRecursive(Transform root, string name)
    {
        if (root == null) return null;
        if (string.Equals(root.name, name, StringComparison.OrdinalIgnoreCase)) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            Transform r = FindChildRecursive(root.GetChild(i), name);
            if (r != null) return r;
        }
        return null;
    }

    private static float ToFloat(object o, float fallback)
    {
        if (o == null) return fallback;
        try { return Convert.ToSingle(o); }
        catch { return fallback; }
    }

    private static Vector3 ParseVec3(object o, Vector3 fallback)
    {
        ArrayList arr = o as ArrayList;
        if (arr != null && arr.Count >= 3)
        {
            return new Vector3(ToFloat(arr[0], 0f), ToFloat(arr[1], 0f), ToFloat(arr[2], 0f));
        }
        return fallback;
    }
}

/// <summary>
/// Attached dynamically to a TFormMatineeStage to play &amp; clean up extra runtime-mounted FX cues
/// synchronized with MatineeContainer.runningTime.
/// </summary>
public sealed class TftfSp3ExtraFxRunner : MonoBehaviour
{
    private sealed class FxCue
    {
        public GameObject Prefab;
        public float StartTime;
        public float EndTime;
        public string TargetKind;
        public string BoneName;
        public Vector3 Offset;
        public Vector3 Euler;
        public float Scale;
        public GameObject Instance;
        public bool Started;
        public bool Stopped;
    }

    private TFormMatineeStage _stage;
    private readonly List<FxCue> _cues = new List<FxCue>();

    public void Init(TFormMatineeStage stage)
    {
        _stage = stage;
        CleanupInstances();
        _cues.Clear();
    }

    public void AddCue(GameObject prefab, float startTime, float duration, string targetKind, string boneName, Vector3 offset, Vector3 euler, float scale)
    {
        _cues.Add(new FxCue
        {
            Prefab = prefab,
            StartTime = startTime,
            EndTime = startTime + Mathf.Max(0.1f, duration),
            TargetKind = targetKind,
            BoneName = boneName,
            Offset = offset,
            Euler = euler,
            Scale = scale <= 0f ? 1f : scale
        });
    }

    private void Update()
    {
        if (_stage == null || _stage.MatineeContainer == null || !_stage.IsPlaying) return;
        float t = _stage.MatineeContainer.runningTime;

        for (int i = 0; i < _cues.Count; i++)
        {
            FxCue c = _cues[i];
            if (!c.Started && t >= c.StartTime)
            {
                c.Started = true;
                SpawnCue(c);
            }
            if (c.Started && !c.Stopped && t >= c.EndTime)
            {
                c.Stopped = true;
                if (c.Instance != null)
                {
                    Destroy(c.Instance);
                    c.Instance = null;
                }
            }
        }
    }

    private void SpawnCue(FxCue c)
    {
        if (c.Prefab == null || _stage == null) return;
        Transform parent = ResolveAttachTransform(c.TargetKind, c.BoneName);
        GameObject inst = Instantiate(c.Prefab, parent);
        inst.transform.localPosition = c.Offset;
        inst.transform.localEulerAngles = c.Euler;
        inst.transform.localScale = c.Prefab.transform.localScale * c.Scale;
        inst.SetActive(true);

        ParticleSystem[] pss = inst.GetComponentsInChildren<ParticleSystem>(true);
        for (int i = 0; i < pss.Length; i++)
        {
            pss[i].Clear(true);
            pss[i].Play(true);
        }
        c.Instance = inst;
    }

    private Transform ResolveAttachTransform(string targetKind, string boneName)
    {
        GameObject root = _stage.gameObject;
        if (string.Equals(targetKind, "actor0", StringComparison.OrdinalIgnoreCase) && _stage.actorInfoList.Count > 0 && _stage.actorInfoList[0].actor != null)
        {
            root = _stage.actorInfoList[0].actor;
        }
        else if (string.Equals(targetKind, "actor1", StringComparison.OrdinalIgnoreCase) && _stage.actorInfoList.Count > 1 && _stage.actorInfoList[1].actor != null)
        {
            root = _stage.actorInfoList[1].actor;
        }
        if (!string.IsNullOrEmpty(boneName) && root != null)
        {
            Transform found = FindBone(root.transform, boneName);
            if (found != null) return found;
        }
        return root != null ? root.transform : transform;
    }

    private static Transform FindBone(Transform root, string name)
    {
        if (root == null) return null;
        if (string.Equals(root.name, name, StringComparison.OrdinalIgnoreCase)) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            Transform r = FindBone(root.GetChild(i), name);
            if (r != null) return r;
        }
        return null;
    }

    private void CleanupInstances()
    {
        for (int i = 0; i < _cues.Count; i++)
        {
            if (_cues[i].Instance != null)
            {
                Destroy(_cues[i].Instance);
                _cues[i].Instance = null;
            }
        }
    }

    private void OnDestroy()
    {
        CleanupInstances();
    }
}

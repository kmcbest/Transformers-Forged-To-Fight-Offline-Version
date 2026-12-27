using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using EB;
using EB.Animation.Matinee;
using EB.MoveEditor;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;

/// <summary>
/// Runtime SP3 Director Script Compiler, Multi-Donor Stitched SP3 Director &amp; 680-FX Block Mounter.
/// Reads Server/data/sp3_scripts/&lt;bot_id&gt;.json (hot-reloaded on every SP3 trigger) and applies:
///   1) Continuous director curves (speed/slow-mo, camera_lookat_roll, shake amplitude/frequency,
///      Vignette_Mix, Bloom_Mix, Bloom_Ramp, ColorTint_Mix, fieldOfView, etc.) directly into MatineeData.trackList;
///   2) Duration/frameCount (MC.duration / MC.fc) and MatineeHitEvent overrides in MatineeData.jSONData (TRACKS dict);
///   3) Optional multi-donor stitched SP3 direction (stitched_sp3): dual Actor0/Actor1 PlayableGraph slicing &amp; looping,
///      ground-clamping, vehicle form grind track, weapon prop reverse-grip override, and multi-shot cinematic camera;
///   4) AssetBundle-free runtime mounting of any of the 680 official FX blocks from donor character prefabs/stages.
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

        bool clearHostFx = script.ContainsKey("clear_host_fx") && Convert.ToBoolean(script["clear_host_fx"]);

        // 1. Clone MatineeData so repeated hot-reload SP3 plays in Showcase never corrupt the prefab asset
        if (stage.matineeData != null)
        {
            stage.matineeData = UnityEngine.Object.Instantiate(stage.matineeData);
        }
        MatineeData md = stage.matineeData;
        if (md != null)
        {
            Hashtable curvesCfg = script["curves"] as Hashtable;
            if (curvesCfg != null && curvesCfg.Count > 0)
            {
                ApplyCurves(md, curvesCfg);
            }

            // 2. Apply duration/frameCount & hit damage overrides to jSONData (MC + TRACKS schema)
            ApplyJsonOverrides(md, script, clearHostFx);
        }

        // 3. Collect all donor IDs needed by stitched_sp3 + extra_fx and load them once
        HashSet<string> donorIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        ArrayList extraFx = script["extra_fx"] as ArrayList;
        if (extraFx != null)
        {
            for (int i = 0; i < extraFx.Count; i++)
            {
                Hashtable item = extraFx[i] as Hashtable;
                string d = item != null ? item["donor"] as string : null;
                if (!string.IsNullOrEmpty(d)) donorIds.Add(d);
            }
        }
        Hashtable stitchedCfg = script["stitched_sp3"] as Hashtable;
        if (stitchedCfg != null)
        {
            ArrayList segs = stitchedCfg["segments"] as ArrayList;
            if (segs != null)
            {
                for (int i = 0; i < segs.Count; i++)
                {
                    Hashtable seg = segs[i] as Hashtable;
                    if (seg == null) continue;
                    string d0 = seg["actor0_donor"] as string;
                    string d1 = seg["actor1_donor"] as string;
                    string dBoth = seg["donor"] as string;
                    if (!string.IsNullOrEmpty(dBoth)) donorIds.Add(dBoth);
                    if (!string.IsNullOrEmpty(d0)) donorIds.Add(d0);
                    if (!string.IsNullOrEmpty(d1)) donorIds.Add(d1);
                }
            }
        }
        ArrayList relayStages = script["relay_stages"] as ArrayList;
        if (relayStages != null)
        {
            for (int i = 0; i < relayStages.Count; i++)
            {
                Hashtable rs = relayStages[i] as Hashtable;
                string d = rs != null ? rs["donor"] as string : null;
                if (!string.IsNullOrEmpty(d)) donorIds.Add(d);
            }
        }

        Dictionary<string, GameObject> donorPrefabs = new Dictionary<string, GameObject>(StringComparer.OrdinalIgnoreCase);
        foreach (string donorId in donorIds)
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
            else EB.Debug.LogWarning("[TftfSp3] Donor failed to load: " + donorId);
        }

        if (stage == null) yield break;

        // 4. Attach multi-donor SP3 relay (Option 1: native donor stages with 100% official RootMotion & cameras!)
        if (relayStages != null && relayStages.Count > 0)
        {
            SetupStageRelay(stage, relayStages, donorPrefabs);
            yield break;
        }

        // 4b. Attach multi-donor stitched SP3 director if configured
        if (stitchedCfg != null)
        {
            SetupStitchedDirector(stage, stitchedCfg, donorPrefabs);
        }

        // 5. Dynamically mount extra FX blocks from donor bots (zero AssetBundle repack!)
        if (extraFx != null && extraFx.Count > 0)
        {
            MountExtraFx(stage, extraFx, donorPrefabs);
        }
    }

    private static void SilenceHostEnabledCurves(MatineeData md)
    {
        if (md == null || md.trackList == null) return;
        int cleared = 0;
        for (int ti = 0; ti < md.trackList.Count; ti++)
        {
            MatineeData.TrackDataInfo tdi = md.trackList[ti];
            if (tdi == null || tdi.propertyList == null) continue;
            for (int pi = 0; pi < tdi.propertyList.Count; pi++)
            {
                MatineeData.MatineePropertyDataInfo pdi = tdi.propertyList[pi];
                if (pdi == null || pdi.propInfo == null) continue;
                if (string.Equals(pdi.propInfo.infoName, "m_Enabled", StringComparison.OrdinalIgnoreCase))
                {
                    pdi.curves = new List<AnimationCurve>();
                    cleared++;
                }
            }
        }
        EB.Debug.Log("[TftfSp3] Cleared " + cleared + " host m_Enabled curves for stitched SP3");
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

    private static void ApplyJsonOverrides(MatineeData md, Hashtable script, bool clearHostFx)
    {
        if (string.IsNullOrEmpty(md.jSONData)) return;
        bool hasHits = script["hits"] is ArrayList hitsArr && hitsArr.Count > 0;
        bool hasFc = script.ContainsKey("frame_count");
        bool hasDur = script.ContainsKey("duration");
        if (!hasHits && !hasFc && !hasDur && !clearHostFx) return;

        Hashtable root = EB.JSON.Parse(md.jSONData) as Hashtable;
        if (root == null) return;

        // Real MatineeData.jSONData schema: { "MC": { "duration": 7.333, "fc": 220, "lo": false }, "TRACKS": { "track_X_econtainer_Y": { "eventCount": N, "e_0": {...} } } }
        Hashtable mc = root["MC"] as Hashtable;
        if (mc != null)
        {
            if (hasFc)
            {
                int fc = (int)ToFloat(script["frame_count"], 0f);
                if (fc > 0)
                {
                    mc["fc"] = fc;
                    if (!hasDur) mc["duration"] = fc / 30.0f;
                }
            }
            if (hasDur)
            {
                float dur = ToFloat(script["duration"], 0f);
                if (dur > 0f)
                {
                    mc["duration"] = dur;
                    if (!hasFc) mc["fc"] = Mathf.RoundToInt(dur * 30f);
                }
            }
        }

        Hashtable tracks = root["TRACKS"] as Hashtable;
        if (tracks != null)
        {
            bool replacedHits = false;
            int silencedContainers = 0;

            List<string> keys = new List<string>();
            foreach (DictionaryEntry de in tracks)
            {
                if (de.Key is string ks) keys.Add(ks);
            }

            for (int ki = 0; ki < keys.Count; ki++)
            {
                Hashtable container = tracks[keys[ki]] as Hashtable;
                if (container == null || !container.ContainsKey("eventCount")) continue;
                int evCount = (int)ToFloat(container["eventCount"], 0f);
                if (evCount <= 0) continue;

                bool isHitContainer = false;
                bool isHostFxContainer = false;
                for (int ei = 0; ei < evCount; ei++)
                {
                    Hashtable ev = container["e_" + ei] as Hashtable;
                    string tt = ev != null ? ev["tt"] as string : null;
                    if (string.IsNullOrEmpty(tt)) continue;
                    if (string.Equals(tt, "MatineeHitEvent", StringComparison.OrdinalIgnoreCase))
                    {
                        isHitContainer = true;
                    }
                    else if (tt.IndexOf("PlayParticleSystemEvent", StringComparison.OrdinalIgnoreCase) >= 0 ||
                             tt.IndexOf("RBParticleMatineeEvent", StringComparison.OrdinalIgnoreCase) >= 0 ||
                             tt.IndexOf("PlayTrailRenderer", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        isHostFxContainer = true;
                    }
                }

                if (hasHits && isHitContainer && !replacedHits)
                {
                    ArrayList hitsCfg = script["hits"] as ArrayList;
                    for (int ei = 0; ei < evCount; ei++) container.Remove("e_" + ei);
                    for (int hi = 0; hi < hitsCfg.Count; hi++)
                    {
                        Hashtable hc = hitsCfg[hi] as Hashtable;
                        if (hc == null) continue;
                        Hashtable newEv = new Hashtable();
                        newEv["tt"] = "MatineeHitEvent";
                        newEv["et"] = ToFloat(hc["t"], 1f);
                        newEv["dp"] = ToFloat(hc["dp"], 1f / hitsCfg.Count);
                        newEv["db"] = hc.ContainsKey("db") && Convert.ToBoolean(hc["db"]);
                        newEv["ed"] = 0;
                        newEv["ord"] = false;
                        container["e_" + hi] = newEv;
                    }
                    container["eventCount"] = hitsCfg.Count;
                    replacedHits = true;
                    EB.Debug.Log("[TftfSp3] Replaced MatineeHitEvents in " + keys[ki] + " count=" + hitsCfg.Count);
                }
                else if (clearHostFx && isHostFxContainer)
                {
                    for (int ei = 0; ei < evCount; ei++) container.Remove("e_" + ei);
                    container["eventCount"] = 0;
                    silencedContainers++;
                }
            }
            if (silencedContainers > 0)
            {
                EB.Debug.Log("[TftfSp3] Silenced " + silencedContainers + " host FX event containers");
            }
        }

        md.jSONData = EB.JSON.Stringify(root);
    }

    private static AnimationClip FindSp3Clip(GameObject donorPrefab, bool isHitReaction)
    {
        if (donorPrefab == null) return null;
        Animator anim = donorPrefab.GetComponent<Animator>();
        if (anim == null) anim = donorPrefab.GetComponentInChildren<Animator>(true);
        AnimatorOverrideController aoc = anim != null ? anim.runtimeAnimatorController as AnimatorOverrideController : null;
        if (aoc == null) return null;

        List<KeyValuePair<AnimationClip, AnimationClip>> overrides = new List<KeyValuePair<AnimationClip, AnimationClip>>(aoc.overridesCount);
        aoc.GetOverrides(overrides);

        for (int i = 0; i < overrides.Count; i++)
        {
            AnimationClip dk = overrides[i].Key;
            AnimationClip dv = overrides[i].Value;
            AnimationClip eff = dv != null ? dv : dk;
            if (eff == null) continue;
            string kName = dk != null ? dk.name : string.Empty;
            string eName = eff.name;
            bool isSp3 = kName.IndexOf("Special_03", StringComparison.OrdinalIgnoreCase) >= 0 ||
                         eName.IndexOf("Special_03", StringComparison.OrdinalIgnoreCase) >= 0 ||
                         eName.IndexOf("Special03", StringComparison.OrdinalIgnoreCase) >= 0;
            if (!isSp3) continue;
            bool isReact = kName.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0 ||
                           eName.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0;
            if (isReact == isHitReaction) return eff;
        }
        return null;
    }

    private static void SetupStageRelay(TFormMatineeStage hostStage, ArrayList relayStages, Dictionary<string, GameObject> donorPrefabs)
    {
        TftfSp3StageRelay relay = hostStage.gameObject.GetComponent<TftfSp3StageRelay>();
        if (relay == null) relay = hostStage.gameObject.AddComponent<TftfSp3StageRelay>();

        List<TftfSp3StageRelay.RelayStep> steps = new List<TftfSp3StageRelay.RelayStep>();
        for (int i = 0; i < relayStages.Count; i++)
        {
            Hashtable rs = relayStages[i] as Hashtable;
            if (rs == null) continue;
            string donorId = rs["donor"] as string;
            GameObject donorPrefab;
            if (string.IsNullOrEmpty(donorId) || !donorPrefabs.TryGetValue(donorId, out donorPrefab) || donorPrefab == null) continue;

            PlayerReferences dRefs = donorPrefab.GetComponent<PlayerReferences>();
            if (dRefs == null) dRefs = donorPrefab.GetComponentInChildren<PlayerReferences>(true);
            if (dRefs == null || dRefs.SpecialStagePrefab == null)
            {
                EB.Debug.LogWarning("[TftfSp3Relay] Donor has no SpecialStagePrefab: " + donorId);
                continue;
            }

            TftfSp3StageRelay.RelayStep step = new TftfSp3StageRelay.RelayStep();
            step.DonorId = donorId;
            step.DonorStagePrefab = dRefs.SpecialStagePrefab;
            step.Actor0Clip = FindSp3Clip(donorPrefab, false);
            step.Actor1Clip = FindSp3Clip(donorPrefab, true);
            step.StartTime = ToFloat(rs["start_t"], 0f);
            step.EndTime = ToFloat(rs["end_t"], 7.5f);
            step.Repeat = Mathf.Max(1, (int)ToFloat(rs["repeat"], 1f));
            step.ShowVehicle = rs.ContainsKey("show_vehicle") && Convert.ToBoolean(rs["show_vehicle"]);
            step.VehicleStartTime = rs.ContainsKey("veh_start_t") ? ToFloat(rs["veh_start_t"], step.StartTime) : step.StartTime;
            step.VehicleEndTime = rs.ContainsKey("veh_end_t") ? ToFloat(rs["veh_end_t"], step.EndTime) : step.EndTime;
            step.VehicleMode = (rs["veh_mode"] as string) ?? (donorId.IndexOf("megatron_gs", StringComparison.OrdinalIgnoreCase) >= 0 ? "tank" : "car");
            step.VehicleEulerOffset = ParseVec3(rs["veh_rot_offset"], Vector3.zero);
            step.VehiclePosOffset = ParseVec3(rs["veh_pos_offset"], Vector3.zero);
            if (step.ShowVehicle)
            {
                Transform dVeh = FindChildRecursive(donorPrefab.transform, "transformed");
                if (dVeh != null)
                {
                    step.DonorVehiclePrefab = dVeh.gameObject;
                    Animator dVehAnim = dVeh.GetComponent<Animator>();
                    AnimatorOverrideController dVehAoc = dVehAnim != null ? dVehAnim.runtimeAnimatorController as AnimatorOverrideController : null;
                    if (dVehAoc != null)
                    {
                        List<KeyValuePair<AnimationClip, AnimationClip>> vOv = new List<KeyValuePair<AnimationClip, AnimationClip>>(dVehAoc.overridesCount);
                        dVehAoc.GetOverrides(vOv);
                        for (int vi = 0; vi < vOv.Count; vi++)
                        {
                            AnimationClip vc = vOv[vi].Value != null ? vOv[vi].Value : vOv[vi].Key;
                            if (vc != null && (vc.name.IndexOf("Special_03", StringComparison.OrdinalIgnoreCase) >= 0 || vc.name.IndexOf("Special03", StringComparison.OrdinalIgnoreCase) >= 0))
                            {
                                step.DonorVehicleClip = vc;
                                break;
                            }
                        }
                    }
                }
            }
            step.PropRotOffset = ParseVec3(rs["prop_rot_offset"], Vector3.zero);
            step.PropPosOffset = ParseVec3(rs["prop_pos_offset"], Vector3.zero);
            step.PropStartTime = rs.ContainsKey("prop_start_t") ? ToFloat(rs["prop_start_t"], step.StartTime) : step.StartTime;
            step.PropEndTime = rs.ContainsKey("prop_end_t") ? ToFloat(rs["prop_end_t"], step.EndTime) : step.EndTime;
            ArrayList propsArr = rs["props"] as ArrayList;
            if (propsArr != null)
            {
                for (int pi = 0; pi < propsArr.Count; pi++)
                {
                    string pn = propsArr[pi] as string;
                    if (!string.IsNullOrEmpty(pn)) step.Props.Add(pn);
                }
            }
            steps.Add(step);
        }

        relay.Init(hostStage, steps);
        EB.Debug.Log("[TftfSp3Relay] Initialized relay with " + steps.Count + " native donor stage steps");
    }

    private static void SetupStitchedDirector(TFormMatineeStage stage, Hashtable cfg, Dictionary<string, GameObject> donorPrefabs)
    {
        TftfSp3StitchedDirector dir = stage.gameObject.GetComponent<TftfSp3StitchedDirector>();
        if (dir == null) dir = stage.gameObject.AddComponent<TftfSp3StitchedDirector>();

        TftfSp3StitchedDirector.DirectorPlan plan = new TftfSp3StitchedDirector.DirectorPlan();
        plan.BlendSec = ToFloat(cfg["blend_sec"], 0.12f);

        ArrayList segs = cfg["segments"] as ArrayList;
        if (segs != null)
        {
            float cursor = 0f;
            for (int i = 0; i < segs.Count; i++)
            {
                Hashtable s = segs[i] as Hashtable;
                if (s == null) continue;
                string donorBoth = s["donor"] as string;
                string d0 = (s["actor0_donor"] as string) ?? donorBoth;
                string d1 = (s["actor1_donor"] as string) ?? donorBoth;

                float startSec = ToFloat(s["start_t"], 0f);
                float endSec = ToFloat(s["end_t"], startSec + 1.0f);
                float segDur = Mathf.Max(0.05f, endSec - startSec);
                float a0Start = s.ContainsKey("actor0_clip_start") ? ToFloat(s["actor0_clip_start"], startSec) : startSec;
                float a1Start = s.ContainsKey("actor1_clip_start") ? ToFloat(s["actor1_clip_start"], startSec) : startSec;
                float a0Spd = ToFloat(s["actor0_speed"], 1f);
                float a1Spd = ToFloat(s["actor1_speed"], 1f);
                int repeat = Mathf.Max(1, (int)ToFloat(s["repeat"], 1f));
                bool groundY = s.ContainsKey("ground_y") && Convert.ToBoolean(s["ground_y"]);
                bool useRootMotion = s.ContainsKey("root_motion") && Convert.ToBoolean(s["root_motion"]);
                bool hideActor0 = s.ContainsKey("hide_actor0_robot") && Convert.ToBoolean(s["hide_actor0_robot"]);
                Vector3 a0Off = ParseVec3(s["actor0_offset"], Vector3.zero);
                Vector3 a1Off = ParseVec3(s["actor1_offset"], Vector3.zero);
                float a0Yaw = ToFloat(s["actor0_yaw"], 0f);
                float a1Yaw = ToFloat(s["actor1_yaw"], 0f);

                GameObject p0 = null, p1 = null;
                if (!string.IsNullOrEmpty(d0)) donorPrefabs.TryGetValue(d0, out p0);
                if (!string.IsNullOrEmpty(d1)) donorPrefabs.TryGetValue(d1, out p1);
                AnimationClip c0 = FindSp3Clip(p0, false);
                AnimationClip c1 = FindSp3Clip(p1, true);

                for (int r = 0; r < repeat; r++)
                {
                    TftfSp3StitchedDirector.AnimSegment seg = new TftfSp3StitchedDirector.AnimSegment();
                    seg.TimelineStart = cursor;
                    seg.TimelineEnd = cursor + segDur;
                    seg.ClipStart = startSec;
                    seg.Actor0ClipStart = a0Start;
                    seg.Actor1ClipStart = a1Start;
                    seg.Actor0Speed = a0Spd;
                    seg.Actor1Speed = a1Spd;
                    seg.ClipDuration = segDur;
                    seg.Actor0Clip = c0;
                    seg.Actor1Clip = c1;
                    seg.GroundY = groundY;
                    seg.RootMotion = useRootMotion;
                    seg.HideActor0Robot = hideActor0;
                    seg.Actor0Offset = a0Off;
                    seg.Actor1Offset = a1Off;
                    seg.Actor0Yaw = a0Yaw;
                    seg.Actor1Yaw = a1Yaw;
                    plan.AnimSegments.Add(seg);
                    cursor += segDur;
                }
            }
            plan.TotalDuration = cursor;
        }

        // Vehicle form segments (show actor0's car/alt form with procedural grind/drift pose)
        ArrayList vehSegs = cfg["vehicle_segments"] as ArrayList;
        if (vehSegs != null)
        {
            for (int i = 0; i < vehSegs.Count; i++)
            {
                Hashtable vs = vehSegs[i] as Hashtable;
                if (vs == null) continue;
                TftfSp3StitchedDirector.VehicleSegment v = new TftfSp3StitchedDirector.VehicleSegment();
                v.StartTime = ToFloat(vs["start_t"], 0f);
                v.EndTime = ToFloat(vs["end_t"], 1f);
                v.BasePos = ParseVec3(vs["pos"], Vector3.zero);
                v.BaseEuler = ParseVec3(vs["rot"], Vector3.zero);
                v.Scale = ParseVec3(vs["scale"], Vector3.one);
                v.GrindAmpPos = ParseVec3(vs["grind_pos_amp"], Vector3.zero);
                v.GrindAmpRot = ParseVec3(vs["grind_rot_amp"], Vector3.zero);
                v.GrindFreq = ToFloat(vs["grind_freq"], 12f);
                plan.VehicleSegments.Add(v);
            }
        }

        // Weapon prop segments (toggle PropsController props with temporary reverse-grip rotation override)
        ArrayList propSegs = cfg["prop_segments"] as ArrayList;
        if (propSegs != null)
        {
            for (int i = 0; i < propSegs.Count; i++)
            {
                Hashtable ps = propSegs[i] as Hashtable;
                if (ps == null) continue;
                TftfSp3StitchedDirector.PropSegment p = new TftfSp3StitchedDirector.PropSegment();
                p.StartTime = ToFloat(ps["start_t"], 0f);
                p.EndTime = ToFloat(ps["end_t"], 1f);
                p.RotOffset = ParseVec3(ps["rot_offset"], Vector3.zero);
                p.PosOffset = ParseVec3(ps["pos_offset"], Vector3.zero);
                ArrayList names = ps["props"] as ArrayList;
                if (names != null)
                {
                    for (int ni = 0; ni < names.Count; ni++)
                    {
                        string pn = names[ni] as string;
                        if (!string.IsNullOrEmpty(pn)) p.PropNames.Add(pn);
                    }
                }
                plan.PropSegments.Add(p);
            }
        }

        // Cinematic camera keyframes
        ArrayList camShots = cfg["camera_shots"] as ArrayList;
        if (camShots != null)
        {
            for (int i = 0; i < camShots.Count; i++)
            {
                Hashtable cs = camShots[i] as Hashtable;
                if (cs == null) continue;
                TftfSp3StitchedDirector.CameraShot shot = new TftfSp3StitchedDirector.CameraShot();
                shot.StartTime = ToFloat(cs["start_t"], 0f);
                shot.EndTime = ToFloat(cs["end_t"], 1f);
                shot.PosStart = ParseVec3(cs["pos_start"], new Vector3(0f, 5f, -14f));
                shot.PosEnd = ParseVec3(cs["pos_end"], shot.PosStart);
                shot.LookStart = ParseVec3(cs["look_start"], new Vector3(0f, 3.5f, 0f));
                shot.LookEnd = ParseVec3(cs["look_end"], shot.LookStart);
                shot.FovStart = ToFloat(cs["fov_start"], 42f);
                shot.FovEnd = ToFloat(cs["fov_end"], shot.FovStart);
                shot.RollStart = ToFloat(cs["roll_start"], 0f);
                shot.RollEnd = ToFloat(cs["roll_end"], shot.RollStart);
                plan.CameraShots.Add(shot);
            }
        }

        dir.Init(stage, plan);
        EB.Debug.Log("[TftfSp3] Initialized StitchedDirector segs=" + plan.AnimSegments.Count + " veh=" + plan.VehicleSegments.Count + " props=" + plan.PropSegments.Count + " camShots=" + plan.CameraShots.Count + " dur=" + plan.TotalDuration.ToString("F2") + "s");
    }

    private static void MountExtraFx(TFormMatineeStage stage, ArrayList extraFx, Dictionary<string, GameObject> donorPrefabs)
    {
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

            PlayerReferences refs = donorPrefab.GetComponent<PlayerReferences>();
            if (refs != null && refs.SpecialStagePrefab != null)
            {
                Transform found = FindChildRecursive(refs.SpecialStagePrefab.transform, fxName);
                if (found != null) return found.gameObject;
            }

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
/// Runtime Multi-Donor SP3 Stitched Director.
/// Drives Actor0 &amp; Actor1 via synchronized PlayableGraphs keyed to MatineeContainer.runningTime,
/// controls vehicle form grind pose, temporary reverse-grip weapon prop rotations, and multi-shot camera.
/// </summary>
public sealed class TftfSp3StitchedDirector : MonoBehaviour
{
    public sealed class AnimSegment
    {
        public float TimelineStart;
        public float TimelineEnd;
        public float ClipStart;
        public float Actor0ClipStart;
        public float Actor1ClipStart;
        public float Actor0Speed = 1f;
        public float Actor1Speed = 1f;
        public float ClipDuration;
        public AnimationClip Actor0Clip;
        public AnimationClip Actor1Clip;
        public bool GroundY;
        public bool RootMotion;
        public bool HideActor0Robot;
        public Vector3 Actor0Offset;
        public Vector3 Actor1Offset;
        public float Actor0Yaw;
        public float Actor1Yaw;
    }

    public sealed class VehicleSegment
    {
        public float StartTime;
        public float EndTime;
        public Vector3 BasePos;
        public Vector3 BaseEuler;
        public Vector3 Scale = Vector3.one;
        public Vector3 GrindAmpPos;
        public Vector3 GrindAmpRot;
        public float GrindFreq;
    }

    public sealed class PropSegment
    {
        public float StartTime;
        public float EndTime;
        public List<string> PropNames = new List<string>();
        public Vector3 RotOffset;
        public Vector3 PosOffset;
    }

    public sealed class CameraShot
    {
        public float StartTime;
        public float EndTime;
        public Vector3 PosStart;
        public Vector3 PosEnd;
        public Vector3 LookStart;
        public Vector3 LookEnd;
        public float FovStart;
        public float FovEnd;
        public float RollStart;
        public float RollEnd;
    }

    public sealed class DirectorPlan
    {
        public float BlendSec = 0.12f;
        public float TotalDuration;
        public List<AnimSegment> AnimSegments = new List<AnimSegment>();
        public List<VehicleSegment> VehicleSegments = new List<VehicleSegment>();
        public List<PropSegment> PropSegments = new List<PropSegment>();
        public List<CameraShot> CameraShots = new List<CameraShot>();
    }

    private sealed class SavedPropState
    {
        public GameObject Instance;
        public Renderer[] Renderers;
        public Vector3 OrigLocalPos;
        public Quaternion OrigLocalRot;
    }

    private TFormMatineeStage _stage;
    private DirectorPlan _plan;
    private bool _started;

    private GameObject _actor0;
    private GameObject _actor1;
    private Transform _actor0Locator;
    private Transform _actor1Locator;
    private Animator _anim0;
    private Animator _anim1;
    private bool _origRootMotion0;
    private bool _origRootMotion1;

    private PlayableGraph _graph0;
    private AnimationMixerPlayable _mixer0;
    private AnimationClipPlayable[] _clips0;
    private bool _graph0Valid;

    private PlayableGraph _graph1;
    private AnimationMixerPlayable _mixer1;
    private AnimationClipPlayable[] _clips1;
    private bool _graph1Valid;

    private Renderer _robotSmr;
    private Renderer _vehicleSmr;
    private Transform _vehicleRoot;
    private Transform _vehicleOrigParent;
    private Vector3 _vehicleOrigPos;
    private Quaternion _vehicleOrigRot;
    private Vector3 _vehicleOrigScale;
    private Vector3 _vehicleRefOffset;
    private bool _vehicleActive;

    private static readonly PropertyInfo _propCamPos = typeof(TFormMatineeStage).GetProperty("CameraPosition", BindingFlags.Instance | BindingFlags.Public);
    private static readonly PropertyInfo _propCamRot = typeof(TFormMatineeStage).GetProperty("CameraRotation", BindingFlags.Instance | BindingFlags.Public);

    private readonly Dictionary<string, SavedPropState> _propCache = new Dictionary<string, SavedPropState>(StringComparer.OrdinalIgnoreCase);

    public void Init(TFormMatineeStage stage, DirectorPlan plan)
    {
        Teardown();
        _stage = stage;
        _plan = plan;
        _started = false;
    }

    private void StartDirector()
    {
        if (_stage == null || _plan == null) return;
        _actor0 = _stage.actorInfoList.Count > 0 ? _stage.actorInfoList[0].actor : null;
        _actor1 = _stage.actorInfoList.Count > 1 ? _stage.actorInfoList[1].actor : null;
        if (_actor0 == null) return;
        _actor0Locator = _actor0.transform.parent;
        _actor1Locator = _actor1 != null ? _actor1.transform.parent : null;

        _anim0 = _actor0.GetComponent<Animator>();
        if (_anim0 == null) _anim0 = _actor0.GetComponentInChildren<Animator>(true);
        if (_anim0 != null) { _origRootMotion0 = _anim0.applyRootMotion; _anim0.applyRootMotion = false; }
        if (_actor1 != null)
        {
            _anim1 = _actor1.GetComponent<Animator>();
            if (_anim1 == null) _anim1 = _actor1.GetComponentInChildren<Animator>(true);
            if (_anim1 != null) { _origRootMotion1 = _anim1.applyRootMotion; _anim1.applyRootMotion = false; }
        }

        // Build Actor0 PlayableGraph
        if (_anim0 != null && _plan.AnimSegments.Count > 0)
        {
            BuildActorGraph("TftfSp3_A0", _anim0, true, out _graph0, out _mixer0, out _clips0, out _graph0Valid);
        }
        // Build Actor1 PlayableGraph
        if (_anim1 != null && _plan.AnimSegments.Count > 0)
        {
            BuildActorGraph("TftfSp3_A1", _anim1, false, out _graph1, out _mixer1, out _clips1, out _graph1Valid);
        }

        // Cache Actor0 robot & vehicle SMRs
        SkinnedMeshRenderer[] smrs = _actor0.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        for (int i = 0; i < smrs.Length; i++)
        {
            if (smrs[i] == null) continue;
            string n = smrs[i].name;
            if (n.EndsWith("_00", StringComparison.OrdinalIgnoreCase)) _robotSmr = smrs[i];
            else if (n.EndsWith("_01", StringComparison.OrdinalIgnoreCase)) _vehicleSmr = smrs[i];
        }
        Transform tfVeh = FindChildByName(_actor0.transform, "transformed");
        if (tfVeh != null)
        {
            _vehicleRoot = tfVeh;
            _vehicleOrigParent = tfVeh.parent;
            _vehicleOrigPos = tfVeh.localPosition;
            _vehicleOrigRot = tfVeh.localRotation;
            _vehicleOrigScale = tfVeh.localScale;
            Transform vehRef = tfVeh.Find("Reference");
            _vehicleRefOffset = vehRef != null ? vehRef.localPosition : Vector3.zero;
        }

        // Cache Actor0 PropsController weapon instances for prop_segments
        _propCache.Clear();
        PropsController pc = _actor0.GetComponent<PropsController>();
        if (pc == null) pc = _actor0.GetComponentInChildren<PropsController>(true);
        if (pc != null)
        {
            FieldInfo fProps = typeof(PropsController).GetField("_props", BindingFlags.Instance | BindingFlags.NonPublic);
            PropDict dict = fProps != null ? fProps.GetValue(pc) as PropDict : null;
            if (dict != null)
            {
                for (int i = 0; i < _plan.PropSegments.Count; i++)
                {
                    List<string> names = _plan.PropSegments[i].PropNames;
                    for (int j = 0; j < names.Count; j++)
                    {
                        string pn = names[j];
                        if (_propCache.ContainsKey(pn)) continue;
                        PropData pd;
                        if (dict.TryGetValue(pn, out pd) && pd != null && pd.Instance != null)
                        {
                            _propCache[pn] = new SavedPropState
                            {
                                Instance = pd.Instance,
                                Renderers = pd.Instance.GetComponentsInChildren<Renderer>(true),
                                OrigLocalPos = pd.Instance.transform.localPosition,
                                OrigLocalRot = pd.Instance.transform.localRotation
                            };
                        }
                    }
                }
            }
        }

        _started = true;
    }

    private void BuildActorGraph(
        string graphName,
        Animator anim,
        bool isActor0,
        out PlayableGraph graph,
        out AnimationMixerPlayable mixer,
        out AnimationClipPlayable[] clips,
        out bool valid)
    {
        int count = _plan.AnimSegments.Count;
        graph = PlayableGraph.Create(graphName);
        graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
        AnimationPlayableOutput output = AnimationPlayableOutput.Create(graph, "Anim", anim);
        mixer = AnimationMixerPlayable.Create(graph, count);
        output.SetSourcePlayable(mixer);
        clips = new AnimationClipPlayable[count];

        AnimationClip fallback = null;
        for (int i = 0; i < count; i++)
        {
            AnimationClip c = isActor0 ? _plan.AnimSegments[i].Actor0Clip : _plan.AnimSegments[i].Actor1Clip;
            if (c != null) { fallback = c; break; }
        }
        if (fallback == null)
        {
            graph.Destroy();
            valid = false;
            return;
        }

        for (int i = 0; i < count; i++)
        {
            AnimationClip c = (isActor0 ? _plan.AnimSegments[i].Actor0Clip : _plan.AnimSegments[i].Actor1Clip) ?? fallback;
            AnimationClipPlayable cp = AnimationClipPlayable.Create(graph, c);
            cp.SetApplyFootIK(true);
            cp.SetApplyPlayableIK(false);
            cp.SetTime(_plan.AnimSegments[i].ClipStart);
            graph.Connect(cp, 0, mixer, i);
            clips[i] = cp;
            mixer.SetInputWeight(i, i == 0 ? 1f : 0f);
        }
        graph.Evaluate(0f);
        valid = true;
    }

    private void LateUpdate()
    {
        if (_stage == null || _plan == null) return;
        if (!_stage.IsPlaying || _stage.MatineeContainer == null)
        {
            if (_started) Teardown();
            return;
        }
        if (!_started)
        {
            StartDirector();
            if (!_started) return;
        }

        float t = _stage.MatineeContainer.runningTime;

        // 1. Evaluate Actor0 & Actor1 PlayableGraphs at exact Matinee time t
        AnimSegment activeSeg = EvaluateGraphs(t);

        // 2. Drive Actor0_locator & Actor1_locator directly in stage space (overrides host stage's 53m offset!)
        if (activeSeg != null)
        {
            if (_anim0 != null) _anim0.applyRootMotion = activeSeg.RootMotion;
            if (_anim1 != null) _anim1.applyRootMotion = activeSeg.RootMotion;
            if (_actor0Locator != null)
            {
                Vector3 p0 = activeSeg.Actor0Offset;
                if (activeSeg.GroundY) p0.y = 0f;
                _actor0Locator.localPosition = p0;
                _actor0Locator.localRotation = Quaternion.Euler(0f, 90f + activeSeg.Actor0Yaw, 0f);
            }
            if (_actor0 != null && !activeSeg.RootMotion)
            {
                _actor0.transform.localPosition = Vector3.zero;
                _actor0.transform.localRotation = Quaternion.identity;
            }
            if (_actor1Locator != null)
            {
                Vector3 p1 = activeSeg.Actor1Offset;
                if (activeSeg.GroundY) p1.y = 0f;
                _actor1Locator.localPosition = p1;
                _actor1Locator.localRotation = Quaternion.Euler(0f, 90f + activeSeg.Actor1Yaw, 0f);
            }
            if (_actor1 != null && !activeSeg.RootMotion)
            {
                _actor1.transform.localPosition = Vector3.zero;
                _actor1.transform.localRotation = Quaternion.identity;
            }
        }

        // 3. Vehicle / Robot visibility & procedural car grind pose
        UpdateVehicle(t, activeSeg);

        // 4. Weapon props visibility & temporary reverse-grip rotation
        UpdateProps(t);

        // 5. Cinematic multi-shot camera override
        UpdateCamera(t);
    }

    private AnimSegment EvaluateGraphs(float t)
    {
        int n = _plan.AnimSegments.Count;
        if (n == 0) return null;

        int activeIdx = n - 1;
        for (int i = 0; i < n; i++)
        {
            if (t < _plan.AnimSegments[i].TimelineEnd || i == n - 1)
            {
                activeIdx = i;
                break;
            }
        }

        float[] weights = new float[n];
        float blend = Mathf.Max(0.001f, _plan.BlendSec);
        AnimSegment cur = _plan.AnimSegments[activeIdx];
        if (activeIdx > 0 && (t - cur.TimelineStart) < blend)
        {
            float u = Mathf.Clamp01((t - cur.TimelineStart) / blend);
            u = u * u * (3f - 2f * u);
            weights[activeIdx - 1] = 1f - u;
            weights[activeIdx] = u;
        }
        else
        {
            weights[activeIdx] = 1f;
        }

        if (_graph0Valid && _graph0.IsValid())
        {
            for (int i = 0; i < n; i++)
            {
                AnimSegment s = _plan.AnimSegments[i];
                float localT = Mathf.Clamp(t - s.TimelineStart, 0f, s.ClipDuration) * s.Actor0Speed;
                _clips0[i].SetTime(s.Actor0ClipStart + localT);
                _mixer0.SetInputWeight(i, weights[i]);
            }
            _graph0.Evaluate(0f);
        }

        if (_graph1Valid && _graph1.IsValid())
        {
            for (int i = 0; i < n; i++)
            {
                AnimSegment s = _plan.AnimSegments[i];
                float localT = Mathf.Clamp(t - s.TimelineStart, 0f, s.ClipDuration) * s.Actor1Speed;
                _clips1[i].SetTime(s.Actor1ClipStart + localT);
                _mixer1.SetInputWeight(i, weights[i]);
            }
            _graph1.Evaluate(0f);
        }

        return cur;
    }

    private void UpdateVehicle(float t, AnimSegment activeSeg)
    {
        VehicleSegment activeVeh = null;
        for (int i = 0; i < _plan.VehicleSegments.Count; i++)
        {
            VehicleSegment vs = _plan.VehicleSegments[i];
            if (t >= vs.StartTime && t < vs.EndTime)
            {
                activeVeh = vs;
                break;
            }
        }

        bool wantVeh = activeVeh != null;
        bool hideRobot = wantVeh || (activeSeg != null && activeSeg.HideActor0Robot);
        if (_robotSmr != null) _robotSmr.enabled = !hideRobot;
        if (_vehicleSmr != null) _vehicleSmr.enabled = wantVeh;

        if (wantVeh && _vehicleRoot != null)
        {
            if (!_vehicleActive)
            {
                _vehicleRoot.SetParent(_stage.transform, false);
                _vehicleActive = true;
            }
            float dt = t - activeVeh.StartTime;
            float s1 = Mathf.Sin(dt * activeVeh.GrindFreq);
            float c1 = Mathf.Cos(dt * activeVeh.GrindFreq * 0.7f);
            Vector3 pos = activeVeh.BasePos + new Vector3(
                activeVeh.GrindAmpPos.x * c1,
                activeVeh.GrindAmpPos.y * Mathf.Abs(s1),
                activeVeh.GrindAmpPos.z * s1);
            Vector3 rot = activeVeh.BaseEuler + new Vector3(
                activeVeh.GrindAmpRot.x * s1,
                activeVeh.GrindAmpRot.y * c1,
                activeVeh.GrindAmpRot.z * s1);
            Quaternion qRot = Quaternion.Euler(rot);
            // Auto-compensate transformed/Reference internal offset so BasePos is exact wheel-ground position in stage space
            Vector3 scaledRef = Vector3.Scale(_vehicleRefOffset, activeVeh.Scale);
            _vehicleRoot.localPosition = pos - (qRot * scaledRef);
            _vehicleRoot.localRotation = qRot;
            _vehicleRoot.localScale = activeVeh.Scale;
        }
        else if (!wantVeh && _vehicleActive)
        {
            RestoreVehicle();
        }
    }

    private void RestoreVehicle()
    {
        if (_vehicleRoot != null && _vehicleOrigParent != null)
        {
            _vehicleRoot.SetParent(_vehicleOrigParent, false);
            _vehicleRoot.localPosition = _vehicleOrigPos;
            _vehicleRoot.localRotation = _vehicleOrigRot;
            _vehicleRoot.localScale = _vehicleOrigScale;
        }
        if (_vehicleSmr != null) _vehicleSmr.enabled = false;
        if (_robotSmr != null) _robotSmr.enabled = true;
        _vehicleActive = false;
    }

    private void UpdateProps(float t)
    {
        if (_propCache.Count == 0) return;

        // First mark all tracked props disabled unless an active PropSegment enables them
        HashSet<string> activeNow = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < _plan.PropSegments.Count; i++)
        {
            PropSegment ps = _plan.PropSegments[i];
            if (t < ps.StartTime || t >= ps.EndTime) continue;
            for (int j = 0; j < ps.PropNames.Count; j++)
            {
                string pn = ps.PropNames[j];
                SavedPropState st;
                if (!_propCache.TryGetValue(pn, out st) || st.Instance == null) continue;
                activeNow.Add(pn);
                st.Instance.transform.localPosition = st.OrigLocalPos + ps.PosOffset;
                st.Instance.transform.localRotation = st.OrigLocalRot * Quaternion.Euler(ps.RotOffset);
                if (st.Renderers != null)
                {
                    for (int r = 0; r < st.Renderers.Length; r++)
                    {
                        if (st.Renderers[r] != null) st.Renderers[r].enabled = true;
                    }
                }
            }
        }

        foreach (KeyValuePair<string, SavedPropState> kv in _propCache)
        {
            if (activeNow.Contains(kv.Key)) continue;
            SavedPropState st = kv.Value;
            if (st.Instance != null)
            {
                st.Instance.transform.localPosition = st.OrigLocalPos;
                st.Instance.transform.localRotation = st.OrigLocalRot;
            }
            if (st.Renderers != null)
            {
                for (int r = 0; r < st.Renderers.Length; r++)
                {
                    if (st.Renderers[r] != null) st.Renderers[r].enabled = false;
                }
            }
        }
    }

    private void UpdateCamera(float t)
    {
        if (_plan.CameraShots.Count == 0 || _stage == null || _stage.StageCamera == null) return;

        CameraShot active = null;
        for (int i = 0; i < _plan.CameraShots.Count; i++)
        {
            CameraShot s = _plan.CameraShots[i];
            if (t >= s.StartTime && t < s.EndTime)
            {
                active = s;
                break;
            }
        }
        if (active == null) active = _plan.CameraShots[_plan.CameraShots.Count - 1];

        float dur = Mathf.Max(0.001f, active.EndTime - active.StartTime);
        float u = Mathf.Clamp01((t - active.StartTime) / dur);
        u = u * u * (3f - 2f * u);

        Vector3 localPos = Vector3.Lerp(active.PosStart, active.PosEnd, u);
        Vector3 localLook = Vector3.Lerp(active.LookStart, active.LookEnd, u);
        float fov = Mathf.Lerp(active.FovStart, active.FovEnd, u);
        float roll = Mathf.Lerp(active.RollStart, active.RollEnd, u);

        Transform camTf = _stage.StageCamera.transform;
        camTf.position = _stage.transform.TransformPoint(localPos);
        Vector3 worldLook = _stage.transform.TransformPoint(localLook);
        Vector3 fwd = worldLook - camTf.position;
        if (fwd.sqrMagnitude > 0.0001f)
        {
            Quaternion lookRot = Quaternion.LookRotation(fwd.normalized, Vector3.up);
            if (Mathf.Abs(roll) > 0.01f)
            {
                lookRot = lookRot * Quaternion.Euler(0f, 0f, roll);
            }
            camTf.rotation = lookRot;
        }

        Camera cam = _stage.StageCamera.GetComponent<Camera>();
        if (cam != null) cam.fieldOfView = fov;

        // Sync TFormMatineeStage.CameraPosition / CameraRotation so live combat CameraController uses the exact same shot!
        if (_propCamPos != null) _propCamPos.SetValue(_stage, camTf.position, null);
        if (_propCamRot != null) _propCamRot.SetValue(_stage, camTf.rotation, null);
    }

    private void Teardown()
    {
        if (_graph0Valid)
        {
            if (_graph0.IsValid()) _graph0.Destroy();
            _graph0Valid = false;
        }
        if (_graph1Valid)
        {
            if (_graph1.IsValid()) _graph1.Destroy();
            _graph1Valid = false;
        }
        if (_anim0 != null) _anim0.applyRootMotion = _origRootMotion0;
        if (_anim1 != null) _anim1.applyRootMotion = _origRootMotion1;
        RestoreVehicle();
        foreach (KeyValuePair<string, SavedPropState> kv in _propCache)
        {
            SavedPropState st = kv.Value;
            if (st.Instance != null)
            {
                st.Instance.transform.localPosition = st.OrigLocalPos;
                st.Instance.transform.localRotation = st.OrigLocalRot;
            }
            if (st.Renderers != null)
            {
                for (int r = 0; r < st.Renderers.Length; r++)
                {
                    if (st.Renderers[r] != null) st.Renderers[r].enabled = false;
                }
            }
        }
        _propCache.Clear();
        _started = false;
    }

    private void OnDisable()
    {
        Teardown();
    }

    private void OnDestroy()
    {
        Teardown();
    }

    private static Transform FindChildByName(Transform root, string exactName)
    {
        if (root == null) return null;
        if (string.Equals(root.name, exactName, StringComparison.OrdinalIgnoreCase)) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            Transform r = FindChildByName(root.GetChild(i), exactName);
            if (r != null) return r;
        }
        return null;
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

/// <summary>
/// Option 1 Native Donor Stage Relay.
/// Plays sequential slices of authentic donor SpecialStagePrefabs with 100% official RootMotion,
/// two-actor grab/hit contact alignment, official StageCamera &amp; FX, while optionally swapping
/// Actor0 into its own vehicle form (e.g. Shadowstriker car on G1 Megatron tank grind) or
/// enabling reverse-grip weapon props (e.g. Shadowstriker downward dual red blades on Primal slam).
/// </summary>
public sealed class TftfSp3StageRelay : MonoBehaviour
{
    public sealed class RelayStep
    {
        public string DonorId;
        public GameObject DonorStagePrefab;
        public AnimationClip Actor0Clip;
        public AnimationClip Actor1Clip;
        public float StartTime;
        public float EndTime;
        public int Repeat = 1;
        public bool ShowVehicle;
        public float VehicleStartTime;
        public float VehicleEndTime;
        public string VehicleMode = "car";
        public GameObject DonorVehiclePrefab;
        public AnimationClip DonorVehicleClip;
        public Vector3 VehiclePosOffset;
        public Vector3 VehicleEulerOffset;
        public List<string> Props = new List<string>();
        public float PropStartTime;
        public float PropEndTime;
        public Vector3 PropPosOffset;
        public Vector3 PropRotOffset;
    }

    private sealed class SavedProp
    {
        public GameObject Instance;
        public Renderer[] Renderers;
        public Vector3 OrigPos;
        public Quaternion OrigRot;
    }

    private static readonly FieldInfo _fMirrored = typeof(MatineeStage).GetField("_mirrored", BindingFlags.Instance | BindingFlags.NonPublic);
    private static readonly PropertyInfo _propCamPos = typeof(TFormMatineeStage).GetProperty("CameraPosition", BindingFlags.Instance | BindingFlags.Public);
    private static readonly PropertyInfo _propCamRot = typeof(TFormMatineeStage).GetProperty("CameraRotation", BindingFlags.Instance | BindingFlags.Public);

    private TFormMatineeStage _hostStage;
    private List<RelayStep> _steps;
    private bool _running;
    private bool _finished;
    private bool _mirrored;
    private Vector3 _stageOrigin;
    private Quaternion _stageRot;

    private GameObject _actor0;
    private GameObject _actor1;
    private Transform _actor0OrigParent;
    private Transform _actor1OrigParent;
    private Vector3 _actor0OrigPos;
    private Quaternion _actor0OrigRot;
    private Vector3 _actor1OrigPos;
    private Quaternion _actor1OrigRot;
    private RuntimeAnimatorController _origCtrl0;
    private RuntimeAnimatorController _origCtrl1;

    private Renderer _robotSmr;
    private Renderer _vehicleSmr;
    private Transform _actor0Hips;
    private Transform _vehicleRoot;
    private Transform _vehicleOrigParent;
    private Animator _vehicleAnim;
    private bool _vehicleAnimOrigEnabled;
    private Vector3 _vehicleOrigPos;
    private Quaternion _vehicleOrigRot;
    private Vector3 _vehicleOrigScale;
    private Vector3 _vehicleRefOffset;
    private bool _vehicleDetached;

    private GameObject _donorVehGhost;
    private Transform _donorVehCog;
    private PlayableGraph _donorVehGraph;
    private AnimationClipPlayable _donorVehPlayable;
    private bool _donorVehGraphValid;

    private readonly Dictionary<string, SavedProp> _propCache = new Dictionary<string, SavedProp>(StringComparer.OrdinalIgnoreCase);

    private int _stepIndex = -1;
    private int _repeatLeft = 0;
    private TFormMatineeStage _activeDonorStage;
    private bool _donorReady;
    private float _donorWaitSec;
    private Camera _hostCam;

    public void Init(TFormMatineeStage hostStage, List<RelayStep> steps)
    {
        _hostStage = hostStage;
        _steps = steps;
        _running = false;
        _finished = false;
    }

    private void LateUpdate()
    {
        if (_hostStage == null || _steps == null || _steps.Count == 0 || _finished) return;

        if (!_running)
        {
            if (!_hostStage.IsPlaying || _hostStage.MatineeContainer == null) return;
            BeginRelay();
            return;
        }

        if (_activeDonorStage == null)
        {
            AdvanceStep();
            return;
        }

        RelayStep cur = _steps[_stepIndex];

        // Keep host stage alive by holding its runningTime near 0.1s while relay plays
        if (_hostStage.MatineeContainer != null && _hostStage.IsPlaying)
        {
            _hostStage.MatineeContainer.runningTime = 0.1f;
        }

        // Wait until MatineeStage.PlayStageCoroutine finishes async init (takes ~2 frames)
        if (!_donorReady)
        {
            if (_activeDonorStage.MatineeContainer == null || !_activeDonorStage.IsPlaying)
            {
                _donorWaitSec += UnityEngine.Time.unscaledDeltaTime;
                if (_donorWaitSec > 3.0f)
                {
                    EB.Debug.LogWarning("[TftfSp3Relay] Timed out waiting for donor stage: " + cur.DonorId);
                    AdvanceStep();
                }
                return;
            }
            _donorReady = true;
            OnDonorStageReady(cur);
        }

        float t = _activeDonorStage.MatineeContainer.runningTime;

        // Sync donor stage camera -> host stage CameraPosition/CameraRotation (and Showcase camera)
        SyncCameraFromDonor();

        // Apply optional vehicle swap (e.g. Shadowstriker car on G1 Megatron tank grind)
        ApplyVehicleOverlay(cur, t);

        // Apply optional reverse-grip weapon props (e.g. dual downward red blades on Primal slam)
        ApplyPropOverlay(cur, t);

        if (!_activeDonorStage.IsPlaying || t >= cur.EndTime)
        {
            if (_repeatLeft > 1)
            {
                _repeatLeft--;
                LaunchDonorStage(cur);
            }
            else
            {
                AdvanceStep();
            }
        }
    }

    private void BeginRelay()
    {
        _actor0 = _hostStage.actorInfoList.Count > 0 ? _hostStage.actorInfoList[0].actor : null;
        _actor1 = _hostStage.actorInfoList.Count > 1 ? _hostStage.actorInfoList[1].actor : null;
        if (_actor0 == null) { FinishRelay(); return; }

        _mirrored = _fMirrored != null && Convert.ToBoolean(_fMirrored.GetValue(_hostStage));
        _stageOrigin = _hostStage.transform.position;
        _stageRot = _hostStage.transform.rotation;
        _hostCam = _hostStage.StageCamera != null ? _hostStage.StageCamera.GetComponent<Camera>() : null;

        _actor0OrigParent = _hostStage.actorInfoList[0].originalParent;
        _actor0OrigPos = _hostStage.actorInfoList[0].origLocalPosition;
        _actor0OrigRot = _hostStage.actorInfoList[0].origLocalRotation;
        if (_actor1 != null && _hostStage.actorInfoList.Count > 1)
        {
            _actor1OrigParent = _hostStage.actorInfoList[1].originalParent;
            _actor1OrigPos = _hostStage.actorInfoList[1].origLocalPosition;
            _actor1OrigRot = _hostStage.actorInfoList[1].origLocalRotation;
        }

        Animator a0 = _actor0.GetComponent<Animator>() ?? _actor0.GetComponentInChildren<Animator>(true);
        Animator a1 = _actor1 != null ? (_actor1.GetComponent<Animator>() ?? _actor1.GetComponentInChildren<Animator>(true)) : null;
        if (a0 != null) _origCtrl0 = a0.runtimeAnimatorController;
        if (a1 != null) _origCtrl1 = a1.runtimeAnimatorController;

        // Cache Actor0 robot/vehicle SMRs & weapon props
        SkinnedMeshRenderer[] smrs = _actor0.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        for (int i = 0; i < smrs.Length; i++)
        {
            if (smrs[i] == null) continue;
            if (smrs[i].name.EndsWith("_00", StringComparison.OrdinalIgnoreCase)) _robotSmr = smrs[i];
            else if (smrs[i].name.EndsWith("_01", StringComparison.OrdinalIgnoreCase)) _vehicleSmr = smrs[i];
        }
        _actor0Hips = FindChild(_actor0.transform, "Hips");
        _vehicleRoot = FindChild(_actor0.transform, "transformed");
        if (_vehicleRoot != null)
        {
            _vehicleOrigParent = _vehicleRoot.parent;
            _vehicleOrigPos = _vehicleRoot.localPosition;
            _vehicleOrigRot = _vehicleRoot.localRotation;
            _vehicleOrigScale = _vehicleRoot.localScale;
            _vehicleAnim = _vehicleRoot.GetComponent<Animator>();
            if (_vehicleAnim != null) _vehicleAnimOrigEnabled = _vehicleAnim.enabled;
            Transform vRef = _vehicleRoot.Find("Reference");
            _vehicleRefOffset = vRef != null ? vRef.localPosition : Vector3.zero;
        }
        EB.Debug.Log("[TftfSp3Relay] Cached SMRs robot=" + (_robotSmr != null ? _robotSmr.name : "null") + " vehicle=" + (_vehicleSmr != null ? _vehicleSmr.name : "null") + " refOff=" + _vehicleRefOffset);

        _propCache.Clear();
        PropsController pc = _actor0.GetComponent<PropsController>() ?? _actor0.GetComponentInChildren<PropsController>(true);
        if (pc != null)
        {
            FieldInfo fp = typeof(PropsController).GetField("_props", BindingFlags.Instance | BindingFlags.NonPublic);
            PropDict dict = fp != null ? fp.GetValue(pc) as PropDict : null;
            if (dict != null)
            {
                for (int i = 0; i < _steps.Count; i++)
                {
                    for (int j = 0; j < _steps[i].Props.Count; j++)
                    {
                        string pn = _steps[i].Props[j];
                        if (_propCache.ContainsKey(pn)) continue;
                        PropData pd;
                        if (dict.TryGetValue(pn, out pd) && pd != null && pd.Instance != null)
                        {
                            _propCache[pn] = new SavedProp
                            {
                                Instance = pd.Instance,
                                Renderers = pd.Instance.GetComponentsInChildren<Renderer>(true),
                                OrigPos = pd.Instance.transform.localPosition,
                                OrigRot = pd.Instance.transform.localRotation
                            };
                        }
                    }
                }
            }
        }

        // Disable host stage camera & renderers so donor stage takes over cleanly
        if (_hostCam != null) _hostCam.enabled = false;
        _running = true;
        _stepIndex = -1;
        AdvanceStep();
    }

    private void AdvanceStep()
    {
        CleanupActiveDonorStage();
        RestoreOverlays();

        _stepIndex++;
        if (_stepIndex >= _steps.Count)
        {
            FinishRelay();
            return;
        }

        RelayStep step = _steps[_stepIndex];
        _repeatLeft = step.Repeat;
        LaunchDonorStage(step);
    }

    private void LaunchDonorStage(RelayStep step)
    {
        CleanupActiveDonorStage();
        RestoreOverlays();

        // Swap Actor0 & Actor1 Special_03 clips to this donor's official clips
        SwapSp3Clip(_actor0, _origCtrl0, step.Actor0Clip, false);
        SwapSp3Clip(_actor1, _origCtrl1, step.Actor1Clip, true);

        GameObject go = Instantiate(step.DonorStagePrefab);
        go.transform.position = _stageOrigin;
        go.transform.rotation = _stageRot;
        go.SetActive(true);
        TFormMatineeStage st = go.GetComponent<TFormMatineeStage>();
        if (st == null)
        {
            Destroy(go);
            AdvanceStep();
            return;
        }
        st.position = _stageOrigin;
        st.rotation = _stageRot;
        st.AssignActor(0, _actor0);
        if (_actor1 != null) st.AssignActor(1, _actor1);
        st._resetActorsOnStop = false;
        st._resetCurvesOnStop = false;

        // Copy Showcase camera rendering flags (depth/clearFlags/backgroundColor) onto donor StageCamera
        Camera dCam = st.StageCamera != null ? st.StageCamera.GetComponent<Camera>() : null;
        if (dCam != null && _hostCam != null)
        {
            dCam.depth = _hostCam.depth;
            dCam.clearFlags = _hostCam.clearFlags;
            dCam.backgroundColor = _hostCam.backgroundColor;
            dCam.enabled = true;
        }

        st.Play(_mirrored, destroyStageOnCompletion: false);
        _activeDonorStage = st;
        _donorReady = false;
        _donorWaitSec = 0f;
    }

    private void OnDonorStageReady(RelayStep step)
    {
        if (_activeDonorStage == null || _activeDonorStage.MatineeContainer == null) return;

        // Re-apply Showcase camera rendering flags onto donor StageCamera after PlayStageCoroutine finishes setup
        Camera dCam = _activeDonorStage.StageCamera != null ? _activeDonorStage.StageCamera.GetComponent<Camera>() : null;
        if (dCam != null && _hostCam != null)
        {
            dCam.depth = _hostCam.depth;
            dCam.clearFlags = _hostCam.clearFlags;
            dCam.backgroundColor = _hostCam.backgroundColor;
            dCam.enabled = true;
            _hostCam.enabled = false;
        }

        // Fast-forward from 0 to step.StartTime in 1/30s ticks so MatineeAnimatorTransformMove accumulates
        // 100% authentic RootMotion & official Actor0/Actor1 contact position!
        if (step.StartTime > 0.01f)
        {
            Animator a0 = _actor0.GetComponent<Animator>() ?? _actor0.GetComponentInChildren<Animator>(true);
            Animator a1 = _actor1 != null ? (_actor1.GetComponent<Animator>() ?? _actor1.GetComponentInChildren<Animator>(true)) : null;
            float dt = 1f / 30f;
            int ticks = Mathf.RoundToInt(step.StartTime / dt);
            for (int k = 0; k < ticks; k++)
            {
                _activeDonorStage.MatineeContainer.runningTime = k * dt;
                _activeDonorStage.MatineeContainer.UpdatePlay(dt);
                if (a0 != null) a0.Update(dt);
                if (a1 != null) a1.Update(dt);
                _activeDonorStage.MatineeContainer.LateUpdate();
            }
            _activeDonorStage.MatineeContainer.runningTime = step.StartTime;
        }
        SyncCameraFromDonor();
        // Spawn hidden donor vehicle ghost (drives authentic car/tank COG pose via PlayableGraph)
        SetupDonorVehicleGhost(step);
        // Apply overlays immediately on frame 0 so there is zero 1-frame T-pose flash!
        ApplyVehicleOverlay(step, step.StartTime);
        ApplyPropOverlay(step, step.StartTime);
        EB.Debug.Log("[TftfSp3Relay] Donor stage ready & seeked: " + step.DonorId + " t=" + step.StartTime.ToString("F2") + ".." + step.EndTime.ToString("F2") + " vehGhost=" + (_donorVehCog != null ? _donorVehCog.name : "none"));
    }

    private void SetupDonorVehicleGhost(RelayStep step)
    {
        CleanupDonorVehicleGhost();
        if (!step.ShowVehicle || step.DonorVehiclePrefab == null || _actor0Hips == null) return;

        GameObject ghost = Instantiate(step.DonorVehiclePrefab, _actor0Hips, false);
        ghost.name = "sp3_donor_veh_ghost";
        ghost.transform.localPosition = step.DonorVehiclePrefab.transform.localPosition;
        ghost.transform.localRotation = step.DonorVehiclePrefab.transform.localRotation;
        ghost.transform.localScale = step.DonorVehiclePrefab.transform.localScale;
        ghost.SetActive(true);

        Renderer[] rs = ghost.GetComponentsInChildren<Renderer>(true);
        for (int i = 0; i < rs.Length; i++)
        {
            if (rs[i] != null) rs[i].enabled = false;
        }

        _donorVehGhost = ghost;
        _donorVehCog = FindChild(ghost.transform, "COG");
        if (_donorVehCog == null) _donorVehCog = ghost.transform;

        Animator gAnim = ghost.GetComponent<Animator>();
        if (gAnim != null && step.DonorVehicleClip != null)
        {
            _donorVehGraph = PlayableGraph.Create("TftfSp3VehGhost_" + step.DonorId);
            _donorVehGraph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            AnimationPlayableOutput output = AnimationPlayableOutput.Create(_donorVehGraph, "Anim", gAnim);
            _donorVehPlayable = AnimationClipPlayable.Create(_donorVehGraph, step.DonorVehicleClip);
            _donorVehPlayable.SetApplyFootIK(false);
            _donorVehPlayable.SetApplyPlayableIK(false);
            _donorVehPlayable.SetTime(step.StartTime);
            output.SetSourcePlayable(_donorVehPlayable);
            _donorVehGraph.Evaluate(0f);
            _donorVehGraphValid = true;
        }
    }

    private void CleanupDonorVehicleGhost()
    {
        if (_donorVehGraphValid)
        {
            if (_donorVehGraph.IsValid()) _donorVehGraph.Destroy();
            _donorVehGraphValid = false;
        }
        if (_donorVehGhost != null)
        {
            Destroy(_donorVehGhost);
            _donorVehGhost = null;
        }
        _donorVehCog = null;
    }

    private void SyncCameraFromDonor()
    {
        if (_activeDonorStage == null || _activeDonorStage.StageCamera == null || _hostStage == null) return;
        Transform dTf = _activeDonorStage.StageCamera.transform;
        if (_hostStage.StageCamera != null)
        {
            _hostStage.StageCamera.transform.position = dTf.position;
            _hostStage.StageCamera.transform.rotation = dTf.rotation;
            Camera dCam = _activeDonorStage.StageCamera.GetComponent<Camera>();
            if (dCam != null && _hostCam != null) _hostCam.fieldOfView = dCam.fieldOfView;
        }
        if (_propCamPos != null) _propCamPos.SetValue(_hostStage, dTf.position, null);
        if (_propCamRot != null) _propCamRot.SetValue(_hostStage, dTf.rotation, null);
    }

    private void ApplyVehicleOverlay(RelayStep step, float t)
    {
        if (!step.ShowVehicle) return;
        bool want = t >= step.VehicleStartTime && t < step.VehicleEndTime;

        // Always update donor vehicle ghost animation at exact donor time t
        if (want && _donorVehGraphValid && _donorVehGraph.IsValid())
        {
            _donorVehPlayable.SetTime(t);
            _donorVehGraph.Evaluate(0f);
        }

        if (_robotSmr != null)
        {
            if (_robotSmr.enabled == want) _robotSmr.enabled = !want;
        }
        if (_vehicleRoot != null)
        {
            // PropsController.Reset(Gameplay) disables transformed (InitFlags=8)! Force-enable it while vehicle mode is active.
            if (want && !_vehicleRoot.gameObject.activeSelf) _vehicleRoot.gameObject.SetActive(true);
            if (_vehicleAnim != null) _vehicleAnim.enabled = want ? false : _vehicleAnimOrigEnabled;
        }
        if (_vehicleSmr != null)
        {
            if (want && !_vehicleSmr.gameObject.activeSelf) _vehicleSmr.gameObject.SetActive(true);
            if (_vehicleSmr.enabled != want) _vehicleSmr.enabled = want;
        }

        if (want && _vehicleRoot != null)
        {
            // Detach to donor stage root during vehicle display to avoid Hips mirroring negative scale / backface culling
            if (!_vehicleDetached && _activeDonorStage != null)
            {
                _vehicleRoot.SetParent(_activeDonorStage.transform, true);
                _vehicleRoot.localScale = Vector3.one;
                _vehicleDetached = true;
            }

            if (_donorVehCog != null)
            {
                Quaternion targetRot;
                if (string.Equals(step.VehicleMode, "tank", StringComparison.OrdinalIgnoreCase))
                {
                    // G1 Megatron tank COG basis: local +X = Up, local +Y = Forward, local +Z = Right
                    Vector3 up = _donorVehCog.TransformDirection(Vector3.right);
                    Vector3 fwd = _donorVehCog.TransformDirection(Vector3.up);
                    targetRot = (fwd.sqrMagnitude > 0.0001f && up.sqrMagnitude > 0.0001f)
                        ? Quaternion.LookRotation(fwd.normalized, up.normalized)
                        : _donorVehCog.rotation;
                }
                else
                {
                    // Motormaster / standard car COG basis: local +Y = Up, local +Z = Forward, local +X = Right
                    targetRot = _donorVehCog.rotation;
                }
                Quaternion finalRot = targetRot * Quaternion.Euler(step.VehicleEulerOffset);
                Vector3 scaledRef = Vector3.Scale(_vehicleRefOffset, _vehicleRoot.lossyScale);
                _vehicleRoot.rotation = finalRot;
                _vehicleRoot.position = _donorVehCog.position + (finalRot * step.VehiclePosOffset) - (finalRot * scaledRef);
            }
            else if (_actor0Hips != null)
            {
                Quaternion finalRot = _actor0Hips.rotation * Quaternion.Euler(step.VehicleEulerOffset);
                Vector3 scaledRef = Vector3.Scale(_vehicleRefOffset, _vehicleRoot.lossyScale);
                _vehicleRoot.rotation = finalRot;
                _vehicleRoot.position = _actor0Hips.position + (finalRot * step.VehiclePosOffset) - (finalRot * scaledRef);
            }
        }
        else if (!want && _vehicleDetached)
        {
            RestoreVehicleTransform();
        }
    }

    private void RestoreVehicleTransform()
    {
        if (_vehicleRoot != null && _vehicleOrigParent != null)
        {
            _vehicleRoot.SetParent(_vehicleOrigParent, false);
            _vehicleRoot.localPosition = _vehicleOrigPos;
            _vehicleRoot.localRotation = _vehicleOrigRot;
            _vehicleRoot.localScale = _vehicleOrigScale;
        }
        if (_vehicleAnim != null) _vehicleAnim.enabled = _vehicleAnimOrigEnabled;
        _vehicleDetached = false;
    }

    private void ApplyPropOverlay(RelayStep step, float t)
    {
        if (step.Props.Count == 0) return;
        bool want = t >= step.PropStartTime && t < step.PropEndTime;
        for (int i = 0; i < step.Props.Count; i++)
        {
            SavedProp sp;
            if (!_propCache.TryGetValue(step.Props[i], out sp) || sp.Instance == null) continue;
            if (want)
            {
                sp.Instance.transform.localPosition = sp.OrigPos + step.PropPosOffset;
                sp.Instance.transform.localRotation = sp.OrigRot * Quaternion.Euler(step.PropRotOffset);
            }
            else
            {
                sp.Instance.transform.localPosition = sp.OrigPos;
                sp.Instance.transform.localRotation = sp.OrigRot;
            }
            if (sp.Renderers != null)
            {
                for (int r = 0; r < sp.Renderers.Length; r++)
                {
                    if (sp.Renderers[r] != null) sp.Renderers[r].enabled = want;
                }
            }
        }
    }

    private void RestoreOverlays()
    {
        CleanupDonorVehicleGhost();
        RestoreVehicleTransform();
        if (_robotSmr != null) _robotSmr.enabled = true;
        if (_vehicleSmr != null) _vehicleSmr.enabled = false;
        foreach (KeyValuePair<string, SavedProp> kv in _propCache)
        {
            SavedProp sp = kv.Value;
            if (sp.Instance != null)
            {
                sp.Instance.transform.localPosition = sp.OrigPos;
                sp.Instance.transform.localRotation = sp.OrigRot;
            }
            if (sp.Renderers != null)
            {
                for (int r = 0; r < sp.Renderers.Length; r++)
                {
                    if (sp.Renderers[r] != null) sp.Renderers[r].enabled = false;
                }
            }
        }
    }

    private void CleanupActiveDonorStage()
    {
        if (_activeDonorStage != null)
        {
            try
            {
                if (_activeDonorStage.IsPlaying) _activeDonorStage.Stop();
            }
            catch { }
            Destroy(_activeDonorStage.gameObject);
            _activeDonorStage = null;
        }
    }

    private void FinishRelay()
    {
        _finished = true;
        _running = false;
        CleanupActiveDonorStage();
        RestoreOverlays();

        // Restore original AnimatorControllers & actor parents
        if (_actor0 != null)
        {
            Animator a0 = _actor0.GetComponent<Animator>() ?? _actor0.GetComponentInChildren<Animator>(true);
            if (a0 != null && _origCtrl0 != null) a0.runtimeAnimatorController = _origCtrl0;
            _actor0.transform.SetParent(_actor0OrigParent, false);
            _actor0.transform.localPosition = _actor0OrigPos;
            _actor0.transform.localRotation = _actor0OrigRot;
        }
        if (_actor1 != null)
        {
            Animator a1 = _actor1.GetComponent<Animator>() ?? _actor1.GetComponentInChildren<Animator>(true);
            if (a1 != null && _origCtrl1 != null) a1.runtimeAnimatorController = _origCtrl1;
            _actor1.transform.SetParent(_actor1OrigParent, false);
            _actor1.transform.localPosition = _actor1OrigPos;
            _actor1.transform.localRotation = _actor1OrigRot;
        }

        if (_hostStage != null && _hostStage.IsPlaying)
        {
            _hostStage.Stop();
        }
    }

    private static void SwapSp3Clip(GameObject actor, RuntimeAnimatorController origCtrl, AnimationClip newClip, bool isReaction)
    {
        if (actor == null || origCtrl == null || newClip == null) return;
        Animator anim = actor.GetComponent<Animator>() ?? actor.GetComponentInChildren<Animator>(true);
        AnimatorOverrideController origAoc = origCtrl as AnimatorOverrideController;
        if (anim == null || origAoc == null) return;

        AnimatorOverrideController cloned = new AnimatorOverrideController(origAoc.runtimeAnimatorController);
        List<KeyValuePair<AnimationClip, AnimationClip>> list = new List<KeyValuePair<AnimationClip, AnimationClip>>(origAoc.overridesCount);
        origAoc.GetOverrides(list);
        for (int i = 0; i < list.Count; i++)
        {
            AnimationClip dk = list[i].Key;
            if (dk == null) continue;
            bool isSp3 = dk.name.IndexOf("Special_03", StringComparison.OrdinalIgnoreCase) >= 0;
            if (!isSp3) continue;
            bool isReact = dk.name.IndexOf("reaction", StringComparison.OrdinalIgnoreCase) >= 0;
            if (isReact == isReaction)
            {
                list[i] = new KeyValuePair<AnimationClip, AnimationClip>(dk, newClip);
            }
        }
        cloned.ApplyOverrides(list);
        anim.runtimeAnimatorController = cloned;
    }

    private static Transform FindChild(Transform root, string exactName)
    {
        if (root == null) return null;
        if (string.Equals(root.name, exactName, StringComparison.OrdinalIgnoreCase)) return root;
        for (int i = 0; i < root.childCount; i++)
        {
            Transform r = FindChild(root.GetChild(i), exactName);
            if (r != null) return r;
        }
        return null;
    }

    private void OnDestroy()
    {
        CleanupActiveDonorStage();
        RestoreOverlays();
    }
}

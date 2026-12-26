using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;

/// <summary>
/// Runtime PlayableGraph-based multi-segment AnimationClip stitcher.
/// Plays N sequential clip slices with smooth crossfade whenever the Animator enters
/// a configured SpecialAttack state, respecting animator.speed (pause &amp; slow-mo in Showcase).
/// </summary>
public class TftfStitchedMovePlayer : MonoBehaviour
{
    public class SegmentDef
    {
        public AnimationClip Clip;
        public float StartSec;
        public float DurationSec;
        public float TimelineStartSec;
    }

    public class StitchedAnimDef
    {
        public string MoveName;
        public int FullPathHash;
        public int ShortNameHash;
        public float BlendSec;
        public float TotalSec;
        public List<SegmentDef> Segments = new List<SegmentDef>();
    }

    private Animator _animator;
    private PlayerController _player;
    private readonly Dictionary<int, StitchedAnimDef> _defsByHash = new Dictionary<int, StitchedAnimDef>();

    private StitchedAnimDef _activeDef;
    private PlayableGraph _graph;
    private AnimationMixerPlayable _mixer;
    private AnimationClipPlayable[] _clipPlayables;
    private float _elapsed;
    private float _prevNormTime;
    private bool _graphValid;
    private bool _finishedCurrentState;

    public void RegisterStitchedAnim(string animStatePath, StitchedAnimDef def)
    {
        if (def == null || def.Segments == null || def.Segments.Count == 0) return;
        def.FullPathHash = Animator.StringToHash(animStatePath);
        string shortName = animStatePath;
        int dot = animStatePath.LastIndexOf('.');
        if (dot >= 0 && dot + 1 < animStatePath.Length)
        {
            shortName = animStatePath.Substring(dot + 1);
        }
        def.ShortNameHash = Animator.StringToHash(shortName);
        _defsByHash[def.FullPathHash] = def;
        _defsByHash[def.ShortNameHash] = def;
    }

    private void Awake()
    {
        _animator = GetComponent<Animator>();
        if (_animator == null) _animator = GetComponentInChildren<Animator>();
        _player = GetComponent<PlayerController>();
    }

    private void OnDisable()
    {
        StopGraph();
    }

    private void OnDestroy()
    {
        StopGraph();
    }

    private void StartGraph(StitchedAnimDef def)
    {
        StopGraph();
        if (_animator == null || def == null || def.Segments.Count == 0) return;

        _activeDef = def;
        _elapsed = 0f;
        _prevNormTime = 0f;

        _graph = PlayableGraph.Create("TftfStitched_" + def.MoveName);
        _graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
        AnimationPlayableOutput output = AnimationPlayableOutput.Create(_graph, "Anim", _animator);
        _mixer = AnimationMixerPlayable.Create(_graph, def.Segments.Count);
        output.SetSourcePlayable(_mixer);

        _clipPlayables = new AnimationClipPlayable[def.Segments.Count];
        for (int i = 0; i < def.Segments.Count; i++)
        {
            SegmentDef seg = def.Segments[i];
            AnimationClipPlayable cp = AnimationClipPlayable.Create(_graph, seg.Clip);
            cp.SetApplyFootIK(true);
            cp.SetApplyPlayableIK(false);
            cp.SetTime(seg.StartSec);
            _graph.Connect(cp, 0, _mixer, i);
            _clipPlayables[i] = cp;
            _mixer.SetInputWeight(i, i == 0 ? 1f : 0f);
        }

        _graph.Evaluate(0f);
        _graphValid = true;
    }

    private void StopGraph()
    {
        if (_graphValid)
        {
            if (_graph.IsValid())
            {
                _graph.Destroy();
            }
            _graphValid = false;
        }
        _activeDef = null;
        _clipPlayables = null;
    }

    private void LateUpdate()
    {
        if (_defsByHash.Count == 0) return;
        if (_animator == null)
        {
            _animator = GetComponent<Animator>();
            if (_animator == null) _animator = GetComponentInChildren<Animator>();
            if (_animator == null) return;
        }

        AnimatorStateInfo st = _animator.GetCurrentAnimatorStateInfo(0);
        StitchedAnimDef matched;
        if (!_defsByHash.TryGetValue(st.fullPathHash, out matched))
        {
            _defsByHash.TryGetValue(st.shortNameHash, out matched);
        }

        if (matched == null)
        {
            _finishedCurrentState = false;
            if (_graphValid) StopGraph();
            return;
        }

        if (_finishedCurrentState)
        {
            return;
        }

        // Start or restart if we just entered the state or re-triggered it from the beginning
        if (!_graphValid || _activeDef != matched || (st.normalizedTime < _prevNormTime - 0.15f && st.normalizedTime < 0.2f))
        {
            StartGraph(matched);
        }
        _prevNormTime = st.normalizedTime;

        if (!_graphValid || !_graph.IsValid() || _activeDef == null) return;

        float speed = _animator.speed;
        if (speed > 0f)
        {
            _elapsed += Time.deltaTime * speed;
        }

        if (_elapsed >= _activeDef.TotalSec)
        {
            _finishedCurrentState = true;
            StopGraph();
            if (_player != null && _player.enabled && _player.IsSpecialAttacking)
            {
                _player.SwitchState("Idle");
            }
            else if (_animator != null)
            {
                _animator.CrossFade("Base.Idle", 0.08f, 0);
            }
            return;
        }

        int segCount = _activeDef.Segments.Count;
        float blend = Mathf.Max(0.001f, _activeDef.BlendSec);

        // Compute weights & local times for each segment
        float[] weights = new float[segCount];
        int activeIdx = segCount - 1;
        for (int i = 0; i < segCount; i++)
        {
            SegmentDef seg = _activeDef.Segments[i];
            float segEnd = seg.TimelineStartSec + seg.DurationSec;
            if (_elapsed < segEnd || i == segCount - 1)
            {
                activeIdx = i;
                break;
            }
        }

        // Check if we are inside a crossfade window between activeIdx and activeIdx + 1
        if (activeIdx + 1 < segCount)
        {
            SegmentDef nextSeg = _activeDef.Segments[activeIdx + 1];
            if (_elapsed >= nextSeg.TimelineStartSec)
            {
                float t = Mathf.Clamp01((_elapsed - nextSeg.TimelineStartSec) / blend);
                // Smoothstep for natural transition
                t = t * t * (3f - 2f * t);
                weights[activeIdx] = 1f - t;
                weights[activeIdx + 1] = t;
            }
            else
            {
                weights[activeIdx] = 1f;
            }
        }
        else
        {
            weights[activeIdx] = 1f;
        }

        for (int i = 0; i < segCount; i++)
        {
            SegmentDef seg = _activeDef.Segments[i];
            float localTime = Mathf.Clamp(_elapsed - seg.TimelineStartSec, 0f, seg.DurationSec);
            _clipPlayables[i].SetTime(seg.StartSec + localTime);
            _mixer.SetInputWeight(i, weights[i]);
        }

        _graph.Evaluate(0f);
    }
}

// Fun Museum-only "Whack-a-Mole" mode visual FX:
// Smashes the hit fighter's visual model flat into the ground (with a snappy impact micro-bounce
// and deeper sink on consecutive combo hits), then pops them back upright with an elastic spring bounce.
// Purely visual: modifies only the child visual rig transform in LateUpdate(), leaving PlayerController's
// root transform, colliders, and hitboxes 100% untouched.
using UnityEngine;

public sealed class TftfWhackAMoleFx : MonoBehaviour
{
    private enum Phase { Idle, Smash, Hold, PopUp }

    private sealed class Slot
    {
        public PlayerController Pc;
        public Transform VisualRoot;
        public Vector3 RestPos;
        public Quaternion RestRot;
        public Vector3 RestScale;
        public bool HasRest;

        public Phase Phase;
        public float Elapsed;
        public float SmashDur;
        public float HoldDur;
        public float PopDur;
        public float SinkDepth;
        public float PitchDeg;
        public float SquashY;
        public int ComboDepth;
    }

    private static TftfWhackAMoleFx _instance;
    private static readonly Slot[] _slots = new Slot[] { new Slot(), new Slot() };

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void AutoInit()
    {
        EnsureInstance();
    }

    private static void EnsureInstance()
    {
        if (_instance != null) return;
        var go = new GameObject("TftfWhackAMoleFx");
        DontDestroyOnLoad(go);
        _instance = go.AddComponent<TftfWhackAMoleFx>();
    }

    private static Transform FindVisualRoot(PlayerController pc)
    {
        if (pc == null) return null;
        if (pc.Reference != null && pc.Reference != pc.transform)
            return pc.Reference;
        Transform refChild = pc.transform.Find("Reference");
        if (refChild != null && refChild != pc.transform)
            return refChild;
        Animator anim = pc.GetComponentInChildren<Animator>();
        if (anim != null && anim.transform != pc.transform)
            return anim.transform;
        SkinnedMeshRenderer smr = pc.GetComponentInChildren<SkinnedMeshRenderer>();
        if (smr != null)
        {
            if (smr.rootBone != null && smr.rootBone != pc.transform)
                return smr.rootBone;
            if (smr.transform.parent != null && smr.transform.parent != pc.transform)
                return smr.transform.parent;
            if (smr.transform != pc.transform)
                return smr.transform;
        }
        return pc.transform.childCount > 0 ? pc.transform.GetChild(0) : null;
    }

    private static void RestoreSlot(Slot s)
    {
        if (s.HasRest && s.VisualRoot != null)
        {
            s.VisualRoot.localPosition = s.RestPos;
            s.VisualRoot.localRotation = s.RestRot;
            s.VisualRoot.localScale = s.RestScale;
        }
        s.Phase = Phase.Idle;
        s.Elapsed = 0f;
        s.ComboDepth = 0;
    }

    public static void ResetAll()
    {
        for (int i = 0; i < _slots.Length; i++)
        {
            RestoreSlot(_slots[i]);
            _slots[i].Pc = null;
            _slots[i].VisualRoot = null;
            _slots[i].HasRest = false;
        }
    }

    public static void NotifyHit(PlayerController target, int targetIndex, bool isHeavy, bool isSpecial, bool isBlocked)
    {
        if (target == null || targetIndex < 0 || targetIndex >= _slots.Length) return;
        EnsureInstance();

        Slot s = _slots[targetIndex];
        Transform vr = FindVisualRoot(target);
        if (vr == null) return;

        if (s.VisualRoot != vr || s.Pc != target)
        {
            RestoreSlot(s);
            s.Pc = target;
            s.VisualRoot = vr;
            s.RestPos = vr.localPosition;
            s.RestRot = vr.localRotation;
            s.RestScale = vr.localScale;
            s.HasRest = true;
            Debug.Log("[WHACK_A_MOLE] bind slot=" + targetIndex + " target=" + target.name + " vr=" + vr.name + " restPos=" + s.RestPos + " restScale=" + s.RestScale);
        }
        else if (s.Phase == Phase.Idle)
        {
            // Refresh rest pose when starting from clean idle in case an intro/SP repositioned the child rig.
            s.RestPos = vr.localPosition;
            s.RestRot = vr.localRotation;
            s.RestScale = vr.localScale;
            s.HasRest = true;
        }

        if (isBlocked)
        {
            // Blocked hit: comical bonk & immediate bounce back
            s.ComboDepth = 0;
            s.SinkDepth = 0.90f;
            s.PitchDeg = 6f;
            s.SquashY = 0.90f;
            s.SmashDur = 0.06f;
            s.HoldDur = 0.10f;
            s.PopDur = 0.22f;
        }
        else
        {
            if (s.Phase != Phase.Idle) s.ComboDepth = Mathf.Min(s.ComboDepth + 1, 5);
            else s.ComboDepth = 0;

            float extra = 0.45f * s.ComboDepth;
            if (isHeavy || isSpecial)
            {
                s.SinkDepth = 3.80f + extra * 0.75f;
                s.PitchDeg = 14f;
                s.SquashY = 0.68f;
                s.SmashDur = 0.07f;
                s.HoldDur = 0.65f;
                s.PopDur = 0.42f;
            }
            else
            {
                s.SinkDepth = 2.60f + extra;
                s.PitchDeg = 10f;
                s.SquashY = 0.78f;
                s.SmashDur = 0.06f;
                s.HoldDur = 0.45f;
                s.PopDur = 0.36f;
            }
        }

        s.Phase = Phase.Smash;
        s.Elapsed = 0f;
    }

    private void LateUpdate()
    {
        float dt = Time.deltaTime;
        if (dt <= 0f) return;

        for (int i = 0; i < _slots.Length; i++)
        {
            Slot s = _slots[i];
            if (s.Phase == Phase.Idle) continue;
            if (s.VisualRoot == null || s.Pc == null)
            {
                s.Phase = Phase.Idle;
                s.HasRest = false;
                continue;
            }

            s.Elapsed += dt;
            float sink = 0f;
            float pitch = 0f;
            float scaleY = 1f;
            float scaleXZ = 1f;

            if (s.Phase == Phase.Smash)
            {
                float u = Mathf.Clamp01(s.Elapsed / Mathf.Max(0.01f, s.SmashDur));
                // Fast slam down with a slight 12% impact overshoot bounce at the bottom
                float ease = 1f - (1f - u) * (1f - u);
                float impactBounce = Mathf.Sin(u * Mathf.PI) * 0.12f;
                float k = ease + impactBounce;
                sink = s.SinkDepth * k;
                pitch = s.PitchDeg * Mathf.Clamp01(ease);
                scaleY = Mathf.Lerp(1f, s.SquashY, ease);
                scaleXZ = Mathf.Lerp(1f, 1f + (1f - s.SquashY) * 0.45f, ease);
                if (s.Elapsed >= s.SmashDur)
                {
                    s.Phase = Phase.Hold;
                    s.Elapsed = 0f;
                }
            }
            else if (s.Phase == Phase.Hold)
            {
                // Subtle damped shudder/rebound right after hitting the asphalt
                float u = Mathf.Clamp01(s.Elapsed / Mathf.Max(0.01f, s.HoldDur));
                float rebound = Mathf.Exp(-7.5f * u) * Mathf.Sin(u * Mathf.PI * 2.5f) * 0.14f;
                sink = s.SinkDepth * (1f - rebound);
                pitch = s.PitchDeg * (1f - rebound * 0.35f);
                scaleY = s.SquashY + rebound * 0.18f;
                scaleXZ = 1f + (1f - scaleY) * 0.40f;
                if (s.Elapsed >= s.HoldDur)
                {
                    s.Phase = Phase.PopUp;
                    s.Elapsed = 0f;
                }
            }
            else if (s.Phase == Phase.PopUp)
            {
                float u = Mathf.Clamp01(s.Elapsed / Mathf.Max(0.01f, s.PopDur));
                // Damped spring pop-up: springs back up, slightly overshoots upright, then settles smoothly
                float decay = Mathf.Exp(-6.0f * u) * Mathf.Cos(u * Mathf.PI * 2.5f);
                // decay starts at 1.0 (down), crosses 0 and goes slightly negative (upward pop overshoot), settles near 0
                sink = s.SinkDepth * decay;
                pitch = s.PitchDeg * Mathf.Max(0f, decay);
                // Comedic stretch on pop-up overshoot then settle to 1.0
                scaleY = 1f - (1f - s.SquashY) * decay;
                scaleXZ = 1f + (1f - scaleY) * 0.35f;
                if (s.Elapsed >= s.PopDur)
                {
                    RestoreSlot(s);
                    continue;
                }
            }

            s.VisualRoot.localPosition = s.RestPos;
            Vector3 wp = s.VisualRoot.position;
            wp.y -= sink;
            s.VisualRoot.position = wp;
            s.VisualRoot.localRotation = s.RestRot * Quaternion.Euler(pitch, 0f, 0f);
            s.VisualRoot.localScale = new Vector3(
                s.RestScale.x * scaleXZ,
                s.RestScale.y * Mathf.Max(0.35f, scaleY),
                s.RestScale.z * scaleXZ);
        }
    }
}

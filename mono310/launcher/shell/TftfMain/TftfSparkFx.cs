// Engine-native 3-tier physical floor-bouncing metallic hit sparks (ported from sparkfx branch).
// Uses Unity 2020 native ParticleSystem + CollisionModule (floor plane bounce) so it works identically
// across Windows (OpenGL/D3D11), Android (GLES3), and iOS (Metal) without GPU-MRT compatibility risks.
using System;
using UnityEngine;

public sealed class TftfSparkFx : MonoBehaviour
{
    private static TftfSparkFx _instance;
    private BattleArbiter _hookedArbiter;
    private ParticleSystem _sparksPs;
    private ParticleSystem _flashPs;
    private Transform _floorPlane;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void AutoInit()
    {
        if (_instance != null) return;
        var go = new GameObject("TftfSparkFx");
        DontDestroyOnLoad(go);
        _instance = go.AddComponent<TftfSparkFx>();
    }

    private void Awake()
    {
        BuildSystems();
    }

    private void Update()
    {
        var arb = BattleArbiter.Instance;
        if (arb != _hookedArbiter)
        {
            if (_hookedArbiter != null)
            {
                try { _hookedArbiter.OnResolveHit -= OnHitResolved; } catch { }
            }
            _hookedArbiter = arb;
            if (_hookedArbiter != null)
            {
                _hookedArbiter.OnResolveHit += OnHitResolved;
                Debug.Log("[SPARKFX] Hooked BattleArbiter.OnResolveHit (native 3-tier floor-bouncing sparks)");
            }
        }
    }

    private static Texture2D CreateGlowTex()
    {
        const int sz = 32;
        var tex = new Texture2D(sz, sz, TextureFormat.RGBA32, false);
        tex.wrapMode = TextureWrapMode.Clamp;
        var px = new Color32[sz * sz];
        float half = (sz - 1) * 0.5f;
        for (int y = 0; y < sz; y++)
        {
            for (int x = 0; x < sz; x++)
            {
                float dx = (x - half) / half;
                float dy = (y - half) / half;
                float d = Mathf.Sqrt(dx * dx + dy * dy);
                float a = Mathf.Clamp01(1f - d);
                a = a * a; // sharp incandescent core with smooth halo
                byte b = (byte)Mathf.RoundToInt(a * 255f);
                px[y * sz + x] = new Color32(255, 255, 255, b);
            }
        }
        tex.SetPixels32(px);
        tex.Apply(false, true);
        return tex;
    }

    private void BuildSystems()
    {
        var tex = CreateGlowTex();
        Shader sh = ShaderFallback.Find("Particles/Additive");
        if (sh == null) sh = ShaderFallback.Find("EBG/UI/AdditiveColored");
        var mat = new Material(sh);
        mat.name = "TftfSparkFx_Mat";
        mat.mainTexture = tex;
        if (mat.HasProperty("_TintColor")) mat.SetColor("_TintColor", Color.white);
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", Color.white);

        // Virtual arena floor collision plane (y = 0.05)
        var planeGo = new GameObject("TftfSparkFloor");
        planeGo.transform.SetParent(transform, false);
        planeGo.transform.position = new Vector3(0f, 0.05f, 0f);
        planeGo.transform.rotation = Quaternion.identity;
        _floorPlane = planeGo.transform;

        // 1. Stretched physical floor-bouncing metallic sparks
        var spGo = new GameObject("MetallicSparks");
        spGo.transform.SetParent(transform, false);
        _sparksPs = spGo.AddComponent<ParticleSystem>();
        var main = _sparksPs.main;
        main.playOnAwake = false;
        main.loop = false;
        main.simulationSpace = ParticleSystemSimulationSpace.World;
        main.maxParticles = 800;
        main.gravityModifier = 9.5f;
        main.startLifetime = new ParticleSystem.MinMaxCurve(0.55f, 1.10f);
        main.startSpeed = new ParticleSystem.MinMaxCurve(18f, 45f);
        main.startSize = new ParticleSystem.MinMaxCurve(0.26f, 0.52f);
        main.startColor = Color.white;

        var emission = _sparksPs.emission;
        emission.enabled = false;

        var shape = _sparksPs.shape;
        shape.enabled = true;
        shape.shapeType = ParticleSystemShapeType.Sphere;
        shape.radius = 0.22f;

        // Incandescent white-hot -> gold -> deep amber-orange -> dying ember
        var col = _sparksPs.colorOverLifetime;
        col.enabled = true;
        var grad = new Gradient();
        grad.SetKeys(
            new[] {
                new GradientColorKey(new Color(1.00f, 0.96f, 0.80f), 0.00f),
                new GradientColorKey(new Color(1.00f, 0.78f, 0.28f), 0.22f),
                new GradientColorKey(new Color(1.00f, 0.42f, 0.06f), 0.62f),
                new GradientColorKey(new Color(0.80f, 0.16f, 0.02f), 1.00f),
            },
            new[] {
                new GradientAlphaKey(1.0f, 0.00f),
                new GradientAlphaKey(1.0f, 0.65f),
                new GradientAlphaKey(0.0f, 1.00f),
            }
        );
        col.color = new ParticleSystem.MinMaxGradient(grad);

        var szOver = _sparksPs.sizeOverLifetime;
        szOver.enabled = true;
        szOver.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0.0f, 1.0f),
            new Keyframe(0.7f, 0.75f),
            new Keyframe(1.0f, 0.15f)
        ));

        var collision = _sparksPs.collision;
        collision.enabled = true;
        collision.type = ParticleSystemCollisionType.Planes;
        collision.SetPlane(0, _floorPlane);
        collision.bounce = 0.52f;
        collision.dampen = 0.28f;
        collision.lifetimeLoss = 0.10f;

        var psr = spGo.GetComponent<ParticleSystemRenderer>();
        psr.renderMode = ParticleSystemRenderMode.Stretch;
        psr.velocityScale = 0.045f;
        psr.lengthScale = 3.2f;
        psr.sharedMaterial = mat;
        psr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        psr.receiveShadows = false;

        // 2. Crisp impact flash core
        var flGo = new GameObject("ImpactFlash");
        flGo.transform.SetParent(transform, false);
        _flashPs = flGo.AddComponent<ParticleSystem>();
        var fmain = _flashPs.main;
        fmain.playOnAwake = false;
        fmain.loop = false;
        fmain.simulationSpace = ParticleSystemSimulationSpace.World;
        fmain.maxParticles = 32;
        fmain.startLifetime = 0.11f;
        fmain.startSpeed = 0f;
        fmain.startSize = 0.85f;
        fmain.startColor = new Color(1.0f, 0.88f, 0.55f, 0.95f);

        var fem = _flashPs.emission;
        fem.enabled = false;
        var fsz = _flashPs.sizeOverLifetime;
        fsz.enabled = true;
        fsz.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0.0f, 0.4f),
            new Keyframe(0.25f, 1.25f),
            new Keyframe(1.0f, 0.0f)
        ));
        var fcol = _flashPs.colorOverLifetime;
        fcol.enabled = true;
        var fgrad = new Gradient();
        fgrad.SetKeys(
            new[] { new GradientColorKey(new Color(1.0f, 0.95f, 0.75f), 0f), new GradientColorKey(new Color(1.0f, 0.50f, 0.10f), 1f) },
            new[] { new GradientAlphaKey(0.95f, 0f), new GradientAlphaKey(0f, 1f) }
        );
        fcol.color = new ParticleSystem.MinMaxGradient(fgrad);

        var fpsr = flGo.GetComponent<ParticleSystemRenderer>();
        fpsr.renderMode = ParticleSystemRenderMode.Billboard;
        fpsr.sharedMaterial = mat;
        fpsr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        fpsr.receiveShadows = false;
    }

    private void OnHitResolved(HitResultData hit)
    {
        if (hit == null || _sparksPs == null || _hookedArbiter == null) return;
        if ((hit.Flags & HitResultFlags.Evaded) != HitResultFlags.None) return;
        if (hit.Damage <= 0f && (hit.Flags & HitResultFlags.Blocked) == HitResultFlags.None) return;

        var target = _hookedArbiter.GetFighter(hit.TargetId);
        if (target == null) return;
        var instigator = _hookedArbiter.GetFighter(hit.InstigatorId);

        // Compute actual chest-height impact point from target renderer bounds (TFTF robots are ~8-12 Unity units tall)
        Vector3 tPos = target.transform.position;
        float chestY = tPos.y + 4.8f;
        float bodyRadius = 1.6f;
        var smr = target.GetComponentInChildren<SkinnedMeshRenderer>();
        if (smr != null && smr.bounds.size.y > 0.5f)
        {
            chestY = smr.bounds.min.y + smr.bounds.size.y * 0.58f;
            bodyRadius = Mathf.Clamp(smr.bounds.extents.x * 0.65f, 0.8f, 3.0f);
        }
        Vector3 hitPos = new Vector3(tPos.x, chestY, tPos.z);
        Vector3 awayDir = Vector3.right;
        if (instigator != null)
        {
            Vector3 d = tPos - instigator.transform.position;
            d.y = 0f;
            if (d.sqrMagnitude > 0.001f)
            {
                awayDir = d.normalized;
                hitPos -= awayDir * bodyRadius;
            }
        }

        bool isBlocked = (hit.Flags & HitResultFlags.Blocked) != HitResultFlags.None;
        bool isCrit = (hit.Flags & HitResultFlags.Crit) != HitResultFlags.None;
        bool isSpecial = hit.AttackLevel == AttackLevel.Special1 || hit.AttackLevel == AttackLevel.Special2 || hit.AttackLevel == AttackLevel.Special3;
        bool isHeavy = hit.AttackLevel == AttackLevel.Heavy;

        // 3-tier spark burst tuning scaled to TFTF's ~10-unit world scale (matching sparkfx light / heavy-crit / special-KO)
        int count;
        float speedMin, speedMax, sizeScale, lifeMin, lifeMax, flashSize;
        if (isSpecial || hit.IsDeathBlow)
        {
            count = 110; speedMin = 24f; speedMax = 54f; sizeScale = 1.30f; lifeMin = 0.75f; lifeMax = 1.35f; flashSize = 5.5f;
        }
        else if (isHeavy || isCrit)
        {
            count = 75; speedMin = 20f; speedMax = 46f; sizeScale = 1.15f; lifeMin = 0.65f; lifeMax = 1.15f; flashSize = 4.2f;
        }
        else if (isBlocked)
        {
            count = 36; speedMin = 15f; speedMax = 34f; sizeScale = 0.85f; lifeMin = 0.45f; lifeMax = 0.85f; flashSize = 2.8f;
        }
        else
        {
            count = 50; speedMin = 18f; speedMax = 38f; sizeScale = 1.00f; lifeMin = 0.55f; lifeMax = 1.00f; flashSize = 3.2f;
        }

        // Keep floor plane synced to arena ground height
        if (_floorPlane != null)
            _floorPlane.position = new Vector3(tPos.x, tPos.y + 0.15f, tPos.z);

        var ep = new ParticleSystem.EmitParams();
        ep.applyShapeToPosition = false;
        for (int i = 0; i < count; i++)
        {
            // Spray cone biased upward & slightly away from attacker so sparks arc nicely and bounce off the floor
            Vector3 rnd = UnityEngine.Random.onUnitSphere;
            Vector3 velDir = (rnd * 0.85f + awayDir * 0.45f + Vector3.up * 0.55f).normalized;
            ep.position = hitPos + UnityEngine.Random.insideUnitSphere * 0.75f;
            ep.velocity = velDir * UnityEngine.Random.Range(speedMin, speedMax);
            ep.startLifetime = UnityEngine.Random.Range(lifeMin, lifeMax);
            ep.startSize = UnityEngine.Random.Range(0.24f, 0.48f) * sizeScale;
            ep.startColor = isBlocked ? new Color(0.85f, 0.93f, 1.0f, 1f) : Color.white;
            _sparksPs.Emit(ep, 1);
        }

        if (_flashPs != null)
        {
            var fp = new ParticleSystem.EmitParams();
            fp.position = hitPos;
            fp.startSize = flashSize;
            fp.startColor = isBlocked ? new Color(0.75f, 0.90f, 1.0f, 0.9f) : new Color(1.0f, 0.90f, 0.55f, 0.95f);
            _flashPs.Emit(fp, 1);
        }
    }
}

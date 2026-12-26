// Engine-native 3-tier physical floor-bouncing metallic hit sparks (V10 molten-orange tuning).
// Controls BOTH native EBRBParticleSimulation / RBParticleMoveEvent AND TftfSparkFx burst sparks:
//   Tier 0 (Soft Stock / 柔和省电): throttles native white EBRB sparks (1/3 rate, short lifetime, no bounce)
//                                   and disables TftfSparkFx overlay completely.
//   Tier 1 (Balanced / 标准增强):   tints native EBRB molten-orange + balanced razor-thin bouncing sparks.
//   Tier 2 (Cinematic V10 / 炽橙高爆): tints native EBRB deep molten-orange (1.0, 0.22, 0.015) + high-density
//                                   welding-spark shower + warm-orange impact flare + rolling floor embers.
using System;
using EB.Rendering;
using UnityEngine;

public sealed class TftfSparkFx : MonoBehaviour
{
    private static TftfSparkFx _instance;
    private static int _tier0ThrottleCounter;
    private static int _nativeTintAppliedTier = -1;
    private static EBRBParticleSimulation _nativeTintAppliedSim;

    private BattleArbiter _hookedArbiter;
    private ParticleSystem _sparksPs;
    private ParticleSystem _flashPs;
    private Material _sparkMat;
    private Material _flashMat;
    private int _appliedTier = -1;
    private Transform _floorPlane;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void AutoInit()
    {
        if (_instance != null) return;
        var go = new GameObject("TftfSparkFx");
        DontDestroyOnLoad(go);
        _instance = go.AddComponent<TftfSparkFx>();
    }

    /// <summary>
    /// Called by RBParticleMoveEvent.Emit to control native 3.1.0 EBRB sparks by fx_spark_tier.
    /// </summary>
    public static bool AllowNativeRbParticleEmit(RBParticleMoveEvent evt)
    {
        if (evt == null) return true;
        int tier = TftfGraphicsSettings.SparkTier;
        ApplyNativeEbrbTintIfNeeded(tier);

        if (tier <= 0)
        {
            // Soft Stock: throttle native white EBRB sparks heavily (only 1 in 4 bursts passes)
            // and keep short lifetime / single emitter so sparks fade in mid-air like legacy low tier.
            _tier0ThrottleCounter++;
            if ((_tier0ThrottleCounter & 3) != 0)
                return false;
            if (evt.NumEmitters > 1) evt.NumEmitters = 1;
            if (evt.Properties != null)
            {
                if (evt.Properties.Lifetime.x > 0.16f || evt.Properties.Lifetime.y > 0.26f)
                    evt.Properties.Lifetime = new Vector2(0.14f, 0.24f);
                evt.Properties.Spring = new Vector2(0f, 0.05f);
            }
            return true;
        }
        return true;
    }

    private static void ApplyNativeEbrbTintIfNeeded(int tier)
    {
        if (!EBRBParticleSimulation.IsInitialized) return;
        EBRBParticleSimulation sim = EBRBParticleSimulation.Instance;
        if (sim == null) return;
        if (sim == _nativeTintAppliedSim && tier == _nativeTintAppliedTier) return;
        _nativeTintAppliedSim = sim;
        _nativeTintAppliedTier = tier;

        // V10 LDR Golden Ceiling colors matching reverse-engineered hook.c
        Color col = (tier >= 2)
            ? new Color(1.0f, 0.22f, 0.015f, 1.0f)
            : ((tier == 1)
                ? new Color(1.0f, 0.28f, 0.03f, 1.0f)
                : new Color(1.0f, 0.42f, 0.10f, 0.75f));
        float overbright = (tier >= 2) ? 28.0f : ((tier == 1) ? 20.0f : 10.0f);

        MeshRenderer[] mrs = sim.GetComponentsInChildren<MeshRenderer>(true);
        for (int i = 0; i < mrs.Length; i++)
        {
            if (mrs[i] == null) continue;
            Material mat = mrs[i].sharedMaterial;
            if (mat == null) continue;
            if (mat.HasProperty("_emissive_intensity_col")) mat.SetColor("_emissive_intensity_col", col);
            if (mat.HasProperty("_emissive_overbright_range")) mat.SetFloat("_emissive_overbright_range", overbright);
            if (mat.HasProperty("_Color")) mat.SetColor("_Color", col);
            if (mat.HasProperty("_TintColor")) mat.SetColor("_TintColor", col);
        }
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
                ApplyNativeEbrbTintIfNeeded(TftfGraphicsSettings.SparkTier);
                Debug.Log("[SPARKFX] Hooked BattleArbiter.OnResolveHit (V10 molten-orange 3-tier sparks)");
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
                a = a * a;
                byte b = (byte)Mathf.RoundToInt(a * 255f);
                px[y * sz + x] = new Color32(255, 255, 255, b);
            }
        }
        tex.SetPixels32(px);
        tex.Apply(false, true);
        return tex;
    }

    private static Material CreateSparkMaterial(string name, Texture2D fallbackTex, float coreBoost, float haloGain)
    {
        Shader sh = ShaderFallback.Find("TFTF/SparkFx");
        if (sh == null) sh = ShaderFallback.Find("TFTF/AddFx");
        if (sh == null) sh = ShaderFallback.Find("Particles/Additive");
        if (sh == null) sh = ShaderFallback.Find("EBG/UI/AdditiveColored");
        var mat = new Material(sh);
        mat.name = name;
        mat.mainTexture = fallbackTex;
        if (mat.HasProperty("_TintColor")) mat.SetColor("_TintColor", Color.white);
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", Color.white);
        if (mat.HasProperty("_CoreBoost")) mat.SetFloat("_CoreBoost", coreBoost);
        if (mat.HasProperty("_HaloGain")) mat.SetFloat("_HaloGain", haloGain);
        if (mat.HasProperty("_UseVC")) mat.SetFloat("_UseVC", 1f);
        if (mat.HasProperty("_EmisOver")) mat.SetFloat("_EmisOver", 18f);
        if (mat.HasProperty("_EmisRamp")) mat.SetFloat("_EmisRamp", 1f);
        return mat;
    }

    private void BuildSystems()
    {
        var tex = CreateGlowTex();
        _sparkMat = CreateSparkMaterial("TftfSparkFx_Mat", tex, 1.45f, 1.40f);
        _flashMat = CreateSparkMaterial("TftfSparkFlash_Mat", tex, 1.15f, 1.25f);
        ApplySparkTierIfNeeded();

        // Virtual arena floor collision plane
        var planeGo = new GameObject("TftfSparkFloor");
        planeGo.transform.SetParent(transform, false);
        planeGo.transform.position = new Vector3(0f, 0.05f, 0f);
        planeGo.transform.rotation = Quaternion.identity;
        _floorPlane = planeGo.transform;

        // 1. Razor-thin stretched physical floor-bouncing molten welding sparks (V10)
        var spGo = new GameObject("MetallicSparks");
        spGo.transform.SetParent(transform, false);
        _sparksPs = spGo.AddComponent<ParticleSystem>();
        var main = _sparksPs.main;
        main.playOnAwake = false;
        main.loop = false;
        main.simulationSpace = ParticleSystemSimulationSpace.World;
        main.maxParticles = 1400;
        main.gravityModifier = 11.5f;
        main.startLifetime = new ParticleSystem.MinMaxCurve(0.55f, 1.25f);
        main.startSpeed = new ParticleSystem.MinMaxCurve(20f, 52f);
        main.startSize = new ParticleSystem.MinMaxCurve(0.14f, 0.28f);
        main.startColor = Color.white;

        var emission = _sparksPs.emission;
        emission.enabled = false;

        var shape = _sparksPs.shape;
        shape.enabled = true;
        shape.shapeType = ParticleSystemShapeType.Sphere;
        shape.radius = 0.22f;

        // V10 deep molten lava-orange blackbody gradient (vivid orange-red throughout lifetime, never pale white)
        var col = _sparksPs.colorOverLifetime;
        col.enabled = true;
        var grad = new Gradient();
        grad.SetKeys(
            new[] {
                new GradientColorKey(new Color(1.00f, 0.56f, 0.08f), 0.00f),
                new GradientColorKey(new Color(1.00f, 0.28f, 0.02f), 0.22f),
                new GradientColorKey(new Color(0.96f, 0.16f, 0.01f), 0.62f),
                new GradientColorKey(new Color(0.75f, 0.07f, 0.005f), 1.00f),
            },
            new[] {
                new GradientAlphaKey(1.00f, 0.00f),
                new GradientAlphaKey(1.00f, 0.60f),
                new GradientAlphaKey(0.65f, 0.86f),
                new GradientAlphaKey(0.00f, 1.00f),
            }
        );
        col.color = new ParticleSystem.MinMaxGradient(grad);

        var szOver = _sparksPs.sizeOverLifetime;
        szOver.enabled = true;
        szOver.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0.0f, 1.0f),
            new Keyframe(0.7f, 0.72f),
            new Keyframe(1.0f, 0.18f)
        ));

        var collision = _sparksPs.collision;
        collision.enabled = true;
        collision.type = ParticleSystemCollisionType.Planes;
        collision.SetPlane(0, _floorPlane);
        collision.bounce = 0.60f;
        collision.dampen = 0.22f;
        collision.lifetimeLoss = 0.08f;

        var psr = spGo.GetComponent<ParticleSystemRenderer>();
        psr.renderMode = ParticleSystemRenderMode.Stretch;
        psr.velocityScale = 0.060f;
        psr.lengthScale = 5.2f;
        psr.sharedMaterial = _sparkMat;
        psr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        psr.receiveShadows = false;

        // 2. Warm molten-orange impact flare
        var flGo = new GameObject("ImpactFlash");
        flGo.transform.SetParent(transform, false);
        _flashPs = flGo.AddComponent<ParticleSystem>();
        var fmain = _flashPs.main;
        fmain.playOnAwake = false;
        fmain.loop = false;
        fmain.simulationSpace = ParticleSystemSimulationSpace.World;
        fmain.maxParticles = 48;
        fmain.startLifetime = 0.14f;
        fmain.startSpeed = 0f;
        fmain.startSize = 0.95f;
        fmain.startColor = new Color(1.0f, 0.55f, 0.10f, 0.95f);

        var fem = _flashPs.emission;
        fem.enabled = false;
        var fsz = _flashPs.sizeOverLifetime;
        fsz.enabled = true;
        fsz.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0.0f, 0.45f),
            new Keyframe(0.28f, 1.35f),
            new Keyframe(1.0f, 0.0f)
        ));
        var fcol = _flashPs.colorOverLifetime;
        fcol.enabled = true;
        var fgrad = new Gradient();
        fgrad.SetKeys(
            new[] { new GradientColorKey(new Color(1.0f, 0.62f, 0.12f), 0f), new GradientColorKey(new Color(0.95f, 0.20f, 0.01f), 1f) },
            new[] { new GradientAlphaKey(0.95f, 0f), new GradientAlphaKey(0f, 1f) }
        );
        fcol.color = new ParticleSystem.MinMaxGradient(fgrad);

        var fpsr = flGo.GetComponent<ParticleSystemRenderer>();
        fpsr.renderMode = ParticleSystemRenderMode.Billboard;
        fpsr.sharedMaterial = _flashMat;
        fpsr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        fpsr.receiveShadows = false;
    }

    private void ApplySparkTierIfNeeded()
    {
        int tier = TftfGraphicsSettings.SparkTier;
        if (tier == _appliedTier) return;
        _appliedTier = tier;

        ApplyNativeEbrbTintIfNeeded(tier);

        // Keep CoreBoost moderate so LDR additive never clips all 3 RGB channels to washed-out white!
        float sparkCore = (tier >= 2) ? 1.75f : 1.25f;
        float sparkHalo = (tier >= 2) ? 1.65f : 1.15f;
        float flashCore = (tier >= 2) ? 1.35f : 1.00f;
        float flashHalo = (tier >= 2) ? 1.45f : 1.00f;

        if (_sparksPs != null)
        {
            var collision = _sparksPs.collision;
            collision.enabled = (tier > 0);
            var psr = _sparksPs.GetComponent<ParticleSystemRenderer>();
            if (psr != null)
            {
                psr.lengthScale = (tier >= 2) ? 5.6f : 4.4f;
                psr.velocityScale = (tier >= 2) ? 0.065f : 0.052f;
            }
        }

        if (_sparkMat != null)
        {
            if (_sparkMat.HasProperty("_CoreBoost")) _sparkMat.SetFloat("_CoreBoost", sparkCore);
            if (_sparkMat.HasProperty("_HaloGain")) _sparkMat.SetFloat("_HaloGain", sparkHalo);
        }
        if (_flashMat != null)
        {
            if (_flashMat.HasProperty("_CoreBoost")) _flashMat.SetFloat("_CoreBoost", flashCore);
            if (_flashMat.HasProperty("_HaloGain")) _flashMat.SetFloat("_HaloGain", flashHalo);
        }
    }

    private void OnHitResolved(HitResultData hit)
    {
        if (hit == null || _sparksPs == null || _hookedArbiter == null) return;
        int tier = TftfGraphicsSettings.SparkTier;
        // Tier 0 (Soft Stock): disable extra TftfSparkFx overlay completely.
        if (tier <= 0) return;
        ApplySparkTierIfNeeded();

        if ((hit.Flags & HitResultFlags.Evaded) != HitResultFlags.None) return;
        if (hit.Damage <= 0f && (hit.Flags & HitResultFlags.Blocked) == HitResultFlags.None) return;

        var target = _hookedArbiter.GetFighter(hit.TargetId);
        if (target == null) return;
        var instigator = _hookedArbiter.GetFighter(hit.InstigatorId);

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

        int count;
        float speedMin, speedMax, sizeScale, lifeMin, lifeMax, flashSize;
        if (isSpecial || hit.IsDeathBlow)
        {
            count = 135; speedMin = 26f; speedMax = 62f; sizeScale = 1.15f; lifeMin = 0.75f; lifeMax = 1.45f; flashSize = 6.2f;
        }
        else if (isHeavy || isCrit)
        {
            count = 95; speedMin = 22f; speedMax = 52f; sizeScale = 1.05f; lifeMin = 0.65f; lifeMax = 1.25f; flashSize = 4.8f;
        }
        else if (isBlocked)
        {
            count = 42; speedMin = 16f; speedMax = 38f; sizeScale = 0.82f; lifeMin = 0.45f; lifeMax = 0.90f; flashSize = 3.0f;
        }
        else
        {
            count = 65; speedMin = 20f; speedMax = 44f; sizeScale = 0.95f; lifeMin = 0.55f; lifeMax = 1.05f; flashSize = 3.6f;
        }

        // Apply launcher fx_spark_tier scaling (1=Balanced, 2=Cinematic V10 welding-spark shower)
        float tierCountMult = (tier >= 2) ? 1.65f : 0.85f;
        float tierSizeMult  = (tier >= 2) ? 1.10f : 0.92f;
        float tierSpeedMult = (tier >= 2) ? 1.18f : 0.95f;
        float tierLifeMult  = (tier >= 2) ? 1.18f : 0.95f;
        count = Mathf.Max(12, Mathf.RoundToInt(count * tierCountMult));
        sizeScale *= tierSizeMult;
        speedMin *= tierSpeedMult;
        speedMax *= tierSpeedMult;
        lifeMin *= tierLifeMult;
        lifeMax *= tierLifeMult;
        flashSize *= (tier >= 2) ? 1.25f : 0.90f;

        if (_floorPlane != null)
            _floorPlane.position = new Vector3(tPos.x, tPos.y + 0.15f, tPos.z);

        var ep = new ParticleSystem.EmitParams();
        ep.applyShapeToPosition = false;
        for (int i = 0; i < count; i++)
        {
            // Wide diagonal welding-spark arc biased away from impact + bouncing down onto the arena floor
            Vector3 rnd = UnityEngine.Random.onUnitSphere;
            Vector3 velDir = (rnd * 0.92f + awayDir * 0.55f + Vector3.up * 0.42f).normalized;
            ep.position = hitPos + UnityEngine.Random.insideUnitSphere * 0.65f;
            ep.velocity = velDir * UnityEngine.Random.Range(speedMin, speedMax);
            ep.startLifetime = UnityEngine.Random.Range(lifeMin, lifeMax);
            // Razor-thin sparks (0.14..0.28) so Stretch mode renders crisp fiery filaments instead of thick pale sticks
            ep.startSize = UnityEngine.Random.Range(0.14f, 0.28f) * sizeScale;
            ep.startColor = isBlocked ? new Color(0.28f, 0.72f, 1.0f, 1f) : Color.white;
            _sparksPs.Emit(ep, 1);
        }

        if (_flashPs != null)
        {
            var fp = new ParticleSystem.EmitParams();
            fp.position = hitPos;
            fp.startSize = flashSize;
            fp.startColor = isBlocked ? new Color(0.55f, 0.85f, 1.0f, 0.9f) : new Color(1.0f, 0.54f, 0.08f, 0.95f);
            _flashPs.Emit(fp, 1);
        }
    }
}

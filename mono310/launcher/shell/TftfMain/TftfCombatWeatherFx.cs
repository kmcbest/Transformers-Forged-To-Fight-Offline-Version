// Pure-code Acid Rain combat weather VFX + attachable Acid Corrosion Metal-Smoke DoT FX.
// No external prefabs or textures required.
// Layers:
//   Weather (after Acid Storm SP3):
//     1. AcidRain_Far          - dense slanted liquid rain streaks (mid/far)
//     2. AcidRain_Near         - foreground rain streaks (depth)
//     3. AcidRain_GroundSplash - expanding water ripples on arena floor
//     4. AcidRain_GroundDrops  - tiny water droplets bouncing up off the arena floor
//   Attachable Bot Acid Corrosion DoT (for Mixmaster / SG Optimus / Acid Rain victims):
//     5. AcidCorrode_Smoke_P0/P1  - sizzling pale yellow-green corrosive metal smoke rising off torso/chest bone
//     6. AcidCorrode_Sizzle_P0/P1 - tiny bubbling/dripping acid beads around corroded armor
using UnityEngine;

public sealed class TftfCombatWeatherFx : MonoBehaviour
{
    private static TftfCombatWeatherFx _instance;

    private ParticleSystem _farRain;
    private ParticleSystem _nearRain;
    private ParticleSystem _groundSplash;
    private ParticleSystem _groundDrops;

    private ParticleSystem[] _acidSmoke = new ParticleSystem[2];
    private ParticleSystem[] _acidSizzle = new ParticleSystem[2];

    private Transform _farRoot;
    private Transform _nearRoot;
    private Transform _groundRoot;
    private Transform _groundDropsRoot;
    private Transform[] _acidRoot = new Transform[2];

    private PlayerController[] _cachedFighter = new PlayerController[2];
    private Transform[] _cachedTorsoBone = new Transform[2];
    private bool[] _acidCorrodeRequested = new bool[2];

    private bool _emitting;
    private bool _cutscenePaused;
    private float _endTime;
    private int _rainOwnerIndex = -1;
    private int _lastLayer = -1;

    public static bool IsAcidRainActive => _instance != null && _instance._emitting && !_instance._cutscenePaused;

    public static int RainOwnerIndex => _instance != null && _instance._emitting ? _instance._rainOwnerIndex : -1;

    private static TftfCombatWeatherFx EnsureInstance()
    {
        if (_instance != null) return _instance;
        var go = new GameObject("TftfCombatWeatherFx");
        DontDestroyOnLoad(go);
        _instance = go.AddComponent<TftfCombatWeatherFx>();
        return _instance;
    }

    public static void StartAcidRain(float durationSec = 15f, int ownerIndex = -1)
    {
        var fx = EnsureInstance();
        fx.StartAcidRainInternal(durationSec, ownerIndex);
    }

    public static void SetBotAcidCorrode(int playerIndex, bool active)
    {
        if (playerIndex < 0 || playerIndex > 1) return;
        if (!active && _instance == null) return;
        var fx = EnsureInstance();
        fx.SetBotAcidCorrodeInternal(playerIndex, active);
    }

    public static void SetCutscenePaused(bool paused)
    {
        if (_instance == null) return;
        _instance.SetCutscenePausedInternal(paused);
    }

    public static void StopImmediate()
    {
        if (_instance == null) return;
        _instance.StopImmediateInternal();
    }

    private void Awake()
    {
        BuildSystems();
    }

    // Teardrop rain streak (16x64): rounded denser water bead at bottom (v=0),
    // tapering quickly into a translucent motion-blur trail upward (v=1).
    private static Texture2D CreateRainStreakTex()
    {
        const int w = 16;
        const int h = 64;
        var tex = new Texture2D(w, h, TextureFormat.RGBA32, false);
        tex.wrapMode = TextureWrapMode.Clamp;
        var px = new Color32[w * h];
        float halfW = (w - 1) * 0.5f;
        for (int y = 0; y < h; y++)
        {
            float v = y / (float)(h - 1); // 0 = bottom head, 1 = top tail
            float widthFactor = v < 0.16f
                ? Mathf.Lerp(0.50f, 1.0f, Mathf.Sin((v / 0.16f) * Mathf.PI * 0.5f))
                : Mathf.Lerp(0.88f, 0.28f, Mathf.Pow((v - 0.16f) / 0.84f, 0.7f));
            float yAlpha = v < 0.12f
                ? Mathf.Clamp01(v / 0.07f)
                : Mathf.Pow(1f - (v - 0.12f) / 0.88f, 1.55f) * 0.82f;

            for (int x = 0; x < w; x++)
            {
                float dx = Mathf.Abs(x - halfW) / (halfW * widthFactor);
                float xProfile = dx >= 1f ? 0f : Mathf.Exp(-dx * dx * 2.8f) * (1f - dx);
                float a = Mathf.Clamp01(xProfile * yAlpha * 1.25f);
                float spec = (v >= 0.04f && v <= 0.16f && dx < 0.45f) ? 255f : 235f;
                byte rgb = (byte)Mathf.RoundToInt(spec);
                byte ab = (byte)Mathf.RoundToInt(a * 255f);
                px[y * w + x] = new Color32(rgb, rgb, rgb, ab);
            }
        }
        tex.SetPixels32(px);
        tex.Apply(false, true);
        return tex;
    }

    private static Texture2D CreateRippleTex()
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
                float r = Mathf.Sqrt(dx * dx + dy * dy);
                float a = 0f;
                if (r < 1f)
                {
                    float ring = Mathf.Exp(-Mathf.Pow((r - 0.76f) / 0.11f, 2f));
                    float inner = 0.35f * Mathf.Exp(-Mathf.Pow((r - 0.42f) / 0.12f, 2f));
                    a = Mathf.Clamp01((ring + inner) * Mathf.Clamp01((1f - r) * 5f));
                }
                byte ab = (byte)Mathf.RoundToInt(a * 255f);
                px[y * sz + x] = new Color32(255, 255, 255, ab);
            }
        }
        tex.SetPixels32(px);
        tex.Apply(false, true);
        return tex;
    }

    // Crisp liquid droplet bead (16x16) for ground splashes & sizzling acid droplets
    private static Texture2D CreateDropletTex()
    {
        const int sz = 16;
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
                float r = Mathf.Sqrt(dx * dx + dy * dy);
                float a = r >= 1f ? 0f : Mathf.SmoothStep(1f, 0.25f, r);
                byte ab = (byte)Mathf.RoundToInt(a * 255f);
                px[y * sz + x] = new Color32(255, 255, 255, ab);
            }
        }
        tex.SetPixels32(px);
        tex.Apply(false, true);
        return tex;
    }

    // Soft multi-lobe cloud puff texture (32x32) for sizzling corrosive metal smoke
    private static Texture2D CreateSmokePuffTex()
    {
        const int sz = 32;
        var tex = new Texture2D(sz, sz, TextureFormat.RGBA32, false);
        tex.wrapMode = TextureWrapMode.Clamp;
        var px = new Color32[sz * sz];
        float half = (sz - 1) * 0.5f;
        // 4 overlapping soft lobes to look like an organic smoke wisp rather than a plain circle
        Vector2[] lobes =
        {
            new Vector2( 0.00f,  0.00f),
            new Vector2(-0.24f,  0.14f),
            new Vector2( 0.22f,  0.10f),
            new Vector2( 0.04f, -0.22f)
        };
        float[] weights = { 0.85f, 0.55f, 0.55f, 0.50f };
        for (int y = 0; y < sz; y++)
        {
            for (int x = 0; x < sz; x++)
            {
                float nx = (x - half) / half;
                float ny = (y - half) / half;
                float rOuter = Mathf.Sqrt(nx * nx + ny * ny);
                float acc = 0f;
                if (rOuter < 1f)
                {
                    for (int k = 0; k < lobes.Length; k++)
                    {
                        float dx = nx - lobes[k].x;
                        float dy = ny - lobes[k].y;
                        acc += weights[k] * Mathf.Exp(-(dx * dx + dy * dy) * 4.2f);
                    }
                    float edge = Mathf.Clamp01((1f - rOuter) * 3.0f);
                    acc = Mathf.Clamp01(acc * 0.65f * edge);
                }
                byte ab = (byte)Mathf.RoundToInt(acc * 255f);
                px[y * sz + x] = new Color32(255, 255, 255, ab);
            }
        }
        tex.SetPixels32(px);
        tex.Apply(false, true);
        return tex;
    }

    private static Material CreateParticleMaterial(string name, Texture2D tex)
    {
        Shader sh = ShaderFallback.Find("Particles/Alpha Blended");
        if (sh == null) sh = ShaderFallback.Find("Legacy Shaders/Particles/Alpha Blended");
        if (sh == null) sh = ShaderFallback.Find("Particles/Additive");
        if (sh == null) sh = ShaderFallback.Find("EBG/UI/AdditiveColored");
        var mat = new Material(sh);
        mat.name = name;
        mat.mainTexture = tex;
        // Exact 0.5 in Unity Particles/Alpha Blended = 1.0x multiplier, preventing bloom glow-out
        if (mat.HasProperty("_TintColor")) mat.SetColor("_TintColor", new Color(0.5f, 0.5f, 0.5f, 0.5f));
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", Color.white);
        return mat;
    }

    private ParticleSystem CreateRainLayer(
        string name,
        Material mat,
        int maxParticles,
        float rate,
        float minSize,
        float maxSize,
        float minLife,
        float maxLife,
        float minFallSpeed,
        float maxFallSpeed,
        float minWindX,
        float maxWindX,
        Vector3 boxScale,
        Color colorMin,
        Color colorMax,
        float velocityScale,
        float lengthScale,
        out Transform rootTransform)
    {
        var go = new GameObject(name);
        go.transform.SetParent(transform, false);
        rootTransform = go.transform;

        var ps = go.AddComponent<ParticleSystem>();
        ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

        var main = ps.main;
        main.loop = true;
        main.playOnAwake = false;
        main.duration = 10f;
        main.startLifetime = new ParticleSystem.MinMaxCurve(minLife, maxLife);
        main.startSpeed = 0f;
        main.startSize = new ParticleSystem.MinMaxCurve(minSize, maxSize);
        main.startColor = new ParticleSystem.MinMaxGradient(colorMin, colorMax);
        main.simulationSpace = ParticleSystemSimulationSpace.World;
        main.maxParticles = maxParticles;
        main.gravityModifier = 0f;

        var em = ps.emission;
        em.enabled = true;
        em.rateOverTime = rate;

        var shape = ps.shape;
        shape.enabled = true;
        shape.shapeType = ParticleSystemShapeType.Box;
        shape.scale = boxScale;

        var vel = ps.velocityOverLifetime;
        vel.enabled = true;
        vel.space = ParticleSystemSimulationSpace.World;
        vel.x = new ParticleSystem.MinMaxCurve(minWindX, maxWindX);
        vel.y = new ParticleSystem.MinMaxCurve(-maxFallSpeed, -minFallSpeed);
        vel.z = new ParticleSystem.MinMaxCurve(-0.35f, 0.35f);

        var col = ps.colorOverLifetime;
        col.enabled = true;
        var grad = new Gradient();
        grad.SetKeys(
            new GradientColorKey[]
            {
                new GradientColorKey(Color.white, 0f),
                new GradientColorKey(Color.white, 1f)
            },
            new GradientAlphaKey[]
            {
                new GradientAlphaKey(0f, 0f),
                new GradientAlphaKey(1f, 0.08f),
                new GradientAlphaKey(0.92f, 0.86f),
                new GradientAlphaKey(0f, 1f)
            });
        col.color = grad;

        var rend = ps.GetComponent<ParticleSystemRenderer>();
        rend.material = mat;
        rend.renderMode = ParticleSystemRenderMode.Stretch;
        rend.velocityScale = velocityScale;
        rend.lengthScale = lengthScale;
        rend.sortMode = ParticleSystemSortMode.None;
        rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        rend.receiveShadows = false;

        return ps;
    }

    private ParticleSystem CreateGroundSplashLayer(Material mat, out Transform rootTransform)
    {
        var go = new GameObject("AcidRain_GroundSplash");
        go.transform.SetParent(transform, false);
        rootTransform = go.transform;

        var ps = go.AddComponent<ParticleSystem>();
        ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

        var main = ps.main;
        main.loop = true;
        main.playOnAwake = false;
        main.duration = 10f;
        main.startLifetime = new ParticleSystem.MinMaxCurve(0.22f, 0.38f);
        main.startSpeed = 0f;
        main.startSize = new ParticleSystem.MinMaxCurve(0.42f, 0.85f);
        main.startColor = new ParticleSystem.MinMaxGradient(
            new Color(0.32f, 0.78f, 0.18f, 0.55f),
            new Color(0.56f, 0.92f, 0.30f, 0.80f));
        main.simulationSpace = ParticleSystemSimulationSpace.World;
        main.maxParticles = 90;
        main.gravityModifier = 0f;

        var em = ps.emission;
        em.enabled = true;
        em.rateOverTime = 85f;

        var shape = ps.shape;
        shape.enabled = true;
        shape.shapeType = ParticleSystemShapeType.Box;
        shape.scale = new Vector3(24f, 0.05f, 10f);

        var sol = ps.sizeOverLifetime;
        sol.enabled = true;
        sol.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0f, 0.20f),
            new Keyframe(1f, 1.15f)));

        var col = ps.colorOverLifetime;
        col.enabled = true;
        var grad = new Gradient();
        grad.SetKeys(
            new GradientColorKey[]
            {
                new GradientColorKey(Color.white, 0f),
                new GradientColorKey(Color.white, 1f)
            },
            new GradientAlphaKey[]
            {
                new GradientAlphaKey(0f, 0f),
                new GradientAlphaKey(0.95f, 0.14f),
                new GradientAlphaKey(0f, 1f)
            });
        col.color = grad;

        var rend = ps.GetComponent<ParticleSystemRenderer>();
        rend.material = mat;
        rend.renderMode = ParticleSystemRenderMode.HorizontalBillboard;
        rend.sortMode = ParticleSystemSortMode.None;
        rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        rend.receiveShadows = false;

        return ps;
    }

    private ParticleSystem CreateGroundDropsLayer(Material mat, out Transform rootTransform)
    {
        var go = new GameObject("AcidRain_GroundDrops");
        go.transform.SetParent(transform, false);
        rootTransform = go.transform;

        var ps = go.AddComponent<ParticleSystem>();
        ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

        var main = ps.main;
        main.loop = true;
        main.playOnAwake = false;
        main.duration = 10f;
        main.startLifetime = new ParticleSystem.MinMaxCurve(0.20f, 0.34f);
        main.startSpeed = 0f;
        main.startSize = new ParticleSystem.MinMaxCurve(0.06f, 0.11f);
        main.startColor = new ParticleSystem.MinMaxGradient(
            new Color(0.42f, 0.85f, 0.24f, 0.65f),
            new Color(0.68f, 0.96f, 0.45f, 0.88f));
        main.simulationSpace = ParticleSystemSimulationSpace.World;
        main.maxParticles = 100;
        main.gravityModifier = 2.2f;

        var em = ps.emission;
        em.enabled = true;
        em.rateOverTime = 110f;

        var shape = ps.shape;
        shape.enabled = true;
        shape.shapeType = ParticleSystemShapeType.Box;
        shape.scale = new Vector3(22f, 0.05f, 9f);

        var vel = ps.velocityOverLifetime;
        vel.enabled = true;
        vel.space = ParticleSystemSimulationSpace.World;
        vel.x = new ParticleSystem.MinMaxCurve(-1.6f, 1.6f);
        vel.y = new ParticleSystem.MinMaxCurve(2.2f, 4.2f);
        vel.z = new ParticleSystem.MinMaxCurve(-1.2f, 1.2f);

        var sol = ps.sizeOverLifetime;
        sol.enabled = true;
        sol.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0f, 1.0f),
            new Keyframe(1f, 0.30f)));

        var col = ps.colorOverLifetime;
        col.enabled = true;
        var grad = new Gradient();
        grad.SetKeys(
            new GradientColorKey[]
            {
                new GradientColorKey(Color.white, 0f),
                new GradientColorKey(Color.white, 1f)
            },
            new GradientAlphaKey[]
            {
                new GradientAlphaKey(0.95f, 0f),
                new GradientAlphaKey(0.85f, 0.55f),
                new GradientAlphaKey(0f, 1f)
            });
        col.color = grad;

        var rend = ps.GetComponent<ParticleSystemRenderer>();
        rend.material = mat;
        rend.renderMode = ParticleSystemRenderMode.Stretch;
        rend.velocityScale = 0.035f;
        rend.lengthScale = 0.55f;
        rend.sortMode = ParticleSystemSortMode.None;
        rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        rend.receiveShadows = false;

        return ps;
    }

    // Corrosive acid smoke + sizzling droplet DoT pair attached to a fighter's torso
    private void CreateBotAcidCorrodePair(int idx, Material smokeMat, Material dropletMat)
    {
        var rootGo = new GameObject("AcidCorrode_P" + idx);
        rootGo.transform.SetParent(transform, false);
        _acidRoot[idx] = rootGo.transform;

        // 1) Billowing toxic acid-corrosion metal smoke
        var smokeGo = new GameObject("AcidCorrode_Smoke_P" + idx);
        smokeGo.transform.SetParent(rootGo.transform, false);
        var smoke = smokeGo.AddComponent<ParticleSystem>();
        smoke.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

        var sm = smoke.main;
        sm.loop = true;
        sm.playOnAwake = false;
        sm.duration = 5f;
        sm.startLifetime = new ParticleSystem.MinMaxCurve(0.80f, 1.35f);
        sm.startSpeed = new ParticleSystem.MinMaxCurve(0.15f, 0.45f);
        sm.startSize = new ParticleSystem.MinMaxCurve(0.55f, 1.05f);
        sm.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
        sm.startColor = new ParticleSystem.MinMaxGradient(
            new Color(0.52f, 0.84f, 0.28f, 0.46f),
            new Color(0.76f, 0.92f, 0.52f, 0.62f));
        sm.simulationSpace = ParticleSystemSimulationSpace.World;
        sm.maxParticles = 44;
        sm.gravityModifier = 0f;

        var sem = smoke.emission;
        sem.enabled = true;
        sem.rateOverTime = 26f;

        var sshape = smoke.shape;
        sshape.enabled = true;
        sshape.shapeType = ParticleSystemShapeType.Box;
        sshape.scale = new Vector3(1.15f, 1.35f, 0.85f);

        var svel = smoke.velocityOverLifetime;
        svel.enabled = true;
        svel.space = ParticleSystemSimulationSpace.World;
        svel.x = new ParticleSystem.MinMaxCurve(-0.45f, 0.45f);
        svel.y = new ParticleSystem.MinMaxCurve(1.45f, 2.55f);
        svel.z = new ParticleSystem.MinMaxCurve(-0.35f, 0.35f);

        var snoise = smoke.noise;
        snoise.enabled = true;
        snoise.strength = 0.65f;
        snoise.frequency = 0.85f;
        snoise.scrollSpeed = 0.60f;
        snoise.damping = true;
        snoise.octaveCount = 1;

        var srot = smoke.rotationOverLifetime;
        srot.enabled = true;
        srot.z = new ParticleSystem.MinMaxCurve(-0.8f, 0.8f);

        var ssol = smoke.sizeOverLifetime;
        ssol.enabled = true;
        ssol.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0f, 0.50f),
            new Keyframe(0.35f, 1.15f),
            new Keyframe(1f, 1.85f)));

        var scol = smoke.colorOverLifetime;
        scol.enabled = true;
        var sgrad = new Gradient();
        sgrad.SetKeys(
            new GradientColorKey[]
            {
                new GradientColorKey(new Color(0.65f, 1.0f, 0.35f), 0f),
                new GradientColorKey(new Color(0.84f, 0.94f, 0.72f), 0.55f),
                new GradientColorKey(new Color(0.90f, 0.94f, 0.86f), 1f)
            },
            new GradientAlphaKey[]
            {
                new GradientAlphaKey(0f, 0f),
                new GradientAlphaKey(0.95f, 0.16f),
                new GradientAlphaKey(0.65f, 0.60f),
                new GradientAlphaKey(0f, 1f)
            });
        scol.color = sgrad;

        var srend = smoke.GetComponent<ParticleSystemRenderer>();
        srend.material = smokeMat;
        srend.renderMode = ParticleSystemRenderMode.Billboard;
        srend.sortMode = ParticleSystemSortMode.Distance;
        srend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        srend.receiveShadows = false;
        _acidSmoke[idx] = smoke;

        // 2) Sizzling & dripping bright acid beads
        var sizGo = new GameObject("AcidCorrode_Sizzle_P" + idx);
        sizGo.transform.SetParent(rootGo.transform, false);
        var siz = sizGo.AddComponent<ParticleSystem>();
        siz.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

        var zm = siz.main;
        zm.loop = true;
        zm.playOnAwake = false;
        zm.duration = 5f;
        zm.startLifetime = new ParticleSystem.MinMaxCurve(0.38f, 0.68f);
        zm.startSpeed = new ParticleSystem.MinMaxCurve(0.45f, 1.15f);
        zm.startSize = new ParticleSystem.MinMaxCurve(0.065f, 0.13f);
        zm.startColor = new ParticleSystem.MinMaxGradient(
            new Color(0.48f, 0.92f, 0.20f, 0.82f),
            new Color(0.75f, 1.0f, 0.38f, 0.96f));
        zm.simulationSpace = ParticleSystemSimulationSpace.World;
        zm.maxParticles = 32;
        zm.gravityModifier = 0.65f;

        var zem = siz.emission;
        zem.enabled = true;
        zem.rateOverTime = 22f;

        var zshape = siz.shape;
        zshape.enabled = true;
        zshape.shapeType = ParticleSystemShapeType.Box;
        zshape.scale = new Vector3(1.10f, 1.30f, 0.80f);

        var zsol = siz.sizeOverLifetime;
        zsol.enabled = true;
        zsol.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
            new Keyframe(0f, 1.0f),
            new Keyframe(1f, 0.25f)));

        var zcol = siz.colorOverLifetime;
        zcol.enabled = true;
        var zgrad = new Gradient();
        zgrad.SetKeys(
            new GradientColorKey[]
            {
                new GradientColorKey(Color.white, 0f),
                new GradientColorKey(Color.white, 1f)
            },
            new GradientAlphaKey[]
            {
                new GradientAlphaKey(0.95f, 0f),
                new GradientAlphaKey(0.85f, 0.55f),
                new GradientAlphaKey(0f, 1f)
            });
        zcol.color = zgrad;

        var zrend = siz.GetComponent<ParticleSystemRenderer>();
        zrend.material = dropletMat;
        zrend.renderMode = ParticleSystemRenderMode.Billboard;
        zrend.sortMode = ParticleSystemSortMode.Distance;
        zrend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        zrend.receiveShadows = false;
        _acidSizzle[idx] = siz;
    }

    private void BuildSystems()
    {
        var streakMat = CreateParticleMaterial("AcidRain_StreakMat", CreateRainStreakTex());
        var rippleMat = CreateParticleMaterial("AcidRain_RippleMat", CreateRippleTex());
        var dropletMat = CreateParticleMaterial("AcidRain_DropletMat", CreateDropletTex());
        var smokeMat = CreateParticleMaterial("AcidCorrode_SmokeMat", CreateSmokePuffTex());

        _farRain = CreateRainLayer(
            "AcidRain_Far", streakMat,
            maxParticles: 340, rate: 290f,
            minSize: 0.042f, maxSize: 0.068f,
            minLife: 0.62f, maxLife: 0.98f,
            minFallSpeed: 20f, maxFallSpeed: 26f,
            minWindX: -4.2f, maxWindX: -2.8f,
            boxScale: new Vector3(28f, 3.0f, 18f),
            colorMin: new Color(0.34f, 0.80f, 0.20f, 0.48f),
            colorMax: new Color(0.56f, 0.94f, 0.30f, 0.72f),
            velocityScale: 0.036f, lengthScale: 0.90f,
            out _farRoot);

        _nearRain = CreateRainLayer(
            "AcidRain_Near", streakMat,
            maxParticles: 130, rate: 110f,
            minSize: 0.058f, maxSize: 0.092f,
            minLife: 0.42f, maxLife: 0.66f,
            minFallSpeed: 23f, maxFallSpeed: 30f,
            minWindX: -4.8f, maxWindX: -3.2f,
            boxScale: new Vector3(18f, 2.5f, 8f),
            colorMin: new Color(0.42f, 0.86f, 0.24f, 0.55f),
            colorMax: new Color(0.66f, 0.98f, 0.38f, 0.78f),
            velocityScale: 0.040f, lengthScale: 1.05f,
            out _nearRoot);

        _groundSplash = CreateGroundSplashLayer(rippleMat, out _groundRoot);
        _groundDrops = CreateGroundDropsLayer(dropletMat, out _groundDropsRoot);

        CreateBotAcidCorrodePair(0, smokeMat, dropletMat);
        CreateBotAcidCorrodePair(1, smokeMat, dropletMat);
    }

    private static Camera FindCombatCamera()
    {
        Camera cam = Camera.main;
        if (cam != null && cam.isActiveAndEnabled) return cam;
        Camera[] all = Camera.allCameras;
        for (int i = 0; i < all.Length; i++)
        {
            var c = all[i];
            if (c != null && c.isActiveAndEnabled && !c.orthographic) return c;
        }
        return null;
    }

    private static int PickVisibleLayer(Camera cam)
    {
        if (cam == null) return 0;
        int mask = cam.cullingMask;
        if ((mask & 1) != 0) return 0;
        for (int i = 0; i < 32; i++)
        {
            if ((mask & (1 << i)) != 0) return i;
        }
        return 0;
    }

    private void SyncLayer(Camera cam)
    {
        int layer = PickVisibleLayer(cam);
        if (layer == _lastLayer) return;
        _lastLayer = layer;
        if (_farRoot != null) _farRoot.gameObject.layer = layer;
        if (_nearRoot != null) _nearRoot.gameObject.layer = layer;
        if (_groundRoot != null) _groundRoot.gameObject.layer = layer;
        if (_groundDropsRoot != null) _groundDropsRoot.gameObject.layer = layer;
        for (int i = 0; i < 2; i++)
        {
            if (_acidRoot[i] != null) _acidRoot[i].gameObject.layer = layer;
            if (_acidSmoke[i] != null) _acidSmoke[i].gameObject.layer = layer;
            if (_acidSizzle[i] != null) _acidSizzle[i].gameObject.layer = layer;
        }
    }

    // Resolve the fighter's torso bone (UpperChest -> Chest -> Spine) just like MoveEditor AttachmentHelper
    private Transform GetTorsoBone(int idx, PlayerController pc)
    {
        if (_cachedFighter[idx] == pc) return _cachedTorsoBone[idx];
        _cachedFighter[idx] = pc;
        Transform bone = null;
        try
        {
            Animator anim = pc.Animator;
            if (anim != null && anim.isHuman)
            {
                bone = anim.GetBoneTransform(HumanBodyBones.UpperChest);
                if (bone == null) bone = anim.GetBoneTransform(HumanBodyBones.Chest);
                if (bone == null) bone = anim.GetBoneTransform(HumanBodyBones.Spine);
            }
        }
        catch { }
        _cachedTorsoBone[idx] = bone;
        return bone;
    }

    private void UpdateWeatherPositions(Camera cam)
    {
        PlayerController f0 = BattleArbiter.IsInitialized ? BattleArbiter.Instance.GetFighter(0) : null;
        PlayerController f1 = BattleArbiter.IsInitialized ? BattleArbiter.Instance.GetFighter(1) : null;

        Vector3 center = Vector3.zero;
        float groundY = 0f;
        if (f0 != null && f1 != null)
        {
            center = (f0.transform.position + f1.transform.position) * 0.5f;
            groundY = Mathf.Min(f0.transform.position.y, f1.transform.position.y);
        }
        else if (f0 != null)
        {
            center = f0.transform.position;
            groundY = f0.transform.position.y;
        }
        else if (cam != null)
        {
            center = cam.transform.position + cam.transform.forward * 12f;
            groundY = 0f;
        }

        if (_farRoot != null)
        {
            _farRoot.position = new Vector3(center.x + 2.0f, groundY + 13.5f, center.z + 1.5f);
            _farRoot.rotation = Quaternion.identity;
        }

        if (_nearRoot != null && cam != null)
        {
            _nearRoot.position = cam.transform.position + cam.transform.forward * 7.5f + Vector3.up * 7.5f;
            _nearRoot.rotation = Quaternion.identity;
        }

        if (_groundRoot != null)
        {
            _groundRoot.position = new Vector3(center.x, groundY + 0.06f, center.z);
            _groundRoot.rotation = Quaternion.identity;
        }

        if (_groundDropsRoot != null)
        {
            _groundDropsRoot.position = new Vector3(center.x, groundY + 0.10f, center.z);
            _groundDropsRoot.rotation = Quaternion.identity;
        }
    }

    private void UpdateAcidCorrodePositions(Camera cam)
    {
        Vector3 towardCam = cam != null ? -cam.transform.forward * 0.30f : Vector3.zero;
        for (int i = 0; i < 2; i++)
        {
            PlayerController pc = BattleArbiter.IsInitialized ? BattleArbiter.Instance.GetFighter(i) : null;
            bool alive = pc != null && pc.gameObject.activeInHierarchy && !pc.IsDead &&
                         (pc.Attributes == null || pc.Attributes.Health > 0f);
            bool want = alive && !_cutscenePaused && _acidCorrodeRequested[i];

            var smoke = _acidSmoke[i];
            var siz = _acidSizzle[i];
            var root = _acidRoot[i];
            if (smoke == null || siz == null || root == null) continue;

            if (want)
            {
                Transform bone = GetTorsoBone(i, pc);
                Vector3 pos = bone != null ? bone.position : pc.Center;
                root.position = pos + towardCam;
                root.rotation = Quaternion.identity;
                if (!smoke.isEmitting) smoke.Play(true);
                if (!siz.isEmitting) siz.Play(true);
            }
            else
            {
                if (smoke.isEmitting) smoke.Stop(true, ParticleSystemStopBehavior.StopEmitting);
                if (siz.isEmitting) siz.Stop(true, ParticleSystemStopBehavior.StopEmitting);
            }
        }
    }

    private void StartAcidRainInternal(float durationSec, int ownerIndex)
    {
        if (durationSec <= 0f) durationSec = 15f;
        _endTime = Time.time + durationSec;
        _emitting = true;
        _cutscenePaused = false;
        _rainOwnerIndex = ownerIndex;

        Camera cam = FindCombatCamera();
        SyncLayer(cam);
        UpdateWeatherPositions(cam);

        if (_farRain != null && !_farRain.isPlaying)
        {
            _farRain.Clear(true);
            _farRain.Simulate(0.55f, true, true);
            _farRain.Play(true);
        }
        if (_nearRain != null && !_nearRain.isPlaying)
        {
            _nearRain.Clear(true);
            _nearRain.Simulate(0.40f, true, true);
            _nearRain.Play(true);
        }
        if (_groundSplash != null && !_groundSplash.isPlaying)
        {
            _groundSplash.Play(true);
        }
        if (_groundDrops != null && !_groundDrops.isPlaying)
        {
            _groundDrops.Play(true);
        }
        Debug.Log("[ACID_RAIN] Started acid rain weather VFX for " + durationSec.ToString("0.0") + "s (owner=" + ownerIndex + ")");
    }

    private void SetBotAcidCorrodeInternal(int idx, bool active)
    {
        _acidCorrodeRequested[idx] = active;
        if (active)
        {
            Camera cam = FindCombatCamera();
            SyncLayer(cam);
            UpdateAcidCorrodePositions(cam);
        }
        else
        {
            if (_acidSmoke[idx] != null && _acidSmoke[idx].isEmitting)
                _acidSmoke[idx].Stop(true, ParticleSystemStopBehavior.StopEmitting);
            if (_acidSizzle[idx] != null && _acidSizzle[idx].isEmitting)
                _acidSizzle[idx].Stop(true, ParticleSystemStopBehavior.StopEmitting);
        }
    }

    private void SetCutscenePausedInternal(bool paused)
    {
        if (_cutscenePaused == paused) return;
        _cutscenePaused = paused;
        if (paused)
        {
            if (_farRain != null) _farRain.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            if (_nearRain != null) _nearRain.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            if (_groundSplash != null) _groundSplash.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            if (_groundDrops != null) _groundDrops.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            for (int i = 0; i < 2; i++)
            {
                if (_acidSmoke[i] != null) _acidSmoke[i].Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
                if (_acidSizzle[i] != null) _acidSizzle[i].Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            }
        }
        else
        {
            Camera cam = FindCombatCamera();
            SyncLayer(cam);
            if (_emitting && Time.time < _endTime)
            {
                UpdateWeatherPositions(cam);
                if (_farRain != null) { _farRain.Simulate(0.45f, true, true); _farRain.Play(true); }
                if (_nearRain != null) { _nearRain.Simulate(0.35f, true, true); _nearRain.Play(true); }
                if (_groundSplash != null) _groundSplash.Play(true);
                if (_groundDrops != null) _groundDrops.Play(true);
            }
            UpdateAcidCorrodePositions(cam);
        }
    }

    private void StopWeatherEmittingGracefully()
    {
        _emitting = false;
        _rainOwnerIndex = -1;
        if (_farRain != null) _farRain.Stop(true, ParticleSystemStopBehavior.StopEmitting);
        if (_nearRain != null) _nearRain.Stop(true, ParticleSystemStopBehavior.StopEmitting);
        if (_groundSplash != null) _groundSplash.Stop(true, ParticleSystemStopBehavior.StopEmitting);
        if (_groundDrops != null) _groundDrops.Stop(true, ParticleSystemStopBehavior.StopEmitting);
    }

    private void StopImmediateInternal()
    {
        _emitting = false;
        _cutscenePaused = false;
        _endTime = 0f;
        _rainOwnerIndex = -1;
        _cachedFighter[0] = null;
        _cachedFighter[1] = null;
        _cachedTorsoBone[0] = null;
        _cachedTorsoBone[1] = null;
        _acidCorrodeRequested[0] = false;
        _acidCorrodeRequested[1] = false;
        if (_farRain != null) _farRain.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        if (_nearRain != null) _nearRain.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        if (_groundSplash != null) _groundSplash.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        if (_groundDrops != null) _groundDrops.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        for (int i = 0; i < 2; i++)
        {
            if (_acidSmoke[i] != null) _acidSmoke[i].Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            if (_acidSizzle[i] != null) _acidSizzle[i].Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        }
    }

    private void LateUpdate()
    {
        if (!BattleArbiter.IsInitialized || BattleArbiter.Instance == null)
        {
            if (_emitting || _acidCorrodeRequested[0] || _acidCorrodeRequested[1] ||
                (_farRain != null && _farRain.IsAlive(true)))
            {
                StopImmediateInternal();
            }
            return;
        }

        if (_emitting && Time.time >= _endTime)
        {
            StopWeatherEmittingGracefully();
        }

        if (_cutscenePaused) return;

        bool anyAcid = _acidCorrodeRequested[0] || _acidCorrodeRequested[1];
        if (!_emitting && !anyAcid) return;

        Camera cam = FindCombatCamera();
        if (cam == null) return;
        SyncLayer(cam);

        if (_emitting)
        {
            UpdateWeatherPositions(cam);
        }
        if (anyAcid)
        {
            UpdateAcidCorrodePositions(cam);
        }
    }
}

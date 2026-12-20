// Engine-native winter snow VFX for Base & Quest Map scenes.
// Auto-enabled in northern winter months (Dec / Jan / Feb); tracks GameboardManager's active 3D camera
// (both BaseCamera and QuestCamera) in World space with two depth layers (fine mid/far + soft near bokeh).
using System;
using Quests.Presentation;
using UnityEngine;

public sealed class TftfBaseSnowFx : MonoBehaviour
{
    private static TftfBaseSnowFx _instance;
    private ParticleSystem _farSnow;
    private ParticleSystem _nearSnow;
    private Transform _farRoot;
    private Transform _nearRoot;
    private Camera _lastCam;
    private bool _active;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void AutoInit()
    {
        if (_instance != null) return;
        int month = DateTime.Now.Month;
        bool isWinter = (month == 12 || month == 1 || month == 2);
        if (!isWinter) return;

        var go = new GameObject("TftfBaseSnowFx");
        DontDestroyOnLoad(go);
        _instance = go.AddComponent<TftfBaseSnowFx>();
    }

    private void Awake()
    {
        BuildSnowSystems();
    }

    private static Texture2D CreateSnowflakeTex()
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
                float d2 = dx * dx + dy * dy;
                float a = d2 >= 1f ? 0f : Mathf.Exp(-d2 * 3.4f) * Mathf.Clamp01(1f - Mathf.Sqrt(d2));
                // Smooth radial snow dot: bright soft center, feathered edge
                a = Mathf.Clamp01(a * 1.45f);
                byte b = (byte)Mathf.RoundToInt(a * 255f);
                px[y * sz + x] = new Color32(255, 255, 255, b);
            }
        }
        tex.SetPixels32(px);
        tex.Apply(false, true);
        return tex;
    }

    private static Material CreateSnowMaterial(Texture2D tex)
    {
        Shader sh = ShaderFallback.Find("Particles/Alpha Blended");
        if (sh == null) sh = ShaderFallback.Find("Legacy Shaders/Particles/Alpha Blended");
        if (sh == null) sh = ShaderFallback.Find("Particles/Additive");
        if (sh == null) sh = ShaderFallback.Find("EBG/UI/AdditiveColored");
        var mat = new Material(sh);
        mat.name = "TftfBaseSnow_Mat";
        mat.mainTexture = tex;
        if (mat.HasProperty("_TintColor")) mat.SetColor("_TintColor", new Color(0.92f, 0.96f, 1.0f, 0.85f));
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", new Color(0.92f, 0.96f, 1.0f, 0.85f));
        return mat;
    }

    private ParticleSystem CreateSnowLayer(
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
        Vector3 boxScale,
        float minAlpha,
        float maxAlpha,
        float noiseStrength,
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
        main.startSpeed = new ParticleSystem.MinMaxCurve(0.05f, 0.25f);
        main.startSize = new ParticleSystem.MinMaxCurve(minSize, maxSize);
        main.startColor = new ParticleSystem.MinMaxGradient(
            new Color(0.86f, 0.93f, 1.0f, minAlpha),
            new Color(1.0f, 1.0f, 1.0f, maxAlpha));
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
        vel.x = new ParticleSystem.MinMaxCurve(-0.45f, 0.15f);
        vel.y = new ParticleSystem.MinMaxCurve(-maxFallSpeed, -minFallSpeed);
        vel.z = new ParticleSystem.MinMaxCurve(-0.20f, 0.20f);

        var noise = ps.noise;
        noise.enabled = true;
        noise.strength = noiseStrength;
        noise.frequency = 0.35f;
        noise.scrollSpeed = 0.25f;
        noise.damping = true;
        noise.octaveCount = 1;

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
                new GradientAlphaKey(1f, 0.14f),
                new GradientAlphaKey(1f, 0.82f),
                new GradientAlphaKey(0f, 1f)
            });
        col.color = grad;

        var rend = ps.GetComponent<ParticleSystemRenderer>();
        rend.material = mat;
        rend.renderMode = ParticleSystemRenderMode.Billboard;
        rend.sortMode = ParticleSystemSortMode.Distance;
        rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        rend.receiveShadows = false;

        return ps;
    }

    private void BuildSnowSystems()
    {
        var tex = CreateSnowflakeTex();
        var mat = CreateSnowMaterial(tex);

        // Layer 1: fine mid/far snow across the whole 3D board view
        _farSnow = CreateSnowLayer(
            "SnowLayer_Far", mat,
            maxParticles: 240, rate: 36f,
            minSize: 0.14f, maxSize: 0.34f,
            minLife: 5.5f, maxLife: 8.5f,
            minFallSpeed: 0.9f, maxFallSpeed: 1.7f,
            boxScale: new Vector3(28f, 8f, 24f),
            minAlpha: 0.55f, maxAlpha: 0.88f,
            noiseStrength: 0.65f,
            out _farRoot);

        // Layer 2: larger soft foreground bokeh flakes near camera
        _nearSnow = CreateSnowLayer(
            "SnowLayer_Near", mat,
            maxParticles: 48, rate: 7.5f,
            minSize: 0.34f, maxSize: 0.64f,
            minLife: 3.8f, maxLife: 5.5f,
            minFallSpeed: 1.2f, maxFallSpeed: 2.1f,
            boxScale: new Vector3(14f, 5f, 10f),
            minAlpha: 0.38f, maxAlpha: 0.72f,
            noiseStrength: 0.85f,
            out _nearRoot);

        SetSnowActive(false, null);
    }

    private static int PickVisibleLayer(Camera cam)
    {
        if (cam == null) return 0;
        int mask = cam.cullingMask;
        if ((mask & 1) != 0) return 0; // Default layer
        for (int i = 0; i < 32; i++)
        {
            if ((mask & (1 << i)) != 0) return i;
        }
        return 0;
    }

    private void UpdateEmitterPositions(Camera cam)
    {
        if (cam == null) return;
        Vector3 pos = cam.transform.position;
        Vector3 fwd = cam.transform.forward;
        Vector3 up = Vector3.up;

        // Place emitter volumes ahead & slightly above the camera so snow fills the entire frustum
        _farRoot.position = pos + fwd * 15f + up * 6.5f;
        _farRoot.rotation = Quaternion.identity;

        _nearRoot.position = pos + fwd * 7.5f + up * 3.8f;
        _nearRoot.rotation = Quaternion.identity;
    }

    private void SetSnowActive(bool on, Camera cam)
    {
        if (on && cam != null)
        {
            int layer = PickVisibleLayer(cam);
            _farRoot.gameObject.layer = layer;
            _nearRoot.gameObject.layer = layer;
            UpdateEmitterPositions(cam);

            if (!_active || cam != _lastCam)
            {
                _farSnow.Clear(true);
                _nearSnow.Clear(true);
                // Pre-warm so snow is already drifting in mid-air on frame 1
                _farSnow.Simulate(3.0f, true, true);
                _nearSnow.Simulate(2.2f, true, true);
                _farSnow.Play(true);
                _nearSnow.Play(true);
            }
            _active = true;
            _lastCam = cam;
        }
        else
        {
            if (_active)
            {
                _farSnow.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
                _nearSnow.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
                _active = false;
                _lastCam = null;
            }
        }
    }

    private void LateUpdate()
    {
        var gm = GameboardManager.Instance;
        if (gm == null || !gm.IsActiveBoardEnabled())
        {
            if (_active) SetSnowActive(false, null);
            return;
        }

        // Never snow during combat
        if (BattleArbiter.Instance != null)
        {
            if (_active) SetSnowActive(false, null);
            return;
        }

        Camera cam = gm.GetActiveBoardCamera();
        if (cam == null || !cam.isActiveAndEnabled)
        {
            if (_active) SetSnowActive(false, null);
            return;
        }

        if (!_active || cam != _lastCam)
        {
            SetSnowActive(true, cam);
        }
        else
        {
            UpdateEmitterPositions(cam);
        }
    }
}

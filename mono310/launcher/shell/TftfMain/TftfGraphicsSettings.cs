// Runtime graphics, frame-rate, render-scale, MSAA, bloom, and hit-spark tier controller
// driven by <persistentDataPath>/tftf/launcher_settings.json (works in both Museum & Progression).
using System;
using System.IO;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.SceneManagement;

public sealed class TftfGraphicsSettings : MonoBehaviour
{
    private static TftfGraphicsSettings _instance;
    private static DateTime _lastMtimeUtc = DateTime.MinValue;
    private static bool _loaded;

    private static bool _enablePresets = true;
    private static int _targetFps = 60;
    private static int _fxSparkTier = 1;
    private static int _renderScale = 85;
    private static int _msaa = 1;
    private static int _shadows = 4;
    private static int _postfx = 2;
    private static int _filtering = 2;
    private static int _glow = 0;

    private static int _nativeWidth;
    private static int _nativeHeight;
    private static int _appliedScale = -1;
    private static readonly float _stockBloomAmount = TftfBloom.Amount;

    private float _nextEnforceTime;
    private float _fastLoadUntilTime;

    public static bool PresetsEnabled
    {
        get { EnsureLoaded(); return _enablePresets; }
    }

    // 0 = Soft Stock, 1 = Balanced (default), 2 = Cinematic V10
    public static int SparkTier
    {
        get
        {
            EnsureLoaded();
            if (!_enablePresets) return 0;
            return Mathf.Clamp(_fxSparkTier, 0, 2);
        }
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void AutoInit()
    {
        if (_instance != null) return;
        var go = new GameObject("TftfGraphicsSettings");
        DontDestroyOnLoad(go);
        _instance = go.AddComponent<TftfGraphicsSettings>();
    }

    private void Awake()
    {
        CaptureNativeResolution();
        EnsureLoaded();
        // Keep loading coroutines running at full speed during cold boot before applying a low FPS cap (e.g. 30 FPS).
        _fastLoadUntilTime = Time.realtimeSinceStartup + 15.0f;
        ApplyAll(forceResolution: true);
        SceneManager.sceneLoaded += OnSceneLoaded;
    }

    private void OnDestroy()
    {
        SceneManager.sceneLoaded -= OnSceneLoaded;
    }

    private void OnApplicationFocus(bool hasFocus)
    {
        if (hasFocus)
        {
            EnsureLoaded();
            ApplyFrameRateAndCameras();
        }
    }

    private void OnSceneLoaded(Scene scene, LoadSceneMode mode)
    {
        EnsureLoaded();
        _fastLoadUntilTime = Mathf.Max(_fastLoadUntilTime, Time.realtimeSinceStartup + 3.0f);
        ApplyAll(forceResolution: false);
    }

    private bool IsFastLoadBoostActive()
    {
        if (Time.realtimeSinceStartup < _fastLoadUntilTime) return true;
        if (WindowManager.Instance != null && WindowManager.Instance.IsLoadingScreenOpen()) return true;
        return false;
    }

    private int GetEffectiveTargetFps()
    {
        if (!_enablePresets || _targetFps <= 0) return -1;
        if (_targetFps < 60 && IsFastLoadBoostActive()) return 120;
        return _targetFps;
    }

    private void Update()
    {
        float now = Time.realtimeSinceStartup;
        if (now < _nextEnforceTime) return;
        _nextEnforceTime = now + 0.5f;

        int effFps = GetEffectiveTargetFps();
        if (effFps > 0 && Application.targetFrameRate != effFps)
        {
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = effFps;
        }
        if (_enablePresets && Time.maximumDeltaTime < 0.1f)
        {
            Time.maximumDeltaTime = 0.1f;
        }
    }

    private static void CaptureNativeResolution()
    {
        if (_nativeWidth > 0 && _nativeHeight > 0) return;
        int w = Screen.currentResolution.width;
        int h = Screen.currentResolution.height;
        if (Screen.width > w) w = Screen.width;
        if (Screen.height > h) h = Screen.height;
        // Keep landscape orientation matching Screen.width >= Screen.height
        if (Screen.width >= Screen.height && w < h)
        {
            int tmp = w; w = h; h = tmp;
        }
        _nativeWidth = Mathf.Max(640, w);
        _nativeHeight = Mathf.Max(360, h);
    }

    public static void EnsureLoaded()
    {
        try
        {
            string path = Path.Combine(Path.Combine(Application.persistentDataPath, "tftf"), "launcher_settings.json");
            if (!File.Exists(path))
            {
                _loaded = true;
                return;
            }
            DateTime mtime = File.GetLastWriteTimeUtc(path);
            if (_loaded && mtime == _lastMtimeUtc) return;
            _lastMtimeUtc = mtime;
            _loaded = true;

            string json = File.ReadAllText(path);
            _enablePresets = ReadBool(json, "enable_graphics_presets", true);
            _targetFps = ReadInt(json, "target_fps", 60);
            _fxSparkTier = ReadInt(json, "fx_spark_tier", 1);
            _renderScale = ReadInt(json, "graphics_render_scale", 85);
            _msaa = ReadInt(json, "graphics_msaa", 1);
            _shadows = ReadInt(json, "graphics_shadows", 4);
            _postfx = ReadInt(json, "graphics_postfx", 2);
            _filtering = ReadInt(json, "graphics_filtering", 2);
            _glow = ReadInt(json, "graphics_glow", 0);

            Debug.Log("[GFX_SETTINGS] loaded: enabled=" + _enablePresets +
                " fps=" + _targetFps +
                " sparkTier=" + _fxSparkTier +
                " scale=" + _renderScale +
                " msaa=" + _msaa +
                " shadows=" + _shadows +
                " postfx=" + _postfx +
                " glow=" + _glow +
                " filter=" + _filtering);
        }
        catch (Exception ex)
        {
            Debug.LogWarning("[GFX_SETTINGS] failed to read launcher_settings.json: " + ex.Message);
        }
    }

    private static bool ReadBool(string json, string key, bool fallback)
    {
        var m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*(true|false)", RegexOptions.IgnoreCase);
        if (!m.Success) return fallback;
        return string.Equals(m.Groups[1].Value, "true", StringComparison.OrdinalIgnoreCase);
    }

    private static int ReadInt(string json, string key, int fallback)
    {
        var m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*(-?[0-9]+)");
        if (!m.Success) return fallback;
        int val;
        return int.TryParse(m.Groups[1].Value, out val) ? val : fallback;
    }

    private static void ApplyAll(bool forceResolution)
    {
        if (!_enablePresets)
        {
            TftfBloom.Amount = _stockBloomAmount;
            return;
        }

        // 1. Target FPS & maximumDeltaTime floor (prevents 60Hz Simulation from slowing down at 30 FPS)
        if (Time.maximumDeltaTime < 0.1f)
            Time.maximumDeltaTime = 0.1f;
        int effFps = (_instance != null) ? _instance.GetEffectiveTargetFps() : _targetFps;
        if (effFps > 0)
        {
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = effFps;
        }

        // 2. Render Resolution Scale (0 = Stock, 50/75/85/100)
        if (_renderScale >= 50 && _renderScale <= 100 && (forceResolution || _appliedScale != _renderScale))
        {
            CaptureNativeResolution();
            int tw = Mathf.Max(640, Mathf.RoundToInt(_nativeWidth * (_renderScale / 100f)) & ~1);
            int th = Mathf.Max(360, Mathf.RoundToInt(_nativeHeight * (_renderScale / 100f)) & ~1);
            if (Screen.width != tw || Screen.height != th)
            {
                Screen.SetResolution(tw, th, true);
                Debug.Log("[GFX_SETTINGS] SetResolution " + tw + "x" + th + " (" + _renderScale + "% of " + _nativeWidth + "x" + _nativeHeight + ")");
            }
            _appliedScale = _renderScale;
        }

        // 3. MSAA (0=Stock, 1=Off, 2=2x, 4=4x, 8=8x)
        if (_msaa == 1)
            QualitySettings.antiAliasing = 0;
        else if (_msaa == 2 || _msaa == 4 || _msaa == 8)
            QualitySettings.antiAliasing = _msaa;

        // 4. Shadows (0=Stock, 1=Disable, 2=HardOnly/Low, 3=All/Medium, 4=All/High)
        if (_shadows == 1)
        {
            QualitySettings.shadows = ShadowQuality.Disable;
        }
        else if (_shadows == 2)
        {
            QualitySettings.shadows = ShadowQuality.HardOnly;
            QualitySettings.shadowResolution = ShadowResolution.Low;
        }
        else if (_shadows == 3)
        {
            QualitySettings.shadows = ShadowQuality.All;
            QualitySettings.shadowResolution = ShadowResolution.Medium;
        }
        else if (_shadows >= 4)
        {
            QualitySettings.shadows = ShadowQuality.All;
            QualitySettings.shadowResolution = ShadowResolution.High;
        }

        // 5. Texture Anisotropic Filtering (0=Stock, 1=Enable, 2=ForceEnable)
        if (_filtering == 1)
            QualitySettings.anisotropicFiltering = AnisotropicFiltering.Enable;
        else if (_filtering >= 2)
            QualitySettings.anisotropicFiltering = AnisotropicFiltering.ForceEnable;

        // 6. PostFX & Bloom/Glow intensity
        if (_postfx == 1)
        {
            TftfBloom.Amount = 0f;
        }
        else
        {
            switch (_glow)
            {
                case 1:  TftfBloom.Amount = 0.35f; break;
                case 2:  TftfBloom.Amount = 0.62f; break;
                case 3:  TftfBloom.Amount = 0.85f; break;
                default: TftfBloom.Amount = _stockBloomAmount; break;
            }
        }

        ApplyFrameRateAndCameras();
    }

    private static void ApplyFrameRateAndCameras()
    {
        if (!_enablePresets) return;
        if (Time.maximumDeltaTime < 0.1f)
            Time.maximumDeltaTime = 0.1f;
        int effFps = (_instance != null) ? _instance.GetEffectiveTargetFps() : _targetFps;
        if (effFps > 0)
        {
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = effFps;
        }
        if (_msaa >= 1)
        {
            bool allow = (_msaa >= 2);
            Camera[] cams = Camera.allCameras;
            for (int i = 0; i < cams.Length; i++)
            {
                if (cams[i] != null) cams[i].allowMSAA = allow;
            }
        }
    }
}

// Runtime graphics/render-pipeline profile for low-end mobile GPUs (e.g. ARM Mali-G57 MP1/MC2).
// Controlled by tftf/launcher_settings.json "render_mode":
//   0 = Auto (Forward on low-end Mali/PowerVR/entry GPUs, Deferred on mid/high Android GPUs)
//   1 = High (Force Deferred + PostFX + LOD 2100)
//   2 = Fast (Force Forward + LOD 1500 + no GPU particles/destruction/aniso)
using System;
using System.IO;
using System.Text.RegularExpressions;
using UnityEngine;

public static class TftfGraphicsProfile
{
    static bool _inited;
    static int _renderMode;
    static bool _isLowEndGpu;
    static bool _useForwardMode;
    static bool _disable10BitRT;

    public static bool UseForwardMode
    {
        get { EnsureInit(); return _useForwardMode; }
    }

    public static bool Disable10BitRT
    {
        get { EnsureInit(); return _disable10BitRT; }
    }

    public static int RenderMode
    {
        get { EnsureInit(); return _renderMode; }
    }

    static void EnsureInit()
    {
        if (_inited) return;
        _inited = true;

        _renderMode = ReadRenderMode();
        string gpu = SystemInfo.graphicsDeviceName ?? "";
        _isLowEndGpu = DetectLowEndGpu(gpu);

        if (Application.platform == RuntimePlatform.Android)
        {
            if (_renderMode == 2) _useForwardMode = true;
            else if (_renderMode == 1) _useForwardMode = false;
            else _useForwardMode = _isLowEndGpu;
            _disable10BitRT = _isLowEndGpu;
        }
        else
        {
            _useForwardMode = true;
            _disable10BitRT = false;
        }

        Debug.Log(string.Format(
            "[TFTF] gfxProfile renderMode={0} gpu='{1}' lowEnd={2} useForward={3} disable10BitRT={4}",
            _renderMode, gpu, _isLowEndGpu, _useForwardMode, _disable10BitRT));
    }

    static bool DetectLowEndGpu(string gpu)
    {
        if (string.IsNullOrEmpty(gpu)) return false;
        // Entry-level Valhall / Bifrost / Midgard Mali GPUs (single/dual-core narrow DDR bandwidth
        // where 4-MRT Deferred + 10-bit Normal RT + multi-pass PostFX stalls or corrupts FBOs).
        if (ContainsCI(gpu, "Mali-G57") ||
            ContainsCI(gpu, "Mali-G52") ||
            ContainsCI(gpu, "Mali-G51") ||
            ContainsCI(gpu, "Mali-G31") ||
            ContainsCI(gpu, "Mali-T") ||
            ContainsCI(gpu, "Mali-400") ||
            ContainsCI(gpu, "Mali-450") ||
            ContainsCI(gpu, "PowerVR GE8") ||
            ContainsCI(gpu, "Rogue GE8") ||
            ContainsCI(gpu, "Adreno (TM) 50"))
        {
            return true;
        }
        return false;
    }

    static bool ContainsCI(string haystack, string needle)
    {
        return haystack.IndexOf(needle, StringComparison.OrdinalIgnoreCase) >= 0;
    }

    static int ReadRenderMode()
    {
        try
        {
            string dir = Path.Combine(Application.persistentDataPath, "tftf");
            string cfgPath = Path.Combine(dir, "launcher_settings.json");
            if (!File.Exists(cfgPath)) return 0;
            string json = File.ReadAllText(cfgPath, System.Text.Encoding.UTF8);
            var m = Regex.Match(json, "\"render_mode\"\\s*:\\s*(\\d+)");
            int val;
            if (m.Success && int.TryParse(m.Groups[1].Value, out val) && val >= 0 && val <= 2)
                return val;
        }
        catch { }
        return 0;
    }
}

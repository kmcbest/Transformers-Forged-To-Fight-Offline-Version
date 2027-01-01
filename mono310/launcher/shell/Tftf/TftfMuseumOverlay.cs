// Newly authored. Museum Edition read-only AssetBundle overlay layer.
// When TFTF_EDITION == "museum", overlays modified vanilla bundles, combiner maps, moves.assetbundle,
// and 28 Museum-exclusive bots from <tftf>/museum_overlay/ without touching vanilla 9.2.0 WAD.
// When TFTF_EDITION == "progression", every method is an instant no-op so progression loads 100% vanilla assets.
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

public static class TftfMuseumOverlay
{
    public static bool IsActive { get; private set; }
    public static bool HasBundles { get { return _files.Count > 0; } }
    public static string OverlayDir { get; private set; }

    static readonly Dictionary<string, string> _files = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    static readonly Dictionary<string, string> _rawFiles = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    static readonly Dictionary<string, string> _customStrings = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    static readonly Dictionary<string, string> _customStringsEn = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    static readonly Dictionary<string, string> _zhToEn = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    static readonly Dictionary<string, AssetBundle> _loaded = new Dictionary<string, AssetBundle>(StringComparer.OrdinalIgnoreCase);

    static readonly HashSet<string> _sharedArenaBundles = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
    {
        "chicago_merged", "hongkong_merged", "karnak_merged", "mine_merged", "rust_merged", "character_anim_procedural", "moves"
    };

    public static void Init(string tftfRoot, string edition)
    {
        _files.Clear();
        _rawFiles.Clear();
        _customStrings.Clear();
        _customStringsEn.Clear();
        _zhToEn.Clear();
        LoadCustomStrings(Path.Combine(tftfRoot, "Server/data/museum_custom_strings.txt"), _customStrings, false);
        LoadCustomStrings(Path.Combine(tftfRoot, "Server/data/museum_custom_strings_en.txt"), _customStringsEn, false);
        LoadCustomStrings(Path.Combine(tftfRoot, "Server/data/i18n_zh_to_en.tsv"), _zhToEn, true);
        IsActive = string.Equals(edition, TftfProfileManager.EditionMuseum, StringComparison.OrdinalIgnoreCase);
        string dir = Path.Combine(tftfRoot, "museum_overlay");
        if (!Directory.Exists(dir))
        {
            string envDir = Environment.GetEnvironmentVariable("TFTF_MUSEUM_OVERLAY_DIR");
            if (!string.IsNullOrEmpty(envDir) && Directory.Exists(envDir)) dir = envDir;
        }
        OverlayDir = dir;
        if (!Directory.Exists(dir))
        {
            Debug.Log("[TFTF] museum overlay directory not present: " + dir);
            return;
        }
        if (!IsActive)
        {
            // Progression keeps 100% vanilla bots/moves/portraits, but still mounts the 3 shared
            // verified-good arena bundles (chicago/hongkong/rust) so SanitizeArenaMap never falls back to Karnak.
            foreach (string path in Directory.GetFiles(dir, "*.assetbundle", SearchOption.TopDirectoryOnly))
            {
                string stem = Path.GetFileNameWithoutExtension(path);
                if (!string.IsNullOrEmpty(stem) && _sharedArenaBundles.Contains(stem))
                    _files[stem] = path;
            }
            Debug.Log("[TFTF] museum overlay disabled (edition=" + (edition ?? "null") + "), shared arenas mounted=" + _files.Count);
            return;
        }
        foreach (string path in Directory.GetFiles(dir, "*.assetbundle", SearchOption.TopDirectoryOnly))
        {
            string stem = Path.GetFileNameWithoutExtension(path);
            if (!string.IsNullOrEmpty(stem)) _files[stem] = path;
        }
        IndexPortraitsDir(Path.Combine(dir, "portraits"));
        IndexPortraitsDir(dir);
        Debug.Log("[TFTF] museum overlay active: dir=" + dir + " bundles=" + _files.Count + " raw=" + _rawFiles.Count);
    }

    static void IndexPortraitsDir(string dir)
    {
        if (!Directory.Exists(dir)) return;
        foreach (string ext in new[] { "*.png", "*.jpg" })
        {
            foreach (string path in Directory.GetFiles(dir, ext, SearchOption.TopDirectoryOnly))
            {
                string stem = Path.GetFileNameWithoutExtension(path);
                if (!string.IsNullOrEmpty(stem) && !_rawFiles.ContainsKey(stem))
                    _rawFiles[stem] = path;
            }
        }
    }

    static void LoadCustomStrings(string path, Dictionary<string, string> target, bool unescapeNewlines)
    {
        if (!File.Exists(path)) return;
        try
        {
            foreach (string raw in File.ReadAllLines(path))
            {
                int tab = raw.IndexOf('\t');
                if (tab <= 0 || tab >= raw.Length - 1) continue;
                string k = raw.Substring(0, tab).Trim();
                string v = raw.Substring(tab + 1).Trim();
                if (unescapeNewlines)
                {
                    k = k.Replace("\\n", "\n");
                    v = v.Replace("\\n", "\n");
                }
                if (k.Length > 0 && v.Length > 0) target[k] = v;
            }
            Debug.Log("[TFTF] loaded loc table " + Path.GetFileName(path) + ": " + target.Count);
        }
        catch (Exception e) { Debug.LogWarning("[TFTF] custom strings load failed (" + Path.GetFileName(path) + "): " + e.Message); }
    }

    public static bool IsChinese()
    {
        try
        {
            string lang = EB.Localizer.Current.ToString();
            return !string.IsNullOrEmpty(lang) && lang.IndexOf("Chinese", StringComparison.OrdinalIgnoreCase) >= 0;
        }
        catch
        {
            return true;
        }
    }

    const string TriggerSubtitlePrefix = "ID_UI_STAT_ATTRIBUTE_TRIGGER_SUBTITLE_";

    public static string TryLocalize(string id)
    {
        if (string.IsNullOrEmpty(id)) return null;
        bool isZh = IsChinese();
        Dictionary<string, string> table = isZh ? _customStrings : _customStringsEn;
        string val;
        if (table.Count > 0 && table.TryGetValue(id, out val)) return val;
        if (table.Count > 0 && id.StartsWith("ID_SPECIAL_ATTACK_", StringComparison.OrdinalIgnoreCase))
        {
            int lastUs = id.LastIndexOf('_');
            if (lastUs > 18)
            {
                string tail = id.Substring(lastUs);
                string stem = id.Substring(0, lastUs);
                int prevUs = stem.LastIndexOf('_');
                if (prevUs > 18 && table.TryGetValue(stem.Substring(0, prevUs) + tail, out val))
                    return val;
            }
        }
        if (id.StartsWith(TriggerSubtitlePrefix, StringComparison.Ordinal))
        {
            string sub = id.Substring(TriggerSubtitlePrefix.Length);
            if (!string.IsNullOrEmpty(sub))
            {
                if (!isZh && _zhToEn.Count > 0)
                {
                    if (_zhToEn.TryGetValue(sub, out val)) return val;
                    string trimmed = sub.Trim();
                    if (trimmed.Length != sub.Length && _zhToEn.TryGetValue(trimmed, out val)) return val;
                }
                return sub;
            }
        }
        if (!id.StartsWith("ID_", StringComparison.Ordinal))
        {
            bool hasNonAscii = false;
            for (int i = 0; i < id.Length; i++)
            {
                if (id[i] > 127) { hasNonAscii = true; break; }
            }
            if (hasNonAscii)
            {
                if (!isZh && _zhToEn.Count > 0)
                {
                    if (_zhToEn.TryGetValue(id, out val)) return val;
                    string trimmed = id.Trim();
                    if (trimmed.Length != id.Length && _zhToEn.TryGetValue(trimmed, out val)) return val;
                }
                return id;
            }
        }
        return null;
    }

    public static string LocalizeStoryTitle(string title)
    {
        if (string.IsNullOrEmpty(title)) return title;
        if (!IsChinese())
        {
            string en = TryLocalize(title);
            return !string.IsNullOrEmpty(en) ? en : title;
        }
        switch (title)
        {
            case "Bludgeon's Ambush": return "雷震伏击战";
            case "Resource Scanners": return "资源扫描仪";
            case "Bludgeon's Reckoning": return "雷震的清算";
            case "Starscream's Device": return "红蜘蛛的装置";
            case "Motormaster's Reckoning": return "汽车大师的清算";
            default: return title;
        }
    }

    public static void FitPosterAspect(UITexture tex)
    {
        if (tex == null || tex.mainTexture == null || tex.width <= 0 || tex.height <= 0) return;
        float texAspect = (float)tex.mainTexture.width / (float)tex.mainTexture.height;
        float boxAspect = (float)tex.width / (float)tex.height;
        if (texAspect > boxAspect * 1.15f)
        {
            float frac = Mathf.Clamp((boxAspect / texAspect) * 1.45f, 0.42f, 1f);
            float xOff = Mathf.Clamp(0.04f, 0f, 1f - frac);
            tex.uvRect = new Rect(xOff, 0f, frac, 1f);
        }
        else
        {
            tex.uvRect = new Rect(0f, 0f, 1f, 1f);
        }
    }

    public static string TryGetQuestTileIcon(string qid)
    {
        if (!IsActive || string.IsNullOrEmpty(qid)) return null;
        switch (qid)
        {
            case "1.1.1": return "questboard/portrait_arrival_quest";
            case "1.1.2": return "questboard/portrait_karmasix_quest";
            case "1.1.3": return "questboard/portrait_menasor_quest";
            case "1.1.4": return "questboard/portrait_supreme_optimus_quest";
            case "1.1.5": return "portraits/portrait_matrix_war_small";
            case "1.1.6": return "questboard/portrait_fembots_quest";
            case "1.1.7": return "portraits/portrait_picnic_small";
            default: return null;
        }
    }

    public static string TryResolveRawFile(string relativeFilePath)
    {
        if (string.IsNullOrEmpty(relativeFilePath)) return null;
        if (IsActive && _rawFiles.Count > 0)
        {
            string stem = Path.GetFileNameWithoutExtension(relativeFilePath);
            string full;
            if (!string.IsNullOrEmpty(stem) && _rawFiles.TryGetValue(stem, out full) && File.Exists(full))
                return full;
        }
        // Fallback for custom raw ODR textures extracted into persistentDataPath/odr/ (e.g. Act posters, redeemer icons)
        try
        {
            string rel = relativeFilePath.TrimStart('/', '\\');
            string odrBase = Path.Combine(Application.persistentDataPath, "odr");
            string direct = Path.Combine(odrBase, rel);
            if (File.Exists(direct)) return direct;
            if (!Path.HasExtension(direct))
            {
                string jpg = direct + ".jpg";
                if (File.Exists(jpg)) return jpg;
                string png = direct + ".png";
                if (File.Exists(png)) return png;
            }
        }
        catch { }
        return null;
    }

    public static string MovesBundlePath()
    {
        string path;
        return _files.TryGetValue("moves", out path) && File.Exists(path) ? path : null;
    }

    static AssetBundle LoadCached(string stem)
    {
        AssetBundle ab;
        if (_loaded.TryGetValue(stem, out ab) && ab != null) return ab;
        string fullPath;
        if (!_files.TryGetValue(stem, out fullPath) || !File.Exists(fullPath)) return null;
        try
        {
            ab = AssetBundle.LoadFromFile(fullPath);
            if (ab != null)
            {
                TftfResources.FixMaterialShaders(ab);
                _loaded[stem] = ab;
                Debug.Log("[TFTF] museum overlay loaded: " + stem);
            }
            return ab;
        }
        catch (Exception e)
        {
            Debug.LogWarning("[TFTF] museum overlay load failed for " + stem + ": " + e.Message);
            return null;
        }
    }

    public static AssetBundle TryLoadExistingEntry(string entryFileName)
    {
        if (_files.Count == 0 || string.IsNullOrEmpty(entryFileName)) return null;
        string file = Path.GetFileName(entryFileName);
        if (string.IsNullOrEmpty(file) || !file.EndsWith(".assetbundle", StringComparison.OrdinalIgnoreCase)) return null;
        string stem = Path.GetFileNameWithoutExtension(file);
        if (string.Equals(stem, "moves", StringComparison.OrdinalIgnoreCase)) return null;
        return _files.ContainsKey(stem) ? LoadCached(stem) : null;
    }

    static string MatchOverlayStem(string seg)
    {
        if (string.IsNullOrEmpty(seg) || string.Equals(seg, "moves", StringComparison.OrdinalIgnoreCase)) return null;
        if (_files.ContainsKey(seg)) return seg;
        foreach (string suf in new[] { "_lw", "_hw", "_ui", "_lod0", "_lod1" })
        {
            if (seg.EndsWith(suf, StringComparison.OrdinalIgnoreCase) && seg.Length > suf.Length)
            {
                string trimmed = seg.Substring(0, seg.Length - suf.Length);
                if (_files.ContainsKey(trimmed)) return trimmed;
            }
        }
        return null;
    }

    public static AssetBundle TryLoadByAssetPath(string normalizedPath, out string bundleId)
    {
        bundleId = null;
        if (_files.Count == 0 || string.IsNullOrEmpty(normalizedPath)) return null;
        string[] segs = normalizedPath.Split('/');
        for (int i = segs.Length - 1; i >= 0; i--)
        {
            string stem = MatchOverlayStem(segs[i]);
            if (stem != null)
            {
                AssetBundle ab = LoadCached(stem);
                if (ab != null)
                {
                    bundleId = stem + ".assetbundle";
                    return ab;
                }
            }
        }
        return null;
    }
}

// Newly authored. Manages dual-edition (Museum / Progression) and multi-profile save slots under <appRoot>/profiles/
// and renders the interactive 3-second countdown startup selector on PC/desktop builds before TftfServer.Start().
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;

[Serializable]
public class TftfActiveProfile
{
    public string profile_id = "museum";
    public string edition = "museum";
    public string display_name = "纪念版 · 赛博博物馆";
    public bool auto_launch = false;
}

public class TftfSlotInfo
{
    public string id;
    public string displayName;
    public string dirPath;
}

public static class TftfProfileManager
{
    public const string EditionMuseum = "museum";
    public const string EditionProgression = "progression";
    public const string MuseumLabel = "纪念版 · 赛博博物馆";
    public const string ProgressionLabel = "成长版 · 打怪升级PVP";

    public static string ProfilesRoot(string appRoot)
    {
        return Path.Combine(appRoot, "profiles");
    }

    public static string ActiveProfileFile(string appRoot)
    {
        return Path.Combine(ProfilesRoot(appRoot), "active_profile.json");
    }

    public static string ProfileDir(string appRoot, string profileId)
    {
        string safe = string.IsNullOrEmpty(profileId) ? "museum" : profileId;
        return Path.Combine(ProfilesRoot(appRoot), safe);
    }

    public static void MigrateLegacySavesIfNeeded(string appRoot)
    {
        try
        {
            string profilesRoot = ProfilesRoot(appRoot);
            Directory.CreateDirectory(profilesRoot);
            Directory.CreateDirectory(ProfileDir(appRoot, "museum"));

            string legacyLogs = Path.Combine(appRoot, "Server", "logs");
            string progMain = ProfileDir(appRoot, "prog_main");
            if (!Directory.Exists(progMain))
            {
                Directory.CreateDirectory(progMain);
                WriteSlotName(progMain, "主号");
                if (Directory.Exists(legacyLogs))
                {
                    int copied = 0;
                    foreach (string src in Directory.GetFiles(legacyLogs, ".fakeserver*", SearchOption.TopDirectoryOnly))
                    {
                        string dst = Path.Combine(progMain, Path.GetFileName(src));
                        if (!File.Exists(dst))
                        {
                            File.Copy(src, dst, false);
                            copied++;
                        }
                    }
                    if (copied > 0)
                        Debug.Log("[TFTF] Migrated " + copied + " legacy save files from Server/logs -> profiles/prog_main");
                }
            }
            else if (!File.Exists(Path.Combine(progMain, "slot_name.txt")))
            {
                WriteSlotName(progMain, "主号");
            }
        }
        catch (Exception e)
        {
            Debug.LogWarning("[TFTF] MigrateLegacySavesIfNeeded failed: " + e.Message);
        }
    }

    public static TftfActiveProfile ReadActiveProfile(string appRoot)
    {
        string path = ActiveProfileFile(appRoot);
        if (File.Exists(path))
        {
            try
            {
                string raw = File.ReadAllText(path, Encoding.UTF8);
                var parsed = JsonUtility.FromJson<TftfActiveProfile>(raw);
                if (parsed != null && !string.IsNullOrEmpty(parsed.profile_id))
                {
                    if (parsed.edition != EditionMuseum && parsed.edition != EditionProgression)
                        parsed.edition = parsed.profile_id == "museum" ? EditionMuseum : EditionProgression;
                    if (string.IsNullOrEmpty(parsed.display_name))
                        parsed.display_name = parsed.edition == EditionMuseum ? MuseumLabel : ReadSlotName(ProfileDir(appRoot, parsed.profile_id), parsed.profile_id);
                    return parsed;
                }
            }
            catch (Exception e)
            {
                Debug.LogWarning("[TFTF] Failed to parse active_profile.json: " + e.Message);
            }
        }
        // First launch default: 纪念版 · 赛博博物馆
        return new TftfActiveProfile
        {
            profile_id = "museum",
            edition = EditionMuseum,
            display_name = MuseumLabel,
            auto_launch = false
        };
    }

    public static void SaveActiveProfile(string appRoot, TftfActiveProfile profile)
    {
        if (profile == null) return;
        if (Environment.GetEnvironmentVariable("TFTF_EXTERNAL_SERVER") == "1") return;
        try
        {
            Directory.CreateDirectory(ProfilesRoot(appRoot));
            Directory.CreateDirectory(ProfileDir(appRoot, profile.profile_id));
            string json = JsonUtility.ToJson(profile, true);
            File.WriteAllText(ActiveProfileFile(appRoot), json, Encoding.UTF8);
        }
        catch (Exception e)
        {
            Debug.LogWarning("[TFTF] SaveActiveProfile skipped: " + e.Message);
        }
    }

    public static List<TftfSlotInfo> ListProgressionSlots(string appRoot)
    {
        MigrateLegacySavesIfNeeded(appRoot);
        var list = new List<TftfSlotInfo>();
        string root = ProfilesRoot(appRoot);
        if (!Directory.Exists(root)) return list;
        string[] dirs = Directory.GetDirectories(root, "prog_*", SearchOption.TopDirectoryOnly);
        Array.Sort(dirs, StringComparer.OrdinalIgnoreCase);
        // Ensure prog_main is always first
        foreach (string d in dirs)
        {
            string id = Path.GetFileName(d);
            if (id == "prog_main")
            {
                list.Add(new TftfSlotInfo { id = id, displayName = ReadSlotName(d, "主号"), dirPath = d });
            }
        }
        foreach (string d in dirs)
        {
            string id = Path.GetFileName(d);
            if (id == "prog_main") continue;
            list.Add(new TftfSlotInfo { id = id, displayName = ReadSlotName(d, id), dirPath = d });
        }
        return list;
    }

    public static TftfSlotInfo CreateProgressionSlot(string appRoot)
    {
        string root = ProfilesRoot(appRoot);
        Directory.CreateDirectory(root);
        for (int i = 1; i <= 99; i++)
        {
            string id = "prog_alt_" + i.ToString("D2");
            string dir = Path.Combine(root, id);
            if (!Directory.Exists(dir))
            {
                Directory.CreateDirectory(dir);
                string label = "小号 " + i;
                WriteSlotName(dir, label);
                return new TftfSlotInfo { id = id, displayName = label, dirPath = dir };
            }
        }
        return null;
    }

    public static void RenameProgressionSlot(string appRoot, string slotId, string newName)
    {
        if (string.IsNullOrEmpty(slotId) || string.IsNullOrEmpty(newName)) return;
        string dir = ProfileDir(appRoot, slotId);
        if (!Directory.Exists(dir)) return;
        WriteSlotName(dir, newName.Trim());
    }

    public static void DeleteProgressionSlot(string appRoot, string slotId)
    {
        if (string.IsNullOrEmpty(slotId) || slotId == "prog_main" || slotId == "museum") return;
        string dir = ProfileDir(appRoot, slotId);
        if (Directory.Exists(dir)) Directory.Delete(dir, true);
    }

    static string ReadSlotName(string slotDir, string fallback)
    {
        string f = Path.Combine(slotDir, "slot_name.txt");
        if (File.Exists(f))
        {
            string s = File.ReadAllText(f, Encoding.UTF8).Trim();
            if (!string.IsNullOrEmpty(s)) return s;
        }
        return fallback;
    }

    static void WriteSlotName(string slotDir, string name)
    {
        File.WriteAllText(Path.Combine(slotDir, "slot_name.txt"), name ?? "", Encoding.UTF8);
    }
}

public class TftfProfileMenu : MonoBehaviour
{
    public bool Done { get; private set; }

    string _appRoot;
    TftfActiveProfile _lastProfile;
    List<TftfSlotInfo> _slots;
    const float CountdownTotal = 5.0f;
    float _countdown = CountdownTotal;
    bool _countdownActive = true;
    bool _firstFrameDrawn = false;
    string _renamingSlotId;
    string _renameDraft = "";
    string _confirmDeleteSlotId;
    Vector2 _slotScroll;

    Font _uiFont;
    Texture2D _bgTex;
    Texture2D _cardTex;
    Texture2D _museumBtnTex;
    Texture2D _progBtnTex;
    Texture2D _subBtnTex;
    Texture2D _dangerBtnTex;
    Texture2D _barBgTex;
    Texture2D _barFillTex;

    public static IEnumerator ShowAndWait(string appRoot)
    {
        if (Application.isBatchMode || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("TFTF_AUTOTEST_SCENARIO")))
        {
            var def = TftfProfileManager.ReadActiveProfile(appRoot);
            TftfProfileManager.SaveActiveProfile(appRoot, def);
            yield break;
        }
        var go = new GameObject("TftfProfileMenu");
        var menu = go.AddComponent<TftfProfileMenu>();
        menu.Init(appRoot);
        while (!menu.Done) yield return null;
        Destroy(go);
    }

    void Init(string appRoot)
    {
        _appRoot = appRoot;
        _lastProfile = TftfProfileManager.ReadActiveProfile(appRoot);
        _slots = TftfProfileManager.ListProgressionSlots(appRoot);
        _countdown = CountdownTotal;
        _countdownActive = true;
        _firstFrameDrawn = false;
    }

    void Update()
    {
        if (Done || !_countdownActive || !_firstFrameDrawn) return;
        _countdown -= Mathf.Min(Time.unscaledDeltaTime, 0.1f);
        if (_countdown <= 0f)
        {
            LaunchProfile(_lastProfile.profile_id, _lastProfile.edition, _lastProfile.display_name);
        }
    }

    void LaunchProfile(string profileId, string edition, string displayName)
    {
        if (Done) return;
        var p = new TftfActiveProfile
        {
            profile_id = profileId,
            edition = edition,
            display_name = displayName,
            auto_launch = false
        };
        TftfProfileManager.SaveActiveProfile(_appRoot, p);
        Debug.Log("[TFTF] ProfileMenu selected: id=" + p.profile_id + " edition=" + p.edition + " name=" + p.display_name);
        Done = true;
    }

    static Texture2D MakeTex(Color c)
    {
        var t = new Texture2D(1, 1, TextureFormat.RGBA32, false);
        t.SetPixel(0, 0, c);
        t.Apply();
        return t;
    }

    void EnsureResources()
    {
        if (_bgTex != null) return;
        _bgTex = MakeTex(new Color(0.05f, 0.07f, 0.11f, 0.98f));
        _cardTex = MakeTex(new Color(0.10f, 0.14f, 0.21f, 0.96f));
        _museumBtnTex = MakeTex(new Color(0.14f, 0.42f, 0.72f, 1f));
        _progBtnTex = MakeTex(new Color(0.16f, 0.56f, 0.36f, 1f));
        _subBtnTex = MakeTex(new Color(0.20f, 0.25f, 0.34f, 1f));
        _dangerBtnTex = MakeTex(new Color(0.68f, 0.20f, 0.20f, 1f));
        _barBgTex = MakeTex(new Color(0.15f, 0.18f, 0.24f, 1f));
        _barFillTex = MakeTex(new Color(0.28f, 0.72f, 0.96f, 1f));
        try
        {
            _uiFont = Font.CreateDynamicFontFromOSFont(new[] { "Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Arial" }, 18);
        }
        catch
        {
            _uiFont = null;
        }
    }

    void OnDestroy()
    {
        if (_bgTex != null) Destroy(_bgTex);
        if (_cardTex != null) Destroy(_cardTex);
        if (_museumBtnTex != null) Destroy(_museumBtnTex);
        if (_progBtnTex != null) Destroy(_progBtnTex);
        if (_subBtnTex != null) Destroy(_subBtnTex);
        if (_dangerBtnTex != null) Destroy(_dangerBtnTex);
        if (_barBgTex != null) Destroy(_barBgTex);
        if (_barFillTex != null) Destroy(_barFillTex);
    }

    void OnGUI()
    {
        if (Done) return;
        EnsureResources();
        _firstFrameDrawn = true;

        var prevFont = GUI.skin.font;
        if (_uiFont != null) GUI.skin.font = _uiFont;

        float sw = Screen.width;
        float sh = Screen.height;
        GUI.DrawTexture(new Rect(0, 0, sw, sh), _bgTex);

        float panelW = Mathf.Min(820f, sw - 48f);
        float panelH = Mathf.Min(620f, sh - 48f);
        float px = (sw - panelW) * 0.5f;
        float py = (sh - panelH) * 0.5f;
        GUI.DrawTexture(new Rect(px, py, panelW, panelH), _cardTex);

        var titleStyle = new GUIStyle(GUI.skin.label) { fontSize = 26, fontStyle = FontStyle.Bold, alignment = TextAnchor.MiddleCenter };
        titleStyle.normal.textColor = Color.white;
        var subStyle = new GUIStyle(GUI.skin.label) { fontSize = 15, alignment = TextAnchor.MiddleCenter };
        subStyle.normal.textColor = new Color(0.74f, 0.82f, 0.92f);
        var sectionStyle = new GUIStyle(GUI.skin.label) { fontSize = 16, fontStyle = FontStyle.Bold, alignment = TextAnchor.MiddleLeft };
        sectionStyle.normal.textColor = new Color(0.92f, 0.95f, 1f);
        var hintStyle = new GUIStyle(GUI.skin.label) { fontSize = 13, alignment = TextAnchor.MiddleLeft };
        hintStyle.normal.textColor = new Color(0.68f, 0.76f, 0.86f);

        var museumBtnStyle = new GUIStyle(GUI.skin.button) { fontSize = 20, fontStyle = FontStyle.Bold };
        museumBtnStyle.normal.background = _museumBtnTex;
        museumBtnStyle.hover.background = _museumBtnTex;
        museumBtnStyle.normal.textColor = Color.white;
        museumBtnStyle.hover.textColor = Color.white;

        var progBtnStyle = new GUIStyle(GUI.skin.button) { fontSize = 16, fontStyle = FontStyle.Bold };
        progBtnStyle.normal.background = _progBtnTex;
        progBtnStyle.hover.background = _progBtnTex;
        progBtnStyle.normal.textColor = Color.white;
        progBtnStyle.hover.textColor = Color.white;

        var subBtnStyle = new GUIStyle(GUI.skin.button) { fontSize = 14 };
        subBtnStyle.normal.background = _subBtnTex;
        subBtnStyle.hover.background = _subBtnTex;
        subBtnStyle.normal.textColor = Color.white;
        subBtnStyle.hover.textColor = Color.white;

        var dangerBtnStyle = new GUIStyle(GUI.skin.button) { fontSize = 14, fontStyle = FontStyle.Bold };
        dangerBtnStyle.normal.background = _dangerBtnTex;
        dangerBtnStyle.hover.background = _dangerBtnTex;
        dangerBtnStyle.normal.textColor = Color.white;
        dangerBtnStyle.hover.textColor = Color.white;

        GUILayout.BeginArea(new Rect(px + 28f, py + 22f, panelW - 56f, panelH - 44f));

        GUILayout.Label("TRANSFORMERS: FORGED TO FIGHT", titleStyle);
        GUILayout.Space(4f);
        GUILayout.Label("单包双版本启动选单（独立存档隔离）", subStyle);
        GUILayout.Space(12f);

        // Countdown banner
        string defaultTitle = _lastProfile.edition == TftfProfileManager.EditionMuseum
            ? TftfProfileManager.MuseumLabel
            : TftfProfileManager.ProgressionLabel + " · " + _lastProfile.display_name;

        GUILayout.BeginHorizontal();
        if (_countdownActive)
        {
            int sec = Mathf.Max(1, Mathf.CeilToInt(_countdown));
            GUILayout.Label("将在 " + sec + " 秒后自动进入上次选项：【" + defaultTitle + "】", sectionStyle, GUILayout.Height(30f));
            if (GUILayout.Button("暂停倒计时", subBtnStyle, GUILayout.Width(116f), GUILayout.Height(30f)))
            {
                _countdownActive = false;
            }
        }
        else
        {
            GUILayout.Label("自动倒计时已暂停，请选择要进入的版本或小号：", sectionStyle, GUILayout.Height(30f));
        }
        GUILayout.EndHorizontal();

        // Progress bar for 3s countdown
        Rect barRect = GUILayoutUtility.GetRect(panelW - 56f, 6f);
        GUI.DrawTexture(barRect, _barBgTex);
        if (_countdownActive)
        {
            float frac = Mathf.Clamp01(_countdown / CountdownTotal);
            GUI.DrawTexture(new Rect(barRect.x, barRect.y, barRect.width * frac, barRect.height), _barFillTex);
        }

        GUILayout.Space(18f);

        // Edition A: Museum
        GUILayout.Label("模式一（首次启动默认）", hintStyle);
        GUILayout.Space(4f);
        if (GUILayout.Button(TftfProfileManager.MuseumLabel + "   [全人物满配 · 纯离线 · 实验田]", museumBtnStyle, GUILayout.Height(56f)))
        {
            _countdownActive = false;
            LaunchProfile("museum", TftfProfileManager.EditionMuseum, TftfProfileManager.MuseumLabel);
        }

        GUILayout.Space(20f);

        // Edition B: Progression + multi-profile slots
        GUILayout.BeginHorizontal();
        GUILayout.Label(TftfProfileManager.ProgressionLabel + "（多小号独立存档）", sectionStyle, GUILayout.Height(32f));
        GUILayout.FlexibleSpace();
        if (GUILayout.Button("+ 新建小号", subBtnStyle, GUILayout.Width(110f), GUILayout.Height(32f)))
        {
            _countdownActive = false;
            var created = TftfProfileManager.CreateProgressionSlot(_appRoot);
            if (created != null) _slots = TftfProfileManager.ListProgressionSlots(_appRoot);
        }
        GUILayout.EndHorizontal();
        GUILayout.Space(6f);

        _slotScroll = GUILayout.BeginScrollView(_slotScroll, GUILayout.Height(panelH - 310f));
        for (int i = 0; i < _slots.Count; i++)
        {
            var slot = _slots[i];
            bool isLast = _lastProfile.edition == TftfProfileManager.EditionProgression && _lastProfile.profile_id == slot.id;
            GUILayout.BeginHorizontal();

            if (_renamingSlotId == slot.id)
            {
                _renameDraft = GUILayout.TextField(_renameDraft, 24, GUILayout.Height(38f));
                if (GUILayout.Button("保存", progBtnStyle, GUILayout.Width(72f), GUILayout.Height(38f)))
                {
                    _countdownActive = false;
                    TftfProfileManager.RenameProgressionSlot(_appRoot, slot.id, _renameDraft);
                    _renamingSlotId = null;
                    _slots = TftfProfileManager.ListProgressionSlots(_appRoot);
                }
                if (GUILayout.Button("取消", subBtnStyle, GUILayout.Width(64f), GUILayout.Height(38f)))
                {
                    _renamingSlotId = null;
                }
            }
            else
            {
                string tag = isLast ? "  [上次使用]" : "";
                if (GUILayout.Button("进入 · " + slot.displayName + " (" + slot.id + ")" + tag, progBtnStyle, GUILayout.Height(42f)))
                {
                    _countdownActive = false;
                    LaunchProfile(slot.id, TftfProfileManager.EditionProgression, slot.displayName);
                }
                if (GUILayout.Button("改名", subBtnStyle, GUILayout.Width(64f), GUILayout.Height(42f)))
                {
                    _countdownActive = false;
                    _confirmDeleteSlotId = null;
                    _renamingSlotId = slot.id;
                    _renameDraft = slot.displayName;
                }
                if (slot.id != "prog_main")
                {
                    if (_confirmDeleteSlotId == slot.id)
                    {
                        if (GUILayout.Button("确认删档", dangerBtnStyle, GUILayout.Width(86f), GUILayout.Height(42f)))
                        {
                            _countdownActive = false;
                            TftfProfileManager.DeleteProgressionSlot(_appRoot, slot.id);
                            _confirmDeleteSlotId = null;
                            _slots = TftfProfileManager.ListProgressionSlots(_appRoot);
                        }
                    }
                    else
                    {
                        if (GUILayout.Button("删档", subBtnStyle, GUILayout.Width(64f), GUILayout.Height(42f)))
                        {
                            _countdownActive = false;
                            _confirmDeleteSlotId = slot.id;
                        }
                    }
                }
            }

            GUILayout.EndHorizontal();
            GUILayout.Space(6f);
        }
        GUILayout.EndScrollView();

        GUILayout.FlexibleSpace();
        GUILayout.Label("存档目录: " + TftfProfileManager.ProfilesRoot(_appRoot), hintStyle);

        GUILayout.EndArea();
        GUI.skin.font = prevFont;
    }
}

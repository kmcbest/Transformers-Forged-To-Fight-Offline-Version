// Headless & GUI direct-to-fight Autotest driver for forward-engineering TFTF.
// Compatible with reverse-engineering autotest_scenarios/*.json via tools/run_pc_autotest.py.
// Inactive unless <persistentDataPath>/tftf/autotest.txt exists.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

public class TftfAutotest : MonoBehaviour
{
    private static TftfAutotest _inst;
    public static bool IsActive { get { return _inst != null && _inst._enabled; } }

    private string _cfgPath;
    private string _name = "custom";
    private string _banner = "";
    private bool _guiAutoQuit = false;
    private string _hudPhase = "";
    private string _hudStep = "";
    private bool _hudSplash = false;
    private float _hudCountdown = 0f;
    private Font _hudFont;
    private GUIStyle _hudBoxStyle;
    private GUIStyle _hudTitleStyle;
    private GUIStyle _hudBodyStyle;
    private GUIStyle _hudBarStyle;
    private Texture2D _hudBgTex;
    private Texture2D _hudBarTex;
    private string _p0Bid = "motormaster_gs_voyager2015";
    private string _p1Bid = "optimusprime_cin_tf";
    private float _p0Mana = 3.0f;
    private float _p1Mana = 0.0f;
    private float _p0Hp = 1.0f;
    private float _p1Hp = 1.0f;
    private bool _p0Invincible = true;
    private bool _p1Invincible = true;
    private bool _p1FreezeAi = true;
    private string _p0ScriptRaw = "";
    private string _p1ScriptRaw = "";
    private string _p0InitBuffsRaw = "";
    private string _p1InitBuffsRaw = "";
    private string _expectRaw = "";

    private readonly HashSet<string> _seenBuffs = new HashSet<string>();
    private readonly Dictionary<int, int>[] _prevBuffCounts = new Dictionary<int, int>[2];
    private readonly Dictionary<string, int>[] _prevBuffIdCounts = new Dictionary<string, int>[2] {
        new Dictionary<string, int>(), new Dictionary<string, int>()
    };
    private readonly float[] _lastHitDmgTime = new float[2];
    private bool _enabled;
    private bool _launched;
    private bool _runningActions;
    private PlayerInput _p1Input;
    private float _readySince;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void Boot()
    {
        if (_inst != null) return;
        GameObject go = new GameObject("TftfAutotest");
        UnityEngine.Object.DontDestroyOnLoad(go);
        _inst = go.AddComponent<TftfAutotest>();
    }

    public static void RecordHitDamage(int targetIdx, float dmg)
    {
        if (_inst != null && targetIdx >= 0 && targetIdx < 2)
            _inst._lastHitDmgTime[targetIdx] = Time.time;
    }

    public static void ClampInvincibleHealth(PlayerController pc, float dmg)
    {
        if (_inst == null || !_inst._enabled || pc == null || pc.Attributes == null || !BattleArbiter.IsInitialized) return;
        int idx = UnitySkillBridge.GetFighterIndex(pc);
        if (idx < 0 || idx > 1) return;

        // Detect DoT damage ticks (damage applied when no direct hit occurred in the last 0.05s)
        if (dmg > 0.1f && (Time.time - _inst._lastHitDmgTime[idx]) > 0.05f)
        {
            Debug.Log("[AUTOTEST_DOT] target=P" + idx + " dmg=" + dmg.ToString("0.0"));
        }

        bool inv = (idx == 0) ? _inst._p0Invincible : _inst._p1Invincible;
        if (!inv) return;

        float maxHp = pc.Attributes.MaxHealth;
        if (maxHp <= 0f) return;
        if (pc.Attributes.Health < maxHp * 0.15f)
            pc.Attributes.Health = Mathf.Max(1f, maxHp * 0.80f);
        else if (pc.Attributes.Health < 1f)
            pc.Attributes.Health = 1f;
    }

    private void Start()
    {
        string envCfg = Environment.GetEnvironmentVariable("TFTF_AUTOTEST_CFG");
        _cfgPath = !string.IsNullOrEmpty(envCfg)
            ? envCfg
            : Path.Combine(Path.Combine(Application.persistentDataPath, "tftf"), "autotest.txt");
        if (!File.Exists(_cfgPath)) return;
        _enabled = true;
        string[] lines = File.ReadAllLines(_cfgPath);
        try { File.Delete(_cfgPath); } catch (Exception) { }
        foreach (string raw in lines)
        {
            string line = raw.Trim();
            if (line.Length == 0 || line.StartsWith("#")) continue;
            int eq = line.IndexOf('=');
            if (eq <= 0) continue;
            string k = line.Substring(0, eq).Trim().ToLowerInvariant();
            string v = line.Substring(eq + 1).Trim();
            if (k == "name") _name = v;
            else if (k == "banner") _banner = v;
            else if (k == "gui_auto_quit") _guiAutoQuit = (v == "1" || v.Equals("true", StringComparison.OrdinalIgnoreCase));
            else if (k == "p0") _p0Bid = v;
            else if (k == "p1") _p1Bid = v;
            else if (k == "p0_mana") float.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out _p0Mana);
            else if (k == "p1_mana") float.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out _p1Mana);
            else if (k == "p0_hp") float.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out _p0Hp);
            else if (k == "p1_hp") float.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out _p1Hp);
            else if (k == "p0_invincible") _p0Invincible = (v == "1" || v.Equals("true", StringComparison.OrdinalIgnoreCase));
            else if (k == "p1_invincible") _p1Invincible = (v == "1" || v.Equals("true", StringComparison.OrdinalIgnoreCase));
            else if (k == "p1_freeze_ai" || k == "ai_passive") _p1FreezeAi = (v == "1" || v.Equals("true", StringComparison.OrdinalIgnoreCase));
            else if (k == "p0_script" || k == "actions") _p0ScriptRaw = v;
            else if (k == "p1_script") _p1ScriptRaw = v;
            else if (k == "p0_initial_buffs") _p0InitBuffsRaw = v;
            else if (k == "p1_initial_buffs") _p1InitBuffsRaw = v;
            else if (k == "expect") _expectRaw = v;
        }
        Debug.Log("[AUTOTEST] enabled name=" + _name + " p0=" + _p0Bid + " p1=" + _p1Bid +
            " p0_inv=" + (_p0Invincible ? 1 : 0) + " p1_inv=" + (_p1Invincible ? 1 : 0) +
            " p1_freeze=" + (_p1FreezeAi ? 1 : 0));
    }

    private void Update()
    {
        if (!_enabled) return;

        if (!_launched)
        {
            if (FlowManager.Instance == null || BCGManager.Instance == null) return;
            int count = 0;
            try { count = BCGHelper.GetHeroCount(); } catch (Exception) { return; }
            if (count <= 0) return;

            if (_readySince <= 0f) _readySince = Time.realtimeSinceStartup;
            if (Time.realtimeSinceStartup - _readySince < 1.5f) return;

            _launched = true;
            LaunchDirectFight(count);
            return;
        }

        if (!_runningActions && BattleArbiter.IsInitialized && BattleArbiter.Instance.IsCurrentState("Main"))
        {
            _runningActions = true;
            StartCoroutine(RunScenario());
        }
        else if (_runningActions && BattleArbiter.IsInitialized)
        {
            if (_p1Input != null) _p1Input.Simulate(Time.deltaTime);
            SampleBuffs(0, BattleArbiter.Instance.GetFighter(0));
            SampleBuffs(1, BattleArbiter.Instance.GetFighter(1));
        }
    }

    private void SampleBuffs(int idx, PlayerController pc)
    {
        if (pc == null || pc.BuffsController == null || pc.BuffsController.Buffs == null) return;
        var curCounts = new Dictionary<string, int>();
        var list = pc.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b == null || string.IsNullOrEmpty(b.ID)) continue;
            _seenBuffs.Add(b.ID);
            int c;
            curCounts.TryGetValue(b.ID, out c);
            curCounts[b.ID] = c + 1;
        }
        var prev = _prevBuffIdCounts[idx];
        foreach (var kv in curCounts)
        {
            int oldC;
            prev.TryGetValue(kv.Key, out oldC);
            for (int k = oldC; k < kv.Value; k++)
                Debug.Log("[AUTOTEST_BUFF] target=P" + idx + " mod=" + kv.Key);
        }
        _prevBuffIdCounts[idx] = curCounts;
    }

    private void LaunchDirectFight(int heroCount)
    {
        try
        {
            HeroData h0 = BCGHelper.GetHero(_p0Bid);
            HeroData h1 = BCGHelper.GetHero(_p1Bid);
            if (h0 == null || h1 == null)
            {
                Debug.LogError("[AUTOTEST] FAIL missing hero h0=" + (h0 != null) + " h1=" + (h1 != null));
                if (Application.isBatchMode) Application.Quit(1);
                return;
            }

            FighterData f0 = new FighterData { Id = h0.blueprintId, Blueprint = h0.blueprint, Attributes = h0.attributes, BaseAttributes = h0.attributes, SigLevel = h0.userHero != null ? h0.userHero.SigLvl : 100 };
            FighterData f1 = new FighterData { Id = h1.blueprintId, Blueprint = h1.blueprint, Attributes = h1.attributes, BaseAttributes = h1.attributes, SigLevel = h1.userHero != null ? h1.userHero.SigLvl : 100 };

            FightFlow.FightInitInfo info = new FightFlow.FightInitInfo
            {
                playerFigher = f0,
                enemyFigher = f1,
                sceneName = (Tuning.Instance != null && !string.IsNullOrEmpty(Tuning.Instance.StartingArena)) ? Tuning.Instance.StartingArena : "Arena_Karnak",
                timeOfDay = 0,
                fightType = FightFlow.FIGHT_TYPE.TEST
            };

            Debug.Log("[AUTOTEST] launching FightFlow.TEST name=" + _name + " p0=" + f0.Id + " p1=" + f1.Id);
            FlowManager.Instance.PushFlow(new FightFlow(info));
        }
        catch (Exception ex)
        {
            Debug.LogError("[AUTOTEST] LaunchDirectFight exception: " + ex);
            if (Application.isBatchMode) Application.Quit(1);
        }
    }

    private static string ListBuffs(PlayerController pc)
    {
        if (pc == null || pc.BuffsController == null || pc.BuffsController.Buffs == null) return "none";
        var list = pc.BuffsController.Buffs;
        if (list.Count == 0) return "none";
        var sb = new StringBuilder();
        for (int i = 0; i < list.Count; i++)
        {
            if (list[i] == null) continue;
            if (sb.Length > 0) sb.Append(',');
            sb.Append(list[i].ID);
        }
        return sb.Length > 0 ? sb.ToString() : "none";
    }

    private void LogState(string tag, PlayerController p0, PlayerController p1)
    {
        SampleBuffs(0, p0);
        SampleBuffs(1, p1);
        float dist = (p0 != null && p1 != null) ? Vector3.Distance(p0.transform.position, p1.transform.position) : -1f;
        string st0 = (p0 != null && p0.CurrentState != null) ? p0.CurrentState.GetType().Name : "?";
        Debug.Log("[AUTOTEST] " + tag +
            " st=" + st0 + " dist=" + dist.ToString("0.0") +
            " p0_hp=" + (p0 != null ? p0.Attributes.Health.ToString("0") + "/" + p0.Attributes.MaxHealth.ToString("0") : "?") +
            " p0_mana=" + (p0 != null ? p0.Attributes.Mana.ToString("0") + "/" + p0.Attributes.MaxMana.ToString("0") : "?") +
            " p0_unstop=" + (p0 != null && (p0.Attributes.Unstoppable || UnitySkillBridge.IsUnstoppable(p0))) +
            " p0_buffs=[" + ListBuffs(p0) + "]" +
            " p1_hp=" + (p1 != null ? p1.Attributes.Health.ToString("0") + "/" + p1.Attributes.MaxHealth.ToString("0") : "?") +
            " p1_buffs=[" + ListBuffs(p1) + "]");
    }

    private IEnumerator RunFighterScript(int idx, PlayerController pc, string scriptRaw, Action onDone)
    {
        if (pc == null || string.IsNullOrEmpty(scriptRaw))
        {
            if (onDone != null) onDone();
            yield break;
        }
        PlayerInput inp = pc.GetComponent<PlayerInput>();
        if (inp == null)
        {
            inp = pc.gameObject.AddComponent<PlayerInput>();
            inp.Init();
        }
        if (idx == 1) _p1Input = inp;
        PlayerController p0 = BattleArbiter.Instance.GetFighter(0);
        PlayerController p1 = BattleArbiter.Instance.GetFighter(1);

        string[] steps = scriptRaw.Split(',');
        for (int i = 0; i < steps.Length; i++)
        {
            string raw = steps[i].Trim();
            if (raw.Length == 0) continue;

            string act = raw;
            string argStr = "";
            int colon = raw.IndexOf(':');
            if (colon > 0)
            {
                act = raw.Substring(0, colon).Trim();
                argStr = raw.Substring(colon + 1).Trim();
            }
            string actUp = act.ToUpperInvariant();
            if (idx == 0) _hudStep = actUp + (argStr.Length > 0 ? (":" + argStr) : "");
            float argF = 1f;
            if (argStr.Length > 0) float.TryParse(argStr, NumberStyles.Float, CultureInfo.InvariantCulture, out argF);
            int rep = Mathf.Max(1, Mathf.RoundToInt(argF));

            if (actUp == "WAIT")
            {
                float sec = argF > 20f ? (argF / 1000f) : argF;
                yield return new WaitForSeconds(sec);
            }
            else if (actUp == "BLOCK")
            {
                float sec = argF > 20f ? (argF / 1000f) : Mathf.Max(0.5f, argF);
                inp.OnReceiveBlockInput();
                yield return new WaitForSeconds(sec);
                inp.OnReleaseBlockInput();
            }
            else if (actUp == "SET_HP" || actUp == "DMG50")
            {
                PlayerController tgtPc = pc;
                float ratio = 0.50f;
                if (actUp == "SET_HP")
                {
                    string[] parts = argStr.Split('|');
                    float parsed = 0.50f;
                    if (parts.Length > 0) float.TryParse(parts[0].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out parsed);
                    ratio = Mathf.Clamp01(parsed);
                    if (parts.Length > 1)
                    {
                        string t = parts[1].Trim().ToUpperInvariant();
                        if (t == "P0" && p0 != null) tgtPc = p0;
                        else if (t == "P1" && p1 != null) tgtPc = p1;
                    }
                }
                if (tgtPc != null && tgtPc.Attributes != null) tgtPc.Attributes.Health = Mathf.Max(1f, tgtPc.Attributes.MaxHealth * ratio);
            }
            else if (actUp == "SET_MANA")
            {
                PlayerController tgtPc = pc;
                float val = argF;
                string[] parts = argStr.Split('|');
                if (parts.Length > 0) float.TryParse(parts[0].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out val);
                if (parts.Length > 1)
                {
                    string t = parts[1].Trim().ToUpperInvariant();
                    if (t == "P0" && p0 != null) tgtPc = p0;
                    else if (t == "P1" && p1 != null) tgtPc = p1;
                }
                if (tgtPc != null && tgtPc.Attributes != null) tgtPc.Attributes.Mana = Mathf.Clamp(val * (tgtPc.Attributes.MaxMana / 3f), 0f, tgtPc.Attributes.MaxMana);
            }
            else if (actUp == "APPLY_BUFF")
            {
                if (!string.IsNullOrEmpty(argStr))
                {
                    string[] parts = argStr.Split('|');
                    string modId = parts[0].Trim();
                    int targetIdx = idx;
                    if (parts.Length > 1)
                    {
                        string t = parts[1].Trim().ToUpperInvariant();
                        if (t == "P0") targetIdx = 0;
                        else if (t == "P1") targetIdx = 1;
                    }
                    float dur = 0f;
                    if (parts.Length > 2) float.TryParse(parts[2].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out dur);
                    int stacks = 1;
                    if (parts.Length > 3) int.TryParse(parts[3].Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out stacks);
                    if (stacks < 1) stacks = 1;
                    for (int s = 0; s < stacks; s++)
                        UnitySkillBridge.Instance.ApplyBuff(targetIdx, modId, dur);
                }
            }
            else
            {
                for (int r = 0; r < rep; r++)
                {
                    if (actUp == "DODGE" || actUp == "BACK")
                    {
                        inp.OnDetectSwipe(SwipeDirection.Left);
                        yield return new WaitForSeconds(0.25f);
                    }
                    else if (actUp == "SIDESTEP_LEFT")
                    {
                        inp.OnDetectSwipe(SwipeDirection.Up);
                        yield return new WaitForSeconds(0.25f);
                    }
                    else if (actUp == "SIDESTEP_RIGHT")
                    {
                        inp.OnDetectSwipe(SwipeDirection.Down);
                        yield return new WaitForSeconds(0.25f);
                    }
                    else if (actUp == "DASH" || actUp == "MEDIUM")
                    {
                        float waitCap = 0f;
                        while (!pc.CanAttack && waitCap < 0.8f) { yield return new WaitForSeconds(0.05f); waitCap += 0.05f; }
                        inp.OnDetectSwipe(SwipeDirection.Right);
                        yield return new WaitForSeconds(0.30f);
                    }
                    else if (actUp == "LIGHT" || actUp == "RANGED")
                    {
                        if (actUp == "RANGED" && pc.IsInMeleeRange())
                        {
                            inp.OnDetectSwipe(SwipeDirection.Left);
                            yield return new WaitForSeconds(0.32f);
                        }
                        inp.OnReceiveAttackInput();
                        yield return new WaitForSeconds(0.05f);
                        inp.OnReleaseAttackInput();
                        yield return new WaitForSeconds(actUp == "RANGED" ? 0.45f : 0.16f);
                    }
                    else if (actUp == "HEAVY")
                    {
                        float waitCap = 0f;
                        while (!pc.CanAttack && waitCap < 0.8f) { yield return new WaitForSeconds(0.05f); waitCap += 0.05f; }
                        inp.OnReceiveAttackInput();
                        yield return new WaitForSeconds(0.30f);
                        inp.OnReleaseAttackInput();
                        yield return new WaitForSeconds(0.05f);
                    }
                    else if (actUp == "SP1" || actUp == "SP2" || actUp == "SP3" || actUp == "SPECIAL")
                    {
                        float waitCap = 0f;
                        while (!pc.CanAttack && waitCap < 1.2f) { yield return new WaitForSeconds(0.05f); waitCap += 0.05f; }
                        if (pc.Attributes != null)
                        {
                            if (actUp == "SP1") pc.Attributes.Mana = pc.Attributes.MaxMana * (1f / 3f) + 10f;
                            else if (actUp == "SP2") pc.Attributes.Mana = pc.Attributes.MaxMana * (2f / 3f) + 10f;
                            else if (actUp == "SP3") pc.Attributes.Mana = pc.Attributes.MaxMana;
                        }
                        inp.OnReceiveSpecialInput();
                        yield return new WaitForSeconds(0.25f);
                        if (actUp == "SP3")
                        {
                            float sp3Wait = 0f;
                            while (sp3Wait < 10.0f && (pc.IsSpecialAttacking || pc.IsInCinematic))
                            {
                                yield return new WaitForSeconds(0.1f);
                                sp3Wait += 0.1f;
                            }
                        }
                    }
                }
            }
            if (idx == 0) LogState("p0_" + i + "_" + raw, p0, p1);
        }
        if (onDone != null) onDone();
    }

    private IEnumerator RunScenario()
    {
        PlayerController p0 = BattleArbiter.Instance.GetFighter(0);
        PlayerController p1 = BattleArbiter.Instance.GetFighter(1);
        if (_p1FreezeAi && p1 != null)
        {
            var ai = p1.GetComponent<AIController>();
            if (ai != null) ai.enabled = false;
        }
        if (p0 != null && p0.Attributes != null)
        {
            p0.Attributes.Mana = Mathf.Clamp(_p0Mana * (p0.Attributes.MaxMana / 3f), 0f, p0.Attributes.MaxMana);
            if (_p0Hp < 0.999f) p0.Attributes.Health = Mathf.Max(1f, p0.Attributes.MaxHealth * _p0Hp);
        }
        if (p1 != null && p1.Attributes != null)
        {
            p1.Attributes.Mana = Mathf.Clamp(_p1Mana * (p1.Attributes.MaxMana / 3f), 0f, p1.Attributes.MaxMana);
            if (_p1Hp < 0.999f) p1.Attributes.Health = Mathf.Max(1f, p1.Attributes.MaxHealth * _p1Hp);
        }

        yield return new WaitForSeconds(0.25f);
        ApplyInitialBuffs(0, _p0InitBuffsRaw);
        ApplyInitialBuffs(1, _p1InitBuffsRaw);
        LogState("fight_main", p0, p1);

        if (!Application.isBatchMode)
        {
            _hudSplash = true;
            _hudPhase = "准备开始";
            for (int cd = 3; cd >= 1; cd--)
            {
                _hudCountdown = cd;
                yield return new WaitForSeconds(1.0f);
            }
            _hudCountdown = 0f;
            _hudSplash = false;
            _hudPhase = "测试中";
        }

        bool p0Done = false;
        bool p1Done = string.IsNullOrEmpty(_p1ScriptRaw);
        StartCoroutine(RunFighterScript(0, p0, _p0ScriptRaw, () => { p0Done = true; }));
        if (!p1Done)
            StartCoroutine(RunFighterScript(1, p1, _p1ScriptRaw, () => { p1Done = true; }));

        while (!p0Done) yield return new WaitForSeconds(0.1f);

        if (!string.IsNullOrEmpty(_expectRaw))
        {
            var missing = new List<string>();
            foreach (string req in _expectRaw.Split(','))
            {
                string r = req.Trim();
                if (r.Length > 0 && !_seenBuffs.Contains(r)) missing.Add(r);
            }
            if (missing.Count == 0) Debug.Log("[AUTOTEST] ASSERT PASS all=" + _expectRaw);
            else Debug.LogError("[AUTOTEST] ASSERT FAIL missing=" + string.Join(",", missing.ToArray()));
        }

        Debug.Log("[AUTOTEST] DONE name=" + _name);
        if (!Application.isBatchMode)
        {
            _hudPhase = "本场测试完成";
            _hudStep = "DONE";
            if (_guiAutoQuit)
            {
                yield return new WaitForSeconds(2.0f);
                Application.Quit(0);
            }
        }
        else
        {
            yield return new WaitForSeconds(0.2f);
            Application.Quit(0);
        }
    }

    private void EnsureHudStyles()
    {
        if (_hudBoxStyle != null) return;
        try
        {
            _hudFont = Font.CreateDynamicFontFromOSFont(new string[] { "Microsoft YaHei", "SimHei", "Arial" }, 22);
        }
        catch (Exception) { _hudFont = null; }

        _hudBgTex = new Texture2D(1, 1);
        _hudBgTex.SetPixel(0, 0, new Color(0.06f, 0.09f, 0.16f, 0.88f));
        _hudBgTex.Apply();

        _hudBarTex = new Texture2D(1, 1);
        _hudBarTex.SetPixel(0, 0, new Color(0.05f, 0.08f, 0.14f, 0.78f));
        _hudBarTex.Apply();

        _hudBoxStyle = new GUIStyle(GUI.skin.box);
        _hudBoxStyle.normal.background = _hudBgTex;
        _hudBoxStyle.padding = new RectOffset(22, 22, 16, 16);

        _hudTitleStyle = new GUIStyle(GUI.skin.label);
        if (_hudFont != null) _hudTitleStyle.font = _hudFont;
        _hudTitleStyle.fontSize = 24;
        _hudTitleStyle.fontStyle = FontStyle.Bold;
        _hudTitleStyle.alignment = TextAnchor.MiddleCenter;
        _hudTitleStyle.normal.textColor = new Color(0.35f, 0.90f, 1.0f, 1.0f);

        _hudBodyStyle = new GUIStyle(GUI.skin.label);
        if (_hudFont != null) _hudBodyStyle.font = _hudFont;
        _hudBodyStyle.fontSize = 20;
        _hudBodyStyle.wordWrap = true;
        _hudBodyStyle.alignment = TextAnchor.MiddleCenter;
        _hudBodyStyle.normal.textColor = Color.white;

        _hudBarStyle = new GUIStyle(GUI.skin.label);
        if (_hudFont != null) _hudBarStyle.font = _hudFont;
        _hudBarStyle.fontSize = 15;
        _hudBarStyle.wordWrap = true;
        _hudBarStyle.alignment = TextAnchor.MiddleCenter;
        _hudBarStyle.normal.textColor = new Color(0.92f, 0.97f, 1.0f, 1.0f);
    }

    private void OnGUI()
    {
        if (!_enabled || Application.isBatchMode) return;
        string text = !string.IsNullOrEmpty(_banner) ? _banner : _name;
        if (string.IsNullOrEmpty(text)) return;

        EnsureHudStyles();
        float sw = Screen.width;
        float sh = Screen.height;

        if (_hudSplash)
        {
            float w = Mathf.Min(sw * 0.84f, 980f);
            float h = 190f;
            Rect box = new Rect((sw - w) * 0.5f, sh * 0.22f, w, h);
            GUI.Box(box, GUIContent.none, _hudBoxStyle);
            GUI.Label(new Rect(box.x + 16f, box.y + 12f, box.width - 32f, 36f),
                "【靶场实机验证】  " + _hudCountdown.ToString("0") + " 秒后开始", _hudTitleStyle);
            GUI.Label(new Rect(box.x + 24f, box.y + 56f, box.width - 48f, 118f),
                text, _hudBodyStyle);
        }
        else if (!string.IsNullOrEmpty(_hudPhase))
        {
            float w = Mathf.Min(sw * 0.92f, 1140f);
            float h = 44f;
            Rect bar = new Rect((sw - w) * 0.5f, 6f, w, h);
            GUI.DrawTexture(bar, _hudBarTex);
            string suffix = string.IsNullOrEmpty(_hudStep) ? "" : ("   [" + _hudStep + "]");
            GUI.Label(new Rect(bar.x + 10f, bar.y + 2f, bar.width - 20f, bar.height - 4f),
                "【" + _hudPhase + "】 " + text + suffix, _hudBarStyle);
        }
    }

    private void ApplyInitialBuffs(int targetIdx, string raw)
    {
        if (string.IsNullOrEmpty(raw)) return;
        string[] entries = raw.Split(';');
        for (int i = 0; i < entries.Length; i++)
        {
            string e = entries[i].Trim();
            if (e.Length == 0) continue;
            string[] parts = e.Split(':');
            string modId = parts[0].Trim();
            float dur = 0f;
            int stacks = 1;
            if (parts.Length > 1) float.TryParse(parts[1].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out dur);
            if (parts.Length > 2) int.TryParse(parts[2].Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out stacks);
            if (stacks < 1) stacks = 1;
            for (int s = 0; s < stacks; s++)
                UnitySkillBridge.Instance.ApplyBuff(targetIdx, modId, dur);
        }
    }
}

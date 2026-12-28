// Museum-Edition-only runtime debug/test hacks driven by <persistentDataPath>/tftf/launcher_settings.json.
// Strictly isolated from Progression Edition (returns defaults/disabled whenever TftfServer.ActiveEdition != "museum").
using System;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using UnityEngine;

public static class TftfMuseumHacks
{
    private static DateTime _lastMtimeUtc = DateTime.MinValue;
    private static bool _loaded;

    private static bool _startFullPower;
    private static bool _freezeEnemyAi;
    private static bool _enableSwipeSpecials = true;
    private static bool _playerInvincible;
    private static bool _enableWhackAMole;
    private static float _challengeHpMultiplier = 10.0f;
    private static float _playerManaGain = 1.0f;
    private static float _enemyManaGain = 0.5f;

    // Selective Special Swipe state (Right swipe = SP1, Up swipe = SP2, Tap = highest SP)
    private static bool _spPressTracking;
    private static Vector2 _spPressPos;
    private static int _forcedSpecialLevel;
    private static float _forcedSpecialExpireTime;

    public static bool IsMuseumActive
    {
        get
        {
            if (TftfAutotest.IsActive) return false;
            return string.Equals(TftfServer.ActiveEdition, "museum", StringComparison.OrdinalIgnoreCase);
        }
    }

    private static void EnsureLoaded()
    {
        try
        {
            string path = Path.Combine(Path.Combine(Application.persistentDataPath, "tftf"), "launcher_settings.json");
            if (!File.Exists(path))
            {
                if (!_loaded)
                {
                    _startFullPower = false;
                    _freezeEnemyAi = false;
                    _enableSwipeSpecials = true;
                    _playerInvincible = false;
                    _enableWhackAMole = false;
                    _challengeHpMultiplier = 10.0f;
                    _loaded = true;
                }
                return;
            }
            DateTime mtime = File.GetLastWriteTimeUtc(path);
            if (_loaded && mtime == _lastMtimeUtc) return;
            _lastMtimeUtc = mtime;
            _loaded = true;

            string json = File.ReadAllText(path);
            _startFullPower = ReadBool(json, "start_full_power", false);
            _freezeEnemyAi = ReadBool(json, "freeze_enemy_ai", false);
            _enableSwipeSpecials = ReadBool(json, "enable_swipe_specials", true);
            _playerInvincible = ReadBool(json, "player_invincible", false);
            _enableWhackAMole = ReadBool(json, "enable_whack_a_mole", false);
            _challengeHpMultiplier = ReadFloat(json, "challenge_hp_multiplier", 10.0f);
            _playerManaGain = ReadFloat(json, "player_mana_gain", 1.0f);
            _enemyManaGain = ReadFloat(json, "enemy_mana_gain", 0.5f);
            if (_challengeHpMultiplier < 1.0f) _challengeHpMultiplier = 1.0f;
            if (_playerManaGain < 0.0f) _playerManaGain = 0.0f;
            if (_enemyManaGain < 0.0f) _enemyManaGain = 0.0f;

            Debug.Log("[MUSEUM_HACKS] loaded: fullPower=" + _startFullPower +
                " freezeAi=" + _freezeEnemyAi +
                " swipeSp=" + _enableSwipeSpecials +
                " karmaHpMult=" + _challengeHpMultiplier.ToString("0.0", CultureInfo.InvariantCulture) +
                " pMana=" + _playerManaGain.ToString("0.00", CultureInfo.InvariantCulture) +
                " eMana=" + _enemyManaGain.ToString("0.00", CultureInfo.InvariantCulture) +
                " inv=" + _playerInvincible +
                " whack=" + _enableWhackAMole);
        }
        catch (Exception ex)
        {
            Debug.LogWarning("[MUSEUM_HACKS] failed to read launcher_settings.json: " + ex.Message);
        }
    }

    private static bool ReadBool(string json, string key, bool fallback)
    {
        var m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*(true|false)", RegexOptions.IgnoreCase);
        if (!m.Success) return fallback;
        return string.Equals(m.Groups[1].Value, "true", StringComparison.OrdinalIgnoreCase);
    }

    private static float ReadFloat(string json, string key, float fallback)
    {
        var m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*([-+]?[0-9]+(?:\\.[0-9]+)?)", RegexOptions.IgnoreCase);
        if (!m.Success) return fallback;
        float val;
        return float.TryParse(m.Groups[1].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out val) ? val : fallback;
    }

    public static bool ShouldStartFullPower()
    {
        if (!IsMuseumActive) return false;
        EnsureLoaded();
        return _startFullPower;
    }

    public static bool ShouldFreezeEnemyAi()
    {
        if (!IsMuseumActive) return false;
        EnsureLoaded();
        return _freezeEnemyAi;
    }

    public static bool IsSwipeSpecialsEnabled()
    {
        if (!IsMuseumActive) return false;
        EnsureLoaded();
        return _enableSwipeSpecials;
    }

    public static bool IsPlayerInvincible()
    {
        if (!IsMuseumActive) return false;
        EnsureLoaded();
        return _playerInvincible;
    }

    public static bool IsWhackAMoleEnabled()
    {
        if (!IsMuseumActive) return false;
        EnsureLoaded();
        return _enableWhackAMole;
    }

    public static float GetManaGainMultiplier(int playerIndex)
    {
        if (!IsMuseumActive) return 1.0f;
        EnsureLoaded();
        return (playerIndex == 0) ? _playerManaGain : _enemyManaGain;
    }

    public static float GetKarmaSixEnemyHpMultiplier(PlayerController owner)
    {
        // Karma Six enemy HP/ATK/PI scaling is applied uniformly by Server/gamedata.lbl
        // (getBaseHeroData) so both map PI and combat max_hp match without double scaling.
        return 1.0f;
    }

    public static void ApplyEnemyAiFreeze(PlayerController enemy)
    {
        if (enemy == null || !ShouldFreezeEnemyAi()) return;
        var ai = enemy.GetComponent<AIController>();
        if (ai != null && ai.enabled)
            ai.enabled = false;
    }

    // Selective Special Swipe on HudSpecialMeter button:
    //   Right swipe (dx >= 35, dx >= |dy|) -> SP1
    //   Up swipe    (dy >= 35, dy > |dx|)  -> SP2
    //   Tap                                -> Highest available SP (e.g. SP3 at 3 bars)
    public static bool HandleSpecialButtonPress(bool pressed, Action onClick)
    {
        if (!IsSwipeSpecialsEnabled())
            return false; // fall back to stock immediate-on-press behavior

        if (pressed)
        {
            _spPressTracking = true;
            _spPressPos = (UICamera.currentTouch != null) ? UICamera.currentTouch.pos : (Vector2)Input.mousePosition;
            return true;
        }

        if (!_spPressTracking) return true;
        _spPressTracking = false;

        Vector2 curPos = (UICamera.currentTouch != null) ? UICamera.currentTouch.pos : (Vector2)Input.mousePosition;
        Vector2 delta = curPos - _spPressPos;
        if (UICamera.currentTouch != null && UICamera.currentTouch.totalDelta.sqrMagnitude > delta.sqrMagnitude)
            delta = UICamera.currentTouch.totalDelta;
        float dx = delta.x;
        float dy = delta.y;
        const float threshold = 28f;

        int forced = 0;
        if (dx >= threshold && dx >= Mathf.Abs(dy))
            forced = 1; // Swipe Right -> SP1
        else if (dy >= threshold && dy > Mathf.Abs(dx))
            forced = 2; // Swipe Up -> SP2

        _forcedSpecialLevel = forced;
        _forcedSpecialExpireTime = (forced > 0) ? (Time.realtimeSinceStartup + 1.5f) : 0f;
        if (forced > 0)
            Debug.Log("[MUSEUM_HACKS] SP swipe gesture -> SP" + forced + " (dx=" + dx.ToString("0") + " dy=" + dy.ToString("0") + ")");

        if (onClick != null)
            onClick();
        return true;
    }

    public static int ResolveSpecialLevel(PlayerController pc, int nativeHighest)
    {
        if (pc != null && pc.Id == 0 && UnitySkillBridge.IsFembotsNoSpecialActive())
            return 0;
        if (nativeHighest <= 0 || pc == null || pc.Id != 0 || !IsMuseumActive)
            return nativeHighest;
        if (_forcedSpecialLevel > 0)
        {
            if (Time.realtimeSinceStartup > _forcedSpecialExpireTime)
            {
                _forcedSpecialLevel = 0;
                return nativeHighest;
            }
            if (pc.Attributes != null && pc.Attributes.CanUseSpecial(_forcedSpecialLevel))
                return _forcedSpecialLevel;
        }
        return nativeHighest;
    }

    public static void ConsumeForcedSpecialLevel(int playerIndex)
    {
        if (playerIndex == 0 && _forcedSpecialLevel > 0)
        {
            _forcedSpecialLevel = 0;
            _forcedSpecialExpireTime = 0f;
        }
    }

    public static void ResetFightState()
    {
        _spPressTracking = false;
        _forcedSpecialLevel = 0;
        _forcedSpecialExpireTime = 0f;
    }
}

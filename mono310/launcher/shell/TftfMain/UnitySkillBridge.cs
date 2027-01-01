// Unity Assembly-CSharp bridge connecting PlayerController / BattleArbiter / StatModifierController
// to Tftf.Skills.TftfSkillDispatcher (P0 + P1 complete bridge).
using System;
using System.Collections.Generic;
using UnityEngine;
using Tftf.Skills;

public sealed class UnitySkillBridge : ISkillBridge
{
    public static readonly UnitySkillBridge Instance = new UnitySkillBridge();

    private readonly long[] _unstopEndMs = new long[2];
    private readonly long[] _dashUnstopEndMs = new long[2];
    private readonly long[] _stunEndMs = new long[2];
    private readonly long[] _powerLockEndMs = new long[2];
    private readonly long[] _powerLeakEndMs = new long[2];
    private readonly float[] _powerLeakStep = new float[2];
    private readonly long[] _lastPowerLeakMs = new long[2];
    private readonly long[] _lastDashMs = new long[2];
    private readonly long[] _lastSidestepMs = new long[2];
    private readonly long[] _lastBackdashMs = new long[2];
    private readonly long[] _lastMeleeMs = new long[2];
    private readonly long[] _blockEnterMs = new long[2];
    private readonly int[] _currentAction = new int[2];
    private readonly long[] _rangedBoostEndMs = new long[2];
    private readonly float[] _rangedDmgBonus = new float[2];
    private readonly float[] _rangedSpeedBonus = new float[2];
    private readonly int[] _spHitCount = new int[2];
    private readonly int[] _lastSpecialIdx = new int[2];
    private readonly int[] _lastHitIdx = new int[2];
    private readonly bool[] _lastHitIsLast = new bool[2];
    private readonly bool[] _lastHitIsRanged = new bool[2];
    private readonly bool[] _lastHitIsHeavy = new bool[2];
    private readonly bool[] _lastHitBlocked = new bool[2];
    private bool _currentHitIsLast;
    private long _lastTickMs;
    private readonly int[] _comboLightIdx = new int[2];
    private readonly int[] _comboMediumIdx = new int[2];
    private readonly bool[] _inDashEnter = new bool[2];
    private readonly bool[] _sp3HadLastHit = new bool[2];
    private readonly SkillHitContext[] _sp3LastCtx = new SkillHitContext[2];
    private readonly bool[] _fxBleedActive = new bool[2];
    private readonly bool[] _fxBurnActive = new bool[2];
    private readonly bool[] _fxShockActive = new bool[2];
    private readonly bool[] _fxUnstopActive = new bool[2];
    private readonly Dictionary<string, int>[] _trackedBuffCounts = new Dictionary<string, int>[2]
    {
        new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase),
        new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase)
    };
    private string _activeSpecialQid = "";

    public static bool IsFembotsNoSpecialActive()
    {
        return !TftfAutotest.IsActive && Instance._activeSpecialQid == "1.1.6";
    }

    private static string ReadActiveSpecialQuestId()
    {
        if (TftfAutotest.IsActive) return "";
        if (!string.Equals(TftfServer.ActiveEdition, "museum", StringComparison.OrdinalIgnoreCase)) return "";
        try
        {
            string dir = TftfServer.ActiveProfileDir;
            if (string.IsNullOrEmpty(dir)) return "";
            string statePath = System.IO.Path.Combine(dir, ".fakeserver-state");
            if (!System.IO.File.Exists(statePath)) return "";
            string[] lines = System.IO.File.ReadAllLines(statePath);
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.StartsWith("A|"))
                {
                    string qid = line.Substring(2).Trim();
                    if (qid == "1.1.6" || qid == "1.1.7") return qid;
                    return "";
                }
            }
        }
        catch { }
        return "";
    }

    private static void EnsureRegistered()
    {
        if (TftfSkillDispatcher.Shared.Bridge == null)
            TftfSkillDispatcher.Shared.Bridge = Instance;
    }

    private static PlayerController GetFighter(int idx)
    {
        if (idx < 0 || idx > 1 || !BattleArbiter.IsInitialized) return null;
        return BattleArbiter.Instance.GetFighter(idx);
    }

    public static int GetFighterIndex(PlayerController pc)
    {
        if (pc == null || !BattleArbiter.IsInitialized) return -1;
        if (BattleArbiter.Instance.GetFighter(0) == pc) return 0;
        if (BattleArbiter.Instance.GetFighter(1) == pc) return 1;
        return -1;
    }

    private static int MapAttackLevel(AttackLevel level)
    {
        if (level == AttackLevel.Light) return 1;
        if (level == AttackLevel.Medium) return 2;
        if (level == AttackLevel.Heavy) return 4;
        if (level == AttackLevel.Ranged) return 8;
        if (level == AttackLevel.Special1) return 16;
        if (level == AttackLevel.Special2) return 32;
        if (level == AttackLevel.Special3) return 64;
        return 0;
    }

    public static void OnFightStart()
    {
        EnsureRegistered();
        for (int i = 0; i < 2; i++)
        {
            Instance._unstopEndMs[i] = 0;
            Instance._dashUnstopEndMs[i] = 0;
            Instance._stunEndMs[i] = 0;
            Instance._powerLockEndMs[i] = 0;
            Instance._powerLeakEndMs[i] = 0;
            Instance._powerLeakStep[i] = 0f;
            Instance._lastPowerLeakMs[i] = 0;
            Instance._lastDashMs[i] = 0;
            Instance._lastSidestepMs[i] = 0;
            Instance._lastBackdashMs[i] = 0;
            Instance._lastMeleeMs[i] = 0;
            Instance._blockEnterMs[i] = 0;
            Instance._currentAction[i] = 0;
            Instance._rangedBoostEndMs[i] = 0;
            Instance._rangedDmgBonus[i] = 0f;
            Instance._rangedSpeedBonus[i] = 0f;
            Instance._spHitCount[i] = 0;
            Instance._lastSpecialIdx[i] = 0;
            Instance._lastHitIdx[i] = 0;
            Instance._lastHitIsLast[i] = false;
            Instance._lastHitIsRanged[i] = false;
            Instance._lastHitIsHeavy[i] = false;
            Instance._lastHitBlocked[i] = false;
            var prevF = GetFighter(i);
            if (prevF != null && prevF.MoveSequencer != null)
            {
                ToggleStatusMove(prevF.MoveSequencer, "status_bleed", false, ref Instance._fxBleedActive[i]);
                ToggleStatusMove(prevF.MoveSequencer, "status_burn", false, ref Instance._fxBurnActive[i]);
                ToggleStatusMove(prevF.MoveSequencer, "status_shock", false, ref Instance._fxShockActive[i]);
                ToggleStatusMove(prevF.MoveSequencer, "status_unstoppable", false, ref Instance._fxUnstopActive[i]);
            }
            else
            {
                Instance._fxBleedActive[i] = false;
                Instance._fxBurnActive[i] = false;
                Instance._fxShockActive[i] = false;
                Instance._fxUnstopActive[i] = false;
            }
            Instance._trackedBuffCounts[i].Clear();
        }
        Instance._lastTickMs = 0;
        _registeredFighters.Clear();
        TftfCombatWeatherFx.StopImmediate();
        TftfSkillDispatcher.Shared.ResetFight();
        TftfMuseumHacks.ResetFightState();
        Instance._activeSpecialQid = ReadActiveSpecialQuestId();
        var p0 = GetFighter(0);
        if (Instance._activeSpecialQid == "1.1.6")
        {
            if (p0 != null && p0.Attributes != null && p0.Attributes.MaxMana > 0f)
                p0.ApplyManaGain(-p0.Attributes.MaxMana);
            Debug.Log("[FEMBOTS] 1.1.6 active: player specials and mana gain disabled");
        }
        else if (Instance._activeSpecialQid == "1.1.7")
        {
            Debug.Log("[PICNIC] 1.1.7 active: only ranged attacks damage enemies");
        }
        else if (p0 != null && p0.Attributes != null && TftfMuseumHacks.ShouldStartFullPower())
            p0.ApplyManaGain(p0.Attributes.MaxMana);
        TftfMuseumHacks.ApplyEnemyAiFreeze(GetFighter(1));
    }

    public static void OnTick(PlayerController pc)
    {
        EnsureRegistered();
        if (GetFighterIndex(pc) != 0) return;
        long now = Instance.NowMs();
        if (now - Instance._lastTickMs < 33) return;
        Instance._lastTickMs = now;
        if (Instance._activeSpecialQid == "1.1.6" && pc != null && pc.Attributes != null && pc.Attributes.NormalizedMana > 0.0001f)
            pc.ApplyManaGain(-pc.Attributes.MaxMana);
        TftfMuseumHacks.ApplyEnemyAiFreeze(GetFighter(1));

        // Drive active power leaks (drain mana per 0.5s tick)
        for (int i = 0; i < 2; i++)
        {
            if (Instance._powerLeakEndMs[i] > now && Instance._powerLeakStep[i] > 0f)
            {
                if (now - Instance._lastPowerLeakMs[i] >= 500)
                {
                    Instance._lastPowerLeakMs[i] = now;
                    Instance.AddMana(i, -Instance._powerLeakStep[i] * 0.5f);
                }
            }
        }

        TftfSkillDispatcher.Shared.Tick(now);

        // Detect naturally expired buffs on both fighters and notify handlers (e.g. Dead End passive)
        for (int i = 0; i < 2; i++)
            Instance.TrackExpiredBuffs(i, GetFighter(i));

        // Sync looping DOT visual status FX (bleed / burn / shock) on both fighters
        for (int i = 0; i < 2; i++)
            Instance.SyncDotStatusFx(i, GetFighter(i));
    }

    private void DecrementTrackedBuff(int p, string modId, int amount)
    {
        if (p < 0 || p > 1 || string.IsNullOrEmpty(modId) || amount <= 0) return;
        int cur;
        if (_trackedBuffCounts[p].TryGetValue(modId, out cur))
        {
            int next = cur - amount;
            if (next <= 0) _trackedBuffCounts[p].Remove(modId);
            else _trackedBuffCounts[p][modId] = next;
        }
    }

    private void TrackExpiredBuffs(int p, PlayerController f)
    {
        if (p < 0 || p > 1 || f == null || f.IsDead) return;
        var curCounts = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        if (f.BuffsController != null && f.BuffsController.Buffs != null)
        {
            var list = f.BuffsController.Buffs;
            for (int i = 0; i < list.Count; i++)
            {
                var b = list[i];
                if (b == null || b.IsStopped || b.ModType != BuffModTypes.buff || string.IsNullOrEmpty(b.ID))
                    continue;
                int c;
                curCounts.TryGetValue(b.ID, out c);
                curCounts[b.ID] = c + 1;
            }
        }
        List<string> expired = null;
        foreach (var kv in _trackedBuffCounts[p])
        {
            int cur;
            curCounts.TryGetValue(kv.Key, out cur);
            if (cur < kv.Value)
            {
                if (expired == null) expired = new List<string>();
                for (int k = 0; k < kv.Value - cur; k++)
                    expired.Add(kv.Key);
            }
        }
        _trackedBuffCounts[p].Clear();
        foreach (var kv in curCounts)
            _trackedBuffCounts[p][kv.Key] = kv.Value;

        if (expired != null)
        {
            for (int i = 0; i < expired.Count; i++)
                TftfSkillDispatcher.Shared.NotifyBuffEnded(p, expired[i], false);
        }
    }

    private void SyncDotStatusFx(int p, PlayerController f)
    {
        if (f == null || f.MoveSequencer == null) return;
        bool alive = !f.IsDead && (f.Attributes == null || f.Attributes.Health > 0f);
        bool hasBleed = false, hasBurn = false, hasAcid = false, hasShock = false, hasUnstop = false;

        if (alive && f.BuffsController != null && f.BuffsController.Buffs != null)
        {
            var list = f.BuffsController.Buffs;
            for (int i = 0; i < list.Count; i++)
            {
                var b = list[i];
                if (b == null || b.IsStopped || string.IsNullOrEmpty(b.BuffType)) continue;
                if (string.Equals(b.BuffType, "dmg_bleed", StringComparison.OrdinalIgnoreCase))
                    hasBleed = true;
                else if (string.Equals(b.BuffType, "dmg_burn", StringComparison.OrdinalIgnoreCase))
                {
                    bool isAcid =
                        (!string.IsNullOrEmpty(b.ID) && b.ID.IndexOf("acid", StringComparison.OrdinalIgnoreCase) >= 0) ||
                        (!string.IsNullOrEmpty(b.AppearanceID) && b.AppearanceID.IndexOf("acid", StringComparison.OrdinalIgnoreCase) >= 0);
                    if (isAcid) hasAcid = true;
                    else hasBurn = true;
                }
                else if (string.Equals(b.BuffType, "dmg_shock", StringComparison.OrdinalIgnoreCase))
                    hasShock = true;
                else if (string.Equals(b.BuffType, "unstoppable", StringComparison.OrdinalIgnoreCase))
                    hasUnstop = true;
            }
        }
        if (alive && IsUnstoppable(p)) hasUnstop = true;
        // Also corrode the opponent with sizzling acid smoke during Acid Storm's rain weather
        if (alive && TftfCombatWeatherFx.IsAcidRainActive && TftfCombatWeatherFx.RainOwnerIndex != p)
            hasAcid = true;

        ToggleStatusMove(f.MoveSequencer, "status_bleed", hasBleed, ref _fxBleedActive[p]);
        ToggleStatusMove(f.MoveSequencer, "status_burn", hasBurn, ref _fxBurnActive[p]);
        ToggleStatusMove(f.MoveSequencer, "status_shock", hasShock, ref _fxShockActive[p]);
        ToggleStatusMove(f.MoveSequencer, "status_unstoppable", hasUnstop, ref _fxUnstopActive[p]);
        TftfCombatWeatherFx.SetBotAcidCorrode(p, hasAcid);
    }

    private static void ToggleStatusMove(EB.MoveEditor.MoveSequencer seq, string moveName, bool shouldBeActive, ref bool active)
    {
        if (shouldBeActive == active) return;
        try
        {
            if (shouldBeActive) seq.EnterMove(moveName);
            else seq.ExitMove(moveName);
            active = shouldBeActive;
        }
        catch (Exception ex)
        {
            Debug.LogWarning("[DOT_FX] ToggleStatusMove(" + moveName + ", " + shouldBeActive + ") failed: " + ex.Message);
            active = shouldBeActive;
        }
    }

    public static bool IsUnstoppable(PlayerController pc)
    {
        int idx = GetFighterIndex(pc);
        if (idx < 0) return false;
        long now = Instance.NowMs();
        return (Instance._unstopEndMs[idx] > now) || (Instance._dashUnstopEndMs[idx] > now);
    }

    public static bool IsStunned(PlayerController pc)
    {
        int idx = GetFighterIndex(pc);
        if (idx < 0) return false;
        return Instance._stunEndMs[idx] > Instance.NowMs();
    }

    public static bool CheckEvade(PlayerController defender, HitData hitData, out bool shouldEvade)
    {
        EnsureRegistered();
        shouldEvade = false;
        int tp = GetFighterIndex(defender);
        if (tp < 0 || hitData == null) return false;
        bool isRanged = (hitData.AttackType & AttackType.Ranged) != 0;
        var ctx = new SkillEvadeContext
        {
            PlayerIndex = tp,
            BotId = Instance.GetBotId(tp),
            IsRanged = isRanged
        };
        bool handled = TftfSkillDispatcher.Shared.CheckEvade(ctx, out shouldEvade);
        if (handled && shouldEvade)
        {
            if (TftfAutotest.IsActive)
                Debug.Log("[AUTOTEST_EVADE] target=P" + tp + " ranged=" + (isRanged ? 1 : 0));
            TftfSkillDispatcher.Shared.NotifyEvadeTriggered(tp, isRanged);
        }
        return handled;
    }

    public static bool CheckReflectProj(PlayerController defender, out float reflectMod)
    {
        EnsureRegistered();
        reflectMod = 0f;
        int tp = GetFighterIndex(defender);
        if (tp < 0) return false;
        return TftfSkillDispatcher.Shared.CheckReflectProj(tp, out reflectMod);
    }

    public static bool CheckRangedPierce(PlayerController defender, HitData hitData)
    {
        EnsureRegistered();
        int tp = GetFighterIndex(defender);
        if (tp < 0 || hitData == null) return false;
        return TftfSkillDispatcher.Shared.CheckRangedPierce(tp, MapAttackLevel(hitData.AttackLevel));
    }

    public static void OnHitBegin()
    {
        EnsureRegistered();
        Instance._currentHitIsLast = false;
        TftfSkillDispatcher.Shared.NotifyHitBegin();
    }

    public static void OnHitBegin(PlayerController attacker, PlayerController target, HitData hitData, bool isBlocked)
    {
        EnsureRegistered();
        Instance._currentHitIsLast = false;
        int ap = GetFighterIndex(attacker);
        if (ap >= 0 && hitData != null)
        {
            int spIdx = 0;
            if (hitData.AttackLevel == AttackLevel.Special1) spIdx = 1;
            else if (hitData.AttackLevel == AttackLevel.Special2) spIdx = 2;
            else if (hitData.AttackLevel == AttackLevel.Special3) spIdx = 3;

            int hitIdx = hitData.HitIndex;
            if (spIdx > 0 && hitIdx < Instance._spHitCount[ap])
                hitIdx = Instance._spHitCount[ap];

            bool isHeavy = hitData.AttackLevel == AttackLevel.Heavy;
            bool isRanged = (hitData.AttackType & AttackType.Ranged) != 0;
            bool isLastHit = hitData.DeathBlow || isHeavy;

            Instance._currentHitIsLast = isLastHit;
            Instance._lastSpecialIdx[ap] = spIdx;
            Instance._lastHitIdx[ap] = hitIdx;
            Instance._lastHitIsLast[ap] = isLastHit;
            Instance._lastHitIsRanged[ap] = isRanged;
            Instance._lastHitIsHeavy[ap] = isHeavy;
            Instance._lastHitBlocked[ap] = isBlocked;
        }
        TftfSkillDispatcher.Shared.NotifyHitBegin();
    }

    public static void SetLastHitBlocked(PlayerController attacker, bool isBlocked)
    {
        int ap = GetFighterIndex(attacker);
        if (ap >= 0) Instance._lastHitBlocked[ap] = isBlocked;
    }

    public static bool CheckAiSpecialBait(PlayerController pc)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        return idx >= 0 && TftfSkillDispatcher.Shared.CheckAiSpecialBait(idx);
    }

    public static bool CheckUnblockable(PlayerController attacker, HitData hitData, out bool unblockable)
    {
        EnsureRegistered();
        unblockable = false;
        int ap = GetFighterIndex(attacker);
        if (ap < 0) return false;
        if (hitData != null)
            Instance._currentHitIsLast = hitData.DeathBlow || hitData.AttackLevel == AttackLevel.Heavy;
        return TftfSkillDispatcher.Shared.CheckUnblockable(ap, out unblockable);
    }

    public static bool CheckUnblockable(PlayerController attacker, out bool unblockable)
    {
        return CheckUnblockable(attacker, null, out unblockable);
    }

    public static float GetCritChanceBonus(PlayerController attacker, HitData hitData)
    {
        EnsureRegistered();
        int ap = GetFighterIndex(attacker);
        if (ap < 0 || hitData == null) return 0f;
        int atkLevel = MapAttackLevel(hitData.AttackLevel);
        if (atkLevel == 0) atkLevel = 1;
        int hitIdx = hitData.HitIndex;
        if (atkLevel >= 16 && hitIdx < Instance._spHitCount[ap]) hitIdx = Instance._spHitCount[ap];
        bool isLastHit = hitData.DeathBlow || hitData.AttackLevel == AttackLevel.Heavy;
        Instance._currentHitIsLast = isLastHit;
        float bonus = TftfSkillDispatcher.Shared.GetCritChanceBonus(ap, atkLevel, hitIdx, isLastHit);
        if (attacker != null && attacker.Attributes != null &&
            attacker.Attributes.CritRating <= 0.01f && attacker.Attributes.CritChanceModifier <= 0.01f)
        {
            bonus += 0.20f;
        }
        if (attacker != null && attacker.BuffsController != null && attacker.BuffsController.Buffs != null)
        {
            var buffs = attacker.BuffsController.Buffs;
            for (int i = 0; i < buffs.Count; i++)
            {
                var b = buffs[i];
                if (b != null && !b.IsStopped && b.BuffType == "crit_rate")
                    bonus += b.Amount;
            }
        }
        return bonus;
    }

    public static float GetCritDamageBonus(PlayerController attacker, HitData hitData)
    {
        EnsureRegistered();
        int ap = GetFighterIndex(attacker);
        if (ap < 0 || hitData == null) return 0f;
        float bonus = TftfSkillDispatcher.Shared.GetCritDamageBonus(ap, MapAttackLevel(hitData.AttackLevel));
        if (attacker != null && attacker.BuffsController != null && attacker.BuffsController.Buffs != null)
        {
            var buffs = attacker.BuffsController.Buffs;
            for (int i = 0; i < buffs.Count; i++)
            {
                var b = buffs[i];
                if (b != null && !b.IsStopped && (b.BuffType == "crit_damage" || b.BuffType == "crit_dmg"))
                    bonus += b.Amount;
            }
        }
        return bonus;
    }

    public static float GetPowerGainRateMult(PlayerController pc)
    {
        return GetPowerGainRateMult(pc, false);
    }

    public static float GetPowerGainRateMult(PlayerController pc, bool isDefender)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx < 0) return 1.0f;
        if (idx == 0 && Instance._activeSpecialQid == "1.1.6") return 0f;
        if (Instance._powerLockEndMs[idx] > Instance.NowMs()) return 0f;
        return TftfSkillDispatcher.Shared.GetPowerGainRateMult(idx, isDefender) * TftfMuseumHacks.GetManaGainMultiplier(idx);
    }

    public static float GetProjectileSpeedMult(PlayerController owner, HitData hitData)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(owner);
        if (idx < 0) return 1.0f;
        bool isHeavy = hitData != null && hitData.AttackLevel == AttackLevel.Heavy;
        float mult = TftfSkillDispatcher.Shared.GetProjectileSpeedMult(idx, isHeavy);
        if (Instance._rangedBoostEndMs[idx] > Instance.NowMs() && Instance._rangedSpeedBonus[idx] > 0f)
            mult *= (1.0f + Instance._rangedSpeedBonus[idx]);
        return mult;
    }

    public static float FilterDamage(PlayerController target, float amount)
    {
        EnsureRegistered();
        int tp = GetFighterIndex(target);
        if (tp < 0 || amount <= 0f) return amount;
        if (tp == 0 && TftfMuseumHacks.IsPlayerInvincible()) return 0f;
        float filtered = TftfSkillDispatcher.Shared.FilterDamage(tp, amount);
        return filtered < 0f ? 0f : filtered;
    }

    public static void OnHitConnected(PlayerController attacker, PlayerController target, HitData hitData, HitResultData result, bool isBlocked, bool isCrit)
    {
        EnsureRegistered();
        int ap = GetFighterIndex(attacker);
        int tp = GetFighterIndex(target);
        if (ap < 0 || tp < 0 || ap == tp || hitData == null || result == null) return;

        int spIdx = 0;
        if (hitData.AttackLevel == AttackLevel.Special1) spIdx = 1;
        else if (hitData.AttackLevel == AttackLevel.Special2) spIdx = 2;
        else if (hitData.AttackLevel == AttackLevel.Special3) spIdx = 3;

        bool isRanged = (hitData.AttackType & AttackType.Ranged) != 0;
        bool isMelee = (hitData.AttackType & AttackType.Melee) != 0;
        bool isHeavy = hitData.AttackLevel == AttackLevel.Heavy;
        int actionType = MapAttackLevel(hitData.AttackLevel);

        // Apply active ranged boost (e.g. Arcee SP1)
        float dmg = result.Damage;
        if (isRanged && Instance._rangedBoostEndMs[ap] > Instance.NowMs() && Instance._rangedDmgBonus[ap] > 0f)
            dmg *= (1.0f + Instance._rangedDmgBonus[ap]);

        // Apply dynamic crit damage bonus if crit
        if (isCrit)
        {
            float critDmgBonus = GetCritDamageBonus(attacker, hitData);
            if (critDmgBonus > 0f) dmg *= (1.0f + critDmgBonus);
        }

        int hitIdx = hitData.HitIndex;
        if (spIdx > 0)
        {
            if (hitIdx < Instance._spHitCount[ap]) hitIdx = Instance._spHitCount[ap];
            Instance._spHitCount[ap]++;
        }

        bool isLastHit = hitData.DeathBlow || isHeavy;
        Instance._lastSpecialIdx[ap] = spIdx;
        Instance._lastHitIdx[ap] = hitIdx;
        Instance._lastHitIsLast[ap] = isLastHit;
        Instance._lastHitIsRanged[ap] = isRanged;
        Instance._lastHitIsHeavy[ap] = isHeavy;
        Instance._lastHitBlocked[ap] = isBlocked;

        var ctx = new SkillHitContext
        {
            AttackerIndex = ap,
            TargetIndex = tp,
            AttackerBotId = Instance.GetBotId(ap),
            TargetBotId = Instance.GetBotId(tp),
            BaseDamage = dmg,
            ModifiedDamage = dmg,
            ArmorPenetration = 0f,
            HitFlags = (uint)result.Flags,
            ActionType = actionType,
            SpecialIndex = spIdx,
            HitIndex = hitIdx,
            IsLastHit = isLastHit,
            IsHeavy = isHeavy,
            IsRanged = isRanged,
            IsMelee = isMelee,
            IsCrit = isCrit,
            IsBlocked = isBlocked
        };
        TftfSkillDispatcher.Shared.NotifyHitConnected(ctx);
        if (attacker != null && attacker.BuffsController != null && attacker.BuffsController.Buffs != null)
        {
            var abuffs = attacker.BuffsController.Buffs;
            for (int i = 0; i < abuffs.Count; i++)
            {
                var b = abuffs[i];
                if (b != null && !b.IsStopped && (b.BuffType == "armor_pierce" || b.BuffType == "armor_pen"))
                    ctx.ArmorPenetration += b.Amount;
            }
        }
        if (spIdx == 3)
        {
            if (isLastHit) Instance._sp3HadLastHit[ap] = true;
            Instance._sp3LastCtx[ap] = ctx;
        }
        if (ctx.ArmorPenetration > 0f && target.Attributes != null && target.Attributes.ArmorRating > 0f)
        {
            float penBonus = Mathf.Clamp(ctx.ArmorPenetration, 0f, 1.0f) * 0.25f;
            ctx.ModifiedDamage *= (1.0f + penBonus);
        }
        result.Damage = ctx.ModifiedDamage;
        if (TftfMuseumHacks.IsWhackAMoleEnabled())
        {
            TftfWhackAMoleFx.NotifyHit(target, tp, isHeavy, spIdx > 0, isBlocked);
        }
        if (ap == 0 && tp == 1 && Instance._activeSpecialQid == "1.1.7" && !isRanged && result.Damage > 0f)
        {
            Debug.Log("[PICNIC_DMG] blocked non-ranged hit dmg=" + result.Damage.ToString("0.0") + " -> 0 (sp=" + spIdx + " heavy=" + (isHeavy ? 1 : 0) + ")");
            result.Damage = 0f;
        }
        if (TftfAutotest.IsActive)
        {
            TftfAutotest.RecordHitDamage(tp, result.Damage);
            Debug.Log("[AUTOTEST_HIT] attacker=P" + ap + " target=P" + tp +
                " sp=" + spIdx + " heavy=" + (isHeavy ? 1 : 0) +
                " ranged=" + (isRanged ? 1 : 0) + " crit=" + (isCrit ? 1 : 0) +
                " blocked=" + (isBlocked ? 1 : 0) + " last=" + (ctx.IsLastHit ? 1 : 0) +
                " hit_idx=" + hitIdx + " dmg=" + result.Damage.ToString("0.0"));
        }
    }

    public static void OnSpecialState(PlayerController pc, int spLevel, bool entered)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0)
        {
            int spAct = spLevel == 1 ? 16 : (spLevel == 2 ? 32 : 64);
            if (entered)
            {
                TftfMuseumHacks.ConsumeForcedSpecialLevel(idx);
                Instance._spHitCount[idx] = 0;
                Instance._currentAction[idx] = spAct;
                if (spLevel == 3)
                {
                    Instance._sp3HadLastHit[idx] = false;
                    Instance._sp3LastCtx[idx] = null;
                }
                TftfSkillDispatcher.Shared.NotifyAttackStart(idx, spAct);
            }
            else if (spLevel == 3 && Instance._spHitCount[idx] > 0 && !Instance._sp3HadLastHit[idx] && Instance._sp3LastCtx[idx] != null)
            {
                var lastCtx = Instance._sp3LastCtx[idx];
                lastCtx.IsLastHit = true;
                lastCtx.BaseDamage = 0f;
                lastCtx.ModifiedDamage = 0f;
                Instance._sp3HadLastHit[idx] = true;
                TftfSkillDispatcher.Shared.NotifyHitConnected(lastCtx);
            }
            TftfSkillDispatcher.Shared.NotifySpecialState(idx, spLevel, entered);
            SyncSkywarpSpecialAnim(pc, idx, spLevel, entered);
            if (spLevel == 3)
            {
                if (entered)
                {
                    TftfCombatWeatherFx.SetCutscenePaused(true);
                }
                else
                {
                    TftfCombatWeatherFx.SetCutscenePaused(false);
                    string sp3Bid = Instance.GetBotId(idx) ?? "";
                    if (sp3Bid.IndexOf("acidstorm", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        TftfCombatWeatherFx.StartAcidRain(15f, idx);
                    }
                }
            }
        }
    }

    private static readonly AnimatorOverrideController[] _swAoc = new AnimatorOverrideController[2];
    private static readonly AnimationClip[] _swOrigSp1 = new AnimationClip[2];
    private static readonly AnimationClip[] _swOrigSp2 = new AnimationClip[2];
    private static readonly AnimationClip[] _swAltSp1 = new AnimationClip[2];
    private static readonly AnimationClip[] _swAltSp2 = new AnimationClip[2];

    private static void SyncSkywarpSpecialAnim(PlayerController pc, int idx, int spLevel, bool entered)
    {
        if (pc == null || idx < 0 || idx > 1 || (spLevel != 1 && spLevel != 2)) return;
        string bid = Instance.GetBotId(idx) ?? "";
        if (bid.IndexOf("skywarp", StringComparison.OrdinalIgnoreCase) < 0) return;
        try
        {
            Animator anim = pc.Animator;
            if (anim == null) return;
            AnimatorOverrideController aoc = anim.runtimeAnimatorController as AnimatorOverrideController;
            if (aoc == null) return;
            if (_swAoc[idx] != aoc)
            {
                // Clone per-fighter override controller so swapping clips never leaks across instances
                var cloned = new AnimatorOverrideController(aoc.runtimeAnimatorController);
                var pairs = new List<KeyValuePair<AnimationClip, AnimationClip>>(aoc.overridesCount);
                aoc.GetOverrides(pairs);
                cloned.ApplyOverrides(pairs);
                anim.runtimeAnimatorController = cloned;
                aoc = cloned;
                _swAoc[idx] = aoc;
                _swOrigSp1[idx] = aoc["char_attackSpecial_01"];
                _swOrigSp2[idx] = aoc["char_attackSpecial_02"];
                _swAltSp1[idx] = aoc["char_misc_01"];
                _swAltSp2[idx] = aoc["char_misc_02"];
            }
            bool useAlt = entered && Tftf.Skills.Bots.SkywarpSkill.IsTeleportActive(idx);
            if (spLevel == 1 && _swAltSp1[idx] != null && _swOrigSp1[idx] != null)
            {
                aoc["char_attackSpecial_01"] = useAlt ? _swAltSp1[idx] : _swOrigSp1[idx];
            }
            else if (spLevel == 2 && _swAltSp2[idx] != null && _swOrigSp2[idx] != null)
            {
                aoc["char_attackSpecial_02"] = useAlt ? _swAltSp2[idx] : _swOrigSp2[idx];
            }
        }
        catch (Exception ex)
        {
            Debug.LogWarning("[SKYWARP_ANIM] SyncSkywarpSpecialAnim failed: " + ex.Message);
        }
    }

    public static void OnAttackStart(PlayerController pc, int actionType, bool isDash = false)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0)
        {
            long now = Instance.NowMs();
            Instance._currentAction[idx] = actionType;
            bool dashing = isDash || (pc != null && (pc.IsDashing || pc.IsDashAttacking));
            if (actionType == 1)
                Instance._comboLightIdx[idx] = (pc.LightAttackIndex == 0) ? 4 : pc.LightAttackIndex;
            else if (actionType == 2)
            {
                if (dashing)
                {
                    Instance._comboLightIdx[idx] = 0;
                    Instance._comboMediumIdx[idx] = 1;
                    Instance._lastDashMs[idx] = now;
                }
                else
                {
                    Instance._comboMediumIdx[idx] = (pc != null && pc.MediumAttackIndex == 0) ? 2 : (pc != null ? pc.MediumAttackIndex : 1);
                }
            }
            if (actionType == 1 || actionType == 2 || actionType == 4) Instance._lastMeleeMs[idx] = now;
            Instance._inDashEnter[idx] = isDash;
            try
            {
                TftfSkillDispatcher.Shared.NotifyAttackStart(idx, actionType);
            }
            finally
            {
                Instance._inDashEnter[idx] = false;
            }
        }
    }

    public static void OnAttackEnded(PlayerController pc, int attackLevel)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0) TftfSkillDispatcher.Shared.NotifyAttackEnded(idx, attackLevel);
    }

    public static void OnAttackEnded(PlayerController attacker, HitResultData data)
    {
        EnsureRegistered();
        int ap = GetFighterIndex(attacker);
        if (ap < 0 || data == null) return;
        int tp = 1 - ap;
        uint flags = (uint)data.Flags;
        bool hasLand = (flags & (HitResultFlagBits.Hit | HitResultFlagBits.Blocked | HitResultFlagBits.Cancelled | HitResultFlagBits.Reflected)) != 0;
        bool hasMiss = (flags & (HitResultFlagBits.Missed | HitResultFlagBits.Evaded | HitResultFlagBits.Avoided | HitResultFlagBits.Invulnerable)) != 0;
        var ctx = new SkillAttackEndContext
        {
            AttackerIndex = ap,
            TargetIndex = tp,
            AttackerBotId = Instance.GetBotId(ap),
            TargetBotId = Instance.GetBotId(tp),
            EventId = data.Id,
            AttackLevel = MapAttackLevel(data.AttackLevel),
            HitIndex = data.HitIndex,
            AttackCount = data.AttackCount,
            Flags = flags,
            IsLastHit = (flags & HitResultFlagBits.LastHit) != 0,
            IsMissed = !hasLand && hasMiss,
            Damage = data.Damage
        };
        TftfSkillDispatcher.Shared.NotifyAttackEnded(ctx);
    }

    public static void OnBlockState(PlayerController pc, bool entered)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0)
        {
            Instance._blockEnterMs[idx] = entered ? Instance.NowMs() : 0;
            TftfSkillDispatcher.Shared.NotifyBlockState(idx, entered);
        }
    }

    public static void OnDodgeEnter(PlayerController pc, bool isSidestep)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0)
        {
            long now = Instance.NowMs();
            if (isSidestep) Instance._lastSidestepMs[idx] = now;
            else Instance._lastBackdashMs[idx] = now;
            TftfSkillDispatcher.Shared.NotifyDodgeEnter(idx, isSidestep);
        }
    }

    public static void OnHitReactEnter(PlayerController pc)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0) TftfSkillDispatcher.Shared.NotifyHitReactEnter(idx);
    }

    public static void OnHitReactExit(PlayerController pc)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0) TftfSkillDispatcher.Shared.NotifyHitReactExit(idx);
    }

    public static bool CheckBuffGate(PlayerController targetPc, string modId)
    {
        EnsureRegistered();
        int tp = GetFighterIndex(targetPc);
        if (tp < 0 || string.IsNullOrEmpty(modId)) return true;
        int ap = 1 - tp;
        var ctx = new SkillBuffGateContext
        {
            ModifierId = modId,
            TargetPlayerIndex = tp,
            CurrentSpecialIndex = Instance._lastSpecialIdx[ap],
            LastHitIndex = Instance._lastHitIdx[ap],
            CurrentHitIsLast = Instance._lastHitIsLast[ap],
            LastHitBlocked = Instance._lastHitBlocked[ap],
            AllowApplication = true
        };
        if (TftfSkillDispatcher.Shared.CheckBuffGate(ctx))
            return ctx.AllowApplication;
        return true;
    }

    public static void OnBuffApplied(PlayerController targetPc, string modId)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(targetPc);
        if (idx >= 0 && !string.IsNullOrEmpty(modId))
            TftfSkillDispatcher.Shared.NotifyBuffApplied(idx, modId);
    }

    public static bool CheckTestRoll(StatModifier statMod, float roll, float chance, out bool rollResult)
    {
        EnsureRegistered();
        rollResult = false;
        if (statMod == null || statMod.Modifier == null || statMod.Owner == null) return false;
        var ownerPc = statMod.Owner.GetComponent<PlayerController>();
        int ownerIdx = GetFighterIndex(ownerPc);
        if (ownerIdx < 0) return false;
        var ctx = new SkillTestRollContext
        {
            ModifierId = statMod.Modifier.ID,
            OwnerBotId = Instance.GetBotId(ownerIdx),
            OwnerPlayerIndex = ownerIdx,
            TargetPlayerIndex = 1 - ownerIdx,
            CurrentSpecialIndex = Instance._lastSpecialIdx[ownerIdx],
            LastHitIndex = Instance._lastHitIdx[ownerIdx],
            CurrentHitIsLast = Instance._lastHitIsLast[ownerIdx],
            IsRanged = Instance._lastHitIsRanged[ownerIdx],
            IsHeavy = Instance._lastHitIsHeavy[ownerIdx],
            Roll = roll,
            Chance = chance
        };
        return TftfSkillDispatcher.Shared.CheckTestRoll(ctx, out rollResult);
    }

    public static void NotifyTestRollPost(StatModifier statMod, float roll, float chance, bool rollResult)
    {
        EnsureRegistered();
        if (statMod == null || statMod.Modifier == null || statMod.Owner == null) return;
        var ownerPc = statMod.Owner.GetComponent<PlayerController>();
        int ownerIdx = GetFighterIndex(ownerPc);
        if (ownerIdx < 0) return;
        var ctx = new SkillTestRollContext
        {
            ModifierId = statMod.Modifier.ID,
            OwnerBotId = Instance.GetBotId(ownerIdx),
            OwnerPlayerIndex = ownerIdx,
            TargetPlayerIndex = 1 - ownerIdx,
            CurrentSpecialIndex = Instance._lastSpecialIdx[ownerIdx],
            LastHitIndex = Instance._lastHitIdx[ownerIdx],
            CurrentHitIsLast = Instance._lastHitIsLast[ownerIdx],
            IsRanged = Instance._lastHitIsRanged[ownerIdx],
            IsHeavy = Instance._lastHitIsHeavy[ownerIdx],
            Roll = roll,
            Chance = chance
        };
        TftfSkillDispatcher.Shared.NotifyTestRollPost(ctx, rollResult);
    }

    // === ISkillBridge implementation ===
    public long NowMs() { return (long)(Time.time * 1000f); }
    public float RandomFloat() { return UnityEngine.Random.value; }

    public string GetBotId(int playerIndex)
    {
        if (playerIndex < 0 || playerIndex > 1 || !BattleArbiter.IsInitialized) return "";
        var fd = BattleArbiter.Instance.FightData;
        if (fd == null || fd.Fighters == null || playerIndex >= fd.Fighters.Length) return "";
        var bp = fd.Fighters[playerIndex].Blueprint;
        return bp != null && bp.Character != null ? bp.Character : "";
    }

    public int GetBotClass(int playerIndex)
    {
        var f = GetFighter(playerIndex);
        if (f == null || f.Attributes == null) return BotClassMask.None;
        string name = f.Attributes.Class.ToString().ToLowerInvariant();
        if (name.IndexOf("braw") >= 0) return BotClassMask.Brawler;
        if (name.IndexOf("tact") >= 0) return BotClassMask.Tactician;
        if (name.IndexOf("scou") >= 0) return BotClassMask.Scout;
        if (name.IndexOf("demo") >= 0) return BotClassMask.Demolition;
        if (name.IndexOf("warr") >= 0) return BotClassMask.Warrior;
        if (name.IndexOf("tech") >= 0) return BotClassMask.Tech;
        return BotClassMask.None;
    }

    public string GetBotFaction(int playerIndex)
    {
        string bid = GetBotId(playerIndex).ToLowerInvariant();
        if (bid.IndexOf("megatron") >= 0 || bid.IndexOf("starscream") >= 0 || bid.IndexOf("soundwave") >= 0 ||
            bid.IndexOf("shockwave") >= 0 || bid.IndexOf("barricade") >= 0 || bid.IndexOf("bonecrusher") >= 0 ||
            bid.IndexOf("motormaster") >= 0 || bid.IndexOf("ramjet") >= 0 || bid.IndexOf("thundercracker") >= 0 ||
            bid.IndexOf("skywarp") >= 0 || bid.IndexOf("galvatron") >= 0 || bid.IndexOf("cyclonus") >= 0 ||
            bid.IndexOf("bludgeon") >= 0 || bid.IndexOf("blackout") >= 0 || bid.IndexOf("grindor") >= 0 ||
            bid.IndexOf("mixmaster") >= 0 || bid.IndexOf("nemesis") >= 0 || bid.IndexOf("waspinator") >= 0 ||
            bid.IndexOf("scorponok") >= 0 || bid.IndexOf("tantrum") >= 0 || bid.IndexOf("kickback") >= 0 ||
            bid.IndexOf("slipstream") >= 0 || bid.IndexOf("deadend") >= 0 || bid.IndexOf("dragstrip") >= 0 ||
            bid.IndexOf("breakdown") >= 0 || bid.IndexOf("swindle") >= 0 || bid.IndexOf("onslaught") >= 0 ||
            bid.IndexOf("dirge") >= 0 || bid.IndexOf("blitzwing") >= 0 || bid.IndexOf("necrotronus") >= 0 ||
            bid.IndexOf("soundblaster") >= 0 || bid.IndexOf("acidstorm") >= 0 || bid.IndexOf("sunstorm") >= 0 ||
            bid.IndexOf("ionstorm") >= 0 || bid.IndexOf("novastorm") >= 0 || bid.IndexOf("bitstream") >= 0 ||
            bid.IndexOf("hotlink") >= 0)
            return "decepticon";
        return "autobot";
    }

    public float GetHp(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.Health : 0f; }
    public float GetMaxHp(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.MaxHealth : 0f; }
    public float GetHpRatio(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.NormalizedHealth : 0f; }
    public float GetAttack(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.Attack : 0f; }
    public float GetBaseAttack(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.BaseAttack : 0f; }
    public float GetBonusAttack(int p) { var f = GetFighter(p); if (f == null || f.Attributes == null) return 0f; float diff = f.Attributes.Attack - f.Attributes.BaseAttack; return diff > 0f ? diff : 0f; }
    public float GetMana(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.NormalizedMana * 3.0f : 0f; }
    public float GetTotalCritChance(int p)
    {
        var f = GetFighter(p);
        if (f == null || f.Attributes == null) return 0f;
        float clamped = f.Attributes.GetCritChance(0f);
        if (f.BuffsController != null && f.BuffsController.Buffs != null)
        {
            float buffSum = 0f;
            var list = f.BuffsController.Buffs;
            for (int i = 0; i < list.Count; i++)
            {
                var b = list[i];
                if (b == null || b.IsStopped || string.IsNullOrEmpty(b.ID)) continue;
                BCGStatModifier def = BCGHelper.GetStatModifier(b.ID);
                if (def != null && def.Type.ToString() == "crit_rate")
                    buffSum += def.Modifier;
            }
            if (buffSum > 0f)
            {
                float est = 0.20f + buffSum;
                if (est > clamped) return est;
            }
        }
        return clamped;
    }

    public float GetOpponentDistance(int p)
    {
        var a = GetFighter(p);
        var b = GetFighter(1 - p);
        return (a != null && b != null) ? Vector3.Distance(a.transform.position, b.transform.position) : 0f;
    }

    public long GetLastDashMs(int p) { return (p >= 0 && p < 2) ? _lastDashMs[p] : 0; }
    public long GetLastSidestepMs(int p) { return (p >= 0 && p < 2) ? _lastSidestepMs[p] : 0; }
    public long GetLastBackdashMs(int p) { return (p >= 0 && p < 2) ? _lastBackdashMs[p] : 0; }
    public long GetLastMeleeMs(int p) { return (p >= 0 && p < 2) ? _lastMeleeMs[p] : 0; }
    public long GetBlockEnterMs(int p) { return (p >= 0 && p < 2) ? _blockEnterMs[p] : 0; }

    public bool IsInMeleeRange(int p) { var f = GetFighter(p); return f != null && f.IsInMeleeRange(); }
    public bool IsInCombo(int p) { var f = GetFighter(p); return f != null && (f.LightAttackIndex != 0 || f.MediumAttackIndex != 0); }
    public bool IsDashAttacking(int p) { var f = GetFighter(p); return f != null && f.IsDashAttacking; }
    public bool IsAttacking(int p) { var f = GetFighter(p); return f != null && f.IsAttacking; }
    public bool IsMeleeAttacking(int p) { var f = GetFighter(p); return f != null && f.IsCurrentState("Attack"); }
    public bool IsHeavyAttacking(int p) { var f = GetFighter(p); return f != null && f.IsHeavyAttacking; }
    public bool IsSpecialAttacking(int p) { var f = GetFighter(p); return f != null && f.IsSpecialAttacking; }
    public bool IsDashing(int p) { if (p >= 0 && p < 2 && _inDashEnter[p]) return true; var f = GetFighter(p); return f != null && f.IsDashing; }
    public bool IsBlocking(int p) { if (p < 0 || p > 1) return false; if (_blockEnterMs[p] > 0) return true; var f = GetFighter(p); return f != null && f.IsBlocking; }
    public bool IsHitReacting(int p) { var f = GetFighter(p); return f != null && f.IsCurrentState("HitReact"); }
    public bool IsCurrentHitLast() { return _currentHitIsLast; }
    public int GetCurrentAction(int p) { return (p >= 0 && p < 2) ? _currentAction[p] : 0; }
    public int GetComboLightIndex(int p) { return (p >= 0 && p < 2) ? _comboLightIdx[p] : 0; }
    public int GetComboMediumIndex(int p) { return (p >= 0 && p < 2) ? _comboMediumIdx[p] : 0; }

    public void AddMana(int p, float delta)
    {
        var f = GetFighter(p);
        if (f != null && f.Attributes != null)
        {
            if (delta > 0f && _powerLockEndMs[p] > NowMs()) return;
            float perBar = f.Attributes.MaxMana > 0f ? (f.Attributes.MaxMana / 3.0f) : 300f;
            f.ApplyManaGain(delta * perBar);
        }
    }

    public void SetMana(int p, float value)
    {
        var f = GetFighter(p);
        if (f == null || f.Attributes == null) return;
        float target = Mathf.Clamp(value, 0f, 3f);
        float cur = GetMana(p);
        float delta = target - cur;
        if (Mathf.Abs(delta) > 0.0001f)
        {
            float perBar = f.Attributes.MaxMana > 0f ? (f.Attributes.MaxMana / 3.0f) : 300f;
            f.ApplyManaGain(delta * perBar);
        }
    }

    public void Heal(int p, float amount)
    {
        if (HasBuff(p, "solus_rune_eternal_night")) return;
        var f = GetFighter(p);
        if (f != null && amount > 0f)
        {
            f.ApplyHealing(amount);
            FloatingText_BuffEffect.Play(amount, f, HudFloatingTextStyleFlags.Healing);
        }
    }

    public void DealDamage(int p, float amount)
    {
        var f = GetFighter(p);
        if (f != null && amount > 0f) f.ApplyDamage(amount, knockoutIfDead: false);
    }

    public void StunPlayer(int targetIndex, float durationSec)
    {
        if (targetIndex < 0 || targetIndex > 1 || durationSec <= 0f) return;
        long endMs = NowMs() + (long)(durationSec * 1000f);
        if (endMs > _stunEndMs[targetIndex]) _stunEndMs[targetIndex] = endMs;
        ApplyBuff(targetIndex, "gp_stun", durationSec);
    }

    private static int _dynModIndex = 9000;
    private static readonly HashSet<int> _registeredFighters = new HashSet<int>();

    private static bool ModBelongsToBot(string bid, string modId)
    {
        if (string.IsNullOrEmpty(bid) || string.IsNullOrEmpty(modId)) return false;
        string b = bid.ToLowerInvariant();
        string m = modId.ToLowerInvariant();
        if (m.StartsWith("gp_") || m.StartsWith("kit_") || m == "my_test_mod") return false;

        // Disambiguate G1 vs Movie variants
        if (b.StartsWith("bumblebee_cin_dotm")) return m.StartsWith("bumblebee_cin_dotm_");
        if (b.StartsWith("bumblebee_gs")) return m.StartsWith("bumblebee_") && !m.StartsWith("bumblebee_cin_dotm_");
        if (b.StartsWith("ironhide_gs")) return m.StartsWith("ironhide_gs_");
        if (b.StartsWith("ironhide_cin")) return m.StartsWith("ironhide_") && !m.StartsWith("ironhide_gs_");
        if (b.StartsWith("megatron_cin_rotf")) return m.StartsWith("megatron_rotf_");
        if (b.StartsWith("megatron_gs")) return m.StartsWith("megatron_") && !m.StartsWith("megatron_rotf_") && !m.StartsWith("megatronus_");
        if (b.StartsWith("optimusprime_cin_tf")) return m.StartsWith("optimusprime_cin_tf_");
        if (b.StartsWith("optimusprime_sg")) return m.StartsWith("optimusprime_sg_");
        if (b.StartsWith("optimusprime_gs")) return m.StartsWith("optimus_") && !m.StartsWith("optimusprime_cin_tf_") && !m.StartsWith("optimusprime_sg_") && !m.StartsWith("optimusprimal_");
        if (b.StartsWith("optimusprimal")) return m.StartsWith("optimusprimal_") || m.StartsWith("primal_");
        if (b.StartsWith("nemesisprime")) return m.StartsWith("nemesisprime_");
        if (b.StartsWith("elita")) return m.StartsWith("elita_");
        if (b.StartsWith("megatronus")) return m.StartsWith("megatronus_");
        if (b.StartsWith("sideswipe_cin")) return m.StartsWith("sideswipe_cin_");
        if (b.StartsWith("sideswipe_gs")) return m.StartsWith("sideswipe_") && !m.StartsWith("sideswipe_cin_");
        if (b.StartsWith("rodimusprime")) return m.StartsWith("rodimus_") || m.StartsWith("rodimusprime_");

        int us = b.IndexOf('_');
        string root = (us > 0) ? b.Substring(0, us) : b;
        return m.StartsWith(root + "_");
    }

    public static void RegisterBotNativeStatMods(PlayerController pc)
    {
        if (pc == null || pc.StatModifierController == null) return;
        int iid = pc.GetInstanceID();
        if (_registeredFighters.Contains(iid)) return;
        if (BCGManager.Instance == null || BCGManager.Instance.StatModifierData == null) return;
        _registeredFighters.Add(iid);
        string bid = "";
        if (pc.CharacterData != null && !string.IsNullOrEmpty(pc.CharacterData.Character))
            bid = pc.CharacterData.Character;
        if (string.IsNullOrEmpty(bid))
        {
            int idx = GetFighterIndex(pc);
            if (idx >= 0) bid = Instance.GetBotId(idx);
        }
        if (string.IsNullOrEmpty(bid) && pc.Id >= 0 && pc.Id <= 1 &&
            BattleArbiter.Instance != null && BattleArbiter.Instance.FightData != null &&
            BattleArbiter.Instance.FightData.Fighters != null &&
            pc.Id < BattleArbiter.Instance.FightData.Fighters.Length &&
            BattleArbiter.Instance.FightData.Fighters[pc.Id].Blueprint != null)
        {
            bid = BattleArbiter.Instance.FightData.Fighters[pc.Id].Blueprint.Character ?? "";
        }
        if (string.IsNullOrEmpty(bid) && pc.gameObject != null)
            bid = pc.gameObject.name.Replace("(Clone)", "").Trim();
        if (string.IsNullOrEmpty(bid)) return;

        var existing = new HashSet<string>();
        if (pc.Attributes != null && pc.Attributes.AttributeData != null && pc.Attributes.AttributeData.StatMods != null)
        {
            var smList = pc.Attributes.AttributeData.StatMods;
            for (int i = 0; i < smList.Count; i++) existing.Add(smList[i]);
        }

        int sigLvl = 0;
        if (pc.Attributes != null)
            sigLvl = pc.Attributes.SignatureLevel;
        else if (pc.Id >= 0 && pc.Id <= 1 && BattleArbiter.Instance != null &&
                 BattleArbiter.Instance.FightData != null &&
                 BattleArbiter.Instance.FightData.Fighters != null &&
                 pc.Id < BattleArbiter.Instance.FightData.Fighters.Length &&
                 BattleArbiter.Instance.FightData.Fighters[pc.Id] != null)
            sigLvl = BattleArbiter.Instance.FightData.Fighters[pc.Id].SigLevel;

        int added = 0;
        foreach (var kv in BCGManager.Instance.StatModifierData)
        {
            string modId = kv.Key;
            if (existing.Contains(modId)) continue;
            if (sigLvl <= 0 && IsSignatureModifier(modId)) continue;
            if (ModBelongsToBot(bid, modId))
            {
                TFormStatModsUtil.RegisterStatModifier(pc.StatModifierController, modId);
                existing.Add(modId);
                added++;
            }
        }
        if (added > 0)
            Debug.Log("[SKILL] Auto-registered " + added + " stat_mods for " + bid + " (sig=" + sigLvl + ")");
    }

    public static bool IsSignatureModifier(string modId)
    {
        if (string.IsNullOrEmpty(modId)) return false;
        return modId.IndexOf("_sig_", StringComparison.OrdinalIgnoreCase) >= 0 ||
               modId.StartsWith("sig_", StringComparison.OrdinalIgnoreCase) ||
               modId.IndexOf("_signature_", StringComparison.OrdinalIgnoreCase) >= 0 ||
               modId.StartsWith("mirage_kers_", StringComparison.OrdinalIgnoreCase);
    }

    public int GetSigLevel(int p)
    {
        if (p < 0 || p > 1 || !BattleArbiter.IsInitialized) return 0;
        var fd = BattleArbiter.Instance.FightData;
        if (fd != null && fd.Fighters != null && p < fd.Fighters.Length && fd.Fighters[p] != null)
            return fd.Fighters[p].SigLevel;
        return 0;
    }

    public int GetTeamSize(int p)
    {
        if (p == 0)
        {
            try
            {
                if (Quests.Presentation.GameboardManager.Instance != null)
                {
                    var aq = Quests.Presentation.GameboardManager.Instance.GetActiveQuest();
                    if (aq != null)
                    {
                        TeamData td = BCGHelper.GetActiveTeam(aq.qid);
                        if (td != null && td.size > 0) return td.size;
                    }
                }
            }
            catch { }
        }
        return 1;
    }

    public void ApplyBuff(int p, string modId, float duration = 0f)
    {
        if (string.IsNullOrEmpty(modId)) return;
        // Global safety gate: unawakened bots (SigLevel <= 0) cannot apply signature buffs or debuffs.
        if (IsSignatureModifier(modId))
        {
            int ownerIdx = IsDebuffModifier(modId) ? (1 - p) : p;
            if (GetSigLevel(ownerIdx) <= 0)
                return;
        }
        var gateCtx = new SkillBuffGateContext
        {
            TargetPlayerIndex = p,
            ModifierId = modId,
            CurrentHitIsLast = IsCurrentHitLast(),
            AllowApplication = true
        };
        if (TftfSkillDispatcher.Shared.CheckBuffGate(gateCtx) && !gateCtx.AllowApplication)
            return;
        bool useDur = duration > 0f || duration < 0f;
        var f = GetFighter(p);
        var opp = GetFighter(1 - p);
        if (f == null || f.StatModifierController == null) return;

        BCGStatModifier def = BCGHelper.GetStatModifier(modId);
        bool targetIsOpp = (def != null && def.Target == BuffTargetTypes.opponent);
        PlayerController src = (targetIsOpp && opp != null && opp.StatModifierController != null) ? opp : f;

        StatModifier sm = src.StatModifierController.GetStatModifier(modId);
        if (sm != null)
        {
            src.StatModifierController.ApplyStatModifier(sm, true, useDur, duration);
            return;
        }
        if (def != null && src.BuffsController != null)
        {
            _dynModIndex++;
            StatModifier dyn = new StatModifier(def, src.BuffsController, def.Modifier, _dynModIndex, BuffValidationLogger.Instance);
            src.StatModifierController.ApplyStatModifier(dyn, true, useDur, duration);
            return;
        }

        int before = CountBuffs(p, modId);
        f.StatModifierController.ApplyStatModifier(modId, true, useDur, duration);
        if (CountBuffs(p, modId) == before && opp != null && opp.StatModifierController != null)
            opp.StatModifierController.ApplyStatModifier(modId, true, useDur, duration);
    }

    public bool HasBuff(int p, string modId)
    {
        var f = GetFighter(p);
        if (f == null || f.BuffsController == null || string.IsNullOrEmpty(modId)) return false;
        var list = f.BuffsController.Buffs;
        if (list != null)
        {
            for (int i = 0; i < list.Count; i++)
            {
                var b = list[i];
                if (b != null && !b.IsStopped &&
                    ((b.ID != null && (b.ID == modId || b.ID.IndexOf(modId, StringComparison.OrdinalIgnoreCase) >= 0)) ||
                     (b.BuffType != null && (b.BuffType == modId || b.BuffType.IndexOf(modId, StringComparison.OrdinalIgnoreCase) >= 0))))
                    return true;
            }
        }
        return false;
    }

    public int CountBuffs(int p, string modId)
    {
        var f = GetFighter(p);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null || string.IsNullOrEmpty(modId)) return 0;
        int count = 0;
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped &&
                ((b.ID != null && (b.ID == modId || b.ID.IndexOf(modId, StringComparison.OrdinalIgnoreCase) >= 0)) ||
                 (b.BuffType != null && b.BuffType == modId)))
                count++;
        }
        return count;
    }

    public float GetBuffDuration(int p, string buffIdSubstr)
    {
        var f = GetFighter(p);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null || string.IsNullOrEmpty(buffIdSubstr)) return 0f;
        float maxRem = 0f;
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped &&
                ((b.ID != null && b.ID.IndexOf(buffIdSubstr, StringComparison.OrdinalIgnoreCase) >= 0) ||
                 (b.BuffType != null && b.BuffType.IndexOf(buffIdSubstr, StringComparison.OrdinalIgnoreCase) >= 0)))
            {
                if (b.TimeRemaining > maxRem) maxRem = b.TimeRemaining;
            }
        }
        return maxRem;
    }

    public void ConsumeBuff(int p, string modId, int count)
    {
        var f = GetFighter(p);
        if (f == null || f.BuffsController == null || count <= 0 || string.IsNullOrEmpty(modId)) return;
        var list = f.BuffsController.Buffs;
        bool hasExact = false;
        if (list != null)
        {
            for (int i = 0; i < list.Count; i++)
            {
                var b = list[i];
                if (b != null && !b.IsStopped && b.ID == modId) { hasExact = true; break; }
            }
        }
        if (hasExact)
        {
            f.BuffsController.RemoveBuffsByID(modId, count);
            DecrementTrackedBuff(p, modId, count);
            return;
        }
        if (list == null) return;
        var matchedIds = new List<string>();
        for (int i = 0; i < list.Count && matchedIds.Count < count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped && !string.IsNullOrEmpty(b.ID) &&
                (b.ID.IndexOf(modId, StringComparison.OrdinalIgnoreCase) >= 0 ||
                 (b.BuffType != null && (b.BuffType == modId || b.BuffType.IndexOf(modId, StringComparison.OrdinalIgnoreCase) >= 0))))
            {
                matchedIds.Add(b.ID);
            }
        }
        for (int i = 0; i < matchedIds.Count; i++)
        {
            f.BuffsController.RemoveBuffsByID(matchedIds[i], 1);
            DecrementTrackedBuff(p, matchedIds[i], 1);
        }
    }

    private static System.Reflection.FieldInfo _fiBuffDuration;
    private static System.Reflection.FieldInfo _fiBuffOrigDuration;
    private static System.Reflection.FieldInfo _fiBuffTime;

    public int FreezeBuff(int p, string modIdSubstr)
    {
        var f = GetFighter(p);
        if (f == null || f.BuffsController == null || string.IsNullOrEmpty(modIdSubstr)) return 0;
        var list = f.BuffsController.Buffs;
        if (list == null) return 0;
        if (_fiBuffDuration == null)
        {
            const System.Reflection.BindingFlags bf = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic;
            _fiBuffDuration = typeof(Buff).GetField("_duration", bf);
            _fiBuffOrigDuration = typeof(Buff).GetField("_originalDuration", bf);
            _fiBuffTime = typeof(Buff).GetField("_time", bf);
        }
        int frozen = 0;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b == null || b.IsStopped || string.IsNullOrEmpty(b.ID)) continue;
            if (b.ID.IndexOf(modIdSubstr, StringComparison.OrdinalIgnoreCase) >= 0)
            {
                if (_fiBuffDuration != null) _fiBuffDuration.SetValue(b, -1f);
                if (_fiBuffOrigDuration != null) _fiBuffOrigDuration.SetValue(b, -1f);
                if (_fiBuffTime != null) _fiBuffTime.SetValue(b, 0f);
                if (BattleArbiter.IsInitialized) BattleArbiter.Instance.NotifyBuffRefreshed(p, b);
                frozen++;
            }
        }
        return frozen;
    }

    public bool IsBurning(int p)
    {
        return HasBuff(p, "dmg_burn") || HasBuff(p, "burn");
    }

    private static bool MatchesDispelMask(Buff b, int mask)
    {
        if (b == null || b.IsStopped || b.ModType != BuffModTypes.buff) return false;
        if (mask == DispelMask.All) return true;
        string id = (b.ID ?? "").ToLowerInvariant();
        string tp = (b.BuffType ?? "").ToLowerInvariant();
        if ((mask & DispelMask.Melee) != 0 && (tp.IndexOf("attack") >= 0 || tp.IndexOf("melee") >= 0 || id.IndexOf("melee") >= 0 || id.IndexOf("atk") >= 0)) return true;
        if ((mask & DispelMask.Armor) != 0)
        {
            bool isArmorType = tp == "armor_up" || (tp.IndexOf("armor") >= 0 && tp.IndexOf("break") < 0 && tp.IndexOf("pen") < 0 && tp.IndexOf("pierce") < 0);
            bool isGenericType = string.IsNullOrEmpty(tp) || tp == "passive" || tp == "buff";
            if (isArmorType || (isGenericType && id.IndexOf("armor") >= 0 && id.IndexOf("melee") < 0 && id.IndexOf("atk") < 0 && id.IndexOf("break") < 0))
                return true;
        }
        if ((mask & DispelMask.Crit) != 0 && (tp.IndexOf("crit") >= 0 || id.IndexOf("crit") >= 0)) return true;
        if ((mask & DispelMask.Power) != 0 && (tp.IndexOf("power") >= 0 || id.IndexOf("power") >= 0)) return true;
        if ((mask & DispelMask.Unstoppable) != 0 && (tp.IndexOf("unstop") >= 0 || id.IndexOf("unstop") >= 0)) return true;
        if ((mask & DispelMask.Resistance) != 0 &&
            (tp.IndexOf("resist") >= 0 || id.IndexOf("resist") >= 0) &&
            tp.IndexOf("debuff") < 0 && id.IndexOf("debuff") < 0 &&
            tp.IndexOf("down") < 0 && id.IndexOf("down") < 0 &&
            tp.IndexOf("break") < 0 && id.IndexOf("break") < 0)
            return true;
        return false;
    }

    public bool DispelRandomBuffByCategory(int targetIndex, bool dispelMelee, bool dispelArmor, out string removedId)
    {
        int mask = 0;
        if (dispelMelee) mask |= DispelMask.Melee;
        if (dispelArmor) mask |= DispelMask.Armor;
        if (mask == 0) mask = DispelMask.All;
        return DispelRandomBuffByMask(targetIndex, mask, out removedId);
    }

    public bool DispelRandomBuffByMask(int targetIndex, int mask, out string removedId)
    {
        removedId = "";
        var f = GetFighter(targetIndex);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null) return false;
        var candidates = new List<string>();
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            if (MatchesDispelMask(list[i], mask) && !string.IsNullOrEmpty(list[i].ID))
                candidates.Add(list[i].ID);
        }
        if (candidates.Count == 0) return false;
        int pick = Mathf.Clamp((int)(RandomFloat() * candidates.Count), 0, candidates.Count - 1);
        removedId = candidates[pick];
        f.BuffsController.RemoveBuffsByID(removedId, 1);
        DecrementTrackedBuff(targetIndex, removedId, 1);
        TftfSkillDispatcher.Shared.NotifyBuffEnded(targetIndex, removedId, true);
        return true;
    }

    public int DispelAllArmorBuffs(int targetIndex)
    {
        int removed = 0;
        string id;
        while (DispelRandomBuffByMask(targetIndex, DispelMask.Armor, out id) && removed < 32)
            removed++;
        return removed;
    }

    public int RefreshTargetDebuffs(int targetIndex)
    {
        var f = GetFighter(targetIndex);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null) return 0;
        int debuffs = 0;
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
            if (list[i] != null && !list[i].IsStopped && list[i].ModType == BuffModTypes.debuff) debuffs++;
        if (debuffs > 0) f.BuffsController.RefreshBuffs(BuffModTypes.debuff);
        return debuffs;
    }

    public int RefreshTargetResistDebuffs(int targetIndex)
    {
        var f = GetFighter(targetIndex);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null) return 0;
        EnsureBuffFields();
        int refreshed = 0;
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b == null || b.IsStopped || b.ModType != BuffModTypes.debuff) continue;
            string id = (b.ID ?? "").ToLowerInvariant();
            string tp = (b.BuffType ?? "").ToLowerInvariant();
            if (id.IndexOf("resist") >= 0 || tp.IndexOf("resist") >= 0)
            {
                if (_fiBuffTime != null) _fiBuffTime.SetValue(b, 0f);
                if (BattleArbiter.IsInitialized) BattleArbiter.Instance.NotifyBuffRefreshed(targetIndex, b);
                refreshed++;
            }
        }
        return refreshed;
    }

    private void EnsureBuffFields()
    {
        if (_fiBuffDuration == null)
        {
            const System.Reflection.BindingFlags bf = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic;
            _fiBuffDuration = typeof(Buff).GetField("_duration", bf);
            _fiBuffOrigDuration = typeof(Buff).GetField("_originalDuration", bf);
            _fiBuffTime = typeof(Buff).GetField("_time", bf);
        }
    }

    public int FuseTargetDebuffs(int targetIndex)
    {
        var f = GetFighter(targetIndex);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null) return 0;
        EnsureBuffFields();
        int fused = 0;
        var list = f.BuffsController.Buffs;
        var alreadyPerm = new HashSet<string>();
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped && b.ModType == BuffModTypes.debuff && b.Duration < 0f && !string.IsNullOrEmpty(b.ID))
                alreadyPerm.Add(b.ID);
        }
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped && b.ModType == BuffModTypes.debuff && b.Duration > 0f)
            {
                if (!string.IsNullOrEmpty(b.ID) && alreadyPerm.Contains(b.ID))
                    continue;
                if (_fiBuffDuration != null) _fiBuffDuration.SetValue(b, -1f);
                if (_fiBuffOrigDuration != null) _fiBuffOrigDuration.SetValue(b, -1f);
                if (_fiBuffTime != null) _fiBuffTime.SetValue(b, 0f);
                if (!string.IsNullOrEmpty(b.ID)) alreadyPerm.Add(b.ID);
                if (BattleArbiter.IsInitialized) BattleArbiter.Instance.NotifyBuffRefreshed(targetIndex, b);
                fused++;
            }
        }
        return fused;
    }

    public bool HasFusedDebuff(int targetIndex)
    {
        var f = GetFighter(targetIndex);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null) return false;
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped && b.ModType == BuffModTypes.debuff && b.Duration < 0f)
                return true;
        }
        return false;
    }

    public bool StealRandomBuff(int thiefIndex, int victimIndex, float durationSec, out string stolenId)
    {
        stolenId = "";
        var v = GetFighter(victimIndex);
        if (v == null || v.BuffsController == null || v.BuffsController.Buffs == null) return false;
        var cands = new List<string>();
        var list = v.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped && b.ModType == BuffModTypes.buff && !string.IsNullOrEmpty(b.ID))
                cands.Add(b.ID);
        }
        if (cands.Count == 0) return false;
        int pick = Mathf.Clamp((int)(RandomFloat() * cands.Count), 0, cands.Count - 1);
        stolenId = cands[pick];
        v.BuffsController.RemoveBuffsByID(stolenId, 1);
        DecrementTrackedBuff(victimIndex, stolenId, 1);
        TftfSkillDispatcher.Shared.NotifyBuffEnded(victimIndex, stolenId, true);
        ApplyBuff(thiefIndex, stolenId, durationSec > 0f ? durationSec : 5f);
        return true;
    }

    private static bool IsNonCloneableBuff(string id)
    {
        if (string.IsNullOrEmpty(id)) return true;
        string s = id.ToLowerInvariant();
        return s.Contains("unstoppable") || s.StartsWith("gp_") ||
               s.Contains("invuln") || s.Contains("immort") || s.Contains("revive");
    }

    public bool CloneBuffFromOpponent(int selfIndex, int oppIndex, float durationSec, out string clonedId)
    {
        clonedId = "";
        var opp = GetFighter(oppIndex);
        if (opp == null || opp.BuffsController == null || opp.BuffsController.Buffs == null) return false;
        var cands = new List<string>();
        var list = opp.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped && b.ModType == BuffModTypes.buff && !IsNonCloneableBuff(b.ID))
                cands.Add(b.ID);
        }
        if (cands.Count == 0) return false;
        int pick = Mathf.Clamp((int)(RandomFloat() * cands.Count), 0, cands.Count - 1);
        clonedId = cands[pick];
        ApplyBuff(selfIndex, clonedId, durationSec > 0f ? durationSec : 6f);
        return true;
    }

    public int CopySelfDebuffsToOpponent(int selfIndex, int oppIndex, float durationSec)
    {
        var self = GetFighter(selfIndex);
        if (self == null || self.BuffsController == null || self.BuffsController.Buffs == null) return 0;
        var ids = new List<string>();
        var list = self.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && !b.IsStopped && b.ModType == BuffModTypes.debuff && !string.IsNullOrEmpty(b.ID))
                ids.Add(b.ID);
        }
        for (int i = 0; i < ids.Count; i++)
            ApplyBuff(oppIndex, ids[i], durationSec);
        return ids.Count;
    }

    public int AccelerateDots(int targetIndex, float speedMult)
    {
        if (speedMult <= 0f) return 0;
        return ModifyActiveDots(targetIndex, speedMult, 1.0f / speedMult);
    }

    public bool IsBuffModifier(string modId)
    {
        if (string.IsNullOrEmpty(modId)) return false;
        BCGStatModifier def = BCGHelper.GetStatModifier(modId);
        return def != null && def.ModType == BuffModTypes.buff;
    }

    public bool IsDebuffModifier(string modId)
    {
        if (string.IsNullOrEmpty(modId)) return false;
        BCGStatModifier def = BCGHelper.GetStatModifier(modId);
        return def != null && def.ModType == BuffModTypes.debuff;
    }

    public void SetSpecialLock(int targetIndex, int spMask, long durationMs)
    {
        if (targetIndex < 0 || targetIndex > 1 || durationMs <= 0) return;
        float sec = (float)durationMs / 1000f;
        if ((spMask & 2) != 0) ApplyBuff(targetIndex, "gp_disable_sp2_silent", sec);
        if ((spMask & 4) != 0) ApplyBuff(targetIndex, "gp_disable_sp3_silent", sec);
    }

    public void InterruptSpecial(int targetIndex) { Log("InterruptSpecial P" + targetIndex); }
    public void TriggerKnockdownHitReact(int targetIndex) { Log("TriggerKnockdownHitReact P" + targetIndex); }
    public void SetTimeScale(float scale, long durationMs) { }
    public void PlayBotMove(int playerIndex, string moveName)
    {
        if (string.Equals(moveName, "blackout_emp_pulse", StringComparison.OrdinalIgnoreCase))
        {
            SpawnPulseRingFx(playerIndex, "fx_p_blackout_emp_pulse", true);
        }
        else if (string.Equals(moveName, "cyclonus_dark_field_pulse", StringComparison.OrdinalIgnoreCase))
        {
            SpawnPulseRingFx(playerIndex, "fx_p_cyclonus_black_hole", false);
        }
    }

    private static GameObject FindPrefabByName(string prefabName)
    {
        GameObject proto = TftfRuntimeKitbash.GetClonedPrefab(prefabName);
        if (proto != null) return proto;
        GameObject[] all = Resources.FindObjectsOfTypeAll<GameObject>();
        for (int i = 0; i < all.Length; i++)
        {
            GameObject go = all[i];
            if (go != null && string.Equals(go.name, prefabName, StringComparison.OrdinalIgnoreCase) && !go.scene.IsValid())
                return go;
        }
        for (int i = 0; i < all.Length; i++)
        {
            GameObject go = all[i];
            if (go != null && string.Equals(go.name, prefabName, StringComparison.OrdinalIgnoreCase))
                return go;
        }
        return null;
    }

    private static void SpawnPulseRingFx(int playerIndex, string prefabName, bool kitbashOnly)
    {
        try
        {
            var f = GetFighter(playerIndex);
            if (f == null) return;
            GameObject proto = kitbashOnly ? TftfRuntimeKitbash.GetClonedPrefab(prefabName) : FindPrefabByName(prefabName);
            if (proto == null)
            {
                Debug.LogWarning("[RING_FX] " + prefabName + " prototype not ready");
                return;
            }
            Transform anchor = f.transform;
            Transform[] children = f.GetComponentsInChildren<Transform>(true);
            for (int i = 0; i < children.Length; i++)
            {
                if (children[i] != null && string.Equals(children[i].name, "Hips", StringComparison.Ordinal))
                {
                    anchor = children[i];
                    break;
                }
            }
            Vector3 pos = anchor != f.transform ? anchor.position : (f.transform.position + Vector3.up * 4.5f);
            Camera cam = Camera.main;
            Quaternion baseRot = cam != null ? cam.transform.rotation : Quaternion.Euler(0f, 90f, 0f);
            Quaternion rot = baseRot * Quaternion.Euler(90f, 0f, 0f);
            GameObject fx = UnityEngine.Object.Instantiate(proto, pos, rot);
            fx.name = prefabName + "_inst";
            fx.SetActive(true);
            ParticleSystem[] psList = fx.GetComponentsInChildren<ParticleSystem>(true);
            for (int i = 0; i < psList.Length; i++)
            {
                if (psList[i] != null)
                {
                    psList[i].Clear(true);
                    psList[i].Play(true);
                }
            }
            UnityEngine.Object.Destroy(fx, 1.8f);
        }
        catch (Exception ex)
        {
            Debug.LogWarning("[RING_FX] SpawnPulseRingFx(" + prefabName + ") failed: " + ex.Message);
        }
    }
    public void StopBotMove(int playerIndex, string moveName) { }

    public int ModifyActiveDots(int targetIndex, float dmgMult, float remDurMult)
    {
        var f = GetFighter(targetIndex);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null) return 0;
        int modified = 0;
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && b.BuffType != null && b.BuffType.StartsWith("dmg_", StringComparison.OrdinalIgnoreCase))
            {
                if (dmgMult > 0f) b.Amount *= dmgMult;
                if (remDurMult > 0f && b.Duration > 0f)
                {
                    float rem = b.TimeRemaining;
                    b.Duration = b.TimeElapsed + rem * remDurMult;
                }
                modified++;
            }
        }
        return modified;
    }

    public void SetUnstoppable(int p, long durationMs) { if (p >= 0 && p < 2) _unstopEndMs[p] = durationMs > 0 ? NowMs() + durationMs : 0; }
    public bool IsUnstoppable(int p)
    {
        if (p < 0 || p > 1) return false;
        long now = NowMs();
        if (_unstopEndMs[p] > now || _dashUnstopEndMs[p] > now) return true;
        var f = GetFighter(p);
        return f != null && f.Attributes != null && f.Attributes.Unstoppable;
    }
    public void SetDashUnstoppable(int p, long durationMs) { if (p >= 0 && p < 2) _dashUnstopEndMs[p] = durationMs > 0 ? NowMs() + durationMs : 0; }
    public bool IsDashUnstoppable(int p) { return p >= 0 && p < 2 && _dashUnstopEndMs[p] > NowMs(); }
    public void ClearDashUnstoppable(int p) { if (p >= 0 && p < 2) _dashUnstopEndMs[p] = 0; }

    public void SetRangedBoost(int p, long durationMs, float dmgBonus, float speedBonus)
    {
        if (p < 0 || p > 1) return;
        _rangedBoostEndMs[p] = NowMs() + durationMs;
        _rangedDmgBonus[p] = dmgBonus;
        _rangedSpeedBonus[p] = speedBonus;
    }

    public void SetPowerLock(int targetIndex, long durationMs)
    {
        if (targetIndex < 0 || targetIndex > 1) return;
        _powerLockEndMs[targetIndex] = durationMs > 0 ? NowMs() + durationMs : 0;
    }

    public void SetPowerLeak(int targetIndex, long durationMs, float stepPerSec)
    {
        if (targetIndex < 0 || targetIndex > 1) return;
        long now = NowMs();
        _powerLeakEndMs[targetIndex] = durationMs > 0 ? now + durationMs : 0;
        _powerLeakStep[targetIndex] = stepPerSec;
        _lastPowerLeakMs[targetIndex] = now;
    }

    public void SpawnRunePopup(int targetIndex, string runeKey)
    {
        var f = GetFighter(targetIndex);
        if (f == null || string.IsNullOrEmpty(runeKey)) return;
        Tftf.TftfRunePopupFx.SpawnByKey(runeKey, f.transform);
    }

    public bool BotIsPhysicalRanged(string botId)
    {
        if (string.IsNullOrEmpty(botId)) return false;
        string b = botId.ToLowerInvariant();
        return b.IndexOf("hound") >= 0 || b.IndexOf("ironhide_cin") >= 0 || b.IndexOf("barricade") >= 0 ||
               b.IndexOf("blackout") >= 0 || b.IndexOf("grindor") >= 0 || b.IndexOf("mixmaster") >= 0 ||
               b.IndexOf("bumblebee_cin") >= 0 || b.IndexOf("sideswipe") >= 0 || b.IndexOf("prowl") >= 0 ||
               b.IndexOf("drift") >= 0 || b.IndexOf("chromia") >= 0 ||
               b.IndexOf("bludgeon") >= 0 || b.IndexOf("kickback") >= 0;
    }

    public bool BotHasRangedHeavy(string botId)
    {
        if (string.IsNullOrEmpty(botId)) return false;
        for (int i = 0; i < 2; i++)
        {
            if (string.Equals(GetBotId(i), botId, StringComparison.OrdinalIgnoreCase))
            {
                var pc = GetFighter(i);
                if (pc != null) return GameplayUtils.HasRangedHeavy(pc);
            }
        }
        return false;
    }

    public void Overlay(string message) { Debug.Log("[TFTFSKILL_HUD] " + message); }
    public void Log(string message) { Debug.Log("[TFTFSKILL] " + message); }

    public static int ResolveAnimHash(PlayerController pc, int hash)
    {
        int idx = GetFighterIndex(pc);
        if (idx < 0) return hash;
        EnsureRegistered();
        return TftfSkillDispatcher.Shared.ResolveAnimHash(idx, hash);
    }

    public static bool TryResolveHasRangedHeavy(PlayerController pc, out bool hasRangedHeavy)
    {
        hasRangedHeavy = false;
        int idx = GetFighterIndex(pc);
        if (idx < 0) return false;
        EnsureRegistered();
        return TftfSkillDispatcher.Shared.TryResolveHasRangedHeavy(idx, out hasRangedHeavy);
    }

    public static string ResolveEnterMoveName(EB.MoveEditor.MoveSequencer seq, string moveName)
    {
        if (seq == null || string.IsNullOrEmpty(moveName) || !BattleArbiter.IsInitialized) return null;
        int idx = -1;
        var f0 = BattleArbiter.Instance.GetFighter(0);
        if (f0 != null && f0.MoveSequencer == seq) idx = 0;
        else
        {
            var f1 = BattleArbiter.Instance.GetFighter(1);
            if (f1 != null && f1.MoveSequencer == seq) idx = 1;
        }
        if (idx < 0) return null;
        EnsureRegistered();
        return TftfSkillDispatcher.Shared.ResolveMoveName(idx, moveName);
    }

    private static int GetBlitzwingModeForProps(PropsController props, object client)
    {
        if (props == null || !BattleArbiter.IsInitialized) return -1;
        int idx = -1;
        for (int i = 0; i < 2; i++)
        {
            var pc = BattleArbiter.Instance.GetFighter(i);
            if (pc == null) continue;
            if ((client != null && object.ReferenceEquals(client, pc)) || pc.PropsController == props)
            {
                idx = i;
                break;
            }
        }
        if (idx < 0) return -1;
        return Tftf.Skills.Bots.BlitzwingSkill.GetCurrentMode(idx);
    }

    [System.ThreadStatic]
    private static bool _inPropsHook;

    public static bool HandlePropsSetActive(PropsController props, string propName, bool active, object client)
    {
        if (_inPropsHook || propName != "transformed") return false;
        int mode = GetBlitzwingModeForProps(props, client);
        if (mode < 0) return false;
        _inPropsHook = true;
        try
        {
            if (active)
            {
                if (mode == 1)
                {
                    props.SetActive("transformed", false, client);
                    props.SetActive("transformed_2", true, client);
                }
                else
                {
                    props.SetActive("transformed_2", false, client);
                    props.SetActive("transformed", true, client);
                }
            }
            else
            {
                props.SetActive("transformed", false, client);
                props.SetActive("transformed_2", false, client);
            }
            return true;
        }
        finally
        {
            _inPropsHook = false;
        }
    }

    public static string ResolvePropsAnimPropName(PropsController props, string propName)
    {
        if (propName != "transformed") return propName;
        int mode = GetBlitzwingModeForProps(props, null);
        return (mode == 1) ? "transformed_2" : propName;
    }

    public static void HandlePropsSetScale(PropsController props, string propName, float factor)
    {
        if (_inPropsHook || propName != "transformed") return;
        int mode = GetBlitzwingModeForProps(props, null);
        if (mode < 0) return;
        _inPropsHook = true;
        try
        {
            props.SetScale("transformed_2", factor);
        }
        finally
        {
            _inPropsHook = false;
        }
    }
}

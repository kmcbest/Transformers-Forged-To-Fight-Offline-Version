// Unity Assembly-CSharp bridge connecting PlayerController / BattleArbiter to Tftf.Skills.TftfSkillDispatcher.
using System;
using UnityEngine;
using Tftf.Skills;

public sealed class UnitySkillBridge : ISkillBridge
{
    public static readonly UnitySkillBridge Instance = new UnitySkillBridge();

    private readonly long[] _unstopEndMs = new long[2];
    private readonly long[] _dashUnstopEndMs = new long[2];
    private readonly long[] _lastDashMs = new long[2];
    private readonly Vector3[] _prevPos = new Vector3[2];
    private readonly bool[] _hasPrevPos = new bool[2];
    private readonly long[] _rangedBoostEndMs = new long[2];
    private readonly float[] _rangedDmgBonus = new float[2];
    private readonly int[] _spHitCount = new int[2];
    private long _lastTickMs;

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

    public static void OnFightStart()
    {
        EnsureRegistered();
        for (int i = 0; i < 2; i++)
        {
            Instance._unstopEndMs[i] = 0;
            Instance._dashUnstopEndMs[i] = 0;
            Instance._lastDashMs[i] = 0;
            Instance._hasPrevPos[i] = false;
            Instance._rangedBoostEndMs[i] = 0;
            Instance._rangedDmgBonus[i] = 0f;
        }
        Instance._lastTickMs = 0;
        TftfSkillDispatcher.Shared.ResetFight();
        // Start with 3 full power bars for Player 0 (testing convenience)
        var p0 = GetFighter(0);
        if (p0 != null && p0.Attributes != null)
            p0.ApplyManaGain(p0.Attributes.MaxMana);
    }

    public static void OnTick(PlayerController pc)
    {
        EnsureRegistered();
        if (GetFighterIndex(pc) != 0) return;
        long now = Instance.NowMs();
        if (now - Instance._lastTickMs < 33) return;
        Instance._lastTickMs = now;
        // Track exact dash timestamps via OnAttackStart(actionType == 2) instead of position deltas
        TftfSkillDispatcher.Shared.Tick(now);
    }

    public static bool IsUnstoppable(PlayerController pc)
    {
        int idx = GetFighterIndex(pc);
        if (idx < 0) return false;
        long now = Instance.NowMs();
        return (Instance._unstopEndMs[idx] > now) || (Instance._dashUnstopEndMs[idx] > now);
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
            TftfSkillDispatcher.Shared.NotifyEvadeTriggered(tp, isRanged);
        return handled;
    }

    public static float GetCritChanceBonus(PlayerController attacker, HitData hitData)
    {
        EnsureRegistered();
        int ap = GetFighterIndex(attacker);
        if (ap < 0 || hitData == null) return 0f;
        int atkLevel = 1;
        if (hitData.AttackLevel == AttackLevel.Medium) atkLevel = 2;
        else if (hitData.AttackLevel == AttackLevel.Heavy) atkLevel = 4;
        else if (hitData.AttackLevel == AttackLevel.Special1) atkLevel = 16;
        else if (hitData.AttackLevel == AttackLevel.Special2) atkLevel = 32;
        else if (hitData.AttackLevel == AttackLevel.Special3) atkLevel = 64;
        int hitIdx = hitData.HitIndex;
        if (atkLevel >= 16 && hitIdx < Instance._spHitCount[ap]) hitIdx = Instance._spHitCount[ap];
        bool isLastHit = hitData.DeathBlow || hitData.AttackLevel == AttackLevel.Heavy;
        return TftfSkillDispatcher.Shared.GetCritChanceBonus(ap, atkLevel, hitIdx, isLastHit);
    }

    public static void OnHitConnected(PlayerController attacker, PlayerController target, HitData hitData, HitResultData result, bool isBlocked, bool isCrit)
    {
        EnsureRegistered();
        int ap = GetFighterIndex(attacker);
        int tp = GetFighterIndex(target);
        if (ap < 0 || tp < 0 || hitData == null || result == null) return;

        int spIdx = 0;
        if (hitData.AttackLevel == AttackLevel.Special1) spIdx = 1;
        else if (hitData.AttackLevel == AttackLevel.Special2) spIdx = 2;
        else if (hitData.AttackLevel == AttackLevel.Special3) spIdx = 3;

        bool isRanged = (hitData.AttackType & AttackType.Ranged) != 0;
        bool isMelee = (hitData.AttackType & AttackType.Melee) != 0;
        bool isHeavy = hitData.AttackLevel == AttackLevel.Heavy;

        // Apply active ranged boost (e.g. Arcee SP1)
        float dmg = result.Damage;
        if (isRanged && Instance._rangedBoostEndMs[ap] > Instance.NowMs() && Instance._rangedDmgBonus[ap] > 0f)
            dmg *= (1.0f + Instance._rangedDmgBonus[ap]);

        int hitIdx = hitData.HitIndex;
        if (spIdx > 0)
        {
            if (hitIdx < Instance._spHitCount[ap]) hitIdx = Instance._spHitCount[ap];
            Instance._spHitCount[ap]++;
        }

        var ctx = new SkillHitContext
        {
            AttackerIndex = ap,
            TargetIndex = tp,
            AttackerBotId = Instance.GetBotId(ap),
            TargetBotId = Instance.GetBotId(tp),
            BaseDamage = dmg,
            ModifiedDamage = dmg,
            SpecialIndex = spIdx,
            HitIndex = hitIdx,
            IsLastHit = hitData.DeathBlow || isHeavy,
            IsHeavy = isHeavy,
            IsRanged = isRanged,
            IsMelee = isMelee,
            IsCrit = isCrit,
            IsBlocked = isBlocked
        };
        TftfSkillDispatcher.Shared.NotifyHitConnected(ctx);
        result.Damage = ctx.ModifiedDamage;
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
            if (entered) Instance._spHitCount[idx] = 0;
            TftfSkillDispatcher.Shared.NotifySpecialState(idx, spLevel, entered);
        }
    }

    public static void OnAttackStart(PlayerController pc, int actionType)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0)
        {
            if (actionType == 2) Instance._lastDashMs[idx] = Instance.NowMs();
            TftfSkillDispatcher.Shared.NotifyAttackStart(idx, actionType);
        }
    }

    public static void OnAttackEnded(PlayerController pc, int attackLevel)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(pc);
        if (idx >= 0) TftfSkillDispatcher.Shared.NotifyAttackEnded(idx, attackLevel);
    }

    public static void OnBuffApplied(PlayerController targetPc, string modId)
    {
        EnsureRegistered();
        int idx = GetFighterIndex(targetPc);
        if (idx >= 0 && !string.IsNullOrEmpty(modId))
            TftfSkillDispatcher.Shared.NotifyBuffApplied(idx, modId);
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

    public float GetHp(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.Health : 0f; }
    public float GetHpRatio(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.NormalizedHealth : 0f; }
    public float GetAttack(int p) { var f = GetFighter(p); return f != null && f.Attributes != null ? f.Attributes.Attack : 0f; }

    public float GetOpponentDistance(int p)
    {
        var a = GetFighter(p);
        var b = GetFighter(1 - p);
        return (a != null && b != null) ? Vector3.Distance(a.transform.position, b.transform.position) : 0f;
    }

    public long GetLastDashMs(int p) { return (p >= 0 && p < 2) ? _lastDashMs[p] : 0; }
    public bool IsInMeleeRange(int p) { return GetOpponentDistance(p) < 4.0f; }
    public bool IsInCombo(int p) { return false; }
    public bool IsDashAttacking(int p) { return false; }
    public int GetComboLightIndex(int p) { return 0; }
    public int GetComboMediumIndex(int p) { return 0; }

    public void AddMana(int p, float delta)
    {
        var f = GetFighter(p);
        if (f != null && f.Attributes != null)
        {
            float perBar = f.Attributes.MaxMana > 0f ? (f.Attributes.MaxMana / 3.0f) : 300f;
            f.ApplyManaGain(delta * perBar);
        }
    }
    public void DealDamage(int p, float amount) { var f = GetFighter(p); if (f != null && amount > 0f) f.ApplyDamage(amount, knockoutIfDead: false); }

    public void ApplyBuff(int p, string modId, float duration = 0f)
    {
        if (string.IsNullOrEmpty(modId)) return;
        int before = CountBuffs(p, modId);
        var f = GetFighter(p);
        if (f != null && f.StatModifierController != null)
            f.StatModifierController.ApplyStatModifier(modId);
        if (CountBuffs(p, modId) == before)
        {
            var opp = GetFighter(1 - p);
            if (opp != null && opp.StatModifierController != null)
                opp.StatModifierController.ApplyStatModifier(modId);
        }
    }

    public bool HasBuff(int p, string modId)
    {
        var f = GetFighter(p);
        if (f == null || f.BuffsController == null || string.IsNullOrEmpty(modId)) return false;
        return f.BuffsController.HasBuffWithId(modId) || f.BuffsController.HasBuff(modId);
    }

    public int CountBuffs(int p, string modId)
    {
        var f = GetFighter(p);
        if (f == null || f.BuffsController == null || f.BuffsController.Buffs == null) return 0;
        int count = 0;
        var list = f.BuffsController.Buffs;
        for (int i = 0; i < list.Count; i++)
        {
            var b = list[i];
            if (b != null && (b.ID == modId || b.BuffType == modId)) count++;
        }
        return count;
    }

    public void ConsumeBuff(int p, string modId, int count)
    {
        var f = GetFighter(p);
        if (f != null && f.BuffsController != null && count > 0)
            f.BuffsController.RemoveBuffsByID(modId, count);
    }

    public void SetUnstoppable(int p, long durationMs) { if (p >= 0 && p < 2) _unstopEndMs[p] = durationMs > 0 ? NowMs() + durationMs : 0; }
    public void SetDashUnstoppable(int p, long durationMs) { if (p >= 0 && p < 2) _dashUnstopEndMs[p] = durationMs > 0 ? NowMs() + durationMs : 0; }
    public bool IsDashUnstoppable(int p) { return p >= 0 && p < 2 && _dashUnstopEndMs[p] > NowMs(); }
    public void ClearDashUnstoppable(int p) { if (p >= 0 && p < 2) _dashUnstopEndMs[p] = 0; }

    public void SetRangedBoost(int p, long durationMs, float dmgBonus, float speedBonus)
    {
        if (p < 0 || p > 1) return;
        _rangedBoostEndMs[p] = NowMs() + durationMs;
        _rangedDmgBonus[p] = dmgBonus;
    }

    public void Log(string message) { Debug.Log("[TFTFSKILL] " + message); }
}

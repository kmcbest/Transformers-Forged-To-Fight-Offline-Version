// Headless C# unit test runner for Tftf.Skills (replaces 90% of slow ADB autotest loops).
// Compile & run (<1s):
//   csc /nologo /out:build\test_skills.exe mono310\launcher\shell\Tftf\Skills\*.cs mono310\launcher\shell\Tftf\Skills\Bots\*.cs tools\test_skills_csharp.cs
//   build\test_skills.exe
using System;
using System.Collections.Generic;
using Tftf.Skills;

sealed class MockSkillBridge : ISkillBridge
{
    public long TimeMs = 1000;
    public Queue<float> Rng = new Queue<float>();
    public string[] BotIds = new string[2] { "", "" };
    public float[] Hp = new float[2] { 1000f, 1000f };
    public float[] MaxHp = new float[2] { 1000f, 1000f };
    public float[] Atk = new float[2] { 200f, 200f };
    public float[] BaseAtk = new float[2] { 200f, 200f };
    public float[] Mana = new float[2] { 0f, 0f };
    public float OppDist = 12f;
    public long[] LastDashMs = new long[2];
    public bool[] DashUnstop = new bool[2];
    public long[] UnstopMs = new long[2];
    public float[] RangedDmgBonus = new float[2];
    public float[] RangedSpeedBonus = new float[2];
    public long[] LastSidestepMs = new long[2];
    public long[] LastBackdashMs = new long[2];
    public long[] LastMeleeMs = new long[2];
    public long[] BlockEnterMs = new long[2];
    public long[] PowerLockMs = new long[2];
    public long[] PowerLeakMs = new long[2];
    public float[] StunSec = new float[2];
    public int[] BotClasses = new int[2] { BotClassMask.None, BotClassMask.None };
    public string[] BotFactions = new string[2] { "autobot", "decepticon" };
    public int[] SigLevels = new int[2] { 100, 100 };
    public int GetSigLevel(int p) { return (p >= 0 && p < 2) ? SigLevels[p] : 0; }
    public int[] TeamSizes = new int[2] { 5, 1 };
    public int GetTeamSize(int p) { return (p >= 0 && p < 2) ? TeamSizes[p] : 1; }
    public float[] TotalCritChance = new float[2] { 0.2f, 0.2f };
    public int[] CurrentAction = new int[2];
    public int[] ComboLightIdx = new int[2];
    public int[] ComboMediumIdx = new int[2];
    public bool[] InCombo = new bool[2];
    public bool[] DashAttacking = new bool[2];
    public bool[] Attacking = new bool[2];
    public bool[] MeleeAttacking = new bool[2];
    public bool[] HeavyAttacking = new bool[2];
    public bool[] SpecialAttacking = new bool[2];
    public bool[] Dashing = new bool[2];
    public bool[] HitReacting = new bool[2];
    public bool CurrentHitIsLast = false;
    public List<string>[] Buffs = new List<string>[2] { new List<string>(), new List<string>() };
    public Dictionary<string, float>[] BuffDurations = new Dictionary<string, float>[2] { new Dictionary<string, float>(), new Dictionary<string, float>() };
    public int RefreshedDebuffCount = 0;
    public int RefreshedResistDebuffCount = 0;
    public int ModifiedDotCount = 0;

    public long NowMs() { return TimeMs; }
    public float RandomFloat() { return Rng.Count > 0 ? Rng.Dequeue() : 0.0f; }
    public string GetBotId(int p) { return BotIds[p]; }
    public int GetBotClass(int p) { return BotClasses[p]; }
    public string GetBotFaction(int p) { return BotFactions[p]; }
    public float GetHp(int p) { return Hp[p]; }
    public float GetMaxHp(int p) { return MaxHp[p]; }
    public float GetHpRatio(int p) { return MaxHp[p] > 0f ? Hp[p] / MaxHp[p] : 0f; }
    public float GetAttack(int p) { return Atk[p]; }
    public float GetBaseAttack(int p) { return BaseAtk[p]; }
    public float GetBonusAttack(int p) { float diff = Atk[p] - BaseAtk[p]; return diff > 0f ? diff : 0f; }
    public float GetMana(int p) { return Mana[p]; }
    public float GetTotalCritChance(int p) { return TotalCritChance[p]; }
    public float GetOpponentDistance(int p) { return OppDist; }
    public long GetLastDashMs(int p) { return LastDashMs[p]; }
    public long GetLastSidestepMs(int p) { return LastSidestepMs[p]; }
    public long GetLastBackdashMs(int p) { return LastBackdashMs[p]; }
    public long GetLastMeleeMs(int p) { return LastMeleeMs[p]; }
    public long GetBlockEnterMs(int p) { return BlockEnterMs[p]; }
    public bool IsInMeleeRange(int p) { return OppDist < 4f; }
    public bool IsInCombo(int p) { return InCombo[p]; }
    public bool IsDashAttacking(int p) { return DashAttacking[p]; }
    public bool IsAttacking(int p) { return Attacking[p]; }
    public bool IsMeleeAttacking(int p) { return MeleeAttacking[p]; }
    public bool IsHeavyAttacking(int p) { return HeavyAttacking[p]; }
    public bool IsSpecialAttacking(int p) { return SpecialAttacking[p]; }
    public bool[] Blocking = new bool[2];
    public bool IsDashing(int p) { return Dashing[p]; }
    public bool IsBlocking(int p) { return Blocking[p]; }
    public bool IsHitReacting(int p) { return HitReacting[p]; }
    public bool IsCurrentHitLast() { return CurrentHitIsLast; }
    public int GetCurrentAction(int p) { return CurrentAction[p]; }
    public int GetComboLightIndex(int p) { return ComboLightIdx[p]; }
    public int GetComboMediumIndex(int p) { return ComboMediumIdx[p]; }

    public void AddMana(int p, float delta) { if (delta > 0f && PowerLockMs[p] > 0) return; Mana[p] = Math.Max(0f, Math.Min(3f, Mana[p] + delta)); }
    public void SetMana(int p, float value) { Mana[p] = Math.Max(0f, Math.Min(3f, value)); }
    public void Heal(int p, float amount) { if (amount > 0f) Hp[p] = Math.Min(MaxHp[p], Hp[p] + amount); }
    public void DealDamage(int p, float amount) { Hp[p] -= amount; }
    public void StunPlayer(int p, float durationSec) { StunSec[p] = durationSec; Buffs[p].Add("gp_stun"); }
    public void ApplyBuff(int p, string modId, float duration = 0f) { Buffs[p].Add(modId); BuffDurations[p][modId] = duration; }
    public bool HasBuff(int p, string modId) { return Buffs[p].Contains(modId); }
    public int CountBuffs(int p, string modId)
    {
        int c = 0;
        foreach (var b in Buffs[p]) if (b == modId) c++;
        return c;
    }
    public float GetBuffDuration(int p, string buffIdSubstr)
    {
        foreach (var kv in BuffDurations[p])
            if (kv.Key.IndexOf(buffIdSubstr, StringComparison.OrdinalIgnoreCase) >= 0) return kv.Value;
        return 0f;
    }
    public void ConsumeBuff(int p, string modId, int count)
    {
        int removed = 0;
        for (int i = Buffs[p].Count - 1; i >= 0 && removed < count; i--)
        {
            if (Buffs[p][i] == modId) { Buffs[p].RemoveAt(i); removed++; }
        }
    }
    public int FreezeBuff(int p, string modIdSubstr)
    {
        int frozen = 0;
        for (int i = 0; i < Buffs[p].Count; i++)
        {
            string id = Buffs[p][i];
            if (id.IndexOf(modIdSubstr, StringComparison.OrdinalIgnoreCase) >= 0)
            {
                BuffDurations[p][id] = -1.0f;
                frozen++;
            }
        }
        return frozen;
    }
    public bool IsBurning(int p) { return HasBuff(p, "dmg_burn") || HasBuff(p, "burn"); }
    public bool DispelRandomBuffByCategory(int targetIndex, bool dispelMelee, bool dispelArmor, out string removedId)
    {
        int mask = (dispelMelee ? DispelMask.Melee : 0) | (dispelArmor ? DispelMask.Armor : 0);
        return DispelRandomBuffByMask(targetIndex, mask == 0 ? DispelMask.All : mask, out removedId);
    }
    public bool DispelRandomBuffByMask(int targetIndex, int mask, out string removedId)
    {
        removedId = "";
        for (int i = 0; i < Buffs[targetIndex].Count; i++)
        {
            string id = Buffs[targetIndex][i];
            if (id.IndexOf("debuff", StringComparison.OrdinalIgnoreCase) >= 0 ||
                id.IndexOf("armor_break", StringComparison.OrdinalIgnoreCase) >= 0)
                continue;
            if (mask == DispelMask.All ||
                ((mask & DispelMask.Armor) != 0 && id.IndexOf("armor", StringComparison.OrdinalIgnoreCase) >= 0) ||
                ((mask & DispelMask.Melee) != 0 && (id.IndexOf("melee", StringComparison.OrdinalIgnoreCase) >= 0 || id.IndexOf("atk", StringComparison.OrdinalIgnoreCase) >= 0)) ||
                ((mask & DispelMask.Resistance) != 0 && id.IndexOf("resist", StringComparison.OrdinalIgnoreCase) >= 0 &&
                 id.IndexOf("debuff", StringComparison.OrdinalIgnoreCase) < 0 && id.IndexOf("down", StringComparison.OrdinalIgnoreCase) < 0))
            {
                removedId = id;
                Buffs[targetIndex].RemoveAt(i);
                return true;
            }
        }
        return false;
    }
    public int DispelAllArmorBuffs(int targetIndex)
    {
        int c = 0; string id;
        while (DispelRandomBuffByMask(targetIndex, DispelMask.Armor, out id)) c++;
        return c;
    }
    public int RefreshTargetDebuffs(int targetIndex) { RefreshedDebuffCount++; return Buffs[targetIndex].Count; }
    public int RefreshTargetResistDebuffs(int targetIndex)
    {
        int c = 0;
        for (int i = 0; i < Buffs[targetIndex].Count; i++)
        {
            string id = Buffs[targetIndex][i];
            if (id.IndexOf("resist", StringComparison.OrdinalIgnoreCase) >= 0 &&
                (id.IndexOf("debuff", StringComparison.OrdinalIgnoreCase) >= 0 || id.IndexOf("down", StringComparison.OrdinalIgnoreCase) >= 0))
            {
                c++;
            }
        }
        if (c > 0) RefreshedResistDebuffCount += c;
        return c;
    }
    public int FuseTargetDebuffs(int targetIndex)
    {
        int fused = 0;
        for (int i = 0; i < Buffs[targetIndex].Count; i++)
        {
            string id = Buffs[targetIndex][i];
            if (IsDebuffModifier(id))
            {
                float d;
                if (BuffDurations[targetIndex].TryGetValue(id, out d) && d > 0f)
                {
                    BuffDurations[targetIndex][id] = -1.0f;
                    fused++;
                }
            }
        }
        return fused;
    }
    public bool HasFusedDebuff(int targetIndex)
    {
        for (int i = 0; i < Buffs[targetIndex].Count; i++)
        {
            string id = Buffs[targetIndex][i];
            float d;
            if (IsDebuffModifier(id) && BuffDurations[targetIndex].TryGetValue(id, out d) && d < 0f)
                return true;
        }
        return false;
    }
    public bool StealRandomBuff(int thiefIndex, int victimIndex, float durationSec, out string stolenId)
    {
        stolenId = "";
        for (int i = 0; i < Buffs[victimIndex].Count; i++)
        {
            string id = Buffs[victimIndex][i];
            if (IsBuffModifier(id))
            {
                stolenId = id;
                Buffs[victimIndex].RemoveAt(i);
                ApplyBuff(thiefIndex, stolenId, durationSec > 0f ? durationSec : 5f);
                return true;
            }
        }
        return false;
    }
    public bool CloneBuffFromOpponent(int selfIndex, int oppIndex, float durationSec, out string clonedId)
    {
        clonedId = "";
        for (int i = 0; i < Buffs[oppIndex].Count; i++)
        {
            string id = Buffs[oppIndex][i];
            string low = (id ?? "").ToLowerInvariant();
            if (low.Contains("unstoppable") || low.StartsWith("gp_") || low.Contains("invuln") || low.Contains("immort") || low.Contains("revive"))
                continue;
            if (IsBuffModifier(id))
            {
                clonedId = id;
                ApplyBuff(selfIndex, clonedId, durationSec > 0f ? durationSec : 6f);
                return true;
            }
        }
        return false;
    }
    public int CopySelfDebuffsToOpponent(int selfIndex, int oppIndex, float durationSec)
    {
        int cnt = 0;
        var snap = new List<string>(Buffs[selfIndex]);
        for (int i = 0; i < snap.Count; i++)
        {
            if (IsDebuffModifier(snap[i]))
            {
                ApplyBuff(oppIndex, snap[i], durationSec);
                cnt++;
            }
        }
        return cnt;
    }
    public int ModifyActiveDots(int targetIndex, float dmgMult, float remDurMult) { ModifiedDotCount++; return Buffs[targetIndex].Count; }
    public int AccelerateDots(int targetIndex, float speedMult) { return ModifyActiveDots(targetIndex, speedMult, speedMult > 0f ? 1f / speedMult : 1f); }
    public bool IsBuffModifier(string modId)
    {
        if (string.IsNullOrEmpty(modId)) return false;
        return !IsDebuffModifier(modId);
    }
    public bool IsDebuffModifier(string modId)
    {
        if (string.IsNullOrEmpty(modId)) return false;
        string s = modId.ToLowerInvariant();
        return s.Contains("debuff") || s.Contains("bleed") || s.Contains("burn") || s.Contains("shock") ||
               s.Contains("acid") || s.Contains("poison") || s.Contains("stun") || s.Contains("break") ||
               s.Contains("leak") || s.Contains("lock") || s.Contains("daze") || s.Contains("fear") ||
               s.Contains("backfire") || s.Contains("disable");
    }
    public void SetSpecialLock(int targetIndex, int spMask, long durationMs) { if ((spMask & 2) != 0) ApplyBuff(targetIndex, "gp_disable_sp2_silent", durationMs / 1000f); if ((spMask & 4) != 0) ApplyBuff(targetIndex, "gp_disable_sp3_silent", durationMs / 1000f); }
    public void InterruptSpecial(int targetIndex) { }
    public void TriggerKnockdownHitReact(int targetIndex) { }
    public void SetTimeScale(float scale, long durationMs) { }
    public void PlayBotMove(int playerIndex, string moveName) { }
    public void StopBotMove(int playerIndex, string moveName) { }
    public string LastRunePopup = "";
    public int LastRunePopupTarget = -1;
    public void SpawnRunePopup(int targetIndex, string runeKey) { LastRunePopupTarget = targetIndex; LastRunePopup = runeKey ?? ""; }
    public void SetUnstoppable(int p, long durationMs) { UnstopMs[p] = durationMs; }
    public bool IsUnstoppable(int p) { return UnstopMs[p] > 0 || DashUnstop[p]; }
    public void SetDashUnstoppable(int p, long durationMs) { DashUnstop[p] = durationMs > 0; }
    public bool IsDashUnstoppable(int p) { return DashUnstop[p]; }
    public void ClearDashUnstoppable(int p) { DashUnstop[p] = false; }
    public void SetRangedBoost(int p, long durationMs, float dmgBonus, float speedBonus) { RangedDmgBonus[p] = dmgBonus; RangedSpeedBonus[p] = speedBonus; }
    public void SetPowerLock(int p, long durationMs) { PowerLockMs[p] = durationMs; }
    public void SetPowerLeak(int p, long durationMs, float stepPerSec) { PowerLeakMs[p] = durationMs; }
    public bool BotIsPhysicalRanged(string botId) { return !string.IsNullOrEmpty(botId) && botId.IndexOf("arcee") >= 0; }
    public bool BotHasRangedHeavy(string botId) { return !string.IsNullOrEmpty(botId) && botId.IndexOf("ironhide_cin") >= 0; }
    public void Overlay(string msg) { }
    public void Log(string msg) { }
}

sealed class ContractProbeSkill : BotSkillBase
{
    public override string BotPrefix { get { return "probe_bot"; } }
    public override string DisplayNameZh { get { return "契约探针"; } }

    public int MissedEndCount = 0;
    public int BlockEnterCount = 0;
    public int OppBlockExitCount = 0;
    public int SidestepCount = 0;
    public int HitReactEnterCount = 0;
    public int OppHitReactExitCount = 0;
    public int OppSpecialCount = 0;
    public int OppBuffAppliedCount = 0;
    public int TestRollPostCount = 0;

    public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
    {
        if (ctx.IsMissed) MissedEndCount++;
    }
    public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
    {
        if (ctx.ModifierId == "probe_guaranteed") { rollResult = true; return true; }
        rollResult = false; return false;
    }
    public override void OnTestRollPost(SkillTestRollContext ctx, bool rollResult, ISkillBridge env) { TestRollPostCount++; }
    public override bool OnPowerGainRate(int p, ref float mult, ISkillBridge env) { mult *= 1.5f; return true; }
    public override void OnBlockState(int p, bool entered, ISkillBridge env) { if (entered) BlockEnterCount++; }
    public override void OnOpponentBlockState(int opp, bool entered, ISkillBridge env) { if (!entered) OppBlockExitCount++; }
    public override void OnDodgeEnter(int p, bool isSidestep, ISkillBridge env) { if (isSidestep) SidestepCount++; }
    public override void OnHitReactEnter(int p, ISkillBridge env) { HitReactEnterCount++; }
    public override void OnOpponentHitReactExit(int v, ISkillBridge env) { OppHitReactExitCount++; }
    public override void OnOpponentSpecialState(int opp, int sp, bool entered, ISkillBridge env) { if (entered) OppSpecialCount++; }
    public override void OnOpponentBuffApplied(int opp, string modId, ISkillBridge env) { OppBuffAppliedCount++; }
    public override bool OnReflectProj(int p, ref float reflectMod, ISkillBridge env) { reflectMod = 1.0f; return true; }
    public override bool OnUnblockableCheck(int ap, out bool unblockable, ISkillBridge env) { unblockable = true; return true; }
    public override bool OnProjectileSpeed(int p, bool isHeavy, ref float speedMult, ISkillBridge env) { speedMult *= 1.4f; return true; }
    public override bool OnRangedPierceCheck(int p, int atkLevel, ISkillBridge env) { return atkLevel == 4; }
    public override float OnFilterDamage(int tp, float finalDamage, ISkillBridge env) { return finalDamage * 0.5f; }
    public override bool OnCritDamageMod(int ap, int atkLevel, ref float bonus, ISkillBridge env) { bonus += 0.35f; return true; }
}

static class Program
{
    static int _passed = 0, _failed = 0;

    static void Assert(bool cond, string name)
    {
        if (cond) { _passed++; Console.WriteLine("[PASS] " + name); }
        else { _failed++; Console.WriteLine("[FAIL] " + name); }
    }

    static void TestBlasterSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "blaster_gs_leader2016";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Amp Charge: SP2 +1, SP1 +4 (1 base + 3 extra), capped at 10
        disp.NotifySpecialState(0, 2, true);
        Assert(env.CountBuffs(0, "blaster_amp_charge") == 1 && env.HasBuff(1, "blaster_sp2_interference"),
            "Blaster: SP2 grants +1 Amp Charge and applies 20s SP2 Interference");
        env.Rng.Enqueue(0.10f); // SP1 60% power gain
        disp.NotifySpecialState(0, 1, true);
        Assert(env.CountBuffs(0, "blaster_amp_charge") == 5 && env.HasBuff(0, "blaster_sp1_power_gain"),
            "Blaster: SP1 grants +4 Amp Charges and 10s Power Gain");
        env.Rng.Enqueue(0.90f);
        disp.NotifySpecialState(0, 1, true);
        env.Rng.Enqueue(0.90f);
        disp.NotifySpecialState(0, 1, true);
        Assert(env.CountBuffs(0, "blaster_amp_charge") == 10, "Blaster: Amp Charge caps at 10 stacks");

        // 2. +7% damage per Amp Charge on ranged/heavy, not on basic melee
        var rangedHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true };
        env.Rng.Enqueue(0.95f); // skip interference for isolation
        disp.NotifyHitConnected(rangedHit);
        Assert(Math.Abs(rangedHit.ModifiedDamage - 170f) < 0.01f, "Blaster: 10 Amp Charges scale ranged dmg 100 -> 170 (+70%)");

        var heavyHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true };
        disp.NotifyHitConnected(heavyHit);
        Assert(Math.Abs(heavyHit.ModifiedDamage - 170f) < 0.01f && env.HasBuff(1, "blaster_heavy_shock"),
            "Blaster: Heavy scales +70% and applies 5s shock on unblocked hit");

        var meleeHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
        disp.NotifyHitConnected(meleeHit);
        Assert(Math.Abs(meleeHit.ModifiedDamage - 100f) < 0.01f, "Blaster: Amp Charge does not scale basic melee damage");

        // 3. Basic ranged 85% Interference (even on block) & SP2 last-hit stun
        env.Rng.Enqueue(0.82f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, SpecialIndex = 0, IsBlocked = true });
        Assert(env.HasBuff(1, "blaster_interference"), "Blaster: basic ranged applies Interference at <0.85");

        env.Rng.Enqueue(0.50f); // 10 amps -> 70% stun
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true });
        Assert(env.HasBuff(1, "blaster_sp2_stun"), "Blaster: SP2 last hit stuns opponent based on Amp Charges");

        // 4. SP3 exit applies 1+amp (max 11) attack debuff stacks
        disp.NotifySpecialState(0, 3, true);
        disp.NotifySpecialState(0, 3, false);
        Assert(env.CountBuffs(1, "blaster_sp3_atk_debuff") == 11, "Blaster: SP3 applies 1+10=11 Attack Debuff stacks");

        // 5. Block shield duration: enter -> 30s, release -> 0.5s + 0.25s * amp (3.0s at 10 amp)
        disp.NotifyBlockState(0, true);
        Assert(env.HasBuff(0, "blaster_block_shield") && Math.Abs(env.GetBuffDuration(0, "blaster_block_shield") - 30.0f) < 0.01f,
            "Blaster: block enter grants 30s shield");
        disp.NotifyBlockState(0, false);
        Assert(Math.Abs(env.GetBuffDuration(0, "blaster_block_shield") - 3.0f) < 0.01f,
            "Blaster: block release sets shield duration 0.5 + 0.25*10 = 3.0s");

        // 6. Defending: clear SP3 atk debuff and SP2 interference to isolate basic interference (-22%) + shield extra (-20%)
        env.ConsumeBuff(1, "blaster_sp3_atk_debuff", 99);
        env.ConsumeBuff(1, "blaster_sp2_interference", 99);
        env.Hp[0] = 500f;
        env.Atk[1] = 200f;
        env.Rng.Enqueue(0.10f); // <0.40 repair
        var inRanged = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true };
        disp.NotifyHitConnected(inRanged);
        Assert(Math.Abs(inRanged.ModifiedDamage - 62.4f) < 0.05f && env.UnstopMs[0] == 600 &&
               env.HasBuff(0, "blaster_sig_absorb_unstoppable") && env.HasBuff(0, "blaster_sig_repair_basic") &&
               Math.Abs(env.Hp[0] - 534f) < 0.01f,
            "Blaster: defending Interference -22% & Shield -20% energy ranged, Unstoppable & 17% repair");

        env.UnstopMs[0] = 0;
        env.Rng.Enqueue(0.10f); // <0.40 repair on energy special (shockwave SP1 hit 1 is energy in truth source: Sp1EnergyMask=0x2)
        var inSp = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = "shockwave_gs", TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, HitIndex = 1, IsRanged = true };
        disp.NotifyHitConnected(inSp);
        Assert(Math.Abs(inSp.ModifiedDamage - 78f) < 0.05f && env.UnstopMs[0] == 0 &&
               env.HasBuff(0, "blaster_sig_repair_special") && Math.Abs(env.Hp[0] - 602f) < 0.01f,
            "Blaster: defending Shield on incoming energy SP repairs 34% without basic-only Unstoppable");
    }

    static void TestChromiaSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "chromia_gs_kabam";
        env.BotIds[1] = "arcee_gs_deluxe2014";
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Ranged 60% Deceleration (works on block; roll >= 0.60 misses)
        env.Rng.Enqueue(0.75f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
        Assert(!env.HasBuff(1, "chromia_ranged_decel"), "Chromia: ranged decel roll>=0.60 does not apply");

        env.Rng.Enqueue(0.40f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, IsBlocked = true });
        Assert(env.HasBuff(1, "chromia_ranged_decel"), "Chromia: ranged decel roll<0.60 applies on blocked ranged");

        // 2. Anti-evade suppresses decelerated opponent's evade
        bool evade;
        env.Rng.Enqueue(0.01f);
        bool antiHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = true }, out evade);
        Assert(antiHandled && !evade, "Chromia: Deceleration suppresses opponent evade");
        env.Rng.Clear(); // anti-evade short-circuited before defender rolled RNG

        // 3. SP last hit -> Power Surge + Sig Evade + 30% Acrolight Bomb
        env.Rng.Enqueue(0.20f); // <0.30 bomb
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true });
        Assert(env.HasBuff(0, "chromia_sig_power_surge") && env.HasBuff(0, "chromia_sig_evade") && env.HasBuff(1, "chromia_acrolight_bomb"),
            "Chromia: SP last hit grants Power Surge, Sig Evade, and plants Acrolight Bomb");

        // 4. Sig ranged evade dual-branch truncation & green callout
        env.Rng.Enqueue(0.10f); // <0.30 evade
        bool evHandled1 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evade);
        Assert(evHandled1 && evade, "Chromia: Sig ranged evade roll<0.30 returns handled=true, evade=true");
        env.Rng.Enqueue(0.50f); // >=0.30 miss, still handled=true
        bool evHandled2 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evade);
        Assert(evHandled2 && !evade, "Chromia: Sig ranged evade roll>=0.30 dual-branch truncates (handled=true, evade=false)");
        disp.NotifyEvadeTriggered(0, true);
        Assert(env.HasBuff(0, "gp_evade_callout"), "Chromia: evade triggered applies gp_evade_callout");

        // 5. Acrolight Bomb detonates after 5s -> ATK dmg + 2.5s stun
        env.Atk[0] = 200f;
        env.Hp[1] = 1000f;
        env.TimeMs += 5000;
        disp.Tick(env.TimeMs);
        Assert(Math.Abs(env.Hp[1] - 800f) < 0.01f && env.HasBuff(1, "chromia_bomb_direct_dmg") &&
               env.HasBuff(1, "chromia_bomb_stun") && Math.Abs(env.StunSec[1] - 2.5f) < 0.01f,
            "Chromia: Acrolight Bomb detonates after 5s for ATK damage and 2.5s stun");

        // 6. Unblocked hit on Chromia defuses Acrolight Bomb; ResetFight clears timers
        env.ConsumeBuff(1, "chromia_acrolight_bomb", 99); // MockSkillBridge does not auto-expire 5s buff on Tick
        env.ConsumeBuff(1, "chromia_bomb_stun", 1);
        env.Hp[1] = 800f;
        env.Rng.Enqueue(0.10f); // plant bomb again
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true });
        Assert(env.HasBuff(1, "chromia_acrolight_bomb"), "Chromia: SP2 re-plants Acrolight Bomb");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsBlocked = false });
        Assert(!env.HasBuff(1, "chromia_acrolight_bomb"), "Chromia: hitting Chromia unblocked defuses Acrolight Bomb");
        env.TimeMs += 5000;
        disp.Tick(env.TimeMs);
        Assert(Math.Abs(env.Hp[1] - 800f) < 0.01f && !env.HasBuff(1, "chromia_bomb_stun"),
            "Chromia: defused Acrolight Bomb does not detonate");
    }

    static void TestG1BumblebeeSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "bumblebee_gs_kabam";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Bee Brave close range (<=6.5) grants buffs & 4% remaining power/sec; clears when far
        env.OppDist = 5.0f;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "bumblebee_close_power") && env.HasBuff(0, "bumblebee_close_melee"),
            "G1Bumblebee: close range applies Bee Brave power & melee buffs");
        env.TimeMs += 1000;
        disp.Tick(env.TimeMs);
        Assert(Math.Abs(env.Mana[0] - 0.12f) < 0.001f, "G1Bumblebee: Bee Brave grants 4% of remaining power (0.12) after 1s");

        env.OppDist = 10.0f;
        env.TimeMs += 1000;
        disp.Tick(env.TimeMs);
        Assert(!env.HasBuff(0, "bumblebee_close_power") && !env.HasBuff(0, "bumblebee_close_melee") && Math.Abs(env.Mana[0] - 0.12f) < 0.001f,
            "G1Bumblebee: out of range clears Bee Brave buffs and stops power gain");

        // 2. Close melee +10% applies to melee & SP melee (!IsRanged), not ranged
        env.OppDist = 3.0f;
        disp.Tick(env.TimeMs);
        var meleeHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
        disp.NotifyHitConnected(meleeHit);
        var spMeleeHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsMelee = false, IsRanged = false };
        disp.NotifyHitConnected(spMeleeHit);
        var rangedHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true };
        disp.NotifyHitConnected(rangedHit);
        Assert(Math.Abs(meleeHit.ModifiedDamage - 110f) < 0.01f && Math.Abs(spMeleeHit.ModifiedDamage - 110f) < 0.01f && Math.Abs(rangedHit.ModifiedDamage - 100f) < 0.01f,
            "G1Bumblebee: Bee Brave scales basic & SP melee +10% (!IsRanged), not ranged");

        // 3. Shield Break: basic crit dispels all armor buffs -> 5s shock
        env.ApplyBuff(1, "armor_up_1", 10.0f);
        env.ApplyBuff(1, "armor_up_2", 10.0f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 0, IsCrit = true, IsMelee = true });
        Assert(!env.HasBuff(1, "armor_up_1") && !env.HasBuff(1, "armor_up_2") && env.HasBuff(1, "bumblebee_shield_break_shock"),
            "G1Bumblebee: basic crit clears all armor buffs and applies Shield Break Shock");

        // 4. Unblocked hit consumes 1 stack of sidestep crit & SP3 crit; blocked does not
        env.ApplyBuff(0, "bumblebee_sidestep_crit_rate", -1.0f);
        env.ApplyBuff(0, "bumblebee_sidestep_crit_rate", -1.0f);
        env.ApplyBuff(0, "bumblebee_sp3_crit_rate", -1.0f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsBlocked = true });
        Assert(env.CountBuffs(0, "bumblebee_sidestep_crit_rate") == 2 && env.CountBuffs(0, "bumblebee_sp3_crit_rate") == 1,
            "G1Bumblebee: blocked hit does not consume crit rate stacks");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsBlocked = false });
        Assert(env.CountBuffs(0, "bumblebee_sidestep_crit_rate") == 1 && env.CountBuffs(0, "bumblebee_sp3_crit_rate") == 0,
            "G1Bumblebee: unblocked hit consumes 1 sidestep crit & 1 SP3 crit stack");

        // 5. SP2 hit 0 -> 10s Power Lock; SP3 last hit -> 20x Crit Rate stacks
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 0 });
        Assert(env.HasBuff(1, "bumblebee_sp2_power_lock") && env.PowerLockMs[1] == 10000,
            "G1Bumblebee: SP2 first hit applies 10s Power Lock");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsLastHit = true });
        Assert(env.CountBuffs(0, "bumblebee_sp3_crit_rate") == 20,
            "G1Bumblebee: SP3 last hit grants 20x Crit Rate stacks");

        // 6. Melee evade triggered consumes dodge evade & applies gp_evade_callout
        env.ApplyBuff(0, "bumblebee_dodge_evade_melee", -1.0f);
        disp.NotifyEvadeTriggered(0, false);
        Assert(!env.HasBuff(0, "bumblebee_dodge_evade_melee") && env.HasBuff(0, "gp_evade_callout"),
            "G1Bumblebee: melee evade consumes dodge evade buff and applies gp_evade_callout");
    }

    static void TestRatchetSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "ratchet_gs_kabam";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Ranged +20% crit chance, melee 0%
        Assert(Math.Abs(disp.GetCritChanceBonus(0, 8, 0, false) - 0.20f) < 0.001f &&
               Math.Abs(disp.GetCritChanceBonus(0, 1, 0, false)) < 0.001f,
            "Ratchet: +20% crit chance on ranged (atkLevel=8), 0 on light");

        // 2. SP2: missing HP power (+0.96 * lost = 32%) & repair (18% * missing HP)
        env.MaxHp[0] = 1000f;
        env.Hp[0] = 500f; // 50% missing
        env.Mana[0] = 0f;
        disp.NotifySpecialState(0, 2, true);
        Assert(Math.Abs(env.Mana[0] - 0.48f) < 0.001f && Math.Abs(env.Hp[0] - 590f) < 0.01f &&
               env.HasBuff(0, "ratchet_sp2_power_gain") && env.HasBuff(0, "ratchet_sp2_repair"),
            "Ratchet: SP2 at 50% HP grants +0.48 mana (32% scale) and repairs 90 HP (18%)");

        // 3. Emergency Repair: single hit dmg > 120% opp ATK -> 60% chance HoT repair full hit dmg over 4s
        env.Hp[0] = 500f;
        env.Atk[1] = 100f;
        env.Rng.Enqueue(0.50f); // <0.60
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], ModifiedDamage = 160f });
        Assert(env.HasBuff(0, "ratchet_sig_emergency_repair") && Math.Abs(env.Hp[0] - 500f) < 0.01f,
            "Ratchet: Emergency Repair queues 4s HoT without instant heal");
        for (int t = 0; t < 4; t++) { env.TimeMs += 1000; disp.Tick(env.TimeMs); }
        Assert(Math.Abs(env.Hp[0] - 660f) < 0.01f, "Ratchet: Emergency Repair heals 160 HP over 4s");

        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], ModifiedDamage = 120f });
        for (int t = 0; t < 4; t++) { env.TimeMs += 1000; disp.Tick(env.TimeMs); }
        Assert(Math.Abs(env.Hp[0] - 660f) < 0.01f, "Ratchet: damage <= 120% opp ATK does not trigger Emergency Repair");

        // 3b. SP3 grants +50% Crit Rate buff (16s)
        disp.NotifySpecialState(0, 3, true);
        Assert(env.HasBuff(0, "ratchet_sp3_crit_rate"), "Ratchet: SP3 grants +50% crit rate buff");

        // 4. Heavy action ended below 50% HP -> Self Diagnosis (10s HoT + power buffs only, no instant double heal)
        env.Hp[0] = 400f;
        env.Mana[0] = 0f;
        disp.NotifyAttackEnded(0, 4);
        Assert(env.HasBuff(0, "ratchet_self_diagnosis") && env.HasBuff(0, "ratchet_self_diag_pwr"),
            "Ratchet: Heavy completion <50% HP triggers Self Diagnosis buffs");

        // 5. Ranged crit -> 6.5s shock; SP3 last hit -> 4.0s shock
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, IsCrit = true });
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsLastHit = true });
        Assert(env.HasBuff(1, "ratchet_ranged_shock") && env.HasBuff(1, "ratchet_sp3_shock"),
            "Ratchet: ranged crit & SP3 last hit apply Shock debuffs");

        // 6. SP1 last hit stun scales 40% + 20% per shock stack (2 shocks -> 80%)
        env.Rng.Enqueue(0.70f); // >= 0.40 base, < 0.80 boosted
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true });
        Assert(env.HasBuff(1, "ratchet_sp1_wrench_stun") && Math.Abs(env.StunSec[1] - 2.5f) < 0.01f,
            "Ratchet: SP1 last hit with 2 Shocks scales stun chance to 80% and stuns 2.5s");
    }

        static void TestBludgeonSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "bludgeon_gs_rd20";
            env.BotIds[1] = "optimusprime_cin_tf";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Normal crit bleed (25%): roll 0.50 misses, roll 0.10 hits
            env.Rng.Enqueue(0.50f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsCrit = true, IsMelee = true
            });
            Assert(!env.HasBuff(1, "bludgeon_normal_crit_bleed"), "雷震: normal crit roll>=0.25 does not bleed");

            env.Rng.Enqueue(0.10f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsCrit = true, IsMelee = true
            });
            Assert(env.HasBuff(1, "bludgeon_normal_crit_bleed") && Math.Abs(env.GetBuffDuration(1, "bludgeon_normal_crit_bleed") - 5.0f) < 0.01f,
                "雷震: normal crit roll<0.25 applies 5s bleed");

            // 2. SP sword crit bleed (85%): SP1 hit (non-last) roll 0.50 hits (0.50 < 0.85)
            env.Rng.Enqueue(0.50f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = false, IsCrit = true
            });
            Assert(env.HasBuff(1, "bludgeon_sp_crit_bleed"), "雷震: SP1 sword crit roll<0.85 applies sp crit bleed");

            // 3. Struck by crit (60%) grants stackable 51% armor for 7s; Heavy start refreshes all stacks to 7s
            env.Rng.Enqueue(0.30f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                IsCrit = true
            });
            env.ApplyBuff(0, "bludgeon_crit_struck_armor", 2.0f); // 2nd stack at lower duration
            Assert(env.CountBuffs(0, "bludgeon_crit_struck_armor") == 2, "雷震: struck crit grants stackable armor");
            disp.NotifyAttackStart(0, 4); // Heavy start refreshes all armor stacks
            Assert(env.CountBuffs(0, "bludgeon_crit_struck_armor") == 2 && Math.Abs(env.GetBuffDuration(0, "bludgeon_crit_struck_armor") - 7.0f) < 0.01f,
                "雷震: heavy start refreshes all armor stacks to 7s without adding stacks");

            // 4. Heavy hit stun (19%)
            env.ConsumeBuff(1, "gp_stun", 10);
            env.StunSec[1] = 0f;
            env.Rng.Enqueue(0.10f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsHeavy = true
            });
            Assert(env.HasBuff(1, "bludgeon_heavy_stun") && Math.Abs(env.StunSec[1] - 1.5f) < 0.01f,
                "雷震: heavy hit roll<0.19 stuns target for 1.5s");

            // 5. SP1 last hit bleed (50%)
            env.Rng.Enqueue(0.40f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = true
            });
            Assert(env.HasBuff(1, "bludgeon_sp1_bleed") && Math.Abs(env.GetBuffDuration(1, "bludgeon_sp1_bleed") - 6.0f) < 0.01f,
                "雷震: SP1 last hit roll<0.50 applies 6s bleed");

            // 6. SP2 last hit stun (64%)
            env.ConsumeBuff(1, "gp_stun", 10);
            env.StunSec[1] = 0f;
            env.Rng.Enqueue(0.50f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, IsLastHit = true
            });
            Assert(env.HasBuff(1, "bludgeon_sp2_stun") && Math.Abs(env.StunSec[1] - 2.5f) < 0.01f,
                "雷震: SP2 last hit roll<0.64 stuns target for 2.5s");

            // 7. SP3 end stun (90%)
            env.ConsumeBuff(1, "gp_stun", 10);
            env.StunSec[1] = 0f;
            env.Rng.Enqueue(0.80f);
            disp.NotifySpecialState(0, 3, false);
            Assert(env.HasBuff(1, "bludgeon_sp3_stun") && Math.Abs(env.StunSec[1] - 3.5f) < 0.01f,
                "雷震: SP3 end roll<0.90 stuns target for 3.5s");

            // 8. Metallikato: missed melee attack grants permanent buff, next unblocked crit consumes it
            disp.NotifyAttackEnded(new SkillAttackEndContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                AttackLevel = 1, IsMissed = true
            });
            Assert(env.HasBuff(0, "bludgeon_metallikato_crit_dmg") && Math.Abs(env.GetBuffDuration(0, "bludgeon_metallikato_crit_dmg") - (-1.0f)) < 0.01f,
                "雷震: missed melee attack grants Metallikato crit damage buff");

            env.Rng.Enqueue(0.90f); // miss crit bleed so only metallikato consumption is tested
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsCrit = true, IsMelee = true
            });
            Assert(!env.HasBuff(0, "bludgeon_metallikato_crit_dmg"),
                "雷震: next unblocked crit consumes Metallikato buff");
        }

        static void TestScorponokSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "scorponok_bw_kabam";
            env.BotIds[1] = "optimusprime_cin_tf";
            env.Atk[0] = 200f;
            env.Hp[0] = 500f;
            env.MaxHp[0] = 1000f;
            env.Hp[1] = 1000f;
            env.MaxHp[1] = 1000f;
            disp.Bridge = env;
            disp.ResetFight();

            // 1. 被动 - 毒液充能：首帧对齐后，充满 1 格和 2 格能量获得 2 层，攻击力 +40%
            env.Mana[0] = 0.0f;
            disp.Tick(env.TimeMs);
            env.TimeMs += 500;
            env.Mana[0] = 2.0f;
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "scorponok_venom_charge") == 2, "巨蝎勇士: 充满2格能量获得2层毒液充能");

            var lightHit = new SkillHitContext
            {
                AttackerIndex = 0,
                TargetIndex = 1,
                AttackerBotId = env.BotIds[0],
                TargetBotId = env.BotIds[1],
                ModifiedDamage = 100f,
                SpecialIndex = 0
            };
            disp.NotifyHitConnected(lightHit);
            Assert(Math.Abs(lightHit.ModifiedDamage - 140f) < 0.01f, "巨蝎勇士: 2层毒液充能提升40%攻击伤害");

            // 2. 觉醒 - 再生毒素：受到非特殊攻击修复 65% 所造成伤害
            float hpBefore = env.Hp[0];
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1,
                TargetIndex = 0,
                AttackerBotId = env.BotIds[1],
                TargetBotId = env.BotIds[0],
                ModifiedDamage = 100f,
                SpecialIndex = 0
            });
            Assert(Math.Abs((env.Hp[0] - hpBefore) - 65f) < 0.01f, "巨蝎勇士: 再生毒素受到非特殊攻击回复65%伤害");

            // 3. SP1/SP3 目眩：SP1 命中施加 scorponok_sp1_daze；SP3 退出兜底施加 scorponok_sp3_daze
            disp.NotifySpecialState(0, 1, true);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0,
                TargetIndex = 1,
                AttackerBotId = env.BotIds[0],
                TargetBotId = env.BotIds[1],
                SpecialIndex = 1
            });
            Assert(env.HasBuff(1, "scorponok_sp1_daze"), "巨蝎勇士: SP1命中施加目眩");

            disp.NotifySpecialState(0, 3, true);
            disp.NotifySpecialState(0, 3, false);
            Assert(env.HasBuff(1, "scorponok_sp3_daze"), "巨蝎勇士: SP3结束兜底施加26秒目眩");

            // 4. 重击转化毒液充能为逆火，对手释放SP触发每层 153% ATK 瞬间震击并消耗
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0,
                TargetIndex = 1,
                AttackerBotId = env.BotIds[0],
                TargetBotId = env.BotIds[1],
                IsHeavy = true,
                SpecialIndex = 0,
                ModifiedDamage = 100f
            });
            Assert(env.CountBuffs(0, "scorponok_venom_charge") == 0 && env.CountBuffs(1, "scorponok_venom_backfire_passive") == 2,
                "巨蝎勇士: 重击将2层毒液充能转化为2层逆火");

            float oppHpBefore = env.Hp[1];
            disp.NotifySpecialState(1, 1, true);
            float expectedShock = 200f * 1.53f * 2f;
            Assert(Math.Abs((oppHpBefore - env.Hp[1]) - expectedShock) < 0.01f && env.CountBuffs(1, "scorponok_venom_backfire_passive") == 0,
                "巨蝎勇士: 对手使用SP触发2层逆火153%ATK瞬间震击并消耗逆火");

            // 5. SP2 末击转化 >=3 层逆火并自然到期触发 500% ATK 4秒震击 DOT
            env.Mana[0] = 0.0f;
            disp.Tick(env.TimeMs);
            env.TimeMs += 100;
            env.Mana[0] = 3.0f;
            disp.Tick(env.TimeMs);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0,
                TargetIndex = 1,
                AttackerBotId = env.BotIds[0],
                TargetBotId = env.BotIds[1],
                SpecialIndex = 2,
                IsLastHit = true,
                ModifiedDamage = 100f
            });
            Assert(env.CountBuffs(1, "scorponok_venom_backfire_sp2") == 3, "巨蝎勇士: SP2末击将3层毒液充能转化为3层逆火");
            env.TimeMs += 12200;
            disp.Tick(env.TimeMs);
            Assert(env.HasBuff(1, "scorponok_backfire_expire_shock"), "巨蝎勇士: 3层逆火自然到期施加500%ATK震击");
        }

        static void TestMixmasterSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "mixmaster_cin_rotf";
            env.BotIds[1] = "optimusprime_cin_tf";
            env.Atk[0] = 200f;
            env.Hp[0] = 500f;
            env.MaxHp[0] = 1000f;
            env.Hp[1] = 1000f;
            env.MaxHp[1] = 1000f;
            disp.Bridge = env;
            disp.ResetFight();

            // 1. 被动 - 5秒蓄能：先叠满6层特殊伤害 (+27%/层)，再叠暴击伤害 (+18.9%/层)
            disp.Tick(env.TimeMs); // 初始化 5s 计时并挂上 mixmaster_charge_cd
            Assert(env.HasBuff(0, "mixmaster_charge_cd"), "搅拌者: 初始Tick挂上5秒蓄能倒计时图标");
            for (int i = 0; i < 6; i++)
            {
                env.TimeMs += 5000;
                disp.Tick(env.TimeMs);
            }
            Assert(env.CountBuffs(0, "mixmaster_special_dmg_buff") == 6, "搅拌者: 每5秒获得特殊伤害增益至上限6层");

            env.TimeMs += 5000;
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "mixmaster_crit_dmg_buff") == 1, "搅拌者: 满6层特殊伤害后每5秒获得暴击伤害增益");

            // 2. 特殊技伤害加成、暴击伤害加成及末击消耗全部增益
            var spHit = new SkillHitContext
            {
                AttackerIndex = 0,
                TargetIndex = 1,
                AttackerBotId = env.BotIds[0],
                TargetBotId = env.BotIds[1],
                SpecialIndex = 2,
                IsCrit = true,
                IsLastHit = true,
                ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(spHit);
            float expectedDmg = 100f * (1.0f + 0.189f * 1f) * (1.0f + 0.27f * 6f);
            Assert(Math.Abs(spHit.ModifiedDamage - expectedDmg) < 0.05f, "搅拌者: SP暴击命中同时乘算6层特伤与1层暴伤");
            Assert(env.CountBuffs(0, "mixmaster_special_dmg_buff") == 0 && env.CountBuffs(0, "mixmaster_crit_dmg_buff") == 0,
                "搅拌者: 特殊技末击命中消耗全部特伤与暴伤增益");

            // 3. 被动 - 破防暴击：目标身上有伤害减益时暴击几率 +50%
            env.ApplyBuff(1, "mixmaster_ranged_acid", 9.0f);
            float critBonus = disp.GetCritChanceBonus(0, 1, 0, false);
            Assert(Math.Abs(critBonus - 0.50f) < 0.001f, "搅拌者: 对手有伤害减益时暴击率+50%");

            // 4. 觉醒 - 震荡格挡：格挡物理攻击按损血减伤最多40%，适时格挡(<=380ms)招架反伤40%ATK并获1层蓄能
            env.BlockEnterMs[0] = env.TimeMs - 500; // 非适时格挡 (>380ms)，测试减伤: 损血50% -> dr=20%
            var blockedSp = new SkillHitContext
            {
                AttackerIndex = 1,
                TargetIndex = 0,
                AttackerBotId = env.BotIds[1],
                TargetBotId = env.BotIds[0],
                IsBlocked = true,
                IsRanged = false,
                SpecialIndex = 1,
                ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(blockedSp);
            Assert(Math.Abs(blockedSp.ModifiedDamage - 80f) < 0.01f, "搅拌者: 损血50%时震荡格挡物理攻击减伤20%");

            env.BlockEnterMs[0] = env.TimeMs - 200; // 适时格挡 (<=380ms) 基本近战攻击
            float oppHpBefore = env.Hp[1];
            var parryHit = new SkillHitContext
            {
                AttackerIndex = 1,
                TargetIndex = 0,
                AttackerBotId = env.BotIds[1],
                TargetBotId = env.BotIds[0],
                IsBlocked = true,
                IsRanged = false,
                SpecialIndex = 0,
                ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(parryHit);
            Assert(parryHit.ModifiedDamage == 0f && Math.Abs((oppHpBefore - env.Hp[1]) - 80f) < 0.01f &&
                   env.CountBuffs(0, "mixmaster_special_dmg_buff") == 1,
                "搅拌者: 适时格挡基本近战免伤并反击40%ATK且获得1层特殊伤害蓄能");

            // 5. OnTestRoll 门禁：远程酸液交由原生 count=1,2 过滤，不被 HitIndex=100 误杀；SP技能仅末击判定
            bool rollRes;
            bool handledRng100 = disp.CheckTestRoll(new SkillTestRollContext
            {
                OwnerBotId = env.BotIds[0],
                ModifierId = "mixmaster_ranged_acid",
                LastHitIndex = 100
            }, out rollRes);
            Assert(!handledRng100, "搅拌者: 远程酸液不被投射物哨兵 HitIndex=100 拦截");

            bool handledSpNonLast = disp.CheckTestRoll(new SkillTestRollContext
            {
                OwnerBotId = env.BotIds[0],
                ModifierId = "mixmaster_s2_burn",
                CurrentHitIsLast = false
            }, out rollRes);
            Assert(handledSpNonLast && !rollRes, "搅拌者: SP2燃烧非末击拦截不触发");
        }

        static void TestCheetorSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "cheetor_bw_transmetal";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Power Guard: blocks leak/drain/power_burn on Cheetor
            var burnGate = new SkillBuffGateContext { ModifierId = "generic_power_burn", TargetPlayerIndex = 0 };
            bool gated = disp.CheckBuffGate(burnGate);
            Assert(gated && !burnGate.AllowApplication, "Cheetor: Power Guard blocks power_burn debuff");

            var leakGate = new SkillBuffGateContext { ModifierId = "power_leak_debuff", TargetPlayerIndex = 0 };
            Assert(disp.CheckBuffGate(leakGate) && !leakGate.AllowApplication, "Cheetor: Power Guard blocks leak debuff");

            // 2. Critical Bleed: 45% on unblocked melee crit
            env.Rng.Enqueue(0.20f); // < 0.45 -> trigger
            var critHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f,
                IsCrit = true, IsRanged = false, IsBlocked = false
            };
            disp.NotifyHitConnected(critHit);
            Assert(env.HasBuff(1, "cheetor_crit_bleed"), "Cheetor: Melee crit triggers cheetor_crit_bleed on roll < 0.45");

            // 3. Combo Power Gain: L4 and M2 grant +0.075 mana (+2.5% max) & buff
            env.Mana[0] = 0.0f;
            env.ComboLightIdx[0] = 4;
            var l4Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                ActionType = 1, SpecialIndex = 0, HitIndex = 3,
                BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(l4Hit);
            Assert(Math.Abs(env.Mana[0] - 0.075f) < 0.001f && env.HasBuff(0, "cheetor_combo_power_gain"),
                "Cheetor: L4 grants +2.5% max power (0.075 mana) and combo power buff");

            env.ComboMediumIdx[0] = 2;
            var m2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                ActionType = 2, SpecialIndex = 0, HitIndex = 0,
                BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(m2Hit);
            Assert(Math.Abs(env.Mana[0] - 0.15f) < 0.001f, "Cheetor: M2 grants additional +2.5% max power (0.15 mana total)");

            // 4. Heavy Ranged Pierce (35%) vs Evade (65% -> 100% evade)
            env.Rng.Enqueue(0.10f); // < 0.35 -> pierce
            env.HeavyAttacking[0] = true;
            disp.NotifyAttackStart(0, 4);
            Assert(disp.CheckRangedPierce(0, 4), "Cheetor: Heavy rolls < 0.35 -> ranged pierce active");

            env.Rng.Enqueue(0.80f); // >= 0.35 -> no pierce, 100% evade ranged
            disp.NotifyAttackStart(0, 4);
            bool heavyEvade;
            bool heavyHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out heavyEvade);
            Assert(!disp.CheckRangedPierce(0, 4) && heavyHandled && heavyEvade,
                "Cheetor: Heavy without pierce evades ranged 100%");
            env.HeavyAttacking[0] = false;
            disp.Tick(3000); // expire heavy window

            // 5. SP1: last hit applies bleed + heal block; removing bleed clears heal block on tick
            var sp1Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = true,
                BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(sp1Hit);
            Assert(env.HasBuff(1, "cheetor_sp1_bleed") && env.HasBuff(1, "cheetor_sp1_heal_block"),
                "Cheetor: SP1 last hit applies bleed and heal block");

            env.ConsumeBuff(1, "cheetor_sp1_bleed", 99);
            env.ConsumeBuff(1, "cheetor_crit_bleed", 99);
            disp.Tick(3100);
            Assert(!env.HasBuff(1, "cheetor_sp1_heal_block"),
                "Cheetor: Heal block clears on tick once target bleed is removed");

            // 6. SP2: missing opponent mana dmg amp (0 mana -> +50%) + 12s power rate buff
            env.Mana[1] = 0.0f;
            var sp2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, IsLastHit = true,
                BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(sp2Hit);
            Assert(Math.Abs(sp2Hit.ModifiedDamage - 150f) < 0.01f && env.HasBuff(0, "cheetor_sp2_power_buff"),
                "Cheetor: SP2 vs 0-mana target deals +50% dmg (150) and grants power buff");

            // 7. SP3: missing opponent mana dmg amp (1.5/3.0 mana -> +50%) + 10s power lock + 3% power burn
            env.Mana[1] = 1.5f;
            var sp3Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, IsLastHit = true,
                BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(sp3Hit);
            Assert(Math.Abs(sp3Hit.ModifiedDamage - 150f) < 0.01f &&
                   env.HasBuff(1, "cheetor_sp3_power_lock") && env.PowerLockMs[1] == 10000 &&
                   Math.Abs(env.Mana[1] - 1.41f) < 0.001f && env.HasBuff(1, "cheetor_sp3_power_burn"),
                "Cheetor: SP3 scales by opponent missing mana, applies power lock, and burns 3% mana");

            // 8. Signature Feral Strike: filling mana bar activates buff + opponent red E92A anti-evade icon
            env.Mana[0] = 1.0f;
            disp.Tick(3200);
            Assert(env.HasBuff(0, "cheetor_signature_feral_strike") && env.HasBuff(1, "cheetor_feral_anti_evade"),
                "Cheetor: Filling 1 mana bar activates Feral Strike & opponent anti-evade icon");

            float critBonus = disp.GetCritChanceBonus(0, 1, 0, false);
            Assert(Math.Abs(critBonus - 0.00f) < 0.001f, "Cheetor: Feral Strike crit comes natively from crit_rate buff (no double add)");

            var feralHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(feralHit);
            Assert(Math.Abs(feralHit.ArmorPenetration - 1.0f) < 0.001f,
                "Cheetor: Feral Strike sets ArmorPenetration = 1.0");

            var oppEvadeCtx = new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = false };
            bool oppEvade;
            bool antiHandled = disp.CheckEvade(oppEvadeCtx, out oppEvade);
            Assert(antiHandled && !oppEvade, "Cheetor: Feral Strike blocks opponent evade via OnAntiEvadeCheck");

            env.Rng.Enqueue(0.10f); // < 0.25 -> melee evade hit
            bool feralEvadePass;
            bool feralEvadeHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out feralEvadePass);
            env.Rng.Enqueue(0.80f); // >= 0.25 -> melee evade miss (must still return true)
            bool feralEvadeMiss;
            bool feralMissHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out feralEvadeMiss);
            Assert(feralEvadeHandled && feralEvadePass && feralMissHandled && !feralEvadeMiss,
                "Cheetor: Feral Strike 25% melee evade truncates both hit and miss branches");

            disp.NotifyEvadeTriggered(0, false);
            Assert(env.HasBuff(0, "gp_evade_callout"), "Cheetor: OnEvadeTriggered applies gp_evade_callout");

            var oppSkillGate = new SkillBuffGateContext { ModifierId = "megatron_armor_up", TargetPlayerIndex = 1 };
            Assert(disp.CheckBuffGate(oppSkillGate) && !oppSkillGate.AllowApplication,
                "Cheetor: Feral Strike suppresses opponent skill buffs");
        }

        static void TestDinobotSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "dinobot_bw_kabam";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Armor Piercing: melee 65%, melee crit 100%, ranged 0%
            var meleeHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
            disp.NotifyHitConnected(meleeHit);
            Assert(Math.Abs(meleeHit.ArmorPenetration - 0.65f) < 0.001f, "Dinobot: melee grants 65% armor penetration");

            var meleeCrit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsCrit = true };
            disp.NotifyHitConnected(meleeCrit);
            Assert(Math.Abs(meleeCrit.ArmorPenetration - 1.00f) < 0.001f, "Dinobot: melee crit grants 100% armor penetration");

            var rangedHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true };
            disp.NotifyHitConnected(rangedHit);
            Assert(Math.Abs(rangedHit.ArmorPenetration) < 0.001f, "Dinobot: ranged does not gain armor penetration");

            // 2. Well-timed block proficiency (<= 380ms -> -50% blocked damage)
            env.BlockEnterMs[0] = 1000;
            env.TimeMs = 1300;
            env.Atk[1] = 300f;
            env.Hp[1] = 1000f;
            env.Rng.Enqueue(0.90f); // skip melee reflect for clean damage check
            var wtbHit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsBlocked = true };
            disp.NotifyHitConnected(wtbHit);
            Assert(Math.Abs(wtbHit.ModifiedDamage - 50f) < 0.01f && Math.Abs(env.Hp[1] - 1000f) < 0.01f,
                "Dinobot: well-timed block <=380ms halves blocked damage (100 -> 50)");

            // 3. Blocking Dash attack -> 100% 40% Armor Break (9s) + 20% opp atk reflect
            env.TimeMs = 2000;
            env.DashAttacking[1] = true;
            env.Hp[1] = 1000f;
            var dashBlk = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsBlocked = true };
            disp.NotifyHitConnected(dashBlk);
            env.DashAttacking[1] = false;
            Assert(env.HasBuff(1, "dinobot_dash_block_break") && Math.Abs(env.Hp[1] - 940f) < 0.01f,
                "Dinobot: blocking dash applies 9s armor break and reflects 20% opp ATK (60)");

            // 4. Blocking normal melee -> 60% chance to reflect 10% opp atk
            env.Hp[1] = 1000f;
            env.Rng.Enqueue(0.40f);
            var meleeBlk = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsBlocked = true };
            disp.NotifyHitConnected(meleeBlk);
            Assert(Math.Abs(env.Hp[1] - 970f) < 0.01f, "Dinobot: blocking melee reflects 10% opp ATK (30) when roll < 0.60");

            // 5. SP3 repair only on bite hits (1..3), not hit 0 or laser hits 4..7
            var sp3Intro = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, HitIndex = 0 };
            disp.NotifyHitConnected(sp3Intro);
            Assert(env.CountBuffs(0, "dinobot_sp3_repair") == 0, "Dinobot: SP3 hit 0 skips repair");

            env.Rng.Enqueue(0.30f);
            var sp3Bite = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, HitIndex = 2 };
            disp.NotifyHitConnected(sp3Bite);
            var sp3Laser = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, HitIndex = 4 };
            disp.NotifyHitConnected(sp3Laser);
            Assert(env.CountBuffs(0, "dinobot_sp3_repair") == 1, "Dinobot: SP3 bite hit 2 grants repair and laser hit 4 skips");

            // 6. Sig Survival of the Fittest: +20% blocked dmg vs armor-broken opp & 20% unblockable
            env.BlockEnterMs[1] = 2000;
            env.TimeMs = 2500;
            env.Rng.Enqueue(0.50f); // roll >= 0.20 -> not unblockable -> blocked dmg +20%
            disp.NotifyAttackStart(0, 1);
            bool unblockable;
            bool handled = disp.CheckUnblockable(0, out unblockable);
            var sigBlocked = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsBlocked = true };
            disp.NotifyHitConnected(sigBlocked);
            Assert(!handled && !unblockable && Math.Abs(sigBlocked.ModifiedDamage - 120f) < 0.01f,
                "Dinobot: sig boosts blocked damage +20% vs armor-broken target");

            env.TimeMs = 2700;
            env.Rng.Enqueue(0.10f); // roll < 0.20 -> unblockable + callout on landing
            disp.NotifyAttackStart(0, 1);
            handled = disp.CheckUnblockable(0, out unblockable);
            var sigBreak = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsBlocked = false };
            disp.NotifyHitConnected(sigBreak);
            Assert(handled && unblockable && env.HasBuff(0, "dinobot_sig_callout"),
                "Dinobot: sig 20% unblockable breaks guard and triggers callout vs armor-broken target");
        }

        static void TestHoundSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "hound_cin_tlk";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Init defaults to Inferno; ranged block hold 0.6s switches to Precision & cleanses stun/daze
            env.TimeMs = 1000;
            disp.Tick(1000);
            Assert(env.HasBuff(0, "hound_mode_inferno"), "Hound: initializes in Inferno Ammo mode");

            env.OppDist = 12f;
            env.ApplyBuff(0, "stun", 2.0f);
            env.ApplyBuff(0, "daze", 2.0f);
            disp.NotifyBlockState(0, true);
            env.TimeMs = 1600;
            disp.Tick(1600);
            disp.NotifyBlockState(0, false);
            Assert(env.HasBuff(0, "hound_mode_precision") && !env.HasBuff(0, "hound_mode_inferno") &&
                   !env.HasBuff(0, "stun") && !env.HasBuff(0, "daze"),
                "Hound: ranged 0.6s block switches to Precision Ammo and cleanses stun/daze");

            // 2. Precision Ammo: ranged anti-evade, +50% ranged crit, shot 2/3 dispels armor
            var evadeCtx = new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = true };
            bool evadeOut;
            bool evadeHandled = disp.CheckEvade(evadeCtx, out evadeOut);
            float critBonus = disp.GetCritChanceBonus(0, 8, 0, false);
            Assert(evadeHandled && !evadeOut && Math.Abs(critBonus - 0.50f) < 0.001f,
                "Hound: Precision Ammo grants ranged anti-evade and +50% ranged crit chance");

            env.ApplyBuff(1, "megatron_armor_up", 10.0f);
            env.Rng.Enqueue(0.50f); // < 0.60 on shot 2 (HitIndex=1)
            var precShot2 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, HitIndex = 1, IsBlocked = true };
            disp.NotifyHitConnected(precShot2);
            Assert(!env.HasBuff(1, "megatron_armor_up"), "Hound: Precision 2nd shot dispels opponent armor buff");

            // 3. Switch back to Inferno; ranged crit burns, 3rd shot refreshes debuffs, +80% crit dmg vs burning
            env.TimeMs = 2000;
            disp.NotifyBlockState(0, true);
            env.TimeMs = 2600;
            disp.Tick(2600);
            disp.NotifyBlockState(0, false);
            var infCrit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, HitIndex = 0, IsCrit = true };
            disp.NotifyHitConnected(infCrit);
            int beforeRefresh = env.RefreshedDebuffCount;
            var infShot3 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, HitIndex = 2 };
            disp.NotifyHitConnected(infShot3);
            float critDmgBonus = disp.GetCritDamageBonus(0, 8);
            Assert(env.HasBuff(1, "hound_inferno_burn") && env.RefreshedDebuffCount > beforeRefresh && Math.Abs(critDmgBonus - 0.80f) < 0.001f,
                "Hound: Inferno ranged crit burns, 3rd shot refreshes debuffs, +80% crit dmg vs burning");

            // 4. Heavy hit -> +10% armor + 50% crit res debuff
            env.Rng.Enqueue(0.30f);
            var heavyHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true };
            disp.NotifyHitConnected(heavyHit);
            Assert(env.HasBuff(0, "hound_armor_up") && env.HasBuff(1, "hound_heavy_crit_res_debuff"),
                "Hound: heavy hit grants armor up and applies crit resistance debuff");

            // 5. Sig Warrior Ballerina: evading ranged -> +200% dmg, +40% speed, 5s
            disp.NotifyEvadeTriggered(0, true);
            Assert(env.HasBuff(0, "hound_sig_ranged_boost") && Math.Abs(env.RangedDmgBonus[0] - 2.0f) < 0.001f && Math.Abs(env.RangedSpeedBonus[0] - 0.40f) < 0.001f,
                "Hound: evading ranged triggers Warrior Ballerina (+200% dmg, +40% speed)");

            // 6. SP1 (Inferno burn) & SP2 (bleed + burn) & SP3 (armor + melee-triggered 20s crit res debuff)
            var sp1Last = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true };
            disp.NotifyHitConnected(sp1Last);
            env.Rng.Enqueue(0.40f);
            var sp2Mid = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = false };
            disp.NotifyHitConnected(sp2Mid);
            env.Rng.Enqueue(0.40f);
            var sp2Last = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true };
            disp.NotifyHitConnected(sp2Last);
            Assert(env.HasBuff(1, "hound_sp1_burn") && env.HasBuff(1, "hound_sp2_bleed") && env.HasBuff(1, "hound_sp2_burn"),
                "Hound: SP1 Inferno burn and SP2 bleed/burn apply properly");

            disp.NotifySpecialState(0, 3, false);
            var oppMelee = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsMelee = true };
            disp.NotifyHitConnected(oppMelee);
            Assert(env.CountBuffs(0, "hound_armor_up") >= 2 && env.HasBuff(1, "hound_sp3_crit_res_debuff") &&
                   Math.Abs(env.BuffDurations[1]["hound_sp3_crit_res_debuff"] - 20.0f) < 0.01f,
                "Hound: SP3 exit grants armor & crit res debuff that starts 20s timer on opponent melee hit");
        }

        static void TestG1IronhideSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "ironhide_gs_kabam";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Battle start: 5x 4% passive armor
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "ironhide_gs_passive_armor_up") == 5, "G1Ironhide: battle start grants 5x passive armor");

            // 2. Gaining new armor has 50% chance to grant +20% melee buff; scales SP melee (!IsRanged)
            env.Rng.Enqueue(0.10f); // <0.50 -> +20% melee
            disp.NotifyBuffApplied(0, "ironhide_gs_passive_armor_up");
            Assert(env.CountBuffs(0, "ironhide_gs_armor_melee_buff") == 1, "G1Ironhide: new armor procs +20% melee buff");
            var spMelee = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsMelee = false, IsRanged = false
            };
            disp.NotifyHitConnected(spMelee);
            Assert(Math.Abs(spMelee.ModifiedDamage - 120f) < 0.01f, "G1Ironhide: melee buff scales SP melee (!IsRanged) 100 -> 120");

            // 3. Struck (even blocked) has 30% chance to grant 12% armor
            env.Rng.Enqueue(0.10f); // <0.30
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                IsBlocked = true, IsMelee = true
            });
            Assert(env.CountBuffs(0, "ironhide_gs_struck_armor_up") == 1, "G1Ironhide: struck while blocking procs 12% armor");

            // 4. M2 hit when armor < 5 grants M2 armor; refresh does not trigger OnBuffApplied melee
            env.ConsumeBuff(0, "ironhide_gs_passive_armor_up", 5);
            env.ConsumeBuff(0, "ironhide_gs_struck_armor_up", 1);
            env.ComboMediumIdx[0] = 2;
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                ActionType = 2, SpecialIndex = 0, HitIndex = 0, IsMelee = true
            });
            Assert(env.CountBuffs(0, "ironhide_gs_m2_armor_up") == 1, "G1Ironhide: M2 hit grants 2% armor when stacks < 5");

            // 5. Block 1.5s Purify consumes 1 armor & removes 1 debuff
            env.ApplyBuff(0, "dmg_bleed", 5.0f);
            env.BlockEnterMs[0] = env.TimeMs;
            disp.NotifyBlockState(0, true);
            Assert(env.HasBuff(0, "ironhide_gs_block_purify"), "G1Ironhide: entering block with debuff + armor starts purify");
            env.TimeMs += 1500;
            disp.Tick(env.TimeMs);
            Assert(!env.HasBuff(0, "dmg_bleed") && env.CountBuffs(0, "ironhide_gs_m2_armor_up") == 0,
                "G1Ironhide: 1.5s block purifies debuff and consumes 1 armor");

            // 6. SP1 exit (+35% melee), SP last hit consumes <=5 armor to stun, Heavy vs stunned +200%
            disp.NotifySpecialState(0, 1, false);
            Assert(env.HasBuff(0, "ironhide_sp1_melee_buff"), "G1Ironhide: SP1 exit grants +35% melee buff");
            for (int k = 0; k < 5; k++) env.ApplyBuff(0, "ironhide_gs_passive_armor_up", 10.0f);
            env.Rng.Enqueue(0.10f); // < 50% stun chance
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f
            });
            Assert(env.HasBuff(1, "ironhide_gs_sp_stun") && env.CountBuffs(0, "ironhide_gs_passive_armor_up") == 0,
                "G1Ironhide: SP last hit consumes 5 armor and stuns target");

            var heavyVsStun = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsHeavy = true, IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(heavyVsStun);
            // 100 * (1 + 0.20 + 0.35) + 200 = 355
            Assert(Math.Abs(heavyVsStun.ModifiedDamage - 355f) < 0.05f,
                "G1Ironhide: Heavy vs stunned adds +200% base damage on top of melee buffs");

            // 7. SP2 Unstoppable 7s -> 3x armor; SP3 debuff down
            disp.NotifySpecialState(0, 2, false);
            Assert(env.UnstopMs[0] == 7000 && env.HasBuff(0, "ironhide_sp2_unstoppable"),
                "G1Ironhide: SP2 exit grants 7s Unstoppable");
            env.TimeMs += 7000;
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "ironhide_sp2_armor_up") == 3,
                "G1Ironhide: SP2 Unstoppable expiry grants 3x 4% armor");
            disp.NotifySpecialState(0, 3, false);
            Assert(env.HasBuff(1, "ironhide_gs_sp3_debuff_down"),
                "G1Ironhide: SP3 exit applies Debuff Down to opponent");

            // 8. Sig Trithyllium Body: HP <= 75% -> melee reflect 75% ATK
            env.Hp[0] = 740f;
            disp.Tick(env.TimeMs);
            Assert(env.HasBuff(0, "ironhide_gs_sig_melee_reflect"),
                "G1Ironhide: <=75% HP activates Trithyllium Body melee reflect");
            float oppHpBefore = env.Hp[1];
            env.Rng.Enqueue(0.95f); // skip struck armor proc
            env.Rng.Enqueue(0.10f); // <0.90 reflect proc
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                IsMelee = true, IsRanged = false, IsBlocked = false, ModifiedDamage = 50f
            });
            Assert(Math.Abs((oppHpBefore - env.Hp[1]) - 150f) < 0.05f,
                "G1Ironhide: Trithyllium Body reflects 75% ATK (150) on unblocked melee hit");
        }

        static void TestJetfireSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "jetfire_gs_leader2014";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Fresh ranged parry reflects 100%, grants Parry Shield + 1 Energy Charge (+5% power gain)
            env.BlockEnterMs[0] = env.TimeMs;
            env.TimeMs += 100; // within 380ms parry window
            float refl;
            bool reflected = disp.CheckReflectProj(0, out refl);
            Assert(reflected && Math.Abs(refl - 1.0f) < 0.01f &&
                   env.HasBuff(0, "jetfire_parry_shield") &&
                   env.CountBuffs(0, "jetfire_energy_charge") == 1 &&
                   Math.Abs(disp.GetPowerGainRateMult(0) - 1.05f) < 0.001f,
                "Jetfire: fresh ranged parry reflects 100%, grants shield + 1 charge (+5% power rate)");

            // 2. Fresh melee parry negates block damage, stuns attacker 1s, grants +1 charge
            var meleeParry = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                IsBlocked = true, IsRanged = false, SpecialIndex = 0, BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(meleeParry);
            Assert(meleeParry.ModifiedDamage == 0f && env.HasBuff(1, "gp_stun") &&
                   Math.Abs(env.StunSec[1] - 1.0f) < 0.01f &&
                   env.CountBuffs(0, "jetfire_energy_charge") == 2,
                "Jetfire: fresh melee parry negates damage, stuns 1s, grants +1 charge");

            // 3. Heavy hit consumes 1 charge & applies 4s shock
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsHeavy = true, IsBlocked = false
            });
            Assert(env.CountBuffs(0, "jetfire_energy_charge") == 1 && env.HasBuff(1, "jetfire_heavy_shock"),
                "Jetfire: unblocked Heavy consumes 1 charge and applies heavy shock");

            // 4. Sig Damage Control: HP < 75% hold block 1s -> consumes 1 charge & applies sig repair
            env.Hp[0] = 600f;
            disp.NotifyBlockState(0, true);
            env.TimeMs += 1000;
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "jetfire_energy_charge") == 0 && env.HasBuff(0, "jetfire_sig_repair"),
                "Jetfire: Damage Control below 75% HP consumes 1 charge on 1s block for repair");
            disp.NotifyBlockState(0, false);

            // 5. SP1 consumes 5 charges -> +100% ranged dmg, +20% speed, last hit Power Lock
            for (int k = 0; k < 5; k++) disp.NotifyBuffApplied(0, "jetfire_energy_charge");
            disp.NotifySpecialState(0, 1, true);
            Assert(Math.Abs(env.RangedDmgBonus[0] - 1.0f) < 0.01f &&
                   Math.Abs(env.RangedSpeedBonus[0] - 0.20f) < 0.01f &&
                   env.HasBuff(0, "jetfire_sp1_ranged_buff"),
                "Jetfire: SP1 consumes 5 charges -> +100% ranged dmg, +20% speed");
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = true, IsBlocked = false
            });
            Assert(env.HasBuff(1, "jetfire_sp1_power_lock") && env.PowerLockMs[1] == 8000,
                "Jetfire: SP1 with >=5 charges applies 8s Power Lock on last hit");

            // 6. SP2 consumes 5 charges -> 5 shield stacks, last hit Heal Block
            for (int k = 0; k < 5; k++) disp.NotifyBuffApplied(0, "jetfire_energy_charge");
            disp.NotifySpecialState(0, 2, true);
            Assert(env.CountBuffs(0, "jetfire_sp2_shield") == 5,
                "Jetfire: SP2 consumes 5 charges -> 5 shield stacks");
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, IsLastHit = true, IsBlocked = false
            });
            Assert(env.HasBuff(1, "jetfire_sp2_heal_block"),
                "Jetfire: SP2 with >=5 charges applies 15s Heal Block on last hit");

            // 7. SP3 converts 3 charges into 3 shock stacks & exit grants 3 charges
            for (int k = 0; k < 3; k++) disp.NotifyBuffApplied(0, "jetfire_energy_charge");
            disp.NotifySpecialState(0, 3, true);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, IsLastHit = true, IsBlocked = false
            });
            disp.NotifySpecialState(0, 3, false);
            Assert(env.CountBuffs(1, "jetfire_sp3_shock") == 3 && env.CountBuffs(0, "jetfire_energy_charge") == 3,
                "Jetfire: SP3 converts 3 charges to shock stacks and grants 3 charges on exit");
        }

        static void TestMovieOptimusSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "optimusprime_cin_tf";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Passive 10% proc +60% melee buff & explicit scaling (!IsRanged)
            env.Rng.Enqueue(0.05f); // <0.10 proc melee buff
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f
            });
            Assert(env.HasBuff(0, "optimusprime_cin_tf_melee_buff"),
                "MovieOptimus: unblocked attack 10% proc grants +60% melee buff");

            env.Rng.Enqueue(0.95f); // skip re-proc
            var meleeHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, IsMelee = false, IsRanged = false, BaseDamage = 100f, ModifiedDamage = 100f
            };
            env.Rng.Enqueue(0.95f); // skip SP2 bleed
            disp.NotifyHitConnected(meleeHit);
            Assert(Math.Abs(meleeHit.ModifiedDamage - 160f) < 0.01f,
                "MovieOptimus: melee buff scales SP melee (!IsRanged) 100 -> 160");
            env.ConsumeBuff(0, "optimusprime_cin_tf_melee_buff", 5);

            // 2. Willpower: bleeding heals 35% of dmg; >1 bleed purifies excess to +10% max power (+0.30 mana)
            env.Hp[0] = 500f;
            env.ApplyBuff(0, "dmg_bleed", 5.0f);
            env.Rng.Enqueue(0.95f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f
            });
            Assert(Math.Abs(env.Hp[0] - 535f) < 0.01f,
                "MovieOptimus: Willpower heals 35% of damage dealt while bleeding");

            env.ApplyBuff(0, "dmg_bleed", 5.0f); // 2nd bleed
            disp.NotifyBuffApplied(0, "dmg_bleed");
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "dmg_bleed") == 1 &&
                   Math.Abs(env.Mana[0] - 0.30f) < 0.001f &&
                   env.HasBuff(0, "optimusprime_cin_tf_purify"),
                "MovieOptimus: Willpower purifies excess bleed into +0.30 mana");
            env.ConsumeBuff(0, "dmg_bleed", 5);

            // 3. SP1 missing-HP scaling: at 50% HP -> +75% dmg
            env.Hp[0] = 500f;
            disp.NotifySpecialState(0, 1, true);
            Assert(env.HasBuff(0, "optimusprime_cin_tf_sp1_dmg_boost"),
                "MovieOptimus: SP1 entry below full HP applies dmg boost indicator");
            env.Rng.Enqueue(0.95f); // skip melee proc
            env.Rng.Enqueue(0.20f); // <0.60 SP1 bleed
            var sp1Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsMelee = false, IsRanged = false, BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(sp1Hit);
            disp.NotifySpecialState(0, 1, false);
            Assert(Math.Abs(sp1Hit.ModifiedDamage - 175f) < 0.01f &&
                   !env.HasBuff(0, "optimusprime_cin_tf_sp1_dmg_boost") &&
                   env.HasBuff(1, "optimusprime_cin_tf_sp1_bleed"),
                "MovieOptimus: SP1 at 50% HP deals +75% dmg, applies SP1 bleed, clears indicator on exit");

            // 4. Sig "I'll take you all on!": HP < 20% once per fight -> 90% armor + 3x 44.4% melee
            env.Hp[0] = 150f;
            disp.Tick(env.TimeMs);
            Assert(env.HasBuff(0, "optimusprime_cin_tf_sig_armor") &&
                   env.CountBuffs(0, "optimusprime_cin_tf_sig_melee") == 3,
                "MovieOptimus: HP < 20% triggers sig armor + 3x melee");
            env.Rng.Enqueue(0.95f);
            var sigHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f
            };
            disp.NotifyHitConnected(sigHit);
            Assert(Math.Abs(sigHit.ModifiedDamage - 233.2f) < 0.1f,
                "MovieOptimus: 3x sig melee scales damage 100 -> 233.2 (+133.2%)");

            // 5. SP2 first 2 hits bleed (90%), hit 2 skipped; SP3 bleed (60%)
            env.Rng.Enqueue(0.95f); // skip melee proc
            env.Rng.Enqueue(0.85f); // <0.90 SP2 hit 1 bleed
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, HitIndex = 1
            });
            Assert(env.HasBuff(1, "optimusprime_cin_tf_sp2_bleed"),
                "MovieOptimus: SP2 hit 1 applies bleed (<0.90)");

            env.ConsumeBuff(1, "optimusprime_cin_tf_sp2_bleed", 5);
            env.Rng.Enqueue(0.95f); // skip melee proc (hit_index >= 2 short-circuits before SP2 roll)
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, HitIndex = 2
            });
            Assert(!env.HasBuff(1, "optimusprime_cin_tf_sp2_bleed"),
                "MovieOptimus: SP2 hit_index >= 2 does not apply bleed");

            env.Rng.Enqueue(0.95f); // skip melee proc
            env.Rng.Enqueue(0.50f); // <0.60 SP3 bleed
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, HitIndex = 0
            });
            Assert(env.HasBuff(1, "optimusprime_cin_tf_sp3_bleed"),
                "MovieOptimus: SP3 applies bleed (<0.60)");
        }

        static void TestMirageSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "mirage_gs_deluxe2016";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Heavy Attack: purifies burn & enables ranged pierce for 1.5s
            env.ApplyBuff(0, "dmg_burn", 5.0f);
            disp.NotifyAttackStart(0, 4);
            Assert(!env.HasBuff(0, "dmg_burn") && env.HasBuff(0, "mirage_heavy_range_evade"),
                "Mirage: Heavy start purifies burn and activates ranged pierce buff");
            Assert(disp.CheckRangedPierce(0, 4),
                "Mirage: CheckRangedPierce returns true during heavy attack");
            env.TimeMs += 1600;
            disp.Tick(env.TimeMs);
            Assert(!env.HasBuff(0, "mirage_heavy_range_evade") && !disp.CheckRangedPierce(0, 4),
                "Mirage: Heavy ranged pierce expires after 1500ms tick");

            // 2. Power Flow (+30% power gain) & knockdown 15s cooldown recovery
            env.ApplyBuff(0, "mirage_power_flow", -1.0f);
            Assert(Math.Abs(disp.GetPowerGainRateMult(0) - 1.30f) < 0.01f,
                "Mirage: Power Flow grants 1.30x power gain rate");
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true
            });
            Assert(!env.HasBuff(0, "mirage_power_flow") && env.HasBuff(0, "mirage_power_flow_cd"),
                "Mirage: Knockdown puts Power Flow on 15s cooldown");
            env.TimeMs += 15100;
            disp.Tick(env.TimeMs);
            Assert(env.HasBuff(0, "mirage_power_flow") && !env.HasBuff(0, "mirage_power_flow_cd"),
                "Mirage: Power Flow restores after 15s cooldown");

            // 3. SP1 K.E.R.S (+50% ranged speed) + Disruption Mode (60% ranged drains 9% max mana = -0.27)
            env.Mana[1] = 1.5f;
            disp.NotifySpecialState(0, 1, true);
            Assert(env.HasBuff(0, "mirage_kers_sp1_speed") && env.HasBuff(0, "mirage_mode_disruption") &&
                   Math.Abs(env.RangedSpeedBonus[0] - 0.50f) < 0.01f && !env.HasBuff(0, "mirage_power_flow"),
                "Mirage: SP1 grants K.E.R.S speed, Disruption Mode, and exits Power Flow");
            disp.NotifySpecialState(0, 1, false);
            env.Rng.Enqueue(0.10f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true
            });
            Assert(Math.Abs(env.Mana[1] - 1.23f) < 0.01f && env.HasBuff(1, "mirage_disrupt_drain_hit"),
                "Mirage: Disruption Mode ranged hit drains 0.27 mana and applies drain debuff");

            // 4. SP2 K.E.R.S (unblockable melee) + Incapacitation Mode (-4.75% ATK per hit, stun every 7)
            disp.NotifySpecialState(0, 2, true);
            Assert(env.HasBuff(0, "mirage_kers_sp2_unblockable") && env.HasBuff(0, "mirage_mode_incapacitation") &&
                   !env.HasBuff(0, "mirage_mode_disruption") && Math.Abs(env.RangedSpeedBonus[0]) < 0.01f,
                "Mirage: SP2 clears SP1 mode/speed and activates K.E.R.S unblockable + Incapacitation Mode");
            disp.NotifySpecialState(0, 2, false);
            bool unblockable;
            Assert(disp.CheckUnblockable(0, out unblockable) && unblockable,
                "Mirage: K.E.R.S SP2 makes basic melee unblockable");
            for (int i = 0; i < 7; i++)
            {
                disp.NotifyHitConnected(new SkillHitContext
                {
                    AttackerIndex = 0, TargetIndex = 1,
                    AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                    BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
                });
            }
            Assert(env.CountBuffs(1, "mirage_incap_atk_debuff") == 7 && env.HasBuff(1, "mirage_incap_stun") &&
                   Math.Abs(env.StunSec[1] - 1.5f) < 0.01f,
                "Mirage: Incapacitation Mode stacks 7 attack debuffs and stuns 1.5s on 7th hit");

            var weakenedHit = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
            };
            disp.NotifyHitConnected(weakenedHit);
            float expectedWeak = 100f * (1.0f - 7f * 0.0475f);
            Assert(Math.Abs(weakenedHit.ModifiedDamage - expectedWeak) < 0.1f,
                "Mirage: Incapacitation stacks weaken opponent outgoing hit and exit SP mode to Power Flow");
            Assert(!env.HasBuff(0, "mirage_mode_incapacitation") && env.HasBuff(0, "mirage_power_flow"),
                "Mirage: Struck unblocked in tactical mode exits mode and restores Power Flow");

            // 5. SP3 K.E.R.S (+90% ATK) + Agility Mode (dodge grants +15% permanent ATK stacks)
            disp.NotifySpecialState(0, 3, true);
            disp.NotifySpecialState(0, 3, false);
            env.LastBackdashMs[0] = env.TimeMs;
            disp.NotifyAttackEnded(new SkillAttackEndContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                IsMissed = true, Flags = HitResultFlagBits.Evaded, EventId = 42
            });
            env.TimeMs += 300;
            disp.NotifyEvadeTriggered(0, false);
            Assert(env.CountBuffs(0, "mirage_agility_atk_stack") == 2,
                "Mirage: Agility Mode dodge and evade grant 2 permanent +15% ATK stacks");

            var boostedHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
            };
            disp.NotifyHitConnected(boostedHit);
            // +90% (KERS SP3) + 2*15% (Agility) = +120% -> 220
            Assert(Math.Abs(boostedHit.ModifiedDamage - 220f) < 0.1f,
                "Mirage: K.E.R.S SP3 (+90%) and 2 Agility stacks (+30%) scale damage to 220");

            // 6. Passive Special Shield: opponent SP grants shield reducing incoming ranged damage by 90%
            env.ConsumeBuff(1, "mirage_incap_atk_debuff", 99);
            disp.NotifySpecialState(1, 1, true);
            Assert(env.HasBuff(0, "mirage_special_shield"),
                "Mirage: Opponent SP activation grants Mirage Special Shield");
            var shieldedRangedHit = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 200f, ModifiedDamage = 200f, IsRanged = true, IsBlocked = true
            };
            disp.NotifyHitConnected(shieldedRangedHit);
            Assert(Math.Abs(shieldedRangedHit.ModifiedDamage - 20f) < 0.1f,
                "Mirage: Special Shield reduces incoming ranged damage by 90% (200 -> 20)");
        }

        static void TestRhinoxSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "rhinox_gs_voyager2014";
            env.BotIds[1] = "megatron_gs_leader2015";
            env.Atk[1] = 200f;
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Passive Shields: initialized to 6 stacks on first Tick
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "rhinox_shield_buff") == 6,
                "Rhinox: Simulation tick initializes 6 passive shields");

            // 2. Shield Burn/Shock DOT potency reduction (-35%)
            disp.NotifyBuffApplied(0, "dmg_burn");
            Assert(env.ModifiedDotCount == 1,
                "Rhinox: Active shield reduces Burn/Shock DOT potency via ModifyActiveDots");

            // 3. Awakened Overclock: caps incoming hit at 60% opponent ATK (120) & applies shock on unblocked over-cap hit
            var bigHit = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 180f, ModifiedDamage = 180f, IsMelee = true
            };
            disp.NotifyHitConnected(bigHit);
            Assert(Math.Abs(bigHit.ModifiedDamage - 120f) < 0.01f &&
                   env.HasBuff(1, "rhinox_overclock_shock") &&
                   env.CountBuffs(0, "rhinox_shield_buff") == 5,
                "Rhinox: Overclock caps dmg at 60% opp ATK, shocks attacker, and melee hit consumes 1 shield");

            // 4. Deplete remaining 5 shields -> 8s recharge -> restore 6 shields
            for (int i = 0; i < 5; i++)
            {
                disp.NotifyHitConnected(new SkillHitContext
                {
                    AttackerIndex = 1, TargetIndex = 0,
                    AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                    BaseDamage = 50f, ModifiedDamage = 50f, IsMelee = true, IsBlocked = true
                });
            }
            Assert(env.CountBuffs(0, "rhinox_shield_buff") == 0 && env.HasBuff(0, "rhinox_shield_recharge"),
                "Rhinox: Depleting all 6 shields triggers 8s recharge");
            env.TimeMs += 8100;
            disp.Tick(env.TimeMs);
            Assert(env.CountBuffs(0, "rhinox_shield_buff") == 6 && !env.HasBuff(0, "rhinox_shield_recharge"),
                "Rhinox: Shields recharge back to 6 stacks after 8s");

            // 5. Passive Bleed melee boost (+20% basic melee dmg vs bleeding target)
            env.ApplyBuff(1, "dmg_bleed", 5.0f);
            var meleeVsBleed = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, SpecialIndex = 0
            };
            disp.NotifyHitConnected(meleeVsBleed);
            Assert(Math.Abs(meleeVsBleed.ModifiedDamage - 120f) < 0.01f,
                "Rhinox: Basic melee deals +20% damage vs bleeding target (100 -> 120)");

            // 6. Heavy Power Lock: 4s power lock + 12% max mana drain (-0.36); 30% chance within 16s
            env.Mana[1] = 2.0f;
            env.Rng.Enqueue(0.99f); // first lock is 100% chance
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true
            });
            Assert(env.HasBuff(1, "rhinox_heavy_power_lock") && env.PowerLockMs[1] == 4000 &&
                   Math.Abs(env.Mana[1] - 1.64f) < 0.01f,
                "Rhinox: Heavy hit applies 4s power lock and drains 0.36 mana");
            env.TimeMs += 5000;
            env.Rng.Enqueue(0.50f); // within 16s, chance is 30% -> miss
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true
            });
            Assert(Math.Abs(env.Mana[1] - 1.64f) < 0.01f,
                "Rhinox: Heavy power lock chance drops to 30% within 16s cooldown");

            // 7. SP1 Nullify & Bleed conversion (1 stack per dispelled melee/ranged/special category)
            env.ApplyBuff(1, "melee_buff", 10.0f);
            env.ApplyBuff(1, "ranged_dmg", 10.0f);
            env.ApplyBuff(1, "special_dmg", 10.0f);
            disp.NotifySpecialState(0, 1, true);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsLastHit = true
            });
            Assert(!env.HasBuff(1, "melee_buff") && !env.HasBuff(1, "ranged_dmg") && !env.HasBuff(1, "special_dmg") &&
                   env.CountBuffs(1, "rhinox_sp1_nullify_bleed") == 3,
                "Rhinox: SP1 dispels melee/ranged/special buffs and applies 3 bleed stacks");

            // 8. SP3 High-HP bonus (>90% HP -> +55%) & 30% bleed on last hit
            env.Hp[1] = 950f;
            env.MaxHp[1] = 1000f;
            env.Rng.Enqueue(0.10f);
            var sp3Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 3, IsLastHit = true
            };
            disp.NotifyHitConnected(sp3Hit);
            Assert(Math.Abs(sp3Hit.ModifiedDamage - 155f) < 0.01f && env.HasBuff(1, "rhinox_sp3_bleed"),
                "Rhinox: SP3 deals +55% damage vs >90% HP target and applies SP3 bleed on 30% roll");
        }

        static void TestRodimusSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "rodimusprime_gs_mp09";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Dash purify: only true ranged Dash (Dashing=true), close M1 / M2 (Dashing=false) must NOT trigger
            env.ApplyBuff(0, "dmg_bleed", 5.0f);
            env.Dashing[0] = false;
            disp.NotifyAttackStart(0, 2);
            Assert(env.HasBuff(0, "dmg_bleed") && !env.HasBuff(0, "rodimus_dash_purify"),
                "Rodimus: close M1/M2 (Dashing=false) does NOT trigger dash purify");
            env.Dashing[0] = true;
            env.Rng.Enqueue(0.50f);
            disp.NotifyAttackStart(0, 2);
            env.Dashing[0] = false;
            Assert(!env.HasBuff(0, "dmg_bleed") && env.HasBuff(0, "rodimus_dash_purify"),
                "Rodimus: dash purify cleanses 1 debuff at 70% roll");

            // 2. Awakening (Rodimus Arise): +10% ATK stack per 10% missing HP, scales damage
            env.Hp[0] = 700f; // 30% lost -> 3 stacks
            disp.Tick(1100);
            Assert(env.CountBuffs(0, "rodimus_sig_arise_atk") == 3,
                "Rodimus: 30% missing HP grants 3 Arise ATK stacks");

            var ariseHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 1, HitIndex = 0
            };
            disp.NotifyHitConnected(ariseHit);
            Assert(Math.Abs(ariseHit.ModifiedDamage - 130f) < 0.01f,
                "Rodimus: 3 Arise stacks scale damage 100 -> 130 (+30%)");

            env.Hp[0] = 900f; // 10% lost -> reduces to 1 stack
            disp.Tick(1200);
            Assert(env.CountBuffs(0, "rodimus_sig_arise_atk") == 1,
                "Rodimus: healing back to 90% HP reduces Arise to 1 stack");

            // 3. Melee combo ender (M2): 50% dispel melee + 50% dispel armor
            env.ApplyBuff(1, "melee_buff", 5.0f);
            env.ApplyBuff(1, "armor_up", 5.0f);
            env.ComboMediumIdx[0] = 2;
            env.Rng.Enqueue(0.20f);
            env.Rng.Enqueue(0.20f);
            var m2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 2, HitIndex = 1
            };
            disp.NotifyHitConnected(m2Hit);
            Assert(!env.HasBuff(1, "melee_buff") && !env.HasBuff(1, "armor_up") &&
                   env.HasBuff(1, "rodimus_melee_nullify_melee") && env.HasBuff(1, "rodimus_melee_nullify_armor"),
                "Rodimus: M2 combo ender dispels melee and armor buffs");

            // 4. Heavy hit: clears all armor buffs and applies armor break equal to target buff count
            env.ApplyBuff(1, "armor_up", 5.0f);
            env.ApplyBuff(1, "melee_buff", 5.0f);
            var heavyHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 4, IsHeavy = true
            };
            disp.NotifyHitConnected(heavyHit);
            Assert(!env.HasBuff(1, "armor_up") && env.CountBuffs(1, "rodimus_heavy_armor_break") == 2,
                "Rodimus: heavy clears armor and applies 2x 15% armor break for 2 target buffs");

            // 5. SP1: dispels unstoppable on start, 50% dispel 1 buff on hit, grants 50% armor up on exit if opp has buffs
            env.SetUnstoppable(1, 3000);
            env.ApplyBuff(1, "unstoppable", 3.0f);
            disp.NotifySpecialState(0, 1, true);
            Assert(!env.IsUnstoppable(1) && !env.HasBuff(1, "unstoppable") && env.HasBuff(1, "rodimus_sp1_nullify"),
                "Rodimus: SP1 start dispels Unstoppable on opponent");
            env.ApplyBuff(1, "power_gain", 5.0f);
            env.Rng.Enqueue(0.25f); // SP1 hit dispels melee_buff (from earlier), leaving power_gain
            var sp1Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 16, SpecialIndex = 1
            };
            disp.NotifyHitConnected(sp1Hit);
            disp.NotifySpecialState(0, 1, false);
            Assert(env.HasBuff(0, "rodimus_sp1_armor_up"),
                "Rodimus: SP1 exit grants armor up when opponent still has buffs");

            // 6. SP2: HP < 5% grants 5% repair; each hit 100% dispels 1 melee + 1 armor
            env.Buffs[1].Clear();
            env.Hp[0] = 40f;
            disp.NotifySpecialState(0, 2, true);
            env.ApplyBuff(1, "melee_buff", 5.0f);
            env.ApplyBuff(1, "armor_up", 5.0f);
            var sp2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 32, SpecialIndex = 2
            };
            disp.NotifyHitConnected(sp2Hit);
            Assert(env.HasBuff(0, "rodimus_sp2_repair") && !env.HasBuff(1, "melee_buff") &&
                   !env.HasBuff(1, "armor_up") && env.HasBuff(1, "rodimus_sp2_nullify"),
                "Rodimus: SP2 repairs below 5% HP and dispels melee + armor on hit");

            // 7. SP3: HP < 10% grants 10% repair, activates armor pierce and sets 100% ArmorPenetration
            env.Hp[0] = 90f;
            disp.NotifySpecialState(0, 3, true);
            var sp3Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 64, SpecialIndex = 3
            };
            disp.NotifyHitConnected(sp3Hit);
            Assert(env.HasBuff(0, "rodimus_sp3_armor_pierce") && env.HasBuff(0, "rodimus_sp3_repair") &&
                   Math.Abs(sp3Hit.ArmorPenetration - 1.0f) < 0.001f,
                "Rodimus: SP3 grants 10% repair below 10% HP and 100% armor penetration");
        }

        static void TestG1SideswipeSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sideswipe_gs";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. 被动受击蓄能：累计被7次普通攻击实打中触发4秒38%近战规避（格挡与特殊技不计数）
            var blockedHit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsBlocked = true };
            disp.NotifyHitConnected(blockedHit);
            var spHit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], SpecialIndex = 1 };
            disp.NotifyHitConnected(spHit);
            Assert(env.CountBuffs(0, "sideswipe_evade_counter") == 0, "G1Sideswipe: blocked and SP hits do not add evade counter");

            for (int i = 0; i < 6; i++)
            {
                disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0] });
            }
            Assert(env.CountBuffs(0, "sideswipe_evade_counter") == 6 && !env.HasBuff(0, "sideswipe_melee_evade"),
                "G1Sideswipe: 6 basic hits stack 6 evade counters");

            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0] });
            Assert(!env.HasBuff(0, "sideswipe_evade_counter") && env.HasBuff(0, "sideswipe_melee_evade"),
                "G1Sideswipe: 7th basic hit converts counters into sideswipe_melee_evade");

            // 规避双支截断 + Evade Callout
            bool evade;
            env.Rng.Enqueue(0.20f);
            bool handledHit = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evade);
            Assert(handledHit && evade, "G1Sideswipe: 38% melee evade passes on roll 0.20");
            disp.NotifyEvadeTriggered(0, false);
            Assert(env.HasBuff(0, "gp_evade_callout"), "G1Sideswipe: OnEvadeTriggered applies gp_evade_callout");

            env.Rng.Enqueue(0.60f);
            bool handledMiss = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evade);
            Assert(handledMiss && !evade, "G1Sideswipe: 38% melee evade miss returns true with evade=false (dual-branch truncation)");

            // 2. 暴击率叠层与被击倒失去最多5层
            for (int i = 0; i < 6; i++)
            {
                disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsCrit = true });
            }
            Assert(env.CountBuffs(0, "sideswipe_crit_rate_stack") == 6, "G1Sideswipe: 6 crits grant 6 crit rate stacks");
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsHeavy = true });
            Assert(env.CountBuffs(0, "sideswipe_crit_rate_stack") == 1, "G1Sideswipe: knockdown loses 5 crit rate stacks (6 -> 1)");

            // 3. 重击净化自身震击 & 重击命中刷新暴伤倒计时
            env.ApplyBuff(0, "dmg_shock", 5.0f);
            disp.NotifyAttackStart(0, 4);
            Assert(!env.HasBuff(0, "dmg_shock"), "G1Sideswipe: Heavy start cleanses dmg_shock");

            env.ApplyBuff(0, "sideswipe_evade_dash_crit_damage", 1.0f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true });
            Assert(Math.Abs(env.GetBuffDuration(0, "sideswipe_evade_dash_crit_damage") - 6.0f) < 0.01f,
                "G1Sideswipe: Heavy hit refreshes crit damage buff to 6.0s");

            // 4. SP1 暴击率进出 & 末击40%眩晕
            disp.NotifySpecialState(0, 1, true);
            Assert(env.HasBuff(0, "sideswipe_s1_crit_rate"), "G1Sideswipe: entering SP1 grants sideswipe_s1_crit_rate");
            disp.NotifySpecialState(0, 1, false);
            Assert(!env.HasBuff(0, "sideswipe_s1_crit_rate"), "G1Sideswipe: exiting SP1 clears sideswipe_s1_crit_rate");

            bool rollRes;
            bool gatedStun = disp.CheckTestRoll(new SkillTestRollContext { OwnerBotId = env.BotIds[0], ModifierId = "sideswipe_s1_stun", CurrentHitIsLast = false }, out rollRes);
            Assert(gatedStun && !rollRes, "G1Sideswipe: CheckTestRoll blocks sideswipe_s1_stun on non-last hit");
            env.Rng.Enqueue(0.20f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true });
            Assert(env.HasBuff(1, "sideswipe_s1_stun"), "G1Sideswipe: SP1 last hit stuns opponent on roll 0.20 < 0.40");

            // 5. SP2 末击近战规避与燃烧
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true });
            Assert(env.HasBuff(0, "sideswipe_s2_melee_evade") && env.HasBuff(1, "sideswipe_s2_burn"),
                "G1Sideswipe: SP2 last hit grants melee evade and applies burn");

            // 6. SP3 末击燃烧 & 驱散仅非末击
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsLastHit = true });
            Assert(env.HasBuff(1, "sideswipe_s3_burn"), "G1Sideswipe: SP3 last hit applies burn");
            bool gatedNullify = disp.CheckTestRoll(new SkillTestRollContext { OwnerBotId = env.BotIds[0], ModifierId = "sideswipe_s3_nullify", CurrentHitIsLast = true }, out rollRes);
            Assert(gatedNullify && !rollRes, "G1Sideswipe: CheckTestRoll skips sideswipe_s3_nullify on last hit");

            // 7. 闪避远程回能 & 闪避前冲暴伤
            env.TimeMs = 2000;
            env.LastBackdashMs[0] = 1800;
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], EventId = 10, AttackLevel = 8, IsMissed = true });
            Assert(env.HasBuff(0, "sideswipe_evade_ranged_power"), "G1Sideswipe: dodging ranged attack grants sideswipe_evade_ranged_power");

            env.Buffs[0].Clear();
            env.TimeMs = 3000;
            env.LastSidestepMs[0] = 2850;
            env.DashAttacking[1] = true;
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], EventId = 11, AttackLevel = 2, IsMissed = true });
            Assert(env.HasBuff(0, "sideswipe_evade_dash_crit_damage"), "G1Sideswipe: dodging dash attack grants +108% crit dmg");
        }

        static void TestMovieSideswipeSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sideswipe_cin_rotf";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. 觉醒技“我真酷！”：站桩空大 & 格挡/先闪后防绝不触发；主动避开对手 SP 获 +140% 暴伤与对手红 E92A (8s)，SP 期间原位冻结为无倒计时 (-1) 并在结束后消耗
            env.TimeMs = 2000;
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], AttackLevel = 16, Flags = HitResultFlagBits.Missed, IsMissed = true });
            Assert(env.CountBuffs(0, "sideswipe_cin_sig_cool") == 0,
                "MovieSideswipe: standing still vs missed SP1 must NOT trigger I'm So Cool");

            // 先闪后防（第1击格挡、第2击落空）绝不触发
            env.LastBackdashMs[0] = 2050;
            env.TimeMs = 2100;
            env.Blocking[0] = true;
            disp.NotifyBlockState(0, true);
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], AttackLevel = 16, HitIndex = 0, Flags = HitResultFlagBits.Blocked, IsMissed = false });
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], AttackLevel = 16, HitIndex = 1, Flags = HitResultFlagBits.Missed, IsMissed = true });
            env.Blocking[0] = false;
            disp.NotifyBlockState(0, false);
            Assert(env.CountBuffs(0, "sideswipe_cin_sig_cool") == 0,
                "MovieSideswipe: blocking SP1 (even after dodge) must NOT trigger I'm So Cool");

            // 主动闪避对手 SP1 第一击 (Avoided 0x0200 | Missed)
            env.TimeMs = 2500;
            env.LastBackdashMs[0] = 2400;
            disp.NotifySpecialState(1, 1, true);
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], EventId = 42, AttackLevel = 16, HitIndex = 0, Flags = HitResultFlagBits.Avoided | HitResultFlagBits.Missed, IsMissed = true });
            Assert(env.CountBuffs(0, "sideswipe_cin_sig_cool") == 1 && env.HasBuff(1, "sideswipe_cin_sig_anti_evade"),
                "MovieSideswipe: active dodge vs opponent SP grants sideswipe_cin_sig_cool & opponent anti-evade");

            bool evade;
            bool antiCool = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = false }, out evade);
            Assert(antiCool && !evade,
                "MovieSideswipe: I'm So Cool grants 100% anti-evade");

            disp.NotifySpecialState(0, 1, true);
            Assert(env.CountBuffs(0, "sideswipe_cin_sig_cool") == 1 && env.GetBuffDuration(0, "sideswipe_cin_sig_cool") == -1.0f &&
                   env.GetBuffDuration(1, "sideswipe_cin_sig_anti_evade") == -1.0f,
                "MovieSideswipe: SP freezes I'm So Cool and opponent anti-evade in place to indefinite (-1)");
            disp.NotifySpecialState(0, 1, false);
            Assert(!env.HasBuff(0, "sideswipe_cin_sig_cool") && !env.HasBuff(1, "sideswipe_cin_sig_anti_evade"),
                "MovieSideswipe: exiting SP consumes held I'm So Cool");

            // 2. 被动 L4 / M2 必定暴击
            env.CurrentAction[0] = 1;
            env.ComboMediumIdx[0] = 0;
            env.ComboLightIdx[0] = 4;
            float l4CritBonus = disp.GetCritChanceBonus(0, 1, 3, true);
            Assert(Math.Abs(l4CritBonus - 1.00f) < 0.01f,
                "MovieSideswipe: L4 finisher is +100% crit");

            // 3. 前冲/重击 35% 穿透远程，未穿透则 100% 规避并挂载 Callout
            env.ComboLightIdx[0] = 0;
            env.HeavyAttacking[0] = true;
            env.TimeMs = 3000;
            env.Rng.Enqueue(0.10f);
            bool pierced = disp.CheckRangedPierce(0, 8);
            bool evHandledAfterPierce = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evade);
            Assert(pierced && evHandledAfterPierce && !evade,
                "MovieSideswipe: roll 0.10 < 0.35 pierces ranged attack without evading");

            env.TimeMs = 3500; // new 350ms roll window
            env.Rng.Enqueue(0.80f);
            bool notPierced = !disp.CheckRangedPierce(0, 8);
            bool evadedRanged = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evade);
            disp.NotifyEvadeTriggered(0, true);
            Assert(notPierced && evadedRanged && evade && env.HasBuff(0, "sideswipe_cin_ranged_evade_callout") && env.HasBuff(0, "gp_evade_callout"),
                "MovieSideswipe: roll 0.80 >= 0.35 triggers 100% ranged evade + callout");

            // 4. 近战暴击 45% 流血 + 对流血目标 +75% 暴伤黄图标 & -75% 规避红图标
            env.HeavyAttacking[0] = false;
            env.Buffs[0].Clear();
            env.Rng.Enqueue(0.20f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], ActionType = 1, HitIndex = 0, IsMelee = true, IsCrit = true });
            Assert(env.HasBuff(1, "sideswipe_cin_crit_bleed") && env.HasBuff(0, "sideswipe_cin_bleed_crit_dmg") && env.HasBuff(1, "sideswipe_cin_anti_evade_passive"),
                "MovieSideswipe: melee crit inflicts bleed and syncs +75% crit dmg & -75% evade debuff");

            // 80ms 去重窗口：首次掷骰 < 0.75 拦截规避，80ms 内二次查询复用缓存结果不重掷
            env.TimeMs = 3520;
            env.Rng.Enqueue(0.10f);
            env.Rng.Enqueue(0.95f); // 若未去重则会读到 0.95 导致返回 false
            bool bleedAnti1 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = false }, out evade);
            env.TimeMs = 3550;
            bool bleedAnti2 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = false }, out evade);
            Assert(bleedAnti1 && bleedAnti2 && env.Rng.Count == 1,
                "MovieSideswipe: bleed -75% anti-evade deduplicates within 80ms window without consuming queued roll");
            env.Rng.Clear();

            env.ConsumeBuff(1, "sideswipe_cin_crit_bleed", 99);
            disp.Tick(3600);
            Assert(!env.HasBuff(0, "sideswipe_cin_bleed_crit_dmg") && !env.HasBuff(1, "sideswipe_cin_anti_evade_passive"),
                "MovieSideswipe: bleed ending removes bleed crit dmg & anti-evade debuff on tick");

            // 5. SP1 / SP2 / SP3：SP1末击必暴+流血、SP2暴击流血、SP3前段60%流血+末击必暴史诗流血
            float sp1Crit = disp.GetCritChanceBonus(0, 16, 1, true);
            float sp3Crit = disp.GetCritChanceBonus(0, 64, 5, true);
            Assert(Math.Abs(sp1Crit - 1.00f) < 0.01f && Math.Abs(sp3Crit - 1.00f) < 0.01f,
                "MovieSideswipe: SP1 and SP3 last hit grant +100% crit");

            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true, IsCrit = true });
            Assert(env.HasBuff(1, "sideswipe_cin_sp1_bleed"),
                "MovieSideswipe: SP1 last hit inflicts SP1 bleed");

            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsCrit = true });
            Assert(env.HasBuff(1, "sideswipe_cin_sp2_bleed"), "MovieSideswipe: SP2 crit inflicts SP2 bleed");

            env.Rng.Enqueue(0.30f); // < 0.60 SP3 non-last bleed
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsLastHit = false });
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsLastHit = true });
            Assert(env.HasBuff(1, "sideswipe_cin_sp3_hit_bleed") && env.HasBuff(1, "sideswipe_cin_sp3_bleed"),
                "MovieSideswipe: SP3 non-last inflicts 60% bleed and last hit inflicts epic bleed");
        }

        static void TestUltraMagnusSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "ultramagnus_gs_leader";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Ranged passive: 100% dispels 1 attack or melee buff
            env.ApplyBuff(1, "attack_buff", 5.0f);
            var rangedHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 8, IsRanged = true
            };
            disp.NotifyHitConnected(rangedHit);
            Assert(!env.HasBuff(1, "attack_buff") && env.HasBuff(1, "ultramagnus_ranged_nullify"),
                "UltraMagnus: basic ranged dispels attack/melee buff");

            // 2. Resistance switching (L4 -> phys resist, M2 -> energy resist) & damage filtering
            env.ComboLightIdx[0] = 4;
            var l4Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 1, HitIndex = 3, IsLastHit = true
            };
            disp.NotifyHitConnected(l4Hit);
            Assert(env.CountBuffs(0, "ultramagnus_phys_resist") == 1,
                "UltraMagnus: L4 grants 1 phys resist stack");

            env.ComboMediumIdx[0] = 2;
            var m2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 2, HitIndex = 1, IsLastHit = true
            };
            disp.NotifyHitConnected(m2Hit);
            Assert(env.CountBuffs(0, "ultramagnus_energy_resist") == 1 && env.CountBuffs(0, "ultramagnus_phys_resist") == 0,
                "UltraMagnus: M2 grants 1 energy resist stack and consumes 1 phys resist");

            // Incoming energy ranged hit shifts to energy resist (now 2 stacks -> -5.0% damage)
            var oppEnergyHit = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 8, IsRanged = true
            };
            disp.NotifyHitConnected(oppEnergyHit);
            float filteredEnergyDmg = disp.FilterDamage(0, 100f);
            Assert(env.CountBuffs(0, "ultramagnus_energy_resist") == 2 && Math.Abs(filteredEnergyDmg - 95.0f) < 0.01f,
                "UltraMagnus: incoming energy ranged adds energy resist (2x) and filters 100 -> 95.0");

            // Incoming physical melee hit shifts to phys resist (1 stack -> -3.5% damage)
            var oppPhysHit = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 1, IsMelee = true
            };
            disp.NotifyHitConnected(oppPhysHit);
            float filteredPhysDmg = disp.FilterDamage(0, 100f);
            Assert(env.CountBuffs(0, "ultramagnus_phys_resist") == 1 && Math.Abs(filteredPhysDmg - 96.5f) < 0.01f,
                "UltraMagnus: incoming physical hit shifts to phys resist and filters 100 -> 96.5");

            // 3. Heavy hit: 65% burn
            env.Rng.Enqueue(0.40f);
            var heavyHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 4, IsHeavy = true
            };
            disp.NotifyHitConnected(heavyHit);
            Assert(env.HasBuff(1, "ultramagnus_heavy_burn"),
                "UltraMagnus: heavy hit applies burn at 65% roll");

            // 4. SP1: 50% armor pierce + shatter all armor buffs and apply equal armor break stacks
            env.ApplyBuff(1, "armor_up", 5.0f);
            env.ApplyBuff(1, "armor_up", 5.0f);
            disp.NotifySpecialState(0, 1, true);
            var sp1Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 16, SpecialIndex = 1, HitIndex = 0
            };
            disp.NotifyHitConnected(sp1Hit);
            Assert(!env.HasBuff(0, "ultramagnus_sp1_armor_pierce") && Math.Abs(sp1Hit.ArmorPenetration - 0.50f) < 0.001f &&
                   !env.HasBuff(1, "armor_up") && env.CountBuffs(1, "ultramagnus_sp1_armor_break") == 2,
                "UltraMagnus: SP1 gives 50% pierce, clears 2 armor ups and applies 2x armor break");

            // 5. SP2: 75% armor pierce, hit 0 shatter break (min 1 stack when 0 armor), last hit 65% burn
            env.Buffs[1].Clear();
            disp.NotifySpecialState(0, 2, true);
            var sp2Hit0 = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 32, SpecialIndex = 2, HitIndex = 0, IsRanged = false
            };
            disp.NotifyHitConnected(sp2Hit0);
            env.Rng.Enqueue(0.30f);
            var sp2Last = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 32, SpecialIndex = 2, HitIndex = 2, IsLastHit = true, IsRanged = true
            };
            disp.NotifyHitConnected(sp2Last);
            Assert(!env.HasBuff(0, "ultramagnus_sp2_armor_pierce") && Math.Abs(sp2Hit0.ArmorPenetration - 0.75f) < 0.001f &&
                   env.CountBuffs(1, "ultramagnus_sp2_armor_break") == 1 && env.HasBuff(1, "ultramagnus_sp2_burn"),
                "UltraMagnus: SP2 gives 75% pierce, min 1x armor break on hit 0, and burn on last hit");

            // 6. SP3: hit 0 shatter break + last hit 65% burn
            env.Buffs[1].Clear();
            env.ApplyBuff(1, "armor_up", 5.0f);
            disp.NotifySpecialState(0, 3, true);
            var sp3Hit0 = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 64, SpecialIndex = 3, HitIndex = 0
            };
            disp.NotifyHitConnected(sp3Hit0);
            env.Rng.Enqueue(0.10f);
            var sp3Last = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, ActionType = 64, SpecialIndex = 3, HitIndex = 4, IsLastHit = true
            };
            disp.NotifyHitConnected(sp3Last);
            Assert(!env.HasBuff(1, "armor_up") && env.CountBuffs(1, "ultramagnus_sp3_armor_break") == 1 &&
                   env.HasBuff(1, "ultramagnus_sp3_burn"),
                "UltraMagnus: SP3 shatters armor on hit 0 and applies burn on last hit");
        }

        static void TestWindbladeSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "windblade_gs";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. 剑刃暴击率 (+25% 近战/SP1/SP2) + 觉醒决心 (对手已损生命最高 +25%)
            float fullHpBlade = disp.GetCritChanceBonus(0, 1, 0, false);
            float fullHpRanged = disp.GetCritChanceBonus(0, 8, 0, false);
            Assert(Math.Abs(fullHpBlade - 0.25f) < 0.001f && Math.Abs(fullHpRanged) < 0.001f,
                "Windblade: full opp HP gives +25% crit on blade and 0% on ranged");

            env.Hp[1] = 500f;
            env.MaxHp[1] = 1000f;
            float halfHpBlade = disp.GetCritChanceBonus(0, 16, 0, false);
            float halfHpRanged = disp.GetCritChanceBonus(0, 8, 0, false);
            Assert(Math.Abs(halfHpBlade - 0.375f) < 0.001f && Math.Abs(halfHpRanged - 0.125f) < 0.001f,
                "Windblade: 50% opp HP adds +12.5% Resolution (+37.5% SP1, +12.5% ranged)");

            // 2. 近战暴击 66% 触发 4s 流血
            env.Rng.Enqueue(0.30f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, IsCrit = true });
            Assert(env.HasBuff(1, "windblade_crit_bleed"), "Windblade: melee crit on roll 0.30 < 0.66 inflicts windblade_crit_bleed");

            // 3. 重击全程远程穿透
            env.TimeMs = 2000;
            disp.NotifyAttackStart(0, 0x100);
            Assert(env.HasBuff(0, "windblade_heavy_range_immune") && disp.CheckRangedPierce(0, 8) && disp.CheckRangedPierce(0, 4),
                "Windblade: heavy start grants windblade_heavy_range_immune and pierces ranged/ranged-heavy");
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], AttackLevel = 4 });
            Assert(!env.HasBuff(0, "windblade_heavy_range_immune") && !disp.CheckRangedPierce(0, 8),
                "Windblade: heavy attack end clears range immune");

            // 4. 对流血对手远程命中 35% 眩晕 1.5s
            env.Rng.Enqueue(0.20f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
            Assert(env.HasBuff(1, "windblade_bleed_remote_stun") && Math.Abs(env.StunSec[1] - 1.5f) < 0.01f,
                "Windblade: ranged hit on bleeding opponent stuns 1.5s on roll 0.20 < 0.35");

            // 5. SP1：驱散所有能量增益并追加 80% ATK 瞬伤，末击施加 6s 震击
            env.Atk[0] = 200f;
            env.ApplyBuff(1, "power_gain", 6.0f);
            env.ApplyBuff(1, "power_gain", 6.0f);
            var sp1Last = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(sp1Last);
            Assert(!env.HasBuff(1, "power_gain") && Math.Abs(sp1Last.ModifiedDamage - 260f) < 0.1f &&
                   env.HasBuff(1, "windblade_sp1_power_nullify") && env.HasBuff(1, "windblade_sp1_shock"),
                "Windblade: SP1 nullifies power buffs (+80% ATK burst 100->260) and applies 6s storm shock");

            // 6. SP2：末击获得 6s 100% 护甲穿透
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true });
            var afterSp2 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], ArmorPenetration = 0f };
            disp.NotifyHitConnected(afterSp2);
            Assert(env.HasBuff(0, "windblade_sp2_armor_pierce") && Math.Abs(afterSp2.ArmorPenetration - 1.0f) < 0.001f,
                "Windblade: SP2 last hit grants 6s 100% armor penetration");

            // 7. SP3：技能结束 35% 概率造成 3.0s 眩晕
            env.Rng.Enqueue(0.20f);
            disp.NotifySpecialState(0, 3, false);
            Assert(env.HasBuff(1, "windblade_sp3_stun") && Math.Abs(env.StunSec[1] - 3.0f) < 0.01f,
                "Windblade: SP3 exit stuns opponent 3.0s on roll 0.20 < 0.35");
        }

        static void TestBarricadeSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "barricade_cin_dotm";
            env.BotIds[1] = "optimusprime_cin_tf";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Knockdown standup (+900ms) -> 85% melee evade, 85% ranged evade, 40% crit rate
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                IsHeavy = true, IsBlocked = false
            });
            env.TimeMs += 900;
            env.Rng.Enqueue(0.50f); // <0.85 melee evade
            env.Rng.Enqueue(0.50f); // <0.85 ranged evade
            env.Rng.Enqueue(0.20f); // <0.40 crit rate
            disp.Tick(env.TimeMs);
            Assert(env.HasBuff(0, "barricade_knockdown_evade_melee") &&
                   env.HasBuff(0, "barricade_knockdown_evade_ranged") &&
                   env.HasBuff(0, "barricade_knockdown_crit_rate"),
                "Barricade: knockdown standup grants melee evade, ranged evade, and crit rate buffs");

            // 2. Evade dual-branch truncation (hit & miss both return true) + gp_evade_callout
            bool evade;
            env.Rng.Enqueue(0.10f); // <0.85 evade
            bool evHandled1 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evade);
            Assert(evHandled1 && evade, "Barricade: melee evade roll<0.85 returns handled=true, evade=true");
            env.TimeMs += 100; // past 80ms cache window
            env.Rng.Enqueue(0.95f); // >=0.85 miss, must still return true
            bool evHandled2 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evade);
            Assert(evHandled2 && !evade, "Barricade: ranged evade roll>=0.85 dual-branch truncates (handled=true, evade=false)");
            disp.NotifyEvadeTriggered(0, false);
            Assert(env.HasBuff(0, "gp_evade_callout"), "Barricade: evade triggered applies gp_evade_callout");

            // 3. Melee crit damage bonus scales with opponent mana (+144% at 3.0 mana, 0 on ranged)
            env.Mana[1] = 1.5f; // 50% -> +72%
            float meleeBonus = disp.GetCritDamageBonus(0, 1);
            float sp1MeleeBonus = disp.GetCritDamageBonus(0, 16);
            float rangedBonus = disp.GetCritDamageBonus(0, 8);
            Assert(Math.Abs(meleeBonus - 0.72f) < 0.001f && Math.Abs(sp1MeleeBonus - 0.72f) < 0.001f && Math.Abs(rangedBonus) < 0.001f,
                "Barricade: melee & SP crit damage bonus is +72% at 1.5 opponent mana, 0 on ranged");

            // 4. Ranged basic (even blocked) 20% Backfire & SP1 last hit Backfire; opponent SP detonates & consumes all
            env.Rng.Enqueue(0.10f); // <0.20 ranged backfire
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 0, IsRanged = true, IsBlocked = true
            });
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = true, IsBlocked = false
            });
            Assert(env.HasBuff(1, "barricade_backfire_ranged") && env.HasBuff(1, "barricade_backfire_sp1"),
                "Barricade: ranged basic and SP1 last hit apply stackable Backfire");
            env.Atk[0] = 250f;
            env.Hp[1] = 1000f;
            disp.NotifySpecialState(1, 1, true);
            Assert(Math.Abs(env.Hp[1] - 500f) < 0.01f &&
                   !env.HasBuff(1, "barricade_backfire_ranged") && !env.HasBuff(1, "barricade_backfire_sp1"),
                "Barricade: opponent SP activation detonates 2 Backfire stacks (500 dmg) and consumes them");

            // 5. SP2 last hit steals 36% of opponent mana & applies callout debuff
            env.Mana[0] = 0.0f;
            env.Mana[1] = 2.0f;
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, IsLastHit = true, IsBlocked = false
            });
            Assert(Math.Abs(env.Mana[0] - 0.72f) < 0.001f && Math.Abs(env.Mana[1] - 1.28f) < 0.001f &&
                   env.HasBuff(1, "barricade_sp2_power_steal"),
                "Barricade: SP2 last hit steals 36% opponent mana (2.0 -> 1.28, self +0.72)");

            // 6. SP3 activation grants 25s crit rate buff
            disp.NotifySpecialState(0, 3, true);
            Assert(env.HasBuff(0, "barricade_sp3_crit_rate") && Math.Abs(env.GetBuffDuration(0, "barricade_sp3_crit_rate") - 25.0f) < 0.01f,
                "Barricade: SP3 activation grants 25s crit rate buff");
        }

        static void TestBonecrusherSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "bonecrusher_cin_rotf";
            env.BotIds[1] = "arcee_gs_deluxe2014";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Struck by melee crit -> 90% 7s bleed + Pure Hate (atk/pwr buffs & debuffs) + anti-evade
            env.Rng.Enqueue(0.50f); // <0.90
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                IsMelee = true, IsCrit = true, IsBlocked = false
            });
            Assert(env.HasBuff(1, "bonecrusher_struck_crit_bleed") &&
                   env.HasBuff(0, "bonecrusher_hate_atk_buff") && env.HasBuff(0, "bonecrusher_hate_pwr_buff") &&
                   env.HasBuff(1, "bonecrusher_hate_atk_debuff") && env.HasBuff(1, "bonecrusher_hate_pwr_debuff") &&
                   env.HasBuff(1, "bonecrusher_anti_evade"),
                "Bonecrusher: melee crit taken inflicts 7s bleed, Pure Hate buffs/debuffs, and anti-evade");

            // 2. Heavy & SP1/SP2/SP3 bleed rolls + explicit attack_buff / attack_debuff scaling
            env.Rng.Enqueue(0.50f); // <0.70 heavy bleed
            var heavyHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true, IsBlocked = false
            };
            disp.NotifyHitConnected(heavyHit);
            Assert(Math.Abs(heavyHit.ModifiedDamage - 116f) < 0.01f && env.HasBuff(1, "bonecrusher_heavy_bleed"),
                "Bonecrusher: 1 hate_atk_buff scales attack +16% (100 -> 116) and heavy hit inflicts 5.6s bleed");

            // Opponent hit on Bonecrusher is reduced by 2 stacks of hate_atk_debuff (-32% -> 68)
            var oppHit = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsCrit = false, IsBlocked = false
            };
            disp.NotifyHitConnected(oppHit);
            Assert(Math.Abs(oppHit.ModifiedDamage - 68f) < 0.01f,
                "Bonecrusher: 2 hate_atk_debuff stacks scale opponent damage 100 -> 68 (-32%)");

            // SP1 (90%), SP2 (71%), SP3 (45%)
            env.Rng.Enqueue(0.80f); // <0.90
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1 });
            env.Rng.Enqueue(0.60f); // <0.71
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2 });
            env.Rng.Enqueue(0.30f); // <0.45
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3 });
            Assert(env.HasBuff(1, "bonecrusher_sp1_bleed") &&
                   env.HasBuff(1, "bonecrusher_sp2_bleed") &&
                   env.HasBuff(1, "bonecrusher_sp3_bleed"),
                "Bonecrusher: SP1/SP2/SP3 inflict respective bleeds when rolls pass");

            // 3. Anti-evade: >=4 stacks (100% reduction) suppresses defender evade unconditionally
            bool evade;
            bool antiHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = true }, out evade);
            Assert(antiHandled && !evade, "Bonecrusher: 4+ anti-evade stacks suppress opponent evade (100%)");

            // 4. Opponent SP grants +22% Heavy/SP crit chance buff (not basic light)
            disp.NotifySpecialState(1, 1, true);
            float heavyCritBonus = disp.GetCritChanceBonus(0, 4, 0, true);
            float spCritBonus = disp.GetCritChanceBonus(0, 16, 0, true);
            float lightCritBonus = disp.GetCritChanceBonus(0, 1, 0, false);
            Assert(env.HasBuff(0, "bonecrusher_sp_crit_buff") &&
                   Math.Abs(heavyCritBonus - 0.22f) < 0.001f &&
                   Math.Abs(spCritBonus - 0.22f) < 0.001f &&
                   Math.Abs(lightCritBonus) < 0.001f,
                "Bonecrusher: opponent SP grants +22% crit chance for Heavy/SP only");

            // 5. OnSimulationTick trims excess Pure Hate & anti-evade stacks when opponent bleeds drop
            env.ConsumeBuff(1, "bonecrusher_sp1_bleed", 1);
            env.ConsumeBuff(1, "bonecrusher_sp2_bleed", 1);
            env.ConsumeBuff(1, "bonecrusher_sp3_bleed", 1);
            disp.Tick(env.TimeMs + 100);
            Assert(env.CountBuffs(0, "bonecrusher_hate_atk_buff") == 2 &&
                   env.CountBuffs(1, "bonecrusher_hate_atk_debuff") == 2 &&
                   env.CountBuffs(1, "bonecrusher_anti_evade") == 2,
                "Bonecrusher: OnSimulationTick trims excess Pure Hate and anti-evade stacks to match active bleeds");
        }

        static void TestDriftSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "drift_cin_aoe";
            env.BotIds[1] = "arcee_gs_deluxe2014";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Heavy hit below 5 combo immediately enters Focus Level 1 (5 stacks + crit rate + anti-evade)
            var heavyHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true
            };
            disp.NotifyHitConnected(heavyHit);
            Assert(env.CountBuffs(0, "drift_focus_crit_rate") == 5 &&
                   Math.Abs(disp.GetCritChanceBonus(0, 1, 0, false) - 0.35f) < 0.001f,
                "Drift: Heavy hit jumps to 5 combo Focus Level 1 (+35% crit chance)");

            // Anti-evade suppresses Arcee's ranged evade when roll < 0.85f
            env.TimeMs += 100;
            env.Rng.Clear();
            env.Rng.Enqueue(0.50f); // Drift anti-evade < 0.85 -> suppress
            env.Rng.Enqueue(0.05f); // would pass Arcee evade if not suppressed
            bool oppEvade;
            bool handled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = true }, out oppEvade);
            Assert(handled && !oppEvade, "Drift: Focus Level 1 suppresses opponent evade (85%)");

            // 2. Reach 10 combo -> Focus Level 2 (blue icon, +45% crit dmg stat)
            for (int i = 0; i < 5; i++)
            {
                disp.NotifyHitConnected(new SkillHitContext
                {
                    AttackerIndex = 0, TargetIndex = 1,
                    AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                    BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
                });
            }
            Assert(env.CountBuffs(0, "drift_focus_crit_rate") == 0 &&
                   env.CountBuffs(0, "drift_focus_crit_dmg") == 10 &&
                   env.HasBuff(0, "drift_focus_crit_dmg_stat"),
                "Drift: 10 combo transitions to Focus Level 2 (+45% crit dmg)");

            // 3. Reach 15 combo -> Focus Level 3 (purple icon, preserves crit dmg stat & +150% bleed duration)
            for (int i = 0; i < 5; i++)
            {
                disp.NotifyHitConnected(new SkillHitContext
                {
                    AttackerIndex = 0, TargetIndex = 1,
                    AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                    BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
                });
            }
            Assert(env.CountBuffs(0, "drift_focus_crit_dmg") == 0 &&
                   env.CountBuffs(0, "drift_focus_bleed_boost") == 15 &&
                   env.HasBuff(0, "drift_focus_crit_dmg_stat"),
                "Drift: 15 combo transitions to Focus Level 3 (bleed boost)");

            // 4. Sword crit bleed under Focus Level 3 (2.0s * 2.5 = 5.0s)
            env.Rng.Clear();
            env.Rng.Enqueue(0.30f); // < 0.65f
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsCrit = true
            });
            Assert(env.HasBuff(1, "drift_sword_crit_bleed") &&
                   Math.Abs(env.BuffDurations[1]["drift_sword_crit_bleed"] - 5.0f) < 0.01f,
                "Drift: Sword crit applies bleed with 2.5x duration in Focus Level 3");

            // 5. SP1/SP2/SP3 bleeds (with Focus Level 3 active -> 2.5x duration)
            env.Rng.Clear();
            env.Rng.Enqueue(0.50f); // SP1 < 0.85f
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, HitIndex = 0, IsMelee = true
            });
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, HitIndex = 2, IsLastHit = true, IsMelee = true
            });
            env.Rng.Clear();
            env.Rng.Enqueue(0.40f); // SP3 mid < 0.60f
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, HitIndex = 1, IsLastHit = false, IsMelee = true
            });
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, HitIndex = 3, IsLastHit = true, IsMelee = true
            });
            Assert(env.HasBuff(1, "drift_sp1_bleed") &&
                   Math.Abs(env.BuffDurations[1]["drift_sp1_bleed"] - 7.5f) < 0.01f &&
                   env.HasBuff(1, "drift_sp2_bleed") &&
                   Math.Abs(env.BuffDurations[1]["drift_sp2_bleed"] - 25.0f) < 0.01f &&
                   env.HasBuff(1, "drift_sp3_bleed_multi") &&
                   env.HasBuff(1, "drift_sp3_bleed_finisher"),
                "Drift: SP1, SP2, and SP3 apply expected bleed debuffs");

            // 6. Melee evade vs bleeding opponent (25% at Focus Level 3) & green evade callout
            disp.Tick(env.TimeMs);
            Assert(env.HasBuff(0, "drift_evade_buff"), "Drift: Evade buff synced while opponent bleeding");
            env.TimeMs += 100;
            env.Rng.Clear();
            env.Rng.Enqueue(0.22f); // passes 25% (Focus 3)
            bool driftEvade;
            bool evadeHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out driftEvade);
            if (evadeHandled && driftEvade) disp.NotifyEvadeTriggered(0, false);
            Assert(evadeHandled && driftEvade && env.HasBuff(0, "gp_evade_callout"),
                "Drift: Focus Level 3 grants 25% melee evade vs bleeding opponent + callout");

            // 7. Being struck resets combo & focus, and non-bleeding opponent disables melee evade (dual-branch truncation)
            disp.NotifyHitReactEnter(0);
            Assert(env.CountBuffs(0, "drift_focus_bleed_boost") == 0 &&
                   !env.HasBuff(0, "drift_focus_crit_dmg_stat") &&
                   Math.Abs(disp.GetCritChanceBonus(0, 1, 0, false)) < 0.001f,
                "Drift: HitReact resets combo and all focus buffs");

            env.Buffs[1].Clear();
            disp.Tick(env.TimeMs + 100);
            env.TimeMs += 200;
            env.Rng.Clear();
            env.Rng.Enqueue(0.01f);
            bool noBleedEvade;
            bool noBleedHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out noBleedEvade);
            Assert(!env.HasBuff(0, "drift_evade_buff") && noBleedHandled && !noBleedEvade,
                "Drift: Non-bleeding opponent clears evade buff and truncates evade to false");
        }

        static void TestGrindorSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "grindor_cin_rotf";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Natural 17% armor + struck passives (8% armor, 11% crit debuff)
            env.Rng.Enqueue(0.05f); // < 0.08 armor proc
            env.Rng.Enqueue(0.05f); // < 0.11 crit debuff proc
            var defHit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(defHit);
            Assert(Math.Abs(defHit.ModifiedDamage - 83f) < 0.01f &&
                   env.HasBuff(0, "grindor_hit_armor") &&
                   env.HasBuff(1, "grindor_struck_crit_debuff"),
                "Grindor: Natural -17% dmg & struck passive procs armor + crit debuff");

            // 2. Perforate (+110% * oppManaRatio) on melee/SP hit 0 & Block Proficiency reduction (-15% per crit debuff)
            env.Mana[1] = 1.5f; // 50% mana
            var perfHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsBlocked = true };
            disp.NotifyHitConnected(perfHit);
            // Perforate: 100 * (1 + 1.10 * 0.5) = 155; 1 crit debuff -> eff_bp = 0.35 -> scale = 0.65/0.50 = 1.3 -> 155 * 1.3 = 201.5
            Assert(Math.Abs(perfHit.ModifiedDamage - 201.5f) < 0.05f,
                "Grindor: Perforate scales melee by opp mana & crit debuff reduces block proficiency");

            // 3. Heavy crit applies 6s burn
            var heavyCrit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true, IsCrit = true, IsRanged = true };
            disp.NotifyHitConnected(heavyCrit);
            Assert(env.HasBuff(1, "grindor_heavy_crit_burn"),
                "Grindor: Heavy crit applies grindor_heavy_crit_burn");

            // 4. SP1 last hit applies crit debuff & rolls SP2 (35%) / SP3 (75%) disable
            env.Rng.Enqueue(0.20f); // < 0.35 lock SP2
            env.Rng.Enqueue(0.50f); // < 0.75 lock SP3
            var sp1Last = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, HitIndex = 1, IsLastHit = true };
            disp.NotifyHitConnected(sp1Last);
            Assert(env.HasBuff(1, "grindor_sp1_crit_debuff") &&
                   env.HasBuff(1, "grindor_sp1_disable_sp2") &&
                   env.HasBuff(1, "grindor_sp1_disable_sp3"),
                "Grindor: SP1 last hit applies crit debuff & disables SP2/SP3");

            // 5. SP2 scales up to +40% by opp mana & 50% locks SP3
            env.Mana[1] = 3.0f; // 100% mana
            env.Rng.Enqueue(0.25f); // < 0.50 lock SP3
            var sp2Last = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 2, HitIndex = 1, IsLastHit = true };
            disp.NotifyHitConnected(sp2Last);
            Assert(Math.Abs(sp2Last.ModifiedDamage - 140f) < 0.05f &&
                   env.HasBuff(1, "grindor_sp2_disable_sp3"),
                "Grindor: SP2 scales +40% at max opp mana & locks SP3");

            // 6. SP3 last hit +50% crit chance, locks SP2+SP3, perm crit debuff, burn on crit
            Assert(Math.Abs(disp.GetCritChanceBonus(0, 64, 2, true) - 0.50f) < 0.001f &&
                   Math.Abs(disp.GetCritChanceBonus(0, 64, 0, false)) < 0.001f,
                "Grindor: SP3 last hit grants +50% crit chance");
            var sp3Last = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 3, HitIndex = 2, IsLastHit = true, IsCrit = true };
            disp.NotifyHitConnected(sp3Last);
            Assert(env.HasBuff(1, "grindor_sp3_disable_sp2") &&
                   env.CountBuffs(1, "grindor_sp2_disable_sp3") >= 2 &&
                   env.HasBuff(1, "grindor_sp3_crit_debuff") &&
                   env.HasBuff(1, "grindor_sp3_crit_burn"),
                "Grindor: SP3 last hit locks SP2+SP3, applies perm crit debuff & crit burn");
        }

        static void TestMovieMegatronSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "megatron_cin_rotf";
            env.BotIds[1] = "optimusprime_gs_leader";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. HP thresholds 80% / 60% / 40% trigger 4s Unstoppable
            env.Hp[0] = 750f; // 75% <= 80%
            disp.Tick(1100);
            Assert(env.IsUnstoppable(0) && env.CountBuffs(0, "megatron_rotf_hp_unstoppable") == 1,
                "Movie Megatron: <=80% HP grants 4s Unstoppable");
            env.Hp[0] = 350f; // 35% <= 60% & 40%
            disp.Tick(1200);
            Assert(env.CountBuffs(0, "megatron_rotf_hp_unstoppable") == 3,
                "Movie Megatron: crossing 60% and 40% triggers remaining Unstoppable stages");

            // 2. Heavy whiff while Unstoppable grants +40% ATK (10s) and scales hit damage
            disp.NotifyAttackStart(0, 4);
            disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], AttackLevel = 4, IsMissed = true });
            Assert(env.HasBuff(0, "megatron_rotf_heavy_whiff_atk"),
                "Movie Megatron: Heavy whiff while unstoppable grants +40% attack_buff");

            // 3. Basic hit applies 1 impair charge & scales by attack_buff (+40%)
            var basicHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(basicHit);
            Assert(Math.Abs(basicHit.ModifiedDamage - 140f) < 0.05f &&
                   env.CountBuffs(1, "megatron_rotf_hit_impair_charge") == 1,
                "Movie Megatron: attack_buff scales damage +40% & hit applies 1 impair charge");

            // 4. SP1 last hit applies 10 impair charges; Heavy crit chance +5%/charge & consumes charges for +2% crit dmg/charge
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, HitIndex = 1, IsLastHit = true });
            Assert(env.CountBuffs(1, "megatron_rotf_hit_impair_charge") == 11,
                "Movie Megatron: SP1 last hit applies +10 impair charges (total 11)");
            Assert(Math.Abs(disp.GetCritChanceBonus(0, 4, 0, true) - 0.55f) < 0.001f,
                "Movie Megatron: 11 impair charges grant +55% Heavy crit chance");

            var heavyCrit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true, IsCrit = true };
            disp.NotifyHitConnected(heavyCrit);
            // 100 * 1.40 (atk_buff) * (1 + (11 + 1) * 0.02) = 140 * 1.24 = 173.6
            Assert(Math.Abs(heavyCrit.ModifiedDamage - 173.6f) < 0.05f &&
                   env.CountBuffs(1, "megatron_rotf_hit_impair_charge") == 0 &&
                   env.HasBuff(0, "megatron_rotf_heavy_crit_dmg"),
                "Movie Megatron: Heavy crit adds 1 then consumes 12 charges for +24% crit dmg");

            // 5. SP2 end grants 6s +40% ranged dmg & speed boost
            disp.NotifySpecialState(0, 2, false);
            Assert(env.HasBuff(0, "megatron_rotf_sp2_ranged_boost") &&
                   Math.Abs(env.RangedDmgBonus[0] - 0.40f) < 0.001f &&
                   Math.Abs(env.RangedSpeedBonus[0] - 0.40f) < 0.001f,
                "Movie Megatron: SP2 end grants 6s +40% ranged boost");

            // 6. SP3 hit 0 applies 20 impair charges, SP3 last hit consumes for +40% crit dmg
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, HitIndex = 0 });
            Assert(env.CountBuffs(1, "megatron_rotf_hit_impair_charge") == 20 &&
                   env.HasBuff(0, "megatron_rotf_sp3_crit_rate"),
                "Movie Megatron: SP3 hit 0 applies 20 impair charges & SP3 crit rate");
            var sp3Last = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 3, HitIndex = 2, IsLastHit = true };
            disp.NotifyHitConnected(sp3Last);
            // 100 * 1.40 (atk_buff) * 1.40 (20 * 2%) = 196
            Assert(Math.Abs(sp3Last.ModifiedDamage - 196f) < 0.05f &&
                   env.CountBuffs(1, "megatron_rotf_hit_impair_charge") == 0 &&
                   env.HasBuff(0, "megatron_rotf_sp3_crit_damage"),
                "Movie Megatron: SP3 last hit consumes 20 charges for +40% crit dmg");

            // 7. Signature All Hail Megaton!: lethal >=10% max HP bypasses vs sub-10% drop saves at 1 HP and heals 30% over 3s
            env.Hp[0] = 150f; // 15% HP
            float filteredSmall = disp.FilterDamage(0, 80f); // drops to 70 < 100 (10% maxHp), not lethal >= 10%
            Assert(Math.Abs(filteredSmall - 80f) < 0.01f && env.HasBuff(0, "megatron_rotf_sig_repair"),
                "Movie Megatron: Sig triggers below 10% HP when hit < 10% max HP");
            disp.Tick(2000);
            disp.Tick(2500);
            Assert(env.Hp[0] > 150f, "Movie Megatron: Sig repair ticks restore HP");

            disp.ResetFight();
            env.Buffs[0].Clear();
            env.Hp[0] = 80f;
            float filteredLethal = disp.FilterDamage(0, 120f); // lethal >= 100 (10% maxHp) -> bypassed
            Assert(Math.Abs(filteredLethal - 120f) < 0.01f && !env.HasBuff(0, "megatron_rotf_sig_repair"),
                "Movie Megatron: Lethal hit >=10% max HP bypasses Sig repair");
        }

        static void TestNecrotronusSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "necrotronus_gs_kabam";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Basic hits grant Titan Charges (up to 40) + explicit attack_buff scaling (+1.5%/stack) + Overwhelming at 20
            for (int i = 0; i < 19; i++)
            {
                var h = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
                disp.NotifyHitConnected(h);
            }
            Assert(env.CountBuffs(0, "necrotronus_titan_charge") == 19 && !env.HasBuff(0, "necrotronus_overwhelming_power"),
                "Necrotronus: 19 basic hits grant 19 Titan Charges without Overwhelming Power");

            var hit20 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
            disp.NotifyHitConnected(hit20);
            Assert(Math.Abs(hit20.ModifiedDamage - 128.5f) < 0.01f &&
                   env.CountBuffs(0, "necrotronus_titan_charge") == 20 &&
                   env.HasBuff(0, "necrotronus_overwhelming_power") &&
                   env.HasBuff(0, "necrotronus_signature_outrage"),
                "Necrotronus: 19 charges scale dmg +28.5% (128.5), 20th hit activates Overwhelming Power + Outrage");

            // Cap at 40 charges
            for (int i = 0; i < 25; i++)
            {
                var h = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
                disp.NotifyHitConnected(h);
            }
            Assert(env.CountBuffs(0, "necrotronus_titan_charge") == 40,
                "Necrotronus: Titan Charges cap at 40 (Signature Outrage)");

            // 2. Heavy Crit Rate: +1% per Titan Charge
            float heavyCritBonus = disp.GetCritChanceBonus(0, 4, 0, false);
            Assert(Math.Abs(heavyCritBonus - 0.40f) < 0.001f,
                "Necrotronus: Heavy crit chance bonus is +40% at 40 Titan Charges");

            // 3. Overwhelming Power: +30% melee damage taken (including SP melee !IsRanged), not ranged
            var oppSpMelee = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsMelee = false, IsRanged = false };
            disp.NotifyHitConnected(oppSpMelee);
            var oppRanged = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true };
            disp.NotifyHitConnected(oppRanged);
            Assert(Math.Abs(oppSpMelee.ModifiedDamage - 130f) < 0.01f && Math.Abs(oppRanged.ModifiedDamage - 100f) < 0.01f,
                "Necrotronus: Overwhelming Power amplifies incoming non-ranged dmg +30% (100 -> 130) but not ranged");

            // 4. Overwhelming Bleed: 100% single non-stacking bleed refresh on unblocked hit
            Assert(env.CountBuffs(1, "necrotronus_overwhelming_bleed") == 1,
                "Necrotronus: Overwhelming Power refreshes single bleed without stacking");

            // 5. Anti-Evade on melee (20% suppression)
            env.Rng.Enqueue(0.10f);
            var evCtx = new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = false };
            bool evOut;
            bool evHandled = disp.CheckEvade(evCtx, out evOut);
            Assert(evHandled && !evOut, "Necrotronus: Melee anti-evade suppresses opponent evade on roll < 0.20");

            // 6. Opponent SP start -> 30% Unstoppable (0.95s)
            env.Rng.Enqueue(0.20f);
            disp.NotifySpecialState(1, 1, true);
            Assert(env.HasBuff(0, "necrotronus_unstoppable") && env.IsUnstoppable(0),
                "Necrotronus: Opponent SP triggers 0.95s Unstoppable on roll < 0.30");

            // 7. Power Rate Debuff when opponent mana > self mana
            env.Mana[0] = 0.5f;
            env.Mana[1] = 1.5f;
            disp.Tick(2000);
            bool debuffOn = env.HasBuff(1, "necrotronus_power_rate_debuff");
            env.Mana[0] = 2.0f;
            disp.Tick(2100);
            bool debuffOff = !env.HasBuff(1, "necrotronus_power_rate_debuff");
            Assert(debuffOn && debuffOff,
                "Necrotronus: Power Rate Debuff applies when opp mana > self mana and clears when opp mana <= self mana");

            // 8. SP1 (consumes 10, 60% power rate), SP2 (consumes 15 -> exits Overwhelming, 65% crit), SP3 (consumes 20, 85% bleed)
            env.Rng.Enqueue(0.50f);
            disp.NotifySpecialState(0, 1, true);
            var sp1Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsLastHit = true };
            disp.NotifyHitConnected(sp1Hit);
            Assert(env.CountBuffs(0, "necrotronus_titan_charge") == 30 && env.HasBuff(0, "necrotronus_sp1_power_rate"),
                "Necrotronus: SP1 consumes 10 charges (40 -> 30) and grants power rate buff");

            env.Rng.Enqueue(0.50f);
            disp.NotifySpecialState(0, 2, true);
            var sp2Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 2, IsLastHit = true };
            disp.NotifyHitConnected(sp2Hit);
            Assert(env.CountBuffs(0, "necrotronus_titan_charge") == 15 &&
                   !env.HasBuff(0, "necrotronus_overwhelming_power") &&
                   !env.HasBuff(0, "necrotronus_signature_outrage") &&
                   env.HasBuff(0, "necrotronus_sp2_crit_buff"),
                "Necrotronus: SP2 consumes 15 charges (30 -> 15), exits Overwhelming/Outrage, grants crit buff");

            for (int i = 0; i < 10; i++)
            {
                var h = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
                disp.NotifyHitConnected(h);
            }
            env.Rng.Enqueue(0.50f);
            disp.NotifySpecialState(0, 3, true);
            var sp3Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 3, IsLastHit = true };
            disp.NotifyHitConnected(sp3Hit);
            Assert(env.CountBuffs(0, "necrotronus_titan_charge") == 5 && env.HasBuff(1, "necrotronus_sp3_bleed"),
                "Necrotronus: SP3 consumes 20 charges (25 -> 5) and inflicts SP3 bleed");
        }

        static void TestShockwaveSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "shockwave_gs";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();
            env.TimeMs = 1000;

            // 1. Block energy ranged (< 3 charges -> 0 damage + gain 1 charge up to 3)
            bool zeroDmgAll = true;
            for (int i = 0; i < 3; i++)
            {
                var blk = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true, IsBlocked = true };
                disp.NotifyHitConnected(blk);
                if (Math.Abs(blk.ModifiedDamage) > 0.01f) zeroDmgAll = false;
            }
            var blk4 = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true, IsBlocked = true };
            disp.NotifyHitConnected(blk4);
            Assert(zeroDmgAll && env.CountBuffs(0, "shockwave_block_energy_charge") == 3 && Math.Abs(blk4.ModifiedDamage - 100f) < 0.01f,
                "Shockwave: Blocking energy ranged (<3 charges) takes 0 dmg and caps at 3 charges; 4th hit not absorbed");

            // Physical ranged (drift_cin_aoe shurikens in 91-bot truth source: RangedPhysical=true) does NOT absorb or grant charge
            disp.ResetFight();
            env.TimeMs = 1000;
            env.BotIds[1] = "drift_cin_aoe";
            var physBlk = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true, IsBlocked = true };
            disp.NotifyHitConnected(physBlk);
            Assert(Math.Abs(physBlk.ModifiedDamage - 100f) < 0.01f && env.CountBuffs(0, "shockwave_block_energy_charge") == 0,
                "Shockwave: Blocking physical ranged does not zero dmg or grant charge");

            // Restore energy opponent and gain 3 charges via blocking
            env.BotIds[1] = "megatron_gs_leader2015";
            for (int i = 0; i < 3; i++)
            {
                var blk = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true, IsBlocked = true };
                disp.NotifyHitConnected(blk);
            }

            // 2. Basic ranged hit consumes 1 charge and applies 1 ranged shock + power leak
            var rangedHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true, SpecialIndex = 0 };
            disp.NotifyHitConnected(rangedHit);
            Assert(env.CountBuffs(0, "shockwave_block_energy_charge") == 2 &&
                   env.CountBuffs(1, "shockwave_ranged_shock") == 1 &&
                   env.HasBuff(1, "shockwave_shock_power_leak") &&
                   env.PowerLeakMs[1] == 4000,
                "Shockwave: Basic ranged consumes 1 charge (3 -> 2) and inflicts 1 shock + power leak");

            // 3. Heavy hit inflicts N shocks without consuming charges
            var heavyHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true, SpecialIndex = 0 };
            disp.NotifyHitConnected(heavyHit);
            Assert(env.CountBuffs(0, "shockwave_block_energy_charge") == 2 &&
                   env.CountBuffs(1, "shockwave_heavy_shock") == 2,
                "Shockwave: Heavy hit inflicts 2 heavy shocks without consuming charges");

            // 4. SP1 activate (+3 charges -> 5) and SP1 last hit (5 shocks)
            disp.NotifySpecialState(0, 1, true);
            var sp1Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsLastHit = true };
            disp.NotifyHitConnected(sp1Hit);
            Assert(env.CountBuffs(0, "shockwave_block_energy_charge") == 5 &&
                   env.CountBuffs(1, "shockwave_sp1_shock") == 5,
                "Shockwave: SP1 grants +3 charges (2 -> 5) and last hit inflicts 5 SP1 shocks");

            // 5. SP2 activate (+3 -> 8), SP2 last hit repair block, SP2 exit consumes pierce
            disp.NotifySpecialState(0, 2, true);
            env.ApplyBuff(0, "shockwave_sp2_pierce", 3.5f);
            var sp2Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 2, IsLastHit = true };
            disp.NotifyHitConnected(sp2Hit);
            disp.NotifySpecialState(0, 2, false);
            Assert(env.CountBuffs(0, "shockwave_block_energy_charge") == 8 &&
                   env.HasBuff(1, "shockwave_sp2_repair_block") &&
                   !env.HasBuff(0, "shockwave_sp2_pierce"),
                "Shockwave: SP2 grants +3 charges (5 -> 8), applies 6.5s repair block, and clears pierce on exit");

            // 6. SP3 activate (+5 capped at 10) and SP3 last hit (10 shocks + 11s repair block)
            disp.NotifySpecialState(0, 3, true);
            var sp3Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 3, IsLastHit = true };
            disp.NotifyHitConnected(sp3Hit);
            Assert(env.CountBuffs(0, "shockwave_block_energy_charge") == 10 &&
                   env.CountBuffs(1, "shockwave_sp3_shock") == 10 &&
                   env.HasBuff(1, "shockwave_sp3_repair_block"),
                "Shockwave: SP3 caps charges at 10 and last hit inflicts 10 shocks + 11s repair block");

            // 7. Shock purification sync clears power leak
            env.ConsumeBuff(1, "shockwave_ranged_shock", 99);
            env.ConsumeBuff(1, "shockwave_heavy_shock", 99);
            env.ConsumeBuff(1, "shockwave_sp1_shock", 99);
            env.ConsumeBuff(1, "shockwave_sp3_shock", 99);
            disp.Tick(1500);
            Assert(!env.HasBuff(1, "shockwave_shock_power_leak") && env.PowerLeakMs[1] == 0,
                "Shockwave: Clearing all shocks stops accompanying power leak");

            // 8. Signature Undo: crossing mana bar activates 4s Undo and heals damage taken upon expiry
            disp.ResetFight();
            env.TimeMs = 2000;
            env.Hp[0] = 1000f;
            env.Mana[0] = 1.0f;
            env.Rng.Enqueue(0.20f);
            disp.Tick(2000);
            bool undoStarted = env.HasBuff(0, "shockwave_sig_undo");
            env.Hp[0] = 720f;
            disp.Tick(4000);
            env.Hp[0] = 600f;
            disp.Tick(6000);
            Assert(undoStarted && Math.Abs(env.Hp[0] - 1000f) < 0.01f && !env.HasBuff(0, "shockwave_sig_undo"),
                "Shockwave: Signature Undo activates on bar cross and heals 400 dmg taken after 4s");
        }

        static void TestSkywarpSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "skywarp_gs_leader2015";
            env.BotIds[1] = "optimusprime_gs_leader2014";
            env.TimeMs = 1000;
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Teleport Charge: +1 every 8s, capped at 3
            disp.Tick(9000);
            Assert(env.CountBuffs(0, "skywarp_teleport_charge_start") == 1, "Skywarp: 8s tick grants +1 Teleport Charge");
            disp.Tick(17000);
            disp.Tick(25000);
            disp.Tick(33000);
            Assert(env.CountBuffs(0, "skywarp_teleport_charge_start") == 3, "Skywarp: Teleport Charge caps at 3");

            // 2. Crit taken loses charge: 25% normal, 50% Warrior
            env.BotClasses[1] = BotClassMask.Tactician;
            env.Rng.Enqueue(0.30f); // >= 0.25f, keeps charge
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsCrit = true
            });
            Assert(env.CountBuffs(0, "skywarp_teleport_charge_start") == 3, "Skywarp: non-Warrior crit roll 0.30 keeps charge");

            env.BotClasses[1] = BotClassMask.Warrior;
            env.Rng.Enqueue(0.40f); // < 0.50f, loses 1 charge
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsCrit = true
            });
            Assert(env.CountBuffs(0, "skywarp_teleport_charge_start") == 2, "Skywarp: Warrior crit roll 0.40 loses 1 charge");

            // 3. Teleport Attack on SP1/SP2: +27% crit, unblockable, cleanse shock, 50% power lock
            env.ApplyBuff(0, "dmg_shock", 5.0f);
            disp.NotifySpecialState(0, 1, true);
            bool unblockable;
            bool hasUnblock = disp.CheckUnblockable(0, out unblockable);
            float critBonus = disp.GetCritChanceBonus(0, 16, 0, false);
            Assert(hasUnblock && unblockable && Math.Abs(critBonus - 0.27f) < 0.001f && !env.HasBuff(0, "dmg_shock") && env.HasBuff(0, "skywarp_cleanse_shock"),
                "Skywarp: Teleport Attack grants unblockable, +27% SP crit, and cleanses shock");

            env.Rng.Enqueue(0.20f); // < 0.50f -> power lock
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, ActionType = 16, BaseDamage = 100f, ModifiedDamage = 100f
            });
            Assert(env.HasBuff(1, "skywarp_teleport_power_lock"), "Skywarp: Teleport Attack applies 8s power lock");
            disp.NotifySpecialState(0, 1, false);
            Assert(!disp.CheckUnblockable(0, out unblockable), "Skywarp: exiting SP clears Teleport Attack state");

            // 4. SP1 Power Burn: basic ranged/heavy drains 0.24 mana while burn state active
            env.Mana[1] = 1.0f;
            env.ApplyBuff(0, "skywarp_sp1_burn_state", 9.0f);
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                ActionType = 8, IsRanged = true, BaseDamage = 100f, ModifiedDamage = 100f
            });
            Assert(Math.Abs(env.Mana[1] - 0.76f) < 0.001f && env.HasBuff(1, "skywarp_sp1_burn_drain"),
                "Skywarp: SP1 Power Burn drains 0.24 mana on ranged hit");

            // 5. SP2 Repair Block on last hit
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, ActionType = 32, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f
            });
            Assert(env.HasBuff(1, "skywarp_sp2_repair_block"), "Skywarp: SP2 last hit applies 12s repair block");

            // 6. SP3 Power Steal & permanent Power Flow when opponent drops to 0
            env.Mana[0] = 0.0f;
            env.Mana[1] = 1.20f;
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, ActionType = 64, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f
            });
            Assert(Math.Abs(env.Mana[0] - 1.20f) < 0.001f && env.Mana[1] <= 0.001f && env.CountBuffs(0, "skywarp_sp3_power_flow") == 1 &&
                   Math.Abs(disp.GetPowerGainRateMult(0) - 1.15f) < 0.001f,
                "Skywarp: SP3 steals up to 1.50 mana and grants permanent Power Flow (+15% rate) at 0 enemy mana");

            // 7. Awakened Cut & Run Evade (SP1/SP2 last hit, dual-branch) + Evade Special grants charge (non-Cut&Run, once per 1500ms)
            env.TimeMs = 40000;
            env.SpecialAttacking[1] = true;
            env.CurrentAction[1] = 16;
            env.CurrentHitIsLast = true;
            bool evaded;
            env.Rng.Enqueue(0.85f); // >= 0.70f miss branch still handled
            bool handledMiss = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evaded);
            Assert(handledMiss && !evaded && env.CountBuffs(0, "skywarp_teleport_charge_start") == 2,
                "Skywarp: Cut & Run miss branch truncates and preserves charges");

            env.Rng.Enqueue(0.30f); // < 0.70f hit branch evades and consumes 1 charge
            bool handledHit = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evaded);
            Assert(handledHit && evaded && env.CountBuffs(0, "skywarp_teleport_charge_start") == 1,
                "Skywarp: Cut & Run evades SP and consumes 1 charge");

            disp.NotifyEvadeTriggered(0, false); // immediate callback from Cut & Run must NOT refund the consumed charge
            Assert(env.HasBuff(0, "gp_evade_callout") && env.CountBuffs(0, "skywarp_teleport_charge_start") == 1,
                "Skywarp: Cut & Run evade triggers green callout without refunding charge");

            env.TimeMs = 42000; // separate manual SP evade
            disp.NotifyEvadeTriggered(0, false);
            disp.NotifyEvadeTriggered(0, false); // within 1500ms deduplicated
            Assert(env.CountBuffs(0, "skywarp_teleport_charge_start") == 2,
                "Skywarp: Evade Special triggers green callout and grants 1 charge per special");
        }

        static void TestSoundwaveSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "soundwave_gs";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Basic attacks gain 0 power; special attacks and defender hits keep normal power gain
            env.SpecialAttacking[0] = false;
            Assert(Math.Abs(disp.GetPowerGainRateMult(0)) < 0.001f, "Soundwave: basic attacks grant 0 power");
            Assert(Math.Abs(disp.GetPowerGainRateMult(0, true) - 1.0f) < 0.001f, "Soundwave: defender hit retains 1.0x power gain");
            env.SpecialAttacking[0] = true;
            Assert(Math.Abs(disp.GetPowerGainRateMult(0) - 1.0f) < 0.001f, "Soundwave: special attacks retain 1.0x power gain");
            env.SpecialAttacking[0] = false;

            // 2. Heavy hit starts power flow (+5.7%/s = 0.171 bars/s) up to 2 bars & crossing bar 1 triggers 9s Sonic Shield
            var heavyHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true, IsLastHit = true
            };
            disp.NotifyHitConnected(heavyHit);
            Assert(env.HasBuff(0, "soundwave_heavy_power_flow"), "Soundwave: heavy hit activates power flow");

            disp.Tick(env.TimeMs); // init lastTickMs
            env.TimeMs += 6000;
            disp.Tick(env.TimeMs); // +1.026 bars -> crosses 1.0 -> Sonic Shield
            Assert(env.Mana[0] > 1.0f && env.Mana[0] < 1.1f, "Soundwave: heavy power flow charges at ~0.171 bars/s");
            Assert(env.HasBuff(0, "soundwave_sig_sonic_shield"), "Soundwave: crossing bar 1 activates Sonic Shield");

            // 3. Sonic Shield reflects ranged projectiles (140%) and blocked fallback zeroes damage
            float reflectMod;
            env.Rng.Enqueue(0.10f);
            bool reflected = disp.CheckReflectProj(0, out reflectMod);
            Assert(reflected && Math.Abs(reflectMod - 1.40f) < 0.01f, "Soundwave: Sonic Shield reflects projectile at 140%");

            float oppHpBefore = env.Hp[1];
            var rangedBlocked = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true, IsBlocked = true
            };
            env.Rng.Enqueue(0.10f);
            disp.NotifyHitConnected(rangedBlocked);
            Assert(Math.Abs(rangedBlocked.ModifiedDamage) < 0.01f && Math.Abs((oppHpBefore - env.Hp[1]) - 140f) < 0.1f,
                "Soundwave: Sonic Shield blocked-ranged fallback zeroes incoming dmg and deals 140% back");

            // 4. Heavy power flow caps at 2.0 bars and clears icon
            env.TimeMs += 6000;
            disp.Tick(env.TimeMs);
            Assert(Math.Abs(env.Mana[0] - 2.0f) < 0.01f && !env.HasBuff(0, "soundwave_heavy_power_flow"),
                "Soundwave: heavy power flow stops at 2.0 bars");

            // 5. SP1 last hit: 60% stun + 85% power leak
            var sp1Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = true
            };
            env.Rng.Enqueue(0.10f); // stun roll < 0.60
            env.Rng.Enqueue(0.10f); // leak roll < 0.85
            disp.NotifyHitConnected(sp1Hit);
            Assert(env.HasBuff(1, "soundwave_sp1_stun") && Math.Abs(env.StunSec[1] - 1.5f) < 0.01f,
                "Soundwave: SP1 last hit inflicts 1.5s stun");
            Assert(env.HasBuff(1, "soundwave_sp1_power_leak") && env.PowerLeakMs[1] == 4000,
                "Soundwave: SP1 last hit inflicts 4s power leak");

            // 6. SP2 last hit: shock + 6.7%/s power flow up to 3 bars, cancelled on special cast
            env.Mana[0] = 1.5f;
            var sp2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, IsLastHit = true
            };
            disp.NotifyHitConnected(sp2Hit);
            Assert(env.HasBuff(1, "soundwave_sp2_shock") && env.HasBuff(0, "soundwave_sp2_power_flow"),
                "Soundwave: SP2 applies shock and SP2 power flow");
            disp.NotifySpecialState(0, 1, true);
            Assert(!env.HasBuff(0, "soundwave_sp2_power_flow"), "Soundwave: casting special stops power flow");

            // 7. SP3 last hit: shock + 60% stun + 70% power lock
            var sp3Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, IsLastHit = true
            };
            env.Rng.Enqueue(0.10f); // stun
            env.Rng.Enqueue(0.10f); // power lock
            disp.NotifyHitConnected(sp3Hit);
            Assert(env.HasBuff(1, "soundwave_sp3_shock") && env.HasBuff(1, "soundwave_sp3_stun") &&
                   env.HasBuff(1, "soundwave_sp3_power_lock") && env.PowerLockMs[1] == 8000,
                "Soundwave: SP3 applies shock, stun, and 8s power lock");
        }

        static void TestTantrumSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "tantrum_gs_kabam";
            env.BotIds[1] = "optimusprime_gs_kabam";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Innate armor: -10% incoming hit damage
            var incoming = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
            };
            disp.NotifyHitConnected(incoming);
            Assert(Math.Abs(incoming.ModifiedDamage - 90f) < 0.01f, "Tantrum: innate armor reduces incoming damage by 10%");

            // 2. Dash grants melee buff (+24% non-ranged damage, ranged unaffected); close M1/M2 must NOT trigger
            env.Dashing[0] = false;
            disp.NotifyAttackStart(0, 2);
            Assert(env.CountBuffs(0, "tantrum_dash_melee_buff") == 0, "Tantrum: close M1/M2 (Dashing=false) does NOT grant dash melee buff");
            env.Dashing[0] = true;
            disp.NotifyAttackStart(0, 2);
            env.Dashing[0] = false;
            Assert(env.CountBuffs(0, "tantrum_dash_melee_buff") == 1, "Tantrum: dash grants 1 melee buff");
            var meleeHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsRanged = false
            };
            disp.NotifyHitConnected(meleeHit);
            Assert(Math.Abs(meleeHit.ModifiedDamage - 124f) < 0.01f, "Tantrum: 1 melee buff boosts non-ranged dmg by +24%");

            var rangedHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true
            };
            disp.NotifyHitConnected(rangedHit);
            Assert(Math.Abs(rangedHit.ModifiedDamage - 100f) < 0.01f, "Tantrum: melee buff does not scale ranged dmg");

            // 3. Block charge: 1.5s * (1 - 0.08 * 1) = 1.38s -> grants 4.5s unstoppable
            disp.NotifyBlockState(0, true);
            Assert(env.HasBuff(0, "tantrum_block_charge"), "Tantrum: blocking starts charge buff");
            env.TimeMs += 1380;
            disp.Tick(env.TimeMs);
            Assert(!env.HasBuff(0, "tantrum_block_charge") && env.HasBuff(0, "tantrum_block_unstoppable") && env.IsUnstoppable(0),
                "Tantrum: completing block charge grants 4.5s unstoppable");

            // 4. Backdash preserves stacks while unstoppable, loses all when not unstoppable
            disp.NotifyDodgeEnter(0, false);
            Assert(env.CountBuffs(0, "tantrum_dash_melee_buff") == 1, "Tantrum: backdash while unstoppable preserves melee stacks");
            env.SetUnstoppable(0, 0);
            disp.NotifyDodgeEnter(0, true); // sidestep preserves
            Assert(env.CountBuffs(0, "tantrum_dash_melee_buff") == 1, "Tantrum: sidestep preserves melee stacks");
            disp.NotifyDodgeEnter(0, false); // backdash without unstoppable clears
            Assert(env.CountBuffs(0, "tantrum_dash_melee_buff") == 0, "Tantrum: backdash without unstoppable loses all melee stacks");

            // 5. Signature Frenzy on every 3rd melee gain: purifies DOTs, +70% crit, blocks new damaging debuffs
            env.ApplyBuff(0, "dmg_bleed", 5.0f);
            env.Dashing[0] = true;
            env.TimeMs += 600; disp.NotifyAttackStart(0, 2);
            env.TimeMs += 600; disp.NotifyAttackStart(0, 2);
            env.Rng.Enqueue(0.90f); // skip 20% unstop for determinism
            env.TimeMs += 600; disp.NotifyAttackStart(0, 2);
            env.Dashing[0] = false;
            Assert(env.HasBuff(0, "tantrum_sig_frenzy") && !env.HasBuff(0, "dmg_bleed"),
                "Tantrum: 3rd melee stack triggers Frenzy and purifies damaging debuffs");
            Assert(Math.Abs(disp.GetCritChanceBonus(0, 1, 0, false) - 0.70f) < 0.01f,
                "Tantrum: Frenzy adds +70% crit chance");
            var gateCtx = new SkillBuffGateContext { TargetPlayerIndex = 0, ModifierId = "dmg_burn", AllowApplication = true };
            bool gated = disp.CheckBuffGate(gateCtx);
            Assert(gated && !gateCtx.AllowApplication, "Tantrum: Frenzy blocks new damaging debuffs");

            // 6. SP1 burn & SP2 stun (3 stacks = 30% chance)
            var sp1Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, IsLastHit = true
            };
            env.Rng.Enqueue(0.25f); // < 0.30
            disp.NotifyHitConnected(sp1Hit);
            Assert(env.HasBuff(1, "tantrum_sp1_burn"), "Tantrum: SP1 last hit applies burn based on melee stacks");

            var sp2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 2, IsLastHit = true
            };
            env.Rng.Enqueue(0.25f); // < 0.30
            disp.NotifyHitConnected(sp2Hit);
            Assert(env.HasBuff(1, "tantrum_sp2_stun") && Math.Abs(env.StunSec[1] - 3.0f) < 0.01f,
                "Tantrum: SP2 last hit applies 3s stun based on melee stacks");

            // 7. SP3 end grants 7.5s unstoppable + 3 melee buffs (and triggers Frenzy again)
            env.Rng.Enqueue(0.90f);
            disp.NotifySpecialState(0, 3, false);
            Assert(env.HasBuff(0, "tantrum_sp3_unstoppable") && env.CountBuffs(0, "tantrum_sp3_melee_buff") == 3,
                "Tantrum: SP3 exit grants unstoppable and +3 melee stacks");
        }

        static void TestThundercrackerSkill()
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "thundercracker_gs_leader2015";
            env.BotIds[1] = "optimusprime_gs_kabam";
            disp.Bridge = env;
            disp.ResetFight();

            // 1. Zero crit: crit chance mod -10f and IsCrit forced false
            Assert(disp.GetCritChanceBonus(0, 1, 0, false) <= -5.0f, "Thundercracker: crit chance bonus forces zero crit");
            var critAttempt = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsCrit = true
            };
            disp.NotifyHitConnected(critAttempt);
            Assert(!critAttempt.IsCrit, "Thundercracker: forces hit IsCrit to false");

            // 2. Signature Arising: opponent attack buff at start grants +20% permanent attack buff
            env.ApplyBuff(1, "attack_buff", 5.0f);
            disp.NotifyBuffApplied(1, "attack_buff");
            Assert(env.HasBuff(0, "thundercracker_sig_atk_buff"), "Thundercracker: opponent attack buff triggers +20% perm atk buff");

            // 3. Heavy start purifies curable debuffs -> unblocked heavy last hit converts to burn stacks
            env.ApplyBuff(0, "dmg_bleed", 5.0f);
            env.ApplyBuff(0, "dmg_shock", 5.0f);
            disp.NotifyAttackStart(0, 4);
            Assert(!env.HasBuff(0, "dmg_bleed") && !env.HasBuff(0, "dmg_shock"),
                "Thundercracker: heavy start purifies curable debuffs");
            var heavyHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true, IsMelee = true, IsLastHit = true
            };
            disp.NotifyHitConnected(heavyHit);
            Assert(env.CountBuffs(1, "thundercracker_purify_burn") == 2,
                "Thundercracker: heavy hit converts 2 purified debuffs into 2 burn stacks");
            Assert(Math.Abs(heavyHit.ModifiedDamage - 120f) < 0.01f,
                "Thundercracker: sig atk buff (+20%) scales outgoing hit damage");

            // 4. Ranged hit grants 10% melee buff; 5 clean melee hits grant 17% sig melee buff
            var rangedHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true
            };
            disp.NotifyHitConnected(rangedHit);
            Assert(env.HasBuff(0, "thundercracker_ranged_melee_buff"), "Thundercracker: ranged hit grants 10% melee buff");

            for (int i = 0; i < 4; i++) // +1 heavy melee above = 5 clean melee hits
            {
                var mHit = new SkillHitContext
                {
                    AttackerIndex = 0, TargetIndex = 1,
                    AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                    BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
                };
                disp.NotifyHitConnected(mHit);
            }
            Assert(env.HasBuff(0, "thundercracker_sig_melee_buff"), "Thundercracker: 5 clean melee hits grant 17% sig melee buff");

            // 5. Sidestep in melee range vs melee-attacking opponent grants 0.2s unstoppable
            env.OppDist = 3.0f;
            env.MeleeAttacking[1] = true;
            disp.NotifyDodgeEnter(0, true);
            Assert(env.HasBuff(0, "thundercracker_sidestep_unstoppable") && env.IsUnstoppable(0),
                "Thundercracker: melee sidestep vs melee attack grants 0.2s unstoppable");

            // 6. Block Master: blocking ground vehicle melee reduces dmg 30%; parry on heavy grants melee buff
            env.BlockEnterMs[0] = env.TimeMs;
            env.TimeMs += 200;
            var blockedVehHeavy = new SkillHitContext
            {
                AttackerIndex = 1, TargetIndex = 0,
                AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true, IsHeavy = true, IsBlocked = true
            };
            disp.NotifyHitConnected(blockedVehHeavy);
            Assert(Math.Abs(blockedVehHeavy.ModifiedDamage - 70f) < 0.01f &&
                   env.HasBuff(0, "thundercracker_parry_melee_buff") &&
                   env.HasBuff(0, "thundercracker_block_master"),
                "Thundercracker: block master reduces vehicle melee dmg by 30% and parrying heavy grants melee buff");

            // 7. SP1 grants melee buff on hit >= 1; SP2 scales +2% per melee stack; SP3 applies shock + modifies DOTs
            var sp1Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 1, HitIndex = 1
            };
            disp.NotifyHitConnected(sp1Hit);
            Assert(env.HasBuff(0, "thundercracker_sp1_melee_buff"), "Thundercracker: SP1 hit>=1 grants 10% melee buff");

            // Now has: 1 ranged (10%), 1 sig (17%), 1 parry (10%), 1 sp1 (10%) = 4 melee stacks -> +8% SP2 dmg (and * 1.20 sig atk buff)
            var sp2Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 2
            };
            disp.NotifyHitConnected(sp2Hit);
            Assert(Math.Abs(sp2Hit.ModifiedDamage - 129.6f) < 0.1f, "Thundercracker: SP2 scales +2% per melee stack (4 stacks -> 120*1.08=129.6)");

            env.ConsumeBuff(1, "thundercracker_purify_burn", 99); // clear prior burn so ModifyActiveDots triggers
            int beforeDotMods = env.ModifiedDotCount;
            var sp3Hit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                SpecialIndex = 3, IsLastHit = true
            };
            disp.NotifyHitConnected(sp3Hit);
            Assert(env.HasBuff(1, "thundercracker_sp3_shock") && env.ModifiedDotCount == beforeDotMods + 1,
                "Thundercracker: SP3 applies shock and scales DOT multiplier by melee + opp buffs");

            // 9. Bonus Attack scaling: enemy boosted by node/module (+400% -> BaseAtk 200, Atk 1000 => bonus 800)
            // At sig 80: 0.2% * 80 = 16% of 800 = +128 ATK -> +64% over Thundercracker's 200 BaseAtk
            var envBonus = new MockSkillBridge();
            envBonus.BotIds[0] = "thundercracker_gs_leader2015";
            envBonus.BotIds[1] = "optimusprime_gs_kabam";
            envBonus.SigLevels[0] = 80;
            envBonus.BaseAtk[0] = 200f;
            envBonus.Atk[0] = 200f;
            envBonus.BaseAtk[1] = 200f;
            envBonus.Atk[1] = 1000f;
            disp.Bridge = envBonus;
            disp.ResetFight();
            disp.Tick(envBonus.TimeMs);
            Assert(envBonus.HasBuff(0, "thundercracker_sig_atk_buff"),
                "Thundercracker: enemy bonus Attack triggers start-of-fight perm atk buff");
            var bonusHit = new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = envBonus.BotIds[0], TargetBotId = envBonus.BotIds[1],
                BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true
            };
            disp.NotifyHitConnected(bonusHit);
            Assert(Math.Abs(bonusHit.ModifiedDamage - 164f) < 0.1f,
                "Thundercracker: sig 80 converts 16% of enemy 800 bonus Attack (+128 ATK => +64% dmg)");
        }

    static void Main()
    {
        var disp = new TftfSkillDispatcher();

        // === CANARY 1: ARCEE ===
        var env = new MockSkillBridge();
        env.BotIds[0] = "arcee_gs_deluxe2014";
        env.BotIds[1] = "bumblebee_cin_tf4";
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Crit power gain +4% (+0.12 mana)
        env.Rng.Enqueue(0.90f); // headshot miss
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsCrit = true, IsRanged = true });
        Assert(Math.Abs(env.Mana[0] - 0.12f) < 0.001f, "Arcee: crit hit grants +0.12 mana");

        // 2. Headshot vs dashing opponent -> direct + rush bleed + +50% crit bonus
        env.LastDashMs[1] = env.TimeMs - 200;
        float critBonus = disp.GetCritChanceBonus(0, 1, 0, false);
        Assert(Math.Abs(critBonus - 0.50f) < 0.001f, "Arcee: +50% crit chance vs dashing opponent");
        env.Rng.Enqueue(0.10f); // headshot hit (<0.497)
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
        Assert(env.HasBuff(1, "arcee_headshot_direct") && env.HasBuff(1, "arcee_headshot_rush"), "Arcee: headshot dashing target applies direct + rush bleed");

        // 3. Ranged evade dual-branch truncation (pass & miss both return handled=true)
        bool evade;
        env.Rng.Enqueue(0.10f); // <0.207 -> evade=true
        bool handled1 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evade);
        Assert(handled1 && evade, "Arcee: ranged evade roll<0.207 returns handled=true, evade=true");
        env.TimeMs += 200;
        env.Rng.Enqueue(0.90f); // >=0.207 -> evade=false, STILL handled=true!
        bool handled2 = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evade);
        Assert(handled2 && !evade, "Arcee: ranged evade roll>=0.207 dual-branch truncates (handled=true, evade=false)");

        // 4. Evade triggered green callout + Sig Ferocity anti-evade
        disp.NotifyEvadeTriggered(0, true);
        Assert(env.HasBuff(0, "gp_evade_callout"), "Arcee: evade triggered applies gp_evade_callout");
        env.Rng.Enqueue(0.20f); // <0.80 -> ferocity
        disp.NotifySpecialState(0, 1, true);
        Assert(env.HasBuff(0, "arcee_sig_ferocity"), "Arcee: SP1 triggers Guardian's Ferocity");
        env.BotIds[1] = "arcee_gs_deluxe2014"; // enemy Arcee tries to evade while P0 has Ferocity
        env.TimeMs += 200;
        env.Rng.Enqueue(0.01f); // would evade if not suppressed
        bool antiHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = true }, out evade);
        Assert(antiHandled && !evade, "Arcee: Guardian's Ferocity suppresses enemy evade");

        // 5. SP1 kick gate suppresses hit_index=0
        var gate = new SkillBuffGateContext { ModifierId = "arcee_sp1_trick_shot", CurrentSpecialIndex = 1, LastHitIndex = 0 };
        Assert(disp.CheckBuffGate(gate) && !gate.AllowApplication, "Arcee: SP1 kick (hit 0) suppresses trick shot");

        // === CANARY 2: MOTORMASTER ===
        env = new MockSkillBridge();
        env.BotIds[0] = "motormaster_gs_voyager2015";
        env.BotIds[1] = "optimusprime_cin_tf";
        disp.Bridge = env;
        disp.ResetFight();

        // 5b. Dash Unstoppable negative/positive gate: close M1 & combo M2 (Dashing=false) must NOT trigger; ranged Dash (Dashing=true) MUST trigger
        env.Dashing[0] = false;
        disp.NotifyAttackStart(0, 2);
        Assert(!env.HasBuff(0, "motormaster_dash_unstoppable"), "Motormaster: close M1/M2 (Dashing=false) does NOT grant dash unstoppable");
        env.Dashing[0] = true;
        disp.NotifyAttackStart(0, 2);
        env.Dashing[0] = false;
        Assert(env.HasBuff(0, "motormaster_dash_unstoppable"), "Motormaster: ranged Dash (Dashing=true) grants dash unstoppable");

        // 6. King of the Road: missing 60% HP -> 3 stacks -> +180% melee dmg
        env.Hp[0] = 400f; // 40% HP -> 60% missing -> 3 stacks
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "motormaster_sig_king") == 3, "Motormaster: 40% HP yields 3 King of the Road stacks");
        var mmHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
        disp.NotifyHitConnected(mmHit);
        Assert(Math.Abs(mmHit.ModifiedDamage - 280f) < 0.01f, "Motormaster: 3 King stacks scale melee damage 100 -> 280 (+180%)");

        // 7. Heavy Ram 3-pick-1 debuff + Defender explicit attack_debuff scaling (-21.6%)
        env.Rng.Enqueue(0.05f); // choice 0 -> motormaster_heavy_atk_debuff
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true });
        Assert(env.HasBuff(1, "motormaster_heavy_atk_debuff"), "Motormaster: unblocked Heavy applies ram debuff");
        var incomingHit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(incomingHit);
        Assert(Math.Abs(incomingHit.ModifiedDamage - 78.4f) < 0.05f, "Motormaster: enemy attack_debuff scales incoming dmg 100 -> 78.4 (-21.6%)");

        // 8. SP2 Unstoppable 4.5s & timeout
        disp.NotifySpecialState(0, 2, true);
        Assert(env.UnstopMs[0] == 4500 && env.HasBuff(0, "motormaster_sp2_unstoppable"), "Motormaster: SP2 grants 4.5s Unstoppable");
        env.TimeMs += 4600;
        disp.Tick(env.TimeMs);
        Assert(env.UnstopMs[0] == 0, "Motormaster: SP2 Unstoppable clears after 4.5s");

        // 9. SP3 last hit +150% dmg, recoil leaves >= 1 HP, 6 ram debuffs
        env.Hp[0] = 50f; // recoil 180 would kill without floor
        env.Atk[0] = 200f;
        env.ConsumeBuff(0, "motormaster_sig_king", 10); // isolate SP3 multiplier
        for (int k = 0; k < 6; k++) env.Rng.Enqueue(0.5f);
        var sp3Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 3, IsLastHit = true };
        disp.NotifyHitConnected(sp3Hit);
        Assert(Math.Abs(sp3Hit.ModifiedDamage - 250f) < 0.01f && Math.Abs(env.Hp[0] - 1.0f) < 0.01f && env.CountBuffs(1, "motormaster_sp3_ram_armor") == 6,
            "Motormaster: SP3 +150% dmg, recoil clamped at 1 HP, 6 ram debuffs");

        // === CANARY 3: MOVIE IRONHIDE ===
        env = new MockSkillBridge();
        env.BotIds[0] = "ironhide_cin_rotf";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        // 10. Missile +100% crit on Heavy & SP2 hit 1, NOT on basic light
        Assert(Math.Abs(disp.GetCritChanceBonus(0, 4, 0, true) - 1.0f) < 0.001f &&
               Math.Abs(disp.GetCritChanceBonus(0, 32, 1, false) - 1.0f) < 0.001f &&
               Math.Abs(disp.GetCritChanceBonus(0, 1, 0, false)) < 0.001f,
            "Movie Ironhide: +100% crit on Heavy & SP2 missile hit, 0 on light");

        // 11. Missile burn: initial 80% burn -> stacked 30% burn
        env.Rng.Enqueue(0.20f); // <0.70 initial burn
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true });
        Assert(env.HasBuff(1, "ironhide_missile_burn"), "Movie Ironhide: first missile burn applies initial 80% burn");
        env.Rng.Enqueue(0.20f); // <0.70 stacked burn
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 1 });
        Assert(env.HasBuff(1, "ironhide_missile_burn_stack"), "Movie Ironhide: second missile burn applies 30% stack burn");

        // 12. Struck while blocked still triggers 12% +140% crit dmg
        env.Rng.Enqueue(0.05f); // <0.12
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsBlocked = true });
        Assert(env.HasBuff(0, "ironhide_struck_crit_dmg"), "Movie Ironhide: blocked incoming hit triggers +140% crit dmg");

        // 13. Signature Obliteration: 50% on SP start, once per fight, consumed on basic attack
        env.Rng.Enqueue(0.10f); // <0.50 pass
        disp.NotifySpecialState(0, 2, true);
        Assert(env.HasBuff(0, "ironhide_sig_obliteration"), "Movie Ironhide: SP2 triggers Obliteration");
        disp.NotifyAttackStart(0, 1); // basic light consumes it
        Assert(!env.HasBuff(0, "ironhide_sig_obliteration"), "Movie Ironhide: basic attack consumes Obliteration");
        env.Rng.Enqueue(0.10f); // would pass, but already used once this fight
        disp.NotifySpecialState(0, 1, true);
        Assert(!env.HasBuff(0, "ironhide_sig_obliteration"), "Movie Ironhide: Obliteration strictly once per fight");

        // === P0 + P1 CONTRACT PROBE TESTS ===
        var pDisp = new TftfSkillDispatcher();
        var probe = new ContractProbeSkill();
        pDisp.Register(probe);
        env = new MockSkillBridge();
        env.BotIds[0] = "probe_bot_g1";
        env.BotIds[1] = "megatron_gs_leader2015";
        pDisp.Bridge = env;

        pDisp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMissed = true });
        Assert(probe.MissedEndCount == 1, "P0 Contract: OnAttackEnded(SkillAttackEndContext) delivers IsMissed");

        bool rollRes;
        var rollCtx = new SkillTestRollContext { ModifierId = "probe_guaranteed", OwnerBotId = env.BotIds[0], OwnerPlayerIndex = 0 };
        bool rollHandled = pDisp.CheckTestRoll(rollCtx, out rollRes);
        pDisp.NotifyTestRollPost(rollCtx, rollRes);
        Assert(rollHandled && rollRes && probe.TestRollPostCount == 1, "P0 Contract: CheckTestRoll + NotifyTestRollPost work");

        Assert(Math.Abs(pDisp.GetPowerGainRateMult(0) - 1.5f) < 0.001f, "P0 Contract: GetPowerGainRateMult scales power gain");

        pDisp.NotifyBlockState(0, true);
        pDisp.NotifyBlockState(1, false);
        pDisp.NotifyDodgeEnter(0, true);
        pDisp.NotifyHitReactEnter(0);
        pDisp.NotifyHitReactExit(1);
        pDisp.NotifySpecialState(1, 2, true);
        pDisp.NotifyBuffApplied(1, "megatron_armor");
        Assert(probe.BlockEnterCount == 1 && probe.OppBlockExitCount == 1 && probe.SidestepCount == 1 &&
               probe.HitReactEnterCount == 1 && probe.OppHitReactExitCount == 1 &&
               probe.OppSpecialCount == 1 && probe.OppBuffAppliedCount == 1,
            "P0/P1 Contract: Block/Dodge/HitReact/OppSpecial/OppBuffApplied fan-out works");

        float refl; bool unblk;
        Assert(pDisp.CheckReflectProj(0, out refl) && refl > 0.5f &&
               pDisp.CheckUnblockable(0, out unblk) && unblk &&
               Math.Abs(pDisp.GetProjectileSpeedMult(0, true) - 1.4f) < 0.001f &&
               pDisp.CheckRangedPierce(0, 4) &&
               Math.Abs(pDisp.FilterDamage(0, 200f) - 100f) < 0.01f &&
               Math.Abs(pDisp.GetCritDamageBonus(0, 1) - 0.35f) < 0.001f,
            "P0/P1 Contract: Reflect/Unblockable/ProjSpeed/RangedPierce/FilterDamage/CritDmg work");

        env.ApplyBuff(1, "test_armor_up", 6.0f);
        string removedId;
        Assert(Math.Abs(env.GetBuffDuration(1, "test_armor_up") - 6.0f) < 0.01f &&
               env.DispelRandomBuffByCategory(1, false, true, out removedId) && removedId == "test_armor_up",
            "P0 Contract: Buff duration tracking & DispelRandomBuffByCategory work");

        env.Hp[0] = 500f;
        env.Heal(0, 200f);
        env.StunPlayer(1, 2.5f);
        Assert(Math.Abs(env.GetHp(0) - 700f) < 0.01f && env.HasBuff(1, "gp_stun") && Math.Abs(env.StunSec[1] - 2.5f) < 0.01f,
            "P0 Contract: Heal & StunPlayer work");

        TestBlasterSkill();
        TestChromiaSkill();
        TestG1BumblebeeSkill();
        TestRatchetSkill();
        TestBludgeonSkill();
        TestScorponokSkill();
        TestMixmasterSkill();
        TestCheetorSkill();
        TestDinobotSkill();
        TestHoundSkill();
        TestG1IronhideSkill();
        TestJetfireSkill();
        TestMovieOptimusSkill();
        TestMirageSkill();
        TestRhinoxSkill();
        TestRodimusSkill();
        TestG1SideswipeSkill();
        TestMovieSideswipeSkill();
        TestUltraMagnusSkill();
        TestWindbladeSkill();
        TestBarricadeSkill();
        TestBonecrusherSkill();
        TestDriftSkill();
        TestGrindorSkill();
        TestMovieMegatronSkill();
        TestNecrotronusSkill();
        TestShockwaveSkill();
        TestSkywarpSkill();
        TestSoundwaveSkill();
        TestTantrumSkill();
        TestThundercrackerSkill();
        TestOptimusPrimalSkill();
        TestGrimlockSkill();
        TestMovieBumblebeeSkill();
        TestCyclonusSkill();
        TestSoundblasterSkill();
        TestSlipstreamSkill();
        TestG1OptimusSkill();
        TestStarscreamSkill();
        TestHotRodSkill();
        TestDirgeSkill();
        TestKickbackSkill();
        TestCliffjumperSkill();
        TestSunstreakerSkill();
        TestRamjetSkill();
        TestJazzSkill();
        TestG1MegatronSkill();
        TestGalvatronSkill();
        TestMegatronusSkill();
        TestBlackoutSkill();
        TestWaspinatorSkill();
        TestProwlSkill();
        TestWheeljackSkill();
        TestBlitzwingSkill();
        TestElitaSkill();
        TestNemesisPrimeSkill();
        TestTriage20261230Batch();
        TestOptimusSgSkill();
        TestStrongarmSkill();
        TestSolusPrimeSkill();
        TestSharkticonSkills();
        TestBlitzwingModeHooks();
        TestStarSaberSkill();
        TestNauticaSkill();
        TestWildriderSkill();
        TestDeadEndSkill();
        TestUnawakenedSignatureGating();
        Console.WriteLine(string.Format("\nSummary: {0} passed, {1} failed", _passed, _failed));
        Environment.Exit(_failed == 0 ? 0 : 1);
    }

    static void TestOptimusPrimalSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "optimusprimal_bw_mp32";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.Tick(env.TimeMs);
        env.TimeMs += 6000;
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "optimusprimal_passive_armor_up") == 1, "OptimusPrimal: regens armor after 6s");

        disp.NotifyAttackStart(0, 4);
        Assert(env.CountBuffs(0, "optimusprimal_passive_armor_up") == 0 && env.CountBuffs(0, "optimusprimal_convert_melee_buff") == 1,
            "OptimusPrimal: Heavy converts armor to melee buff");

        var hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
        disp.NotifyHitConnected(hit);
        Assert(Math.Abs(hit.ModifiedDamage - 118f) < 0.01f, "OptimusPrimal: melee buff scales dmg 100 -> 118");

        disp.NotifySpecialState(0, 3, false);
        Assert(env.CountBuffs(0, "optimusprimal_passive_armor_up") == 10 && env.HasBuff(1, "optimusprimal_sp3_atk_debuff"),
            "OptimusPrimal: SP3 grants 10 armor + enemy atk debuff");
        var inc = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(inc);
        Assert(Math.Abs(inc.ModifiedDamage - 80f) < 0.01f, "OptimusPrimal: SP3 atk debuff reduces incoming dmg 100 -> 80");
    }

    static void TestGrimlockSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "grimlock_gs_mp08";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        env.ApplyBuff(0, "bleed", 4.0f);
        disp.NotifyBuffApplied(0, "bleed");
        env.Rng.Enqueue(0.10f);
        env.TimeMs += 1100;
        disp.Tick(env.TimeMs);
        Assert(!env.HasBuff(0, "bleed") && env.HasBuff(0, "grimlock_dino_rage") && env.HasBuff(0, "grimlock_sig_melee_buff"),
            "Grimlock: purifies DOT after 1s + triggers dino rage + sig melee");

        disp.NotifySpecialState(0, 1, true);
        var spHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsLastHit = true };
        disp.NotifyHitConnected(spHit);
        Assert(Math.Abs(spHit.ModifiedDamage - 142f) < 0.01f && env.HasBuff(1, "grimlock_sp1_burn"),
            "Grimlock: explicit sig(+30%)+sp1(+12%) melee buffs scale special melee & apply SP1 burn");
        Assert(Math.Abs(disp.FilterDamage(0, 500f)) < 0.01f,
            "Grimlock: immune to all damage during special animation");
        disp.NotifySpecialState(0, 1, false);
        disp.NotifySpecialState(0, 3, true);
        disp.NotifySpecialState(0, 3, false);
        Assert(env.HasBuff(1, "grimlock_sp3_burn"),
            "Grimlock: SP3 completion applies burn");
    }

    static void TestMovieBumblebeeSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "bumblebee_cin_dotm";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        env.Rng.Enqueue(0.10f);
        bool evade;
        bool handled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evade);
        Assert(handled && evade, "MovieBumblebee: melee mode evades melee");

        env.Rng.Enqueue(0.99f);
        env.TimeMs += 100;
        handled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evade);
        Assert(handled && !evade, "MovieBumblebee: dual-branch miss returns handled=true evade=false");

        env.Rng.Enqueue(0.10f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true });
        Assert(env.HasBuff(1, "bumblebee_cin_dotm_sp1_armor_break") && env.HasBuff(0, "bumblebee_cin_dotm_knockdown_atk"),
            "MovieBumblebee: SP1 applies armor break and knockdown attack stack");
    }

    static void TestCyclonusSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "cyclonus_gs";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        env.Mana[0] = 1.0f;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "cyclonus_dark_energy_power_fill"), "Cyclonus: gaining 1 power bar grants Dark Energy");

        for (int i = 0; i < 5; i++)
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0] });
        Assert(env.HasBuff(0, "cyclonus_disc1_resistance") && Math.Abs(disp.FilterDamage(0, 100f) - 72f) < 0.01f,
            "Cyclonus: 5 melee hits taken activates Disc 1 resistance (-28% dmg)");
    }

    static void TestSoundblasterSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "soundblaster_gs_mp13b";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
        disp.NotifySpecialState(0, 1, false);
        Assert(env.HasBuff(1, "soundblaster_odd_atk_debuff") && Math.Abs(disp.FilterDamage(0, 100f) - 70f) < 0.01f,
            "Soundblaster: odd combo SP triggers atk debuff (-30% incoming dmg)");
    }

    static void TestSlipstreamSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "slipstream_gs";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyAttackStart(0, 4);
        Assert(disp.CheckRangedPierce(0, 8) && env.HasBuff(0, "slipstream_heavy_crit_damage"),
            "Slipstream: heavy start grants ranged pierce and crit damage buff");

        env.Mana[1] = 3.0f;
        env.Rng.Enqueue(0.20f); // ranged atk buff
        env.Rng.Enqueue(0.10f); // backstab #1
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, IsCrit = true });
        env.TimeMs += 600;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(1, "slipstream_crit_resist_down"),
            "Slipstream: 1st sequential backstab applies crit_resist_down");

        env.Rng.Enqueue(0.20f); // ranged atk buff
        env.Rng.Enqueue(0.10f); // backstab #2
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, IsCrit = true });
        env.TimeMs += 600;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(1, "slipstream_power_drain") && Math.Abs(disp.GetPowerGainRateMult(1) - 0.70f) < 0.001f,
            "Slipstream: 2nd sequential backstab applies power_drain (-30% power gain rate on opp)");

        // SP3 grants 3 unpurifiable backfires & optional power drain
        disp.NotifySpecialState(0, 3, true);
        env.Rng.Enqueue(0.10f); // <0.60 power drain
        disp.NotifySpecialState(0, 3, false);
        Assert(env.CountBuffs(1, "slipstream_sp3_backfire") == 3 && env.HasBuff(1, "slipstream_sp3_power_drain"),
            "Slipstream: SP3 applies 3x unpurifiable backfire and power drain");
    }

    static void TestG1OptimusSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "fte_optimus_gs_t3";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyAttackStart(0, 4);
        env.Rng.Enqueue(0.10f);
        var hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, HitIndex = 1, IsCrit = true };
        disp.NotifyHitConnected(hit);
        Assert(Math.Abs(hit.ModifiedDamage - 215.2f) < 0.05f && env.HasBuff(1, "optimus_sp1_armor_break") && env.HasBuff(1, "optimus_sig_armor_break_bleed"),
            "G1Optimus: explicit heavy atk buff (+115.2%), SP1 armor break, and sig bleed on crit");
    }

    static void TestStarscreamSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "fte_stars_gs_t3";
        env.BotIds[1] = "megatron_gs_leader2015";
        env.Atk[0] = 200f;
        disp.Bridge = env;
        disp.ResetFight();

        env.ApplyBuff(1, "test_armor_up", 6.0f);
        env.Rng.Enqueue(0.90f); // skip sig nullify
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
        Assert(env.HasBuff(1, "starscream_null_ray_dispel") && Math.Abs(env.Hp[1] - 810f) < 0.1f,
            "Starscream: null ray dispels armor buff & deals 95% ATK shock dmg");

        env.HeavyAttacking[1] = true;
        env.Rng.Enqueue(0.90f);
        bool evade;
        bool handled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evade);
        Assert(handled && !evade, "Starscream: heavy evade dual-branch handles miss cleanly");
        disp.NotifyEvadeTriggered(0, false);
        Assert(env.HasBuff(0, "gp_evade_callout"), "Starscream: OnEvadeTriggered emits gp_evade_callout");
    }

    static void TestHotRodSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "hotrod_gs_tr";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        env.Rng.Enqueue(0.10f); // accel SP1 crit dmg
        disp.NotifySpecialState(0, 1, true);
        Assert(env.HasBuff(0, "hotrod_sig_accel_power") && env.HasBuff(0, "hotrod_sp1_crit_dmg") && Math.Abs(disp.GetPowerGainRateMult(0) - 2.20f) < 0.001f,
            "HotRod: Acceleration grants +120% power rate");

        env.Rng.Enqueue(0.10f); // ranged 60% decel
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
        Assert(env.HasBuff(1, "hotrod_deceleration") && Math.Abs(disp.GetPowerGainRateMult(1) - 0.625f) < 0.001f,
            "HotRod: Deceleration cuts opponent power gain rate by 37.5%");
        env.ApplyBuff(1, "fake_opp_evade", 5.0f);
        bool oppEvade;
        bool antiHandled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = false }, out oppEvade);
        Assert(antiHandled && !oppEvade, "HotRod: OnAntiEvadeCheck denies decelerated opponent evade");

        env.Rng.Enqueue(0.10f); // heavy stun
        env.HitReacting[1] = true;
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true, IsCrit = true });
        Assert(!env.HasBuff(1, "gp_stun"), "HotRod: Heavy wakeup stun waits during hitreact");
        env.HitReacting[1] = false;
        disp.NotifyHitReactExit(1);
        Assert(env.HasBuff(1, "hotrod_heavy_crit_stun") && env.HasBuff(1, "gp_stun"), "HotRod: Heavy wakeup stun fires on hitreact exit");
    }

    static void TestDirgeSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "dirge_gs_deluxe2008";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(1, "dirge_fear_debuff") && env.HasBuff(0, "dirge_fear_crit_buff"), "Dirge: initializes Fear at fight start");

        env.Rng.Enqueue(0.10f); // <0.20 dispel Fear
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], ActionType = 1 });
        Assert(!env.HasBuff(1, "dirge_fear_debuff") && env.HasBuff(1, "dirge_fear_shadow"), "Dirge: light hit dispels Fear into Fear Shadow");

        for (int i = 0; i < 3; i++)
        {
            env.TimeMs += 300;
            disp.NotifyDodgeEnter(1, true);
        }
        Assert(env.HasBuff(1, "dirge_fear_debuff") && !env.HasBuff(1, "dirge_fear_shadow"), "Dirge: 3 shadow dodges restore Fear");

        env.TimeMs += 300;
        disp.NotifyDodgeEnter(1, true);
        var oppHit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true };
        disp.NotifyHitConnected(oppHit);
        Assert(env.HasBuff(1, "dirge_evade_atk_debuff") && Math.Abs(oppHit.ModifiedDamage - 60f) < 0.01f, "Dirge: evade under Fear applies -40% ATK debuff");

        disp.NotifyEvadeTriggered(0, false);
        Assert(env.HasBuff(0, "dirge_sig_mockery"), "Dirge: evading feared melee triggers Grim Mockery");
    }

    static void TestKickbackSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "kickback_gs_kabam";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        env.ApplyBuff(0, "shock", 5.0f);
        disp.NotifyAttackStart(0, 4);
        Assert(!env.HasBuff(0, "shock") && env.HasBuff(0, "kickback_heavy_power_gain") && env.Mana[0] > 0.08f,
            "Kickback: heavy start cleanses shock into power gain");

        env.Rng.Enqueue(0.10f); // heavy T-Cog disrupt (<0.80)
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsCrit = true, IsHeavy = true });
        Assert((env.HasBuff(1, "power_leak") || env.HasBuff(1, "kickback_crit_power_leak")) && env.HasBuff(1, "kickback_tcog_disrupt") &&
               Math.Abs(disp.GetPowerGainRateMult(0) - 1.50f) < 0.001f && Math.Abs(disp.GetPowerGainRateMult(1) - 0.70f) < 0.001f,
            "Kickback: crit applies power_leak (+50% self rate) and heavy T-Cog disrupt (-30% opp rate)");

        disp.NotifyAttackStart(1, 4);
        Assert(env.HasBuff(1, "gp_stun") && !env.HasBuff(1, "kickback_tcog_disrupt"), "Kickback: T-Cog disrupt stuns opponent on heavy start");
    }

    static void TestCliffjumperSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "cliffjumper_gs_kabam";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
        Assert(env.HasBuff(0, "cliffjumper_sig_first_crit") && env.CountBuffs(1, "cliffjumper_ranged_glass_gas") == 1,
            "Cliffjumper: First to Fight grants +30% crit and ranged applies Glass Gas");

        for (int i = 0; i < 9; i++)
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true });
        env.SpecialAttacking[0] = true;
        env.CurrentHitIsLast = true;
        bool unblk;
        bool handled = disp.CheckUnblockable(0, out unblk);
        Assert(handled && unblk, "Cliffjumper: >=10 Glass Gas makes SP2 last hit unblockable via IsCurrentHitLast");

        disp.NotifyAttackStart(0, 32);
        var sp2Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 2 };
        disp.NotifyHitConnected(sp2Hit);
        // +20% clean_special_boost, +50% (10 gas), +20% SP2 >=3 gas -> 100 * 1.2 * 1.5 * 1.2 = 216
        Assert(Math.Abs(sp2Hit.ModifiedDamage - 216f) < 0.1f, "Cliffjumper: scales clean special (+20%), gas (+50%), SP2 bonus (+20%)");
    }

    static void TestSunstreakerSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "sunstreaker_gs";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "sunstreaker_pristine_evade") && env.HasBuff(0, "sunstreaker_pristine_armor"),
            "Sunstreaker: >60% HP activates Pristine State");

        env.Hp[0] = 350f;
        env.TimeMs += 250;
        env.Rng.Enqueue(0.10f);
        env.Rng.Enqueue(0.10f);
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "sunstreaker_low_hp_unstoppable") && env.HasBuff(0, "sunstreaker_sig_perm_melee"),
            "Sunstreaker: <40% HP triggers Blemish Unstoppable & Sig permanent melee");

        var hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsMelee = true };
        disp.NotifyHitConnected(hit);
        Assert(Math.Abs(hit.ModifiedDamage - 110f) < 0.01f, "Sunstreaker: sig_perm_melee explicitly scales melee dmg 100 -> 110");
    }

    static void TestRamjetSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "ramjet_gs";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyHitBegin();
        var rCtx = new SkillTestRollContext { ModifierId = "ramjet_s1_burn", OwnerBotId = env.BotIds[0], OwnerPlayerIndex = 0, TargetPlayerIndex = 1 };
        env.Rng.Enqueue(0.80f); // n = 1 + (int)(0.8 * 4) = 4 stacks
        disp.NotifyTestRollPost(rCtx, true);
        bool stack4;
        bool handled = disp.CheckTestRoll(new SkillTestRollContext { ModifierId = "ramjet_s1_burn_stack_4", OwnerBotId = env.BotIds[0], OwnerPlayerIndex = 0 }, out stack4);
        Assert(handled && stack4, "Ramjet: SP1 roll decides 4 stacks and passes stack_4 check");

        env.Rng.Enqueue(0.10f); // momentum gain
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true });
        var spHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1 };
        disp.NotifyHitConnected(spHit);
        Assert(env.CountBuffs(0, "ramjet_sig_momentum") == 1 && Math.Abs(spHit.ModifiedDamage - 110f) < 0.01f,
            "Ramjet: Momentum boosts SP dmg +10%/stack");
    }

    static void TestJazzSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "jazz_gs_twm05";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true });
        Assert(env.HasBuff(1, "jazz_confused") && disp.CheckAiSpecialBait(1),
            "Jazz: Heavy inflicts Confused and enables CheckAiSpecialBait on opponent");

        bool oppEvade;
        bool anti = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 1, BotId = env.BotIds[1], IsRanged = false }, out oppEvade);
        Assert(anti && !oppEvade, "Jazz: Confused opponent cannot evade");

        var inc = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f, IsBlocked = true };
        disp.NotifyHitConnected(inc);
        Assert(Math.Abs(inc.ModifiedDamage - 84f) < 0.01f, "Jazz: Confused reduces opponent ATK by 16% (100 -> 84)");

        env.Mana[1] = 1.05f;
        env.Attacking[1] = true;
        disp.NotifyDodgeEnter(0, true);
        Assert(env.Mana[1] < 0.90f && env.HasBuff(0, "jazz_sig_exhaust_stun") == false && env.HasBuff(1, "jazz_sig_exhaust_stun"),
            "Jazz: dodge drains 6% max power and triggers Exhaustion Stun on power bar loss");
    }

    static void TestG1MegatronSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "megatron_gs_leader2015";
        env.BotIds[1] = "optimusprime_gs_t3";
        disp.Bridge = env;
        disp.ResetFight();

        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "megatron_fusion_cd"), "G1Megatron: starts 6s fusion countdown");
        env.TimeMs += 6100;
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "megatron_fusion_cannon") == 1, "G1Megatron: gains 1 Fusion Cannon charge after 6s");
        Assert(Math.Abs(disp.GetProjectileSpeedMult(0, true) - 1.50f) < 0.01f, "G1Megatron: heavy projectile speed +50% with charge");

        env.ApplyBuff(1, "test_bleed_debuff", 5.0f);
        var hHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true, IsLastHit = true };
        disp.NotifyHitConnected(hHit);
        Assert(Math.Abs(hHit.ModifiedDamage - 130f) < 0.01f && env.HasFusedDebuff(1) && env.CountBuffs(0, "megatron_fusion_cannon") == 0,
            "G1Megatron: heavy consumes charge, +30% dmg, fuses debuff to permanent");

        env.ApplyBuff(1, "test_armor_up", 6.0f);
        env.Rng.Enqueue(0.10f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true });
        Assert(env.HasBuff(0, "megatron_no_mercy_steal") && env.HasBuff(0, "test_armor_up"),
            "G1Megatron: No Mercy steals buff vs fused debuff");

        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsLastHit = true });
        Assert(env.HasBuff(0, "megatron_fusion_overload") && env.HasBuff(1, "megatron_sp3_shock"),
            "G1Megatron: SP3 activates Fusion Overload and Shock");
    }

    static void TestGalvatronSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "galvatron_gs_voyager2016";
        env.BotIds[1] = "megatron_gs_leader2015";
        env.OppDist = 12f;
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyBlockState(0, true);
        disp.Tick(env.TimeMs);
        env.TimeMs += 650;
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "galvatron_dark_energy_charge") == 10, "Galvatron: ranged block builds 10 dark energy charges in 650ms");

        var rHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsRanged = true };
        disp.NotifyHitConnected(rHit);
        Assert(Math.Abs(rHit.ModifiedDamage - 150f) < 0.01f, "Galvatron: 10 charges boost ranged dmg +50%");

        disp.NotifySpecialState(0, 3, true);
        Assert(env.CountBuffs(0, "galvatron_dark_energy_charge") == 40, "Galvatron: SP3 adds +30 dark energy charges");
    }

    static void TestMegatronusSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "megatronus_gs_kabam";
        env.BotIds[1] = "optimusprime_gs_t3";
        disp.Bridge = env;
        disp.ResetFight();

        Assert(env.HasBuff(0, "megatronus_relic_fury") && Math.Abs(disp.GetPowerGainRateMult(0)) < 0.001f,
            "Megatronus: starts in Relic of Fury with 0 normal power gain");
        var hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(hit);
        Assert(Math.Abs(hit.ModifiedDamage - 160f) < 0.01f, "Megatronus: Fury boosts damage +60%");

        env.Hp[0] = 200f;
        float clamped = disp.FilterDamage(0, 500f);
        Assert(Math.Abs(clamped - 100f) < 0.01f && env.HasBuff(0, "megatronus_relic_immortality"),
            "Megatronus: clamps lethal hit at 10% HP and activates Immortality");
    }

    static void TestBlackoutSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "blackout_cin_tf";
        env.BotIds[1] = "optimusprime_gs_t3";
        disp.Bridge = env;
        disp.ResetFight();

        for (int i = 0; i < 5; i++)
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1] });
        Assert(env.CountBuffs(0, "blackout_combo_crit_rate") == 1, "Blackout: every 5 combo hits grants crit rate stack");

        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "blackout_emp_cooldown"), "Blackout: starts 15s EMP cooldown");
        env.TimeMs += 15100;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "blackout_emp_charge") && !env.HasBuff(0, "blackout_emp_cooldown"),
            "Blackout: EMP charge turns blue after 15s unhit");

        // Hit before release resets EMP back to 15s cooldown
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsRanged = true });
        Assert(!env.HasBuff(0, "blackout_emp_charge") && env.HasBuff(0, "blackout_emp_cooldown"),
            "Blackout: taking hit before release resets EMP back to cooldown");

        // Recharge 15s, then L4 hit releases EMP: 60% ATK shock + 3s stun + restarts cooldown
        env.TimeMs += 15100;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "blackout_emp_charge"), "Blackout: EMP recharged after 15s");
        float hpBefore = env.Hp[1];
        env.Atk[0] = 3000f;
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], ActionType = 1, HitIndex = 3 });
        Assert(Math.Abs((hpBefore - env.Hp[1]) - 1800f) < 0.1f && env.HasBuff(1, "blackout_emp_stun") && env.HasBuff(0, "blackout_emp_cooldown") && !env.HasBuff(0, "blackout_emp_charge"),
            "Blackout: L4 releases EMP dealing 60% ATK shock, 3s stun, and restarts cooldown");

        // Infinite Fury: crit rate overflow above 100% converts 1:1 into crit damage bonus
        env.TotalCritChance[0] = 1.32f;
        disp.Tick(env.TimeMs + 300);
        Assert(env.HasBuff(0, "blackout_infinite_fury_crit_dmg"),
            "Blackout: Infinite Fury buff activates when crit rate > 100%");
        float furyDmgBonus = disp.GetCritDamageBonus(0, 1);
        Assert(Math.Abs(furyDmgBonus - 0.32f) < 0.001f,
            "Blackout: Infinite Fury converts 32% overflow crit rate into +32% crit damage");
        env.TotalCritChance[0] = 0.85f;
        disp.Tick(env.TimeMs + 600);
        Assert(!env.HasBuff(0, "blackout_infinite_fury_crit_dmg") && Math.Abs(disp.GetCritDamageBonus(0, 1)) < 0.001f,
            "Blackout: Infinite Fury removes buff and bonus when crit rate <= 100%");
    }

    static void TestWaspinatorSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "waspinator_gs_deluxe";
        env.BotIds[1] = "optimusprime_gs_t3";
        disp.Bridge = env;
        disp.ResetFight();

        env.Hp[0] = 100f;
        float clamped = disp.FilterDamage(0, 300f);
        bool inv;
        bool invH = disp.CheckInvulnerable(0, out inv);
        Assert(Math.Abs(clamped - 99f) < 0.01f && invH && inv && env.HasBuff(0, "waspinator_sig_revive"),
            "Waspinator: clamps lethal hit at 1 HP and enters invulnerable revive");

        env.Hp[0] = 200f;
        disp.Tick(env.TimeMs);
        var spHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1 };
        disp.NotifyHitConnected(spHit);
        Assert(Math.Abs(spHit.ModifiedDamage - 130f) < 0.01f, "Waspinator: <=25% HP boosts SP dmg +30%");
    }

    static void TestProwlSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "prowl_gs_deluxe2016";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyDodgeEnter(0, false);
        env.TimeMs += 1100;
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "prowl_melee_charge") >= 1, "Prowl: backdash builds melee charge");

        var mHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(mHit);
        Assert(env.HasBuff(0, "prowl_passive_melee_buff") && mHit.ModifiedDamage > 100f,
            "Prowl: melee hit converts charge to +11%/stack melee buff");

        env.Mana[1] = 2.0f;
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, HitIndex = 0 });
        Assert(env.HasBuff(1, "prowl_s1_power_burn") && env.Mana[1] < 1.0f, "Prowl: SP1 hit 0 burns 1.215 mana");
    }

    static void TestWheeljackSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "wheeljack_gs_mp20";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyAttackStart(0, 4);
        Assert(env.HasBuff(0, "wheeljack_upgrade_building"), "Wheeljack: heavy starts 4s upgrade build");
        env.Rng.Enqueue(0.10f); // Attack upgrade
        env.TimeMs += 4100;
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "wheeljack_upgrade_attack") == 1, "Wheeljack: build completes into Attack Upgrade");

        float clamped = disp.FilterDamage(0, 400f);
        Assert(Math.Abs(clamped - 250f) < 0.01f && env.HasBuff(0, "wheeljack_sig_force_shield"),
            "Wheeljack: clamps hit at 75% HP and activates 8s Force Shield");
    }

    static void TestBlitzwingSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "blitzwing_gs";
        env.BotIds[1] = "optimusprime_gs_t3";
        disp.Bridge = env;
        disp.ResetFight();

        Assert(env.HasBuff(0, "blitzwing_tank_mode"), "Blitzwing: starts in Tank Mode");
        disp.NotifyBlockState(0, true);
        env.TimeMs += 1100;
        env.Rng.Enqueue(0.10f);
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "blitzwing_jet_mode") && env.HasBuff(0, "blitzwing_jet_crit"),
            "Blitzwing: holding block 1s switches to Jet Mode");

        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsLastHit = true });
        Assert(env.CountBuffs(1, "blitzwing_clamp_sp3") == 5, "Blitzwing: SP3 applies 5 universal clamps");
    }

    static void TestElitaSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "elita_one_gs_kabam";
        env.BotIds[1] = "megatron_gs_leader2015";
        env.UnstopMs[1] = 2000;
        disp.Bridge = env;
        disp.ResetFight();

        bool evade;
        bool handled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out evade);
        Assert(handled && evade, "Elita: evades melee vs unstoppable opponent");
        disp.NotifyEvadeTriggered(0, false);
        Assert(env.HasBuff(0, "gp_evade_callout") && env.HasBuff(0, "elita_tactical_insight_melee_buff"),
            "Elita: evade unstoppable triggers callout and +30% melee buff");

        disp.NotifySpecialState(0, 3, true);
        disp.NotifySpecialState(0, 3, false);
        Assert(env.HasBuff(1, "elita_sp3_tactical_lockdown"), "Elita: SP3 exit applies Tactical Lockdown");
    }

    static void TestNemesisPrimeSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "nemesisprime_gs_voyager2015";
        env.BotIds[1] = "optimusprime_gs_t3";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifySpecialState(0, 1, true);
        disp.NotifySpecialState(0, 1, false);
        Assert(env.CountBuffs(0, "nemesisprime_dark_energy") == 2, "NemesisPrime: SP1 end grants +2 Dark Energy stacks");

        env.Hp[0] = 500f;
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 200f, ModifiedDamage = 200f, SpecialIndex = 2 });
        Assert(env.Hp[0] > 540f && env.HasBuff(0, "nemesisprime_matrix_lifesteal"),
            "NemesisPrime: Artificial Matrix heals 25% of SP damage");

        disp.NotifySpecialState(0, 3, true);
        disp.NotifySpecialState(0, 3, false);
        Assert(env.HasBuff(0, "nemesisprime_sp3_unblockable") && env.CountBuffs(0, "nemesisprime_dark_energy") == 0,
            "NemesisPrime: SP3 consumes Dark Energy for unblockable");
    }

    static void TestOptimusSgSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "optimusprime_sg_voyager2015";
        env.BotIds[1] = "megatron_gs_leader2015";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifySpecialState(0, 2, true);
        Assert(env.HasBuff(0, "optimusprime_sg_sp2_attack_buff") && env.CountBuffs(0, "optimusprime_sg_spark_charge") == 1,
            "OptimusSG: SP2 grants +30% atk buff and spark charge");

        env.ApplyBuff(0, "bleed", 4.0f);
        disp.NotifyBuffApplied(0, "bleed");
        var hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, IsHeavy = true };
        disp.NotifyHitConnected(hit);
        Assert(Math.Abs(hit.ModifiedDamage - 169f) < 0.1f && env.HasBuff(0, "optimusprime_sg_debuff_control"),
            "OptimusSG: SP2(+30%) + Struggle(+30%) scale dmg and Heavy triggers debuff control");
    }

    static void TestStrongarmSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "strongarm_gs";
        env.BotIds[1] = "megatron_gs_leader2015";
        env.BotFactions[1] = "decepticon";
        disp.Bridge = env;
        disp.ResetFight();

        disp.NotifyAttackStart(1, 4);
        Assert(env.CountBuffs(0, "strongarm_citation") == 1, "Strongarm: opponent heavy issues citation");

        var spHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], BaseDamage = 100f, ModifiedDamage = 100f, SpecialIndex = 1, IsLastHit = true };
        disp.NotifyHitConnected(spHit);
        Assert(Math.Abs(spHit.ModifiedDamage - 120f) < 0.01f && env.CountBuffs(0, "strongarm_citation") == 0,
            "Strongarm: SP cashes citations (+20%/citation)");

        disp.NotifySpecialState(0, 3, true);
        disp.NotifySpecialState(0, 3, false);
        Assert(env.HasBuff(1, "strongarm_sp3_power_lock"), "Strongarm: SP3 end applies 12s Power Lock");
    }

    static void TestSolusPrimeSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "solus_gs";
        env.BotIds[1] = "megatronus_gs_kabam";
        env.MaxHp[0] = 1000f; env.Hp[0] = 1000f; env.Atk[0] = 100f;
        env.MaxHp[1] = 1000f; env.Hp[1] = 1000f; env.Atk[1] = 100f;
        disp.Bridge = env;
        disp.ResetFight();

        Action<int, bool> hit = (act, ranged) =>
        {
            env.TimeMs += 200;
            disp.NotifyHitConnected(new SkillHitContext
            {
                AttackerIndex = 0, TargetIndex = 1,
                AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
                ActionType = act, IsRanged = ranged, BaseDamage = 100f, ModifiedDamage = 100f
            });
        };

        // 1. Eternal Night (M-L-L-M) + popup + blocks Megatronus Immortality
        hit(2, false); hit(1, false); hit(1, false); hit(2, false);
        Assert(env.HasBuff(1, "solus_rune_eternal_night") && env.LastRunePopup == "eternal_night" && env.LastRunePopupTarget == 1,
            "SolusPrime: M-L-L-M applies Eternal Night rune and spawns opponent popup");
        float lethal = disp.FilterDamage(1, 950f);
        Assert(lethal >= 950f, "SolusPrime: Eternal Night blocks Megatronus Immortality");

        // 2. Anti-Crit (R-M-L within 500ms) suppresses opponent crit
        hit(0, true); hit(2, false); hit(1, false);
        Assert(env.HasBuff(1, "solus_rune_anti_crit") && env.LastRunePopup == "anti_crit",
            "SolusPrime: R-M-L within 500ms applies Anti-Crit rune");
        float oppCrit = disp.GetCritChanceBonus(1, 1, 0, true);
        Assert(oppCrit < -1.0f,
            "SolusPrime: Anti-Crit suppresses opponent crit chance");

        // 3. Forbidden Rune (L-M-L-M vs 3 bars) locks SP3, cleared on SP2
        env.Mana[1] = 3.0f;
        hit(1, false); hit(2, false); hit(1, false); hit(2, false);
        Assert(env.HasBuff(1, "solus_rune_forbidden") && env.HasBuff(1, "gp_disable_sp3_silent"),
            "SolusPrime: L-M-L-M locks SP3 vs 3-bar opponent");
        disp.NotifySpecialState(1, 2, true);
        Assert(!env.HasBuff(1, "solus_rune_forbidden"), "SolusPrime: Forbidden Rune clears when opponent casts SP2");

        // 4. Empty dodge does NOT grant Blue Shield; dodging opponent melee grants Blue Shield; M-L-L-L-L converts to Purple Shield -> 3s heal -> 6s cd
        disp.NotifyDodgeEnter(0, false);
        Assert(env.CountBuffs(0, "solus_blue_shield") == 0, "SolusPrime: Empty backdash without opponent melee does NOT grant Blue Shield");
        env.TimeMs += 300;
        env.MeleeAttacking[1] = true;
        disp.NotifyDodgeEnter(0, false);
        env.MeleeAttacking[1] = false;
        Assert(env.CountBuffs(0, "solus_blue_shield") == 1, "SolusPrime: Dodging opponent melee grants Blue Shield");
        hit(2, false); hit(1, false); hit(1, false); hit(1, false); hit(1, false);
        Assert(env.CountBuffs(0, "solus_blue_shield") == 0 && env.CountBuffs(0, "solus_purple_shield") == 1 && env.LastRunePopup == "flowing_legacy",
            "SolusPrime: M-L-L-L-L converts Blue Shield to Purple Shield with self popup");

        env.Hp[0] = 600f;
        disp.NotifyHitConnected(new SkillHitContext
        {
            AttackerIndex = 1, TargetIndex = 0,
            AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0],
            BaseDamage = 150f, ModifiedDamage = 150f
        });
        float dmgAfterPurple = disp.FilterDamage(0, 150f);
        Assert(dmgAfterPurple == 0f && env.Hp[0] > 700f && env.HasBuff(0, "solus_rune_flowing_legacy"),
            "SolusPrime: Purple Shield absorbs hit and heals during 3s Flowing Legacy");
        env.TimeMs += 3100;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "solus_rune_flowing_cd"), "SolusPrime: Flowing Legacy ends into 6s resistance-down cooldown");

        // 5. Nightingale (R-R-R) executes <10% HP opponent on SP hit
        hit(0, true); hit(0, true); hit(0, true);
        Assert(env.HasBuff(1, "solus_rune_nightingale") && env.LastRunePopup == "nightingale",
            "SolusPrime: R-R-R applies Nightingale rune");
        env.Hp[1] = 80f;
        var spExec = new SkillHitContext
        {
            AttackerIndex = 0, TargetIndex = 1,
            AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
            SpecialIndex = 1, IsLastHit = true, BaseDamage = 50f, ModifiedDamage = 50f
        };
        disp.NotifyHitConnected(spExec);
        Assert(spExec.ModifiedDamage >= 2000f && env.HasBuff(1, "solus_nightingale_execute"),
            "SolusPrime: Nightingale executes <10% HP opponent on SP hit");

        // 6. Signature: <30% HP with rune on opponent converts DOT to heal
        env.Hp[0] = 200f;
        float dotRes = disp.FilterDamage(0, 40f);
        Assert(dotRes == 0f && env.Hp[0] > 235f && env.HasBuff(0, "solus_sig_dot_heal"),
            "SolusPrime: Signature converts DOT to heal when <30% HP and opponent has rune");

        // 7. Heavy Range Pierce (identical to Windblade)
        disp.NotifyAttackStart(0, 4);
        Assert(env.HasBuff(0, "solus_heavy_range_immune") && disp.CheckRangedPierce(0, 8) && disp.CheckRangedPierce(0, 4),
            "SolusPrime: Heavy grants ranged penetration against basic & heavy ranged attacks");
        disp.NotifyHitConnected(new SkillHitContext
        {
            AttackerIndex = 0, TargetIndex = 1,
            AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1],
            IsHeavy = true, BaseDamage = 100f, ModifiedDamage = 100f
        });
        Assert(!env.HasBuff(0, "solus_heavy_range_immune"),
            "SolusPrime: Heavy ranged penetration clears on heavy hit");
    }

    static void TestSharkticonSkills()
    {
        // 1. Brawler
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sharkticon_gs_brawler";
            env.BotIds[1] = "grimlock_gs_mp08";
            disp.Bridge = env;
            disp.ResetFight();
            env.Rng.Enqueue(0.10f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.CountBuffs(0, "shark_braw_armor") == 1, "SharkBrawler: struck grants 1x armor buff");
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.HasBuff(1, "shark_braw_sp1_crit_debuff"), "SharkBrawler: SP1 last hit applies -40% crit debuff");
            disp.NotifySpecialState(0, 2, true);
            Assert(env.HasBuff(0, "shark_braw_sp2_unstoppable"), "SharkBrawler: SP2 enter grants unstoppable");
        }
        // 2. Demolition
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sharkticon_gs_demolition";
            env.BotIds[1] = "grimlock_gs_mp08";
            env.Hp[0] = 400f;
            disp.Bridge = env;
            disp.ResetFight();
            disp.Tick(1000);
            Assert(env.HasBuff(0, "shark_demo_low_hp_sp_dmg"), "SharkDemo: <50% HP grants permanent +30% SP dmg");
            env.Rng.Enqueue(0.50f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, HitIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.StunSec[1] >= 2.4f && env.HasBuff(1, "shark_demo_sp1_stun"), "SharkDemo: SP1 hit 2 stuns 2.5s");
            disp.NotifySpecialState(0, 2, true);
            Assert(env.HasBuff(0, "shark_demo_sp2_ranged") && env.RangedDmgBonus[0] >= 0.39f && env.RangedSpeedBonus[0] >= 0.39f, "SharkDemo: SP2 enter grants +40% ranged dmg & speed");
        }
        // 3. Scout
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sharkticon_gs_scout";
            env.BotIds[1] = "grimlock_gs_mp08";
            disp.Bridge = env;
            disp.ResetFight();
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsHeavy = true, BaseDamage = 100f, ModifiedDamage = 100f });
            env.TimeMs = 2100;
            disp.Tick(2100);
            bool ev;
            bool handled = disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out ev);
            Assert(handled && ev, "SharkScout: knockdown grants 100% melee+ranged evade");
            disp.NotifySpecialState(0, 1, true);
            Assert(Math.Abs(disp.GetCritChanceBonus(0, 16, 0, false) - 0.25f) < 0.01f, "SharkScout: SP1 grants +25% crit chance");
            var sp2 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(sp2);
            Assert(sp2.ArmorPenetration >= 1.0f, "SharkScout: SP2 has 100% armor penetration");
        }
        // 4. Tactician + CombatDamageRules
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sharkticon_gs_tactician";
            env.BotIds[1] = "shockwave_gs";
            disp.Bridge = env;
            disp.ResetFight();
            Assert(CombatDamageRules.IsEnergyHit(new SkillHitContext { AttackerBotId = "shockwave_gs", SpecialIndex = 1, HitIndex = 1 }), "CombatDamageRules: Shockwave SP1 hit 1 is energy");
            Assert(CombatDamageRules.IsPhysicalHit(new SkillHitContext { AttackerBotId = "grimlock_gs_mp08", IsMelee = true }), "CombatDamageRules: Grimlock melee is physical");
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = "grimlock_gs_mp08", TargetBotId = env.BotIds[0], IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.CountBuffs(0, "shark_tact_phys_res") == 1, "SharkTact: physical hit adds 1 phys resistance");
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = "shockwave_gs", TargetBotId = env.BotIds[0], SpecialIndex = 1, HitIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.CountBuffs(0, "shark_tact_ener_res") == 1 && env.CountBuffs(0, "shark_tact_phys_res") == 0, "SharkTact: energy hit adds ener res and removes 1 phys res");
            env.Rng.Enqueue(0.50f);
            disp.NotifySpecialState(0, 1, true);
            Assert(env.HasBuff(0, "shark_tact_sp1_atk"), "SharkTact: SP1 enter grants +20% attack buff");
            env.Rng.Enqueue(0.50f);
            env.Rng.Enqueue(0.50f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 0, BaseDamage = 100f, ModifiedDamage = 100f });
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.CountBuffs(1, "shark_tact_sp2_armor_break") == 2, "SharkTact: SP2 armor break stacks per hit");
        }
        // 5. Tech
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sharkticon_gs_tech";
            env.BotIds[1] = "grimlock_gs_mp08";
            env.Mana[1] = 2.0f;
            disp.Bridge = env;
            disp.ResetFight();
            disp.Tick(1000);
            Assert(env.CountBuffs(0, "shark_tech_shield") == 6, "SharkTech: starts with 6 shields");
            Assert(Math.Abs(disp.FilterDamage(0, 500f) - 80f) < 0.1f && env.CountBuffs(0, "shark_tech_shield") == 5, "SharkTech: shield caps hit to 8% max HP and consumes 1");
            disp.NotifySpecialState(0, 2, true);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 0, BaseDamage = 100f, ModifiedDamage = 100f });
            bool ub;
            Assert(disp.CheckUnblockable(0, out ub) && ub, "SharkTech: SP2 hit 2 is unblockable");
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(Math.Abs(env.Mana[1] - 1.30f) < 0.01f && env.HasBuff(1, "shark_tech_sp1_power_burn"), "SharkTech: SP1 last hit burns 0.70 bar power without extra dmg");
        }
        // 6. Warrior
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sharkticon_gs_warrior";
            env.BotIds[1] = "grimlock_gs_mp08";
            disp.Bridge = env;
            disp.ResetFight();
            env.Rng.Enqueue(0.10f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.HasBuff(1, "shark_warr_crit_bleed"), "SharkWarrior: melee crit inflicts bleed");
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, HitIndex = 0, BaseDamage = 100f, ModifiedDamage = 100f });
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, HitIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.CountBuffs(1, "shark_warr_sp1_bleed") == 2, "SharkWarrior: SP1 bleeds on every hit");
            var sp2 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 0, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(sp2);
            Assert(sp2.ArmorPenetration >= 1.0f && env.HasBuff(1, "shark_warr_sp2_bleed"), "SharkWarrior: SP2 pierces armor and bleeds on every hit");
        }
        // 7. S-1000
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "sharkticon_gs_kabam";
            env.BotIds[1] = "sharkticon_gs_kabam";
            disp.Bridge = env;
            disp.ResetFight();
            env.BuffDurations[1]["armor_up"] = 8.0f;
            disp.NotifyBuffApplied(1, "armor_up");
            Assert(env.CountBuffs(0, "shark_s1000_copy_armor") == 1 && Math.Abs(env.GetBuffDuration(0, "shark_s1000_copy_armor") - 8.0f) < 0.01f, "SharkS1000: copies opp armor with original duration");
            disp.NotifyBuffApplied(1, "shark_s1000_copy_armor");
            Assert(env.CountBuffs(0, "shark_s1000_copy_armor") == 1, "SharkS1000: ignores copied buff loop and caps 1 stack");
            env.Hp[0] = 150f;
            env.Rng.Enqueue(0.10f);
            disp.Tick(1500);
            Assert(env.CountBuffs(0, "shark_s1000_frenzy_armor") == 3 && env.CountBuffs(0, "shark_s1000_frenzy_fury") == 3, "SharkS1000: <=20% HP triggers Shark Frenzy once");
        }
    }

    static void TestBlitzwingModeHooks()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "blitzwing_gs";
        env.BotIds[1] = "optimusprime_gs_t3";
        disp.Bridge = env;
        disp.ResetFight();

        const int hashHeavy = unchecked((int)2579208148u);
        const int hashMisc01 = 732291567;
        const int hashSp1 = 1809527195;
        const int hashMisc02 = unchecked((int)2997661781u);
        const int hashSp2 = unchecked((int)4073873441u);
        const int hashMisc03 = unchecked((int)3316351171u);

        bool rangedHeavy;
        Assert(disp.TryResolveHasRangedHeavy(0, out rangedHeavy) && rangedHeavy, "BlitzwingHooks: Tank mode HasRangedHeavy=true");
        Assert(disp.ResolveAnimHash(0, hashHeavy) == hashHeavy, "BlitzwingHooks: Tank mode keeps HeavyAttack hash");
        Assert(disp.ResolveMoveName(0, "move_heavy_ramjet_donut") == "move_heavy_megatron_gs_shoot", "BlitzwingHooks: Tank mode swaps jet heavy to tank heavy");

        // Hold block 1.0s to switch to Jet mode
        disp.NotifyBlockState(0, true);
        env.TimeMs += 1050;
        env.Rng.Enqueue(0.90f);
        disp.Tick(env.TimeMs);
        Assert(disp.TryResolveHasRangedHeavy(0, out rangedHeavy) && !rangedHeavy, "BlitzwingHooks: Jet mode HasRangedHeavy=false");
        Assert(disp.ResolveAnimHash(0, hashHeavy) == hashMisc01, "BlitzwingHooks: Jet mode redirects HeavyAttack -> Misc01");
        Assert(disp.ResolveAnimHash(0, hashSp1) == hashMisc02, "BlitzwingHooks: Jet mode redirects SP1 -> Misc02");
        Assert(disp.ResolveAnimHash(0, hashSp2) == hashMisc03, "BlitzwingHooks: Jet mode redirects SP2 -> Misc03");
        Assert(disp.ResolveMoveName(0, "move_heavy_megatron_gs_shoot") == "move_heavy_ramjet_donut", "BlitzwingHooks: Jet mode swaps heavy move");
        Assert(disp.ResolveMoveName(0, "move_blitzwing_tank_s1") == "move_blitzwing_jet_s1", "BlitzwingHooks: Jet mode swaps SP1 move");
        Assert(disp.ResolveMoveName(0, "move_blitzwing_tank_s2") == "move_blitzwing_jet_s2", "BlitzwingHooks: Jet mode swaps SP2 move");
    }

    static void TestStarSaberSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "starsaber_gs_leader2014";
        env.BotIds[1] = "megatron_gs_leader2015";
        env.SigLevels[0] = 100;
        env.OppDist = 12f; // ranged
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Init burst missile + 10s star energy charging up to 6 stacks
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "starsaber_mode_burst") && env.HasBuff(0, "starsaber_star_cd"), "StarSaber: starts in Burst Missile with Star Energy CD");
        for (int i = 0; i < 6; i++)
        {
            env.TimeMs += 10050;
            disp.Tick(env.TimeMs);
        }
        Assert(env.CountBuffs(0, "starsaber_star_energy") == 6 && !env.HasBuff(0, "starsaber_star_cd"), "StarSaber: caps at 6 Star Energy stacks and stops CD");

        // 2. Melee dmg boost (+12.5% * 6 = +75%)
        var mHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], ActionType = 1, HitIndex = 0, IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f };
        env.Rng.Enqueue(0.10f); // sword armor break
        disp.NotifyHitConnected(mHit);
        Assert(Math.Abs(mHit.ModifiedDamage - 175f) < 0.1f && env.HasBuff(1, "starsaber_armor_break"), "StarSaber: 6 stacks boost melee +75% & sword hit applies Armor Break");

        // 3. SP1 consumes MAX 4 stacks (leaves 2!), +40% dmg, 100% pierce, unblockable
        disp.NotifySpecialState(0, 1, true);
        Assert(env.CountBuffs(0, "starsaber_star_energy") == 2, "StarSaber: SP1 consumes max 4 stacks (6 -> 2)");
        bool unblk;
        Assert(disp.CheckUnblockable(0, out unblk) && unblk, "StarSaber: SP1 with 4 stacks is unblockable");
        var sp1Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(sp1Hit);
        Assert(Math.Abs(sp1Hit.ModifiedDamage - 140f) < 0.1f && sp1Hit.ArmorPenetration >= 1.0f, "StarSaber: SP1 4 stacks = +40% dmg & 100% armor pierce");
        disp.NotifySpecialState(0, 1, false);

        // 4. Recharge back to 6 stacks -> SP2 consumes 6 stacks: +150% dmg, dispel all armor, last hit guaranteed crit
        for (int i = 0; i < 4; i++) { env.TimeMs += 10050; disp.Tick(env.TimeMs); }
        Assert(env.CountBuffs(0, "starsaber_star_energy") == 6, "StarSaber: recharged back to 6 stacks");
        env.ApplyBuff(1, "test_armor_up", 10f);
        disp.NotifySpecialState(0, 2, true);
        Assert(disp.GetCritChanceBonus(0, 32, 2, true) >= 1.0f, "StarSaber: SP2 6 stacks guarantees last-hit crit");
        var sp2Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(sp2Hit);
        Assert(Math.Abs(sp2Hit.ModifiedDamage - 250f) < 0.1f && !env.HasBuff(1, "test_armor_up"), "StarSaber: SP2 6 stacks = +150% dmg & dispels all armor");
        disp.NotifySpecialState(0, 2, false);

        // 5. Burst missile heavy: guaranteed crit + burn; 2nd heavy adds extra burn stack
        Assert(disp.GetCritChanceBonus(0, 4, 0, true) >= 1.0f, "StarSaber: Burst Missile guarantees Heavy crit");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true, IsLastHit = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.HasBuff(1, "starsaber_burst_burn") && !env.HasBuff(1, "starsaber_burst_burn_extra"), "StarSaber: 1st Burst Heavy applies primary burn");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true, IsLastHit = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.HasBuff(1, "starsaber_burst_burn_extra"), "StarSaber: 2nd Burst Heavy adds extra 40% burn");

        // 6. Ranged hold block 0.6s -> switch to Psycho Missile (guaranteed non-crit, -20% atk & -20% crit)
        disp.NotifyBlockState(0, true);
        env.TimeMs += 650;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "starsaber_mode_psycho") && disp.GetCritChanceBonus(0, 4, 0, true) < -5.0f, "StarSaber: switched to Psycho Missile (guaranteed non-crit)");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.HasBuff(1, "starsaber_psycho_atk_debuff") && env.HasBuff(1, "starsaber_psycho_crit_debuff"), "StarSaber: Psycho Heavy applies -20% atk & -20% crit");
        var oppHit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], BaseDamage = 100f, ModifiedDamage = 100f };
        env.Rng.Enqueue(0.10f); // Star Saber struck armor up
        disp.NotifyHitConnected(oppHit);
        Assert(Math.Abs(oppHit.ModifiedDamage - 80f) < 0.1f && env.HasBuff(0, "starsaber_armor_up"), "StarSaber: Psycho atk debuff scales opp dmg 100 -> 80 & struck grants 40% armor");

        // 7. SP3 purify + 6 stacks consumed -> +2 star stacks & +30% max power (0.90 bar)
        for (int i = 0; i < 6; i++) { env.TimeMs += 10050; disp.Tick(env.TimeMs); }
        env.ApplyBuff(0, "dmg_bleed", 5f);
        env.Mana[0] = 0f;
        disp.NotifySpecialState(0, 3, true);
        Assert(!env.HasBuff(0, "dmg_bleed"), "StarSaber: SP3 purifies debuffs on enter");
        disp.NotifySpecialState(0, 3, false);
        Assert(env.CountBuffs(0, "starsaber_star_energy") == 2 && Math.Abs(env.Mana[0] - 0.90f) < 0.01f, "StarSaber: SP3 end grants +2 star stacks & +30% power (6 consumed)");

        // 8. Signature: Heart of Justice (90% HP = 1 stack, 80% = 2 stacks, basic melee heals 4%, dispellable without auto-regrow)
        env.Hp[0] = 800f;
        env.TimeMs += 100;
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "starsaber_sig_lifesteal") == 2, "StarSaber: 80% HP grants 2 Heart of Justice stacks");
        float beforeHp = env.Hp[0];
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], ActionType = 1, HitIndex = 0, IsMelee = true, BaseDamage = 200f, ModifiedDamage = 200f });
        Assert(env.Hp[0] > beforeHp + 7.5f, "StarSaber: basic melee heals 2%*stacks of damage");
        env.ConsumeBuff(0, "starsaber_sig_lifesteal", 1);
        env.TimeMs += 100;
        disp.Tick(env.TimeMs);
        Assert(env.CountBuffs(0, "starsaber_sig_lifesteal") == 1, "StarSaber: dispelled Heart of Justice stack does not auto-regrow");
    }

    static void TestNauticaSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "nautica_gs";
        env.BotIds[1] = "shockwave_gs";
        env.SigLevels[0] = 100;
        env.OppDist = 12f;
        disp.Bridge = env;
        disp.ResetFight();

        const int hashHeavy = unchecked((int)2579208148u);
        const int hashMisc01 = 732291567;

        // 1. Default Phase Ram mode (melee heavy)
        disp.Tick(env.TimeMs);
        bool rangedHeavy;
        Assert(env.HasBuff(0, "nautica_mode_phase") && disp.TryResolveHasRangedHeavy(0, out rangedHeavy) && !rangedHeavy, "Nautica: defaults to Phase Ram (melee heavy)");
        Assert(disp.ResolveAnimHash(0, hashHeavy) == hashHeavy, "Nautica: Phase Ram keeps default HeavyAttack hash");

        // 2. Phase Heavy nullifies shield/power buff -> +50% ATK instant damage + +20% crit rate
        env.ApplyBuff(1, "power_gain", 5f);
        float oppHpBefore = env.Hp[1];
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(!env.HasBuff(1, "power_gain") && env.Hp[1] < oppHpBefore && env.CountBuffs(0, "nautica_phase_crit_rate") == 1, "Nautica: Phase Heavy dispels buff, deals 50% ATK bonus dmg & gains crit rate");

        // 3. Ranged hold block 0.6s -> switch to Quantum Cannon (ranged heavy + Misc01 + move swap + sig crit dmg stack)
        disp.NotifyBlockState(0, true);
        env.TimeMs += 650;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "nautica_mode_cannon") && disp.TryResolveHasRangedHeavy(0, out rangedHeavy) && rangedHeavy, "Nautica: switched to Quantum Cannon (ranged heavy)");
        Assert(disp.ResolveAnimHash(0, hashHeavy) == hashMisc01 && disp.ResolveMoveName(0, "move_heavy_chromia_donut") == "move_heavy_nautica_shoot", "Nautica: Quantum Cannon redirects anim & move");
        Assert(env.CountBuffs(0, "nautica_sig_crit_dmg") == 1 && Math.Abs(disp.GetCritDamageBonus(0, 1) - 0.30f) < 0.01f, "Nautica: mode switch grants Sig crit dmg (+30% at sig100)");

        // 4. Quantum Shunt: heavy within 2s of switch purifies shock/power_lock and grants +5% power each
        env.ApplyBuff(0, "dmg_shock", 5f);
        env.ApplyBuff(0, "power_lock", 5f);
        env.Mana[0] = 0f;
        disp.NotifyAttackStart(0, 4);
        Assert(!env.HasBuff(0, "dmg_shock") && !env.HasBuff(0, "power_lock") && Math.Abs(env.Mana[0] - 0.30f) < 0.01f, "Nautica: Quantum Shunt purifies 2 debuffs -> +10% max power");

        // 5. Quantum Cannon Heavy: 80% shock + 100% power leak; Sig gives 80% crit armor pierce vs shocked target
        env.Rng.Enqueue(0.10f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.HasBuff(1, "nautica_cannon_shock") && env.HasBuff(1, "nautica_cannon_power_leak"), "Nautica: Cannon Heavy inflicts Shock & Power Leak");
        var critVsShock = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(critVsShock);
        Assert(Math.Abs(critVsShock.ArmorPenetration - 0.80f) < 0.01f, "Nautica: Sig grants 80% crit armor pierce vs shocked/leaked target");
        env.MeleeAttacking[0] = true;
        Assert(Math.Abs(disp.GetPowerGainRateMult(0, false) - 1.35f) < 0.01f, "Nautica: Sig grants +35% melee power rate vs shocked/leaked target");
        env.MeleeAttacking[0] = false;

        // 6. SP2: hit 2 guaranteed crit + 12% power burn; last hit shock & unblockable in Cannon mode
        env.Mana[1] = 2.0f;
        disp.NotifySpecialState(0, 2, true);
        Assert(disp.GetCritChanceBonus(0, 32, 1, false) >= 1.0f, "Nautica: SP2 hit 2 +100% crit chance");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(Math.Abs(env.Mana[1] - 1.64f) < 0.02f, "Nautica: SP2 hit 2 burns 12% max power");
        env.CurrentHitIsLast = true;
        bool unblk;
        Assert(disp.CheckUnblockable(0, out unblk) && unblk, "Nautica: SP2 last hit unblockable in Cannon mode");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.HasBuff(1, "nautica_sp2_shock"), "Nautica: SP2 last hit inflicts Shock");
        disp.NotifySpecialState(0, 2, false);

        // 7. SP3: hit 2 power lock, hit 3 shock, end -> 8s 35% melee evade with dual-branch truncation
        disp.NotifySpecialState(0, 3, true);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, HitIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f });
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, HitIndex = 2, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        disp.NotifySpecialState(0, 3, false);
        Assert(env.HasBuff(1, "nautica_sp3_power_lock") && env.HasBuff(1, "nautica_sp3_shock") && env.HasBuff(0, "nautica_sp3_melee_evade"), "Nautica: SP3 applies Power Lock, Shock & 8s Melee Evade");
        bool ev;
        env.Rng.Enqueue(0.90f); // miss roll -> must truncate with evade=false
        Assert(disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out ev) && !ev, "Nautica: SP3 melee evade truncates miss branch");
        env.Rng.Enqueue(0.10f); // pass roll
        Assert(disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = false }, out ev) && ev, "Nautica: SP3 melee evade triggers on <=35% roll");
        disp.NotifyEvadeTriggered(0, false);
        Assert(env.HasBuff(0, "gp_evade_callout"), "Nautica: evade triggers green evade callout");

        // 8. Nimble Footwork: extreme dodge grants +3% power & +15% crit rate
        env.Mana[0] = 0f;
        env.LastBackdashMs[0] = env.TimeMs;
        disp.NotifyAttackEnded(new SkillAttackEndContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], AttackLevel = 1, IsMissed = true, Flags = HitResultFlagBits.Evaded });
        Assert(env.HasBuff(0, "nautica_dodge_crit_rate") && env.Mana[0] >= 0.089f, "Nautica: Nimble Footwork grants crit rate & +3% power on extreme dodge");
    }

    static void TestWildriderSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "wildrider_gs_deluxe2016";
        env.BotIds[1] = "optimusprime_gs_t3";
        env.SigLevels[0] = 0; // unawakened first
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Starts 7s Havoc Roulette CD
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "wildrider_roulette_cd"), "Wildrider: starts 7s Havoc Roulette countdown");
        env.TimeMs += 7050;
        env.Rng.Enqueue(0.01f); // slot 0 = melee buff (45%, 7s)
        disp.Tick(env.TimeMs);
        Assert(!env.HasBuff(0, "wildrider_roulette_cd") && env.HasBuff(0, "wildrider_roulette_melee"), "Wildrider: draws roulette melee buff after 7s and stops CD");

        // 2. All Attacks melee buff stacks independently with Roulette melee buff (1 + 0.45 + 0.35 = 1.80)
        env.ApplyBuff(0, "wildrider_hit_melee_buff", 6.0f);
        var mHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f };
        env.Rng.Enqueue(0.90f);
        disp.NotifyHitConnected(mHit);
        Assert(Math.Abs(mHit.ModifiedDamage - 180f) < 0.1f, "Wildrider: Roulette melee (+45%) and All Attacks melee (+35%) stack independently -> 180");

        // 3. Dispel roulette buff -> restarts 7s CD on next tick
        env.ConsumeBuff(0, "wildrider_roulette_melee", 99);
        env.TimeMs += 100;
        disp.Tick(env.TimeMs);
        Assert(env.HasBuff(0, "wildrider_roulette_cd"), "Wildrider: restarts 7s CD when roulette buff expires/dispelled");

        // 4. Awakened SP1 reroll draws 2 distinct buffs + 50% double duration
        env.SigLevels[0] = 50;
        env.Rng.Enqueue(0.10f); // < 0.50 -> 2x duration
        env.Rng.Enqueue(0.01f); // first = 0 (melee, 7s*2=14s)
        env.Rng.Enqueue(0.01f); // step = 1 -> second = 1 (ranged, 3s*2=6s)
        disp.NotifySpecialState(0, 1, false);
        Assert(env.HasBuff(0, "wildrider_roulette_melee") && env.HasBuff(0, "wildrider_roulette_ranged"), "Wildrider: awakened SP1 reroll draws 2 distinct buffs");
        Assert(Math.Abs(env.GetBuffDuration(0, "wildrider_roulette_melee") - 14.0f) < 0.1f, "Wildrider: awakened 50% double duration works (7s -> 14s)");

        // 5. Heavy attack: unstoppable, +40% crit, awakened purifies DOTs, heavy crit dispels + 20% armor break
        env.ApplyBuff(0, "dmg_burn", 5f);
        env.ApplyBuff(1, "test_armor_up", 6f);
        disp.NotifyAttackStart(0, 4);
        Assert(env.HasBuff(0, "wildrider_heavy_unstoppable") && !env.HasBuff(0, "dmg_burn"), "Wildrider: Heavy grants Unstoppable & awakened purifies DOTs");
        Assert(Math.Abs(disp.GetCritChanceBonus(0, 4, 0, true) - 0.40f) < 0.01f, "Wildrider: Heavy gets +40% crit chance");
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsHeavy = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(!env.HasBuff(1, "test_armor_up") && env.HasBuff(1, "wildrider_heavy_armor_break"), "Wildrider: Heavy crit dispels 1 buff & applies 20% Armor Break");

        // 6. SP3 freezes roulette buff and stuns opponent 3s on exit
        disp.NotifySpecialState(0, 3, true);
        disp.NotifySpecialState(0, 3, false);
        Assert(env.StunSec[1] >= 2.99f && env.HasBuff(0, "wildrider_roulette_melee"), "Wildrider: SP3 preserves roulette buff & stuns opponent 3s");
    }

    static void TestDeadEndSkill()
    {
        var disp = new TftfSkillDispatcher();
        var env = new MockSkillBridge();
        env.BotIds[0] = "deadend_gs_deluxe2015";
        env.BotIds[1] = "optimusprime_gs_t3";
        env.SigLevels[0] = 100;
        disp.Bridge = env;
        disp.ResetFight();

        // 1. Entering block grants 10% Armor Buff for 2.5s
        disp.NotifyBlockState(0, true);
        Assert(env.HasBuff(0, "deadend_block_armor") && Math.Abs(env.GetBuffDuration(0, "deadend_block_armor") - 2.5f) < 0.01f,
            "DeadEnd: entering block grants 10% armor buff (2.5s)");

        // 2. Buff ended naturally: 50% chance for 5% melee buff (5s); dispelled: 100% chance; callout ignored
        env.Rng.Enqueue(0.80f); // natural expiry miss
        disp.NotifyBuffEnded(0, "deadend_block_armor", false);
        Assert(env.CountBuffs(0, "deadend_passive_melee") == 0, "DeadEnd: natural buff end misses on roll >= 0.50");

        env.Rng.Enqueue(0.20f); // natural expiry hit
        disp.NotifyBuffEnded(0, "deadend_block_armor", false);
        Assert(env.CountBuffs(0, "deadend_passive_melee") == 1, "DeadEnd: natural buff end grants 5% melee buff on roll < 0.50");

        env.Rng.Clear();
        disp.NotifyBuffEnded(0, "deadend_sp1_melee", true);
        Assert(env.CountBuffs(0, "deadend_passive_melee") == 2, "DeadEnd: dispelled buff 100% grants stackable 5% melee buff");

        disp.NotifyBuffEnded(0, "deadend_nullify_callout", true);
        Assert(env.CountBuffs(0, "deadend_passive_melee") == 2, "DeadEnd: callout buff ending does not trigger passive melee");

        // 3. All attacks: 60% resist debuff (5s) + 80% nullify resistance buff only
        env.Rng.Clear();
        env.ApplyBuff(1, "test_armor_up", 6f);
        env.ApplyBuff(1, "ultramagnus_phys_resist", -1f);
        env.Rng.Enqueue(0.10f); // < 0.60 -> resist debuff
        env.Rng.Enqueue(0.10f); // < 0.80 -> nullify resistance buff
        var mHit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(mHit);
        Assert(Math.Abs(mHit.ModifiedDamage - 110f) < 0.1f, "DeadEnd: 2x passive melee (+10%) boosts melee damage to 110");
        Assert(env.HasBuff(1, "deadend_resist_debuff"), "DeadEnd: all attacks 60% applies 8% resistance debuff");
        Assert(!env.HasBuff(1, "ultramagnus_phys_resist") && env.HasBuff(1, "test_armor_up") && env.HasBuff(0, "deadend_nullify_callout"),
            "DeadEnd: 80% nullifies resistance buff only (keeps armor buff) & pops callout");

        // 4. Ranged hit: 100% stackable +5% crit damage buff (5s), melee buffs do NOT boost ranged damage
        env.Rng.Enqueue(0.90f); // miss resist debuff
        env.Rng.Enqueue(0.90f); // miss nullify
        var rHit1 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(rHit1);
        env.Rng.Enqueue(0.90f);
        env.Rng.Enqueue(0.90f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(Math.Abs(rHit1.ModifiedDamage - 100f) < 0.1f, "DeadEnd: melee buffs do not boost ranged hit damage");
        Assert(env.CountBuffs(0, "deadend_ranged_crit_dmg") == 2 && Math.Abs(disp.GetCritDamageBonus(0, 1) - 0.10f) < 0.001f,
            "DeadEnd: ranged hits stack 5% crit damage buff (+10% at 2 stacks)");

        // 5. SP1: activation grants 12% melee buff (5s); hit refreshes all target resistance debuffs once
        disp.NotifySpecialState(0, 1, true);
        Assert(env.HasBuff(0, "deadend_sp1_melee"), "DeadEnd: SP1 activation grants 12% melee buff (5s)");
        env.Rng.Enqueue(0.90f);
        env.Rng.Enqueue(0.90f);
        var sp1Hit1 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsMelee = true, IsLastHit = false, BaseDamage = 100f, ModifiedDamage = 100f };
        disp.NotifyHitConnected(sp1Hit1);
        Assert(env.RefreshedResistDebuffCount == 1 && Math.Abs(sp1Hit1.ModifiedDamage - 122f) < 0.1f,
            "DeadEnd: SP1 refreshes resistance debuffs & scales melee damage (+10% passive + 12% SP1 = 122)");

        // 6. Signature: SP1 last hit non-crit -> +60% special crit chance (SP only, not basic)
        env.Rng.Enqueue(0.90f);
        env.Rng.Enqueue(0.90f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsMelee = true, IsLastHit = true, IsCrit = false, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.CountBuffs(0, "deadend_sig_sp_crit") == 1, "DeadEnd Sig: SP1 last hit non-crit grants special crit buff");
        Assert(Math.Abs(disp.GetCritChanceBonus(0, 1, 0, false)) < 0.001f && Math.Abs(disp.GetCritChanceBonus(0, 32, 0, true) - 0.60f) < 0.001f,
            "DeadEnd Sig: +60% crit chance applies to Specials only, not basic attacks");

        // 7. SP2: activation grants 15% melee buff (5s); last hit applies burn (8s); crit removes Sig buff
        disp.NotifySpecialState(0, 2, true);
        Assert(env.HasBuff(0, "deadend_sp2_melee"), "DeadEnd: SP2 activation grants 15% melee buff (5s)");
        env.Rng.Enqueue(0.90f);
        env.Rng.Enqueue(0.90f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsRanged = true, IsLastHit = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.HasBuff(1, "deadend_sp2_burn") && Math.Abs(env.GetBuffDuration(1, "deadend_sp2_burn") - 8.0f) < 0.01f,
            "DeadEnd: SP2 last hit inflicts 8s Burn");
        Assert(!env.HasBuff(0, "deadend_sig_sp_crit") && Math.Abs(disp.GetCritChanceBonus(0, 32, 0, true)) < 0.001f,
            "DeadEnd Sig: next SP last hit crit removes special crit buff");

        // 8. SP3: permanent 9% melee buff capped at 3 stacks + last hit Burn (8s)
        for (int i = 0; i < 4; i++)
            disp.NotifySpecialState(0, 3, true);
        Assert(env.CountBuffs(0, "deadend_sp3_melee_perm") == 3, "DeadEnd: SP3 permanent 9% melee buff caps at 3 stacks");
        env.Rng.Enqueue(0.90f);
        env.Rng.Enqueue(0.90f);
        disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsMelee = true, IsLastHit = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
        Assert(env.HasBuff(1, "deadend_sp3_burn"), "DeadEnd: SP3 last hit inflicts Burn");
    }

    static void TestUnawakenedSignatureGating()
    {
        // Helper to create fresh unawakened dispatcher/bridge
        Func<string, string, TftfSkillDispatcher> makeDisp = null;
        MockSkillBridge env = null;
        makeDisp = (b0, b1) =>
        {
            var d = new TftfSkillDispatcher();
            env = new MockSkillBridge();
            env.BotIds[0] = b0;
            env.BotIds[1] = b1;
            env.SigLevels[0] = 0;
            env.SigLevels[1] = 0;
            d.Bridge = env;
            d.ResetFight();
            return d;
        };

        // 1. Motormaster: 40% HP unawakened -> 0 King stacks & no melee bonus
        {
            var disp = makeDisp("motormaster_gs_voyager2015", "optimusprime_cin_tf");
            env.Hp[0] = 400f;
            disp.Tick(1500);
            Assert(env.CountBuffs(0, "motormaster_sig_king") == 0, "Unawakened Motormaster: 0 King of the Road stacks");
            var hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(hit);
            Assert(Math.Abs(hit.ModifiedDamage - 100f) < 0.1f, "Unawakened Motormaster: melee damage unscaled (100)");
        }

        // 2. Rhinox: unawakened shield caps at 80% opp ATK (160) without overclock shock
        {
            var disp = makeDisp("rhinox_gs_voyager2014", "optimusprime_cin_tf");
            env.Atk[1] = 200f;
            disp.Tick(1200);
            var hit = new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsMelee = true, BaseDamage = 250f, ModifiedDamage = 250f };
            disp.NotifyHitConnected(hit);
            Assert(Math.Abs(hit.ModifiedDamage - 160f) < 0.1f, "Unawakened Rhinox: shield caps single hit at 80% opp ATK (160)");
            Assert(!env.HasBuff(1, "rhinox_overclock_shock"), "Unawakened Rhinox: does NOT inflict overclock shock");
        }

        // 3. Necrotronus: unawakened caps Titan Charges at 20, enters Overwhelming Power WITHOUT Outrage
        {
            var disp = makeDisp("necrotronus_gs_kabam", "optimusprime_cin_tf");
            for (int i = 0; i < 25; i++)
                disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.CountBuffs(0, "necrotronus_titan_charge") == 20, "Unawakened Necrotronus: Titan Charges cap at 20");
            Assert(env.HasBuff(0, "necrotronus_overwhelming_power") && !env.HasBuff(0, "necrotronus_signature_outrage"),
                "Unawakened Necrotronus: Overwhelming Power active without Outrage");
        }

        // 4. Barricade: unawakened Backfire is 6s ranged / 9s SP1, non-stacking, no long backfire
        {
            var disp = makeDisp("barricade_cin_dotm", "optimusprime_cin_tf");
            env.Rng.Enqueue(0.05f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(Math.Abs(env.GetBuffDuration(1, "barricade_backfire_ranged") - 6.0f) < 0.05f, "Unawakened Barricade: ranged backfire is 6.0s");
            env.Rng.Enqueue(0.05f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, BaseDamage = 100f, ModifiedDamage = 100f });
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 1, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.CountBuffs(1, "barricade_backfire_ranged") == 0 && env.CountBuffs(1, "barricade_backfire_sp1") == 1,
                "Unawakened Barricade: Backfire does not stack across ranged/SP1");
            Assert(Math.Abs(env.GetBuffDuration(1, "barricade_backfire_sp1") - 9.0f) < 0.05f && !env.HasBuff(1, "barricade_backfire_long"),
                "Unawakened Barricade: SP1 backfire is 9.0s and no long backfire");
        }

        // 5. Drift: 16-hit combo stays at Focus Level 2 (crit_dmg), never reaches Level 3 (bleed_boost)
        {
            var disp = makeDisp("drift_cin_aoe", "optimusprime_cin_tf");
            for (int i = 0; i < 16; i++)
                disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.HasBuff(0, "drift_focus_crit_dmg") && !env.HasBuff(0, "drift_focus_bleed_boost"),
                "Unawakened Drift: 16-hit combo caps at Level 2 Focus without Level 3 bleed boost");
        }

        // 6. Mirage: unawakened enters tactical modes WITHOUT K.E.R.S buffs, and native triggers are blocked
        {
            var disp = makeDisp("mirage_gs_deluxe2016", "optimusprime_cin_tf");
            disp.NotifySpecialState(0, 1, true);
            Assert(env.HasBuff(0, "mirage_mode_disruption") && !env.HasBuff(0, "mirage_kers_sp1_speed"),
                "Unawakened Mirage: SP1 enters Disruption Mode without K.E.R.S speed");
            bool rollRes;
            var rc = new SkillTestRollContext { ModifierId = "mirage_kers_sp2_unblockable", OwnerBotId = env.BotIds[0], OwnerPlayerIndex = 0, TargetPlayerIndex = 0 };
            Assert(disp.CheckTestRoll(rc, out rollRes) && !rollRes, "Unawakened Mirage: CheckTestRoll blocks native mirage_kers_sp2_unblockable");
            var gc = new SkillBuffGateContext { ModifierId = "mirage_kers_sp3_atk", TargetPlayerIndex = 0, AllowApplication = true };
            Assert(disp.CheckBuffGate(gc) && !gc.AllowApplication, "Unawakened Mirage: CheckBuffGate blocks mirage_kers_sp3_atk");
        }

        // 7. G1Sideswipe: native sideswipe_signature_max_thrust blocked by CheckTestRoll & CheckBuffGate
        {
            var disp = makeDisp("sideswipe_gs", "optimusprime_cin_tf");
            bool rollRes;
            var rc = new SkillTestRollContext { ModifierId = "sideswipe_signature_max_thrust", OwnerBotId = env.BotIds[0], OwnerPlayerIndex = 0, TargetPlayerIndex = 0 };
            Assert(disp.CheckTestRoll(rc, out rollRes) && !rollRes, "Unawakened G1Sideswipe: CheckTestRoll blocks sideswipe_signature_max_thrust");
            var gc = new SkillBuffGateContext { ModifierId = "sideswipe_signature_max_thrust", TargetPlayerIndex = 0, AllowApplication = true };
            Assert(disp.CheckBuffGate(gc) && !gc.AllowApplication, "Unawakened G1Sideswipe: CheckBuffGate blocks sideswipe_signature_max_thrust");
        }

        // 8. MovieBumblebee: unawakened calibration switch is 1.50s (not 1.26s) and melee dodge grants no sig ATK
        {
            var disp = makeDisp("bumblebee_cin_dotm", "optimusprime_cin_tf");
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsRanged = true, BaseDamage = 50f, ModifiedDamage = 50f });
            Assert(Math.Abs(env.GetBuffDuration(0, "bumblebee_cin_dotm_calib_ranged_cd") - 1.50f) < 0.02f,
                "Unawakened MovieBumblebee: calibration switch uses base 1.50s");
            env.TimeMs = 2000;
            disp.NotifyDodgeEnter(0, false);
            env.LastBackdashMs[0] = 2000;
            disp.NotifyAttackStart(1, 1);
            Assert(!env.HasBuff(0, "bumblebee_cin_dotm_sig_atk"), "Unawakened MovieBumblebee: melee dodge does NOT grant Alacrity ATK");
        }

        // 9. Blitzwing: unawakened hold block 1s does NOT switch form
        {
            var disp = makeDisp("blitzwing_gs", "optimusprime_cin_tf");
            int startMode = Tftf.Skills.Bots.BlitzwingSkill.GetCurrentMode(0);
            env.TimeMs = 1000;
            disp.NotifyBlockState(0, true);
            env.TimeMs = 2500;
            disp.Tick(2500);
            Assert(Tftf.Skills.Bots.BlitzwingSkill.GetCurrentMode(0) == startMode, "Unawakened Blitzwing: hold block 1s does NOT switch form");
        }

        // 10. Cheetor / Shockwave / Soundwave: bar fill does NOT trigger signature when unawakened
        {
            var disp = makeDisp("cheetor_bw_transmetal", "optimusprime_cin_tf");
            env.Mana[0] = 0.5f; disp.Tick(1100);
            env.Mana[0] = 1.1f; disp.Tick(1300);
            Assert(!env.HasBuff(0, "cheetor_signature_feral_strike") && !env.HasBuff(1, "cheetor_feral_anti_evade"),
                "Unawakened Cheetor: bar fill does NOT trigger Feral Strike");
        }
        {
            var disp = makeDisp("shockwave_gs", "optimusprime_cin_tf");
            env.Mana[0] = 0.0f; disp.Tick(100);
            env.Rng.Enqueue(0.01f);
            env.Mana[0] = 1.1f; disp.Tick(1200);
            Assert(!env.HasBuff(0, "shockwave_sig_undo"), "Unawakened Shockwave: bar fill does NOT trigger Undo");
        }
        {
            var disp = makeDisp("soundwave_gs", "optimusprime_cin_tf");
            env.Mana[0] = 0.0f; disp.Tick(100);
            env.Mana[0] = 1.1f; disp.Tick(1200);
            Assert(!env.HasBuff(0, "soundwave_sig_sonic_shield"), "Unawakened Soundwave: bar fill does NOT trigger Sonic Shield");
        }

        // 11. Waspinator & Wheeljack: unawakened no revive / no force shield
        {
            var disp = makeDisp("waspinator_gs_deluxe", "optimusprime_cin_tf");
            env.Hp[0] = 50f;
            float dmg = disp.FilterDamage(0, 200f);
            Assert(Math.Abs(dmg - 200f) < 0.1f && !env.HasBuff(0, "waspinator_sig_revive"),
                "Unawakened Waspinator: lethal hit does NOT trigger revive");
        }
        {
            var disp = makeDisp("wheeljack_gs_mp20", "optimusprime_cin_tf");
            env.Hp[0] = 800f;
            float dmg = disp.FilterDamage(0, 100f);
            Assert(Math.Abs(dmg - 100f) < 0.1f && !env.HasBuff(0, "wheeljack_sig_force_shield"),
                "Unawakened Wheeljack: dropping below 75% HP does NOT trigger Force Shield");
        }

        // 12. Windblade: unawakened keeps passive +25% blade crit but 0% Resolution crit
        {
            var disp = makeDisp("windblade_gs", "optimusprime_cin_tf");
            env.Hp[1] = 500f; // 50% missing HP -> would be +12.5% if awakened
            float rangedCrit = disp.GetCritChanceBonus(0, 8, 0, false);
            float meleeCrit = disp.GetCritChanceBonus(0, 1, 0, false);
            Assert(Math.Abs(rangedCrit) < 0.001f && Math.Abs(meleeCrit - 0.25f) < 0.001f,
                "Unawakened Windblade: 0% Resolution crit, retains +25% passive blade crit");
        }

        // 13. Arcee, G1Optimus, Elita, Sharkticons: unawakened signatures & Sharkticon Awakening locked
        {
            var disp = makeDisp("arcee_gs_deluxe2014", "optimusprime_cin_tf");
            env.Rng.Enqueue(0.01f);
            disp.NotifySpecialState(0, 1, true);
            Assert(!env.HasBuff(0, "arcee_sig_ferocity"), "Unawakened Arcee: SP1 does NOT grant Guardian's Ferocity");
        }
        {
            var disp = makeDisp("fte_optimus_gs_t3", "optimusprime_cin_tf");
            env.ApplyBuff(1, "armor_break", 6f);
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(!env.HasBuff(1, "optimus_sig_armor_break_bleed"), "Unawakened G1Optimus: crit vs Armor Break does NOT inflict Sig bleed");
        }
        {
            var disp = makeDisp("elita_one_gs", "optimusprime_cin_tf");
            env.Hp[0] = 200f;
            disp.Tick(1200);
            Assert(!env.HasBuff(0, "elita_sig_flame_atk_50") && !env.HasBuff(0, "elita_sig_flame_armor_25"),
                "Unawakened Elita: <25% HP does NOT trigger Flame of the Resistance");
        }
        {
            var disp = makeDisp("sharkticon_gs_tech", "optimusprime_cin_tf");
            disp.Tick(1200);
            Assert(env.CountBuffs(0, "shark_tech_shield") == 0, "Unawakened Tech Sharkticon: 0 starting shields");
            var disp2 = makeDisp("sharkticon_gs_brawler", "optimusprime_cin_tf");
            env.Rng.Enqueue(0.01f);
            disp2.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsMelee = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(!env.HasBuff(0, "shark_braw_armor"), "Unawakened Brawler Sharkticon: no passive armor");
            var disp3 = makeDisp("sharkticon_gs_warrior", "optimusprime_cin_tf");
            env.Rng.Enqueue(0.01f);
            disp3.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(!env.HasBuff(1, "shark_warr_crit_bleed"), "Unawakened Warrior Sharkticon: no crit bleed");
        }
    }

    static void TestTriage20261230Batch()
    {
        // #6 Nemesis Prime: must never clone unstoppable even when opponent has unstoppable + armor_up
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "nemesisprime_gs_voyager2015";
            env.BotIds[1] = "motormaster_gs_leader";
            disp.Bridge = env;
            disp.ResetFight();

            env.ApplyBuff(1, "motormaster_sp2_unstoppable", 6.0f);
            env.ApplyBuff(1, "test_armor_up", 6.0f);
            env.Rng.Enqueue(0.01f);
            disp.NotifyBuffApplied(1, "test_armor_up");
            Assert(!env.HasBuff(0, "motormaster_sp2_unstoppable") && env.HasBuff(0, "test_armor_up"),
                "Triage #6 NemesisPrime: skips unstoppable and clones armor_up");
        }

        // #7 G1 Optimus: heavy & SP3 scale stacks by allies (TeamSize-1, cap 4); crit bleed excludes ranged & SP3; bleed scales with ATK
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "fte_optimus_gs_t3";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;

            // 1-bot team -> 0 stacks
            env.TeamSizes[0] = 1;
            disp.ResetFight();
            disp.NotifyAttackStart(0, 4);
            Assert(env.CountBuffs(0, "optimus_heavy_atk_buff") == 0, "Triage #7 G1Optimus: 1-bot team grants 0 heavy ATK stacks");

            // 3-bot team -> 2 stacks (+57.6%) on SP3
            env.TeamSizes[0] = 3;
            disp.ResetFight();
            disp.NotifySpecialState(0, 3, true);
            Assert(env.CountBuffs(0, "optimus_heavy_atk_buff") == 2, "Triage #7 G1Optimus: 3-bot team grants 2 SP3 ATK stacks");
            env.ApplyBuff(1, "armor_break", 6.0f);

            // Ranged crit must NOT apply bleed
            var rCrit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(rCrit);
            Assert(!env.HasBuff(1, "optimus_sig_armor_break_bleed"), "Triage #7 G1Optimus: ranged crit must NOT apply bleed");

            // SP3 crit must NOT apply bleed
            var sp3Crit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(sp3Crit);
            Assert(!env.HasBuff(1, "optimus_sig_armor_break_bleed"), "Triage #7 G1Optimus: SP3 crit must NOT apply bleed");

            // Melee crit with ATK buff applies bleed and scales active DOTs
            int beforeDots = env.ModifiedDotCount;
            var mCrit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsMelee = true, IsCrit = true, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(mCrit);
            Assert(env.HasBuff(1, "optimus_sig_armor_break_bleed") && env.ModifiedDotCount > beforeDots && Math.Abs(mCrit.ModifiedDamage - 157.6f) < 0.05f,
                "Triage #7 G1Optimus: melee crit applies ATK-scaled bleed (+57.6% for 3-bot team)");
        }

        // #8 Ultra Magnus: single ranged shot dispels max 1 buff (100ms throttle), SP1-SP3 implicit pierce, S2 scales by phys/energy resist
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "ultramagnus_gs_leader";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            env.ApplyBuff(1, "melee_buff", 6.0f);
            env.ApplyBuff(1, "attack_buff", 6.0f);
            env.TimeMs = 2000;
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, BaseDamage = 100f, ModifiedDamage = 100f });
            env.TimeMs = 2030;
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], IsRanged = true, BaseDamage = 100f, ModifiedDamage = 100f });
            int remBuffs = env.CountBuffs(1, "melee_buff") + env.CountBuffs(1, "attack_buff");
            Assert(remBuffs == 1, "Triage #8 UltraMagnus: single ranged burst (30ms apart) dispels at most 1 buff");

            // Implicit armor penetration on SP1, SP2, SP3 (no visible pierce buff)
            disp.NotifySpecialState(0, 1, true);
            Assert(!env.HasBuff(0, "ultramagnus_sp1_armor_pierce"), "Triage #8 UltraMagnus: SP1 pierce is implicit (no visible buff)");
            var sp3Hit = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 3, HitIndex = 0, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(sp3Hit);
            Assert(sp3Hit.ArmorPenetration >= 1.0f, "Triage #8 UltraMagnus: SP3 grants 100% implicit armor penetration");

            // S2 hit 0 scales with phys resist (+5%/stack), hit 1 scales with energy resist (+5%/stack)
            env.ApplyBuff(0, "ultramagnus_phys_resist", -1f);
            env.ApplyBuff(0, "ultramagnus_phys_resist", -1f);
            env.ApplyBuff(0, "ultramagnus_energy_resist", -1f);
            env.ApplyBuff(0, "ultramagnus_energy_resist", -1f);
            env.ApplyBuff(0, "ultramagnus_energy_resist", -1f);
            var sp2Hit0 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 0, BaseDamage = 100f, ModifiedDamage = 100f };
            var sp2Hit1 = new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, HitIndex = 1, BaseDamage = 100f, ModifiedDamage = 100f };
            disp.NotifyHitConnected(sp2Hit0);
            disp.NotifyHitConnected(sp2Hit1);
            Assert(Math.Abs(sp2Hit0.ModifiedDamage - 110f) < 0.05f && Math.Abs(sp2Hit1.ModifiedDamage - 115f) < 0.05f,
                "Triage #8 UltraMagnus: S2 hit0 +10% (2 phys) & hit1 +15% (3 energy)");
        }

        // #11 Movie Bumblebee: calibration timer resists premature OnBuffApplied override & SP2 shock scales with ATK buffs
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "bumblebee_cin_dotm";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();

            env.TimeMs = 1000;
            // Hit by ranged -> starts 1260ms switch to ranged mode
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 1, TargetIndex = 0, AttackerBotId = env.BotIds[1], TargetBotId = env.BotIds[0], IsRanged = true, BaseDamage = 50f, ModifiedDamage = 50f });
            env.TimeMs = 1500;
            // Duplicate external OnBuffApplied before 2260ms must NOT prematurely activate ranged evade
            disp.NotifyBuffApplied(0, "bumblebee_cin_dotm_calib_ranged");
            bool evadeMid;
            env.Rng.Enqueue(0.01f);
            disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evadeMid);
            Assert(!evadeMid, "Triage #11 MovieBumblebee: cannot evade before calibration switch timer finishes");

            env.TimeMs = 2300;
            bool evadeAfter;
            env.Rng.Enqueue(0.01f);
            disp.CheckEvade(new SkillEvadeContext { PlayerIndex = 0, BotId = env.BotIds[0], IsRanged = true }, out evadeAfter);
            Assert(evadeAfter, "Triage #11 MovieBumblebee: ranged evade activates after 1260ms calibration completes");

            // SP2 shock scales with knockdown ATK stacks
            env.ApplyBuff(0, "bumblebee_cin_dotm_knockdown_atk", -1f);
            env.ApplyBuff(0, "bumblebee_cin_dotm_knockdown_atk", -1f);
            int beforeDots = env.ModifiedDotCount;
            disp.NotifyHitConnected(new SkillHitContext { AttackerIndex = 0, TargetIndex = 1, AttackerBotId = env.BotIds[0], TargetBotId = env.BotIds[1], SpecialIndex = 2, IsLastHit = true, BaseDamage = 100f, ModifiedDamage = 100f });
            Assert(env.ModifiedDotCount > beforeDots, "Triage #11 MovieBumblebee: SP2 shock scales with current ATK stacks");
        }

        // #21 Optimus Primal: non-bleed DOT expiry (burn/shock) must NOT heal; bleed expiry heals 5% MaxHP
        {
            var disp = new TftfSkillDispatcher();
            var env = new MockSkillBridge();
            env.BotIds[0] = "optimusprimal_bw_mp32";
            env.BotIds[1] = "megatron_gs_leader2015";
            disp.Bridge = env;
            disp.ResetFight();
            env.Hp[0] = 600f;
            env.MaxHp[0] = 1000f;

            env.ApplyBuff(0, "dmg_burn", 4f);
            disp.NotifyBuffApplied(0, "dmg_burn");
            env.ConsumeBuff(0, "dmg_burn", 1);
            disp.Tick(2000);
            Assert(Math.Abs(env.Hp[0] - 600f) < 0.01f, "Triage #21 OptimusPrimal: burn expiry must NOT heal");

            env.ApplyBuff(0, "bleed", 4f);
            disp.NotifyBuffApplied(0, "bleed");
            env.ConsumeBuff(0, "bleed", 1);
            disp.Tick(3000);
            Assert(Math.Abs(env.Hp[0] - 650f) < 0.01f, "Triage #21 OptimusPrimal: bleed expiry heals 5% MaxHP (600 -> 650)");
        }
    }
}

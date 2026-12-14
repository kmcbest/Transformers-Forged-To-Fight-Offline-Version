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
    public List<string>[] Buffs = new List<string>[2] { new List<string>(), new List<string>() };
    public Dictionary<string, float>[] BuffDurations = new Dictionary<string, float>[2] { new Dictionary<string, float>(), new Dictionary<string, float>() };
    public int RefreshedDebuffCount = 0;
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
    public bool IsDashing(int p) { return Dashing[p]; }
    public bool IsHitReacting(int p) { return HitReacting[p]; }
    public int GetCurrentAction(int p) { return CurrentAction[p]; }
    public int GetComboLightIndex(int p) { return ComboLightIdx[p]; }
    public int GetComboMediumIndex(int p) { return ComboMediumIdx[p]; }

    public void AddMana(int p, float delta) { if (delta > 0f && PowerLockMs[p] > 0) return; Mana[p] = Math.Max(0f, Math.Min(3f, Mana[p] + delta)); }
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
            if (mask == DispelMask.All ||
                ((mask & DispelMask.Armor) != 0 && id.IndexOf("armor", StringComparison.OrdinalIgnoreCase) >= 0) ||
                ((mask & DispelMask.Melee) != 0 && (id.IndexOf("melee", StringComparison.OrdinalIgnoreCase) >= 0 || id.IndexOf("atk", StringComparison.OrdinalIgnoreCase) >= 0)))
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
    public int ModifyActiveDots(int targetIndex, float dmgMult, float remDurMult) { ModifiedDotCount++; return Buffs[targetIndex].Count; }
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

        Console.WriteLine(string.Format("\nSummary: {0} passed, {1} failed", _passed, _failed));
        Environment.Exit(_failed == 0 ? 0 : 1);
    }
}

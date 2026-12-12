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
    public List<string>[] Buffs = new List<string>[2] { new List<string>(), new List<string>() };

    public long NowMs() { return TimeMs; }
    public float RandomFloat() { return Rng.Count > 0 ? Rng.Dequeue() : 0.0f; }
    public string GetBotId(int p) { return BotIds[p]; }
    public float GetHp(int p) { return Hp[p]; }
    public float GetHpRatio(int p) { return MaxHp[p] > 0f ? Hp[p] / MaxHp[p] : 0f; }
    public float GetAttack(int p) { return Atk[p]; }
    public float GetOpponentDistance(int p) { return OppDist; }
    public long GetLastDashMs(int p) { return LastDashMs[p]; }
    public bool IsInMeleeRange(int p) { return OppDist < 4f; }
    public bool IsInCombo(int p) { return false; }
    public bool IsDashAttacking(int p) { return false; }
    public int GetComboLightIndex(int p) { return 0; }
    public int GetComboMediumIndex(int p) { return 0; }

    public void AddMana(int p, float delta) { Mana[p] += delta; }
    public void DealDamage(int p, float amount) { Hp[p] -= amount; }
    public void ApplyBuff(int p, string modId, float duration = 0f) { Buffs[p].Add(modId); }
    public bool HasBuff(int p, string modId) { return Buffs[p].Contains(modId); }
    public int CountBuffs(int p, string modId)
    {
        int c = 0;
        foreach (var b in Buffs[p]) if (b == modId) c++;
        return c;
    }
    public void ConsumeBuff(int p, string modId, int count)
    {
        int removed = 0;
        for (int i = Buffs[p].Count - 1; i >= 0 && removed < count; i--)
        {
            if (Buffs[p][i] == modId) { Buffs[p].RemoveAt(i); removed++; }
        }
    }
    public void SetUnstoppable(int p, long durationMs) { UnstopMs[p] = durationMs; }
    public void SetDashUnstoppable(int p, long durationMs) { DashUnstop[p] = durationMs > 0; }
    public bool IsDashUnstoppable(int p) { return DashUnstop[p]; }
    public void ClearDashUnstoppable(int p) { DashUnstop[p] = false; }
    public void SetRangedBoost(int p, long durationMs, float dmgBonus, float speedBonus) { RangedDmgBonus[p] = dmgBonus; }
    public void Log(string msg) { }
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

        Console.WriteLine(string.Format("\nSummary: {0} passed, {1} failed", _passed, _failed));
        Environment.Exit(_failed == 0 ? 0 : 1);
    }
}

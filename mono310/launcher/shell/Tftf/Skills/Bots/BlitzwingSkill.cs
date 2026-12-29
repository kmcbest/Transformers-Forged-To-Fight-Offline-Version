using System;

namespace Tftf.Skills.Bots
{
    // 闪电 (Blitzwing / blitzwing_gs)
    public sealed class BlitzwingSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "blitzwing"; } }
        public override string DisplayNameZh { get { return "闪电"; } }

        private readonly bool[] _active = new bool[2];
        private readonly int[] _mode = new int[2]; // 0=TANK, 1=JET
        private readonly long[] _blockStartMs = new long[2];
        private readonly bool[] _switchedThisBlock = new bool[2];
        private readonly bool[] _secondWindDone = new bool[2];
        private readonly long[] _lastDebuffBlockedMs = new long[2];
        private readonly int[] _openingArmorPending = new int[2];

        private static BlitzwingSkill _latestInstance;

        public static int GetCurrentMode(int playerIndex)
        {
            if (_latestInstance == null || playerIndex < 0 || playerIndex > 1 || !_latestInstance._active[playerIndex])
                return -1;
            return _latestInstance._mode[playerIndex];
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            _latestInstance = this;
            if (playerIndex < 0 || playerIndex >= 2) return;
            _mode[playerIndex] = 0;
            _blockStartMs[playerIndex] = 0;
            _switchedThisBlock[playerIndex] = false;
            _secondWindDone[playerIndex] = false;
            _lastDebuffBlockedMs[playerIndex] = 0;

            if (Matches(env.GetBotId(playerIndex)))
            {
                _active[playerIndex] = true;
                _openingArmorPending[playerIndex] = 2;
                env.ConsumeBuff(playerIndex, "blitzwing_jet_mode", 99);
                env.ConsumeBuff(playerIndex, "blitzwing_tank_mode", 99);
                env.ConsumeBuff(playerIndex, "blitzwing_tank_armor", 99);
                env.ConsumeBuff(playerIndex, "blitzwing_jet_crit", 99);
                env.ConsumeBuff(playerIndex, "blitzwing_sp2_attack_buff", 99);
                env.ConsumeBuff(playerIndex, "blitzwing_sw_armor", 99);
                env.ConsumeBuff(playerIndex, "blitzwing_sw_special", 99);
                if (env.GetSigLevel(playerIndex) <= 0)
                {
                    _mode[playerIndex] = (env.RandomFloat() < 0.50f) ? 0 : 1;
                    env.ApplyBuff(playerIndex, _mode[playerIndex] == 0 ? "blitzwing_tank_mode" : "blitzwing_jet_mode", -1.0f);
                }
                else
                {
                    env.ApplyBuff(playerIndex, "blitzwing_tank_mode", -1.0f);
                }
            }
            else
            {
                _active[playerIndex] = false;
                _openingArmorPending[playerIndex] = 0;
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ap >= 0 && ap < 2 && env.HasBuff(ap, "blitzwing_sp1_attack_debuff"))
                ctx.ModifiedDamage *= 0.70f;

            if (ap < 0 || ap > 1 || tp < 0 || tp > 1 || !_active[ap]) return;

            if (env.HasBuff(ap, "blitzwing_sp2_attack_buff"))
                ctx.ModifiedDamage *= 1.30f;

            bool isSp = ctx.SpecialIndex > 0 || ctx.ActionType == 16 || ctx.ActionType == 32 || ctx.ActionType == 64;
            if (isSp && env.HasBuff(ap, "blitzwing_sw_special"))
                ctx.ModifiedDamage *= 1.75f;

            if (ctx.IsBlocked) return;

            int curMode = _mode[ap];
            string clampId = curMode == 0 ? "blitzwing_clamp_tank" : "blitzwing_clamp_jet";

            if (ctx.SpecialIndex == 0 && !ctx.IsHeavy && !ctx.IsRanged)
            {
                bool isL4 = ctx.ActionType == 1 && (ctx.IsLastHit || ctx.HitIndex == 3);
                bool isM2 = ctx.ActionType == 2 && (ctx.IsLastHit || ctx.HitIndex == 1);
                if ((isL4 || isM2) && env.RandomFloat() < 0.20f)
                    env.ApplyBuff(tp, clampId, 4.0f);
            }

            if (ctx.IsHeavy && ctx.IsLastHit && env.RandomFloat() < 0.80f)
                env.ApplyBuff(tp, clampId, 4.0f);

            if ((ctx.SpecialIndex == 1 || ctx.ActionType == 16) && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, clampId, 6.0f);
                if (curMode == 1)
                    env.ApplyBuff(tp, "blitzwing_sp1_armor_break", 7.0f);
                else
                    env.ApplyBuff(tp, "blitzwing_sp1_attack_debuff", 7.0f);
            }

            if (ctx.SpecialIndex == 2 || ctx.ActionType == 32)
            {
                if (ctx.HitIndex == 0)
                {
                    if (curMode == 1) env.ApplyBuff(ap, "blitzwing_jet_crit", 7.0f);
                    else env.ApplyBuff(ap, "blitzwing_sp2_attack_buff", 7.0f);
                }
                if (ctx.IsLastHit)
                    env.ApplyBuff(tp, clampId, 8.0f);
            }

            if ((ctx.SpecialIndex == 3 || ctx.ActionType == 64) && ctx.IsLastHit)
            {
                for (int i = 0; i < 5; i++)
                    env.ApplyBuff(tp, "blitzwing_clamp_sp3", -1.0f);
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            string mid = ctx.ModifierId;
            if (mid.StartsWith("solus_rune_", StringComparison.OrdinalIgnoreCase))
            {
                int caster = 1 - ctx.TargetPlayerIndex;
                if (caster >= 0 && caster < 2 && env.GetSigLevel(caster) > 0)
                    return false;
            }
            if (mid.IndexOf("relic", StringComparison.OrdinalIgnoreCase) >= 0 ||
                mid.IndexOf("charge", StringComparison.OrdinalIgnoreCase) >= 0 ||
                mid.IndexOf("nemesisprime_dark_", StringComparison.OrdinalIgnoreCase) >= 0 ||
                mid.IndexOf("allspark", StringComparison.OrdinalIgnoreCase) >= 0 ||
                mid.IndexOf("stance", StringComparison.OrdinalIgnoreCase) >= 0 ||
                mid.IndexOf("blitzwing_", StringComparison.OrdinalIgnoreCase) >= 0)
                return false;

            long nowMs = env.NowMs();
            for (int p = 0; p < 2; p++)
            {
                if (!_active[p]) continue;
                int opp = 1 - p;

                if (ctx.TargetPlayerIndex == opp && env.IsBuffModifier(mid))
                {
                    if (env.HasBuff(opp, "blitzwing_clamp_tank"))
                    {
                        env.ConsumeBuff(opp, "blitzwing_clamp_tank", 1);
                        ctx.AllowApplication = false;
                        env.ApplyBuff(opp, "blitzwing_clamp_buff_blocked", 0f);
                        return true;
                    }
                    if (env.HasBuff(opp, "blitzwing_clamp_sp3"))
                    {
                        env.ConsumeBuff(opp, "blitzwing_clamp_sp3", 1);
                        ctx.AllowApplication = false;
                        env.ApplyBuff(opp, "blitzwing_clamp_buff_blocked", 0f);
                        return true;
                    }
                }
                else if (ctx.TargetPlayerIndex == p && env.IsDebuffModifier(mid))
                {
                    if (_lastDebuffBlockedMs[p] > 0 && nowMs >= _lastDebuffBlockedMs[p] && nowMs - _lastDebuffBlockedMs[p] < 200)
                    {
                        ctx.AllowApplication = false;
                        return true;
                    }
                    if (env.HasBuff(opp, "blitzwing_clamp_jet"))
                    {
                        env.ConsumeBuff(opp, "blitzwing_clamp_jet", 1);
                        _lastDebuffBlockedMs[p] = nowMs;
                        ctx.AllowApplication = false;
                        env.ApplyBuff(opp, "blitzwing_clamp_debuff_blocked", 0f);
                        return true;
                    }
                    if (env.HasBuff(opp, "blitzwing_clamp_sp3"))
                    {
                        env.ConsumeBuff(opp, "blitzwing_clamp_sp3", 1);
                        _lastDebuffBlockedMs[p] = nowMs;
                        ctx.AllowApplication = false;
                        env.ApplyBuff(opp, "blitzwing_clamp_debuff_blocked", 0f);
                        return true;
                    }
                }
            }
            return false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!_active[p]) continue;
                int opp = 1 - p;

                if (_openingArmorPending[p] == 2) _openingArmorPending[p] = 1;
                else if (_openingArmorPending[p] == 1)
                {
                    _openingArmorPending[p] = 0;
                    if (_mode[p] == 0 && env.RandomFloat() < 0.50f)
                        env.ApplyBuff(p, "blitzwing_tank_armor", 5.0f);
                    else if (_mode[p] == 1 && env.RandomFloat() < 0.50f)
                        env.ApplyBuff(p, "blitzwing_jet_crit", 7.0f);
                }

                if (env.GetSigLevel(p) > 0 && _blockStartMs[p] > 0 && !_switchedThisBlock[p] && nowMs - _blockStartMs[p] >= 1000)
                {
                    _switchedThisBlock[p] = true;
                    if (_mode[p] == 0)
                    {
                        _mode[p] = 1;
                        env.ConsumeBuff(p, "blitzwing_tank_mode", 99);
                        env.ApplyBuff(p, "blitzwing_jet_mode", -1.0f);
                        if (env.RandomFloat() < 0.50f) env.ApplyBuff(p, "blitzwing_jet_crit", 7.0f);
                    }
                    else
                    {
                        _mode[p] = 0;
                        env.ConsumeBuff(p, "blitzwing_jet_mode", 99);
                        env.ApplyBuff(p, "blitzwing_tank_mode", -1.0f);
                        if (env.RandomFloat() < 0.50f) env.ApplyBuff(p, "blitzwing_tank_armor", 5.0f);
                    }
                }

                float hpR = env.GetHpRatio(p);
                if (!_secondWindDone[p] && hpR > 0f && hpR <= 0.25f)
                {
                    _secondWindDone[p] = true;
                    if (_mode[p] == 0) env.ApplyBuff(p, "blitzwing_sw_armor", 8.0f);
                    else env.ApplyBuff(p, "blitzwing_sw_special", 8.0f);

                    int total = env.CountBuffs(opp, "blitzwing_clamp_tank") +
                                env.CountBuffs(opp, "blitzwing_clamp_jet") +
                                env.CountBuffs(opp, "blitzwing_clamp_sp3");
                    if (total > 0)
                    {
                        env.ConsumeBuff(opp, "blitzwing_clamp_tank", 99);
                        env.ConsumeBuff(opp, "blitzwing_clamp_jet", 99);
                        env.ConsumeBuff(opp, "blitzwing_clamp_sp3", 99);
                        env.StunPlayer(opp, 2.5f);
                    }
                }
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !_active[playerIndex]) return;
            _blockStartMs[playerIndex] = entered ? env.NowMs() : 0;
            _switchedThisBlock[playerIndex] = false;
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _blockStartMs[playerIndex] = 0;
                _switchedThisBlock[playerIndex] = false;
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            if (env.HasBuff(attackerIndex, "blitzwing_jet_crit"))
            {
                bonus += 0.30f;
                return true;
            }
            return false;
        }

        // Animator hashes matching nativehook/hook.c:
        // HeavyAttack=2579208148u -> Misc01=732291567
        // SpecialAttack01=1809527195 -> Misc02=2997661781u
        // SpecialAttack02=4073873441u -> Misc03=3316351171u
        private const int HashHeavyAttack = unchecked((int)2579208148u);
        private const int HashMisc01 = 732291567;
        private const int HashSpecial01 = 1809527195;
        private const int HashMisc02 = unchecked((int)2997661781u);
        private const int HashSpecial02 = unchecked((int)4073873441u);
        private const int HashMisc03 = unchecked((int)3316351171u);

        public override int OnOverrideAnimHash(int playerIndex, int hash, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return hash;
            if (_mode[playerIndex] != 1) return hash; // Tank mode uses default states
            if (hash == HashHeavyAttack) return HashMisc01;
            if (hash == HashSpecial01) return HashMisc02;
            if (hash == HashSpecial02) return HashMisc03;
            return hash;
        }

        public override bool OnHasRangedHeavyOverride(int playerIndex, out bool hasRangedHeavy, ISkillBridge env)
        {
            hasRangedHeavy = false;
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return false;
            hasRangedHeavy = (_mode[playerIndex] == 0); // Tank=ranged heavy, Jet=melee heavy
            return true;
        }

        public override string OnOverrideMoveName(int playerIndex, string moveName, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex] || string.IsNullOrEmpty(moveName)) return null;
            int mode = _mode[playerIndex];
            if (mode == 1)
            {
                if (moveName == "move_heavy_megatron_gs_shoot") return "move_heavy_ramjet_donut";
                if (moveName == "move_blitzwing_tank_s1") return "move_blitzwing_jet_s1";
                if (moveName == "move_blitzwing_tank_s2") return "move_blitzwing_jet_s2";
            }
            else
            {
                if (moveName == "move_heavy_ramjet_donut") return "move_heavy_megatron_gs_shoot";
                if (moveName == "move_blitzwing_jet_s1") return "move_blitzwing_tank_s1";
                if (moveName == "move_blitzwing_jet_s2") return "move_blitzwing_tank_s2";
            }
            return null;
        }
    }
}

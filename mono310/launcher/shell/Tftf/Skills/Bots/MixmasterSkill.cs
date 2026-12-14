using System;

namespace Tftf.Skills.Bots
{
    // 搅拌者 (Mixmaster ROTF / mixmaster_cin_rotf) — ported 1:1 from skill_mixmaster.c
    public sealed class MixmasterSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "mixmaster_cin_rotf"; } }
        public override string DisplayNameZh { get { return "搅拌者"; } }

        private readonly int[] _spDmgStacks = new int[2];
        private readonly int[] _critDmgStacks = new int[2];
        private readonly long[] _nextChargeMs = new long[2];
        private readonly bool[] _cdShown = new bool[2];

        private static bool TargetHasAnyDebuff(int tp, ISkillBridge env)
        {
            return env.HasBuff(tp, "acid") || env.HasBuff(tp, "burn") ||
                   env.HasBuff(tp, "bleed") || env.HasBuff(tp, "shock") ||
                   env.HasBuff(tp, "armor_break") || env.HasBuff(tp, "stun") ||
                   env.HasBuff(tp, "dmg_burn") || env.HasBuff(tp, "dmg_bleed") ||
                   env.HasBuff(tp, "dmg_shock") || env.HasBuff(tp, "gp_stun") ||
                   env.HasBuff(tp, "mixmaster_ranged_acid") || env.HasBuff(tp, "mixmaster_sp1_acid") ||
                   env.HasBuff(tp, "mixmaster_sp3_acid") || env.HasBuff(tp, "mixmaster_s2_burn") ||
                   env.HasBuff(tp, "mixmaster_s3_burn");
        }

        private void GrantNextCharge(int p, string reason, ISkillBridge env)
        {
            if (_spDmgStacks[p] < 6)
            {
                _spDmgStacks[p]++;
                env.ApplyBuff(p, "mixmaster_special_dmg_buff", -1.0f);
                env.Overlay(string.Format("[{0}] 获得特殊伤害增益 ({1}/6层 +27%)",
                    p == 0 ? "搅拌者" : "敌方搅拌者", _spDmgStacks[p]));
                env.Log(string.Format("MIXMASTER_CHARGE: P{0} +1 special_dmg ({1}/6) ({2})",
                    p, _spDmgStacks[p], reason));
            }
            else if (_critDmgStacks[p] < 6)
            {
                _critDmgStacks[p]++;
                env.ApplyBuff(p, "mixmaster_crit_dmg_buff", -1.0f);
                env.Overlay(string.Format("[{0}] 获得暴击伤害增益 ({1}/6层 +18.9%)",
                    p == 0 ? "搅拌者" : "敌方搅拌者", _critDmgStacks[p]));
                env.Log(string.Format("MIXMASTER_CHARGE: P{0} +1 crit_dmg ({1}/6) ({2})",
                    p, _critDmgStacks[p], reason));
            }
        }

        private void ConsumeAllCharges(int p, long nowMs, ISkillBridge env)
        {
            if (_spDmgStacks[p] > 0 || _critDmgStacks[p] > 0)
            {
                env.Log(string.Format("MIXMASTER_CONSUME: P{0} consumed {1} special_dmg + {2} crit_dmg",
                    p, _spDmgStacks[p], _critDmgStacks[p]));
                _spDmgStacks[p] = 0;
                _critDmgStacks[p] = 0;
                env.ConsumeBuff(p, "mixmaster_special_dmg_buff", 99);
                env.ConsumeBuff(p, "mixmaster_crit_dmg_buff", 99);
                _nextChargeMs[p] = nowMs + 5000;
                _cdShown[p] = true;
                env.ApplyBuff(p, "mixmaster_charge_cd", 5.0f);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _spDmgStacks[playerIndex] = 0;
                _critDmgStacks[playerIndex] = 0;
                _nextChargeMs[playerIndex] = 0;
                _cdShown[playerIndex] = false;
                env.ConsumeBuff(playerIndex, "mixmaster_special_dmg_buff", 99);
                env.ConsumeBuff(playerIndex, "mixmaster_crit_dmg_buff", 99);
                env.ConsumeBuff(playerIndex, "mixmaster_charge_cd", 99);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (_nextChargeMs[p] == 0)
                {
                    _nextChargeMs[p] = nowMs + 5000;
                    _cdShown[p] = true;
                    env.ApplyBuff(p, "mixmaster_charge_cd", 5.0f);
                    continue;
                }

                bool needMore = (_spDmgStacks[p] < 6 || _critDmgStacks[p] < 6);
                if (needMore && nowMs >= _nextChargeMs[p])
                {
                    env.ConsumeBuff(p, "mixmaster_charge_cd", 99);
                    GrantNextCharge(p, "5s_timer", env);
                    if (_spDmgStacks[p] < 6 || _critDmgStacks[p] < 6)
                    {
                        _nextChargeMs[p] = nowMs + 5000;
                        _cdShown[p] = true;
                        env.ApplyBuff(p, "mixmaster_charge_cd", 5.0f);
                    }
                    else
                    {
                        _cdShown[p] = false;
                    }
                }
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            int opp = 1 - attackerIndex;
            if (TargetHasAnyDebuff(opp, env))
            {
                bonus += 0.50f;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            // 1. 搅拌者作为攻击方
            if (ctx.AttackerIndex >= 0 && ctx.AttackerIndex < 2 && Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                if (tp >= 0 && tp < 2 && TargetHasAnyDebuff(tp, env) && !env.HasBuff(ap, "mixmaster_debuff_crit_rate"))
                {
                    env.ApplyBuff(ap, "mixmaster_debuff_crit_rate", 4.0f);
                }

                // 暴击伤害增益: +18.9% / 层
                if (ctx.IsCrit && _critDmgStacks[ap] > 0)
                {
                    ctx.ModifiedDamage *= (1.0f + 0.189f * (float)_critDmgStacks[ap]);
                }

                // 特殊伤害增益: +27% / 层
                if (ctx.SpecialIndex >= 1 && _spDmgStacks[ap] > 0)
                {
                    ctx.ModifiedDamage *= (1.0f + 0.27f * (float)_spDmgStacks[ap]);
                }

                // 所有特殊技最后一击命中后消耗全部特殊伤害与暴击伤害增益
                if (ctx.SpecialIndex >= 1 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    ConsumeAllCharges(ap, nowMs, env);
                }
            }

            // 2. 搅拌者作为防御方: 觉醒技 震荡格挡
            if (ctx.TargetIndex >= 0 && ctx.TargetIndex < 2 && Matches(ctx.TargetBotId) && ctx.IsBlocked)
            {
                int tp = ctx.TargetIndex;
                int ap = ctx.AttackerIndex;

                // a) 格挡物理攻击伤害减少: 最多 40% * (1 - 当前生命比例)
                if (!ctx.IsRanged)
                {
                    float hpR = env.GetHpRatio(tp);
                    if (hpR < 0.0f) hpR = 0.0f;
                    if (hpR > 1.0f) hpR = 1.0f;
                    float dr = (1.0f - hpR) * 0.40f;
                    if (dr > 0.0f)
                    {
                        ctx.ModifiedDamage *= (1.0f - dr);
                    }

                    // b) 适时格挡 (<= 380ms) 招架基本近战攻击: 不眩晕，反伤 40% ATK + 获 1 层蓄能增益
                    if (ctx.SpecialIndex == 0 && ap >= 0 && ap < 2)
                    {
                        long blockStart = env.GetBlockEnterMs(tp);
                        long heldMs = (blockStart > 0 && nowMs >= blockStart) ? (nowMs - blockStart) : 999999;
                        if (blockStart > 0 && heldMs <= 380)
                        {
                            float counterDmg = env.GetAttack(tp) * 0.40f;
                            ctx.ModifiedDamage = 0.0f;
                            env.DealDamage(ap, counterDmg);
                            GrantNextCharge(tp, "concussive_parry", env);
                            env.Overlay(string.Format("[{0}] 震荡招架！反弹 {1:0} 伤害并获蓄能！",
                                tp == 0 ? "搅拌者" : "敌方搅拌者", counterDmg));
                            env.Log(string.Format("MIXMASTER_PARRY: P{0} parried P{1} basic melee (held={2}ms) -> {3:0.0} dmg + buff",
                                tp, ap, heldMs, counterDmg));
                        }
                    }
                }
            }
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;

            // 远程酸液仅第 1 击与第 2 击判定
            if (ctx.ModifierId.IndexOf("mixmaster_ranged_acid", StringComparison.Ordinal) >= 0)
            {
                if (ctx.LastHitIndex > 1)
                {
                    rollResult = false;
                    return true;
                }
            }

            if (ctx.ModifierId.IndexOf("mixmaster_s2_burn", StringComparison.Ordinal) >= 0 ||
                ctx.ModifierId.IndexOf("mixmaster_s3_burn", StringComparison.Ordinal) >= 0 ||
                ctx.ModifierId.IndexOf("mixmaster_sp1_acid", StringComparison.Ordinal) >= 0 ||
                ctx.ModifierId.IndexOf("mixmaster_sp3_acid", StringComparison.Ordinal) >= 0)
            {
                if (!ctx.CurrentHitIsLast)
                {
                    rollResult = false;
                    return true;
                }
            }

            return false;
        }
    }
}

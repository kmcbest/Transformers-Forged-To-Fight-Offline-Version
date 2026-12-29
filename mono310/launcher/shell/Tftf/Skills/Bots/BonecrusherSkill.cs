using System;

namespace Tftf.Skills.Bots
{
    // 碎骨魔 (Bonecrusher ROTF) — ported 1:1 from skill_bonecrusher.c
    public sealed class BonecrusherSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "bonecrusher_cin_rotf"; } }
        public override string DisplayNameZh { get { return "碎骨魔"; } }

        private static int CountOppBleeds(int opp, ISkillBridge env)
        {
            int c = env.CountBuffs(opp, "bleed");
            if (c > 0) return c;
            return env.CountBuffs(opp, "dmg_bleed") +
                   env.CountBuffs(opp, "bonecrusher_struck_crit_bleed") +
                   env.CountBuffs(opp, "bonecrusher_heavy_bleed") +
                   env.CountBuffs(opp, "bonecrusher_sp1_bleed") +
                   env.CountBuffs(opp, "bonecrusher_sp2_bleed") +
                   env.CountBuffs(opp, "bonecrusher_sp3_bleed");
        }

        private static void InflictBleedStack(int ap, int tp, string modId, float durSec, ISkillBridge env)
        {
            env.ApplyBuff(tp, modId, durSec);
            // 同步施加觉醒技纯粹仇恨 (自身 2 增益 + 对手 2 减益) 与被动规避克制 (E92A)，倒计时严格同该层流血
            if (env.GetSigLevel(ap) > 0)
            {
                env.ApplyBuff(ap, "bonecrusher_hate_atk_buff", durSec);
                env.ApplyBuff(ap, "bonecrusher_hate_pwr_buff", durSec);
                env.ApplyBuff(tp, "bonecrusher_hate_atk_debuff", durSec);
                env.ApplyBuff(tp, "bonecrusher_hate_pwr_debuff", durSec);
            }
            env.ApplyBuff(tp, "bonecrusher_anti_evade", durSec);
        }

        private static void TrimExcess(int ownerP, string modId, int targetMax, ISkillBridge env)
        {
            int cur = env.CountBuffs(ownerP, modId);
            if (cur > targetMax)
            {
                env.ConsumeBuff(ownerP, modId, cur - targetMax);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                int opp = 1 - p;
                // 若敌方流血被提前净化/缩短而消失，同步裁去多余仇恨与规避克制层数
                int bleeds = CountOppBleeds(opp, env);
                TrimExcess(p, "bonecrusher_hate_atk_buff", bleeds, env);
                TrimExcess(p, "bonecrusher_hate_pwr_buff", bleeds, env);
                TrimExcess(opp, "bonecrusher_hate_atk_debuff", bleeds, env);
                TrimExcess(opp, "bonecrusher_hate_pwr_debuff", bleeds, env);
                TrimExcess(opp, "bonecrusher_anti_evade", bleeds, env);
            }
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex > 1 || !entered) return;
            int bcP = 1 - opponentIndex;
            if (!Matches(env.GetBotId(bcP))) return;

            env.ApplyBuff(bcP, "bonecrusher_sp_crit_buff", 8.0f);
            env.Overlay(string.Format("[{0}] 仇恨蓄势！重击与特技暴击率 +22% (8秒)！",
                bcP == 0 ? "碎骨魔" : "敌方碎骨魔"));
            env.Log(string.Format("BONECRUSHER_SP_CRIT: Opponent P{0} cast SP -> P{1} gained +22% heavy/SP crit buff (8s)",
                opponentIndex, bcP));
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            bool isHeavyOrSp = (atkLevel == 4 || atkLevel == 16 || atkLevel == 32 || atkLevel == 64 ||
                                atkLevel >= 0x100 ||
                                env.IsHeavyAttacking(attackerIndex) ||
                                env.IsSpecialAttacking(attackerIndex));
            if (!isHeavyOrSp) return false;

            int stacks = env.CountBuffs(attackerIndex, "bonecrusher_sp_crit_buff");
            if (stacks > 0)
            {
                bonus += 0.22f * (float)stacks;
                return true;
            }
            return false;
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || ctx == null) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            int tp = ctx.PlayerIndex;
            if (tp < 0 || tp > 1) return false;

            int aeStacks = env.CountBuffs(tp, "bonecrusher_anti_evade");
            if (aeStacks <= 0) aeStacks = CountOppBleeds(tp, env);
            if (aeStacks <= 0) return false;

            float red = 0.25f * (float)aeStacks;
            if (red >= 1.0f || env.RandomFloat() < red)
            {
                env.Log(string.Format("BONECRUSHER_ANTI_EVADE: P{0} reduced P{1} evade by {2:F0}% -> suppressed evade",
                    attackerIndex, tp, red * 100.0f));
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 0. 纯粹的仇恨: 显式乘算 attack_buff (+16%/层) 与 attack_debuff (-16%/层, 最低10%)
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId))
            {
                int hateAtkBuffs = env.CountBuffs(ap, "bonecrusher_hate_atk_buff");
                if (hateAtkBuffs > 0)
                {
                    ctx.ModifiedDamage *= (1.0f + 0.16f * (float)hateAtkBuffs);
                }
            }
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId) && ap >= 0 && ap < 2)
            {
                int hateAtkDebuffs = env.CountBuffs(ap, "bonecrusher_hate_atk_debuff");
                if (hateAtkDebuffs > 0)
                {
                    float scale = Math.Max(0.10f, 1.0f - 0.16f * (float)hateAtkDebuffs);
                    ctx.ModifiedDamage *= scale;
                }
            }

            // 1. 碎骨魔作为受击方：受到近战暴击时 90% 概率反噬对手 7s 89.6% ATK 流血
            if (tp >= 0 && tp < 2 && ap >= 0 && ap < 2 && Matches(ctx.TargetBotId))
            {
                if (!ctx.IsBlocked && ctx.IsCrit && !ctx.IsRanged)
                {
                    float roll = env.RandomFloat();
                    if (roll < 0.90f)
                    {
                        InflictBleedStack(tp, ap, "bonecrusher_struck_crit_bleed", 7.0f, env);
                        env.Log(string.Format("ROLL_DICE_PASS: [碎骨魔] 被动流血 PASS! (mod=bonecrusher_struck_crit_bleed, opp=P{0})", ap));
                        env.Overlay(string.Format("[{0}] 受暴击反噬流血！(90%)", tp == 0 ? "碎骨魔" : "敌方碎骨魔"));
                    }
                    else
                    {
                        env.Log(string.Format("ROLL_DICE_FAIL: [碎骨魔] 被动流血 FAIL (Roll: {0:F1}% >= 90.0%)", roll * 100.0f));
                    }
                }
            }

            // 2. 碎骨魔作为攻击方：重击与特技命中触发流血 (仅真实非格挡/非落空/非无敌命中，同步纯粹仇恨与规避克制)
            uint nonConnectMask = HitResultFlagBits.Missed | HitResultFlagBits.Blocked | HitResultFlagBits.Evaded |
                                  HitResultFlagBits.Avoided | HitResultFlagBits.Invulnerable |
                                  HitResultFlagBits.Cancelled | HitResultFlagBits.Reflected;
            if (ap >= 0 && ap < 2 && tp >= 0 && tp < 2 && Matches(ctx.AttackerBotId) &&
                !ctx.IsBlocked && (ctx.HitFlags & nonConnectMask) == 0)
            {
                if (ctx.IsHeavy)
                {
                    float roll = env.RandomFloat();
                    if (roll < 0.70f)
                    {
                        InflictBleedStack(ap, tp, "bonecrusher_heavy_bleed", 5.6f, env);
                        env.Log("ROLL_DICE_PASS: [碎骨魔] 重击流血 PASS! (mod=bonecrusher_heavy_bleed)");
                        env.Overlay(string.Format("[{0}] 重击触发流血！(70%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔"));
                    }
                    else
                    {
                        env.Log(string.Format("ROLL_DICE_FAIL: [碎骨魔] 重击流血 FAIL (Roll: {0:F1}% >= 70.0%)", roll * 100.0f));
                    }
                }
                else if (ctx.SpecialIndex == 1)
                {
                    float roll = env.RandomFloat();
                    if (roll < 0.90f)
                    {
                        InflictBleedStack(ap, tp, "bonecrusher_sp1_bleed", 2.0f, env);
                        env.Log("ROLL_DICE_PASS: [碎骨魔] SP1 流血 PASS! (mod=bonecrusher_sp1_bleed)");
                        env.Overlay(string.Format("[{0}] SP1 触发蝎尾流血！(90%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔"));
                    }
                    else
                    {
                        env.Log(string.Format("ROLL_DICE_FAIL: [碎骨魔] SP1 流血 FAIL (Roll: {0:F1}% >= 90.0%)", roll * 100.0f));
                    }
                }
                else if (ctx.SpecialIndex == 2)
                {
                    float roll = env.RandomFloat();
                    if (roll < 0.71f)
                    {
                        InflictBleedStack(ap, tp, "bonecrusher_sp2_bleed", 7.0f, env);
                        env.Log("ROLL_DICE_PASS: [碎骨魔] SP2 流血 PASS! (mod=bonecrusher_sp2_bleed)");
                        env.Overlay(string.Format("[{0}] SP2 触发强效流血！(71%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔"));
                    }
                    else
                    {
                        env.Log(string.Format("ROLL_DICE_FAIL: [碎骨魔] SP2 流血 FAIL (Roll: {0:F1}% >= 71.0%)", roll * 100.0f));
                    }
                }
                else if (ctx.SpecialIndex == 3)
                {
                    float roll = env.RandomFloat();
                    if (roll < 0.45f)
                    {
                        InflictBleedStack(ap, tp, "bonecrusher_sp3_bleed", 18.0f, env);
                        env.Log("ROLL_DICE_PASS: [碎骨魔] SP3 仇恨风暴流血 PASS! (mod=bonecrusher_sp3_bleed)");
                        env.Overlay(string.Format("[{0}] SP3 仇恨风暴流血！(45%)", ap == 0 ? "碎骨魔" : "敌方碎骨魔"));
                    }
                    else
                    {
                        env.Log(string.Format("ROLL_DICE_FAIL: [碎骨魔] SP3 流血 FAIL (Roll: {0:F1}% >= 45.0%)", roll * 100.0f));
                    }
                }
            }
        }
    }
}

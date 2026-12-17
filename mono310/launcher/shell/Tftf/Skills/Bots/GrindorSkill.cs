using System;

namespace Tftf.Skills.Bots
{
    // 碾碎器 (Grindor ROTF / grindor_cin_rotf) — ported 1:1 from skill_grindor.c
    public sealed class GrindorSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "grindor_cin_rotf"; } }
        public override string DisplayNameZh { get { return "碾碎器"; } }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            if (atkLevel == 64 && isLastHit)
            {
                bonus += 0.50f;
                env.Log("GRINDOR_SP3: P" + attackerIndex + " last hit +50% crit chance");
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 1. 碾碎器作为受击方
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
            {
                // 天然 +17% 常驻护甲（不可被破甲移除，无图标）
                float preNat = ctx.ModifiedDamage;
                ctx.ModifiedDamage *= (1.0f - 0.17f);
                env.Log(string.Format("GRINDOR_NAT_ARMOR: P{0} natural -17% dmg ({1:0.0} -> {2:0.0})",
                    tp, preNat, ctx.ModifiedDamage));

                // 受击被动：8% 护甲增益 (41%, 6s)，11% 对手暴击率减益 (-40%, 8s)
                bool gotArm = false;
                bool gotCritDeb = false;
                if (env.RandomFloat() < 0.08f)
                {
                    env.ApplyBuff(tp, "grindor_hit_armor", 6.0f);
                    gotArm = true;
                }
                if (ap >= 0 && ap < 2 && env.RandomFloat() < 0.11f)
                {
                    env.ApplyBuff(ap, "grindor_struck_crit_debuff", 8.0f);
                    gotCritDeb = true;
                }
                if (gotArm || gotCritDeb)
                {
                    env.Log(string.Format("GRINDOR_PASSIVE: P{0} struck -> armor_41={1} crit_debuff_40={2}",
                        tp, gotArm ? 1 : 0, gotCritDeb ? 1 : 0));
                }
            }

            // 2. 碾碎器作为攻击方
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && tp >= 0 && tp < 2)
            {
                float oppManaRatio = env.GetMana(tp) / 3.0f;
                if (oppManaRatio < 0.0f) oppManaRatio = 0.0f;
                if (oppManaRatio > 1.0f) oppManaRatio = 1.0f;

                // 觉醒 贯穿：所有近战攻击（含 SP1/SP2/SP3 第 1 击）提升 110% * 敌方能量比例
                bool isPerforateHit = ctx.IsMelee ||
                                    (ctx.SpecialIndex == 0 && !ctx.IsRanged) ||
                                    (ctx.SpecialIndex >= 1 && ctx.HitIndex == 0);
                if (isPerforateHit && oppManaRatio > 0.0f)
                {
                    float perfBonus = 1.10f * oppManaRatio;
                    ctx.ModifiedDamage *= (1.0f + perfBonus);
                    env.Log(string.Format("GRINDOR_PERFORATE: P{0} opp_mana={1:0}% -> melee/sp_hit0 +{2:0.0}% dmg",
                        ap, oppManaRatio * 100.0f, perfBonus * 100.0f));
                }

                // SP2 增伤：依据对手当前能量最高 +40%
                if (ctx.SpecialIndex == 2 && oppManaRatio > 0.0f)
                {
                    float sp2Bonus = 0.40f * oppManaRatio;
                    ctx.ModifiedDamage *= (1.0f + sp2Bonus);
                    env.Log(string.Format("GRINDOR_SP2_DMG: P{0} opp_mana={1:0}% -> SP2 +{2:0.0}% dmg",
                        ap, oppManaRatio * 100.0f, sp2Bonus * 100.0f));
                }

                // 格挡精通削弱：对手每层碾碎器暴击率减益降低 15% 格挡精通 (默认 50%)
                if (ctx.IsBlocked)
                {
                    int critDebuffs = env.CountBuffs(tp, "grindor_struck_crit_debuff") +
                                      env.CountBuffs(tp, "grindor_sp1_crit_debuff") +
                                      env.CountBuffs(tp, "grindor_sp3_crit_debuff");
                    if (critDebuffs > 0)
                    {
                        float effBp = 0.50f - 0.15f * (float)critDebuffs;
                        if (effBp < 0.0f) effBp = 0.0f;
                        float bpScale = (1.0f - effBp) / 0.50f;
                        ctx.ModifiedDamage *= bpScale;
                        env.Log(string.Format("GRINDOR_BLOCK_PROF: P{0} vs blocking P{1} (crit_debuffs={2}) -> eff_bp={3:0}% dmg x{4:0.00}",
                            ap, tp, critDebuffs, effBp * 100.0f, bpScale));
                    }
                }

                // 非格挡触发：重击暴击燃烧 / SP1 / SP2 / SP3
                if (!ctx.IsBlocked)
                {
                    if (ctx.IsHeavy && ctx.IsCrit)
                    {
                        env.ApplyBuff(tp, "grindor_heavy_crit_burn", 6.0f);
                        env.Log("GRINDOR_HEAVY_BURN: P" + ap + " Heavy crit inflicted 6.0s 80% burn on P" + tp);
                    }
                    else if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
                    {
                        env.ApplyBuff(tp, "grindor_sp1_crit_debuff", 8.0f);
                        bool locked2 = false;
                        bool locked3 = false;
                        if (env.RandomFloat() < 0.35f)
                        {
                            env.ApplyBuff(tp, "grindor_sp1_disable_sp2", 6.0f);
                            locked2 = true;
                        }
                        if (env.RandomFloat() < 0.75f)
                        {
                            env.ApplyBuff(tp, "grindor_sp1_disable_sp3", 6.0f);
                            locked3 = true;
                        }
                        if (locked2 || locked3)
                        {
                            string lockText = locked2 ? (locked3 ? "SP2+SP3" : "SP2") : "SP3";
                            env.Overlay(string.Format("[{0}] 战术封锁！对手 {1} 锁定6秒！",
                                ap == 0 ? "碾碎器" : "敌方碾碎器", lockText));
                        }
                        env.Log(string.Format("GRINDOR_SP1: P{0} crit_debuff(8s) lock_sp2={1} lock_sp3={2} on P{3}",
                            ap, locked2 ? 1 : 0, locked3 ? 1 : 0, tp));
                    }
                    else if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                    {
                        if (env.RandomFloat() < 0.50f)
                        {
                            env.ApplyBuff(tp, "grindor_sp2_disable_sp3", 6.0f);
                            env.ApplyBuff(tp, "gp_disable_sp3_silent", 6.0f);
                            env.Overlay(string.Format("[{0}] 战术封锁！对手 SP3 锁定6秒！",
                                ap == 0 ? "碾碎器" : "敌方碾碎器"));
                            env.Log("GRINDOR_SP2: P" + ap + " locked P" + tp + " SP3 for 6.0s");
                        }
                    }
                    else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                    {
                        env.ApplyBuff(tp, "grindor_sp3_disable_sp2", 10.0f);
                        env.ApplyBuff(tp, "grindor_sp2_disable_sp3", 10.0f);
                        env.ApplyBuff(tp, "gp_disable_sp3_silent", 10.0f);
                        env.ApplyBuff(tp, "grindor_sp3_crit_debuff", -1.0f);
                        if (ctx.IsCrit)
                        {
                            env.ApplyBuff(tp, "grindor_sp3_crit_burn", 6.0f);
                        }
                        env.Overlay(string.Format("[{0}] 战术封锁！对手 SP2+SP3 锁定10秒！",
                            ap == 0 ? "碾碎器" : "敌方碾碎器"));
                        env.Log(string.Format("GRINDOR_SP3: P{0} locked P{1} SP2+SP3(10s) + perm crit_debuff(crit={2})",
                            ap, tp, ctx.IsCrit ? 1 : 0));
                    }
                }
            }
        }
    }
}

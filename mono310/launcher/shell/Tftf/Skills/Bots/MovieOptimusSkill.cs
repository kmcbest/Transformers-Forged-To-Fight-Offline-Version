using System;

namespace Tftf.Skills.Bots
{
    // 电影擎天柱 (Optimus Prime MV1 / optimusprime_cin_tf) — ported 1:1 from skill_optimus_mv.c
    public sealed class MovieOptimusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "optimusprime_cin_tf"; } }
        public override string DisplayNameZh { get { return "电影擎天柱"; } }

        private readonly bool[] _sigUsed = new bool[2];
        private readonly long[] _purifyPendingMs = new long[2];

        private static int CountBleeds(int p, ISkillBridge env)
        {
            int c = env.CountBuffs(p, "bleed");
            if (c == 0) c = env.CountBuffs(p, "dmg_bleed");
            return c;
        }

        private void CheckExcessBleed(int p, ISkillBridge env)
        {
            int bleedCnt = CountBleeds(p, env);
            if (bleedCnt > 1)
            {
                int toPurify = bleedCnt - 1;
                if (env.CountBuffs(p, "bleed") > 0)
                    env.ConsumeBuff(p, "bleed", toPurify);
                else
                    env.ConsumeBuff(p, "dmg_bleed", toPurify);
                env.AddMana(p, 0.30f * (float)toPurify);
                env.ApplyBuff(p, "optimusprime_cin_tf_purify", 1.5f);
                env.Overlay(string.Format("[{0}] 意志力净化{1}层流血，转化能量 +{2}%！",
                    p == 0 ? "电影擎天柱" : "敌方擎天柱", toPurify, toPurify * 10));
                env.Log(string.Format("OPT_MV_WILLPOWER: P{0} purified {1} excess bleed -> +{2:0}% max mana",
                    p, toPurify, 10.0f * (float)toPurify));
                _purifyPendingMs[p] = 0;
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _sigUsed[playerIndex] = false;
                _purifyPendingMs[playerIndex] = 0;
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;

            if (modId.IndexOf("bleed", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                if (CountBleeds(targetPlayerIndex, env) > 1)
                {
                    long nowMs = env.NowMs();
                    _purifyPendingMs[targetPlayerIndex] = nowMs > 0 ? nowMs : 1;
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (_purifyPendingMs[p] > 0 && nowMs >= _purifyPendingMs[p])
                    CheckExcessBleed(p, env);

                if (!_sigUsed[p] && env.GetSigLevel(p) > 0)
                {
                    float hpR = env.GetHpRatio(p);
                    if (hpR > 0.0f && hpR < 0.20f)
                    {
                        _sigUsed[p] = true;
                        env.ApplyBuff(p, "optimusprime_cin_tf_sig_armor", 7.0f);
                        for (int k = 0; k < 3; k++)
                            env.ApplyBuff(p, "optimusprime_cin_tf_sig_melee", 7.0f);
                        env.Overlay(string.Format("[{0}] 我会带上你们！(护甲+90% & 3层近战+44.4%)",
                            p == 0 ? "电影擎天柱" : "敌方擎天柱"));
                        env.Log(string.Format("OPT_MV_SIG: P{0} HP {1:0.0}% < 20% triggered sig armor(90%) + 3x melee(44.4%) for 7s",
                            p, hpR * 100.0f));
                    }
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (spLevel == 1)
            {
                if (entered)
                {
                    if (env.GetHpRatio(playerIndex) < 0.999f)
                        env.ApplyBuff(playerIndex, "optimusprime_cin_tf_sp1_dmg_boost", 5.0f);
                }
                else
                {
                    env.ConsumeBuff(playerIndex, "optimusprime_cin_tf_sp1_dmg_boost", 1);
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ap < 0 || ap >= 2 || !Matches(ctx.AttackerBotId)) return;

            // 1. 近战攻击加成 (被动近战 +60% + 觉醒 +44.4% * 层数)
            // 普攻(L/M/Heavy)与全部特殊技(SP1/SP2/SP3)的近战打击均覆盖 (!ctx.IsRanged)
            if (!ctx.IsRanged)
            {
                float bonus = 0.0f;
                if (env.HasBuff(ap, "optimusprime_cin_tf_melee_buff"))
                    bonus += 0.60f;
                int sigStacks = env.CountBuffs(ap, "optimusprime_cin_tf_sig_melee");
                if (sigStacks > 0)
                    bonus += 0.444f * (float)sigStacks;
                if (bonus > 0.0f)
                {
                    float beforeDmg = ctx.ModifiedDamage;
                    ctx.ModifiedDamage *= (1.0f + bonus);
                    env.Log(string.Format("OPT_MV_MELEE_BONUS: P{0} sp={1} bonus=+{2:0.0}% (sig={3}) dmg={4:0.0}->{5:0.0}",
                        ap, ctx.SpecialIndex, bonus * 100.0f, sigStacks, beforeDmg, ctx.ModifiedDamage));
                }
            }

            // 2. SP1 伤害增益：已损生命值越多伤害越高，最高 +150%
            if (ctx.SpecialIndex == 1)
            {
                float hpR = env.GetHpRatio(ap);
                if (hpR < 0.0f) hpR = 0.0f;
                if (hpR > 1.0f) hpR = 1.0f;
                float sp1Bonus = (1.0f - hpR) * 1.50f;
                if (sp1Bonus > 0.0f)
                {
                    ctx.ModifiedDamage *= (1.0f + sp1Bonus);
                    env.Log(string.Format("OPT_MV_SP1: P{0} lost {1:0.0}% HP -> SP1 bonus +{2:0.0}%",
                        ap, (1.0f - hpR) * 100.0f, sp1Bonus * 100.0f));
                }
            }

            // 3. 所有非格挡攻击命中 10% 概率获得/刷新 1 层近战增益 (+60%, 4s)
            if (!ctx.IsBlocked && env.RandomFloat() < 0.10f)
            {
                env.ConsumeBuff(ap, "optimusprime_cin_tf_melee_buff", 1);
                env.ApplyBuff(ap, "optimusprime_cin_tf_melee_buff", 4.0f);
                env.Log("OPT_MV_MELEE_BUFF: P" + ap + " gained/refreshed +60% melee buff (4.0s)");
            }

            // 4. 意志力回血：若身上存在流血，将造成伤害的 35% 转化为自身生命
            int bleedCnt = CountBleeds(ap, env);
            if (bleedCnt > 0 && ctx.ModifiedDamage > 0.0f)
            {
                float healAmt = ctx.ModifiedDamage * 0.35f;
                env.Heal(ap, healAmt);
                env.Log(string.Format("OPT_MV_WILLPOWER: P{0} healed {1:0.0} (35% of {2:0.0} dmg) while bleeding",
                    ap, healAmt, ctx.ModifiedDamage));
                if (bleedCnt > 1)
                    CheckExcessBleed(ap, env);
            }

            // 5. SP 流血触发 (未格挡生效)
            if (!ctx.IsBlocked && tp >= 0 && tp < 2)
            {
                if (ctx.SpecialIndex == 1 && env.RandomFloat() < 0.60f)
                    env.ApplyBuff(tp, "optimusprime_cin_tf_sp1_bleed", 4.0f);
                else if (ctx.SpecialIndex == 2 && ctx.HitIndex < 2 && env.RandomFloat() < 0.90f)
                    env.ApplyBuff(tp, "optimusprime_cin_tf_sp2_bleed", 4.0f);
                else if (ctx.SpecialIndex == 3 && env.RandomFloat() < 0.60f)
                    env.ApplyBuff(tp, "optimusprime_cin_tf_sp3_bleed", 4.0f);
            }
        }
    }
}

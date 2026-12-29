using System;

namespace Tftf.Skills.Bots
{
    // 反冲 (Kickback / kickback_gs_kabam)
    public sealed class KickbackSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "kickback"; } }
        public override string DisplayNameZh { get { return "反冲"; } }

        private readonly long[] _tcogEndMs = new long[2];
        private readonly long[] _dashEvadeEndMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _tcogEndMs[playerIndex] = 0;
            _dashEvadeEndMs[playerIndex] = 0;
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (actionType != 4 && actionType != 0x100) return;

            if (Matches(env.GetBotId(playerIndex)))
            {
                string[] cleanseIds = new string[] { "shock", "power_leak", "power_lock", "power_drain" };
                int cleansed = 0;
                for (int i = 0; i < cleanseIds.Length; i++)
                {
                    int cnt = env.CountBuffs(playerIndex, cleanseIds[i]);
                    if (cnt > 0)
                    {
                        cleansed += cnt;
                        env.ConsumeBuff(playerIndex, cleanseIds[i], 99);
                    }
                }
                if (cleansed > 0)
                {
                    int stacks = Math.Min(5, cleansed);
                    for (int i = 0; i < stacks; i++)
                        env.ApplyBuff(playerIndex, "kickback_heavy_power_gain", 2.0f);
                    env.AddMana(playerIndex, 0.09f * stacks);
                }
            }
        }

        public override void OnOpponentAttackStart(int opponentIndex, int actionType, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2) return;
            if (actionType != 4 && actionType != 0x100) return;
            if (env.HasBuff(opponentIndex, "kickback_tcog_disrupt"))
            {
                env.ConsumeBuff(opponentIndex, "kickback_tcog_disrupt", 1);
                env.StunPlayer(opponentIndex, 2.0f);
                env.Log("KICKBACK_TCOG_STUN: P" + opponentIndex + " stunned 2.0s");
            }
        }

        private static int CountPowerLeak(int p, ISkillBridge env)
        {
            int c = env.CountBuffs(p, "power_leak");
            return c > 0 ? c : env.CountBuffs(p, "kickback_crit_power_leak");
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            if (ctx.IsBlocked) return;
            long nowMs = env.NowMs();
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ctx.IsCrit)
            {
                int curLeak = CountPowerLeak(tp, env);
                if (curLeak < 5)
                    env.ApplyBuff(tp, "kickback_crit_power_leak", 10.0f);
            }

            bool isL4 = (ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex == 3));
            bool isM2 = (ctx.ActionType == 2 && (env.GetComboMediumIndex(ap) >= 2 ||
                         (env.GetComboMediumIndex(ap) >= 1 && env.NowMs() - env.GetLastDashMs(ap) <= 1500)) && ctx.HitIndex == 0);
            if (!ctx.IsRanged && ctx.SpecialIndex == 0 && !ctx.IsHeavy && (isL4 || isM2))
                env.ApplyBuff(ap, "kickback_crit_rate", 0.5f);

            if (!ctx.IsRanged && ctx.SpecialIndex == 0 && CountPowerLeak(tp, env) > 0)
            {
                if (!env.HasBuff(ap, "kickback_power_rate"))
                    env.ApplyBuff(ap, "kickback_power_rate", 1.5f);
            }

            if (ctx.IsHeavy)
            {
                int dispelled = 0;
                bool oppIsMegatronus = env.GetBotId(tp).IndexOf("megatronus", StringComparison.OrdinalIgnoreCase) >= 0;
                if (!oppIsMegatronus)
                {
                    int pg = env.CountBuffs(tp, "power_gain");
                    if (pg > 0) { dispelled += pg; env.ConsumeBuff(tp, "power_gain", 99); }
                    int pr = env.CountBuffs(tp, "power_rate");
                    if (pr > 0) { dispelled += pr; env.ConsumeBuff(tp, "power_rate", 99); }
                }
                if (dispelled > 0)
                {
                    int stacks = Math.Min(5, dispelled);
                    for (int i = 0; i < stacks; i++)
                        env.ApplyBuff(ap, "kickback_heavy_power_gain", 2.0f);
                    env.AddMana(ap, 0.09f * stacks);
                }

                if (env.GetSigLevel(ap) > 0 && env.RandomFloat() < 0.80f)
                {
                    _tcogEndMs[tp] = nowMs + 10000;
                    env.ApplyBuff(tp, "kickback_tcog_disrupt", 10.0f);
                }
            }

            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                int leakCount = CountPowerLeak(tp, env);
                for (int i = 0; i < leakCount && i < 5; i++)
                    env.ApplyBuff(tp, "kickback_sp1_shock", 5.0f);
            }

            if (ctx.SpecialIndex == 2)
            {
                if (!env.HasBuff(ap, "kickback_sp2_crit_buff"))
                    env.ApplyBuff(ap, "kickback_sp2_crit_buff", 8.0f);
                if (ctx.HitIndex >= 2 && ctx.IsCrit)
                    env.ApplyBuff(tp, "kickback_sp2_bleed", 7.0f);
            }

            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                int leakCount = CountPowerLeak(tp, env);
                if (leakCount > 0)
                {
                    float healAmt = env.GetMaxHp(ap) * 0.03f;
                    for (int i = 0; i < leakCount && i < 5; i++)
                    {
                        env.ApplyBuff(ap, "kickback_sp3_repair", 5.0f);
                        env.Heal(ap, healAmt);
                    }
                }
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || ctx.AttackerIndex < 0 || ctx.AttackerIndex >= 2) return;
            if (!Matches(ctx.AttackerBotId)) return;
            if (ctx.IsMissed && (ctx.Flags & (HitResultFlagBits.Evaded | HitResultFlagBits.Avoided)) != 0u)
            {
                _dashEvadeEndMs[ctx.AttackerIndex] = env.NowMs() + 2000;
                env.ApplyBuff(ctx.AttackerIndex, "kickback_dash_evade", 2.0f);
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p >= 0 && p < 2 && !ctx.IsRanged && env.HasBuff(p, "kickback_dash_evade"))
            {
                evade = (env.RandomFloat() < 0.35f);
                return true;
            }
            return false;
        }

        public override void OnEvadeTriggered(int evaderPlayerIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderPlayerIndex < 0 || evaderPlayerIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderPlayerIndex))) return;
            env.ApplyBuff(evaderPlayerIndex, "gp_evade_callout", 1.0f);
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            if ((atkLevel == 1 && env.GetComboLightIndex(attackerIndex) == 4) ||
                (atkLevel == 2 && env.GetComboMediumIndex(attackerIndex) == 2))
            {
                bonus += 0.30f;
                return true;
            }
            return false;
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (env.HasBuff(playerIndex, "kickback_tcog_disrupt"))
            {
                mult = 0.70f;
                return true;
            }
            if (Matches(env.GetBotId(playerIndex)))
            {
                int opp = 1 - playerIndex;
                if (CountPowerLeak(opp, env) > 0)
                {
                    mult = 1.50f;
                    return true;
                }
            }
            return false;
        }
    }
}

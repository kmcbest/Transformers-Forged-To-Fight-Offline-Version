using System;

namespace Tftf.Skills.Bots
{
    // 阿尔茜 (Arcee) — Canary #1 (ported 1:1 from skill_arcee.c)
    public sealed class ArceeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "arcee"; } }
        public override string DisplayNameZh { get { return "阿尔茜"; } }

        private readonly long[] _rangedEvadeMs = new long[2];
        private readonly bool[] _rangedEvadeRes = new bool[2];

        private static bool OppIsDashing(int oppIdx, long nowMs, ISkillBridge env)
        {
            long dashMs = env.GetLastDashMs(oppIdx);
            return dashMs > 0 && nowMs >= dashMs && (nowMs - dashMs <= 850);
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _rangedEvadeMs[playerIndex] = 0;
                _rangedEvadeRes[playerIndex] = false;
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            long nowMs = env.NowMs();

            // 1. Crit power gain: +4% max power (+0.12 mana)
            if (!ctx.IsBlocked && ctx.IsCrit && ap >= 0 && ap < 2)
            {
                env.AddMana(ap, 0.12f);
                env.Log("ARCEE_CRIT_POWER_GAIN: P" + ap + " +0.12 mana");
            }

            // 2. Headshot (49.7%) & dashing rush bleed on ranged / SP1 pistol shots / SP3 middle shots
            bool isSp1Shot = ctx.SpecialIndex == 1 && ctx.HitIndex > 0;
            bool isSp3PistolShot = ctx.SpecialIndex == 3 && ctx.HitIndex >= 2 && !ctx.IsLastHit;
            if (!ctx.IsBlocked && (ctx.IsRanged || isSp1Shot || isSp3PistolShot))
            {
                bool oppDashing = OppIsDashing(tp, nowMs, env);
                float roll = env.RandomFloat();
                if (roll < 0.497f)
                {
                    env.ApplyBuff(tp, "arcee_headshot_direct");
                    if (oppDashing)
                    {
                        env.ApplyBuff(tp, "arcee_headshot_rush");
                        env.Log("ARCEE_HEADSHOT_RUSH: P" + ap + " -> P" + tp);
                    }
                    else
                    {
                        env.ApplyBuff(tp, "arcee_headshot_dot");
                        env.Log("ARCEE_HEADSHOT: P" + ap + " -> P" + tp);
                    }
                }
                else if (oppDashing)
                {
                    env.ApplyBuff(tp, "arcee_headshot_rush");
                    env.Log("ARCEE_HEADSHOT_RUSH: P" + ap + " hit dashing P" + tp);
                }
            }

            // 3. SP3 last hit snipe: 100% 135% direct + 9s bleed
            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "arcee_sp3_snipe_direct");
                env.ApplyBuff(tp, "arcee_sp3_snipe_bleed");
                env.Log("ARCEE_SP3_SNIPE: P" + ap + " -> P" + tp);
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (ctx.ModifierId.IndexOf("arcee_", StringComparison.Ordinal) < 0) return false;

            if (ctx.ModifierId.IndexOf("headshot_", StringComparison.Ordinal) >= 0 && ctx.LastHitBlocked)
            {
                ctx.AllowApplication = false;
                return true;
            }
            if ((ctx.ModifierId.IndexOf("sp1_", StringComparison.Ordinal) >= 0 ||
                 ctx.ModifierId.IndexOf("headshot_", StringComparison.Ordinal) >= 0) &&
                ctx.CurrentSpecialIndex == 1 && ctx.LastHitIndex == 0)
            {
                ctx.AllowApplication = false;
                return true;
            }
            if (ctx.ModifierId.IndexOf("sp3_", StringComparison.Ordinal) >= 0 &&
                ctx.CurrentSpecialIndex == 3 && !ctx.CurrentHitIsLast)
            {
                ctx.AllowApplication = false;
                return true;
            }
            return false;
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (!string.IsNullOrEmpty(modId) && modId.IndexOf("arcee_sp1_trick_shot", StringComparison.Ordinal) >= 0)
            {
                env.SetRangedBoost(targetPlayerIndex, 6500, 0.35f, 0.40f);
                env.Log("RANGED_BOOST_ACTIVATED: Arcee SP1 on P" + targetPlayerIndex);
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !ctx.IsRanged || ctx.PlayerIndex < 0 || ctx.PlayerIndex > 1) return false;

            int p = ctx.PlayerIndex;
            long nowMs = env.NowMs();
            if (_rangedEvadeMs[p] > 0 && nowMs - _rangedEvadeMs[p] < 80)
            {
                evade = _rangedEvadeRes[p];
                return true; // dual-branch truncation: never fall through to default 1.0f
            }

            _rangedEvadeMs[p] = nowMs;
            float r = env.RandomFloat();
            evade = r < 0.207f;
            _rangedEvadeRes[p] = evade;
            if (evade) env.Log("ARCEE_RANGED_EVADE: P" + p);
            return true; // dual-branch truncation
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            return attackerIndex >= 0 && attackerIndex < 2 && env.HasBuff(attackerIndex, "arcee_sig_ferocity");
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (OppIsDashing(1 - attackerIndex, env.NowMs(), env))
            {
                bonus += 0.50f;
                return true;
            }
            return false;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (!entered || playerIndex < 0 || playerIndex > 1 || spLevel < 1 || spLevel > 3) return;
            if (!Matches(env.GetBotId(playerIndex)) || env.GetSigLevel(playerIndex) <= 0) return;
            if (env.RandomFloat() < 0.80f)
            {
                env.ApplyBuff(playerIndex, "arcee_sig_ferocity", 10.0f);
                env.Log("ARCEE_SIG_FEROCITY: P" + playerIndex + " SP" + spLevel);
            }
        }
    }
}

using System;

namespace Tftf.Skills.Bots
{
    // 红蜘蛛 (Starscream G1 / fte_stars_gs_t3)
    public sealed class StarscreamSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "fte_stars"; } }
        public override string DisplayNameZh { get { return "红蜘蛛"; } }

        private static bool DispelBasicCat(int tp, out string removedId, ISkillBridge env)
        {
            return env.DispelRandomBuffByMask(tp, DispelMask.Melee | DispelMask.Armor, out removedId);
        }

        private static bool DispelAnyCombatBuff(int tp, out string removedId, ISkillBridge env)
        {
            if (env.IsUnstoppable(tp) || env.HasBuff(tp, "unstoppable"))
            {
                env.ConsumeBuff(tp, "unstoppable", 1);
                env.SetUnstoppable(tp, 0);
                removedId = "unstoppable";
                return true;
            }
            return env.DispelRandomBuffByMask(tp, DispelMask.All, out removedId);
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId) || ctx.IsRanged) return false;
            if (env.IsHeavyAttacking(1 - ctx.PlayerIndex))
                evade = env.RandomFloat() < 0.20f;
            return true; // dual-branch truncation: never fall through to default 1.0f
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex >= 0 && attackerIndex < 2 && atkLevel == 8)
            {
                bonus += 0.40f;
                return true;
            }
            return false;
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (modId.IndexOf("starscream_sp1_ranged_buff", StringComparison.Ordinal) >= 0)
                env.SetRangedBoost(targetPlayerIndex, 10000, 0.70f, 0.40f);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId) || ctx.IsBlocked) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            float atk = env.GetAttack(ap);
            if (atk <= 0f) atk = 2859f;
            float shockDmg = atk * 0.95f;
            string disp;

            if (ctx.IsRanged && ctx.SpecialIndex == 0)
            {
                if (DispelBasicCat(tp, out disp, env))
                {
                    env.ApplyBuff(tp, "starscream_null_ray_dispel", 0.5f);
                    env.DealDamage(tp, shockDmg);
                }
                if (env.GetSigLevel(ap) > 0 && env.RandomFloat() < 0.70f && DispelAnyCombatBuff(tp, out disp, env))
                {
                    env.ApplyBuff(tp, "starscream_sig_nullify", 0.5f);
                    env.DealDamage(tp, shockDmg);
                }
            }

            if (ctx.SpecialIndex == 0 && (ctx.IsHeavy || ctx.ActionType == 4))
            {
                if (env.RandomFloat() < 0.20f)
                    env.ApplyBuff(tp, "starscream_heavy_burn", 4.0f);
            }

            if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
            {
                if (env.RandomFloat() < 0.85f)
                    env.ApplyBuff(tp, "starscream_sp2_armor_break", 7.0f);
            }

            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                int count = 0;
                for (int i = 0; i < 5; i++)
                {
                    if (!DispelAnyCombatBuff(tp, out disp, env)) break;
                    count++;
                    env.DealDamage(tp, shockDmg);
                }
                if (count > 0)
                    env.ApplyBuff(tp, "starscream_sp3_nullify", 0.5f);
            }
        }
    }
}

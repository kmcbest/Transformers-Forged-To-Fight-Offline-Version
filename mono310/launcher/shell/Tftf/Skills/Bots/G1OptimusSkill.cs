using System;

namespace Tftf.Skills.Bots
{
    // G1 擎天柱 (Optimus Prime G1 / fte_optimus_gs_t3)
    public sealed class G1OptimusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "fte_optimus"; } }
        public override string DisplayNameZh { get { return "G1擎天柱"; } }

        private readonly long[] _lastHeavyBuffMs = new long[2];

        private static void ApplyTeamAttackStacks(int playerIndex, ISkillBridge env)
        {
            int allies = Math.Max(0, Math.Min(4, env.GetTeamSize(playerIndex) - 1));
            env.ConsumeBuff(playerIndex, "optimus_heavy_atk_buff", 99);
            for (int i = 0; i < allies; i++)
                env.ApplyBuff(playerIndex, "optimus_heavy_atk_buff", 7.0f);
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
                _lastHeavyBuffMs[playerIndex] = 0;
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (actionType == 4 || actionType == 0x100)
            {
                long nowMs = env.NowMs();
                if (_lastHeavyBuffMs[playerIndex] > 0 && nowMs - _lastHeavyBuffMs[playerIndex] < 350) return;
                _lastHeavyBuffMs[playerIndex] = nowMs;
                ApplyTeamAttackStacks(playerIndex, env);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (spLevel == 3 && entered)
            {
                ApplyTeamAttackStacks(playerIndex, env);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // Explicit C# scaling for attack_buff modifiers (AttributeDefs renders icon only)
            // 4 allies -> 4 stacks * 28.8% = +115.2% attack.
            float atkBonus = 0f;
            int heavyAtkCnt = Math.Min(4, env.CountBuffs(ap, "optimus_heavy_atk_buff"));
            if (heavyAtkCnt > 0) atkBonus += 0.288f * (float)heavyAtkCnt;
            int sp1AtkCnt = env.CountBuffs(ap, "optimus_sp1_atk_buff");
            if (sp1AtkCnt > 0) atkBonus += 0.20f * (float)sp1AtkCnt;
            if (atkBonus > 0f)
                ctx.ModifiedDamage *= (1.0f + atkBonus);

            if (ctx.IsBlocked) return;

            if (ctx.SpecialIndex == 1 && ctx.HitIndex >= 1)
            {
                if (env.RandomFloat() < 0.92f)
                {
                    env.ConsumeBuff(tp, "armor_up", 1);
                    env.ApplyBuff(tp, "optimus_sp1_armor_break", 3.5f);
                }
            }
            else if (ctx.SpecialIndex == 2)
            {
                if (env.RandomFloat() < 0.92f)
                {
                    env.ConsumeBuff(tp, "armor_up", 1);
                    env.ApplyBuff(tp, "optimus_sp2_armor_break", 6.0f);
                }
            }
            else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ConsumeBuff(tp, "armor_up", 1);
                env.ApplyBuff(tp, "optimus_sp3_armor_break", -1.0f);
            }

            // Crit bleed applies only to non-ranged, non-SP3 hits against armor-broken targets;
            // bleed damage scales with current attack buffs.
            if (ctx.IsCrit && !ctx.IsRanged && ctx.SpecialIndex != 3 && env.GetSigLevel(ap) > 0 &&
                (env.HasBuff(tp, "armor_break") || env.HasBuff(tp, "optimus_sp1_armor_break") ||
                 env.HasBuff(tp, "optimus_sp2_armor_break") || env.HasBuff(tp, "optimus_sp3_armor_break")))
            {
                env.ApplyBuff(tp, "optimus_sig_armor_break_bleed", 4.0f);
                if (atkBonus > 0f)
                    env.ModifyActiveDots(tp, 1.0f + atkBonus, 1.0f);
            }
        }
    }
}

using System;

namespace Tftf.Skills.Bots
{
    // G1 擎天柱 (Optimus Prime G1 / fte_optimus_gs_t3)
    public sealed class G1OptimusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "fte_optimus"; } }
        public override string DisplayNameZh { get { return "G1擎天柱"; } }

        private readonly long[] _lastHeavyBuffMs = new long[2];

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
                env.ApplyBuff(playerIndex, "optimus_heavy_atk_buff", 7.0f);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // Explicit C# scaling for attack_buff modifiers (AttributeDefs renders icon only)
            float atkBonus = 0f;
            if (env.HasBuff(ap, "optimus_heavy_atk_buff")) atkBonus += 1.152f;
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

            if (ctx.IsCrit && env.GetSigLevel(ap) > 0 && (env.HasBuff(tp, "armor_break") || env.HasBuff(tp, "optimus_sp1_armor_break") ||
                               env.HasBuff(tp, "optimus_sp2_armor_break") || env.HasBuff(tp, "optimus_sp3_armor_break")))
                env.ApplyBuff(tp, "optimus_sig_armor_break_bleed", 4.0f);
        }
    }
}

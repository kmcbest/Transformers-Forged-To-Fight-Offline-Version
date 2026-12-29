using System;

namespace Tftf.Skills.Bots
{
    // 饿鲨（战士） (Sharkticon Warrior / sharkticon_gs_warrior)
    // 被动: 近战暴击 25% 流血(120%/5s); SP1 每击: 100% 流血(60%/4s); SP2 每击: 100% 破甲 + 100% 流血(80%/5s)。
    public sealed class SharkticonWarriorSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sharkticon_gs_warrior"; } }
        public override string DisplayNameZh { get { return "饿鲨（战士）"; } }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || !Matches(ctx.AttackerBotId) || tp < 0 || tp >= 2 || env.GetSigLevel(ap) <= 0) return;

            if (ctx.SpecialIndex == 2)
                ctx.ArmorPenetration += 1.0f;

            if (!ctx.IsBlocked)
            {
                // 觉醒招牌：近战暴击 25% 概率流血 120%/5s
                if (!ctx.IsRanged && ctx.IsCrit && env.RandomFloat() < 0.25f)
                {
                    env.ApplyBuff(tp, "shark_warr_crit_bleed", 5.0f);
                    env.Log("SHARK_WARR_SIG: P" + ap + " melee crit bleed 120%/5s on P" + tp);
                }

                // SP1 每一击 100% 流血 60%/4s
                if (ctx.SpecialIndex == 1)
                {
                    env.ApplyBuff(tp, "shark_warr_sp1_bleed", 4.0f);
                    env.Log("SHARK_WARR_SP1: P" + ap + " hit " + ctx.HitIndex + " bleed 60%/4s on P" + tp);
                }
                // SP2 每一击 100% 流血 80%/5s (+ 100% 破甲)
                else if (ctx.SpecialIndex == 2)
                {
                    env.ApplyBuff(tp, "shark_warr_sp2_bleed", 5.0f);
                    env.Log("SHARK_WARR_SP2: P" + ap + " hit " + ctx.HitIndex + " pierce+bleed 80%/5s on P" + tp);
                }
            }
        }
    }
}

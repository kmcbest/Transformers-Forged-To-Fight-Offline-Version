using System;

namespace Tftf.Skills.Bots
{
    // 饿鲨（斗士） (Sharkticon Brawler / sharkticon_gs_brawler)
    // 参数区间取最大值：受击/格挡 20% 概率 1 层 40% 护甲(6s, 可刷新); SP1 末击 100% -40% 暴击率(8s); SP2 发动 100% 不可阻挡(5s)。
    public sealed class SharkticonBrawlerSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sharkticon_gs_brawler"; } }
        public override string DisplayNameZh { get { return "饿鲨（斗士）"; } }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex)) || env.GetSigLevel(playerIndex) <= 0) return;
            if (entered && spLevel == 2)
            {
                env.SetUnstoppable(playerIndex, 5000L);
                env.ApplyBuff(playerIndex, "shark_braw_sp2_unstoppable", 5.0f);
                env.Log("SHARK_BRAW_SP2: P" + playerIndex + " unstoppable 5.0s");
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 受击方：被击中或格挡对手攻击时，20% 概率得 1 层 40% 护甲 (6s, 最多 1 层可刷新)
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId) && env.GetSigLevel(tp) > 0)
            {
                if (env.HasBuff(tp, "shark_braw_armor"))
                    ctx.ModifiedDamage *= (1.0f - 0.40f);
                if (env.RandomFloat() < 0.20f)
                {
                    env.ConsumeBuff(tp, "shark_braw_armor", 99);
                    env.ApplyBuff(tp, "shark_braw_armor", 6.0f);
                    env.Log("SHARK_BRAW_ARMOR: P" + tp + " triggered/refreshed 40% armor (6s)");
                }
            }

            // 攻击方：SP1 最后一击命中（参考碾碎器 SP1）-> 100% -40% 暴击率减益 (8s)
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && tp >= 0 && tp < 2 && env.GetSigLevel(ap) > 0)
            {
                if (!ctx.IsBlocked && ctx.SpecialIndex == 1 && ctx.IsLastHit)
                {
                    env.ApplyBuff(tp, "shark_braw_sp1_crit_debuff", 8.0f);
                    env.Log("SHARK_BRAW_SP1: P" + ap + " applied -40% crit debuff (8s) to P" + tp);
                }
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null) return false;
            int cnt = env.CountBuffs(attackerIndex, "shark_braw_sp1_crit_debuff");
            if (cnt > 0)
            {
                bonus -= 0.40f * cnt;
                return true;
            }
            return false;
        }
    }
}

using System;

namespace Tftf.Skills.Bots
{
    // 饿鲨（爆破） (Demolitions Sharkticon / sharkticon_gs_demolition)
    // <50% HP 永久 +30% 特殊技伤害; SP1 第 2 击命中 75% 眩晕(2.5s); SP2 发动 100% +40% 远程伤害 & +40% 射速(6s)。
    public sealed class SharkticonDemolitionSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sharkticon_gs_demolition"; } }
        public override string DisplayNameZh { get { return "饿鲨（爆破）"; } }

        private readonly bool[] _lowHpTriggered = new bool[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
                _lowHpTriggered[playerIndex] = false;
        }

        private void CheckLowHpBuff(int p, ISkillBridge env)
        {
            if (_lowHpTriggered[p] || !Matches(env.GetBotId(p)) || env.GetSigLevel(p) <= 0) return;
            float ratio = env.GetHpRatio(p);
            if (ratio > 0f && ratio < 0.50f)
            {
                _lowHpTriggered[p] = true;
                env.ApplyBuff(p, "shark_demo_low_hp_sp_dmg", -1.0f);
                env.Log("SHARK_DEMO_SIG: P" + p + " HP<50% -> permanent +30% special dmg");
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
                CheckLowHpBuff(p, env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex)) || env.GetSigLevel(playerIndex) <= 0) return;
            if (entered && spLevel == 2)
            {
                env.ApplyBuff(playerIndex, "shark_demo_sp2_ranged", 6.0f);
                env.SetRangedBoost(playerIndex, 6000L, 0.40f, 0.40f);
                env.Log("SHARK_DEMO_SP2: P" + playerIndex + " +40% ranged dmg & speed (6s)");
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
                CheckLowHpBuff(tp, env);

            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && tp >= 0 && tp < 2 && env.GetSigLevel(ap) > 0)
            {
                CheckLowHpBuff(ap, env);
                if (ctx.SpecialIndex >= 1 && env.HasBuff(ap, "shark_demo_low_hp_sp_dmg"))
                    ctx.ModifiedDamage *= 1.30f;
                if (ctx.IsRanged && env.HasBuff(ap, "shark_demo_sp2_ranged"))
                    ctx.ModifiedDamage *= 1.40f;

                if (!ctx.IsBlocked && ctx.SpecialIndex == 1 && ctx.HitIndex == 1)
                {
                    if (env.RandomFloat() < 0.75f)
                    {
                        env.StunPlayer(tp, 2.5f);
                        env.ApplyBuff(tp, "shark_demo_sp1_stun", 2.5f);
                        env.Log("SHARK_DEMO_SP1: P" + ap + " hit 2 stunned P" + tp + " (2.5s)");
                    }
                }
            }
        }
    }
}

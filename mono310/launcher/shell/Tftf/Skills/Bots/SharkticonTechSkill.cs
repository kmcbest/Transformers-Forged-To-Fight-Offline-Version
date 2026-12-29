using System;

namespace Tftf.Skills.Bots
{
    // 饿鲨（科技） (Tech Sharkticon / sharkticon_gs_tech)
    // 开局 6 层护盾（不再生，每层单次伤害封顶 8% 最大生命）;
    // SP1 末击: 100% 能量燃烧，瞬间扣除 70% 一格能量(无伤害, 同警车 SP1); SP2 第 2 击不可格挡。
    public sealed class SharkticonTechSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sharkticon_gs_tech"; } }
        public override string DisplayNameZh { get { return "饿鲨（科技）"; } }

        private readonly int[] _shields = new int[2];
        private readonly bool[] _shieldsInited = new bool[2];
        private readonly bool[] _inSp2 = new bool[2];
        private readonly int[] _sp2HitIdx = new int[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _shields[playerIndex] = 0;
                _shieldsInited[playerIndex] = false;
                _inSp2[playerIndex] = false;
                _sp2HitIdx[playerIndex] = 0;
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p)) || _shieldsInited[p] || env.GetSigLevel(p) <= 0) continue;
                _shieldsInited[p] = true;
                _shields[p] = 6;
                env.ConsumeBuff(p, "shark_tech_shield", 99);
                for (int i = 0; i < 6; i++)
                    env.ApplyBuff(p, "shark_tech_shield", -1.0f);
                env.Log("SHARK_TECH_SHIELD: P" + p + " started with 6 shields (no recharge)");
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex)) || env.GetSigLevel(playerIndex) <= 0) return;
            if (spLevel == 2)
            {
                _inSp2[playerIndex] = entered;
                _sp2HitIdx[playerIndex] = 0;
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null) return false;
            if (!Matches(env.GetBotId(attackerIndex)) || env.GetSigLevel(attackerIndex) <= 0) return false;
            if (_inSp2[attackerIndex] && _sp2HitIdx[attackerIndex] == 1)
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || env == null || finalDamage <= 0f) return finalDamage;
            if (!Matches(env.GetBotId(targetIndex)) || env.GetSigLevel(targetIndex) <= 0) return finalDamage;
            if (_shields[targetIndex] > 0)
            {
                float cap = env.GetMaxHp(targetIndex) * 0.08f;
                _shields[targetIndex]--;
                env.ConsumeBuff(targetIndex, "shark_tech_shield", 1);
                float capped = (cap > 0f && finalDamage > cap) ? cap : finalDamage;
                env.Log("SHARK_TECH_CAP: P" + targetIndex + " shield absorbed " + finalDamage + " -> " + capped + " (left=" + _shields[targetIndex] + ")");
                return capped;
            }
            return finalDamage;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || !Matches(ctx.AttackerBotId) || tp < 0 || tp >= 2 || env.GetSigLevel(ap) <= 0) return;

            if (ctx.SpecialIndex == 2)
                _sp2HitIdx[ap] = ctx.HitIndex + 1;

            if (!ctx.IsBlocked && ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                env.AddMana(tp, -0.70f);
                env.ApplyBuff(tp, "shark_tech_sp1_power_burn", 0.5f);
                env.Log("SHARK_TECH_SP1: P" + ap + " burned 0.70 bar power (no dmg) from P" + tp);
            }
        }
    }
}

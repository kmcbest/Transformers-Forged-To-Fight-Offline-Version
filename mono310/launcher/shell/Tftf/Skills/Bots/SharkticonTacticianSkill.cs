using System;

namespace Tftf.Skills.Bots
{
    // 饿鲨（战术） (Sharkticon Tactician / sharkticon_gs_tactician)
    // 被动(永久, 使用 CombatDamageRules 物理/能量真理源):
    //   受物理攻击 -> +1 层 3% 物理抗性(最多10层), -1 层能量抗性
    //   受能量攻击 -> +1 层 2% 能量抗性(最多10层), -1 层物理抗性
    // SP1 发动: 80% 概率 +20% 攻击力(6s); SP2 每击命中: 85% 概率 35% 破甲(6s, 可叠加)。
    public sealed class SharkticonTacticianSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sharkticon_gs_tactician"; } }
        public override string DisplayNameZh { get { return "饿鲨（战术）"; } }

        private readonly int[] _physStacks = new int[2];
        private readonly int[] _enerStacks = new int[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _physStacks[playerIndex] = 0;
                _enerStacks[playerIndex] = 0;
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex)) || env.GetSigLevel(playerIndex) <= 0) return;
            if (entered && spLevel == 1 && env.RandomFloat() < 0.80f)
            {
                env.ApplyBuff(playerIndex, "shark_tact_sp1_atk", 6.0f);
                env.Log("SHARK_TACT_SP1: P" + playerIndex + " +20% attack buff (6s)");
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 受击方：物理/能量抗性结算与切换（永久保留，仅被另一种攻击顶掉）
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId) && env.GetSigLevel(tp) > 0)
            {
                bool isEnergy = CombatDamageRules.IsEnergyHit(ctx);
                if (isEnergy)
                {
                    if (_enerStacks[tp] > 0)
                        ctx.ModifiedDamage *= (1.0f - Math.Min(0.20f, 0.02f * _enerStacks[tp]));
                    if (_enerStacks[tp] < 10)
                    {
                        _enerStacks[tp]++;
                        env.ApplyBuff(tp, "shark_tact_ener_res", -1.0f);
                    }
                    if (_physStacks[tp] > 0)
                    {
                        _physStacks[tp]--;
                        env.ConsumeBuff(tp, "shark_tact_phys_res", 1);
                    }
                    env.Log("SHARK_TACT_RES: P" + tp + " hit by ENERGY -> phys=" + _physStacks[tp] + " ener=" + _enerStacks[tp]);
                }
                else
                {
                    if (_physStacks[tp] > 0)
                        ctx.ModifiedDamage *= (1.0f - Math.Min(0.30f, 0.03f * _physStacks[tp]));
                    if (_physStacks[tp] < 10)
                    {
                        _physStacks[tp]++;
                        env.ApplyBuff(tp, "shark_tact_phys_res", -1.0f);
                    }
                    if (_enerStacks[tp] > 0)
                    {
                        _enerStacks[tp]--;
                        env.ConsumeBuff(tp, "shark_tact_ener_res", 1);
                    }
                    env.Log("SHARK_TACT_RES: P" + tp + " hit by PHYSICAL -> phys=" + _physStacks[tp] + " ener=" + _enerStacks[tp]);
                }
            }

            // 攻击方：显式攻击力增益 + SP2 每击 85% 破甲(35%, 6s, 可叠加)
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && tp >= 0 && tp < 2 && env.GetSigLevel(ap) > 0)
            {
                int atkCnt = env.CountBuffs(ap, "shark_tact_sp1_atk");
                if (atkCnt > 0)
                    ctx.ModifiedDamage *= (1.0f + 0.20f * atkCnt);
                if (!ctx.IsBlocked && ctx.SpecialIndex == 2 && env.RandomFloat() < 0.85f)
                {
                    env.ApplyBuff(tp, "shark_tact_sp2_armor_break", 6.0f);
                    env.Log("SHARK_TACT_SP2: P" + ap + " hit " + ctx.HitIndex + " applied stackable 35% armor break (6s) to P" + tp);
                }
            }
        }
    }
}

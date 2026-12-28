using System;

namespace Tftf.Skills.Bots
{
    // 封锁 (Dead End / deadend_gs_deluxe2015) — 飞虎队·爆破系
    // 核心机制：
    // - 招牌《这是不可避免的》：特殊攻击最后一击未暴击时获得 +60% 特殊攻击暴击几率（可叠加），下次特殊攻击最后一击暴击时移除
    // - 被动：自身增益结束时 50% 概率获得 1 层 5% 近战增益（5秒，可叠加）；若被驱散则概率提升至 100%
    // - 所有攻击：60% 概率施加 8% 抗性减益（5秒）；80% 概率驱散对手 1 个抗性增益
    // - 远程攻击命中：100% 概率获得 5% 暴击伤害增益（5秒，可叠加）
    // - 进入格挡状态：获得 1 层 10% 护甲增益（2.5秒）
    // - SP1《详尽的结束》：发动时获得 1 层 12% 近战增益（5秒）；命中时刷新对手身上所有抗性减益持续时间
    // - SP2《特技动作》：发动时获得 1 层 15% 近战增益（5秒）；最后一击命中施加燃烧（8秒，120% 攻击力）
    // - SP3《一决高下》：获得 1 层 9% 永久近战增益（最多 3 层）；最后一击命中施加燃烧（8秒，120% 攻击力）
    public sealed class DeadEndSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "deadend"; } }
        public override string DisplayNameZh { get { return "封锁"; } }

        private readonly bool[] _active = new bool[2];
        private readonly bool[] _sp1RefreshedThisCast = new bool[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _active[playerIndex] = Matches(env.GetBotId(playerIndex));
            _sp1RefreshedThisCast[playerIndex] = false;

            if (_active[playerIndex])
            {
                env.ConsumeBuff(playerIndex, "deadend_sig_sp_crit", 99);
                env.ConsumeBuff(playerIndex, "deadend_passive_melee", 99);
                env.ConsumeBuff(playerIndex, "deadend_ranged_crit_dmg", 99);
                env.ConsumeBuff(playerIndex, "deadend_block_armor", 99);
                env.ConsumeBuff(playerIndex, "deadend_sp1_melee", 99);
                env.ConsumeBuff(playerIndex, "deadend_sp2_melee", 99);
                env.ConsumeBuff(playerIndex, "deadend_sp3_melee_perm", 99);
                env.ConsumeBuff(playerIndex, "deadend_nullify_callout", 99);
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            if (entered)
            {
                // 进入格挡状态：获得 1 层 10% 护甲增益，持续 2.5 秒
                env.ApplyBuff(playerIndex, "deadend_block_armor", 2.5f);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            if (entered)
            {
                if (spLevel == 1)
                {
                    _sp1RefreshedThisCast[playerIndex] = false;
                    // SP1 发动：1 层 12% 近战增益，持续 5 秒
                    env.ApplyBuff(playerIndex, "deadend_sp1_melee", 5.0f);
                }
                else if (spLevel == 2)
                {
                    // SP2 发动：1 层 15% 近战增益，持续 5 秒
                    env.ApplyBuff(playerIndex, "deadend_sp2_melee", 5.0f);
                }
                else if (spLevel == 3)
                {
                    // SP3：获得 1 层 9% 永久近战增益（最多叠加 3 层）
                    if (env.CountBuffs(playerIndex, "deadend_sp3_melee_perm") < 3)
                    {
                        env.ApplyBuff(playerIndex, "deadend_sp3_melee_perm", -1.0f);
                    }
                }
            }
            else if (spLevel == 1)
            {
                _sp1RefreshedThisCast[playerIndex] = false;
            }
        }

        public override void OnBuffEnded(int playerIndex, string modId, bool wasDispelled, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex] || string.IsNullOrEmpty(modId))
                return;
            if (modId.IndexOf("callout", StringComparison.OrdinalIgnoreCase) >= 0)
                return;

            // 每当封锁身上的增益结束时，有 50% 的概率获得 1 层 5% 的近战增益（持续 5 秒，可叠加）；
            // 如果该增益是被驱散的，概率提升至 100%。
            if (wasDispelled || env.RandomFloat() < 0.50f)
            {
                env.ApplyBuff(playerIndex, "deadend_passive_melee", 5.0f);
                env.Log("DEADEND_BUFF_END_MELEE: P" + playerIndex + " buff ended (" + modId + ", dispelled=" + wasDispelled + ") -> +5% melee (5s)");
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            if (atkLevel == 16 || atkLevel == 32 || atkLevel == 64)
            {
                int stacks = env.CountBuffs(attackerIndex, "deadend_sig_sp_crit");
                if (stacks > 0)
                {
                    bonus += stacks * 0.60f;
                    return true;
                }
            }
            return false;
        }

        public override bool OnCritDamageMod(int attackerIndex, int atkLevel, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            int stacks = env.CountBuffs(attackerIndex, "deadend_ranged_crit_dmg");
            if (stacks > 0)
            {
                bonus += stacks * 0.05f;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1 || !_active[ap]) return;

            // 1. 近战增益伤害统一结算（近战普攻 / 重击 / 特殊技近战段，排除远程攻击）
            if (!ctx.IsRanged)
            {
                float meleeBonus = 0f;
                meleeBonus += env.CountBuffs(ap, "deadend_passive_melee") * 0.05f;
                meleeBonus += env.CountBuffs(ap, "deadend_sp1_melee") * 0.12f;
                meleeBonus += env.CountBuffs(ap, "deadend_sp2_melee") * 0.15f;
                meleeBonus += Math.Min(3, env.CountBuffs(ap, "deadend_sp3_melee_perm")) * 0.09f;
                if (meleeBonus > 0f)
                    ctx.ModifiedDamage *= (1.0f + meleeBonus);
            }

            // 2. 招牌《这是不可避免的》：特殊攻击最后一击未暴击 -> 获得 +60% 特殊攻击暴击几率；
            //    下次特殊攻击最后一击暴击 -> 移除
            if (ctx.SpecialIndex >= 1 && ctx.IsLastHit && env.GetSigLevel(ap) > 0)
            {
                if (ctx.IsCrit)
                {
                    if (env.HasBuff(ap, "deadend_sig_sp_crit"))
                    {
                        env.ConsumeBuff(ap, "deadend_sig_sp_crit", 99);
                        env.Log("DEADEND_SIG_CONSUME: P" + ap + " SP" + ctx.SpecialIndex + " last hit crit -> removed special crit buff");
                    }
                }
                else
                {
                    env.ApplyBuff(ap, "deadend_sig_sp_crit", -1.0f);
                    env.Log("DEADEND_SIG_GAIN: P" + ap + " SP" + ctx.SpecialIndex + " last hit non-crit -> +60% special crit chance");
                }
            }

            if (ctx.IsBlocked) return;

            // 3. SP1：命中时刷新对手身上所有抗性减益的持续时间（每次 SP1 刷新一次）
            if (ctx.SpecialIndex == 1 && !_sp1RefreshedThisCast[ap])
            {
                _sp1RefreshedThisCast[ap] = true;
                int refreshed = env.RefreshTargetResistDebuffs(tp);
                if (refreshed > 0)
                    env.Log("DEADEND_SP1_REFRESH: P" + ap + " refreshed " + refreshed + " resistance debuffs on P" + tp);
            }

            // 4. SP2 / SP3 最后一击命中：施加燃烧，8 秒内造成攻击力 120% 的伤害
            if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "deadend_sp2_burn", 8.0f);
            }
            else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "deadend_sp3_burn", 8.0f);
            }

            // 5. 所有攻击：60% 概率施加 8% 抗性减益（持续 5 秒）
            if (env.RandomFloat() < 0.60f)
            {
                env.ApplyBuff(tp, "deadend_resist_debuff", 5.0f);
            }

            // 6. 所有攻击：80% 概率驱散对手 1 个抗性增益
            if (env.RandomFloat() < 0.80f)
            {
                string removed;
                if (env.DispelRandomBuffByMask(tp, DispelMask.Resistance, out removed))
                {
                    env.ApplyBuff(ap, "deadend_nullify_callout", 0.5f);
                    env.Log("DEADEND_NULLIFY_RESIST: P" + ap + " dispelled resistance buff (" + removed + ") on P" + tp);
                }
            }

            // 7. 远程攻击命中：100% 概率获得 5% 暴击伤害增益（持续 5 秒，可叠加）
            if (ctx.IsRanged)
            {
                env.ApplyBuff(ap, "deadend_ranged_crit_dmg", 5.0f);
            }
        }
    }
}

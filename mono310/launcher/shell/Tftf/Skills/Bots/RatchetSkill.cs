using System;

namespace Tftf.Skills.Bots
{
    // 救护车 (Ratchet G1 / ratchet_gs_kabam)
    public sealed class RatchetSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "ratchet_gs_kabam"; } }
        public override string DisplayNameZh { get { return "救护车"; } }

        private const int MaxHotSlots = 8;
        private readonly long[] _lastDiagMs = new long[2];
        private readonly int[] _hotTarget = new int[MaxHotSlots];
        private readonly int[] _hotTicksLeft = new int[MaxHotSlots];
        private readonly float[] _hotTickHeal = new float[MaxHotSlots];
        private readonly long[] _hotNextMs = new long[MaxHotSlots];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
                _lastDiagMs[playerIndex] = 0;
            for (int i = 0; i < MaxHotSlots; i++)
            {
                if (_hotTarget[i] == playerIndex)
                {
                    _hotTicksLeft[i] = 0;
                    _hotTickHeal[i] = 0f;
                    _hotNextMs[i] = 0;
                }
            }
        }

        private void QueueEmergencyRepair(int p, float totalHeal, ISkillBridge env)
        {
            if (totalHeal <= 0.1f) return;
            long nowMs = env.NowMs();
            int slot = -1;
            for (int i = 0; i < MaxHotSlots; i++)
            {
                if (_hotTicksLeft[i] <= 0) { slot = i; break; }
            }
            if (slot < 0) slot = 0;
            _hotTarget[slot] = p;
            _hotTicksLeft[slot] = 4;
            _hotTickHeal[slot] = totalHeal / 4.0f;
            _hotNextMs[slot] = nowMs + 1000;
            env.ApplyBuff(p, "ratchet_sig_emergency_repair", 4.0f);
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int i = 0; i < MaxHotSlots; i++)
            {
                if (_hotTicksLeft[i] > 0 && nowMs >= _hotNextMs[i])
                {
                    _hotTicksLeft[i]--;
                    _hotNextMs[i] = nowMs + 1000;
                    env.Heal(_hotTarget[i], _hotTickHeal[i]);
                }
            }
        }

        private void TryTriggerSelfDiagnosis(int p, ISkillBridge env)
        {
            if (p < 0 || p > 1 || !Matches(env.GetBotId(p))) return;
            long nowMs = env.NowMs();
            if (_lastDiagMs[p] > 0 && nowMs >= _lastDiagMs[p] && (nowMs - _lastDiagMs[p] < 1000)) return;
            if (env.GetHpRatio(p) >= 0.50f) return;
            _lastDiagMs[p] = nowMs;
            env.ApplyBuff(p, "ratchet_self_diagnosis", 10.0f);
            env.ApplyBuff(p, "ratchet_self_diag_pwr", 10.0f);
            env.Log("RATCHET_DIAG: P" + p + " Self Diagnosis (10s 10.5% HoT + 31% power)");
        }

        // 完成重击动作（含挥空/被格挡）时若血量 < 50% 触发自我诊断
        public override void OnAttackEnded(int playerIndex, int attackLevel, ISkillBridge env)
        {
            if (attackLevel == 4)
                TryTriggerSelfDiagnosis(playerIndex, env);
        }

        // 远程攻击 +20% 暴击率
        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            if (atkLevel == 8)
            {
                bonus += 0.20f;
                return true;
            }
            return false;
        }

        // SP2: 按已损失生命值获取最多 32% 最大能量 (0.96 格) + 立即修复受到伤害的 18%
        // SP3: 获得 1 层 50% 暴击几率增益，持续 16 秒
        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (!entered) return;

            if (spLevel == 2)
            {
                float hpR = env.GetHpRatio(playerIndex);
                float maxHp = env.GetMaxHp(playerIndex);
                float curHp = env.GetHp(playerIndex);
                float lostRatio = (hpR >= 0.0f && hpR <= 1.0f) ? (1.0f - hpR) : 0.0f;
                float addMana = 0.96f * lostRatio;
                float healAmt = (maxHp - curHp) * 0.18f;
                if (addMana > 0.01f)
                {
                    env.AddMana(playerIndex, addMana);
                    env.ApplyBuff(playerIndex, "ratchet_sp2_power_gain", 1.5f);
                }
                if (healAmt > 1.0f)
                {
                    env.Heal(playerIndex, healAmt);
                    env.ApplyBuff(playerIndex, "ratchet_sp2_repair", 1.5f);
                }
                env.Log("RATCHET_SP2: P" + playerIndex + " lost=" + (lostRatio * 100.0f).ToString("F0") + "% -> +" + addMana.ToString("F2") + " mana & +" + healAmt.ToString("F0") + " HP");
            }
            else if (spLevel == 3)
            {
                env.ApplyBuff(playerIndex, "ratchet_sp3_crit_rate", 16.0f);
                env.Log("RATCHET_SP3: P" + playerIndex + " granted +50% Crit Rate (16s)");
            }
        }

        private static int CountTargetShocks(int tp, ISkillBridge env)
        {
            int shockCnt = env.CountBuffs(tp, "shock");
            if (shockCnt == 0)
                shockCnt = env.CountBuffs(tp, "ratchet_ranged_shock") +
                           env.CountBuffs(tp, "ratchet_sp3_shock") +
                           env.CountBuffs(tp, "dmg_shock");
            return shockCnt;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 1. 救护车受击: 紧急修复 (觉醒招牌: 单次伤害 > 对手攻击力 120% -> 60% 概率在 4 秒内修复该次伤害)
            if (Matches(ctx.TargetBotId))
            {
                if (!ctx.IsBlocked && env.GetSigLevel(tp) > 0)
                {
                    float oppAtk = env.GetAttack(ap);
                    if (oppAtk > 0f && ctx.ModifiedDamage > oppAtk * 1.20f && env.RandomFloat() < 0.60f)
                    {
                        QueueEmergencyRepair(tp, ctx.ModifiedDamage, env);
                        env.Log("RATCHET_SIG: P" + tp + " Emergency Repair queued " + ctx.ModifiedDamage.ToString("F0") + " HP over 4s");
                    }
                }
                return;
            }

            if (!Matches(ctx.AttackerBotId) || ctx.IsBlocked) return;

            // 2. 重击结束兜底检查自我诊断
            if (ctx.IsHeavy && ctx.IsLastHit)
                TryTriggerSelfDiagnosis(ap, env);

            // 3. 远程暴击 -> 施加可叠加 6.5s 震击 (75% ATK)
            if (ctx.IsRanged && ctx.IsCrit)
            {
                env.ApplyBuff(tp, "ratchet_ranged_shock", 6.5f);
                env.Log("RATCHET_RANGED: P" + ap + " ranged crit shocked P" + tp);
            }

            // 4. 被动眩晕: 任何暴击命中对手时，对手身上每层震击有 15% 概率眩晕对手 1.5s
            if (ctx.IsCrit)
            {
                int shockCnt = CountTargetShocks(tp, env);
                if (shockCnt > 0)
                {
                    float critStunCh = Math.Min(1.0f, 0.15f * (float)shockCnt);
                    if (env.RandomFloat() < critStunCh)
                    {
                        env.ApplyBuff(tp, "ratchet_crit_stun", 1.5f);
                        env.StunPlayer(tp, 1.5f);
                        env.Log("RATCHET_CRIT_STUN: P" + ap + " stunned P" + tp + " (shocks=" + shockCnt + ")");
                    }
                }
            }

            // 5. SP1 最后一击: 40% + 20% * 震击层数 -> 眩晕 2.5s
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                int shockCnt = CountTargetShocks(tp, env);
                float stunCh = Math.Min(1.0f, 0.40f + 0.20f * (float)shockCnt);
                if (env.RandomFloat() < stunCh)
                {
                    env.ApplyBuff(tp, "ratchet_sp1_wrench_stun", 2.5f);
                    env.StunPlayer(tp, 2.5f);
                    env.Log("RATCHET_SP1: P" + ap + " stunned P" + tp + " chance=" + (stunCh * 100.0f).ToString("F0") + "%");
                }
            }

            // 6. SP3 最后一击: 100% 4.0s 震击 (97.5% ATK)
            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "ratchet_sp3_shock", 4.0f);
                env.Log("RATCHET_SP3: P" + ap + " applied 4.0s Shock on P" + tp);
            }
        }
    }
}

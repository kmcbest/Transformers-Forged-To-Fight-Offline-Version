using System;

namespace Tftf.Skills.Bots
{
    // 救护车 (Ratchet G1) — ported 1:1 from skill_ratchet.c
    public sealed class RatchetSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "ratchet_gs_kabam"; } }
        public override string DisplayNameZh { get { return "救护车"; } }

        private readonly long[] _lastDiagMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
                _lastDiagMs[playerIndex] = 0;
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
            env.Log("RATCHET_DIAG: P" + p + " Self Diagnosis (10s HoT + power)");
        }

        // 完成重击动作（含挥空/被格挡）时若血量 < 50% 触发自我诊断
        public override void OnAttackEnded(int playerIndex, int attackLevel, ISkillBridge env)
        {
            if (attackLevel == 4)
                TryTriggerSelfDiagnosis(playerIndex, env);
        }

        // Ranged attacks +20% crit chance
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

        // SP2: power by missing HP (max 0.864 bars) + repair 17% of damage taken
        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (!entered || spLevel != 2) return;

            float hpR = env.GetHpRatio(playerIndex);
            float maxHp = env.GetMaxHp(playerIndex);
            float curHp = env.GetHp(playerIndex);
            float lostRatio = (hpR >= 0.0f && hpR <= 1.0f) ? (1.0f - hpR) : 0.0f;
            float addMana = 0.864f * lostRatio;
            float healAmt = (maxHp - curHp) * 0.17f;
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

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 1. Ratchet as victim: Emergency Repair (hit > 8% max HP -> 75% chance heal 80% of excess)
            if (Matches(ctx.TargetBotId))
            {
                float threshold = env.GetMaxHp(tp) * 0.08f;
                if (ctx.ModifiedDamage > threshold && env.RandomFloat() < 0.75f)
                {
                    float healAmt = (ctx.ModifiedDamage - threshold) * 0.80f;
                    env.Heal(tp, healAmt);
                    env.Log("RATCHET_SIG: P" + tp + " Emergency Repair healed " + healAmt.ToString("F0") + " HP");
                }
                return;
            }

            if (!Matches(ctx.AttackerBotId) || ctx.IsBlocked) return;

            // 2. Heavy last hit below 50% HP -> Self Diagnosis (fallback if OnAttackEnded didn't fire)
            if (ctx.IsHeavy && ctx.IsLastHit)
                TryTriggerSelfDiagnosis(ap, env);

            // 3. Ranged crit -> 6.5s shock
            if (ctx.IsRanged && ctx.IsCrit)
            {
                env.ApplyBuff(tp, "ratchet_ranged_shock", 6.5f);
                env.Log("RATCHET_RANGED: P" + ap + " ranged crit shocked P" + tp);
            }

            // 4. SP1 last hit: 40% + 20% per shock stack -> 2.5s stun
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                int shockCnt = env.CountBuffs(tp, "shock");
                if (shockCnt == 0)
                    shockCnt = env.CountBuffs(tp, "ratchet_ranged_shock") +
                               env.CountBuffs(tp, "ratchet_sp3_shock") +
                               env.CountBuffs(tp, "dmg_shock");
                float stunCh = 0.40f + 0.20f * (float)shockCnt;
                if (stunCh > 1.0f) stunCh = 1.0f;
                if (env.RandomFloat() < stunCh)
                {
                    env.ApplyBuff(tp, "ratchet_sp1_wrench_stun", 2.5f);
                    env.StunPlayer(tp, 2.5f);
                    env.Log("RATCHET_SP1: P" + ap + " stunned P" + tp + " chance=" + (stunCh * 100.0f).ToString("F0") + "%");
                }
            }

            // 5. SP3 last hit: 100% 4.0s shock
            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "ratchet_sp3_shock", 4.0f);
                env.Log("RATCHET_SP3: P" + ap + " applied 4.0s Shock on P" + tp);
            }
        }
    }
}

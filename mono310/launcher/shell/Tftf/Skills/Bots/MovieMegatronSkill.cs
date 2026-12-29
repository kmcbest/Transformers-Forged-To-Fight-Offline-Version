using System;

namespace Tftf.Skills.Bots
{
    // 电影威震天 (Megatron ROTF / megatron_cin_rotf) — ported 1:1 from skill_megatron_rotf.c
    public sealed class MovieMegatronSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "megatron_cin_rotf"; } }
        public override string DisplayNameZh { get { return "电影威震天"; } }

        private static readonly float[] HpThresholds = new float[] { 0.80f, 0.60f, 0.40f };

        private readonly int[] _hpThreshStage = new int[2];
        private readonly bool[] _sigUsed = new bool[2];
        private readonly int[] _sigTicksLeft = new int[2];
        private readonly long[] _sigNextTickMs = new long[2];
        private readonly bool[] _heavyWhiffPending = new bool[2];
        private readonly bool[] _heavyConnected = new bool[2];
        private readonly bool[] _heavyUnstop = new bool[2];
        private readonly long[] _heavyStartMs = new long[2];

        private static int CountImpairCharges(int tp, ISkillBridge env)
        {
            int c = env.CountBuffs(tp, "megatron_rotf_hit_impair_charge");
            if (c == 0) c = env.CountBuffs(tp, "impair_charge");
            return c;
        }

        private static void ConsumeImpairCharges(int tp, ISkillBridge env)
        {
            env.ConsumeBuff(tp, "megatron_rotf_hit_impair_charge", 99);
            env.ConsumeBuff(tp, "impair_charge", 99);
        }

        private static void AddImpairCharges(int tp, int count, ISkillBridge env)
        {
            int cur = CountImpairCharges(tp, env);
            int room = 99 - cur;
            if (room <= 0) return;
            int toAdd = (count < room) ? count : room;
            for (int i = 0; i < toAdd; i++)
            {
                env.ApplyBuff(tp, "megatron_rotf_hit_impair_charge");
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _hpThreshStage[playerIndex] = 0;
                _sigUsed[playerIndex] = false;
                _sigTicksLeft[playerIndex] = 0;
                _sigNextTickMs[playerIndex] = 0;
                _heavyWhiffPending[playerIndex] = false;
                _heavyConnected[playerIndex] = false;
                _heavyUnstop[playerIndex] = false;
                _heavyStartMs[playerIndex] = 0;
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                float hpR = env.GetHpRatio(p);
                if (hpR > 0.0f)
                {
                    while (_hpThreshStage[p] < 3 && hpR <= HpThresholds[_hpThreshStage[p]])
                    {
                        _hpThreshStage[p]++;
                        env.SetUnstoppable(p, 4000);
                        env.ApplyBuff(p, "megatron_rotf_hp_unstoppable", 4.0f);
                        env.ApplyBuff(p, "megatron_rotf_hp_unstoppable_vfx", 4.0f);
                        env.Log(string.Format("MEGATRON_ROTF: P{0} HP threshold stage {1} triggered -> 4s Unstoppable",
                            p, _hpThreshStage[p]));
                    }
                }

                // 觉醒技 3 秒分 6 段平缓回复 30% 最大生命值 (5% * 6 = 30%)
                if (_sigTicksLeft[p] > 0 && nowMs >= _sigNextTickMs[p])
                {
                    _sigTicksLeft[p]--;
                    _sigNextTickMs[p] = nowMs + 500;
                    env.Heal(p, env.GetMaxHp(p) * 0.05f);
                }

                if (_heavyWhiffPending[p] && !_heavyConnected[p] &&
                    _heavyStartMs[p] > 0 && nowMs >= _heavyStartMs[p] &&
                    (nowMs - _heavyStartMs[p] >= 600))
                {
                    _heavyWhiffPending[p] = false;
                    if (_heavyUnstop[p])
                    {
                        env.ApplyBuff(p, "megatron_rotf_heavy_whiff_atk", 10.0f);
                        env.Log("MEGATRON_ROTF: P" + p + " heavy whiff while unstoppable -> +40% ATK (10s)");
                    }
                }
            }
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || env == null) return finalDamage;
            if (!Matches(env.GetBotId(targetIndex))) return finalDamage;

            if (!_sigUsed[targetIndex] && env.GetSigLevel(targetIndex) > 0)
            {
                float curHp = env.GetHp(targetIndex);
                float maxHp = env.GetMaxHp(targetIndex);
                if (maxHp > 0.0f && (curHp - finalDamage) < maxHp * 0.10f)
                {
                    // 若致命攻击一次性造成 >= 10% 最大生命值伤害，不触发觉醒技，直接被 KO
                    if ((curHp - finalDamage) <= 0.0f && finalDamage >= maxHp * 0.10f)
                    {
                        _sigUsed[targetIndex] = true;
                        env.Log(string.Format("MEGATRON_ROTF_SIG_BYPASSED: P{0} lethal hit {1:0.0} >= 10% max_hp ({2:0.0}) -> KO allowed",
                            targetIndex, finalDamage, maxHp * 0.10f));
                        return finalDamage;
                    }
                    if ((curHp - finalDamage) <= 1.0f)
                    {
                        finalDamage = (curHp > 1.0f) ? (curHp - 1.0f) : 0.0f;
                    }
                    _sigUsed[targetIndex] = true;
                    _sigTicksLeft[targetIndex] = 6;
                    _sigNextTickMs[targetIndex] = env.NowMs() + 300;
                    env.ApplyBuff(targetIndex, "megatron_rotf_sig_repair", 3.0f);
                    env.Overlay(string.Format("[{0}] 威震天万岁！3秒内恢复30%生命！",
                        targetIndex == 0 ? "电影威震天" : "敌方电影威震天"));
                    env.Log("MEGATRON_ROTF_SIG: P" + targetIndex + " dropped below 10% HP -> 3s 30% repair activated");
                }
            }
            return finalDamage;
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (actionType == 4 || actionType == 0x100)
            {
                _heavyWhiffPending[playerIndex] = true;
                _heavyConnected[playerIndex] = false;
                _heavyStartMs[playerIndex] = env.NowMs();
                _heavyUnstop[playerIndex] = env.IsUnstoppable(playerIndex);
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            if (ap >= 0 && ap < 2 && ctx.AttackLevel == 4 && ctx.IsMissed && _heavyWhiffPending[ap])
            {
                _heavyWhiffPending[ap] = false;
                if (_heavyUnstop[ap])
                {
                    env.ApplyBuff(ap, "megatron_rotf_heavy_whiff_atk", 10.0f);
                    env.Log("MEGATRON_ROTF: P" + ap + " heavy whiff ended while unstoppable -> +40% ATK (10s)");
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (!entered && spLevel == 2)
            {
                // SP2 技能结束后触发 6 秒远程增益 (不命中也可)
                env.ApplyBuff(playerIndex, "megatron_rotf_sp2_ranged_boost", 6.0f);
                env.SetRangedBoost(playerIndex, 6000L, 0.40f, 0.40f);
                env.Log("MEGATRON_ROTF: P" + playerIndex + " SP2 ended -> +40% ranged dmg/speed (6.0s)");
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            if (atkLevel == 4 || atkLevel == 64)
            {
                int opp = 1 - attackerIndex;
                int charges = CountImpairCharges(opp, env);
                if (charges > 0)
                {
                    bonus += 0.05f * (float)charges;
                    return true;
                }
            }
            return false;
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || env == null || !Matches(ctx.OwnerBotId)) return false;
            if (ctx.IsHeavy || ctx.CurrentSpecialIndex == 3)
            {
                int charges = CountImpairCharges(ctx.TargetPlayerIndex, env);
                if (charges > 0)
                {
                    ctx.Chance += 0.05f * (float)charges;
                }
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

            // 显式结算 attack_buff（重击未命中获得的 +40% 攻击增益，上限 3 层）
            int atkStacks = env.CountBuffs(ap, "megatron_rotf_heavy_whiff_atk");
            if (atkStacks > 0)
            {
                if (atkStacks > 3) atkStacks = 3;
                ctx.ModifiedDamage *= (1.0f + 0.40f * (float)atkStacks);
            }

            if (ctx.IsHeavy)
            {
                _heavyConnected[ap] = true;
                _heavyWhiffPending[ap] = false;
            }

            // 1. SP3 第一击施加 20 层伤害电荷 (每层 +5% 暴击几率 -> 拉满 100%)
            if (ctx.SpecialIndex == 3 && ctx.HitIndex == 0)
            {
                AddImpairCharges(tp, 20, env);
                env.ApplyBuff(ap, "megatron_rotf_sp3_crit_rate", 4.0f);
                env.Log("MEGATRON_ROTF: P" + ap + " SP3 hit 0 applied 20 impair charges to P" + tp);
            }

            // 2. SP1 最后一击施加 10 层伤害电荷
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked)
            {
                AddImpairCharges(tp, 10, env);
                env.Log("MEGATRON_ROTF: P" + ap + " SP1 lastHit applied 10 impair charges to P" + tp);
            }
            else if (!ctx.IsBlocked && ctx.SpecialIndex != 3)
            {
                // 3. 所有攻击命中施加 1 层伤害电荷
                AddImpairCharges(tp, 1, env);
            }

            // 4. SP3 最后一击：每层伤害电荷 +2% 暴击伤害并消耗全部电荷
            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                int charges = CountImpairCharges(tp, env);
                if (charges > 0)
                {
                    ctx.ModifiedDamage *= (1.0f + 0.02f * (float)charges);
                    ConsumeImpairCharges(tp, env);
                    env.ApplyBuff(ap, "megatron_rotf_sp3_crit_damage", 2.0f);
                    env.Log(string.Format("MEGATRON_ROTF: P{0} SP3 lastHit consumed {1} impair charges (+{2:0}% crit dmg)",
                        ap, charges, (float)charges * 2.0f));
                }
            }

            // 5. 重击出暴击：消耗全部伤害电荷，每层 +2% 暴击伤害
            if (ctx.IsHeavy && ctx.IsCrit)
            {
                int charges = CountImpairCharges(tp, env);
                if (charges > 0)
                {
                    ctx.ModifiedDamage *= (1.0f + 0.02f * (float)charges);
                    ConsumeImpairCharges(tp, env);
                    env.ApplyBuff(ap, "megatron_rotf_heavy_crit_dmg", 1.5f);
                    env.Log("MEGATRON_ROTF: P" + ap + " heavy crit consumed " + charges + " impair charges");
                }
            }
        }
    }
}

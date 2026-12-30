using System;

namespace Tftf.Skills.Bots
{
    // 黄豹 (Cheetor / cheetor_bw_transmetal) — ported 1:1 from skill_cheetor.c
    public sealed class CheetorSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "cheetor_bw_transmetal"; } }
        public override string DisplayNameZh { get { return "黄豹"; } }

        private readonly bool[] _isHeavyActive = new bool[2];
        private readonly long[] _heavyEndMs = new long[2];
        private readonly float[] _lastRecordedMana = new float[2];
        private readonly bool[] _heavyRangedPierced = new bool[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _isHeavyActive[playerIndex] = false;
                _heavyEndMs[playerIndex] = 0;
                _lastRecordedMana[playerIndex] = 0.0f;
                _heavyRangedPierced[playerIndex] = false;
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (actionType == 4 || actionType == 0x100)
            {
                long nowMs = env.NowMs();
                _isHeavyActive[playerIndex] = true;
                _heavyEndMs[playerIndex] = nowMs + 1500;
                _heavyRangedPierced[playerIndex] = (env.RandomFloat() < 0.35f);
                env.Log(string.Format("CHEETOR_HEAVY_START: P{0} started heavy (pierce={1})",
                    playerIndex, _heavyRangedPierced[playerIndex] ? 1 : 0));
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            // cheetor_signature_feral_strike is a native crit_rate (m=0.4) buff already summed by UnitySkillBridge.GetCritChanceBonus
            return false;
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            if (env.HasBuff(attackerIndex, "cheetor_signature_feral_strike"))
            {
                return true;
            }
            return false;
        }

        public override bool OnRangedPierceCheck(int playerIndex, int atkLevel, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;

            if ((_isHeavyActive[playerIndex] || env.IsHeavyAttacking(playerIndex)) &&
                _heavyRangedPierced[playerIndex])
            {
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;

            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

            if (ctx.IsHeavy)
            {
                _isHeavyActive[ap] = false;
                _heavyEndMs[ap] = 0;
            }

            if (ctx.IsBlocked) return;

            // 1. 近战暴击流血：45% 概率施加 4 秒流血 (65% ATK)
            if (ctx.IsCrit && !ctx.IsRanged)
            {
                if (env.RandomFloat() < 0.45f)
                {
                    env.ApplyBuff(tp, "cheetor_crit_bleed", 4.0f);
                    env.Log("CHEETOR_CRIT_BLEED: P" + ap + " inflicted bleed on P" + tp);
                }
            }

            // 2. 连击充能：L4 或 M2 获得 2.5% 最大能量
            bool isL4 = (ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex == 3));
            bool isM2 = (ctx.ActionType == 2 && env.GetComboMediumIndex(ap) >= 2 && ctx.HitIndex == 0);
            if (!ctx.IsRanged && ctx.SpecialIndex == 0 && (isL4 || isM2))
            {
                env.AddMana(ap, 0.075f);
                env.ApplyBuff(ap, "cheetor_combo_power_gain", 1.0f);
                env.Log(string.Format("CHEETOR_POWER: P{0} {1} hit -> +2.5% max power",
                    ap, isL4 ? "L4" : "M2"));
            }

            // 3. 野生突击期间：无视护甲 (ArmorPenetration = 1.0f)
            if (env.HasBuff(ap, "cheetor_signature_feral_strike"))
            {
                ctx.ArmorPenetration = 1.0f;
            }

            // 4. SP1：阻止修复随流血存在 + 收招 100% 流血 8 秒 (100% ATK)
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "cheetor_sp1_bleed", 8.0f);
                env.ApplyBuff(tp, "cheetor_sp1_heal_block", -1.0f);
                env.Log("CHEETOR_SP1: P" + ap + " applied bleed-bound heal block and 8s bleed on P" + tp);
            }

            // 5. SP2：对手能量越少伤害越高 (最高 +50%)，获得 12 秒 +50% 能量功率
            if (ctx.SpecialIndex == 2)
            {
                float oppRatio = env.GetMana(tp) / 3.0f;
                if (oppRatio < 0.0f) oppRatio = 0.0f;
                if (oppRatio > 1.0f) oppRatio = 1.0f;
                float bonusMult = 0.50f * (1.0f - oppRatio);
                ctx.ModifiedDamage *= (1.0f + bonusMult);
                if (ctx.IsLastHit)
                {
                    env.ApplyBuff(ap, "cheetor_sp2_power_buff", 12.0f);
                    env.Log(string.Format("CHEETOR_SP2: P{0} opp_mana_ratio={1:F2} -> +{2:F0}% dmg & 12s power rate",
                        ap, oppRatio, bonusMult * 100.0f));
                }
            }

            // 6. SP3：对手能量越少伤害越高 (最高 +100%)，能量锁定 10 秒并燃烧 3% 能量
            if (ctx.SpecialIndex == 3)
            {
                float oppRatio = env.GetMana(tp) / 3.0f;
                if (oppRatio < 0.0f) oppRatio = 0.0f;
                if (oppRatio > 1.0f) oppRatio = 1.0f;
                float bonusMult = 1.00f * (1.0f - oppRatio);
                ctx.ModifiedDamage *= (1.0f + bonusMult);
                if (ctx.IsLastHit)
                {
                    env.ApplyBuff(tp, "cheetor_sp3_power_lock", 10.0f);
                    env.SetPowerLock(tp, 10000);
                    env.AddMana(tp, -0.09f);
                    env.ApplyBuff(tp, "cheetor_sp3_power_burn", 0.5f);
                    env.Log(string.Format("CHEETOR_SP3: P{0} opp_mana_ratio={1:F2} -> +{2:F0}% dmg, 10s Power Lock & -3% power",
                        ap, oppRatio, bonusMult * 100.0f));
                }
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;

            int p = ctx.PlayerIndex;
            if (p < 0 || p > 1) return false;

            // 1. 前冲期间或重击过程中未触发穿透时：100% 触发规避远程
            if (ctx.IsRanged && env.IsDashing(p))
            {
                evade = true;
                env.Log("CHEETOR_DASH_EVADE: P" + p + " evaded ranged attack while dashing!");
                return true;
            }
            if (ctx.IsRanged && (_isHeavyActive[p] || env.IsHeavyAttacking(p)) && !_heavyRangedPierced[p])
            {
                evade = true;
                env.Log("CHEETOR_HEAVY_EVADE: P" + p + " evaded ranged attack during heavy!");
                return true;
            }

            // 2. 野生突击状态中：25% 概率规避近战攻击 (双支截断，未掷中显式设为 false)
            if (!ctx.IsRanged && env.HasBuff(p, "cheetor_signature_feral_strike"))
            {
                if (env.RandomFloat() < 0.25f)
                {
                    evade = true;
                    env.Log("CHEETOR_FERAL_MELEE_EVADE: P" + p + " evaded melee attack!");
                }
                else
                {
                    evade = false;
                }
                return true;
            }

            return false;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;

            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
            env.Log("CHEETOR_EVADE_CALLOUT: P" + evaderIndex + " triggered green evade callout");
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;

            string targetBotId = env.GetBotId(ctx.TargetPlayerIndex);

            // 1. 能量守护：黄豹免疫能量流失与能量燃烧
            if (Matches(targetBotId))
            {
                if (ctx.ModifierId.IndexOf("leak", StringComparison.Ordinal) >= 0 ||
                    ctx.ModifierId.IndexOf("drain", StringComparison.Ordinal) >= 0 ||
                    ctx.ModifierId.IndexOf("power_burn", StringComparison.Ordinal) >= 0)
                {
                    ctx.AllowApplication = false;
                    env.Log(string.Format("CHEETOR_IMMUNITY: Blocked '{0}' on Cheetor P{1}",
                        ctx.ModifierId, ctx.TargetPlayerIndex));
                    return true;
                }
            }

            // 2. 野生突击期间：对手无法触发任何技能（无法给自己得增益，也无法给黄豹施加减益）
            if (ctx.ModifierId.StartsWith("gp_", StringComparison.Ordinal) ||
                ctx.ModifierId.StartsWith("gb_", StringComparison.Ordinal) ||
                ctx.ModifierId.StartsWith("sp_callout_", StringComparison.Ordinal) ||
                ctx.ModifierId.StartsWith("sp_ui_", StringComparison.Ordinal))
            {
                return false;
            }

            int opp = 1 - ctx.TargetPlayerIndex;
            if (opp >= 0 && opp < 2 && Matches(env.GetBotId(opp)) &&
                env.HasBuff(opp, "cheetor_signature_feral_strike") &&
                ctx.ModifierId.IndexOf("cheetor_", StringComparison.Ordinal) < 0)
            {
                ctx.AllowApplication = false;
                env.Log(string.Format("CHEETOR_FERAL: Suppressed opponent buff '{0}'", ctx.ModifierId));
                return true;
            }

            if (Matches(targetBotId) &&
                env.HasBuff(ctx.TargetPlayerIndex, "cheetor_signature_feral_strike") &&
                ctx.ModifierId.IndexOf("cheetor_", StringComparison.Ordinal) < 0)
            {
                ctx.AllowApplication = false;
                env.Log(string.Format("CHEETOR_FERAL: Blocked opponent debuff '{0}' on Cheetor P{1}",
                    ctx.ModifierId, ctx.TargetPlayerIndex));
                return true;
            }

            return false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (_isHeavyActive[p])
                {
                    if (!env.IsHeavyAttacking(p) || nowMs >= _heavyEndMs[p])
                    {
                        _isHeavyActive[p] = false;
                        _heavyEndMs[p] = 0;
                    }
                }

                if (Matches(env.GetBotId(p)))
                {
                    int opp = 1 - p;
                    // 若对手流血解除，同步移除 SP1 阻止修复
                    bool targetBleeding = env.HasBuff(opp, "bleed") ||
                                          env.HasBuff(opp, "dmg_bleed") ||
                                          env.HasBuff(opp, "cheetor_sp1_bleed") ||
                                          env.HasBuff(opp, "cheetor_crit_bleed");
                    if (env.HasBuff(opp, "cheetor_sp1_heal_block") && !targetBleeding)
                    {
                        env.ConsumeBuff(opp, "cheetor_sp1_heal_block", 99);
                    }

                    float curMana = env.GetMana(p);
                    int curBars = (int)curMana;
                    int lastBars = (int)_lastRecordedMana[p];
                    if (curBars > lastBars && curBars >= 1 && env.GetSigLevel(p) > 0)
                    {
                        env.ApplyBuff(p, "cheetor_signature_feral_strike", 4.0f);
                        env.ApplyBuff(opp, "cheetor_feral_anti_evade", 4.0f);
                        env.Overlay(string.Format("[{0}] 觉醒技！野生突击激活4秒！",
                            p == 0 ? "黄豹" : "敌方黄豹"));
                        env.Log(string.Format("CHEETOR_FERAL_STRIKE: P{0} filled bar ({1} -> {2}) -> Feral Strike 4.0s",
                            p, lastBars, curBars));
                    }
                    else if (!env.HasBuff(p, "cheetor_signature_feral_strike") && env.HasBuff(opp, "cheetor_feral_anti_evade"))
                    {
                        env.ConsumeBuff(opp, "cheetor_feral_anti_evade", 99);
                    }
                    _lastRecordedMana[p] = curMana;
                }
            }
        }
    }
}

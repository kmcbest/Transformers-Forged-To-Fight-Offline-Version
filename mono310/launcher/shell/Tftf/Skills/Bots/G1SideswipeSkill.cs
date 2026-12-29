using System;

namespace Tftf.Skills.Bots
{
    // 横炮 (G1 Sideswipe / sideswipe_gs) — ported 1:1 from skill_sideswipe.c
    public sealed class G1SideswipeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sideswipe_gs"; } }
        public override string DisplayNameZh { get { return "横炮"; } }

        private readonly int[] _hitCount = new int[2];
        private readonly long[] _lastPowerEvadeMs = new long[2];
        private readonly long[] _lastDashEvadeMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _hitCount[playerIndex] = 0;
                _lastPowerEvadeMs[playerIndex] = 0;
                _lastDashEvadeMs[playerIndex] = 0;
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            // 横炮发起重击：净化自身震击减益
            if (actionType == 4 || actionType == 0x100)
            {
                if (env.HasBuff(playerIndex, "dmg_shock") || env.HasBuff(playerIndex, "shock"))
                {
                    env.ConsumeBuff(playerIndex, "dmg_shock", 99);
                    env.ConsumeBuff(playerIndex, "shock", 99);
                    env.Overlay(string.Format("[{0}] 重击净化！净化自身所有震击！", playerIndex == 0 ? "横炮" : "敌方横炮"));
                    env.Log("SIDESWIPE_HEAVY_PURIFY: P" + playerIndex + " cleansed shock on heavy start");
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            // 1. 横炮作为受击方 (Victim)
            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                if (tp >= 0 && tp < 2)
                {
                    // 累计被7次普通攻击实打中才计数 (防御、特殊技、以及4秒规避倒计时期间不计数)
                    if (ctx.SpecialIndex == 0 && !ctx.IsBlocked && !env.HasBuff(tp, "sideswipe_melee_evade"))
                    {
                        _hitCount[tp]++;
                        if (_hitCount[tp] < 7)
                        {
                            env.ApplyBuff(tp, "sideswipe_evade_counter", -1.0f);
                        }
                        else
                        {
                            // 满 7 次，转化为持续 4 秒的绿色 38% 近战规避增益
                            _hitCount[tp] = 0;
                            env.ConsumeBuff(tp, "sideswipe_evade_counter", 99);
                            env.ApplyBuff(tp, "sideswipe_melee_evade", 4.0f);
                            env.Overlay(string.Format("[{0}] 被击中7次！激活4秒近战规避！", tp == 0 ? "横炮" : "敌方横炮"));
                            env.Log("SIDESWIPE_EVADE_ACTIVATED: P" + tp + " reached 7 hits, gained 4s melee evade (38%)");
                        }
                    }

                    // 被击倒 (非格挡重击或非格挡特殊技末击) 失去 5 层暴击率增益
                    if (!ctx.IsBlocked && (ctx.IsHeavy || (ctx.SpecialIndex > 0 && ctx.IsLastHit)))
                    {
                        if (env.HasBuff(tp, "sideswipe_crit_rate_stack"))
                        {
                            env.ConsumeBuff(tp, "sideswipe_crit_rate_stack", 5);
                            env.Overlay(string.Format("[{0}] 被击倒！失去最多5层暴击率增益！", tp == 0 ? "横炮" : "敌方横炮"));
                            env.Log(string.Format("SIDESWIPE_KD_LOSS: P{0} knocked down (heavy={1} sp={2} last={3}), lost up to 5 crit rate stacks",
                                tp, ctx.IsHeavy ? 1 : 0, ctx.SpecialIndex, ctx.IsLastHit ? 1 : 0));
                        }
                    }
                }
            }

            // 2. 横炮作为攻击方 (Attacker)
            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;
                if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

                // 暴击获得 1 层永久 3.8% 暴击率增益
                if (ctx.IsCrit && env.CountBuffs(ap, "sideswipe_crit_rate_stack") < 10)
                {
                    env.ApplyBuff(ap, "sideswipe_crit_rate_stack", -1.0f);
                    env.Log("SIDESWIPE_CRIT_STACK: P" + ap + " gained 1 stack of crit rate (+3.8%)");
                }

                // 重击命中：刷新所有暴伤增益持续时间
                if (ctx.IsHeavy)
                {
                    if (env.HasBuff(ap, "sideswipe_evade_dash_crit_damage"))
                    {
                        env.ApplyBuff(ap, "sideswipe_evade_dash_crit_damage", 6.0f);
                        env.Overlay(string.Format("[{0}] 重击刷新！暴击伤害倒计时重置！", ap == 0 ? "横炮" : "敌方横炮"));
                    }
                }

                // SP1 末击 40% 概率眩晕
                if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    if (env.RandomFloat() < 0.40f)
                    {
                        env.ApplyBuff(tp, "sideswipe_s1_stun");
                        env.Log("SIDESWIPE_SP1_STUN: last hit stunned P" + tp);
                    }
                }

                // SP2 命中：获得 8 秒 35% 近战规避增益，末击 100% 燃烧
                if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                {
                    env.ApplyBuff(ap, "sideswipe_s2_melee_evade", 8.0f);
                    env.Overlay(string.Format("[{0}] SP2 近战规避！获得8秒规避增益！", ap == 0 ? "横炮" : "敌方横炮"));
                    env.Log("SIDESWIPE_SP2_EVADE: P" + ap + " gained 8s melee evade (35%)");
                    if (!ctx.IsBlocked)
                    {
                        env.ApplyBuff(tp, "sideswipe_s2_burn");
                        env.Log("SIDESWIPE_SP2_BURN: last hit burned P" + tp);
                    }
                }

                // SP3 末击 100% 燃烧
                if (ctx.SpecialIndex == 3 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    env.ApplyBuff(tp, "sideswipe_s3_burn");
                    env.Log("SIDESWIPE_SP3_BURN: last hit burned P" + tp);
                }
            }
        }

        public override void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            env.Log("SIDESWIPE_DODGE_ENTER: P" + playerIndex + " entered dodge stance");
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p >= 2) return false;

            // 仅规避近战攻击 (普通近战与 SP1/SP2 近战攻击)
            if (!ctx.IsRanged)
            {
                bool hasPassive = env.HasBuff(p, "sideswipe_melee_evade");
                bool hasSp2 = env.HasBuff(p, "sideswipe_s2_melee_evade");
                if (hasPassive)
                {
                    if (env.RandomFloat() < 0.38f)
                    {
                        evade = true;
                        env.Log("SIDESWIPE_MELEE_EVADE: P" + p + " evaded melee hit (38% chance)");
                        return true;
                    }
                }
                if (hasSp2)
                {
                    if (env.RandomFloat() < 0.35f)
                    {
                        evade = true;
                        env.Log("SIDESWIPE_S2_EVADE: P" + p + " evaded melee hit (35% chance)");
                        return true;
                    }
                }
                if (hasPassive || hasSp2)
                {
                    evade = false;
                    return true; // dual-branch truncation
                }
            }
            return false;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
            env.Log("SIDESWIPE_EVADE_CALLOUT: P" + evaderIndex + " triggered green evade callout");
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (spLevel == 1)
            {
                if (entered)
                {
                    env.ApplyBuff(playerIndex, "sideswipe_s1_crit_rate", 5.0f);
                    env.Log("SIDESWIPE_SP1: P" + playerIndex + " entered SP1 -> +25.5% crit rate active during SP1");
                }
                else
                {
                    env.ConsumeBuff(playerIndex, "sideswipe_s1_crit_rate", 99);
                    env.Log("SIDESWIPE_SP1: P" + playerIndex + " exited SP1 -> cleared sideswipe_s1_crit_rate");
                }
            }
            else if (spLevel == 2 && entered)
            {
                env.ApplyBuff(playerIndex, "sideswipe_s2_melee_evade", 8.0f);
                env.Log("SIDESWIPE_SP2_EVADE: P" + playerIndex + " entered SP2 -> gained 8s melee evade (35%)");
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed) return;
            if (!Matches(ctx.TargetBotId)) return;

            int tp = ctx.TargetIndex;
            int ap = ctx.AttackerIndex;
            if (tp < 0 || tp >= 2 || ap < 0 || ap >= 2) return;

            long nowMs = env.NowMs();
            long backMs = env.GetLastBackdashMs(tp);
            long sideMs = env.GetLastSidestepMs(tp);
            long lastDodgeMs = (backMs > sideMs) ? backMs : sideMs;

            // 校验横炮自身在最近 850ms 内确实做过闪避动作 (或原生旗标明确标记 Evaded/Avoided)，且自身不在前冲/重击收招中
            if (env.IsDashAttacking(tp) || env.IsHeavyAttacking(tp)) return;
            bool explicitEvadeFlag = (ctx.Flags & (HitResultFlagBits.Evaded | HitResultFlagBits.Avoided)) != 0;
            bool activeDodgeWindow = (lastDodgeMs > 0 && nowMs >= lastDodgeMs && (nowMs - lastDodgeMs <= 850));
            if (!explicitEvadeFlag && !activeDodgeWindow) return;

            int al = ctx.AttackLevel;
            bool isRangedAttack = (al == 8 || (al == 4 && env.BotHasRangedHeavy(ctx.AttackerBotId)));
            if (isRangedAttack)
            {
                if (_lastPowerEvadeMs[tp] == 0 || (nowMs >= _lastPowerEvadeMs[tp] && nowMs - _lastPowerEvadeMs[tp] >= 1200))
                {
                    _lastPowerEvadeMs[tp] = nowMs;
                    env.ApplyBuff(tp, "sideswipe_evade_ranged_power", 1.0f);
                    env.Overlay(string.Format("[{0}] 极限闪避远程！获得13%最大能量 (1秒)！", tp == 0 ? "横炮" : "敌方横炮"));
                    env.Log(string.Format("SIDESWIPE_EVADE_RANGED: P{0} evaded ranged attack (al={1} ev={2} flags=0x{3:X}), applied +13% power_gain",
                        tp, al, ctx.EventId, ctx.Flags));
                }
                return;
            }

            // 闪避对方前冲攻击 (Dash Attack 以 AttackLevel.Medium = 2 结算)
            bool isDashAttack = (al == 2 && (env.IsDashAttacking(ap) || !env.IsInCombo(ap)));
            if (isDashAttack && (env.IsDashAttacking(ap) ||
                                 (env.GetLastDashMs(ap) > 0 && nowMs >= env.GetLastDashMs(ap) &&
                                  nowMs - env.GetLastDashMs(ap) <= 900)))
            {
                if (_lastDashEvadeMs[tp] == 0 || (nowMs >= _lastDashEvadeMs[tp] && nowMs - _lastDashEvadeMs[tp] >= 800))
                {
                    _lastDashEvadeMs[tp] = nowMs;
                    env.ApplyBuff(tp, "sideswipe_evade_dash_crit_damage", 6.0f);
                    env.Overlay(string.Format("[{0}] 闪避冲锋！暴击伤害提升+108%！", tp == 0 ? "横炮" : "敌方横炮"));
                    env.Log(string.Format("SIDESWIPE_EVADE_DASH: P{0} evaded dash (al={1} ev={2}), applied +108% crit dmg (6s)",
                        tp, al, ctx.EventId));
                }
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (ctx.ModifierId == "sideswipe_signature_max_thrust" &&
                ctx.TargetPlayerIndex >= 0 && ctx.TargetPlayerIndex < 2 &&
                Matches(env.GetBotId(ctx.TargetPlayerIndex)) &&
                env.GetSigLevel(ctx.TargetPlayerIndex) <= 0)
            {
                ctx.AllowApplication = false;
                return true;
            }
            return false;
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (!Matches(ctx.OwnerBotId)) return false;

            if (ctx.ModifierId.IndexOf("sideswipe_signature_max_thrust", StringComparison.Ordinal) >= 0 &&
                env.GetSigLevel(ctx.OwnerPlayerIndex) <= 0)
            {
                rollResult = false;
                return true;
            }

            // SP1 仅最后一击闪踢眩晕; SP2 和 SP3 仅最后一击燃烧
            if (ctx.ModifierId.IndexOf("sideswipe_s1_stun", StringComparison.Ordinal) >= 0 ||
                ctx.ModifierId.IndexOf("sideswipe_s2_burn", StringComparison.Ordinal) >= 0 ||
                ctx.ModifierId.IndexOf("sideswipe_s3_burn", StringComparison.Ordinal) >= 0)
            {
                if (!ctx.CurrentHitIsLast)
                {
                    env.Log("SIDESWIPE_GATE: non-last hit, skip roll: " + ctx.ModifierId);
                    rollResult = false;
                    return true;
                }
            }
            // SP3 驱散: 除最后一击外，每一击概率驱散
            if (ctx.ModifierId.IndexOf("sideswipe_s3_nullify", StringComparison.Ordinal) >= 0)
            {
                if (ctx.CurrentHitIsLast)
                {
                    env.Log("SIDESWIPE_GATE: last hit, skip nullify roll: " + ctx.ModifierId);
                    rollResult = false;
                    return true;
                }
            }

            return false;
        }
    }
}

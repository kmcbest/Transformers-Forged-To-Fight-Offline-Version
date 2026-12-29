using System;

namespace Tftf.Skills.Bots
{
    // 幻影 (Mirage / mirage_gs_deluxe2016) — ported 1:1 from skill_mirage.c
    public sealed class MirageSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "mirage_gs_deluxe2016"; } }
        public override string DisplayNameZh { get { return "幻影"; } }

        private readonly bool[] _heavyActive = new bool[2];
        private readonly long[] _heavyEndMs = new long[2];
        private readonly int[] _incapAppliedCnt = new int[2];
        private readonly long[] _pfCdEndMs = new long[2];
        private readonly int[] _spLevel = new int[2];
        private readonly long[] _sp2EnterMs = new long[2];
        private readonly bool[] _sp2Hit0Done = new bool[2];
        private readonly bool[] _sp1SpeedActive = new bool[2];
        private readonly int[] _agilityLastEvId = new int[2];
        private readonly long[] _agilityLastMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _heavyActive[playerIndex] = false;
            _heavyEndMs[playerIndex] = 0;
            _incapAppliedCnt[playerIndex] = 0;
            _pfCdEndMs[playerIndex] = 0;
            _spLevel[playerIndex] = 0;
            _sp2EnterMs[playerIndex] = 0;
            _sp2Hit0Done[playerIndex] = false;
            _sp1SpeedActive[playerIndex] = false;
            _agilityLastEvId[playerIndex] = 0;
            _agilityLastMs[playerIndex] = 0;
            if (env != null)
                env.SetRangedBoost(playerIndex, 0L, 0.0f, 0.0f);
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (actionType == 4 || actionType == 0x100)
            {
                _heavyActive[playerIndex] = true;
                _heavyEndMs[playerIndex] = env.NowMs() + 1500L;
                if (!env.HasBuff(playerIndex, "mirage_heavy_range_evade"))
                    env.ApplyBuff(playerIndex, "mirage_heavy_range_evade", 1.5f);

                // 重击净化所有燃烧伤害
                if (env.HasBuff(playerIndex, "burn") || env.HasBuff(playerIndex, "dmg_burn") || env.IsBurning(playerIndex))
                {
                    env.ConsumeBuff(playerIndex, "burn", 99);
                    env.ConsumeBuff(playerIndex, "dmg_burn", 99);
                    env.Log("MIRAGE_HEAVY: P" + playerIndex + " purified all burn debuffs");
                }
            }
        }

        public override bool OnRangedPierceCheck(int playerIndex, int atkLevel, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;
            return _heavyActive[playerIndex] || env.IsHeavyAttacking(playerIndex);
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (ctx.ModifierId.StartsWith("mirage_kers_", StringComparison.Ordinal) &&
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
            if (ctx.ModifierId.StartsWith("mirage_kers_", StringComparison.Ordinal) &&
                env.GetSigLevel(ctx.OwnerPlayerIndex) <= 0)
            {
                rollResult = false;
                return true;
            }
            return false;
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            if (env.GetSigLevel(attackerIndex) <= 0) return false;

            // K.E.R.S SP2: 近战攻击变得无法防御 (19s)，包含 SP2 自身末击近战飞踢与常规近战
            if (!env.HasBuff(attackerIndex, "mirage_kers_sp2_unblockable"))
                return false;

            if (env.IsSpecialAttacking(attackerIndex))
            {
                if (_spLevel[attackerIndex] == 2)
                {
                    long nowMs = env.NowMs();
                    bool hit1Window = _sp2Hit0Done[attackerIndex] ||
                                      (_sp2EnterMs[attackerIndex] > 0 && nowMs >= _sp2EnterMs[attackerIndex] &&
                                       (nowMs - _sp2EnterMs[attackerIndex] >= 750L));
                    if (hit1Window)
                    {
                        unblockable = true;
                        return true;
                    }
                }
                return false;
            }

            if (!env.IsHeavyAttacking(attackerIndex) &&
                env.GetCurrentAction(attackerIndex) != 8)
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;

            if (env.HasBuff(playerIndex, "mirage_power_flow"))
            {
                mult *= 1.30f;
                return true;
            }
            return false;
        }

        private void ClearTacticalModes(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            env.ConsumeBuff(playerIndex, "mirage_mode_disruption", 99);
            env.ConsumeBuff(playerIndex, "mirage_mode_incapacitation", 99);
            env.ConsumeBuff(playerIndex, "mirage_mode_agility", 99);
            env.ConsumeBuff(playerIndex, "mirage_kers_sp1_speed", 99);
            env.ConsumeBuff(playerIndex, "mirage_kers_sp2_unblockable", 99);
            env.ConsumeBuff(playerIndex, "mirage_kers_sp3_atk", 99);
            _sp1SpeedActive[playerIndex] = false;
            env.SetRangedBoost(playerIndex, 0L, 0.0f, 0.0f);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (!entered)
            {
                _spLevel[playerIndex] = 0;
                _sp2EnterMs[playerIndex] = 0;
                _sp2Hit0Done[playerIndex] = false;
                return;
            }

            if (spLevel < 1 || spLevel > 3) return;
            _spLevel[playerIndex] = spLevel;
            if (spLevel == 2)
            {
                _sp2EnterMs[playerIndex] = env.NowMs();
                _sp2Hit0Done[playerIndex] = false;
            }

            // 1. 幻影发动特殊技：自动退出能量模式 + 清理上一模式的紫色/K.E.R.S橙色图标 + 激活新模式
            env.ConsumeBuff(playerIndex, "mirage_power_flow", 99);
            env.ConsumeBuff(playerIndex, "mirage_power_flow_cd", 99);
            _pfCdEndMs[playerIndex] = 0;

            ClearTacticalModes(playerIndex, env);

            bool hasSig = env.GetSigLevel(playerIndex) > 0;
            if (spLevel == 1)
            {
                if (hasSig)
                {
                    env.ApplyBuff(playerIndex, "mirage_kers_sp1_speed", 19.0f);
                    env.SetRangedBoost(playerIndex, 19000L, 0.0f, 0.50f);
                    _sp1SpeedActive[playerIndex] = true;
                }
                env.ApplyBuff(playerIndex, "mirage_mode_disruption");
                env.Log("MIRAGE_SP1: P" + playerIndex + " Disruption Mode (exited Power Flow, kers=" + hasSig + ")");
            }
            else if (spLevel == 2)
            {
                if (hasSig)
                    env.ApplyBuff(playerIndex, "mirage_kers_sp2_unblockable", 19.0f);
                env.ApplyBuff(playerIndex, "mirage_mode_incapacitation");
                env.Log("MIRAGE_SP2: P" + playerIndex + " Incapacitation Mode (exited Power Flow, kers=" + hasSig + ")");
            }
            else if (spLevel == 3)
            {
                if (hasSig)
                    env.ApplyBuff(playerIndex, "mirage_kers_sp3_atk", 19.0f);
                env.ApplyBuff(playerIndex, "mirage_mode_agility");
                env.Log("MIRAGE_SP3: P" + playerIndex + " Agility Mode (exited Power Flow, kers=" + hasSig + ")");
            }
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2 || !entered || spLevel < 1 || spLevel > 3 || env == null) return;
            int selfP = 1 - opponentIndex;
            if (Matches(env.GetBotId(selfP)))
            {
                env.ApplyBuff(selfP, "mirage_special_shield");
                env.Log("MIRAGE_SHIELD: P" + opponentIndex + " activated SP" + spLevel + " -> P" + selfP + " gained Special Shield");
            }
        }

        private void GrantAgilityAtk(int evaderPlayerIndex, string reason, ISkillBridge env)
        {
            if (evaderPlayerIndex < 0 || evaderPlayerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(evaderPlayerIndex))) return;
            if (!env.HasBuff(evaderPlayerIndex, "mirage_mode_agility")) return;

            long nowMs = env.NowMs();
            if (_agilityLastMs[evaderPlayerIndex] > 0 && nowMs >= _agilityLastMs[evaderPlayerIndex] &&
                (nowMs - _agilityLastMs[evaderPlayerIndex] < 250L))
                return;

            int cur = env.CountBuffs(evaderPlayerIndex, "mirage_agility_atk_stack");
            if (cur >= 20) return;

            _agilityLastMs[evaderPlayerIndex] = nowMs;
            env.ApplyBuff(evaderPlayerIndex, "mirage_agility_atk_stack", -1.0f);
            int after = env.CountBuffs(evaderPlayerIndex, "mirage_agility_atk_stack");
            env.Overlay(string.Format("[{0}] 敏捷极限闪避！获得15%永久攻击 ({1}/20)",
                evaderPlayerIndex == 0 ? "幻影" : "敌方幻影", after));
            env.Log(string.Format("MIRAGE_AGILITY: P{0} dodged ({1}) -> +15% permanent ATK stack ({2}/20)",
                evaderPlayerIndex, string.IsNullOrEmpty(reason) ? "evade" : reason, after));
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            GrantAgilityAtk(evaderIndex, "passive_evade", env);
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && _spLevel[ap] == 2)
                _sp2Hit0Done[ap] = true;

            if (!ctx.IsMissed || tp < 0 || tp >= 2) return;
            if (!Matches(ctx.TargetBotId)) return;
            if (!env.HasBuff(tp, "mirage_mode_agility")) return;
            if (env.IsDashAttacking(tp) || env.IsHeavyAttacking(tp)) return;

            long nowMs = env.NowMs();
            long backMs = env.GetLastBackdashMs(tp);
            long sideMs = env.GetLastSidestepMs(tp);
            long lastDodgeMs = (backMs > sideMs) ? backMs : sideMs;

            bool explicitEvadeFlag = (ctx.Flags & (HitResultFlagBits.Evaded | HitResultFlagBits.Avoided)) != 0u;
            bool activeDodgeWindow = lastDodgeMs > 0 && nowMs >= lastDodgeMs && (nowMs - lastDodgeMs <= 850L);
            if (!explicitEvadeFlag && !activeDodgeWindow) return;

            if (ctx.EventId > 1 && ctx.EventId == _agilityLastEvId[tp]) return;
            _agilityLastEvId[tp] = ctx.EventId;
            GrantAgilityAtk(tp, "well_timed_dodge", env);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 0. 对持有 mirage_incap_atk_debuff 的任意攻击方扣减攻击 (-4.75%/层, 最多15层)
            if (ap >= 0 && ap < 2)
            {
                int incapStacks = env.CountBuffs(ap, "mirage_incap_atk_debuff");
                if (incapStacks > 15) incapStacks = 15;
                if (incapStacks > 0)
                {
                    float mult = 1.0f - 0.0475f * (float)incapStacks;
                    if (mult < 0.10f) mult = 0.10f;
                    float oldDmg = ctx.ModifiedDamage;
                    ctx.ModifiedDamage *= mult;
                    env.Log(string.Format("MIRAGE_INCAP_ATK_DEBUFF: P{0} weakened x{1:0.000} ({2:0.0} -> {3:0.0}, stacks={4})",
                        ap, mult, oldDmg, ctx.ModifiedDamage, incapStacks));
                }
            }

            // 1. 幻影作为防守方：特殊护盾降低 90% 远程伤害与 90% 暴击伤害；被对手击中退出战术模式并回到能量模式
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
            {
                if (env.HasBuff(tp, "mirage_special_shield"))
                {
                    if (ctx.IsRanged)
                        ctx.ModifiedDamage *= 0.10f;
                    else if (ctx.IsCrit)
                        ctx.ModifiedDamage *= 0.70f;
                }

                if (!ctx.IsBlocked)
                {
                    if (ctx.IsHeavy || (ctx.SpecialIndex > 0 && ctx.IsLastHit))
                        env.ConsumeBuff(tp, "mirage_special_shield", 99);
                    bool inSpMode = env.HasBuff(tp, "mirage_mode_disruption") ||
                                    env.HasBuff(tp, "mirage_mode_incapacitation") ||
                                    env.HasBuff(tp, "mirage_mode_agility");
                    if (inSpMode)
                    {
                        ClearTacticalModes(tp, env);
                        env.ConsumeBuff(tp, "mirage_power_flow_cd", 99);
                        _pfCdEndMs[tp] = 0;
                        if (!env.HasBuff(tp, "mirage_power_flow"))
                            env.ApplyBuff(tp, "mirage_power_flow");
                        env.Overlay(string.Format("[{0}] 受击切换！退出战术模式并恢复能量涌动！",
                            tp == 0 ? "幻影" : "敌方幻影"));
                        env.Log("MIRAGE_POWER_FLOW: P" + tp + " struck -> exited tactical mode and restored Power Flow Mode");
                    }
                    else if (ctx.IsHeavy || (ctx.SpecialIndex > 0 && ctx.IsLastHit))
                    {
                        if (env.HasBuff(tp, "mirage_power_flow"))
                        {
                            env.ConsumeBuff(tp, "mirage_power_flow", 99);
                            env.ApplyBuff(tp, "mirage_power_flow_cd", 15.0f);
                            _pfCdEndMs[tp] = env.NowMs() + 15000L;
                            env.Log("MIRAGE_POWER_FLOW: P" + tp + " knocked down -> Power Flow 15s cooldown");
                        }
                    }
                }
            }

            if (ap < 0 || ap >= 2 || !Matches(ctx.AttackerBotId)) return;

            // 1b. 按场上 K.E.R.S SP3 (+90%) 与敏捷极限闪避叠层 (+15%/层, 最多20层) 实时缩放攻击伤害
            {
                int sp3AtkCnt = (env.GetSigLevel(ap) > 0 && env.HasBuff(ap, "mirage_kers_sp3_atk")) ? 1 : 0;
                int agilStacks = env.CountBuffs(ap, "mirage_agility_atk_stack");
                if (agilStacks > 20) agilStacks = 20;
                float atkBonus = 0.90f * (float)sp3AtkCnt + 0.15f * (float)agilStacks;
                if (atkBonus > 0.0f)
                {
                    float oldDmg = ctx.ModifiedDamage;
                    ctx.ModifiedDamage *= (1.0f + atkBonus);
                    env.Log(string.Format("MIRAGE_ATK_BOOST: P{0} dmg boosted x{1:0.00} ({2:0.0} -> {3:0.0}, kers_sp3={4} agility={5})",
                        ap, 1.0f + atkBonus, oldDmg, ctx.ModifiedDamage, sp3AtkCnt, agilStacks));
                }
            }

            if (_spLevel[ap] == 2 && ctx.SpecialIndex == 2 && !ctx.IsLastHit)
                _sp2Hit0Done[ap] = true;

            if (ctx.IsHeavy)
            {
                _heavyActive[ap] = false;
                _heavyEndMs[ap] = 0;
                env.ConsumeBuff(ap, "mirage_heavy_range_evade", 99);
            }

            if (tp < 0 || tp >= 2) return;

            // 2. 破坏模式 (Disruption): 远程命中或被防 60% 概率扣除对手 9% 最大能量 (0.27 格) 并触发"能量燃烧"效果
            if (ctx.IsRanged && env.HasBuff(ap, "mirage_mode_disruption"))
            {
                float roll = env.RandomFloat();
                if (roll < 0.60f)
                {
                    env.AddMana(tp, -0.27f);
                    env.ApplyBuff(tp, ctx.IsBlocked ? "mirage_disrupt_drain_block" : "mirage_disrupt_drain_hit", 0.5f);
                    env.Overlay(string.Format("[{0}] 能量燃烧！扣除对手9%最大能量！",
                        ap == 0 ? "幻影" : "敌方幻影"));
                    env.Log(string.Format("MIRAGE_DISRUPTION: P{0} ranged burned 9% max power on P{1} (blk={2} roll={3:0.00} < 0.60)",
                        ap, tp, ctx.IsBlocked ? 1 : 0, roll));
                }
                else
                {
                    env.Log(string.Format("MIRAGE_DISRUPTION_MISS: P{0} ranged burn missed on P{1} (blk={2} roll={3:0.00} >= 0.60)",
                        ap, tp, ctx.IsBlocked ? 1 : 0, roll));
                }
            }

            // 3. 失能模式 (Incapacitation): 近战(含SP近战)非格挡每击 -4.75% 攻击力(20s, 上限15层)，每满 7 层眩晕 1.5s
            if (!ctx.IsBlocked && !ctx.IsRanged &&
                env.HasBuff(ap, "mirage_mode_incapacitation"))
            {
                env.ApplyBuff(tp, "mirage_incap_atk_debuff", 20.0f);
                _incapAppliedCnt[tp]++;
                if (_incapAppliedCnt[tp] % 7 == 0)
                {
                    env.ApplyBuff(tp, "mirage_incap_stun", 1.5f);
                    env.StunPlayer(tp, 1.5f);
                    env.Log("MIRAGE_INCAP: P" + ap + " hit 7th stack -> stunned P" + tp + " (1.5s)");
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (_heavyActive[p] && (!env.IsHeavyAttacking(p) || nowMs >= _heavyEndMs[p]))
                {
                    _heavyActive[p] = false;
                    _heavyEndMs[p] = 0;
                    env.ConsumeBuff(p, "mirage_heavy_range_evade", 99);
                }
                if (Matches(env.GetBotId(p)))
                {
                    if (_sp1SpeedActive[p] && !env.HasBuff(p, "mirage_kers_sp1_speed"))
                    {
                        _sp1SpeedActive[p] = false;
                        env.SetRangedBoost(p, 0L, 0.0f, 0.0f);
                    }
                    if (env.HasBuff(p, "mirage_power_flow_cd") && _pfCdEndMs[p] == 0)
                    {
                        _pfCdEndMs[p] = nowMs + 15000L;
                    }
                    else if (_pfCdEndMs[p] > 0 && nowMs >= _pfCdEndMs[p])
                    {
                        _pfCdEndMs[p] = 0;
                        env.ConsumeBuff(p, "mirage_power_flow_cd", 99);
                        env.ApplyBuff(p, "mirage_power_flow");
                        env.Log("MIRAGE_POWER_FLOW: P" + p + " 15s CD finished -> restored Power Flow");
                    }
                }
            }
        }
    }
}

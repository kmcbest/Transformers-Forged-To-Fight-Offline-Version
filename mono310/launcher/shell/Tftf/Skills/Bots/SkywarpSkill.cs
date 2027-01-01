using System;

namespace Tftf.Skills.Bots
{
    // 闹翻天 (Skywarp) — ported 1:1 from skill_skywarp.c
    public sealed class SkywarpSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "skywarp_gs_leader2015"; } }
        public override string DisplayNameZh { get { return "闹翻天"; } }

        private readonly int[] _charges = new int[2];
        private readonly long[] _lastChargeMs = new long[2];
        private static readonly bool[] _teleportActive = new bool[2];
        private readonly long[] _lastEvadeSpMs = new long[2];
        private readonly long[] _lastCutAndRunMs = new long[2];
        private readonly bool[] _powerFlowDone = new bool[2];

        public static bool IsTeleportActive(int playerIndex)
        {
            return playerIndex >= 0 && playerIndex < 2 && _teleportActive[playerIndex];
        }

        private void SyncChargeCountdown(int p, long nowMs, ISkillBridge env)
        {
            if (env == null || p < 0 || p >= 2) return;
            env.ConsumeBuff(p, "skywarp_teleport_charge_cd", 99);
            if (_charges[p] < 3)
            {
                _lastChargeMs[p] = nowMs;
                env.ApplyBuff(p, "skywarp_teleport_charge_cd", 8.0f);
            }
        }

        private void AddCharge(int p, string reason, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (_charges[p] < 3)
            {
                _charges[p]++;
                env.ApplyBuff(p, "skywarp_teleport_charge_start");
                env.Overlay("[" + (p == 0 ? "闹翻天" : "敌方闹翻天") + "] 获得传送充能 (" + _charges[p] + "/3层)");
                env.Log(string.Format("SKYWARP_CHARGE_ADD: P{0} charges={1} ({2})", p, _charges[p], reason));
                if (_charges[p] >= 3)
                    env.ConsumeBuff(p, "skywarp_teleport_charge_cd", 99);
            }
        }

        private void LoseCharge(int p, string reason, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (_charges[p] > 0)
            {
                bool wasFull = _charges[p] >= 3;
                _charges[p]--;
                env.ConsumeBuff(p, "skywarp_teleport_charge_start", 1);
                env.Overlay("[" + (p == 0 ? "闹翻天" : "敌方闹翻天") + "] 消耗/丢失传送充能 (剩余" + _charges[p] + "层)");
                env.Log(string.Format("SKYWARP_CHARGE_LOSE: P{0} charges={1} ({2})", p, _charges[p], reason));
                if (wasFull)
                    SyncChargeCountdown(p, env.NowMs(), env);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _charges[playerIndex] = 0;
            _lastChargeMs[playerIndex] = env != null ? env.NowMs() : 0;
            _teleportActive[playerIndex] = false;
            _lastEvadeSpMs[playerIndex] = 0;
            _lastCutAndRunMs[playerIndex] = 0;
            _powerFlowDone[playerIndex] = false;
            if (env != null)
            {
                env.ConsumeBuff(playerIndex, "skywarp_teleport_charge_start", 99);
                env.ConsumeBuff(playerIndex, "skywarp_teleport_charge_cd", 99);
                env.ConsumeBuff(playerIndex, "skywarp_teleport_crit_rate", 99);
                env.ConsumeBuff(playerIndex, "skywarp_teleport_unblockable", 99);
                env.ConsumeBuff(playerIndex, "skywarp_sp1_burn_state", 99);
                env.ConsumeBuff(playerIndex, "skywarp_sp3_power_flow", 99);
                if (Matches(env.GetBotId(playerIndex)))
                    env.ApplyBuff(playerIndex, "skywarp_teleport_charge_cd", 8.0f);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (_charges[p] >= 3)
                {
                    _lastChargeMs[p] = nowMs;
                    continue;
                }
                if (_lastChargeMs[p] == 0)
                {
                    SyncChargeCountdown(p, nowMs, env);
                    continue;
                }
                if (nowMs >= _lastChargeMs[p] + 8000)
                {
                    _lastChargeMs[p] = nowMs;
                    AddCharge(p, "8s_periodic", env);
                    if (_charges[p] < 3)
                        SyncChargeCountdown(p, nowMs, env);
                }
                else if (!env.HasBuff(p, "skywarp_teleport_charge_cd"))
                {
                    float remSec = (float)((_lastChargeMs[p] + 8000) - nowMs) / 1000.0f;
                    if (remSec > 0.2f)
                        env.ApplyBuff(p, "skywarp_teleport_charge_cd", remSec);
                }
            }
        }

        public override string OnOverrideMoveName(int playerIndex, string moveName, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || string.IsNullOrEmpty(moveName)) return null;
            if (_charges[playerIndex] > 0)
            {
                if (moveName == "move_skywarp_special_01") return "move_skywarp_special_01_alt";
                if (moveName == "move_skywarp_special_02") return "move_skywarp_special_02_alt";
            }
            return null;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (env == null || playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered && (spLevel == 1 || spLevel == 2))
            {
                if (_charges[playerIndex] > 0)
                {
                    _teleportActive[playerIndex] = true;
                    env.ApplyBuff(playerIndex, "skywarp_teleport_crit_rate", 4.0f);
                    env.ApplyBuff(playerIndex, "skywarp_teleport_unblockable", 4.0f);
                    env.ConsumeBuff(playerIndex, "dmg_shock", 99);
                    env.ApplyBuff(playerIndex, "skywarp_cleanse_shock", 0.5f);
                    env.Overlay("[" + (playerIndex == 0 ? "闹翻天" : "敌方闹翻天") + "] 传送攻击！暴击+27% 不可防御 净化震击！");
                    env.Log(string.Format("SKYWARP_TELEPORT_ATK: P{0} SP{1} activated (charges={2})",
                        playerIndex, spLevel, _charges[playerIndex]));
                }
                else
                {
                    _teleportActive[playerIndex] = false;
                }
            }
            else if (!entered)
            {
                if (_teleportActive[playerIndex])
                {
                    _teleportActive[playerIndex] = false;
                    env.ConsumeBuff(playerIndex, "skywarp_teleport_crit_rate", 99);
                    env.ConsumeBuff(playerIndex, "skywarp_teleport_unblockable", 99);
                }
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (env == null || attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            if (_teleportActive[attackerIndex])
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (env == null || playerIndex < 0 || playerIndex >= 2) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;
            if (env.HasBuff(playerIndex, "skywarp_sp3_power_flow"))
            {
                mult *= 1.15f;
                return true;
            }
            return false;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (env == null || attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            if (_teleportActive[attackerIndex] && (atkLevel == 16 || atkLevel == 32))
            {
                bonus += 0.27f;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;

            // 1. 闹翻天作为攻击方
            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                // a) 传送攻击 50% 概率施加 8 秒能量锁定
                if (ap >= 0 && ap < 2 && _teleportActive[ap] && (ctx.SpecialIndex == 1 || ctx.SpecialIndex == 2))
                {
                    if (env.RandomFloat() < 0.50f)
                    {
                        env.ApplyBuff(tp, "skywarp_teleport_power_lock", 8.0f);
                        env.Log("SKYWARP_TELEPORT_LOCK: P" + ap + " applied power lock on P" + tp);
                    }
                }

                // b) SP1 能量燃烧状态期间：普通远程或远程重击命中/被防扣除对手最大能量 8% (0.24 格)
                bool isBasicRangedOrHeavy = ctx.ActionType == 8 || ctx.ActionType == 4 ||
                                            (ctx.SpecialIndex == 0 && (ctx.IsRanged || ctx.IsHeavy));
                if (isBasicRangedOrHeavy && env.HasBuff(ap, "skywarp_sp1_burn_state"))
                {
                    env.AddMana(tp, -0.24f);
                    env.ApplyBuff(tp, "skywarp_sp1_burn_drain", 0.5f);
                    env.Overlay("[" + (ap == 0 ? "闹翻天" : "敌方闹翻天") + "] 能量燃烧！扣除对手8%最大能量！");
                    env.Log("SKYWARP_SP1_BURN: P" + ap + " burned 0.24 mana on P" + tp);
                }

                // c) SP2 最后一击命中：100% 修复阻止 12 秒
                if (ctx.SpecialIndex == 2 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    env.ApplyBuff(tp, "skywarp_sp2_repair_block", 12.0f);
                    env.Log("SKYWARP_SP2_REPAIR_BLOCK: P" + ap + " applied 12s repair block on P" + tp);
                }

                // d) SP3 最后一击命中：窃取对手最大能量 50% (1.50 格)；若对手能量归零且未叠加过，获得永久能量涌动 (+15%)
                if (ctx.SpecialIndex == 3 && ctx.IsLastHit && ap >= 0 && ap < 2)
                {
                    float before = env.GetMana(tp);
                    float steal = (before > 1.50f) ? 1.50f : before;
                    env.AddMana(tp, -1.50f);
                    if (steal > 0.0f)
                    {
                        env.AddMana(ap, steal);
                    }
                    env.ApplyBuff(tp, "skywarp_sp3_drain", 0.5f);
                    env.ApplyBuff(ap, "skywarp_sp3_gain", 0.5f);

                    if (env.GetMana(tp) <= 0.01f && !_powerFlowDone[ap])
                    {
                        _powerFlowDone[ap] = true;
                        env.ApplyBuff(ap, "skywarp_sp3_power_flow");
                        env.Overlay("[" + (ap == 0 ? "闹翻天" : "敌方闹翻天") + "] 能量涌动！永久提升15%能量功率！");
                    }
                    env.Log(string.Format("SKYWARP_SP3_STEAL: P{0} stole {1:0.00} mana from P{2} (after={3:0.00})",
                        ap, steal, tp, env.GetMana(tp)));
                }
            }

            // 2. 闹翻天作为受击方：受到暴击有 25% 概率丢失 1 层传送充能 (战士系暴击 50%)
            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                int ap = ctx.AttackerIndex;
                if (tp >= 0 && tp < 2 && ctx.IsCrit && _charges[tp] > 0)
                {
                    bool isWarr = (env.GetBotClass(ap) & BotClassMask.Warrior) != 0;
                    float loseChance = isWarr ? 0.50f : 0.25f;
                    if (env.RandomFloat() < loseChance)
                    {
                        LoseCharge(tp, isWarr ? "crit_by_warr" : "crit", env);
                    }
                }
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || env == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p >= 2) return false;
            if (env.GetSigLevel(p) <= 0) return false;
            int opp = 1 - p;

            // 觉醒技：拥有传送充能时，75% 几率闪避对手 SP1 或 SP2 的最后一击并消耗 1 层充能
            int oppAct = env.GetCurrentAction(opp);
            bool oppSp1Or2 = env.IsSpecialAttacking(opp) && (oppAct == 0 || oppAct == 16 || oppAct == 32);
            if (_charges[p] > 0 && oppSp1Or2 && env.IsCurrentHitLast())
            {
                if (env.RandomFloat() < 0.75f)
                {
                    evade = true;
                    _lastCutAndRunMs[p] = env.NowMs();
                    LoseCharge(p, "sig_cut_and_run", env);
                    env.Overlay("[" + (p == 0 ? "闹翻天" : "敌方闹翻天") + "] 瞬移闪避特攻！");
                    return true;
                }
                evade = false;
                return true; // dual-branch truncation: never fall through on miss roll
            }
            return false;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (env == null || evaderIndex < 0 || evaderIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;

            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
            env.Log("SKYWARP_EVADE_CALLOUT: P" + evaderIndex + " triggered green evade callout");

            int opp = 1 - evaderIndex;
            if (env.IsSpecialAttacking(opp))
            {
                long nowMs = env.NowMs();
                // 觉醒瞬移闪避消耗的充能不可同帧反补
                if (_lastCutAndRunMs[evaderIndex] > 0 && nowMs >= _lastCutAndRunMs[evaderIndex] && (nowMs - _lastCutAndRunMs[evaderIndex] < 400))
                    return;
                // 多段连击特殊技只算一次
                if (_lastEvadeSpMs[evaderIndex] == 0 || nowMs >= _lastEvadeSpMs[evaderIndex] + 1500)
                {
                    _lastEvadeSpMs[evaderIndex] = nowMs;
                    AddCharge(evaderIndex, "evade_special", env);
                }
            }
        }
    }
}

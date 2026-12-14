using System;

namespace Tftf.Skills.Bots
{
    // 电影横炮 (Movie Sideswipe / sideswipe_cin_rotf) — ported 1:1 from skill_sideswipe_cin.c
    public sealed class MovieSideswipeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sideswipe_cin_rotf"; } }
        public override string DisplayNameZh { get { return "电影横炮"; } }

        private readonly int[] _activeSp = new int[2];
        private readonly int[] _lastDodgeEvId = new int[2] { -1, -1 };
        private readonly long[] _lastCoolMs = new long[2];
        private readonly long[] _pierceRollMs = new long[2];
        private readonly bool[] _pierceRollRes = new bool[2];
        private readonly long[] _lastPassiveRangedEvadeMs = new long[2];

        private static bool IsDashOrHeavyActive(int playerIndex, ISkillBridge env)
        {
            return env.IsHeavyAttacking(playerIndex) || env.IsDashing(playerIndex);
        }

        private static bool HasAnyBleed(int p, ISkillBridge env)
        {
            return env.HasBuff(p, "bleed") ||
                   env.HasBuff(p, "dmg_bleed") ||
                   env.HasBuff(p, "sideswipe_cin_crit_bleed") ||
                   env.HasBuff(p, "sideswipe_cin_sp1_bleed") ||
                   env.HasBuff(p, "sideswipe_cin_sp2_bleed") ||
                   env.HasBuff(p, "sideswipe_cin_sp3_bleed");
        }

        // 按 350ms 窗口统一掷骰一次 35% 穿透，保证前冲/重击穿透与兜底规避逻辑自洽
        private bool RollRangedPierceWindow(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            long nowMs = env.NowMs();
            if (_pierceRollMs[playerIndex] == 0 ||
                nowMs < _pierceRollMs[playerIndex] ||
                (nowMs - _pierceRollMs[playerIndex] >= 350))
            {
                _pierceRollMs[playerIndex] = nowMs;
                _pierceRollRes[playerIndex] = (env.RandomFloat() < 0.35f);
            }
            return _pierceRollRes[playerIndex];
        }

        // 同步“对手流血 -> +24% 暴击率”黄图标
        private void SyncBleedCritRateBuff(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (!Matches(env.GetBotId(p))) return;

            int opp = 1 - p;
            bool oppBleeding = HasAnyBleed(opp, env);
            if (oppBleeding)
            {
                if (!env.HasBuff(p, "sideswipe_cin_bleed_crit_rate"))
                {
                    env.ApplyBuff(p, "sideswipe_cin_bleed_crit_rate", -1.0f);
                    env.Log(string.Format("SIDESWIPE_CIN: P{0} gained +24% crit rate (opponent P{1} is bleeding)", p, opp));
                }
            }
            else
            {
                if (env.HasBuff(p, "sideswipe_cin_bleed_crit_rate"))
                {
                    env.ConsumeBuff(p, "sideswipe_cin_bleed_crit_rate", 99);
                    env.Log(string.Format("SIDESWIPE_CIN: P{0} lost +24% crit rate (opponent P{1} bleed ended)", p, opp));
                }
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _activeSp[playerIndex] = 0;
            _lastDodgeEvId[playerIndex] = -1;
            _lastCoolMs[playerIndex] = 0;
            _pierceRollMs[playerIndex] = 0;
            _pierceRollRes[playerIndex] = false;
            _lastPassiveRangedEvadeMs[playerIndex] = 0;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            SyncBleedCritRateBuff(0, env);
            SyncBleedCritRateBuff(1, env);
        }

        // SP1 / SP2 / SP3 进出同步 +75% 暴击伤害 与 规避克制(SP1/2)
        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                _activeSp[playerIndex] = spLevel;
                env.ApplyBuff(playerIndex, "sideswipe_cin_sp_crit_dmg", 6.0f);
                if (spLevel == 1 || spLevel == 2)
                {
                    env.ApplyBuff(playerIndex, "sideswipe_cin_sp_anti_evade", 6.0f);
                }
                env.Log(string.Format("SIDESWIPE_CIN: P{0} entered SP{1} -> +75% crit dmg{2}",
                    playerIndex, spLevel, (spLevel <= 2) ? " + Anti-Evade" : ""));
            }
            else
            {
                if (_activeSp[playerIndex] == spLevel)
                {
                    _activeSp[playerIndex] = 0;
                }
                env.ConsumeBuff(playerIndex, "sideswipe_cin_sp_crit_dmg", 99);
                env.ConsumeBuff(playerIndex, "sideswipe_cin_sp_anti_evade", 99);
                env.Log(string.Format("SIDESWIPE_CIN: P{0} exited SP{1} -> cleared SP crit dmg & anti-evade",
                    playerIndex, spLevel));
            }
        }

        // 反规避检定: SP1/SP2 全程、L4、M2、或持有“我真酷”叠层时的 M1/M2 均不可规避
        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            if (_activeSp[attackerIndex] == 1 ||
                _activeSp[attackerIndex] == 2 ||
                env.HasBuff(attackerIndex, "sideswipe_cin_sp_anti_evade"))
            {
                env.Log(string.Format("SIDESWIPE_CIN_ANTI_EVADE: P{0} SP{1} suppressed evade",
                    attackerIndex, _activeSp[attackerIndex]));
                return true;
            }

            int act = env.GetCurrentAction(attackerIndex);
            int lIdx = env.GetComboLightIndex(attackerIndex);
            int mIdx = env.GetComboMediumIndex(attackerIndex);

            if (lIdx >= 4 || mIdx >= 2)
            {
                env.Log(string.Format("SIDESWIPE_CIN_ANTI_EVADE: P{0} L4/M2 finisher suppressed evade (act={1} l={2} m={3})",
                    attackerIndex, act, lIdx, mIdx));
                return true;
            }

            if (env.HasBuff(attackerIndex, "sideswipe_cin_sig_cool") && (act == 2 || mIdx >= 1))
            {
                env.Log("SIDESWIPE_CIN_ANTI_EVADE: P" + attackerIndex + " I'm So Cool M-attack suppressed evade");
                return true;
            }

            return false;
        }

        // 必暴击检定:
        // - 招牌“我真酷！”激活期间，下一次 M1/M2 +100% 暴击率 (必定暴击)
        // - 被动 L4 或 M2 终结击 +100% 暴击率 (必定暴击)
        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            int lIdx = env.GetComboLightIndex(attackerIndex);
            int mIdx = env.GetComboMediumIndex(attackerIndex);

            bool isL4 = (atkLevel == 1 && lIdx >= 4);
            bool isM2 = (atkLevel == 2 && mIdx >= 2);
            bool hasCool = (atkLevel == 2 && env.HasBuff(attackerIndex, "sideswipe_cin_sig_cool"));

            if (isL4 || isM2 || hasCool)
            {
                bonus += 1.00f;
                env.Log(string.Format("SIDESWIPE_CIN_GUARANTEED_CRIT: P{0} +100% crit (al={1} l={2} m={3} last={4} cool={5})",
                    attackerIndex, atkLevel, lIdx, mIdx, isLastHit ? 1 : 0, hasCool ? 1 : 0));
                return true;
            }
            return false;
        }

        // 远程穿透判定: 前冲或重击过程中 35% 概率直接穿透对方基础远程与远程重击
        public override bool OnRangedPierceCheck(int playerIndex, int atkLevel, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;
            if (!IsDashOrHeavyActive(playerIndex, env)) return false;

            bool pierce = RollRangedPierceWindow(playerIndex, env);
            if (pierce)
            {
                env.Log("SIDESWIPE_CIN_PIERCE: P" + playerIndex + " pierced ranged attack during dash/heavy!");
            }
            return pierce;
        }

        // 远程兜底规避: 前冲/重击期间若未触发 35% 穿透，则 100% 触发绿色“规避” Callout
        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !ctx.IsRanged) return false;
            if (!Matches(ctx.BotId)) return false;

            int p = ctx.PlayerIndex;
            if (p < 0 || p >= 2) return false;
            if (!IsDashOrHeavyActive(p, env)) return false;

            if (RollRangedPierceWindow(p, env))
            {
                evade = false;
                return true; // dual-branch truncation: pierced, do not evade
            }

            evade = true;
            _lastPassiveRangedEvadeMs[p] = env.NowMs();
            env.ApplyBuff(p, "sideswipe_cin_ranged_evade_callout", 0.8f);
            env.Overlay(string.Format("[{0}] 极速闪影！规避远程打击！", p == 0 ? "电影横炮" : "敌方电影横炮"));
            env.Log("SIDESWIPE_CIN_EVADE_RANGED: P" + p + " evaded ranged attack during dash/heavy (callout 规避)");
            return true;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
            env.Log("SIDESWIPE_CIN_EVADE_CALLOUT: P" + evaderIndex);
        }

        // 觉醒技“我真酷！”：主动后闪/侧闪躲过敌人一次攻击时叠 1 层 +180% 暴伤
        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed) return;
            if (!Matches(ctx.TargetBotId)) return;

            int tp = ctx.TargetIndex;
            if (tp < 0 || tp >= 2) return;

            long nowMs = env.NowMs();
            if (env.IsDashAttacking(tp) || env.IsHeavyAttacking(tp)) return;
            if (_lastPassiveRangedEvadeMs[tp] > 0 && nowMs >= _lastPassiveRangedEvadeMs[tp])
            {
                long diffMs = nowMs - _lastPassiveRangedEvadeMs[tp];
                long suppressMs = (ctx.AttackLevel == 8) ? 1200 : 600;
                if (diffMs <= suppressMs) return;
            }
            if (env.HasBuff(tp, "sideswipe_cin_ranged_evade_callout")) return;

            long backMs = env.GetLastBackdashMs(tp);
            long sideMs = env.GetLastSidestepMs(tp);
            long lastDodgeMs = (backMs > sideMs) ? backMs : sideMs;

            bool activeDodgeWindow = (lastDodgeMs > 0 && nowMs >= lastDodgeMs && (nowMs - lastDodgeMs <= 850));
            if (!activeDodgeWindow) return;

            if (ctx.EventId > 1 && ctx.EventId == _lastDodgeEvId[tp]) return;
            if (_lastCoolMs[tp] > 0 && nowMs >= _lastCoolMs[tp] && (nowMs - _lastCoolMs[tp] < 200)) return;

            _lastDodgeEvId[tp] = ctx.EventId;
            _lastCoolMs[tp] = nowMs;
            env.ApplyBuff(tp, "sideswipe_cin_sig_cool", -1.0f);
            int stacks = env.CountBuffs(tp, "sideswipe_cin_sig_cool");
            env.Overlay(string.Format("[{0}] 我真酷！闪避叠层 (+{1}% 暴伤 x{2})",
                tp == 0 ? "电影横炮" : "敌方电影横炮", stacks * 180, stacks));
            env.Log(string.Format("SIDESWIPE_CIN_SIG_COOL: P{0} actively dodged attack (al={1}) -> cool stacks={2} (+{3}% crit dmg)",
                tp, ctx.AttackLevel, stacks, stacks * 180));
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            if (!Matches(ctx.AttackerBotId)) return;

            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

            bool isL4 = (ctx.SpecialIndex == 0 && !ctx.IsRanged &&
                         ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex == 3));
            bool isM2 = (ctx.SpecialIndex == 0 && !ctx.IsRanged &&
                         ctx.ActionType == 2 && (env.GetComboMediumIndex(ap) >= 2 || ctx.HitIndex == 1));
            bool isM = (ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.ActionType == 2);

            int coolStacks = env.CountBuffs(ap, "sideswipe_cin_sig_cool");

            // 1. L4 或 M2 终结一击 +180% 暴击伤害 (与“我真酷！”叠加，无图标无 callout 直接按倍率差放大结算)
            if ((isL4 || isM2) && ctx.IsCrit)
            {
                float curMult = 1.50f + 1.80f * (float)coolStacks;
                float targetMult = curMult + 1.80f;
                ctx.ModifiedDamage *= (targetMult / curMult);
                env.Log(string.Format("SIDESWIPE_CIN_FINISHER_CDMG: P{0} {1} crit scaled {2:F2}x -> {3:F2}x (cool={4}, dmg={5:F1})",
                    ap, isL4 ? "L4" : "M2", curMult, targetMult, coolStacks, ctx.ModifiedDamage));
            }

            // 2. 下一次中等攻击 (M1 或 M2) 命中后，消耗所有“我真酷！”层数
            if (isM && !ctx.IsBlocked && coolStacks > 0)
            {
                env.ConsumeBuff(ap, "sideswipe_cin_sig_cool", 99);
                env.Log(string.Format("SIDESWIPE_CIN_SIG_COOL_SPENT: P{0} Medium hit ({1}) consumed {2} cool stack(s)",
                    ap, isM2 ? "M2" : "M1", coolStacks));
            }

            // 格挡门禁：以下流血与护甲驱散仅在未格挡命中时触发
            if (ctx.IsBlocked)
            {
                SyncBleedCritRateBuff(ap, env);
                return;
            }

            // 3. 被动：近战(含重击)暴击 45% 施加 65% ATK 4 秒流血
            if (ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.IsCrit)
            {
                float r = env.RandomFloat();
                if (r < 0.45f)
                {
                    env.ApplyBuff(tp, "sideswipe_cin_crit_bleed", 4.0f);
                    env.Log(string.Format("SIDESWIPE_CIN_MELEE_BLEED: P{0} melee crit inflicted bleed (65% ATK, 4s) on P{1} (roll={2:F3}<0.45)",
                        ap, tp, r));
                }
            }

            // 4. SP1：末击 85% 驱散对手 1 个护甲增益 + 暴击 100% 施加 125% ATK 2s 流血
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                float rn = env.RandomFloat();
                if (rn < 0.85f)
                {
                    string removedId;
                    if (env.DispelRandomBuffByCategory(tp, false, true, out removedId))
                    {
                        env.Overlay(string.Format("[敌方] 护甲移除！({0})", removedId));
                        env.Log(string.Format("SIDESWIPE_CIN_SP1_NULLIFY: P{0} dispelled armor buff '{1}' on P{2} (roll={3:F3}<0.85)",
                            ap, removedId, tp, rn));
                    }
                }
                if (ctx.IsCrit)
                {
                    env.ApplyBuff(tp, "sideswipe_cin_sp1_bleed", 2.0f);
                    env.Log(string.Format("SIDESWIPE_CIN_SP1_BLEED: P{0} SP1 lastHit crit inflicted bleed (125% ATK, 2s) on P{1}", ap, tp));
                }
            }

            // 5. SP2：所有暴击命中 100% 施加 100% ATK 4s 流血
            if (ctx.SpecialIndex == 2 && ctx.IsCrit)
            {
                env.ApplyBuff(tp, "sideswipe_cin_sp2_bleed", 4.0f);
                env.Log(string.Format("SIDESWIPE_CIN_SP2_BLEED: P{0} SP2 hit{1} crit inflicted bleed (100% ATK, 4s) on P{2}",
                    ap, ctx.HitIndex, tp));
            }

            // 6. SP3：末击命中 100% 施加 150% ATK 10s 史诗级流血
            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "sideswipe_cin_sp3_bleed", 10.0f);
                env.Log(string.Format("SIDESWIPE_CIN_SP3_BLEED: P{0} SP3 lastHit inflicted bleed (150% ATK, 10s) on P{1}", ap, tp));
            }

            // 命中后立即同步对手流血状态给予 +24% 暴击率
            SyncBleedCritRateBuff(ap, env);
        }
    }
}

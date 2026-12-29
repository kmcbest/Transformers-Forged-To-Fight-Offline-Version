using System;

namespace Tftf.Skills.Bots
{
    // 电影横炮 (Movie Sideswipe / sideswipe_cin_rotf) — aligned 1:1 with ZH truth source
    public sealed class MovieSideswipeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sideswipe_cin_rotf"; } }
        public override string DisplayNameZh { get { return "电影横炮"; } }

        private readonly bool[] _oppSpActive = new bool[2];
        private readonly int[] _sigCoolSpLocked = new int[2];
        private readonly long[] _lastBlockMs = new long[2];
        private readonly int[] _lastDodgeEvId = { -1, -1 };
        private readonly long[] _lastCoolMs = new long[2];
        private readonly long[] _pierceRollMs = new long[2];
        private readonly bool[] _pierceRollRes = new bool[2];
        private readonly long[] _lastPassiveRangedEvadeMs = new long[2];
        private readonly long[,] _bleedAntiMs = new long[2, 2];
        private readonly bool[,] _bleedAntiRes = new bool[2, 2];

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
                   env.HasBuff(p, "sideswipe_cin_sp3_hit_bleed") ||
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

        // 同步“对手流血 -> 横炮 +75% 暴伤黄图标 + 对手 -75% 规避红 E92A 图标”
        private void SyncBleedPassiveBuffs(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (!Matches(env.GetBotId(p))) return;

            int opp = 1 - p;
            bool oppBleeding = HasAnyBleed(opp, env);
            if (oppBleeding)
            {
                if (!env.HasBuff(p, "sideswipe_cin_bleed_crit_dmg"))
                    env.ApplyBuff(p, "sideswipe_cin_bleed_crit_dmg", -1.0f);
                if (!env.HasBuff(opp, "sideswipe_cin_anti_evade_passive"))
                    env.ApplyBuff(opp, "sideswipe_cin_anti_evade_passive", -1.0f);
            }
            else
            {
                if (env.HasBuff(p, "sideswipe_cin_bleed_crit_dmg"))
                    env.ConsumeBuff(p, "sideswipe_cin_bleed_crit_dmg", 99);
                if (env.HasBuff(opp, "sideswipe_cin_anti_evade_passive"))
                    env.ConsumeBuff(opp, "sideswipe_cin_anti_evade_passive", 99);
            }
        }

        // 触发/刷新“我真酷”：140% 暴伤 + 对手侧 100% 规避克制红 E92A，持续 8 秒（不可叠加，可刷新）
        private void TriggerImSoCool(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || !Matches(env.GetBotId(p)) || env.GetSigLevel(p) <= 0) return;
            long nowMs = env.NowMs();
            if (_lastCoolMs[p] > 0 && nowMs >= _lastCoolMs[p] && (nowMs - _lastCoolMs[p] < 350)) return;
            _lastCoolMs[p] = nowMs;

            int opp = 1 - p;
            env.ConsumeBuff(p, "sideswipe_cin_sig_cool", 99);
            env.ApplyBuff(p, "sideswipe_cin_sig_cool", 8.0f);
            env.ConsumeBuff(opp, "sideswipe_cin_sig_anti_evade", 99);
            env.ApplyBuff(opp, "sideswipe_cin_sig_anti_evade", 8.0f);
            env.Overlay(string.Format("[{0}] 我真酷！+140% 暴伤 & 100% 规避克制 (8秒)",
                p == 0 ? "电影横炮" : "敌方电影横炮"));
            env.Log(string.Format("SIDESWIPE_CIN_SIG_COOL: P{0} dodged opponent SP -> +140% crit dmg & 100% anti-evade (8.0s)", p));
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _oppSpActive[playerIndex] = false;
            _sigCoolSpLocked[playerIndex] = 0;
            _lastBlockMs[playerIndex] = 0;
            _lastDodgeEvId[playerIndex] = -1;
            _lastCoolMs[playerIndex] = 0;
            _pierceRollMs[playerIndex] = 0;
            _pierceRollRes[playerIndex] = false;
            _lastPassiveRangedEvadeMs[playerIndex] = 0;
            _bleedAntiMs[playerIndex, 0] = 0;
            _bleedAntiMs[playerIndex, 1] = 0;
            _bleedAntiRes[playerIndex, 0] = false;
            _bleedAntiRes[playerIndex, 1] = false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            SyncBleedPassiveBuffs(0, env);
            SyncBleedPassiveBuffs(1, env);
        }

        // 格挡进入/退出记录时间戳，确保防特技或先闪后防不触发主动闪避招牌
        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            _lastBlockMs[playerIndex] = env.NowMs();
        }

        // 追踪对手释放特殊技，供“我真酷”闪避特殊技判定
        public override void OnOpponentSpecialState(int oppIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (oppIndex >= 0 && oppIndex < 2)
                _oppSpActive[oppIndex] = entered;
        }

        // 若在“我真酷”8 秒内横炮发动特殊攻击，原位冻结现有图标为无倒计时并延续到本次特殊攻击结束后消耗
        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            int opp = 1 - playerIndex;
            if (entered)
            {
                int frozeCool = env.FreezeBuff(playerIndex, "sideswipe_cin_sig_cool");
                int frozeAnti = env.FreezeBuff(opp, "sideswipe_cin_sig_anti_evade");
                if (frozeCool > 0 || frozeAnti > 0)
                {
                    _sigCoolSpLocked[playerIndex] = spLevel;
                    env.Log(string.Format("SIDESWIPE_CIN_SIG_COOL_SP_HOLD: P{0} entered SP{1} -> froze icon ({2} self, {3} opp)",
                        playerIndex, spLevel, frozeCool, frozeAnti));
                }
            }
            else
            {
                if (_sigCoolSpLocked[playerIndex] != 0)
                {
                    _sigCoolSpLocked[playerIndex] = 0;
                    env.ConsumeBuff(playerIndex, "sideswipe_cin_sig_cool", 99);
                    env.ConsumeBuff(opp, "sideswipe_cin_sig_anti_evade", 99);
                    env.Log(string.Format("SIDESWIPE_CIN_SIG_COOL_SP_SPENT: P{0} exited SP{1} -> consumed I'm So Cool",
                        playerIndex, spLevel));
                }
            }
        }

        // 觉醒技“我真酷”：仅在主动避开对手特殊技（闪避第一击就算）时触发；
        // 格挡敌方特技、先闪后防、站桩空大均绝不触发。
        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            if (!Matches(ctx.TargetBotId)) return;

            int tp = ctx.TargetIndex;
            int ap = ctx.AttackerIndex;
            if (tp < 0 || tp >= 2 || ap < 0 || ap >= 2 || env.GetSigLevel(tp) <= 0) return;

            bool oppUsingSp = ((ctx.AttackLevel & (16 | 32 | 64)) != 0) ||
                              _oppSpActive[ap] || env.IsSpecialAttacking(ap);
            if (!oppUsingSp) return;

            long nowMs = env.NowMs();
            if ((ctx.Flags & HitResultFlagBits.Blocked) != 0 || env.IsBlocking(tp))
            {
                _lastBlockMs[tp] = nowMs;
                return;
            }

            if (!ctx.IsMissed) return;
            if (env.IsSpecialAttacking(tp)) return;
            if (env.IsDashAttacking(tp) || env.IsHeavyAttacking(tp)) return;
            if (_lastPassiveRangedEvadeMs[tp] > 0 && nowMs >= _lastPassiveRangedEvadeMs[tp] &&
                (nowMs - _lastPassiveRangedEvadeMs[tp] <= 800)) return;

            long backMs = env.GetLastBackdashMs(tp);
            long sideMs = env.GetLastSidestepMs(tp);
            long lastDodgeMs = (backMs > sideMs) ? backMs : sideMs;
            bool explicitAvoidFlag = (ctx.Flags & HitResultFlagBits.Avoided) != 0;
            bool activeDodgeWindow = (lastDodgeMs > 0 && nowMs >= lastDodgeMs &&
                                      (nowMs - lastDodgeMs <= 850) &&
                                      lastDodgeMs > _lastBlockMs[tp]);
            if (!explicitAvoidFlag && !activeDodgeWindow) return;

            if (ctx.EventId > 1 && ctx.EventId == _lastDodgeEvId[tp]) return;
            if (_lastCoolMs[tp] > 0 && nowMs >= _lastCoolMs[tp] && (nowMs - _lastCoolMs[tp] < 150)) return;

            _lastDodgeEvId[tp] = ctx.EventId;
            TriggerImSoCool(tp, env);
        }

        // 规避克制：
        // - “我真酷”激活期间（含 SP 冻结期）：100% 规避克制
        // - 对手正在流血时：降低 75% 规避概率（乘法，对齐漂移 80ms 去重缓存）
        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            int opp = 1 - attackerIndex;
            if (env.GetSigLevel(attackerIndex) > 0 &&
                (_sigCoolSpLocked[attackerIndex] > 0 ||
                 env.HasBuff(attackerIndex, "sideswipe_cin_sig_cool") ||
                 env.HasBuff(opp, "sideswipe_cin_sig_anti_evade")))
                return true;

            if (HasAnyBleed(opp, env) || env.HasBuff(opp, "sideswipe_cin_anti_evade_passive"))
            {
                int r = (ctx != null && ctx.IsRanged) ? 1 : 0;
                long nowMs = env.NowMs();
                if (_bleedAntiMs[attackerIndex, r] > 0 &&
                    nowMs >= _bleedAntiMs[attackerIndex, r] &&
                    (nowMs - _bleedAntiMs[attackerIndex, r]) < 80)
                {
                    return _bleedAntiRes[attackerIndex, r];
                }

                bool suppress = env.RandomFloat() < 0.75f;
                _bleedAntiMs[attackerIndex, r] = nowMs;
                _bleedAntiRes[attackerIndex, r] = suppress;
                return suppress;
            }

            return false;
        }

        // 必暴击检定：
        // - 被动 L4 或 M2 必定暴击（无图标无 callout）
        // - SP1 最后一击 100% 暴击
        // - SP3 最后一击 100% 暴击
        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            int lIdx = env.GetComboLightIndex(attackerIndex);
            int mIdx = env.GetComboMediumIndex(attackerIndex);

            bool isL4 = (atkLevel == 1 && lIdx >= 4);
            bool isM2 = (atkLevel == 2 && mIdx >= 2);
            bool isSp1Last = (atkLevel == 16 && isLastHit);
            bool isSp3Last = (atkLevel == 64 && isLastHit);

            if (isL4 || isM2 || isSp1Last || isSp3Last)
            {
                bonus += 1.00f;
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

            return RollRangedPierceWindow(playerIndex, env);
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
                return true;
            }

            evade = true;
            _lastPassiveRangedEvadeMs[p] = env.NowMs();
            env.ApplyBuff(p, "sideswipe_cin_ranged_evade_callout", 0.8f);
            return true;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            if (!Matches(ctx.AttackerBotId)) return;

            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

            if (ctx.IsBlocked)
            {
                SyncBleedPassiveBuffs(ap, env);
                return;
            }

            // 1. 被动：近战(含重击)暴击 45% 施加 65% ATK 4 秒流血
            if (ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.IsCrit)
            {
                if (env.RandomFloat() < 0.45f)
                    env.ApplyBuff(tp, "sideswipe_cin_crit_bleed", 4.0f);
            }

            // 2. SP1：末击 100% 暴击并 100% 施加 110% ATK 2s 流血
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "sideswipe_cin_sp1_bleed", 2.0f);
            }

            // 3. SP2：所有暴击命中 100% 施加 100% ATK 4s 流血
            if (ctx.SpecialIndex == 2 && ctx.IsCrit)
            {
                env.ApplyBuff(tp, "sideswipe_cin_sp2_bleed", 4.0f);
            }

            // 4. SP3：除末击外每击 60% 施加 30% ATK 2s 流血；末击必暴并施加 150% ATK 10s 史诗级流血
            if (ctx.SpecialIndex == 3)
            {
                if (!ctx.IsLastHit)
                {
                    if (env.RandomFloat() < 0.60f)
                        env.ApplyBuff(tp, "sideswipe_cin_sp3_hit_bleed", 2.0f);
                }
                else
                {
                    env.ApplyBuff(tp, "sideswipe_cin_sp3_bleed", 10.0f);
                }
            }

            SyncBleedPassiveBuffs(ap, env);
        }
    }
}

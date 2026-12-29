using System;

namespace Tftf.Skills.Bots
{
    // 探长 (Hound) — ported 1:1 from skill_hound.c
    public sealed class HoundSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "hound_cin_tlk"; } }
        public override string DisplayNameZh { get { return "探长"; } }

        // 0 = 地狱弹药 (默认), 1 = 精准弹药
        private readonly int[] _ammoMode = new int[2];
        private readonly bool[] _ammoInited = new bool[2];
        private readonly bool[] _blockHolding = new bool[2];
        private readonly bool[] _blockSwitched = new bool[2];
        private readonly long[] _blockSwitchMs = new long[2];
        private readonly bool[] _sp3CdStarted = new bool[2];
        private readonly int[] _rangedBurstIdx = new int[2];
        private readonly long[] _lastRangedHitMs = new long[2];

        private void ApplyModeIcon(int p, ISkillBridge env)
        {
            env.ConsumeBuff(p, "hound_mode_inferno", 99);
            env.ConsumeBuff(p, "hound_mode_precision", 99);
            if (_ammoMode[p] == 0)
            {
                env.ApplyBuff(p, "hound_mode_inferno");
            }
            else
            {
                env.ApplyBuff(p, "hound_mode_precision");
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _ammoMode[playerIndex] = 0;
                _ammoInited[playerIndex] = false;
                _blockHolding[playerIndex] = false;
                _blockSwitched[playerIndex] = false;
                _blockSwitchMs[playerIndex] = 0;
                _sp3CdStarted[playerIndex] = false;
                _rangedBurstIdx[playerIndex] = 0;
                _lastRangedHitMs[playerIndex] = 0;
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                _blockHolding[playerIndex] = true;
                _blockSwitched[playerIndex] = false;
                if (!env.IsInMeleeRange(playerIndex))
                {
                    _blockSwitchMs[playerIndex] = env.NowMs() + 600L;
                    env.ApplyBuff(playerIndex, "hound_ammo_switching", 0.6f);
                }
                else
                {
                    _blockSwitchMs[playerIndex] = 0;
                }
            }
            else
            {
                _blockHolding[playerIndex] = false;
                _blockSwitched[playerIndex] = false;
                _blockSwitchMs[playerIndex] = 0;
                env.ConsumeBuff(playerIndex, "hound_ammo_switching", 99);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (!_ammoInited[p])
                {
                    _ammoInited[p] = true;
                    ApplyModeIcon(p, env);
                }

                if (_blockHolding[p] && !_blockSwitched[p] && _blockSwitchMs[p] > 0 && nowMs >= _blockSwitchMs[p])
                {
                    _blockSwitched[p] = true;
                    env.ConsumeBuff(p, "hound_ammo_switching", 99);
                    _ammoMode[p] = 1 - _ammoMode[p];
                    ApplyModeIcon(p, env);
                    if (_ammoMode[p] == 1)
                    {
                        // 切换到精准弹药时立即净化所有目眩/眩晕效果
                        env.ConsumeBuff(p, "stun", 99);
                        env.ConsumeBuff(p, "gp_stun", 99);
                        env.ConsumeBuff(p, "daze", 99);
                        env.Overlay("[" + (p == 0 ? "探长" : "敌方探长") + "] 切换：精准弹药");
                    }
                    else
                    {
                        env.Overlay("[" + (p == 0 ? "探长" : "敌方探长") + "] 切换：地狱弹药");
                    }
                    env.Log("HOUND_AMMO: P" + p + " switched to " + (_ammoMode[p] == 1 ? "Precision" : "Inferno"));
                }
            }
        }

        private void TriggerWarriorBallerina(int evaderIndex, string reason, ISkillBridge env)
        {
            if (env.GetSigLevel(evaderIndex) <= 0) return;
            env.SetRangedBoost(evaderIndex, 5000, 2.0f, 0.40f);
            env.ApplyBuff(evaderIndex, "hound_sig_ranged_boost", 5.0f);
            env.Log("HOUND_SIG: P" + evaderIndex + " " + reason + " -> Warrior Ballerina (+200% ranged dmg, +40% spd, 5.0s)");
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex > 1) return;
            if (!isRanged) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;

            TriggerWarriorBallerina(evaderIndex, "evaded ranged", env);
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed) return;
            int tp = ctx.TargetIndex;
            if (tp < 0 || tp > 1 || !Matches(ctx.TargetBotId)) return;
            bool isRangedAtk = (ctx.AttackLevel == 8) || ((ctx.Flags & HitResultFlagBits.Projectile) != 0u);
            if (!isRangedAtk) return;
            if (env.IsBlocking(tp) || (ctx.Flags & HitResultFlagBits.Blocked) != 0u) return;

            long nowMs = env.NowMs();
            long backMs = env.GetLastBackdashMs(tp);
            long sideMs = env.GetLastSidestepMs(tp);
            long lastDodgeMs = (backMs > sideMs) ? backMs : sideMs;
            bool explicitDodge = (ctx.Flags & (HitResultFlagBits.Avoided | HitResultFlagBits.Evaded)) != 0u;
            bool activeDodge = lastDodgeMs > 0 && nowMs >= lastDodgeMs && (nowMs - lastDodgeMs <= 850L);
            if (explicitDodge || activeDodge)
                TriggerWarriorBallerina(tp, "dodged ranged", env);
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            // 精准弹药模式下远程攻击无法被规避
            return _ammoMode[attackerIndex] == 1 && ctx != null && ctx.IsRanged;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            // 精准弹药状态下远程攻击(含重击与SP远程)暴击几率 +50%
            if (_ammoMode[attackerIndex] == 1 && (atkLevel == 8 || atkLevel == 4 || atkLevel == 16 || atkLevel == 32))
            {
                bonus += 0.50f;
                return true;
            }
            return false;
        }

        public override bool OnCritDamageMod(int attackerIndex, int atkLevel, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            int opp = 1 - attackerIndex;
            if (env.IsBurning(opp) ||
                env.HasBuff(opp, "burn") ||
                env.HasBuff(opp, "hound_inferno_burn") ||
                env.HasBuff(opp, "hound_sp1_burn") ||
                env.HasBuff(opp, "hound_sp2_burn"))
            {
                bonus += 0.80f;
                return true;
            }
            return false;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (!entered && spLevel == 3)
            {
                int opp = 1 - playerIndex;
                env.ApplyBuff(playerIndex, "hound_armor_up", 30.0f);
                env.ApplyBuff(opp, "hound_sp3_crit_res_debuff");
                _sp3CdStarted[opp] = false;
                env.Log("HOUND_SP3: P" + playerIndex + " exited -> +10% armor (30s) & +40% crit res debuff on P" + opp);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1) return;

            // 对手近战击中探长时：若探长对对手挂有 SP3 暴击抗性减益，开始 20 秒倒计时
            if (Matches(ctx.TargetBotId) && ctx.IsMelee && !ctx.IsRanged &&
                env.HasBuff(ap, "hound_sp3_crit_res_debuff") && !_sp3CdStarted[ap])
            {
                _sp3CdStarted[ap] = true;
                env.ApplyBuff(ap, "hound_sp3_crit_res_debuff", 20.0f);
                env.Log("HOUND_SP3: P" + ap + " landed melee on Hound -> SP3 crit res debuff 20s timer started");
            }

            if (!Matches(ctx.AttackerBotId)) return;

            // 1. 远程连射命中或被防都能触发的效果 (按连射时间窗统计第 1/2/3 发)
            if (ctx.SpecialIndex == 0 && ctx.IsRanged)
            {
                long nowMs = env.NowMs();
                int shotIdx;
                if (ctx.HitIndex >= 0 && ctx.HitIndex <= 2)
                {
                    shotIdx = ctx.HitIndex;
                }
                else
                {
                    if (_lastRangedHitMs[ap] == 0 || nowMs < _lastRangedHitMs[ap] || (nowMs - _lastRangedHitMs[ap]) > 800L)
                    {
                        _rangedBurstIdx[ap] = 0;
                    }
                    else
                    {
                        _rangedBurstIdx[ap] = (_rangedBurstIdx[ap] + 1) % 3;
                    }
                    _lastRangedHitMs[ap] = nowMs;
                    shotIdx = _rangedBurstIdx[ap];
                }
                if (_ammoMode[ap] == 0)
                {
                    // 地狱弹药：第3发(shotIdx==2) 100% 刷新对手身上所有燃烧和流血
                    if (shotIdx == 2)
                    {
                        env.RefreshTargetDebuffs(tp);
                        env.Log("HOUND_INFERNO: P" + ap + " 3rd shot refreshed debuffs on P" + tp);
                    }
                }
                else
                {
                    // 精准弹药：第2发 60% / 第3发 80% 驱散护盾类增益
                    float dispelCh = (shotIdx == 1) ? 0.60f : ((shotIdx == 2) ? 0.80f : 0.0f);
                    if (dispelCh > 0.0f && env.RandomFloat() < dispelCh)
                    {
                        string removedId;
                        if (env.DispelRandomBuffByCategory(tp, false, true, out removedId))
                        {
                            env.Log("HOUND_PRECISION: P" + ap + " shot " + (shotIdx + 1) + " dispelled shield '" + removedId + "' on P" + tp);
                        }
                    }
                }
            }

            if (ctx.IsBlocked) return;

            // 2. 地狱弹药远程暴击命中 -> 燃烧 (35% ATK, 10s)
            if (ctx.IsRanged && _ammoMode[ap] == 0 && ctx.IsCrit)
            {
                env.ApplyBuff(tp, "hound_inferno_burn", 10.0f);
                env.Log("HOUND_INFERNO: P" + ap + " ranged crit burned P" + tp + " (35% ATK, 10s)");
            }

            // 3. 重击命中 -> 10% 护甲 (6s) + 50% 概率暴击抗性减益 (+27.2%, 8s)
            if (ctx.IsHeavy)
            {
                env.ApplyBuff(ap, "hound_armor_up", 6.0f);
                if (env.RandomFloat() < 0.50f)
                {
                    env.ApplyBuff(tp, "hound_heavy_crit_res_debuff", 8.0f);
                    env.Log("HOUND_HEAVY: P" + ap + " applied +27.2% crit res debuff (8s)");
                }
            }

            // 4. SP1 末击
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                if (_ammoMode[ap] == 1)
                {
                    env.ApplyBuff(tp, "hound_sp1_crit_debuff", 20.0f);
                    env.Log("HOUND_SP1: P" + ap + " Precision last hit -> -100% crit rate debuff (20s)");
                }
                else
                {
                    env.ApplyBuff(tp, "hound_sp1_burn", 8.0f);
                    env.Log("HOUND_SP1: P" + ap + " Inferno last hit -> Burn (80% ATK, 8s)");
                }
            }

            // 5. SP2
            if (ctx.SpecialIndex == 2)
            {
                if (!ctx.IsLastHit && env.RandomFloat() < 0.50f)
                {
                    env.ApplyBuff(tp, "hound_sp2_bleed", 5.0f);
                }
                else if (ctx.IsLastHit && env.RandomFloat() < 0.50f)
                {
                    env.ApplyBuff(tp, "hound_sp2_burn", 5.0f);
                }
            }
        }
    }
}

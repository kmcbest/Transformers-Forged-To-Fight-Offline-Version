using System;

namespace Tftf.Skills.Bots
{
    // 史达 (Star Saber / starsaber_gs_leader2014) — 胜利之斗争·战术系
    // 核心机制：星辰能量周期充能(10s/层, 上限6层) + 远距离格挡0.6s切换暴裂/精神抑制导弹 + 特殊技吃层质变 + 正义之心低血近战吸血
    public sealed class StarSaberSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "starsaber"; } }
        public override string DisplayNameZh { get { return "史达"; } }

        private const int MaxStarStacks = 6;
        private const long StarChargeIntervalMs = 10000L;
        private const long SwitchHoldMs = 600L;

        private readonly bool[] _active = new bool[2];
        private readonly bool[] _inited = new bool[2];
        private readonly int[] _starStacks = new int[2];
        private readonly long[] _starCdStartMs = new long[2];

        // 0 = 暴裂导弹 (默认), 1 = 精神抑制导弹
        private readonly int[] _missileMode = new int[2];
        private readonly bool[] _blockHolding = new bool[2];
        private readonly bool[] _blockSwitched = new bool[2];
        private readonly long[] _blockSwitchMs = new long[2];

        private readonly int[] _activeSpLevel = new int[2];
        private readonly int[] _spConsumedStacks = new int[2];
        private readonly int[] _sp3ConsumedStacks = new int[2];

        // 正义之心：记录已发放过吸血层数的最大10%失血档位(0..9)，避免被驱散/窃取后自动补回
        private readonly int[] _sigMaxStepGranted = new int[2];

        private static readonly string[] AllDebuffIds = new string[]
        {
            "dmg_burn", "burn", "incinerate",
            "dmg_bleed", "bleed",
            "dmg_shock", "shock",
            "armor_break", "attack_debuff", "crit_rate_debuff",
            "power_lock", "power_leak", "power_rate_debuff",
            "heal_block", "stun", "gp_stun", "daze", "disorient", "miss"
        };

        private void ApplyMissileModeIcon(int p, ISkillBridge env)
        {
            env.ConsumeBuff(p, "starsaber_mode_burst", 99);
            env.ConsumeBuff(p, "starsaber_mode_psycho", 99);
            if (_missileMode[p] == 0)
                env.ApplyBuff(p, "starsaber_mode_burst", -1.0f);
            else
                env.ApplyBuff(p, "starsaber_mode_psycho", -1.0f);
        }

        private void StartStarCdIfNeeded(int p, long nowMs, ISkillBridge env)
        {
            if (_starStacks[p] >= MaxStarStacks)
            {
                _starCdStartMs[p] = 0;
                env.ConsumeBuff(p, "starsaber_star_cd", 99);
                return;
            }
            if (_starCdStartMs[p] == 0)
            {
                _starCdStartMs[p] = nowMs;
                env.ApplyBuff(p, "starsaber_star_cd", 10.0f);
            }
        }

        private void AddStarStacks(int p, int count, long nowMs, ISkillBridge env)
        {
            int added = 0;
            while (added < count && _starStacks[p] < MaxStarStacks)
            {
                _starStacks[p]++;
                env.ApplyBuff(p, "starsaber_star_energy", -1.0f);
                added++;
            }
            if (_starStacks[p] >= MaxStarStacks)
            {
                _starCdStartMs[p] = 0;
                env.ConsumeBuff(p, "starsaber_star_cd", 99);
            }
            else
            {
                StartStarCdIfNeeded(p, nowMs, env);
            }
        }

        private int ConsumeStarStacks(int p, int maxConsume, long nowMs, ISkillBridge env)
        {
            int actual = Math.Min(maxConsume, _starStacks[p]);
            if (actual > 0)
            {
                _starStacks[p] -= actual;
                env.ConsumeBuff(p, "starsaber_star_energy", actual);
            }
            StartStarCdIfNeeded(p, nowMs, env);
            return actual;
        }

        private void UpdateHeartOfJustice(int p, ISkillBridge env)
        {
            if (env.GetSigLevel(p) <= 0) return;
            float hpR = env.GetHpRatio(p);
            if (hpR <= 0f) return;
            // 91%~100% -> 0; 90% -> 1; 80% -> 2; ... 10% -> 9
            int lostPct = (int)Math.Floor((1.0f - hpR) * 100.0f + 0.01f);
            int step = Math.Min(9, Math.Max(0, lostPct / 10));
            if (step > _sigMaxStepGranted[p])
            {
                int delta = step - _sigMaxStepGranted[p];
                _sigMaxStepGranted[p] = step;
                for (int i = 0; i < delta; i++)
                    env.ApplyBuff(p, "starsaber_sig_lifesteal", -1.0f);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _active[playerIndex] = Matches(env.GetBotId(playerIndex));
            _inited[playerIndex] = false;
            _starStacks[playerIndex] = 0;
            _starCdStartMs[playerIndex] = 0;
            _missileMode[playerIndex] = 0;
            _blockHolding[playerIndex] = false;
            _blockSwitched[playerIndex] = false;
            _blockSwitchMs[playerIndex] = 0;
            _activeSpLevel[playerIndex] = 0;
            _spConsumedStacks[playerIndex] = 0;
            _sp3ConsumedStacks[playerIndex] = 0;
            _sigMaxStepGranted[playerIndex] = 0;

            if (_active[playerIndex])
            {
                env.ConsumeBuff(playerIndex, "starsaber_star_energy", 99);
                env.ConsumeBuff(playerIndex, "starsaber_star_cd", 99);
                env.ConsumeBuff(playerIndex, "starsaber_mode_burst", 99);
                env.ConsumeBuff(playerIndex, "starsaber_mode_psycho", 99);
                env.ConsumeBuff(playerIndex, "starsaber_missile_switching", 99);
                env.ConsumeBuff(playerIndex, "starsaber_sig_lifesteal", 99);
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            if (entered)
            {
                _blockHolding[playerIndex] = true;
                _blockSwitched[playerIndex] = false;
                if (!env.IsInMeleeRange(playerIndex))
                {
                    _blockSwitchMs[playerIndex] = env.NowMs() + SwitchHoldMs;
                    env.ApplyBuff(playerIndex, "starsaber_missile_switching", 0.6f);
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
                env.ConsumeBuff(playerIndex, "starsaber_missile_switching", 99);
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            _blockHolding[playerIndex] = false;
            _blockSwitched[playerIndex] = false;
            _blockSwitchMs[playerIndex] = 0;
            env.ConsumeBuff(playerIndex, "starsaber_missile_switching", 99);
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!_active[p]) continue;

                if (!_inited[p])
                {
                    _inited[p] = true;
                    ApplyMissileModeIcon(p, env);
                    StartStarCdIfNeeded(p, nowMs, env);
                }

                // 周期星辰能量充能（每 10 秒 +1 层，上限 6 层）
                if (_starStacks[p] < MaxStarStacks && _starCdStartMs[p] > 0 && nowMs >= _starCdStartMs[p] &&
                    nowMs - _starCdStartMs[p] >= StarChargeIntervalMs)
                {
                    env.ConsumeBuff(p, "starsaber_star_cd", 99);
                    _starCdStartMs[p] = 0;
                    AddStarStacks(p, 1, nowMs, env);
                    env.Log("STARSABER_STAR: P" + p + " charged star energy -> " + _starStacks[p] + "/6");
                }

                // 远距离格挡 0.6 秒切换导弹种类
                if (_blockHolding[p] && !_blockSwitched[p] && _blockSwitchMs[p] > 0 && nowMs >= _blockSwitchMs[p])
                {
                    _blockSwitched[p] = true;
                    _blockSwitchMs[p] = 0;
                    env.ConsumeBuff(p, "starsaber_missile_switching", 99);
                    _missileMode[p] = 1 - _missileMode[p];
                    ApplyMissileModeIcon(p, env);
                    string label = _missileMode[p] == 0 ? "暴裂导弹" : "精神抑制导弹";
                    env.Overlay("[" + (p == 0 ? "史达" : "敌方史达") + "] 切换：" + label);
                    env.Log("STARSABER_MISSILE: P" + p + " switched to " + label);
                }

                // 招牌能力：正义之心（每失血 10% 获得 1 层绿色吸血图标）
                UpdateHeartOfJustice(p, env);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            long nowMs = env.NowMs();

            if (entered)
            {
                _activeSpLevel[playerIndex] = spLevel;
                if (spLevel == 1)
                {
                    // SP1：发动时消耗最多 4 层星辰能量
                    _spConsumedStacks[playerIndex] = ConsumeStarStacks(playerIndex, 4, nowMs, env);
                    env.Log("STARSABER_SP1: P" + playerIndex + " consumed " + _spConsumedStacks[playerIndex] + " star stacks");
                }
                else if (spLevel == 2)
                {
                    // SP2：发动时消耗最多 6 层星辰能量
                    _spConsumedStacks[playerIndex] = ConsumeStarStacks(playerIndex, 6, nowMs, env);
                    env.Log("STARSABER_SP2: P" + playerIndex + " consumed " + _spConsumedStacks[playerIndex] + " star stacks");
                }
                else if (spLevel == 3)
                {
                    // SP3：消耗全部充能 + 立即净化自身所有负面效果
                    _sp3ConsumedStacks[playerIndex] = ConsumeStarStacks(playerIndex, MaxStarStacks, nowMs, env);
                    _spConsumedStacks[playerIndex] = _sp3ConsumedStacks[playerIndex];
                    bool purified = false;
                    for (int i = 0; i < AllDebuffIds.Length; i++)
                    {
                        if (env.HasBuff(playerIndex, AllDebuffIds[i]))
                        {
                            env.ConsumeBuff(playerIndex, AllDebuffIds[i], 99);
                            purified = true;
                        }
                    }
                    if (purified)
                        env.ApplyBuff(playerIndex, "starsaber_sp3_purify", 0.5f);
                    env.Log("STARSABER_SP3: P" + playerIndex + " entered (consumed=" + _sp3ConsumedStacks[playerIndex] + ", purified=" + purified + ")");
                }
            }
            else
            {
                if (spLevel == 3)
                {
                    // SP3 结束：重新获得 2 层星辰能量 + 20% 最大能量（4层额外+5%，6层额外+10%）
                    AddStarStacks(playerIndex, 2, nowMs, env);
                    float pct = 0.20f;
                    if (_sp3ConsumedStacks[playerIndex] >= 6) pct += 0.10f;
                    else if (_sp3ConsumedStacks[playerIndex] >= 4) pct += 0.05f;
                    env.AddMana(playerIndex, 3.0f * pct);
                    env.Log("STARSABER_SP3_END: P" + playerIndex + " +2 star stacks, +" + (int)(pct * 100) + "% max power");
                }
                _activeSpLevel[playerIndex] = 0;
                _spConsumedStacks[playerIndex] = 0;
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            int sp = _activeSpLevel[attackerIndex];
            if ((sp == 1 || sp == 2) && _spConsumedStacks[attackerIndex] >= 4)
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;

            // 重击与 SP3 最后一击受导弹种类控制
            if (atkLevel == 4 || (atkLevel == 64 && isLastHit))
            {
                if (_missileMode[attackerIndex] == 0)
                {
                    bonus += 1.0f; // 暴裂导弹：必定暴击
                    return true;
                }
                else
                {
                    bonus = -10.0f; // 精神抑制导弹：必定不暴击
                    return true;
                }
            }

            // SP2 消耗 6 层：最后一击必定暴击
            if (atkLevel == 32 && isLastHit && _spConsumedStacks[attackerIndex] >= 6)
            {
                bonus += 1.0f;
                return true;
            }

            return false;
        }

        private void ApplyMissilePayload(int ap, int tp, ISkillBridge env)
        {
            if (_missileMode[ap] == 0)
            {
                // 暴裂导弹：100% 施加燃烧(4s 80% ATK)；若已有燃烧，额外叠加 1 层(4s 40% ATK)
                bool hadBurn = env.IsBurning(tp) || env.HasBuff(tp, "dmg_burn") ||
                               env.HasBuff(tp, "starsaber_burst_burn") || env.HasBuff(tp, "starsaber_burst_burn_extra");
                env.ApplyBuff(tp, "starsaber_burst_burn", 4.0f);
                if (hadBurn)
                    env.ApplyBuff(tp, "starsaber_burst_burn_extra", 4.0f);
                env.Log("STARSABER_BURST_MISSILE: P" + ap + " applied burn on P" + tp + " (extra=" + hadBurn + ")");
            }
            else
            {
                // 精神抑制导弹：100% 降低对手 20% 攻击评分与 20% 暴击几率，持续 6 秒
                env.ApplyBuff(tp, "starsaber_psycho_atk_debuff", 6.0f);
                env.ApplyBuff(tp, "starsaber_psycho_crit_debuff", 6.0f);
                env.Log("STARSABER_PSYCHO_MISSILE: P" + ap + " applied -20% atk & -20% crit on P" + tp);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1) return;

            // 精神抑制导弹减攻显式 C# 结算（无论攻守）
            if (env.HasBuff(ap, "starsaber_psycho_atk_debuff"))
                ctx.ModifiedDamage *= 0.80f;

            // 史达作为受击方：受到攻击 20% 概率获得 40% 护甲增益（6 秒，过期前不可重复获得或刷新）
            if (_active[tp])
            {
                if (!env.HasBuff(tp, "starsaber_armor_up") && env.RandomFloat() < 0.20f)
                {
                    env.ApplyBuff(tp, "starsaber_armor_up", 6.0f);
                    env.Log("STARSABER_ARMOR_UP: P" + tp + " gained 40% armor buff (6s)");
                }
                UpdateHeartOfJustice(tp, env);
            }

            if (!_active[ap]) return;

            // 1. 伤害与穿透修饰
            if (ctx.SpecialIndex == 0 && !ctx.IsRanged && _starStacks[ap] > 0)
            {
                // 每层星辰能量使近战伤害提升 12.5%
                ctx.ModifiedDamage *= (1.0f + 0.125f * _starStacks[ap]);
            }
            else if (ctx.SpecialIndex == 1 || ctx.ActionType == 16)
            {
                int c = _spConsumedStacks[ap];
                if (c > 0) ctx.ModifiedDamage *= (1.0f + 0.10f * c);
                if (c >= 2) ctx.ArmorPenetration = Math.Max(ctx.ArmorPenetration, 1.0f);
            }
            else if (ctx.SpecialIndex == 2 || ctx.ActionType == 32)
            {
                int c = _spConsumedStacks[ap];
                if (c > 0) ctx.ModifiedDamage *= (1.0f + 0.25f * c);
                if (c >= 2) ctx.ArmorPenetration = Math.Max(ctx.ArmorPenetration, 1.0f);
            }

            // 2. 正义之心：基础近战普通攻击（不含任何特殊技与重击）吸血，每层 2%
            bool isBasicMelee = (ctx.SpecialIndex == 0 && !ctx.IsHeavy && !ctx.IsRanged &&
                                 (ctx.ActionType == 1 || ctx.ActionType == 2 || ctx.IsMelee));
            if (isBasicMelee && ctx.ModifiedDamage > 0f &&
                !env.HasBuff(ap, "heal_block") && !env.HasBuff(ap, "solus_rune_eternal_night"))
            {
                int lsStacks = env.CountBuffs(ap, "starsaber_sig_lifesteal");
                if (lsStacks > 0)
                {
                    float healAmt = ctx.ModifiedDamage * 0.02f * lsStacks;
                    if (healAmt > 0f) env.Heal(ap, healAmt);
                }
            }

            // 3. 暴击时 100% 移除对手 1 层护甲增益
            if (ctx.IsCrit)
            {
                string removed;
                env.DispelRandomBuffByCategory(tp, false, true, out removed);
            }

            if (ctx.IsBlocked) return;

            // 4. 基础近战剑刃攻击（仅限 L1-L3 和 M1）20% 概率施加 20% 破甲（8 秒，可叠加）
            if (isBasicMelee)
            {
                bool isSwordHit = (ctx.ActionType == 1 && ctx.HitIndex <= 2) ||
                                  (ctx.ActionType == 2 && ctx.HitIndex == 0);
                if (isSwordHit && env.RandomFloat() < 0.20f)
                {
                    env.ApplyBuff(tp, "starsaber_armor_break", 8.0f);
                }
            }

            // 5. SP2 消耗 >=2 层：最后一击移除对手所有护甲增益
            if ((ctx.SpecialIndex == 2 || ctx.ActionType == 32) && ctx.IsLastHit && _spConsumedStacks[ap] >= 2)
            {
                env.DispelAllArmorBuffs(tp);
            }

            // 6. 重击与 SP3 最后一击：触发当前导弹效果
            if ((ctx.IsHeavy && ctx.IsLastHit) || ((ctx.SpecialIndex == 3 || ctx.ActionType == 64) && ctx.IsLastHit))
            {
                ApplyMissilePayload(ap, tp, env);
            }
        }

        // 重击恢复为天火（Jetfire）的远程导弹重击（原资产包动画即 Jetfire_gs_attackHeavy，仅 MoveSet 需重定向）
        public override bool OnHasRangedHeavyOverride(int playerIndex, out bool hasRangedHeavy, ISkillBridge env)
        {
            hasRangedHeavy = false;
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return false;
            hasRangedHeavy = true;
            return true;
        }

        public override string OnOverrideMoveName(int playerIndex, string moveName, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex] || string.IsNullOrEmpty(moveName)) return null;
            if (moveName == "move_heavy_plane_donut") return "move_heavy_jetfire_shoot";
            return null;
        }
    }
}

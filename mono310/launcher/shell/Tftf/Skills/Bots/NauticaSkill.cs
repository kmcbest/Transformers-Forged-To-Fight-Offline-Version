using System;

namespace Tftf.Skills.Bots
{
    // 小淘气 (Nautica / nautica_gs) — IDW 量子工程师·侦查系
    // 核心机制：远距离格挡0.6s切换相位冲撞(默认)/量子炮击 + 量子分流净化回能 + 灵巧舞步极限闪避 + 双模态重击与SP联动
    public sealed class NauticaSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "nautica"; } }
        public override string DisplayNameZh { get { return "小淘气"; } }

        private const long SwitchHoldMs = 600L;
        private const long ShuntWindowMs = 2000L;

        // Animator hashes for dual heavy attack (aligned with nativehook/hook.c & BlitzwingSkill)
        private const int HashHeavyAttack = unchecked((int)2579208148u);
        private const int HashMisc01 = 732291567;

        private readonly bool[] _active = new bool[2];
        private readonly bool[] _inited = new bool[2];

        // 0 = 相位冲撞 (默认，近战物理), 1 = 量子炮击 (远程能量)
        private readonly int[] _mode = new int[2];
        private readonly bool[] _blockHolding = new bool[2];
        private readonly bool[] _blockSwitched = new bool[2];
        private readonly long[] _blockSwitchMs = new long[2];
        private readonly long[] _lastModeSwitchMs = new long[2];
        private readonly long[] _lastDodgeRewardMs = new long[2];
        private readonly int[] _activeSpLevel = new int[2];
        private readonly bool[] _sp1Hit2Handled = new bool[2];
        private readonly bool[] _sp2Hit2Handled = new bool[2];

        private static readonly string[] ShuntDebuffIds = new string[]
        {
            "dmg_shock", "shock",
            "power_lock", "nautica_sp3_power_lock", "solus_sp2_power_lock", "solus_rune_forbidden",
            "power_rate_debuff", "power_drain"
        };

        private static readonly string[] TargetShockOrLeakIds = new string[]
        {
            "dmg_shock", "shock",
            "nautica_cannon_shock", "nautica_sp2_shock", "nautica_sp3_shock",
            "power_leak", "nautica_cannon_power_leak"
        };

        private static float GetSigScale(int p, ISkillBridge env)
        {
            int sig = env.GetSigLevel(p);
            if (sig <= 0) return -1f;
            float t = (float)(sig - 1) / 99.0f;
            if (t < 0f) t = 0f;
            if (t > 1f) t = 1f;
            return t;
        }

        private static bool HasShockOrLeak(int targetIndex, ISkillBridge env)
        {
            for (int i = 0; i < TargetShockOrLeakIds.Length; i++)
                if (env.HasBuff(targetIndex, TargetShockOrLeakIds[i])) return true;
            return false;
        }

        private void ApplyModeIcon(int p, ISkillBridge env)
        {
            env.ConsumeBuff(p, "nautica_mode_phase", 99);
            env.ConsumeBuff(p, "nautica_mode_cannon", 99);
            if (_mode[p] == 0)
                env.ApplyBuff(p, "nautica_mode_phase", -1.0f);
            else
                env.ApplyBuff(p, "nautica_mode_cannon", -1.0f);
        }

        private void GrantSigCritDmgStack(int p, ISkillBridge env)
        {
            if (env.GetSigLevel(p) <= 0) return;
            // 最多叠加 3 层（可刷新）
            int cur = env.CountBuffs(p, "nautica_sig_crit_dmg");
            if (cur >= 3)
            {
                env.ConsumeBuff(p, "nautica_sig_crit_dmg", 99);
                for (int i = 0; i < 3; i++)
                    env.ApplyBuff(p, "nautica_sig_crit_dmg", 6.0f);
            }
            else
            {
                env.ApplyBuff(p, "nautica_sig_crit_dmg", 6.0f);
            }
        }

        private void TriggerNimbleFootwork(int p, long nowMs, ISkillBridge env)
        {
            if (_lastDodgeRewardMs[p] > 0 && nowMs >= _lastDodgeRewardMs[p] && nowMs - _lastDodgeRewardMs[p] < 650L)
                return;
            _lastDodgeRewardMs[p] = nowMs;

            // 1 秒内获得最大能量槽 3% 的能量获取 + 1 层 15% 暴击率增益（6秒，最多3层可刷新）
            env.ApplyBuff(p, "nautica_dodge_power", 1.0f);
            env.AddMana(p, 3.0f * 0.03f);
            int cur = env.CountBuffs(p, "nautica_dodge_crit_rate");
            if (cur >= 3)
            {
                env.ConsumeBuff(p, "nautica_dodge_crit_rate", 99);
                for (int i = 0; i < 3; i++)
                    env.ApplyBuff(p, "nautica_dodge_crit_rate", 6.0f);
            }
            else
            {
                env.ApplyBuff(p, "nautica_dodge_crit_rate", 6.0f);
            }

            // 招牌：极限闪避也叠加 1 层暴击伤害增益
            GrantSigCritDmgStack(p, env);
            env.Log("NAUTICA_FOOTWORK: P" + p + " nimble footwork triggered (+3% power, +15% crit rate)");
        }

        private static bool DispelOneShieldOrPowerBuff(int tp, ISkillBridge env)
        {
            string removed;
            if (env.DispelRandomBuffByMask(tp, DispelMask.Power, out removed))
                return true;
            if (env.DispelRandomBuffByMask(tp, DispelMask.Armor, out removed))
                return true;
            string[] explicitShields = new string[]
            {
                "force_shield", "shield", "solus_blue_shield", "solus_purple_shield",
                "power_gain", "power_rate"
            };
            for (int i = 0; i < explicitShields.Length; i++)
            {
                if (env.HasBuff(tp, explicitShields[i]))
                {
                    env.ConsumeBuff(tp, explicitShields[i], 1);
                    return true;
                }
            }
            return false;
        }

        private static int DispelAllShieldAndPowerBuffs(int tp, ISkillBridge env)
        {
            int total = 0;
            for (int guard = 0; guard < 16; guard++)
            {
                if (!DispelOneShieldOrPowerBuff(tp, env)) break;
                total++;
            }
            return total;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _active[playerIndex] = Matches(env.GetBotId(playerIndex));
            _inited[playerIndex] = false;
            _mode[playerIndex] = 0; // 默认相位冲撞
            _blockHolding[playerIndex] = false;
            _blockSwitched[playerIndex] = false;
            _blockSwitchMs[playerIndex] = 0;
            _lastModeSwitchMs[playerIndex] = 0;
            _lastDodgeRewardMs[playerIndex] = 0;
            _activeSpLevel[playerIndex] = 0;
            _sp1Hit2Handled[playerIndex] = false;
            _sp2Hit2Handled[playerIndex] = false;

            if (_active[playerIndex])
            {
                env.ConsumeBuff(playerIndex, "nautica_mode_phase", 99);
                env.ConsumeBuff(playerIndex, "nautica_mode_cannon", 99);
                env.ConsumeBuff(playerIndex, "nautica_mode_switching", 99);
                env.ConsumeBuff(playerIndex, "nautica_sig_crit_dmg", 99);
                env.ConsumeBuff(playerIndex, "nautica_phase_crit_rate", 99);
                env.ConsumeBuff(playerIndex, "nautica_dodge_crit_rate", 99);
                env.ConsumeBuff(playerIndex, "nautica_sp3_melee_evade", 99);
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
                    env.ApplyBuff(playerIndex, "nautica_mode_switching", 0.6f);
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
                env.ConsumeBuff(playerIndex, "nautica_mode_switching", 99);
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            _blockHolding[playerIndex] = false;
            _blockSwitched[playerIndex] = false;
            _blockSwitchMs[playerIndex] = 0;
            env.ConsumeBuff(playerIndex, "nautica_mode_switching", 99);
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!_active[p]) continue;

                if (!_inited[p])
                {
                    _inited[p] = true;
                    ApplyModeIcon(p, env);
                }

                // 远距离按住格挡 0.6 秒切换量子模态（持续按住仅切换一次）
                if (_blockHolding[p] && !_blockSwitched[p] && _blockSwitchMs[p] > 0 && nowMs >= _blockSwitchMs[p])
                {
                    _blockSwitched[p] = true;
                    _blockSwitchMs[p] = 0;
                    env.ConsumeBuff(p, "nautica_mode_switching", 99);
                    _mode[p] = 1 - _mode[p];
                    _lastModeSwitchMs[p] = nowMs;
                    ApplyModeIcon(p, env);
                    GrantSigCritDmgStack(p, env);
                    string label = _mode[p] == 0 ? "相位冲撞" : "量子炮击";
                    env.Overlay("[" + (p == 0 ? "小淘气" : "敌方小淘气") + "] 切换：" + label);
                    env.Log("NAUTICA_MODE: P" + p + " switched to " + label);
                }
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            // 量子分流：切换模态后 2 秒内发起任意形态重击，净化自身所有震击、能量锁定与能量功率减益，每净化 1 个获 5% 最大能量
            if (actionType == 4 || actionType == 0x100)
            {
                long nowMs = env.NowMs();
                if (_lastModeSwitchMs[playerIndex] > 0 && nowMs >= _lastModeSwitchMs[playerIndex] &&
                    nowMs - _lastModeSwitchMs[playerIndex] <= ShuntWindowMs)
                {
                    int purified = 0;
                    for (int i = 0; i < ShuntDebuffIds.Length; i++)
                    {
                        int cnt = env.CountBuffs(playerIndex, ShuntDebuffIds[i]);
                        if (cnt > 0)
                        {
                            env.ConsumeBuff(playerIndex, ShuntDebuffIds[i], cnt);
                            purified += cnt;
                        }
                    }
                    if (purified > 0)
                    {
                        env.AddMana(playerIndex, 3.0f * 0.05f * purified);
                        env.ApplyBuff(playerIndex, "nautica_shunt_purify", 0.5f);
                        env.Log("NAUTICA_SHUNT: P" + playerIndex + " purified " + purified + " debuffs, +" + (purified * 5) + "% power");
                    }
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            if (entered)
            {
                _activeSpLevel[playerIndex] = spLevel;
                _sp1Hit2Handled[playerIndex] = false;
                _sp2Hit2Handled[playerIndex] = false;
            }
            else
            {
                if (spLevel == 3)
                {
                    // SP3 结束：获得 8 秒 35% 近战规避增益
                    env.ApplyBuff(playerIndex, "nautica_sp3_melee_evade", 8.0f);
                    env.Log("NAUTICA_SP3_END: P" + playerIndex + " gained 8s 35% melee evade");
                }
                _activeSpLevel[playerIndex] = 0;
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            // 量子炮击模式：SP2 最后一击不可防御
            if (_mode[attackerIndex] == 1 && _activeSpLevel[attackerIndex] == 2 && env.IsCurrentHitLast())
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            bool changed = false;
            if (atkLevel == 32 && hitIndex == 1)
            {
                // SP2 第 2 击（飞掷扳手）+100% 暴击率
                bonus += 1.0f;
                changed = true;
            }
            return changed;
        }

        public override bool OnCritDamageMod(int attackerIndex, int atkLevel, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            float t = GetSigScale(attackerIndex, env);
            if (t < 0f) return false;
            int stacks = Math.Min(3, env.CountBuffs(attackerIndex, "nautica_sig_crit_dmg"));
            if (stacks <= 0) return false;
            float perStack = 0.10f + 0.20f * t; // 10% ~ 30%
            bonus += stacks * perStack;
            return true;
        }

        public override bool OnAttackerPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return false;
            float t = GetSigScale(playerIndex, env);
            if (t < 0f) return false;
            int opp = 1 - playerIndex;
            if (env.IsMeleeAttacking(playerIndex) && HasShockOrLeak(opp, env))
            {
                float bonus = 0.15f + 0.20f * t; // 15% ~ 35%
                mult *= (1.0f + bonus);
                return true;
            }
            return false;
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p > 1) return false;
            // SP3 8 秒近战规避增益（35% 规避基础近战及 SP1/SP2 近战，严格双支截断）
            if (!ctx.IsRanged && env.HasBuff(p, "nautica_sp3_melee_evade"))
            {
                evade = env.RandomFloat() < 0.35f;
                return true;
            }
            return false;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex > 1 || !_active[evaderIndex]) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed || !Matches(ctx.TargetBotId)) return;
            int tp = ctx.TargetIndex;
            int ap = ctx.AttackerIndex;
            if (tp < 0 || tp > 1 || ap < 0 || ap > 1) return;
            if (env.IsDashAttacking(tp) || env.IsHeavyAttacking(tp) || env.IsBlocking(tp)) return;

            long nowMs = env.NowMs();
            long backMs = env.GetLastBackdashMs(tp);
            long sideMs = env.GetLastSidestepMs(tp);
            long lastDodgeMs = (backMs > sideMs) ? backMs : sideMs;

            bool explicitEvade = (ctx.Flags & (HitResultFlagBits.Evaded | HitResultFlagBits.Avoided)) != 0u;
            bool activeDodge = (lastDodgeMs > 0 && nowMs >= lastDodgeMs && nowMs - lastDodgeMs <= 850L);
            if (!explicitEvade && !activeDodge) return;

            // 极限闪避对手的前冲攻击、近战攻击或远程攻击（同横炮判定）
            int al = ctx.AttackLevel;
            if (al == 1 || al == 2 || al == 4 || al == 8)
                TriggerNimbleFootwork(tp, nowMs, env);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1 || !_active[ap]) return;

            // 招牌：对手处于震击或能量流失时，所有暴击获得 30%~80% 护甲穿透
            if (ctx.IsCrit)
            {
                float t = GetSigScale(ap, env);
                if (t >= 0f && HasShockOrLeak(tp, env))
                {
                    float pierce = 0.30f + 0.50f * t;
                    ctx.ArmorPenetration = Math.Max(ctx.ArmorPenetration, pierce);
                }
            }

            // SP2 相位冲撞模式：本技能期间获得 100% 护甲穿透
            if ((ctx.SpecialIndex == 2 || ctx.ActionType == 32) && _mode[ap] == 0)
            {
                ctx.ArmorPenetration = Math.Max(ctx.ArmorPenetration, 1.0f);
            }

            if (ctx.IsBlocked) return;

            // 1. 双形态重击
            if (ctx.IsHeavy && ctx.IsLastHit)
            {
                if (_mode[ap] == 0)
                {
                    // 相位冲撞重击：100% 驱散对手 1 个护盾/能量获取/能量功率增益，成功则额外造成 50% ATK 即时伤害
                    if (DispelOneShieldOrPowerBuff(tp, env))
                    {
                        float extra = env.GetAttack(ap) * 0.50f;
                        if (extra > 0f) env.DealDamage(tp, extra);
                        env.ApplyBuff(tp, "nautica_nullify_callout", 0.5f);
                        env.Log("NAUTICA_PHASE_HEAVY: P" + ap + " nullified buff on P" + tp + " -> +" + extra + " instant dmg");
                    }
                    // 获得 1 层 20% 暴击率增益，持续 6 秒，最多叠加 2 层
                    int cur = env.CountBuffs(ap, "nautica_phase_crit_rate");
                    if (cur >= 2)
                    {
                        env.ConsumeBuff(ap, "nautica_phase_crit_rate", 99);
                        env.ApplyBuff(ap, "nautica_phase_crit_rate", 6.0f);
                        env.ApplyBuff(ap, "nautica_phase_crit_rate", 6.0f);
                    }
                    else
                    {
                        env.ApplyBuff(ap, "nautica_phase_crit_rate", 6.0f);
                    }
                }
                else
                {
                    // 量子炮击重击：80% 震击(5s 55% ATK)；100% 能量流失(5s 扣 4% 最大能量，最多 3 层)
                    if (env.RandomFloat() < 0.80f)
                        env.ApplyBuff(tp, "nautica_cannon_shock", 5.0f);
                    int leakCnt = env.CountBuffs(tp, "nautica_cannon_power_leak");
                    if (leakCnt < 3)
                    {
                        env.ApplyBuff(tp, "nautica_cannon_power_leak", 5.0f);
                        leakCnt++;
                    }
                    env.SetPowerLeak(tp, 5000, 0.024f * leakCnt);
                }
                return;
            }

            // 2. SP1：第 2 击命中
            if ((ctx.SpecialIndex == 1 || ctx.ActionType == 16) && !_sp1Hit2Handled[ap] && (ctx.HitIndex == 1 || ctx.IsLastHit))
            {
                _sp1Hit2Handled[ap] = true;
                int dispelled = DispelAllShieldAndPowerBuffs(tp, env);
                if (dispelled > 0)
                    env.ApplyBuff(tp, "nautica_nullify_callout", 0.5f);
                if (_mode[ap] == 0)
                {
                    // 相位冲撞模式：65% 眩晕 2 秒
                    if (env.RandomFloat() < 0.65f)
                        env.StunPlayer(tp, 2.0f);
                }
                else
                {
                    // 量子炮击模式：100% 刷新对手身上所有震击与能量流失倒计时
                    env.RefreshTargetDebuffs(tp);
                    int leakCnt = env.CountBuffs(tp, "nautica_cannon_power_leak");
                    if (leakCnt > 0) env.SetPowerLeak(tp, 5000, 0.024f * leakCnt);
                }
                return;
            }

            // 3. SP2：第 2 击能量燃烧扣 12% 最大能量；末击 100% 震击
            if (ctx.SpecialIndex == 2 || ctx.ActionType == 32)
            {
                if (ctx.HitIndex == 1 && !_sp2Hit2Handled[ap])
                {
                    _sp2Hit2Handled[ap] = true;
                    env.AddMana(tp, -3.0f * 0.12f);
                    env.Log("NAUTICA_SP2_BURN: P" + ap + " burned 12% max power on P" + tp);
                }
                if (ctx.IsLastHit)
                {
                    env.ApplyBuff(tp, "nautica_sp2_shock", 6.0f);
                }
                return;
            }

            // 4. SP3：第 2 击能量锁定 10 秒；第 3 击震击 8 秒
            if (ctx.SpecialIndex == 3 || ctx.ActionType == 64)
            {
                if (ctx.HitIndex == 1)
                {
                    env.ApplyBuff(tp, "nautica_sp3_power_lock", 10.0f);
                    env.SetPowerLock(tp, 10000);
                }
                if (ctx.HitIndex == 2 || ctx.IsLastHit)
                {
                    env.ApplyBuff(tp, "nautica_sp3_shock", 8.0f);
                }
            }
        }

        // === 双形态重击动作切换钩子 ===
        // 0 = 相位冲撞 (默认 HeavyAttack + move_heavy_chromia_donut, 近战)
        // 1 = 量子炮击 (Base.Misc01 + move_heavy_nautica_shoot, 远程)
        public override int OnOverrideAnimHash(int playerIndex, int hash, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return hash;
            if (hash == HashHeavyAttack && _mode[playerIndex] == 1)
                return HashMisc01;
            return hash;
        }

        public override bool OnHasRangedHeavyOverride(int playerIndex, out bool hasRangedHeavy, ISkillBridge env)
        {
            hasRangedHeavy = false;
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return false;
            hasRangedHeavy = (_mode[playerIndex] == 1);
            return true;
        }

        public override string OnOverrideMoveName(int playerIndex, string moveName, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex] || string.IsNullOrEmpty(moveName)) return null;
            if (_mode[playerIndex] == 1 && moveName == "move_heavy_chromia_donut")
                return "move_heavy_nautica_shoot";
            if (_mode[playerIndex] == 0 && moveName == "move_heavy_nautica_shoot")
                return "move_heavy_chromia_donut";
            return null;
        }
    }
}

using System;

namespace Tftf.Skills.Bots
{
    // 眩晕 (Blackout / blackout_cin_tf)
    public sealed class BlackoutSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "blackout"; } }
        public override string DisplayNameZh { get { return "眩晕"; } }

        private const int EmpNone = 0;
        private const int EmpCooldown = 1;
        private const int EmpReady = 2;

        private readonly int[] _combo = new int[2];
        private readonly bool[] _furyActive = new bool[2];
        private readonly int[] _activeSp = new int[2];
        private readonly bool[] _sp1WindowActive = new bool[2];
        private readonly bool[] _sp1UnblockableOn = new bool[2];
        private readonly long[] _sp1StartMs = new long[2];
        private readonly long[] _sp1ExitMs = new long[2];
        private readonly bool[] _empInited = new bool[2];
        private readonly int[] _empState = new int[2];
        private readonly long[] _empCdEndMs = new long[2];
        private readonly long[] _empLastResetMs = new long[2];
        private long _lastFurySyncMs;

        private void ClearSp1Unblockable(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (_sp1UnblockableOn[p] || env.HasBuff(p, "blackout_sp1_unblockable"))
                env.ConsumeBuff(p, "blackout_sp1_unblockable", 99);
            _sp1UnblockableOn[p] = false;
            _sp1WindowActive[p] = false;
            _sp1StartMs[p] = 0;
            _sp1ExitMs[p] = 0;
        }

        private void ShowSp1Unblockable(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || _sp1UnblockableOn[p]) return;
            _sp1UnblockableOn[p] = true;
            env.ApplyBuff(p, "blackout_sp1_unblockable", 3.5f);
        }

        private void ActivateEmpCharge(int p, long nowMs, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || !Matches(env.GetBotId(p))) return;
            _empInited[p] = true;
            _empState[p] = EmpReady;
            _empCdEndMs[p] = 0;
            env.ConsumeBuff(p, "blackout_emp_cooldown", 99);
            if (!env.HasBuff(p, "blackout_emp_charge"))
                env.ApplyBuff(p, "blackout_emp_charge", -1.0f);
        }

        private void ResetEmpToCooldown(int p, long nowMs, bool isInit, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || !Matches(env.GetBotId(p))) return;
            if (!isInit && _empLastResetMs[p] > 0 && nowMs - _empLastResetMs[p] < 80) return;

            _empLastResetMs[p] = nowMs;
            _empInited[p] = true;
            _empState[p] = EmpCooldown;
            _empCdEndMs[p] = nowMs + 15000;
            env.ConsumeBuff(p, "blackout_emp_charge", 99);
            env.ConsumeBuff(p, "blackout_emp_cooldown", 99);
            env.ApplyBuff(p, "blackout_emp_cooldown", 15.0f);
        }

        private void ReleaseEmpPulse(int ap, int tp, ISkillBridge env)
        {
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;
            float atk = env.GetAttack(ap);
            if (atk <= 0f) atk = 3400f;
            float shockDmg = atk * 0.60f;
            env.DealDamage(tp, shockDmg);
            env.ApplyBuff(tp, "blackout_emp_shock_callout", 0.5f);
            env.ApplyBuff(tp, "blackout_emp_stun", 3.0f);
            env.StunPlayer(tp, 3.0f);
            env.PlayBotMove(ap, "blackout_emp_pulse");
            env.Log("BLACKOUT_EMP_PULSE: P" + ap + " -> P" + tp + " shockDmg=" + shockDmg.ToString("0.0") + " stun=3.0s");
            ResetEmpToCooldown(ap, env.NowMs(), true, env);
        }

        private void SyncInfiniteFury(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || !Matches(env.GetBotId(p))) return;
            float cc = env.GetTotalCritChance(p);
            if (cc > 1.0001f)
            {
                if (!_furyActive[p])
                {
                    _furyActive[p] = true;
                    env.ApplyBuff(p, "blackout_infinite_fury_crit_dmg", -1.0f);
                }
            }
            else if (_furyActive[p])
            {
                _furyActive[p] = false;
                env.ConsumeBuff(p, "blackout_infinite_fury_crit_dmg", 99);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            int opp = 1 - playerIndex;
            _combo[playerIndex] = 0;
            _furyActive[playerIndex] = false;
            _activeSp[playerIndex] = 0;
            _sp1WindowActive[playerIndex] = false;
            _sp1UnblockableOn[playerIndex] = false;
            _sp1StartMs[playerIndex] = 0;
            _sp1ExitMs[playerIndex] = 0;
            _empInited[playerIndex] = false;
            _empState[playerIndex] = EmpNone;
            _empCdEndMs[playerIndex] = 0;
            _empLastResetMs[playerIndex] = 0;
            _lastFurySyncMs = 0;
            env.ConsumeBuff(playerIndex, "blackout_sp1_special_damage", 99);
            env.ConsumeBuff(playerIndex, "blackout_sp1_crit_damage", 99);
            env.ConsumeBuff(playerIndex, "blackout_emp_cooldown", 99);
            env.ConsumeBuff(playerIndex, "blackout_emp_charge", 99);
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (modId.IndexOf("blackout_emp_charge", StringComparison.OrdinalIgnoreCase) >= 0 && _empState[targetPlayerIndex] != EmpReady)
                ActivateEmpCharge(targetPlayerIndex, env.NowMs(), env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            long nowMs = env.NowMs();
            if (entered)
            {
                _activeSp[playerIndex] = spLevel;
                if (spLevel == 1)
                {
                    ClearSp1Unblockable(playerIndex, env);
                    _sp1WindowActive[playerIndex] = true;
                    _sp1StartMs[playerIndex] = nowMs;
                    _sp1ExitMs[playerIndex] = 0;
                    if (!env.HasBuff(playerIndex, "blackout_sp1_special_damage"))
                        env.ApplyBuff(playerIndex, "blackout_sp1_special_damage", 3.5f);
                }
                else if (spLevel == 2 && !env.HasBuff(playerIndex, "blackout_sp2_crit_damage"))
                {
                    env.ApplyBuff(playerIndex, "blackout_sp2_crit_damage", 4.0f);
                }
            }
            else
            {
                if (_activeSp[playerIndex] == spLevel) _activeSp[playerIndex] = 0;
                if (spLevel == 1)
                {
                    _sp1ExitMs[playerIndex] = nowMs;
                    env.ConsumeBuff(playerIndex, "blackout_sp1_special_damage", 99);
                    env.ConsumeBuff(playerIndex, "blackout_sp1_crit_damage", 99);
                }
                else if (spLevel == 2)
                {
                    env.ConsumeBuff(playerIndex, "blackout_sp2_crit_damage", 99);
                }
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (atkLevel == 64 && isLastHit)
            {
                bonus += 0.50f;
                return true;
            }
            return false;
        }

        public override bool OnCritDamageMod(int attackerIndex, int atkLevel, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !Matches(env.GetBotId(attackerIndex))) return false;
            float cc = env.GetTotalCritChance(attackerIndex);
            if (cc > 1.0001f)
            {
                // Infinite Fury: every 1% crit rate over 100% converts 1:1 into +1% crit damage.
                bonus += (cc - 1.0f);
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (Matches(ctx.AttackerBotId))
            {
                if (ctx.SpecialIndex == 1 || ctx.ActionType == 16 || env.HasBuff(ap, "blackout_sp1_special_damage"))
                    ctx.ModifiedDamage *= 1.30f;

                if (!ctx.IsBlocked)
                {
                    _combo[ap]++;
                    if (_combo[ap] % 5 == 0 && _combo[ap] / 5 <= 99)
                        env.ApplyBuff(ap, "blackout_combo_crit_rate", -1.0f);

                    if (_empState[ap] == EmpReady)
                    {
                        bool isL4 = ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex == 3);
                        bool isM2 = ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.ActionType == 2 && (env.GetComboMediumIndex(ap) >= 2 || ctx.HitIndex == 1);
                        if (isL4 || isM2)
                            ReleaseEmpPulse(ap, tp, env);
                    }
                }

                if (ctx.IsHeavy && ctx.IsCrit && !ctx.IsBlocked)
                    env.ApplyBuff(tp, "blackout_heavy_crit_burn", 6.0f);

                if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                {
                    env.ApplyBuff(tp, "blackout_sp3_crit_resist_debuff", -1.0f);
                    if (ctx.IsCrit)
                        env.ApplyBuff(tp, "blackout_sp3_crit_burn", 6.0f);
                }
                SyncInfiniteFury(ap, env);
            }

            if (Matches(ctx.TargetBotId) && !ctx.IsBlocked)
                ResetEmpToCooldown(tp, env.NowMs(), false, env);
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int al = ctx.AttackLevel;

            if (al == 16)
            {
                if (!ctx.IsLastHit)
                {
                    if (_sp1WindowActive[ap]) ShowSp1Unblockable(ap, env);
                }
                else
                {
                    ClearSp1Unblockable(ap, env);
                }
                return;
            }
            if (al == 32 || al == 64) return;

            if ((al == 1 || al == 2 || al == 4 || al == 8) && ctx.IsMissed && env.GetSigLevel(ap) > 0)
            {
                if (env.HasBuff(ap, "blackout_sig_whiff_power_gain"))
                    env.ConsumeBuff(ap, "blackout_sig_whiff_power_gain", 1);
                env.ApplyBuff(ap, "blackout_sig_whiff_power_gain", 3.0f);
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (_sp1UnblockableOn[playerIndex]) ClearSp1Unblockable(playerIndex, env);
            env.ConsumeBuff(playerIndex, "blackout_sp1_special_damage", 99);
            env.ConsumeBuff(playerIndex, "blackout_sp1_crit_damage", 99);
            env.ConsumeBuff(playerIndex, "blackout_sp2_crit_damage", 99);
            _activeSp[playerIndex] = 0;

            if (_combo[playerIndex] > 0)
            {
                _combo[playerIndex] = 0;
                _furyActive[playerIndex] = false;
                env.ConsumeBuff(playerIndex, "blackout_combo_crit_rate", 99);
                env.ConsumeBuff(playerIndex, "blackout_infinite_fury_crit_dmg", 99);
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            int ap = 1 - ctx.TargetPlayerIndex;
            if (ap < 0 || ap >= 2 || !Matches(env.GetBotId(ap))) return false;

            if (_activeSp[ap] == 1 && ctx.ModifierId.IndexOf("bleed", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                ctx.AllowApplication = false;
                return true;
            }
            if (ctx.ModifierId.IndexOf("blackout_sp3_crit_resist_debuff", StringComparison.OrdinalIgnoreCase) >= 0 && !ctx.CurrentHitIsLast)
            {
                ctx.AllowApplication = false;
                return true;
            }
            return false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (_sp1WindowActive[p])
                {
                    if (!_sp1UnblockableOn[p] && _sp1StartMs[p] > 0 && nowMs >= _sp1StartMs[p] + 800)
                        ShowSp1Unblockable(p, env);
                    if (_sp1ExitMs[p] > 0 && nowMs >= _sp1ExitMs[p] + 1200)
                        ClearSp1Unblockable(p, env);
                    else if (_sp1StartMs[p] > 0 && nowMs >= _sp1StartMs[p] + 3500)
                        ClearSp1Unblockable(p, env);
                }

                if (!Matches(env.GetBotId(p)) || env.GetHpRatio(p) <= 0f) continue;
                if (!_empInited[p])
                {
                    ResetEmpToCooldown(p, nowMs, true, env);
                    continue;
                }
                if (_empState[p] == EmpCooldown && _empCdEndMs[p] > 0 && nowMs >= _empCdEndMs[p])
                {
                    ActivateEmpCharge(p, nowMs, env);
                }
            }

            if (nowMs >= _lastFurySyncMs + 250)
            {
                _lastFurySyncMs = nowMs;
                for (int p = 0; p < 2; p++)
                    SyncInfiniteFury(p, env);
            }
        }
    }
}

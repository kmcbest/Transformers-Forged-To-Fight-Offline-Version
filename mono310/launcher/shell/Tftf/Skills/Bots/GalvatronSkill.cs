using System;

namespace Tftf.Skills.Bots
{
    // 惊破天 (Galvatron / galvatron_gs_voyager2016)
    public sealed class GalvatronSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "galvatron"; } }
        public override string DisplayNameZh { get { return "惊破天"; } }

        private readonly int[] _charges = new int[2];
        private readonly bool[] _blocking = new bool[2];
        private readonly bool[] _chargingStarted = new bool[2];
        private readonly bool[] _vfxChargeOn = new bool[2];
        private readonly bool[] _vfxFullOn = new bool[2];
        private readonly bool[] _fullTimerActive = new bool[2];
        private readonly long[] _fullTimerRemMs = new long[2];
        private readonly bool[] _spPaused = new bool[2];
        private readonly long[] _lastTickMs = new long[2];
        private readonly long[] _chargeAccumMs = new long[2];
        private readonly int[] _powerTicksLeft = new int[2];
        private readonly long[] _nextPowerMs = new long[2];
        private readonly bool[] _unicronRolled = new bool[2];

        private void SetVfx(int p, bool wantCharge, bool wantFull, ISkillBridge env)
        {
            if (wantCharge && !_vfxChargeOn[p])
            {
                _vfxChargeOn[p] = true;
                env.ApplyBuff(p, "galvatron_channel_vfx", -1.0f);
                env.PlayBotMove(p, "charge");
            }
            else if (!wantCharge && _vfxChargeOn[p])
            {
                _vfxChargeOn[p] = false;
                env.ConsumeBuff(p, "galvatron_channel_vfx", 99);
                env.StopBotMove(p, "charge");
            }

            if (wantFull && !_vfxFullOn[p])
            {
                _vfxFullOn[p] = true;
                env.ApplyBuff(p, "galvatron_channel_full_vfx", -1.0f);
                env.PlayBotMove(p, "charge_done");
            }
            else if (!wantFull && _vfxFullOn[p])
            {
                _vfxFullOn[p] = false;
                env.ConsumeBuff(p, "galvatron_channel_full_vfx", 99);
                env.StopBotMove(p, "charge_done");
            }
        }

        private void ConsumeAllCharges(int p, ISkillBridge env)
        {
            if (_charges[p] > 0 || _fullTimerActive[p])
            {
                _charges[p] = 0;
                _fullTimerActive[p] = false;
                _fullTimerRemMs[p] = 0;
                _chargeAccumMs[p] = 0;
                _unicronRolled[p] = false;
                env.ConsumeBuff(p, "galvatron_dark_energy_charge", 99);
                env.ConsumeBuff(p, "galvatron_dark_energy_full_cd", 99);
                SetVfx(p, false, false, env);
            }
        }

        private void TriggerUnicronWill(int p, ISkillBridge env)
        {
            if (env.GetSigLevel(p) <= 0 || _unicronRolled[p]) return;
            _unicronRolled[p] = true;
            int opp = 1 - p;
            float oppHpR = env.GetHpRatio(opp);
            if (oppHpR < 0f) oppHpR = 1f;
            if (oppHpR > 1f) oppHpR = 1f;
            float chance = (1.0f - oppHpR) * 0.50f;
            if (env.RandomFloat() < chance)
            {
                env.SetUnstoppable(p, 6000);
                env.ApplyBuff(p, "galvatron_unicron_unstoppable", 6.0f);
                env.ApplyBuff(p, "galvatron_unicron_power", 6.0f);
                _powerTicksLeft[p] = 12;
                _nextPowerMs[p] = env.NowMs() + 500;
            }
        }

        private void ReachFull30(int p, ISkillBridge env)
        {
            _charges[p] = 30;
            _fullTimerActive[p] = true;
            _fullTimerRemMs[p] = 6000;
            if (!_spPaused[p])
                env.ApplyBuff(p, "galvatron_dark_energy_full_cd", 6.0f);
            SetVfx(p, false, true, env);
            TriggerUnicronWill(p, env);
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            SetVfx(playerIndex, false, false, env);
            _charges[playerIndex] = 0;
            _blocking[playerIndex] = false;
            _chargingStarted[playerIndex] = false;
            _fullTimerActive[playerIndex] = false;
            _fullTimerRemMs[playerIndex] = 0;
            _spPaused[playerIndex] = false;
            _lastTickMs[playerIndex] = env.NowMs();
            _chargeAccumMs[playerIndex] = 0;
            _powerTicksLeft[playerIndex] = 0;
            _nextPowerMs[playerIndex] = 0;
            _unicronRolled[playerIndex] = false;
            env.ConsumeBuff(playerIndex, "galvatron_dark_energy_charge", 99);
            env.ConsumeBuff(playerIndex, "galvatron_dark_energy_full_cd", 99);
            env.ConsumeBuff(playerIndex, "galvatron_unicron_unstoppable", 99);
            env.ConsumeBuff(playerIndex, "galvatron_unicron_power", 99);
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            _blocking[playerIndex] = entered;
            if (!entered)
            {
                _chargingStarted[playerIndex] = false;
                if (!_fullTimerActive[playerIndex])
                    SetVfx(playerIndex, false, false, env);
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            _blocking[playerIndex] = false;
            _chargingStarted[playerIndex] = false;
            if (!_fullTimerActive[playerIndex])
                SetVfx(playerIndex, false, false, env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (entered && (spLevel == 2 || spLevel == 3))
            {
                _spPaused[playerIndex] = true;
                _chargingStarted[playerIndex] = false;
                if (_fullTimerActive[playerIndex])
                    env.ConsumeBuff(playerIndex, "galvatron_dark_energy_full_cd", 99);
                if (spLevel == 3)
                {
                    int add = Math.Min(30, 60 - _charges[playerIndex]);
                    for (int i = 0; i < add; i++)
                        env.ApplyBuff(playerIndex, "galvatron_dark_energy_charge", -1.0f);
                    _charges[playerIndex] += add;
                    SetVfx(playerIndex, false, true, env);
                    TriggerUnicronWill(playerIndex, env);
                }
            }
            else if (!entered && (spLevel == 2 || spLevel == 3))
            {
                _spPaused[playerIndex] = false;
                if (_fullTimerActive[playerIndex] && _fullTimerRemMs[playerIndex] > 0 && _charges[playerIndex] > 0)
                    env.ApplyBuff(playerIndex, "galvatron_dark_energy_full_cd", (float)_fullTimerRemMs[playerIndex] / 1000f);
                else if (!_fullTimerActive[playerIndex] && _charges[playerIndex] >= 30)
                    ReachFull30(playerIndex, env);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (_lastTickMs[p] == 0) { _lastTickMs[p] = nowMs; continue; }
                long dtMs = Math.Max(0, nowMs - _lastTickMs[p]);
                _lastTickMs[p] = nowMs;

                if (_powerTicksLeft[p] > 0 && nowMs >= _nextPowerMs[p])
                {
                    _powerTicksLeft[p]--;
                    _nextPowerMs[p] = nowMs + 500;
                    env.AddMana(p, 0.075f);
                }

                if (_spPaused[p]) continue;

                if (_fullTimerActive[p])
                {
                    _fullTimerRemMs[p] -= dtMs;
                    if (_fullTimerRemMs[p] <= 0)
                        ConsumeAllCharges(p, env);
                    continue;
                }

                bool blockingNow = _blocking[p] || env.GetBlockEnterMs(p) > 0;
                bool inHitReact = env.IsHitReacting(p);
                bool rangedDist = !env.IsInMeleeRange(p);

                if (blockingNow && !inHitReact)
                {
                    if (!_chargingStarted[p] && rangedDist)
                        _chargingStarted[p] = true;
                    if (_chargingStarted[p])
                    {
                        SetVfx(p, true, false, env);
                        _chargeAccumMs[p] += dtMs;
                        while (_chargeAccumMs[p] >= 65 && _charges[p] < 30)
                        {
                            _chargeAccumMs[p] -= 65;
                            _charges[p]++;
                            env.ApplyBuff(p, "galvatron_dark_energy_charge", -1.0f);
                            if (_charges[p] >= 30)
                            {
                                _chargingStarted[p] = false;
                                ReachFull30(p, env);
                                break;
                            }
                        }
                    }
                    else
                    {
                        SetVfx(p, false, false, env);
                        _chargeAccumMs[p] = 0;
                    }
                }
                else
                {
                    _chargingStarted[p] = false;
                    SetVfx(p, false, false, env);
                    if (!blockingNow && _charges[p] > 0)
                    {
                        _chargeAccumMs[p] += dtMs;
                        while (_chargeAccumMs[p] >= 65 && _charges[p] > 0)
                        {
                            _chargeAccumMs[p] -= 65;
                            _charges[p]--;
                            env.ConsumeBuff(p, "galvatron_dark_energy_charge", 1);
                        }
                    }
                    else
                    {
                        _chargeAccumMs[p] = 0;
                    }
                }
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (atkLevel == 1 && env.GetComboLightIndex(attackerIndex) >= 3) { bonus += 0.50f; return true; }
            if (atkLevel == 2 && env.GetComboMediumIndex(attackerIndex) >= 1) { bonus += 0.50f; return true; }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            int charges = _charges[ap];

            if (ctx.IsRanged && charges > 0)
            {
                ctx.ModifiedDamage *= (1.0f + 0.05f * (float)charges);
                env.ApplyBuff(ap, "galvatron_dark_ranged_boost", 0.5f);
            }

            if (!ctx.IsRanged && ctx.SpecialIndex == 0 && ctx.IsCrit && charges > 0)
            {
                ctx.ModifiedDamage *= (1.0f + 0.05f * (float)charges);
                env.ApplyBuff(ap, "galvatron_dark_crit_damage", 0.5f);
            }

            if (ctx.IsHeavy && !ctx.IsBlocked && charges > 0)
            {
                if (env.RandomFloat() < 0.017f * (float)charges)
                {
                    env.DealDamage(tp, env.GetAttack(ap) * 1.40f);
                    env.ApplyBuff(tp, "galvatron_heavy_dark_burn", 0.5f);
                    ConsumeAllCharges(ap, env);
                }
            }

            if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked && charges > 0)
            {
                if (env.RandomFloat() < Math.Min(1.0f, 0.02f * (float)charges))
                {
                    env.ApplyBuff(tp, "galvatron_sp1_stun", 3.0f);
                    env.StunPlayer(tp, 3.0f);
                }
            }

            if (ctx.SpecialIndex == 2 && ctx.IsLastHit && !ctx.IsBlocked && charges > 0)
            {
                if (env.RandomFloat() < Math.Min(1.0f, 0.02f * (float)charges))
                {
                    env.DealDamage(tp, env.GetAttack(ap) * 1.40f);
                    env.ApplyBuff(tp, "galvatron_sp2_dark_burn", 0.5f);
                    ConsumeAllCharges(ap, env);
                }
            }

            if (ctx.SpecialIndex == 3 && ctx.IsLastHit && charges > 0)
            {
                float chance = charges >= 30 ? 1.0f : (0.033f * (float)charges);
                if (env.RandomFloat() < chance)
                {
                    env.DealDamage(tp, env.GetAttack(ap) * 1.40f);
                    env.ApplyBuff(tp, "galvatron_sp3_dark_burn", 0.5f);
                    ConsumeAllCharges(ap, env);
                }
            }
        }
    }
}

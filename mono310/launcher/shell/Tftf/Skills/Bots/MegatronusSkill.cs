using System;

namespace Tftf.Skills.Bots
{
    // 震天尊 (Megatronus / megatronus_gs_kabam)
    public sealed class MegatronusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "megatronus"; } }
        public override string DisplayNameZh { get { return "震天尊"; } }

        private const int RelicNone = 0;
        private const int RelicFury = 1;
        private const int RelicPreservation = 2;

        private readonly int[] _activeRelic = new int[2];
        private readonly long[] _lastTickMs = new long[2];
        private readonly int[] _lastPowerBar = new int[2];
        private readonly bool[] _combatStarted = new bool[2];
        private readonly bool[] _immortalityUsed = new bool[2];
        private readonly bool[] _immortalityActive = new bool[2];
        private readonly long[] _immortalityEndMs = new long[2];
        private readonly long[] _obedienceEndMs = new long[2];
        private readonly int[] _spLevel = new int[2];
        private readonly bool[] _directHitInProgress = new bool[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _activeRelic[playerIndex] = RelicNone;
            _lastTickMs[playerIndex] = 0;
            _lastPowerBar[playerIndex] = 0;
            _combatStarted[playerIndex] = false;
            _immortalityUsed[playerIndex] = false;
            _immortalityActive[playerIndex] = false;
            _immortalityEndMs[playerIndex] = 0;
            _obedienceEndMs[playerIndex] = 0;
            _spLevel[playerIndex] = 0;
            _directHitInProgress[playerIndex] = false;

            env.ConsumeBuff(playerIndex, "megatronus_relic_fury_vfx", 99);
            env.ConsumeBuff(playerIndex, "megatronus_relic_preservation_vfx", 99);
            env.ConsumeBuff(playerIndex, "megatronus_relic_immortality_vfx", 99);
            if (!Matches(env.GetBotId(playerIndex))) return;

            _activeRelic[playerIndex] = RelicFury;
            env.StopBotMove(playerIndex, "relic_orange");
            env.StopBotMove(playerIndex, "relic_blue");
            env.StopBotMove(playerIndex, "relic_white");
            env.SetMana(playerIndex, 0.0f);

            float maxHp = env.GetMaxHp(playerIndex);
            if (maxHp > 0f && env.GetHp(playerIndex) < maxHp * 0.10f)
                _immortalityUsed[playerIndex] = true;

            env.ApplyBuff(playerIndex, "megatronus_relic_fury");
            env.ApplyBuff(playerIndex, "megatronus_relic_fury_vfx");
            env.PlayBotMove(playerIndex, "relic_orange");
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2 && Matches(env.GetBotId(playerIndex)))
            {
                mult = 0.0f;
                return true;
            }
            return false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (!_combatStarted[p])
                {
                    _combatStarted[p] = true;
                    _lastTickMs[p] = nowMs;
                    _lastPowerBar[p] = 0;
                    env.SetMana(p, 0.0f);
                    env.PlayBotMove(p, "relic_orange");
                    continue;
                }

                float curMana = env.GetMana(p);
                if (_lastTickMs[p] == 0)
                {
                    _lastTickMs[p] = nowMs;
                }
                else if (nowMs > _lastTickMs[p])
                {
                    long dtMs = Math.Min(100, nowMs - _lastTickMs[p]);
                    _lastTickMs[p] = nowMs;

                    if (!env.HasBuff(p, "power_lock") && !env.IsSpecialAttacking(p))
                    {
                        float netRate = 1.0f / 14.0f;
                        int leakStacks = Math.Min(5, env.CountBuffs(p, "power_leak"));
                        if (leakStacks > 0)
                            netRate -= (float)leakStacks * 0.0288f;

                        if (curMana >= 3.0f && netRate >= 0f)
                            env.SetMana(p, 3.0f);
                        else
                        {
                            env.AddMana(p, ((float)dtMs / 1000f) * netRate);
                            if (env.GetMana(p) >= 2.99f && netRate > 0f)
                                env.SetMana(p, 3.0f);
                        }
                    }
                }

                curMana = env.GetMana(p);
                int curBar = Math.Min(3, (int)(curMana + 0.001f));
                if (curBar > _lastPowerBar[p])
                {
                    if (_activeRelic[p] == RelicFury)
                    {
                        _activeRelic[p] = RelicPreservation;
                        env.ConsumeBuff(p, "megatronus_relic_fury", 99);
                        env.ConsumeBuff(p, "megatronus_relic_fury_vfx", 99);
                        env.StopBotMove(p, "relic_orange");
                        env.ApplyBuff(p, "megatronus_relic_preservation");
                        env.ApplyBuff(p, "megatronus_relic_preservation_vfx");
                        env.PlayBotMove(p, "relic_blue");
                    }
                    else
                    {
                        _activeRelic[p] = RelicFury;
                        env.ConsumeBuff(p, "megatronus_relic_preservation", 99);
                        env.ConsumeBuff(p, "megatronus_relic_preservation_vfx", 99);
                        env.StopBotMove(p, "relic_blue");
                        env.ApplyBuff(p, "megatronus_relic_fury");
                        env.ApplyBuff(p, "megatronus_relic_fury_vfx");
                        env.PlayBotMove(p, "relic_orange");
                    }
                    _lastPowerBar[p] = curBar;

                    if (env.GetSigLevel(p) > 0 && env.RandomFloat() < 0.65f)
                    {
                        _obedienceEndMs[p] = nowMs + 7000;
                        env.ApplyBuff(1 - p, "megatronus_relic_obedience", 7.0f);
                    }
                }
                else if (curBar < _lastPowerBar[p])
                {
                    _lastPowerBar[p] = curBar;
                }

                if (_obedienceEndMs[p] > 0 && nowMs >= _obedienceEndMs[p])
                    _obedienceEndMs[p] = 0;

                if (_immortalityActive[p] && nowMs >= _immortalityEndMs[p])
                {
                    _immortalityActive[p] = false;
                    env.ConsumeBuff(p, "megatronus_relic_immortality", 99);
                    env.ConsumeBuff(p, "megatronus_relic_immortality_vfx", 99);
                    env.StopBotMove(p, "relic_white");
                    if (_activeRelic[p] == RelicFury)
                    {
                        env.ApplyBuff(p, "megatronus_relic_fury_vfx");
                        env.PlayBotMove(p, "relic_orange");
                    }
                    else
                    {
                        env.ApplyBuff(p, "megatronus_relic_preservation_vfx");
                        env.PlayBotMove(p, "relic_blue");
                    }
                }
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            string mid = ctx.ModifierId;
            if (mid.StartsWith("solus_rune_", StringComparison.OrdinalIgnoreCase))
            {
                int caster = 1 - ctx.TargetPlayerIndex;
                if (caster >= 0 && caster < 2 && env.GetSigLevel(caster) > 0)
                    return false;
            }
            if (mid.IndexOf("megatronus_", StringComparison.OrdinalIgnoreCase) >= 0 ||
                mid.StartsWith("gp_", StringComparison.OrdinalIgnoreCase) ||
                mid.StartsWith("gb_", StringComparison.OrdinalIgnoreCase) ||
                mid.StartsWith("sp_callout_", StringComparison.OrdinalIgnoreCase) ||
                mid.StartsWith("sp_ui_", StringComparison.OrdinalIgnoreCase))
                return false;

            long nowMs = env.NowMs();
            for (int m = 0; m < 2; m++)
            {
                if (!Matches(env.GetBotId(m))) continue;
                int opp = 1 - m;
                bool obActive = (_obedienceEndMs[m] > 0 && nowMs < _obedienceEndMs[m]) ||
                                env.HasBuff(opp, "megatronus_relic_obedience");
                if (!obActive) continue;

                if (ctx.TargetPlayerIndex == m && env.IsDebuffModifier(mid))
                {
                    ctx.AllowApplication = false;
                    return true;
                }
                if (ctx.TargetPlayerIndex == opp &&
                    mid.IndexOf("stun_self", StringComparison.OrdinalIgnoreCase) < 0 &&
                    env.IsBuffModifier(mid))
                {
                    ctx.AllowApplication = false;
                    return true;
                }
            }
            return false;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            if ((atkLevel == 1 || atkLevel == 2) && isLastHit)
            {
                bonus = 0.40f;
                return true;
            }
            return false;
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2 && Matches(env.GetBotId(playerIndex)) && (actionType == 64 || actionType == 0x40))
                _lastPowerBar[playerIndex] = 0;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2 && Matches(env.GetBotId(playerIndex)))
                _spLevel[playerIndex] = entered ? spLevel : 0;
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (_spLevel[attackerIndex] == 2 && env.IsSpecialAttacking(attackerIndex) && env.IsCurrentHitLast())
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return finalDamage;

            bool isDirect = _directHitInProgress[targetIndex];
            _directHitInProgress[targetIndex] = false;
            if (!isDirect && finalDamage > 0f && env.GetSigLevel(targetIndex) > 0)
                finalDamage *= 0.80f;

            long nowMs = env.NowMs();
            if (_immortalityActive[targetIndex] && nowMs < _immortalityEndMs[targetIndex])
                return 0f;

            float curHp = env.GetHp(targetIndex);
            float maxHp = env.GetMaxHp(targetIndex);
            if (!_immortalityUsed[targetIndex] && maxHp > 0f && !env.HasBuff(targetIndex, "solus_rune_eternal_night"))
            {
                float threshold = maxHp * 0.10f;
                if (curHp - finalDamage <= threshold)
                {
                    float allowed = curHp > threshold ? (curHp - threshold) : 0f;
                    _immortalityUsed[targetIndex] = true;
                    _immortalityActive[targetIndex] = true;
                    _immortalityEndMs[targetIndex] = nowMs + 8000;

                    env.ConsumeBuff(targetIndex, "megatronus_relic_fury", 99);
                    env.ConsumeBuff(targetIndex, "megatronus_relic_fury_vfx", 99);
                    env.ConsumeBuff(targetIndex, "megatronus_relic_preservation", 99);
                    env.ConsumeBuff(targetIndex, "megatronus_relic_preservation_vfx", 99);
                    env.StopBotMove(targetIndex, "relic_orange");
                    env.StopBotMove(targetIndex, "relic_blue");
                    env.ApplyBuff(targetIndex, "megatronus_relic_immortality");
                    env.ApplyBuff(targetIndex, "megatronus_relic_immortality_vfx", 8.0f);
                    env.PlayBotMove(targetIndex, "relic_white");
                    return allowed;
                }
            }
            return finalDamage;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                _directHitInProgress[tp] = true;
                if (_immortalityActive[tp] && nowMs < _immortalityEndMs[tp])
                {
                    ctx.ModifiedDamage = 0f;
                    return;
                }
                if (_activeRelic[tp] == RelicPreservation)
                {
                    ctx.ModifiedDamage *= 0.40f;
                    float cap = env.GetMaxHp(tp) * 0.20f;
                    if (cap > 0f && ctx.ModifiedDamage > cap)
                        ctx.ModifiedDamage = cap;
                }
            }

            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                if (_activeRelic[ap] == RelicFury)
                {
                    ctx.ModifiedDamage *= 1.60f;
                    if (ctx.IsBlocked)
                        ctx.ModifiedDamage *= 1.20f;
                }

                if (env.HasBuff(tp, "armor_up") || env.HasBuff(tp, "block_armor") || env.HasBuff(tp, "armor"))
                    ctx.ArmorPenetration = Math.Min(1.0f, ctx.ArmorPenetration + 0.20f);

                if ((ctx.ActionType == 4 || ctx.IsHeavy) && ctx.IsLastHit)
                {
                    env.DealDamage(tp, env.GetAttack(ap) * 0.40f);
                    env.ApplyBuff(tp, "megatronus_heavy_dark_burn", 0.6f);
                }

                if (ctx.SpecialIndex == 1 || ctx.ActionType == 16)
                {
                    if (ctx.IsLastHit && !ctx.IsBlocked && _activeRelic[ap] == RelicFury)
                    {
                        float oppMana = env.GetMana(tp);
                        if (oppMana > 0f)
                        {
                            float stolen = oppMana * 0.35f;
                            env.AddMana(tp, -stolen);
                            env.AddMana(ap, stolen);
                            env.ApplyBuff(tp, "megatronus_sp1_power_steal", 0.6f);
                        }
                    }
                    if (ctx.IsLastHit && env.RandomFloat() < 0.60f)
                    {
                        env.ConsumeBuff(tp, "armor_up", 1);
                        env.ConsumeBuff(tp, "block_armor", 1);
                        env.ConsumeBuff(tp, "buff_armor", 1);
                        env.ApplyBuff(tp, "megatronus_sp1_armor_break", 8.0f);
                    }
                }

                if (ctx.SpecialIndex == 2 || ctx.ActionType == 32)
                {
                    if (ctx.IsLastHit)
                    {
                        if (ctx.IsBlocked)
                        {
                            ctx.IsBlocked = false;
                            ctx.ModifiedDamage *= 2.0f;
                        }
                        env.ApplyBuff(ap, "megatronus_sp2_unblockable", 0.6f);
                    }
                    if (ctx.HitIndex == 0 && !ctx.IsBlocked && _activeRelic[ap] == RelicPreservation)
                    {
                        float stealAmt = env.GetMaxHp(ap) * 0.175f;
                        env.DealDamage(tp, stealAmt);
                        env.Heal(ap, stealAmt);
                        env.ApplyBuff(tp, "megatronus_sp2_life_steal", 0.6f);
                    }
                }

                if (ctx.SpecialIndex == 3 || ctx.ActionType == 64)
                {
                    if (ctx.IsLastHit)
                    {
                        env.DealDamage(tp, env.GetAttack(ap) * 2.00f);
                        env.ApplyBuff(tp, "megatronus_sp3_dark_burn", 0.6f);
                    }
                    if (ctx.HitIndex == 0 && !ctx.IsBlocked)
                    {
                        if (_activeRelic[ap] == RelicFury && env.RandomFloat() < 0.66f)
                        {
                            float oppMana = env.GetMana(tp);
                            if (oppMana > 0f)
                            {
                                float stolen = oppMana * 0.35f;
                                env.AddMana(tp, -stolen);
                                env.AddMana(ap, stolen);
                                env.ApplyBuff(tp, "megatronus_sp3_power_steal", 0.6f);
                            }
                        }
                        if (_activeRelic[ap] == RelicPreservation && env.RandomFloat() < 0.66f)
                        {
                            float stealAmt = env.GetMaxHp(ap) * 0.175f;
                            env.DealDamage(tp, stealAmt);
                            env.Heal(ap, stealAmt);
                            env.ApplyBuff(tp, "megatronus_sp3_life_steal", 0.6f);
                        }
                    }
                }
            }
        }
    }
}

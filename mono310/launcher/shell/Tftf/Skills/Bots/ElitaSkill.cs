using System;

namespace Tftf.Skills.Bots
{
    // 艾丽塔 (Elita-1 / elita_one_gs_kabam)
    public sealed class ElitaSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "elita"; } }
        public override string DisplayNameZh { get { return "艾丽塔"; } }

        private bool _applyingCounterStun;
        private bool _applyingAtkDebuff;
        private readonly long[] _lastGrantAttemptMs = new long[2];
        private readonly bool[] _flame50Used = new bool[2];
        private readonly bool[] _flame25Used = new bool[2];
        private readonly bool[] _interruptUsed = new bool[2];

        private void TryGrantCounterPouch(int elitaIdx, ISkillBridge env)
        {
            if (elitaIdx < 0 || elitaIdx >= 2 || env.HasBuff(elitaIdx, "elita_counter_pouch")) return;
            long nowMs = env.NowMs();
            if (_lastGrantAttemptMs[elitaIdx] > 0 && nowMs - _lastGrantAttemptMs[elitaIdx] < 350) return;
            _lastGrantAttemptMs[elitaIdx] = nowMs;

            if (env.RandomFloat() < 0.50f)
                env.ApplyBuff(elitaIdx, "elita_counter_pouch_buff", 2.0f);
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _lastGrantAttemptMs[playerIndex] = 0;
                _flame50Used[playerIndex] = false;
                _flame25Used[playerIndex] = false;
                _interruptUsed[playerIndex] = false;
            }
            _applyingCounterStun = false;
            _applyingAtkDebuff = false;
        }

        public override void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            long nowMs = env.NowMs();
            int opp = 1 - playerIndex;
            if (isSidestep)
            {
                long oppDashMs = env.GetLastDashMs(opp);
                if (oppDashMs > 0 && nowMs >= oppDashMs && nowMs - oppDashMs <= 850)
                    TryGrantCounterPouch(playerIndex, env);
            }
            else
            {
                long oppMeleeMs = env.GetLastMeleeMs(opp);
                if ((oppMeleeMs > 0 && nowMs >= oppMeleeMs && nowMs - oppMeleeMs <= 650) ||
                    env.IsMeleeAttacking(opp) || env.IsAttacking(opp))
                    TryGrantCounterPouch(playerIndex, env);
            }
        }

        public override void OnOpponentAttackStart(int opponentIndex, int actionType, ISkillBridge env)
        {
            int elitaIdx = 1 - opponentIndex;
            if (elitaIdx < 0 || elitaIdx >= 2 || !Matches(env.GetBotId(elitaIdx))) return;
            long nowMs = env.NowMs();
            long lastBack = env.GetLastBackdashMs(elitaIdx);
            long lastSide = env.GetLastSidestepMs(elitaIdx);

            if (actionType == 2 && lastSide > 0 && nowMs >= lastSide && nowMs - lastSide <= 650)
            {
                TryGrantCounterPouch(elitaIdx, env);
                return;
            }
            if ((actionType == 1 || actionType == 32 || actionType == 2 || actionType == 4 || actionType == 0x100) &&
                lastBack > 0 && nowMs >= lastBack && nowMs - lastBack <= 650)
            {
                TryGrantCounterPouch(elitaIdx, env);
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed) return;

            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;
                if (env.HasBuff(ap, "elita_counter_pouch"))
                {
                    _applyingAtkDebuff = true;
                    env.ApplyBuff(tp, "elita_counter_atk_debuff", 3.0f);
                    _applyingAtkDebuff = false;
                    env.ConsumeBuff(ap, "elita_counter_pouch", 99);
                }
                return;
            }

            if (!Matches(ctx.TargetBotId)) return;
            int elitaIdx = ctx.TargetIndex;
            int al = ctx.AttackLevel;
            if ((al & (1 | 2 | 4)) == 0) return;

            long nowMs = env.NowMs();
            long lastSide = env.GetLastSidestepMs(elitaIdx);
            long lastBack = env.GetLastBackdashMs(elitaIdx);
            if (al == 2 && lastSide > 0 && nowMs >= lastSide && nowMs - lastSide <= 800)
                TryGrantCounterPouch(elitaIdx, env);
            else if (lastBack > 0 && nowMs >= lastBack && nowMs - lastBack <= 750)
                TryGrantCounterPouch(elitaIdx, env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (!entered && spLevel == 3)
            {
                int tp = 1 - playerIndex;
                env.ApplyBuff(tp, "elita_sp3_tactical_lockdown", 8.0f);
                env.ApplyBuff(tp, "gp_disable_sp2_silent", 8.0f);
                env.ApplyBuff(tp, "gp_disable_sp3_silent", 8.0f);
                env.SetSpecialLock(tp, 2 | 4, 8000);
            }
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (!entered || (spLevel != 1 && spLevel != 2) || opponentIndex < 0 || opponentIndex >= 2) return;
            int elitaIdx = 1 - opponentIndex;
            if (!Matches(env.GetBotId(elitaIdx)) || _interruptUsed[elitaIdx] || env.GetSigLevel(elitaIdx) <= 0) return;

            float hpR = env.GetHpRatio(elitaIdx);
            if (hpR > 0f && hpR <= 0.25f)
            {
                bool isBraw = (env.GetBotClass(opponentIndex) & BotClassMask.Brawler) != 0;
                float chance = isBraw ? 0.70f : 0.40f;
                if (env.RandomFloat() < chance)
                {
                    _interruptUsed[elitaIdx] = true;
                    env.ApplyBuff(opponentIndex,
                        isBraw ? "elita_sig_flame_interrupt_stun_braw" : "elita_sig_flame_interrupt_stun",
                        1.5f);
                    env.InterruptSpecial(opponentIndex);
                    env.StunPlayer(opponentIndex, 1.5f);
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p)) || env.GetSigLevel(p) <= 0) continue;
                float hpR = env.GetHpRatio(p);
                if (hpR <= 0f) continue;

                if (!_flame50Used[p] && hpR <= 0.50f)
                {
                    _flame50Used[p] = true;
                    env.ApplyBuff(p, "elita_sig_flame_atk_50", 6.0f);
                    env.ApplyBuff(p, "elita_sig_flame_crit_50", 6.0f);
                }
                if (!_flame25Used[p] && hpR <= 0.25f)
                {
                    _flame25Used[p] = true;
                    env.ApplyBuff(p, "elita_sig_flame_armor_25", 6.0f);
                }
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;
            if (!ctx.IsRanged && env.IsUnstoppable(1 - ctx.PlayerIndex))
            {
                evade = true;
                return true;
            }
            return false;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2 || !Matches(env.GetBotId(evaderIndex))) return;
            if (!isRanged && env.IsUnstoppable(1 - evaderIndex))
            {
                env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
                env.ApplyBuff(evaderIndex, "elita_tactical_insight_melee_buff", 3.0f);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            if (Matches(ctx.TargetBotId))
            {
                if (env.HasBuff(ctx.AttackerIndex, "elita_counter_atk_debuff"))
                    ctx.ModifiedDamage *= 0.50f;
            }

            if (!Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ctx.IsRanged)
            {
                ctx.ArmorPenetration = 1.0f;
                if (ctx.IsCrit && !ctx.IsBlocked)
                    env.ApplyBuff(tp, "elita_ranged_crit_armor_break", 6.0f);
                if (env.RandomFloat() < 0.70f && env.RefreshTargetDebuffs(tp) > 0)
                    env.ApplyBuff(tp, "elita_joint_aim_refresh", 0.5f);
            }

            if (!ctx.IsRanged && env.HasBuff(ap, "elita_tactical_insight_melee_buff"))
                ctx.ModifiedDamage *= 1.30f;

            if (env.HasBuff(ap, "elita_sig_flame_atk_50"))
                ctx.ModifiedDamage *= 1.50f;

            if (ctx.IsBlocked) return;

            if (env.HasBuff(ap, "elita_counter_pouch"))
            {
                if (!env.IsUnstoppable(tp))
                {
                    _applyingCounterStun = true;
                    env.ApplyBuff(tp, "elita_counter_stun", 1.5f);
                    env.StunPlayer(tp, 1.5f);
                    _applyingCounterStun = false;
                }
                env.ConsumeBuff(ap, "elita_counter_pouch", 99);
            }

            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                bool isBraw = (env.GetBotClass(tp) & BotClassMask.Brawler) != 0;
                env.ApplyBuff(tp, isBraw ? "elita_sp1_armor_break_braw" : "elita_sp1_armor_break", 7.0f);
                if (env.GetMana(tp) >= 2.999f)
                {
                    env.AddMana(tp, -0.15f);
                    env.ApplyBuff(tp, "elita_sp1_power_burn", 0.5f);
                }
            }
            else if (ctx.SpecialIndex == 2)
            {
                string removed;
                if (env.RandomFloat() < 0.80f && env.DispelRandomBuffByCategory(tp, true, true, out removed))
                    env.ApplyBuff(tp, "elita_sp2_nullify", 0.5f);
                if (ctx.IsLastHit)
                    env.ApplyBuff(tp, "elita_sp2_shock", 10.0f);
            }
            else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "elita_sp3_bleed", 6.0f);
            }

            if (env.AccelerateDots(ap, 1.20f) > 0)
                env.ApplyBuff(ap, "elita_commanders_presence", 0.5f);
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            int ap = 1 - ctx.TargetPlayerIndex;
            if (ctx.ModifierId.IndexOf("elita_counter_stun", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                ctx.AllowApplication = _applyingCounterStun || env.HasBuff(ap, "elita_counter_pouch");
                return true;
            }
            if (ctx.ModifierId.IndexOf("elita_counter_atk_debuff", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                ctx.AllowApplication = _applyingAtkDebuff || env.HasBuff(ap, "elita_counter_pouch");
                return true;
            }
            return false;
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (ctx.ModifierId.IndexOf("elita_counter_stun", StringComparison.OrdinalIgnoreCase) >= 0 ||
                ctx.ModifierId.IndexOf("elita_counter_atk_debuff", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                if (!env.HasBuff(ctx.OwnerPlayerIndex, "elita_counter_pouch"))
                {
                    rollResult = false;
                    return true;
                }
            }
            return false;
        }
    }
}

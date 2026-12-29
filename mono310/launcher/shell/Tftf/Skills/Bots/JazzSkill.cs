using System;

namespace Tftf.Skills.Bots
{
    // 爵士 (Jazz / jazz_gs_twm05)
    public sealed class JazzSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "jazz"; } }
        public override string DisplayNameZh { get { return "爵士"; } }

        private readonly int[] _comboHits = new int[2];
        private readonly bool[] _sp2ConfusedDone = new bool[2];
        private readonly bool[] _sp3BackfireDone = new bool[2];
        private readonly bool[] _permBackfireActive = new bool[2];
        private readonly long[] _lastDodgeExhaustMs = new long[2];
        private readonly long[,] _lastEvadeMs = new long[2, 2];
        private readonly bool[,] _lastEvadeRes = new bool[2, 2];
        private readonly int[] _oppSpActive = new int[2];
        private readonly int[] _oppSpCastSeq = new int[2];
        private readonly bool[] _oppSpFirstHitDone = new bool[2];
        private readonly int[] _oppSpEvadeGranted = new int[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _comboHits[playerIndex] = 0;
            _sp2ConfusedDone[playerIndex] = false;
            _sp3BackfireDone[playerIndex] = false;
            _permBackfireActive[playerIndex] = false;
            _lastDodgeExhaustMs[playerIndex] = 0;
            _lastEvadeMs[playerIndex, 0] = 0;
            _lastEvadeMs[playerIndex, 1] = 0;
            _lastEvadeRes[playerIndex, 0] = false;
            _lastEvadeRes[playerIndex, 1] = false;
            _oppSpActive[playerIndex] = 0;
            _oppSpCastSeq[playerIndex] = 0;
            _oppSpFirstHitDone[playerIndex] = false;
            _oppSpEvadeGranted[playerIndex] = 0;
        }

        private void TryExhaustOnDodge(int jazzP, ISkillBridge env)
        {
            if (jazzP < 0 || jazzP >= 2 || env.GetSigLevel(jazzP) <= 0) return;
            int opp = 1 - jazzP;
            if (!env.HasBuff(opp, "jazz_confused")) return;

            long nowMs = env.NowMs();
            if (nowMs - _lastDodgeExhaustMs[jazzP] < 350) return;
            _lastDodgeExhaustMs[jazzP] = nowMs;

            float oldMana = env.GetMana(opp);
            int oldBars = (oldMana >= -0.002f) ? (int)(oldMana + 0.002f) : 0;
            env.AddMana(opp, -0.18f);
            float newMana = env.GetMana(opp);
            int newBars = (newMana >= -0.002f) ? (int)(newMana + 0.002f) : 0;

            if (newMana < oldMana - 0.01f && newBars < oldBars)
            {
                env.StunPlayer(opp, 1.0f);
                env.ApplyBuff(opp, "jazz_sig_exhaust_stun", 1.0f);
            }
        }

        private void TryGrantSpEvade(int jazzP, int opp, ISkillBridge env)
        {
            int spState = _oppSpActive[opp];
            if (spState != 1 && spState != 2) return;
            if (_oppSpFirstHitDone[opp]) return;
            if (_oppSpEvadeGranted[opp] == _oppSpCastSeq[opp] && _oppSpCastSeq[opp] > 0) return;

            if (_oppSpCastSeq[opp] == 0) _oppSpCastSeq[opp] = 1;
            _oppSpEvadeGranted[opp] = _oppSpCastSeq[opp];
            env.ApplyBuff(jazzP, "jazz_sp_evade", 6.0f);
        }

        public override void OnDodgeEnter(int jazzP, bool isSidestep, ISkillBridge env)
        {
            if (jazzP < 0 || jazzP >= 2 || !Matches(env.GetBotId(jazzP))) return;
            int opp = 1 - jazzP;
            long nowMs = env.NowMs();
            int spState = _oppSpActive[opp];

            if (spState == 1 || spState == 2)
                TryGrantSpEvade(jazzP, opp, env);

            long oppDashMs = env.GetLastDashMs(opp);
            long oppMeleeMs = env.GetLastMeleeMs(opp);
            bool oppActive = env.IsAttacking(opp) || env.IsMeleeAttacking(opp) || (spState > 0) ||
                             (oppDashMs > 0 && nowMs >= oppDashMs && nowMs - oppDashMs <= 650) ||
                             (oppMeleeMs > 0 && nowMs >= oppMeleeMs && nowMs - oppMeleeMs <= 650);
            if (oppActive)
                TryExhaustOnDodge(jazzP, env);
        }

        public override void OnEvadeTriggered(int evaderP, bool isRanged, ISkillBridge env)
        {
            if (evaderP < 0 || evaderP >= 2 || !Matches(env.GetBotId(evaderP))) return;
            env.ApplyBuff(evaderP, "gp_evade_callout", 1.0f);
            TryGrantSpEvade(evaderP, 1 - evaderP, env);
            TryExhaustOnDodge(evaderP, env);
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (ctx == null || ctx.PlayerIndex < 0 || ctx.PlayerIndex >= 2) return false;
            return env.HasBuff(ctx.PlayerIndex, "jazz_confused");
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p >= 2) return false;

            if (!Matches(ctx.BotId) || !env.HasBuff(p, "jazz_sp_evade")) return false;

            int rIdx = ctx.IsRanged ? 1 : 0;
            long nowMs = env.NowMs();
            if (_lastEvadeMs[p, rIdx] > 0 && nowMs - _lastEvadeMs[p, rIdx] < 80)
            {
                evade = _lastEvadeRes[p, rIdx];
                return true;
            }

            bool triggered = (env.RandomFloat() < 0.40f);
            _lastEvadeMs[p, rIdx] = nowMs;
            _lastEvadeRes[p, rIdx] = triggered;
            evade = triggered;
            return true;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            if (Matches(ctx.AttackerBotId) && !ctx.IsBlocked)
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                _comboHits[ap]++;
                if ((_comboHits[ap] % 5) == 0 && env.CountBuffs(ap, "jazz_combo_crit_rate") < 10)
                    env.ApplyBuff(ap, "jazz_combo_crit_rate", -1.0f);

                if (ctx.SpecialIndex == 0 && ctx.IsHeavy)
                {
                    bool hadSp3Lock = env.HasBuff(tp, "jazz_sp2_disable_sp3");
                    env.ApplyBuff(tp, "jazz_confused", 6.0f);
                    if (hadSp3Lock)
                        env.ApplyBuff(tp, "jazz_sp2_disable_sp3", 6.0f);
                }

                if (ctx.SpecialIndex == 1 && env.HasBuff(tp, "jazz_confused"))
                {
                    if (env.RandomFloat() < 0.25f)
                    {
                        env.StunPlayer(tp, 3.0f);
                        env.ApplyBuff(tp, "jazz_sp1_stun", 3.0f);
                    }
                }

                if (ctx.SpecialIndex == 2 && !_sp2ConfusedDone[ap])
                {
                    _sp2ConfusedDone[ap] = true;
                    env.ApplyBuff(tp, "jazz_confused", 6.0f);
                    env.ApplyBuff(tp, "jazz_sp2_disable_sp3", 6.0f);
                }

                if (ctx.SpecialIndex == 3 && !_sp3BackfireDone[ap])
                {
                    _sp3BackfireDone[ap] = true;
                    _permBackfireActive[tp] = true;
                    env.ApplyBuff(tp, "jazz_sp3_permanent_backfire", -1.0f);
                }
            }

            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                int ap = ctx.AttackerIndex;

                if (env.HasBuff(ap, "jazz_confused"))
                    ctx.ModifiedDamage *= 0.84f;

                if (ctx.SpecialIndex == 1 || ctx.SpecialIndex == 2)
                    _oppSpFirstHitDone[ap] = true;

                if (!ctx.IsBlocked)
                {
                    if (_comboHits[tp] > 0 || env.HasBuff(tp, "jazz_combo_crit_rate"))
                    {
                        _comboHits[tp] = 0;
                        env.ConsumeBuff(tp, "jazz_combo_crit_rate", 99);
                    }
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (entered)
            {
                if (spLevel == 2) _sp2ConfusedDone[playerIndex] = false;
                if (spLevel == 3) _sp3BackfireDone[playerIndex] = false;
            }
            else if (spLevel == 3 && !_sp3BackfireDone[playerIndex])
            {
                int opp = 1 - playerIndex;
                _sp3BackfireDone[playerIndex] = true;
                _permBackfireActive[opp] = true;
                env.ApplyBuff(opp, "jazz_sp3_permanent_backfire", -1.0f);
            }
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2) return;
            if (!entered)
            {
                _oppSpActive[opponentIndex] = 0;
                return;
            }
            if (spLevel <= 0) return;
            _oppSpActive[opponentIndex] = spLevel;
            int jazzP = 1 - opponentIndex;
            if (!Matches(env.GetBotId(jazzP))) return;

            if (spLevel == 3 && (_comboHits[jazzP] > 0 || env.HasBuff(jazzP, "jazz_combo_crit_rate")))
            {
                _comboHits[jazzP] = 0;
                env.ConsumeBuff(jazzP, "jazz_combo_crit_rate", 99);
            }

            if (spLevel == 1 || spLevel == 2)
            {
                _oppSpCastSeq[opponentIndex]++;
                _oppSpFirstHitDone[opponentIndex] = false;
                long nowMs = env.NowMs();
                long bMs = env.GetLastBackdashMs(jazzP);
                long sMs = env.GetLastSidestepMs(jazzP);
                if ((bMs > 0 && nowMs >= bMs && nowMs - bMs <= 280) ||
                    (sMs > 0 && nowMs >= sMs && nowMs - sMs <= 280))
                {
                    TryGrantSpEvade(jazzP, opponentIndex, env);
                }
            }

            if (env.HasBuff(opponentIndex, "jazz_confused") || env.HasBuff(opponentIndex, "jazz_sp2_disable_sp3"))
            {
                env.ConsumeBuff(opponentIndex, "jazz_confused", 99);
                env.ConsumeBuff(opponentIndex, "jazz_sp2_disable_sp3", 99);
            }

            if (_permBackfireActive[opponentIndex] || env.HasBuff(opponentIndex, "jazz_sp3_permanent_backfire"))
            {
                float dmg = env.GetAttack(jazzP);
                env.DealDamage(opponentIndex, dmg);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                int opp = 1 - p;

                if (env.HasBuff(opp, "jazz_sp2_disable_sp3") && !env.HasBuff(opp, "jazz_confused"))
                    env.ConsumeBuff(opp, "jazz_sp2_disable_sp3", 99);

                if (_permBackfireActive[opp] && !env.HasBuff(opp, "jazz_sp3_permanent_backfire"))
                    env.ApplyBuff(opp, "jazz_sp3_permanent_backfire", -1.0f);
            }
        }

        public override bool OnAiSpecialBaitCheck(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            return Matches(env.GetBotId(1 - playerIndex)) && env.HasBuff(playerIndex, "jazz_confused");
        }
    }
}

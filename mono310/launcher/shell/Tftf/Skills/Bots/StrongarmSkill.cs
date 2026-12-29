using System;

namespace Tftf.Skills.Bots
{
    // 铁腕 (Strongarm / strongarm_gs)
    public sealed class StrongarmSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "strongarm"; } }
        public override string DisplayNameZh { get { return "铁腕"; } }

        private const int CitHeavy = 1 << 0;
        private const int CitUnstoppable = 1 << 1;
        private const int CitMeleeBuff = 1 << 2;
        private const int CitEvade = 1 << 3;
        private const int CitDot = 1 << 4;

        private readonly int[] _citMask = new int[2];
        private readonly int[] _citCount = new int[2];
        private readonly int[] _activeSp = new int[2];
        private readonly bool[] _spCashedDone = new bool[2];
        private readonly int[] _spCashedCount = new int[2];
        private readonly bool[] _sp3LastApplied = new bool[2];
        private readonly bool[] _prevOppHeavy = new bool[2];
        private readonly bool[] _prevOppUnstop = new bool[2];
        private readonly bool[] _prevSelfDot = new bool[2];

        private static bool IsPrioTarget(int oppIdx, ISkillBridge env)
        {
            return env.GetBotFaction(oppIdx) == "decepticon" ||
                   (env.GetBotClass(oppIdx) & BotClassMask.Brawler) != 0;
        }

        private static bool HasBreakOrShock(int oppIdx, ISkillBridge env)
        {
            return env.HasBuff(oppIdx, "armor_break") || env.HasBuff(oppIdx, "shock");
        }

        private void SyncSignatureState(int p, ISkillBridge env)
        {
            if (p < 0 || p > 1 || !Matches(env.GetBotId(p))) return;
            bool active = env.GetSigLevel(p) > 0 && HasBreakOrShock(1 - p, env);
            bool hasSig = env.HasBuff(p, "strongarm_sig_protocol");
            if (active && !hasSig) env.ApplyBuff(p, "strongarm_sig_protocol", -1.0f);
            else if (!active && hasSig) env.ConsumeBuff(p, "strongarm_sig_protocol", 99);
        }

        private void GrantRighteousMelee(int p, ISkillBridge env)
        {
            if (p < 0 || p > 1 || !Matches(env.GetBotId(p))) return;
            if (env.CountBuffs(p, "strongarm_righteous_melee_buff") < 4)
                env.ApplyBuff(p, "strongarm_righteous_melee_buff", 8.0f);
        }

        private void RecordCitation(int p, int bit, ISkillBridge env)
        {
            if (p < 0 || p > 1 || !Matches(env.GetBotId(p))) return;
            if (_citCount[p] >= 4 || (_citMask[p] & bit) != 0) return;
            _citMask[p] |= bit;
            _citCount[p]++;
            env.ApplyBuff(p, "strongarm_citation", -1.0f);
        }

        private void CashCitations(int ap, int spLvl, ISkillBridge env)
        {
            if (ap < 0 || ap > 1 || spLvl < 1 || spLvl > 3 || _spCashedDone[ap]) return;
            _spCashedDone[ap] = true;
            int live = env.CountBuffs(ap, "strongarm_citation");
            if (live > _citCount[ap] && live <= 4) _citCount[ap] = live;
            int cashed = Math.Min(4, _citCount[ap]);
            _spCashedCount[ap] = cashed;
            if (cashed > 0)
            {
                env.ConsumeBuff(ap, "strongarm_citation", 99);
                _citCount[ap] = 0;
                _citMask[ap] = 0;
            }
        }

        private static bool IsDotMod(string modId)
        {
            if (string.IsNullOrEmpty(modId)) return false;
            string s = modId.ToLowerInvariant();
            if (s.Contains("gp_") || s.Contains("immune") || s.Contains("resist")) return false;
            return s.Contains("bleed") || s.Contains("burn") || s.Contains("shock") ||
                   s.Contains("acid") || s.Contains("poison") || s.Contains("corrode");
        }

        private static bool HasActiveDot(int p, ISkillBridge env)
        {
            return env.HasBuff(p, "bleed") || env.HasBuff(p, "burn") ||
                   env.HasBuff(p, "shock") || env.HasBuff(p, "acid");
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            _citMask[playerIndex] = 0;
            _citCount[playerIndex] = 0;
            _activeSp[playerIndex] = 0;
            _spCashedDone[playerIndex] = false;
            _spCashedCount[playerIndex] = 0;
            _sp3LastApplied[playerIndex] = false;
            _prevOppHeavy[playerIndex] = false;
            _prevOppUnstop[playerIndex] = false;
            _prevSelfDot[playerIndex] = false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                int opp = 1 - p;
                SyncSignatureState(p, env);

                bool oppHeavy = env.IsHeavyAttacking(opp);
                if (oppHeavy && !_prevOppHeavy[p]) RecordCitation(p, CitHeavy, env);
                _prevOppHeavy[p] = oppHeavy;

                bool oppUnstop = env.IsUnstoppable(opp);
                if (oppUnstop && !_prevOppUnstop[p]) RecordCitation(p, CitUnstoppable, env);
                _prevOppUnstop[p] = oppUnstop;

                bool selfDot = HasActiveDot(p, env);
                if (selfDot && !_prevSelfDot[p]) RecordCitation(p, CitDot, env);
                _prevSelfDot[p] = selfDot;
            }
        }

        public override void OnOpponentAttackStart(int opponentIndex, int actionType, ISkillBridge env)
        {
            int p = 1 - opponentIndex;
            if (p >= 0 && p <= 1 && Matches(env.GetBotId(p)) && (actionType == 4 || actionType == 0x100))
            {
                if (!_prevOppHeavy[p])
                {
                    _prevOppHeavy[p] = true;
                    RecordCitation(p, CitHeavy, env);
                }
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex >= 0 && targetPlayerIndex <= 1 && Matches(env.GetBotId(targetPlayerIndex)) && IsDotMod(modId))
            {
                _prevSelfDot[targetPlayerIndex] = true;
                RecordCitation(targetPlayerIndex, CitDot, env);
            }
        }

        public override void OnOpponentBuffApplied(int opponentIndex, string modId, ISkillBridge env)
        {
            int p = 1 - opponentIndex;
            if (p < 0 || p > 1 || !Matches(env.GetBotId(p)) || string.IsNullOrEmpty(modId)) return;
            string s = modId.ToLowerInvariant();
            if (s.Contains("debuff") || s.Contains("break") || s.Contains("pierce") ||
                s.Contains("evade") || s.Contains("resist") || s.Contains("gp_"))
            {
                SyncSignatureState(p, env);
                return;
            }
            if (s.Contains("unstop"))
            {
                _prevOppUnstop[p] = true;
                RecordCitation(p, CitUnstoppable, env);
            }
            else if (s.Contains("melee") && (s.Contains("buff") || s.Contains("boost") || s.Contains("bonus") || s.Contains("charge")))
            {
                RecordCitation(p, CitMeleeBuff, env);
            }
            SyncSignatureState(p, env);
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx != null && Matches(ctx.AttackerBotId) && (ctx.Flags & (HitResultFlagBits.Evaded | HitResultFlagBits.Avoided)) != 0)
                RecordCitation(ctx.AttackerIndex, CitEvade, env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !Matches(env.GetBotId(playerIndex))) return;
            if (entered)
            {
                _activeSp[playerIndex] = spLevel;
                _spCashedDone[playerIndex] = false;
                _spCashedCount[playerIndex] = 0;
                _sp3LastApplied[playerIndex] = false;
            }
            else
            {
                if (spLevel == 3)
                {
                    int tp = 1 - playerIndex;
                    env.ApplyBuff(tp, "strongarm_sp3_power_lock", 12.0f);
                    env.SetPowerLock(tp, 12000);
                }
                _activeSp[playerIndex] = 0;
                _spCashedDone[playerIndex] = false;
                _spCashedCount[playerIndex] = 0;
                _sp3LastApplied[playerIndex] = false;
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex > 1 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (_activeSp[attackerIndex] != 2 || !env.IsCurrentHitLast()) return false;

            int tp = 1 - attackerIndex;
            int effCit = _spCashedDone[attackerIndex] ? _spCashedCount[attackerIndex] : _citCount[attackerIndex];
            if (HasBreakOrShock(tp, env) || effCit >= 3)
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (Matches(ctx.TargetBotId))
            {
                SyncSignatureState(tp, env);
                if (ap >= 0 && ap <= 1)
                {
                    int atkDebuffs = env.CountBuffs(ap, "strongarm_sp3_attack_debuff");
                    if (atkDebuffs > 0)
                        ctx.ModifiedDamage *= (1.0f - Math.Min(0.75f, 0.30f * (float)atkDebuffs));
                }

                bool triggerArmor = (ctx.IsBlocked && !ctx.IsRanged) || (!ctx.IsBlocked && ctx.IsHeavy);
                if (triggerArmor && env.RandomFloat() < 0.50f && env.CountBuffs(tp, "strongarm_passive_armor_up") < 3)
                    env.ApplyBuff(tp, "strongarm_passive_armor_up", 6.0f);
                return;
            }

            if (!Matches(ctx.AttackerBotId)) return;
            bool awakened = env.GetSigLevel(ap) > 0;
            float durMult = (awakened && IsPrioTarget(tp, env)) ? 1.35f : 1.0f;

            SyncSignatureState(ap, env);
            if (awakened && HasBreakOrShock(tp, env))
                ctx.ArmorPenetration = 1.0f;

            if (!ctx.IsRanged)
            {
                int mStacks = env.CountBuffs(ap, "strongarm_righteous_melee_buff");
                if (mStacks > 0)
                    ctx.ModifiedDamage *= (1.0f + 0.20f * (float)mStacks);
            }

            if (!ctx.IsBlocked && ctx.SpecialIndex == 0 && ctx.IsHeavy)
            {
                string removed;
                if (env.DispelRandomBuffByMask(tp, DispelMask.Melee | DispelMask.Armor | DispelMask.Crit, out removed))
                    GrantRighteousMelee(ap, env);
                env.ApplyBuff(tp, "strongarm_heavy_armor_break", 7.0f * durMult);
                GrantRighteousMelee(ap, env);
                SyncSignatureState(ap, env);
            }

            if (ctx.SpecialIndex >= 1 && ctx.SpecialIndex <= 3)
            {
                if (_activeSp[ap] != ctx.SpecialIndex)
                {
                    _activeSp[ap] = ctx.SpecialIndex;
                    _spCashedDone[ap] = false;
                    _sp3LastApplied[ap] = false;
                }
                CashCitations(ap, ctx.SpecialIndex, env);
                int cashed = _spCashedCount[ap];
                if (cashed > 0)
                    ctx.ModifiedDamage *= (1.0f + 0.20f * (float)cashed);

                if (ctx.SpecialIndex == 1 && !ctx.IsBlocked)
                {
                    bool oppHadBreak = env.HasBuff(tp, "armor_break");
                    if (env.RandomFloat() < 0.50f)
                    {
                        env.ApplyBuff(tp, "strongarm_sp1_shock", 4.0f * durMult);
                        SyncSignatureState(ap, env);
                    }
                    if (ctx.IsLastHit && (oppHadBreak || cashed >= 3))
                    {
                        float stunCh = cashed >= 3 ? 1.0f : 0.80f;
                        if (env.RandomFloat() < stunCh)
                        {
                            env.ApplyBuff(tp, "strongarm_sp1_stun", 2.5f);
                            env.StunPlayer(tp, 2.5f);
                        }
                    }
                }
                else if (ctx.SpecialIndex == 2)
                {
                    if (ctx.IsLastHit && (HasBreakOrShock(tp, env) || cashed >= 3))
                        ctx.ModifiedDamage *= 1.50f;
                    if (!ctx.IsBlocked)
                    {
                        if (ctx.HitIndex == 0)
                        {
                            int removed = env.DispelAllArmorBuffs(tp);
                            for (int i = 0; i < removed; i++) GrantRighteousMelee(ap, env);
                        }
                        if (ctx.HitIndex == 1 || ctx.IsLastHit)
                        {
                            env.ApplyBuff(tp, "strongarm_sp2_armor_break", 8.0f * durMult);
                            GrantRighteousMelee(ap, env);
                            SyncSignatureState(ap, env);
                        }
                    }
                }
                else if (ctx.SpecialIndex == 3 && ctx.IsLastHit && !_sp3LastApplied[ap])
                {
                    _sp3LastApplied[ap] = true;
                    env.ApplyBuff(tp, "strongarm_sp3_shock", 6.0f * durMult);
                    SyncSignatureState(ap, env);
                    if (env.GetBotFaction(tp) == "decepticon")
                        env.ApplyBuff(tp, "strongarm_sp3_attack_debuff", 10.0f);
                    if (cashed >= 3)
                        env.ApplyBuff(tp, "strongarm_sp3_disable_sp3", -1.0f);
                }
            }
        }
    }
}

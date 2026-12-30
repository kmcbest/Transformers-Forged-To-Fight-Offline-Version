using System;

namespace Tftf.Skills.Bots
{
    // 暗天陨 (Nemesis Prime / nemesisprime_gs_voyager2015)
    public sealed class NemesisPrimeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "nemesisprime"; } }
        public override string DisplayNameZh { get { return "暗天陨"; } }

        private readonly bool[] _active = new bool[2];
        private readonly int[] _darkStacks = new int[2];
        private readonly long[] _lastChargeMs = new long[2];
        private readonly long[] _curIntervalMs = new long[2];
        private readonly bool[] _cloning = new bool[2];
        private readonly bool[] _addingStack = new bool[2];

        private static long GetCdMs(int p, ISkillBridge env, out float durSec)
        {
            float hpR = env.GetHpRatio(p);
            if (hpR < 0.15f) { durSec = 5.0f; return 5000; }
            if (hpR < 0.50f) { durSec = 7.0f; return 7000; }
            durSec = 10.0f;
            return 10000;
        }

        private void RestartCdIfNeeded(int p, long nowMs, ISkillBridge env)
        {
            if (_darkStacks[p] >= 10 || _lastChargeMs[p] != 0) return;
            float dur;
            long ms = GetCdMs(p, env, out dur);
            _lastChargeMs[p] = nowMs;
            _curIntervalMs[p] = ms;
            env.ApplyBuff(p, "nemesisprime_dark_cd", dur);
        }

        private void AddDarkStacks(int p, int count, long nowMs, ISkillBridge env)
        {
            int added = 0;
            while (added < count && _darkStacks[p] < 10)
            {
                _darkStacks[p]++;
                _addingStack[p] = true;
                env.ApplyBuff(p, "nemesisprime_dark_energy", -1.0f);
                _addingStack[p] = false;
                added++;
            }
            if (_darkStacks[p] >= 10)
            {
                env.ConsumeBuff(p, "nemesisprime_dark_cd", 99);
                _lastChargeMs[p] = 0;
            }
            else
            {
                RestartCdIfNeeded(p, nowMs, env);
            }
        }

        private void ConsumeDarkStacks(int p, int count, long nowMs, ISkillBridge env)
        {
            if (count <= 0 || _darkStacks[p] <= 0) return;
            int actual = Math.Min(count, _darkStacks[p]);
            _darkStacks[p] -= actual;
            env.ConsumeBuff(p, "nemesisprime_dark_energy", actual);
            RestartCdIfNeeded(p, nowMs, env);
        }

        private static bool IsOppMeleeOrArmorBuff(string modId)
        {
            if (string.IsNullOrEmpty(modId) || modId.IndexOf("nemesisprime_", StringComparison.OrdinalIgnoreCase) >= 0)
                return false;
            string s = modId.ToLowerInvariant();
            if (s.Contains("debuff") || s.Contains("break") || s.Contains("pierce") ||
                s.Contains("evade") || s.Contains("resist") || s.Contains("gp_") ||
                s.Contains("unstoppable") || s.Contains("invuln"))
                return false;
            bool isArmor = s.Contains("armor_up") || s.Contains("armor_buff") || s.Contains("block_armor") || s.Contains("_armor");
            bool isMelee = s.Contains("melee_buff") || s.Contains("melee_bonus") || s.Contains("close_melee") ||
                           (s.Contains("melee") && (s.Contains("buff") || s.Contains("boost")));
            return isArmor || isMelee;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _active[playerIndex] = Matches(env.GetBotId(playerIndex));
            _darkStacks[playerIndex] = 0;
            _lastChargeMs[playerIndex] = 0;
            _curIntervalMs[playerIndex] = 10000;
            _cloning[playerIndex] = false;
            _addingStack[playerIndex] = false;
            if (_active[playerIndex])
            {
                env.ConsumeBuff(playerIndex, "nemesisprime_dark_energy", 99);
                env.ConsumeBuff(playerIndex, "nemesisprime_sp3_unblockable", 99);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!_active[p] || _darkStacks[p] >= 10 || _lastChargeMs[p] == 0) continue;
                float dur;
                long targetMs = GetCdMs(p, env, out dur);
                if (targetMs < _curIntervalMs[p]) _curIntervalMs[p] = targetMs;

                if (nowMs >= _lastChargeMs[p] && nowMs - _lastChargeMs[p] >= _curIntervalMs[p])
                {
                    _darkStacks[p]++;
                    env.ConsumeBuff(p, "nemesisprime_dark_cd", 99);
                    _addingStack[p] = true;
                    env.ApplyBuff(p, "nemesisprime_dark_energy", -1.0f);
                    _addingStack[p] = false;

                    if (_darkStacks[p] < 10)
                    {
                        float nextDur;
                        long nextMs = GetCdMs(p, env, out nextDur);
                        _lastChargeMs[p] = nowMs;
                        _curIntervalMs[p] = nextMs;
                        env.ApplyBuff(p, "nemesisprime_dark_cd", nextDur);
                    }
                    else
                    {
                        _lastChargeMs[p] = 0;
                    }
                }
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex > 1 || string.IsNullOrEmpty(modId)) return;
            if (modId.IndexOf("nemesisprime_dark_cd", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                _active[targetPlayerIndex] = true;
                if (_lastChargeMs[targetPlayerIndex] == 0)
                {
                    float dur;
                    long ms = GetCdMs(targetPlayerIndex, env, out dur);
                    _lastChargeMs[targetPlayerIndex] = env.NowMs();
                    _curIntervalMs[targetPlayerIndex] = ms;
                }
            }
            else if (modId == "nemesisprime_dark_energy")
            {
                _active[targetPlayerIndex] = true;
                if (!_addingStack[targetPlayerIndex] && _darkStacks[targetPlayerIndex] < 10)
                {
                    _darkStacks[targetPlayerIndex]++;
                    if (_darkStacks[targetPlayerIndex] >= 10)
                    {
                        env.ConsumeBuff(targetPlayerIndex, "nemesisprime_dark_cd", 99);
                        _lastChargeMs[targetPlayerIndex] = 0;
                    }
                }
            }
        }

        public override void OnOpponentBuffApplied(int opponentIndex, string modId, ISkillBridge env)
        {
            int nem = 1 - opponentIndex;
            if (nem < 0 || nem > 1 || !Matches(env.GetBotId(nem)) || _cloning[nem]) return;
            if (!IsOppMeleeOrArmorBuff(modId)) return;

            float chance = 0.25f + 0.05f * (float)_darkStacks[nem];
            if (env.RandomFloat() < chance)
            {
                _cloning[nem] = true;
                string cloned;
                bool ok = env.CloneBuffFromOpponent(nem, opponentIndex, 6.0f, out cloned);
                _cloning[nem] = false;
                if (ok)
                    env.ApplyBuff(nem, "nemesisprime_subspace_cloner", 1.2f);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !Matches(env.GetBotId(playerIndex))) return;
            long nowMs = env.NowMs();
            if (spLevel == 1 && !entered)
            {
                AddDarkStacks(playerIndex, 2, nowMs, env);
            }
            else if (spLevel == 3 && !entered)
            {
                int stacks = _darkStacks[playerIndex];
                float dur = 7.0f + 0.5f * (float)stacks;
                if (stacks > 0) ConsumeDarkStacks(playerIndex, stacks, nowMs, env);
                env.ApplyBuff(playerIndex, "nemesisprime_sp3_unblockable", dur);
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex > 1 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (env.HasBuff(attackerIndex, "nemesisprime_sp3_unblockable"))
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (ctx.ModifierId == "nemesisprime_dark_cd") { rollResult = true; return true; }
            if (ctx.ModifierId == "nemesisprime_dark_energy") { rollResult = false; return true; }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            long nowMs = env.NowMs();

            if (ap >= 0 && ap < 2 && !ctx.IsRanged && ctx.SpecialIndex == 0)
            {
                int mDebuffs = env.CountBuffs(ap, "nemesisprime_sp2_melee_debuff");
                if (mDebuffs > 0)
                    ctx.ModifiedDamage *= Math.Max(0.10f, 1.0f - 0.05f * (float)mDebuffs);
            }

            if (!Matches(ctx.AttackerBotId)) return;

            if (ctx.IsHeavy && _darkStacks[ap] > 0)
                ctx.ModifiedDamage *= (1.0f + 0.05f * (float)_darkStacks[ap]);

            if (env.GetSigLevel(ap) > 0 && (ctx.SpecialIndex > 0 || ctx.ActionType == 16 || ctx.ActionType == 32 || ctx.ActionType == 64))
            {
                float healAmt = ctx.ModifiedDamage * 0.25f;
                if (healAmt > 0f)
                {
                    env.Heal(ap, healAmt);
                    env.ApplyBuff(ap, "nemesisprime_matrix_lifesteal", 1.0f);
                }
            }

            if (ctx.IsBlocked) return;

            if (ctx.IsHeavy && ctx.IsLastHit)
            {
                string removed;
                if (env.DispelRandomBuffByCategory(tp, true, true, out removed))
                    env.ApplyBuff(tp, "nemesisprime_heavy_dispel", 0.8f);
            }

            if ((ctx.SpecialIndex == 1 || ctx.ActionType == 16) && ctx.IsLastHit)
            {
                float chance = 0.30f + 0.03f * (float)_darkStacks[ap];
                if (env.RandomFloat() < chance && env.CopySelfDebuffsToOpponent(ap, tp, 5.0f) > 0)
                    env.ApplyBuff(tp, "nemesisprime_sp1_clone_debuff", 1.2f);
            }

            if (ctx.SpecialIndex == 2 || ctx.ActionType == 32)
            {
                float ch = 0.50f + 0.05f * (float)_darkStacks[ap];
                string removed;
                if (env.RandomFloat() < ch && env.DispelRandomBuffByCategory(tp, true, false, out removed))
                {
                    env.ApplyBuff(tp, "nemesisprime_sp2_melee_debuff", 4.0f);
                    ConsumeDarkStacks(ap, 3, nowMs, env);
                }
                if (env.RandomFloat() < ch && env.DispelRandomBuffByCategory(tp, false, true, out removed))
                {
                    env.ApplyBuff(tp, "nemesisprime_sp2_armor_break", 4.0f);
                    ConsumeDarkStacks(ap, 3, nowMs, env);
                }
            }
        }
    }
}

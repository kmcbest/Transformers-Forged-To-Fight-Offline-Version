using System;

namespace Tftf.Skills.Bots
{
    // 狂飙 (Cyclonus / cyclonus_gs_uw06)
    public sealed class CyclonusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "cyclonus"; } }
        public override string DisplayNameZh { get { return "狂飙"; } }

        private readonly int[] _lastPowerBars = new int[2];
        private readonly bool[] _sp2Active = new bool[2];
        private readonly int[] _sp3PulsesLeft = new int[2];
        private readonly long[] _sp3NextPulseMs = new long[2];
        private readonly long[] _lastDashCounterMs = new long[2];
        private readonly int[] _disc1Hits = new int[2];
        private readonly long[] _disc1EndMs = new long[2];
        private readonly int[] _disc2Hits = new int[2];
        private readonly int[] _disc3Hits = new int[2];
        private readonly long[] _disc3EndMs = new long[2];

        private static bool DispelOneAny(int tp, ISkillBridge env)
        {
            if (env.IsUnstoppable(tp) || env.HasBuff(tp, "unstoppable"))
            {
                env.ConsumeBuff(tp, "unstoppable", 1);
                env.SetUnstoppable(tp, 0);
                return true;
            }
            string rem;
            return env.DispelRandomBuffByMask(tp, DispelMask.All, out rem);
        }

        private const float DarkFieldRadius = 12.5f;

        private void FireDarkFieldPulse(int ap, int tp, string reason, ISkillBridge env)
        {
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;
            env.PlayBotMove(ap, "cyclonus_dark_field_pulse");

            float dist = env.GetOpponentDistance(ap);
            if (dist > 0.01f && !env.IsInMeleeRange(ap) && dist > DarkFieldRadius)
            {
                env.Log("CYCLONUS_DARK_FIELD_OUT_OF_RANGE: P" + ap + " " + reason + " dist=" + dist.ToString("0.1"));
                return;
            }

            float atk = env.GetAttack(ap);
            if (atk <= 0f) atk = 2950f;
            float darkBurnDmg = atk * 0.20f * (env.GetSigLevel(ap) > 0 ? 2.20f : 1.0f);
            env.DealDamage(tp, darkBurnDmg);
            env.ApplyBuff(tp, "cyclonus_dark_burn_callout", 0.5f);

            bool oppUnstop = env.IsUnstoppable(tp) || env.HasBuff(tp, "unstoppable");
            float nullifyChance = oppUnstop ? 1.0f : 0.70f;
            if (env.RandomFloat() < nullifyChance && DispelOneAny(tp, env))
                env.ApplyBuff(tp, "cyclonus_dark_field_nullify", 0.5f);
            env.Log("CYCLONUS_DARK_FIELD: P" + ap + " " + reason + " dist=" + dist.ToString("0.1") + " -> " + darkBurnDmg.ToString("0.0"));
        }

        private void GrantDarkEnergy(int p, float durSec, string reason, ISkillBridge env)
        {
            env.ApplyBuff(p, "cyclonus_dark_energy_power_fill", durSec);
            FireDarkFieldPulse(p, 1 - p, reason, env);
        }

        private void StartSp3Storm(int p, long nowMs, ISkillBridge env)
        {
            GrantDarkEnergy(p, 12.0f, "SP3", env);
            _sp3PulsesLeft[p] = 9;
            _sp3NextPulseMs[p] = nowMs + 1000;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _lastPowerBars[playerIndex] = 0;
            _sp2Active[playerIndex] = false;
            _sp3PulsesLeft[playerIndex] = 0;
            _sp3NextPulseMs[playerIndex] = 0;
            _lastDashCounterMs[playerIndex] = 0;
            _disc1Hits[playerIndex] = 0;
            _disc1EndMs[playerIndex] = 0;
            _disc2Hits[playerIndex] = 0;
            _disc3Hits[playerIndex] = 0;
            _disc3EndMs[playerIndex] = 0;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                float mana = env.GetMana(p);
                int bars = mana >= 2.999f ? 3 : (mana >= 1.999f ? 2 : (mana >= 0.999f ? 1 : 0));
                if (bars > _lastPowerBars[p])
                {
                    int gained = bars - _lastPowerBars[p];
                    for (int i = 0; i < gained; i++)
                        GrantDarkEnergy(p, 6.0f, "PowerBar", env);
                }
                _lastPowerBars[p] = bars;

                if (_sp3PulsesLeft[p] > 0 && nowMs >= _sp3NextPulseMs[p])
                {
                    _sp3PulsesLeft[p]--;
                    _sp3NextPulseMs[p] = nowMs + 1000;
                    FireDarkFieldPulse(p, 1 - p, "SP3Pulse", env);
                    if (_sp3PulsesLeft[p] == 0)
                        env.ConsumeBuff(p, "cyclonus_dark_energy_power_fill", 99);
                }
            }
        }

        public override void OnAttackStart(int attackerIndex, int actionType, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return;
            int opp = 1 - attackerIndex;
            if (!Matches(env.GetBotId(opp))) return;

            if (actionType == 2 && env.IsDashing(attackerIndex) &&
                (env.IsUnstoppable(attackerIndex) || env.HasBuff(attackerIndex, "unstoppable")))
            {
                long nowMs = env.NowMs();
                if (_lastDashCounterMs[opp] > 0 && nowMs - _lastDashCounterMs[opp] < 500) return;
                _lastDashCounterMs[opp] = nowMs;

                env.ConsumeBuff(attackerIndex, "unstoppable", 99);
                env.SetUnstoppable(attackerIndex, 0);
                env.ApplyBuff(attackerIndex, "cyclonus_unstoppable_counter_stun", 1.5f);
                env.StunPlayer(attackerIndex, 1.5f);
                GrantDarkEnergy(opp, 6.0f, "DashCounter", env);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (spLevel == 1 && entered)
            {
                env.ApplyBuff(playerIndex, "cyclonus_sp1_armor_pierce", 2.5f);
            }
            else if (spLevel == 2)
            {
                _sp2Active[playerIndex] = entered;
                if (entered) env.ApplyBuff(playerIndex, "cyclonus_sp2_unblockable", 2.5f);
                else env.ConsumeBuff(playerIndex, "cyclonus_sp2_unblockable", 99);
            }
            else if (spLevel == 3 && entered)
            {
                StartSp3Storm(playerIndex, env.NowMs(), env);
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (_sp2Active[attackerIndex] && env.IsCurrentHitLast())
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (modId.IndexOf("cyclonus_disc2_ranged_buff", StringComparison.Ordinal) >= 0)
                env.SetRangedBoost(targetPlayerIndex, 7000, 0.25f, 0.40f);
            else if (modId.IndexOf("cyclonus_sp3_dark_field", StringComparison.Ordinal) >= 0 && _sp3PulsesLeft[targetPlayerIndex] == 0)
                StartSp3Storm(targetPlayerIndex, env.NowMs(), env);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            if (Matches(ctx.TargetBotId) && !ctx.IsBlocked && !ctx.IsRanged)
            {
                int tp = ctx.TargetIndex;
                _disc1Hits[tp]++;
                if (_disc1Hits[tp] < 5)
                {
                    env.ApplyBuff(tp, "cyclonus_disc1_counter", -1.0f);
                }
                else
                {
                    env.ConsumeBuff(tp, "cyclonus_disc1_counter", 99);
                    _disc1Hits[tp] = 0;
                    _disc1EndMs[tp] = nowMs + 9000;
                    env.ApplyBuff(tp, "cyclonus_disc1_resistance", 9.0f);
                }
            }

            if (!Matches(ctx.AttackerBotId) || ctx.IsBlocked) return;
            int ap = ctx.AttackerIndex;
            int opp = ctx.TargetIndex;

            if (env.HasBuff(ap, "cyclonus_dark_energy_power_fill"))
                ctx.ModifiedDamage *= 1.30f;

            if (ctx.SpecialIndex == 1)
                ctx.ArmorPenetration = 1.0f;

            if (!ctx.IsRanged)
            {
                if (env.HasBuff(ap, "cyclonus_disc3_melee_buff") || _disc3EndMs[ap] > nowMs)
                    ctx.ModifiedDamage *= 1.25f;

                _disc3Hits[ap]++;
                if (_disc3Hits[ap] < 10)
                {
                    env.ApplyBuff(ap, "cyclonus_disc3_counter", -1.0f);
                }
                else
                {
                    env.ConsumeBuff(ap, "cyclonus_disc3_counter", 99);
                    _disc3Hits[ap] = 0;
                    _disc3EndMs[ap] = nowMs + 7000;
                    env.ApplyBuff(ap, "cyclonus_disc3_melee_buff", 7.0f);
                }
            }

            if (ctx.IsRanged && ctx.SpecialIndex == 0)
            {
                _disc2Hits[ap]++;
                if (_disc2Hits[ap] < 6)
                {
                    env.ApplyBuff(ap, "cyclonus_disc2_counter", -1.0f);
                }
                else
                {
                    env.ConsumeBuff(ap, "cyclonus_disc2_counter", 99);
                    _disc2Hits[ap] = 0;
                    env.ApplyBuff(ap, "cyclonus_disc2_ranged_buff", 7.0f);
                    env.SetRangedBoost(ap, 7000, 0.25f, 0.40f);
                }
            }

            bool isL4 = ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex == 3);
            bool isM2 = ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.ActionType == 2 && (env.GetComboMediumIndex(ap) >= 2 || ctx.HitIndex == 1);
            if ((isL4 || isM2) && env.HasBuff(ap, "cyclonus_dark_energy_power_fill"))
                FireDarkFieldPulse(ap, opp, isL4 ? "L4" : "M2", env);
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return finalDamage;
            if (env.HasBuff(targetIndex, "cyclonus_disc1_resistance") || _disc1EndMs[targetIndex] > env.NowMs())
                return finalDamage * 0.72f;
            return finalDamage;
        }
    }
}

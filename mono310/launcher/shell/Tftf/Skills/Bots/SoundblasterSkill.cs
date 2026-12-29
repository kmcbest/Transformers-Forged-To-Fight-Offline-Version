using System;

namespace Tftf.Skills.Bots
{
    // 音板 (Soundblaster MP-13B / soundblaster_gs_mp13b)
    public sealed class SoundblasterSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "soundblast"; } }
        public override string DisplayNameZh { get { return "音板"; } }

        private const int MaxCtrlTimers = 24;
        private readonly int[] _sbCombo = new int[2];
        private readonly bool[] _lastSpParityChecked = new bool[2];
        private readonly bool[] _ctrlActive = new bool[MaxCtrlTimers];
        private readonly int[] _ctrlPlayer = new int[MaxCtrlTimers];
        private readonly string[] _ctrlModId = new string[MaxCtrlTimers];
        private readonly long[] _ctrlExpireMs = new long[MaxCtrlTimers];

        private int GetCombo(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return 0;
            int st = env.CountBuffs(p, "soundblaster_combo_guard");
            return _sbCombo[p] >= st ? _sbCombo[p] : st;
        }

        private static bool IsDebuffOrInternal(string modId)
        {
            if (string.IsNullOrEmpty(modId)) return true;
            if (modId.IndexOf("soundblaster_", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("gp_", StringComparison.OrdinalIgnoreCase) >= 0)
                return true;
            return modId.IndexOf("debuff", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("bleed", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("shock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("acid", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("poison", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("armor_break", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("power_leak", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("power_lock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("stun", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("fear", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("heal_block", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("counter", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("callout", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private void ApplyEvenOddSpEffect(int p, ISkillBridge env)
        {
            int opp = 1 - p;
            int combo = GetCombo(p, env);
            if ((combo % 2) == 0)
                env.ApplyBuff(p, "soundblaster_even_atk_buff", 10.0f);
            else
                env.ApplyBuff(opp, "soundblaster_odd_atk_debuff", 10.0f);
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _sbCombo[playerIndex] = 0;
            _lastSpParityChecked[playerIndex] = false;
            for (int i = 0; i < MaxCtrlTimers; i++)
            {
                if (_ctrlActive[i] && _ctrlPlayer[i] == playerIndex)
                {
                    _ctrlActive[i] = false;
                    _ctrlModId[i] = null;
                }
            }
            env.ConsumeBuff(playerIndex, "soundblaster_combo_guard", 100);
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int i = 0; i < MaxCtrlTimers; i++)
            {
                if (!_ctrlActive[i] || nowMs < _ctrlExpireMs[i]) continue;
                int tp = _ctrlPlayer[i];
                string mid = _ctrlModId[i];
                _ctrlActive[i] = false;
                _ctrlModId[i] = null;

                if (tp >= 0 && tp < 2 && !string.IsNullOrEmpty(mid) && env.HasBuff(tp, mid))
                {
                    env.ConsumeBuff(tp, mid, 1);
                    if (mid.IndexOf("unstoppable", StringComparison.OrdinalIgnoreCase) >= 0)
                        env.SetUnstoppable(tp, 0);
                }
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            int tp = ctx.TargetPlayerIndex;
            if (tp < 0 || tp >= 2) return false;
            if (!Matches(env.GetBotId(1 - tp))) return false;

            if (env.HasBuff(tp, "soundblaster_sig_signal_scramble") && !IsDebuffOrInternal(ctx.ModifierId))
            {
                if (env.RandomFloat() < 0.10f)
                {
                    ctx.AllowApplication = false;
                    return true;
                }
            }
            return false;
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (modId.IndexOf("soundblaster_combo_guard", StringComparison.Ordinal) >= 0)
            {
                int st = env.CountBuffs(targetPlayerIndex, "soundblaster_combo_guard");
                if (st > _sbCombo[targetPlayerIndex]) _sbCombo[targetPlayerIndex] = st;
            }
        }

        public override void OnOpponentBuffApplied(int opponentIndex, string modId, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!env.HasBuff(opponentIndex, "soundblaster_sp3_buff_control")) return;
            if (IsDebuffOrInternal(modId)) return;

            float dur = env.GetBuffDuration(opponentIndex, modId);
            if (dur <= 0.20f) return;

            long halfMs = Math.Max(100, (long)(dur * 500.0f));
            long nowMs = env.NowMs();
            for (int i = 0; i < MaxCtrlTimers; i++)
            {
                if (!_ctrlActive[i])
                {
                    _ctrlActive[i] = true;
                    _ctrlPlayer[i] = opponentIndex;
                    _ctrlModId[i] = modId;
                    _ctrlExpireMs[i] = nowMs + halfMs;
                    break;
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || spLevel < 1 || spLevel > 3) return;
            int opp = 1 - playerIndex;
            if (entered)
            {
                _lastSpParityChecked[playerIndex] = false;
            }
            else
            {
                if (spLevel == 3)
                    env.ApplyBuff(opp, "soundblaster_sp3_buff_control", 45.0f);
                if (!_lastSpParityChecked[playerIndex])
                {
                    _lastSpParityChecked[playerIndex] = true;
                    ApplyEvenOddSpEffect(playerIndex, env);
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            if (Matches(ctx.TargetBotId) && !ctx.IsBlocked)
            {
                int tp = ctx.TargetIndex;
                if (ctx.IsCrit && (ctx.IsRanged || ctx.SpecialIndex > 0))
                {
                    _sbCombo[tp] = 0;
                    env.ConsumeBuff(tp, "soundblaster_combo_guard", 100);
                }
            }

            if (!Matches(ctx.AttackerBotId) || ctx.IsBlocked) return;
            int ap = ctx.AttackerIndex;
            int opp = ctx.TargetIndex;

            if (env.HasBuff(ap, "soundblaster_even_atk_buff"))
                ctx.ModifiedDamage *= 1.25f;

            _sbCombo[ap]++;
            if (env.CountBuffs(ap, "soundblaster_combo_guard") < 100)
                env.ApplyBuff(ap, "soundblaster_combo_guard", -1.0f);
            int combo = GetCombo(ap, env);

            if (ctx.IsRanged || ctx.IsHeavy || ctx.ActionType == 4)
            {
                if (env.GetSigLevel(ap) > 0)
                    env.ApplyBuff(opp, "soundblaster_sig_signal_scramble", 8.0f);
                float dispChance = Math.Min(1.0f, 0.30f + 0.10f * (combo / 5));
                string disp;
                if (env.RandomFloat() < dispChance && env.DispelRandomBuffByCategory(opp, true, true, out disp))
                    env.ApplyBuff(opp, "soundblaster_ranged_nullify", 0.5f);
            }

            if ((ctx.IsHeavy || ctx.ActionType == 4) &&
                (env.IsUnstoppable(opp) || env.HasBuff(opp, "unstoppable")))
            {
                env.ApplyBuff(opp, "soundblaster_heavy_stun", 2.5f);
                env.StunPlayer(opp, 2.5f);
            }

            if (ctx.SpecialIndex == 1)
            {
                int steps = combo / 20;
                if (steps > 0) ctx.ModifiedDamage *= (1.0f + 0.10f * steps);
                if (ctx.IsLastHit && env.RandomFloat() < 0.80f)
                    env.ApplyBuff(opp, "soundblaster_sp1_armor_break", 8.0f);
            }

            if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
            {
                float shockDur = 3.0f + (combo / 10);
                env.ApplyBuff(opp, "soundblaster_sp2_shock", shockDur);
            }

            if (ctx.SpecialIndex == 3)
            {
                float brkChance = Math.Min(1.0f, 0.05f + 0.01f * combo);
                if (env.RandomFloat() < brkChance)
                    env.ApplyBuff(opp, "soundblaster_sp3_armor_break", 20.0f);
                if (ctx.IsLastHit && !env.HasBuff(opp, "soundblaster_sp3_buff_control"))
                    env.ApplyBuff(opp, "soundblaster_sp3_buff_control", 45.0f);
            }
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return finalDamage;
            if (env.HasBuff(1 - targetIndex, "soundblaster_odd_atk_debuff"))
                return finalDamage * 0.70f;
            return finalDamage;
        }
    }
}

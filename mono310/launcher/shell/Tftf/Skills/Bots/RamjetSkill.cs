using System;

namespace Tftf.Skills.Bots
{
    // 喷气机 (Ramjet / ramjet_gs)
    public sealed class RamjetSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "ramjet"; } }
        public override string DisplayNameZh { get { return "喷气机"; } }

        private const int MaxStunSlots = 4;
        private readonly int[] _s1Stacks = new int[2];
        private readonly int[] _momentum = new int[2];
        private readonly bool[] _sp3ResistApplied = new bool[2];
        private readonly bool[] _stunActive = new bool[MaxStunSlots];
        private readonly int[] _stunPlayer = new int[MaxStunSlots];
        private readonly long[] _stunClearMs = new long[MaxStunSlots];
        private readonly string[] _stunModId = new string[MaxStunSlots];

        public override void OnHitBegin(ISkillBridge env)
        {
            _s1Stacks[0] = 0;
            _s1Stacks[1] = 0;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _s1Stacks[playerIndex] = 0;
            _momentum[playerIndex] = 0;
            _sp3ResistApplied[playerIndex] = false;
            for (int i = 0; i < MaxStunSlots; i++)
            {
                if (_stunPlayer[i] == playerIndex)
                {
                    _stunActive[i] = false;
                    _stunModId[i] = null;
                }
            }
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool result, ISkillBridge env)
        {
            result = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;

            if (ctx.ModifierId.IndexOf("ramjet_s1_burn_stack_", StringComparison.Ordinal) >= 0)
            {
                int stackIdx = 2;
                if (ctx.ModifierId.IndexOf("stack_3", StringComparison.Ordinal) >= 0) stackIdx = 3;
                else if (ctx.ModifierId.IndexOf("stack_4", StringComparison.Ordinal) >= 0) stackIdx = 4;

                int owner = (ctx.OwnerPlayerIndex >= 0 && ctx.OwnerPlayerIndex < 2) ? ctx.OwnerPlayerIndex : 0;
                result = (_s1Stacks[owner] >= stackIdx);
                return true;
            }

            if (ctx.ModifierId.IndexOf("ramjet_heavy_burn_stun", StringComparison.Ordinal) >= 0)
            {
                if (!env.IsBurning(ctx.TargetPlayerIndex))
                {
                    result = false;
                    return true;
                }
            }
            return false;
        }

        public override void OnTestRollPost(SkillTestRollContext ctx, bool rollResult, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return;
            if (string.Equals(ctx.ModifierId, "ramjet_s1_burn", StringComparison.Ordinal))
            {
                int owner = (ctx.OwnerPlayerIndex >= 0 && ctx.OwnerPlayerIndex < 2) ? ctx.OwnerPlayerIndex : 0;
                if (rollResult)
                {
                    int n = 1 + (int)(env.RandomFloat() * 4.0f);
                    if (n < 1) n = 1;
                    if (n > 4) n = 4;
                    _s1Stacks[owner] = n;
                }
                else
                {
                    _s1Stacks[owner] = 0;
                }
            }
        }

        private static void ClearHeavyUnstoppable(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || env == null) return;
            env.ConsumeBuff(p, "ramjet_heavy_unstoppable", 10);
            env.SetUnstoppable(p, 0);
        }

        public override void OnAttackEnded(int playerIndex, int attackLevel, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (attackLevel == 4)
                ClearHeavyUnstoppable(playerIndex, env);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
                ctx.ModifiedDamage *= 0.90f;

            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId))
            {
                if (ctx.SpecialIndex >= 1 && _momentum[ap] > 0 && env.GetSigLevel(ap) > 0)
                    ctx.ModifiedDamage *= (1.0f + 0.10f * _momentum[ap]);

                if (ctx.IsHeavy && !ctx.IsBlocked && _momentum[ap] < 10 && env.GetSigLevel(ap) > 0)
                {
                    float chance = Math.Min(1.0f, 0.50f + 0.05f * _momentum[ap]);
                    if (env.RandomFloat() < chance)
                    {
                        _momentum[ap]++;
                        env.ApplyBuff(ap, "ramjet_sig_momentum", -1.0f);
                    }
                }

                if (ctx.SpecialIndex == 2 && ctx.IsLastHit && !ctx.IsBlocked && tp >= 0 && tp < 2)
                {
                    if (env.RandomFloat() < 0.80f)
                    {
                        env.ApplyBuff(tp, "ramjet_s2_stun", 3.5f);
                        env.StunPlayer(tp, 3.5f);
                    }
                }
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!Matches(env.GetBotId(targetPlayerIndex)) || _momentum[targetPlayerIndex] <= 0 || env.GetSigLevel(targetPlayerIndex) <= 0) return;
            if (modId.IndexOf("stun", StringComparison.OrdinalIgnoreCase) < 0) return;

            float origDur = env.GetBuffDuration(targetPlayerIndex, modId);
            if (origDur <= 0f)
                origDur = (modId.IndexOf("s3_stun_self", StringComparison.Ordinal) >= 0) ? 1.0f : 3.0f;

            float keepRatio = Math.Max(0f, 1.0f - 0.10f * _momentum[targetPlayerIndex]);
            long newDurMs = (long)(origDur * 1000.0f * keepRatio);
            long nowMs = env.NowMs();

            for (int i = 0; i < MaxStunSlots; i++)
            {
                if (!_stunActive[i])
                {
                    _stunActive[i] = true;
                    _stunPlayer[i] = targetPlayerIndex;
                    _stunClearMs[i] = nowMs + newDurMs;
                    _stunModId[i] = modId;
                    break;
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int i = 0; i < MaxStunSlots; i++)
            {
                if (_stunActive[i] && nowMs >= _stunClearMs[i])
                {
                    int tp = _stunPlayer[i];
                    string mid = _stunModId[i];
                    _stunActive[i] = false;
                    _stunModId[i] = null;
                    if (tp >= 0 && tp < 2 && Matches(env.GetBotId(tp)) && !string.IsNullOrEmpty(mid))
                    {
                        if (env.HasBuff(tp, mid))
                            env.ConsumeBuff(tp, mid, 1);
                    }
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (spLevel == 3)
            {
                if (entered)
                {
                    _sp3ResistApplied[playerIndex] = false;
                }
                else if (!_sp3ResistApplied[playerIndex])
                {
                    _sp3ResistApplied[playerIndex] = true;
                    env.ApplyBuff(1 - playerIndex, "ramjet_s3_resist_debuff", 30.0f);
                }
            }
        }
    }
}

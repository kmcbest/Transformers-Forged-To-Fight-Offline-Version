using System;

namespace Tftf.Skills.Bots
{
    // 热破 (Hot Rod / hotrod_gs_tr)
    public sealed class HotRodSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "hotrod"; } }
        public override string DisplayNameZh { get { return "热破"; } }

        private readonly bool[] _pendingStunActive = new bool[2];
        private readonly int[] _pendingStunAttacker = new int[2];
        private readonly bool[] _pendingStunIsCrit = new bool[2];
        private readonly float[] _pendingStunDur = new float[2];
        private readonly long[] _pendingStunArmedMs = new long[2];
        private readonly bool[] _pendingStunSawHr = new bool[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _pendingStunActive[playerIndex] = false;
            _pendingStunAttacker[playerIndex] = 0;
            _pendingStunIsCrit[playerIndex] = false;
            _pendingStunDur[playerIndex] = 0f;
            _pendingStunArmedMs[playerIndex] = 0;
            _pendingStunSawHr[playerIndex] = false;
        }

        private void TriggerWakeupStun(int tp, ISkillBridge env)
        {
            if (tp < 0 || tp >= 2 || !_pendingStunActive[tp]) return;
            bool isCrit = _pendingStunIsCrit[tp];
            float dur = _pendingStunDur[tp];
            _pendingStunActive[tp] = false;
            env.ApplyBuff(tp, isCrit ? "hotrod_heavy_crit_stun" : "hotrod_heavy_hit_stun", dur);
            env.StunPlayer(tp, dur);
            env.Log("HOTROD_HEAVY_WAKEUP_STUN: P" + _pendingStunAttacker[tp] + " stunned P" + tp + " (" + dur.ToString("0.1") + "s)");
        }

        public override void OnOpponentHitReactExit(int victimPlayerIndex, ISkillBridge env)
        {
            if (victimPlayerIndex < 0 || victimPlayerIndex >= 2) return;
            if (_pendingStunActive[victimPlayerIndex] && _pendingStunSawHr[victimPlayerIndex])
                TriggerWakeupStun(victimPlayerIndex, env);
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int tp = 0; tp < 2; tp++)
            {
                if (!_pendingStunActive[tp]) continue;
                if (env.IsHitReacting(tp))
                {
                    _pendingStunSawHr[tp] = true;
                    continue;
                }
                if (_pendingStunSawHr[tp] || nowMs >= _pendingStunArmedMs[tp] + 150)
                    TriggerWakeupStun(tp, env);
            }
        }

        private static void ApplyDecel(int ap, int tp, float durSec, ISkillBridge env)
        {
            env.ApplyBuff(tp, "hotrod_deceleration", durSec);
            env.ApplyBuff(ap, "hotrod_decel_crit_rate", 2.8f);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (entered && spLevel >= 1 && spLevel <= 3)
            {
                if (env.GetSigLevel(playerIndex) > 0)
                {
                    env.ApplyBuff(playerIndex, "hotrod_sig_accel_power", 7.0f);
                    env.ApplyBuff(playerIndex, "hotrod_sig_accel_evade", 7.0f);
                }
                if (spLevel == 1 && env.RandomFloat() < 0.76f)
                    env.ApplyBuff(playerIndex, "hotrod_sp1_crit_dmg", 4.0f);
            }
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (Matches(env.GetBotId(playerIndex)) && env.HasBuff(playerIndex, "hotrod_sig_accel_power"))
            {
                mult *= 2.20f;
                return true;
            }
            int decelCnt = env.CountBuffs(playerIndex, "hotrod_deceleration");
            if (decelCnt > 0)
            {
                float m = 1.0f - 0.375f * decelCnt;
                if (m < 0f) m = 0f;
                mult = m;
                return true;
            }
            return false;
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (ctx == null || ctx.PlayerIndex < 0 || ctx.PlayerIndex >= 2) return false;
            return env.HasBuff(ctx.PlayerIndex, "hotrod_deceleration");
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p >= 2) return false;

            if (env.HasBuff(p, "hotrod_deceleration"))
            {
                evade = false;
                return true;
            }

            if (ctx.IsRanged && Matches(ctx.BotId) && env.HasBuff(p, "hotrod_sig_accel_evade"))
            {
                evade = (env.RandomFloat() < 0.30f);
                return true;
            }
            return false;
        }

        public override void OnEvadeTriggered(int evaderPlayerIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderPlayerIndex < 0 || evaderPlayerIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderPlayerIndex))) return;
            env.ApplyBuff(evaderPlayerIndex, "gp_evade_callout", 1.0f);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ctx.IsRanged && env.RandomFloat() < 0.60f)
                ApplyDecel(ap, tp, 3.2f, env);

            if (!ctx.IsBlocked)
            {
                if (ctx.IsHeavy)
                {
                    bool triggered = false;
                    bool critStun = false;
                    float dur = 0f;
                    if (ctx.IsCrit)
                    {
                        if (env.RandomFloat() < 0.40f) { triggered = true; critStun = true; dur = 1.5f; }
                    }
                    else if (env.RandomFloat() < 0.40f)
                    {
                        triggered = true;
                        dur = 1.2f;
                    }
                    if (triggered)
                    {
                        _pendingStunActive[tp] = true;
                        _pendingStunAttacker[tp] = ap;
                        _pendingStunIsCrit[tp] = critStun;
                        _pendingStunDur[tp] = dur;
                        _pendingStunArmedMs[tp] = env.NowMs();
                        _pendingStunSawHr[tp] = env.IsHitReacting(tp);
                    }
                }

                if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                    ApplyDecel(ap, tp, 8.0f, env);
                else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                    ApplyDecel(ap, tp, 23.6f, env);
            }
        }
    }
}

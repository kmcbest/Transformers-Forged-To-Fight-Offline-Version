using System;

namespace Tftf.Skills.Bots
{
    // 警车 (Prowl / prowl_gs_deluxe2016)
    public sealed class ProwlSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "prowl"; } }
        public override string DisplayNameZh { get { return "警车"; } }

        private readonly bool[] _charging = new bool[2];
        private readonly int[] _chargeStacks = new int[2];
        private readonly long[] _lastChargeTickMs = new long[2];
        private readonly long[] _lastShotMs = new long[2];

        private void FinishCharge(int p, ISkillBridge env)
        {
            if (!_charging[p] && _chargeStacks[p] <= 0) return;
            int stacks = _chargeStacks[p];
            _charging[p] = false;
            _chargeStacks[p] = 0;
            _lastChargeTickMs[p] = 0;
            env.ConsumeBuff(p, "prowl_melee_charge", 99);
            if (stacks > 0)
            {
                for (int i = 0; i < stacks; i++)
                    env.ApplyBuff(p, "prowl_passive_melee_buff", 6.0f);
                env.Log("PROWL_CHARGE_FINISH: P" + p + " converted " + stacks + " stacks to melee buff (6s)");
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _charging[playerIndex] = false;
            _chargeStacks[playerIndex] = 0;
            _lastChargeTickMs[playerIndex] = 0;
            _lastShotMs[playerIndex] = 0;
        }

        public override void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (!isSidestep)
            {
                _charging[playerIndex] = true;
                _lastChargeTickMs[playerIndex] = env.NowMs();
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p)) || !_charging[p]) continue;
                if (env.IsDashing(p)) { FinishCharge(p, env); continue; }
                if (nowMs >= _lastChargeTickMs[p] + 500)
                {
                    _lastChargeTickMs[p] = nowMs;
                    if (_chargeStacks[p] < 10)
                    {
                        _chargeStacks[p]++;
                        env.ApplyBuff(p, "prowl_melee_charge", -1.0f);
                    }
                    if (_chargeStacks[p] >= 10)
                        FinishCharge(p, env);
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (entered)
            {
                if (_charging[playerIndex])
                    FinishCharge(playerIndex, env);
                if (spLevel == 2)
                    env.ApplyBuff(playerIndex, "prowl_s2_ranged_boost", 6.0f);
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2 && Matches(env.GetBotId(playerIndex)) && _charging[playerIndex])
                FinishCharge(playerIndex, env);
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2 || !Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
            if (_charging[evaderIndex])
                FinishCharge(evaderIndex, env);
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (!string.IsNullOrEmpty(modId) && modId.IndexOf("prowl_s2_ranged_boost", StringComparison.OrdinalIgnoreCase) >= 0)
                env.SetRangedBoost(targetPlayerIndex, 6000, 0.50f, 0.50f);
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;

            if (ctx.ModifierId.IndexOf("prowl_melee_charge", StringComparison.OrdinalIgnoreCase) >= 0 ||
                ctx.ModifierId.IndexOf("prowl_passive_melee_buff", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                rollResult = false;
                return true;
            }
            if (ctx.ModifierId.IndexOf("prowl_ranged_stun", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                if (!ctx.IsRanged) { rollResult = false; return true; }
                int p = ctx.OwnerPlayerIndex == 0 ? 0 : 1;
                long nowMs = env.NowMs();
                if (_lastShotMs[p] > 0 && nowMs - _lastShotMs[p] < 1000) { rollResult = false; return true; }
                _lastShotMs[p] = nowMs;
                float chance = _charging[p] ? 0.80f : 0.10f;
                rollResult = env.RandomFloat() < chance;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ctx.SpecialIndex == 1 && ctx.HitIndex == 0 && !ctx.IsBlocked)
            {
                env.ApplyBuff(tp, "prowl_s1_power_burn", 0.5f);
                env.AddMana(tp, -1.215f);
            }
            if (ctx.SpecialIndex == 3 && ctx.HitIndex == 1 && !ctx.IsBlocked)
            {
                env.ApplyBuff(tp, "prowl_s3_power_lock", 16.0f);
                env.SetPowerLock(tp, 16000);
            }
            if (ctx.SpecialIndex > 0 && _charging[ap])
                FinishCharge(ap, env);

            if (!ctx.IsRanged && ctx.SpecialIndex == 0)
            {
                if (_charging[ap])
                    FinishCharge(ap, env);
                int stacks = env.CountBuffs(ap, "prowl_passive_melee_buff");
                if (stacks > 0)
                    ctx.ModifiedDamage *= (1.0f + 0.11f * (float)stacks);
            }
        }
    }
}

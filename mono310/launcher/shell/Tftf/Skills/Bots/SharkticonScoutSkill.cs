using System;

namespace Tftf.Skills.Bots
{
    // 饿鲨（侦查） (Sharkticon Scout / sharkticon_gs_scout)
    // 被击倒(900ms起身后, 同路障): 100% 获得近战+远程 100% 规避(3.5s, 期间不消耗);
    // SP1 发动: +25% 暴击率(4s), 末击 40% 眩晕(1.5s); SP2 发动: +45% 远程伤害(6s), 100% 破甲。
    public sealed class SharkticonScoutSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sharkticon_gs_scout"; } }
        public override string DisplayNameZh { get { return "饿鲨（侦查）"; } }

        private readonly long[] _knockdownStandupMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
                _knockdownStandupMs[playerIndex] = 0;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex)) || env.GetSigLevel(playerIndex) <= 0) return;
            if (entered && spLevel == 1)
            {
                env.ApplyBuff(playerIndex, "shark_scout_sp1_crit", 4.0f);
                env.Log("SHARK_SCOUT_SP1: P" + playerIndex + " +25% crit rate (4s)");
            }
            else if (entered && spLevel == 2)
            {
                env.ApplyBuff(playerIndex, "shark_scout_sp2_ranged", 6.0f);
                env.SetRangedBoost(playerIndex, 6000L, 0.45f, 0.0f);
                env.Log("SHARK_SCOUT_SP2: P" + playerIndex + " +45% ranged dmg (6s)");
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (_knockdownStandupMs[p] > 0 && nowMs >= _knockdownStandupMs[p])
                {
                    _knockdownStandupMs[p] = 0;
                    if (!Matches(env.GetBotId(p)) || env.GetSigLevel(p) <= 0) continue;
                    env.ApplyBuff(p, "shark_scout_evade_melee", 3.5f);
                    env.ApplyBuff(p, "shark_scout_evade_ranged", 3.5f);
                    env.Log("SHARK_SCOUT_SIG: P" + p + " knockdown -> 100% melee+ranged evade (3.5s)");
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            long nowMs = env.NowMs();
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId) && env.GetSigLevel(tp) > 0)
            {
                if (!ctx.IsBlocked && (ctx.IsHeavy || (ctx.SpecialIndex > 0 && ctx.IsLastHit)))
                    _knockdownStandupMs[tp] = nowMs + 900L;
            }

            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && tp >= 0 && tp < 2 && env.GetSigLevel(ap) > 0)
            {
                if (ctx.SpecialIndex == 2)
                    ctx.ArmorPenetration += 1.0f;
                if (ctx.IsRanged && env.HasBuff(ap, "shark_scout_sp2_ranged"))
                    ctx.ModifiedDamage *= 1.45f;
                if (!ctx.IsBlocked && ctx.SpecialIndex == 1 && ctx.IsLastHit)
                {
                    if (env.RandomFloat() < 0.40f)
                    {
                        env.StunPlayer(tp, 1.5f);
                        env.ApplyBuff(tp, "shark_scout_sp1_stun", 1.5f);
                        env.Log("SHARK_SCOUT_SP1_STUN: P" + ap + " stunned P" + tp + " (1.5s)");
                    }
                }
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null) return false;
            if (Matches(env.GetBotId(attackerIndex)) && env.HasBuff(attackerIndex, "shark_scout_sp1_crit"))
            {
                bonus += 0.25f;
                return true;
            }
            return false;
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || env == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p > 1) return false;
            string key = ctx.IsRanged ? "shark_scout_evade_ranged" : "shark_scout_evade_melee";
            if (!env.HasBuff(p, key)) return false;
            evade = true;
            return true;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2 || env == null || !Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }
    }
}

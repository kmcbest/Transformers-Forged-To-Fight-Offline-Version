using System;

namespace Tftf.Skills.Bots
{
    // 克劳莉娅 (Chromia) — ported 1:1 from skill_chromia.c
    public sealed class ChromiaSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "chromia_gs_kabam"; } }
        public override string DisplayNameZh { get { return "克劳莉娅"; } }

        // Indexed by bomb victim
        private readonly long[] _bombDetonateMs = new long[2];
        private readonly int[] _bombAttacker = new int[2] { -1, -1 };

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _bombDetonateMs[playerIndex] = 0;
                _bombAttacker[playerIndex] = -1;
            }
        }

        // 顶光区炸弹: detonate after 5s if not defused
        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (_bombDetonateMs[p] > 0 && nowMs >= _bombDetonateMs[p])
                {
                    _bombDetonateMs[p] = 0;
                    int atkP = _bombAttacker[p];
                    _bombAttacker[p] = -1;
                    if (atkP >= 0 && atkP < 2)
                    {
                        float dmg = env.GetAttack(atkP);
                        if (dmg > 0.0f) env.DealDamage(p, dmg);
                        env.ApplyBuff(p, "chromia_bomb_direct_dmg");
                        env.ApplyBuff(p, "chromia_bomb_stun", 2.5f);
                        env.StunPlayer(p, 2.5f);
                        env.Log("CHROMIA: Acrolight Bomb detonated on P" + p + " (dmg=" + dmg + " + 2.5s stun)");
                    }
                }
            }
        }

        private static bool HasDecel(int p, ISkillBridge env)
        {
            return env.HasBuff(p, "chromia_ranged_decel") ||
                   env.HasBuff(p, "chromia_sp2_decel") ||
                   env.HasBuff(p, "chromia_sp3_decel");
        }

        // 减速中的对手绝对不触发规避 (decelerated defender = opponent of attacking Chromia)
        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (ctx == null || ctx.PlayerIndex < 0 || ctx.PlayerIndex > 1) return false;
            return HasDecel(ctx.PlayerIndex, env);
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || ctx.PlayerIndex < 0 || ctx.PlayerIndex > 1) return false;
            if (HasDecel(ctx.PlayerIndex, env))
            {
                evade = false;
                return true;
            }
            if (ctx.IsRanged && Matches(ctx.BotId) && env.HasBuff(ctx.PlayerIndex, "chromia_sig_evade"))
            {
                evade = env.RandomFloat() < 0.30f;
                return true; // dual-branch truncation
            }
            return false;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex > 1) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
            env.Log("CHROMIA_EVADE_CALLOUT: P" + evaderIndex);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1) return;

            // Opponent successfully hits Chromia -> defuse bomb on the attacker
            if (Matches(ctx.TargetBotId) && !ctx.IsBlocked)
            {
                if (_bombDetonateMs[ap] > 0)
                {
                    _bombDetonateMs[ap] = 0;
                    _bombAttacker[ap] = -1;
                    env.ConsumeBuff(ap, "chromia_acrolight_bomb", 1);
                    env.Log("CHROMIA: Acrolight Bomb on P" + ap + " defused by hitting Chromia");
                }
            }

            if (Matches(ctx.AttackerBotId))
            {
                // 减速: ranged hit or blocked -> 60%
                if (ctx.IsRanged && env.RandomFloat() < 0.60f)
                    env.ApplyBuff(tp, "chromia_ranged_decel", 3.2f);

                // SP last hit: 能量涌动 + 规避 + 30% 顶光区炸弹
                if (!ctx.IsBlocked && ctx.SpecialIndex > 0 && ctx.IsLastHit && env.GetSigLevel(ap) > 0)
                {
                    env.ApplyBuff(ap, "chromia_sig_power_surge", 7.0f);
                    env.ApplyBuff(ap, "chromia_sig_evade", 7.0f);
                    if (env.RandomFloat() < 0.30f)
                    {
                        env.ApplyBuff(tp, "chromia_acrolight_bomb", 5.0f);
                        _bombDetonateMs[tp] = env.NowMs() + 5000;
                        _bombAttacker[tp] = ap;
                        env.Log("CHROMIA: SP" + ctx.SpecialIndex + " lastHit surge/evade + Acrolight Bomb on P" + tp);
                    }
                    else
                    {
                        env.Log("CHROMIA: SP" + ctx.SpecialIndex + " lastHit surge/evade (bomb missed) on P" + tp);
                    }
                }
            }
        }
    }
}

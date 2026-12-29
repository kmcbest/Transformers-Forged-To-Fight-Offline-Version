using System;

namespace Tftf.Skills.Bots
{
    // 小黄蜂 (Bumblebee G1) — ported 1:1 from skill_bumblebee_g1.c
    public sealed class G1BumblebeeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "bumblebee_gs_kabam"; } }
        public override string DisplayNameZh { get { return "小黄蜂"; } }

        private readonly long[] _lastTickMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
                _lastTickMs[playerIndex] = 0;
        }

        // Bee Brave: close range -> +10% melee, power gain 4% of remaining power per second
        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p)) || env.GetSigLevel(p) <= 0) continue;

                bool inClose = env.IsInMeleeRange(p) || env.GetOpponentDistance(p) <= 6.5f;
                if (!inClose)
                {
                    if (env.HasBuff(p, "bumblebee_close_power")) env.ConsumeBuff(p, "bumblebee_close_power", 99);
                    if (env.HasBuff(p, "bumblebee_close_melee")) env.ConsumeBuff(p, "bumblebee_close_melee", 99);
                    _lastTickMs[p] = nowMs;
                    continue;
                }

                if (!env.HasBuff(p, "bumblebee_close_power"))
                    env.ApplyBuff(p, "bumblebee_close_power", 1.5f);
                if (!env.HasBuff(p, "bumblebee_close_melee"))
                    env.ApplyBuff(p, "bumblebee_close_melee", -1.0f);

                if (_lastTickMs[p] == 0)
                {
                    _lastTickMs[p] = nowMs;
                    continue;
                }
                if (nowMs >= _lastTickMs[p] + 1000)
                {
                    _lastTickMs[p] = nowMs;
                    env.ApplyBuff(p, "bumblebee_close_power", 1.5f);

                    float curMana = env.GetMana(p);
                    float remaining = 3.0f - curMana;
                    if (remaining > 0.001f && curMana < 2.999f)
                    {
                        float add = remaining * 0.04f;
                        if (curMana + add > 2.999f) add = 2.999f - curMana;
                        if (add > 0.0f)
                        {
                            env.AddMana(p, add);
                            env.Log("BUMBLEBEE_GS_SIG: P" + p + " Bee Brave -> +" + add.ToString("F4") + " mana");
                        }
                    }
                }
            }
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex > 1 || isRanged) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;

            if (env.HasBuff(evaderIndex, "bumblebee_dodge_evade_melee"))
            {
                env.ConsumeBuff(evaderIndex, "bumblebee_dodge_evade_melee", 1);
                env.Log("BUMBLEBEE_GS: P" + evaderIndex + " melee evade -> consumed dodge evade");
            }
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 0. Bee Brave close melee +10% (incl. SP melee segments, excludes ranged)
            if (!ctx.IsRanged && env.HasBuff(ap, "bumblebee_close_melee"))
            {
                ctx.ModifiedDamage *= 1.10f;
            }

            // 1. Shield Break: basic crit clears all shields -> 5s shock
            if (!ctx.IsBlocked && ctx.IsCrit && ctx.SpecialIndex == 0)
            {
                int removed = 0;
                string removedId;
                while (env.DispelRandomBuffByCategory(tp, false, true, out removedId))
                {
                    removed++;
                    if (removed >= 10) break;
                }
                if (removed > 0)
                {
                    env.ApplyBuff(tp, "bumblebee_shield_break_shock", 5.0f);
                    env.Log("BUMBLEBEE_GS: P" + ap + " Shield Break cleared " + removed + " shield(s)");
                }
            }

            // 2. Consume one sidestep crit / SP3 crit stack on unblocked hit
            if (!ctx.IsBlocked)
            {
                if (env.HasBuff(ap, "bumblebee_sidestep_crit_rate"))
                    env.ConsumeBuff(ap, "bumblebee_sidestep_crit_rate", 1);
                if (env.HasBuff(ap, "bumblebee_sp3_crit_rate"))
                    env.ConsumeBuff(ap, "bumblebee_sp3_crit_rate", 1);
            }

            // 3. SP2 first hit -> 10s power lock; SP3 last hit -> 20 crit stacks
            if (!ctx.IsBlocked && ctx.SpecialIndex == 2 && (ctx.HitIndex == 0 || ctx.HitIndex == 100))
            {
                env.ApplyBuff(tp, "bumblebee_sp2_power_lock", 10.0f);
                env.SetPowerLock(tp, 10000);
                env.Log("BUMBLEBEE_GS_SP2: P" + ap + " Power Lock 10s on P" + tp);
            }
            else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                for (int i = 0; i < 20; i++)
                    env.ApplyBuff(ap, "bumblebee_sp3_crit_rate", -1.0f);
                env.Log("BUMBLEBEE_GS_SP3: P" + ap + " 20x Crit Rate stacks");
            }
        }
    }
}

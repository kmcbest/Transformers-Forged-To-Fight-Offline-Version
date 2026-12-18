using System;

namespace Tftf.Skills.Bots
{
    // 滑流 (Slipstream / slipstream_gs)
    public sealed class SlipstreamSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "slipstream"; } }
        public override string DisplayNameZh { get { return "滑流"; } }

        private readonly bool[] _isHeavyActive = new bool[2];
        private readonly long[] _heavyEndMs = new long[2];
        private readonly bool[] _backstabPending = new bool[2];
        private readonly long[] _backstabResolveMs = new long[2];
        private readonly int[] _backstabSourceP = new int[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _isHeavyActive[playerIndex] = false;
            _heavyEndMs[playerIndex] = 0;
            _backstabPending[playerIndex] = false;
            _backstabResolveMs[playerIndex] = 0;
            _backstabSourceP[playerIndex] = 0;
            env.ConsumeBuff(playerIndex, "slipstream_heavy_range_immune", 99);
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (actionType == 4 || actionType == 0x100)
            {
                _isHeavyActive[playerIndex] = true;
                _heavyEndMs[playerIndex] = env.NowMs() + 1500;
                env.ApplyBuff(playerIndex, "slipstream_heavy_range_immune", 1.5f);
            }
        }

        public override bool OnRangedPierceCheck(int playerIndex, int atkLevel, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return false;
            return (atkLevel == 8 || atkLevel == 4) && (_isHeavyActive[playerIndex] || env.IsHeavyAttacking(playerIndex));
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2 && env.HasBuff(playerIndex, "slipstream_power_drain"))
            {
                mult *= 0.70f;
                return true;
            }
            return false;
        }

        // 背刺暴击抗性减益: 相当于滑流暴击率提升 20%
        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            int opp = 1 - attackerIndex;
            if (env.HasBuff(opp, "slipstream_crit_resist_down"))
            {
                bonus += 0.20f;
                return true;
            }
            return false;
        }

        // 背刺逆火: 对手释放特殊技时受到滑流 100% ATK 即时伤害并移除逆火
        public override void OnOpponentSpecialState(int oppIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (!entered || spLevel < 1 || spLevel > 3 || oppIndex < 0 || oppIndex > 1) return;
            int self = 1 - oppIndex;
            if (!Matches(env.GetBotId(self))) return;
            if (env.HasBuff(oppIndex, "slipstream_backfire"))
            {
                float atk = env.GetAttack(self);
                if (atk <= 0f) atk = 3000f;
                env.ConsumeBuff(oppIndex, "slipstream_backfire", 99);
                env.DealDamage(oppIndex, atk);
                env.Log(string.Format("SLIPSTREAM_BACKFIRE: P{0} cast SP{1} -> took {2:F0} dmg", oppIndex, spLevel, atk));
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (_isHeavyActive[p] && (!env.IsHeavyAttacking(p) || nowMs >= _heavyEndMs[p]))
                {
                    _isHeavyActive[p] = false;
                    _heavyEndMs[p] = 0;
                    env.ConsumeBuff(p, "slipstream_heavy_range_immune", 99);
                }

                if (_backstabPending[p] && nowMs >= _backstabResolveMs[p])
                {
                    _backstabPending[p] = false;
                    env.ConsumeBuff(p, "slipstream_backstab", 99);

                    bool[] has = new bool[3];
                    has[0] = env.HasBuff(p, "slipstream_crit_resist_down");
                    has[1] = env.HasBuff(p, "slipstream_power_drain");
                    has[2] = env.HasBuff(p, "slipstream_backfire");

                    int[] missing = new int[3];
                    int missingCnt = 0;
                    for (int i = 0; i < 3; i++)
                        if (!has[i]) missing[missingCnt++] = i;

                    int chosen;
                    if (missingCnt == 3 || missingCnt == 0)
                        chosen = Math.Min(2, (int)(env.RandomFloat() * 3.0f));
                    else if (missingCnt == 2)
                        chosen = missing[Math.Min(1, (int)(env.RandomFloat() * 2.0f))];
                    else
                        chosen = missing[0];

                    string chosenId = chosen == 0 ? "slipstream_crit_resist_down" :
                                      (chosen == 1 ? "slipstream_power_drain" : "slipstream_backfire");
                    env.ApplyBuff(p, chosenId, 8.0f);
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            long nowMs = env.NowMs();
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (env.HasBuff(ap, "slipstream_ranged_atk_buff"))
                ctx.ModifiedDamage *= 1.20f;

            if (ctx.IsBlocked) return;

            if (ctx.IsHeavy)
            {
                _isHeavyActive[ap] = false;
                _heavyEndMs[ap] = 0;
                env.ConsumeBuff(ap, "slipstream_heavy_range_immune", 99);
                env.ApplyBuff(ap, "slipstream_heavy_crit_damage", 7.0f);
            }

            if (ctx.IsRanged && ctx.SpecialIndex == 0)
            {
                if (env.HasBuff(tp, "shield"))
                    env.ConsumeBuff(tp, "shield", 1);
                if (env.RandomFloat() < 0.30f)
                    env.ApplyBuff(ap, "slipstream_ranged_atk_buff", 5.0f);
            }

            if (ctx.IsCrit)
            {
                float oppMana = env.GetMana(tp);
                float bsChance = Math.Min(0.96f, 0.60f + 0.12f * oppMana);
                if (env.RandomFloat() < bsChance)
                {
                    env.ApplyBuff(tp, "slipstream_backstab", 0.5f);
                    _backstabPending[tp] = true;
                    _backstabResolveMs[tp] = nowMs + 500;
                    _backstabSourceP[tp] = ap;
                }
            }

            if (!ctx.IsRanged && ctx.SpecialIndex == 0 && ctx.ActionType == 2 && ctx.IsLastHit)
            {
                env.ApplyBuff(ap, "slipstream_m2_crit_buff", 6.0f);
                if (env.HasBuff(ap, "dmg_shock") || env.HasBuff(ap, "shock"))
                {
                    env.ConsumeBuff(ap, "dmg_shock", 99);
                    env.ConsumeBuff(ap, "shock", 99);
                    env.ApplyBuff(tp, "slipstream_m2_purify_shock", 8.0f);
                }
            }

            if (ctx.IsRanged || (!ctx.IsHeavy && ctx.SpecialIndex == 0 && ctx.ActionType == 1))
            {
                string[] candidates = new string[]
                {
                    "slipstream_crit_resist_down", "slipstream_power_drain", "slipstream_backfire",
                    "slipstream_m2_purify_shock", "bleed", "shock", "burn", "armor_break", "power_leak", "daze"
                };
                string[] active = new string[10];
                int activeCount = 0;
                for (int i = 0; i < candidates.Length; i++)
                    if (env.HasBuff(tp, candidates[i])) active[activeCount++] = candidates[i];

                if (activeCount > 0)
                {
                    float exploitChance = activeCount < 4 ? 0.70f : 0.50f;
                    if (env.RandomFloat() < exploitChance)
                    {
                        int picked = Math.Min(activeCount - 1, (int)(env.RandomFloat() * activeCount));
                        env.ApplyBuff(tp, active[picked], 8.0f);
                    }
                }
            }
        }
    }
}

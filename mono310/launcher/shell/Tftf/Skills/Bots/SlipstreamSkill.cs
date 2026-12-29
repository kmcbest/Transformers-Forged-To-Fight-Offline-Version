using System;

namespace Tftf.Skills.Bots
{
    // 滑流 (Slipstream / slipstream_gs)
    public sealed class SlipstreamSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "slipstream"; } }
        public override string DisplayNameZh { get { return "滑流"; } }

        private static readonly string[] DamageDebuffs = new string[]
        {
            "dmg_bleed", "dmg_burn", "dmg_shock", "dmg_acid", "dmg_poison",
            "bleed", "burn", "shock", "acid", "poison"
        };

        private static readonly string[] ExploitDebuffs = new string[]
        {
            "slipstream_crit_resist_down", "slipstream_power_drain", "slipstream_backfire",
            "slipstream_sp3_backfire", "slipstream_m2_purify_shock", "slipstream_sp1_repair_block",
            "slipstream_sp2_power_lock", "slipstream_sp3_power_drain",
            "bleed", "shock", "burn", "armor_break", "power_leak", "daze", "heal_block", "power_lock", "stun"
        };

        private readonly bool[] _isHeavyActive = new bool[2];
        private readonly long[] _heavyEndMs = new long[2];
        private readonly long[] _lastHeavyCritMs = new long[2];
        private readonly bool[] _backstabPending = new bool[2];
        private readonly long[] _backstabResolveMs = new long[2];
        private readonly int[] _backstabSourceP = new int[2];
        private readonly bool[] _sp2LockDone = new bool[2];
        private readonly long[] _lastEvadeMs = new long[2];
        private readonly bool[] _lastEvadeRes = new bool[2];

        private static bool HasAnyDamageDebuff(int p, ISkillBridge env)
        {
            for (int i = 0; i < DamageDebuffs.Length; i++)
                if (env.HasBuff(p, DamageDebuffs[i])) return true;
            return false;
        }

        private static int CountTargetDebuffs(int tp, ISkillBridge env)
        {
            int count = 0;
            for (int i = 0; i < ExploitDebuffs.Length; i++)
                count += env.CountBuffs(tp, ExploitDebuffs[i]);
            return count;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _isHeavyActive[playerIndex] = false;
            _heavyEndMs[playerIndex] = 0;
            _lastHeavyCritMs[playerIndex] = 0;
            _backstabPending[playerIndex] = false;
            _backstabResolveMs[playerIndex] = 0;
            _backstabSourceP[playerIndex] = 0;
            _sp2LockDone[playerIndex] = false;
            _lastEvadeMs[playerIndex] = 0;
            _lastEvadeRes[playerIndex] = false;
            env.ConsumeBuff(playerIndex, "slipstream_heavy_range_immune", 99);
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (actionType == 4 || actionType == 0x100)
            {
                long nowMs = env.NowMs();
                _isHeavyActive[playerIndex] = true;
                _heavyEndMs[playerIndex] = nowMs + 1500;
                env.ApplyBuff(playerIndex, "slipstream_heavy_range_immune", 1.5f);

                // 发动重击时获得 15% 暴击伤害增益，持续 7 秒
                if (_lastHeavyCritMs[playerIndex] == 0 || nowMs - _lastHeavyCritMs[playerIndex] >= 300)
                {
                    _lastHeavyCritMs[playerIndex] = nowMs;
                    env.ApplyBuff(playerIndex, "slipstream_heavy_crit_damage", 7.0f);
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (spLevel == 2 && entered)
            {
                _sp2LockDone[playerIndex] = false;
            }
            else if (spLevel == 3 && !entered)
            {
                int opp = 1 - playerIndex;
                // SP3: 施加 3 层逆火减益，持续 15 秒，不可净化
                for (int i = 0; i < 3; i++)
                    env.ApplyBuff(opp, "slipstream_sp3_backfire", 15.0f);

                // SP3: 60% 概率能量流失，12 秒内扣除对方最大能量 25% (0.75 格 / 12s = 0.0625 格/s)
                if (env.RandomFloat() < 0.60f)
                {
                    env.ApplyBuff(opp, "slipstream_sp3_power_drain", 12.0f);
                    env.SetPowerLeak(opp, 12000, 0.0625f);
                }
                env.Log("SLIPSTREAM_SP3: P" + playerIndex + " applied 3x 15s unpurifiable Backfire on P" + opp);
            }
        }

        // 被动规避重击: 对手身上每个减益有 10% 几率规避重击，最大 90%
        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p > 1) return false;
            int opp = 1 - p;
            if (!env.IsHeavyAttacking(opp)) return false;

            int debuffCnt = CountTargetDebuffs(opp, env);
            if (debuffCnt <= 0) return false;

            long nowMs = env.NowMs();
            if (_lastEvadeMs[p] > 0 && nowMs - _lastEvadeMs[p] < 80)
            {
                evade = _lastEvadeRes[p];
                return true; // dual-branch truncation
            }

            float chance = Math.Min(0.90f, 0.10f * (float)debuffCnt);
            bool triggered = env.RandomFloat() < chance;
            _lastEvadeMs[p] = nowMs;
            _lastEvadeRes[p] = triggered;
            evade = triggered;
            return true; // dual-branch truncation
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex > 1 || !Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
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

        // 背刺逆火 & SP3 逆火: 对手释放特殊技时每层受到滑流 100% ATK 即时伤害并移除逆火
        public override void OnOpponentSpecialState(int oppIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (!entered || spLevel < 1 || spLevel > 3 || oppIndex < 0 || oppIndex > 1) return;
            int self = 1 - oppIndex;
            if (!Matches(env.GetBotId(self))) return;

            int bsStacks = env.CountBuffs(oppIndex, "slipstream_backfire");
            int sp3Stacks = env.CountBuffs(oppIndex, "slipstream_sp3_backfire");
            int total = bsStacks + sp3Stacks;
            if (total > 0)
            {
                float atk = env.GetAttack(self);
                if (atk <= 0f) atk = 3000f;
                if (bsStacks > 0) env.ConsumeBuff(oppIndex, "slipstream_backfire", bsStacks);
                if (sp3Stacks > 0) env.ConsumeBuff(oppIndex, "slipstream_sp3_backfire", sp3Stacks);
                float dmg = atk * (float)total;
                env.DealDamage(oppIndex, dmg);
                env.Log(string.Format("SLIPSTREAM_BACKFIRE: P{0} cast SP{1} -> {2} stack(s), took {3:F0} dmg", oppIndex, spLevel, total, dmg));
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

                    // 按顺序转为: 1.暴击抗性减益 -> 2.能量功率减益 -> 3.逆火; 全满时刷新第 1 个
                    string chosenId;
                    if (!env.HasBuff(p, "slipstream_crit_resist_down"))
                        chosenId = "slipstream_crit_resist_down";
                    else if (!env.HasBuff(p, "slipstream_power_drain"))
                        chosenId = "slipstream_power_drain";
                    else if (!env.HasBuff(p, "slipstream_backfire"))
                        chosenId = "slipstream_backfire";
                    else
                        chosenId = "slipstream_crit_resist_down";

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
            }

            if (ctx.IsRanged && ctx.SpecialIndex == 0)
            {
                if (env.HasBuff(tp, "shield"))
                    env.ConsumeBuff(tp, "shield", 1);
                if (env.RandomFloat() < 0.30f)
                    env.ApplyBuff(ap, "slipstream_ranged_atk_buff", 5.0f);
            }

            // SP1 最后一击命中: 20% + 每个减益 10% 施加修复阻止 6s (暴击 10s)
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                int debuffCnt = CountTargetDebuffs(tp, env);
                float chance = Math.Min(1.0f, 0.20f + 0.10f * (float)debuffCnt);
                if (env.RandomFloat() < chance)
                {
                    float dur = ctx.IsCrit ? 10.0f : 6.0f;
                    env.ApplyBuff(tp, "slipstream_sp1_repair_block", dur);
                    env.Log("SLIPSTREAM_SP1: P" + ap + " applied Repair Block " + dur + "s on P" + tp);
                }
            }

            // SP2 第一击命中: 50% 概率施加能量锁定 5s (暴击 9s)
            if (ctx.SpecialIndex == 2 && !_sp2LockDone[ap] && ctx.HitIndex == 0)
            {
                _sp2LockDone[ap] = true;
                if (env.RandomFloat() < 0.50f)
                {
                    float dur = ctx.IsCrit ? 9.0f : 5.0f;
                    env.ApplyBuff(tp, "slipstream_sp2_power_lock", dur);
                    env.SetPowerLock(tp, (long)(dur * 1000f));
                    env.Log("SLIPSTREAM_SP2: P" + ap + " applied Power Lock " + dur + "s on P" + tp);
                }
            }

            // 所有攻击暴击命中触发背刺 (自身有任何伤害减益时无法施加)
            if (ctx.IsCrit && !HasAnyDamageDebuff(ap, env))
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

            if (env.GetSigLevel(ap) > 0 && (ctx.IsRanged || (!ctx.IsHeavy && ctx.SpecialIndex == 0 && ctx.ActionType == 1)))
            {
                string[] active = new string[ExploitDebuffs.Length];
                int activeCount = 0;
                for (int i = 0; i < ExploitDebuffs.Length; i++)
                    if (env.HasBuff(tp, ExploitDebuffs[i])) active[activeCount++] = ExploitDebuffs[i];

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

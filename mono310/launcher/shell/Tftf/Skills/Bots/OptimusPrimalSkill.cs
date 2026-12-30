using System;

namespace Tftf.Skills.Bots
{
    // 猩猩队长 (Optimus Primal / optimusprimal_bw_mp32)
    public sealed class OptimusPrimalSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "optimusprimal"; } }
        public override string DisplayNameZh { get { return "猩猩队长"; } }

        private readonly long[] _armorRegenStartMs = new long[2];
        private readonly long[] _lastConvertMs = new long[2];
        private readonly int[] _bleedsTaken = new int[2];
        private readonly int[] _prevBleedCnt = new int[2];

        private static bool IsBleedDebuff(string modId)
        {
            if (string.IsNullOrEmpty(modId)) return false;
            if (modId.IndexOf("anti", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("immune", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("heal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("resist", StringComparison.OrdinalIgnoreCase) >= 0)
                return false;
            return modId.IndexOf("bleed", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static bool IsDamagingDebuff(string modId)
        {
            if (string.IsNullOrEmpty(modId)) return false;
            if (modId.IndexOf("anti", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("immune", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("heal", StringComparison.OrdinalIgnoreCase) >= 0)
                return false;
            return modId.IndexOf("bleed", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("shock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("acid", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("poison", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _armorRegenStartMs[playerIndex] = 0;
            _lastConvertMs[playerIndex] = 0;
            _bleedsTaken[playerIndex] = 0;
            _prevBleedCnt[playerIndex] = 0;
            if (Matches(env.GetBotId(playerIndex)))
            {
                env.ApplyBuff(playerIndex, "optimusprimal_passive_armor_up", -1.0f);
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;
            if (!IsDamagingDebuff(modId)) return;

            if (IsBleedDebuff(modId))
            {
                _bleedsTaken[targetPlayerIndex]++;
                _prevBleedCnt[targetPlayerIndex] = env.CountBuffs(targetPlayerIndex, "bleed");
            }

            if (env.GetSigLevel(targetPlayerIndex) > 0)
            {
                int arm = Math.Min(10, env.CountBuffs(targetPlayerIndex, "optimusprimal_passive_armor_up"));
                if (arm > 0 && env.GetBuffDuration(targetPlayerIndex, modId) > 0f)
                {
                    float durMult = Math.Max(0.20f, 1.0f - 0.08f * arm);
                    env.ModifyActiveDots(targetPlayerIndex, 1.0f, durMult);
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (env.GetHpRatio(p) <= 0f) continue;

                int arm = env.CountBuffs(p, "optimusprimal_passive_armor_up");
                int brk = env.CountBuffs(p, "armor_break");
                if (arm == 0 && brk == 0)
                {
                    if (_armorRegenStartMs[p] == 0)
                    {
                        _armorRegenStartMs[p] = nowMs;
                    }
                    else if (nowMs >= _armorRegenStartMs[p] && (nowMs - _armorRegenStartMs[p] >= 6000))
                    {
                        _armorRegenStartMs[p] = 0;
                        env.ApplyBuff(p, "optimusprimal_passive_armor_up", -1.0f);
                        env.Log("PRIMAL_REGEN_ARMOR: P" + p);
                    }
                }
                else
                {
                    _armorRegenStartMs[p] = 0;
                }

                int curBleed = env.CountBuffs(p, "bleed");
                if (curBleed < _prevBleedCnt[p] && env.GetSigLevel(p) > 0)
                {
                    int expired = _prevBleedCnt[p] - curBleed;
                    for (int i = 0; i < expired; i++)
                    {
                        float healAmt = env.GetMaxHp(p) * 0.05f;
                        env.Heal(p, healAmt);
                        // Avoid applying a visual buff during hit-react frames so it cannot interrupt hitstun.
                        if (!env.IsHitReacting(p))
                            env.ApplyBuff(p, "optimusprimal_sig_heal", 1.5f);
                        env.Log("PRIMAL_SIG_HEAL: P" + p + " +" + healAmt.ToString("0.0"));
                    }
                }
                _prevBleedCnt[p] = curBleed;
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (actionType == 4 || actionType == 0x100)
            {
                long nowMs = env.NowMs();
                if (_lastConvertMs[playerIndex] > 0 && nowMs - _lastConvertMs[playerIndex] < 350) return;
                _lastConvertMs[playerIndex] = nowMs;

                int arm = Math.Min(10, env.CountBuffs(playerIndex, "optimusprimal_passive_armor_up"));
                if (arm > 0)
                {
                    env.ConsumeBuff(playerIndex, "optimusprimal_passive_armor_up", 99);
                    for (int i = 0; i < arm; i++)
                        env.ApplyBuff(playerIndex, "optimusprimal_convert_melee_buff", 6.0f);
                    _armorRegenStartMs[playerIndex] = nowMs;
                    env.Log("PRIMAL_CONVERT: P" + playerIndex + " armor=" + arm);
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                int ap = ctx.AttackerIndex;
                if (ap >= 0 && ap < 2 && env.HasBuff(ap, "optimusprimal_sp3_atk_debuff"))
                    ctx.ModifiedDamage *= 0.80f;

                int arm = env.CountBuffs(tp, "optimusprimal_passive_armor_up");
                if (arm > 0 && ctx.IsCrit)
                    ctx.IsCrit = false;

                if (arm < 10 && env.RandomFloat() < 0.20f)
                    env.ApplyBuff(tp, "optimusprimal_passive_armor_up", -1.0f);

                if (ctx.IsBlocked && !ctx.IsRanged && env.RandomFloat() < 0.30f)
                    env.ApplyBuff(tp, "optimusprimal_block_melee_buff", 6.0f);
            }

            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                if (!ctx.IsRanged)
                {
                    int mStacks = env.CountBuffs(ap, "optimusprimal_block_melee_buff")
                                + env.CountBuffs(ap, "optimusprimal_convert_melee_buff");
                    if (mStacks > 0)
                        ctx.ModifiedDamage *= (1.0f + 0.18f * mStacks);
                }

                if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    int bt = _bleedsTaken[ap];
                    if (bt > 0)
                    {
                        float mult = 1.0f + 0.20f * (bt - 1);
                        env.ApplyBuff(tp, "optimusprimal_sp1_bleed", 4.0f);
                        if (bt > 1)
                            env.ModifyActiveDots(tp, mult, 1.0f);
                    }
                }

                if (ctx.SpecialIndex == 2 && ctx.HitIndex >= 1 && !ctx.IsBlocked)
                {
                    if (env.RandomFloat() < 0.50f)
                        env.ApplyBuff(tp, "optimusprimal_sp2_bleed", 5.0f);
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (spLevel == 3 && !entered)
            {
                int cur = env.CountBuffs(playerIndex, "optimusprimal_passive_armor_up");
                int add = Math.Max(0, 10 - cur);
                for (int i = 0; i < add; i++)
                    env.ApplyBuff(playerIndex, "optimusprimal_passive_armor_up", -1.0f);
                env.ApplyBuff(1 - playerIndex, "optimusprimal_sp3_atk_debuff", 32.0f);
            }
        }
    }
}

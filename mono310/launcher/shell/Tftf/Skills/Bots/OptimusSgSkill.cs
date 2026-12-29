using System;

namespace Tftf.Skills.Bots
{
    // 倾天柱 (Optimus Prime SG / optimusprime_sg_voyager2015)
    public sealed class OptimusSgSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "optimusprime_sg"; } }
        public override string DisplayNameZh { get { return "倾天柱"; } }

        private static readonly string[] Sp1Pool = new string[]
        {
            "optimusprime_sg_sp1_burn",
            "optimusprime_sg_sp1_shock",
            "optimusprime_sg_sp1_acid",
            "optimusprime_sg_sp1_bleed"
        };

        private static readonly string[] Sp2Pool = new string[]
        {
            "optimusprime_sg_cycle_burn",
            "optimusprime_sg_cycle_shock",
            "optimusprime_sg_cycle_acid",
            "optimusprime_sg_cycle_bleed"
        };

        private readonly int[] _sparkStacks = new int[2];
        private readonly int[] _spUnblockableActive = new int[2];
        private readonly bool[] _spUnblockableHit = new bool[2];
        private readonly bool[] _meleeUnblockableReady = new bool[2];
        private readonly bool[] _meleeUnblockableSwing = new bool[2];
        private readonly bool[] _sp3DebuffApplied = new bool[2];
        private readonly long[] _lastSyncMs = new long[2];

        private static bool HasDamageDebuff(int p, ISkillBridge env)
        {
            return env.HasBuff(p, "bleed") || env.HasBuff(p, "burn") ||
                   env.HasBuff(p, "shock") || env.HasBuff(p, "acid") ||
                   env.HasBuff(p, "poison") || env.HasBuff(p, "corrode");
        }

        private static void SyncStruggle(int p, ISkillBridge env)
        {
            bool hasDot = HasDamageDebuff(p, env);
            bool hasAtk = env.HasBuff(p, "optimusprime_sg_struggle_attack_buff");
            if (hasDot && !hasAtk)
                env.ApplyBuff(p, "optimusprime_sg_struggle_attack_buff", 30.0f);
            else if (!hasDot && hasAtk)
                env.ConsumeBuff(p, "optimusprime_sg_struggle_attack_buff", 99);
        }

        private static void ApplyRandomTwoDots(int tp, string[] pool, ISkillBridge env)
        {
            int i0 = Math.Min(3, Math.Max(0, (int)(env.RandomFloat() * 4.0f)));
            int off = 1 + Math.Min(2, Math.Max(0, (int)(env.RandomFloat() * 3.0f)));
            int i1 = (i0 + off) % 4;
            env.ApplyBuff(tp, pool[i0], 3.0f);
            env.ApplyBuff(tp, pool[i1], 3.0f);
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _sparkStacks[playerIndex] = 0;
            _spUnblockableActive[playerIndex] = 0;
            _spUnblockableHit[playerIndex] = false;
            _meleeUnblockableReady[playerIndex] = false;
            _meleeUnblockableSwing[playerIndex] = false;
            _sp3DebuffApplied[playerIndex] = false;
            _lastSyncMs[playerIndex] = 0;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (nowMs >= _lastSyncMs[p] && nowMs - _lastSyncMs[p] >= 250)
                {
                    _lastSyncMs[p] = nowMs;
                    SyncStruggle(p, env);
                }
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;
            string s = modId.ToLowerInvariant();
            if (s.Contains("bleed") || s.Contains("burn") || s.Contains("shock") || s.Contains("acid") || s.Contains("poison"))
            {
                if (!env.HasBuff(targetPlayerIndex, "optimusprime_sg_struggle_attack_buff"))
                    env.ApplyBuff(targetPlayerIndex, "optimusprime_sg_struggle_attack_buff", 30.0f);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (entered && spLevel >= 1 && spLevel <= 3)
            {
                _sp3DebuffApplied[playerIndex] = false;
                if (spLevel == 2)
                    env.ApplyBuff(playerIndex, "optimusprime_sg_sp2_attack_buff", 7.0f);

                if (env.GetSigLevel(playerIndex) > 0)
                {
                    int stacks = _sparkStacks[playerIndex];
                    bool proc = stacks > 0 && (stacks >= 4 || env.RandomFloat() < (float)stacks * 0.30f);
                    if (proc)
                    {
                        _spUnblockableActive[playerIndex] = spLevel;
                        _spUnblockableHit[playerIndex] = false;
                        _sparkStacks[playerIndex] = 0;
                        env.ConsumeBuff(playerIndex, "optimusprime_sg_spark_charge", 99);
                        env.ConsumeBuff(playerIndex, "optimusprime_sg_spark_charge_max", 99);
                    }
                    else
                    {
                        _spUnblockableActive[playerIndex] = 0;
                        if (_sparkStacks[playerIndex] < 4) _sparkStacks[playerIndex]++;
                        if (_sparkStacks[playerIndex] >= 4)
                        {
                            env.ConsumeBuff(playerIndex, "optimusprime_sg_spark_charge", 99);
                            env.ApplyBuff(playerIndex, "optimusprime_sg_spark_charge_max");
                        }
                        else
                        {
                            env.ApplyBuff(playerIndex, "optimusprime_sg_spark_charge");
                        }
                    }
                }
            }
            else if (!entered)
            {
                _spUnblockableActive[playerIndex] = 0;
                _spUnblockableHit[playerIndex] = false;
                _sp3DebuffApplied[playerIndex] = false;
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            _meleeUnblockableSwing[playerIndex] = _meleeUnblockableReady[playerIndex] && (actionType == 1 || actionType == 2);
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            if (_meleeUnblockableSwing[ap])
            {
                _meleeUnblockableSwing[ap] = false;
                _meleeUnblockableReady[ap] = false;
                env.ConsumeBuff(ap, "optimusprime_sg_unblockable_melee", 99);
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (env.GetSigLevel(attackerIndex) <= 0) return false;
            if (_spUnblockableActive[attackerIndex] > 0 && env.IsSpecialAttacking(attackerIndex))
            {
                unblockable = true;
                return true;
            }
            if (_meleeUnblockableSwing[attackerIndex])
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (Matches(ctx.TargetBotId) && ctx.SpecialIndex > 0 && !ctx.IsBlocked)
            {
                if (env.HasBuff(ap, "optimusprime_sg_sp3_attack_debuff"))
                    env.ConsumeBuff(ap, "optimusprime_sg_sp3_attack_debuff", 99);
                return;
            }

            if (!Matches(ctx.AttackerBotId)) return;
            SyncStruggle(ap, env);

            // 显式 C# 结算 SP2 攻击增益 (+30%) 与逆境暴发 (+30%)
            if (env.HasBuff(ap, "optimusprime_sg_sp2_attack_buff"))
                ctx.ModifiedDamage *= 1.30f;
            if (env.HasBuff(ap, "optimusprime_sg_struggle_attack_buff"))
                ctx.ModifiedDamage *= 1.30f;

            if (ctx.IsBlocked) return;

            if (env.GetSigLevel(ap) > 0 &&
                (_spUnblockableActive[ap] == 1 || _spUnblockableActive[ap] == 2) &&
                (ctx.SpecialIndex == 1 || ctx.SpecialIndex == 2) &&
                !_spUnblockableHit[ap])
            {
                _spUnblockableHit[ap] = true;
                _meleeUnblockableReady[ap] = true;
                env.ApplyBuff(ap, "optimusprime_sg_unblockable_melee", 10.0f);
            }

            if (_meleeUnblockableSwing[ap] && ctx.SpecialIndex == 0)
            {
                _meleeUnblockableSwing[ap] = false;
                _meleeUnblockableReady[ap] = false;
                env.ConsumeBuff(ap, "optimusprime_sg_unblockable_melee", 99);
            }

            if (ctx.IsHeavy && HasDamageDebuff(ap, env) && env.ModifyActiveDots(ap, 0.01f, 4.0f) > 0)
                env.ApplyBuff(ap, "optimusprime_sg_debuff_control", 3.0f);

            if (env.HasBuff(ap, "bleed") && env.RandomFloat() < 0.10f) env.ApplyBuff(tp, "optimusprime_sg_cycle_burn", 3.0f);
            if (env.HasBuff(ap, "burn") && env.RandomFloat() < 0.10f) env.ApplyBuff(tp, "optimusprime_sg_cycle_shock", 3.0f);
            if (env.HasBuff(ap, "shock") && env.RandomFloat() < 0.10f) env.ApplyBuff(tp, "optimusprime_sg_cycle_acid", 3.0f);
            if (env.HasBuff(ap, "acid") && env.RandomFloat() < 0.10f) env.ApplyBuff(tp, "optimusprime_sg_cycle_bleed", 3.0f);

            if (ctx.SpecialIndex == 1 && ctx.HitIndex >= 1 && env.RandomFloat() < 0.30f)
                ApplyRandomTwoDots(tp, Sp1Pool, env);
            if (ctx.SpecialIndex == 2 && env.RandomFloat() < 0.30f)
                ApplyRandomTwoDots(tp, Sp2Pool, env);

            if (ctx.SpecialIndex == 3 && ctx.IsLastHit && !_sp3DebuffApplied[ap])
            {
                _sp3DebuffApplied[ap] = true;
                env.ApplyBuff(tp, "optimusprime_sg_sp3_attack_debuff");
            }
        }
    }
}

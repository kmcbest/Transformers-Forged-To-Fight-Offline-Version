using System;

namespace Tftf.Skills.Bots
{
    // 飞过山 (Cliffjumper / cliffjumper_gs_kabam)
    public sealed class CliffjumperSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "cliffjumper"; } }
        public override string DisplayNameZh { get { return "飞过山"; } }

        private readonly int[] _sigMode = new int[2];
        private readonly bool[] _sigWaitingCd = new bool[2];
        private readonly long[] _sigRestoreMs = new long[2];

        private static int CountTotalGas(int tp, ISkillBridge env)
        {
            return env.CountBuffs(tp, "cliffjumper_ranged_glass_gas") + env.CountBuffs(tp, "cliffjumper_sp1_perm_glass_gas");
        }

        private static void RefreshTimedGas(int tp, ISkillBridge env)
        {
            int timed = env.CountBuffs(tp, "cliffjumper_ranged_glass_gas");
            if (timed <= 0) return;
            env.ConsumeBuff(tp, "cliffjumper_ranged_glass_gas", 99);
            for (int i = 0; i < timed; i++)
                env.ApplyBuff(tp, "cliffjumper_ranged_glass_gas", 8.0f);
        }

        private static void AddPermGas(int tp, int count, ISkillBridge env)
        {
            int perm = env.CountBuffs(tp, "cliffjumper_sp1_perm_glass_gas");
            int room = 99 - perm;
            if (room <= 0 || count <= 0) return;
            int toAdd = Math.Min(count, room);
            for (int i = 0; i < toAdd; i++)
                env.ApplyBuff(tp, "cliffjumper_sp1_perm_glass_gas", -1.0f);
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _sigMode[playerIndex] = 0;
            _sigWaitingCd[playerIndex] = false;
            _sigRestoreMs[playerIndex] = 0;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (_sigMode[p] != 0)
                {
                    string expected = (_sigMode[p] == 1) ? "cliffjumper_sig_first_crit" : "cliffjumper_sig_ranged_speed";
                    if (!env.HasBuff(p, expected))
                    {
                        if (!_sigWaitingCd[p])
                        {
                            _sigWaitingCd[p] = true;
                            _sigRestoreMs[p] = nowMs + 10000;
                            env.ApplyBuff(p, "cliffjumper_sig_cooldown", 10.0f);
                        }
                        else if (nowMs >= _sigRestoreMs[p])
                        {
                            _sigWaitingCd[p] = false;
                            _sigRestoreMs[p] = 0;
                            env.ConsumeBuff(p, "cliffjumper_sig_cooldown", 99);
                            env.ApplyBuff(p, expected, -1.0f);
                        }
                    }
                    else
                    {
                        _sigWaitingCd[p] = false;
                    }
                }
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (actionType == 16 || actionType == 32 || actionType == 64 ||
                actionType == 0x201 || actionType == 0x202 || actionType == 0x203)
            {
                bool hasDamageDebuff =
                    env.HasBuff(playerIndex, "dmg_bleed") || env.HasBuff(playerIndex, "bleed") ||
                    env.HasBuff(playerIndex, "dmg_burn") || env.HasBuff(playerIndex, "burn") ||
                    env.HasBuff(playerIndex, "dmg_shock") || env.HasBuff(playerIndex, "shock") ||
                    env.HasBuff(playerIndex, "dmg_acid") || env.HasBuff(playerIndex, "acid") ||
                    env.HasBuff(playerIndex, "dmg_poison") || env.HasBuff(playerIndex, "poison");
                if (!hasDamageDebuff)
                {
                    env.ApplyBuff(playerIndex, "cliffjumper_clean_special_boost", 6.0f);
                }
                int opp = 1 - playerIndex;
                if ((actionType == 32 || actionType == 0x202) && CountTotalGas(opp, env) >= 3)
                    env.ApplyBuff(playerIndex, "cliffjumper_sp2_gas_special_dmg", 3.5f);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (entered && spLevel == 3)
            {
                RefreshTimedGas(1 - playerIndex, env);
            }
            else if (!entered && spLevel == 2)
            {
                env.ConsumeBuff(playerIndex, "cliffjumper_sp2_gas_special_dmg", 99);
                env.ConsumeBuff(playerIndex, "cliffjumper_sp2_unblockable", 99);
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            int opp = 1 - attackerIndex;
            if (env.IsSpecialAttacking(attackerIndex) && env.GetCurrentAction(attackerIndex) != 16 && env.IsCurrentHitLast() && CountTotalGas(opp, env) >= 10)
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        // 招牌身先士卒：开局被先击中获 15% 远程射速增益
        public override bool OnProjectileSpeed(int playerIndex, bool isHeavy, ref float speedMult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return false;
            if (env.HasBuff(playerIndex, "cliffjumper_sig_ranged_speed"))
            {
                speedMult *= 1.15f;
                return true;
            }
            return false;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            // cliffjumper_sig_first_crit (m=0.30) is already summed natively via crit_rate buff in UnitySkillBridge
            if (atkLevel == 64 && env.IsCurrentHitLast())
            {
                bonus += 0.60f;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            if (!ctx.IsBlocked)
            {
                if (Matches(ctx.AttackerBotId))
                {
                    int ap0 = ctx.AttackerIndex;
                    if (_sigMode[ap0] == 0 && env.GetSigLevel(ap0) > 0)
                    {
                        _sigMode[ap0] = 1;
                        env.ApplyBuff(ap0, "cliffjumper_sig_first_crit", -1.0f);
                    }
                }
                if (Matches(ctx.TargetBotId))
                {
                    int tp0 = ctx.TargetIndex;
                    if (_sigMode[tp0] == 0 && env.GetSigLevel(tp0) > 0)
                    {
                        _sigMode[tp0] = 2;
                        env.ApplyBuff(tp0, "cliffjumper_sig_ranged_speed", -1.0f);
                    }
                }
            }

            if (!Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            if (ctx.SpecialIndex >= 1 && env.HasBuff(ap, "cliffjumper_clean_special_boost"))
                ctx.ModifiedDamage *= 1.20f;

            int gasBefore = CountTotalGas(tp, env);
            if (gasBefore > 0)
            {
                if (ctx.IsBlocked)
                    ctx.ModifiedDamage *= (1.0f + 0.05f * gasBefore);
                if (ctx.SpecialIndex >= 1)
                    ctx.ModifiedDamage *= (1.0f + 0.05f * gasBefore);
            }

            if (ctx.IsRanged && ctx.SpecialIndex == 0)
            {
                if (env.CountBuffs(tp, "cliffjumper_ranged_glass_gas") < 99)
                    env.ApplyBuff(tp, "cliffjumper_ranged_glass_gas", 8.0f);
            }

            if (ctx.IsHeavy && !ctx.IsBlocked)
                RefreshTimedGas(tp, env);

            if (ctx.SpecialIndex == 1 && !ctx.IsBlocked)
            {
                RefreshTimedGas(tp, env);
                if (ctx.IsLastHit)
                    AddPermGas(tp, 1, env);
            }

            if (ctx.SpecialIndex == 2)
            {
                if (gasBefore >= 3)
                    ctx.ModifiedDamage *= 1.20f;
                if (ctx.IsLastHit && gasBefore >= 10)
                {
                    if (ctx.IsBlocked)
                    {
                        ctx.IsBlocked = false;
                        ctx.ModifiedDamage *= 2.0f;
                    }
                    env.ApplyBuff(ap, "cliffjumper_sp2_unblockable", 1.5f);
                }
            }

            if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                int timed = env.CountBuffs(tp, "cliffjumper_ranged_glass_gas");
                if (timed > 0)
                    env.ConsumeBuff(tp, "cliffjumper_ranged_glass_gas", 99);
                AddPermGas(tp, 5 + timed, env);
                env.ApplyBuff(ap, "cliffjumper_sp3_last_hit_crit_rate", 2.0f);
            }
        }
    }
}

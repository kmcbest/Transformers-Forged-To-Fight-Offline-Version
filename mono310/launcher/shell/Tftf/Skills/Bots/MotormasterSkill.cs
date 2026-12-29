using System;

namespace Tftf.Skills.Bots
{
    // 汽车大师 (Motormaster) — Canary #2 (ported 1:1 from skill_motormaster.c)
    public sealed class MotormasterSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "motormaster"; } }
        public override string DisplayNameZh { get { return "汽车大师"; } }

        private readonly long[] _sp2UnstopEnd = new long[2];
        private readonly long[] _lastDashMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _sp2UnstopEnd[playerIndex] = 0;
                _lastDashMs[playerIndex] = 0;
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (_sp2UnstopEnd[p] > 0 && nowMs >= _sp2UnstopEnd[p])
                {
                    _sp2UnstopEnd[p] = 0;
                    env.SetUnstoppable(p, 0);
                }

                if (env.IsDashUnstoppable(p))
                {
                    bool inFollowCombo = env.GetComboLightIndex(p) > 0 ||
                                         env.GetComboMediumIndex(p) >= 2;
                    bool timedOut = _lastDashMs[p] > 0 && nowMs >= _lastDashMs[p] && (nowMs - _lastDashMs[p] >= 850);
                    if (inFollowCombo || timedOut)
                    {
                        env.ClearDashUnstoppable(p);
                        env.ConsumeBuff(p, "motormaster_dash_unstoppable", 10);
                        env.ConsumeBuff(p, "motormaster_dash_unstoppable_vfx", 10);
                    }
                }

                // Signature: King of the Road — +60% melee per 20% missing HP (max 4 stacks, dynamic)
                float hpR = Math.Max(0f, Math.Min(1f, env.GetHpRatio(p)));
                int desired = env.GetSigLevel(p) > 0 ? Math.Max(0, Math.Min(4, (int)((1.0f - hpR) / 0.20f))) : 0;
                int cur = env.CountBuffs(p, "motormaster_sig_king");
                if (cur < desired)
                {
                    for (int k = cur; k < desired; k++)
                        env.ApplyBuff(p, "motormaster_sig_king", -1.0f);
                }
                else if (cur > desired)
                {
                    env.ConsumeBuff(p, "motormaster_sig_king", cur - desired);
                }
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;

            // Strictly true ranged Dash startup only (PlayerDashState -> IsDashing == true; close M1/M2 never trigger)
            if (actionType == 2 && env.IsDashing(playerIndex) && !env.IsInCombo(playerIndex))
            {
                long nowMs = env.NowMs();
                if (_lastDashMs[playerIndex] == 0 || (nowMs >= _lastDashMs[playerIndex] && nowMs - _lastDashMs[playerIndex] >= 350))
                {
                    _lastDashMs[playerIndex] = nowMs;
                    env.SetDashUnstoppable(playerIndex, 850);
                    env.ApplyBuff(playerIndex, "motormaster_dash_unstoppable", 0.85f);
                    env.ApplyBuff(playerIndex, "motormaster_dash_unstoppable_vfx", 0.85f);
                    env.Log("MOTORMASTER_DASH: P" + playerIndex + " dist=" + env.GetOpponentDistance(playerIndex).ToString("0.0"));
                }
            }
            else if (actionType == 1 || actionType == 8 || actionType == 64 || actionType == 128 || actionType == 0x100)
            {
                if (env.IsDashUnstoppable(playerIndex))
                {
                    env.ClearDashUnstoppable(playerIndex);
                    env.ConsumeBuff(playerIndex, "motormaster_dash_unstoppable", 10);
                    env.ConsumeBuff(playerIndex, "motormaster_dash_unstoppable_vfx", 10);
                }
            }
            else if (actionType == 320 || actionType == 0x202)
            {
                ActivateSp2Unstoppable(playerIndex, env);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2 && entered && spLevel == 2)
                ActivateSp2Unstoppable(playerIndex, env);
        }

        private void ActivateSp2Unstoppable(int playerIndex, ISkillBridge env)
        {
            _sp2UnstopEnd[playerIndex] = env.NowMs() + 4500;
            env.SetUnstoppable(playerIndex, 4500);
            env.ApplyBuff(playerIndex, "motormaster_sp2_unstoppable", 4.5f);
            env.ApplyBuff(playerIndex, "motormaster_sp2_unstoppable_vfx", 4.5f);
        }

        private static void ApplyRandomRamDebuff(int targetP, string atkId, string armId, string pwrId, ISkillBridge env)
        {
            int choice = (int)(env.RandomFloat() * 3.0f);
            if (choice < 0) choice = 0;
            if (choice > 2) choice = 2;
            string modId = choice == 0 ? atkId : (choice == 1 ? armId : pwrId);
            env.ApplyBuff(targetP, modId, 6.0f);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // Defender: explicit attack_debuff scaling (-21.6% per stack, floor 10%)
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId) && ap >= 0 && ap < 2)
            {
                int atkDebuffs = env.CountBuffs(ap, "motormaster_heavy_atk_debuff") +
                                 env.CountBuffs(ap, "motormaster_sp3_atk_debuff");
                if (atkDebuffs > 0)
                {
                    float scale = Math.Max(0.10f, 1.0f - 0.216f * atkDebuffs);
                    ctx.ModifiedDamage *= scale;
                }
            }

            // Attacker
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId))
            {
                // Sig King of the Road: +60% melee (includes SP2/SP3 melee, excludes ranged)
                if (!ctx.IsRanged && env.GetSigLevel(ap) > 0)
                {
                    int kingStacks = env.CountBuffs(ap, "motormaster_sig_king");
                    if (kingStacks > 0)
                        ctx.ModifiedDamage *= (1.0f + 0.60f * kingStacks);
                }

                // Heavy Ram: unblocked heavy applies 1 of 3 random 6s debuffs
                if (ctx.IsHeavy && !ctx.IsBlocked)
                {
                    ApplyRandomRamDebuff(tp,
                        "motormaster_heavy_atk_debuff",
                        "motormaster_heavy_armor_break",
                        "motormaster_heavy_power_debuff",
                        env);
                }

                // SP1 last hit unblocked: -2% max mana (-0.06)
                if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    env.AddMana(tp, -0.06f);
                    env.ApplyBuff(tp, "motormaster_sp1_power_burn", 0.5f);
                }

                // SP3 last hit: +150% dmg, 90% ATK recoil (min 1 HP), 6 random 6s ram debuffs
                if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                {
                    ctx.ModifiedDamage *= 2.50f;
                    float curHp = env.GetHp(ap);
                    float recoil = env.GetAttack(ap) * 0.90f;
                    if (curHp > 1.0f)
                    {
                        if (recoil >= curHp - 1.0f) recoil = curHp - 1.0f;
                        if (recoil > 0.0f) env.DealDamage(ap, recoil);
                    }
                    for (int k = 0; k < 6; k++)
                    {
                        ApplyRandomRamDebuff(tp,
                            "motormaster_sp3_atk_debuff",
                            "motormaster_sp3_ram_armor",
                            "motormaster_sp3_power_debuff",
                            env);
                    }
                }
            }
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            int pwrDebuffs = env.CountBuffs(playerIndex, "motormaster_heavy_power_debuff") +
                             env.CountBuffs(playerIndex, "motormaster_sp3_power_debuff");
            if (pwrDebuffs > 0)
            {
                float scale = Math.Max(0.10f, 1.0f - 0.243f * pwrDebuffs);
                mult *= scale;
                return true;
            }
            return false;
        }

        public override void OnAttackEnded(int playerIndex, int attackLevel, ISkillBridge env)
        {
            // Keep Dash Unstoppable active through the transition from PlayerDashState into the dash-medium strike;
            // it expires naturally at 0.85s or clears on follow-up combo/block/special in OnSimulationTick/OnAttackStart.
        }
    }
}

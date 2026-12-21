using System;

namespace Tftf.Skills.Bots
{
    // 钢锁 (Grimlock / grimlock_gs_mp08)
    public sealed class GrimlockSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "grimlock"; } }
        public override string DisplayNameZh { get { return "钢锁"; } }

        private const int MaxPurifySlots = 16;
        private readonly bool[] _slotActive = new bool[MaxPurifySlots];
        private readonly int[] _slotTarget = new int[MaxPurifySlots];
        private readonly long[] _slotPurifyMs = new long[MaxPurifySlots];
        private readonly string[] _slotModId = new string[MaxPurifySlots];
        private readonly long[] _heavyUnstopStartMs = new long[2];
        private readonly bool[] _heavyActive = new bool[2];
        private readonly bool[] _spActive = new bool[2];
        private readonly bool[] _sp3BurnDone = new bool[2];

        private static bool IsCurableDot(string modId, float dur)
        {
            if (string.IsNullOrEmpty(modId) || dur < 0f) return false;
            if (modId.IndexOf("instant", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("direct", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("headshot", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("nullify_shock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("dark_burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("gp_", StringComparison.OrdinalIgnoreCase) >= 0)
                return false;
            return modId.IndexOf("bleed", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("shock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("acid", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("poison", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static void RefreshBuffStacks(int p, string modId, float dur, ISkillBridge env)
        {
            int cnt = env.CountBuffs(p, modId);
            if (cnt <= 0) return;
            env.ConsumeBuff(p, modId, cnt);
            for (int i = 0; i < cnt; i++)
                env.ApplyBuff(p, modId, dur);
        }

        private static void RefreshAllMeleeBuffs(int p, ISkillBridge env)
        {
            RefreshBuffStacks(p, "grimlock_takehit_melee_buff", 5.0f, env);
            RefreshBuffStacks(p, "grimlock_sig_melee_buff", 5.0f, env);
            RefreshBuffStacks(p, "grimlock_sp1_melee_buff", 5.0f, env);
            RefreshBuffStacks(p, "grimlock_sp2_melee_buff", 5.0f, env);
            RefreshBuffStacks(p, "grimlock_sp3_melee_buff", 5.0f, env);
        }

        private void EndHeavyUnstoppable(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            _heavyActive[p] = false;
            if (_heavyUnstopStartMs[p] > 0 || env.HasBuff(p, "grimlock_heavy_unstoppable"))
            {
                _heavyUnstopStartMs[p] = 0;
                env.ConsumeBuff(p, "grimlock_heavy_unstoppable", 1);
                env.ConsumeBuff(p, "grimlock_heavy_unstoppable_vfx", 1);
                env.SetUnstoppable(p, 0);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _heavyUnstopStartMs[playerIndex] = 0;
            _heavyActive[playerIndex] = false;
            _spActive[playerIndex] = false;
            _sp3BurnDone[playerIndex] = false;
            for (int i = 0; i < MaxPurifySlots; i++)
            {
                if (_slotActive[i] && _slotTarget[i] == playerIndex)
                {
                    _slotActive[i] = false;
                    _slotModId[i] = null;
                }
            }
        }

        // 重击和所有特殊技动画全过程中免疫任何伤害 (含 DOT、黑暗燃烧、即时震击、逆火和反伤)
        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return finalDamage;
            if (_heavyActive[targetIndex] || _spActive[targetIndex] ||
                env.IsHeavyAttacking(targetIndex) || env.IsSpecialAttacking(targetIndex))
                return 0f;
            return finalDamage;
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;
            float dur = env.GetBuffDuration(targetPlayerIndex, modId);
            if (!IsCurableDot(modId, dur)) return;

            long nowMs = env.NowMs();
            for (int i = 0; i < MaxPurifySlots; i++)
            {
                if (!_slotActive[i])
                {
                    _slotActive[i] = true;
                    _slotTarget[i] = targetPlayerIndex;
                    _slotPurifyMs[i] = nowMs + 1000;
                    _slotModId[i] = modId;
                    break;
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int i = 0; i < MaxPurifySlots; i++)
            {
                if (!_slotActive[i] || nowMs < _slotPurifyMs[i]) continue;
                int tp = _slotTarget[i];
                string mid = _slotModId[i];
                _slotActive[i] = false;
                _slotModId[i] = null;

                if (tp >= 0 && tp < 2 && Matches(env.GetBotId(tp)) && !string.IsNullOrEmpty(mid) && env.HasBuff(tp, mid))
                {
                    env.ConsumeBuff(tp, mid, 1);
                    env.ApplyBuff(tp, "grimlock_dino_rage", 0.8f);
                    env.ApplyBuff(tp, "grimlock_sig_melee_buff", 5.0f);
                }
            }

            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (env.IsHeavyAttacking(p))
                {
                    if (_heavyUnstopStartMs[p] == 0 && !env.HasBuff(p, "grimlock_heavy_unstoppable"))
                    {
                        _heavyUnstopStartMs[p] = nowMs;
                        env.SetUnstoppable(p, 2000);
                        env.ApplyBuff(p, "grimlock_heavy_unstoppable", 2.0f);
                        env.ApplyBuff(p, "grimlock_heavy_unstoppable_vfx", 2.0f);
                        RefreshAllMeleeBuffs(p, env);
                    }
                }
                else if (_heavyUnstopStartMs[p] > 0 || env.HasBuff(p, "grimlock_heavy_unstoppable"))
                {
                    EndHeavyUnstoppable(p, env);
                }
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (entered) EndHeavyUnstoppable(playerIndex, env);
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (actionType == 4 || actionType == 0x100)
            {
                _heavyActive[playerIndex] = true;
                if (!env.IsHeavyAttacking(playerIndex)) return;
                if (_heavyUnstopStartMs[playerIndex] == 0 && !env.HasBuff(playerIndex, "grimlock_heavy_unstoppable"))
                {
                    _heavyUnstopStartMs[playerIndex] = env.NowMs();
                    env.SetUnstoppable(playerIndex, 2000);
                    env.ApplyBuff(playerIndex, "grimlock_heavy_unstoppable", 2.0f);
                    env.ApplyBuff(playerIndex, "grimlock_heavy_unstoppable_vfx", 2.0f);
                    RefreshAllMeleeBuffs(playerIndex, env);
                }
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx != null && ctx.AttackLevel == 4 && Matches(ctx.AttackerBotId))
                EndHeavyUnstoppable(ctx.AttackerIndex, env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                _spActive[playerIndex] = true;
                if (spLevel == 1) env.ApplyBuff(playerIndex, "grimlock_sp1_melee_buff", 5.0f);
                else if (spLevel == 2) env.ApplyBuff(playerIndex, "grimlock_sp2_melee_buff", 5.0f);
                else if (spLevel == 3)
                {
                    _sp3BurnDone[playerIndex] = false;
                    env.ApplyBuff(playerIndex, "grimlock_sp3_melee_buff", 5.0f);
                }
            }
            else
            {
                _spActive[playerIndex] = false;
                if (spLevel == 3 && !_sp3BurnDone[playerIndex])
                {
                    _sp3BurnDone[playerIndex] = true;
                    env.ApplyBuff(1 - playerIndex, "grimlock_sp3_burn", 7.0f);
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            if (Matches(ctx.TargetBotId))
            {
                if (env.RandomFloat() < 0.14f)
                    env.ApplyBuff(ctx.TargetIndex, "grimlock_takehit_melee_buff", 5.0f);
            }

            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                if (!ctx.IsRanged)
                {
                    float bonus = 0f;
                    bonus += 0.16f * env.CountBuffs(ap, "grimlock_takehit_melee_buff");
                    bonus += 0.30f * env.CountBuffs(ap, "grimlock_sig_melee_buff");
                    bonus += 0.12f * env.CountBuffs(ap, "grimlock_sp1_melee_buff");
                    bonus += 0.18f * env.CountBuffs(ap, "grimlock_sp2_melee_buff");
                    bonus += 0.30f * env.CountBuffs(ap, "grimlock_sp3_melee_buff");
                    if (bonus > 0f)
                        ctx.ModifiedDamage *= (1.0f + bonus);
                }

                if (!ctx.IsBlocked)
                {
                    if (ctx.SpecialIndex >= 1 && ctx.SpecialIndex <= 3)
                        RefreshAllMeleeBuffs(ap, env);

                    if (ctx.IsHeavy && env.RandomFloat() < 0.70f)
                        env.ApplyBuff(tp, "grimlock_heavy_burn", 2.0f);
                    else if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
                        env.ApplyBuff(tp, "grimlock_sp1_burn", 4.0f);
                }
            }
        }
    }
}

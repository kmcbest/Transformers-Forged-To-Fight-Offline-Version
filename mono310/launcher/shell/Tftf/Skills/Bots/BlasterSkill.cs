using System;

namespace Tftf.Skills.Bots
{
    // 录音机 (Blaster) — ported 1:1 from skill_blaster.c
    public sealed class BlasterSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "blaster_gs_leader2016"; } }
        public override string DisplayNameZh { get { return "录音机"; } }

        private const int AmpMax = 10;
        private readonly int[] _bonusShockTicks = new int[2];
        private readonly float[] _bonusShockTickDmg = new float[2];
        private readonly long[] _nextBonusShockMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _bonusShockTicks[playerIndex] = 0;
                _bonusShockTickDmg[playerIndex] = 0f;
                _nextBonusShockMs[playerIndex] = 0;
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int tp = 0; tp < 2; tp++)
            {
                if (_bonusShockTicks[tp] > 0 && nowMs >= _nextBonusShockMs[tp])
                {
                    _bonusShockTicks[tp]--;
                    _nextBonusShockMs[tp] = nowMs + 1000;
                    if (_bonusShockTickDmg[tp] > 0.1f)
                        env.DealDamage(tp, _bonusShockTickDmg[tp]);
                }
            }
        }

        // 干扰: 降低对手 50% 射速
        public override bool OnProjectileSpeed(int playerIndex, bool isHeavy, ref float speedMult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return false;
            if (env.HasBuff(playerIndex, "blaster_interference"))
            {
                speedMult *= 0.50f;
                return true;
            }
            return false;
        }

        private static int AmpStacks(int p, ISkillBridge env)
        {
            int amp = env.CountBuffs(p, "blaster_amp_charge");
            return amp > AmpMax ? AmpMax : amp;
        }

        // 放大充能: any SP +1, SP2 +4 total (capped at 10)
        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (!entered || spLevel < 1 || spLevel > 3) return;

            int add = (spLevel == 2) ? 4 : 1;
            int cur = env.CountBuffs(playerIndex, "blaster_amp_charge");
            int room = AmpMax - cur;
            int grant = (add < room) ? add : room;
            for (int i = 0; i < grant; i++)
                env.ApplyBuff(playerIndex, "blaster_amp_charge");
            env.Log("BLASTER_AMP: P" + playerIndex + " SP" + spLevel + " -> +" + grant + " Amp Charge (total=" + (cur + grant) + ")");
        }

        // 护盾: block enter -> shield; release -> 0.5s + 0.25s per amp
        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                env.ApplyBuff(playerIndex, "blaster_block_shield", 30.0f);
                env.ApplyBuff(playerIndex, "blaster_sig_absorb_dr", 30.0f);
            }
            else
            {
                int amp = AmpStacks(playerIndex, env);
                float dur = 0.5f + 0.25f * (float)amp;
                env.ApplyBuff(playerIndex, "blaster_block_shield", dur);
                env.ApplyBuff(playerIndex, "blaster_sig_absorb_dr", dur);
                env.Log("BLASTER_SHIELD: P" + playerIndex + " released block -> shield " + dur + "s (amp=" + amp + ")");
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1) return;

            // 1. Blaster attacking
            if (Matches(ctx.AttackerBotId))
            {
                int amp = AmpStacks(ap, env);

                // +6% ranged damage per amp (ranged / heavy / SP ranged)
                if (amp > 0 && (ctx.IsRanged || ctx.IsHeavy))
                    ctx.ModifiedDamage *= (1.0f + 0.06f * (float)amp);

                // 干扰: basic ranged hit or blocked -> 80%
                if (ctx.IsRanged && ctx.SpecialIndex == 0 && env.RandomFloat() < 0.80f)
                {
                    env.ApplyBuff(tp, "blaster_interference", 10.0f);
                    env.Log("BLASTER_INTERFERENCE: P" + ap + " -> P" + tp);
                }

                // 震击: heavy hit 100% 5s (30% ATK) + 每层放大充能 +20% 震击伤害
                if (!ctx.IsBlocked && ctx.IsHeavy)
                {
                    env.ApplyBuff(tp, "blaster_heavy_shock", 5.0f);
                    if (amp > 0)
                    {
                        float atk = env.GetAttack(ap);
                        if (atk <= 0f) atk = 3000f;
                        float extraTotal = atk * 0.30f * (0.20f * (float)amp);
                        _bonusShockTicks[tp] = 5;
                        _bonusShockTickDmg[tp] = extraTotal / 5.0f;
                        _nextBonusShockMs[tp] = env.NowMs() + 1000;
                    }
                    env.Log("BLASTER_HEAVY: P" + ap + " shocked P" + tp + " (amp=" + amp + ")");
                }
                return;
            }

            // 2. Blaster defending
            if (Matches(ctx.TargetBotId))
            {
                // 干扰 is an attack_buff (m=-0.20) on the opponent: client does not scale it, apply explicitly to ranged damage
                int itf = env.CountBuffs(ap, "blaster_interference");
                if (itf > 0 && ctx.IsRanged)
                    ctx.ModifiedDamage *= (1.0f - 0.20f);

                bool hasShield = env.HasBuff(tp, "blaster_block_shield") ||
                                 env.HasBuff(tp, "blaster_sig_absorb_dr") ||
                                 env.HasBuff(tp, "armor_up");
                if (hasShield && ctx.IsRanged)
                {
                    env.SetUnstoppable(tp, 600);
                    env.ApplyBuff(tp, "blaster_sig_absorb_unstoppable", 0.6f);
                    if (env.RandomFloat() < 0.40f)
                    {
                        float atk = env.GetAttack(ap);
                        if (ctx.SpecialIndex > 0)
                        {
                            env.Heal(tp, atk * 0.34f);
                            env.ApplyBuff(tp, "blaster_sig_repair_special", 0.5f);
                        }
                        else
                        {
                            env.Heal(tp, atk * 0.17f);
                            env.ApplyBuff(tp, "blaster_sig_repair_basic", 0.5f);
                        }
                        env.Log("BLASTER_SIG: P" + tp + " Absorption Shield repaired on incoming ranged hit");
                    }
                }
            }
        }
    }
}

using System;

namespace Tftf.Skills.Bots
{
    // 录音机 (Blaster / blaster_gs_leader2016)
    public sealed class BlasterSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "blaster_gs_leader2016"; } }
        public override string DisplayNameZh { get { return "录音机"; } }

        private const int AmpMax = 10;
        private readonly int[] _bonusShockTicks = new int[2];
        private readonly float[] _bonusShockTickDmg = new float[2];
        private readonly long[] _nextBonusShockMs = new long[2];
        private readonly int[] _sp1PowerTicks = new int[2];
        private readonly long[] _nextSp1PowerMs = new long[2];
        private readonly bool[] _sp3DebuffDone = new bool[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _bonusShockTicks[playerIndex] = 0;
                _bonusShockTickDmg[playerIndex] = 0f;
                _nextBonusShockMs[playerIndex] = 0;
                _sp1PowerTicks[playerIndex] = 0;
                _nextSp1PowerMs[playerIndex] = 0;
                _sp3DebuffDone[playerIndex] = false;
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

                // SP1 能量获取: 10 秒内生成最大能量 30% (0.90 格 / 10 = 0.09 格/s)
                if (_sp1PowerTicks[tp] > 0 && nowMs >= _nextSp1PowerMs[tp])
                {
                    _sp1PowerTicks[tp]--;
                    _nextSp1PowerMs[tp] = nowMs + 1000;
                    env.AddMana(tp, 0.09f);
                }
            }
        }

        // 干扰: 普通干扰每层 -25% 射速 (max 3), SP2 干扰 -25% 射速, 合计最多减 75%
        public override bool OnProjectileSpeed(int playerIndex, bool isHeavy, ref float speedMult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return false;
            int cnt = env.CountBuffs(playerIndex, "blaster_interference") +
                      env.CountBuffs(playerIndex, "blaster_sp2_interference");
            if (cnt > 0)
            {
                float red = Math.Min(0.75f, 0.25f * (float)cnt);
                speedMult *= (1.0f - red);
                return true;
            }
            return false;
        }

        private static int AmpStacks(int p, ISkillBridge env)
        {
            int amp = env.CountBuffs(p, "blaster_amp_charge");
            return amp > AmpMax ? AmpMax : amp;
        }

        // 放大充能: 任意 SP +1; SP1 额外 +3 (总计 +4); SP1 60% 能量获取; SP2 100% 强力干扰; SP3 攻击减益
        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (spLevel < 1 || spLevel > 3) return;

            int opp = 1 - playerIndex;
            if (entered)
            {
                int curBefore = env.CountBuffs(playerIndex, "blaster_amp_charge");
                int add = (spLevel == 1) ? 4 : 1;
                int room = AmpMax - curBefore;
                int grant = (add < room) ? add : room;
                for (int i = 0; i < grant; i++)
                    env.ApplyBuff(playerIndex, "blaster_amp_charge");
                env.Log("BLASTER_AMP: P" + playerIndex + " SP" + spLevel + " -> +" + grant + " Amp Charge (total=" + (curBefore + grant) + ")");

                if (spLevel == 1 && env.RandomFloat() < 0.60f)
                {
                    env.ApplyBuff(playerIndex, "blaster_sp1_power_gain", 10.0f);
                    _sp1PowerTicks[playerIndex] = 10;
                    _nextSp1PowerMs[playerIndex] = env.NowMs() + 1000;
                    env.Log("BLASTER_SP1: P" + playerIndex + " triggered 10s 30% Power Gain");
                }
                else if (spLevel == 2)
                {
                    env.ApplyBuff(opp, "blaster_sp2_interference", 20.0f);
                    env.Log("BLASTER_SP2: P" + playerIndex + " applied 20s SP2 Interference on P" + opp);
                }
                else if (spLevel == 3)
                {
                    _sp3DebuffDone[playerIndex] = false;
                }
            }
            else if (spLevel == 3 && !_sp3DebuffDone[playerIndex])
            {
                _sp3DebuffDone[playerIndex] = true;
                int amp = AmpStacks(playerIndex, env);
                int stacks = Math.Min(11, 1 + amp);
                for (int i = 0; i < stacks; i++)
                    env.ApplyBuff(opp, "blaster_sp3_atk_debuff", 20.0f);
                env.Log("BLASTER_SP3: P" + playerIndex + " applied " + stacks + "x Attack Debuff (-" + (stacks * 7) + "%) on P" + opp);
            }
        }

        // 护盾: 进入防御获 20% 减伤护盾; 松防后持续 0.5s + 0.25s * 放大充能层数
        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                env.ApplyBuff(playerIndex, "blaster_block_shield", 30.0f);
            }
            else
            {
                int amp = AmpStacks(playerIndex, env);
                float dur = 0.5f + 0.25f * (float)amp;
                env.ApplyBuff(playerIndex, "blaster_block_shield", dur);
                env.Log("BLASTER_SHIELD: P" + playerIndex + " released block -> shield " + dur + "s (amp=" + amp + ")");
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1) return;

            // 1. 录音机作为攻击方
            if (Matches(ctx.AttackerBotId))
            {
                int amp = AmpStacks(ap, env);

                // 每层放大充能 +7% 远程伤害 (普通远程、重击、SP 远程)
                if (amp > 0 && (ctx.IsRanged || ctx.IsHeavy))
                    ctx.ModifiedDamage *= (1.0f + 0.07f * (float)amp);

                // 普通干扰: 普通远程命中或被防 85% 概率施加, 最大 3 层
                if (ctx.IsRanged && ctx.SpecialIndex == 0 && env.RandomFloat() < 0.85f)
                {
                    if (env.CountBuffs(tp, "blaster_interference") < 3)
                        env.ApplyBuff(tp, "blaster_interference", 10.0f);
                    env.Log("BLASTER_INTERFERENCE: P" + ap + " -> P" + tp);
                }

                // 震击: 重击命中 100% 5s (33% ATK) + 每层放大充能 +22% 震击伤害
                if (!ctx.IsBlocked && ctx.IsHeavy)
                {
                    env.ApplyBuff(tp, "blaster_heavy_shock", 5.0f);
                    if (amp > 0)
                    {
                        float atk = env.GetAttack(ap);
                        if (atk <= 0f) atk = 3000f;
                        float extraTotal = atk * 0.33f * (0.22f * (float)amp);
                        _bonusShockTicks[tp] = 5;
                        _bonusShockTickDmg[tp] = extraTotal / 5.0f;
                        _nextBonusShockMs[tp] = env.NowMs() + 1000;
                    }
                    env.Log("BLASTER_HEAVY: P" + ap + " shocked P" + tp + " (amp=" + amp + ")");
                }

                // SP2 最后一击命中: 每层放大充能 7% 几率眩晕对手 3 秒
                if (!ctx.IsBlocked && ctx.SpecialIndex == 2 && ctx.IsLastHit && amp > 0)
                {
                    float stunCh = Math.Min(1.0f, 0.07f * (float)amp);
                    if (env.RandomFloat() < stunCh)
                    {
                        env.ApplyBuff(tp, "blaster_sp2_stun", 3.0f);
                        env.StunPlayer(tp, 3.0f);
                        env.Log("BLASTER_SP2_STUN: P" + ap + " stunned P" + tp + " (amp=" + amp + ")");
                    }
                }
                return;
            }

            // 2. 录音机作为受击方
            if (Matches(ctx.TargetBotId))
            {
                // SP3 攻击减益: 每层降低对手 7% 攻击评分 (最高 77%)
                int atkDebuffCnt = env.CountBuffs(ap, "blaster_sp3_atk_debuff");
                if (atkDebuffCnt > 0)
                {
                    float atkRed = Math.Min(0.77f, 0.07f * (float)atkDebuffCnt);
                    ctx.ModifiedDamage *= (1.0f - atkRed);
                }

                // 干扰降低对手远程伤害: 普通每层 -22%, SP2 每层 -30%
                int basicItf = env.CountBuffs(ap, "blaster_interference");
                int sp2Itf = env.CountBuffs(ap, "blaster_sp2_interference");
                if ((basicItf > 0 || sp2Itf > 0) && ctx.IsRanged)
                {
                    float rangedRed = Math.Min(0.95f, 0.22f * (float)basicItf + 0.30f * (float)sp2Itf);
                    ctx.ModifiedDamage *= (1.0f - rangedRed);
                }

                bool hasShield = env.HasBuff(tp, "blaster_block_shield");
                bool isEnergyAtk = !env.BotIsPhysicalRanged(ctx.AttackerBotId);
                if (env.GetSigLevel(tp) > 0 && hasShield && isEnergyAtk && ctx.IsRanged)
                {
                    // 仅对远程普通能量攻击拥有霸体 + 额外 20% 伤害减免
                    if (ctx.SpecialIndex == 0)
                    {
                        ctx.ModifiedDamage *= 0.80f;
                        env.SetUnstoppable(tp, 600);
                        env.ApplyBuff(tp, "blaster_sig_absorb_unstoppable", 0.6f);
                    }

                    // 仅在被能量攻击击中 (防御不算) 时 40% 概率回血 (SP 翻倍)
                    if (!ctx.IsBlocked && env.RandomFloat() < 0.40f)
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
                        env.Log("BLASTER_SIG: P" + tp + " Absorption Shield repaired on incoming energy hit");
                    }
                }
            }
        }
    }
}

using System;

namespace Tftf.Skills.Bots
{
    // 莽撞 (Wildrider / wildrider_gs_deluxe2016) — 飞虎队·斗士系
    // 核心机制：每7秒狂暴轮盘(6选1/觉醒6选2+50%翻倍时长) + SP1/SP2洗牌 + 重击不可阻挡/暴击驱散破甲/觉醒净化DOT + SP3冻结轮盘与3秒眩晕
    public sealed class WildriderSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "wildrider"; } }
        public override string DisplayNameZh { get { return "莽撞"; } }

        private const long RouletteCdMs = 7000L;
        private const int PoolSize = 6;

        private static readonly string[] RouletteIds = new string[]
        {
            "wildrider_roulette_melee",       // 0: 45% 近战增益, 7s
            "wildrider_roulette_ranged",      // 1: 140% 远程增益, 3s
            "wildrider_roulette_crit",        // 2: 40% 暴击几率, 7s
            "wildrider_roulette_lifesteal",   // 3: 15% 近战生命窃取, 7s
            "wildrider_roulette_power",       // 4: 100% 能量功率, 3s
            "wildrider_roulette_unstoppable", // 5: 不可阻挡, 3.5s
        };

        private static readonly float[] RouletteBaseDur = new float[]
        {
            7.0f, 3.0f, 7.0f, 7.0f, 3.0f, 3.5f
        };

        private static readonly string[] DotDebuffIds = new string[]
        {
            "dmg_burn", "burn", "incinerate",
            "dmg_bleed", "bleed",
            "dmg_shock", "shock",
            "poison", "acid", "dmg_dark_burn"
        };

        private readonly bool[] _active = new bool[2];
        private readonly bool[] _inited = new bool[2];
        private readonly long[] _cdStartMs = new long[2];
        private readonly bool[] _inSp3 = new bool[2];
        private readonly bool[] _sp3PendingDraw = new bool[2];
        private readonly bool[] _heavyActive = new bool[2];

        // SP3 期间冻结已激活轮盘增益的剩余时长（秒）
        private readonly float[,] _frozenRemSec = new float[2, PoolSize];
        private readonly long[,] _buffEndMs = new long[2, PoolSize];

        private bool HasAnyRouletteBuff(int p, ISkillBridge env)
        {
            for (int i = 0; i < PoolSize; i++)
                if (env.HasBuff(p, RouletteIds[i])) return true;
            return false;
        }

        private void ClearAllRouletteBuffs(int p, ISkillBridge env)
        {
            for (int i = 0; i < PoolSize; i++)
            {
                env.ConsumeBuff(p, RouletteIds[i], 99);
                _buffEndMs[p, i] = 0;
                _frozenRemSec[p, i] = 0f;
            }
        }

        private void StartRouletteCd(int p, long nowMs, ISkillBridge env)
        {
            _cdStartMs[p] = nowMs;
            env.ApplyBuff(p, "wildrider_roulette_cd", 7.0f);
        }

        private void TriggerRouletteDraw(int p, long nowMs, ISkillBridge env)
        {
            env.ConsumeBuff(p, "wildrider_roulette_cd", 99);
            _cdStartMs[p] = 0;
            ClearAllRouletteBuffs(p, env);

            bool awakened = env.GetSigLevel(p) > 0;
            int count = awakened ? 2 : 1;
            float durMult = (awakened && env.RandomFloat() < 0.50f) ? 2.0f : 1.0f;

            int first = (int)(env.RandomFloat() * PoolSize) % PoolSize;
            if (first < 0) first = 0;
            int second = -1;
            if (count == 2)
            {
                int step = 1 + ((int)(env.RandomFloat() * (PoolSize - 1)) % (PoolSize - 1));
                second = (first + step) % PoolSize;
            }

            ApplyRouletteSlot(p, first, RouletteBaseDur[first] * durMult, nowMs, env);
            if (second >= 0)
                ApplyRouletteSlot(p, second, RouletteBaseDur[second] * durMult, nowMs, env);

            env.Log("WILDRIDER_ROULETTE: P" + p + " drew [" + first + (second >= 0 ? "," + second : "") + "] durMult=" + durMult);
        }

        private void ApplyRouletteSlot(int p, int slot, float durSec, long nowMs, ISkillBridge env)
        {
            if (slot < 0 || slot >= PoolSize || durSec <= 0f) return;
            env.ApplyBuff(p, RouletteIds[slot], durSec);
            _buffEndMs[p, slot] = nowMs + (long)(durSec * 1000f);
            if (slot == 5)
                env.SetUnstoppable(p, (long)(durSec * 1000f));
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _active[playerIndex] = Matches(env.GetBotId(playerIndex));
            _inited[playerIndex] = false;
            _cdStartMs[playerIndex] = 0;
            _inSp3[playerIndex] = false;
            _sp3PendingDraw[playerIndex] = false;
            _heavyActive[playerIndex] = false;
            for (int i = 0; i < PoolSize; i++)
            {
                _frozenRemSec[playerIndex, i] = 0f;
                _buffEndMs[playerIndex, i] = 0;
            }

            if (_active[playerIndex])
            {
                env.ConsumeBuff(playerIndex, "wildrider_roulette_cd", 99);
                ClearAllRouletteBuffs(playerIndex, env);
                env.ConsumeBuff(playerIndex, "wildrider_heavy_unstoppable", 99);
                env.ConsumeBuff(playerIndex, "wildrider_hit_melee_buff", 99);
                env.ConsumeBuff(playerIndex, "wildrider_struck_armor", 99);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!_active[p]) continue;

                if (!_inited[p])
                {
                    _inited[p] = true;
                    StartRouletteCd(p, nowMs, env);
                    continue;
                }

                // 1. 正在 7 秒倒计时中（即使处于 SP3 期间也继续走表）
                if (_cdStartMs[p] > 0)
                {
                    if (nowMs >= _cdStartMs[p] && nowMs - _cdStartMs[p] >= RouletteCdMs)
                    {
                        if (_inSp3[p])
                        {
                            // SP3 期间抽中：先停止倒计时，等 SP3 结束再开始扣持续时间
                            env.ConsumeBuff(p, "wildrider_roulette_cd", 99);
                            _cdStartMs[p] = 0;
                            _sp3PendingDraw[p] = true;
                        }
                        else
                        {
                            TriggerRouletteDraw(p, nowMs, env);
                        }
                    }
                    continue;
                }

                // 2. SP3 期间冻结状态不重开倒计时
                if (_inSp3[p]) continue;

                // 3. 轮盘增益全部自然过期或被驱散后，重新启动 7 秒倒计时
                if (!HasAnyRouletteBuff(p, env))
                {
                    StartRouletteCd(p, nowMs, env);
                }
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            if (actionType == 4 || actionType == 0x100)
            {
                _heavyActive[playerIndex] = true;
                // 横冲直撞：重击全程不可阻挡
                env.SetUnstoppable(playerIndex, 1500);
                env.ApplyBuff(playerIndex, "wildrider_heavy_unstoppable", 1.5f);

                // 招牌：狂暴净化——发起重击动作时立即净化自身所有 DOT 伤害减益
                if (env.GetSigLevel(playerIndex) > 0)
                {
                    bool purified = false;
                    for (int i = 0; i < DotDebuffIds.Length; i++)
                    {
                        if (env.HasBuff(playerIndex, DotDebuffIds[i]))
                        {
                            env.ConsumeBuff(playerIndex, DotDebuffIds[i], 99);
                            purified = true;
                        }
                    }
                    if (purified)
                    {
                        env.ApplyBuff(playerIndex, "wildrider_sig_purify", 0.5f);
                        env.Log("WILDRIDER_SIG_PURIFY: P" + playerIndex + " purified DOTs on heavy start");
                    }
                }
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            if (ap >= 0 && ap <= 1 && _active[ap] && ctx.AttackLevel == 4)
            {
                _heavyActive[ap] = false;
                env.ConsumeBuff(ap, "wildrider_heavy_unstoppable", 99);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return;
            long nowMs = env.NowMs();

            if (spLevel == 3)
            {
                if (entered)
                {
                    _inSp3[playerIndex] = true;
                    _sp3PendingDraw[playerIndex] = false;
                    // 若身上已有激活中的轮盘增益，冻结剩余时间到 SP3 结束后恢复
                    for (int i = 0; i < PoolSize; i++)
                    {
                        if (env.HasBuff(playerIndex, RouletteIds[i]))
                        {
                            float rem = env.GetBuffDuration(playerIndex, RouletteIds[i]);
                            if (rem <= 0f && _buffEndMs[playerIndex, i] > nowMs)
                                rem = (float)(_buffEndMs[playerIndex, i] - nowMs) / 1000.0f;
                            _frozenRemSec[playerIndex, i] = Math.Max(0.2f, rem);
                            env.FreezeBuff(playerIndex, RouletteIds[i]);
                        }
                        else
                        {
                            _frozenRemSec[playerIndex, i] = 0f;
                        }
                    }
                }
                else
                {
                    _inSp3[playerIndex] = false;
                    if (_sp3PendingDraw[playerIndex])
                    {
                        _sp3PendingDraw[playerIndex] = false;
                        TriggerRouletteDraw(playerIndex, nowMs, env);
                    }
                    else
                    {
                        for (int i = 0; i < PoolSize; i++)
                        {
                            if (_frozenRemSec[playerIndex, i] > 0f)
                            {
                                float rem = _frozenRemSec[playerIndex, i];
                                _frozenRemSec[playerIndex, i] = 0f;
                                ApplyRouletteSlot(playerIndex, i, rem, nowMs, env);
                            }
                        }
                    }
                    // SP3 结束：100% 眩晕对手 3 秒
                    env.StunPlayer(1 - playerIndex, 3.0f);
                    env.Log("WILDRIDER_SP3_END: P" + playerIndex + " stunned opponent for 3.0s");
                }
            }
            else if (!entered && (spLevel == 1 || spLevel == 2))
            {
                // SP1 / SP2 结束后（无论是否命中），立即触发 1 次狂暴轮盘抽取并替换已有轮盘增益
                TriggerRouletteDraw(playerIndex, nowMs, env);
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1 || !_active[attackerIndex]) return false;
            bool changed = false;
            if (atkLevel == 4)
            {
                bonus += 0.40f; // 横冲直撞：重击 +40% 暴击几率
                changed = true;
            }
            if (env.HasBuff(attackerIndex, "wildrider_roulette_crit"))
            {
                bonus += 0.40f; // 轮盘：40% 暴击几率
                changed = true;
            }
            return changed;
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !_active[playerIndex]) return false;
            if (env.HasBuff(playerIndex, "wildrider_roulette_power"))
            {
                mult *= 2.0f; // 轮盘：+100% 能量功率
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1) return;

            // 莽撞受击：20% 概率获得 25% 护甲增益（8秒，生效期间不可重复触发）
            if (_active[tp])
            {
                if (!env.HasBuff(tp, "wildrider_struck_armor") && env.RandomFloat() < 0.20f)
                {
                    env.ApplyBuff(tp, "wildrider_struck_armor", 8.0f);
                    env.Log("WILDRIDER_ARMOR: P" + tp + " gained 25% armor buff (8s)");
                }
            }

            if (!_active[ap]) return;

            // 1. 伤害倍率（近战增益双池独立叠加 / 远程增益）
            if (!ctx.IsRanged)
            {
                float meleeBonus = 0f;
                if (env.HasBuff(ap, "wildrider_roulette_melee")) meleeBonus += 0.45f;
                if (env.HasBuff(ap, "wildrider_hit_melee_buff")) meleeBonus += 0.35f;
                if (meleeBonus > 0f)
                    ctx.ModifiedDamage *= (1.0f + meleeBonus);

                // 轮盘：15% 近战生命窃取
                if (env.HasBuff(ap, "wildrider_roulette_lifesteal") && ctx.ModifiedDamage > 0f &&
                    !env.HasBuff(ap, "heal_block") && !env.HasBuff(ap, "solus_rune_eternal_night"))
                {
                    env.Heal(ap, ctx.ModifiedDamage * 0.15f);
                }
            }
            else
            {
                if (env.HasBuff(ap, "wildrider_roulette_ranged"))
                    ctx.ModifiedDamage *= 2.40f;
            }

            if (ctx.IsBlocked) return;

            // 2. 所有攻击命中：20% 概率获得 1 层 35% 近战增益（6秒，最大1层可刷新，与轮盘独立）
            if (env.RandomFloat() < 0.20f)
            {
                env.ConsumeBuff(ap, "wildrider_hit_melee_buff", 99);
                env.ApplyBuff(ap, "wildrider_hit_melee_buff", 6.0f);
            }

            // 3. 横冲直撞：重击暴击 100% 驱散对手 1 个增益 + 20% 破甲（8秒，可叠加）
            if (ctx.IsHeavy && ctx.IsCrit)
            {
                string removed;
                env.DispelRandomBuffByMask(tp, DispelMask.All, out removed);
                env.ApplyBuff(tp, "wildrider_heavy_armor_break", 8.0f);
                env.Log("WILDRIDER_HEAVY_CRIT: P" + ap + " dispelled buff (" + removed + ") & applied 20% armor break on P" + tp);
            }
        }
    }
}

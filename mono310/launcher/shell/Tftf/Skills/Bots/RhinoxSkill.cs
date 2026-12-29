using System;

namespace Tftf.Skills.Bots
{
    // 犀牛 (Rhinox / rhinox_gs_voyager2014) — ported 1:1 from skill_rhinox.c
    public sealed class RhinoxSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "rhinox_gs_voyager2014"; } }
        public override string DisplayNameZh { get { return "犀牛"; } }

        private readonly int[] _shields = new int[2];
        private readonly bool[] _shieldsInited = new bool[2];
        private readonly bool[] _recharging = new bool[2];
        private readonly long[] _rechargeEndMs = new long[2];
        private readonly long[] _lastPowerLockMs = new long[2];
        private readonly long[] _lastDotScaleMs = new long[2];
        private readonly int[] _sp1BleedsApplied = new int[2];
        private readonly int[] _sp1DispelMask = new int[2];

        private static readonly string[] RangedPats = new string[] { "ranged_dmg", "ranged_boost", "ranged_buff", "ranged_damage" };
        private static readonly string[] SpPats = new string[] { "special_dmg", "special_damage", "sp_dmg", "special_boost" };

        private static bool IsTargetBleeding(int tp, ISkillBridge env)
        {
            return env.HasBuff(tp, "bleed") ||
                   env.HasBuff(tp, "dmg_bleed") ||
                   env.HasBuff(tp, "rhinox_ranged_bleed") ||
                   env.HasBuff(tp, "rhinox_sp1_nullify_bleed") ||
                   env.HasBuff(tp, "rhinox_sp2_bleed") ||
                   env.HasBuff(tp, "rhinox_sp3_bleed");
        }

        private void GrantFullShields(int p, ISkillBridge env)
        {
            _shields[p] = 6;
            _recharging[p] = false;
            _rechargeEndMs[p] = 0;
            env.ConsumeBuff(p, "rhinox_shield_recharge", 99);
            env.ConsumeBuff(p, "rhinox_shield_buff", 99);
            for (int i = 0; i < 6; i++)
                env.ApplyBuff(p, "rhinox_shield_buff");
            env.Overlay(string.Format("[{0}] 护盾就绪！(6/6层)", p == 0 ? "犀牛" : "敌方犀牛"));
            env.Log("RHINOX_SHIELD_READY: P" + p + " granted 6 shields");
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _shields[playerIndex] = 0;
            _shieldsInited[playerIndex] = false;
            _recharging[playerIndex] = false;
            _rechargeEndMs[playerIndex] = 0;
            _lastPowerLockMs[playerIndex] = 0;
            _lastDotScaleMs[playerIndex] = 0;
            _sp1BleedsApplied[playerIndex] = 0;
            _sp1DispelMask[playerIndex] = 0;
            if (env != null)
            {
                env.ConsumeBuff(playerIndex, "rhinox_shield_buff", 99);
                env.ConsumeBuff(playerIndex, "rhinox_shield_recharge", 99);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (!_shieldsInited[p])
                {
                    _shieldsInited[p] = true;
                    GrantFullShields(p, env);
                }

                if (_recharging[p] && nowMs >= _rechargeEndMs[p])
                    GrantFullShields(p, env);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered && spLevel == 1)
            {
                _sp1BleedsApplied[playerIndex] = 0;
                _sp1DispelMask[playerIndex] = 0;
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            long nowMs = env.NowMs();

            // 1. 犀牛作为攻击方
            if (ctx.AttackerIndex >= 0 && ctx.AttackerIndex < 2 &&
                ctx.TargetIndex >= 0 && ctx.TargetIndex < 2 &&
                Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                // a) 基本近战攻击对流血目标 +20% 伤害
                if (!ctx.IsRanged && ctx.SpecialIndex == 0 && IsTargetBleeding(tp, env))
                {
                    float oldDmg = ctx.ModifiedDamage;
                    ctx.ModifiedDamage *= 1.20f;
                    env.Log(string.Format("RHINOX_BLEED_BOOST: P{0} melee vs bleeding P{1}: {2:0.0} -> {3:0.0}",
                        ap, tp, oldDmg, ctx.ModifiedDamage));
                }

                // b) 重击命中：4秒能量锁定 + 扣除12%最大能量 (16秒内再次触发降频为30%)
                if (ctx.IsHeavy && !ctx.IsBlocked)
                {
                    float lockChance = (_lastPowerLockMs[ap] == 0 ||
                                        nowMs >= _lastPowerLockMs[ap] + 16000L) ? 1.0f : 0.30f;
                    if (env.RandomFloat() < lockChance)
                    {
                        _lastPowerLockMs[ap] = nowMs;
                        env.AddMana(tp, -0.36f); // 12% max mana
                        env.ApplyBuff(tp, "rhinox_heavy_power_lock", 4.0f);
                        env.SetPowerLock(tp, 4000L);
                        env.Overlay(string.Format("[{0}] 重击能量锁定4秒并扣除12%能量！",
                            ap == 0 ? "犀牛" : "敌方犀牛"));
                        env.Log(string.Format("RHINOX_POWER_LOCK: P{0} locked P{1} 4.0s & drained 0.36 mana (chance={2:0}%)",
                            ap, tp, lockChance * 100.0f));
                    }
                }

                // b2) SP1 命中驱散目标武器系统增益（近战/远程/特殊伤害各最多 1 层），每驱散 1 个施加 1 层 14s 120% ATK 流血
                if (ctx.SpecialIndex == 1 && !ctx.IsBlocked)
                {
                    int addedThisHit = 0;
                    if ((_sp1DispelMask[ap] & 1) == 0)
                    {
                        string removedId;
                        if (env.DispelRandomBuffByCategory(tp, true, false, out removedId))
                        {
                            _sp1DispelMask[ap] |= 1;
                            addedThisHit++;
                        }
                    }
                    if ((_sp1DispelMask[ap] & 2) == 0)
                    {
                        for (int i = 0; i < RangedPats.Length; i++)
                        {
                            if (env.HasBuff(tp, RangedPats[i]))
                            {
                                env.ConsumeBuff(tp, RangedPats[i], 1);
                                _sp1DispelMask[ap] |= 2;
                                addedThisHit++;
                                break;
                            }
                        }
                    }
                    if ((_sp1DispelMask[ap] & 4) == 0)
                    {
                        for (int i = 0; i < SpPats.Length; i++)
                        {
                            if (env.HasBuff(tp, SpPats[i]))
                            {
                                env.ConsumeBuff(tp, SpPats[i], 1);
                                _sp1DispelMask[ap] |= 4;
                                addedThisHit++;
                                break;
                            }
                        }
                    }
                    for (int k = 0; k < addedThisHit; k++)
                    {
                        _sp1BleedsApplied[ap]++;
                        env.ApplyBuff(tp, "rhinox_sp1_nullify_bleed", 14.0f);
                        env.Log(string.Format("RHINOX_NULLIFY_BLEED: P{0} dispelled buff -> applied stack {1} on P{2}",
                            ap, _sp1BleedsApplied[ap], tp));
                    }
                }

                // c) SP3 高血量增伤 (>90%: +55%, >75%: +25%, >50%: +10%) + 最后一击 30% 流血
                if (ctx.SpecialIndex == 3 && !ctx.IsBlocked)
                {
                    float hpRatio = env.GetHpRatio(tp);
                    if (hpRatio > 0.90f)
                        ctx.ModifiedDamage *= 1.55f;
                    else if (hpRatio > 0.75f)
                        ctx.ModifiedDamage *= 1.25f;
                    else if (hpRatio > 0.50f)
                        ctx.ModifiedDamage *= 1.10f;

                    if (ctx.IsLastHit && env.RandomFloat() < 0.30f)
                    {
                        env.ApplyBuff(tp, "rhinox_sp3_bleed", 12.0f);
                        env.Overlay(string.Format("[{0}] SP3 末日机枪流血！(30%触发, 12s)",
                            ap == 0 ? "犀牛" : "敌方犀牛"));
                        env.Log("RHINOX_SP3_BLEED: applied rhinox_sp3_bleed to P" + tp);
                    }
                }
            }

            // 2. 犀牛作为受击/防御方：被动护盾上限 + 觉醒超频震击 + 近战消耗护盾
            if (ctx.TargetIndex >= 0 && ctx.TargetIndex < 2 &&
                ctx.AttackerIndex >= 0 && ctx.AttackerIndex < 2 &&
                Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                int ap = ctx.AttackerIndex;

                if (!_shieldsInited[tp])
                {
                    _shieldsInited[tp] = true;
                    GrantFullShields(tp, env);
                }

                if (_shields[tp] > 0)
                {
                    float oppAtk = env.GetAttack(ap);
                    if (oppAtk > 0.0f)
                    {
                        bool awakened = env.GetSigLevel(tp) > 0;
                        float cap = oppAtk * (awakened ? 0.60f : 0.80f); // 未觉醒被动上限 80%，觉醒超频收紧至 60% 并反制震击
                        if (awakened && !ctx.IsBlocked && ctx.ModifiedDamage > cap)
                        {
                            env.ApplyBuff(ap, "rhinox_overclock_shock", 4.0f);
                            env.Overlay(string.Format("[{0}] 超频反制！受创超60%施加4秒震击！",
                                tp == 0 ? "犀牛" : "敌方犀牛"));
                            env.Log(string.Format("RHINOX_OVERCLOCK: P{0} hit ({1:0.0} > {2:0.0} cap), shocked P{3}",
                                tp, ctx.ModifiedDamage, cap, ap));
                        }
                        if (ctx.ModifiedDamage > cap)
                            ctx.ModifiedDamage = cap;
                    }

                    // 被近战攻击命中或防御近战攻击消耗 1 个护盾
                    if (!ctx.IsRanged)
                    {
                        _shields[tp]--;
                        env.ConsumeBuff(tp, "rhinox_shield_buff", 1);
                        env.Log("RHINOX_SHIELD_CONSUME: P" + tp + " melee hit/block, remaining=" + _shields[tp]);
                        if (_shields[tp] <= 0)
                        {
                            _shields[tp] = 0;
                            _recharging[tp] = true;
                            _rechargeEndMs[tp] = nowMs + 8000L;
                            env.ApplyBuff(tp, "rhinox_shield_recharge", 8.0f);
                            env.Overlay(string.Format("[{0}] 护盾耗尽！进入8秒充能...",
                                tp == 0 ? "犀牛" : "敌方犀牛"));
                            env.Log("RHINOX_SHIELD_RECHARGE: P" + tp + " shields depleted -> 8s recharge");
                        }
                    }
                }
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId) || env == null) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;
            if (_shields[targetPlayerIndex] <= 0) return;

            // 护盾起效状态下，燃烧与震击 DOT 伤害强度减少 35%
            bool isBurnOrShock =
                modId.IndexOf("burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("shock", StringComparison.OrdinalIgnoreCase) >= 0;

            if (isBurnOrShock)
            {
                long nowMs = env.NowMs();
                if (nowMs >= _lastDotScaleMs[targetPlayerIndex] + 150L)
                {
                    _lastDotScaleMs[targetPlayerIndex] = nowMs;
                    env.ModifyActiveDots(targetPlayerIndex, 0.65f, 1.0f);
                    env.Log("RHINOX_SHIELD_DOT_RESIST: P" + targetPlayerIndex + " reduced Burn/Shock DOT potency by 35%");
                }
            }
        }
    }
}

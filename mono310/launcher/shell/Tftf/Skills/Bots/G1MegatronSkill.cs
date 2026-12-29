using System;

namespace Tftf.Skills.Bots
{
    // G1 威震天 (Megatron Leader 2015 / megatron_gs_leader2015)
    public sealed class G1MegatronSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "megatron_gs"; } }
        public override string DisplayNameZh { get { return "G1威震天"; } }

        private readonly bool[] _active = new bool[2];
        private readonly int[] _fusionCharges = new int[2];
        private readonly long[] _lastChargeMs = new long[2];
        private readonly bool[] _fusionOverload = new bool[2];
        private readonly bool[] _kdPending = new bool[2];
        private readonly long[] _kdPendingMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _active[playerIndex] = true;
            _fusionCharges[playerIndex] = 0;
            _lastChargeMs[playerIndex] = 0;
            _fusionOverload[playerIndex] = false;
            _kdPending[playerIndex] = false;
            _kdPendingMs[playerIndex] = 0;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                // 被击倒起身 1200ms 后判定不可阻挡: 概率 = 损失生命比例 * 0.70
                if (_kdPending[p] && nowMs >= _kdPendingMs[p] + 1200)
                {
                    _kdPending[p] = false;
                    _kdPendingMs[p] = 0;
                    if (!env.IsUnstoppable(p))
                    {
                        float lost = 1.0f - env.GetHpRatio(p);
                        if (lost < 0f) lost = 0f;
                        if (lost > 1f) lost = 1f;
                        float chance = lost * 0.70f;
                        if (chance > 0f && env.RandomFloat() < chance)
                        {
                            env.SetUnstoppable(p, 3000);
                            env.ApplyBuff(p, "megatron_knockdown_unstoppable", 3.0f);
                            env.Overlay(string.Format("[{0}] 被击倒起身！触发不可阻挡 (3秒)", p == 0 ? "威震天" : "敌方威震天"));
                            env.Log(string.Format("MEGATRON_KD_UNSTOPPABLE: P{0} chance={1:F1}% -> 3s", p, chance * 100f));
                        }
                    }
                }

                if (!_active[p] || _fusionOverload[p]) continue;

                int curCharges = env.CountBuffs(p, "megatron_fusion_cannon");
                _fusionCharges[p] = curCharges;

                if (curCharges < 3)
                {
                    if (_lastChargeMs[p] == 0)
                    {
                        _lastChargeMs[p] = nowMs;
                        if (!env.HasBuff(p, "megatron_fusion_cd"))
                            env.ApplyBuff(p, "megatron_fusion_cd", 6.0f);
                    }
                    else if (nowMs >= _lastChargeMs[p] && (nowMs - _lastChargeMs[p] >= 6000))
                    {
                        env.ConsumeBuff(p, "megatron_fusion_cd", 1);
                        env.ApplyBuff(p, "megatron_fusion_cannon", -1.0f);
                        curCharges = env.CountBuffs(p, "megatron_fusion_cannon");
                        _fusionCharges[p] = curCharges;
                        env.Overlay(string.Format("[{0}] 融合炮充能完成 ({1}/3)", p == 0 ? "威震天" : "敌方威震天", curCharges));
                        env.Log(string.Format("MEGATRON: P{0} gained Fusion Cannon stack {1}/3", p, curCharges));

                        if (curCharges < 3)
                        {
                            // Clear _lastChargeMs so the next simulation tick re-applies megatron_fusion_cd cleanly
                            _lastChargeMs[p] = 0;
                        }
                        else
                        {
                            _lastChargeMs[p] = 0;
                        }
                    }
                }
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;

            if (modId == "megatron_fusion_cd")
            {
                _active[targetPlayerIndex] = true;
                if (_lastChargeMs[targetPlayerIndex] == 0)
                    _lastChargeMs[targetPlayerIndex] = env.NowMs();
            }
            else if (modId == "megatron_fusion_cannon")
            {
                _active[targetPlayerIndex] = true;
                _fusionCharges[targetPlayerIndex] = env.CountBuffs(targetPlayerIndex, "megatron_fusion_cannon");
            }
            else if (modId == "megatron_fusion_overload")
            {
                _active[targetPlayerIndex] = true;
                _fusionOverload[targetPlayerIndex] = true;
                _lastChargeMs[targetPlayerIndex] = 0;
            }
        }

        public override bool OnProjectileSpeed(int playerIndex, bool isHeavy, ref float speedMult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return false;
            int live = env.CountBuffs(playerIndex, "megatron_fusion_cannon");
            if (isHeavy && (_fusionOverload[playerIndex] || live > 0))
            {
                speedMult = 1.50f;
                return true;
            }
            return false;
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (ctx.ModifierId == "megatron_fusion_cd")
            {
                rollResult = true;
                return true;
            }
            if (ctx.ModifierId == "megatron_fusion_cannon" ||
                ctx.ModifierId == "megatron_debuff_fusion" ||
                ctx.ModifierId == "megatron_fusion_overload" ||
                ctx.ModifierId == "megatron_melee_refresh" ||
                ctx.ModifierId == "megatron_no_mercy_steal" ||
                ctx.ModifierId == "megatron_knockdown_unstoppable")
            {
                rollResult = false;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            if ((ctx.HitFlags & (HitResultFlagBits.Missed | HitResultFlagBits.Avoided | HitResultFlagBits.Evaded)) != 0)
                return;

            long nowMs = env.NowMs();
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 显式 C# 结算 SP2 攻击减益 (-44%/层)
            if (ap >= 0 && ap < 2)
            {
                int atkDebuffStacks = env.CountBuffs(ap, "megatron_sp2_atk_debuff");
                if (atkDebuffStacks > 0)
                {
                    float mult = 1.0f - 0.44f * (float)atkDebuffStacks;
                    if (mult < 0.05f) mult = 0.05f;
                    ctx.ModifiedDamage *= mult;
                }
            }

            // 1. 威震天作为受击方：记录击倒
            if (Matches(ctx.TargetBotId) && !ctx.IsBlocked && tp >= 0 && tp < 2)
            {
                int spIn = ctx.SpecialIndex;
                if (spIn == 0)
                {
                    if (ctx.ActionType == 16) spIn = 1;
                    else if (ctx.ActionType == 32) spIn = 2;
                    else if (ctx.ActionType == 64) spIn = 3;
                }
                bool isKd = ctx.IsLastHit && (ctx.IsHeavy || spIn > 0);
                if (isKd && (spIn == 3 || !env.IsUnstoppable(tp)))
                {
                    _kdPending[tp] = true;
                    _kdPendingMs[tp] = nowMs;
                }
            }

            // 2. 威震天作为攻击方
            if (!Matches(ctx.AttackerBotId) || ap < 0 || ap > 1 || tp < 0 || tp > 1) return;

            int sp = ctx.SpecialIndex;
            if (sp == 0)
            {
                if (ctx.ActionType == 16) sp = 1;
                else if (ctx.ActionType == 32) sp = 2;
                else if (ctx.ActionType == 64) sp = 3;
            }

            // 觉醒技【毫不留情】：对手有融合(永久)减益时，近战(含被防) 60% 随机偷走 1 层增益持续 5s
            if (sp == 0 && !ctx.IsRanged && env.GetSigLevel(ap) > 0 && env.HasFusedDebuff(tp))
            {
                if (env.RandomFloat() < 0.60f)
                {
                    string stolen;
                    if (env.StealRandomBuff(ap, tp, 5.0f, out stolen))
                    {
                        env.ApplyBuff(ap, "megatron_no_mercy_steal", 1.5f);
                        env.Overlay(string.Format("[{0}] 毫不留情！窃取 [{1}] (5秒)", ap == 0 ? "威震天" : "敌方威震天", stolen));
                    }
                }
            }

            if (ctx.IsBlocked) return;

            // 被动【近战刷新】：M2 击中刷新对手全部带倒计时减益
            bool isM2 = (sp == 0 && !ctx.IsRanged && ctx.ActionType == 2 &&
                         (env.GetComboMediumIndex(ap) >= 2 || ctx.HitIndex == 1 ||
                          (env.GetComboMediumIndex(ap) >= 1 && env.NowMs() - env.GetLastDashMs(ap) <= 1500)));
            if (isM2)
            {
                int refreshed = env.RefreshTargetDebuffs(tp);
                if (refreshed > 0)
                {
                    env.ApplyBuff(ap, "megatron_melee_refresh", 1.2f);
                    env.Overlay(string.Format("[{0}] 近战刷新！重置对手全部减益倒计时！", ap == 0 ? "威震天" : "敌方威震天"));
                }
            }

            // 被动【融合炮 + 减益融合】：重击命中伤害 +30%，消耗 1 层(过载不耗)，固化对方限时减益为永久
            if (sp == 0 && ctx.IsHeavy)
            {
                int liveCharges = env.CountBuffs(ap, "megatron_fusion_cannon");
                bool hasFusion = _fusionOverload[ap] || liveCharges > 0;
                _fusionCharges[ap] = liveCharges;

                if (hasFusion)
                {
                    ctx.ModifiedDamage *= 1.30f;
                    if (!_fusionOverload[ap])
                    {
                        env.ConsumeBuff(ap, "megatron_fusion_cannon", 1);
                        _fusionCharges[ap] = env.CountBuffs(ap, "megatron_fusion_cannon");
                        if (_fusionCharges[ap] < 3 && _lastChargeMs[ap] == 0)
                        {
                            _lastChargeMs[ap] = nowMs;
                            env.ApplyBuff(ap, "megatron_fusion_cd", 6.0f);
                        }
                    }

                    int fused = env.FuseTargetDebuffs(tp);
                    if (fused > 0)
                    {
                        env.ApplyBuff(ap, "megatron_debuff_fusion", 1.5f);
                        env.Overlay(string.Format("[{0}] 减益融合！固化对手 {1} 个减益为永久！", ap == 0 ? "威震天" : "敌方威震天", fused));
                    }
                }
            }

            // SP1 / SP2 / SP3 末击
            if (sp > 0 && ctx.IsLastHit)
            {
                if (sp == 1)
                {
                    env.DispelAllArmorBuffs(tp);
                    env.ApplyBuff(tp, "megatron_sp1_armor_break", 10.0f);
                    env.Overlay(string.Format("[{0}] SP1 粉碎重击！移除护甲并施加 38% 破甲 (10秒)", ap == 0 ? "威震天" : "敌方威震天"));
                }
                else if (sp == 2)
                {
                    env.ApplyBuff(tp, "megatron_sp2_atk_debuff", 10.0f);
                    env.Overlay(string.Format("[{0}] SP2 毁灭光束！施加 44% 攻击减益 (10秒)", ap == 0 ? "威震天" : "敌方威震天"));
                }
                else if (sp == 3)
                {
                    env.ApplyBuff(tp, "megatron_sp3_shock", 20.0f);
                    if (!_fusionOverload[ap])
                    {
                        _fusionOverload[ap] = true;
                        _fusionCharges[ap] = 0;
                        _lastChargeMs[ap] = 0;
                        env.ConsumeBuff(ap, "megatron_fusion_cd", 99);
                        env.ConsumeBuff(ap, "megatron_fusion_cannon", 99);
                        env.ApplyBuff(ap, "megatron_fusion_overload", -1.0f);
                        env.Overlay(string.Format("[{0}] 融合炮过载！本局无限全功率重击，不消耗层数！", ap == 0 ? "威震天" : "敌方威震天"));
                    }
                }
            }
        }
    }
}

using System;

namespace Tftf.Skills.Bots
{
    // 亡灵天尊 (Necrotronus / necrotronus_gs_kabam) — ported 1:1 from skill_necrotronus.c
    public sealed class NecrotronusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "necrotronus_gs_kabam"; } }
        public override string DisplayNameZh { get { return "亡灵天尊"; } }

        private readonly bool[] _spConsumedThisAttack = new bool[2];
        private readonly int[] _charges = new int[2];
        private readonly bool[] _powerDebuffActive = new bool[2];
        private readonly bool[] _syncingCharges = new bool[2];

        private static int GetMaxCharges(int p, ISkillBridge env)
        {
            return env.GetSigLevel(p) > 0 ? 40 : 20;
        }

        private void UpdateOverwhelmingState(int ap, ISkillBridge env)
        {
            if (ap < 0 || ap >= 2) return;
            int charges = _charges[ap];
            bool hasOverwhelming = env.HasBuff(ap, "necrotronus_overwhelming_power");
            bool hasOutrage = env.HasBuff(ap, "necrotronus_signature_outrage");
            bool awakened = env.GetSigLevel(ap) > 0;

            if (charges >= 20)
            {
                if (!hasOverwhelming)
                {
                    env.ApplyBuff(ap, "necrotronus_overwhelming_power", -1.0f);
                    env.Overlay(string.Format("[{0}] 势不可挡！进入势不可挡的力量模式！",
                        ap == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                    env.Log(string.Format("NECROTRONUS_OVERWHELMING_ENTER: P{0} reached {1} charges, entered Overwhelming Power",
                        ap, charges));
                }
                if (awakened)
                {
                    if (!hasOutrage)
                    {
                        env.ApplyBuff(ap, "necrotronus_signature_outrage", -1.0f);
                        env.Log(string.Format("NECROTRONUS_OUTRAGE: P{0} Overwhelming active -> +80.3% Crit Damage", ap));
                    }
                }
                else if (hasOutrage)
                {
                    env.ConsumeBuff(ap, "necrotronus_signature_outrage", 99);
                }
            }
            else
            {
                if (hasOverwhelming)
                {
                    env.ConsumeBuff(ap, "necrotronus_overwhelming_power", 99);
                    env.Overlay(string.Format("[{0}] 势不可挡的力量模式已解除",
                        ap == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                    env.Log(string.Format("NECROTRONUS_OVERWHELMING_EXIT: P{0} charges dropped to {1}, exited Overwhelming Power",
                        ap, charges));
                }
                if (hasOutrage)
                {
                    env.ConsumeBuff(ap, "necrotronus_signature_outrage", 99);
                }
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _spConsumedThisAttack[playerIndex] = false;
                _charges[playerIndex] = 0;
                _powerDebuffActive[playerIndex] = false;
                _syncingCharges[playerIndex] = false;
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (string.IsNullOrEmpty(modId) || targetPlayerIndex < 0 || targetPlayerIndex >= 2) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;
            if (_syncingCharges[targetPlayerIndex]) return;

            if (modId.IndexOf("necrotronus_titan_charge", StringComparison.Ordinal) >= 0)
            {
                int maxC = GetMaxCharges(targetPlayerIndex, env);
                int realC = env.CountBuffs(targetPlayerIndex, "necrotronus_titan_charge");
                if (realC > maxC) realC = maxC;
                if (realC > _charges[targetPlayerIndex])
                {
                    _charges[targetPlayerIndex] = realC;
                }
                UpdateOverwhelmingState(targetPlayerIndex, env);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (entered)
            {
                _spConsumedThisAttack[playerIndex] = false;
            }
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (!entered || opponentIndex < 0 || opponentIndex >= 2 || spLevel < 1 || spLevel > 3) return;
            int opp = 1 - opponentIndex;
            if (!Matches(env.GetBotId(opp))) return;

            float roll = env.RandomFloat();
            if (roll < 0.30f)
            {
                env.SetUnstoppable(opp, 950L);
                env.ApplyBuff(opp, "necrotronus_unstoppable", 0.95f);
                env.Overlay(string.Format("[{0}] 预判霸体！获得0.95秒不可阻挡！",
                    opp == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                env.Log(string.Format("NECROTRONUS_UNSTOPPABLE: Necrotronus P{0} gained 0.95s unstoppable against P{1} SP{2} (roll={3:F1}%)",
                    opp, opponentIndex, spLevel, roll * 100.0f));
            }
            else
            {
                env.Log(string.Format("NECROTRONUS_UNSTOPPABLE_FAIL: Opponent P{0} SP{1}, Necrotronus P{2} roll={3:F2} >= 0.30",
                    opponentIndex, spLevel, opp, roll));
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            _spConsumedThisAttack[playerIndex] = false;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            if (atkLevel == 4 || env.IsHeavyAttacking(attackerIndex))
            {
                int maxC = GetMaxCharges(attackerIndex, env);
                int ch = _charges[attackerIndex];
                int realC = env.CountBuffs(attackerIndex, "necrotronus_titan_charge");
                if (realC > ch) ch = realC;
                if (ch > maxC) ch = maxC;
                if (ch > 0)
                {
                    bonus += 0.01f * (float)ch;
                    return true;
                }
            }
            return false;
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || ctx == null) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            // 近战攻击降低对手 20% 规避几率 (无图标)
            if (!ctx.IsRanged && env.RandomFloat() < 0.20f)
            {
                env.Log(string.Format("NECROTRONUS_ANTI_EVADE: P{0} melee suppressed P{1} evade (20% reduction)",
                    attackerIndex, ctx.PlayerIndex));
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

            // 1. 亡灵天尊作为受击方：势不可挡模式下自身受到的近战伤害放大 30% (含 SP 近战段，排除远程)
            if (Matches(ctx.TargetBotId))
            {
                if (!ctx.IsRanged && env.HasBuff(tp, "necrotronus_overwhelming_power"))
                {
                    float oldDmg = ctx.ModifiedDamage;
                    ctx.ModifiedDamage *= 1.30f;
                    env.Log(string.Format("NECROTRONUS_MELEE_VULN: P{0} Overwhelming active -> melee dmg {1:F1} -> {2:F1} (+30%)",
                        tp, oldDmg, ctx.ModifiedDamage));
                }
            }

            // 2. 亡灵天尊作为攻击方
            if (Matches(ctx.AttackerBotId))
            {
                // 同步外部注入的充能数
                int maxC = GetMaxCharges(ap, env);
                int realC = env.CountBuffs(ap, "necrotronus_titan_charge");
                if (realC > maxC) realC = maxC;
                if (realC > _charges[ap]) _charges[ap] = realC;

                // 显式乘算 attack_buff（泰坦充能：每层 +1.5% 攻击力，上限 40 层）
                if (_charges[ap] > 0)
                {
                    ctx.ModifiedDamage *= (1.0f + 0.015f * (float)_charges[ap]);
                }

                // 势不可挡模式下：未格挡命中 100% 施加 6 秒 25% ATK 流血 (不叠加，刷新倒计时)
                if (!ctx.IsBlocked && env.HasBuff(ap, "necrotronus_overwhelming_power"))
                {
                    if (env.HasBuff(tp, "necrotronus_overwhelming_bleed"))
                    {
                        env.ConsumeBuff(tp, "necrotronus_overwhelming_bleed", 1);
                    }
                    env.ApplyBuff(tp, "necrotronus_overwhelming_bleed", 6.0f);
                    env.Overlay(string.Format("[{0}] 势不可挡！攻击刷新持续流血！",
                        ap == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                    env.Log(string.Format("NECROTRONUS_OVERWHELMING_BLEED: P{0} applied/refreshed 6s bleed on P{1}", ap, tp));
                }

                // SP 技能命中消耗充能（未命中不扣；每个 SP 仅消耗 1 次）
                if (ctx.SpecialIndex > 0 && !ctx.IsBlocked && !_spConsumedThisAttack[ap])
                {
                    _spConsumedThisAttack[ap] = true;

                    if (ctx.SpecialIndex == 1)
                    {
                        int cost = 10;
                        _charges[ap] -= cost;
                        if (_charges[ap] < 0) _charges[ap] = 0;
                        env.ConsumeBuff(ap, "necrotronus_titan_charge", cost);
                        UpdateOverwhelmingState(ap, env);
                        if (env.RandomFloat() < 0.60f)
                        {
                            env.ApplyBuff(ap, "necrotronus_sp1_power_rate", 6.0f);
                            env.Overlay(string.Format("[{0}] 跌倒并再次崛起！能量功率提升30%！",
                                ap == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                            env.Log(string.Format("NECROTRONUS_SP1_POWER: P{0} consumed 10 charges, gained 30% power rate (6s)", ap));
                        }
                    }
                    else if (ctx.SpecialIndex == 2)
                    {
                        int cost = 15;
                        _charges[ap] -= cost;
                        if (_charges[ap] < 0) _charges[ap] = 0;
                        env.ConsumeBuff(ap, "necrotronus_titan_charge", cost);
                        UpdateOverwhelmingState(ap, env);
                        if (env.RandomFloat() < 0.65f)
                        {
                            env.ApplyBuff(ap, "necrotronus_sp2_crit_buff", 12.0f);
                            env.Overlay(string.Format("[{0}] 暴击专精！暴击率提升20%！",
                                ap == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                            env.Log(string.Format("NECROTRONUS_SP2_CRIT: P{0} consumed 15 charges, gained 20% crit rate (12s)", ap));
                        }
                    }
                    else if (ctx.SpecialIndex == 3)
                    {
                        int cost = 20;
                        _charges[ap] -= cost;
                        if (_charges[ap] < 0) _charges[ap] = 0;
                        env.ConsumeBuff(ap, "necrotronus_titan_charge", cost);
                        UpdateOverwhelmingState(ap, env);
                        if (env.RandomFloat() < 0.85f)
                        {
                            env.ApplyBuff(tp, "necrotronus_sp3_bleed", 7.0f);
                            env.Overlay(string.Format("[{0}] 终极流血！造成40% ATK流血伤害！",
                                ap == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                            env.Log(string.Format("NECROTRONUS_SP3_BLEED: P{0} consumed 20 charges, inflicted 7s bleed on P{1}", ap, tp));
                        }
                    }
                }

                // 普攻/重击/远程命中获取 1 层泰坦充能 (未觉醒上限 20 层，觉醒上限 40 层)
                if (ctx.SpecialIndex == 0 && !ctx.IsBlocked)
                {
                    if (_charges[ap] < maxC)
                    {
                        _charges[ap]++;
                        _syncingCharges[ap] = true;
                        env.ApplyBuff(ap, "necrotronus_titan_charge", -1.0f);
                        _syncingCharges[ap] = false;
                        env.Log(string.Format("NECROTRONUS_CHARGE: P{0} gained 1 Titan Charge (total: {1}/{2})",
                            ap, _charges[ap], maxC));
                    }
                    UpdateOverwhelmingState(ap, env);
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                int maxC = GetMaxCharges(p, env);
                int realC = env.CountBuffs(p, "necrotronus_titan_charge");
                if (realC > maxC) realC = maxC;
                if (realC != _charges[p])
                {
                    _charges[p] = realC;
                    UpdateOverwhelmingState(p, env);
                }

                // 对手能量高于我方时，施加 -30% 能量功率减益 (红色 E606)
                int opp = 1 - p;
                float myMana = env.GetMana(p);
                float oppMana = env.GetMana(opp);

                if (oppMana > myMana)
                {
                    if (!_powerDebuffActive[p])
                    {
                        _powerDebuffActive[p] = true;
                        env.ApplyBuff(opp, "necrotronus_power_rate_debuff", -1.0f);
                        env.Overlay(string.Format("[{0}] 能量压制！对手能量功率降低30%！",
                            p == 0 ? "亡灵天尊" : "敌方亡灵天尊"));
                        env.Log(string.Format("NECROTRONUS_POWER_DEBUFF: Opponent P{0} mana ({1:F2}) > Necrotronus P{2} mana ({3:F2}), applied power debuff",
                            opp, oppMana, p, myMana));
                    }
                }
                else
                {
                    if (_powerDebuffActive[p])
                    {
                        _powerDebuffActive[p] = false;
                        env.ConsumeBuff(opp, "necrotronus_power_rate_debuff", 99);
                        env.Log(string.Format("NECROTRONUS_POWER_DEBUFF: Opponent P{0} mana ({1:F2}) <= Necrotronus P{2} mana ({3:F2}), removed power debuff",
                            opp, oppMana, p, myMana));
                    }
                }
            }
        }
    }
}

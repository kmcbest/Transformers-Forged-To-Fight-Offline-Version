using System;

namespace Tftf.Skills.Bots
{
    // 补天士 (Rodimus Prime MP-09 / rodimusprime_gs_mp09) — ported 1:1 from skill_rodimus.c
    public sealed class RodimusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "rodimusprime_gs_mp09"; } }
        public override string DisplayNameZh { get { return "补天士"; } }

        private readonly long[] _lastPurifyMs = new long[2];

        private static readonly string[] Debuffs = new string[]
        {
            "dmg_bleed", "dmg_burn", "dmg_shock", "dmg_acid", "dmg_poison",
            "armor_break", "power_leak", "power_lock", "attack_debuff",
            "atk_debuff", "crit_rate_debuff", "heal_block", "fear",
            "scramble", "buff_control", "stun",
            "bleed", "burn", "shock", "acid", "poison", "gp_stun"
        };

        private static readonly string[] BuffTokens = new string[]
        {
            "armor_up", "block_armor", "armor_buff", "melee_buff", "melee_bonus", "attack_buff", "atk_buff",
            "atk_boost", "optimus_heavy_atk_buff", "optimus_sp1_atk_buff", "dark_energy",
            "frenzy", "ranged_boost", "ranged_buff", "unstoppable", "evade_melee",
            "evade_ranged", "crit_rate", "crit_damage", "power_gain", "power_rate_buff",
            "regen", "shield", "unblockable", "resistance", "dmg_resist", "arise_atk"
        };

        private static readonly string[] AtkTokens = new string[]
        {
            "melee_buff", "melee_bonus", "attack_buff", "atk_buff", "atk_boost", "frenzy", "dark_energy"
        };

        private static int CountAllBuffs(int p, ISkillBridge env)
        {
            int total = 0;
            for (int i = 0; i < BuffTokens.Length; i++)
                total += env.CountBuffs(p, BuffTokens[i]);
            if (env.IsUnstoppable(p) && !env.HasBuff(p, "unstoppable"))
                total += 1;
            if (total > 20) total = 20;
            return total;
        }

        private static bool DispelOneAny(int tp, out string removedName, ISkillBridge env)
        {
            if (env.IsUnstoppable(tp) || env.HasBuff(tp, "unstoppable"))
            {
                env.ConsumeBuff(tp, "unstoppable", 1);
                env.SetUnstoppable(tp, 0);
                removedName = "unstoppable";
                return true;
            }
            if (env.DispelRandomBuffByCategory(tp, true, true, out removedName))
                return true;
            for (int i = 0; i < BuffTokens.Length; i++)
            {
                if (env.HasBuff(tp, BuffTokens[i]))
                {
                    env.ConsumeBuff(tp, BuffTokens[i], 1);
                    removedName = BuffTokens[i];
                    return true;
                }
            }
            removedName = "";
            return false;
        }

        private static bool DispelMeleeOrAtk(int tp, out string removedName, ISkillBridge env)
        {
            if (env.DispelRandomBuffByCategory(tp, true, false, out removedName))
                return true;
            for (int i = 0; i < AtkTokens.Length; i++)
            {
                if (env.HasBuff(tp, AtkTokens[i]))
                {
                    env.ConsumeBuff(tp, AtkTokens[i], 1);
                    removedName = AtkTokens[i];
                    return true;
                }
            }
            removedName = "";
            return false;
        }

        private static bool DispelOneArmor(int tp, out string removedName, ISkillBridge env)
        {
            if (env.DispelRandomBuffByCategory(tp, false, true, out removedName))
                return true;
            if (env.HasBuff(tp, "armor_up"))
            {
                env.ConsumeBuff(tp, "armor_up", 1);
                removedName = "armor_up";
                return true;
            }
            removedName = "";
            return false;
        }

        private void TryDashPurify(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || !Matches(env.GetBotId(p))) return;
            long nowMs = env.NowMs();
            if (_lastPurifyMs[p] > 0 && nowMs - _lastPurifyMs[p] < 450)
                return;
            _lastPurifyMs[p] = nowMs;

            if (env.RandomFloat() < 0.70f)
            {
                for (int i = 0; i < Debuffs.Length; i++)
                {
                    if (env.HasBuff(p, Debuffs[i]))
                    {
                        env.ConsumeBuff(p, Debuffs[i], 1);
                        env.ApplyBuff(p, "rodimus_dash_purify", 0.5f);
                        env.Overlay(string.Format("[{0}] 净化！", p == 0 ? "补天士" : "敌方补天士"));
                        env.Log(string.Format("RODIMUS_PURIFY: P{0} purified debuff {1} on dash", p, Debuffs[i]));
                        break;
                    }
                }
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
                _lastPurifyMs[playerIndex] = 0;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p)) || env.GetSigLevel(p) <= 0) continue;
                float hpR = env.GetHpRatio(p);
                if (hpR <= 0.0f) continue;

                int want = (int)((1.0f - hpR + 0.0001f) / 0.10f);
                if (want < 0) want = 0;
                if (want > 9) want = 9;

                int cur = env.CountBuffs(p, "rodimus_sig_arise_atk");
                if (cur < want)
                {
                    for (int i = 0; i < want - cur; i++)
                        env.ApplyBuff(p, "rodimus_sig_arise_atk", -1.0f);
                    env.Log(string.Format("RODIMUS_ARISE: P{0} hp={1:0.0}% -> synced {2} stack(s) (+{3}% ATK)",
                        p, hpR * 100.0f, want, want * 10));
                }
                else if (cur > want)
                {
                    env.ConsumeBuff(p, "rodimus_sig_arise_atk", cur - want);
                    env.Log(string.Format("RODIMUS_ARISE: P{0} hp={1:0.0}% -> reduced to {2} stack(s)",
                        p, hpR * 100.0f, want));
                }
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (actionType == 2 && env.IsDashing(playerIndex) && !env.IsInCombo(playerIndex))
                TryDashPurify(playerIndex, env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            int opp = 1 - playerIndex;

            if (spLevel == 1)
            {
                if (entered)
                {
                    if (env.IsUnstoppable(opp) || env.HasBuff(opp, "unstoppable"))
                    {
                        env.ConsumeBuff(opp, "unstoppable", 99);
                        env.SetUnstoppable(opp, 0);
                        env.ApplyBuff(opp, "rodimus_sp1_nullify", 0.5f);
                        env.Overlay(string.Format("[{0}] SP1 发动驱散不可阻挡！",
                            playerIndex == 0 ? "补天士" : "敌方补天士"));
                        env.Log(string.Format("RODIMUS_SP1_UNSTOP: P{0} dispelled Unstoppable on P{1} at SP1 start",
                            playerIndex, opp));
                    }
                }
                else
                {
                    if (CountAllBuffs(opp, env) > 0)
                    {
                        env.ApplyBuff(playerIndex, "rodimus_sp1_armor_up", 8.0f);
                        env.Overlay(string.Format("[{0}] SP1 护甲强化！+50% 护甲 (8秒)！",
                            playerIndex == 0 ? "补天士" : "敌方补天士"));
                        env.Log("RODIMUS_SP1_ARMOR: P" + playerIndex + " opp still had buffs -> granted 8.0s 50% armor_up");
                    }
                }
            }
            else if (spLevel == 2 && entered)
            {
                float hpR = env.GetHpRatio(playerIndex);
                if (hpR > 0.0f && hpR < 0.20f)
                {
                    env.ApplyBuff(playerIndex, "rodimus_sp2_repair", 3.0f);
                    env.Log(string.Format("RODIMUS_SP2_REPAIR: P{0} hp={1:0.0}% < 20% -> 3.0s 5% repair",
                        playerIndex, hpR * 100.0f));
                }
            }
            else if (spLevel == 3 && entered)
            {
                env.ApplyBuff(playerIndex, "rodimus_sp3_armor_pierce", 2.5f);
                env.Log("RODIMUS_SP3_PIERCE: P" + playerIndex + " activated 100% armor_penetration");
                float hpR = env.GetHpRatio(playerIndex);
                if (hpR > 0.0f && hpR < 0.10f)
                {
                    env.ApplyBuff(playerIndex, "rodimus_sp3_repair", 3.0f);
                    env.Log(string.Format("RODIMUS_SP3_REPAIR: P{0} hp={1:0.0}% < 10% -> 3.0s 10% repair",
                        playerIndex, hpR * 100.0f));
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            if (ctx.IsBlocked) return;

            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 觉醒 补天士崛起: +10% * 层数 攻击力加成
            if (env.GetSigLevel(ap) > 0)
            {
                int ariseStacks = env.CountBuffs(ap, "rodimus_sig_arise_atk");
                if (ariseStacks > 0)
                    ctx.ModifiedDamage *= (1.0f + 0.10f * (float)ariseStacks);
            }

            if (env.IsDashAttacking(ap))
                TryDashPurify(ap, env);

            // 1. 近战终结技 (L4/M2): 50% 驱散近战增益，50% 驱散护甲增益 (排除 DASH 与首击误判)
            bool isComboEnder = (ctx.SpecialIndex == 0 && !ctx.IsRanged && !ctx.IsHeavy &&
                                 !env.IsDashAttacking(ap) &&
                                 ((ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex >= 3)) ||
                                  (ctx.ActionType == 2 && (env.GetComboMediumIndex(ap) >= 2 || ctx.HitIndex >= 1))));
            if (isComboEnder)
            {
                string disp;
                if (env.RandomFloat() < 0.50f && DispelMeleeOrAtk(tp, out disp, env))
                {
                    env.ApplyBuff(tp, "rodimus_melee_nullify_melee", 0.5f);
                    env.Log(string.Format("RODIMUS_MELEE_NULLIFY: P{0} combo finisher dispelled melee/atk '{1}' on P{2}",
                        ap, disp, tp));
                }
                if (env.RandomFloat() < 0.50f && DispelOneArmor(tp, out disp, env))
                {
                    env.ApplyBuff(tp, "rodimus_melee_nullify_armor", 0.5f);
                    env.Log(string.Format("RODIMUS_MELEE_NULLIFY: P{0} combo finisher dispelled armor '{1}' on P{2}",
                        ap, disp, tp));
                }
            }

            // 2. 重击破甲: 对手有几个增益就施加几层 15% 破甲 (7s)，并移除全部护甲增益
            if (ctx.SpecialIndex == 0 && (ctx.IsHeavy || ctx.ActionType == 4))
            {
                int buffCnt = CountAllBuffs(tp, env);
                string arm;
                while (env.DispelRandomBuffByCategory(tp, false, true, out arm)) { }
                env.ConsumeBuff(tp, "armor_up", 99);
                env.ConsumeBuff(tp, "block_armor", 99);

                if (buffCnt > 0)
                {
                    for (int i = 0; i < buffCnt; i++)
                        env.ApplyBuff(tp, "rodimus_heavy_armor_break", 7.0f);
                    env.Overlay(string.Format("[{0}] 重击破甲！清除护甲并叠加 {1} 层破甲！",
                        ap == 0 ? "补天士" : "敌方补天士", buffCnt));
                    env.Log(string.Format("RODIMUS_HEAVY_BREAK: P{0} counted {1} buffs on P{2} -> cleared armor & applied {1}x 15% break (7.0s)",
                        ap, buffCnt, tp));
                }
            }

            // 3. SP1 命中 50% 概率驱散 1 个增益
            if (ctx.SpecialIndex == 1)
            {
                string disp;
                if (env.RandomFloat() < 0.50f && DispelOneAny(tp, out disp, env))
                {
                    env.ApplyBuff(tp, "rodimus_sp1_nullify", 0.5f);
                    env.Log(string.Format("RODIMUS_SP1_HIT_NULLIFY: P{0} dispelled '{1}' on P{2}", ap, disp, tp));
                }
            }

            // 4. SP2 每击 100% 驱散 1 个近战 + 1 个护甲增益
            if (ctx.SpecialIndex == 2)
            {
                string d1;
                string d2;
                bool c1 = DispelMeleeOrAtk(tp, out d1, env);
                bool c2 = DispelOneArmor(tp, out d2, env);
                if (c1 || c2)
                {
                    env.ApplyBuff(tp, "rodimus_sp2_nullify", 0.5f);
                    env.Log(string.Format("RODIMUS_SP2_NULLIFY: P{0} dispelled melee={1} armor={2} on P{3}",
                        ap, c1 ? d1 : "none", c2 ? d2 : "none", tp));
                }
            }

            // 5. SP3 100% 护甲穿透
            if (ctx.SpecialIndex == 3)
                ctx.ArmorPenetration = 1.0f;
        }
    }
}

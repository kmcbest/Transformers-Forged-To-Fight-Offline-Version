using System;

namespace Tftf.Skills.Bots
{
    // G1铁皮 (Ironhide G1 / ironhide_gs_kabam) — ported 1:1 from skill_ironhide_gs.c
    public sealed class G1IronhideSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "ironhide_gs_kabam"; } }
        public override string DisplayNameZh { get { return "G1铁皮"; } }

        private readonly bool[] _openerArmorApplied = new bool[2];
        private readonly int[] _sigThresholds = new int[2]; // bit0=75%, bit1=50%, bit2=25%
        private readonly long[] _sp2ArmorMs = new long[2];
        private readonly long[] _blockPurifyNextMs = new long[2];
        private readonly bool[] _spStunRolled = new bool[2];
        private readonly bool[] _refreshingArmor = new bool[2];

        private static readonly string[] ArmorIds = new string[]
        {
            "ironhide_gs_m2_armor_up",
            "ironhide_gs_passive_armor_up",
            "ironhide_sp2_armor_up",
            "ironhide_gs_struck_armor_up"
        };

        private static readonly string[] DebuffTokens = new string[]
        {
            "bleed", "burn", "shock", "acid", "poison", "armor_break", "attack_debuff", "stun", "headshot",
            "dmg_bleed", "dmg_burn", "dmg_shock", "gp_stun"
        };

        private static int CountArmor(int p, ISkillBridge env)
        {
            return env.CountBuffs(p, "ironhide_gs_passive_armor_up") +
                   env.CountBuffs(p, "ironhide_gs_struck_armor_up") +
                   env.CountBuffs(p, "ironhide_gs_m2_armor_up") +
                   env.CountBuffs(p, "ironhide_sp2_armor_up");
        }

        private static void ConsumeArmor(int p, int count, ISkillBridge env)
        {
            int rem = count;
            for (int i = 0; i < ArmorIds.Length && rem > 0; i++)
            {
                int have = env.CountBuffs(p, ArmorIds[i]);
                if (have > 0)
                {
                    int take = have < rem ? have : rem;
                    env.ConsumeBuff(p, ArmorIds[i], take);
                    rem -= take;
                }
            }
        }

        private void RefreshAllArmor(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            _refreshingArmor[p] = true;
            for (int i = 0; i < ArmorIds.Length; i++)
            {
                int cnt = env.CountBuffs(p, ArmorIds[i]);
                if (cnt > 0)
                {
                    env.ConsumeBuff(p, ArmorIds[i], cnt);
                    for (int j = 0; j < cnt; j++)
                        env.ApplyBuff(p, ArmorIds[i], 10.0f);
                }
            }
            _refreshingArmor[p] = false;
        }

        private static bool HasAnyDebuff(int p, ISkillBridge env)
        {
            for (int i = 0; i < DebuffTokens.Length; i++)
            {
                if (env.HasBuff(p, DebuffTokens[i])) return true;
            }
            return false;
        }

        private static void PurifyOneDebuff(int p, ISkillBridge env)
        {
            for (int i = 0; i < DebuffTokens.Length; i++)
            {
                if (env.HasBuff(p, DebuffTokens[i]))
                {
                    env.ConsumeBuff(p, DebuffTokens[i], 1);
                    return;
                }
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _openerArmorApplied[playerIndex] = false;
                _sigThresholds[playerIndex] = 0;
                _sp2ArmorMs[playerIndex] = 0;
                _blockPurifyNextMs[playerIndex] = 0;
                _spStunRolled[playerIndex] = false;
                _refreshingArmor[playerIndex] = false;
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;
            if (_refreshingArmor[targetPlayerIndex]) return; // 刷新旧护甲不视为新获得护甲

            // 每获得 1 层新的护甲增益，50% 概率获得 1 层 +20% 近战增益 (8s)
            if (modId.IndexOf("armor_up", StringComparison.Ordinal) >= 0)
            {
                if (env.RandomFloat() < 0.50f)
                {
                    env.ApplyBuff(targetPlayerIndex, "ironhide_gs_armor_melee_buff", 8.0f);
                    env.Log("IRONHIDE_GS: P" + targetPlayerIndex + " gained armor -> 50% proc +20% melee buff (8.0s)");
                }
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                if (HasAnyDebuff(playerIndex, env) && CountArmor(playerIndex, env) > 0)
                {
                    _blockPurifyNextMs[playerIndex] = env.NowMs() + 1500;
                    env.ApplyBuff(playerIndex, "ironhide_gs_block_purify", 1.5f);
                }
                else
                {
                    _blockPurifyNextMs[playerIndex] = 0;
                }
            }
            else
            {
                _blockPurifyNextMs[playerIndex] = 0;
                env.ConsumeBuff(playerIndex, "ironhide_gs_block_purify", 99);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                _spStunRolled[playerIndex] = false;
                if (spLevel == 3)
                {
                    RefreshAllArmor(playerIndex, env);
                    env.Log("IRONHIDE_GS_SP3: P" + playerIndex + " entered SP3 -> refreshed all armor buffs");
                }
            }
            else
            {
                _spStunRolled[playerIndex] = false;
                if (spLevel == 1)
                {
                    env.ApplyBuff(playerIndex, "ironhide_sp1_melee_buff", 10.0f);
                    env.Log("IRONHIDE_GS_SP1: P" + playerIndex + " exited -> +35% melee buff (10.0s)");
                }
                else if (spLevel == 2)
                {
                    env.ApplyBuff(playerIndex, "ironhide_sp2_unstoppable", 7.0f);
                    env.SetUnstoppable(playerIndex, 7000);
                    _sp2ArmorMs[playerIndex] = env.NowMs() + 7000;
                    env.Log("IRONHIDE_GS_SP2: P" + playerIndex + " exited -> 7s Unstoppable, queued 3x armor");
                }
                else if (spLevel == 3)
                {
                    RefreshAllArmor(playerIndex, env);
                    int opp = 1 - playerIndex;
                    env.ApplyBuff(opp, "ironhide_gs_sp3_debuff_down");
                    env.Log("IRONHIDE_GS_SP3: P" + playerIndex + " exited -> refreshed armor & applied Debuff Down to P" + opp);
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                // 1. 开场 5 层 4% 护甲
                if (!_openerArmorApplied[p])
                {
                    _openerArmorApplied[p] = true;
                    for (int i = 0; i < 5; i++)
                        env.ApplyBuff(p, "ironhide_gs_passive_armor_up", 10.0f);
                    env.Log("IRONHIDE_GS: P" + p + " battle start -> applied 5x 4% armor (10.0s)");
                }

                // 2. SP2 霸体结束后给 3 层 4% 护甲
                if (_sp2ArmorMs[p] > 0 && nowMs >= _sp2ArmorMs[p])
                {
                    _sp2ArmorMs[p] = 0;
                    for (int i = 0; i < 3; i++)
                        env.ApplyBuff(p, "ironhide_sp2_armor_up", 10.0f);
                    env.Log("IRONHIDE_GS_SP2: P" + p + " Unstoppable ended -> granted 3x 4% armor (10.0s)");
                }

                // 3. 觉醒技 三乙基身体 (75% / 50% / 25% 血量)
                float hpR = env.GetHpRatio(p);
                if (hpR > 0.0f && env.GetSigLevel(p) > 0)
                {
                    bool triggered = false;
                    if (hpR <= 0.75f && (_sigThresholds[p] & 1) == 0) { _sigThresholds[p] |= 1; triggered = true; }
                    if (hpR <= 0.50f && (_sigThresholds[p] & 2) == 0) { _sigThresholds[p] |= 2; triggered = true; }
                    if (hpR <= 0.25f && (_sigThresholds[p] & 4) == 0) { _sigThresholds[p] |= 4; triggered = true; }
                    if (triggered)
                    {
                        env.ApplyBuff(p, "ironhide_gs_sig_melee_reflect", 7.5f);
                        env.Log(string.Format("IRONHIDE_GS_SIG: P{0} HP={1:0.0}% -> Trithyllium Body melee reflect (7.5s)", p, hpR * 100.0f));
                    }
                }

                // 4. 格挡 1.5s 净化循环 (含格挡中途吃到减益自动启动倒计时)
                if (_blockPurifyNextMs[p] == 0 && env.IsBlocking(p) && HasAnyDebuff(p, env) && CountArmor(p, env) > 0)
                {
                    _blockPurifyNextMs[p] = nowMs + 1500;
                    env.ApplyBuff(p, "ironhide_gs_block_purify", 1.5f);
                }
                else if (_blockPurifyNextMs[p] > 0 && nowMs >= _blockPurifyNextMs[p])
                {
                    if (env.GetBlockEnterMs(p) > 0 && HasAnyDebuff(p, env) && CountArmor(p, env) > 0)
                    {
                        ConsumeArmor(p, 1, env);
                        PurifyOneDebuff(p, env);
                        env.Log("IRONHIDE_GS_PURIFY: P" + p + " blocked 1.5s -> consumed 1 armor, purified 1 debuff");
                        if (HasAnyDebuff(p, env) && CountArmor(p, env) > 0)
                        {
                            _blockPurifyNextMs[p] = nowMs + 1500;
                            env.ApplyBuff(p, "ironhide_gs_block_purify", 1.5f);
                        }
                        else
                        {
                            _blockPurifyNextMs[p] = 0;
                        }
                    }
                    else
                    {
                        _blockPurifyNextMs[p] = 0;
                    }
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // A. G1 铁皮作为防守方
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
            {
                // 受到攻击时 (打中与防御均算) 30% 概率获得 12% 护甲增益 (10s)
                if (env.RandomFloat() < 0.30f)
                {
                    env.ApplyBuff(tp, "ironhide_gs_struck_armor_up", 10.0f);
                    env.Log("IRONHIDE_GS: P" + tp + " attacked (blk=" + (ctx.IsBlocked ? 1 : 0) + ") -> 30% proc 12% armor (10.0s)");
                }

                // 三乙基身体：未格挡被对手近战打中时，90% 几率反伤 75% ATK
                if (!ctx.IsBlocked && ctx.IsMelee && !ctx.IsRanged &&
                    env.HasBuff(tp, "ironhide_gs_sig_melee_reflect"))
                {
                    if (env.RandomFloat() < 0.90f && ap >= 0 && ap < 2)
                    {
                        float refDmg = env.GetAttack(tp) * 0.75f;
                        env.DealDamage(ap, refDmg);
                        env.Log(string.Format("IRONHIDE_GS_SIG: P{0} reflected {1:0.0} melee dmg to P{2}", tp, refDmg, ap));
                    }
                }
            }

            // B. G1 铁皮作为攻击方
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId))
            {
                // 0. 近战增益显式 C# 伤害结算：覆盖全部真实近战攻击 (!ctx.IsRanged)
                if (!ctx.IsRanged)
                {
                    int armMelee = env.CountBuffs(ap, "ironhide_gs_armor_melee_buff");
                    int sp1Melee = env.CountBuffs(ap, "ironhide_sp1_melee_buff");
                    float meleeBonus = 0.20f * (float)armMelee + 0.35f * (float)sp1Melee;
                    if (meleeBonus > 0.0f)
                    {
                        float beforeDmg = ctx.ModifiedDamage;
                        ctx.ModifiedDamage *= (1.0f + meleeBonus);
                        env.Log(string.Format("IRONHIDE_GS_MELEE_DMG: P{0} sp={1} arm_melee={2} sp1_melee={3} bonus=+{4:0}% dmg={5:0.0}->{6:0.0}",
                            ap, ctx.SpecialIndex, armMelee, sp1Melee, meleeBonus * 100.0f, beforeDmg, ctx.ModifiedDamage));
                    }
                }

                if (ctx.IsBlocked || tp < 0 || tp >= 2) return;

                // 1. M2 命中：若护甲 < 5 层则获得 1 层 2% 护甲，并刷新所有护甲倒计时
                if (ctx.SpecialIndex == 0 && !ctx.IsRanged && ctx.ActionType == 2 &&
                    env.GetComboMediumIndex(ap) >= 2 && ctx.HitIndex == 0)
                {
                    int armCnt = CountArmor(ap, env);
                    if (armCnt < 5)
                        env.ApplyBuff(ap, "ironhide_gs_m2_armor_up", 10.0f);
                    RefreshAllArmor(ap, env);
                    env.Log("IRONHIDE_GS_M2: P" + ap + " M2 hit (armor=" + armCnt + ") -> refreshed all armor");
                }

                // 2. 重击击中眩晕对手：额外造成 +200% 伤害
                bool targetStunned = env.HasBuff(tp, "stun") ||
                                     env.HasBuff(tp, "gp_stun") ||
                                     env.HasBuff(tp, "ironhide_gs_sp_stun");
                if (ctx.IsHeavy && targetStunned)
                {
                    float extra = ctx.BaseDamage * 2.0f;
                    ctx.ModifiedDamage += extra;
                    env.Log(string.Format("IRONHIDE_GS_HEAVY: P{0} Heavy hit stunned P{1} -> +200% bonus damage (+{2:0.0})", ap, tp, extra));
                }

                // 3. 特殊攻击最后一击命中：每层护甲 10% 几率眩晕 3s；若眩晕则消耗最多 5 层护甲
                if (ctx.SpecialIndex > 0 && ctx.IsLastHit && !_spStunRolled[ap])
                {
                    _spStunRolled[ap] = true;
                    int armCnt = CountArmor(ap, env);
                    float chance = (float)armCnt * 0.10f;
                    if (chance > 1.0f) chance = 1.0f;
                    if (armCnt > 0 && env.RandomFloat() < chance)
                    {
                        int consume = armCnt > 5 ? 5 : armCnt;
                        ConsumeArmor(ap, consume, env);
                        env.ApplyBuff(tp, "ironhide_gs_sp_stun", 3.0f);
                        env.StunPlayer(tp, 3.0f);
                        env.Log(string.Format("IRONHIDE_GS_STUN: P{0} SP{1} last hit stunned P{2} (3.0s, chance={3:0}%) -> consumed {4} armor",
                            ap, ctx.SpecialIndex, tp, chance * 100.0f, consume));
                    }
                }
            }
        }
    }
}

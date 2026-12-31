using System;

namespace Tftf.Skills.Bots
{
    // 惊天雷 (Thundercracker Leader 2015 / thundercracker_gs_leader2015) — ported 1:1 from skill_thundercracker.c
    public sealed class ThundercrackerSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "thundercracker_gs_leader2015"; } }
        public override string DisplayNameZh { get { return "惊天雷"; } }

        private readonly int[] _purifiedCount = new int[2];
        private readonly int[] _meleeStreak = new int[2];
        private readonly long[] _fightStartMs = new long[2];
        private readonly bool[] _startAtkChecked = new bool[2];
        private readonly float[] _sigBonusAtkMult = new float[2];
        private readonly bool[] _refreshingMelee = new bool[2];

        private static readonly string[] Flyers = new string[]
        {
            "acidstorm", "bitstream", "hotlink", "ionstorm", "novastorm",
            "skywarp", "starscream", "sunstorm", "thundercracker", "fte_stars",
            "dirge", "ramjet", "thrust", "slipstream", "jetfire",
            "cyclonus", "blitzwing", "blackout", "grindor", "megatron_cin_rotf",
            "galvatron", "windblade", "starsaber", "blastoff", "vortex"
        };

        private static readonly string[] Beasts = new string[]
        {
            "optimusprimal", "cheetor", "rhinox", "dinobot", "grimlock",
            "waspinator", "scorponok", "swoop", "kickback", "sharkticon",
            "tantrum"
        };

        private static readonly string[] CurableDebuffTokens = new string[]
        {
            "dmg_bleed", "dmg_burn", "dmg_shock", "dmg_acid", "dmg_poison",
            "bleed", "burn", "shock", "acid", "poison", "backfire", "daze"
        };

        private static readonly string[] PurifiableOneDebuffTokens = new string[]
        {
            "dmg_bleed", "dmg_burn", "dmg_shock", "dmg_acid", "dmg_poison",
            "bleed", "burn", "shock", "acid", "poison", "backfire",
            "daze", "armor_break", "attack_debuff", "power_lock",
            "power_leak", "heal_block"
        };

        private static readonly string[] AtkBuffPatterns = new string[]
        {
            "attack_buff", "atk_buff", "atk_boost", "atk_up", "melee_buff", "ranged_boost", "fury"
        };

        private static readonly string[] OppBuffPatterns = new string[]
        {
            "armor_up", "shield", "attack_buff", "melee_buff", "ranged_boost",
            "unstoppable", "evade", "crit_rate", "crit_damage", "power_gain",
            "power_rate", "regen", "frenzy"
        };

        private static bool IsGroundVehicle(string bid)
        {
            if (string.IsNullOrEmpty(bid)) return false;
            for (int i = 0; i < Flyers.Length; i++)
            {
                if (bid.IndexOf(Flyers[i], StringComparison.OrdinalIgnoreCase) >= 0) return false;
            }
            for (int i = 0; i < Beasts.Length; i++)
            {
                if (bid.IndexOf(Beasts[i], StringComparison.OrdinalIgnoreCase) >= 0) return false;
            }
            return true;
        }

        private static int CountPair(int p, string primary, string fallback, ISkillBridge env)
        {
            int c = env.CountBuffs(p, primary);
            if (c == 0 && !string.IsNullOrEmpty(fallback)) c = env.CountBuffs(p, fallback);
            return c;
        }

        private static int PurifyCurableDebuffs(int p, ISkillBridge env)
        {
            int purified = 0;
            for (int i = 0; i < CurableDebuffTokens.Length; i++)
            {
                int cnt = env.CountBuffs(p, CurableDebuffTokens[i]);
                if (cnt > 0)
                {
                    env.ConsumeBuff(p, CurableDebuffTokens[i], cnt);
                    purified += cnt;
                }
            }
            return purified;
        }

        private static int CountAllDebuffs(int p, ISkillBridge env)
        {
            int total = 0;
            total += CountPair(p, "bleed", "dmg_bleed", env);
            total += CountPair(p, "burn", "dmg_burn", env);
            total += CountPair(p, "shock", "dmg_shock", env);
            total += CountPair(p, "acid", "dmg_acid", env);
            total += CountPair(p, "poison", "dmg_poison", env);
            total += env.CountBuffs(p, "backfire");
            total += env.CountBuffs(p, "daze");
            total += env.CountBuffs(p, "armor_break");
            total += env.CountBuffs(p, "attack_debuff");
            total += env.CountBuffs(p, "power_lock");
            total += env.CountBuffs(p, "power_leak");
            total += env.CountBuffs(p, "heal_block");
            total += CountPair(p, "stun", "gp_stun", env);
            return total;
        }

        private static bool PurifyOneDebuff(int p, ISkillBridge env)
        {
            for (int i = 0; i < PurifiableOneDebuffTokens.Length; i++)
            {
                if (env.CountBuffs(p, PurifiableOneDebuffTokens[i]) > 0)
                {
                    env.ConsumeBuff(p, PurifiableOneDebuffTokens[i], 1);
                    return true;
                }
            }
            return false;
        }

        private static void RefreshOneMelee(int p, string modId, float dur, ISkillBridge env)
        {
            int cnt = env.CountBuffs(p, modId);
            if (cnt <= 0) return;
            env.ConsumeBuff(p, modId, cnt);
            for (int i = 0; i < cnt; i++)
            {
                env.ApplyBuff(p, modId, dur);
            }
        }

        private void RefreshAllMeleeBuffs(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || _refreshingMelee[p]) return;
            _refreshingMelee[p] = true;
            RefreshOneMelee(p, "thundercracker_ranged_melee_buff", 0.9f, env);
            RefreshOneMelee(p, "thundercracker_sp1_melee_buff", 2.0f, env);
            RefreshOneMelee(p, "thundercracker_parry_melee_buff", 6.0f, env);
            RefreshOneMelee(p, "thundercracker_sig_melee_buff", 7.0f, env);
            _refreshingMelee[p] = false;
        }

        private static int TotalMeleeStacks(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return 0;
            return env.CountBuffs(p, "thundercracker_ranged_melee_buff")
                 + env.CountBuffs(p, "thundercracker_sp1_melee_buff")
                 + env.CountBuffs(p, "thundercracker_parry_melee_buff")
                 + env.CountBuffs(p, "thundercracker_sig_melee_buff");
        }

        private static bool OpponentHasAtkBuff(int opp, ISkillBridge env)
        {
            for (int i = 0; i < AtkBuffPatterns.Length; i++)
            {
                if (env.HasBuff(opp, AtkBuffPatterns[i])) return true;
            }
            return false;
        }

        private static int CountOpponentBuffs(int opp, ISkillBridge env)
        {
            int total = 0;
            for (int i = 0; i < OppBuffPatterns.Length; i++)
            {
                total += env.CountBuffs(opp, OppBuffPatterns[i]);
            }
            if (env.CountBuffs(opp, "evade") == 0)
            {
                total += env.CountBuffs(opp, "evade_melee") + env.CountBuffs(opp, "evade_ranged");
            }
            return total;
        }

        private void CheckStartAtkBuff(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || _startAtkChecked[p]) return;
            if (!Matches(env.GetBotId(p))) return;
            int sigLvl = env.GetSigLevel(p);
            if (sigLvl <= 0) return;
            if (sigLvl > 100) sigLvl = 100;
            int opp = 1 - p;

            // 原版机制：开局获取敌方 bonus Attack (Attack - BaseAttack) × 0.2% × 招牌等级 的攻击力加成
            float oppBonusAtk = env.GetBonusAttack(opp);
            if (oppBonusAtk > 0f)
            {
                float addedAtk = oppBonusAtk * 0.002f * (float)sigLvl;
                float myBaseAtk = env.GetBaseAttack(p);
                if (myBaseAtk <= 0f) myBaseAtk = env.GetAttack(p);
                float mult = (myBaseAtk > 0f) ? (addedAtk / myBaseAtk) : 0f;
                if (mult > 0f)
                {
                    _startAtkChecked[p] = true;
                    _sigBonusAtkMult[p] = mult;
                    env.ApplyBuff(p, "thundercracker_sig_atk_buff", -1.0f);
                    env.Overlay(string.Format("[{0}] 上升共鸣！吸收敌方攻击加成，攻击力 +{1:0.0}%！",
                        p == 0 ? "惊天雷" : "敌方惊天雷", mult * 100f));
                    env.Log(string.Format("THUNDERCRACKER_SIG: P{0} sig={1} oppBonusAtk={2:0.0} -> addedAtk={3:0.0} (+{4:0.0}% perm ATK)",
                        p, sigLvl, oppBonusAtk, addedAtk, mult * 100f));
                    return;
                }
            }

            // 兜底：当敌方开局挂了 C# 侧攻击类 Buff（未改写 Attributes.Attack）时，按 0.2% × 招牌等级 赋予永久攻击增益
            if (OpponentHasAtkBuff(opp, env))
            {
                float mult = 0.002f * (float)sigLvl;
                _startAtkChecked[p] = true;
                _sigBonusAtkMult[p] = mult;
                env.ApplyBuff(p, "thundercracker_sig_atk_buff", -1.0f);
                env.Overlay(string.Format("[{0}] 上升共鸣！侦测敌方攻击增益，获得 {1:0}% 永久攻击增益！",
                    p == 0 ? "惊天雷" : "敌方惊天雷", mult * 100f));
                env.Log(string.Format("THUNDERCRACKER_SIG: P{0} sig={1} detected opponent P{2} attack buff at start -> +{3:0}% perm ATK buff",
                    p, sigLvl, opp, mult * 100f));
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _purifiedCount[playerIndex] = 0;
            _meleeStreak[playerIndex] = 0;
            _fightStartMs[playerIndex] = env.NowMs();
            _startAtkChecked[playerIndex] = false;
            _sigBonusAtkMult[playerIndex] = 0f;
            _refreshingMelee[playerIndex] = false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (_fightStartMs[p] == 0) _fightStartMs[p] = nowMs;
                if (!_startAtkChecked[p] && nowMs >= _fightStartMs[p] && (nowMs - _fightStartMs[p] <= 6000))
                {
                    CheckStartAtkBuff(p, env);
                }
            }
        }

        public override void OnOpponentBuffApplied(int opponentIndex, string modId, ISkillBridge env)
        {
            int tcP = 1 - opponentIndex;
            if (tcP < 0 || tcP >= 2) return;
            if (!Matches(env.GetBotId(tcP))) return;
            long nowMs = env.NowMs();
            if (!_startAtkChecked[tcP] && _fightStartMs[tcP] > 0 &&
                nowMs >= _fightStartMs[tcP] && (nowMs - _fightStartMs[tcP] <= 6000))
            {
                CheckStartAtkBuff(tcP, env);
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            bonus = -10.0f; // 惊天雷所有攻击不产生暴击，彻底阻止触发敌方暴击被动
            return true;
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            // 重击开始时净化流血/燃烧/震击/酸液/逆火/目眩
            if (actionType == 4 || actionType == 0x100)
            {
                int purified = PurifyCurableDebuffs(playerIndex, env);
                if (purified > 0)
                {
                    _purifiedCount[playerIndex] += purified;
                    env.Overlay(string.Format("[{0}] 重击净化 {1} 层减益！命中将转化为燃烧！",
                        playerIndex == 0 ? "惊天雷" : "敌方惊天雷", purified));
                    env.Log(string.Format("THUNDERCRACKER_PURIFY: P{0} Heavy start purified {1} debuffs (queued={2})",
                        playerIndex, purified, _purifiedCount[playerIndex]));
                }
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            if (ap < 0 || ap >= 2 || !Matches(ctx.AttackerBotId)) return;
            if (ctx.AttackLevel == 4 && ctx.IsLastHit && ctx.IsMissed)
            {
                if (_purifiedCount[ap] > 0)
                {
                    env.Log(string.Format("THUNDERCRACKER_PURIFY: P{0} Heavy missed -> cleared {1} queued burn(s)",
                        ap, _purifiedCount[ap]));
                    _purifiedCount[ap] = 0;
                }
            }
        }

        public override void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (!isSidestep) return;

            long nowMs = env.NowMs();
            // 近战距离进行侧闪 -> 刷新所有近战增益倒计时
            if (env.IsInMeleeRange(playerIndex) || env.GetOpponentDistance(playerIndex) <= 4.5f)
            {
                RefreshAllMeleeBuffs(playerIndex, env);
                env.Log("THUNDERCRACKER_SIDESTEP: P" + playerIndex + " sidestepped in melee range -> refreshed melee buffs");

                int opp = 1 - playerIndex;
                long oppLastMelee = env.GetLastMeleeMs(opp);
                bool oppMelee = env.IsMeleeAttacking(opp) ||
                                env.IsHeavyAttacking(opp) ||
                                env.IsDashAttacking(opp) ||
                                (oppLastMelee > 0 && nowMs >= oppLastMelee && (nowMs - oppLastMelee <= 450));
                if (oppMelee)
                {
                    env.SetUnstoppable(playerIndex, 200);
                    env.ApplyBuff(playerIndex, "thundercracker_sidestep_unstoppable", 0.2f);
                    env.Overlay(string.Format("[{0}] 侧闪迎敌！刷新近战增益并获得 0.2 秒不可阻挡！",
                        playerIndex == 0 ? "惊天雷" : "敌方惊天雷"));
                    env.Log("THUNDERCRACKER_SIDESTEP: P" + playerIndex + " opponent attacking melee -> 0.2s Unstoppable");
                }
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            _meleeStreak[playerIndex] = 0;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            // 一、惊天雷作为防御/受击方：格挡宗师
            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                bool isGroundVeh = IsGroundVehicle(ctx.AttackerBotId);

                if (ctx.IsBlocked)
                {
                    if (ctx.IsMelee)
                    {
                        float blkMult = isGroundVeh ? 0.70f : 0.85f;
                        ctx.ModifiedDamage *= blkMult;
                        env.Log(string.Format("THUNDERCRACKER_BLOCK: P{0} blocked melee from {1} (ground_veh={2}) -> dmg x{3:0.00}",
                            tp, ctx.AttackerBotId ?? "?", isGroundVeh ? 1 : 0, blkMult));
                    }

                    long nowMs = env.NowMs();
                    long blockStart = env.GetBlockEnterMs(tp);
                    long heldMs = (blockStart > 0 && nowMs >= blockStart) ? (nowMs - blockStart) : 999999;
                    if (heldMs <= 380)
                    {
                        RefreshAllMeleeBuffs(tp, env);
                        env.Log("THUNDERCRACKER_PARRY: P" + tp + " instant block (" + heldMs + "ms) refreshed all melee buffs");
                        if (ctx.IsHeavy && isGroundVeh && env.GetHpRatio(tp) > 0.14f)
                        {
                            env.ApplyBuff(tp, "thundercracker_parry_melee_buff", 6.0f);
                            env.ApplyBuff(tp, "thundercracker_block_master", 1.5f);
                            env.Overlay(string.Format("[{0}] 格挡宗师！招架车辆重击获 10% 近战增益！",
                                tp == 0 ? "惊天雷" : "敌方惊天雷"));
                        }
                    }
                }
                else
                {
                    _meleeStreak[tp] = 0;
                }
            }

            // 二、惊天雷作为攻击方
            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                // 1. 全攻击零暴击：强制白字伤害
                ctx.IsCrit = false;

                // 1b. 显式乘算上升觉醒开局永久攻击力增益 (优先按敌方 bonus Attack × 0.2% × sigLvl 折算倍率)
                int sigAtkCnt = env.CountBuffs(ap, "thundercracker_sig_atk_buff");
                if (sigAtkCnt > 0)
                {
                    float perStack = _sigBonusAtkMult[ap] > 0f ? _sigBonusAtkMult[ap] : 0.20f;
                    ctx.ModifiedDamage *= (1.0f + perStack * (float)sigAtkCnt);
                }

                // 2. 近战增益伤害结算 (普通近战/重击): ranged/sp1/parry 各 +10%, sig 各 +17%
                if (ctx.IsMelee && ctx.SpecialIndex == 0)
                {
                    int c10 = env.CountBuffs(ap, "thundercracker_ranged_melee_buff")
                            + env.CountBuffs(ap, "thundercracker_sp1_melee_buff")
                            + env.CountBuffs(ap, "thundercracker_parry_melee_buff");
                    int c17 = env.CountBuffs(ap, "thundercracker_sig_melee_buff");
                    float boost = 1.0f + 0.10f * (float)c10 + 0.17f * (float)c17;
                    if (boost > 1.0f)
                    {
                        ctx.ModifiedDamage *= boost;
                        env.Log(string.Format("THUNDERCRACKER_MELEE_DMG: P{0} melee dmg x{1:0.00} (10%x{2}, 17%x{3})",
                            ap, boost, c10, c17));
                    }
                }

                // 3. 远程攻击命中：获得 1 层 10% 近战增益 (0.9s)
                if (ctx.IsRanged && ctx.SpecialIndex == 0 && !ctx.IsBlocked)
                {
                    env.ApplyBuff(ap, "thundercracker_ranged_melee_buff", 0.9f);
                    env.Log("THUNDERCRACKER_RANGED: P" + ap + " ranged hit -> +10% melee buff (0.9s)");
                }

                // 4. 成功的近战攻击：刷新近战增益 + 上升觉醒 (20%净化 / 无减益每5次近战+17%)
                if (ctx.IsMelee && !ctx.IsBlocked)
                {
                    RefreshAllMeleeBuffs(ap, env);

                    if (env.GetSigLevel(ap) > 0)
                    {
                        int debuffs = CountAllDebuffs(ap, env);
                        if (debuffs > 0)
                        {
                            if (env.RandomFloat() < 0.20f)
                            {
                                PurifyOneDebuff(ap, env);
                                env.Overlay(string.Format("[{0}] 上升净化！近战击散 1 层减益！",
                                    ap == 0 ? "惊天雷" : "敌方惊天雷"));
                                env.Log("THUNDERCRACKER_SIG: P" + ap + " melee purified 1 debuff (20% roll)");
                            }
                        }
                        else
                        {
                            _meleeStreak[ap]++;
                            if (_meleeStreak[ap] >= 5)
                            {
                                _meleeStreak[ap] = 0;
                                env.ApplyBuff(ap, "thundercracker_sig_melee_buff", 7.0f);
                                env.Overlay(string.Format("[{0}] 上升连击！获 17% 近战增益 (7秒)！",
                                    ap == 0 ? "惊天雷" : "敌方惊天雷"));
                                env.Log("THUNDERCRACKER_SIG: P" + ap + " 5 clean melee hits -> +17% melee buff (7.0s)");
                            }
                        }
                    }
                }

                // 5. 重击净化转燃烧：未格挡末击施加 _purifiedCount 层 7s 80% 燃烧，格挡则清空
                if (ctx.IsHeavy && ctx.IsLastHit)
                {
                    if (!ctx.IsBlocked && _purifiedCount[ap] > 0)
                    {
                        int n = _purifiedCount[ap];
                        for (int i = 0; i < n; i++)
                        {
                            env.ApplyBuff(tp, "thundercracker_purify_burn", 7.0f);
                        }
                        env.Overlay(string.Format("[{0}] 重击反噬！施加 {1} 层 80% 燃烧 (7秒)！",
                            ap == 0 ? "惊天雷" : "敌方惊天雷", n));
                        env.Log("THUNDERCRACKER_PURIFY_BURN: P" + ap + " heavy hit applied " + n + " burn stack(s) to P" + tp);
                    }
                    _purifiedCount[ap] = 0;
                }

                // 6. SP1：除第 1 击外，所有攻击获 1 层 10% 近战增益 (2s)
                if (ctx.SpecialIndex == 1 && ctx.HitIndex >= 1)
                {
                    env.ApplyBuff(ap, "thundercracker_sp1_melee_buff", 2.0f);
                    env.Log("THUNDERCRACKER_SP1: P" + ap + " hit " + ctx.HitIndex + " -> +10% melee buff (2.0s)");
                }

                // 7. SP2：每层近战增益额外增加 2% 特殊伤害
                if (ctx.SpecialIndex == 2)
                {
                    int m = TotalMeleeStacks(ap, env);
                    if (m > 0)
                    {
                        float spMult = 1.0f + 0.02f * (float)m;
                        ctx.ModifiedDamage *= spMult;
                        env.Log(string.Format("THUNDERCRACKER_SP2: P{0} {1} melee stacks -> SP2 dmg x{2:0.00}", ap, m, spMult));
                    }
                }

                // 8. SP3：末击施加 6s 110% ATK 震击 (自身每层近战+2%, 对手每层增益+5%)
                if (ctx.SpecialIndex == 3 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    int m = TotalMeleeStacks(ap, env);
                    int oppB = CountOpponentBuffs(tp, env);
                    float shockMult = 1.0f + 0.02f * (float)m + 0.05f * (float)oppB;
                    env.ApplyBuff(tp, "thundercracker_sp3_shock", 6.0f);
                    if (m > 0 || oppB > 0)
                    {
                        env.ModifyActiveDots(tp, shockMult, 1.0f);
                    }
                    env.Overlay(string.Format("[{0}] SP3 粉碎震击！(倍率 {1:0}%)",
                        ap == 0 ? "惊天雷" : "敌方惊天雷", shockMult * 110.0f));
                    env.Log(string.Format("THUNDERCRACKER_SP3: P{0} shocked P{1} (6s, melee={2}, opp_buffs={3}, mult={4:0.00}x)",
                        ap, tp, m, oppB, shockMult));
                }
            }
        }
    }
}

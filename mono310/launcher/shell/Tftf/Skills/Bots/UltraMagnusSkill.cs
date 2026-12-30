using System;

namespace Tftf.Skills.Bots
{
    // 通天晓 (Ultra Magnus / ultramagnus_gs_leader) — ported 1:1 from skill_ultramagnus.c
    public sealed class UltraMagnusSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "ultramagnus_gs_leader"; } }
        public override string DisplayNameZh { get { return "通天晓"; } }

        private readonly bool[,] _spBreakDone = new bool[2, 4];
        private readonly bool[,] _spBurnDone = new bool[2, 4];
        private readonly bool[] _lastIncomingEnergy = new bool[2];
        private readonly long[] _lastRangedDispelMs = new long[2];

        private static readonly string[] AtkMeleeTokens = new string[]
        {
            "melee_buff", "melee_bonus", "attack_buff", "atk_buff", "atk_boost",
            "optimus_heavy_atk_buff", "optimus_sp1_atk_buff", "frenzy", "dark_energy"
        };

        private static bool DispelAtkOrMelee(int tp, out string removedName, ISkillBridge env)
        {
            if (env.DispelRandomBuffByCategory(tp, true, false, out removedName))
                return true;
            for (int i = 0; i < AtkMeleeTokens.Length; i++)
            {
                if (env.HasBuff(tp, AtkMeleeTokens[i]))
                {
                    env.ConsumeBuff(tp, AtkMeleeTokens[i], 1);
                    removedName = AtkMeleeTokens[i];
                    return true;
                }
            }
            removedName = "";
            return false;
        }

        private static void ShiftResist(int p, bool toEnergy, string src, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (toEnergy)
            {
                env.ConsumeBuff(p, "ultramagnus_phys_resist", 1);
                int cur = env.CountBuffs(p, "ultramagnus_energy_resist");
                if (cur < 10)
                {
                    env.ApplyBuff(p, "ultramagnus_energy_resist", -1.0f);
                    cur++;
                }
                env.Log(string.Format("ULTRAMAGNUS_RESIST: P{0} shifted -> Energy {1}/10 ({2})", p, cur, src));
            }
            else
            {
                env.ConsumeBuff(p, "ultramagnus_energy_resist", 1);
                int cur = env.CountBuffs(p, "ultramagnus_phys_resist");
                if (cur < 10)
                {
                    env.ApplyBuff(p, "ultramagnus_phys_resist", -1.0f);
                    cur++;
                }
                env.Log(string.Format("ULTRAMAGNUS_RESIST: P{0} shifted -> Phys {1}/10 ({2})", p, cur, src));
            }
        }

        private static void ApplyShatterBreak(int ap, int tp, string modId, string tag, ISkillBridge env)
        {
            int armCnt = env.CountBuffs(tp, "armor_up");
            string armName;
            int dispelledArm = 0;
            while (env.DispelRandomBuffByCategory(tp, false, true, out armName))
                dispelledArm++;
            if (dispelledArm > armCnt) armCnt = dispelledArm;
            env.ConsumeBuff(tp, "armor_up", 99);

            int stacks = (armCnt > 0) ? armCnt : 1;
            if (stacks > 20) stacks = 20;
            for (int i = 0; i < stacks; i++)
                env.ApplyBuff(tp, modId, 10.0f);

            env.Overlay(string.Format("[{0}] {1} 碎甲！移除 {2} 层护甲并施加 {3} 层破甲！",
                ap == 0 ? "通天晓" : "敌方通天晓", tag, armCnt, stacks));
            env.Log(string.Format("ULTRAMAGNUS_{0}_BREAK: P{1} cleared {2} armor on P{3} -> applied {4}x 16.2% armor_break (10.0s)",
                tag, ap, armCnt, tp, stacks));
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            for (int s = 0; s < 4; s++)
            {
                _spBreakDone[playerIndex, s] = false;
                _spBurnDone[playerIndex, s] = false;
            }
            _lastIncomingEnergy[playerIndex] = false;
            _lastRangedDispelMs[playerIndex] = 0;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (entered && spLevel >= 1 && spLevel <= 3)
            {
                _spBreakDone[playerIndex, spLevel] = false;
                _spBurnDone[playerIndex, spLevel] = false;
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            // 1. 通天晓作为受击方：受到物理/能量攻击触发抗性切换
            if (Matches(ctx.TargetBotId))
            {
                int tpRecv = ctx.TargetIndex;
                if (tpRecv >= 0 && tpRecv < 2)
                {
                    bool isEnergy = CombatDamageRules.IsEnergyHit(ctx);
                    _lastIncomingEnergy[tpRecv] = isEnergy;
                    ShiftResist(tpRecv, isEnergy, isEnergy ? "受能量攻击" : "受物理攻击", env);
                }
            }

            // 2. 通天晓作为攻击方
            if (!Matches(ctx.AttackerBotId) || ctx.IsBlocked) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 2a. 普通远程命中 100% 驱散攻击/近战增益 (排除重击远程，100ms 节流确保单次仅驱散 1 层)
            if (ctx.IsRanged && ctx.SpecialIndex == 0 && !ctx.IsHeavy)
            {
                long nowMs = env.NowMs();
                if (_lastRangedDispelMs[ap] == 0 || nowMs - _lastRangedDispelMs[ap] >= 100)
                {
                    string disp;
                    if (DispelAtkOrMelee(tp, out disp, env))
                    {
                        _lastRangedDispelMs[ap] = nowMs;
                        env.ApplyBuff(tp, "ultramagnus_ranged_nullify", 0.5f);
                        env.Log(string.Format("ULTRAMAGNUS_RANGED_NULLIFY: P{0} dispelled '{1}' on P{2}", ap, disp, tp));
                    }
                }
            }

            // 2b. L4 物理抗性 / M2 能量抗性切换 (移除 IsLastHit 误判)
            if (!ctx.IsRanged && ctx.SpecialIndex == 0 && !ctx.IsHeavy)
            {
                bool isL4 = (ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex >= 3));
                bool isM2 = (ctx.ActionType == 2 && (env.GetComboMediumIndex(ap) >= 2 || ctx.HitIndex >= 1));
                if (isL4)
                    ShiftResist(ap, false, "L4命中", env);
                else if (isM2)
                    ShiftResist(ap, true, "M2命中", env);
            }

            // 2c. 重击 65% 概率燃烧 (80% ATK, 12s)
            if (ctx.SpecialIndex == 0 && (ctx.IsHeavy || ctx.ActionType == 4))
            {
                if (env.RandomFloat() < 0.65f)
                {
                    env.ApplyBuff(tp, "ultramagnus_heavy_burn", 12.0f);
                    env.Log(string.Format("ULTRAMAGNUS_HEAVY_BURN: P{0} applied 12.0s 80% burn to P{1}", ap, tp));
                }
            }

            // 2d. SP1: 50% 护甲穿透 + 移除所有护甲增益并按层数施加 16.2% 破甲 (保底 1 层)
            if (ctx.SpecialIndex == 1)
            {
                if (ctx.ArmorPenetration < 0.50f) ctx.ArmorPenetration = 0.50f;
                if (!_spBreakDone[ap, 1])
                {
                    _spBreakDone[ap, 1] = true;
                    ApplyShatterBreak(ap, tp, "ultramagnus_sp1_armor_break", "SP1", env);
                }
            }

            // 2e. SP2: 75% 隐式护甲穿透 + 第一击按物理抗性+5%/层 & 碎甲 + 第二击按能量抗性+5%/层 + 最后一击 65% 燃烧
            if (ctx.SpecialIndex == 2)
            {
                if (ctx.ArmorPenetration < 0.75f) ctx.ArmorPenetration = 0.75f;
                if (ctx.HitIndex == 0)
                {
                    int physStacks = Math.Min(10, env.CountBuffs(ap, "ultramagnus_phys_resist"));
                    if (physStacks > 0) ctx.ModifiedDamage *= (1.0f + 0.05f * physStacks);
                }
                else
                {
                    int energyStacks = Math.Min(10, env.CountBuffs(ap, "ultramagnus_energy_resist"));
                    if (energyStacks > 0) ctx.ModifiedDamage *= (1.0f + 0.05f * energyStacks);
                }
                if (!_spBreakDone[ap, 2] && ctx.HitIndex == 0 && !ctx.IsRanged)
                {
                    _spBreakDone[ap, 2] = true;
                    ApplyShatterBreak(ap, tp, "ultramagnus_sp2_armor_break", "SP2", env);
                }
                if (!_spBurnDone[ap, 2] && ctx.IsLastHit)
                {
                    _spBurnDone[ap, 2] = true;
                    if (env.RandomFloat() < 0.65f)
                    {
                        env.ApplyBuff(tp, "ultramagnus_sp2_burn", 12.0f);
                        env.Log(string.Format("ULTRAMAGNUS_SP2_BURN: P{0} applied 12.0s 80% burn to P{1}", ap, tp));
                    }
                }
            }

            // 2f. SP3: 100% 隐式护甲穿透 + 第一击碎甲 + 最后一击 65% 燃烧
            if (ctx.SpecialIndex == 3)
            {
                if (ctx.ArmorPenetration < 1.00f) ctx.ArmorPenetration = 1.00f;
                if (!_spBreakDone[ap, 3] && ctx.HitIndex == 0)
                {
                    _spBreakDone[ap, 3] = true;
                    ApplyShatterBreak(ap, tp, "ultramagnus_sp3_armor_break", "SP3", env);
                }
                if (!_spBurnDone[ap, 3] && ctx.IsLastHit)
                {
                    _spBurnDone[ap, 3] = true;
                    if (env.RandomFloat() < 0.65f)
                    {
                        env.ApplyBuff(tp, "ultramagnus_sp3_burn", 12.0f);
                        env.Log(string.Format("ULTRAMAGNUS_SP3_BURN: P{0} applied 12.0s 80% burn to P{1}", ap, tp));
                    }
                }
            }
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2) return finalDamage;
            if (!Matches(env.GetBotId(targetIndex))) return finalDamage;

            if (_lastIncomingEnergy[targetIndex])
            {
                int stacks = env.CountBuffs(targetIndex, "ultramagnus_energy_resist");
                if (stacks > 10) stacks = 10;
                if (stacks > 0) return finalDamage * (1.0f - 0.025f * (float)stacks);
            }
            else
            {
                int stacks = env.CountBuffs(targetIndex, "ultramagnus_phys_resist");
                if (stacks > 10) stacks = 10;
                if (stacks > 0) return finalDamage * (1.0f - 0.035f * (float)stacks);
            }
            return finalDamage;
        }
    }
}

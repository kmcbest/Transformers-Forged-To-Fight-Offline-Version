using System;

namespace Tftf.Skills.Bots
{
    // 漂移 (Drift / drift_cin_aoe) — ported 1:1 from skill_drift.c
    public sealed class DriftSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "drift_cin_aoe"; } }
        public override string DisplayNameZh { get { return "漂移"; } }

        private readonly int[] _combo = new int[2];
        private readonly int[] _focusLevel = new int[2]; // 0=无/蓄势(0..4), 1=集中(5+), 2=中度(10+), 3=高度(15+)
        private readonly long[] _evadeMs = new long[2];
        private readonly bool[] _evadeRes = new bool[2];
        private readonly long[,] _antiEvadeMs = new long[2, 2];
        private readonly bool[,] _antiEvadeRes = new bool[2, 2];

        private static bool IsOpponentBleeding(int driftP, ISkillBridge env)
        {
            int opp = 1 - driftP;
            return env.HasBuff(opp, "bleed") ||
                   env.HasBuff(opp, "dmg_bleed") ||
                   env.HasBuff(opp, "drift_sword_crit_bleed") ||
                   env.HasBuff(opp, "drift_sp1_bleed") ||
                   env.HasBuff(opp, "drift_sp2_bleed") ||
                   env.HasBuff(opp, "drift_sp3_bleed_multi") ||
                   env.HasBuff(opp, "drift_sp3_bleed_finisher");
        }

        private static void SyncEvadeBuff(int p, ISkillBridge env)
        {
            bool bleeding = IsOpponentBleeding(p, env);
            if (bleeding)
            {
                if (!env.HasBuff(p, "drift_evade_buff"))
                {
                    env.ApplyBuff(p, "drift_evade_buff", -1.0f);
                    env.Log("DRIFT: P" + p + " gained evade buff (opponent is bleeding)");
                }
            }
            else
            {
                if (env.HasBuff(p, "drift_evade_buff"))
                {
                    env.ConsumeBuff(p, "drift_evade_buff", 99);
                    env.Log("DRIFT: P" + p + " lost evade buff (opponent stopped bleeding)");
                }
            }
        }

        private static string FocusModForCombo(int combo, bool awakened)
        {
            if (combo >= 15 && awakened) return "drift_focus_bleed_boost";
            if (combo >= 10) return "drift_focus_crit_dmg";
            if (combo >= 5) return "drift_focus_crit_rate";
            if (combo >= 1) return "drift_focus_warmup";
            return null;
        }

        private void UpdateFocus(int driftP, ISkillBridge env)
        {
            int combo = _combo[driftP];
            int oldLevel = _focusLevel[driftP];
            bool awakened = env.GetSigLevel(driftP) > 0;
            int newLevel = 0;

            if (combo >= 15 && awakened) newLevel = 3;
            else if (combo >= 10) newLevel = 2;
            else if (combo >= 5) newLevel = 1;
            else newLevel = 0;

            _focusLevel[driftP] = newLevel;

            int targetStacks = (combo > 99) ? 99 : combo;
            string targetMod = FocusModForCombo(combo, awakened);

            if (combo <= 0)
            {
                env.ConsumeBuff(driftP, "drift_focus_warmup", 99);
                env.ConsumeBuff(driftP, "drift_focus_crit_rate", 99);
                env.ConsumeBuff(driftP, "drift_focus_crit_dmg", 99);
                env.ConsumeBuff(driftP, "drift_focus_bleed_boost", 99);
                env.ConsumeBuff(driftP, "drift_focus_crit_dmg_stat", 99);
                return;
            }

            // 同步隐藏 +45% 暴击伤害属性 buff (10 连击及 15+ 高度集中始终保留)
            if (newLevel >= 2)
            {
                if (!env.HasBuff(driftP, "drift_focus_crit_dmg_stat"))
                    env.ApplyBuff(driftP, "drift_focus_crit_dmg_stat", -1.0f);
            }
            else
            {
                if (env.HasBuff(driftP, "drift_focus_crit_dmg_stat"))
                    env.ConsumeBuff(driftP, "drift_focus_crit_dmg_stat", 99);
            }

            // 确认当前显示层的计数，若发生阶段/颜色切换则先清空旧颜色再重建计数器层数，确保只保留 1 个图标
            int curTargetCnt = targetMod != null ? env.CountBuffs(driftP, targetMod) : 0;
            bool needRebuild = false;
            if (newLevel != oldLevel) needRebuild = true;
            if (newLevel == 0 && (env.HasBuff(driftP, "drift_focus_crit_rate") ||
                                  env.HasBuff(driftP, "drift_focus_crit_dmg") ||
                                  env.HasBuff(driftP, "drift_focus_bleed_boost")))
            {
                needRebuild = true;
            }
            if (newLevel == 1 && env.HasBuff(driftP, "drift_focus_warmup")) needRebuild = true;
            if (newLevel == 2 && (env.HasBuff(driftP, "drift_focus_warmup") || env.HasBuff(driftP, "drift_focus_crit_rate"))) needRebuild = true;
            if (newLevel == 3 && (env.HasBuff(driftP, "drift_focus_warmup") || env.HasBuff(driftP, "drift_focus_crit_rate") || env.HasBuff(driftP, "drift_focus_crit_dmg"))) needRebuild = true;

            if (needRebuild)
            {
                env.ConsumeBuff(driftP, "drift_focus_warmup", 99);
                env.ConsumeBuff(driftP, "drift_focus_crit_rate", 99);
                env.ConsumeBuff(driftP, "drift_focus_crit_dmg", 99);
                env.ConsumeBuff(driftP, "drift_focus_bleed_boost", 99);
                curTargetCnt = 0;
            }

            if (targetMod != null && curTargetCnt < targetStacks)
            {
                int addN = targetStacks - curTargetCnt;
                for (int i = 0; i < addN; i++)
                    env.ApplyBuff(driftP, targetMod, -1.0f);
            }

            if (newLevel != oldLevel)
            {
                string who = driftP == 0 ? "漂移" : "敌方漂移";
                if (newLevel == 1)
                {
                    env.Overlay(string.Format("[{0}] {1}连击！进入集中状态 (+35%暴击几率, 克制85%规避)！", who, combo));
                    env.Log(string.Format("DRIFT: P{0} reached {1} combo -> Focus Level 1 (+35% crit rate, -85% evade)", driftP, combo));
                }
                else if (newLevel == 2)
                {
                    env.Overlay(string.Format("[{0}] {1}连击！进入中度集中 (+45%暴击伤害)！", who, combo));
                    env.Log(string.Format("DRIFT: P{0} reached {1} combo -> Focus Level 2 (+45% crit damage)", driftP, combo));
                }
                else if (newLevel == 3)
                {
                    env.Overlay(string.Format("[{0}] {1}连击！进入高度集中 (流血时长+150%)！", who, combo));
                    env.Log(string.Format("DRIFT: P{0} reached {1} combo -> Focus Level 3 (+150% bleed duration)", driftP, combo));
                }
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _combo[playerIndex] = 0;
                _focusLevel[playerIndex] = 0;
                _evadeMs[playerIndex] = 0;
                _evadeRes[playerIndex] = false;
                _antiEvadeMs[playerIndex, 0] = 0;
                _antiEvadeMs[playerIndex, 1] = 0;
                _antiEvadeRes[playerIndex, 0] = false;
                _antiEvadeRes[playerIndex, 1] = false;
                if (env != null)
                {
                    env.ConsumeBuff(playerIndex, "drift_evade_buff", 99);
                    env.ConsumeBuff(playerIndex, "drift_focus_warmup", 99);
                    env.ConsumeBuff(playerIndex, "drift_focus_crit_rate", 99);
                    env.ConsumeBuff(playerIndex, "drift_focus_crit_dmg", 99);
                    env.ConsumeBuff(playerIndex, "drift_focus_bleed_boost", 99);
                    env.ConsumeBuff(playerIndex, "drift_focus_crit_dmg_stat", 99);
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                SyncEvadeBuff(p, env);
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            if (_focusLevel[attackerIndex] >= 1)
            {
                bonus += 0.35f;
                return true;
            }
            return false;
        }

        public override bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || ctx == null || env == null) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            if (_focusLevel[attackerIndex] < 1) return false;

            int r = ctx.IsRanged ? 1 : 0;
            long nowMs = env.NowMs();
            if (_antiEvadeMs[attackerIndex, r] > 0 &&
                nowMs >= _antiEvadeMs[attackerIndex, r] &&
                (nowMs - _antiEvadeMs[attackerIndex, r]) < 80)
            {
                return _antiEvadeRes[attackerIndex, r];
            }

            float roll = env.RandomFloat();
            bool suppress = (roll < 0.85f);
            _antiEvadeMs[attackerIndex, r] = nowMs;
            _antiEvadeRes[attackerIndex, r] = suppress;
            if (suppress)
            {
                env.Log(string.Format("DRIFT: P{0} Focus suppressed P{1} evade (roll={2:0.00} < 0.85, ranged={3})",
                    attackerIndex, ctx.PlayerIndex, roll, r));
            }
            return suppress;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;

            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // A) 漂移被非格挡击中：连击直接归零 (兼容 SP3 与无硬直重击)
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
            {
                if (!ctx.IsBlocked && _combo[tp] > 0)
                {
                    env.Log(string.Format("DRIFT: P{0} struck (sp={1} blk=0), combo reset from {2} to 0",
                        tp, ctx.SpecialIndex, _combo[tp]));
                    _combo[tp] = 0;
                    UpdateFocus(tp, env);
                }
            }

            // B) 漂移作为进攻方命中
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && !ctx.IsBlocked)
            {
                // 重击命中且未达 5 击时直接获得 5 击进入集中，已在集中及更高阶段则 +1 层
                if (ctx.IsHeavy)
                {
                    if (_combo[ap] < 5)
                        _combo[ap] = 5;
                    else
                        _combo[ap]++;
                }
                else
                {
                    _combo[ap]++;
                }
                UpdateFocus(ap, env);

                // 所有漂移主动施加的流血均受高度集中 (+150% = 2.5x) 加成
                float durMult = (_focusLevel[ap] >= 3) ? 2.5f : 1.0f;

                // 1. 剑刃暴击：近战与远程暴击 65% 触发 2 秒 (高度集中 5 秒) 30% ATK 流血
                if (ctx.IsCrit && ctx.SpecialIndex == 0)
                {
                    if (env.RandomFloat() < 0.65f)
                    {
                        float dur = 2.0f * durMult;
                        env.ApplyBuff(tp, "drift_sword_crit_bleed", dur);
                        env.Log(string.Format("DRIFT: Sword crit applied drift_sword_crit_bleed ({0:0.0}s) to P{1}", dur, tp));
                    }
                }

                // 2. SP1：每击 85% 3 秒 (高度集中 7.5 秒) 45% ATK 流血
                if (ctx.SpecialIndex == 1)
                {
                    if (env.RandomFloat() < 0.85f)
                    {
                        float dur = 3.0f * durMult;
                        env.ApplyBuff(tp, "drift_sp1_bleed", dur);
                        env.Log(string.Format("DRIFT: SP1 hit={0} applied drift_sp1_bleed ({1:0.0}s) to P{2}",
                            ctx.HitIndex, dur, tp));
                    }
                }
                else if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                {
                    float dur = 10.0f * durMult;
                    env.ApplyBuff(tp, "drift_sp2_bleed", dur);
                    env.Log(string.Format("DRIFT: SP2 lastHit applied drift_sp2_bleed ({0:0.0}s) to P{1}", dur, tp));
                }
                else if (ctx.SpecialIndex == 3 && !ctx.IsLastHit)
                {
                    if (env.RandomFloat() < 0.60f)
                    {
                        float dur = 2.0f * durMult;
                        env.ApplyBuff(tp, "drift_sp3_bleed_multi", dur);
                        env.Log(string.Format("DRIFT: SP3 midHit applied drift_sp3_bleed_multi ({0:0.0}s) to P{1}", dur, tp));
                    }
                }
                else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                {
                    float dur = 10.0f * durMult;
                    env.ApplyBuff(tp, "drift_sp3_bleed_finisher", dur);
                    env.Log(string.Format("DRIFT: SP3 lastHit applied drift_sp3_bleed_finisher ({0:0.0}s) to P{1}", dur, tp));
                }

                SyncEvadeBuff(ap, env);
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (_combo[playerIndex] > 0)
            {
                env.Log(string.Format("DRIFT: P{0} was struck (hitreact), combo reset from {1} to 0",
                    playerIndex, _combo[playerIndex]));
                _combo[playerIndex] = 0;
                UpdateFocus(playerIndex, env);
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || env == null) return false;

            int defP = ctx.PlayerIndex;
            if (defP < 0 || defP >= 2) return false;

            if (Matches(ctx.BotId) && !ctx.IsRanged)
            {
                if (!IsOpponentBleeding(defP, env))
                {
                    evade = false;
                    return true;
                }

                long nowMs = env.NowMs();
                if (_evadeMs[defP] > 0 && nowMs >= _evadeMs[defP] && (nowMs - _evadeMs[defP]) < 80)
                {
                    evade = _evadeRes[defP];
                    return true;
                }

                float evadeChance = 0.10f; // 基础 10%
                int focusLvl = _focusLevel[defP];
                if (focusLvl == 1) evadeChance = 0.15f;
                else if (focusLvl == 2) evadeChance = 0.20f;
                else if (focusLvl >= 3) evadeChance = 0.25f;

                float roll = env.RandomFloat();
                bool passed = (roll < evadeChance);
                _evadeMs[defP] = nowMs;
                _evadeRes[defP] = passed;

                if (passed)
                {
                    evade = true;
                    env.Overlay(string.Format("[{0}] 剑意空蝉！近战规避 ({1:0}%)！",
                        defP == 0 ? "漂移" : "敌方漂移", evadeChance * 100.0f));
                    env.Log(string.Format("DRIFT: P{0} evaded melee vs bleeding opponent (chance={1:0.00}, roll={2:0.00})",
                        defP, evadeChance, roll));
                }
                else
                {
                    evade = false;
                    env.Log(string.Format("DRIFT: P{0} melee evade MISSED vs bleeding opponent (chance={1:0.00}, roll={2:0.00})",
                        defP, evadeChance, roll));
                }
                return true;
            }

            return false;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
            env.Log("DRIFT: P" + evaderIndex + " triggered green evade callout");
        }
    }
}

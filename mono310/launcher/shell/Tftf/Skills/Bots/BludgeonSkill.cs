using System;

namespace Tftf.Skills.Bots
{
    // 雷震 (Bludgeon / bludgeon_gs_rd20) — ported 1:1 from skill_bludgeon.c
    public sealed class BludgeonSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "bludgeon_gs_rd20"; } }
        public override string DisplayNameZh { get { return "雷震"; } }

        private readonly long[] _lastAttackStartMs = new long[2];
        private readonly int[] _attackActionType = new int[2];
        private readonly bool[] _attackConnected = new bool[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _lastAttackStartMs[playerIndex] = 0;
                _attackActionType[playerIndex] = 0;
                _attackConnected[playerIndex] = false;
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            long nowMs = env.NowMs();

            // 1. 重击启动时立即刷新身上所有护甲增益倒计时 (保持原层数不额外叠层)
            bool isHeavy = (actionType == 4 || actionType == 0x100 || actionType == 3);
            if (isHeavy)
            {
                int armCnt = env.CountBuffs(playerIndex, "bludgeon_crit_struck_armor");
                if (armCnt > 0)
                {
                    env.ConsumeBuff(playerIndex, "bludgeon_crit_struck_armor", armCnt);
                    for (int i = 0; i < armCnt; i++)
                    {
                        env.ApplyBuff(playerIndex, "bludgeon_crit_struck_armor", 7.0f);
                    }
                    env.Overlay(string.Format("[{0}] 极意霸斩！刷新 {1} 层护甲增益倒计时！",
                        playerIndex == 0 ? "雷震" : "敌方雷震", armCnt));
                    env.Log("BLUDGEON: P" + playerIndex + " started Heavy Attack -> refreshed " + armCnt + " armor stack(s) duration (7.0s)");
                }
            }

            _lastAttackStartMs[playerIndex] = nowMs;
            _attackActionType[playerIndex] = actionType;
            _attackConnected[playerIndex] = false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            int ap = ctx.AttackerIndex;
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId))
            {
                int tp = ctx.TargetIndex;
                _attackConnected[ap] = true;

                if (!ctx.IsBlocked && tp >= 0 && tp < 2)
                {
                    // 1. 钢铠法消耗：下一次暴击命中时消耗 +250% 暴伤增益
                    if (ctx.IsCrit && env.HasBuff(ap, "bludgeon_metallikato_crit_dmg"))
                    {
                        env.ConsumeBuff(ap, "bludgeon_metallikato_crit_dmg", 1);
                        env.Overlay(string.Format("[{0}] 钢铠法爆发！+250%暴击斩击！", ap == 0 ? "雷震" : "敌方雷震"));
                        env.Log("BLUDGEON: Metallikato consumed on critical hit by P" + ap + " (+250% crit damage proc)");
                    }

                    // 2. 剑刃暴击流血：SP1 全部 & SP2/SP3 除末击外 = 85%；其余暴击 = 25%，5秒 120% ATK
                    if (ctx.IsCrit)
                    {
                        bool isSpSword = (ctx.SpecialIndex == 1) ||
                                         ((ctx.SpecialIndex == 2 || ctx.SpecialIndex == 3) && !ctx.IsLastHit);
                        float bleedChance = isSpSword ? 0.85f : 0.25f;
                        string bleedMod = isSpSword ? "bludgeon_sp_crit_bleed" : "bludgeon_normal_crit_bleed";
                        if (env.RandomFloat() < bleedChance)
                        {
                            env.ApplyBuff(tp, bleedMod, 5.0f);
                            env.Log(string.Format("BLUDGEON_CRIT_BLEED: P{0} crit (sp={1} last={2} chance={3:0.00}) applied {4} to P{5}",
                                ap, ctx.SpecialIndex, ctx.IsLastHit ? 1 : 0, bleedChance, bleedMod, tp));
                        }
                    }

                    // 3. 重击 19% 眩晕 1.5 秒
                    if (ctx.IsHeavy && env.RandomFloat() < 0.19f)
                    {
                        env.StunPlayer(tp, 1.5f);
                        env.ApplyBuff(tp, "bludgeon_heavy_stun", 1.5f);
                        env.Log("BLUDGEON_HEAVY_STUN: P" + ap + " heavy stunned P" + tp + " for 1.5s");
                    }

                    // 4. SP1 末击：50% 几率施加 6 秒流血
                    if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
                    {
                        if (env.RandomFloat() < 0.50f)
                        {
                            env.ApplyBuff(tp, "bludgeon_sp1_bleed", 6.0f);
                            env.Log("BLUDGEON: SP1 lastHit applied bludgeon_sp1_bleed (6.0s) to P" + tp);
                        }
                    }

                    // 5. SP2 末击：64% 几率施加 2.5 秒眩晕
                    if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                    {
                        if (env.RandomFloat() < 0.64f)
                        {
                            env.StunPlayer(tp, 2.5f);
                            env.ApplyBuff(tp, "bludgeon_sp2_stun", 2.5f);
                            env.Log("BLUDGEON: SP2 lastHit applied bludgeon_sp2_stun (2.5s) to P" + tp);
                        }
                    }
                }
            }

            // 雷震作为防守方：被暴击命中时 60% 几率获得 7 秒 51% 护甲增益
            int defIdx = ctx.TargetIndex;
            if (defIdx >= 0 && defIdx < 2 && Matches(ctx.TargetBotId) && ctx.IsCrit && !ctx.IsBlocked)
            {
                if (env.RandomFloat() < 0.60f)
                {
                    env.ApplyBuff(defIdx, "bludgeon_crit_struck_armor", 7.0f);
                    env.Log("BLUDGEON: Struck crit by P" + ap + ", gained bludgeon_crit_struck_armor (7.0s) on P" + defIdx);
                }
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed) return;
            if (!Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            if (ap < 0 || ap >= 2 || env.GetSigLevel(ap) <= 0) return;

            // 近战攻击 (Light=1, Medium/Dash=2, Heavy=4) 落空生效；已持有时不叠加
            if (ctx.AttackLevel != 1 && ctx.AttackLevel != 2 && ctx.AttackLevel != 4) return;
            if (env.HasBuff(ap, "bludgeon_metallikato_crit_dmg")) return;

            env.ApplyBuff(ap, "bludgeon_metallikato_crit_dmg", -1.0f);
            env.Overlay(string.Format("[{0}] 近战落空！触发【钢铠法】(+250%下次暴伤)！", ap == 0 ? "雷震" : "敌方雷震"));
            env.Log(string.Format("BLUDGEON: P{0} melee attack missed (al={1} flags=0x{2:x}), granted Metallikato (+250% crit damage)",
                ap, ctx.AttackLevel, ctx.Flags));
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || entered || spLevel != 3) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            int tp = 1 - playerIndex;
            if (env.RandomFloat() < 0.90f)
            {
                env.StunPlayer(tp, 3.5f);
                env.ApplyBuff(tp, "bludgeon_sp3_stun", 3.5f);
                env.Log("BLUDGEON: SP3 finished applied bludgeon_sp3_stun (3.5s) to P" + tp);
            }
        }
    }
}

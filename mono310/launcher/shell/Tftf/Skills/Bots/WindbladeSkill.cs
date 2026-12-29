using System;

namespace Tftf.Skills.Bots
{
    // 风刃 (Windblade / windblade_gs) — ported 1:1 from skill_windblade.c
    public sealed class WindbladeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "windblade_gs"; } }
        public override string DisplayNameZh { get { return "风刃"; } }

        private readonly bool[] _isHeavyActive = new bool[2];
        private readonly long[] _heavyStartMs = new long[2];
        private readonly long[] _heavyEndMs = new long[2];
        private readonly long[] _pierceEndMs = new long[2];
        private readonly long[] _sp1LastShockMs = new long[2];

        private static bool HasTargetBleed(int p, ISkillBridge env)
        {
            return env.HasBuff(p, "bleed") ||
                   env.HasBuff(p, "dmg_bleed") ||
                   env.HasBuff(p, "windblade_crit_bleed");
        }

        // [2907] 剑刃暴击率 (+25% 仅近战/SP1/SP2) + [2908] 决心觉醒 (最高+25% 全攻击)
        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;

            float addBonus = 0.0f;
            // 剑刃攻击：近战 (Light=1, Medium=2, Heavy=3/4/0x100) + SP1(16) + SP2(32)；排除远程(8)与 SP3(64)
            bool isBlade = (atkLevel == 1 || atkLevel == 2 || atkLevel == 3 ||
                            atkLevel == 4 || atkLevel == 0x100 || atkLevel == 16 || atkLevel == 32);
            if (isBlade)
            {
                addBonus += 0.25f;
            }

            // 决心觉醒：随对手已损生命值最高 +25% 全攻击暴击率
            int oppIdx = 1 - attackerIndex;
            float oppHp = env.GetHpRatio(oppIdx);
            if (oppHp < 0.0f) oppHp = 0.0f;
            if (oppHp > 1.0f) oppHp = 1.0f;
            float lostHp = 1.0f - oppHp;
            float resBonus = (env.GetSigLevel(attackerIndex) > 0) ? (0.25f * lostHp) : 0.0f;
            addBonus += resBonus;

            bonus += addBonus;
            env.Log(string.Format("WINDBLADE_CRIT_MOD: P{0} al={1} blade={2} res=+{3:F1}% (opp_hp={4:F0}%) -> total_bonus=+{5:F1}%",
                attackerIndex, atkLevel, isBlade ? 1 : 0, resBonus * 100.0f, oppHp * 100.0f, addBonus * 100.0f));
            return addBonus > 0.0f;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            if (!Matches(ctx.AttackerBotId)) return;

            long nowMs = env.NowMs();
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;

            // 重击命中处理：重击已经命中，穿透保护随之结束，清除黄色图标
            if (ctx.IsHeavy)
            {
                _isHeavyActive[ap] = false;
                _heavyStartMs[ap] = 0;
                _heavyEndMs[ap] = 0;
                if (env.HasBuff(ap, "windblade_heavy_range_immune"))
                {
                    env.ConsumeBuff(ap, "windblade_heavy_range_immune", 99);
                }
            }

            // [2910] 护甲穿透增益生效中：无视对手 100% 护甲
            if (nowMs < _pierceEndMs[ap] || env.HasBuff(ap, "windblade_sp2_armor_pierce"))
            {
                if (ctx.ArmorPenetration < 1.0f)
                {
                    ctx.ArmorPenetration = 1.0f;
                }
                env.Log(string.Format("WINDBLADE_ARMOR_PEN_ACTIVE: P{0} attack bypassed 100% armor on P{1}", ap, tp));
            }

            // [2905] 被动：近战暴击流血 66% 几率 4 秒 DOT (68% ATK, 仅轻/中/重近战普攻)
            bool isBasicMelee = ctx.IsMelee || (ctx.SpecialIndex == 0 && ctx.IsHeavy && !ctx.IsRanged);
            if (!ctx.IsBlocked && ctx.IsCrit && isBasicMelee)
            {
                float roll = env.RandomFloat();
                float chance = 0.66f;
                if (roll < chance)
                {
                    env.Log(string.Format("ROLL_DICE_PASS: [风刃] 剑刃暴击流血 PASS! (Roll: {0:F1}% < {1:F1}%, mod=windblade_crit_bleed)",
                        roll * 100.0f, chance * 100.0f));
                    env.ApplyBuff(tp, "windblade_crit_bleed", 4.0f);
                    env.Overlay(string.Format("[{0}] 剑刃暴击！触发4秒流血！", ap == 0 ? "风刃" : "敌方风刃"));
                    env.Log(string.Format("WINDBLADE_BLEED: P{0} applied 4s bleed on P{1}", ap, tp));
                }
                else
                {
                    env.Log(string.Format("ROLL_DICE_FAIL: [风刃] 剑刃暴击流血 FAIL (Roll: {0:F1}% >= {1:F1}%, mod=windblade_crit_bleed)",
                        roll * 100.0f, chance * 100.0f));
                }
            }

            // [2920] 被动：流血远程眩晕 35% 几率 1.5 秒
            if (ctx.IsRanged && HasTargetBleed(tp, env))
            {
                uint suppressMask = HitResultFlagBits.Missed | HitResultFlagBits.Blocked |
                                    HitResultFlagBits.Avoided | HitResultFlagBits.Evaded;
                if (!env.IsSpecialAttacking(tp) && !env.IsUnstoppable(tp) && !ctx.IsBlocked &&
                    ((ctx.HitFlags & suppressMask) == 0))
                {
                    float roll = env.RandomFloat();
                    float chance = 0.35f;
                    if (roll < chance)
                    {
                        env.Log(string.Format("ROLL_DICE_PASS: [风刃] 远程流血眩晕 PASS! (Roll: {0:F1}% < {1:F1}%, mod=windblade_bleed_remote_stun)",
                            roll * 100.0f, chance * 100.0f));
                        env.StunPlayer(tp, 1.5f);
                        env.ApplyBuff(tp, "windblade_bleed_remote_stun", 1.5f);
                        env.Overlay(string.Format("[{0}] 流血压制！远程攻击命中眩晕1.5秒！", ap == 0 ? "风刃" : "敌方风刃"));
                        env.Log(string.Format("WINDBLADE_STUN: P{0} remote stunned bleeding P{1} for 1.5s", ap, tp));
                    }
                    else
                    {
                        env.Log(string.Format("ROLL_DICE_FAIL: [风刃] 远程流血眩晕 FAIL (Roll: {0:F1}% >= {1:F1}%, mod=windblade_bleed_remote_stun)",
                            roll * 100.0f, chance * 100.0f));
                    }
                }
                else
                {
                    env.Log(string.Format("WINDBLADE_STUN_SUPPRESSED: Target P{0} in Special/Unstoppable/Blocked/Non-hitstun state, stun suppressed", tp));
                }
            }

            // [2909] SP1：若对手身上有能量增益，全部驱散并施加攻击力 80% 即时伤害
            if (!ctx.IsBlocked && ctx.SpecialIndex == 1)
            {
                int powerStacks = 0;
                if (env.HasBuff(tp, "power_gain"))  powerStacks += env.CountBuffs(tp, "power_gain");
                if (env.HasBuff(tp, "power_flow"))  powerStacks += env.CountBuffs(tp, "power_flow");
                if (env.HasBuff(tp, "power_boost")) powerStacks += env.CountBuffs(tp, "power_boost");
                if (powerStacks > 0)
                {
                    env.ConsumeBuff(tp, "power_gain", powerStacks);
                    env.ConsumeBuff(tp, "power_flow", powerStacks);
                    env.ConsumeBuff(tp, "power_boost", powerStacks);
                    float atk = env.GetAttack(ap);
                    if (atk <= 0.0f) atk = 2583.0f;
                    float instantBurst = atk * 0.80f;
                    ctx.ModifiedDamage += instantBurst;
                    env.ApplyBuff(tp, "windblade_sp1_power_nullify", 0.5f);
                    env.Overlay(string.Format("[{0}] 能量驱散！驱散{1}层能量并追加80%攻击瞬伤！",
                        ap == 0 ? "风刃" : "敌方风刃", powerStacks));
                    env.Log(string.Format("WINDBLADE_NULLIFY: P{0} dispelled {1} power buffs on P{2}, +80% ATK bonus dmg={3:F1}",
                        ap, powerStacks, tp, instantBurst));
                }
            }

            // [2921] SP1：最后一击风暴喷发 6.0 秒震击 (60% ATK)
            if (!ctx.IsBlocked && ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                if (_sp1LastShockMs[ap] == 0 || (nowMs >= _sp1LastShockMs[ap] && nowMs - _sp1LastShockMs[ap] >= 2000))
                {
                    _sp1LastShockMs[ap] = nowMs;
                    env.ApplyBuff(tp, "windblade_sp1_shock", 6.0f);
                    env.Overlay(string.Format("[{0}] SP1 风暴喷发！施加6秒震击！", ap == 0 ? "风刃" : "敌方风刃"));
                    env.Log(string.Format("WINDBLADE_SHOCK: P{0} applied 6s storm shock on P{1} (single stack guaranteed)", ap, tp));
                }
            }

            // [2910] SP2：最后一击命中后获得护甲穿透 6.0 秒增益
            if (!ctx.IsBlocked && ctx.SpecialIndex == 2 && ctx.IsLastHit)
            {
                _pierceEndMs[ap] = nowMs + 6000;
                env.ApplyBuff(ap, "windblade_sp2_armor_pierce", 6.0f);
                env.Overlay(string.Format("[{0}] SP2 护甲穿透！6秒内所有攻击无视100%护甲！", ap == 0 ? "风刃" : "敌方风刃"));
                env.Log("WINDBLADE_PIERCE: P" + ap + " gained 6s 100% armor pierce");
            }
        }

        // [2922] SP3：终极技完成(结束退出)时 35% 几率 3.0 秒眩晕
        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || entered || spLevel != 3) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            int tp = 1 - playerIndex;
            float roll = env.RandomFloat();
            float chance = 0.35f;
            if (roll < chance)
            {
                env.Log(string.Format("ROLL_DICE_PASS: [风刃] SP3终极眩晕 PASS! (Roll: {0:F1}% < {1:F1}%, mod=windblade_sp3_stun)",
                    roll * 100.0f, chance * 100.0f));
                env.StunPlayer(tp, 3.0f);
                env.ApplyBuff(tp, "windblade_sp3_stun", 3.0f);
                env.Overlay(string.Format("[{0}] SP3 剑舞终结！造成3秒致命眩晕！", playerIndex == 0 ? "风刃" : "敌方风刃"));
                env.Log(string.Format("WINDBLADE_SP3_STUN: P{0} stunned P{1} for 3.0s", playerIndex, tp));
            }
            else
            {
                env.Log(string.Format("ROLL_DICE_FAIL: [风刃] SP3终极眩晕 FAIL (Roll: {0:F1}% >= {1:F1}%, mod=windblade_sp3_stun)",
                    roll * 100.0f, chance * 100.0f));
            }
        }

        // [2919] 被动：重击全程远程穿透 (100% 穿透远程普通与远程重击)
        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if ((actionType == 0x100 || actionType == 4) &&
                !_isHeavyActive[playerIndex] &&
                !env.HasBuff(playerIndex, "windblade_heavy_range_immune"))
            {
                long nowMs = env.NowMs();
                _isHeavyActive[playerIndex] = true;
                _heavyStartMs[playerIndex] = nowMs;
                _heavyEndMs[playerIndex] = nowMs + 1500;
                env.ApplyBuff(playerIndex, "windblade_heavy_range_immune", 1.5f);
                env.Log("WINDBLADE_HEAVY_START: P" + playerIndex + " started heavy attack, range penetration active");
            }
        }

        public override bool OnRangedPierceCheck(int playerIndex, int atkLevel, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (atkLevel != 8 && atkLevel != 4) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;
            return _isHeavyActive[playerIndex] ||
                   env.IsHeavyAttacking(playerIndex) ||
                   env.HasBuff(playerIndex, "windblade_heavy_range_immune");
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && ctx.AttackLevel == 4)
            {
                _isHeavyActive[ap] = false;
                _heavyStartMs[ap] = 0;
                _heavyEndMs[ap] = 0;
                if (env.HasBuff(ap, "windblade_heavy_range_immune"))
                {
                    env.ConsumeBuff(ap, "windblade_heavy_range_immune", 99);
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (_isHeavyActive[p])
                {
                    bool settled = (nowMs >= _heavyStartMs[p] && (nowMs - _heavyStartMs[p] >= 200));
                    if (nowMs >= _heavyEndMs[p] || (settled && !env.IsHeavyAttacking(p)))
                    {
                        _isHeavyActive[p] = false;
                        _heavyStartMs[p] = 0;
                        _heavyEndMs[p] = 0;
                        if (env.HasBuff(p, "windblade_heavy_range_immune"))
                        {
                            env.ConsumeBuff(p, "windblade_heavy_range_immune", 99);
                        }
                    }
                }
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _isHeavyActive[playerIndex] = false;
                _heavyStartMs[playerIndex] = 0;
                _heavyEndMs[playerIndex] = 0;
                _pierceEndMs[playerIndex] = 0;
                _sp1LastShockMs[playerIndex] = 0;
                if (env.HasBuff(playerIndex, "windblade_heavy_range_immune"))
                {
                    env.ConsumeBuff(playerIndex, "windblade_heavy_range_immune", 99);
                }
            }
        }
    }
}

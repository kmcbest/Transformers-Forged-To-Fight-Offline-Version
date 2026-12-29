using System;

namespace Tftf.Skills.Bots
{
    // 恐龙勇士 (Dinobot BW) — ported 1:1 from skill_dinobot.c
    public sealed class DinobotSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "dinobot_bw_kabam"; } }
        public override string DisplayNameZh { get { return "恐龙勇士"; } }

        private const long PerfectBlockMs = 380;

        private readonly int[] _unblockSwingRoll = new int[2];
        private readonly long[] _unblockSwingMs = new long[2];
        private readonly int[] _unblockBrokeGuard = new int[2];
        private readonly int[] _unblockAnnounced = new int[2];

        private static bool HasArmorBreak(int targetIndex, ISkillBridge env)
        {
            return env.HasBuff(targetIndex, "armor_break") ||
                   env.HasBuff(targetIndex, "dinobot_dash_block_break") ||
                   env.HasBuff(targetIndex, "dinobot_sp1_armor_break");
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _unblockSwingRoll[playerIndex] = 0;
                _unblockSwingMs[playerIndex] = 0;
                _unblockBrokeGuard[playerIndex] = 0;
                _unblockAnnounced[playerIndex] = 0;
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1) return;
            if (!Matches(env.GetBotId(playerIndex)) || env.GetSigLevel(playerIndex) <= 0) return;

            long nowMs = env.NowMs();
            // 防止 SP 启动同帧连续两次派发重复掷骰子
            if (_unblockSwingMs[playerIndex] > 0 && nowMs >= _unblockSwingMs[playerIndex] &&
                (nowMs - _unblockSwingMs[playerIndex] < 60))
            {
                return;
            }
            float roll = env.RandomFloat();
            _unblockSwingRoll[playerIndex] = (roll < 0.20f) ? 1 : 0;
            _unblockSwingMs[playerIndex] = nowMs;
            _unblockBrokeGuard[playerIndex] = 0;
            _unblockAnnounced[playerIndex] = 0;
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            if (ctx.IsLastHit || (ctx.AttackLevel & (1 | 2 | 4 | 8)) != 0)
            {
                int ap = ctx.AttackerIndex;
                if (ap >= 0 && ap < 2)
                {
                    _unblockSwingRoll[ap] = 0;
                    _unblockBrokeGuard[ap] = 0;
                    _unblockAnnounced[ap] = 0;
                }
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (!Matches(env.GetBotId(attackerIndex)) || env.GetSigLevel(attackerIndex) <= 0) return false;
            // 重击本身原生破防，不消耗或归功于觉醒“适者生存”
            if (env.IsHeavyAttacking(attackerIndex)) return false;

            int opp = 1 - attackerIndex;
            if (!HasArmorBreak(opp, env)) return false;
            if (env.GetBlockEnterMs(opp) == 0) return false;

            long nowMs = env.NowMs();
            if (_unblockSwingMs[attackerIndex] == 0 || nowMs < _unblockSwingMs[attackerIndex] ||
                (nowMs - _unblockSwingMs[attackerIndex] > 2500))
            {
                float roll = env.RandomFloat();
                _unblockSwingRoll[attackerIndex] = (roll < 0.20f) ? 1 : 0;
                _unblockSwingMs[attackerIndex] = nowMs;
                _unblockBrokeGuard[attackerIndex] = 0;
                _unblockAnnounced[attackerIndex] = 0;
            }

            if (_unblockSwingRoll[attackerIndex] == 1)
            {
                _unblockBrokeGuard[attackerIndex] = 1;
                unblockable = true;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ap < 0 || ap > 1 || tp < 0 || tp > 1) return;
            long nowMs = env.NowMs();

            // A) 恐龙勇士作为格挡防守方 (受击): 即时格挡精通、格挡反伤、格挡前冲破甲
            if (Matches(ctx.TargetBotId) && ctx.IsBlocked)
            {
                long blockStart = env.GetBlockEnterMs(tp);
                long heldMs = (blockStart > 0 && nowMs >= blockStart) ? (nowMs - blockStart) : 999999L;

                // 1. 即时格挡精通：380ms 内即时格挡降低格挡伤害 50%
                if (heldMs <= PerfectBlockMs)
                {
                    ctx.ModifiedDamage *= 0.50f;
                    env.Overlay("[" + (tp == 0 ? "恐龙勇士" : "敌方恐龙勇士") + "] 即时格挡！格挡伤害降低50%！");
                    env.Log("DINOBOT_WELL_TIMED_BLOCK: P" + tp + " well-timed block (held=" + heldMs + " ms <= " + PerfectBlockMs + "), blocked dmg -50%");
                }

                // 2. 格挡前冲 / 格挡近战判定
                long dashMs = env.GetLastDashMs(ap);
                bool isDash = (ctx.SpecialIndex == 0 && (env.IsDashAttacking(ap) || (dashMs > 0 && nowMs >= dashMs && nowMs - dashMs <= 750)));
                if (isDash)
                {
                    // 格挡前冲攻击：100% 施加 1 层 40% 破甲 9 秒
                    env.ApplyBuff(ap, "dinobot_dash_block_break", 9.0f);
                    // 格挡前冲攻击：100% 概率反向造成对手 20% 攻击力伤害
                    float oppAtk = env.GetAttack(ap);
                    if (oppAtk <= 0.0f) oppAtk = 3000.0f;
                    float reflectDmg = oppAtk * 0.20f;
                    env.DealDamage(ap, reflectDmg);
                    env.Overlay("[" + (tp == 0 ? "恐龙勇士" : "敌方恐龙勇士") + "] 格挡前冲！反弹20%伤害并施加破甲！");
                    env.Log("DINOBOT_DASH_BLOCK: P" + tp + " blocked Dash attack from P" + ap + " -> 40% Armor Break (9s) + reflect " + reflectDmg.ToString("F1"));
                }
                else if (!ctx.IsRanged)
                {
                    // 格挡近战攻击 (含SP近战)：60% 概率反向造成对手 10% 攻击力伤害
                    float roll = env.RandomFloat();
                    if (roll < 0.60f)
                    {
                        float oppAtk = env.GetAttack(ap);
                        if (oppAtk <= 0.0f) oppAtk = 3000.0f;
                        float reflectDmg = oppAtk * 0.10f;
                        env.DealDamage(ap, reflectDmg);
                        env.Overlay("[" + (tp == 0 ? "恐龙勇士" : "敌方恐龙勇士") + "] 格挡反伤！反弹10%近战伤害！");
                        env.Log("DINOBOT_MELEE_BLOCK: P" + tp + " blocked Melee attack from P" + ap + " (roll=" + roll.ToString("F2") + " < 0.60) -> reflect " + reflectDmg.ToString("F1"));
                    }
                    else
                    {
                        env.Log("DINOBOT_MELEE_BLOCK_MISS: P" + tp + " blocked Melee from P" + ap + " (roll=" + roll.ToString("F2") + " >= 0.60)");
                    }
                }
            }

            // B) 恐龙勇士作为进攻方 (Attacker): 护甲穿透、SP3 中段修复、适者生存
            if (Matches(ctx.AttackerBotId))
            {
                // 1. [被动 - 护甲穿透]: 近战攻击 (含SP近战 65%), 近战暴击 (100%)
                if (!ctx.IsRanged)
                {
                    float pierce = ctx.IsCrit ? 1.00f : 0.65f;
                    if (ctx.ArmorPenetration < pierce)
                    {
                        ctx.ArmorPenetration = pierce;
                    }
                    env.Log("DINOBOT_ARMOR_PIERCE: P" + ap + " melee hit (crit=" + (ctx.IsCrit ? 1 : 0) + ") -> armor_penetration=" + ctx.ArmorPenetration.ToString("F2"));
                }

                // 2. [SP3 - 修复]: 仅咬击段 (hit_index == 1, 2, 3) 每击 50% 概率 4s 修复 3% 最大生命值
                if (ctx.SpecialIndex == 3 && !ctx.IsBlocked)
                {
                    if (ctx.HitIndex >= 1 && ctx.HitIndex <= 3)
                    {
                        float roll = env.RandomFloat();
                        if (roll < 0.50f)
                        {
                            env.ApplyBuff(ap, "dinobot_sp3_repair", 4.0f);
                            env.Log("DINOBOT_SP3_REPAIR: P" + ap + " bite hit=" + ctx.HitIndex + " gained 4s repair (roll=" + roll.ToString("F2") + " < 0.50)");
                        }
                        else
                        {
                            env.Log("DINOBOT_SP3_REPAIR_MISS: P" + ap + " bite hit=" + ctx.HitIndex + " roll=" + roll.ToString("F2") + " >= 0.50");
                        }
                    }
                    else
                    {
                        env.Log("DINOBOT_SP3_REPAIR_SKIP: P" + ap + " skipped non-bite hit (hit=" + ctx.HitIndex + " last=" + (ctx.IsLastHit ? 1 : 0) + ")");
                    }
                }

                // 3. [觉醒 - 适者生存]: 对手破甲状态下格挡 -> 20% 真实不可防御 / 否则格挡伤害提高 20%
                if (env.GetSigLevel(ap) > 0 && HasArmorBreak(tp, env))
                {
                    if (ctx.IsBlocked)
                    {
                        ctx.ModifiedDamage *= 1.20f;
                        env.Log("DINOBOT_SIG_BLOCK_DMG: P" + ap + " blocked dmg +20% vs Armor-Broken P" + tp + " (dmg=" + ctx.ModifiedDamage.ToString("F1") + ")");
                    }
                    else if (!ctx.IsHeavy && _unblockBrokeGuard[ap] == 1 && _unblockAnnounced[ap] == 0)
                    {
                        _unblockAnnounced[ap] = 1;
                        _unblockBrokeGuard[ap] = 0;
                        env.ApplyBuff(ap, "dinobot_sig_callout", 0.8f);
                        env.Overlay("[" + (ap == 0 ? "恐龙勇士" : "敌方恐龙勇士") + "] 适者生存！不可防御破防！");
                        env.Log("DINOBOT_SIG_UNBLOCKABLE: P" + ap + " landed unblockable hit on Armor-Broken P" + tp + " (sp=" + ctx.SpecialIndex + " hit=" + ctx.HitIndex + " blk=0)");
                    }
                }
            }
        }
    }
}

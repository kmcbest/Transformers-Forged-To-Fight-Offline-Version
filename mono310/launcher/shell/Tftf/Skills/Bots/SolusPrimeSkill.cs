using System;

namespace Tftf.Skills.Bots
{
    // 赛天骄 (Solus Prime / solus_gs) — 十三天元·科技系，五符文序列刻印 + 蓝紫护盾 + 天元印记
    public sealed class SolusPrimeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "solus"; } }
        public override string DisplayNameZh { get { return "赛天骄"; } }

        private const int SeqCap = 8;
        private readonly char[,] _seqKind = new char[2, SeqCap];
        private readonly long[,] _seqMs = new long[2, SeqCap];
        private readonly int[] _seqLen = new int[2];

        private readonly bool[] _forbiddenUsed = new bool[2];
        private readonly long[] _flowingHealEndMs = new long[2];
        private readonly bool[] _directHitPending = new bool[2];
        private readonly bool[] _lastHitWasMelee = new bool[2];
        private readonly float[] _lastAttackerAtk = new float[2];
        private readonly bool[] _isHeavyActive = new bool[2];
        private readonly long[] _heavyStartMs = new long[2];
        private readonly long[] _heavyEndMs = new long[2];
        private readonly long[] _lastBlueShieldGrantMs = new long[2];

        private static readonly string[] BurnIds = new string[]
        {
            "dmg_burn", "burn", "incinerate"
        };

        private void ClearSeq(int p)
        {
            _seqLen[p] = 0;
        }

        private void PushSeq(int p, char kind, long nowMs)
        {
            if (_seqLen[p] > 0)
            {
                long prevMs = _seqMs[p, _seqLen[p] - 1];
                if (nowMs - prevMs > 2600)
                    _seqLen[p] = 0;
            }
            if (_seqLen[p] >= SeqCap)
            {
                for (int i = 1; i < SeqCap; i++)
                {
                    _seqKind[p, i - 1] = _seqKind[p, i];
                    _seqMs[p, i - 1] = _seqMs[p, i];
                }
                _seqLen[p] = SeqCap - 1;
            }
            _seqKind[p, _seqLen[p]] = kind;
            _seqMs[p, _seqLen[p]] = nowMs;
            _seqLen[p]++;
        }

        private bool EndsWith(int p, string pattern)
        {
            int n = pattern.Length;
            if (_seqLen[p] < n) return false;
            int offset = _seqLen[p] - n;
            for (int i = 0; i < n; i++)
                if (_seqKind[p, offset + i] != pattern[i]) return false;
            return true;
        }

        private static bool HasAnySolusRune(int targetIdx, ISkillBridge env)
        {
            return env.HasBuff(targetIdx, "solus_rune_eternal_night") ||
                   env.HasBuff(targetIdx, "solus_rune_anti_crit") ||
                   env.HasBuff(targetIdx, "solus_rune_forbidden") ||
                   env.HasBuff(targetIdx, "solus_rune_nightingale");
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _seqLen[playerIndex] = 0;
            _forbiddenUsed[playerIndex] = false;
            _flowingHealEndMs[playerIndex] = 0;
            _directHitPending[playerIndex] = false;
            _lastHitWasMelee[playerIndex] = false;
            _lastAttackerAtk[playerIndex] = 0f;
            _isHeavyActive[playerIndex] = false;
            _heavyStartMs[playerIndex] = 0;
            _heavyEndMs[playerIndex] = 0;
            _lastBlueShieldGrantMs[playerIndex] = 0;
            if (env.HasBuff(playerIndex, "solus_heavy_range_immune"))
                env.ConsumeBuff(playerIndex, "solus_heavy_range_immune", 99);
        }

        private void TryGrantBlueShield(int solusIdx, long nowMs, ISkillBridge env)
        {
            if (solusIdx < 0 || solusIdx >= 2) return;
            if (_lastBlueShieldGrantMs[solusIdx] > 0 && nowMs >= _lastBlueShieldGrantMs[solusIdx] &&
                (nowMs - _lastBlueShieldGrantMs[solusIdx]) < 800)
                return;
            if (env.CountBuffs(solusIdx, "solus_blue_shield") >= 3)
                return;
            _lastBlueShieldGrantMs[solusIdx] = nowMs;
            env.ApplyBuff(solusIdx, "solus_blue_shield", -1.0f);
            env.Log("SOLUS_SHIELD: P" + solusIdx + " evaded opponent melee -> +1 blue shield");
        }

        public override void OnOpponentAttackStart(int opponentIndex, int actionType, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2) return;
            int solusIdx = 1 - opponentIndex;
            if (!Matches(env.GetBotId(solusIdx))) return;
            long nowMs = env.NowMs();
            if (actionType == 1 || actionType == 2 || actionType == 4 ||
                env.IsMeleeAttacking(opponentIndex) || env.IsDashing(opponentIndex))
            {
                long lastBack = env.GetLastBackdashMs(solusIdx);
                if (lastBack > 0 && nowMs >= lastBack && (nowMs - lastBack <= 650))
                    TryGrantBlueShield(solusIdx, nowMs, env);
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if ((actionType == 0x100 || actionType == 4) &&
                !_isHeavyActive[playerIndex] &&
                !env.HasBuff(playerIndex, "solus_heavy_range_immune"))
            {
                long nowMs = env.NowMs();
                _isHeavyActive[playerIndex] = true;
                _heavyStartMs[playerIndex] = nowMs;
                _heavyEndMs[playerIndex] = nowMs + 1500;
                env.ApplyBuff(playerIndex, "solus_heavy_range_immune", 1.5f);
                env.Log("SOLUS_HEAVY_START: P" + playerIndex + " started heavy attack, range penetration active");
            }
        }

        public override bool OnRangedPierceCheck(int playerIndex, int atkLevel, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (atkLevel != 8 && atkLevel != 4) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;
            return _isHeavyActive[playerIndex] ||
                   env.IsHeavyAttacking(playerIndex) ||
                   env.HasBuff(playerIndex, "solus_heavy_range_immune");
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
                if (env.HasBuff(ap, "solus_heavy_range_immune"))
                    env.ConsumeBuff(ap, "solus_heavy_range_immune", 99);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (_isHeavyActive[p])
                {
                    bool settled = (nowMs >= _heavyStartMs[p] && (nowMs - _heavyStartMs[p] >= 200));
                    if (nowMs >= _heavyEndMs[p] || (settled && !env.IsHeavyAttacking(p)))
                    {
                        _isHeavyActive[p] = false;
                        _heavyStartMs[p] = 0;
                        _heavyEndMs[p] = 0;
                        if (env.HasBuff(p, "solus_heavy_range_immune"))
                            env.ConsumeBuff(p, "solus_heavy_range_immune", 99);
                    }
                }
                if (_flowingHealEndMs[p] > 0 && nowMs >= _flowingHealEndMs[p])
                {
                    _flowingHealEndMs[p] = 0;
                    env.ConsumeBuff(p, "solus_rune_flowing_legacy", 99);
                    env.ApplyBuff(p, "solus_rune_flowing_cd", 6.0f);
                    env.Log("SOLUS_FLOWING_END: P" + p + " 3s heal ended -> 6s -50% resistance & cooldown");
                }
            }
        }

        public override void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (isSidestep) return;

            long nowMs = env.NowMs();
            int opp = 1 - playerIndex;
            long oppDashMs = env.GetLastDashMs(opp);
            long oppMeleeMs = env.GetLastMeleeMs(opp);
            bool oppMeleeActive = env.IsMeleeAttacking(opp) || env.IsDashing(opp) ||
                (oppMeleeMs > 0 && nowMs >= oppMeleeMs && (nowMs - oppMeleeMs <= 650)) ||
                (oppDashMs > 0 && nowMs >= oppDashMs && (nowMs - oppDashMs <= 650));
            if (oppMeleeActive)
                TryGrantBlueShield(playerIndex, nowMs, env);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            int opp = 1 - playerIndex;
            if (entered)
            {
                ClearSeq(playerIndex);
                if (spLevel == 1)
                {
                    bool purified = false;
                    for (int i = 0; i < BurnIds.Length; i++)
                    {
                        if (env.HasBuff(playerIndex, BurnIds[i]))
                        {
                            env.ConsumeBuff(playerIndex, BurnIds[i], 99);
                            purified = true;
                        }
                    }
                    if (purified)
                        env.ApplyBuff(playerIndex, "solus_sp1_purify", 0.5f);
                }
            }
            else if (spLevel == 3)
            {
                // SP3 结束回主镜头：获得 3 层能量晶体护盾（紫盾） + 对对手施加夜莺符文并弹出头顶符文
                for (int i = 0; i < 3; i++)
                {
                    if (env.CountBuffs(playerIndex, "solus_purple_shield") < 5)
                        env.ApplyBuff(playerIndex, "solus_purple_shield", -1.0f);
                }
                if (!env.HasBuff(opp, "solus_rune_nightingale"))
                {
                    env.ApplyBuff(opp, "solus_rune_nightingale", 20.0f);
                    env.SpawnRunePopup(opp, "nightingale");
                }
                env.Log("SOLUS_SP3_END: P" + playerIndex + " +3 purple shields & nightingale rune on P" + opp);
            }
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (!entered || opponentIndex < 0 || opponentIndex >= 2) return;
            int solusIdx = 1 - opponentIndex;
            if (!Matches(env.GetBotId(solusIdx))) return;

            // 禁断符文：对手使用 SP2 后解除
            if (spLevel == 2 && env.HasBuff(opponentIndex, "solus_rune_forbidden"))
            {
                env.ConsumeBuff(opponentIndex, "solus_rune_forbidden", 99);
                env.ConsumeBuff(opponentIndex, "gp_disable_sp3_silent", 99);
                env.Log("SOLUS_FORBIDDEN_CLEAR: P" + opponentIndex + " cast SP2 -> forbidden rune cleared");
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;

            // 防暴符文：携带防暴符文的攻击者禁止触发暴击
            if (env.HasBuff(attackerIndex, "solus_rune_anti_crit"))
            {
                bonus = -10.0f;
                return true;
            }

            // 赛天骄 SP2 末击暴击几率 +90%
            if (Matches(env.GetBotId(attackerIndex)) && atkLevel == 32 && isLastHit)
            {
                bonus += 0.90f;
                return true;
            }
            return false;
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            int tgt = ctx.TargetPlayerIndex;
            string mid = ctx.ModifierId;

            // 火种源庇护：赛天骄免疫黑暗燃烧
            if (tgt >= 0 && tgt < 2 && Matches(env.GetBotId(tgt)))
            {
                if (mid.IndexOf("dark_burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    mid.IndexOf("darkburn", StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    ctx.AllowApplication = false;
                    return true;
                }
            }

            // 永夜符文：禁止目标获得回血/修复/不朽/复活类 Buff
            if (tgt >= 0 && tgt < 2 && env.HasBuff(tgt, "solus_rune_eternal_night"))
            {
                if (!mid.StartsWith("solus_", StringComparison.OrdinalIgnoreCase) &&
                    (mid.IndexOf("heal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                     mid.IndexOf("repair", StringComparison.OrdinalIgnoreCase) >= 0 ||
                     mid.IndexOf("regen", StringComparison.OrdinalIgnoreCase) >= 0 ||
                     mid.IndexOf("immortal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                     mid.IndexOf("revive", StringComparison.OrdinalIgnoreCase) >= 0))
                {
                    if (mid.IndexOf("heal_block", StringComparison.OrdinalIgnoreCase) < 0 &&
                        mid.IndexOf("healblock", StringComparison.OrdinalIgnoreCase) < 0)
                    {
                        ctx.AllowApplication = false;
                        return true;
                    }
                }
            }
            return false;
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return finalDamage;
            if (finalDamage <= 0f) return finalDamage;

            bool isDirect = _directHitPending[targetIndex];
            _directHitPending[targetIndex] = false;
            int opp = 1 - targetIndex;
            long nowMs = env.NowMs();

            // 签名【天元印记】：<30% HP 且对手存在任意符文，受到的 DOT 伤害转为等量回血（受修复阻止限制）
            if (!isDirect)
            {
                float hpR = env.GetHpRatio(targetIndex);
                if (env.GetSigLevel(targetIndex) > 0 && hpR > 0f && hpR < 0.30f && HasAnySolusRune(opp, env) &&
                    !env.HasBuff(targetIndex, "heal_block") && !env.HasBuff(targetIndex, "healblock"))
                {
                    env.Heal(targetIndex, finalDamage);
                    env.ApplyBuff(targetIndex, "solus_sig_dot_heal", 0.8f);
                    return 0f;
                }
                return finalDamage;
            }

            // 流芳符文 3s 回血窗口：受击不扣血反而回血（每次不超过赛天骄攻击力 200%）
            if (_flowingHealEndMs[targetIndex] > 0 && nowMs < _flowingHealEndMs[targetIndex])
            {
                float cap = env.GetAttack(targetIndex) * 2.0f;
                float healAmt = cap > 0f ? Math.Min(finalDamage, cap) : finalDamage;
                env.Heal(targetIndex, healAmt);
                return 0f;
            }

            // 紫色能量晶体护盾：首次被攻击触发 3s 流芳倒计时并回血
            if (env.HasBuff(targetIndex, "solus_purple_shield"))
            {
                env.ConsumeBuff(targetIndex, "solus_purple_shield", 1);
                _flowingHealEndMs[targetIndex] = nowMs + 3000;
                env.ApplyBuff(targetIndex, "solus_rune_flowing_legacy", 3.0f);
                float cap = env.GetAttack(targetIndex) * 2.0f;
                float healAmt = cap > 0f ? Math.Min(finalDamage, cap) : finalDamage;
                env.Heal(targetIndex, healAmt);
                env.Log("SOLUS_PURPLE_TRIGGER: P" + targetIndex + " purple shield -> 3s heal window");
                return 0f;
            }

            // 蓝色减伤护盾：单次伤害上限 = 对手攻击力 * 80%；被近战命中消耗 1 层
            if (env.HasBuff(targetIndex, "solus_blue_shield"))
            {
                float oppAtk = _lastAttackerAtk[targetIndex] > 0f ? _lastAttackerAtk[targetIndex] : env.GetAttack(opp);
                float limit = oppAtk > 0f ? (oppAtk * 0.80f) : finalDamage;
                if (_lastHitWasMelee[targetIndex])
                    env.ConsumeBuff(targetIndex, "solus_blue_shield", 1);
                return finalDamage > limit ? limit : finalDamage;
            }

            return finalDamage;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            long nowMs = env.NowMs();

            // 1. 赛天骄作为受击方
            if (Matches(ctx.TargetBotId))
            {
                _directHitPending[tp] = true;
                _lastHitWasMelee[tp] = !ctx.IsRanged;
                _lastAttackerAtk[tp] = env.GetAttack(ap);

                // 被特殊技击中：解除对手身上的永夜符文与防暴符文
                if (ctx.SpecialIndex > 0 && !ctx.IsBlocked)
                {
                    if (env.HasBuff(ap, "solus_rune_eternal_night"))
                        env.ConsumeBuff(ap, "solus_rune_eternal_night", 99);
                    if (env.HasBuff(ap, "solus_rune_anti_crit"))
                        env.ConsumeBuff(ap, "solus_rune_anti_crit", 99);
                }

                // 流芳结束后 6s 抗性降低 50%
                if (env.HasBuff(tp, "solus_rune_flowing_cd"))
                    ctx.ModifiedDamage *= 1.50f;
            }

            // 2. 赛天骄作为攻击方
            if (!Matches(ctx.AttackerBotId)) return;

            if (ctx.IsHeavy)
            {
                _isHeavyActive[ap] = false;
                _heavyStartMs[ap] = 0;
                _heavyEndMs[ap] = 0;
                if (env.HasBuff(ap, "solus_heavy_range_immune"))
                    env.ConsumeBuff(ap, "solus_heavy_range_immune", 99);
            }

            // 宿命之敌：对抗震天尊攻击评分 +20%
            if (!string.IsNullOrEmpty(ctx.TargetBotId) &&
                ctx.TargetBotId.IndexOf("megatronus", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                ctx.ModifiedDamage *= 1.20f;
            }

            // 夜莺符文斩杀：对手生命值低于 10% 时被赛天骄任意特殊技命中立即秒杀
            if (ctx.SpecialIndex > 0 && !ctx.IsBlocked &&
                env.HasBuff(tp, "solus_rune_nightingale") &&
                env.GetHpRatio(tp) > 0f && env.GetHpRatio(tp) < 0.10f)
            {
                env.ApplyBuff(tp, "solus_nightingale_execute", 0.8f);
                ctx.ModifiedDamage = Math.Max(ctx.ModifiedDamage, env.GetMaxHp(tp) * 2.0f);
                env.Log("SOLUS_NIGHTINGALE_EXECUTE: P" + tp + " HP<10% executed by SP" + ctx.SpecialIndex);
                return;
            }

            if (ctx.IsBlocked) return;

            // SP1 末击：6s 60% 震击 + 1%/s 能量流失
            if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "solus_sp1_shock", 6.0f);
                env.SetPowerLeak(tp, 6000, 0.03f);
            }
            // SP2 末击：6s 能量锁定
            else if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "solus_sp2_power_lock", 6.0f);
                env.SetPowerLock(tp, 6000);
            }
            // 远程暴击：5s 45% 震击 + 0.87%/s 能量流失
            else if (ctx.SpecialIndex == 0 && ctx.IsRanged && ctx.IsCrit)
            {
                env.ApplyBuff(tp, "solus_ranged_crit_shock", 5.0f);
                env.SetPowerLeak(tp, 5000, 0.0261f);
            }

            // 普通攻击序列识别（5 种符文刻印）
            if (ctx.SpecialIndex == 0 && !ctx.IsHeavy)
            {
                char k = '\0';
                if (ctx.IsRanged) k = 'R';
                else if (ctx.ActionType == 2) k = 'M';
                else if (ctx.ActionType == 1) k = 'L';
                if (k == '\0') return;

                PushSeq(ap, k, nowMs);

                // 1) 流芳符文：M-L-L-L-L (5 hit)
                if (EndsWith(ap, "MLLLL"))
                {
                    if (!env.HasBuff(ap, "solus_rune_flowing_cd") && env.HasBuff(ap, "solus_blue_shield"))
                    {
                        env.ConsumeBuff(ap, "solus_blue_shield", 1);
                        if (env.CountBuffs(ap, "solus_purple_shield") < 5)
                            env.ApplyBuff(ap, "solus_purple_shield", -1.0f);
                        env.SpawnRunePopup(ap, "flowing_legacy");
                        env.Log("SOLUS_RUNE: P" + ap + " MLLLL -> Flowing Legacy (blue -> purple shield)");
                    }
                    ClearSeq(ap);
                }
                // 2) 永夜符文：M-L-L-M
                else if (EndsWith(ap, "MLLM"))
                {
                    env.ApplyBuff(tp, "solus_rune_eternal_night", -1.0f);
                    env.SpawnRunePopup(tp, "eternal_night");
                    env.Log("SOLUS_RUNE: P" + ap + " MLLM -> Eternal Night on P" + tp);
                    ClearSeq(ap);
                }
                // 3) 禁断符文：L-M-L-M
                else if (EndsWith(ap, "LMLM"))
                {
                    if (!_forbiddenUsed[ap] && env.GetMana(tp) >= 2.999f)
                    {
                        _forbiddenUsed[ap] = true;
                        env.ApplyBuff(tp, "solus_rune_forbidden", -1.0f);
                        env.ApplyBuff(tp, "gp_disable_sp3_silent", -1.0f);
                        env.SetSpecialLock(tp, 4, 60000);
                        env.SpawnRunePopup(tp, "forbidden");
                        env.Log("SOLUS_RUNE: P" + ap + " LMLM -> Forbidden Rune on P" + tp);
                    }
                    ClearSeq(ap);
                }
                // 4) 防暴符文：R-M-L (R1 到 M1 间隔 <= 500ms，且 R1 前不能连打 R)
                else if (EndsWith(ap, "RML"))
                {
                    int idxR = _seqLen[ap] - 3;
                    int idxM = _seqLen[ap] - 2;
                    bool precededByR = (idxR > 0 && _seqKind[ap, idxR - 1] == 'R');
                    if (!precededByR && (_seqMs[ap, idxM] - _seqMs[ap, idxR]) <= 500)
                    {
                        env.ApplyBuff(tp, "solus_rune_anti_crit", -1.0f);
                        env.SpawnRunePopup(tp, "anti_crit");
                        env.Log("SOLUS_RUNE: P" + ap + " RML (<=500ms) -> Anti-Crit Rune on P" + tp);
                        ClearSeq(ap);
                    }
                }
                // 5) 夜莺符文：R-R-R (20s 不可刷新)
                else if (EndsWith(ap, "RRR"))
                {
                    if (!env.HasBuff(tp, "solus_rune_nightingale"))
                    {
                        env.ApplyBuff(tp, "solus_rune_nightingale", 20.0f);
                        env.SpawnRunePopup(tp, "nightingale");
                        env.Log("SOLUS_RUNE: P" + ap + " RRR -> Nightingale Rune (20s) on P" + tp);
                    }
                    ClearSeq(ap);
                }
            }
        }
    }
}

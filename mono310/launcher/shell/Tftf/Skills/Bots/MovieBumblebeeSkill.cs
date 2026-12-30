using System;

namespace Tftf.Skills.Bots
{
    // 电影大黄蜂 (Movie Bumblebee / bumblebee_cin_dotm)
    public sealed class MovieBumblebeeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "bumblebee_cin_dotm"; } }
        public override string DisplayNameZh { get { return "电影大黄蜂"; } }

        private const long SwitchMs = 1260;
        private const float SwitchSec = 1.26f;

        private readonly int[] _mode = new int[2]; // 0=Melee, 1=Ranged
        private readonly int[] _targetMode = new int[2];
        private readonly long[] _switchEndMs = new long[2];
        private readonly long[] _evadeMeleeMs = new long[2];
        private readonly long[] _evadeRangedMs = new long[2];
        private readonly bool[] _evadeMeleeRes = new bool[2];
        private readonly bool[] _evadeRangedRes = new bool[2];
        private readonly long[] _sigDodgeCdMs = new long[2];
        private readonly bool[] _applyingCalib = new bool[2];

        private static bool TargetHasArmor(int tp, ISkillBridge env)
        {
            return env.HasBuff(tp, "armor_up") || env.HasBuff(tp, "armor_buff") ||
                   env.HasBuff(tp, "block_armor") || env.HasBuff(tp, "tank_armor") ||
                   env.HasBuff(tp, "sw_armor") || env.HasBuff(tp, "innate_armor") ||
                   env.HasBuff(tp, "passive_armor") || env.HasBuff(tp, "sp2_armor") ||
                   env.HasBuff(tp, "sp3_armor") || env.HasBuff(tp, "hit_armor") ||
                   env.HasBuff(tp, "struck_armor") || env.HasBuff(tp, "heavy_armor");
        }

        private void GrantAlacrityAtk(int beeIdx, ISkillBridge env)
        {
            if (beeIdx < 0 || beeIdx >= 2 || !Matches(env.GetBotId(beeIdx)) || env.GetSigLevel(beeIdx) <= 0) return;
            long nowMs = env.NowMs();
            if (_sigDodgeCdMs[beeIdx] > 0 && nowMs < _sigDodgeCdMs[beeIdx] + 500) return;
            _sigDodgeCdMs[beeIdx] = nowMs;

            if (env.HasBuff(beeIdx, "bumblebee_cin_dotm_sig_atk"))
                env.ConsumeBuff(beeIdx, "bumblebee_cin_dotm_sig_atk", 99);
            env.ApplyBuff(beeIdx, "bumblebee_cin_dotm_sig_atk", 5.0f);
        }

        private void UpdateCalibrationState(int p, long nowMs, ISkillBridge env)
        {
            if (_switchEndMs[p] > 0 && nowMs >= _switchEndMs[p])
            {
                _mode[p] = _targetMode[p];
                _switchEndMs[p] = 0;
                _applyingCalib[p] = true;
                if (_mode[p] == 0)
                {
                    env.ConsumeBuff(p, "bumblebee_cin_dotm_calib_melee_cd", 99);
                    env.ApplyBuff(p, "bumblebee_cin_dotm_calib_melee", -1.0f);
                }
                else
                {
                    env.ConsumeBuff(p, "bumblebee_cin_dotm_calib_ranged_cd", 99);
                    env.ApplyBuff(p, "bumblebee_cin_dotm_calib_ranged", -1.0f);
                }
                _applyingCalib[p] = false;
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _mode[playerIndex] = 0;
            _targetMode[playerIndex] = 0;
            _switchEndMs[playerIndex] = 0;
            _evadeMeleeMs[playerIndex] = 0;
            _evadeRangedMs[playerIndex] = 0;
            _evadeMeleeRes[playerIndex] = false;
            _evadeRangedRes[playerIndex] = false;
            _sigDodgeCdMs[playerIndex] = 0;
            _applyingCalib[playerIndex] = false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (Matches(env.GetBotId(p)))
                    UpdateCalibrationState(p, nowMs, env);
            }
        }

        public override void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            long nowMs = env.NowMs();
            int oppIdx = 1 - playerIndex;
            long oppDashMs = env.GetLastDashMs(oppIdx);
            long oppMeleeMs = env.GetLastMeleeMs(oppIdx);

            if (isSidestep)
            {
                if (oppDashMs > 0 && nowMs >= oppDashMs && (nowMs - oppDashMs <= 850))
                    GrantAlacrityAtk(playerIndex, env);
            }
            else
            {
                if ((oppMeleeMs > 0 && nowMs >= oppMeleeMs && (nowMs - oppMeleeMs <= 650)) ||
                    env.IsMeleeAttacking(oppIdx))
                    GrantAlacrityAtk(playerIndex, env);
            }
        }

        public override void OnAttackStart(int attackerIndex, int actionType, ISkillBridge env)
        {
            for (int beeIdx = 0; beeIdx < 2; beeIdx++)
            {
                if (beeIdx == attackerIndex || !Matches(env.GetBotId(beeIdx))) continue;
                long nowMs = env.NowMs();
                long lastBack = env.GetLastBackdashMs(beeIdx);
                long lastSide = env.GetLastSidestepMs(beeIdx);

                if (actionType == 2 && env.IsDashing(attackerIndex) && lastSide > 0 && nowMs >= lastSide && (nowMs - lastSide <= 650))
                {
                    GrantAlacrityAtk(beeIdx, env);
                    return;
                }
                if (actionType == 1 || actionType == 2 || actionType == 32 || actionType == 4 || actionType == 0x100)
                {
                    if (lastBack > 0 && nowMs >= lastBack && (nowMs - lastBack <= 650))
                    {
                        GrantAlacrityAtk(beeIdx, env);
                        return;
                    }
                }
            }
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed || !Matches(ctx.TargetBotId)) return;
            int beeIdx = ctx.TargetIndex;
            int al = ctx.AttackLevel;
            if ((al & (1 | 2 | 4)) == 0) return;

            long nowMs = env.NowMs();
            long lastBack = env.GetLastBackdashMs(beeIdx);
            long lastSide = env.GetLastSidestepMs(beeIdx);

            if (al == 2 && lastSide > 0 && nowMs >= lastSide && (nowMs - lastSide <= 800))
                GrantAlacrityAtk(beeIdx, env);
            else if (lastBack > 0 && nowMs >= lastBack && (nowMs - lastBack <= 750))
                GrantAlacrityAtk(beeIdx, env);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            if (Matches(ctx.TargetBotId) && !ctx.IsBlocked)
            {
                int tp = ctx.TargetIndex;
                UpdateCalibrationState(tp, nowMs, env);
                if (_switchEndMs[tp] == 0)
                {
                    bool hasSig = env.GetSigLevel(tp) > 0;
                    long swMs = hasSig ? SwitchMs : 1500L;
                    float swSec = hasSig ? SwitchSec : 1.50f;
                    if (_mode[tp] == 0 && ctx.IsRanged)
                    {
                        env.ConsumeBuff(tp, "bumblebee_cin_dotm_calib_melee", 99);
                        env.ApplyBuff(tp, "bumblebee_cin_dotm_calib_ranged_cd", swSec);
                        _switchEndMs[tp] = nowMs + swMs;
                        _targetMode[tp] = 1;
                    }
                    else if (_mode[tp] == 1 && !ctx.IsRanged)
                    {
                        env.ConsumeBuff(tp, "bumblebee_cin_dotm_calib_ranged", 99);
                        env.ApplyBuff(tp, "bumblebee_cin_dotm_calib_melee_cd", swSec);
                        _switchEndMs[tp] = nowMs + swMs;
                        _targetMode[tp] = 0;
                    }
                }
            }

            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                int kdStacks = env.CountBuffs(ap, "bumblebee_cin_dotm_knockdown_atk");
                int burstStacks = env.CountBuffs(ap, "bumblebee_cin_dotm_burst_atk");
                int sigStacks = Math.Min(1, env.CountBuffs(ap, "bumblebee_cin_dotm_sig_atk"));

                float totalAtkBonus = 0.135f * (kdStacks + burstStacks) + 0.75f * sigStacks;
                if (totalAtkBonus > 0f)
                    ctx.ModifiedDamage *= (1.0f + totalAtkBonus);

                if (ctx.IsBlocked) return;

                int sp = ctx.SpecialIndex;
                if (sp == 0)
                {
                    if (ctx.ActionType == 16) sp = 1;
                    else if (ctx.ActionType == 32) sp = 2;
                    else if (ctx.ActionType == 64) sp = 3;
                }

                if (sp == 1 && env.RandomFloat() < 0.60f)
                {
                    env.ApplyBuff(tp, "bumblebee_cin_dotm_sp1_armor_break", 6.0f);
                    env.ConsumeBuff(tp, "armor_up", 1);
                }

                if (ctx.IsLastHit && (sp == 2 || sp == 3))
                {
                    bool oppArmored = TargetHasArmor(tp, env);
                    if (sp == 2)
                        env.ApplyBuff(tp, oppArmored ? "bumblebee_cin_dotm_sp2_shock_armored" : "bumblebee_cin_dotm_sp2_shock", 10.0f);
                    else
                        env.ApplyBuff(tp, oppArmored ? "bumblebee_cin_dotm_sp3_shock_armored" : "bumblebee_cin_dotm_sp3_shock", 10.0f);
                    if (totalAtkBonus > 0f)
                        env.ModifyActiveDots(tp, 1.0f + totalAtkBonus, 1.0f);
                }

                if (ctx.IsLastHit && (ctx.IsHeavy || sp > 0))
                {
                    bool canKd = (sp == 3) || !env.IsUnstoppable(tp);
                    if (canKd)
                    {
                        if (kdStacks < 20)
                            env.ApplyBuff(ap, "bumblebee_cin_dotm_knockdown_atk", -1.0f);
                        else
                            env.ApplyBuff(ap, "bumblebee_cin_dotm_burst_atk", 3.0f);
                    }
                }
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId) || ctx.PlayerIndex < 0 || ctx.PlayerIndex > 1) return false;
            int p = ctx.PlayerIndex;
            long nowMs = env.NowMs();
            UpdateCalibrationState(p, nowMs, env);

            if (_switchEndMs[p] > 0 && nowMs < _switchEndMs[p])
            {
                evade = false;
                return true;
            }

            bool matchMode = (!ctx.IsRanged && _mode[p] == 0) || (ctx.IsRanged && _mode[p] == 1);
            if (!matchMode)
            {
                evade = false;
                return true;
            }

            long lastMs = ctx.IsRanged ? _evadeRangedMs[p] : _evadeMeleeMs[p];
            if (lastMs > 0 && nowMs >= lastMs && (nowMs - lastMs) < 80)
            {
                evade = ctx.IsRanged ? _evadeRangedRes[p] : _evadeMeleeRes[p];
                return true;
            }

            bool passed = env.RandomFloat() < 0.255f;
            if (ctx.IsRanged) { _evadeRangedMs[p] = nowMs; _evadeRangedRes[p] = passed; }
            else { _evadeMeleeMs[p] = nowMs; _evadeMeleeRes[p] = passed; }
            evade = passed;
            return true;
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex > 1 || string.IsNullOrEmpty(modId)) return;
            if (modId == "bumblebee_cin_dotm_calib_ranged")
            {
                // Do not let external duplicate events prematurely end an active calibration switch timer.
                if (!_applyingCalib[targetPlayerIndex] && _switchEndMs[targetPlayerIndex] > 0 && env.NowMs() < _switchEndMs[targetPlayerIndex])
                    return;
                _mode[targetPlayerIndex] = 1;
                _targetMode[targetPlayerIndex] = 1;
                _switchEndMs[targetPlayerIndex] = 0;
            }
            else if (modId == "bumblebee_cin_dotm_calib_melee")
            {
                if (!_applyingCalib[targetPlayerIndex] && _switchEndMs[targetPlayerIndex] > 0 && env.NowMs() < _switchEndMs[targetPlayerIndex])
                    return;
                _mode[targetPlayerIndex] = 0;
                _targetMode[targetPlayerIndex] = 0;
                _switchEndMs[targetPlayerIndex] = 0;
            }
            else if (modId == "bumblebee_cin_dotm_sp1_armor_break")
            {
                env.ConsumeBuff(targetPlayerIndex, "armor_up", 1);
            }
        }
    }
}

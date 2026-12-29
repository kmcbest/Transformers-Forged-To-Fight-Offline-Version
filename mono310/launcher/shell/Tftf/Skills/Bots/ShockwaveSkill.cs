using System;

namespace Tftf.Skills.Bots
{
    // 震荡波 (Shockwave / shockwave_gs) — ported 1:1 from skill_shockwave.c
    public sealed class ShockwaveSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "shockwave_gs"; } }
        public override string DisplayNameZh { get { return "震荡波"; } }

        private const int MaxEnergyCharges = 10;

        private readonly long[,] _chargeExp = new long[2, MaxEnergyCharges];
        private readonly int[] _chargeCnt = new int[2];
        private readonly int[] _lastManaBars = new int[2];
        private readonly bool[] _barsInited = new bool[2];
        private readonly bool[] _undoActive = new bool[2];
        private readonly long[] _undoEndMs = new long[2];
        private readonly float[] _undoPrevHp = new float[2];
        private readonly float[] _undoDmgTaken = new float[2];

        private void PruneCharges(int p, long nowMs)
        {
            int writeIdx = 0;
            for (int i = 0; i < _chargeCnt[p]; i++)
            {
                if (_chargeExp[p, i] > nowMs)
                {
                    _chargeExp[p, writeIdx++] = _chargeExp[p, i];
                }
            }
            _chargeCnt[p] = writeIdx;
        }

        private void AddCharges(int p, int count, long durMs, int cap, string reason, ISkillBridge env)
        {
            long nowMs = env.NowMs();
            PruneCharges(p, nowMs);
            int added = 0;
            float durSec = (float)durMs / 1000.0f;
            for (int i = 0; i < count; i++)
            {
                if (_chargeCnt[p] >= cap || _chargeCnt[p] >= MaxEnergyCharges) break;
                _chargeExp[p, _chargeCnt[p]++] = nowMs + durMs;
                env.ApplyBuff(p, "shockwave_block_energy_charge", durSec);
                added++;
            }
            if (added > 0)
            {
                env.Overlay(string.Format("[{0}] 能量充能 +{1} (当前{2}层)",
                    p == 0 ? "震荡波" : "敌方震荡波", added, _chargeCnt[p]));
                env.Log(string.Format("SHOCKWAVE_CHARGE_ADD: P{0} +{1} -> total={2} ({3})",
                    p, added, _chargeCnt[p], reason));
            }
        }

        private bool ConsumeOneCharge(int p, ISkillBridge env)
        {
            long nowMs = env.NowMs();
            PruneCharges(p, nowMs);
            if (_chargeCnt[p] <= 0) return false;
            for (int i = 1; i < _chargeCnt[p]; i++)
            {
                _chargeExp[p, i - 1] = _chargeExp[p, i];
            }
            _chargeCnt[p]--;
            env.ConsumeBuff(p, "shockwave_block_energy_charge", 1);
            env.Log(string.Format("SHOCKWAVE_CHARGE_USE: P{0} consumed 1 charge -> remaining={1}", p, _chargeCnt[p]));
            return true;
        }

        private static void ApplyShockAndLeak(int ap, int tp, string modId, int stacks, ISkillBridge env)
        {
            if (stacks <= 0) return;
            for (int i = 0; i < stacks; i++)
            {
                env.ApplyBuff(tp, modId, 4.0f);
            }
            env.ApplyBuff(tp, "shockwave_shock_power_leak", 4.0f);
            env.SetPowerLeak(tp, 4000L, 0.00052f);
            env.Overlay(string.Format("[{0}] 施加{1}层震击与能量流失！",
                ap == 0 ? "震荡波" : "敌方震荡波", stacks));
            env.Log(string.Format("SHOCKWAVE_SHOCK: P{0} applied {1} stack(s) of {2} + power_leak to P{3}",
                ap, stacks, modId, tp));
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            for (int i = 0; i < MaxEnergyCharges; i++)
            {
                _chargeExp[playerIndex, i] = 0;
            }
            _chargeCnt[playerIndex] = 0;
            _lastManaBars[playerIndex] = 0;
            _barsInited[playerIndex] = false;
            _undoActive[playerIndex] = false;
            _undoEndMs[playerIndex] = 0;
            _undoPrevHp[playerIndex] = 0.0f;
            _undoDmgTaken[playerIndex] = 0.0f;
            if (env != null)
            {
                env.ConsumeBuff(playerIndex, "shockwave_block_energy_charge", 99);
                env.ConsumeBuff(playerIndex, "shockwave_sig_undo", 99);
                env.ConsumeBuff(playerIndex, "shockwave_sp2_pierce", 99);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                PruneCharges(p, nowMs);

                // 1. 觉醒技「回溯」伤害追踪与倒计时结束回血
                if (_undoActive[p])
                {
                    float curHp = env.GetHp(p);
                    if (curHp < _undoPrevHp[p])
                    {
                        _undoDmgTaken[p] += (_undoPrevHp[p] - curHp);
                    }
                    _undoPrevHp[p] = curHp;

                    if (nowMs >= _undoEndMs[p])
                    {
                        float healAmt = _undoDmgTaken[p];
                        _undoActive[p] = false;
                        _undoDmgTaken[p] = 0.0f;
                        env.ConsumeBuff(p, "shockwave_sig_undo", 99);
                        if (healAmt > 0.0f)
                        {
                            env.Heal(p, healAmt);
                            env.Overlay(string.Format("[{0}] 回溯结算！恢复 {1:F0} 点生命！",
                                p == 0 ? "震荡波" : "敌方震荡波", healAmt));
                        }
                        else
                        {
                            env.Overlay(string.Format("[{0}] 回溯结束！", p == 0 ? "震荡波" : "敌方震荡波"));
                        }
                        env.Log(string.Format("SHOCKWAVE_UNDO_HEAL: P{0} healed {1:F1} HP", p, healAmt));
                    }
                }

                // 2. 检测跨越整格能量触发回溯 (35%概率，首帧非0起手时对齐初始能量格避免误触)
                int curBars = (int)(env.GetMana(p) + 0.001f);
                if (!_barsInited[p])
                {
                    _barsInited[p] = true;
                    if (nowMs <= 200)
                    {
                        _lastManaBars[p] = curBars;
                    }
                }
                if (env.GetSigLevel(p) > 0 && curBars > _lastManaBars[p] && curBars >= 1 && !_undoActive[p])
                {
                    if (env.RandomFloat() < 0.35f)
                    {
                        _undoActive[p] = true;
                        _undoEndMs[p] = nowMs + 4000;
                        _undoPrevHp[p] = env.GetHp(p);
                        _undoDmgTaken[p] = 0.0f;
                        env.ApplyBuff(p, "shockwave_sig_undo", 4.0f);
                        env.Overlay(string.Format("[{0}] 激活回溯！(4.0s)", p == 0 ? "震荡波" : "敌方震荡波"));
                        env.Log(string.Format("SHOCKWAVE_UNDO_START: P{0} crossed bar {1} -> 4s undo", p, curBars));
                    }
                }
                _lastManaBars[p] = curBars;

                // 3. 若对手身上的震击已被净化，同步停止伴随的能量流失
                int opp = 1 - p;
                if (env.HasBuff(opp, "shockwave_shock_power_leak") &&
                    !env.HasBuff(opp, "shockwave_heavy_shock") &&
                    !env.HasBuff(opp, "shockwave_ranged_shock") &&
                    !env.HasBuff(opp, "shockwave_sp1_shock") &&
                    !env.HasBuff(opp, "shockwave_sp3_shock"))
                {
                    env.ConsumeBuff(opp, "shockwave_shock_power_leak", 99);
                    env.SetPowerLeak(opp, 0L, 0.0f);
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                if (spLevel == 1)
                {
                    AddCharges(playerIndex, 3, 6000L, MaxEnergyCharges, "sp1_activate", env);
                }
                else if (spLevel == 2)
                {
                    AddCharges(playerIndex, 3, 6000L, MaxEnergyCharges, "sp2_activate", env);
                }
                else if (spLevel == 3)
                {
                    AddCharges(playerIndex, 5, 7000L, MaxEnergyCharges, "sp3_activate", env);
                }
            }
            else if (spLevel == 2)
            {
                env.ConsumeBuff(playerIndex, "shockwave_sp2_pierce", 99);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            // 1. 震荡波作为攻击方
            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;
                if (ap < 0 || ap >= 2 || tp < 0 || tp >= 2) return;
                PruneCharges(ap, nowMs);

                if (!ctx.IsBlocked)
                {
                    // a) 普通远程命中：有充能则消耗 1 层，施加 1 层震击 + 能量流失
                    if (ctx.IsRanged && ctx.SpecialIndex == 0)
                    {
                        if (ConsumeOneCharge(ap, env))
                        {
                            ApplyShockAndLeak(ap, tp, "shockwave_ranged_shock", 1, env);
                        }
                    }
                    // b) 重击命中：每层充能施加 1 层震击 + 能量流失 (不消耗充能)
                    else if (ctx.IsHeavy)
                    {
                        int n = _chargeCnt[ap];
                        if (n > 0)
                        {
                            ApplyShockAndLeak(ap, tp, "shockwave_heavy_shock", n, env);
                        }
                    }
                    // c) SP1 末击：每层充能施加 1 层震击 + 能量流失
                    else if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
                    {
                        int n = _chargeCnt[ap];
                        if (n > 0)
                        {
                            ApplyShockAndLeak(ap, tp, "shockwave_sp1_shock", n, env);
                        }
                    }
                    // d) SP2 末击：施加 6.5s 阻止修复
                    else if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                    {
                        env.ApplyBuff(tp, "shockwave_sp2_repair_block", 6.5f);
                        env.Log(string.Format("SHOCKWAVE_SP2_HEAL_BLOCK: P{0} applied 6.5s repair block on P{1}", ap, tp));
                    }
                    // e) SP3 末击：每层充能施加 1 层震击 + 能量流失，并施加 11s 阻止修复
                    else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                    {
                        int n = _chargeCnt[ap];
                        if (n > 0)
                        {
                            ApplyShockAndLeak(ap, tp, "shockwave_sp3_shock", n, env);
                        }
                        env.ApplyBuff(tp, "shockwave_sp3_repair_block", 11.0f);
                        env.Log(string.Format("SHOCKWAVE_SP3: P{0} applied {1} shock + 11s repair block on P{2}", ap, n, tp));
                    }
                }
            }

            // 2. 震荡波作为受击/防御方：格挡远程能量攻击
            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                if (tp < 0 || tp >= 2) return;
                PruneCharges(tp, nowMs);

                if (ctx.IsBlocked && ctx.IsRanged && !env.BotIsPhysicalRanged(ctx.AttackerBotId))
                {
                    if (_chargeCnt[tp] < 3)
                    {
                        ctx.ModifiedDamage = 0.0f;
                        env.Overlay(string.Format("[{0}] 零伤格挡能量弹并获得充能！",
                            tp == 0 ? "震荡波" : "敌方震荡波"));
                        env.Log(string.Format("SHOCKWAVE_BLOCK_ABSORB: P{0} blocked energy ranged for 0 dmg (charges={1})",
                            tp, _chargeCnt[tp]));
                        AddCharges(tp, 1, 6000L, 3, "block_ranged_energy", env);
                    }
                }
            }
        }
    }
}

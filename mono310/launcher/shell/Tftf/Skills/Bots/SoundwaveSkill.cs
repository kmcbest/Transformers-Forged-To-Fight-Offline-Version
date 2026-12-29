using System;

namespace Tftf.Skills.Bots
{
    // 声波 (Soundwave / soundwave_gs) — ported 1:1 from skill_soundwave.c
    public sealed class SoundwaveSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "soundwave_gs"; } }
        public override string DisplayNameZh { get { return "声波"; } }

        private readonly int[] _powerFlowMode = new int[2]; // 0=无, 1=重击(至2格), 2=SP2(至3格)
        private readonly long[] _lastTickMs = new long[2];
        private readonly int[] _lastManaBars = new int[2];
        private readonly long[] _shieldEndMs = new long[2];

        private void StopPowerFlow(int p, string reason, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (_powerFlowMode[p] != 0)
            {
                _powerFlowMode[p] = 0;
                env.ConsumeBuff(p, "soundwave_heavy_power_flow", 99);
                env.ConsumeBuff(p, "soundwave_sp2_power_flow", 99);
                env.Log("SOUNDWAVE_FLOW_STOP: P" + p + " (" + reason + ")");
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _powerFlowMode[playerIndex] = 0;
            _lastTickMs[playerIndex] = env.NowMs();
            _lastManaBars[playerIndex] = 0;
            _shieldEndMs[playerIndex] = 0;
            env.ConsumeBuff(playerIndex, "soundwave_heavy_power_flow", 99);
            env.ConsumeBuff(playerIndex, "soundwave_sp2_power_flow", 99);
            env.ConsumeBuff(playerIndex, "soundwave_sig_sonic_shield", 99);
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (_lastTickMs[p] == 0)
                {
                    _lastTickMs[p] = nowMs;
                    _lastManaBars[p] = (int)env.GetMana(p);
                    continue;
                }
                long dtMs = nowMs - _lastTickMs[p];
                if (dtMs < 0) dtMs = 0;
                _lastTickMs[p] = nowMs;

                // 1. 音波护盾到期清理
                if (_shieldEndMs[p] > 0 && nowMs >= _shieldEndMs[p])
                {
                    _shieldEndMs[p] = 0;
                    env.ConsumeBuff(p, "soundwave_sig_sonic_shield", 99);
                }

                // 2. 能量涌动充能推进
                float curMana = env.GetMana(p);
                if (_powerFlowMode[p] == 1)
                {
                    if (curMana >= 2.0f)
                    {
                        StopPowerFlow(p, "reached_2_bars", env);
                    }
                    else if (dtMs > 0)
                    {
                        float add = ((float)dtMs / 1000.0f) * 0.171f; // 5.7% * 3.0
                        if (curMana + add >= 2.0f)
                        {
                            env.AddMana(p, 2.0f - curMana);
                            StopPowerFlow(p, "reached_2_bars", env);
                        }
                        else
                        {
                            env.AddMana(p, add);
                        }
                    }
                }
                else if (_powerFlowMode[p] == 2)
                {
                    if (curMana >= 3.0f)
                    {
                        StopPowerFlow(p, "reached_3_bars", env);
                    }
                    else if (dtMs > 0)
                    {
                        float add = ((float)dtMs / 1000.0f) * 0.201f; // 6.7% * 3.0
                        if (curMana + add >= 3.0f)
                        {
                            env.AddMana(p, 3.0f - curMana);
                            StopPowerFlow(p, "reached_3_bars", env);
                        }
                        else
                        {
                            env.AddMana(p, add);
                        }
                    }
                }

                // 3. 觉醒技：检测是否新充满整格能量 (1/2/3格)
                int curBars = (int)(env.GetMana(p) + 0.001f);
                if (env.GetSigLevel(p) > 0 && curBars > _lastManaBars[p] && curBars >= 1)
                {
                    _shieldEndMs[p] = nowMs + 9000;
                    env.ApplyBuff(p, "soundwave_sig_sonic_shield", 9.0f);
                    env.Overlay(string.Format("[{0}] 充满{1}格能量！展开9秒音波护盾！",
                        p == 0 ? "声波" : "敌方声波", curBars));
                    env.Log(string.Format("SOUNDWAVE_SONIC_SHIELD: P{0} crossed bar {1} -> 9s shield", p, curBars));
                }
                _lastManaBars[p] = curBars;
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                StopPowerFlow(playerIndex, "special_cast", env);
            }
        }

        public override bool OnAttackerPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;

            // 声波的普通近战和普通远程攻击不产生能量；被对手击中正常产生能量
            if (!env.IsSpecialAttacking(playerIndex))
            {
                mult = 0.0f;
                return true;
            }
            return false;
        }

        public override bool OnReflectProj(int playerIndex, ref float reflectMod, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;
            if (env.IsSpecialAttacking(playerIndex)) return false;

            if (_shieldEndMs[playerIndex] > 0 && env.NowMs() < _shieldEndMs[playerIndex])
            {
                if (env.RandomFloat() < 0.90f)
                {
                    reflectMod = 1.40f;
                    env.Overlay(string.Format("[{0}] 音波护盾反射远程攻击！(140%伤害)",
                        playerIndex == 0 ? "声波" : "敌方声波"));
                    env.Log("SOUNDWAVE_REFLECT: P" + playerIndex + " reflected projectile at 140%");
                    return true;
                }
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            // 1. 声波作为攻击方
            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                // 重击命中：启动能量涌动 (5.7%/s 至 2 格)
                if (ctx.IsHeavy && !ctx.IsBlocked)
                {
                    if (env.GetMana(ap) < 2.0f)
                    {
                        StopPowerFlow(ap, "restart_heavy", env);
                        _powerFlowMode[ap] = 1;
                        env.ApplyBuff(ap, "soundwave_heavy_power_flow", -1.0f);
                        env.Overlay(string.Format("[{0}] 能量涌动！(5.7%/s 至2格)",
                            ap == 0 ? "声波" : "敌方声波"));
                        env.Log("SOUNDWAVE_HEAVY_FLOW: P" + ap + " started 5.7%/s power flow");
                    }
                }

                if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    if (env.RandomFloat() < 0.60f)
                    {
                        env.ApplyBuff(tp, "soundwave_sp1_stun", 1.5f);
                        env.StunPlayer(tp, 1.5f);
                    }
                    if (env.RandomFloat() < 0.85f)
                    {
                        env.ApplyBuff(tp, "soundwave_sp1_power_leak", 4.0f);
                        env.SetPowerLeak(tp, 4000, 0.00225f);
                    }
                }
                else if (ctx.SpecialIndex == 2 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    env.ApplyBuff(tp, "soundwave_sp2_shock", 6.0f);
                    if (env.GetMana(ap) < 3.0f)
                    {
                        StopPowerFlow(ap, "restart_sp2", env);
                        _powerFlowMode[ap] = 2;
                        env.ApplyBuff(ap, "soundwave_sp2_power_flow", -1.0f);
                        env.Overlay(string.Format("[{0}] SP2能量涌动！(6.7%/s 至3格)",
                            ap == 0 ? "声波" : "敌方声波"));
                        env.Log("SOUNDWAVE_SP2_FLOW: P" + ap + " started 6.7%/s power flow");
                    }
                }
                else if (ctx.SpecialIndex == 3 && ctx.HitIndex <= 1 && !ctx.IsBlocked)
                {
                    env.ApplyBuff(tp, "soundwave_sp3_shock", 5.0f);
                }
                if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                {
                    if (env.RandomFloat() < 0.60f)
                    {
                        env.ApplyBuff(tp, "soundwave_sp3_stun", 1.5f);
                        env.StunPlayer(tp, 1.5f);
                    }
                    if (env.RandomFloat() < 0.70f)
                    {
                        env.ApplyBuff(tp, "soundwave_sp3_power_lock", 8.0f);
                        env.SetPowerLock(tp, 8000);
                    }
                }
            }

            // 2. 声波作为受击方：未被原生投射物反射命中的远程兜底仅在格挡时生效；能量抗性 35% 已由 soundwave_sig_sonic_shield 提供
            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                int ap = ctx.AttackerIndex;
                if (!env.IsSpecialAttacking(tp) &&
                    _shieldEndMs[tp] > 0 && env.NowMs() < _shieldEndMs[tp])
                {
                    if (ctx.IsRanged && ctx.IsBlocked)
                    {
                        if (env.RandomFloat() < 0.90f)
                        {
                            float reflectDmg = ctx.BaseDamage * 1.40f;
                            ctx.ModifiedDamage = 0.0f;
                            env.DealDamage(ap, reflectDmg);
                            env.Overlay(string.Format("[{0}] 音波护盾反射远程！({1:0}伤害)",
                                tp == 0 ? "声波" : "敌方声波", reflectDmg));
                            env.Log(string.Format("SOUNDWAVE_REFLECT_FALLBACK: P{0} reflected {1:0.0} to P{2}",
                                tp, reflectDmg, ap));
                        }
                    }
                }
            }
        }
    }
}

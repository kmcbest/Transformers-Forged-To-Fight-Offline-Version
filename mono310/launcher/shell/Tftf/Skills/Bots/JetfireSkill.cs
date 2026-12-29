using System;

namespace Tftf.Skills.Bots
{
    // 天火 (Jetfire GS Leader 2014 / jetfire_gs_leader2014) — ported 1:1 from skill_jetfire.c
    public sealed class JetfireSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "jetfire_gs_leader2014"; } }
        public override string DisplayNameZh { get { return "天火"; } }

        private const long ParryWindowMs = 380;
        private const long ShieldDurationMs = 1200;

        private readonly int[] _energyCharges = new int[2];
        private readonly long[] _shieldExpireMs = new long[2];
        private readonly bool[] _blocking = new bool[2];
        private readonly long[] _blockRepairNextMs = new long[2];
        private readonly int[] _spConsumedCharges = new int[2];
        private readonly bool[] _sp3ShockDone = new bool[2];
        private readonly bool[] _inInternalChargeAdd = new bool[2];

        private void AddEnergyCharge(int tp, ISkillBridge env)
        {
            if (tp < 0 || tp >= 2) return;
            if (_energyCharges[tp] < 10)
            {
                _energyCharges[tp]++;
                _inInternalChargeAdd[tp] = true;
                env.ApplyBuff(tp, "jetfire_energy_charge", -1.0f);
                _inInternalChargeAdd[tp] = false;
                env.Log(string.Format("JETFIRE: Gained Energy Charge on P{0}! Now {1}/10 stacks (+{2}% Power Rate)",
                    tp, _energyCharges[tp], _energyCharges[tp] * 5));
            }
        }

        private int ConsumeAllCharges(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return 0;
            int n = _energyCharges[p];
            if (n > 0)
            {
                _energyCharges[p] = 0;
                env.ConsumeBuff(p, "jetfire_energy_charge", 99);
            }
            return n;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _energyCharges[playerIndex] = 0;
                _shieldExpireMs[playerIndex] = 0;
                _blocking[playerIndex] = false;
                _blockRepairNextMs[playerIndex] = 0;
                _spConsumedCharges[playerIndex] = 0;
                _sp3ShockDone[playerIndex] = false;
                _inInternalChargeAdd[playerIndex] = false;
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (targetPlayerIndex < 0 || targetPlayerIndex >= 2 || string.IsNullOrEmpty(modId)) return;
            if (!Matches(env.GetBotId(targetPlayerIndex))) return;
            if (modId.IndexOf("jetfire_energy_charge", StringComparison.Ordinal) >= 0 && !_inInternalChargeAdd[targetPlayerIndex])
            {
                if (_energyCharges[targetPlayerIndex] < 10)
                    _energyCharges[targetPlayerIndex]++;
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            _blocking[playerIndex] = entered;
            _blockRepairNextMs[playerIndex] = entered ? (env.NowMs() + 1000) : 0;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (_blocking[p] && env.GetSigLevel(p) > 0 && _blockRepairNextMs[p] > 0 && nowMs >= _blockRepairNextMs[p])
                {
                    _blockRepairNextMs[p] = nowMs + 1000;
                    float hpRatio = env.GetHpRatio(p);
                    if (hpRatio > 0.0f && hpRatio < 0.75f && _energyCharges[p] > 0)
                    {
                        _energyCharges[p]--;
                        env.ConsumeBuff(p, "jetfire_energy_charge", 1);
                        env.ApplyBuff(p, "jetfire_sig_repair", 0.5f);
                        env.Overlay(string.Format("[{0}] 损害控制！修复 6% 最大生命值！(剩余充能 {1})",
                            p == 0 ? "天火" : "敌方天火", _energyCharges[p]));
                        env.Log("JETFIRE_DAMAGE_CONTROL: P" + p + " held block -> repaired 6% MaxHP (rem_charges=" + _energyCharges[p] + ")");
                    }
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            string label = playerIndex == 0 ? "天火" : "敌方天火";
            if (entered)
            {
                if (spLevel == 1)
                {
                    int n = ConsumeAllCharges(playerIndex, env);
                    _spConsumedCharges[playerIndex] = n;
                    float dmgBonus = 0.20f * (float)n;
                    env.SetRangedBoost(playerIndex, 20000, dmgBonus, 0.20f);
                    env.ApplyBuff(playerIndex, "jetfire_sp1_ranged_buff", 20.0f);
                    env.Overlay(string.Format("[{0}] SP1 消耗 {1} 层充能！远程伤害+{2}% 射速+20% (20秒)", label, n, n * 20));
                    env.Log(string.Format("JETFIRE_SP1: P{0} consumed {1} charges -> ranged +{2:0}% dmg, +20% spd (20s)",
                        playerIndex, n, dmgBonus * 100.0f));
                }
                else if (spLevel == 2)
                {
                    int n = ConsumeAllCharges(playerIndex, env);
                    _spConsumedCharges[playerIndex] = n;
                    for (int k = 0; k < n; k++)
                        env.ApplyBuff(playerIndex, "jetfire_sp2_shield", 20.0f);
                    env.Overlay(string.Format("[{0}] SP2 消耗 {1} 层充能！展开 {2}% 减伤护盾 (20秒)", label, n, n * 8));
                    env.Log(string.Format("JETFIRE_SP2: P{0} consumed {1} charges -> {2} shield stacks (-{3}% dmg, 20s)",
                        playerIndex, n, n, n * 8));
                }
                else if (spLevel == 3)
                {
                    int n = ConsumeAllCharges(playerIndex, env);
                    _spConsumedCharges[playerIndex] = n;
                    _sp3ShockDone[playerIndex] = false;
                    env.Log("JETFIRE_SP3: P" + playerIndex + " started SP3, consumed " + n + " charges for shock conversion");
                }
            }
            else
            {
                if (spLevel == 3)
                {
                    for (int k = 0; k < 3; k++)
                        AddEnergyCharge(playerIndex, env);
                    env.Overlay(string.Format("[{0}] SP3 结束！获得 3 层能量充能 ({1}/10)", label, _energyCharges[playerIndex]));
                    env.Log("JETFIRE_SP3: P" + playerIndex + " ended -> granted 3 energy charges (now=" + _energyCharges[playerIndex] + ")");
                }
            }
        }

        public override bool OnReflectProj(int playerIndex, ref float reflectMod, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;

            long nowMs = env.NowMs();
            long blockStart = env.GetBlockEnterMs(playerIndex);
            long heldMs = (blockStart > 0 && nowMs >= blockStart) ? (nowMs - blockStart) : 999999;

            bool isFreshParry = blockStart > 0 && heldMs <= ParryWindowMs;
            bool isShieldActive = _shieldExpireMs[playerIndex] > 0 && nowMs <= _shieldExpireMs[playerIndex];

            if (isFreshParry || isShieldActive)
            {
                if (!isShieldActive)
                {
                    _shieldExpireMs[playerIndex] = nowMs + ShieldDurationMs;
                    env.ApplyBuff(playerIndex, "jetfire_parry_shield", 1.2f);
                    AddEnergyCharge(playerIndex, env);
                    env.Overlay(string.Format("[{0}] 招架护盾展开！反弹远程攻击！能量充能 ({1}/10层，能量功率 +{2}%)",
                        playerIndex == 0 ? "天火" : "敌方天火",
                        _energyCharges[playerIndex],
                        _energyCharges[playerIndex] * 5));
                }
                env.Log(string.Format("JETFIRE: Projectile reflected on P{0}! held_ms={1}, charges={2}",
                    playerIndex, heldMs, _energyCharges[playerIndex]));
                reflectMod = 1.0f;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            // 一、天火作为受击/防御方 (Defender)
            if (ctx.TargetIndex >= 0 && ctx.TargetIndex < 2 && Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                int ap = ctx.AttackerIndex;

                if (ctx.IsBlocked)
                {
                    long blockStart = env.GetBlockEnterMs(tp);
                    long heldMs = (blockStart > 0 && nowMs >= blockStart) ? (nowMs - blockStart) : 999999;
                    bool isFreshParry = blockStart > 0 && heldMs <= ParryWindowMs;
                    bool isShieldActive = _shieldExpireMs[tp] > 0 && nowMs <= _shieldExpireMs[tp];

                    if (!ctx.IsRanged && ctx.SpecialIndex == 0)
                    {
                        if (isFreshParry && ap >= 0 && ap < 2)
                        {
                            ctx.ModifiedDamage = 0.0f;
                            env.ApplyBuff(tp, "jetfire_parry_shield", 1.2f);
                            env.StunPlayer(ap, 1.0f);
                            AddEnergyCharge(tp, env);
                            env.Overlay(string.Format("[{0}] 完美近战招架！完全免伤，击晕对手1秒！能量充能 ({1}/10层)",
                                tp == 0 ? "天火" : "敌方天火", _energyCharges[tp]));
                            env.Log(string.Format("JETFIRE: Melee parry on P{0}! Absorbed hit from P{1}, stunned 1.0s, charges={2}",
                                tp, ap, _energyCharges[tp]));
                        }
                    }
                    else if (ctx.IsRanged)
                    {
                        if ((isFreshParry || isShieldActive) && ap >= 0 && ap < 2)
                        {
                            if (!isShieldActive)
                            {
                                _shieldExpireMs[tp] = nowMs + ShieldDurationMs;
                                env.ApplyBuff(tp, "jetfire_parry_shield", 1.2f);
                                AddEnergyCharge(tp, env);
                            }
                            float reflectDmg = ctx.BaseDamage;
                            ctx.ModifiedDamage = 0.0f;
                            env.DealDamage(ap, reflectDmg);
                            env.Overlay(string.Format("[{0}] 招架护盾反弹！反伤 {1:0} 点！",
                                tp == 0 ? "天火" : "敌方天火", reflectDmg));
                            env.Log(string.Format("JETFIRE: Fallback reflected {0:0.0} ranged damage to P{1}", reflectDmg, ap));
                        }
                    }
                }
                else
                {
                    _shieldExpireMs[tp] = 0;
                    env.ConsumeBuff(tp, "jetfire_parry_shield", 99);
                }
            }

            // 二、天火作为攻击方 (Attacker)
            if (ctx.AttackerIndex >= 0 && ctx.AttackerIndex < 2 && Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;
                if (tp < 0 || tp >= 2) return;
                string label = ap == 0 ? "天火" : "敌方天火";

                // [2658] 被动：重击命中消耗 1 层充能对对手施加 4s 90% ATK 震击
                if (ctx.IsHeavy && !ctx.IsBlocked && _energyCharges[ap] > 0)
                {
                    _energyCharges[ap]--;
                    env.ConsumeBuff(ap, "jetfire_energy_charge", 1);
                    env.ApplyBuff(tp, "jetfire_heavy_shock", 4.0f);
                    env.Overlay(string.Format("[{0}] 重击消耗充能！施加震击！(剩余 {1}/10层)", label, _energyCharges[ap]));
                    env.Log("JETFIRE: Heavy hit connected! Consumed 1 charge (rem=" + _energyCharges[ap] + "), applied shock to opponent P" + tp);
                }

                // SP1 末击：消耗 >= 5 层充能时施加 8 秒能量锁定
                if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    if (_spConsumedCharges[ap] >= 5)
                    {
                        env.ApplyBuff(tp, "jetfire_sp1_power_lock", 8.0f);
                        env.SetPowerLock(tp, 8000);
                        env.Overlay(string.Format("[{0}] SP1 能量锁定 P{1} (8秒)！", label, tp));
                        env.Log("JETFIRE_SP1: P" + ap + " consumed=" + _spConsumedCharges[ap] + " >=5 -> Power Lock (8.0s) on P" + tp);
                    }
                }

                // SP2 末击：消耗 >= 5 层充能时施加 15 秒修复阻止
                if (ctx.SpecialIndex == 2 && ctx.IsLastHit && !ctx.IsBlocked)
                {
                    if (_spConsumedCharges[ap] >= 5)
                    {
                        env.ApplyBuff(tp, "jetfire_sp2_heal_block", 15.0f);
                        env.Overlay(string.Format("[{0}] SP2 修复阻止 P{1} (15秒)！", label, tp));
                        env.Log("JETFIRE_SP2: P" + ap + " consumed=" + _spConsumedCharges[ap] + " >=5 -> Repair Block (15.0s) on P" + tp);
                    }
                }

                // SP3 末击：将消耗的充能转化为同等层数震击 (4s 45% ATK/层)
                if (ctx.SpecialIndex == 3 && ctx.IsLastHit && !_sp3ShockDone[ap])
                {
                    _sp3ShockDone[ap] = true;
                    int n = _spConsumedCharges[ap];
                    for (int i = 0; i < n; i++)
                        env.ApplyBuff(tp, "jetfire_sp3_shock", 4.0f);
                    if (n > 0)
                        env.Overlay(string.Format("[{0}] SP3 转化 {1} 层震击！", label, n));
                    env.Log("JETFIRE_SP3: P" + ap + " converted " + n + " charges into shock stacks on P" + tp);
                }
            }
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return false;
            if (!Matches(env.GetBotId(playerIndex))) return false;
            int stacks = _energyCharges[playerIndex];
            if (stacks > 0)
            {
                mult *= (1.0f + 0.05f * (float)stacks);
                return true;
            }
            return false;
        }
    }
}

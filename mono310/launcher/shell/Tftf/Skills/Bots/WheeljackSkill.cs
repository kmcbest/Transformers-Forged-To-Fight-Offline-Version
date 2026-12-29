using System;

namespace Tftf.Skills.Bots
{
    // 千斤顶 (Wheeljack / wheeljack_gs_mp20)
    public sealed class WheeljackSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "wheeljack"; } }
        public override string DisplayNameZh { get { return "千斤顶"; } }

        // 1=进攻, 2=防御, 3=能量
        private readonly int[] _upgradeCount = new int[2];
        private readonly int[,] _upgrades = new int[2, 3];
        private readonly bool[] _isBuilding = new bool[2];
        private readonly long[] _buildEndMs = new long[2];
        private readonly int[] _shieldTriggered = new int[2];
        private readonly bool[] _shieldInited = new bool[2];
        private readonly long[] _shieldActiveEndMs = new long[2];

        private void CountUpgrades(int p, out int atk, out int def, out int pow)
        {
            atk = 0; def = 0; pow = 0;
            for (int i = 0; i < _upgradeCount[p]; i++)
            {
                int u = _upgrades[p, i];
                if (u == 1) atk++;
                else if (u == 2) def++;
                else if (u == 3) pow++;
            }
        }

        private static void ClearAllUpgradeBuffs(int p, ISkillBridge env)
        {
            env.ConsumeBuff(p, "wheeljack_upgrade_attack", 99);
            env.ConsumeBuff(p, "wheeljack_upgrade_defense", 99);
            env.ConsumeBuff(p, "wheeljack_upgrade_power", 99);
        }

        private void SyncUpgradeBuffs(int p, ISkillBridge env)
        {
            ClearAllUpgradeBuffs(p, env);
            for (int i = 0; i < _upgradeCount[p]; i++)
            {
                int u = _upgrades[p, i];
                if (u == 1) env.ApplyBuff(p, "wheeljack_upgrade_attack");
                else if (u == 2) env.ApplyBuff(p, "wheeljack_upgrade_defense");
                else if (u == 3) env.ApplyBuff(p, "wheeljack_upgrade_power");
            }
        }

        private void CheckThreeMatchHeal(int p, ISkillBridge env)
        {
            if (_upgradeCount[p] == 3 &&
                _upgrades[p, 0] == _upgrades[p, 1] &&
                _upgrades[p, 1] == _upgrades[p, 2])
            {
                float healPct = 0.10f + env.RandomFloat() * 0.10f;
                env.Heal(p, env.GetMaxHp(p) * healPct);
                env.ApplyBuff(p, "wheeljack_upgrade_success_heal", 1.5f);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _shieldTriggered[playerIndex] = 0;
            _shieldInited[playerIndex] = false;
            _shieldActiveEndMs[playerIndex] = 0;
            _upgradeCount[playerIndex] = 0;
            _upgrades[playerIndex, 0] = 0;
            _upgrades[playerIndex, 1] = 0;
            _upgrades[playerIndex, 2] = 0;
            _isBuilding[playerIndex] = false;
            _buildEndMs[playerIndex] = 0;
            ClearAllUpgradeBuffs(playerIndex, env);
            env.ConsumeBuff(playerIndex, "wheeljack_upgrade_building", 99);
            env.ConsumeBuff(playerIndex, "wheeljack_sig_force_shield", 99);
            env.ConsumeBuff(playerIndex, "wheeljack_upgrade_success_heal", 99);
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if ((actionType == 0x100 || actionType == 4) && _upgradeCount[playerIndex] < 3 && !_isBuilding[playerIndex])
            {
                _isBuilding[playerIndex] = true;
                _buildEndMs[playerIndex] = env.NowMs() + 4000;
                env.ApplyBuff(playerIndex, "wheeljack_upgrade_building", 4.0f);
            }
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return false;
            int atk, def, pow;
            CountUpgrades(playerIndex, out atk, out def, out pow);
            if (pow > 0)
            {
                mult = 1.0f + (float)pow * 0.20f;
                return true;
            }
            return false;
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return finalDamage;
            if (env.GetSigLevel(targetIndex) <= 0) return finalDamage;
            long nowMs = env.NowMs();
            if (_shieldActiveEndMs[targetIndex] > 0)
            {
                if (nowMs < _shieldActiveEndMs[targetIndex]) return 0f;
                _shieldActiveEndMs[targetIndex] = 0;
            }

            float curHp = env.GetHp(targetIndex);
            float maxHp = env.GetMaxHp(targetIndex);
            if (maxHp <= 0f) return finalDamage;

            if (!_shieldInited[targetIndex])
            {
                float r = curHp / maxHp;
                if (r <= 0.75f) _shieldTriggered[targetIndex] |= 1;
                if (r <= 0.50f) _shieldTriggered[targetIndex] |= 2;
                if (r <= 0.25f) _shieldTriggered[targetIndex] |= 4;
                _shieldInited[targetIndex] = true;
            }

            float curR = curHp / maxHp;
            if (curR > 0.75f) _shieldTriggered[targetIndex] &= ~1;
            if (curR > 0.50f) _shieldTriggered[targetIndex] &= ~2;
            if (curR > 0.25f) _shieldTriggered[targetIndex] &= ~4;

            float threshold = 0f;
            int bit = 0;
            if ((_shieldTriggered[targetIndex] & 1) == 0) { threshold = maxHp * 0.75f; bit = 1; }
            else if ((_shieldTriggered[targetIndex] & 2) == 0) { threshold = maxHp * 0.50f; bit = 2; }
            else if ((_shieldTriggered[targetIndex] & 4) == 0) { threshold = maxHp * 0.25f; bit = 4; }

            if (bit != 0 && curHp - finalDamage <= threshold)
            {
                float allowed = curHp > threshold ? (curHp - threshold) : 0f;
                _shieldTriggered[targetIndex] |= bit;
                _shieldActiveEndMs[targetIndex] = nowMs + 8000;
                env.ApplyBuff(targetIndex, "wheeljack_sig_force_shield", 8.0f);
                return allowed;
            }
            return finalDamage;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (_shieldActiveEndMs[p] > 0 && nowMs >= _shieldActiveEndMs[p])
                {
                    _shieldActiveEndMs[p] = 0;
                    env.ConsumeBuff(p, "wheeljack_sig_force_shield", 99);
                }

                if (!_shieldInited[p])
                {
                    float maxHp = env.GetMaxHp(p);
                    if (maxHp > 0f)
                    {
                        float r = env.GetHp(p) / maxHp;
                        if (r <= 0.75f) _shieldTriggered[p] |= 1;
                        if (r <= 0.50f) _shieldTriggered[p] |= 2;
                        if (r <= 0.25f) _shieldTriggered[p] |= 4;
                        _shieldInited[p] = true;
                    }
                }

                if (_isBuilding[p] && nowMs >= _buildEndMs[p])
                {
                    _isBuilding[p] = false;
                    _buildEndMs[p] = 0;
                    env.ConsumeBuff(p, "wheeljack_upgrade_building", 99);
                    if (_upgradeCount[p] < 3)
                    {
                        float r = env.RandomFloat();
                        int upType = r < 0.333f ? 1 : (r < 0.666f ? 2 : 3);
                        _upgrades[p, _upgradeCount[p]++] = upType;
                        if (upType == 1) env.ApplyBuff(p, "wheeljack_upgrade_attack");
                        else if (upType == 2) env.ApplyBuff(p, "wheeljack_upgrade_defense");
                        else env.ApplyBuff(p, "wheeljack_upgrade_power");
                        CheckThreeMatchHeal(p, env);
                    }
                }
            }
        }

        public override void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env)
        {
            if (!string.IsNullOrEmpty(modId) &&
                modId.IndexOf("wheeljack_", StringComparison.OrdinalIgnoreCase) >= 0 &&
                modId.IndexOf("_leak", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                env.SetPowerLeak(targetPlayerIndex, 3000, 0.0033f);
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            string mid = ctx.ModifierId;
            if (mid.IndexOf("wheeljack_", StringComparison.OrdinalIgnoreCase) >= 0 &&
                (mid.IndexOf("_shock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                 mid.IndexOf("_leak", StringComparison.OrdinalIgnoreCase) >= 0 ||
                 mid.IndexOf("_stun", StringComparison.OrdinalIgnoreCase) >= 0))
            {
                ctx.AllowApplication = ctx.CurrentHitIsLast;
                return true;
            }
            return false;
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;
                int sp = ctx.SpecialIndex;

                if (ctx.IsHeavy && _upgradeCount[ap] < 3 && !_isBuilding[ap])
                {
                    _isBuilding[ap] = true;
                    _buildEndMs[ap] = env.NowMs() + 4000;
                    env.ApplyBuff(ap, "wheeljack_upgrade_building", 4.0f);
                }

                int atk, def, pow;
                CountUpgrades(ap, out atk, out def, out pow);
                if (atk > 0)
                    ctx.ModifiedDamage *= (1.0f + (float)atk * 0.30f);

                if (sp >= 1 && sp <= 3 && ctx.IsLastHit)
                {
                    if (env.RandomFloat() < 0.60f + (float)atk * 0.20f)
                        env.ApplyBuff(tp, sp == 1 ? "wheeljack_sp1_shock" : (sp == 2 ? "wheeljack_sp2_shock" : "wheeljack_sp3_shock"), 6.0f);

                    if (env.RandomFloat() < 0.30f + (float)pow * 0.20f)
                    {
                        env.ApplyBuff(tp, sp == 1 ? "wheeljack_sp1_leak" : (sp == 2 ? "wheeljack_sp2_leak" : "wheeljack_sp3_leak"), 3.0f);
                        env.SetPowerLeak(tp, 3000, 0.0033f);
                    }

                    if (env.RandomFloat() < 0.10f + (float)def * 0.20f)
                        env.ApplyBuff(tp, sp == 1 ? "wheeljack_sp1_stun" : (sp == 2 ? "wheeljack_sp2_stun" : "wheeljack_sp3_stun"), 3.0f);

                    if (sp == 2 && _upgradeCount[ap] > 0)
                    {
                        for (int i = 0; i < _upgradeCount[ap]; i++)
                        {
                            float r = env.RandomFloat();
                            _upgrades[ap, i] = r < 0.333f ? 1 : (r < 0.666f ? 2 : 3);
                        }
                        SyncUpgradeBuffs(ap, env);
                        CheckThreeMatchHeal(ap, env);
                    }
                    else if (sp == 3 && _upgradeCount[ap] == 3)
                    {
                        int first = _upgrades[ap, 0];
                        _upgrades[ap, 1] = first;
                        _upgrades[ap, 2] = first;
                        SyncUpgradeBuffs(ap, env);
                        CheckThreeMatchHeal(ap, env);
                    }
                }
            }

            if (Matches(ctx.TargetBotId))
            {
                int tp = ctx.TargetIndex;
                long nowMs = env.NowMs();
                if (_shieldActiveEndMs[tp] > 0 && nowMs < _shieldActiveEndMs[tp])
                {
                    ctx.ModifiedDamage = 0f;
                }
                else
                {
                    if (_shieldActiveEndMs[tp] > 0 && nowMs >= _shieldActiveEndMs[tp])
                    {
                        _shieldActiveEndMs[tp] = 0;
                        env.ConsumeBuff(tp, "wheeljack_sig_force_shield", 99);
                    }
                    int atk, def, pow;
                    CountUpgrades(tp, out atk, out def, out pow);
                    if (def > 0 && ctx.ModifiedDamage > 0f)
                        ctx.ModifiedDamage *= (1.0f - Math.Min(0.60f, (float)def * 0.20f));
                }

                if (_isBuilding[tp] && !ctx.IsBlocked && ctx.IsCrit)
                {
                    _isBuilding[tp] = false;
                    _buildEndMs[tp] = 0;
                    env.ConsumeBuff(tp, "wheeljack_upgrade_building", 99);
                }

                if (!ctx.IsBlocked && ctx.IsCrit && !ctx.IsRanged && (ctx.IsHeavy || ctx.SpecialIndex > 0) && _upgradeCount[tp] > 0)
                {
                    _upgradeCount[tp]--;
                    int lost = _upgrades[tp, _upgradeCount[tp]];
                    _upgrades[tp, _upgradeCount[tp]] = 0;
                    if (lost == 1) env.ConsumeBuff(tp, "wheeljack_upgrade_attack", 1);
                    else if (lost == 2) env.ConsumeBuff(tp, "wheeljack_upgrade_defense", 1);
                    else if (lost == 3) env.ConsumeBuff(tp, "wheeljack_upgrade_power", 1);
                }
            }
        }
    }
}

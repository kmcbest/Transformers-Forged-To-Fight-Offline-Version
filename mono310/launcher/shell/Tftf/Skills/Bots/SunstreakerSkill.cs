using System;

namespace Tftf.Skills.Bots
{
    // 飞毛腿 (Sunstreaker / sunstreaker_gs)
    public sealed class SunstreakerSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "sunstreaker"; } }
        public override string DisplayNameZh { get { return "飞毛腿"; } }

        private readonly bool[] _pristineActive = new bool[2];
        private readonly bool[] _blemishUsed = new bool[2];
        private readonly int[] _spLastUnblockable = new int[2];
        private readonly int[] _prevTempMeleeCnt = new int[2];
        private readonly int[] _prevTempArmorCnt = new int[2];
        private readonly int[] _permMeleeStacks = new int[2];
        private readonly int[] _permArmorStacks = new int[2];
        private readonly long[] _lastTickSyncMs = new long[2];
        private readonly long[,] _evadeRollMs = new long[2, 2];
        private readonly bool[,] _evadeRollRes = new bool[2, 2];

        private void OnPremiumModelExpire(int p, ISkillBridge env)
        {
            if (env.GetSigLevel(p) <= 0) return;
            if (env.RandomFloat() < 0.60f && _permMeleeStacks[p] < 10)
            {
                _permMeleeStacks[p]++;
                env.ApplyBuff(p, "sunstreaker_sig_perm_melee", -1.0f);
            }
            if (env.RandomFloat() < 0.60f && _permArmorStacks[p] < 10)
            {
                _permArmorStacks[p]++;
                env.ApplyBuff(p, "sunstreaker_sig_perm_armor", -1.0f);
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _pristineActive[playerIndex] = false;
            _blemishUsed[playerIndex] = false;
            _spLastUnblockable[playerIndex] = 0;
            _prevTempMeleeCnt[playerIndex] = 0;
            _prevTempArmorCnt[playerIndex] = 0;
            _permMeleeStacks[playerIndex] = 0;
            _permArmorStacks[playerIndex] = 0;
            _lastTickSyncMs[playerIndex] = 0;
            _evadeRollMs[playerIndex, 0] = 0;
            _evadeRollMs[playerIndex, 1] = 0;
            _evadeRollRes[playerIndex, 0] = false;
            _evadeRollRes[playerIndex, 1] = false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (nowMs < _lastTickSyncMs[p] + 200) continue;
                _lastTickSyncMs[p] = nowMs;

                float hpR = env.GetHpRatio(p);
                if (hpR <= 0f) continue;

                if (hpR > 0.60f && !_pristineActive[p])
                {
                    _pristineActive[p] = true;
                    env.ApplyBuff(p, "sunstreaker_pristine_evade", -1.0f);
                    env.ApplyBuff(p, "sunstreaker_pristine_armor", -1.0f);
                }
                else if (hpR <= 0.60f && _pristineActive[p])
                {
                    _pristineActive[p] = false;
                    env.ConsumeBuff(p, "sunstreaker_pristine_evade", 99);
                    env.ConsumeBuff(p, "sunstreaker_pristine_armor", 99);
                    OnPremiumModelExpire(p, env);
                }

                if (!_blemishUsed[p] && hpR < 0.40f)
                {
                    _blemishUsed[p] = true;
                    env.SetUnstoppable(p, 5000);
                    env.ApplyBuff(p, "sunstreaker_low_hp_unstoppable", 5.0f);
                    env.ApplyBuff(p, "sunstreaker_low_hp_unstoppable_vfx", 5.0f);
                }

                int curMelee = env.CountBuffs(p, "sunstreaker_heavy_melee_buff");
                if (curMelee < _prevTempMeleeCnt[p])
                {
                    int diff = _prevTempMeleeCnt[p] - curMelee;
                    for (int i = 0; i < diff; i++)
                        OnPremiumModelExpire(p, env);
                }
                _prevTempMeleeCnt[p] = curMelee;

                int curArmor = env.CountBuffs(p, "sunstreaker_sp_armor");
                if (curArmor < _prevTempArmorCnt[p])
                {
                    int diff = _prevTempArmorCnt[p] - curArmor;
                    for (int i = 0; i < diff; i++)
                        OnPremiumModelExpire(p, env);
                }
                _prevTempArmorCnt[p] = curArmor;
            }
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if ((actionType == 4 || actionType == 0x100) && env.RandomFloat() < 0.30f)
            {
                env.ApplyBuff(playerIndex, "sunstreaker_heavy_melee_buff", 5.0f);
                _prevTempMeleeCnt[playerIndex] = env.CountBuffs(playerIndex, "sunstreaker_heavy_melee_buff");
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            float hpR = env.GetHpRatio(playerIndex);
            bool isPristine = (hpR > 0.60f);
            bool isBlemish = (hpR > 0f && hpR < 0.40f);

            if (entered)
            {
                _spLastUnblockable[playerIndex] = 0;
                if (spLevel == 1)
                {
                    if (isPristine)
                    {
                        env.SetUnstoppable(playerIndex, 4000);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_unstoppable", 4.0f);
                    }
                    else if (isBlemish)
                    {
                        _spLastUnblockable[playerIndex] = 1;
                    }
                    else
                    {
                        env.SetUnstoppable(playerIndex, 4000);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_unstoppable", 4.0f);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_armor", 4.0f);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_evade", 4.0f);
                        _prevTempArmorCnt[playerIndex] = env.CountBuffs(playerIndex, "sunstreaker_sp_armor");
                    }
                }
                else if (spLevel == 2)
                {
                    if (isPristine)
                    {
                        _spLastUnblockable[playerIndex] = 2;
                    }
                    else if (isBlemish)
                    {
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_armor", 6.0f);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_evade", 6.0f);
                        _prevTempArmorCnt[playerIndex] = env.CountBuffs(playerIndex, "sunstreaker_sp_armor");
                    }
                    else
                    {
                        env.SetUnstoppable(playerIndex, 6000);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_unstoppable", 6.0f);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_armor", 6.0f);
                        env.ApplyBuff(playerIndex, "sunstreaker_sp_evade", 6.0f);
                        _prevTempArmorCnt[playerIndex] = env.CountBuffs(playerIndex, "sunstreaker_sp_armor");
                    }
                }
            }
            else
            {
                _spLastUnblockable[playerIndex] = 0;
                if (spLevel == 3)
                {
                    env.SetUnstoppable(playerIndex, 6000);
                    env.ApplyBuff(playerIndex, "sunstreaker_sp_unstoppable", 6.0f);
                    env.ApplyBuff(playerIndex, "sunstreaker_sp_armor", 6.0f);
                    env.ApplyBuff(playerIndex, "sunstreaker_sp_evade", 6.0f);
                    _prevTempArmorCnt[playerIndex] = env.CountBuffs(playerIndex, "sunstreaker_sp_armor");
                }
            }
        }

        public override bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env)
        {
            unblockable = false;
            if (attackerIndex < 0 || attackerIndex >= 2 || !Matches(env.GetBotId(attackerIndex))) return false;
            if (_spLastUnblockable[attackerIndex] > 0 && env.IsSpecialAttacking(attackerIndex) && env.IsCurrentHitLast())
            {
                unblockable = true;
                return true;
            }
            return false;
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p > 1) return false;
            if (ctx.IsRanged)
            {
                evade = false;
                return true;
            }

            long nowMs = env.NowMs();
            if (_evadeRollMs[p, 0] > 0 && nowMs >= _evadeRollMs[p, 0] && nowMs - _evadeRollMs[p, 0] < 80)
            {
                evade = _evadeRollRes[p, 0];
                return true;
            }

            float hpR = env.GetHpRatio(p);
            bool res = false;
            if (hpR > 0.60f)
            {
                float oppCrit = env.GetTotalCritChance(1 - p);
                if (oppCrit < 0f) oppCrit = 0f;
                if (oppCrit > 1f) oppCrit = 1f;
                float chance = (env.RandomFloat() < oppCrit) ? 0.30f : 0.10f;
                res = (env.RandomFloat() < chance);
            }
            else if (env.HasBuff(p, "sunstreaker_sp_evade"))
            {
                res = (env.RandomFloat() < 0.10f);
            }
            _evadeRollMs[p, 0] = nowMs;
            _evadeRollRes[p, 0] = res;
            evade = res;
            return true;
        }

        public override void OnEvadeTriggered(int evaderPlayerIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderPlayerIndex < 0 || evaderPlayerIndex >= 2) return;
            if (!Matches(env.GetBotId(evaderPlayerIndex))) return;
            env.ApplyBuff(evaderPlayerIndex, "gp_evade_callout", 1.0f);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || ctx.IsBlocked || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;

            if (!ctx.IsRanged)
            {
                int heavyMelee = env.CountBuffs(ap, "sunstreaker_heavy_melee_buff");
                int permMelee = env.CountBuffs(ap, "sunstreaker_sig_perm_melee");
                float mBonus = 0.14f * heavyMelee + 0.10f * permMelee;
                if (mBonus > 0f)
                    ctx.ModifiedDamage *= (1.0f + mBonus);
            }

            bool isL4 = (ctx.ActionType == 1 && (env.GetComboLightIndex(ap) >= 4 || ctx.HitIndex == 3));
            bool isM2 = (ctx.ActionType == 2 && (env.GetComboMediumIndex(ap) >= 2 || ctx.HitIndex == 1));
            if (isL4 || isM2)
            {
                env.AddMana(ap, 0.15f);
                env.ApplyBuff(ap, "sunstreaker_combo_power_gain", 1.0f);
            }

            if (ctx.IsRanged && env.RandomFloat() < 0.20f)
            {
                string[] debuffs = new string[]
                {
                    "bleed", "burn", "shock", "acid", "poison", "armor_break", "attack_debuff", "stun", "headshot"
                };
                for (int i = 0; i < debuffs.Length; i++)
                {
                    if (env.HasBuff(ap, debuffs[i]))
                    {
                        env.ConsumeBuff(ap, debuffs[i], 1);
                        env.ApplyBuff(ap, "sunstreaker_purify", 1.5f);
                        break;
                    }
                }
            }
        }
    }
}

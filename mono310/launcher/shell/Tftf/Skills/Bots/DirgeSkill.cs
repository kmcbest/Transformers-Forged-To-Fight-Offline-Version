using System;

namespace Tftf.Skills.Bots
{
    // 挽歌 (Dirge / dirge_gs_deluxe2008)
    public sealed class DirgeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "dirge"; } }
        public override string DisplayNameZh { get { return "挽歌"; } }

        private readonly bool[] _initialized = new bool[2];
        private readonly bool[] _fearActive = new bool[2];
        private readonly bool[] _shadowActive = new bool[2];
        private readonly int[] _shadowCounter = new int[2];
        private readonly long[] _nextBleedTickMs = new long[2];
        private readonly long[] _sp3FearEndMs = new long[2];
        private readonly bool[] _mockeryDispelReduction = new bool[2];
        private readonly long[] _oppBlockEnterMs = new long[2];
        private readonly bool[] _oppBlockCounted = new bool[2];
        private readonly long[] _lastShadowActionMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _initialized[playerIndex] = false;
            _fearActive[playerIndex] = false;
            _shadowActive[playerIndex] = false;
            _shadowCounter[playerIndex] = 0;
            _nextBleedTickMs[playerIndex] = 0;
            _sp3FearEndMs[playerIndex] = 0;
            _mockeryDispelReduction[playerIndex] = false;
            _oppBlockEnterMs[playerIndex] = 0;
            _oppBlockCounted[playerIndex] = false;
            _lastShadowActionMs[playerIndex] = 0;
        }

        private void HandleShadowAction(int opp, int dirgeP, bool isBlock, ISkillBridge env)
        {
            long nowMs = env.NowMs();
            _lastShadowActionMs[opp] = nowMs;

            bool inShadow = _shadowActive[opp] || env.HasBuff(opp, "dirge_fear_shadow");
            bool inFear = _fearActive[opp] || env.HasBuff(opp, "dirge_fear_debuff") || env.HasBuff(opp, "dirge_sp3_fear_empower");

            if (inShadow)
            {
                _shadowActive[opp] = true;
                _fearActive[opp] = false;
                _shadowCounter[opp]++;

                if (_shadowCounter[opp] >= 3)
                {
                    _shadowCounter[opp] = 0;
                    _shadowActive[opp] = false;
                    _fearActive[opp] = true;
                    env.ConsumeBuff(opp, "dirge_fear_shadow", 99);
                    env.ApplyBuff(opp, "dirge_fear_debuff", -1.0f);
                    env.ApplyBuff(opp, "dirge_bleed_timer", 10.0f);
                    _nextBleedTickMs[opp] = nowMs + 10000;
                    env.ApplyBuff(dirgeP, "dirge_fear_crit_buff", -1.0f);
                }
                else
                {
                    env.ApplyBuff(opp, "dirge_fear_shadow", -1.0f);
                }
            }
            else if (inFear && !isBlock)
            {
                env.ApplyBuff(opp, "dirge_evade_atk_debuff", 5.0f);
            }
        }

        private void GrantGrimMockery(int dirgeP, ISkillBridge env)
        {
            if (dirgeP < 0 || dirgeP >= 2 || env.GetSigLevel(dirgeP) <= 0) return;
            env.ApplyBuff(dirgeP, "dirge_sig_mockery", 5.0f);
            _mockeryDispelReduction[dirgeP] = true;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                int opp = 1 - p;

                if (!_initialized[p])
                {
                    _initialized[p] = true;
                    _fearActive[opp] = true;
                    _shadowActive[opp] = false;
                    _shadowCounter[opp] = 0;
                    _nextBleedTickMs[opp] = nowMs + 10000;
                    _sp3FearEndMs[opp] = 0;
                    _mockeryDispelReduction[p] = false;

                    if (!env.HasBuff(opp, "dirge_fear_debuff"))
                        env.ApplyBuff(opp, "dirge_fear_debuff", -1.0f);
                    if (!env.HasBuff(opp, "dirge_bleed_timer"))
                        env.ApplyBuff(opp, "dirge_bleed_timer", 10.0f);
                    if (!env.HasBuff(p, "dirge_fear_crit_buff"))
                        env.ApplyBuff(p, "dirge_fear_crit_buff", -1.0f);
                }

                if (_sp3FearEndMs[opp] > 0 && nowMs >= _sp3FearEndMs[opp])
                {
                    _sp3FearEndMs[opp] = 0;
                    if (_fearActive[opp])
                        env.ApplyBuff(opp, "dirge_fear_debuff", -1.0f);
                }

                if (env.HasBuff(opp, "dirge_fear_shadow"))
                {
                    _shadowActive[opp] = true;
                    _fearActive[opp] = false;
                }

                if (_shadowActive[opp] && _oppBlockEnterMs[opp] > 0 && !_oppBlockCounted[opp])
                {
                    if (nowMs - _oppBlockEnterMs[opp] >= 200 && nowMs - _lastShadowActionMs[opp] >= 200)
                    {
                        _oppBlockCounted[opp] = true;
                        HandleShadowAction(opp, p, true, env);
                    }
                }

                if (_fearActive[opp] && _nextBleedTickMs[opp] > 0 && nowMs >= _nextBleedTickMs[opp])
                {
                    _nextBleedTickMs[opp] = nowMs + 10000;
                    env.ApplyBuff(opp, "dirge_bleed_timer", 10.0f);
                    bool sp3Empowered = (_sp3FearEndMs[opp] > nowMs);
                    env.ApplyBuff(opp, "dirge_fear_bleed", 2.0f);
                    if (sp3Empowered)
                        env.ApplyBuff(opp, "dirge_fear_bleed", 2.0f);
                }

                bool oppBleeding = env.HasBuff(opp, "bleed") || env.HasBuff(opp, "dmg_bleed") || env.HasBuff(opp, "dirge_fear_bleed");
                if (oppBleeding)
                {
                    if (!env.HasBuff(p, "dirge_bleed_crit_dmg"))
                        env.ApplyBuff(p, "dirge_bleed_crit_dmg", -1.0f);
                    if (!env.HasBuff(p, "dirge_bleed_power_rate"))
                        env.ApplyBuff(p, "dirge_bleed_power_rate", -1.0f);
                }
                else
                {
                    if (env.HasBuff(p, "dirge_bleed_crit_dmg"))
                        env.ConsumeBuff(p, "dirge_bleed_crit_dmg", 99);
                    if (env.HasBuff(p, "dirge_bleed_power_rate"))
                        env.ConsumeBuff(p, "dirge_bleed_power_rate", 99);
                }
            }
        }

        public override void OnOpponentDodgeEnter(int opponentIndex, bool isSidestep, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2) return;
            int dirgeP = 1 - opponentIndex;
            if (!Matches(env.GetBotId(dirgeP))) return;

            long nowMs = env.NowMs();
            _oppBlockEnterMs[opponentIndex] = 0;
            _oppBlockCounted[opponentIndex] = true;
            if (nowMs - _lastShadowActionMs[opponentIndex] < 200) return;
            HandleShadowAction(opponentIndex, dirgeP, false, env);
        }

        public override void OnOpponentBlockState(int opponentIndex, bool entered, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2) return;
            int dirgeP = 1 - opponentIndex;
            if (!Matches(env.GetBotId(dirgeP))) return;

            long nowMs = env.NowMs();
            if (entered)
            {
                _oppBlockEnterMs[opponentIndex] = nowMs;
                _oppBlockCounted[opponentIndex] = false;
            }
            else
            {
                long enterMs = _oppBlockEnterMs[opponentIndex];
                _oppBlockEnterMs[opponentIndex] = 0;
                if (enterMs > 0 && !_oppBlockCounted[opponentIndex])
                {
                    long held = nowMs - enterMs;
                    if (held >= 150 && nowMs - _lastShadowActionMs[opponentIndex] >= 200)
                    {
                        _oppBlockCounted[opponentIndex] = true;
                        HandleShadowAction(opponentIndex, dirgeP, true, env);
                    }
                }
            }
        }

        public override void OnEvadeTriggered(int evaderPlayerIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderPlayerIndex < 0 || evaderPlayerIndex >= 2 || isRanged) return;
            if (!Matches(env.GetBotId(evaderPlayerIndex))) return;
            int opp = 1 - evaderPlayerIndex;
            if (_fearActive[opp])
                GrantGrimMockery(evaderPlayerIndex, env);
        }

        public override void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env)
        {
            if (ctx == null || !ctx.IsMissed || !Matches(ctx.TargetBotId)) return;
            int dirgeP = ctx.TargetIndex;
            int opp = ctx.AttackerIndex;
            if (opp < 0 || opp >= 2 || dirgeP < 0 || dirgeP >= 2) return;
            bool isMelee = (ctx.AttackLevel == 1 || ctx.AttackLevel == 2 || ctx.AttackLevel == 4);
            if (isMelee && _fearActive[opp])
                GrantGrimMockery(dirgeP, env);
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            if (Matches(ctx.TargetBotId))
            {
                int dirgeP = ctx.TargetIndex;
                int opp = ctx.AttackerIndex;

                if (_shadowActive[opp] && _shadowCounter[opp] > 0)
                {
                    _shadowCounter[opp] = 0;
                    env.ConsumeBuff(opp, "dirge_fear_shadow", 99);
                    env.ApplyBuff(opp, "dirge_fear_shadow", -1.0f);
                }

                if (_fearActive[opp] && _sp3FearEndMs[opp] <= nowMs && !ctx.IsRanged && ctx.SpecialIndex == 0)
                {
                    float baseChance = 0f;
                    if (ctx.ActionType == 1) baseChance = 0.20f;
                    else if (ctx.ActionType == 2 || ctx.ActionType == 32) baseChance = 0.40f;

                    if (baseChance > 0f)
                    {
                        if (_mockeryDispelReduction[dirgeP]) baseChance -= 0.10f;
                        if (baseChance < 0.05f) baseChance = 0.05f;
                        if (env.RandomFloat() < baseChance)
                        {
                            _fearActive[opp] = false;
                            _shadowActive[opp] = true;
                            _shadowCounter[opp] = 0;
                            _mockeryDispelReduction[dirgeP] = false;
                            _nextBleedTickMs[opp] = 0;
                            env.ConsumeBuff(opp, "dirge_fear_debuff", 99);
                            env.ConsumeBuff(opp, "dirge_bleed_timer", 99);
                            env.ConsumeBuff(dirgeP, "dirge_fear_crit_buff", 99);
                            env.ApplyBuff(opp, "dirge_fear_shadow", -1.0f);
                        }
                    }
                }

                int atkDebCnt = env.CountBuffs(opp, "dirge_evade_atk_debuff");
                if (atkDebCnt > 0)
                {
                    float mult = 1.0f - 0.40f * atkDebCnt;
                    if (mult < 0.15f) mult = 0.15f;
                    ctx.ModifiedDamage *= mult;
                }
            }

            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;

                if (env.HasBuff(ap, "dirge_sig_mockery"))
                    ctx.ModifiedDamage *= 1.60f;

                if (ctx.IsCrit && (env.HasBuff(tp, "bleed") || env.HasBuff(tp, "dmg_bleed") || env.HasBuff(tp, "dirge_fear_bleed")))
                    ctx.ModifiedDamage *= 1.30f;

                if (ctx.SpecialIndex == 1 && _fearActive[tp])
                    ctx.ModifiedDamage *= 1.35f;

                if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                {
                    env.ConsumeBuff(tp, "dirge_sp2_burn", 99);
                    env.ConsumeBuff(tp, "dirge_sp2_burn_fear", 99);
                    if (_fearActive[tp])
                        env.ApplyBuff(tp, "dirge_sp2_burn_fear", 8.0f);
                    else
                        env.ApplyBuff(tp, "dirge_sp2_burn", 4.0f);
                }

                if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
                {
                    _sp3FearEndMs[tp] = nowMs + 30000;
                    _fearActive[tp] = true;
                    _shadowActive[tp] = false;
                    _shadowCounter[tp] = 0;

                    env.ConsumeBuff(tp, "dirge_fear_debuff", 99);
                    env.ConsumeBuff(tp, "dirge_fear_shadow", 99);
                    env.ApplyBuff(tp, "dirge_sp3_fear_empower", 30.0f);
                    env.ApplyBuff(ap, "dirge_fear_crit_buff", -1.0f);
                    env.ApplyBuff(tp, "dirge_bleed_timer", 10.0f);
                    _nextBleedTickMs[tp] = nowMs + 10000;
                }
            }
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return false;
            int opp = 1 - playerIndex;
            if (env.HasBuff(opp, "bleed") || env.HasBuff(opp, "dmg_bleed") || env.HasBuff(opp, "dirge_fear_bleed"))
            {
                mult = 1.10f;
                return true;
            }
            return false;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if (spLevel == 1 && entered && _fearActive[1 - playerIndex])
                env.ApplyBuff(playerIndex, "dirge_sp1_fear_boost", 3.0f);
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            if ((actionType == 16 || actionType == 0x201) &&
                _fearActive[1 - playerIndex] && !env.HasBuff(playerIndex, "dirge_sp1_fear_boost"))
            {
                env.ApplyBuff(playerIndex, "dirge_sp1_fear_boost", 3.0f);
            }
        }
    }
}

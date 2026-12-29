using System;

namespace Tftf.Skills.Bots
{
    // 黄蜂勇士 (Waspinator / waspinator_gs_deluxe)
    public sealed class WaspinatorSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "waspinator"; } }
        public override string DisplayNameZh { get { return "黄蜂勇士"; } }

        private readonly bool[] _rangedOn = new bool[2];
        private readonly bool[] _spDmgOn = new bool[2];
        private readonly bool[] _reviveUsed = new bool[2];
        private readonly bool[] _reviveActive = new bool[2];
        private readonly bool[] _revivePendingKd = new bool[2];
        private readonly bool[] _slowmoActive = new bool[2];
        private readonly long[] _slowmoEndMs = new long[2];
        private readonly long[] _reviveEndMs = new long[2];
        private readonly int[] _healTicksLeft = new int[2];
        private readonly long[] _nextHealMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _rangedOn[playerIndex] = false;
            _spDmgOn[playerIndex] = false;
            _reviveUsed[playerIndex] = false;
            _reviveActive[playerIndex] = false;
            _revivePendingKd[playerIndex] = false;
            if (_slowmoActive[playerIndex])
            {
                _slowmoActive[playerIndex] = false;
                env.SetTimeScale(1.0f, 0);
            }
            _slowmoEndMs[playerIndex] = 0;
            _reviveEndMs[playerIndex] = 0;
            _healTicksLeft[playerIndex] = 0;
            _nextHealMs[playerIndex] = 0;
            env.ConsumeBuff(playerIndex, "waspinator_sig_revive", 99);
            env.ConsumeBuff(playerIndex, "waspinator_sig_ranged_speed", 99);
            env.ConsumeBuff(playerIndex, "waspinator_passive_ranged_speed", 99);
            env.ConsumeBuff(playerIndex, "waspinator_low_hp_sp_dmg", 99);
        }

        public override float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env)
        {
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return finalDamage;
            if (_reviveActive[targetIndex]) return 0f;

            if (env.GetSigLevel(targetIndex) > 0 && !_reviveUsed[targetIndex] && !env.HasBuff(targetIndex, "solus_rune_eternal_night"))
            {
                float curHp = env.GetHp(targetIndex);
                if (curHp > 0f && (curHp - finalDamage) <= 1.0f)
                {
                    float clamped = curHp > 1.0f ? (curHp - 1.0f) : 0f;
                    long nowMs = env.NowMs();
                    _reviveUsed[targetIndex] = true;
                    _reviveActive[targetIndex] = true;
                    _revivePendingKd[targetIndex] = true;
                    _slowmoActive[targetIndex] = true;
                    _slowmoEndMs[targetIndex] = nowMs + 1800;
                    _reviveEndMs[targetIndex] = nowMs + 3000;
                    _healTicksLeft[targetIndex] = 6;
                    _nextHealMs[targetIndex] = nowMs + 450;

                    env.ApplyBuff(targetIndex, "waspinator_sig_revive", 3.0f);
                    env.Overlay(string.Format("[{0}] 不死鸟黄蜂勇士！复活站起并进入无敌回血！", targetIndex == 0 ? "黄蜂勇士" : "敌方黄蜂勇士"));
                    return clamped;
                }
            }
            return finalDamage;
        }

        public override bool OnInvulnerableCheck(int targetIndex, out bool invulnerable, ISkillBridge env)
        {
            invulnerable = false;
            if (targetIndex < 0 || targetIndex >= 2 || !Matches(env.GetBotId(targetIndex))) return false;
            if (_reviveActive[targetIndex])
            {
                invulnerable = true;
                return true;
            }
            return false;
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                if (_revivePendingKd[p])
                {
                    _revivePendingKd[p] = false;
                    env.SetTimeScale(0.35f, 1800);
                    env.TriggerKnockdownHitReact(p);
                }
                if (_slowmoActive[p] && nowMs >= _slowmoEndMs[p])
                {
                    _slowmoActive[p] = false;
                    env.SetTimeScale(1.0f, 0);
                }
                if (_reviveActive[p])
                {
                    if (_healTicksLeft[p] > 0 && nowMs >= _nextHealMs[p])
                    {
                        _healTicksLeft[p]--;
                        _nextHealMs[p] = nowMs + 450;
                        env.Heal(p, env.GetMaxHp(p) * 0.05f);
                    }
                    if (nowMs >= _reviveEndMs[p])
                    {
                        _reviveActive[p] = false;
                        env.ConsumeBuff(p, "waspinator_sig_revive", 99);
                    }
                }

                float hpR = env.GetHpRatio(p);
                if (hpR > 0f && hpR <= 0.50f && !_rangedOn[p])
                {
                    _rangedOn[p] = true;
                    if (env.GetSigLevel(p) > 0)
                        env.ApplyBuff(p, "waspinator_sig_ranged_speed", -1.0f);
                    env.ApplyBuff(p, "waspinator_passive_ranged_speed", -1.0f);
                }
                else if (hpR > 0.50f && _rangedOn[p])
                {
                    _rangedOn[p] = false;
                    env.ConsumeBuff(p, "waspinator_sig_ranged_speed", 99);
                    env.ConsumeBuff(p, "waspinator_passive_ranged_speed", 99);
                }

                if (hpR > 0f && hpR <= 0.25f && !_spDmgOn[p])
                {
                    _spDmgOn[p] = true;
                    env.ApplyBuff(p, "waspinator_low_hp_sp_dmg", -1.0f);
                }
                else if (hpR > 0.25f && _spDmgOn[p])
                {
                    _spDmgOn[p] = false;
                    env.ConsumeBuff(p, "waspinator_low_hp_sp_dmg", 99);
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || !Matches(ctx.AttackerBotId)) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;
            if (ctx.SpecialIndex >= 1 && _spDmgOn[ap])
                ctx.ModifiedDamage *= 1.30f;

            if (ctx.IsBlocked) return;
            if (ctx.SpecialIndex == 0)
            {
                if (ctx.IsHeavy)
                    env.ApplyBuff(tp, "waspinator_heavy_resist_debuff", 5.0f);
                else if (ctx.IsRanged)
                    env.ApplyBuff(tp, "waspinator_ranged_resist_debuff", 2.0f);
            }
            else if (ctx.SpecialIndex == 1 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "waspinator_sp1_anti_evade", 4.0f);
            }
            else if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "waspinator_sp2_resist_debuff", 5.0f);
            }
            else if (ctx.SpecialIndex == 3 && ctx.IsLastHit)
            {
                env.ApplyBuff(tp, "waspinator_s3_burn", 5.0f);
            }
        }

        public override bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env)
        {
            rollResult = false;
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            if (ctx.ModifierId.IndexOf("waspinator_s3_burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                ctx.ModifierId.IndexOf("waspinator_sp1_anti_evade", StringComparison.OrdinalIgnoreCase) >= 0 ||
                ctx.ModifierId.IndexOf("waspinator_sp2_resist_debuff", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                if (!ctx.CurrentHitIsLast)
                {
                    rollResult = false;
                    return true;
                }
            }
            return false;
        }
    }
}

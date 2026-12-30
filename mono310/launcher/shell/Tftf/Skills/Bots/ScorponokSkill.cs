using System;

namespace Tftf.Skills.Bots
{
    // 巨蝎勇士 (Scorponok BW / scorponok_bw_kabam) — ported 1:1 from skill_scorponok.c
    public sealed class ScorponokSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "scorponok_bw_kabam"; } }
        public override string DisplayNameZh { get { return "巨蝎勇士"; } }

        private readonly int[] _prevManaBars = new int[2];
        private readonly bool[] _barsInited = new bool[2];
        private readonly bool[] _spDazeDone = new bool[2];
        private readonly bool[] _bfPendingExpire = new bool[2];
        private readonly int[] _bfPeakStacks = new int[2];
        private readonly long[] _bfExpireMs = new long[2];

        private static int CountBackfireStacks(int opp, ISkillBridge env)
        {
            return env.CountBuffs(opp, "scorponok_venom_backfire_passive") +
                   env.CountBuffs(opp, "scorponok_venom_backfire_sp2");
        }

        private static void ConsumeAllBackfire(int opp, ISkillBridge env)
        {
            env.ConsumeBuff(opp, "scorponok_venom_backfire_passive", 99);
            env.ConsumeBuff(opp, "scorponok_venom_backfire_sp2", 99);
        }

        private void ConvertChargesToBackfire(int scorpP, int opp, bool isSp2, ISkillBridge env)
        {
            int charges = env.CountBuffs(scorpP, "scorponok_venom_charge");
            if (charges <= 0) return;

            env.ConsumeBuff(scorpP, "scorponok_venom_charge", charges);
            string modId = isSp2 ? "scorponok_venom_backfire_sp2" : "scorponok_venom_backfire_passive";
            for (int i = 0; i < charges; i++)
            {
                env.ApplyBuff(opp, modId, 12.0f);
            }

            long nowMs = env.NowMs();
            int totalBf = CountBackfireStacks(opp, env);
            if (totalBf < charges) totalBf = charges;

            _bfPendingExpire[opp] = true;
            _bfExpireMs[opp] = nowMs + 12000;
            if (totalBf > _bfPeakStacks[opp])
            {
                _bfPeakStacks[opp] = totalBf;
            }

            env.Overlay(string.Format("[{0}] 转化 {1} 层毒液充能 -> P{2} {3} 层逆火 (12s)",
                scorpP == 0 ? "我方" : "敌方", charges, opp, totalBf));
            env.Log(string.Format("SCORPONOK: P{0} {1} converted {2} venom charge(s) -> {3} backfire stack(s) on P{4} (12.0s)",
                scorpP, isSp2 ? "SP2" : "Heavy", charges, totalBf, opp));
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _prevManaBars[playerIndex] = 0;
                _barsInited[playerIndex] = false;
                _spDazeDone[playerIndex] = false;
                _bfPendingExpire[playerIndex] = false;
                _bfPeakStacks[playerIndex] = 0;
                _bfExpireMs[playerIndex] = 0;
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;

                // 1. 满格能量获取毒液充能 (首帧对齐初始能量条)
                float curMana = env.GetMana(p);
                int curBars = (curMana >= -0.005f) ? (int)(curMana + 0.005f) : 0;
                if (curBars < 0) curBars = 0;
                if (curBars > 3) curBars = 3;
                if (!_barsInited[p])
                {
                    _prevManaBars[p] = curBars;
                    _barsInited[p] = true;
                }
                else if (curBars > _prevManaBars[p])
                {
                    int gained = curBars - _prevManaBars[p];
                    for (int i = 0; i < gained; i++)
                    {
                        env.ApplyBuff(p, "scorponok_venom_charge", -1.0f);
                    }
                    env.Overlay(string.Format("[{0}] 充满能量 -> 毒液充能 +{1} (当前 {2} 层)",
                        p == 0 ? "我方" : "敌方", gained, env.CountBuffs(p, "scorponok_venom_charge")));
                    env.Log(string.Format("SCORPONOK: P{0} filled bar(s) ({1} -> {2}) -> +{3} venom charge",
                        p, _prevManaBars[p], curBars, gained));
                }
                _prevManaBars[p] = curBars;

                // 2. 检测逆火自然到期 (>=3层施加500% 4秒震击)
                int opp = 1 - p;
                if (_bfPendingExpire[opp])
                {
                    int liveStacks = CountBackfireStacks(opp, env);
                    if (liveStacks > _bfPeakStacks[opp])
                    {
                        _bfPeakStacks[opp] = liveStacks;
                    }
                    if ((nowMs >= _bfExpireMs[opp] + 150) || (liveStacks == 0 && nowMs + 300 >= _bfExpireMs[opp]))
                    {
                        int peak = _bfPeakStacks[opp];
                        _bfPendingExpire[opp] = false;
                        _bfExpireMs[opp] = 0;
                        _bfPeakStacks[opp] = 0;
                        if (peak >= 3)
                        {
                            env.ApplyBuff(opp, "scorponok_backfire_expire_shock", 4.0f);
                            env.Overlay(string.Format("逆火 {0} 层到期 -> 触发 500% 震击 (4s)!", peak));
                            env.Log(string.Format("SCORPONOK: P{0} expired {1} backfire stacks -> scorponok_backfire_expire_shock (4.0s)", opp, peak));
                        }
                    }
                }
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 攻击方 attack_buff 显式乘算: 每层毒液充能 +20% 攻击力
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId))
            {
                int charges = env.CountBuffs(ap, "scorponok_venom_charge");
                if (charges > 0)
                {
                    ctx.ModifiedDamage *= (1.0f + 0.20f * (float)charges);
                }
            }

            // 1. [觉醒] 再生毒素: 巨蝎作为受击方，觉醒且自身持有毒液充能时，受到非特殊攻击修复 65% 所造成伤害
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId) && ctx.SpecialIndex == 0 && ctx.ModifiedDamage > 0.0f &&
                env.GetSigLevel(tp) > 0 && env.CountBuffs(tp, "scorponok_venom_charge") > 0)
            {
                float healAmt = ctx.ModifiedDamage * 0.65f;
                env.Heal(tp, healAmt);
                env.Log(string.Format("SCORPONOK: Regenerative Toxin P{0} healed {1:0.0} (65% of {2:0.0} dmg)",
                    tp, healAmt, ctx.ModifiedDamage));
            }

            // 2. 巨蝎作为攻击方: SP1/SP3 命中目眩 + 重击/SP2末击转化毒液充能
            if (ap >= 0 && ap < 2 && tp >= 0 && tp < 2 && Matches(ctx.AttackerBotId) && !ctx.IsBlocked)
            {
                if (ctx.SpecialIndex == 1 && !_spDazeDone[ap])
                {
                    _spDazeDone[ap] = true;
                    env.ApplyBuff(tp, "scorponok_sp1_daze", 9.5f);
                    env.Log(string.Format("SCORPONOK: P{0} SP1 hit -> applied scorponok_sp1_daze (9.5s) to P{1}", ap, tp));
                }
                else if (ctx.SpecialIndex == 3 && !_spDazeDone[ap])
                {
                    _spDazeDone[ap] = true;
                    env.ApplyBuff(tp, "scorponok_sp3_daze", 26.0f);
                    env.Log(string.Format("SCORPONOK: P{0} SP3 hit -> applied scorponok_sp3_daze (26.0s) to P{1}", ap, tp));
                }

                if (ctx.SpecialIndex == 0 && ctx.IsHeavy)
                {
                    ConvertChargesToBackfire(ap, tp, false, env);
                }
                else if (ctx.SpecialIndex == 2 && ctx.IsLastHit)
                {
                    ConvertChargesToBackfire(ap, tp, true, env);
                }
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                _spDazeDone[playerIndex] = false;
            }
            else if (spLevel == 3 && !_spDazeDone[playerIndex])
            {
                // SP3 兜底保证命中后必然挂上 26s 目眩
                int opp = 1 - playerIndex;
                _spDazeDone[playerIndex] = true;
                env.ApplyBuff(opp, "scorponok_sp3_daze", 26.0f);
                env.Log(string.Format("SCORPONOK: P{0} SP3 end fallback -> applied scorponok_sp3_daze (26.0s) to P{1}", playerIndex, opp));
            }
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex >= 2 || !entered || spLevel <= 0) return;
            int scorpP = 1 - opponentIndex;
            if (!Matches(env.GetBotId(scorpP))) return;

            int stacks = CountBackfireStacks(opponentIndex, env);
            if (stacks <= 0) return;

            float atk = env.GetAttack(scorpP);
            float dmg = atk * 1.53f * (float)stacks;
            env.DealDamage(opponentIndex, dmg);
            ConsumeAllBackfire(opponentIndex, env);

            _bfPendingExpire[opponentIndex] = false;
            _bfExpireMs[opponentIndex] = 0;
            _bfPeakStacks[opponentIndex] = 0;

            env.Overlay(string.Format("逆火触发 ({0}层) -> 瞬间震击 {1:0} 伤害!", stacks, dmg));
            env.Log(string.Format("SCORPONOK: Opponent P{0} used SP{1} -> Backfire {2} stacks dealt {3:0.0} instant shock (atk={4:0.0}) and consumed",
                opponentIndex, spLevel, stacks, dmg, atk));
        }
    }
}

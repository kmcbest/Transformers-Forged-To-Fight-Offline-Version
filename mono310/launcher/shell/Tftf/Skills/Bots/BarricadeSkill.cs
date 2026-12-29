using System;

namespace Tftf.Skills.Bots
{
    // 路障 (Barricade CIN DOTM) — ported 1:1 from skill_barricade.c
    public sealed class BarricadeSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "barricade_cin_dotm"; } }
        public override string DisplayNameZh { get { return "路障"; } }

        private readonly long[] _knockdownStandupMs = new long[2];
        private readonly long[,] _lastEvadeMs = new long[2, 2];
        private readonly bool[,] _lastEvadeRes = new bool[2, 2];
        private readonly long[] _lastCdLogMs = new long[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _knockdownStandupMs[playerIndex] = 0;
                _lastEvadeMs[playerIndex, 0] = 0;
                _lastEvadeMs[playerIndex, 1] = 0;
                _lastEvadeRes[playerIndex, 0] = false;
                _lastEvadeRes[playerIndex, 1] = false;
                _lastCdLogMs[playerIndex] = 0;
            }
        }

        private static void CheckLongBackfire(int tp, ISkillBridge env)
        {
            int cur = env.CountBuffs(tp, "barricade_backfire_ranged") + env.CountBuffs(tp, "barricade_backfire_sp1");
            if (cur >= 3 && !env.HasBuff(tp, "barricade_backfire_long"))
            {
                env.ApplyBuff(tp, "barricade_backfire_long", -1.0f);
                env.Log(string.Format("BARRICADE_LONG_BACKFIRE: P{0} reached {1} simultaneous Backfire stacks -> applied permanent unpurifiable barricade_backfire_long", tp, cur));
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            long nowMs = env.NowMs();

            // 1. 作为受击方: 重击/SP末击被击倒 -> 约900ms起身后结算三项起身增益
            if (ctx.TargetIndex >= 0 && ctx.TargetIndex < 2 && Matches(ctx.TargetBotId))
            {
                if (!ctx.IsBlocked && (ctx.IsHeavy || (ctx.SpecialIndex > 0 && ctx.IsLastHit)))
                {
                    _knockdownStandupMs[ctx.TargetIndex] = nowMs + 900;
                }
            }

            // 2. 作为攻击方: 远程普攻(命中或被防) 20% 逆火、SP1末击逆火、SP2末击能量窃取
            if (ctx.AttackerIndex >= 0 && ctx.AttackerIndex < 2 && Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;
                if (tp < 0 || tp > 1) return;

                bool awakened = env.GetSigLevel(ap) > 0;
                if (ctx.SpecialIndex == 0 && ctx.IsRanged)
                {
                    if (env.RandomFloat() < 0.20f)
                    {
                        float dur = awakened ? 10.2f : 6.0f;
                        if (!awakened)
                        {
                            env.ConsumeBuff(tp, "barricade_backfire_ranged", 99);
                            env.ConsumeBuff(tp, "barricade_backfire_sp1", 99);
                        }
                        env.ApplyBuff(tp, "barricade_backfire_ranged", dur);
                        if (awakened) CheckLongBackfire(tp, env);
                        env.Overlay(string.Format("[{0}] 远程触发逆火 ({1:0.0}s)", ap == 0 ? "我方" : "敌方", dur));
                        env.Log(string.Format("BARRICADE: P{0} basic ranged ({1}) -> applied barricade_backfire_ranged ({2:0.0}s) to P{3}",
                            ap, ctx.IsBlocked ? "blocked" : "hit", dur, tp));
                    }
                }
                else if (!ctx.IsBlocked && ctx.SpecialIndex == 1 && ctx.IsLastHit)
                {
                    float dur = awakened ? 15.3f : 9.0f;
                    if (!awakened)
                    {
                        env.ConsumeBuff(tp, "barricade_backfire_ranged", 99);
                        env.ConsumeBuff(tp, "barricade_backfire_sp1", 99);
                    }
                    env.ApplyBuff(tp, "barricade_backfire_sp1", dur);
                    if (awakened) CheckLongBackfire(tp, env);
                    env.Overlay(string.Format("[{0}] SP1 命中 -> 施加逆火 ({1:0.0}s)", ap == 0 ? "我方" : "敌方", dur));
                    env.Log(string.Format("BARRICADE: P{0} SP1 last hit -> applied barricade_backfire_sp1 ({1:0.0}s) to P{2}", ap, dur, tp));
                }
                else if (!ctx.IsBlocked && ctx.SpecialIndex == 2 && ctx.IsLastHit)
                {
                    float oppMana = env.GetMana(tp);
                    float steal = oppMana * 0.36f;
                    if (steal > 0.0f)
                    {
                        env.AddMana(tp, -steal);
                        env.AddMana(ap, steal);
                    }
                    env.ApplyBuff(tp, "barricade_sp2_power_steal", 0.05f);
                    env.Overlay(string.Format("[{0}] 能量窃取 {1:F2} 格!", ap == 0 ? "我方" : "敌方", steal));
                    env.Log(string.Format("BARRICADE: P{0} SP2 last hit stole {1:F3} bars (36% of {2:F3}) from P{3}",
                        ap, steal, oppMana, tp));
                }
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (_knockdownStandupMs[p] > 0 && nowMs >= _knockdownStandupMs[p])
                {
                    _knockdownStandupMs[p] = 0;
                    if (!Matches(env.GetBotId(p))) continue;

                    if (env.RandomFloat() < 0.85f)
                    {
                        env.ApplyBuff(p, "barricade_knockdown_evade_melee", 3.0f);
                    }
                    if (env.RandomFloat() < 0.85f)
                    {
                        env.ApplyBuff(p, "barricade_knockdown_evade_ranged", 3.0f);
                    }
                    if (env.RandomFloat() < 0.40f)
                    {
                        env.ApplyBuff(p, "barricade_knockdown_crit_rate", 7.5f);
                    }
                    env.Log(string.Format("BARRICADE: P{0} knockdown standup resolved evade/crit rolls", p));
                }
            }
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || !Matches(ctx.BotId)) return false;
            int p = ctx.PlayerIndex;
            if (p < 0 || p > 1) return false;

            int rIdx = ctx.IsRanged ? 1 : 0;
            string buffKey = rIdx != 0 ? "barricade_knockdown_evade_ranged" : "barricade_knockdown_evade_melee";
            if (!env.HasBuff(p, buffKey)) return false;

            long nowMs = env.NowMs();
            if (_lastEvadeMs[p, rIdx] > 0 && nowMs - _lastEvadeMs[p, rIdx] < 80)
            {
                evade = _lastEvadeRes[p, rIdx];
                return true; // dual-branch truncation
            }

            bool triggered = env.RandomFloat() < 0.85f;
            _lastEvadeMs[p, rIdx] = nowMs;
            _lastEvadeRes[p, rIdx] = triggered;
            evade = triggered;
            env.Log(string.Format("BARRICADE_EVADE_{0}: P{1} -> {2} (85%)",
                rIdx != 0 ? "RANGED" : "MELEE", p, triggered ? "EVADED" : "MISS_ROLL"));
            return true; // dual-branch truncation
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex > 1) return;
            if (!Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex > 1 || !entered || spLevel != 3) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            env.ApplyBuff(playerIndex, "barricade_sp3_crit_rate", 25.0f);
            env.Overlay(string.Format("[{0}] SP3 暴击几率 +25% (25s)", playerIndex == 0 ? "我方" : "敌方"));
            env.Log(string.Format("BARRICADE: P{0} SP3 activated -> barricade_sp3_crit_rate (+25%, 25.0s)", playerIndex));
        }

        public override void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (opponentIndex < 0 || opponentIndex > 1 || !entered || spLevel <= 0) return;
            int bp = 1 - opponentIndex;
            if (!Matches(env.GetBotId(bp))) return;

            int rangedStacks = env.CountBuffs(opponentIndex, "barricade_backfire_ranged");
            int sp1Stacks = env.CountBuffs(opponentIndex, "barricade_backfire_sp1");
            int longStacks = env.CountBuffs(opponentIndex, "barricade_backfire_long");
            int stacks = rangedStacks + sp1Stacks + longStacks;
            if (stacks <= 0) return;

            float atk = env.GetAttack(bp);
            float dmg = atk * 1.00f * (float)stacks;
            env.DealDamage(opponentIndex, dmg);
            if (rangedStacks > 0) env.ConsumeBuff(opponentIndex, "barricade_backfire_ranged", rangedStacks);
            if (sp1Stacks > 0) env.ConsumeBuff(opponentIndex, "barricade_backfire_sp1", sp1Stacks);
            if (longStacks > 0) env.ConsumeBuff(opponentIndex, "barricade_backfire_long", longStacks);

            env.Overlay(string.Format("逆火触发 ({0}层) -> 造成 {1:F0} 瞬时伤害!", stacks, dmg));
            env.Log(string.Format("BARRICADE: Opponent P{0} used SP{1} -> Backfire {2} stacks dealt {3:F1} instant dmg (atk={4:F1}) and consumed",
                opponentIndex, spLevel, stacks, dmg, atk));
        }

        public override bool OnCritDamageMod(int attackerIndex, int atkLevel, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            // 仅近战攻击 (非远程 flag 8)
            if ((atkLevel & 8) != 0 || (atkLevel & (1 | 2 | 4 | 16 | 32 | 64)) == 0) return false;

            float oppMana = env.GetMana(1 - attackerIndex);
            if (oppMana <= 0.0f) return false;
            float pct = oppMana / 3.0f;
            if (pct > 1.0f) pct = 1.0f;
            float added = 1.44f * pct;
            bonus += added;

            long nowMs = env.NowMs();
            if (_lastCdLogMs[attackerIndex] == 0 || nowMs >= _lastCdLogMs[attackerIndex] + 1000)
            {
                _lastCdLogMs[attackerIndex] = nowMs;
                env.Log(string.Format("BARRICADE_CRIT_DMG: P{0} melee bonus=+{1:F2} (opp_mana={2:F2})",
                    attackerIndex, added, oppMana));
            }
            return true;
        }
    }
}

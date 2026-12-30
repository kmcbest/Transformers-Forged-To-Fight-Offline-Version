using System;

namespace Tftf.Skills.Bots
{
    // 野牛 (Tantrum / tantrum_gs_kabam) — ported 1:1 from skill_tantrum.c
    public sealed class TantrumSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "tantrum_gs_kabam"; } }
        public override string DisplayNameZh { get { return "野牛"; } }

        private readonly long[] _blockStartMs = new long[2];
        private readonly long[] _chargeMs = new long[2] { 1500, 1500 };
        private readonly bool[] _chargeActive = new bool[2];
        private readonly long[] _unstopEndMs = new long[2];
        private readonly long[] _unstopCdEndMs = new long[2];
        private readonly long[] _lastDashMs = new long[2];
        private readonly int[] _frenzyGainCounter = new int[2];

        private static readonly string[] DamagingDebuffTokens = new string[]
        {
            "dmg_bleed", "dmg_burn", "dmg_shock", "dmg_acid", "dmg_poison",
            "bleed", "burn", "shock", "acid", "poison"
        };

        private static bool IsDamagingDebuff(string modId)
        {
            if (string.IsNullOrEmpty(modId)) return false;
            if (modId.IndexOf("anti", StringComparison.OrdinalIgnoreCase) >= 0 ||
                modId.IndexOf("immune", StringComparison.OrdinalIgnoreCase) >= 0)
                return false;
            return modId.IndexOf("bleed", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("burn", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("shock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("acid", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   modId.IndexOf("poison", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static int TotalMeleeStacks(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return 0;
            int total = env.CountBuffs(p, "tantrum_dash_melee_buff")
                      + env.CountBuffs(p, "tantrum_sp3_melee_buff");
            if (total > 10) total = 10;
            return total;
        }

        private static void PurifyAllDamagingDebuffs(int p, ISkillBridge env)
        {
            for (int i = 0; i < DamagingDebuffTokens.Length; i++)
            {
                int c = env.CountBuffs(p, DamagingDebuffTokens[i]);
                if (c > 0)
                {
                    env.ConsumeBuff(p, DamagingDebuffTokens[i], c);
                }
            }
        }

        private static void TriggerFrenzy(int p, ISkillBridge env)
        {
            env.ApplyBuff(p, "tantrum_sig_frenzy", 6.0f);
            PurifyAllDamagingDebuffs(p, env);

            bool unstop = false;
            if (env.RandomFloat() < 0.20f)
            {
                unstop = true;
                env.SetUnstoppable(p, 6000);
                env.ApplyBuff(p, "tantrum_block_unstoppable", 6.0f);
            }
            env.Overlay(string.Format("[{0}] 狂暴触发！+70%暴击且免疫伤害减益{1}！",
                p == 0 ? "野牛" : "敌方野牛", unstop ? " (+不可阻挡)" : ""));
            env.Log(string.Format("TANTRUM_FRENZY: P{0} gained Frenzy (6.0s, +70% crit, purified DOTs, unstop={1})",
                p, unstop ? 1 : 0));
        }

        private void GrantMeleeBuffs(int p, string modId, int count, ISkillBridge env)
        {
            if (p < 0 || p >= 2 || count <= 0) return;
            int cur = TotalMeleeStacks(p, env);
            int room = 10 - cur;
            if (room <= 0)
            {
                env.Log("TANTRUM_MELEE: P" + p + " already at 10/10 melee stacks");
                return;
            }
            int toAdd = (count < room) ? count : room;
            for (int i = 0; i < toAdd; i++)
            {
                env.ApplyBuff(p, modId, -1.0f);
                if (env.GetSigLevel(p) > 0)
                {
                    _frenzyGainCounter[p]++;
                    if (_frenzyGainCounter[p] >= 3)
                    {
                        _frenzyGainCounter[p] -= 3;
                        TriggerFrenzy(p, env);
                    }
                }
            }
            env.Log(string.Format("TANTRUM_MELEE: P{0} granted {1} '{2}' (total={3}/10, frenzy_cnt={4}/3)",
                p, toAdd, modId, cur + toAdd, _frenzyGainCounter[p]));
        }

        private void CancelBlockCharge(int p, string reason, ISkillBridge env)
        {
            if (_chargeActive[p])
            {
                _chargeActive[p] = false;
                _blockStartMs[p] = 0;
                env.ConsumeBuff(p, "tantrum_block_charge", 1);
                env.Log("TANTRUM_CHARGE: P" + p + " cancelled block charge (" + reason + ")");
            }
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            _blockStartMs[playerIndex] = 0;
            _chargeMs[playerIndex] = 1500;
            _chargeActive[playerIndex] = false;
            _unstopEndMs[playerIndex] = 0;
            _unstopCdEndMs[playerIndex] = 0;
            _lastDashMs[playerIndex] = 0;
            _frenzyGainCounter[playerIndex] = 0;
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            CancelBlockCharge(playerIndex, "attack start", env);

            // 仅真正远距前冲起手 (IsDashing == true) 100% 获得 1 层 +24% 近战增益，排除近距离 M1 与连击 M2
            if (actionType == 2 && env.IsDashing(playerIndex) && !env.IsInCombo(playerIndex))
            {
                long nowMs = env.NowMs();
                if (nowMs >= _lastDashMs[playerIndex] &&
                    (nowMs - _lastDashMs[playerIndex] >= 500 || _lastDashMs[playerIndex] == 0))
                {
                    _lastDashMs[playerIndex] = nowMs;
                    GrantMeleeBuffs(playerIndex, "tantrum_dash_melee_buff", 1, env);
                }
            }
        }

        public override void OnBlockState(int playerIndex, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (entered)
            {
                long nowMs = env.NowMs();
                if (env.IsUnstoppable(playerIndex))
                {
                    env.Log("TANTRUM_CHARGE: P" + playerIndex + " entered block while already unstoppable, skipping");
                    return;
                }
                if (_unstopCdEndMs[playerIndex] > 0 && nowMs < _unstopCdEndMs[playerIndex])
                {
                    env.Log("TANTRUM_CHARGE: P" + playerIndex + " unstoppable on 5s cooldown, skipping");
                    return;
                }
                int stacks = TotalMeleeStacks(playerIndex, env);
                float chargeS = 1.5f * (1.0f - 0.08f * (float)stacks);
                if (chargeS < 0.15f) chargeS = 0.15f;

                _chargeActive[playerIndex] = true;
                _blockStartMs[playerIndex] = env.NowMs();
                _chargeMs[playerIndex] = (long)(chargeS * 1000.0f);
                env.ApplyBuff(playerIndex, "tantrum_block_charge", chargeS);
                env.Log(string.Format("TANTRUM_CHARGE: P{0} block armed (melee={1}, charge={2:0.00}s)",
                    playerIndex, stacks, chargeS));
            }
            else
            {
                CancelBlockCharge(playerIndex, "released block", env);
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                if (_unstopEndMs[p] > 0 && nowMs >= _unstopEndMs[p])
                {
                    _unstopEndMs[p] = 0;
                    _unstopCdEndMs[p] = nowMs + 5000;
                    env.Log("TANTRUM_UNSTOP_CD: P" + p + " unstoppable ended -> 5.0s cooldown started");
                }
                if (_chargeActive[p] && _blockStartMs[p] > 0 && nowMs >= _blockStartMs[p])
                {
                    long elapsed = nowMs - _blockStartMs[p];
                    if (elapsed >= _chargeMs[p])
                    {
                        _chargeActive[p] = false;
                        _blockStartMs[p] = 0;
                        env.ConsumeBuff(p, "tantrum_block_charge", 1);
                        env.SetUnstoppable(p, 4500);
                        _unstopEndMs[p] = nowMs + 4500;
                        env.ApplyBuff(p, "tantrum_block_unstoppable", 4.5f);
                        env.Overlay(string.Format("[{0}] 防御蓄力完成！激活 4.5 秒不可阻挡！",
                            p == 0 ? "野牛" : "敌方野牛"));
                        env.Log("TANTRUM_UNSTOP: P" + p + " charged " + _chargeMs[p] + "ms -> 4.5s Unstoppable");
                    }
                }
            }
        }

        public override void OnHitReactEnter(int playerIndex, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;
            CancelBlockCharge(playerIndex, "hitreact", env);
        }

        public override void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || !Matches(env.GetBotId(playerIndex))) return;

            CancelBlockCharge(playerIndex, "dodge/sidestep", env);

            if (isSidestep) return; // 仅后闪损失近战增益，侧闪不清除

            if (!env.IsUnstoppable(playerIndex))
            {
                int cur = TotalMeleeStacks(playerIndex, env);
                _frenzyGainCounter[playerIndex] = 0;
                if (cur > 0)
                {
                    env.ConsumeBuff(playerIndex, "tantrum_dash_melee_buff", 99);
                    env.ConsumeBuff(playerIndex, "tantrum_sp3_melee_buff", 99);
                    env.Overlay(string.Format("[{0}] 后闪无霸体！失去所有近战增益！",
                        playerIndex == 0 ? "野牛" : "敌方野牛"));
                    env.Log(string.Format("TANTRUM_BACKDASH: P{0} dodged without Unstoppable -> lost all {1} melee stacks",
                        playerIndex, cur));
                }
            }
            else
            {
                env.Log(string.Format("TANTRUM_BACKDASH: P{0} dodged while Unstoppable -> preserved {1} melee stacks",
                    playerIndex, TotalMeleeStacks(playerIndex, env)));
            }
        }

        public override bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env)
        {
            if (ctx == null || string.IsNullOrEmpty(ctx.ModifierId)) return false;
            int tp = ctx.TargetPlayerIndex;
            if (tp < 0 || tp >= 2 || !Matches(env.GetBotId(tp))) return false;

            // 1. 狂暴期间不能被施加任何伤害减益
            if (env.HasBuff(tp, "tantrum_sig_frenzy") && IsDamagingDebuff(ctx.ModifierId))
            {
                ctx.AllowApplication = false;
                env.Log("TANTRUM_FRENZY_IMMUNE: P" + tp + " blocked damaging debuff '" + ctx.ModifierId + "'");
                return true;
            }

            // 2. 已有不可阻挡时抑制灰色充能图标
            if (ctx.ModifierId.IndexOf("tantrum_block_charge", StringComparison.Ordinal) >= 0 && env.IsUnstoppable(tp))
            {
                ctx.AllowApplication = false;
                return true;
            }
            return false;
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2) return false;
            if (!Matches(env.GetBotId(attackerIndex))) return false;
            if (env.HasBuff(attackerIndex, "tantrum_sig_frenzy"))
            {
                bonus += 0.70f;
                return true;
            }
            return false;
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (!Matches(env.GetBotId(playerIndex))) return;

            if (spLevel == 3 && !entered)
            {
                env.SetUnstoppable(playerIndex, 7500);
                env.ApplyBuff(playerIndex, "tantrum_sp3_unstoppable", 7.5f);
                GrantMeleeBuffs(playerIndex, "tantrum_sp3_melee_buff", 3, env);
                env.Overlay(string.Format("[{0}] SP3 狂暴冲击！7.5 秒不可阻挡 + 3 层近战增益！",
                    playerIndex == 0 ? "野牛" : "敌方野牛"));
                env.Log("TANTRUM_SP3: P" + playerIndex + " ended SP3 -> 7.5s Unstoppable & +3 melee stacks");
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;

            // 1. 野牛作为受击方：天然永久护甲 -10% 伤害 (无图标，不可被破甲移除)
            if (Matches(ctx.TargetBotId))
            {
                ctx.ModifiedDamage *= 0.90f;
            }

            // 2. 野牛作为攻击方
            if (Matches(ctx.AttackerBotId))
            {
                int ap = ctx.AttackerIndex;
                int tp = ctx.TargetIndex;
                int mStacks = TotalMeleeStacks(ap, env);

                // 近战攻击 (全部近战段含 SP 近战，排除远程重击与 SP 远程) 每层 +24% 伤害
                if (!ctx.IsRanged && mStacks > 0)
                {
                    float boost = 1.0f + 0.24f * (float)mStacks;
                    ctx.ModifiedDamage *= boost;
                    env.Log(string.Format("TANTRUM_MELEE_DMG: P{0} {1} melee stacks -> dmg x{2:0.00}", ap, mStacks, boost));
                }

                // SP1 燃烧：每个近战增益 +10% 概率施加 4s 70% ATK 燃烧 (0 层不施加)
                if (ctx.SpecialIndex == 1 && ctx.IsLastHit && !ctx.IsBlocked && mStacks > 0)
                {
                    float ch = 0.10f * (float)mStacks;
                    if (ch > 1.0f) ch = 1.0f;
                    if (env.RandomFloat() < ch)
                    {
                        env.ApplyBuff(tp, "tantrum_sp1_burn", 4.0f);
                        env.Overlay(string.Format("[{0}] SP1 灼热重锤！施加燃烧 ({1:0}% 概率)",
                            ap == 0 ? "野牛" : "敌方野牛", ch * 100.0f));
                        env.Log(string.Format("TANTRUM_SP1_BURN: P{0} (stacks={1}, chance={2:0}%) burned P{3} (4s)",
                            ap, mStacks, ch * 100.0f, tp));
                    }
                }

                // SP2 眩晕：每个近战增益 +10% 概率施加 3s 眩晕 (0 层不施加)
                if (ctx.SpecialIndex == 2 && ctx.IsLastHit && !ctx.IsBlocked && mStacks > 0)
                {
                    float ch = 0.10f * (float)mStacks;
                    if (ch > 1.0f) ch = 1.0f;
                    if (env.RandomFloat() < ch)
                    {
                        env.ApplyBuff(tp, "tantrum_sp2_stun", 3.0f);
                        env.StunPlayer(tp, 3.0f);
                        env.Overlay(string.Format("[{0}] SP2 蛮力震慑！击晕对手 3 秒 ({1:0}% 概率)",
                            ap == 0 ? "野牛" : "敌方野牛", ch * 100.0f));
                        env.Log(string.Format("TANTRUM_SP2_STUN: P{0} (stacks={1}, chance={2:0}%) stunned P{3} (3s)",
                            ap, mStacks, ch * 100.0f, tp));
                    }
                }
            }
        }
    }
}

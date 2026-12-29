using System;

namespace Tftf.Skills.Bots
{
    // 饿鲨-1000 (S-1000 / sharkticon_gs_kabam)
    // SP1/SP2 完全沿用侦查饿鲨;
    // 被动「增益复制」: 监听对手 8 类增益，复制 40%(修复 20%)，时长跟随原增益，同类限 1 层，忽略 shark_s1000_copy_* 防死循环;
    // 被动「绝境惊喜」(<=20% HP, 每场 1 次): 50% 3层33%护甲+3层33%狂怒(7s) / 50% 3s 内修复 30% 最大生命值。
    public sealed class SharkticonS1000Skill : BotSkillBase
    {
        public override string BotPrefix { get { return "sharkticon_gs_kabam"; } }
        public override string DisplayNameZh { get { return "饿鲨-1000"; } }

        private readonly bool[] _surpriseUsed = new bool[2];
        private readonly long[] _hotEndMs = new long[2];
        private readonly long[] _hotLastTickMs = new long[2];
        private readonly float[] _hotPerTick = new float[2];
        private readonly long[] _copyHotEndMs = new long[2];
        private readonly long[] _copyHotLastTickMs = new long[2];
        private readonly float[] _copyHotPerTick = new float[2];

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _surpriseUsed[playerIndex] = false;
                _hotEndMs[playerIndex] = 0;
                _hotLastTickMs[playerIndex] = 0;
                _hotPerTick[playerIndex] = 0f;
                _copyHotEndMs[playerIndex] = 0;
                _copyHotLastTickMs[playerIndex] = 0;
                _copyHotPerTick[playerIndex] = 0f;
            }
        }

        private static bool Contains(string src, string sub)
        {
            return !string.IsNullOrEmpty(src) && src.IndexOf(sub, StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private void CheckSurprise(int p, long nowMs, ISkillBridge env)
        {
            if (_surpriseUsed[p] || !Matches(env.GetBotId(p))) return;
            float ratio = env.GetHpRatio(p);
            if (ratio <= 0f || ratio > 0.20f) return;
            _surpriseUsed[p] = true;
            if (env.RandomFloat() < 0.50f)
            {
                for (int i = 0; i < 3; i++)
                {
                    env.ApplyBuff(p, "shark_s1000_frenzy_armor", 7.0f);
                    env.ApplyBuff(p, "shark_s1000_frenzy_fury", 7.0f);
                }
                env.Overlay("[饿鲨-1000] 饿鲨狂暴！");
                env.Log("SHARK_S1000_SURPRISE: P" + p + " triggered Shark Frenzy (3x armor + 3x fury, 7s)");
            }
            else
            {
                float totalHeal = env.GetMaxHp(p) * 0.30f;
                _hotPerTick[p] = totalHeal / 6.0f;
                _hotEndMs[p] = nowMs + 3000L;
                _hotLastTickMs[p] = nowMs;
                env.ApplyBuff(p, "shark_s1000_hail_repair", 3.0f);
                env.Overlay("[饿鲨-1000] 饿鲨万岁！");
                env.Log("SHARK_S1000_SURPRISE: P" + p + " triggered All Hail repair (30% over 3s)");
            }
        }

        public override void OnSimulationTick(long nowMs, ISkillBridge env)
        {
            if (env == null) return;
            for (int p = 0; p < 2; p++)
            {
                if (!Matches(env.GetBotId(p))) continue;
                CheckSurprise(p, nowMs, env);
                if (_hotEndMs[p] > 0 && nowMs >= _hotLastTickMs[p] + 500L)
                {
                    _hotLastTickMs[p] = nowMs;
                    env.Heal(p, _hotPerTick[p]);
                    if (nowMs >= _hotEndMs[p])
                        _hotEndMs[p] = 0;
                }
                if (_copyHotEndMs[p] > 0 && nowMs >= _copyHotLastTickMs[p] + 500L)
                {
                    _copyHotLastTickMs[p] = nowMs;
                    env.Heal(p, _copyHotPerTick[p]);
                    if (nowMs >= _copyHotEndMs[p])
                        _copyHotEndMs[p] = 0;
                }
            }
        }

        public override void OnOpponentBuffApplied(int opponentIndex, string modId, ISkillBridge env)
        {
            if (env == null || string.IsNullOrEmpty(modId)) return;
            int self = 1 - opponentIndex;
            if (self < 0 || self >= 2 || !Matches(env.GetBotId(self)) || env.GetSigLevel(self) <= 0) return;
            // 防死循环与系统内部标记过滤：忽略 S-1000 自己复制出来的增益及 gp_* 引擎内部触发器（如 gp_heal_ft）
            if (Contains(modId, "shark_s1000_copy_")) return;
            if (modId.StartsWith("gp_", StringComparison.OrdinalIgnoreCase)) return;
            if (env.IsDebuffModifier(modId)) return;

            float dur = env.GetBuffDuration(opponentIndex, modId);
            if (dur <= 0f) dur = 6.0f;

            string copyId = null;
            if (Contains(modId, "evade_melee")) copyId = "shark_s1000_copy_evade";
            else if (Contains(modId, "crit_dmg") || Contains(modId, "crit_damage")) copyId = "shark_s1000_copy_crit_dmg";
            else if (Contains(modId, "crit_rate") || Contains(modId, "crit_chance")) copyId = "shark_s1000_copy_crit_rate";
            else if (Contains(modId, "special_dmg") || Contains(modId, "sp_dmg")) copyId = "shark_s1000_copy_sp_dmg";
            else if (Contains(modId, "power_gain") || Contains(modId, "mana_gain")) copyId = "shark_s1000_copy_power";
            else if (Contains(modId, "heal") || Contains(modId, "repair")) copyId = "shark_s1000_copy_repair";
            else if (Contains(modId, "armor_up") || Contains(modId, "armor")) copyId = "shark_s1000_copy_armor";
            else if (Contains(modId, "attack_buff") || Contains(modId, "melee") || Contains(modId, "fury") || Contains(modId, "_atk") || Contains(modId, "atk_")) copyId = "shark_s1000_copy_atk";

            if (copyId == null) return;
            env.ConsumeBuff(self, copyId, 99);
            env.ApplyBuff(self, copyId, dur);
            if (copyId == "shark_s1000_copy_repair")
            {
                long nowMs = env.NowMs();
                int ticks = (int)Math.Max(1.0f, dur / 0.5f);
                _copyHotPerTick[self] = (env.GetMaxHp(self) * 0.20f) / ticks;
                _copyHotLastTickMs[self] = nowMs;
                _copyHotEndMs[self] = nowMs + (long)(dur * 1000.0f);
            }
            env.Log("SHARK_S1000_COPY: P" + self + " copied " + modId + " -> " + copyId + " (" + dur + "s)");
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null) return;
            if (!Matches(env.GetBotId(playerIndex))) return;
            if (entered && spLevel == 1)
                env.ApplyBuff(playerIndex, "shark_scout_sp1_crit", 4.0f);
            else if (entered && spLevel == 2)
            {
                env.ApplyBuff(playerIndex, "shark_scout_sp2_ranged", 6.0f);
                env.SetRangedBoost(playerIndex, 6000L, 0.45f, 0.0f);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null || env == null) return;
            long nowMs = env.NowMs();
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // 受击减伤（复制护甲 40% / 绝境狂暴护甲 33%×N）
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
            {
                float red = 0f;
                if (env.HasBuff(tp, "shark_s1000_copy_armor")) red += 0.40f;
                int fArm = env.CountBuffs(tp, "shark_s1000_frenzy_armor");
                if (fArm > 0) red += 0.33f * fArm;
                if (red > 0.85f) red = 0.85f;
                if (red > 0f) ctx.ModifiedDamage *= (1.0f - red);
                CheckSurprise(tp, nowMs, env);
            }

            // 攻击增伤与侦查 SP1/SP2 继承
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && tp >= 0 && tp < 2)
            {
                float bonus = 0f;
                if (env.HasBuff(ap, "shark_s1000_copy_atk")) bonus += 0.40f;
                int fFury = env.CountBuffs(ap, "shark_s1000_frenzy_fury");
                if (fFury > 0) bonus += 0.33f * fFury;
                if (ctx.SpecialIndex >= 1 && env.HasBuff(ap, "shark_s1000_copy_sp_dmg")) bonus += 0.40f;
                if (ctx.IsRanged && env.HasBuff(ap, "shark_scout_sp2_ranged")) bonus += 0.45f;
                if (bonus > 0f) ctx.ModifiedDamage *= (1.0f + bonus);

                if (ctx.SpecialIndex == 2)
                    ctx.ArmorPenetration += 1.0f;
                if (!ctx.IsBlocked && ctx.SpecialIndex == 1 && ctx.IsLastHit && env.RandomFloat() < 0.40f)
                {
                    env.StunPlayer(tp, 1.5f);
                    env.ApplyBuff(tp, "shark_scout_sp1_stun", 1.5f);
                }
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null || !Matches(env.GetBotId(attackerIndex))) return false;
            bool mod = false;
            if (env.HasBuff(attackerIndex, "shark_scout_sp1_crit")) { bonus += 0.25f; mod = true; }
            if (env.HasBuff(attackerIndex, "shark_s1000_copy_crit_rate")) { bonus += 0.40f; mod = true; }
            return mod;
        }

        public override bool OnCritDamageMod(int attackerIndex, int atkLevel, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex >= 2 || env == null || !Matches(env.GetBotId(attackerIndex))) return false;
            if (env.HasBuff(attackerIndex, "shark_s1000_copy_crit_dmg")) { bonus += 0.40f; return true; }
            return false;
        }

        public override bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || env == null || !Matches(env.GetBotId(playerIndex))) return false;
            if (env.HasBuff(playerIndex, "shark_s1000_copy_power")) { mult *= 1.40f; return true; }
            return false;
        }

        public override bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env)
        {
            evade = false;
            if (ctx == null || env == null || !Matches(ctx.BotId)) return false;
            if (ctx.IsRanged) return false;
            if (!env.HasBuff(ctx.PlayerIndex, "shark_s1000_copy_evade")) return false;
            evade = env.RandomFloat() < 0.40f;
            return true; // dual-branch truncation
        }

        public override void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env)
        {
            if (evaderIndex < 0 || evaderIndex >= 2 || env == null || !Matches(env.GetBotId(evaderIndex))) return;
            env.ApplyBuff(evaderIndex, "gp_evade_callout", 1.0f);
        }
    }
}

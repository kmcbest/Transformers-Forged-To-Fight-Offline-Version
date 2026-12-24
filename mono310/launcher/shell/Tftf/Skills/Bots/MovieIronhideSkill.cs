using System;

namespace Tftf.Skills.Bots
{
    // 电影铁皮 (Movie Ironhide / ironhide_cin_rotf) — Canary #3 (ported 1:1 from skill_ironhide.c)
    public sealed class MovieIronhideSkill : BotSkillBase
    {
        public override string BotPrefix { get { return "ironhide_cin"; } }
        public override string DisplayNameZh { get { return "电影铁皮"; } }

        private readonly bool[] _oblitUsed = new bool[2];
        private readonly int[] _oblitActiveSp = new int[2];
        private readonly bool[] _oblitRolledThisSp = new bool[2];
        private readonly bool[] _oblitLastHitSeen = new bool[2];

        private static bool IsMissileHit(SkillHitContext ctx)
        {
            return ctx.IsHeavy || (ctx.SpecialIndex == 1 && ctx.IsLastHit) || ctx.SpecialIndex == 2;
        }

        private static bool IsSp2MissileHitIndex(int hitIdx)
        {
            return hitIdx == 1 || hitIdx == 3 || hitIdx == 4 ||
                   hitIdx == 101 || hitIdx == 103 || hitIdx == 104;
        }

        private void ConsumeObliteration(int p, ISkillBridge env)
        {
            if (p < 0 || p >= 2) return;
            if (_oblitActiveSp[p] > 0 || env.HasBuff(p, "ironhide_sig_obliteration"))
                env.ConsumeBuff(p, "ironhide_sig_obliteration", 99);
            _oblitActiveSp[p] = 0;
            _oblitLastHitSeen[p] = false;
        }

        public override void OnFightReset(int playerIndex, ISkillBridge env)
        {
            if (playerIndex >= 0 && playerIndex < 2)
            {
                _oblitUsed[playerIndex] = false;
                _oblitActiveSp[playerIndex] = 0;
                _oblitRolledThisSp[playerIndex] = false;
                _oblitLastHitSeen[playerIndex] = false;
            }
        }

        public override bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env)
        {
            if (attackerIndex < 0 || attackerIndex > 1) return false;
            bool isMissile = atkLevel == 4 ||
                             (atkLevel == 16 && isLastHit) ||
                             (atkLevel == 32 && IsSp2MissileHitIndex(hitIndex)) ||
                             (atkLevel == 64 && isLastHit);
            if (isMissile)
            {
                bonus += 1.00f;
                return true;
            }
            return false;
        }

        public override void OnAttackStart(int playerIndex, int actionType, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2) return;
            if (actionType == 1 || actionType == 2 || actionType == 4 || actionType == 8 || actionType == 0x100)
            {
                _oblitRolledThisSp[playerIndex] = false;
                ConsumeObliteration(playerIndex, env);
            }
        }

        public override void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env)
        {
            if (playerIndex < 0 || playerIndex >= 2 || spLevel < 1 || spLevel > 3) return;
            if (entered)
            {
                if (env.GetSigLevel(playerIndex) <= 0) return;
                if (_oblitRolledThisSp[playerIndex] || _oblitUsed[playerIndex]) return;
                _oblitRolledThisSp[playerIndex] = true;
                if (env.RandomFloat() < 0.50f)
                {
                    _oblitUsed[playerIndex] = true;
                    _oblitActiveSp[playerIndex] = spLevel;
                    _oblitLastHitSeen[playerIndex] = false;
                    env.ApplyBuff(playerIndex, "ironhide_sig_obliteration", 15.0f);
                    env.Log("IRONHIDE_SIG_OBLITERATION: P" + playerIndex + " SP" + spLevel);
                }
            }
            else
            {
                _oblitRolledThisSp[playerIndex] = false;
                if (_oblitLastHitSeen[playerIndex])
                    ConsumeObliteration(playerIndex, env);
            }
        }

        public override void OnHitConnected(SkillHitContext ctx, ISkillBridge env)
        {
            if (ctx == null) return;
            int ap = ctx.AttackerIndex;
            int tp = ctx.TargetIndex;

            // Defender: 12% on attacked (hit OR blocked) -> +140% crit damage for 8s
            if (tp >= 0 && tp < 2 && Matches(ctx.TargetBotId))
            {
                if (env.RandomFloat() < 0.12f)
                    env.ApplyBuff(tp, "ironhide_struck_crit_dmg", 8.0f);
            }

            // Attacker: Obliteration last-hit tracking
            if (ap >= 0 && ap < 2 && Matches(ctx.AttackerBotId) && _oblitActiveSp[ap] > 0)
            {
                if (ctx.SpecialIndex == _oblitActiveSp[ap] && ctx.IsLastHit)
                    _oblitLastHitSeen[ap] = true;
                else if (ctx.SpecialIndex == 0)
                    ConsumeObliteration(ap, env);
            }

            if (ctx.IsBlocked) return;

            // Attacker unblocked effects
            if (ap >= 0 && ap < 2 && tp >= 0 && tp < 2 && Matches(ctx.AttackerBotId))
            {
                // 1. Missile burn (70%): 80% ATK initial, 30% ATK if target already burning
                if (IsMissileHit(ctx) && env.RandomFloat() < 0.70f)
                {
                    bool alreadyBurning = env.HasBuff(tp, "burn") ||
                                          env.HasBuff(tp, "ironhide_missile_burn") ||
                                          env.HasBuff(tp, "ironhide_s3_burn");
                    string burnId = alreadyBurning ? "ironhide_missile_burn_stack" : "ironhide_missile_burn";
                    env.ApplyBuff(tp, burnId, 4.0f);
                    env.Log("IRONHIDE_MISSILE_BURN: P" + ap + " -> P" + tp + " id=" + burnId);
                }

                // 2. SP1 last hit: 80% 2.5s stun
                if (ctx.SpecialIndex == 1 && ctx.IsLastHit && env.RandomFloat() < 0.80f)
                {
                    env.ApplyBuff(tp, "ironhide_sp1_stun", 2.5f);
                    env.Log("IRONHIDE_SP1_STUN: P" + ap + " -> P" + tp);
                }

                // 3. SP3 last hit: 30% 100% ATK burn for 8s
                if (ctx.SpecialIndex == 3 && ctx.IsLastHit && env.RandomFloat() < 0.30f)
                {
                    env.ApplyBuff(tp, "ironhide_s3_burn", 8.0f);
                    env.Log("IRONHIDE_S3_BURN: P" + ap + " -> P" + tp);
                }
            }
        }
    }
}

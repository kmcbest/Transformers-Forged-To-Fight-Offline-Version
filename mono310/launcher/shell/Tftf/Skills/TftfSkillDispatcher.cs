using System;
using System.Collections.Generic;
using Tftf.Skills.Bots;

namespace Tftf.Skills
{
    public sealed class TftfSkillDispatcher
    {
        public static readonly TftfSkillDispatcher Shared = new TftfSkillDispatcher();

        private readonly List<BotSkillBase> _handlers = new List<BotSkillBase>();
        public ISkillBridge Bridge { get; set; }

        public TftfSkillDispatcher()
        {
            Register(new ArceeSkill());
            Register(new MotormasterSkill());
            Register(new MovieIronhideSkill());
            Register(new BlasterSkill());
            Register(new ChromiaSkill());
            Register(new G1BumblebeeSkill());
            Register(new RatchetSkill());
            Register(new BludgeonSkill());
            Register(new ScorponokSkill());
            Register(new MixmasterSkill());
            Register(new CheetorSkill());
            Register(new DinobotSkill());
            Register(new HoundSkill());
            Register(new G1IronhideSkill());
            Register(new JetfireSkill());
            Register(new MovieOptimusSkill());
            Register(new MirageSkill());
            Register(new RhinoxSkill());
            Register(new RodimusSkill());
            Register(new G1SideswipeSkill());
            Register(new MovieSideswipeSkill());
            Register(new UltraMagnusSkill());
            Register(new WindbladeSkill());
            Register(new BarricadeSkill());
            Register(new BonecrusherSkill());
            Register(new DriftSkill());
            Register(new GrindorSkill());
            Register(new MovieMegatronSkill());
            Register(new NecrotronusSkill());
            Register(new ShockwaveSkill());
            Register(new SkywarpSkill());
            Register(new SoundwaveSkill());
            Register(new TantrumSkill());
            Register(new ThundercrackerSkill());
            Register(new OptimusPrimalSkill());
            Register(new GrimlockSkill());
            Register(new MovieBumblebeeSkill());
            Register(new CyclonusSkill());
            Register(new SoundblasterSkill());
            Register(new SlipstreamSkill());
            Register(new G1OptimusSkill());
            Register(new StarscreamSkill());
            Register(new HotRodSkill());
            Register(new DirgeSkill());
            Register(new KickbackSkill());
            Register(new CliffjumperSkill());
            Register(new SunstreakerSkill());
            Register(new RamjetSkill());
            Register(new JazzSkill());
            Register(new G1MegatronSkill());
            Register(new GalvatronSkill());
            Register(new MegatronusSkill());
            Register(new BlackoutSkill());
            Register(new WaspinatorSkill());
            Register(new ProwlSkill());
            Register(new WheeljackSkill());
            Register(new BlitzwingSkill());
            Register(new ElitaSkill());
            Register(new NemesisPrimeSkill());
            Register(new OptimusSgSkill());
            Register(new StrongarmSkill());
            Register(new SolusPrimeSkill());
            Register(new StarSaberSkill());
            Register(new NauticaSkill());
            Register(new WildriderSkill());
            Register(new DeadEndSkill());
            Register(new SharkticonBrawlerSkill());
            Register(new SharkticonDemolitionSkill());
            Register(new SharkticonScoutSkill());
            Register(new SharkticonTacticianSkill());
            Register(new SharkticonTechSkill());
            Register(new SharkticonWarriorSkill());
            Register(new SharkticonS1000Skill());
        }

        public void Register(BotSkillBase handler)
        {
            if (handler != null) _handlers.Add(handler);
        }

        public IReadOnlyList<BotSkillBase> Handlers { get { return _handlers; } }

        public void ResetFight()
        {
            if (Bridge == null) return;
            for (int p = 0; p < 2; p++)
            {
                for (int i = 0; i < _handlers.Count; i++)
                    _handlers[i].OnFightReset(p, Bridge);
            }
        }

        public void Tick(long nowMs)
        {
            if (Bridge == null) return;
            for (int i = 0; i < _handlers.Count; i++)
                _handlers[i].OnSimulationTick(nowMs, Bridge);
        }

        public void NotifyAttackStart(int playerIndex, int actionType)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            string oppBid = Bridge.GetBotId(1 - playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(bid))
                    h.OnAttackStart(playerIndex, actionType, Bridge);
                if (h.Matches(oppBid))
                    h.OnOpponentAttackStart(playerIndex, actionType, Bridge);
            }
        }

        public void NotifyAttackEnded(int playerIndex, int attackLevel)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnAttackEnded(playerIndex, attackLevel, Bridge);
        }

        public void NotifyAttackEnded(SkillAttackEndContext ctx)
        {
            if (Bridge == null || ctx == null) return;
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(ctx.AttackerBotId) || h.Matches(ctx.TargetBotId))
                    h.OnAttackEnded(ctx, Bridge);
            }
        }

        public void NotifySpecialState(int playerIndex, int spLevel, bool entered)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            string oppBid = Bridge.GetBotId(1 - playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(bid))
                    h.OnSpecialState(playerIndex, spLevel, entered, Bridge);
                if (h.Matches(oppBid))
                    h.OnOpponentSpecialState(playerIndex, spLevel, entered, Bridge);
            }
        }

        public void NotifyHitBegin()
        {
            if (Bridge == null) return;
            for (int i = 0; i < _handlers.Count; i++)
                _handlers[i].OnHitBegin(Bridge);
        }

        public bool CheckAiSpecialBait(int playerIndex)
        {
            if (Bridge == null) return false;
            string bid = Bridge.GetBotId(playerIndex);
            string oppBid = Bridge.GetBotId(1 - playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if ((h.Matches(bid) || h.Matches(oppBid)) && h.OnAiSpecialBaitCheck(playerIndex, Bridge))
                    return true;
            }
            return false;
        }

        public void NotifyHitConnected(SkillHitContext ctx)
        {
            if (Bridge == null || ctx == null) return;
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(ctx.AttackerBotId) || h.Matches(ctx.TargetBotId))
                    h.OnHitConnected(ctx, Bridge);
            }
        }

        public bool CheckBuffGate(SkillBuffGateContext ctx)
        {
            if (Bridge == null || ctx == null) return false;
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].OnBuffGated(ctx, Bridge))
                    return true;
            return false;
        }

        public void NotifyBuffApplied(int targetPlayerIndex, string modId)
        {
            if (Bridge == null || string.IsNullOrEmpty(modId)) return;
            string oppBid = Bridge.GetBotId(1 - targetPlayerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                h.OnBuffApplied(targetPlayerIndex, modId, Bridge);
                if (h.Matches(oppBid))
                    h.OnOpponentBuffApplied(targetPlayerIndex, modId, Bridge);
            }
        }

        public void NotifyBuffEnded(int playerIndex, string modId, bool wasDispelled)
        {
            if (Bridge == null || string.IsNullOrEmpty(modId) || playerIndex < 0 || playerIndex > 1) return;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnBuffEnded(playerIndex, modId, wasDispelled, Bridge);
            }
        }

        /// <summary>
        /// Returns true if a skill handler took ownership of the evade decision (both pass & miss branches).
        /// Anti-evade checks on the attacker take priority over defender evade rolls.
        /// </summary>
        public bool CheckEvade(SkillEvadeContext ctx, out bool evade)
        {
            evade = false;
            if (Bridge == null || ctx == null) return false;
            int attackerIdx = 1 - ctx.PlayerIndex;
            string attackerBid = Bridge.GetBotId(attackerIdx);
            for (int i = 0; i < _handlers.Count; i++)
            {
                if (_handlers[i].Matches(attackerBid) && _handlers[i].OnAntiEvadeCheck(attackerIdx, ctx, Bridge))
                {
                    evade = false;
                    return true;
                }
            }
            for (int i = 0; i < _handlers.Count; i++)
            {
                if (_handlers[i].Matches(ctx.BotId) && _handlers[i].OnEvadeCheck(ctx, out evade, Bridge))
                    return true;
            }
            return false;
        }

        public void NotifyEvadeTriggered(int evaderIndex, bool isRanged)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(evaderIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnEvadeTriggered(evaderIndex, isRanged, Bridge);
        }

        public float GetCritChanceBonus(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit)
        {
            float bonus = 0f;
            if (Bridge == null) return bonus;
            if (Bridge.HasBuff(attackerIndex, "solus_rune_anti_crit"))
                return -10.0f;
            string bid = Bridge.GetBotId(attackerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnCritChanceMod(attackerIndex, atkLevel, hitIndex, isLastHit, ref bonus, Bridge);
            return bonus;
        }

        public float GetCritDamageBonus(int attackerIndex, int atkLevel)
        {
            float bonus = 0f;
            if (Bridge == null) return bonus;
            string bid = Bridge.GetBotId(attackerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnCritDamageMod(attackerIndex, atkLevel, ref bonus, Bridge);
            return bonus;
        }

        public bool CheckTestRoll(SkillTestRollContext ctx, out bool rollResult)
        {
            rollResult = false;
            if (Bridge == null || ctx == null) return false;
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(ctx.OwnerBotId) && h.OnTestRoll(ctx, out rollResult, Bridge))
                    return true;
            }
            return false;
        }

        public void NotifyTestRollPost(SkillTestRollContext ctx, bool rollResult)
        {
            if (Bridge == null || ctx == null) return;
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(ctx.OwnerBotId))
                    _handlers[i].OnTestRollPost(ctx, rollResult, Bridge);
        }

        public float GetPowerGainRateMult(int playerIndex, bool isDefender = false)
        {
            float mult = 1.0f;
            if (Bridge == null) return mult;
            string bid = Bridge.GetBotId(playerIndex);
            string oppBid = Bridge.GetBotId(1 - playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(bid) || h.Matches(oppBid))
                {
                    if (!isDefender)
                        h.OnAttackerPowerGainRate(playerIndex, ref mult, Bridge);
                    h.OnPowerGainRate(playerIndex, ref mult, Bridge);
                }
            }
            return mult;
        }

        public void NotifyBlockState(int playerIndex, bool entered)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            string oppBid = Bridge.GetBotId(1 - playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(bid))
                    h.OnBlockState(playerIndex, entered, Bridge);
                if (h.Matches(oppBid))
                    h.OnOpponentBlockState(playerIndex, entered, Bridge);
            }
        }

        public void NotifyDodgeEnter(int playerIndex, bool isSidestep)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            string oppBid = Bridge.GetBotId(1 - playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                var h = _handlers[i];
                if (h.Matches(bid))
                    h.OnDodgeEnter(playerIndex, isSidestep, Bridge);
                if (h.Matches(oppBid))
                    h.OnOpponentDodgeEnter(playerIndex, isSidestep, Bridge);
            }
        }

        public void NotifyHitReactEnter(int playerIndex)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnHitReactEnter(playerIndex, Bridge);
        }

        public void NotifyHitReactExit(int victimIndex)
        {
            if (Bridge == null) return;
            string oppBid = Bridge.GetBotId(1 - victimIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(oppBid))
                    _handlers[i].OnOpponentHitReactExit(victimIndex, Bridge);
        }

        public bool CheckReflectProj(int playerIndex, out float reflectMod)
        {
            reflectMod = 0f;
            if (Bridge == null) return false;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid) && _handlers[i].OnReflectProj(playerIndex, ref reflectMod, Bridge))
                    return true;
            return false;
        }

        public bool CheckUnblockable(int attackerIndex, out bool unblockable)
        {
            unblockable = false;
            if (Bridge == null) return false;
            string bid = Bridge.GetBotId(attackerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid) && _handlers[i].OnUnblockableCheck(attackerIndex, out unblockable, Bridge))
                    return true;
            return false;
        }

        public float GetProjectileSpeedMult(int playerIndex, bool isHeavy)
        {
            float mult = 1.0f;
            if (Bridge == null) return mult;
            string bid = Bridge.GetBotId(playerIndex);
            string oppBid = Bridge.GetBotId(1 - playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid) || _handlers[i].Matches(oppBid))
                    _handlers[i].OnProjectileSpeed(playerIndex, isHeavy, ref mult, Bridge);
            return mult;
        }

        public bool CheckRangedPierce(int playerIndex, int atkLevel)
        {
            if (Bridge == null) return false;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid) && _handlers[i].OnRangedPierceCheck(playerIndex, atkLevel, Bridge))
                    return true;
            return false;
        }

        public float FilterDamage(int targetIndex, float finalDamage)
        {
            if (Bridge == null) return finalDamage;
            float dmg = finalDamage;
            string bid = Bridge.GetBotId(targetIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    dmg = _handlers[i].OnFilterDamage(targetIndex, dmg, Bridge);
            return dmg;
        }

        public bool CheckInvulnerable(int targetIndex, out bool invulnerable)
        {
            invulnerable = false;
            if (Bridge == null) return false;
            string bid = Bridge.GetBotId(targetIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid) && _handlers[i].OnInvulnerableCheck(targetIndex, out invulnerable, Bridge))
                    return true;
            return false;
        }

        public int ResolveAnimHash(int playerIndex, int hash)
        {
            if (Bridge == null || playerIndex < 0 || playerIndex > 1) return hash;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                if (_handlers[i].Matches(bid))
                {
                    int next = _handlers[i].OnOverrideAnimHash(playerIndex, hash, Bridge);
                    if (next != hash) return next;
                }
            }
            return hash;
        }

        public bool TryResolveHasRangedHeavy(int playerIndex, out bool hasRangedHeavy)
        {
            hasRangedHeavy = false;
            if (Bridge == null || playerIndex < 0 || playerIndex > 1) return false;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid) && _handlers[i].OnHasRangedHeavyOverride(playerIndex, out hasRangedHeavy, Bridge))
                    return true;
            return false;
        }

        public string ResolveMoveName(int playerIndex, string moveName)
        {
            if (Bridge == null || playerIndex < 0 || playerIndex > 1 || string.IsNullOrEmpty(moveName)) return null;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
            {
                if (_handlers[i].Matches(bid))
                {
                    string swap = _handlers[i].OnOverrideMoveName(playerIndex, moveName, Bridge);
                    if (!string.IsNullOrEmpty(swap) && swap != moveName) return swap;
                }
            }
            return null;
        }
    }
}

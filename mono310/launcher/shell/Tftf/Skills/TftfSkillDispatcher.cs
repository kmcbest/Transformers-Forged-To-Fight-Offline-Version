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
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnAttackStart(playerIndex, actionType, Bridge);
        }

        public void NotifyAttackEnded(int playerIndex, int attackLevel)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnAttackEnded(playerIndex, attackLevel, Bridge);
        }

        public void NotifySpecialState(int playerIndex, int spLevel, bool entered)
        {
            if (Bridge == null) return;
            string bid = Bridge.GetBotId(playerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnSpecialState(playerIndex, spLevel, entered, Bridge);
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
            for (int i = 0; i < _handlers.Count; i++)
                _handlers[i].OnBuffApplied(targetPlayerIndex, modId, Bridge);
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
            string bid = Bridge.GetBotId(attackerIndex);
            for (int i = 0; i < _handlers.Count; i++)
                if (_handlers[i].Matches(bid))
                    _handlers[i].OnCritChanceMod(attackerIndex, atkLevel, hitIndex, isLastHit, ref bonus, Bridge);
            return bonus;
        }
    }
}

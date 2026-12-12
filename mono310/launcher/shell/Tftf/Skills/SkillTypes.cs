// Pure C# skill contract & bridge abstraction for forward-engineering TFTF (Unity 2020.3 / Mono310).
// Zero UnityEngine dependency so all bot skills can be unit-tested headlessly in <1s on PC.
using System;

namespace Tftf.Skills
{
    public sealed class SkillHitContext
    {
        public int AttackerIndex;
        public int TargetIndex;
        public string AttackerBotId;
        public string TargetBotId;
        public float BaseDamage;
        public float ModifiedDamage;
        public int SpecialIndex;   // 0 = basic/heavy, 1 = SP1, 2 = SP2, 3 = SP3
        public int HitIndex;       // 0-based hit index within move
        public bool IsLastHit;
        public bool IsHeavy;
        public bool IsRanged;
        public bool IsMelee;
        public bool IsCrit;
        public bool IsBlocked;
    }

    public sealed class SkillEvadeContext
    {
        public int PlayerIndex;
        public string BotId;
        public bool IsRanged;
    }

    public sealed class SkillBuffGateContext
    {
        public string ModifierId;
        public int TargetPlayerIndex;
        public int CurrentSpecialIndex;
        public int LastHitIndex;
        public bool CurrentHitIsLast;
        public bool LastHitBlocked;
        public bool AllowApplication = true;
    }

    public interface ISkillBridge
    {
        long NowMs();
        float RandomFloat();
        string GetBotId(int playerIndex);
        float GetHp(int playerIndex);
        float GetHpRatio(int playerIndex);
        float GetAttack(int playerIndex);
        float GetOpponentDistance(int playerIndex);
        long GetLastDashMs(int playerIndex);
        bool IsInMeleeRange(int playerIndex);
        bool IsInCombo(int playerIndex);
        bool IsDashAttacking(int playerIndex);
        int GetComboLightIndex(int playerIndex);
        int GetComboMediumIndex(int playerIndex);

        void AddMana(int playerIndex, float delta);
        void DealDamage(int playerIndex, float amount);
        void ApplyBuff(int playerIndex, string modId, float duration = 0f);
        bool HasBuff(int playerIndex, string modId);
        int CountBuffs(int playerIndex, string modId);
        void ConsumeBuff(int playerIndex, string modId, int count);

        void SetUnstoppable(int playerIndex, long durationMs);
        void SetDashUnstoppable(int playerIndex, long durationMs);
        bool IsDashUnstoppable(int playerIndex);
        void ClearDashUnstoppable(int playerIndex);
        void SetRangedBoost(int playerIndex, long durationMs, float dmgBonus, float speedBonus);
        void Log(string message);
    }

    public abstract class BotSkillBase
    {
        public abstract string BotPrefix { get; }
        public abstract string DisplayNameZh { get; }

        public virtual bool Matches(string botId)
        {
            return !string.IsNullOrEmpty(botId) &&
                   botId.IndexOf(BotPrefix, StringComparison.OrdinalIgnoreCase) >= 0;
        }

        public virtual void OnFightReset(int playerIndex, ISkillBridge env) { }
        public virtual void OnSimulationTick(long nowMs, ISkillBridge env) { }
        public virtual void OnAttackStart(int playerIndex, int actionType, ISkillBridge env) { }
        public virtual void OnAttackEnded(int playerIndex, int attackLevel, ISkillBridge env) { }
        public virtual void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env) { }
        public virtual void OnHitConnected(SkillHitContext ctx, ISkillBridge env) { }
        public virtual bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env) { return false; }
        public virtual void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env) { }
        public virtual bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env) { evade = false; return false; }
        public virtual void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env) { }
        public virtual bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env) { return false; }
        public virtual bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env) { return false; }
    }
}

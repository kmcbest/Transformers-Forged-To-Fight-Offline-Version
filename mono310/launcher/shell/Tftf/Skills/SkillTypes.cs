// Pure C# skill contract & bridge abstraction for forward-engineering TFTF (Unity 2020.3 / Mono310).
// Zero UnityEngine dependency so all bot skills can be unit-tested headlessly in <1s on PC.
using System;

namespace Tftf.Skills
{
    public static class BotClassMask
    {
        public const int None = 0;
        public const int Brawler = 1;
        public const int Tactician = 2;
        public const int Scout = 4;
        public const int Demolition = 8;
        public const int Warrior = 16;
        public const int Tech = 32;
    }

    public static class HitResultFlagBits
    {
        public const uint Hit = 0x0001u;
        public const uint Missed = 0x0002u;
        public const uint Blocked = 0x0004u;
        public const uint IgnoreDmg = 0x0008u;
        public const uint IgnoreReact = 0x0010u;
        public const uint Invulnerable = 0x0018u;
        public const uint Crit = 0x0020u;
        public const uint PerfectBlock = 0x0040u;
        public const uint LastHit = 0x0080u;
        public const uint Projectile = 0x0100u;
        public const uint Avoided = 0x0200u;
        public const uint Evaded = 0x0400u;
        public const uint Cancelled = 0x0800u;
        public const uint Reflected = 0x1000u;
    }

    public static class DispelMask
    {
        public const int Melee = 1;
        public const int Armor = 2;
        public const int Crit = 4;
        public const int Power = 8;
        public const int Unstoppable = 16;
        public const int Resistance = 32;
        public const int All = 0xFF;
    }

    public sealed class SkillHitContext
    {
        public int AttackerIndex;
        public int TargetIndex;
        public string AttackerBotId;
        public string TargetBotId;
        public float BaseDamage;
        public float ModifiedDamage;
        public float ArmorPenetration;
        public uint HitFlags;
        public int ActionType;     // 1=L, 2=M, 4=Heavy, 8=Ranged, 16=SP1, 32=SP2, 64=SP3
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

    public sealed class SkillTestRollContext
    {
        public string ModifierId;
        public string OwnerBotId;
        public int OwnerPlayerIndex;
        public int TargetPlayerIndex;
        public int CurrentSpecialIndex;
        public int LastHitIndex;
        public bool CurrentHitIsLast;
        public bool IsRanged;
        public bool IsHeavy;
        public float Roll;
        public float Chance;
    }

    public sealed class SkillAttackEndContext
    {
        public int AttackerIndex;
        public int TargetIndex;
        public string AttackerBotId;
        public string TargetBotId;
        public int EventId;
        public int AttackLevel;    // 1=L, 2=M, 4=Heavy, 8=Ranged, 16=SP1, 32=SP2, 64=SP3
        public int HitIndex;
        public int AttackCount;
        public uint Flags;
        public bool IsLastHit;
        public bool IsMissed;
        public float Damage;
    }

    public interface ISkillBridge
    {
        long NowMs();
        float RandomFloat();
        string GetBotId(int playerIndex);
        int GetBotClass(int playerIndex);
        string GetBotFaction(int playerIndex);
        int GetSigLevel(int playerIndex);
        int GetTeamSize(int playerIndex);
        float GetHp(int playerIndex);
        float GetMaxHp(int playerIndex);
        float GetHpRatio(int playerIndex);
        float GetAttack(int playerIndex);
        float GetBaseAttack(int playerIndex);
        float GetBonusAttack(int playerIndex);
        float GetMana(int playerIndex);
        float GetTotalCritChance(int playerIndex);
        float GetOpponentDistance(int playerIndex);
        long GetLastDashMs(int playerIndex);
        long GetLastSidestepMs(int playerIndex);
        long GetLastBackdashMs(int playerIndex);
        long GetLastMeleeMs(int playerIndex);
        long GetBlockEnterMs(int playerIndex);
        bool IsInMeleeRange(int playerIndex);
        bool IsInCombo(int playerIndex);
        bool IsDashAttacking(int playerIndex);
        bool IsAttacking(int playerIndex);
        bool IsMeleeAttacking(int playerIndex);
        bool IsHeavyAttacking(int playerIndex);
        bool IsSpecialAttacking(int playerIndex);
        bool IsDashing(int playerIndex);
        bool IsBlocking(int playerIndex);
        bool IsHitReacting(int playerIndex);
        bool IsCurrentHitLast();
        int GetCurrentAction(int playerIndex);
        int GetComboLightIndex(int playerIndex);
        int GetComboMediumIndex(int playerIndex);

        void AddMana(int playerIndex, float delta);
        void SetMana(int playerIndex, float value);
        void Heal(int playerIndex, float amount);
        void DealDamage(int playerIndex, float amount);
        void StunPlayer(int targetIndex, float durationSec);
        void ApplyBuff(int playerIndex, string modId, float duration = 0f);
        bool HasBuff(int playerIndex, string modId);
        int CountBuffs(int playerIndex, string modId);
        float GetBuffDuration(int playerIndex, string buffIdSubstr);
        void ConsumeBuff(int playerIndex, string modId, int count);
        int FreezeBuff(int playerIndex, string modIdSubstr);
        bool IsBurning(int playerIndex);
        bool DispelRandomBuffByCategory(int targetIndex, bool dispelMelee, bool dispelArmor, out string removedId);
        bool DispelRandomBuffByMask(int targetIndex, int mask, out string removedId);
        int DispelAllArmorBuffs(int targetIndex);
        int RefreshTargetDebuffs(int targetIndex);
        int RefreshTargetResistDebuffs(int targetIndex);
        int FuseTargetDebuffs(int targetIndex);
        bool HasFusedDebuff(int targetIndex);
        bool StealRandomBuff(int thiefIndex, int victimIndex, float durationSec, out string stolenId);
        bool CloneBuffFromOpponent(int selfIndex, int oppIndex, float durationSec, out string clonedId);
        int CopySelfDebuffsToOpponent(int selfIndex, int oppIndex, float durationSec);
        int ModifyActiveDots(int targetIndex, float dmgMult, float remDurMult);
        int AccelerateDots(int targetIndex, float speedMult);
        bool IsBuffModifier(string modId);
        bool IsDebuffModifier(string modId);
        void SetSpecialLock(int targetIndex, int spMask, long durationMs);
        void InterruptSpecial(int targetIndex);
        void TriggerKnockdownHitReact(int targetIndex);
        void SetTimeScale(float scale, long durationMs);
        void PlayBotMove(int playerIndex, string moveName);
        void StopBotMove(int playerIndex, string moveName);
        void SpawnRunePopup(int targetIndex, string runeKey);

        void SetUnstoppable(int playerIndex, long durationMs);
        bool IsUnstoppable(int playerIndex);
        void SetDashUnstoppable(int playerIndex, long durationMs);
        bool IsDashUnstoppable(int playerIndex);
        void ClearDashUnstoppable(int playerIndex);
        void SetRangedBoost(int playerIndex, long durationMs, float dmgBonus, float speedBonus);
        void SetPowerLock(int targetIndex, long durationMs);
        void SetPowerLeak(int targetIndex, long durationMs, float stepPerSec);
        bool BotIsPhysicalRanged(string botId);
        bool BotHasRangedHeavy(string botId);
        void Overlay(string message);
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
        public virtual void OnOpponentAttackStart(int opponentIndex, int actionType, ISkillBridge env) { }
        public virtual void OnAttackEnded(int playerIndex, int attackLevel, ISkillBridge env) { }
        public virtual void OnAttackEnded(SkillAttackEndContext ctx, ISkillBridge env) { }
        public virtual void OnSpecialState(int playerIndex, int spLevel, bool entered, ISkillBridge env) { }
        public virtual void OnOpponentSpecialState(int opponentIndex, int spLevel, bool entered, ISkillBridge env) { }
        public virtual void OnHitConnected(SkillHitContext ctx, ISkillBridge env) { }
        public virtual void OnHitBegin(ISkillBridge env) { }
        public virtual bool OnAiSpecialBaitCheck(int playerIndex, ISkillBridge env) { return false; }
        public virtual bool OnBuffGated(SkillBuffGateContext ctx, ISkillBridge env) { return false; }
        public virtual void OnBuffApplied(int targetPlayerIndex, string modId, ISkillBridge env) { }
        public virtual void OnOpponentBuffApplied(int opponentIndex, string modId, ISkillBridge env) { }
        public virtual void OnBuffEnded(int playerIndex, string modId, bool wasDispelled, ISkillBridge env) { }
        public virtual bool OnEvadeCheck(SkillEvadeContext ctx, out bool evade, ISkillBridge env) { evade = false; return false; }
        public virtual void OnEvadeTriggered(int evaderIndex, bool isRanged, ISkillBridge env) { }
        public virtual bool OnAntiEvadeCheck(int attackerIndex, SkillEvadeContext ctx, ISkillBridge env) { return false; }
        public virtual bool OnCritChanceMod(int attackerIndex, int atkLevel, int hitIndex, bool isLastHit, ref float bonus, ISkillBridge env) { return false; }
        public virtual bool OnCritDamageMod(int attackerIndex, int atkLevel, ref float bonus, ISkillBridge env) { return false; }
        public virtual bool OnTestRoll(SkillTestRollContext ctx, out bool rollResult, ISkillBridge env) { rollResult = false; return false; }
        public virtual void OnTestRollPost(SkillTestRollContext ctx, bool rollResult, ISkillBridge env) { }
        public virtual bool OnPowerGainRate(int playerIndex, ref float mult, ISkillBridge env) { return false; }
        public virtual bool OnAttackerPowerGainRate(int playerIndex, ref float mult, ISkillBridge env) { return false; }
        public virtual void OnBlockState(int playerIndex, bool entered, ISkillBridge env) { }
        public virtual void OnOpponentBlockState(int opponentIndex, bool entered, ISkillBridge env) { }
        public virtual void OnDodgeEnter(int playerIndex, bool isSidestep, ISkillBridge env) { }
        public virtual void OnOpponentDodgeEnter(int opponentIndex, bool isSidestep, ISkillBridge env) { }
        public virtual void OnHitReactEnter(int playerIndex, ISkillBridge env) { }
        public virtual void OnOpponentHitReactExit(int victimIndex, ISkillBridge env) { }
        public virtual bool OnReflectProj(int playerIndex, ref float reflectMod, ISkillBridge env) { return false; }
        public virtual bool OnUnblockableCheck(int attackerIndex, out bool unblockable, ISkillBridge env) { unblockable = false; return false; }
        public virtual bool OnProjectileSpeed(int playerIndex, bool isHeavy, ref float speedMult, ISkillBridge env) { return false; }
        public virtual bool OnRangedPierceCheck(int playerIndex, int atkLevel, ISkillBridge env) { return false; }
        public virtual float OnFilterDamage(int targetIndex, float finalDamage, ISkillBridge env) { return finalDamage; }
        public virtual bool OnInvulnerableCheck(int targetIndex, out bool invulnerable, ISkillBridge env) { invulnerable = false; return false; }
        public virtual int OnOverrideAnimHash(int playerIndex, int hash, ISkillBridge env) { return hash; }
        public virtual bool OnHasRangedHeavyOverride(int playerIndex, out bool hasRangedHeavy, ISkillBridge env) { hasRangedHeavy = false; return false; }
        public virtual string OnOverrideMoveName(int playerIndex, string moveName, ISkillBridge env) { return null; }
    }
}

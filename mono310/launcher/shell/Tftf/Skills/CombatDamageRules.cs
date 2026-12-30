// Auto-generated from Upstash tftf:truth:damage (91 bots) — do not edit by hand.
// Shared physical/energy attack classification for Ultra Magnus, Blaster, Shockwave, Sharkticon Tactician, etc.
using System;
using System.Collections.Generic;

namespace Tftf.Skills
{
    public static class CombatDamageRules
    {
        public struct BotRule
        {
            public bool MeleeEnergy;
            public bool RangedPhysical;
            public bool HeavyEnergy;
            public int Sp1EnergyMask;
            public int Sp2EnergyMask;
            public int Sp3EnergyMask;
        }

        private static readonly Dictionary<string, BotRule> Rules = new Dictionary<string, BotRule>(StringComparer.OrdinalIgnoreCase)
        {
            { "acidstorm_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "arcee_gs_deluxe2014", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0xE, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x7C } },
            { "barricade_cin_dotm", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x1C } },
            { "bitstream_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "blackout_cin_tf", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x3, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x4 } },
            { "blaster_gs_leader2016", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0xF, Sp3EnergyMask = 0x21 } },
            { "blastoff_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "blitzwing_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0xFFC } },
            { "bludgeon_gs_rd20", new BotRule { MeleeEnergy = false, RangedPhysical = true, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0x10 } },
            { "brawl_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0xE, Sp3EnergyMask = 0x0 } },
            { "bugbite_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x1 } },
            { "bumblebee_cin_dotm", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x12, Sp3EnergyMask = 0x1E } },
            { "bumblebee_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x1, Sp3EnergyMask = 0x1FF } },
            { "cheetor_bw_transmetal", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0xFE0 } },
            { "chromia_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0x0 } },
            { "cliffjumper_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x1F, Sp3EnergyMask = 0x1 } },
            { "cyclonus_gs_uw06", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x80 } },
            { "deadend_gs_deluxe2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0x2 } },
            { "dinobot_bw_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x8, Sp3EnergyMask = 0x1E0 } },
            { "dirge_gs_deluxe2008", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x4, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0xF } },
            { "dragstrip_gs_deluxe2016", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x4, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0x0 } },
            { "drift_cin_aoe", new BotRule { MeleeEnergy = false, RangedPhysical = true, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "elita_one_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0xE, Sp2EnergyMask = 0x12, Sp3EnergyMask = 0x7C } },
            { "fte_stars_gs_t3", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x7E } },
            { "galvatron_gs_voyager2016", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x6 } },
            { "grimlock_gs_mp08", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x1E } },
            { "grindor_cin_rotf", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x4 } },
            { "hotlink_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "hotrod_cin_tlk", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0x2 } },
            { "hound_cin_tlk", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x7F, Sp3EnergyMask = 0x3FE } },
            { "ionstorm_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "ironhide_cin_rotf", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x4, Sp2EnergyMask = 0x1F, Sp3EnergyMask = 0x2 } },
            { "ironhide_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x7, Sp3EnergyMask = 0x1 } },
            { "jazz_gs_twm05", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x1, Sp3EnergyMask = 0x0 } },
            { "jetfire_gs_leader2014", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x6, Sp3EnergyMask = 0x4 } },
            { "kickback_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = true, HeavyEnergy = false, Sp1EnergyMask = 0x1, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "lifeline_gs_deluxe2014", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0x7C } },
            { "megatron_cin_rotf", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0xE, Sp3EnergyMask = 0x8 } },
            { "megatron_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x800 } },
            { "megatronus_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x3, Sp2EnergyMask = 0x1, Sp3EnergyMask = 0xA } },
            { "mirage_gs_deluxe2016", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x4, Sp2EnergyMask = 0x1, Sp3EnergyMask = 0x0 } },
            { "mixmaster_cin_rotf", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x6, Sp3EnergyMask = 0x1F } },
            { "motormaster_gs_voyager2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x3, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x1 } },
            { "necrotronus_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x7F, Sp2EnergyMask = 0x1FF, Sp3EnergyMask = 0xB } },
            { "novastorm_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "onslaught_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x4, Sp2EnergyMask = 0x1F, Sp3EnergyMask = 0x2 } },
            { "optimusprimal_bw_mp32", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x1, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "prowl_gs_deluxe2016", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x7, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0x0 } },
            { "ramjet_gs_deluxe2008", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x3, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0xF } },
            { "ratchet_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0x1 } },
            { "rhinox_gs_voyager2014", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x800, Sp3EnergyMask = 0x0 } },
            { "rodimusprime_gs_mp09", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "scorponok_bw_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x3, Sp2EnergyMask = 0x1, Sp3EnergyMask = 0x1 } },
            { "sharkticon_gs_brawler", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "sharkticon_gs_demolition", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x4, Sp2EnergyMask = 0xE, Sp3EnergyMask = 0x0 } },
            { "sharkticon_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0x0 } },
            { "sharkticon_gs_scout", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0x0 } },
            { "sharkticon_gs_tactician", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "sharkticon_gs_tech", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x1, Sp3EnergyMask = 0x0 } },
            { "sharkticon_gs_warrior", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "shockwave_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0xFFFF } },
            { "sideswipe_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x8, Sp3EnergyMask = 0x20 } },
            { "skywarp_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x7E } },
            { "slipstream_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x6, Sp3EnergyMask = 0x3FFFFFFC } },
            { "soundblaster_gs_mp13b", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x7, Sp3EnergyMask = 0x17 } },
            { "soundwave_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x17 } },
            { "starsaber_gs_leader2014", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x4 } },
            { "strongarm_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x7, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0x0 } },
            { "sunstorm_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x0 } },
            { "swindle_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0x0 } },
            { "swoop_gs_deluxe2008", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x3, Sp2EnergyMask = 0x300, Sp3EnergyMask = 0x0 } },
            { "tantrum_gs_kabam", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x6, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x2 } },
            { "tarn_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0xE } },
            { "thrust_gs_deluxe2008", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x4, Sp2EnergyMask = 0x4, Sp3EnergyMask = 0xF } },
            { "thundercracker_gs_leader2015", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x1E, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x7E } },
            { "ultramagnus_gs_leader", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0x1, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0xE } },
            { "ultramagnus_sg_leader", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x0 } },
            { "vortex_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x1, Sp3EnergyMask = 0x0 } },
            { "waspinator_gs_deluxe", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = true, Sp1EnergyMask = 0xF, Sp2EnergyMask = 0x2, Sp3EnergyMask = 0x2 } },
            { "wheeljack_gs_mp20", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x2, Sp2EnergyMask = 0x3, Sp3EnergyMask = 0x2 } },
            { "windblade_gs", new BotRule { MeleeEnergy = false, RangedPhysical = false, HeavyEnergy = false, Sp1EnergyMask = 0x0, Sp2EnergyMask = 0x0, Sp3EnergyMask = 0x3FFFFFFC } },
        };

        /// <summary>
        /// Returns true if the given hit deals Energy damage (otherwise Physical).
        /// Defaults: basic melee/heavy = Physical, basic ranged = Energy, SP hits = from Upstash tftf:truth:damage.
        /// </summary>
        public static bool IsEnergyHit(SkillHitContext ctx)
        {
            if (ctx == null) return false;
            BotRule rule = new BotRule();
            bool hasRule = !string.IsNullOrEmpty(ctx.AttackerBotId) && Rules.TryGetValue(ctx.AttackerBotId, out rule);
            if (ctx.SpecialIndex == 1)
            {
                if (hasRule && ctx.HitIndex >= 0 && ctx.HitIndex < 31)
                    return (rule.Sp1EnergyMask & (1 << ctx.HitIndex)) != 0;
                return ctx.IsRanged;
            }
            if (ctx.SpecialIndex == 2)
            {
                if (hasRule && ctx.HitIndex >= 0 && ctx.HitIndex < 31)
                    return (rule.Sp2EnergyMask & (1 << ctx.HitIndex)) != 0;
                return ctx.IsRanged;
            }
            if (ctx.SpecialIndex == 3)
            {
                if (hasRule && ctx.HitIndex >= 0 && ctx.HitIndex < 31)
                    return (rule.Sp3EnergyMask & (1 << ctx.HitIndex)) != 0;
                return ctx.IsRanged;
            }
            if (ctx.IsHeavy)
                return hasRule && rule.HeavyEnergy;
            if (ctx.IsRanged)
                return !(hasRule && rule.RangedPhysical);
            return hasRule && rule.MeleeEnergy;
        }

        public static bool IsPhysicalHit(SkillHitContext ctx)
        {
            return !IsEnergyHit(ctx);
        }
    }
}

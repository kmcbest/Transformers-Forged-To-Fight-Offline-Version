#!/usr/bin/env python3
"""
Authored offline game data for the TFTF revival.

WHAT THIS IS
------------
This module is the single, hand-authored source of the server-side content that
Kabam used to stream to the client and that shut down with their servers in 2020.
None of the original balance data survived, so everything here is ORIGINAL work:
the class/faction assignments, the star rarities, every stat number, and the whole
combat balance table were invented for this offline revival, not copied from Kabam.

It only produces DATA in the JSON shapes the unmodified client already parses (the
same shapes proven to work in Server/responses/). It contains no game assets, no
copyrighted binaries, and no recovered Kabam data -- it references asset IDs that
already ship inside the user's own copy of the APK, and fills them with fresh numbers.

WHY IT IS SEPARATE
------------------
Keeping the content here (instead of inline in fakeserver.py or scattered across
hand-edited JSON files) makes the roster and balance easy to extend the way the
README describes: add a row, run `python gamedata.py`, verify against the client,
repeat. `build_responses()` regenerates the roster-driven response files and merges
the authored combat tuning into account data so they can never drift out of sync.

The character id list is taken from re_notes/ASSET_INVENTORY.txt -- these are the
bundles that already ship in the app, so their art exists; only the numbers were
missing. See COMPLIANCE.md for the full rationale.
"""
import json
import math
import os
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
RESP_DIR = os.path.join(HERE, "responses")

# DIAGNOSTIC ONLY — keep the default at 0. PlayerAttributes.Init@0xDAB16C initializes
# starting mana as maxMana * mana_start. Setting TFTF_DIAG_MANA_START=1 therefore makes
# the first combat frame distinguish maxMana == 0 (still empty) from a zero per-hit gain
# (full). This is not gameplay tuning; all authored balance values in this revival remain
# original inventions, never recovered Kabam data.
_DIAG_MANA_START = max(0, min(1, int(os.environ.get("TFTF_DIAG_MANA_START", "0"))))

# Wire `mana_gain` -> BCGAttributeDataBase.ManaGain@0x54 -> PlayerAttributes._powerGainRate
# @0x138 (seeded in PlayerAttributes.Init@0xDAB16C, loads @0xDABE00/0xDABE08). Per-hit mana
# is `attackValues[*].m * HitData.Mana * powerGainRate` (fmul @0xDADC80/0xDADC84), so a
# missing or zero mana_gain multiplies every special-attack meter gain to zero for both
# fighters. 1.0 means the original authored attackValues[*].m for this revival are taken at
# face value; it is not recovered Kabam data.
_MANA_GAIN_RATE = 1.0

# The six combat classes are a factual part of the game's structure. Which class a
# given bot belongs to on Kabam's servers is lost data, so the assignments below are
# an original, self-consistent reconstruction, not the historical values.
CLASSES = ("braw", "tact", "scou", "demo", "warr", "tech")

# CDN host the working login-data response points at. Kept identical to the proven
# Server/responses/GET__bcg_getLoginData.json so asset resolution behaves the same.
CDN = "https://tform-0901-hzlhiniyfcwf.tf-cdn.net"

# ---------------------------------------------------------------------------
# Roster.  id -> (faction, class, star)
#   faction : "autobot" | "decepticon" | "maximal" | "predacon"  (maps to the `gen` field)
#   class   : one of CLASSES
#   star    : 1..5 rarity, drives the authored stat curve below
#
# The ids are the asset-bundle names from ASSET_INVENTORY.txt. Faction is set to the
# character's well-known allegiance; class and star are an ORIGINAL assignment made
# for this revival so the roster is playable and internally balanced.
# ---------------------------------------------------------------------------
ROSTER = {
    # --- First-time-experience bots (intro fight: Optimus vs Starscream) ---
    "fte_optimus_gs_t3":            ("autobot",    "tact", 5),
    "fte_stars_gs_t3":              ("decepticon", "tact", 5),

    # --- Autobots ---
    "arcee_gs_deluxe2014":          ("autobot",    "warr", 5),
    "blaster_gs_leader2016":        ("autobot",    "tech", 5),
    "bumblebee_cin_dotm":           ("autobot",    "tact", 5),
    "bumblebee_gs_kabam":           ("autobot",    "scou", 5),
    "cheetor_bw_transmetal":        ("maximal",    "scou", 5),
    "chromia_gs_kabam":             ("autobot",    "warr", 5),
    "cliffjumper_gs_kabam":         ("autobot",    "demo", 5),
    "dinobot_bw_kabam":             ("maximal",    "tact", 5),
    "elita_one_gs":                 ("autobot",    "tact", 5),
    "drift_cin_aoe":                ("autobot",    "warr", 5),
    "grimlock_gs_mp08":             ("autobot",    "braw", 5),
    "hotrod_cin_tlk":               ("autobot",    "warr", 5),
    "hound_cin_tlk":                ("autobot",    "warr", 5),
    "ironhide_cin_rotf":            ("autobot",    "demo", 5),
    "ironhide_gs_kabam":            ("autobot",    "braw", 5),
    "jazz_gs_twm05":                ("autobot",    "scou", 5),
    "jetfire_gs_leader2014":        ("autobot",    "tech", 5),
    "lifeline_gs_deluxe2014":       ("autobot",    "tech", 5),
    "nautica_gs":                   ("autobot",    "scou", 5),
    "novastar_gs":                  ("autobot",    "demo", 5),
    "mirage_gs_deluxe2016":         ("autobot",    "tech", 5),
    "optimusprimal_bw_mp32":        ("maximal",    "braw", 5),
    "optimusprime_cin_tf":          ("autobot",    "braw", 5),
    "optimusprime_sg_voyager2015":  ("autobot",    "braw", 5),
    "prowl_gs_deluxe2016":          ("autobot",    "scou", 5),
    "ratchet_gs_kabam":             ("autobot",    "tech", 5),
    "rhinox_gs_voyager2014":        ("maximal",    "tech", 5),
    "rodimusprime_gs_mp09":         ("autobot",    "tact", 5),
    "sideswipe_gs":                 ("autobot",    "scou", 5),
    "sideswipe_cin_rotf":           ("autobot",    "warr", 5),
    "solus_gs":                     ("autobot",    "tech", 5),
    "starsaber_gs_leader2014":      ("autobot",    "tact", 5),
    "swoop_gs_deluxe2008":          ("autobot",    "tech", 5),
    "strongarm_gs":                 ("autobot",    "tact", 5),
    "sunstreaker_gs_deluxe2008":    ("autobot",    "braw", 5),
    "ultramagnus_gs_leader":        ("autobot",    "tact", 5),
    "ultramagnus_sg_leader":        ("autobot",    "demo", 5),
    "wheeljack_gs_mp20":            ("autobot",    "tech", 5),
    "windblade_gs":                 ("autobot",    "scou", 5),

    # --- Decepticons ---
    "acidstorm_gs_leader2015":      ("decepticon", "tech", 5),
    "barricade_cin_dotm":           ("decepticon", "scou", 5),
    "bitstream_gs_leader2015":      ("decepticon", "tech", 5),
    "blitzwing_gs":                 ("decepticon", "tact", 5),
    "bludgeon_gs_rd20":             ("decepticon", "warr", 5),
    "bonecrusher_cin_rotf":         ("decepticon", "warr", 5),
    "cyclonus_gs_uw06":             ("decepticon", "tact", 5),
    "deadend_gs_deluxe2015":        ("decepticon", "demo", 5),
    "dragstrip_gs_deluxe2016":      ("decepticon", "warr", 5),
    "wildrider_gs_deluxe2016":      ("decepticon", "braw", 5),
    "breakdown_gs":                 ("decepticon", "scou", 5),
    "dirge_gs_deluxe2008":          ("mercenary",  "warr", 5),
    "galvatron_gs_voyager2016":     ("decepticon", "demo", 5),
    "grindor_cin_rotf":             ("decepticon", "braw", 5),
    "hotlink_gs_leader2015":        ("decepticon", "braw", 5),
    "ionstorm_gs_leader2015":       ("decepticon", "tact", 5),
    "kickback_gs_kabam":            ("decepticon", "scou", 5),
    "megatron_cin_rotf":            ("decepticon", "demo", 5),
    "megatron_gs_leader2015":       ("decepticon", "tact", 5),
    "megatronus_gs_kabam":          ("decepticon", "demo", 5),
    "mixmaster_cin_rotf":           ("decepticon", "demo", 5),
    "motormaster_gs_voyager2015":   ("decepticon", "braw", 5),
    "necrotronus_gs_kabam":         ("decepticon", "warr", 5),
    "nemesisprime_gs_voyager2015":  ("decepticon", "tact", 5),
    "toxitron_gs":                  ("decepticon", "demo", 5),
    "novastorm_gs_leader2015":      ("decepticon", "demo", 5),
    "onslaught_gs":                 ("decepticon", "demo", 5),
    "ramjet_gs_deluxe2008":         ("mercenary",  "demo", 5),
    "scorponok_bw_kabam":           ("predacon",   "warr", 5),
    "shockwave_gs":                 ("decepticon", "tech", 5),
    "skywarp_gs_leader2015":        ("decepticon", "tech", 5),
    "slipstream_gs":                ("decepticon", "scou", 5),
    "soundblaster_gs_mp13b":        ("mercenary",  "tact", 5),
    "soundwave_gs":                 ("decepticon", "tech", 5),
    "starscream_ghost_gs":          ("decepticon", "scou", 5),
    "sunstorm_gs_leader2015":       ("decepticon", "warr", 5),
    "thundercracker_gs_leader2015": ("decepticon", "braw", 5),
    "thrust_gs_deluxe2008":         ("mercenary",  "scou", 5),
    "tantrum_gs_kabam":             ("decepticon", "braw", 5),
    "bugbite_gs_kabam":             ("mercenary",  "braw", 5),
    "vortex_gs":                    ("decepticon", "warr", 5),
    "tarn_gs":                      ("decepticon", "braw", 5),
    "brawl_gs":                     ("decepticon", "braw", 5),
    "swindle_gs":                   ("decepticon", "tech", 5),
    "blastoff_gs":                  ("decepticon", "demo", 5),
    "waspinator_gs_deluxe":         ("predacon",   "demo", 5),

    # --- Sharkticons (unlocked 5-star cards; cannon-fodder combat stats preserved) ---
    "sharkticon_gs_kabam":          ("decepticon", "scou", 5),
    "sharkticon_gs_brawler":        ("decepticon", "braw", 5),
    "sharkticon_gs_demolition":     ("decepticon", "demo", 5),
    "sharkticon_gs_scout":          ("decepticon", "scou", 5),
    "sharkticon_gs_tactician":      ("decepticon", "tact", 5),
    "sharkticon_gs_tech":           ("decepticon", "tech", 5),
    "sharkticon_gs_warrior":        ("decepticon", "warr", 5),
}

# Which bots the offline player owns at boot. For a preservation sandbox we grant the
# ENTIRE roster so every screen (roster grid, hero details, team select) has content.
import abilities
import character_profiles

OWNED = list(ROSTER)


def bot_abilities(bid):
    """Delegate bot abilities query to Server/abilities.py."""
    return abilities.bot_abilities(bid)

# ---------------------------------------------------------------------------
# Authored stat curve.  All ORIGINAL, all invented for this revival.
# ---------------------------------------------------------------------------
# Per-class flavour and crit curve: loaded from tftf_database.db (or original defaults).
_CLASS_STATS = {
    "tact": {"crit_chance": 0.16, "crit_damage": 1.50, "hp_mult": 1.00, "atk_mult": 1.00},
    "braw": {"crit_chance": 0.08, "crit_damage": 1.30, "hp_mult": 1.25, "atk_mult": 0.90},
    "warr": {"crit_chance": 0.16, "crit_damage": 1.50, "hp_mult": 0.95, "atk_mult": 1.15},
    "scou": {"crit_chance": 0.24, "crit_damage": 1.50, "hp_mult": 0.85, "atk_mult": 1.20},
    "tech": {"crit_chance": 0.16, "crit_damage": 1.50, "hp_mult": 1.05, "atk_mult": 0.95},
    "demo": {"crit_chance": 0.16, "crit_damage": 1.50, "hp_mult": 1.10, "atk_mult": 1.05},
}

_CLASS_MOD = {
    "braw": (1.25, 0.90),  # (hp_mult, atk_mult)
    "tact": (1.00, 1.00),
    "scou": (0.85, 1.20),
    "demo": (1.10, 1.05),
    "warr": (0.95, 1.15),
    "tech": (1.05, 0.95),
}

# Star rarity base line (level 1, rank 1). Original.
_STAR_BASE = {
    1: (12000, 700),
    2: (18000, 1000),
    3: (26000, 1400),
    4: (34000, 1800),
    5: (42000, 2300),
}

# Per-bot base stats override
_BASE_STATS_OVERRIDE = {
    "starscream_ghost_gs": {
        "health_mult": 0.95,
        "attack_mult": 1.25,
        "crit_chance": 0.35,
        "crit_damage": 1.75,
    },
}

# Per-bot baseline 5-star max (rank=5, level=50 / 100-forge) stats (HP, ATK) from Excel J & K columns
_BOT_BASE_STATS = {
    "acidstorm_gs_leader2015": (36950, 2755),
    "arcee_gs_deluxe2014": (43750, 3070),
    "barricade_cin_dotm": (40250, 3040),
    "bitstream_gs_leader2015": (37400, 2770),
    "blaster_gs_leader2016": (37850, 2780),
    "blitzwing_gs": (38250, 2795),
    "bludgeon_gs_rd20": (44820, 3040),
    "bonecrusher_cin_rotf": (45450, 2965),
    "breakdown_gs": (40150, 3020),
    "bumblebee_cin_dotm": (37100, 2810),
    "bumblebee_gs_kabam": (39400, 2960),
    "cheetor_bw_transmetal": (39200, 3085),
    "chromia_gs_kabam": (44500, 2985),
    "cliffjumper_gs_kabam": (44300, 3060),
    "cyclonus_gs_uw06": (38100, 2740),
    "deadend_gs_deluxe2015": (44150, 3040),
    "dinobot_bw_kabam": (37600, 2790),
    "dirge_gs_deluxe2008": (44950, 2945),
    "dragstrip_gs_deluxe2016": (44100, 3050),
    "drift_cin_aoe": (44250, 3060),
    "elita_one_gs": (38400, 2780),
    "nautica_gs": (44500, 2985),
    "novastar_gs": (45200, 3060),
    "fte_optimus_gs_t3": (38400, 2780),
    "fte_stars_gs_t3": (37251, 2669),
    "galvatron_gs_voyager2016": (46250, 3085),
    "grimlock_gs_mp08": (46320, 3465),
    "grindor_cin_rotf": (45720, 3480),
    "hotlink_gs_leader2015": (44920, 3525),
    "hotrod_cin_tlk": (43900, 3080),
    "hound_cin_tlk": (44665, 3089),
    "ionstorm_gs_leader2015": (36950, 2755),
    "ironhide_cin_rotf": (45850, 3045),
    "ironhide_gs_kabam": (44620, 3470),
    "jazz_gs_twm05": (39600, 3075),
    "jetfire_gs_leader2014": (38250, 2795),
    "kickback_gs_kabam": (40650, 3080),
    "lifeline_gs_deluxe2014": (37150, 2740),
    "megatron_cin_rotf": (45512, 2911),
    "megatron_gs_leader2015": (38250, 2795),
    "megatronus_gs_kabam": (46753, 3123),
    "mirage_gs_deluxe2016": (37640, 2821),
    "mixmaster_cin_rotf": (44750, 2965),
    "motormaster_gs_voyager2015": (45380, 3515),
    "necrotronus_gs_kabam": (46150, 3075),
    "nemesisprime_gs_voyager2015": (38200, 2785),
    "novastorm_gs_leader2015": (45200, 2980),
    "onslaught_gs": (42588, 2914),
    "optimusprimal_bw_mp32": (45927, 3578),
    "optimusprime_cin_tf": (46340, 3457),
    "optimusprime_sg_voyager2015": (45150, 3495),
    "prowl_gs_deluxe2016": (40556, 3063),
    "ramjet_gs_deluxe2008": (43857, 2942),
    "ratchet_gs_kabam": (37651, 2668),
    "rhinox_gs_voyager2014": (38450, 2715),
    "rodimusprime_gs_mp09": (37800, 2770),
    "scorponok_bw_kabam": (45100, 2972),
    "sharkticon_gs_brawler": (44780, 3445),
    "sharkticon_gs_demolition": (44550, 2995),
    "sharkticon_gs_kabam": (39900, 2970),
    "sharkticon_gs_scout": (40300, 2990),
    "sharkticon_gs_tactician": (37350, 2735),
    "sharkticon_gs_tech": (37300, 2735),
    "sharkticon_gs_warrior": (44700, 2990),
    "shockwave_gs": (38600, 2825),
    "sideswipe_gs": (39800, 3050),
    "sideswipe_cin_rotf": (43500, 3120),
    "solus_gs": (44800, 3120),
    "skywarp_gs_leader2015": (37200, 2765),
    "slipstream_gs": (40800, 2980),
    "soundblaster_gs_mp13b": (37450, 2765),
    "soundwave_gs": (38100, 2760),
    "starsaber_gs_leader2014": (37900, 2775),
    "swoop_gs_deluxe2008": (39200, 2980),
    "starscream_ghost_gs": (41100, 3060),
    "strongarm_gs": (42182, 3001),
    "sunstorm_gs_leader2015": (45300, 2950),
    "sunstreaker_gs_deluxe2008": (44250, 3560),
    "tantrum_gs_kabam": (44850, 3590),
    "toxitron_gs": (44900, 3150),
    "brawl_gs": (45427, 3427),
    "swindle_gs": (38520, 2854),
    "blastoff_gs": (46500, 3150),
    "tarn_gs": (45022, 3637),
    "bugbite_gs_kabam": (45022, 3637),
    "thrust_gs_deluxe2008": (40400, 2950),
    "thundercracker_gs_leader2015": (45514, 3531),
    "ultramagnus_gs_leader": (38500, 2760),
    "ultramagnus_sg_leader": (45650, 3025),
    "vortex_gs": (40154, 3062),
    "waspinator_gs_deluxe": (43800, 2955),
    "wheeljack_gs_mp20": (36838, 2729),
    "wildrider_gs_deluxe2016": (44380, 3545),
    "windblade_gs": (39100, 3070),
}

# Synchronize with SQLite database (Server/tftf_database.db) if available
_DB_PATH = os.path.join(HERE, "tftf_database.db")
if os.path.exists(_DB_PATH):
    try:
        _conn = sqlite3.connect(_DB_PATH)
        _c = _conn.cursor()
        for row in _c.execute("SELECT class_id, crit_chance, crit_damage, base_hp_mult, base_atk_mult FROM class_defaults"):
            cid, cc, cd, hpm, atkm = row
            _CLASS_STATS[cid] = {
                "crit_chance": float(cc),
                "crit_damage": float(cd),
                "hp_mult": float(hpm),
                "atk_mult": float(atkm),
            }
            _CLASS_MOD[cid] = (float(hpm), float(atkm))
        for row in _c.execute("SELECT bot_id, health_mult, attack_mult, crit_chance, crit_damage, hp, attack FROM characters"):
            bid, hm, am, cc, cd, hp_val, atk_val = row
            d = _BASE_STATS_OVERRIDE.get(bid, {})
            if hm is not None and hm != 1.0:
                d["health_mult"] = float(hm)
            if am is not None and am != 1.0:
                d["attack_mult"] = float(am)
            if cc is not None:
                d["crit_chance"] = float(cc)
            if cd is not None:
                d["crit_damage"] = float(cd)
            if d:
                _BASE_STATS_OVERRIDE[bid] = d
            if hp_val is not None and atk_val is not None:
                _BOT_BASE_STATS[bid] = (int(hp_val), int(atk_val))
        _conn.close()
    except Exception as e:
        print(f"Warning: Failed to load stats from {_DB_PATH}: {e}")


def base_stats(bid, rank=1, level=1):
    """Authored HP/attack for a bot at a given rank/level. Pure, deterministic,
    and original. Scaled so enemy encounters and player squad are evenly matched."""
    if bid in _BOT_BASE_STATS:
        max_hp, max_atk = _BOT_BASE_STATS[bid]
        if (rank == 6 and level == 60) or (rank == 5 and level == 50):
            return max_hp, max_atk
        rank_mult = 1.0 + 0.05 * (max(1, rank) - 1)
        level_add = (max(1, level) - 1) / 500.0
        scale = (rank_mult * (1.0 + level_add)) / 1.3975
        return int(round(max_hp * scale)), int(round(max_atk * scale))

    faction, klass, star = ROSTER.get(bid, ("decepticon", "tact", 5))
    if bid.startswith("sharkticon_"):
        # Lore constraint: Sharkticons are cannon-fodder ("水货").
        # Keep stats low at the 1-star tier baseline even though star/rank is unlocked.
        hp0, atk0 = _STAR_BASE[1]
        hpm, atkm = _CLASS_MOD.get(klass, (1.0, 1.0))
        hp = int(hp0 * hpm)
        atk = int(atk0 * atkm)
        return hp, atk
    hp0, atk0 = _STAR_BASE.get(star, _STAR_BASE[5])
    hpm, atkm = _CLASS_MOD.get(klass, (1.0, 1.0))
    rank_mult = 1.0 + 0.05 * (max(1, rank) - 1)
    level_add = (max(1, level) - 1) / 500.0
    hp = int(hp0 * hpm * rank_mult * (1.0 + level_add))
    atk = int(atk0 * atkm * rank_mult * (1.0 + level_add))
    if bid in _BASE_STATS_OVERRIDE:
        hp = int(hp * _BASE_STATS_OVERRIDE[bid].get("health_mult", 1.0))
        atk = int(atk * _BASE_STATS_OVERRIDE[bid].get("attack_mult", 1.0))
    return hp, atk


HERO_RATING_ATTACK_WEIGHT = 1.0
HERO_RATING_MAX_HP_WEIGHT = 0.075
RATING_PRECISION = 4


def round_to_significant_digits(d, digits=4):
    """Port of EB.Util.RoundToSignificantDigits (decomp_310_firstpass/EB/Util.cs:777)."""
    if d == 0:
        return 0
    num = math.floor(math.log10(abs(d))) + 1.0
    if num <= digits:
        return int(d)
    num2 = 10.0 ** num
    return int(num2 * round(float(d) / num2, digits))


def calculate_hero_rating(hp, atk, sig_lvl=0):
    """Calculate rating attributes according to official BCGHeroBase / BCGManagerBase.

    Formula:
      base_hp_rating = ceil(hp * heroRatingMaxHPWeight [0.075])
      base_atk_rating = ceil(atk * heroRatingAttackWeight [1.0])
      sig_bonus = 0.035 * ln(sig_lvl) (when sig_lvl > 0)
      rating_hp = base_hp_rating + ceil(base_hp_rating * sig_bonus)
      rating_attack = base_atk_rating + ceil(base_atk_rating * sig_bonus)
      rating = RoundToSignificantDigits(rating_hp + rating_attack, ratingPrecision [4])

    Returns:
      (rating, rating_hp, rating_attack, rating_hp_base, rating_attack_base)
    """
    base_hp = math.ceil(hp * HERO_RATING_MAX_HP_WEIGHT)
    base_atk = math.ceil(atk * HERO_RATING_ATTACK_WEIGHT)
    r_hp = base_hp
    r_atk = base_atk
    if sig_lvl > 0:
        sig_bonus = 0.035 * math.log(max(1, sig_lvl))
        r_hp += math.ceil(base_hp * sig_bonus)
        r_atk += math.ceil(base_atk * sig_bonus)
    total_rating = round_to_significant_digits(r_hp + r_atk, RATING_PRECISION)
    return total_rating, r_hp, r_atk, base_hp, base_atk


# msa values from the proven Server/responses/GET__bcg_getLoginData.json. The intro
# fight was verified working with these exact numbers, so we preserve them rather than
# let the authored curve change proven-working entries.
_MSA_OVERRIDE = {
    "bumblebee_gs_kabam": 3,
    "fte_optimus_gs_t3": 3,
    "fte_stars_gs_t3": 3,
}


def max_special_attacks(bid, star):
    """How many special attacks a bot can charge. Proven entries keep their verified
    value; everything else uses the authored rarity curve."""
    if bid in _MSA_OVERRIDE or bid.startswith("sharkticon_"):
        return 3
    return 1 if star <= 1 else (2 if star <= 3 else 3)


# Special-attack ("transform") damage ratios -> blueprint s1/s2/s3, parsed into
# BCGBlueprintBase.Special1Damage/Special2Damage/Special3Damage. These are on the same
# scale as the normal-attack `attackValues` percents (see build_attack_values): a Heavy
# is 1.0, Medium 0.60, Light 0.35. When a bot transforms it fires one of these specials,
# so each ratio must clearly exceed a regular punch/kick for the transform to read as the
# hardest hit. The proven response shipped a flat placeholder 1.0/1.0/1.0, which made a
# transform land no harder than a Heavy and only ~1.7x a Medium -- the "transforms don't
# hit harder" report. The escalating curve below keeps SP1 < SP2 < SP3 and puts every
# special above the Heavy normal attack.
_SPECIAL_DAMAGE_RATIOS = (1.50, 3.00, 3.00)


def special_damage_ratios(bid, star):
    """(s1, s2, s3) transform/special-attack damage ratios for a bot. Uniform authored
    curve for now; kept as a function so per-bot or per-class tuning can hang off it
    later the same way base_stats/max_special_attacks do."""
    return _SPECIAL_DAMAGE_RATIOS


# ---------------------------------------------------------------------------
# Defense Modules (MODS) & Relics catalog loaders (cached per process)
# ---------------------------------------------------------------------------
_CATALOG_CACHE = {}
_CATALOG_DICT_CACHE = {}


def _load_catalog_list(filename):
    if filename in _CATALOG_CACHE:
        return _CATALOG_CACHE[filename]
    cpath = os.path.join(HERE, filename)
    if os.path.exists(cpath):
        try:
            with open(cpath, "r", encoding="utf-8") as f:
                _CATALOG_CACHE[filename] = json.load(f)
                return _CATALOG_CACHE[filename]
        except Exception:
            pass
    _CATALOG_CACHE[filename] = []
    return _CATALOG_CACHE[filename]


def _load_catalog_dict(filename):
    if filename not in _CATALOG_DICT_CACHE:
        _CATALOG_DICT_CACHE[filename] = {item["id"]: item for item in _load_catalog_list(filename)}
    return _CATALOG_DICT_CACHE[filename]


def _load_mods():
    return _load_catalog_list("mods_catalog.json")


def _load_relics():
    return _load_catalog_list("relics_catalog.json")


# ---------------------------------------------------------------------------
# Quest terrain catalog loader
# ---------------------------------------------------------------------------
_QUEST_TERRAIN_CACHE = None

def _load_quest_terrain():
    global _QUEST_TERRAIN_CACHE
    if _QUEST_TERRAIN_CACHE is not None:
        return _QUEST_TERRAIN_CACHE
    tpath = os.path.join(HERE, "data", "quest_terrain.json")
    if not os.path.exists(tpath):
        tpath = os.path.join(HERE, "quest_terrain.json")
    if os.path.exists(tpath):
        try:
            with open(tpath, "r", encoding="utf-8") as f:
                _QUEST_TERRAIN_CACHE = json.load(f)
                return _QUEST_TERRAIN_CACHE
        except Exception:
            pass
    _QUEST_TERRAIN_CACHE = {}
    return _QUEST_TERRAIN_CACHE


def quest_board_terrain(qid):
    data = _load_quest_terrain()
    default_terrain = data.get("_default", {"theme": "primordial", "todIndex": 0})
    quests = data.get("quests", {})
    entry = quests.get(qid, default_terrain)
    return {
        "theme": entry.get("theme", default_terrain.get("theme", "primordial")),
        "todIndex": int(entry.get("todIndex", default_terrain.get("todIndex", 0))),
    }


def encounter_arena_for(qid, row=0, fallback_level=None, fallback_tod=None):
    if fallback_level is None:
        fallback_level = ARENA_LEVEL
    if fallback_tod is None:
        fallback_tod = ARENA_TOD_INDEX
    data = _load_quest_terrain()
    quests = data.get("quests", {})
    entry = quests.get(qid, {})
    arena_conf = entry.get("arena", {})
    if not arena_conf.get("vary", False):
        return {"theme": fallback_level, "todIndex": fallback_tod}
    
    pool = arena_conf.get("pool", ["chicago", "hongkong", "karnak", "mine", "rust"])
    if not pool:
        return {"theme": fallback_level, "todIndex": fallback_tod}
    
    digits = qid.replace(".", "")
    base = int(digits) if digits.isdigit() else len(qid)
    folded = base + (base // 10) + (base // 100) + (base // 1000)
    seed = folded * 31 + row * 17 + 7
    picked_level = pool[seed % len(pool)]
    picked_tod = (seed // len(pool)) % 3
    return {"theme": picked_level, "todIndex": picked_tod}


# ---------------------------------------------------------------------------
# JSON builders -- emit the exact proven shapes from Server/responses/.
# ---------------------------------------------------------------------------
def build_blueprints(lang="en"):
    """`blueprints` map for getLoginData. Same keys as the working response:
    id, et(entity type -- 'bot' for characters, 'mod' for defense modules), s1/s2/s3
    (special-attack damage ratios), msa (max special attacks), ab (attack bonus),
    plus the gg/mfl/nfr/fcpg/fhpag fields the client reads.

    `c`/character (blueprint <Character>@0x28) links the blueprint to the characters
    map. HeroData.get_Faction (0xE8D8A0) does BCGManager.characters[blueprint.Character]
    and THROWS KeyNotFoundException if `c` is empty -> the BOTS tile's RatingWidget.SetData
    crashes with "unknown error" (verified live session 4). The characters map is keyed
    by bid, so c=bid. `r`/rarity (@0x64) and `a`/attribute_base_type (@0x70) feed the
    rarity frame + faction; both are plain field assignments (no throwing lookup)."""
    out = {}
    for bid, (faction, klass, star) in ROSTER.items():
        name = display_name(bid, lang=lang)
        s1, s2, s3 = special_damage_ratios(bid, star)
        out[bid] = {
            "id": bid, "et": "bot",
            "c": bid, "r": star, "a": faction,
            "cl": klass,
            "name": name, "name_s": name,
            "m": model_id(bid), "mdl": model_id(bid),
            "i": art_base(bid), "img": art_base(bid),
            "ma": art_base(bid), "map_asset": art_base(bid),
            "rm": star, "rarityMap": star, "rarity": str(star),
            "s1": s1, "s2": s2, "s3": s3,
            "msa": max_special_attacks(bid, star),
            "ab": 100.0, "gg": 1, "mfl": 0, "nfr": 0,
            "fcpg": "", "fhpag": "",
            "mr": 6, "max_rank": 6,
            "sb": character_profiles.get_bot_synergy_ids(bid),
            "synergy_bonuses": character_profiles.get_bot_synergy_ids(bid),
        }
    for m in _load_mods():
        mid = m["id"]
        star = m.get("default_star", 5)
        klass = m.get("class_affinity", "tech")
        mdl = m.get("model_id", mid)
        base = art_base(mid)
        name = m.get("name_zh" if lang == "zh" else "name_en", m.get("name_en", mid))
        out[mid] = {
            "id": mid, "et": "tower",
            "c": mid, "r": star, "a": "autobot",
            "cl": "",
            "name": name, "name_s": name,
            "m": mdl, "mdl": mdl,
            "i": base, "img": base,
            "ma": base, "map_asset": base,
            "rm": star, "rarityMap": star, "rarity": str(star),
            "mr": 5, "max_rank": 5,
            "s1": 1.0, "s2": 1.0, "s3": 1.0,
            "msa": 0,
            "ab": 100.0, "gg": 1, "mfl": 0, "nfr": 0,
            "fcpg": "", "fhpag": "",
        }
    for r in _load_relics():
        rid = r["id"]
        star = r.get("default_star", 5)
        mdl = r.get("model_id", rid)
        base = art_base(rid)
        name = r.get("name_zh" if lang == "zh" else "name_en", r.get("name_en", rid))
        out[rid] = {
            "id": rid, "et": "relic",
            "c": rid, "r": star, "a": "autobot",
            "cl": "",
            "name": name, "name_s": name,
            "m": mdl, "mdl": mdl,
            "i": base, "img": base,
            "ma": base, "map_asset": base,
            "rm": star, "rarityMap": star, "rarity": str(star),
            "mr": 5, "max_rank": 5,
            "s1": 1.0, "s2": 1.0, "s3": 1.0,
            "msa": 0,
            "ab": 100.0, "gg": 1, "mfl": 0, "nfr": 0,
            "fcpg": "", "fhpag": "",
        }
    return out


# Shipped portrait names are abbreviated and irregular, unlike the full mesh bundle ids.
# These values are the bases of assets/assetpack/portraits_odr/portraits/
# portrait_<base>_{large,small}; each listed base has both portrait sizes in the user's APK.
_ART_BASE = {
    # --- Scripted intro fighters ---
    "fte_optimus_gs_t3": "optimus_gs",
    "fte_stars_gs_t3": "stars_gs",

    # --- Autobots ---
    "blaster_gs_leader2016": "blastr_gs",
    "bumblebee_cin_dotm": "bumbl_c",
    "bumblebee_gs_kabam": "bumbl_gs",
    "bugbite_gs_kabam": "bugbite_gs",
    "chromia_gs_kabam": "chromia_gs",
    "cliffjumper_gs_kabam": "cliffjump_gs",
    "dinobot_bw_kabam": "dinob_bw",
    "drift_cin_aoe": "drift_c",
    "elita_one_gs": "elita_one_gs",
    "grimlock_gs_mp08": "griml_gs",
    "hotrod_cin_tlk": "hotrod_c",
    "hound_cin_tlk": "hound_c",
    "ironhide_cin_rotf": "ironh_c_rotf",
    "ironhide_gs_kabam": "ironh_gs",
    "lifeline_gs_deluxe2014": "lifeline_gs",
    "mirage_gs_deluxe2016": "mirag_gs",
    "nautica_gs": "nautica_gs",
    "novastar_gs": "novastar_gs",
    "optimusprimal_bw_mp32": "oprimal_bw",
    "optimusprime_cin_tf": "optimus_c_tf",
    "optimusprime_sg_voyager2015": "optimus_sg",
    "ratchet_gs_kabam": "ratch_gs",
    "rhinox_gs_voyager2014": "rhino_bw",  # Only the Beast Wars-styled art ships.
    "rodimusprime_gs_mp09": "rodimus_gs",
    "sideswipe_gs": "sides_gs",
    "sideswipe_cin_rotf": "sideswipe_cin_rotf",
    "solus_gs": "solus_gs",
    "starsaber_gs_leader2014": "starsaber",
    "swoop_gs_deluxe2008": "swoop",
    "strongarm_gs": "strongarm_gs",
    "sunstreaker_gs_deluxe2008": "sunstreak_gs",
    "ultramagnus_gs_leader": "ultram_gs",
    "ultramagnus_sg_leader": "ultram_sg",
    "wheeljack_gs_mp20": "wheelj_gs",
    "windblade_gs": "windb_gs",

    # --- Decepticons ---
    "acidstorm_gs_leader2015": "acidstorm",
    "barricade_cin_dotm": "barri_c",
    "bitstream_gs_leader2015": "bitstream",
    "blitzwing_gs": "blitzwing_gs",
    "bludgeon_gs_rd20": "bludge_gs",
    "bonecrusher_cin_rotf": "bonec_c",
    # The misspelled clyclon_gs is large-only; use the correctly spelled paired art.
    "cyclonus_gs_uw06": "cyclon_gs",
    "deadend_gs_deluxe2015": "deadend_gs",
    "dragstrip_gs_deluxe2016": "dragstrip",
    "wildrider_gs_deluxe2016": "wildrider",
    "breakdown_gs": "breakdown",
    "dirge_gs_deluxe2008": "dirge_gs",
    "grindor_cin_rotf": "grind_c_rotf",
    "hotlink_gs_leader2015": "hotlink",
    "ionstorm_gs_leader2015": "ionstorm",
    "kickback_gs_kabam": "kickb_gs",
    "megatron_cin_rotf": "megat_c",
    "megatron_gs_leader2015": "megat_gs",
    "megatronus_gs_kabam": "megatro_gs",
    "mixmaster_cin_rotf": "mixma_c_rotf",
    "motormaster_gs_voyager2015": "motorm_gs",
    "necrotronus_gs_kabam": "necrotro_gs",
    "nemesisprime_gs_voyager2015": "nemesis_p",
    "toxitron_gs": "toxitron_gs",
    "novastorm_gs_leader2015": "novastorm",
    "onslaught_gs": "onslaught_gs",
    "ramjet_gs_deluxe2008": "ramjet_gs",
    "shockwave_gs": "shock_c",
    "soundblaster_gs_mp13b": "soundblast_gs",
    "soundwave_gs": "sound_gs",
    "starscream_ghost_gs": "starscream_ghost_gs",
    "sunstorm_gs_leader2015": "sunstorm",
    "thundercracker_gs_leader2015": "thunder_gs",
    "thrust_gs_deluxe2008": "thrust",
    "tarn_gs": "tarn_gs",
    "brawl_gs": "brawl_gs",
    "brawl": "brawl_gs",
    "swindle_gs": "swindle_gs",
    "swindle": "swindle_gs",
    "blastoff_gs": "blastoff_gs",
    "blastoff": "blastoff_gs",
    "vortex_gs": "vortex_gs",
    "waspinator_gs_deluxe": "wasp_bw",  # Only the Beast Wars-styled art ships.

    # --- Sharkticon NPC variants ---
    # The generic bot has no unnamed art, so it borrows gold. brawl is large-only;
    # the paired class portrait is the abbreviated npc_shark_braw instead.
    "sharkticon_gs_kabam": "npc_shark_gold",
    "sharkticon_gs_brawler": "npc_shark_braw",
    "sharkticon_gs_demolition": "npc_shark_demo",
    "sharkticon_gs_scout": "npc_shark_scou",
    "sharkticon_gs_tactician": "npc_shark_tact",
    "sharkticon_gs_tech": "npc_shark_tech",
    "sharkticon_gs_warrior": "npc_shark_warr",

    # --- Defense Modules (MODS) official shipped portraits ---
    "mods_primemodule_01": "primemodule",
    "mods_harmaccelerator_01": "harm",
    "mods_EMImodule_01": "emi",
    "mods_repairmodule_01": "repair",
    "mods_strangerefractor_01": "strangerefractor",
    "mods_superconductor_1000": "superconductor",
    "mods_superconductor_2000": "superconductor",
    "mods_paralyzer_01": "paralyzer",
    "mods_laserguidance_01": "laserguidance",
    "mods_nightbirdsmark_01": "nightbirdsmark",
    "mods_brawlersfury_01": "brawlersfury",
    "mods_demolitionscache_01": "democache",
    "mods_exofilter_01": "exofilter",
    "mods_fluxincapacitator_01": "flux",
    "mods_robotresource_01": "robotresource",
    "mods_scoutssentry_01": "scoutssentry",
    "mods_security_01": "security",
    "mods_tacticianstrick_02": "tacticianstrick",
    "mods_techconsole_01": "techconsole",
    "mods_warriorscall": "warriorscall",
    "mods_generic_off_01": "gen_off",
    "mods_generic_def_01": "gen_def",
    "mods_generic_utl_01": "gen_utl",
    "mods_attack_01": "attack",
    "mods_health_01": "health",

    # --- Relics official shipped portraits ---
    "relic_immobilizer": "immobilizer",
    "relic_allspark": "allspark",
    "relic_covenant_primus": "covenant_primus",
    "relic_matrix_of_leadership": "matrix_of_leadership",
    "relic_origin_matrix": "origin_matrix",
    "relic_ancienthead": "ancienthead",
    "relic_solus_forge": "solus_forge",
    "relic_dark_energon_crystal": "dark_energon_crystal",
    "relic_unstable_energon_crystal": "unstable_energon_crystal",
    "relic_stasis_generator": "stasis_generator",
    "relic_cloaking_field": "cloaking_field",
    "relic_fallen_titan_hand": "fallen_titan_hand",
    "relic_ancient_tablet": "ancient_tablet",
    "relic_goldendisk": "goldendisk",
    "relic_shattered_disk": "shattered_disk_t4",
    "relic_statue_op": "statue_op_c",
    "relic_statue_megatron": "statue_megatron",
    "relic_statue_hotrod": "statue_hotrod",
    "relic_statue_solus": "statue_solus_g",
    "relic_jazz": "relic_jazz_t4",
    "relic_optimus_primal": "relic_optimus_primal_t4",
    "relic_megatron": "relic_megatron_t4",
    "relic_bumblebee": "relic_bumblebee_t4",
    "relic_blaster": "relic_blaster_t4",
    "relic_cheetor": "relic_cheetor_t4",
    "relic_hound": "relic_hound_t4",
    "relic_galvatron": "relic_galvatron_t4",
    "relic_kickback": "relic_kickback_t4",
    "relic_alliance_victory": "relic_ave_t4",
    "relic_raid_champion": "relic_raid_t4",
}


def art_base(bid):
    """Short art base for a bot id, used for PORTRAIT asset names.

    Shipped portrait names are abbreviated and irregular. Their authoritative bases come
    from assets/assetpack/portraits_odr/portraits/portrait_<base>_{large,small}; a base
    that does not ship makes the client render the reported blank/black portrait tile.
    The two-token derivation below is only a fallback that happens to be right for 12
    roster bots, so all irregular shipped names are explicitly recorded in _ART_BASE.
    """
    if bid in _ART_BASE:
        return _ART_BASE[bid]
    parts = bid.split("_")
    return "_".join(parts[:2]) if len(parts) >= 2 else bid


# A few bots have no mesh bundle of their own and must borrow another character's mesh.
# The scripted first-time-experience (FTE) fighters are variant ids (fte_optimus_gs_t3 /
# fte_stars_gs_t3) that the game reuses for the intro Optimus-vs-Starscream duel, but the
# APK ships no fte_* asset bundle -- so their model id must point at a real mesh or the intro
# Optimus loads the generic placeholder. Optimus -> the movie Optimus Prime bundle; Starscream
# -> skywarp (the same Seeker jet mold, the closest shipped mesh; there is no Starscream bundle).
_MODEL_OVERRIDE = {
    "fte_optimus_gs_t3": "optimusprime_gs_v",
    "fte_stars_gs_t3": "starscream_gs",
}


def model_id(bid):
    """3D model / mesh asset id for a bot -- the id the client feeds to the actor loader
    to pick which character asset bundle to mount in live combat (and on the questboard).

    Unlike the 2D portrait (art_base, a SHORT name), the combat MESH bundle is named by the
    FULL bid: each character ships as `assets/assetpack/<bid>_odr/<bid>.assetbundle` with the
    ODR toc bundle key == <bid> (verified against the extracted APK, e.g.
    optimusprime_cin_tf_odr/optimusprime_cin_tf.assetbundle). CharacterWorldLoader.LoadActor
    reads BCGBlueprintBase.ModelID (_modelID@0x40, wire key m/mdl) to resolve that bundle.
    When ModelID is empty (blueprints never authored it) or truncated to the short art_base
    (optimusprime_cin), the bundle path does not exist, so EVERY fighter -- the player's
    Optimus and the Sharkticon alike -- fell back to the same generic placeholder mech
    (visible in media/mission-fight-*.mp4: both robots share one purple mesh). Returning the
    full bid makes the loader mount the character's real mesh. A few variant ids that ship
    no bundle of their own borrow a real character's mesh via _MODEL_OVERRIDE."""
    return _MODEL_OVERRIDE.get(bid, bid)


_BOT_NAMES = {
    # First-time-experience (intro duel)
    "fte_optimus_gs_t3": "Optimus Prime",
    "fte_stars_gs_t3": "Starscream",

    # Autobots
    "arcee_gs_deluxe2014": "Arcee",
    "blaster_gs_leader2016": "Blaster",
    "bumblebee_cin_dotm": "Bumblebee (DOTM)",
    "bumblebee_gs_kabam": "Bumblebee",
    "bugbite_gs_kabam": "Bug Bite",
    "cheetor_bw_transmetal": "Cheetor",
    "cliffjumper_gs_kabam": "Cliffjumper",
    "dinobot_bw_kabam": "Dinobot",
    "elita_one_gs": "Elita One",
    "drift_cin_aoe": "Drift",
    "grimlock_gs_mp08": "Grimlock",
    "hotrod_cin_tlk": "Hot Rod",
    "hound_cin_tlk": "Hound",
    "ironhide_cin_rotf": "Ironhide (ROTF)",
    "ironhide_gs_kabam": "Ironhide",
    "jazz_gs_twm05": "Jazz",
    "jetfire_gs_leader2014": "Jetfire",
    "lifeline_gs_deluxe2014": "Lifeline",
    "mirage_gs_deluxe2016": "Mirage",
    "nautica_gs": "Nautica",
    "novastar_gs": "Novastar",
    "optimusprimal_bw_mp32": "Optimus Primal",
    "optimusprime_cin_tf": "Optimus Prime (MV1)",
    "optimusprime_sg_voyager2015": "SG Optimus Prime",
    "prowl_gs_deluxe2016": "Prowl",
    "ratchet_gs_kabam": "Ratchet",
    "rhinox_gs_voyager2014": "Rhinox",
    "rodimusprime_gs_mp09": "Rodimus Prime",
    "sideswipe_gs": "Sideswipe",
    "sideswipe_cin_rotf": "Sideswipe (ROTF)",
    "solus_gs": "Solus Prime",
    "starsaber_gs_leader2014": "Star Saber",
    "swoop_gs_deluxe2008": "Swoop",
    "strongarm_gs": "Strongarm",
    "sunstreaker_gs_deluxe2008": "Sunstreaker",
    "ultramagnus_gs_leader": "Ultra Magnus",
    "ultramagnus_sg_leader": "SG Ultra Magnus",
    "wheeljack_gs_mp20": "Wheeljack",
    "windblade_gs": "Windblade",

    # Decepticons
    "barricade_cin_dotm": "Barricade",
    "blitzwing_gs": "Blitzwing",
    "bludgeon_gs_rd20": "Bludgeon",
    "bonecrusher_cin_rotf": "Bonecrusher",
    "cyclonus_gs_uw06": "Cyclonus",
    "dirge_gs_deluxe2008": "Dirge",
    "dragstrip_gs_deluxe2016": "Dragstrip",
    "wildrider_gs_deluxe2016": "Wildrider",
    "breakdown_gs": "Breakdown",
    "galvatron_gs_voyager2016": "Galvatron",
    "grindor_cin_rotf": "Grindor",
    "kickback_gs_kabam": "Kickback",
    "megatron_cin_rotf": "Megatron (ROTF)",
    "megatron_gs_leader2015": "Megatron",
    "megatronus_gs_kabam": "Megatronus",
    "mixmaster_cin_rotf": "Mixmaster",
    "motormaster_gs_voyager2015": "Motormaster",
    "necrotronus_gs_kabam": "Necrotronus",
    "nemesisprime_gs_voyager2015": "Nemesis Prime",
    "toxitron_gs": "Toxitron",
    "onslaught_gs": "Onslaught",
    "ramjet_gs_deluxe2008": "Ramjet",
    "scorponok_bw_kabam": "Scorponok",
    "shockwave_gs": "Shockwave",
    "skywarp_gs_leader2015": "Skywarp",
    "slipstream_gs": "Slipstream",
    "soundblaster_gs_mp13b": "Soundblaster",
    "soundwave_gs": "Soundwave",
    "starscream_ghost_gs": "Ghost Starscream",
    "thundercracker_gs_leader2015": "Thundercracker",
    "tantrum_gs_kabam": "Tantrum",
    "tarn_gs": "Tarn",
    "brawl_gs": "Brawl",
    "brawl": "Brawl",
    "swindle_gs": "Swindle",
    "swindle": "Swindle",
    "blastoff_gs": "Blast Off",
    "blastoff": "Blast Off",
    "vortex_gs": "Vortex",
    "waspinator_gs_deluxe": "Waspinator",

    # Sharkticons
    "sharkticon_gs_kabam": "Sharkticon",
    "sharkticon_gs_brawler": "Sharkticon (Brawler)",
    "sharkticon_gs_demolition": "Sharkticon (Demolition)",
    "sharkticon_gs_scout": "Sharkticon (Scout)",
    "sharkticon_gs_tactician": "Sharkticon (Tactician)",
    "sharkticon_gs_tech": "Sharkticon (Tech)",
    "sharkticon_gs_warrior": "Sharkticon (Warrior)",
}

_ZH_JSON_PATH = os.path.join(os.path.dirname(__file__), "bot_names_zh.json")
if not os.path.exists(_ZH_JSON_PATH):
    _ZH_JSON_PATH = os.path.join(os.path.dirname(__file__), "..", "bot_names_zh.json")

_BOT_NAMES_ZH = {}
if os.path.exists(_ZH_JSON_PATH):
    try:
        with open(_ZH_JSON_PATH, "r", encoding="utf-8", errors="replace") as f:
            zh_data = json.load(f)
            for k, v in zh_data.items():
                if isinstance(v, dict) and "zh" in v:
                    _BOT_NAMES_ZH[k] = v["zh"]
                elif isinstance(v, str):
                    _BOT_NAMES_ZH[k] = v
    except Exception as e:
        print(f"Warning loading {_ZH_JSON_PATH}: {e}")

_BOT_NAMES_EN = _BOT_NAMES.copy()


def display_name(bid, lang="en"):
    """Human-readable roster name for a bot id. Supports 'en' and 'zh'."""
    if lang == "zh" and bid in _BOT_NAMES_ZH:
        return _BOT_NAMES_ZH[bid]
    if bid in _BOT_NAMES_EN:
        return _BOT_NAMES_EN[bid]
    parts = bid.split("_")
    tok = parts[0]
    if tok == "fte" and len(parts) > 1:
        tok = parts[1]
    return tok[:1].upper() + tok[1:]


_BOT_GENERATION_CACHE = None

def get_bot_generation_tag(bid):
    """Map a bot ID to its generation tag for UIBotAudio and UI display:
    'generations' (G1 / Shattered Glass), 'movie' (Cinematic), or 'bw' (Beast Wars)."""
    global _BOT_GENERATION_CACHE
    if _BOT_GENERATION_CACHE is None:
        _BOT_GENERATION_CACHE = {}
        try:
            db_path = os.path.join(HERE, "tftf_database.db")
            if os.path.exists(db_path):
                conn = sqlite3.connect(db_path)
                c = conn.cursor()
                for row in c.execute("SELECT bot_id, origin FROM characters"):
                    _BOT_GENERATION_CACHE[row[0]] = row[1]
                conn.close()
        except Exception:
            pass

    origin = _BOT_GENERATION_CACHE.get(bid, "")
    if origin == "Cinematic (Movie)" or "_cin_" in bid:
        return "movie"
    elif origin == "Beast Wars" or "_bw_" in bid:
        return "bw"
    else:
        return "generations"


def build_characters(lang="en"):
    """`characters` map for getLoginData -> BCGCharacterData. Keys id, sg, gen (generation
    tag: generations/movie/bw for UIBotAudio transform sounds and badges), f/faction,
    aip, sps PLUS the art fields the client reads:
    i/img (_imgID@0x50), m/mdl (ModelID@0x28), ma/map_asset (MapAssetID@0x30),
    hc/hero_colour (HeroColour@0x38)."""
    out = {}
    for bid, (faction, klass, star) in ROSTER.items():
        base = art_base(bid)
        name = display_name(bid, lang=lang)
        gen_tag = get_bot_generation_tag(bid)
        out[bid] = {
            "id": bid,
            # FriendlyName / FriendlyNameShort (keys n_loc/n/name_loc/name and
            # ns_loc/ns/name_s_loc/name_s -- captured live). Non-null display name so
            # the roster tile's name label isn't a null string (see display_name).
            "name": name, "name_s": name,
            "sg": "", "gen": gen_tag, "generation": gen_tag, "aip": "", "sps": "",
            "f": faction, "faction": faction,
            # i/img -> portrait (SHORT art base); m/mdl -> ModelID (the 3D combat mesh
            # bundle, named by the FULL bid, see model_id). Truncating the model id to the
            # short base pointed at a non-existent bundle and forced the placeholder mesh.
            "i": base, "img": base,
            "m": model_id(bid), "mdl": model_id(bid),
            "ma": base, "map_asset": base,
            "hc": faction, "hero_colour": faction,
        }
    for m in _load_mods():
        mid = m["id"]
        mdl = m.get("model_id", mid)
        base = art_base(mid)
        name = m.get("name_zh" if lang == "zh" else "name_en", m.get("name_en", mid))
        out[mid] = {
            "id": mid,
            "name": name, "name_s": name,
            "sg": "", "gen": "generations", "generation": "generations", "aip": "", "sps": "",
            "f": "autobot", "faction": "autobot",
            "i": base, "img": base,
            "m": mdl, "mdl": mdl,
            "ma": base, "map_asset": base,
            "hc": "autobot", "hero_colour": "autobot",
        }
    for r in _load_relics():
        rid = r["id"]
        mdl = r.get("model_id", rid)
        base = art_base(rid)
        name = r.get("name_zh" if lang == "zh" else "name_en", r.get("name_en", rid))
        out[rid] = {
            "id": rid,
            "name": name, "name_s": name,
            "sg": "", "gen": "generations", "generation": "generations", "aip": "", "sps": "",
            "f": "autobot", "faction": "autobot",
            "i": base, "img": base,
            "m": mdl, "mdl": mdl,
            "ma": base, "map_asset": base,
            "hc": "autobot", "hero_colour": "autobot",
        }
    return out


def build_attack_values():
    """`attackValues` rows used by normal attacks in live combat.

    PlayerAttributes.GetAttackPercent converts AttackLevel through EnumMap and performs
    a case-sensitive dictionary lookup with the .NET enum names below. A missing row
    returns 0 -- there is no ``default`` fallback -- which makes hits animate without
    reducing health. Special attacks use the blueprint's s1/s2/s3 fields instead.

    BCGAttackValue parses id/a/m/c/d/p as attack id, damage percent, mana gain, critical
    chance, critical damage, and critical pierce. ``m`` feeds
    BCGAttackValue.ManaGain@0x1C, so gain per hit is ``m * HitData.Mana * power_gain``.
    TuningGameplay.ManaPerSpecial is 300 per segment, and PlayerAttributes.Init@0xDAB16C
    computes max mana as ``ManaPerSpecial * SpecialAttackCount``. All values are
    ORIGINAL authored balance for this revival, not recovered Kabam data: a 50-mana
    Light hit is about one-sixth of a segment, so roughly six landed hits enable SP1.
    """
    def av(attack_id, percent, mana_gain, crit_chance, crit_damage, crit_pierce):
        return {
            "id": attack_id,
            "a": percent,
            "m": mana_gain,
            "c": crit_chance,
            "d": crit_damage,
            "p": crit_pierce,
        }

    return {
        "Light": av("Light", 0.20, 50.0, 0.5, 1.5, 0.0),
        "Medium": av("Medium", 0.40, 75.0, 0.5, 1.5, 0.0),
        "Heavy": av("Heavy", 0.80, 120.0, 0.5, 1.5, 0.05),
        "Ranged": av("Ranged", 0.20, 55.0, 0.5, 1.5, 0.0),
    }


def build_missions_config():
    """Mission combat tuning consumed by ``TuningGameplay``.

    The client selects this config with the exact runtime mode ``bcg-combat``. A
    positive armor constant is required even while authored heroes have zero armor:
    GetArmorDR computes ``armor / (abs(armor) + constant)``, so the default 0/0
    becomes NaN and causes GetDamageReceived to clamp every hit to zero.

    ``maxQueuedActionTime`` is the authored buffered-input window in seconds. If
    omitted it defaults to zero, so queued combat actions can never execute.

    The ``user-base`` entry is the player base's CommonConfig. ActiveQuest's
    ConfigChangedCallback (@0x109F290) only builds a ``Quests.UserBaseConfig`` when a
    config named exactly ``user-base`` arrives AND the base's type is ``users``;
    without it the base ActiveQuest keeps a null config. Its two fields gate resource
    claiming from base generators.
    """
    return {
        "configsHash": "offline-v1",
        "configs": {
            "bcg-combat": {
                "armorRatingConstant": 1000.0,
                # 300.0 mirrors TuningGameplay.DeserializeData@0x1425540's built-in
                # default and documents attackValues[*].m's absolute unit; it is harmless
                # if unread, since TuningGameplay's MonoBehaviour bundle serialization
                # sets 300 per segment either way.
                "manaPerSpecial": 300.0,
                # TuningGameplay.DeserializeData@0x1425540 reads maxQueuedActionTime
                # into @0x80; QueuedAction.SetAction@0xD35130 stores TimeStamp = clock
                # + that, and HasAction@0xD351F8 returns TimeStamp > clock. This ORIGINAL
                # authored feel is the buffered-input window in seconds: leaving it unset
                # makes it 0, so queued attacks never execute.
                "maxQueuedActionTime": 0.2,
                # TuningGameplay.AttackChainResetTime @0x40: official native idle combo timeout (seconds)
                # Client automatically resets attack chain to L1/M1 when idle time exceeds this value.
                "attackChainResetTime": 0.8,
                # TuningGameplay.DefaultProjectileSpeed @0x68: official asset default in f7b90d535e1204a6cb674963d3d6c73b is 110.0.
                # Setting 140.0 gives projectiles enough speed to reach across full-screen distance before their Move timeline expires.
                # All other fields (DefaultAnimatorScale=6.808, GrenadeGravity=-250, etc.) are omitted so they retain their native asset values.
                "defaultProjectileSpeed": 140.0,
            },
            "user-base": {
                "minClaimInterval": 60,
                "minClaimPercentage": 0.1,
            },
            "away": {
                "enabled": True,
            },
            "pvp": {
                "enabled": True,
                "attackTeamSizeMin": 1,
                "attackTeamSizeMax": 3,
                "attackPhaseTimeLength": 300,
                "maxConsumablesPerPlayer": 5,
                "revengeValidTime": 86400,
                "maxRevengeChain": 3,
                "leaderboardId": "raid",
                "DisabledLevels": "",
                "bucketSettings": [],
            },
        },
    }


def build_missions_autorefresh_result():
    """Direct ``/autorefresh/missionsconfig/refresh`` result.

    ``refresh`` is an absolute client/server time, not a delay. Zero deliberately
    keeps this manager due so grouped refreshes repeat the config after combat's
    ``TuningGameplay`` object has subscribed to config changes.
    """
    return {
        "check": "offline-v1",
        "refresh": 0,
        "cache": False,
        # Direct refresh data is keyed by manager name. Grouped updates use the
        # generic ``data`` field built below.
        "missionsconfig": build_missions_config(),
    }


def build_missions_autorefresh_update():
    """Missions-config entry in an autorefresh ``updates`` list."""
    result = build_missions_autorefresh_result()
    return {
        "name": "missionsconfig",
        "error": "",
        "check": result["check"],
        "locHash": "",
        "refresh": result["refresh"],
        "data": result["missionsconfig"],
        "cache": result["cache"],
    }


def build_missions_account_data():
    """Account bootstrap consumed by both ConfigManager and its refresh base class.

    Login passes this object directly to ``ConfigManager.OnData``, which reads the
    top-level config fields. ``AutoRefreshingManager.Connect`` later reuses the same
    object as a refresh response, so it also needs refresh metadata plus nested data
    to make missionsconfig eligible for grouped refreshes.
    """
    account_data = build_missions_config()
    account_data.update(build_missions_autorefresh_result())
    return account_data


def build_gacha_data():
    """Gacha definitions adhering to TFTF 2.0.2 whitebox C# contract."""
    import sys
    sys_tools = os.path.join(HERE, "..")
    if sys_tools not in sys.path:
        sys.path.insert(0, sys_tools)
    from tools.setup_gacha_system import get_gacha_data
    return get_gacha_data()


def build_gacha_autorefresh_result():
    return build_gacha_data()


def build_gacha_autorefresh_update():
    res = build_gacha_autorefresh_result()
    return {
        "name": "gacha",
        "error": "",
        "check": res["check"],
        "locHash": "",
        "refresh": res["refresh"],
        "data": res["gacha"],
        "gacha": res["gacha"],
        "cache": res["cache"],
    }


_CLASS_NAMES = {
    "braw": "Brawler", "tact": "Tactician", "scou": "Scout",
    "demo": "Demolitions", "warr": "Warrior", "tech": "Tech",
}

# Rock-paper-scissors: each class is strong against the next in this ring and weak
# to the previous one. ORIGINAL assignment for this revival. Used to fill the
# IdealContender ("who this class beats") list in heroClasses.
_CLASS_RING = ("tact", "braw", "warr", "scou", "tech", "demo")


def build_hero_classes():
    """`heroClasses` map for getLoginData -> BCGManagerBase.HeroClassesData.
    The roster tile reads a bot's class metadata (frame/icon + attack bonus) from
    here; when this map is empty the class lookup yields nothing. Keyed by class id.
    Exact server short-codes for the inner fields are unknown, so we emit several
    aliases (the client's JSON parser ignores keys it doesn't recognise)."""
    out = {}
    for i, cid in enumerate(_CLASS_RING):
        beats = _CLASS_RING[(i + 1) % len(_CLASS_RING)]
        name = _CLASS_NAMES[cid]
        out[cid] = {
            "id": cid, "cid": cid, "class_id": cid,
            "cn": name, "n": name, "name": name, "class_name": name,
            "i": beats, "ideal_contender": beats,
            "ia": [beats], "ic": [beats], "ideal_contenders": [beats],
            "b": 0.50, "ab": 0.50, "atkb": 0.50, "attack_bonus": 0.50,
            "p": -0.17, "atkp": -0.17, "attack_penalty": -0.17,
        }
    return out


def build_rarity_properties():
    """`rarityProperties` map for getLoginData -> RarityPropertiesData. The roster
    tile needs the rarity (star) entry for a bot to draw its star frame; an empty
    map leaves star-N bots without a rarity definition. Keyed by star as a string."""
    out = {}
    for star in range(1, 6):
        name = f"{star} Star"
        out[str(star)] = {
            "id": str(star), "n": name, "name": name,
            "mv": star, "map_value": star,
            "m": star, "rarityMap": star,
            "sp3qt": 0.5, "sp3_quicktime": 0.5,
            "ms": 99, "max_sig": 99,
            "frame": f"frame_portrait_rarity_{star}",
            "star_color": "white",
        }
    return out


# BCGHeroBase field schema, captured live (session 4) from BCGHeroBase..ctor(IDictionary)
# @ RVA 0xC21AC4 via the native hook (slot 45 ==HEROBASE== bracket -> "HB <reader> <key>"
# lines in dotkeys.log). The ctor reads exactly these keys, in this order:
#   string : id
#   int    : r m s max_hp mhpb attack attb mana_start stun_time special_attacks
#            rating rating_hp rating_attack rating_hp_base rating_attack_base ab
#   float  : hp armor crit_chance crit_damage perfect_block_chance block_proficiency
#            mana_gain resist_magic resist_physical stun_chance cr rcr rcd spb pjb cpw
#            ap bp il il2 il3 is4 eg fg ar hr hm am hrhp hra
#   list   : stat_mods sig_mods buff_mods i i2 i3 i4
# 's' is the star/rarity (drives the tile's rarity frame); the rating_* fields drive the
# RatingWidget; the rest are combat tuning that can default to 0/empty for the roster view.
def build_hero_base(bid, rank=1):
    """One BCGHeroBase record for login `heroes[bid][rank]`. Deterministic/original,
    reusing the same authored stat curve as the owned-hero + blueprint builders."""
    faction, klass, star = ROSTER.get(bid, ("decepticon", "tact", 5))
    level = max(1, rank * 10)
    hp, atk = base_stats(bid, rank, level)
    rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp, atk, sig_lvl=0)
    cls_st = _CLASS_STATS.get(klass, {"crit_chance": 0.14, "crit_damage": 1.50})
    crit_chance = cls_st["crit_chance"]
    crit_damage = cls_st["crit_damage"]
    if bid in _BASE_STATS_OVERRIDE:
        crit_chance = _BASE_STATS_OVERRIDE[bid].get("crit_chance", crit_chance)
        crit_damage = _BASE_STATS_OVERRIDE[bid].get("crit_damage", crit_damage)
    return {
        "id": bid, "r": rank, "m": level, "max_level": level, "s": star,
        "max_hp": hp, "mhpb": hp, "attack": atk, "attb": atk,
        "mana_start": _DIAG_MANA_START, "stun_time": 0,
        "special_attacks": max_special_attacks(bid, star),
        "rating": rating,
        "rating_hp": r_hp, "rating_attack": r_atk,
        "rating_hp_base": r_hp_base, "rating_attack_base": r_atk_base,
        "ab": 1,
        # combat-tuning floats: sensible neutral values (roster view doesn't need real balance)
        "hp": float(hp), "armor": 0.0, "crit_chance": crit_chance, "crit_damage": crit_damage,
        "perfect_block_chance": 0.0, "block_proficiency": 0.5, "mana_gain": _MANA_GAIN_RATE,
        "resist_magic": 0.0, "resist_physical": 0.0, "stun_chance": 0.05,
        "cr": 0.0, "rcr": 0.0, "rcd": 0.0, "spb": 0.0, "pjb": 0.0, "cpw": 1.0, "class_power": 1.0,
        "ap": 0.0, "bp": 0.0, "il": 0.0, "il2": 0.0, "il3": 0.0, "is4": 0.0,
        "eg": 0.0, "fg": 0.0, "ar": 0.0, "hr": 0.0, "hm": 0.0, "am": 0.0,
        "hrhp": 0.0, "hra": 0.0,
        "stat_mods": bot_abilities(bid),
        "sig_mods": [character_profiles.get_bot_sig_mod_id(bid)] if character_profiles.get_bot_sig_mod_id(bid) else [],
        "buff_mods": [],
        "i": [], "i2": [], "i3": [], "i4": [],
    }


def build_heroes():
    """Login-data top-level `heroes` map = BCGManager._baseHeroData (BCGHeroBaseDict:
    Dictionary<string blueprintId, Dictionary<int rank, BCGHeroBase>>). HeroData..ctor
    resolves mHeroBase from this per (blueprint,rank); mHeroBase != null => mValid =>
    the BOTS tile draws its rarity frame / rating / portrait. Provides ranks 1..5."""
    out = {}
    for bid in OWNED:
        faction, klass, star = ROSTER.get(bid, ("decepticon", "tact", 5))
        out[bid] = {str(r): build_hero_base(bid, r) for r in range(1, 7)}
    for m in _load_mods():
        mid = m["id"]
        star = m.get("default_star", 5)
        hp0, atk0 = _STAR_BASE.get(star, _STAR_BASE[5])
        rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp0, atk0, sig_lvl=0)
        out[mid] = {
            "1": {
                "id": mid, "r": 1, "m": star, "s": star,
                "max_hp": hp0, "mhpb": hp0, "attack": atk0, "attb": atk0,
                "mana_start": 0, "stun_time": 0, "special_attacks": 0,
                "rating": rating,
                "rating_hp": r_hp, "rating_attack": r_atk,
                "rating_hp_base": r_hp_base, "rating_attack_base": r_atk_base,
                "ab": 0,
                "hp": float(hp0), "armor": 500.0, "crit_chance": 0.1, "crit_damage": 1.5,
                "perfect_block_chance": 0.0, "block_proficiency": 0.5, "mana_gain": 1.0,
                "resist_magic": 0.0, "resist_physical": 0.0, "stun_chance": 0.0,
                "cr": 0.0, "rcr": 0.0, "rcd": 0.0, "spb": 0.0, "pjb": 0.0, "cpw": 1.0, "class_power": 1.0,
                "ap": 0.0, "bp": 0.0, "il": 0.0, "il2": 0.0, "il3": 0.0, "is4": 0.0,
                "eg": 0.0, "fg": 0.0, "ar": 0.0, "hr": 0.0, "hm": 0.0, "am": 0.0,
                "hrhp": 0.0, "hra": 0.0,
                "stat_mods": [], "sig_mods": [], "buff_mods": [],
                "i": [], "i2": [], "i3": [], "i4": [],
            }
        }
    for r in _load_relics():
        rid = r["id"]
        star = r.get("default_star", 5)
        hp0, atk0 = _STAR_BASE.get(star, _STAR_BASE[5])
        rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp0, atk0, sig_lvl=0)
        out[rid] = {
            "1": {
                "id": rid, "r": 1, "m": star, "s": star,
                "max_hp": hp0, "mhpb": hp0, "attack": atk0, "attb": atk0,
                "mana_start": 0, "stun_time": 0, "special_attacks": 0,
                "rating": rating,
                "rating_hp": r_hp, "rating_attack": r_atk,
                "rating_hp_base": r_hp_base, "rating_attack_base": r_atk_base,
                "ab": 0,
                "hp": float(hp0), "armor": 500.0, "crit_chance": 0.1, "crit_damage": 1.5,
                "perfect_block_chance": 0.0, "block_proficiency": 0.5, "mana_gain": 1.0,
                "resist_magic": 0.0, "resist_physical": 0.0, "stun_chance": 0.0,
                "cr": 0.0, "rcr": 0.0, "rcd": 0.0, "spb": 0.0, "pjb": 0.0, "cpw": 1.0, "class_power": 1.0,
                "ap": 0.0, "bp": 0.0, "il": 0.0, "il2": 0.0, "il3": 0.0, "is4": 0.0,
                "eg": 0.0, "fg": 0.0, "ar": 0.0, "hr": 0.0, "hm": 0.0, "am": 0.0,
                "hrhp": 0.0, "hra": 0.0,
                "stat_mods": [], "sig_mods": [], "buff_mods": [],
                "i": [], "i2": [], "i3": [], "i4": [],
            }
        }
    return out


def build_buffs_config():
    """Defines stackability and UI display settings for combat buff groupings."""
    return abilities.build_buffs_config()


def build_buffs_set():
    """Global buff behaviors for combat arbiter."""
    return abilities.build_buffs_set()


def build_stat_mod_appears():
    """Visual appearances for stat modifiers and combat buffs."""
    return abilities.build_stat_mod_appears()


def build_stat_modifiers():
    """Original offline stat modifiers keyed exactly as BCGStatModifierDict expects."""
    return abilities.build_stat_modifiers()


def loc_dict(zh_str, en_str):
    return {
        "zh": zh_str,
        "zh-CN": zh_str,
        "zh-Hans": zh_str,
        "zh_CN": zh_str,
        "zh-Hant": zh_str,
        "en": en_str,
        "en-US": en_str,
    }


def build_evo_blueprints(lang="en"):
    """Tier 5 Ore-13 and Catalysts definitions for BCGManagerBase._baseEvoBlueprintData."""
    ores = [
        ("ore_generic_t5", "Ore_t5", "generic", "5阶通用矿-13", "Tier 5 Generic Ore-13"),
        ("ore_brawler_t5", "Ore_Brawler_t5", "braw", "5阶斗士系矿-13", "Tier 5 Brawler Ore-13"),
        ("ore_scout_t5", "Ore_Scout_t5", "scou", "5阶侦查系矿-13", "Tier 5 Scout Ore-13"),
        ("ore_tactician_t5", "Ore_Tactician_t5", "tact", "5阶战术系矿-13", "Tier 5 Tactician Ore-13"),
        ("ore_demolition_t5", "ore_demolitions_t5", "demo", "5阶爆破系矿-13", "Tier 5 Demolitions Ore-13"),
        ("ore_tech_t5", "Ore_Tech_t5", "tech", "5阶科技系矿-13", "Tier 5 Tech Ore-13"),
        ("ore_warrior_t5", "Ore_Warrior_t5", "warr", "5阶战士系矿-13", "Tier 5 Warrior Ore-13"),
    ]
    out = {}
    for eid, img, klass, zh_name, en_name in ores:
        name = zh_name if lang == "zh" else en_name
        zh_desc = f"蕴含巨大能量的{zh_name}，可提供大量升级经验。"
        en_desc = f"High potency {en_name} providing massive XP."
        out[eid] = {
            "id": eid,
            "t": "blueprint",
            "type": "blueprint",
            "i": img,
            "imgID": img,
            "f": loc_dict(zh_name, en_name),
            "friendly_name": loc_dict(zh_name, en_name),
            "d": loc_dict(zh_desc, en_desc),
            "description": loc_dict(zh_desc, en_desc),
            "rm": 5,
            "rarity": "5",
            "c": klass,
            "class": klass,
            "dm": 999,
            "defaultMax": 999,
            "iso": 5000,
            "base_iso_value": 5000,
            "co": 100,
            "conversion_cost": 100,
            "sc": 100,
            "base_coin_value": 100,
            "e": True,
            "enabled": True,
            "shc": True,
            "showConversion": True,
        }

    # Catalysts / Sparks definitions (T1 - T5 class sparks + generic + alpha)
    class_catalysts = [
        ("brawler", "spk_brawler", "braw", "斗士系火种", "Brawler Spark"),
        ("scout", "spk_scout", "scou", "侦查系火种", "Scout Spark"),
        ("tactician", "spk_tactician", "tact", "战术系火种", "Tactician Spark"),
        ("demolition", "spk_demolition", "demo", "爆破系火种", "Demolitions Spark"),
        ("tech", "spk_tech", "tech", "科技系火种", "Tech Spark"),
        ("warrior", "spk_warrior", "warr", "战士系火种", "Warrior Spark"),
    ]
    for cname, img_prefix, klass, zh_base, en_base in class_catalysts:
        for tier in range(1, 6):
            cid = f"catalyst_{cname}_t{tier}"
            img = f"{img_prefix}_t{tier}"
            zh_name = f"{tier}阶{zh_base}"
            en_name = f"Tier {tier} {en_base}"
            zh_desc = f"用于{zh_base[:2]}机器人突破升阶的稀有火种。"
            en_desc = f"Catalyst used to rank up {en_base.split()[0]} bots."
            out[cid] = {
                "id": cid,
                "t": "evolve",
                "type": "evolve",
                "i": img,
                "imgID": img,
                "f": loc_dict(zh_name, en_name),
                "friendly_name": loc_dict(zh_name, en_name),
                "d": loc_dict(zh_desc, en_desc),
                "description": loc_dict(zh_desc, en_desc),
                "rm": tier,
                "rarity": str(tier),
                "c": klass,
                "class": klass,
                "dm": 999,
                "defaultMax": 999,
                "iso": 0,
                "base_iso_value": 0,
                "co": 100,
                "conversion_cost": 100,
                "sc": 500 * tier,
                "base_coin_value": 500 * tier,
                "e": True,
                "enabled": True,
                "shc": True,
                "showConversion": True,
            }

    # Basic generic sparks
    for tier in range(1, 6):
        cid = f"catalyst_generic_t{tier}"
        img = f"spk_t{tier}"
        zh_name = f"{tier}阶基础火种"
        en_name = f"Tier {tier} Basic Spark"
        zh_desc = "机器人突破升阶的核心通用素材。"
        en_desc = "Core catalyst used to rank up bots."
        out[cid] = {
            "id": cid, "t": "evolve", "type": "evolve", "i": img, "imgID": img,
            "f": loc_dict(zh_name, en_name), "friendly_name": loc_dict(zh_name, en_name),
            "d": loc_dict(zh_desc, en_desc), "description": loc_dict(zh_desc, en_desc),
            "rm": tier, "rarity": str(tier), "c": "generic", "class": "generic",
            "dm": 999, "defaultMax": 999, "iso": 0, "base_iso_value": 0,
            "co": 100, "conversion_cost": 100, "sc": 500 * tier, "base_coin_value": 500 * tier,
            "e": True, "enabled": True, "shc": True, "showConversion": True,
        }

    # Alpha sparks
    for tier in range(1, 6):
        cid = f"catalyst_alpha_t{tier}"
        img = f"spk_a_t{tier}"
        zh_name = f"{tier}阶阿尔法火种"
        en_name = f"Tier {tier} Alpha Spark"
        zh_desc = "高阶机器人升阶极其罕见的纯净火种。"
        en_desc = "Extremely rare spark required for high rank bots."
        out[cid] = {
            "id": cid, "t": "evolve", "type": "evolve", "i": img, "imgID": img,
            "f": loc_dict(zh_name, en_name), "friendly_name": loc_dict(zh_name, en_name),
            "d": loc_dict(zh_desc, en_desc), "description": loc_dict(zh_desc, en_desc),
            "rm": tier, "rarity": str(tier), "c": "generic", "class": "generic",
            "dm": 999, "defaultMax": 999, "iso": 0, "base_iso_value": 0,
            "co": 100, "conversion_cost": 100, "sc": 1000 * tier, "base_coin_value": 1000 * tier,
            "e": True, "enabled": True, "shc": True, "showConversion": True,
        }

    # Mod sparks (Offensive, Defensive, Utility)
    mod_catalysts = [
        ("offense", "spk_off", "攻击模块火种", "Offensive Mod Spark", "用于突破攻击模块等级的专属火种。", "Catalyst used to rank up offensive mods."),
        ("defense", "spk_def", "防御模块火种", "Defensive Mod Spark", "用于突破防御模块等级的专属火种。", "Catalyst used to rank up defensive mods."),
        ("utility", "spk_utl", "通用模块火种", "Utility Mod Spark", "用于突破通用模块等级的专属火种。", "Catalyst used to rank up utility mods."),
    ]
    for mname, img_prefix, zh_base, en_base, zh_desc_base, en_desc_base in mod_catalysts:
        for tier in range(1, 6):
            cid = f"catalyst_{mname}_t{tier}"
            img = f"{img_prefix}_t{tier}"
            zh_name = f"{tier}阶{zh_base}"
            en_name = f"Tier {tier} {en_base}"
            out[cid] = {
                "id": cid, "t": "evolve", "type": "evolve", "i": img, "imgID": img,
                "f": loc_dict(zh_name, en_name), "friendly_name": loc_dict(zh_name, en_name),
                "d": loc_dict(zh_desc_base, en_desc_base), "description": loc_dict(zh_desc_base, en_desc_base),
                "rm": tier, "rarity": str(tier), "c": "generic", "class": "generic",
                "dm": 999, "defaultMax": 999, "iso": 0, "base_iso_value": 0,
                "co": 100, "conversion_cost": 100, "sc": 500 * tier, "base_coin_value": 500 * tier,
                "e": True, "enabled": True, "shc": True, "showConversion": True,
            }

    # Basic mod sparks
    for tier in range(1, 6):
        cid = f"catalyst_mod_t{tier}"
        img = f"spk_mod_t{tier}"
        zh_name = f"{tier}阶基础模块火种"
        en_name = f"Tier {tier} Mod Spark"
        zh_desc = "用于基地防御模块突破升阶的稀有火种。"
        en_desc = "Catalyst used to rank up base defense mods."
        out[cid] = {
            "id": cid, "t": "evolve", "type": "evolve", "i": img, "imgID": img,
            "f": loc_dict(zh_name, en_name), "friendly_name": loc_dict(zh_name, en_name),
            "d": loc_dict(zh_desc, en_desc), "description": loc_dict(zh_desc, en_desc),
            "rm": tier, "rarity": str(tier), "c": "generic", "class": "generic",
            "dm": 999, "defaultMax": 999, "iso": 0, "base_iso_value": 0,
            "co": 100, "conversion_cost": 100, "sc": 500 * tier, "base_coin_value": 500 * tier,
            "e": True, "enabled": True, "shc": True, "showConversion": True,
        }

    return out


# ---------------------------------------------------------------------------
# Per-quest victory rewards configuration.
# Each quest can have customized firstResults, replayResults, and masteryResults.
# Default gives 6 class-specific sparks (1 of each class: Brawler, Scout, Tactician,
# Demolition, Tech, Warrior).
# ---------------------------------------------------------------------------
DEFAULT_CLASS_SPARKS_REWARD = [
    {"type": "hevl", "data": "catalyst_brawler_t3", "quantity": 1},
    {"type": "hevl", "data": "catalyst_scout_t3", "quantity": 1},
    {"type": "hevl", "data": "catalyst_tactician_t3", "quantity": 1},
    {"type": "hevl", "data": "catalyst_demolition_t3", "quantity": 1},
    {"type": "hevl", "data": "catalyst_tech_t3", "quantity": 1},
    {"type": "hevl", "data": "catalyst_warrior_t3", "quantity": 1},
]

QUEST_REWARDS_CONFIG = {
    # Each quest can define custom firstResults / replayResults / masteryResults.
    # Empty entry falls back to default 6 class sparks.
    "1.1.1": {},
    "1.1.2": {},
    "1.1.3": {},
    "1.1.4": {},
    "1.1.5": {},
    "1.1.6": {},
    "1.1.7": {},
    "raid_base": {
        "firstResults": [
            {"type": "res", "data": "gold", "quantity": 10000},
            {"type": "res", "data": "rc", "quantity": 150},
            {"type": "res", "data": "mdl", "quantity": 15},
        ],
        "replayResults": [
            {"type": "res", "data": "gold", "quantity": 5000},
            {"type": "res", "data": "rc", "quantity": 50},
        ],
        "masteryResults": [
            {"type": "res", "data": "hc", "quantity": 100},
        ],
    },
}

def get_quest_rewards(qid):
    """Return (firstResults, replayResults, masteryResults) for a quest."""
    conf = QUEST_REWARDS_CONFIG.get(qid, {})
    first = conf.get("firstResults", DEFAULT_CLASS_SPARKS_REWARD)
    replay = conf.get("replayResults", DEFAULT_CLASS_SPARKS_REWARD)
    mastery = conf.get("masteryResults", [
        {"type": "res", "data": "hc", "quantity": 50}
    ])
    return first, replay, mastery


def build_login_data(lang="en"):
    """Full getLoginData result. Preserves every top-level key from the proven
    response and only enriches blueprints / characters / attackValues plus the
    previously-empty heroClasses / rarityProperties tuning maps."""
    return {
        "cdn": CDN,
        "sigLvlMax": 99,
        "ratingPrecision": 4,
        "heroRatingAttackWeight": 1.0,
        "heroRatingMaxHPWeight": 0.075,
        "attributeGrowthDefs": [],
        "statMods": build_stat_modifiers(),
        "statModAppears": build_stat_mod_appears(),
        # NOTE (session 3): this map is BCGManager._baseHeroData (BCGHeroBaseDict), the per-
        # (blueprint,rank) BASE-ATTRIBUTE templates -> structure heroes[blueprintId][rank] =
        # { <BCGHeroBase fields, parsed by BCGHeroBase..ctor RVA 0xC21AC4> }. It is EMPTY here,
        # which is THE reason the BOTS roster renders no tiles: HeroData..ctor can't resolve
        # mHeroBase -> mValid stays false -> the tile's rarity frame / rating / portrait path all
        # fail (see tftf-offline-status memory, session 3). Authoring this (with the real key
        # shape + per-rank stats) is the fix. Left {} until the exact BCGHeroBase JSON is captured.
        "heroes": build_heroes(),
        "blueprints": build_blueprints(lang=lang),
        "evoBlueprints": build_evo_blueprints(lang=lang),
        "characters": build_characters(lang=lang),
        "synergyBonuses": character_profiles.build_all_synergy_bonuses(lang=lang),
        "attackValues": build_attack_values(),
        "blueprintBonuses": {"sameClassBonus": {"id": "sameClassBonus", "m": 1.2}},
        "heroClasses": build_hero_classes(),
        "staminaRegen": {},
        "rarityProperties": build_rarity_properties(),
        "evoCosts": {},
        "curves": {},
        "base": build_base_active(),
        "pvp": {
            "userData": [
                {
                    "pid": "arena_versus",
                    "winStreak": 0,
                    "wins": 0,
                    "losses": 0,
                    "longestStreak": 0,
                    "findAttempts": 0
                }
            ],
            "pvpUserData": [
                {
                    "pid": "arena_versus",
                    "winStreak": 0,
                    "wins": 0,
                    "losses": 0,
                    "longestStreak": 0,
                    "findAttempts": 0
                }
            ],
            "pvpMatchData": [],
            "duel": {}
        },
    }


def build_hero_entry(bid, rank=None, level=None):
    """One owned-hero record for getUserData `updates.heroes`. Same keys as the
    proven single-hero response; entity_type MUST be 'bot'.
    Defaults to 5-Star Rank 5 Level 10 Awakened (sig 100) so bots can level up to 50."""
    faction, klass, star = ROSTER.get(bid, ("decepticon", "tact", 5))
    if rank is None:
        rank = 6
    if level is None:
        level = 60
    hp, atk = base_stats(bid, rank, level)
    sig_lvl = 100
    rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp, atk, sig_lvl=sig_lvl)
    sig_id = character_profiles.get_bot_sig_mod_id(bid)
    sig_mods = [sig_id] if sig_id else []
    return {
        "entity_type": "bot", "bid": bid,
        "rank": rank, "level": level, "sig_lvl": sig_lvl,
        "s": star, "rarity": star, "star": star, "faction": faction,
        "required_xp": 0, "max_xp": 100,
        "stamina": 100, "stamina_ts": 0, "stamina_full_ts": 0, "stt": "",
        "hp": 1.0,
        "max_hp": hp, "attack": atk,
        "rating": rating,
        "rating_attack": r_atk, "rating_hp": r_hp,
        "rating_attack_base": r_atk_base, "rating_hp_base": r_hp_base,
        "special_attacks": max_special_attacks(bid, star), "pvpb": {}, "exc": {},
        "stat_mods": bot_abilities(bid), "sig_mods": sig_mods, "buff_mods": [],
        "mana_gain": _MANA_GAIN_RATE, "mana_start": _DIAG_MANA_START, "cpw": 1.0, "class_power": 1.0,
        "flvl": 100, "req_fxp": 0, "max_fxp": 100, "mfl": 100,
    }


# Default squad expanded to 5 members
DEFAULT_TEAM = [
    "optimusprime_cin_tf",
    "optimusprimal_bw_mp32",
    "megatron_gs_leader2015",
    "megatronus_gs_kabam",
    "necrotronus_gs_kabam",
]

# 6 distinct sentinels for the 6 enemy nodes (all distinct from DEFAULT_TEAM)
ENCOUNTER_SENTINELS = [
    "barricade_cin_dotm",
    "bonecrusher_cin_rotf",
    "drift_cin_aoe",
    "hound_cin_tlk",
    "ironhide_cin_rotf",
    "galvatron_gs_voyager2016",  # Final boss sentinel
]

# STORY 1.1.1 7x7 board with 6 enemy encounters (5 patrols + 1 final boss)
QUEST_DIM = 7
QUEST_PATH_COL = 1
# row on the walkable column -> (entity/blueprint key, is_final_boss, tile label)
QUEST_ENCOUNTERS = {
    1: (ENCOUNTER_SENTINELS[0], False, "Encounter 1"),
    2: (ENCOUNTER_SENTINELS[1], False, "Encounter 2"),
    3: (ENCOUNTER_SENTINELS[2], False, "Encounter 3"),
    4: (ENCOUNTER_SENTINELS[3], False, "Encounter 4"),
    5: (ENCOUNTER_SENTINELS[4], False, "Encounter 5"),
    6: (ENCOUNTER_SENTINELS[5], True, "Boss"),
}

# ---------------------------------------------------------------------------
# CHALLENGE 1.1.2: Six Paths of Cybertron (六道试炼)
# 33x33 wheel map with 6 radial paths (60 deg apart) connecting to an outer ring.
# ---------------------------------------------------------------------------
CHALLENGE_DIM = 33
CHALLENGE_CENTER = (16, 16)
CHALLENGE_R = 14

_CHALLENGE_SPOKE_ANGLES = [0, math.pi/3, 2*math.pi/3, math.pi, 4*math.pi/3, 5*math.pi/3]

_CHALLENGE_SPOKE_ENEMIES = [
    # 0: Brawler (East, 0 deg) - 13 bots
    [
        "sharkticon_gs_brawler",
        "sunstreaker_gs_deluxe2008",
        "ironhide_gs_kabam",
        "hotlink_gs_leader2015",
        "thundercracker_gs_leader2015",
        "grindor_cin_rotf",
        "tantrum_gs_kabam",
        "bugbite_gs_kabam",
        "optimusprime_cin_tf",
        "optimusprimal_bw_mp32",
        "optimusprime_sg_voyager2015",
        "motormaster_gs_voyager2015",
        "wildrider_gs_deluxe2016",
        "grimlock_gs_mp08",
    ],
    # 1: Scout (NE, 60 deg) - 11 bots
    [
        "sharkticon_gs_scout",
        "barricade_cin_dotm",
        "kickback_gs_kabam",
        "slipstream_gs",
        "thrust_gs_deluxe2008",
        "prowl_gs_deluxe2016",
        "jazz_gs_twm05",
        "sideswipe_gs",
        "breakdown_gs",
        "bumblebee_gs_kabam",
        "windblade_gs",
        "cheetor_bw_transmetal",
        "nautica_gs",
    ],
    # 2: Warrior (NW, 120 deg) - 12 bots
    [
        "sharkticon_gs_warrior",
        "bonecrusher_cin_rotf",
        "dirge_gs_deluxe2008",
        "sunstorm_gs_leader2015",
        "hotrod_cin_tlk",
        "hound_cin_tlk",
        "chromia_gs_kabam",
        "arcee_gs_deluxe2014",
        "necrotronus_gs_kabam",
        "scorponok_bw_kabam",
        "bludgeon_gs_rd20",
        "drift_cin_aoe",
        "dragstrip_gs_deluxe2016",
        "sideswipe_cin_rotf",
    ],
    # 3: Tactician (West, 180 deg) - 13 bots
    [
        "sharkticon_gs_tactician",
        "dinobot_bw_kabam",
        "cyclonus_gs_uw06",
        "ionstorm_gs_leader2015",
        "bumblebee_cin_dotm",
        "ultramagnus_gs_leader",
        "rodimusprime_gs_mp09",
        "starsaber_gs_leader2014",
        "elita_one_gs",
        "nemesisprime_gs_voyager2015",
        "megatron_gs_leader2015",
        "soundblaster_gs_mp13b",
        "fte_stars_gs_t3",
        "fte_optimus_gs_t3",
    ],
    # 4: Tech (SW, 240 deg) - 12 bots
    [
        "sharkticon_gs_tech",
        "acidstorm_gs_leader2015",
        "bitstream_gs_leader2015",
        "wheeljack_gs_mp20",
        "ratchet_gs_kabam",
        "rhinox_gs_voyager2014",
        "mirage_gs_deluxe2016",
        "solus_gs",
        "jetfire_gs_leader2014",
        "lifeline_gs_deluxe2014",
        "blaster_gs_leader2016",
        "skywarp_gs_leader2015",
        "soundwave_gs",
        "shockwave_gs",
        "swoop_gs_deluxe2008",
    ],
    # 5: Demolition (SE, 300 deg) - 12 bots
    [
        "sharkticon_gs_demolition",
        "ramjet_gs_deluxe2008",
        "mixmaster_cin_rotf",
        "cliffjumper_gs_kabam",
        "ironhide_cin_rotf",
        "deadend_gs_deluxe2015",
        "waspinator_gs_deluxe",
        "ultramagnus_sg_leader",
        "megatronus_gs_kabam",
        "novastorm_gs_leader2015",
        "megatron_cin_rotf",
        "galvatron_gs_voyager2016",
        "novastar_gs",
        "toxitron_gs",
    ],
]


def _get_spoke_ray(cx, cy, angle, num_steps):
    dx, dy = math.cos(angle), math.sin(angle)
    path = [(cx, cy)]
    for _ in range(num_steps):
        px, py = path[-1]
        best_cand = None
        best_dist = 1e9
        for dpx in (-1, 0, 1):
            for dpy in (-1, 0, 1):
                if dpx == 0 and dpy == 0:
                    continue
                nx, ny = px + dpx, py + dpy
                if (nx, ny) in path:
                    continue
                t = (nx - cx) * dx + (ny - cy) * dy
                if t <= 0:
                    continue
                perp_d = abs((nx - cx) * dy - (ny - cy) * dx)
                cost = perp_d + abs(t - len(path)) * 0.1
                if cost < best_dist:
                    best_dist = cost
                    best_cand = (nx, ny)
        path.append(best_cand)
    return path


def _build_challenge_layout():
    cx, cy = CHALLENGE_CENTER
    spokes = []
    for s_idx, theta in enumerate(_CHALLENGE_SPOKE_ANGLES):
        n_steps = len(_CHALLENGE_SPOKE_ENEMIES[s_idx])
        spokes.append(_get_spoke_ray(cx, cy, theta, n_steps))

    ring_arcs = []
    num_arc_steps = 20
    for i in range(6):
        th1 = _CHALLENGE_SPOKE_ANGLES[i]
        th2 = _CHALLENGE_SPOKE_ANGLES[(i + 1) % 6]
        if th2 < th1:
            th2 += 2 * math.pi
        r1 = len(_CHALLENGE_SPOKE_ENEMIES[i])
        r2 = len(_CHALLENGE_SPOKE_ENEMIES[(i + 1) % 6])
        end_pt = spokes[(i + 1) % 6][-1]

        arc = [spokes[i][-1]]
        for s in range(1, num_arc_steps + 1):
            frac = s / num_arc_steps
            t = th1 + (th2 - th1) * frac
            r = r1 + (r2 - r1) * frac
            target = (round(cx + r * math.cos(t)), round(cy + r * math.sin(t)))
            while arc[-1] != target:
                px, py = arc[-1]
                sx = px + (1 if target[0] > px else (-1 if target[0] < px else 0))
                sy = py + (1 if target[1] > py else (-1 if target[1] < py else 0))
                arc.append((sx, sy))
        while arc[-1] != end_pt:
            px, py = arc[-1]
            sx = px + (1 if end_pt[0] > px else (-1 if end_pt[0] < px else 0))
            sy = py + (1 if end_pt[1] > py else (-1 if end_pt[1] < py else 0))
            arc.append((sx, sy))
        ring_arcs.append(arc)

    adjacency = {}
    def add_edge(u, v):
        adjacency.setdefault(u, set()).add(v)
        adjacency.setdefault(v, set()).add(u)

    for sp in spokes:
        for i in range(len(sp) - 1):
            add_edge(sp[i], sp[i + 1])

    for arc in ring_arcs:
        for i in range(len(arc) - 1):
            add_edge(arc[i], arc[i + 1])

    encounters = {}
    for s_idx, sp in enumerate(spokes):
        enemies = _CHALLENGE_SPOKE_ENEMIES[s_idx]
        for step_idx, coord in enumerate(sp[1:]):
            bot_id = enemies[step_idx]
            encounters[coord] = (bot_id, False, f"Trial: {bot_id}")

    walkable = sorted(adjacency.keys())
    path_data = [
        {"path": [{"x": r, "y": c} for r, c in sp]} for sp in spokes
    ] + [
        {"path": [{"x": r, "y": c} for r, c in arc]} for arc in ring_arcs
    ]

    return spokes, ring_arcs, adjacency, encounters, walkable, path_data

_CHALLENGE_CACHED = None
def _get_challenge_data():
    global _CHALLENGE_CACHED
    if _CHALLENGE_CACHED is None:
        _CHALLENGE_CACHED = _build_challenge_layout()
    return _CHALLENGE_CACHED

QUEST_OCTAGON_NODES = (
    (0, 2),  # 0: Start
    (0, 1),  # 1: North
    (1, 0),  # 2: NE
    (2, 0),  # 3: East
    (3, 1),  # 4: SE
    (3, 2),  # 5: South
    (2, 3),  # 6: SW
    (1, 3),  # 7: West
)

QUEST_PICNIC_NODES = (
    (0, 3),  # 0: Start
    (0, 2),  # 1: North
    (1, 1),  # 2: NE
    (2, 0),  # 3: NE
    (3, 0),  # 4: East
    (4, 0),  # 5: East
    (5, 1),  # 6: SE
    (6, 2),  # 7: SE
    (6, 3),  # 8: South
    (6, 4),  # 9: South
    (5, 5),  # 10: SW
    (4, 6),  # 11: SW
    (3, 6),  # 12: West
)

RAID_QID = "raid_base"

RAID_WALKABLE_NODES = (
    (25, 44),  # 0: Entrance (Start)
    (25, 42),  # 1: Node 1 (West Flank Guard - Arcee)
    (22, 39),  # 2: Node 2 (Courtyard Vanguard - Galvatron)
    (28, 39),  # 3: Node 3 (Commander's Stronghold - Shockwave)
    (25, 36),  # 4: Node 4 (变5威 - Megatron ROTF)
    (22, 33),  # 5: Node 5 (West Bastion - Megatronus)
    (28, 33),  # 6: Node 6 (East Bastion - Soundwave)
    (25, 30),  # 7: Node 7 (Apex Bastion - Megatron Leader, Final Boss)
)

RAID_EDGES = [
    ((25, 44), (25, 42)),  # Entrance -> Node 1
    ((25, 42), (22, 39)),  # Node 1 -> Node 2 (Left)
    ((25, 42), (28, 39)),  # Node 1 -> Node 3 (Right)
    ((22, 39), (25, 36)),  # Node 2 -> Node 4
    ((28, 39), (25, 36)),  # Node 3 -> Node 4
    ((25, 36), (22, 33)),  # Node 4 -> Node 5 (Left)
    ((25, 36), (28, 33)),  # Node 4 -> Node 6 (Right)
    ((22, 33), (25, 30)),  # Node 5 -> Node 7
    ((28, 33), (25, 30)),  # Node 6 -> Node 7
]

RAID_STEP_MAP = {
    ((25, 44), 0, -1): (25, 42),   # North -> Node 1
    ((25, 42), -1, -1): (22, 39),  # NorthWest -> Node 2
    ((25, 42), 1, -1): (28, 39),   # NorthEast -> Node 3
    ((22, 39), 1, -1): (25, 36),   # NorthEast -> Node 4
    ((28, 39), -1, -1): (25, 36),  # NorthWest -> Node 4
    ((25, 36), -1, -1): (22, 33),  # NorthWest -> Node 5
    ((25, 36), 1, -1): (28, 33),   # NorthEast -> Node 6
    ((22, 33), 1, -1): (25, 30),   # NorthEast -> Node 7
    ((28, 33), -1, -1): (25, 30),  # NorthWest -> Node 7
}

RAID_INTERMEDIATE_NODES = (
    (25, 43),  # (25, 44) -> (25, 42)
    (24, 41),  # (25, 42) -> (22, 39)
    (26, 41),  # (25, 42) -> (28, 39)
    (23, 38),  # (22, 39) -> (25, 36)
    (27, 38),  # (28, 39) -> (25, 36)
    (24, 35),  # (25, 36) -> (22, 33)
    (26, 35),  # (25, 36) -> (28, 33)
    (23, 32),  # (22, 33) -> (25, 30)
    (27, 32),  # (28, 33) -> (25, 30)
)

def raid_step_target(start, offx, offy):
    if offx == 0 and offy == 0:
        return start
    return RAID_STEP_MAP.get((tuple(start), int(offx), int(offy)), start)


RAID_SLOT_DEFS = {
    (25, 30): ("%RB0%", "%RT0%"),  # Slot 0: 巅峰王座 (Final Boss)
    (22, 33): ("%RB1%", "%RT1%"),  # Slot 1: 西侧内圈守将
    (28, 33): ("%RB2%", "%RT2%"),  # Slot 2: 东侧内圈守将
    (25, 36): ("%RB3%", "%RT3%"),  # Slot 3: 中枢守将
    (22, 39): ("%RB4%", "%RT4%"),  # Slot 4: 西侧外圈守将
    (28, 39): ("%RB5%", "%RT5%"),  # Slot 5: 东侧外圈守将
    (25, 42): ("%RB6%", "%RT6%"),  # Slot 6: 基地大门前哨守将
}

RAID_RELIC_DEFS = {
    (20, 33): ("%RR0%", "%RM0%"),  # 圣物台 0
    (20, 39): ("%RR1%", "%RM1%"),  # 圣物台 1
    (30, 33): ("%RR2%", "%RM2%"),  # 圣物台 2
    (30, 39): ("%RR3%", "%RM3%"),  # 圣物台 3
}

RAID_BASE_ENCOUNTERS = {
    (25, 42): ("%RB6%", False, "1号哨戒位 (Guard)"),
    (22, 39): ("%RB4%", False, "2号外院先锋 (Vanguard)"),
    (28, 39): ("%RB5%", False, "3号战术堡垒 (Bastion)"),
    (25, 36): ("%RB3%", False, "4号中枢重镇 (Central Keep)"),
    (22, 33): ("%RB1%", False, "5号内圈守卫 (Inner Guard)"),
    (28, 33): ("%RB2%", False, "6号内圈壁垒 (Inner Bulwark)"),
    (25, 30): ("%RB0%", True,  "7号巅峰王座 (Apex Throne)"),
}

def quest_walkable_tiles(qid="1.1.1"):
    if qid == "raid_base":
        return RAID_WALKABLE_NODES
    if qid == "1.1.2":
        _, _, _, _, walkable, _ = _get_challenge_data()
        return tuple(walkable)
    if qid == "1.1.7":
        return QUEST_PICNIC_NODES
    count = 5 if qid == "1.1.5" else (6 if qid in ("1.1.3", "1.1.4", "1.1.6") else 7)
    return QUEST_OCTAGON_NODES[:count]

def quest_start(qid="1.1.1"):
    if qid == "raid_base":
        return (25, 44)
    if qid == "1.1.2":
        return CHALLENGE_CENTER
    return quest_walkable_tiles(qid)[0]

def quest_boss_tiles(qid="1.1.1"):
    """Return list of (x, y) coordinates for final boss encounters in a quest."""
    if qid == "raid_base":
        return [(25, 30)]
    if qid == "1.1.2":
        spokes, _, _, _, _, _ = _get_challenge_data()
        return [sp[-1] for sp in spokes]
    walkable = quest_walkable_tiles(qid)
    return [walkable[-1]] if walkable else []

def is_quest_walkable(qid, pos):
    if qid == "raid_base":
        return pos in RAID_WALKABLE_NODES
    if qid == "1.1.2":
        _, _, _, _, walkable, _ = _get_challenge_data()
        return pos in walkable
    return pos in quest_walkable_tiles(qid)

def is_quest_legal_move(qid, from_pos, to_pos):
    if qid == "raid_base":
        return (from_pos, to_pos) in RAID_EDGES or (from_pos == to_pos)
    if qid == "1.1.2":
        _, _, adjacency, _, _, _ = _get_challenge_data()
        return to_pos in adjacency.get(from_pos, set())
    tiles = quest_walkable_tiles(qid)
    if from_pos not in tiles or to_pos not in tiles:
        return False
    return abs(tiles.index(from_pos) - tiles.index(to_pos)) == 1



# Live verification showed that changing only quest-begin updates its progression while the
# board marker and prefight selector retain the active-team data folded from user-data updates.
# Keep every team-producing response on one validated squad: an unknown bid otherwise becomes
# an unresolvable hero there and leaves the board marker blank.
def resolve_team(team=None):
    """Normalize an optional client squad, preserving DEFAULT_TEAM as the safe fallback."""
    try:
        bids = list(team) if team else list(DEFAULT_TEAM)
    except TypeError:
        bids = list(DEFAULT_TEAM)
    if not bids or any(not isinstance(bid, str) or bid not in ROSTER for bid in bids):
        return list(DEFAULT_TEAM)
    return bids

# --- Story-fight ARENA -------------------------------------------------------
# QuestBoss `mapOverride`@0x88 and `todIndex`@0x90 select the 3D fight arena. The
# client carries them through QuestBoss -> Quests.OnFight(sceneName, timeOfDay) ->
# FightFlow.sceneName@0x40 / FightFlow.timeOfDay@0x48 ->
# FightData.SceneName@0x20 / FightData.TimeOfDay@0x14 ->
# BattleArbiter.SceneName@0xA8 / BattleArbiter.TimeOfDayName@0xB8. The final
# time-of-day prefab name is `<level>_timeofday_<idx>_<lightmaptype>`, assembled by
# EBTimeOfDayManager.GetMergedTimeOfDayName (dump.cs:374351).
#
# An empty mapOverride means no arena is assigned, so the client falls back to karnak. Live
# verification showed that karnak's ground terrain renders black in this offline build, so it
# must remain selectable but cannot be the default. chicago was verified live to render its
# ground and street completely, which is why it is the default below. TFTF_ARENA_LEVEL and
# TFTF_ARENA_TOD make on-device sweeps of the other shipped levels cheap. This inventory was
# measured from the shipped per-pack toc.txt files. primordial, ruinedcity, and aoe are
# deliberately excluded because none ships its `<name>_merged` geometry prefab. These names
# are only asset IDs already inside the user's APK: no game asset is vendored, copied, or
# committed here (see COMPLIANCE.md's copyright-compliance rule).
ARENA_LEVELS = {
    "chicago":  (0, 1, 2),
    "hongkong": (0, 1, 2),
    "karnak":   (0, 1, 2),
    "mine":     (0, 1, 2),
    "rust":     (0, 1, 2),
}

ARENA_LEVEL = os.environ.get("TFTF_ARENA_LEVEL", "chicago")
ARENA_TOD_INDEX = int(os.environ.get("TFTF_ARENA_TOD", "0"))

if ARENA_LEVEL not in ARENA_LEVELS:
    raise ValueError(
        "Invalid TFTF_ARENA_LEVEL %r; valid levels: %s"
        % (ARENA_LEVEL, ", ".join(ARENA_LEVELS))
    )
if ARENA_TOD_INDEX not in ARENA_LEVELS[ARENA_LEVEL]:
    raise ValueError(
        "Invalid TFTF_ARENA_TOD %r for level %r; valid indices: %s"
        % (ARENA_TOD_INDEX, ARENA_LEVEL, ARENA_LEVELS[ARENA_LEVEL])
    )


def build_saved_team(team_id="0", heroes=None):
    bids = resolve_team(heroes)
    hero_dicts = [build_hero_entry(b) for b in bids]
    return {
        "sid": team_id,
        "heroes": hero_dicts,
    }


# A BCGUserActiveTeam for the getUserData `updates.activeTeams` array. QuestFlow.CalculateFlowState
# gates the STORY quest-begin -> mission-board transition on GetActiveTeam(id) @0xC1FFDC returning
# non-null; id is the ActiveQuest's team id, format "<qid>-<teamID>" (e.g. "1.1.1-0"). That looks up
# BCGUserData.activeTeams (BCGUserActiveTeamDict @0x30), keyed by BCGUserActiveTeam.ActivityID (@0x10,
# the first Dot.String the ctor @0xA610F0 reads; confirmed as the dict fold-key in
# BCGManagerBase.HandleUserDataUpdates @0x1696F14). With an empty activeTeams the lookup returned null
# and CalculateFlowState stayed at BeginQuest(1) forever (the ~14/sec quest-begin retry loop / blank
# board). Providing this entry advanced the flow all the way to LoadGameBoard (state 4). The wire
# key names below were confirmed live via the ==ATCTOR== ctor bracket + FDS2 Dot.String log:
#   aid -> ActivityID (the dict key; must equal "<qid>-<teamID>"), type -> Type, modes -> Modes,
#   expire -> EstimatedExpire, heroes -> TeamHeroes. Unlike BCGUserSavedTeam, the active-team
# ctor reads `heroes` with Dot.Object and enumerates the dictionary values before constructing
# each BCGHeroDetails. Sending an array makes Dot.Object fall back to an empty dictionary, which
# leaves TeamData with no lead character and prevents QuestPlayerController from loading an actor.
def build_active_team(activity_id="1.1.1-0", heroes=None, team_type=None):
    if heroes is not None:
        bids = [b for b in heroes if isinstance(b, str) and b in ROSTER]
    else:
        bids = resolve_team(heroes)
    hero_dicts = {b: build_hero_entry(b) for b in bids}
    if team_type is None:
        team_type = "raid" if "raid" in activity_id else "pve"
    expire = 2000000000 if team_type == "raid" else 0
    return {
        "aid": activity_id,
        "type": team_type, "modes": [team_type],
        "heroes": hero_dicts, "expire": expire,
    }


def build_mod_entry(mid, rank=1, level=1):
    """One owned-module record for getUserData `updates.heroes` (entity_type='tower')."""
    mod_dict = _load_catalog_dict("mods_catalog.json")
    mod_info = mod_dict.get(mid, {})
    star = mod_info.get("default_star", 5)
    hp0, atk0 = _STAR_BASE.get(star, _STAR_BASE[5])
    rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp0, atk0, sig_lvl=0)
    return {
        "entity_type": "tower", "bid": mid,
        "rank": rank, "level": level, "sig_lvl": 0,
        "required_xp": 0, "max_xp": 100,
        "stamina": 100, "stamina_ts": 0, "stamina_full_ts": 0, "stt": "",
        "max_hp": hp0, "attack": atk0,
        "rating": rating,
        "rating_attack": r_atk, "rating_hp": r_hp,
        "rating_attack_base": r_atk_base, "rating_hp_base": r_hp_base,
        "special_attacks": 0, "pvpb": {}, "exc": {},
        "mana_gain": 1.0, "mana_start": 0,
        "flvl": 0, "req_fxp": 0, "max_fxp": 0, "mfl": 0,
    }


def build_relic_entry(rid, rank=1, level=1):
    """One owned-relic record for getUserData `updates.heroes` (entity_type='relic')."""
    relic_dict = _load_catalog_dict("relics_catalog.json")
    relic_info = relic_dict.get(rid, {})
    star = relic_info.get("default_star", 5)
    hp0, atk0 = _STAR_BASE.get(star, _STAR_BASE[5])
    rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp0, atk0, sig_lvl=0)
    return {
        "entity_type": "relic", "bid": rid,
        "rank": rank, "level": level, "sig_lvl": 0,
        "required_xp": 0, "max_xp": 100,
        "stamina": 100, "stamina_ts": 0, "stamina_full_ts": 0, "stt": "",
        "max_hp": hp0, "attack": atk0,
        "rating": rating,
        "rating_attack": r_atk, "rating_hp": r_hp,
        "rating_attack_base": r_atk_base, "rating_hp_base": r_hp_base,
        "special_attacks": 0, "pvpb": {}, "exc": {},
        "mana_gain": 1.0, "mana_start": 0,
        "flvl": 0, "req_fxp": 0, "max_fxp": 0, "mfl": 0,
    }


ALL_ACTIVE_QUEST_IDS = ("1.1.1", "1.1.2", "1.1.3", "1.1.4", "1.1.5", "1.1.6", "1.1.7")


def build_user_data(team=None):
    """Full getUserData result. userData maxes + owned heroes through `updates`,
    exactly as the proven response and the README/TECHNICAL_NOTES describe."""
    heroes = [build_hero_entry(bid) for bid in OWNED]
    mods = [build_mod_entry(m["id"]) for m in _load_mods()]
    relics = [build_relic_entry(r["id"]) for r in _load_relics()]
    inv_bp = {}
    inv_max = {}
    for bp_id in build_evo_blueprints():
        if bp_id.startswith("ore_"):
            inv_bp[bp_id] = 100
            inv_max[bp_id] = 500
        elif bp_id.startswith("catalyst_"):
            inv_bp[bp_id] = 1
            inv_max[bp_id] = 500
    return {
        # teamSizeMax expanded to 5 as requested
        "userData": {"blueprintsMax": 500, "teamSizeMax": 5, "teamCountMax": 5, "BotDupedTut": {"id": "BotDupedTut", "state": 2, "completed": True, "branch": ""}, "BotDupedTutorial": {"id": "BotDupedTutorial", "state": 2, "completed": True, "branch": ""}, "ForgeBotTut": {"id": "ForgeBotTut", "state": 2, "completed": True, "branch": ""}, "ForgeBotTutorial": {"id": "ForgeBotTutorial", "state": 2, "completed": True, "branch": ""}, "ForgeModTut": {"id": "ForgeModTut", "state": 2, "completed": True, "branch": ""}, "ForgeModTutorial": {"id": "ForgeModTutorial", "state": 2, "completed": True, "branch": ""}, "RankUpTut": {"id": "RankUpTut", "state": 2, "completed": True, "branch": ""}, "RankUpTutorial": {"id": "RankUpTutorial", "state": 2, "completed": True, "branch": ""}, "UpgradeBotsScreen": {"id": "UpgradeBotsScreen", "state": 2, "completed": True, "branch": ""}, "RelicTut": {"id": "RelicTut", "state": 2, "completed": True, "branch": ""}, "RelicsTutorial": {"id": "RelicsTutorial", "state": 2, "completed": True, "branch": ""}, "MasteryPointIntro": {"id": "MasteryPointIntro", "state": 2, "completed": True, "branch": ""}, "MasteriesTutorial": {"id": "MasteriesTutorial", "state": 2, "completed": True, "branch": ""}, "MasteryPointTutorial": {"id": "MasteryPointTutorial", "state": 2, "completed": True, "branch": ""}, "ShieldTutorial": {"id": "ShieldTutorial", "state": 2, "completed": True, "branch": ""}, "AutoFightTutorial": {"id": "AutoFightTutorial", "state": 2, "completed": True, "branch": ""}, "AvoidanceTutorial": {"id": "AvoidanceTutorial", "state": 2, "completed": True, "branch": ""}, "ClassAdvantageTutorial": {"id": "ClassAdvantageTutorial", "state": 2, "completed": True, "branch": ""}, "ClassGateTutorial": {"id": "ClassGateTutorial", "state": 2, "completed": True, "branch": ""}, "LinkNodesTutorial": {"id": "LinkNodesTutorial", "state": 2, "completed": True, "branch": ""}, "RaidsTutorial": {"id": "RaidsTutorial", "state": 2, "completed": True, "branch": ""}, "RaidTutorial": {"id": "RaidTutorial", "state": 2, "completed": True, "branch": ""}, "StashTutorial": {"id": "StashTutorial", "state": 2, "completed": True, "branch": ""}, "TreasuryTutorial": {"id": "TreasuryTutorial", "state": 2, "completed": True, "branch": ""}, "SparksTutorial": {"id": "SparksTutorial", "state": 2, "completed": True, "branch": ""}, "ArenaTutorial": {"id": "ArenaTutorial", "state": 2, "completed": True, "branch": ""}, "AllianceEventsTutorial": {"id": "AllianceEventsTutorial", "state": 2, "completed": True, "branch": ""}, "DailyMissionsTutorial": {"id": "DailyMissionsTutorial", "state": 2, "completed": True, "branch": ""}, "BotPlacementTutorial": {"id": "BotPlacementTutorial", "state": 2, "completed": True, "branch": ""}},
        "updates": {"heroes": heroes + mods + relics, "savedTeams": [build_saved_team(heroes=team)],
                    "activeTeams": [build_active_team(f"{qid}-0", heroes=team)
                                    for qid in ALL_ACTIVE_QUEST_IDS],
                    "inventory": {"bp": inv_bp, "max": inv_max},
                    "inventory.bp": inv_bp,
                    "inventory.max": inv_max},
        "deletes": {},
    }


_QUEST_NAMES = {
    "1.1.1": {
        "zh": "宿命降临",
        "en": "Arrival",
    },
    "1.1.2": {
        "zh": "六道轮回",
        "en": "Karma Six",
    },
    "1.1.3": {
        "zh": "飞天虎",
        "en": "Menasor",
    },
    "1.1.4": {
        "zh": "盖世擎天柱",
        "en": "Supreme Optimus Prime",
    },
    "1.1.5": {
        "zh": "模块之战",
        "en": "Matrix War",
    },
    "1.1.6": {
        "zh": "巾帼之力",
        "en": "Power of Fembots",
    },
    "1.1.7": {
        "zh": "野餐",
        "en": "Starscream's Picnic",
    },
    # "1.1.8": {
    #     "zh": "镜像世界",
    #     "en": "Shattered Glass",
    # },
}

_QUEST_DESCRIPTIONS = {
    "1.1.1": {
        "zh": "宿命的初战。",
        "en": "The first battle.",
    },
    "1.1.2": {
        "zh": "高难轮盘挑战：全职业六芒星轮盘战，敌人血量统一10倍！",
        "en": "High-difficulty wheel challenge: 6-class hexagram wheel battle with 10x enemy HP!",
    },
    "1.1.3": {
        "zh": "组合金刚飞天虎特殊挑战。",
        "en": "Combiner Menasor special challenge.",
    },
    "1.1.4": {
        "zh": "盖世擎天柱特殊挑战。",
        "en": "Supreme Optimus Prime special challenge.",
    },
    "1.1.5": {
        "zh": "争夺领导模块的巅峰之战。",
        "en": "The battle for the Matrix of Leadership.",
    },
    "1.1.6": {
        "zh": "巾帼不让须眉的女子军团挑战。",
        "en": "Power of the female Autobots and Decepticons.",
    },
    "1.1.7": {
        "zh": "霸天虎寻光者军团正在聚会！警告：只有远程攻击能对其造成伤害！",
        "en": "The Decepticon Seekers are having a picnic! Warning: Only ranged attacks can inflict damage!",
    },
    "1.1.8": {
        "zh": "善恶颠倒的镜像宇宙之战。",
        "en": "Battle in the inverted Shattered Glass universe.",
    },
}


def quest_name(qid, lang="zh"):
    """Human-readable quest name for a mission id. Supports 'en' and 'zh'."""
    names = _QUEST_NAMES.get(qid, {})
    if lang in names:
        return names[lang]
    return names.get("zh") or names.get("en") or qid


def quest_description(qid, lang="zh"):
    """Human-readable quest description for a mission id. Supports 'en' and 'zh'."""
    descs = _QUEST_DESCRIPTIONS.get(qid, {})
    if lang in descs:
        return descs[lang]
    return descs.get("zh") or descs.get("en") or ""


def build_quest_summary(mission_id="1.1.1", set_id="story_act1", lang="zh"):
    """The detailed mission Summary (result["data"] of quest-detail; also ActiveQuest.data
    in quest-begin). Fields mirror the quest-list availableQuests entry plus detail-only
    battle/map data, discovered empirically from the client's FDS2 field-name log."""
    if mission_id == RAID_QID:
        return build_raid_summary()
    parts = mission_id.split(".")
    act = int(parts[0]) if len(parts) > 0 and parts[0].isdigit() else 1
    chapter = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
    mission = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
    fname = quest_name(mission_id, lang=lang)
    desc = quest_description(mission_id, lang=lang)
    name_en = quest_name(mission_id, lang="en")
    name_zh = quest_name(mission_id, lang="zh")
    desc_en = quest_description(mission_id, lang="en")
    desc_zh = quest_description(mission_id, lang="zh")
    diff = "hard" if mission_id != "1.1.1" else "normal"
    min_xp = 10 if mission_id != "1.1.1" else 1
    max_xp = 20 if mission_id != "1.1.1" else 2
    terrain = quest_board_terrain(mission_id)
    summary = {
        "id": mission_id, "setId": set_id, "hash": "h1",
        "act": act, "chapter": chapter, "mission": mission,
        "missionIndex": mission, "index": mission,
        "friendlyName": fname,
        "name_en": name_en, "name_zh": name_zh,
        "description": desc,
        "description_en": desc_en, "description_zh": desc_zh,
        "category": "story", "difficulty": diff,
        "energyPerTile": 1, "minXpPerTile": min_xp, "maxXpPerTile": max_xp,
        "minHealthPerTile": 100, "maxHealthPerTile": 100,
        "image": "", "theme": terrain["theme"], "todIndex": terrain["todIndex"],
        "isLeisure": mission_id not in ("1.1.3", "1.1.4", "1.1.5", "1.1.6", "1.1.7"),
    }
    if mission_id in ("1.1.3", "1.1.4", "1.1.5", "1.1.6"):
        summary["teamSettings"] = {
            "v": 1,
            "minTeamSize": 1,
            "maxTeamSize": 1,
            "teamSizeMin": 1,
            "teamSizeMax": 1,
            "presetTeam": False,
        }
        summary["minTeamSize"] = 1
        summary["maxTeamSize"] = 1
        summary["teamSizeMin"] = 1
        summary["teamSizeMax"] = 1
        if mission_id == "1.1.5":
            summary["restrictions"] = [
                {"type": "blueprint", "allowed": ["rodimusprime_gs_mp09"]}
            ]
    elif mission_id == "1.1.7":
        summary["teamSettings"] = {
            "v": 1,
            "minTeamSize": 1,
            "maxTeamSize": 5,
            "teamSizeMin": 1,
            "teamSizeMax": 5,
            "presetTeam": False,
        }
        summary["minTeamSize"] = 1
        summary["maxTeamSize"] = 5
        summary["teamSizeMin"] = 1
        summary["teamSizeMax"] = 5
    return summary


def build_quest_detail(mission_id="1.1.1", set_id="story_act1", lang="zh"):
    """POST /quests/quest-detail/<mission_id> reply. QuestDB.AddQuestDetails (0x12E4110)
    reads result["data"] as the detailed mission Summary (via Summary.Deserialize, the
    FDS2 reader), then Legacy.QuestSet.AddQuestDetails (0x103A0E4) reads result["progression"]
    and a second maps object (literal @0x2c2b590, key name being confirmed live). Empty
    progression/maps for now -- the structure is being discovered empirically."""
    if mission_id == RAID_QID:
        return {
            "data": build_raid_summary(),
            "map": build_raid_map(),
            "progression": {},
        }
    result = {
        "data": build_quest_summary(mission_id, set_id, lang=lang),
        "progression": {},
    }
    if mission_id == "1.1.5":
        result["updates"] = {
            "activeTeams": [
                build_active_team("1.1.5-0", heroes=[])
            ]
        }
    return result


def build_quest_list(lang="zh"):
    """Build quest-list response structure for available quests."""
    all_qids = ("1.1.1", "1.1.2", "1.1.3", "1.1.4", "1.1.5", "1.1.6", "1.1.7", "1.1.8")
    quests = []
    for qid in all_qids:
        parts = qid.split(".")
        act = int(parts[0]) if len(parts) > 0 and parts[0].isdigit() else 1
        chapter = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
        mission = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
        fname = quest_name(qid, lang=lang)
        desc = quest_description(qid, lang=lang)
        diff = "hard" if qid != "1.1.1" else "normal"
        min_xp = 10 if qid != "1.1.1" else 1
        max_xp = 20 if qid != "1.1.1" else 2
        terrain = quest_board_terrain(qid)
        theme = terrain["theme"]
        tod_index = terrain["todIndex"]
        qimage = {
            "1.1.2": "questboard/poster_karmasix",
            "1.1.3": "questboard/poster_menasor",
            "1.1.4": "questboard/poster_supreme_optimus",
            "1.1.5": "portraits/portrait_matrix_war_small",
            "1.1.6": "questboard/poster_special_act",
            "1.1.7": "portraits/portrait_picnic_small",
        }.get(qid, "")
        q_dict = {
            "id": qid,
            "act": act, "chapter": chapter, "mission": mission,
            "missionIndex": mission, "index": mission,
            "friendlyName": fname,
            "name_en": quest_name(qid, lang="en"),
            "name_zh": quest_name(qid, lang="zh"),
            "description": desc,
            "description_en": quest_description(qid, lang="en"),
            "description_zh": quest_description(qid, lang="zh"),
            "category": "story", "difficulty": diff,
            "energyPerTile": 1, "minXpPerTile": min_xp, "maxXpPerTile": max_xp,
            "minHealthPerTile": 100, "maxHealthPerTile": 100,
            "image": qimage, "theme": theme, "todIndex": tod_index,
            "isLeisure": qid not in ("1.1.3", "1.1.4", "1.1.5", "1.1.6", "1.1.7"),
        }
        if qid in ("1.1.3", "1.1.4", "1.1.5", "1.1.6"):
            q_dict["teamSettings"] = {
                "v": 1,
                "minTeamSize": 1,
                "maxTeamSize": 1,
                "teamSizeMin": 1,
                "teamSizeMax": 1,
                "presetTeam": False,
            }
            q_dict["minTeamSize"] = 1
            q_dict["maxTeamSize"] = 1
            q_dict["teamSizeMin"] = 1
            q_dict["teamSizeMax"] = 1
            if qid == "1.1.5":
                q_dict["restrictions"] = [
                    {"type": "blueprint", "allowed": ["rodimusprime_gs_mp09"]}
                ]
        elif qid == "1.1.7":
            q_dict["teamSettings"] = {
                "v": 1,
                "minTeamSize": 1,
                "maxTeamSize": 5,
                "teamSizeMin": 1,
                "teamSizeMax": 5,
                "presetTeam": False,
            }
            q_dict["minTeamSize"] = 1
            q_dict["maxTeamSize"] = 5
            q_dict["teamSizeMin"] = 1
            q_dict["teamSizeMax"] = 5
        quests.append(q_dict)
    story_set = {
        "hash": "h1", "setId": "story_act1", "setName": "ACT 1", "expiry": 0, "timeLimit": 0, "timeLimitGrace": 0,
        "showUI": True, "group": "story", "difficulty": "normal", "difficulty_label": "NORMAL",
        "minLevel": 0, "recommendMinLevel": 0, "cdn": "", "use_ui_color": False, "hasProgression": True,
        "category": "Story", "tags": [],
        "actCount": 1, "chapterCount": [1, 1],
        "acts": [{"name": "ACT 1", "index": 0}, {"name": "ACT 1", "index": 1}],
        "chapters": [{"name": "Chapter 1", "index": 0, "actIndex": 0}, {"name": "Chapter 1", "index": 1, "actIndex": 1}],
        "availableQuests": [q for q in quests if q["id"] == "1.1.1"],
    }

    # Special Missions: 包含 6 个任务
    special_qids = ("1.1.2", "1.1.3", "1.1.4", "1.1.5", "1.1.6", "1.1.7")
    # 备用任务（暂时安全注释停用）：
    # special_qids_extra = ("1.1.8",)
    special_quests = []
    for idx, qid in enumerate(special_qids, start=1):
        q = next(item for item in quests if item["id"] == qid)
        special_quests.append({
            **q,
            "act": 1,
            "chapter": 1,
            "mission": idx,
            "missionIndex": idx,
            "index": idx,
        })

    special_set_name = "重生" if lang == "zh" else "Revived"
    act1_name = "塞伯坦挑战" if lang == "zh" else "Cybertron's Challenge"
    special_set = {
        "hash": "h_special_karmasix", "setId": "special_karmasix",
        "setName": special_set_name,
        "friendlyName": special_set_name,
        "name_zh": "重生",
        "name_en": "Revived",
        "expiry": 0, "timeLimit": 0, "timeLimitGrace": 0,
        "showUI": True, "group": "event", "difficulty": "hard", "difficulty_label": "CHALLENGE",
        "minLevel": 0, "recommendMinLevel": 0, "cdn": "", "use_ui_color": False, "hasProgression": False,
        "category": "Event", "tags": [],
        "actCount": 1, "chapterCount": [1, 1],
        "acts": [
            {"name": act1_name, "friendlyName": act1_name, "index": 0, "image": "questboard/poster_special_act"},
            {"name": act1_name, "friendlyName": act1_name, "index": 1, "image": "questboard/poster_special_act"}
        ],
        "chapters": [
            {"name": "Chapter 1", "friendlyName": act1_name, "index": 0, "actIndex": 0, "image": "questboard/poster_karmasix"},
            {"name": "Chapter 1", "friendlyName": act1_name, "index": 1, "actIndex": 1, "image": "questboard/poster_karmasix"}
        ],
        "availableQuests": special_quests,
    }

    return [story_set, special_set]


def build_challenge_map(qid="1.1.2"):
    dim = CHALLENGE_DIM
    spokes, ring_arcs, adj, encounters, walkable, path_data = _get_challenge_data()
    grid = []
    for r in range(dim):
        row = []
        for c in range(dim):
            pt = (r, c)
            if pt == CHALLENGE_CENTER:
                neighbors = [{"x": nr, "y": nc} for nr, nc in sorted(adj.get(pt, []))]
                row.append({
                    "start": True, "walkable": True, "hidden": False,
                    "lab": "六道核心 (Nexus Core)",
                    "links": neighbors, "visibleLinks": neighbors,
                })
            elif pt in encounters:
                key, is_final_boss, label = encounters[pt]
                arena = encounter_arena_for(qid, r * dim + c)
                neighbors = [{"x": nr, "y": nc} for nr, nc in sorted(adj.get(pt, []))]
                row.append({
                    "final": is_final_boss, "walkable": True, "hidden": False,
                    "lab": label, "links": neighbors, "visibleLinks": neighbors,
                    "boss": key,
                    "entities": {
                        key: build_quest_enemy(map_override=arena["theme"], tod_index=arena["todIndex"], key=key, is_final_boss=is_final_boss, rank=5, level=50, sig_lvl=100),
                    },
                })
            elif pt in adj:
                neighbors = [{"x": nr, "y": nc} for nr, nc in sorted(adj.get(pt, []))]
                row.append({
                    "walkable": True, "hidden": False,
                    "lab": "轮盘通道 (Nexus Ring)",
                    "links": neighbors, "visibleLinks": neighbors,
                })
            else:
                row.append({"walkable": False, "hidden": True})
        grid.append(row)

    return {
        "hash": "qm_%s" % qid, "v": 1, "mapHash": "qm_%s" % qid,
        "gridDimension": dim,
        "grid": grid,
        "walkableCount": len(walkable),
        "visibleWalkableCount": len(walkable),
        "pathData": path_data,
        "overrideZoom": 0,
    }


MENASOR_ENCOUNTERS = {
    1: ("dragstrip_gs_deluxe2016", False, "飞虎队·抢劫 (Dragstrip)"),
    2: ("breakdown_gs", False, "飞虎队·打击 (Breakdown)"),
    3: ("wildrider_gs_deluxe2016", False, "飞虎队·莽撞 (Wildrider)"),
    4: ("deadend_gs_deluxe2015", False, "飞虎队·封锁 (Dead End)"),
    5: ("motormaster_gs_voyager2015", True, "飞虎队首领·汽车大师 (Motormaster)"),
}

SUPREME_OPTIMUS_ENCOUNTERS = {
    1: ("mirage_gs_deluxe2016", False, "合体成员·幻影 (Mirage)"),
    2: ("ironhide_gs_kabam", False, "合体成员·铁皮 (Ironhide)"),
    3: ("sunstreaker_gs_deluxe2008", False, "合体成员·飞毛腿 (Sunstreaker)"),
    4: ("prowl_gs_deluxe2016", False, "合体成员·警车 (Prowl)"),
    5: ("fte_optimus_gs_t3", True, "合体核心·G1擎天柱 (Optimus Prime)"),
}

MATRIX_WAR_ENCOUNTERS = {
    1: ("fte_optimus_gs_t3", False, "领袖之魂·G1擎天柱 (Optimus Prime)"),
    2: ("optimusprime_cin_tf", False, "怒火狂澜·电影擎天柱 (Optimus Prime MV1)"),
    3: ("nemesisprime_gs_voyager2015", False, "黑暗倒影·暗天陨 (Nemesis Prime)"),
    4: ("optimusprime_sg_voyager2015", True, "善恶逆乱·倾天柱 (SG Optimus Prime)"),
}

FEMBOTS_ENCOUNTERS = {
    1: ("arcee_gs_deluxe2014", False, "巾帼先锋·阿尔茜 (Arcee)"),
    2: ("windblade_gs", False, "剑舞狂岚·风刃 (Windblade)"),
    3: ("chromia_gs_kabam", False, "铁血勇将·克劳莉娅 (Chromia)"),
    4: ("slipstream_gs", False, "暗影寻猎·滑流 (Slipstream)"),
    5: ("lifeline_gs_deluxe2014", True, "生命之赐·回春手 (Lifeline)"),
}

SEEKER_PICNIC_ENCOUNTERS = {
    1: ("thrust_gs_deluxe2008", False, "尖头三角·冲锋 (Thrust)"),
    2: ("ramjet_gs_deluxe2008", False, "尖头三角·喷气机 (Ramjet)"),
    3: ("dirge_gs_deluxe2008", False, "尖头三角·挽歌 (Dirge)"),
    4: ("acidstorm_gs_leader2015", False, "雨栈小队·硫酸雨 (Acid Storm)"),
    5: ("ionstorm_gs_leader2015", False, "雨栈小队·离子风暴 (Ion Storm)"),
    6: ("novastorm_gs_leader2015", False, "雨栈小队·新星风暴 (Nova Storm)"),
    7: ("hotlink_gs_leader2015", False, "紫火先锋·热火 (Hotlink)"),
    8: ("bitstream_gs_leader2015", False, "数据狂流·比特流 (Bitstream)"),
    9: ("sunstorm_gs_leader2015", False, "炽阳烈焰·太阳风 (Sunstorm)"),
    10: ("thundercracker_gs_leader2015", False, "音爆轰鸣·惊天雷 (Thundercracker)"),
    11: ("skywarp_gs_leader2015", False, "瞬移暗杀·闹翻天 (Skywarp)"),
    12: ("fte_stars_gs_t3", True, "空战军团长·红蜘蛛 (Starscream)"),
}


def _build_combiner_linear_map(qid, encounters, start_label="起点 (Start)", dim=6):
    tiles = quest_walkable_tiles(qid)
    tile_to_idx = {pos: i for i, pos in enumerate(tiles)}
    num_tiles = len(tiles)

    grid = []
    for row in range(dim):
        r = []
        for col in range(dim):
            pos = (row, col)
            if pos in tile_to_idx:
                idx = tile_to_idx[pos]
                lk = []
                if idx > 0:
                    prev_p = tiles[idx - 1]
                    lk.append({"x": prev_p[0], "y": prev_p[1]})
                if idx < num_tiles - 1:
                    next_p = tiles[idx + 1]
                    lk.append({"x": next_p[0], "y": next_p[1]})

                if idx == 0:
                    r.append({
                        "start": True, "walkable": True, "hidden": False,
                        "lab": start_label, "links": lk, "visibleLinks": lk,
                    })
                elif idx in encounters:
                    key, is_final_boss, label = encounters[idx]
                    arena = encounter_arena_for(qid, idx)
                    rank = 5
                    level = 50
                    sig_lvl = 100
                    r.append({
                        "final": is_final_boss, "walkable": True, "hidden": False,
                        "lab": label, "links": lk, "visibleLinks": lk,
                        "boss": key,
                        "entities": {
                            key: build_quest_enemy(map_override=arena["theme"], tod_index=arena["todIndex"], key=key, is_final_boss=is_final_boss, rank=rank, level=level, sig_lvl=sig_lvl),
                        },
                    })
                else:
                    r.append({
                        "walkable": True, "hidden": False,
                        "lab": "Node %d" % idx, "links": lk, "visibleLinks": lk,
                    })
            else:
                r.append({"walkable": False, "hidden": True})
        grid.append(r)

    path_data = [{
        "path": [{"x": p[0], "y": p[1]} for p in tiles],
    }]

    return {
        "hash": "qm_%s" % qid, "v": 1, "mapHash": "qm_%s" % qid,
        "gridDimension": dim,
        "grid": grid,
        "walkableCount": num_tiles,
        "visibleWalkableCount": num_tiles,
        "pathData": path_data,
        "overrideZoom": 0,
    }


def build_menasor_map(qid="1.1.3"):
    return _build_combiner_linear_map(qid, MENASOR_ENCOUNTERS, start_label="飞虎队领地入口 (Start)")


def build_supreme_optimus_map(qid="1.1.4"):
    return _build_combiner_linear_map(qid, SUPREME_OPTIMUS_ENCOUNTERS, start_label="盖世试炼入口 (Start)")


def build_matrix_war_map(qid="1.1.5"):
    return _build_combiner_linear_map(qid, MATRIX_WAR_ENCOUNTERS, start_label="领导模块神殿入口 (Start)", dim=5)


def build_fembots_map(qid="1.1.6"):
    return _build_combiner_linear_map(qid, FEMBOTS_ENCOUNTERS, start_label="巾帼殿堂入口 (Start)", dim=6)


def build_picnic_map(qid="1.1.7"):
    return _build_combiner_linear_map(qid, SEEKER_PICNIC_ENCOUNTERS, start_label="战机停机坪 (Start)", dim=7)


def build_quest_map(qid="1.1.1"):
    if qid == RAID_QID:
        return build_raid_map()
    if qid == "1.1.2":
        return build_challenge_map(qid)
    if qid == "1.1.3":
        return build_menasor_map(qid)
    if qid == "1.1.4":
        return build_supreme_optimus_map(qid)
    if qid == "1.1.5":
        return build_matrix_war_map(qid)
    if qid == "1.1.6":
        return build_fembots_map(qid)
    if qid == "1.1.7":
        return build_picnic_map(qid)
    return _build_combiner_linear_map(qid, QUEST_ENCOUNTERS, start_label="起点 (Start)", dim=QUEST_DIM)


def build_quest_enemy(map_override=None, tod_index=None, key=None, is_final_boss=True, rank=5, level=50, sig_lvl=100):
    """An authored STORY BCGEntity in the exact QuestBoss wire schema.

    The field names were captured from the live QuestBoss.Deserialize call after the first
    entity successfully selected Quests.BCGEntity in Builder.NewEntity. In particular the
    compact keys are `characters`, `sig_lvl`, `flvl`, `aiString`, and `aiPer`; the earlier
    property-name guesses were silently ignored and produced the anonymous 8888 placeholder.
    The entity key doubles as the combat blueprint id sent to /bcg/getBaseHeroData; non-final
    encounters set isFinalBoss=False, while only the last path tile is the final boss.
    """
    map_override = ARENA_LEVEL if map_override is None else map_override
    tod_index = ARENA_TOD_INDEX if tod_index is None else tod_index
    key = (ENCOUNTER_SENTINELS[-1] if is_final_boss else ENCOUNTER_SENTINELS[0]) if key is None else key
    return {
        # The entity key doubles as the combat blueprint id. PrefightScreenData sends it
        # verbatim to /bcg/getBaseHeroData; an arbitrary encounter id therefore creates a
        # real BCGEntity but an invalid/anonymous combatant.
        "key": key,
        "entityType": "boss",
        "parentEntityType": "boss",
        "isFinalBoss": is_final_boss,
        "characters": [key],
        "rank": rank, "level": level, "sig_lvl": sig_lvl, "flvl": 0,
        "aiType": 0, "aiString": "default", "aiPer": "default",
        "mapOverride": map_override, "todIndex": tod_index,
    }


LOCAL_UID = "1000000000001"   # POST /auth/login result.user.uid (get_LocalUserId)


def build_quest_progression(qid="1.1.1", start=None, team=None):
    """The per-instance QuestProgression data (the instance dict IS the data passed to
    QuestProgression..ctor @0xCA5684). This is what puts the PLAYER (and thus the camera focus)
    on the board so the tappable nodes become visible/reachable.

    Disassembly of QuestProgression..ctor + Gameboard.SetPlayerPosition/InitializePlayer:
      - The board's local player = ActiveQuest.get_player() (@0x10A02CC) = quest.mission(the
        QuestProgression).localPlayer(@0x80). SetPlayerPosition (@0xA52804) BAILS if get_player()
        is null -> no player, no camera focus, invisible nodes.
      - QuestProgression..ctor iterates the `users` dict (key = uid string). For the entry whose
        key == get_LocalUserId() (@0x146C1B0 -> our POST/auth/login uid 1000000000001) it builds a
        Player via Player..ctor(Id, thisProgression, data) (@0xDAA80C) and stores it as
        localPlayer(@0x80). Every other key becomes a remote entry in users(@0x88). So `users` MUST
        contain a "1000000000001" entry for the local player to exist.
      - The local player's position = Player.get_position (@0xDAA948) = progression.currentPos(@0x18)
        (it reads the PROGRESSION's currentPos, not the user's), so `currentPos` here places the
        player on a tile. GetTile uses (x=row, y=col); our walkable path is the middle column
        (col=1), so start (row=0, col=1) is the entry tile.
    The user value dict fields (harvested QS vocab: name/tag/strongestHero/team/currentPos/points).
    `team` is read with Dot.Object and folded into List<QuestUserHero>; its dictionary keys are
    blueprint ids and each value supplies the quest-local health/rating record. It is not the
    BCGUserActiveTeam `heroes` dictionary: the pre-fight provider builds its selectable HeroData
    from this local QuestUserInfo team."""
    if start is None:
        start = quest_start(qid)
    sx, sy = start
    if qid == "1.1.5":
        bids = ["rodimusprime_gs_mp09"]
    elif qid == RAID_QID:
        bids = resolve_team(team)[:3]
    else:
        bids = resolve_team(team)
    quest_team = {}
    # This quest-local dictionary is what the pre-fight bot selector enumerates.
    # Truncating it silently drops chosen squad members from the mission.
    for bid in bids:
        faction, klass, star = ROSTER.get(bid, ("decepticon", "tact", 5))
        rank = max(1, star)
        level = rank * 10
        hp, atk = base_stats(bid, rank, level)
        quest_team[bid] = {
            "hp": 1.0,
            "pi": (hp + atk) // 20,
            "sig_lvl": 100,
            "stat_mods": bot_abilities(bid),
            "sig_mods": [character_profiles.get_bot_sig_mod_id(bid)] if character_profiles.get_bot_sig_mod_id(bid) else [],
        }
    user = {
        "name": "Commander", "tag": "", "strongestHero": bids[0],
        "currentPos": {"x": sx, "y": sy},
        "team": quest_team, "points": 0,
    }
    revealed_tiles = [{"x": r, "y": c} for r, c in quest_walkable_tiles(qid)]
    return {
        "version": 1,
        "currentPos": {"x": sx, "y": sy},
        "cleared": [],
        "previouslyCleared": [],
        # revealed = List<QuestTileProgressionNode>; each authored as a tile position so the path
        # tiles read as revealed (non-hidden path tiles are visible regardless, but keep it explicit).
        "revealed": revealed_tiles,
        # users keyed by uid string; the local-uid entry becomes the board player (see above).
        "users": {LOCAL_UID: user},
    }


def build_active_quest(qid="1.1.1", set_id="story_act1", team=None, lang="zh"):
    """The per-qid VALUE object in quest-begin's result["activeQuests"] dict. Disassembly of
    QuestDB.DeserializeActiveQuests (@0x12E43EC) shows: activeQuests is a Dictionary keyed by
    qid; each value is enumerated, an inner ARRAY is read via Dot.Array (the per-quest instance
    list), and ActiveQuest.ctor(idStr, thisValueDict, instanceElement, index, bgs) is called
    ONCE PER array element (@0x12E47C8). So this object must carry (a) a non-empty instance array
    under the Dot.Array key, plus (b) the quest fields ActiveQuest.ctor reads (data/map/category).
    The Dot.Array key is being harvested live (hook slot 78); until confirmed, emit the array under
    several candidate keys so at least one matches and BuildActiveQuest fires -> ctor keys log."""
    if qid == RAID_QID:
        return build_raid_active_quest(team=team)
    qmap = build_quest_map(qid)
    instance = {
        "id": qid, "qid": qid, "index": 0, "instanceIndex": 0,
        "phase": 0, "startTime": 0, "expiryTime": 0,
        "data": build_quest_summary(qid, set_id, lang=lang),
        "map": qmap,
    }
    # ActiveQuest..ctor (@0xC38BC8) builds the QuestProgression from
    #   Dot.Object(<key>, instance)   (@0xC38FF4 -> stored to sp+0x50 -> QuestProgression..ctor x2)
    # -- an instance-only read (no quest-level fallback, unlike the `data`/`map` reads just above
    # it). So the progression wire data is a NESTED object on the instance, not flat instance keys:
    # with it absent the ctor got data==null and every field fell back to its default, which is why
    # currentPos read back as (0,0) live even though `QS O currentPos` appeared in the key log
    # (Dot.Object still logs the key when obj is null). Keep the flat copy too -- harmless, and it
    # is what the session-17 board-render milestone shipped with.
    progression = build_quest_progression(qid, team=team)
    instance["progression"] = progression
    instance.update(progression)
    arr = [instance]
    return {
        "uniqueId": qid, "qid": qid, "id": qid,
        # category is matched as a STRING by QuestDB.GetActiveQuest (op_Inequality);
        # the active-quest taxonomy the client queries is PvE/AvE/AvA (a story mission is
        # PvE), NOT the set-visibility category "Story". A "story" here made
        # GetActiveQuest("PvE") return null, so QuestFlow.CalculateFlowState never advanced
        # past Loading to InQuest. Wire value is captured live.
        "category": "PvE", "mode": "PvE",
        "setId": set_id, "hash": "h1", "phase": 0,
        "data": build_quest_summary(qid, set_id, lang=lang),
        "map": qmap,
        "progression": {},
        # `instances` is the confirmed Dot.Array key iterated by DeserializeActiveQuests.
        "instances": arr,
    }


def build_quest_begin(qid="1.1.1", set_id="story_act1", team=None, lang="zh"):
    """POST /quests/quest-begin/<qid> reply. QuestDB.DeserializeActiveQuests reads
    result["activeQuests"] via Dot.Object -> it must be a DICTIONARY keyed by qid (an array
    yields null and the parse exits immediately, which is what left combat unloaded). Each value
    is a per-quest object (see build_active_quest)."""
    return {
        "activeQuests": {qid: build_active_quest(qid, set_id, team, lang=lang)},
    }


def build_quest_movedir(qid="1.1.1", offx=1, offy=0, start=None, team=None):
    """POST /quests/quest-movedir/<qid>-<teamId>/<offX>/<offY> reply. This is what makes the
    player VISIBLY move one tile on the board.

    RESPONSE FLOW (disassembled this session):
      QuestsAPI move callback -> QuestsManager.<>c__DisplayClass69_0.b__0(error, data) @0xCDD92C:
        if String.IsNullOrEmpty(error) and displayClass.quest != null:
          QuestsManager.ProcessActionResultsAndProgression(quest, data) @0xD65D88, which:
            - ActiveQuest.AddActionResultsAndUpdateProgression(data, cb) @0xC3A278:
                reads an ACTIONS array via EB.Dot.Array(<key>) @0xc3a320, iterates, each element
                -> QuestActionResult..ctor(dict, activeQuest) @0xEA28BC (reads actionType via
                Dot.Integer, actionPos via Dot.Object {x,y}, qid via Dot.String, ...); then reads a
                progression-update object via Dot.Object(<key>) @0xc3a414; ProcessPendingUpdates.
            - then EB.Dot.Object(<teamData key>, data) @0xd65e70 -> QuestsManager.UpdateActiveTeam.
      The LIVE `data` (=response result) was read (QS log) for keys `results`, `progression`,
      `teamData` -- so those are the top-level result keys. With an empty {} result the upstream
      handler found `results`==null and never called ProcessActionResults (AddActionResults' init
      flag @0x2e3c562 read back 0 = never ran), so NO move. This authors all three.

    Action.Type is NOT a plain integer field on the wire. QuestActionResult..ctor reads a nested
    container element["action"], then probes ~11 nested VARIANT keys off it; the FIRST non-null
    variant sets actionType by its slot index (variant "moveto" is slot 1 => MOVE_TO=1, "teleport"
    slot 2, ... in the ctor's priority chain). The chosen variant object then supplies actionPos
    via two Dot.Integer reads keyed "x"/"y", and actionTile = QuestMap.GetTile(actionPos).

    The three literals were resolved live from the running process memory (the il2cpp string-literal
    slots are DOUBLE-indirect: `ldr x8,[slot]; ldr x0,[x8]` -> Il2CppString*): key0="action",
    variant key1="moveto", position keys "x"/"y"."""
    if start is None:
        start = quest_start(qid)
    sx, sy = start
    if qid == RAID_QID:
        nx, ny = raid_step_target(start, offx, offy)
    else:
        nx, ny = sx + int(offx), sy + int(offy)          # new tile (row, col)

    # A single MOVE_TO action. The exact nested shape the ctor descends:
    #   { "action": { "moveto": { "x": <row>, "y": <col> } } }
    # element["action"]  -> the variant container (x23)
    # ["moveto"]         -> non-null => actionType = MOVE_TO (1)
    # ["x"],["y"]        -> the absolute destination tile => actionPos -> GetTile -> actionTile
    action = {
        "action": {
            "moveto": {"x": nx, "y": ny},
        },
    }
    actions = [action]

    # Arriving at an authored encounter tile is a two-action result: MOVE_TO animates the squad
    # onto the node, then BATTLE makes Gameboard.Action_Battle open the real pre-fight screen.
    # QuestActionResult chooses its enum by the first non-null nested variant; `battle` is slot
    # 3 (BATTLE). Its x/y locate actionTile and `battleEnemy` is deserialized into the
    # encounter entity. The name is live-confirmed from QuestActionResult's field trace. This
    # variant is not final-tile-specific: isFinalBoss is its field, so intermediate nodes use
    # the same slot-3 `battle` variant with isFinalBoss false.
    tiles = quest_walkable_tiles(qid)
    target_pos = (nx, ny)
    encounter = None
    step_idx = 0
    if target_pos in tiles:
        step_idx = tiles.index(target_pos)
        if qid == RAID_QID:
            encounter = RAID_BASE_ENCOUNTERS.get(target_pos)
        elif qid == "1.1.2":
            _, _, _, encounters, _, _ = _get_challenge_data()
            encounter = encounters.get(target_pos)
        elif qid == "1.1.3":
            encounter = MENASOR_ENCOUNTERS.get(step_idx)
        elif qid == "1.1.4":
            encounter = SUPREME_OPTIMUS_ENCOUNTERS.get(step_idx)
        elif qid == "1.1.5":
            encounter = MATRIX_WAR_ENCOUNTERS.get(step_idx)
        elif qid == "1.1.6":
            encounter = FEMBOTS_ENCOUNTERS.get(step_idx)
        elif qid == "1.1.7":
            encounter = SEEKER_PICNIC_ENCOUNTERS.get(step_idx)
        else:
            encounter = QUEST_ENCOUNTERS.get(step_idx)
    revealed_tiles = [{"x": r, "y": c} for r, c in tiles]
    if encounter is not None:
        key, is_final_boss, _ = encounter
        rank = 5
        level = 50
        sig_lvl = 100
        arena = encounter_arena_for(qid, step_idx if qid != "1.1.2" else nx)
        battle_dict = {
            "x": nx, "y": ny, "isFinalBoss": is_final_boss,
            "battleEnemy": build_quest_enemy(
                map_override=arena["theme"], tod_index=arena["todIndex"],
                key=key, is_final_boss=is_final_boss, rank=rank, level=level, sig_lvl=sig_lvl,
            ),
        }
        if qid == RAID_QID and target_pos in RAID_SLOT_DEFS:
            _, t_token = RAID_SLOT_DEFS[target_pos]
            battle_dict["battleTower"] = {
                "key": t_token,
                "entityType": "tower",
                "parentEntityType": "bcg",
                "characters": [t_token],
                "rank": 1,
                "level": 1,
                "sig_lvl": 0,
                "flvl": 0,
                "aiType": 0,
                "aiString": "default",
                "aiPer": "default",
                "mapOverride": arena["theme"],
                "todIndex": arena["todIndex"],
            }
        actions.append({
            "action": {
                "battle": battle_dict,
            },
        })

    # Updated progression: player now on the new tile; old tile cleared/revealed.
    prog = build_quest_progression(qid, start=(nx, ny), team=team)
    prog["cleared"] = [{"x": sx, "y": sy}]
    prog["revealed"] = revealed_tiles
    if encounter is not None:
        prog.update({
            "currentBattleId": key,
            "currentBattlePos": {"x": nx, "y": ny},
            # This compact identity is the chosen enemy CHARACTER blueprint, not the stable
            # encounter entity key. PrefightScreenData feeds it directly to GetBlueprint;
            # using the encounter id produced live `GETBP story_1_1_1_boss` misses and an
            # empty opponent. Position and health remain sibling progression fields.
            "currentBattleEnemy": {"id": key},
            "currentBattleEnemyHealth": 1.0,
        })
        # QuestProgression and the local QuestUserInfo retain parallel battle state. The
        # pre-fight screen reads the latter through ActiveQuest.localPlayer; progression-only
        # battle fields open the window but leave its fight launch state incomplete.
        prog["users"][LOCAL_UID].update({
            "currentBattleId": key,
            "currentBattlePos": {"x": nx, "y": ny},
            "currentBattleState": "activated",
        })

    # teamData -> QuestsManager.UpdateActiveTeam. Reuse the active-team shape; harmless if unread.
    if qid == "1.1.5":
        movedir_heroes = ["rodimusprime_gs_mp09"]
    elif qid == RAID_QID:
        movedir_heroes = resolve_team(team)[:3]
    else:
        movedir_heroes = resolve_team(team)
    aid = RAID_QID if qid == RAID_QID else ("%s-0" % qid)
    team_data = build_active_team(aid, heroes=movedir_heroes)

    return {
        # `results` is the AddActionResultsAndUpdateProgression Dot.Array key (live-confirmed);
        # `progression` + `teamData` are the other two top-level result keys it reads.
        "results": actions,
        "progression": prog,
        "teamData": team_data,
    }


# ---------------------------------------------------------------------------
# The player's BASE (the home screen).
#
# The home screen is not a static backdrop: it is a second game board. HomeFlow
# (@0xC5F55C) holds a `BaseBoard` (scene "Baseboard") and fills it from
# QuestsManager.userBase -- an ActiveQuest built by `new ActiveQuest(Base)`
# (@0x109EF6C) out of BaseManager's `Base`, which is nothing but a wrapper around
# an EB.Missions.ActiveMission. So the base uses the SAME Summary + Map machinery
# the STORY board already uses; it just arrives through a different endpoint.
#
# Wire path, all confirmed by disassembly:
#   GET /base/active
#     -> BaseManager.DeserializeData (@0x17343F8) calls
#        BaseSubManager.DeserializeData (@0x173511C) TWICE, with prefix "user" and
#        prefix "alliance". Each key is String.Concat(prefix, <name>) -- there is NO
#        dot separator, so the wire keys are literally `userAvailableBuildings`,
#        `userBuildings`, `userSockets`, `userBase` (an earlier note in
#        TECHNICAL_NOTES spelled these "user.AvailableBuildings"; that is wrong).
#     -> `userBase` is read with Dot.Object and handed to ActiveMission.Deserialize
#        (@0x1514354), whose keys are mode/category/id (all three must be non-empty
#        or the whole parse errors), hash/setName/setId/uid/aid, `data` (the Summary
#        -- note it is `data` here, not `summary`), `map`, `placements`, `modes`.
#     -> Base.get_type (@0x173249C) returns "users" when mission.uid is a VALID Id,
#        else "alliances"; the "users" branch is what makes this the player's own base
#        and selects the `user-base` entry of the missions config as its CommonConfig.
#
# Terrain: GameboardBuilder.BuildInternal (@0xF8B570) sets
#   _ThemeName = summary.theme
#   _ThemeNameFull = summary.theme + "_base"    (when the board is the user's base)
#   library = "library_" + _ThemeNameFull.ToLower()
# so theme "primordial" resolves to `library_primordial_base`, which is exactly the
# `primordial_base` bundle that ships in the APK. Getting the theme wrong yields the
# same missing-material MAGENTA the STORY board showed before session 16.
# ---------------------------------------------------------------------------

BASE_ID = "user_base_1"       # ActiveMission.id -> Base.uniqueId
BASE_THEME = "primordial"     # -> library_primordial_base (canyon fortress terrain)
BASE_DIM = 50                 # Map.gridDimension (50x50 canyon gameboard for native qb_base_top_01)

# ---------------------------------------------------------------------------
# Base Buildings & Relics catalogue
# ---------------------------------------------------------------------------
BASE_BUILDINGS = {
    "bldg_battle_centre": {
        "name": "Battle Centre",
        "desc": "The command centre of your base.",
        "model": "z_bldg_battle_centre_03",
    },
    "bldg_away_team": {
        "name": "Away Team Station",
        "desc": "Coordinates away missions.",
        "model": "z_bldg_away_team_03",
    },
    "bldg_alliance_help": {
        "name": "Alliance Relay",
        "desc": "Call in help from allied Autobots.",
        "model": "z_bldg_alliance_help_03",
    },
    "bldg_crystal_free": {
        "name": "Free Crystal Vault",
        "desc": "Synthesizes a free crystal now and then.",
        "model": "z_bldg_gacha_free_01",
    },
    "bldg_crystal_daily": {
        "name": "Daily Crystal Vault",
        "desc": "Produces one crystal every day.",
        "model": "z_bldg_gacha_daily_01",
    },
    "bldg_crystal_premium": {
        "name": "Premium Crystal Vault",
        "desc": "Stores premium crystals.",
        "model": "z_bldg_gacha_other_01",
    },
}

# 3D Base Buildings placed via tile renderTemplate (spawned into _BaseBuildingParent):
BASE_FUNCTIONAL_BUILDINGS = {
    (19, 26): {"id": "bldg_away_team", "renderId": "z_bldg_away_team", "rot": 0, "name": "Away Team Station"},
    (23, 24): {"id": "bldg_crystal_premium", "renderId": "z_bldg_gacha_other", "rot": 0, "name": "Premium Crystal Vault"},
    (25, 23): {"id": "bldg_battle_centre", "renderId": "z_bldg_battle_centre", "rot": 0, "name": "Battle Centre"},
    (27, 24): {"id": "bldg_crystal_free", "renderId": "z_bldg_gacha_free", "rot": 0, "name": "Free Crystal Vault"},
    (29, 25): {"id": "bldg_alliance_help", "renderId": "z_bldg_alliance_help", "rot": 0, "name": "Alliance Relay"},
}

# Defending Bots placed on nodes via bossSocket (spawns hexagonal BossCard):
# Matched to authentic 1+2+1+2+1 7-defender layout:
BASE_DEFENDERS = {
    (25, 30): {"bid": "megatron_gs_leader2015", "rank": 5, "level": 50, "sig": 60, "name": "Apex Bastion"},
    (22, 33): {"bid": "megatronus_gs_kabam", "rank": 5, "level": 50, "sig": 60, "name": "Megatronus (West Bastion)"},
    (28, 33): {"bid": "soundwave_gs", "rank": 5, "level": 50, "sig": 30, "name": "East Bastion"},
    (22, 39): {"bid": "galvatron_gs_voyager2016", "rank": 5, "level": 50, "sig": 40, "name": "Courtyard Vanguard"},
    (25, 36): {"bid": "megatron_cin_rotf", "rank": 5, "level": 50, "sig": 60, "name": "变5威 (Megatron ROTF)"},
    (25, 42): {"bid": "arcee_gs_deluxe2014", "rank": 5, "level": 50, "sig": 40, "name": "West Flank Guard"},
    (28, 39): {"bid": "shockwave_gs", "rank": 5, "level": 50, "sig": 60, "name": "Commander's Stronghold"},
}

# Defense Towers / Modules placed on nodes via towerSocket (spawns 3D tower models):
# Placed on the EXACT SAME nodes as defenders:
BASE_TOWERS = {
    (25, 30): "mods_primemodule_01",
    (22, 33): "mods_paralyzer_01",
    (28, 33): "mods_brawlersfury_01",
    (25, 36): "mods_tacticianstrick_02",
    (22, 39): "mods_harmaccelerator_01",
    (28, 39): "mods_strangerefractor_01",
    (25, 42): "mods_laserguidance_01",
}

# Relics placed on pedestals via relicSocket (spawns qb_relic_pedestal_01 + 3D floating relic + RelicCard):
BASE_RELICS = {
    (20, 39): {
        "id": "relic_unstable_energon_crystal",
        "model": "rlc10",
        "name": "不稳定能量晶体",
        "name_loc": {
            "en": "Unstable Energon Crystal",
            "zh-Hans": "不稳定能量晶体",
            "zh-Hant": "不穩定能量晶體",
        },
        "img": "unstable_energon_crystal",
    },
    (20, 33): {
        "id": "relic_dark_energon_crystal",
        "model": "rlc11",
        "name": "黑暗能量晶体",
        "name_loc": {
            "en": "Dark Energon Crystal",
            "zh-Hans": "黑暗能量晶体",
            "zh-Hant": "黑暗能量晶體",
        },
        "img": "dark_energon_crystal",
    },
    (30, 33): {
        "id": "relic_allspark",
        "model": "rlc2",
        "name": "火种源",
        "name_loc": {
            "en": "The AllSpark",
            "zh-Hans": "火种源",
            "zh-Hant": "火種源",
        },
        "img": "allspark",
    },
    (30, 39): {
        "id": "relic_matrix_of_leadership_g1",
        "model": "rlc14",
        "name": "领导模块 (G1)",
        "name_loc": {
            "en": "Matrix of Leadership (G1)",
            "zh-Hans": "领导模块 (G1)",
            "zh-Hant": "領導模塊 (G1)",
        },
        "img": "matrix_of_leadership_class",
    },
}

# Waypoint nodes (glowing yellow circular pads with links):
BASE_WAYPOINTS = {
    (25, 44): "Gate Conduit",
}

# Base graph edges for bidirectional links and visual circuits
BASE_EDGES = [
    # Main vertical spine
    ((25, 44), (25, 42)),
    ((25, 42), (25, 36)),
    ((25, 36), (25, 30)),

    # South branches (25, 42) to flanks
    ((25, 42), (22, 39)),
    ((25, 42), (28, 39)),

    # Flanks directly to Megatron ROTF center
    ((22, 39), (25, 36)),
    ((28, 39), (25, 36)),

    # North flanks to Apex & Center
    ((22, 33), (25, 30)),
    ((28, 33), (25, 30)),
    ((22, 33), (25, 36)),
    ((28, 33), (25, 36)),

    # Relics connections
    ((22, 39), (20, 39)),  # SW Relic
    ((28, 39), (30, 39)),  # SE Relic
    ((22, 33), (20, 33)),  # NW Relic
    ((28, 33), (30, 33)),  # NE Relic
]


def build_base_summary():
    """EB.Missions.Summary for the base, delivered as the mission's `data`.

    Same reader as the STORY mission summary (see build_quest_summary), so the field
    names carry over. `theme` is 'primordial', which GameboardBuilder maps to
    'primordial_base' to load library_primordial_base and the canyon fringe mesh.
    """
    return {
        "id": BASE_ID, "setId": "", "hash": "b1",
        "category": "base",
        "friendlyName": "Base", "description": "Your base.",
        "energyPerTile": 0, "minXpPerTile": 0, "maxXpPerTile": 0,
        "minHealthPerTile": 0, "maxHealthPerTile": 0,
        "image": "", "theme": BASE_THEME, "todIndex": 0,
    }


def build_base_map():
    """The base's EB.Missions.Map."""
    dim = BASE_DIM

    all_active = set(BASE_DEFENDERS.keys()) | set(BASE_TOWERS.keys()) | set(BASE_RELICS.keys()) | set(BASE_WAYPOINTS.keys())

    # Build adjacency
    adj = {pt: [] for pt in all_active}
    for a, b in BASE_EDGES:
        if a in adj and b in adj:
            adj[a].append({"x": b[0], "y": b[1]})
            adj[b].append({"x": a[0], "y": a[1]})

    grid = []
    for row in range(dim):
        r = []
        for col in range(dim):
            pt = (row, col)
            if pt == (0, 0):
                # Native 3D canyon fortress + courtyard + shield generator + drones
                r.append({
                    "walkable": False,
                    "hidden": False,
                    "renderTemplate": {"id": "qb_base_top_01", "rot": 0},
                })
                continue

            if pt in BASE_FUNCTIONAL_BUILDINGS:
                b_info = BASE_FUNCTIONAL_BUILDINGS[pt]
                sock_id = "sock_bldg_%d_%d" % pt
                r.append({
                    "walkable": False,
                    "hidden": False,
                    "lab": b_info["name"],
                    "renderTemplate": {"id": b_info["renderId"], "rot": b_info["rot"]},
                    "sockets": {
                        sock_id: {"entityType": "building", "locked": False}
                    },
                    "entities": {
                        "building": {
                            "entityType": "building",
                            "parentEntityType": "building",
                            "id": b_info["id"],
                            "key": b_info["id"],
                            "rank": 3,
                            "level": 3,
                        }
                    },
                })
                continue

            if pt not in all_active:
                r.append({"walkable": False, "hidden": True})
                continue

            lk = adj.get(pt, [])
            lab = "Node %d-%d" % (row, col)
            if pt in BASE_DEFENDERS:
                lab = BASE_DEFENDERS[pt].get("name", lab)
            elif pt in BASE_RELICS:
                lab = BASE_RELICS[pt].get("name", lab)
            elif pt in BASE_WAYPOINTS:
                lab = BASE_WAYPOINTS[pt]

            tile = {
                "walkable": True, "hidden": False, "cleared": False,
                "lab": lab,
                "links": lk, "visibleLinks": lk,
                "sockets": {},
            }

            # Start and final
            if pt == (25, 44):
                tile["start"] = True
            elif pt == (25, 30):
                tile["final"] = True

            # Defender bot socket
            if pt in BASE_DEFENDERS:
                sock_id = "sock_boss_%d_%d" % pt
                tile["sockets"][sock_id] = {"entityType": "boss", "locked": False}
                # Gold generator entity -> triggers _goldReady yellow circular disc & emissive floor
                tile.setdefault("entities", {})
                tile["entities"]["gold"] = {
                    "entityType": "generator",
                    "parentEntityType": "generator",
                    "resourceType": "gold",
                }

            # Tower socket
            if pt in BASE_TOWERS:
                sock_id = "sock_tower_%d_%d" % pt
                tile["sockets"][sock_id] = {"entityType": "tower", "locked": False}

            # Relic socket (dynamic placement via userBase.placements, no hardcoded entity)
            if pt in BASE_RELICS:
                sock_id = "sock_relic_%d_%d" % pt
                tile["sockets"][sock_id] = {"entityType": "relic", "locked": False}

            r.append(tile)
        grid.append(r)

    walkable = len(all_active)

    path_data = [
        # Main vertical spine
        {"path": [{"x": 25, "y": 44}, {"x": 25, "y": 42}, {"x": 25, "y": 36}, {"x": 25, "y": 30}]},
        # South flanks from Arcee
        {"path": [{"x": 25, "y": 42}, {"x": 22, "y": 39}]},
        {"path": [{"x": 25, "y": 42}, {"x": 28, "y": 39}]},
        # North bastions to Apex
        {"path": [{"x": 22, "y": 33}, {"x": 25, "y": 30}]},
        {"path": [{"x": 28, "y": 33}, {"x": 25, "y": 30}]},
        # Direct flanks to Center Megatron ROTF
        {"path": [{"x": 22, "y": 39}, {"x": 25, "y": 36}]},
        {"path": [{"x": 28, "y": 39}, {"x": 25, "y": 36}]},
        # North Bastions to Center
        {"path": [{"x": 22, "y": 33}, {"x": 25, "y": 36}]},
        {"path": [{"x": 28, "y": 33}, {"x": 25, "y": 36}]},
        # Relic connections
        {"path": [{"x": 20, "y": 39}, {"x": 22, "y": 39}]},
        {"path": [{"x": 30, "y": 39}, {"x": 28, "y": 39}]},
        {"path": [{"x": 20, "y": 33}, {"x": 22, "y": 33}]},
        {"path": [{"x": 30, "y": 33}, {"x": 28, "y": 33}]},
    ]

    return {
        "hash": "bm_%s" % BASE_ID, "v": 1, "mapHash": "bm_%s" % BASE_ID,
        "gridDimension": dim,
        "grid": grid,
        "walkableCount": walkable,
        "visibleWalkableCount": walkable,
        "pathData": path_data,
        "overrideZoom": 0,
    }


def build_base_mission():
    """The EB.Missions.ActiveMission served as `userBase`."""
    placements = {}

    # 1. Defending bots
    for (r, c), d in BASE_DEFENDERS.items():
        sock_id = "sock_boss_%d_%d" % (r, c)
        placements[sock_id] = {
            "entityType": "boss",
            "parentEntityType": "bcg",
            "key": d["bid"],
            "character": d["bid"],
            "rank": d["rank"],
            "level": d["level"],
            "sig_lvl": d["sig"],
            "position": {"x": r, "y": c},
        }

    # 2. Defense towers
    for (r, c), t_key in BASE_TOWERS.items():
        sock_id = "sock_tower_%d_%d" % (r, c)
        placements[sock_id] = {
            "entityType": "tower",
            "parentEntityType": "bcg",
            "key": t_key,
            "character": t_key,
            "rank": 1,
            "level": 1,
            "position": {"x": r, "y": c},
        }

    # 3. Relics
    for (r, c), rel in BASE_RELICS.items():
        sock_id = "sock_relic_%d_%d" % (r, c)
        placements[sock_id] = {
            "entityType": "building",
            "parentEntityType": "building",
            "id": rel["id"],
            "key": rel["id"],
            "modelId": rel["model"],
            "name": rel["name"],
            "name_loc": rel.get("name_loc", {}),
            "img": rel.get("img", ""),
            "rank": 5,
            "level": 50,
            "position": {"x": r, "y": c},
        }

    # 4. Functional Buildings
    for (r, c), b_info in BASE_FUNCTIONAL_BUILDINGS.items():
        sock_id = "sock_bldg_%d_%d" % (r, c)
        placements[sock_id] = {
            "entityType": "building",
            "parentEntityType": "building",
            "key": b_info["id"],
            "rank": 3,
            "level": 3,
            "position": {"x": r, "y": c},
        }

    return {
        "mode": "base", "category": "base", "id": BASE_ID,
        "hash": "b1", "setName": "", "setId": "",
        "uid": LOCAL_UID, "aid": "",
        "modes": ["base"],
        "data": build_base_summary(),
        "map": build_base_map(),
        "placements": placements,
    }


def build_raid_summary():
    """Summary for Raid mode targeting the player base."""
    bosses = {}
    for pos, (key, is_final, lab) in RAID_BASE_ENCOUNTERS.items():
        bosses[key] = build_quest_enemy(
            map_override="primordial_base", tod_index=0,
            key=key, is_final_boss=is_final, rank=5, level=50, sig_lvl=100
        )
    for pos, (b_token, t_token) in RAID_SLOT_DEFS.items():
        bosses[t_token] = {
            "key": t_token,
            "entityType": "tower",
            "parentEntityType": "bcg",
            "characters": [t_token],
            "rank": 1, "level": 1, "sig_lvl": 0, "flvl": 0,
            "aiType": 0, "aiString": "default", "aiPer": "default",
        }
    return {
        "id": RAID_QID, "setId": "raid", "hash": "r1",
        "category": "raid",
        "friendlyName": "基地突袭 (Base Raid)",
        "description": "防守模拟演习：向巅峰王座发起进攻！",
        "energyPerTile": 0, "minXpPerTile": 0, "maxXpPerTile": 0,
        "minHealthPerTile": 0, "maxHealthPerTile": 0,
        "image": "", "theme": "primordial", "todIndex": 0,
        "recommendedPartyPI": 12000,
        "teamSizeMin": 1, "teamSizeMax": 3,
        "teamSettings": {
            "v": 1,
            "minTeamSize": 1,
            "maxTeamSize": 3,
            "teamSizeMin": 1,
            "teamSizeMax": 3,
            "presetTeam": False,
        },
        "bosses": bosses,
    }


def build_raid_map():
    """EB.Missions.Map for Raid mode."""
    dim = BASE_DIM
    real_nodes = set(RAID_WALKABLE_NODES)
    inter_nodes = set(RAID_INTERMEDIATE_NODES)
    all_walkable = real_nodes | inter_nodes

    adj = {pt: [] for pt in real_nodes}
    for a, b in RAID_EDGES:
        if a in adj and b in adj:
            adj[a].append({"x": b[0], "y": b[1]})

    step_adj = {pt: [] for pt in real_nodes}
    for ((sx, sy), offx, offy), target in RAID_STEP_MAP.items():
        if (sx, sy) in step_adj:
            step_adj[(sx, sy)].append({"x": sx + offx, "y": sy + offy})

    grid = []
    for row in range(dim):
        r = []
        for col in range(dim):
            pt = (row, col)
            if pt == (0, 0):
                r.append({
                    "walkable": False, "hidden": False,
                    "renderTemplate": {"id": "qb_base_top_01", "rot": 0},
                })
                continue
            if pt in inter_nodes:
                r.append({
                    "walkable": True, "hidden": True, "cleared": False,
                    "links": [], "visibleLinks": [], "sockets": {},
                })
                continue
            if pt in RAID_RELIC_DEFS:
                r_token, m_token = RAID_RELIC_DEFS[pt]
                sock_id = "sock_relic_%d_%d" % pt
                r.append({
                    "walkable": False, "hidden": False,
                    "lab": "Relic",
                    "sockets": {
                        sock_id: {"entityType": "relic", "locked": False}
                    },
                    "entities": {
                        r_token: {
                            "entityType": "relic",
                            "parentEntityType": "building",
                            "id": r_token,
                            "key": r_token,
                            "modelId": m_token,
                            "name": "Relic",
                            "rank": 5,
                            "level": 50,
                        }
                    }
                })
                continue
            if pt not in real_nodes:
                r.append({"walkable": False, "hidden": True})
                continue

            vis_lk = adj.get(pt, [])
            step_lk = step_adj.get(pt, [])
            tile = {
                "walkable": True, "hidden": False, "cleared": False,
                "links": vis_lk + step_lk, "visibleLinks": vis_lk,
                "sockets": {},
            }
            if pt == (25, 44):
                tile["start"] = True
                tile["lab"] = "基地入口 (Gate Conduit)"
            elif pt in RAID_BASE_ENCOUNTERS:
                key, is_final, lab = RAID_BASE_ENCOUNTERS[pt]
                tile["lab"] = lab
                tile["boss"] = key
                if is_final:
                    tile["final"] = True
                sock_id = "sock_boss_%d_%d" % pt
                tile["sockets"][sock_id] = {"entityType": "boss", "locked": False}
                tile["entities"] = {
                    key: build_quest_enemy(
                        map_override="primordial_base", tod_index=0,
                        key=key, is_final_boss=is_final, rank=5, level=50, sig_lvl=100
                    )
                }
                if pt in RAID_SLOT_DEFS:
                    _, t_key = RAID_SLOT_DEFS[pt]
                    sock_tower = "sock_tower_%d_%d" % pt
                    tile["sockets"][sock_tower] = {"entityType": "tower", "locked": False}
                    tile["entities"][t_key] = {
                        "entityType": "tower",
                        "parentEntityType": "bcg",
                        "key": t_key,
                        "character": t_key,
                        "rank": 1,
                        "level": 1,
                    }
            r.append(tile)
        grid.append(r)

    path_data = [
        {"path": [{"x": 25, "y": 44}, {"x": 25, "y": 43}, {"x": 25, "y": 42}]},
        {"path": [{"x": 25, "y": 42}, {"x": 24, "y": 41}, {"x": 22, "y": 39}, {"x": 23, "y": 38}, {"x": 25, "y": 36}]},
        {"path": [{"x": 25, "y": 42}, {"x": 26, "y": 41}, {"x": 28, "y": 39}, {"x": 27, "y": 38}, {"x": 25, "y": 36}]},
        {"path": [{"x": 25, "y": 36}, {"x": 24, "y": 35}, {"x": 22, "y": 33}, {"x": 23, "y": 32}, {"x": 25, "y": 30}]},
        {"path": [{"x": 25, "y": 36}, {"x": 26, "y": 35}, {"x": 28, "y": 33}, {"x": 27, "y": 32}, {"x": 25, "y": 30}]},
    ]
    return {
        "hash": "qm_%s" % RAID_QID, "v": 1, "mapHash": "qm_%s" % RAID_QID,
        "gridDimension": dim,
        "grid": grid,
        "walkableCount": len(all_walkable),
        "visibleWalkableCount": len(real_nodes),
        "pathData": path_data,
        "overrideZoom": 0,
    }


def build_raid_active_quest(team=None):
    """ActiveQuest representation of the raid mission for PVPRaidFlow."""
    qmap = build_raid_map()
    summary = build_raid_summary()
    bids = resolve_team(team)
    if len(bids) > 3:
        bids = bids[:3]
    quest_team = {}
    for bid in bids:
        faction, klass, star = ROSTER.get(bid, ("decepticon", "tact", 5))
        rank = max(1, star)
        level = rank * 10
        hp, atk = base_stats(bid, rank, level)
        quest_team[bid] = {
            "hp": 1.0,
            "pi": (hp + atk) // 20,
            "sig_lvl": 100,
            "stat_mods": bot_abilities(bid),
            "sig_mods": [character_profiles.get_bot_sig_mod_id(bid)] if character_profiles.get_bot_sig_mod_id(bid) else [],
        }
    user = {
        "name": "Commander", "tag": "", "strongestHero": bids[0] if bids else "optimusprime_cin_tf",
        "currentPos": {"x": 25, "y": 44},
        "team": quest_team, "points": 0,
    }
    revealed = [{"x": r, "y": c} for r, c in (set(RAID_WALKABLE_NODES) | set(RAID_INTERMEDIATE_NODES))]
    progression = {
        "version": 1,
        "currentPos": {"x": 25, "y": 44},
        "cleared": [],
        "previouslyCleared": [],
        "revealed": revealed,
        "users": {LOCAL_UID: user},
    }
    now = 1700000000
    expiry = 2000000000
    instance = {
        "id": RAID_QID, "qid": RAID_QID, "index": 0, "instanceIndex": 0,
        "phase": 0, "startTime": now, "expiryTime": expiry, "expiry": expiry,
        "data": summary,
        "map": qmap,
        "progression": progression,
        "scaledBossTable": summary.get("bosses", {}),
        "opponent": "%ROPP%",
    }
    instance.update(progression)
    return {
        "uniqueId": RAID_QID, "qid": RAID_QID, "id": RAID_QID,
        "_id": RAID_QID,
        "category": "raid", "mode": "pvp",
        "setId": "raid", "hash": "r1", "phase": 0,
        "t": now,
        "expiry": expiry,
        "expiryTime": expiry,
        "warnTime": 7200,
        "critTime": 3600,
        "data": summary,
        "map": qmap,
        "progression": {},
        "instances": [instance],
        "uid": LOCAL_UID,
        "opponent": "%ROPP%",
        "teamSizeMin": 1,
        "teamSizeMax": 3,
    }


def build_raid_activate_match_response(team=None):
    """Response payload for POST /matches/activate-match in raid mode."""
    bids = resolve_team(team)[:3]
    return {
        "activeQuests": {
            RAID_QID: build_raid_active_quest(team=team)
        },
        "updates": {
            "activeTeams": [
                build_active_team("raid_base-0", heroes=bids),
                build_active_team("raid_base", heroes=bids),
            ]
        },
        "historicalResults": []
    }


def build_base_available_buildings():
    """The building and relic catalogue for base."""
    out = []
    seen = set()
    for bid, spec in BASE_BUILDINGS.items():
        seen.add(bid)
        out.append({
            "entityType": "building",
            "id": bid,
            "name": spec["name"],
            "description": spec["desc"],
            "img": "",
            "modelId": spec["model"],
            "maxDamage": 100,
            "cost": [],
            "comingSoon": False,
            "levels": [],
            "rank": 1, "level": 1, "damage": 0,
            "funds": {"upgrade": [], "repair": []},
        })

    for rel in _load_relics():
        rid = rel["id"]
        if rid in seen:
            continue
        seen.add(rid)
        out.append({
            "entityType": "building",
            "id": rid,
            "name": rel.get("name_en", rid),
            "description": rel.get("description_en", "Ancient Cybertronian relic."),
            "img": rel.get("portrait_base", ""),
            "modelId": rel.get("model_id", rid),
            "maxDamage": 100,
            "cost": [],
            "comingSoon": False,
            "levels": [],
            "rank": rel.get("default_star", 5), "level": 50, "damage": 0,
            "funds": {"upgrade": [], "repair": []},
        })
    return out


def build_base_active():
    """GET /base/active reply body (the `result`)."""
    user_sockets = {}
    for (r, c) in BASE_DEFENDERS:
        user_sockets["sock_boss_%d_%d" % (r, c)] = True
    for (r, c) in BASE_TOWERS:
        user_sockets["sock_tower_%d_%d" % (r, c)] = True
    for (r, c) in BASE_RELICS:
        user_sockets["sock_relic_%d_%d" % (r, c)] = True
    for (r, c) in BASE_FUNCTIONAL_BUILDINGS:
        user_sockets["sock_bldg_%d_%d" % (r, c)] = True

    seen_relics = set()
    user_buildings = []
    # 1. Currently equipped relics
    for (r, c), rel in BASE_RELICS.items():
        seen_relics.add(rel["id"])
        user_buildings.append({
            "id": rel["id"],
            "key": rel["id"],
            "modelId": rel["model"],
            "name": rel["name"],
            "name_loc": rel.get("name_loc", {}),
            "img": rel.get("img", ""),
            "rank": 5,
            "level": 50,
            "levels": [
                {
                    "rank": 5,
                    "minLevel": 1,
                    "maxLevel": 50,
                    "rating": 100,
                    "sellValue": [{"dn": "gold", "q": 500}],
                }
            ],
        })
    # 2. All other available relics so user can swap to them
    for rel in _load_relics():
        rid = rel["id"]
        if rid in seen_relics:
            continue
        seen_relics.add(rid)
        name_zh = rel.get("name_zh") or rel.get("name_en", rid)
        name_en = rel.get("name_en", rid)
        user_buildings.append({
            "id": rid,
            "key": rid,
            "modelId": rel.get("model_id", rid),
            "name": name_zh,
            "name_loc": {
                "en": name_en,
                "zh-Hans": name_zh,
            },
            "img": rel.get("portrait_base", ""),
            "rank": rel.get("default_star", 5),
            "level": 50,
            "levels": [
                {
                    "rank": 5,
                    "minLevel": 1,
                    "maxLevel": 50,
                    "rating": 100,
                    "sellValue": [{"dn": "gold", "q": 500}],
                }
            ],
        })

    return {
        "userBase": build_base_mission(),
        "userAvailableBuildings": build_base_available_buildings(),
        "userBuildings": user_buildings,
        "userSockets": user_sockets,
    }


def build_base_hero_details(req_heroes):
    """Dynamic /bcg/getBaseHeroData reply: an ARRAY of computed hero details, one per
    requested hero, drawn from the authored stat curve so the numbers match the roster
    instead of the old crude ad-hoc curve in fakeserver."""
    out = []
    mod_dict = _load_catalog_dict("mods_catalog.json")
    relic_dict = _load_catalog_dict("relics_catalog.json")
    for h in (req_heroes or []):
        bid = h.get("bid", "")
        rank = int(h.get("rank", 1) or 1)
        level = int(h.get("level", 1) or 1)
        if bid in mod_dict or bid in relic_dict:
            item_info = mod_dict.get(bid) or relic_dict.get(bid)
            star = item_info.get("default_star", 5)
            mdl = item_info.get("model_id", bid)
            hp0, atk0 = _STAR_BASE.get(star, _STAR_BASE[5])
            hp = hp0 * level
            atk = atk0 * level
            rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp, atk, sig_lvl=0)
            out.append({
                "bid": bid, "rank": rank, "level": level,
                "sig_lvl": int(h.get("sig_lvl", 0) or 0),
                "i": art_base(bid), "img": art_base(bid),
                "m": mdl, "mdl": mdl,
                "rating": rating,
                "rating_hp": r_hp, "max_hp": hp,
                "rating_attack": r_atk, "attack": atk,
                "rating_hp_base": r_hp_base,
                "rating_attack_base": r_atk_base,
                "health": hp, "armor": 0, "crit_rate": 0, "crit_dmg": 0,
                "block_proficiency": 0.5, "perfect_block_chance": 0.0, "sig_ability": 0,
                "special_attacks": 0, "user_owned": True,
                "mana_gain": _MANA_GAIN_RATE, "mana_start": _DIAG_MANA_START, "cpw": 1.0, "class_power": 1.0,
                "synergyBonuses": [], "pvpb": {},
            })
        else:
            faction, klass, star = ROSTER.get(bid, ("decepticon", "tact", 5))
            hp, atk = base_stats(bid, rank, level)
            req_sig = h.get("sig_lvl")
            sig_val = int(req_sig) if req_sig is not None else 100
            rating, r_hp, r_atk, r_hp_base, r_atk_base = calculate_hero_rating(hp, atk, sig_lvl=sig_val)
            cls_st = _CLASS_STATS.get(klass, {"crit_chance": 0.14, "crit_damage": 1.50})
            crit_chance = cls_st["crit_chance"]
            crit_damage = cls_st["crit_damage"]
            if bid in _BASE_STATS_OVERRIDE:
                crit_chance = _BASE_STATS_OVERRIDE[bid].get("crit_chance", crit_chance)
                crit_damage = _BASE_STATS_OVERRIDE[bid].get("crit_damage", crit_damage)
            crit_rate = int(crit_chance * 1000)
            crit_dmg = int(crit_damage * 1000)
            out.append({
                "bid": bid, "rank": rank, "level": level,
                "sig_lvl": sig_val,
                "i": art_base(bid), "img": art_base(bid),
                "m": model_id(bid), "mdl": model_id(bid),
                "rating": rating,
                "rating_hp": r_hp, "max_hp": hp,
                "rating_attack": r_atk, "attack": atk,
                "rating_hp_base": r_hp_base,
                "rating_attack_base": r_atk_base,
                "health": hp, "armor": 0, "crit_rate": crit_rate, "crit_dmg": crit_dmg,
                "crit_chance": crit_chance, "crit_damage": crit_damage,
                "block_proficiency": 0.5, "perfect_block_chance": 0.0, "sig_ability": 1,
                "special_attacks": max_special_attacks(bid, star), "user_owned": True,
                "stat_mods": bot_abilities(bid),
                "sig_mods": [character_profiles.get_bot_sig_mod_id(bid)] if character_profiles.get_bot_sig_mod_id(bid) else [],
                "buff_mods": [],
                "mana_gain": _MANA_GAIN_RATE, "mana_start": _DIAG_MANA_START, "cpw": 1.0, "class_power": 1.0,
                "flvl": 100, "req_fxp": 0, "max_fxp": 100, "mfl": 100,
                "synergyBonuses": [], "pvpb": {},
            })
    return out


PROGRAM_ITEMS = [
    # Awakening programs (sig_state = "d")
    ("icon_awaken_brawler", "braw", "斗士系觉醒程序", "Brawler Awakening Program", "用于觉醒斗士系机器人的招牌能力。", "Awakens the signature ability of a Brawler bot."),
    ("icon_awaken_demolition", "demo", "爆破系觉醒程序", "Demolitions Awakening Program", "用于觉醒爆破系机器人的招牌能力。", "Awakens the signature ability of a Demolitions bot."),
    ("icon_awaken_gen", "", "通用觉醒程序", "General Awakening Program", "用于觉醒任意职业机器人的招牌能力。", "Awakens the signature ability of any bot."),
    ("icon_awaken_generic", "", "万能觉醒程序", "Generic Awakening Program", "用于觉醒任意机器人的招牌能力。", "Awakens the signature ability of any bot."),
    ("icon_awaken_scout", "scou", "侦查系觉醒程序", "Scout Awakening Program", "用于觉醒侦查系机器人的招牌能力。", "Awakens the signature ability of a Scout bot."),
    ("icon_awaken_tactician", "tact", "战术系觉醒程序", "Tactician Awakening Program", "用于觉醒战术系机器人的招牌能力。", "Awakens the signature ability of a Tactician bot."),
    ("icon_awaken_tech", "tech", "科技系觉醒程序", "Tech Awakening Program", "用于觉醒科技系机器人的招牌能力。", "Awakens the signature ability of a Tech bot."),
    ("icon_awaken_warrior", "warr", "战士系觉醒程序", "Warrior Awakening Program", "用于觉醒战士系机器人的招牌能力。", "Awakens the signature ability of a Warrior bot."),
    # Signature ability upgrade programs (sig_state = "a")
    ("icon_signature_brawler", "braw", "斗士系招牌程序", "Brawler Signature Program", "用于强化斗士系机器人的招牌能力等级。", "Increases the signature ability level of a Brawler bot."),
    ("icon_signature_demolition", "demo", "爆破系招牌程序", "Demolitions Signature Program", "用于强化爆破系机器人的招牌能力等级。", "Increases the signature ability level of a Demolitions bot."),
    ("icon_signature_gen", "", "通用招牌程序", "General Signature Program", "用于强化任意职业机器人的招牌能力等级。", "Increases the signature ability level of any bot."),
    ("icon_signature_generic", "", "万能招牌程序", "Generic Signature Program", "用于强化任意机器人的招牌能力等级。", "Increases the signature ability level of any bot."),
    ("icon_signature_scout", "scou", "侦查系招牌程序", "Scout Signature Program", "用于强化侦查系机器人的招牌能力等级。", "Increases the signature ability level of a Scout bot."),
    ("icon_signature_tactician", "tact", "战术系招牌程序", "Tactician Signature Program", "用于强化战术系机器人的招牌能力等级。", "Increases the signature ability level of a Tactician bot."),
    ("icon_signature_tech", "tech", "科技系招牌程序", "Tech Signature Program", "用于强化科技系机器人的招牌能力等级。", "Increases the signature ability level of a Tech bot."),
    ("icon_signature_warrior", "warr", "战士系招牌程序", "Warrior Signature Program", "用于强化战士系机器人的招牌能力等级。", "Increases the signature ability level of a Warrior bot."),
]

CONSUMABLE_ITEMS = [
    # Chips & Special tokens
    ("generations_chip", "世代货币", "Generations Chip", "世代特殊代币，用于兑换珍贵物资。", "Generations special chip for exclusive rewards."),
    ("generic_bot_chip", "通用机器人货币", "Generic Bot Chip", "通用机器人货币，用于兑换机器人相关资源。", "Generic bot chip used to exchange bot resources."),
    ("homeicon_alliance_help", "门战求助信标", "Alliance Help Request", "请求盟友协助，加速或恢复战力。", "Request help from alliance members."),
    ("icon_battlechip", "战斗货币", "Battle Chip", "在战斗竞技中获取的货币。", "Chips earned from combat and arena."),
    ("icon_multiple_rewards", "多重奖励宝箱", "Multiple Rewards Pack", "开启可获取多种丰富的补给资源。", "Open to receive multiple valuable rewards."),
    ("icon_pvpenergyfullrefill", "PvP全额体力充能", "PvP Full Energy Refill", "完全恢复所有的PvP体力。", "Completely refills PvP energy."),
    ("icon_pvpenergyhalfrefill", "PvP半额体力充能", "PvP Half Energy Refill", "恢复一半的PvP体力。", "Restores half of PvP energy."),
    ("icon_pvpraidchip", "突袭货币", "Raid Chip", "突袭战役中获取的专属代币。", "Chips earned from raid battles."),
    ("icon_pvpraidticket", "突袭门票", "Raid Ticket", "参与突袭战役所需的门票凭证。", "Ticket required to participate in raids."),
    ("icon_shield", "基地护盾", "Base Shield", "保护基地免受敌方突袭与掠夺。", "Protects your base from enemy raids."),
    ("icon_stamina", "战役体力充能", "Mission Energy Refill", "恢复剧情与战役探索体力。", "Refills mission energy for story quests."),
    ("icon_ticketgen", "入场门票", "Entry Ticket", "参加特殊活动副本的入场通行证。", "Pass required for special events."),
    ("icon_xp", "经验值强化", "XP Boost", "短时间内提升获得的经验值数量。", "Increases XP earned for a limited time."),
    ("icon_xpb1", "1阶经验值强化", "Tier 1 XP Boost", "提升获取的基础经验值加成。", "Tier 1 XP boost for bot progression."),
    ("icon_xpb2", "2阶经验值强化", "Tier 2 XP Boost", "提升获取的中级经验值加成。", "Tier 2 XP boost for bot progression."),
    ("icon_xpb3", "3阶经验值强化", "Tier 3 XP Boost", "提供最高额度的经验值获取加成。", "Tier 3 XP boost for bot progression."),
    ("mastery_core_tier1", "1阶精通核心", "Tier 1 Mastery Core", "用于解锁或升级1阶精通天赋技能。", "Core used to unlock Tier 1 masteries."),
    ("mastery_core_tier2", "2阶精通核心", "Tier 2 Mastery Core", "用于解锁或升级2阶精通天赋技能。", "Core used to unlock Tier 2 masteries."),
    ("mastery_core_tier4", "4阶精通核心", "Tier 4 Mastery Core", "用于解锁高阶强力精通天赋技能。", "Core used to unlock Tier 4 masteries."),
]

# Add Repairs: regular, alliance, raid (t1..t5) and repair groups (t1..t5)
for _t in range(1, 6):
    CONSUMABLE_ITEMS.append((f"icon_repair_t{_t}", f"{_t}阶单体修复药", f"Tier {_t} Repair Kit", f"恢复单体机器人{_t * 15}%的生命值。", f"Restores single bot HP by {_t * 15}%."))
    CONSUMABLE_ITEMS.append((f"icon_repairgroup_t{_t}", f"{_t}阶小队修复药", f"Tier {_t} Team Repair Kit", f"恢复全队所有机器人{_t * 12}%的生命值。", f"Restores team bots HP by {_t * 12}%."))
    CONSUMABLE_ITEMS.append((f"icon_repair_alliancet{_t}", f"{_t}阶门战单体修复药", f"Tier {_t} Alliance Repair Kit", f"门战专属：恢复单体机器人{_t * 15}%生命值。", f"Alliance War: Restores single bot HP by {_t * 15}%."))
    CONSUMABLE_ITEMS.append((f"icon_repairgroup_alliancet{_t}", f"{_t}阶门战小队修复药", f"Tier {_t} Alliance Team Repair Kit", f"门战专属：恢复小队所有机器人{_t * 12}%生命值。", f"Alliance War: Restores team bots HP by {_t * 12}%."))
    CONSUMABLE_ITEMS.append((f"icon_repair_raidt{_t}", f"{_t}阶突袭单体修复药", f"Tier {_t} Raid Repair Kit", f"突袭专属：恢复单体机器人{_t * 15}%生命值。", f"Raid: Restores single bot HP by {_t * 15}%."))
    CONSUMABLE_ITEMS.append((f"icon_repairgroup_raidt{_t}", f"{_t}阶突袭小队修复药", f"Tier {_t} Raid Team Repair Kit", f"突袭专属：恢复突袭小队机器人{_t * 12}%生命值。", f"Raid: Restores team bots HP by {_t * 12}%."))

# Add Revives: regular, alliance, raid (t1..t5) and revive groups (t1..t5)
for _t in range(1, 6):
    CONSUMABLE_ITEMS.append((f"icon_revive_t{_t}", f"{_t}阶单体复活药", f"Tier {_t} Revive", f"复活一名阵亡机器人并恢复其生命值。", f"Revives a knocked out bot."))
    CONSUMABLE_ITEMS.append((f"icon_revivegroup_t{_t}", f"{_t}阶小队复活药", f"Tier {_t} Team Revive", f"复活小队中所有阵亡机器人并恢复生命值。", f"Revives all knocked out bots in team."))
    CONSUMABLE_ITEMS.append((f"icon_revive_alliancet{_t}", f"{_t}阶门战单体复活药", f"Tier {_t} Alliance Revive", f"门战专属：复活一名阵亡机器人。", f"Alliance War: Revives a knocked out bot."))
    CONSUMABLE_ITEMS.append((f"icon_revivegroup_alliancet{_t}", f"{_t}阶门战小队复活药", f"Tier {_t} Alliance Team Revive", f"门战专属：复活小队所有阵亡机器人。", f"Alliance War: Revives all knocked out bots in team."))
    CONSUMABLE_ITEMS.append((f"icon_revive_raidt{_t}", f"{_t}阶突袭单体复活药", f"Tier {_t} Raid Revive", f"突袭专属：复活一名阵亡机器人。", f"Raid: Revives a knocked out bot."))
    CONSUMABLE_ITEMS.append((f"icon_revivegroup_raidt{_t}", f"{_t}阶突袭小队复活药", f"Tier {_t} Raid Team Revive", f"突袭专属：复活突袭小队所有阵亡机器人。", f"Raid: Revives all knocked out bots in team."))


def _build_program_store_item(item_id, htag, zh, en, zd, ed, category, lang="zh"):
    is_awaken = "awaken" in item_id
    sig_state = "d" if is_awaken else "a"
    redeemers = [
        {
            "type": "awk" if is_awaken else "skl",
            "data": "1",
            "quantity": 1,
        }
    ]
    item = {
        "version_id": "1",
        "name": item_id,
        "category": category,
        "title": zh if lang == "zh" else en,
        "desc": zd if lang == "zh" else ed,
        "image": f"redeemers/{item_id}",
        "enabled": True,
        "invmax": 999,
        "use_inv_scr": True,
        "use_on_hero": True,
        "sig_state": sig_state,
        "redeemers": redeemers,
    }
    if htag:
        item["h_tags"] = htag
    return item


def build_gamestore_data(lang="zh"):
    """Gamestore definitions with consumable items and programs for TFTF GameStoreManager."""
    consumable_items = [
        {
            "version_id": "1",
            "name": item_id,
            "category": "consumable",
            "title": zh if lang == "zh" else en,
            "desc": zd if lang == "zh" else ed,
            "image": f"redeemers/{item_id}",
            "enabled": True,
            "invmax": 999,
        }
        for item_id, zh, en, zd, ed in CONSUMABLE_ITEMS
    ]
    prog_in_consumable = [
        _build_program_store_item(item_id, htag, zh, en, zd, ed, "consumable", lang=lang)
        for item_id, htag, zh, en, zd, ed in PROGRAM_ITEMS
    ]
    prog_in_program = [
        _build_program_store_item(item_id, htag, zh, en, zd, ed, "program", lang=lang)
        for item_id, htag, zh, en, zd, ed in PROGRAM_ITEMS
    ]
    gacha_items = [
        # 高级水晶
        {
            "version_id": "1",
            "name": "gacha_crystal_uber_01_1",
            "category": "gacha",
            "title": "高级水晶 x1" if lang == "zh" else "Premium Crystal x1",
            "desc": "购买 1 个高级水晶" if lang == "zh" else "Buy 1 Premium Crystal",
            "image": "gacha/crystals/crystal_uber_bot",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_uber_01", "quantity": 1}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "cur", "data": "hc", "quantity": 100}]}],
        },
        {
            "version_id": "1",
            "name": "gacha_crystal_uber_01_10",
            "category": "gacha",
            "title": "高级水晶 x10" if lang == "zh" else "Premium Crystal x10",
            "desc": "购买 10 个高级水晶" if lang == "zh" else "Buy 10 Premium Crystals",
            "image": "gacha/crystals/crystal_uber_bot",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_uber_01", "quantity": 10}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "cur", "data": "hc", "quantity": 1000}]}],
        },
        # 经典水晶
        {
            "version_id": "1",
            "name": "gacha_crystal_generations_1",
            "category": "gacha",
            "title": "经典水晶 x1" if lang == "zh" else "Generations Crystal x1",
            "desc": "购买 1 个经典水晶" if lang == "zh" else "Buy 1 Generations Crystal",
            "image": "gacha/crystals/crystal_generation",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_generations", "quantity": 1}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "cur", "data": "hc", "quantity": 100}]}],
        },
        {
            "version_id": "1",
            "name": "gacha_crystal_generations_10",
            "category": "gacha",
            "title": "经典水晶 x10" if lang == "zh" else "Generations Crystal x10",
            "desc": "购买 10 个经典水晶" if lang == "zh" else "Buy 10 Generations Crystals",
            "image": "gacha/crystals/crystal_generation",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_generations", "quantity": 10}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "cur", "data": "hc", "quantity": 1000}]}],
        },
        # 特别水晶
        {
            "version_id": "1",
            "name": "gacha_crystal_spec_01_1",
            "category": "gacha",
            "title": "特别水晶 x1" if lang == "zh" else "Special Crystal x1",
            "desc": "购买 1 个特别水晶" if lang == "zh" else "Buy 1 Special Crystal",
            "image": "gacha/crystals/crystal_spec_bot_premium",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_spec_01", "quantity": 1}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "cur", "data": "hc", "quantity": 150}]}],
        },
        {
            "version_id": "1",
            "name": "gacha_crystal_spec_01_10",
            "category": "gacha",
            "title": "特别水晶 x10" if lang == "zh" else "Special Crystal x10",
            "desc": "购买 10 个特别水晶" if lang == "zh" else "Buy 10 Special Crystals",
            "image": "gacha/crystals/crystal_spec_bot_premium",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_spec_01", "quantity": 10}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "cur", "data": "hc", "quantity": 1500}]}],
        },
        # 高级碎片水晶
        {
            "version_id": "1",
            "name": "gacha_crystal_shards_premium",
            "category": "gacha",
            "title": "高级碎片兑换" if lang == "zh" else "Premium Shard Exchange",
            "desc": "消耗 2000 碎片兑换 1 个高级水晶" if lang == "zh" else "Exchange 2000 shards for 1 Premium Crystal",
            "image": "gacha/crystals/crystal_uber_bot",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_shards_premium", "quantity": 1}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "gf", "data": "crystal_shards_premium", "quantity": 2000}]}],
        },
        # 三星碎片水晶
        {
            "version_id": "1",
            "name": "gacha_crystal_shards_3star",
            "category": "gacha",
            "title": "三星碎片兑换" if lang == "zh" else "3-Star Shard Exchange",
            "desc": "消耗 1000 碎片兑换 1 个三星水晶" if lang == "zh" else "Exchange 1000 shards for 1 3-Star Crystal",
            "image": "gacha/crystals/crystal_spec_bot_3star",
            "enabled": True,
            "invmax": 999,
            "max_purchasable": 0,
            "redeemers": [{"type": "gs", "data": "crystal_shards_3star", "quantity": 1}],
            "pricings": [{"version_id": "1", "pricing_id": "1", "buy": [{"type": "gf", "data": "crystal_shards_3star", "quantity": 1000}]}],
        },
    ]
    return {
        "version_id": "1",
        "items": {
            # Including both standard consumables and programs ensures that any subsystem
            # querying "consumable" (e.g. InventoryHelper.GetConsumableInventory) finds them,
            # while subsystems explicitly querying "program" also find them.
            "consumable": consumable_items + prog_in_consumable,
            "program": prog_in_program,
            "gacha": gacha_items,
        },
        "inventory_config": {
            "use_inventory_max": True,
        },
    }


def build_gamestore_account_data(lang="zh"):
    """Wrap gamestore data for account_data so AutoRefreshAPI.OnRefreshData passes check & refresh."""
    store_data = build_gamestore_data(lang=lang)
    return {
        "check": "gamestore_v1",
        "refresh": 2147483647,
        "cache": False,
        "version_id": store_data["version_id"],
        "items": store_data["items"],
        "inventory_config": store_data["inventory_config"],
        "gamestore": store_data,
    }


def build_gamestore_autorefresh_result(lang="zh"):
    return {
        "check": "gamestore_v1",
        "refresh": 2147483647,
        "cache": False,
        "gamestore": build_gamestore_data(lang=lang),
    }


def build_gamestore_autorefresh_update(lang="zh"):
    res = build_gamestore_autorefresh_result(lang=lang)
    return {
        "name": "gamestore",
        "error": "",
        "check": res["check"],
        "locHash": "",
        "refresh": res["refresh"],
        "data": res["gamestore"],
        "gamestore": res["gamestore"],
        "cache": res["cache"],
    }


def build_inventory_items():
    """Return initial inventory dictionary containing 1 of each program and consumable."""
    inv = {}
    for item_id, *_ in PROGRAM_ITEMS + CONSUMABLE_ITEMS:
        inv[item_id] = 1
    return inv


def build_arena_events():
    return [
        {
            "_id": "arena_versus",
            "id": "arena_versus",
            "name": "arena_versus",
            "serverName": "arena_versus",
            "eventtype": "arena",
            "type": "arena",
            "comptype": "users",
            "priority": 100,
            "showscores": False,
            "state": "Running",
            "finalized": False,
            "paidOut": False,
            "start": 1,
            "end": 2147480000,
            "final": 2147483000,
            "estPayoutCompletion": 2147483000,
            "expSoon": 0,
            "minAllianceMembership": 0,
            "cdn": "",
            "lr": 0,
            "lb": "",
            "messaging": {
                "cdn": "",
                "name": "3V3 竞技切磋",
                "short": "3V3 竞技场",
                "long": "组建你的3人小队，与塞伯坦各路霸天虎/汽车人切磋对决！",
                "banner": "",
                "banner2": "",
                "color1": "#FFFFFF",
                "color2": "#FFFFFF"
            },
            "featured": [],
            "top": [],
            "local": [],
            "total": 0,
            "mustContribute": False,
            "sub_events": [],
            "modes": ["pvp"],
            "classes": {"whitelist": [], "blacklist": []},
            "rarity": {"whitelist": [], "blacklist": []},
            "arena": {
                "quickmatch": False,
                "teamSize": 3,
                "winStreakMax": 10,
                "winstreakMods": [1.0, 1.25, 1.5, 2.0, 3.0],
                "findOpponentCost": [],
                "newOpponentCost": [[], [], []],
                "fightRewardsWin": [],
                "fightRewardsLose": [],
                "seriesCompleteRewards": [[], [], []],
                "whitelist": {"classes": [], "rarity": []},
                "blacklist": {"classes": [], "rarity": []}
            },
            "milestones": {},
            "rankedprizes": {}
        }
    ]


def build_responses():
    """Regenerate roster responses and merge authored combat tuning into account data.

    Account data remains otherwise hand-tuned: only its ``missionsconfig`` member is
    replaced, leaving auth, resources, featured-hero, and tutorial data untouched.
    """
    env = lambda result: json.dumps({"error": None, "result": result},
                                     separators=(",", ":"))
    targets = {
        "GET__bcg_getLoginData.json": build_login_data(lang="zh"),
        "GET__bcg_getUserData.json": build_user_data(),
    }
    for fname, result in targets.items():
        path = os.path.join(RESP_DIR, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write(env(result))
        print(f"wrote {fname}  ({len(OWNED) if 'UserData' in fname else len(ROSTER)} entries)")

    events_refresh = {
        "events": build_arena_events(),
        "check": "offline-v1",
        "refresh": 0
    }
    with open(os.path.join(RESP_DIR, "GET__events_refresh.json"), "w", encoding="utf-8") as f:
        f.write(env(events_refresh))
    with open(os.path.join(RESP_DIR, "POST__events_refresh.json"), "w", encoding="utf-8") as f:
        f.write(env(events_refresh))
    print("wrote GET__events_refresh.json and POST__events_refresh.json")

    pvp_user_data = [
        {
            "pid": "arena_versus",
            "winStreak": 0,
            "wins": 0,
            "losses": 0,
            "longestStreak": 0,
            "findAttempts": 0
        }
    ]
    with open(os.path.join(RESP_DIR, "GET__pvp_get-login-data.json"), "w", encoding="utf-8") as f:
        f.write(env({"userData": pvp_user_data, "pvpUserData": pvp_user_data, "pvpMatchData": [], "duel": {}}))
    with open(os.path.join(RESP_DIR, "GET__pvp_get-user-data.json"), "w", encoding="utf-8") as f:
        f.write(env(pvp_user_data))
    with open(os.path.join(RESP_DIR, "POST__pvp_clear-invalid-teams.json"), "w", encoding="utf-8") as f:
        f.write(env({"pvpMatchData": []}))
    print("wrote GET__pvp_get-login-data.json, GET__pvp_get-user-data.json, POST__pvp_clear-invalid-teams.json")

    account_path = os.path.join(RESP_DIR, "GET__account_data.json")
    with open(account_path, encoding="utf-8") as f:
        account = json.load(f)
    account["result"]["missionsconfig"] = build_missions_account_data()
    account["result"]["inventory"] = build_inventory_items()
    account["result"]["gamestore"] = build_gamestore_account_data(lang="zh")
    account["result"]["buffs_cdn"] = ""
    account["result"]["buffs_config"] = build_buffs_config()
    account["result"]["buffs_set"] = build_buffs_set()
    account["result"]["buffs"] = {}
    account["result"]["events"] = events_refresh
    with open(account_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(account, separators=(",", ":")))
    print("updated GET__account_data.json missionsconfig, inventory, gamestore, buffs, events")

    post_account_path = os.path.join(RESP_DIR, "POST__account_data.json")
    if os.path.exists(post_account_path):
        with open(post_account_path, encoding="utf-8") as f:
            post_account = json.load(f)
        post_account["result"]["missionsconfig"] = build_missions_account_data()
        post_account["result"]["inventory"] = build_inventory_items()
        post_account["result"]["gamestore"] = build_gamestore_account_data(lang="zh")
        post_account["result"]["buffs_cdn"] = ""
        post_account["result"]["buffs_config"] = build_buffs_config()
        post_account["result"]["buffs_set"] = build_buffs_set()
        post_account["result"]["buffs"] = {}
        post_account["result"]["events"] = events_refresh
        with open(post_account_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(post_account, separators=(",", ":")))
        print("updated POST__account_data.json missionsconfig, inventory, gamestore, buffs, events")

    refresh_path = os.path.join(
        RESP_DIR, "GET__autorefresh_missionsconfig_refresh.json"
    )
    with open(refresh_path, "w", encoding="utf-8") as f:
        f.write(env(build_missions_autorefresh_result()))
    print("wrote GET__autorefresh_missionsconfig_refresh.json")

    export_bot_info_header()


def export_bot_info_header():
    """Generate tools/nativehook/bot_info.h from database / ROSTER data."""
    header_path = os.path.join(HERE, "..", "tools", "nativehook", "bot_info.h")
    lines = [
        "// Auto-generated from Server/tftf_database.db via gamedata.py. DO NOT EDIT DIRECTLY.",
        "#ifndef BOT_INFO_H",
        "#define BOT_INFO_H",
        "",
        "typedef struct {",
        "    const char* id;",
        "    int hp;",
        "    int atk;",
        "    int rating;",
        "    float crit_chance;",
        "    float crit_damage;",
        "    const char* klass;",
        "} EnemyStat;",
        "",
        "static const EnemyStat ENEMY_STATS[] = {",
    ]
    bots = sorted(ROSTER.keys())
    for bid in bots:
        faction, klass, star = ROSTER[bid]
        hp, atk = base_stats(bid, 6, 60)
        pi, _, _, _, _ = calculate_hero_rating(hp, atk, sig_lvl=100)
        cls_st = _CLASS_STATS.get(klass, {"crit_chance": 0.16, "crit_damage": 1.50})
        crit_chance = cls_st["crit_chance"]
        crit_damage = cls_st["crit_damage"]
        if bid in _BASE_STATS_OVERRIDE:
            crit_chance = _BASE_STATS_OVERRIDE[bid].get("crit_chance", crit_chance)
            crit_damage = _BASE_STATS_OVERRIDE[bid].get("crit_damage", crit_damage)
        lines.append(f'    {{ "{bid}", {hp}, {atk}, {pi}, {crit_chance:.2f}f, {crit_damage:.2f}f, "{klass}" }},')
    lines.append("};")
    lines.append(f"#define NUM_ENEMY_STATS {len(bots)}")
    lines.append("")
    lines.append("#endif // BOT_INFO_H")
    lines.append("")
    with open(header_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"wrote bot_info.h ({len(bots)} bots)")


if __name__ == "__main__":
    build_responses()
    print(f"roster: {len(ROSTER)} bots, {len(OWNED)} owned")

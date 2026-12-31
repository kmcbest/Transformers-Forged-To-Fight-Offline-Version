package gamedata

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"strings"
)

var artOverrides = map[string]string{
	"fte_optimus_gs_t3":           "optimus_gs",
	"fte_stars_gs_t3":             "stars_gs",
	"blaster_gs_leader2016":       "blastr_gs",
	"bumblebee_cin_dotm":          "bumbl_c",
	"bumblebee_gs_kabam":          "bumbl_gs",
	"cliffjumper_gs_kabam":        "cliffjump_gs",
	"dinobot_bw_kabam":            "dinob_bw",
	"drift_cin_aoe":               "drift_c",
	"grimlock_gs_mp08":            "griml_gs",
	"hotrod_cin_tlk":              "hotrod_c",
	"hound_cin_tlk":               "hound_c",
	"ironhide_cin_rotf":           "ironh_c_rotf",
	"ironhide_gs_kabam":           "ironh_gs",
	"mirage_gs_deluxe2016":        "mirag_gs",
	"optimusprimal_bw_mp32":       "oprimal_bw",
	"optimusprime_cin_tf":         "optimus_c_tf",
	"ratchet_gs_kabam":            "ratch_gs",
	"rhinox_gs_voyager2014":       "rhino_bw",
	"rodimusprime_gs_mp09":        "rodimus_gs",
	"sideswipe_gs":                "sides_gs",
	"sunstreaker_gs_deluxe2008":   "sunstreak_gs",
	"ultramagnus_gs_leader":       "ultram_gs",
	"wheeljack_gs_mp20":           "wheelj_gs",
	"windblade_gs":                "windb_gs",
	"barricade_cin_dotm":          "barri_c",
	"bludgeon_gs_rd20":            "bludge_gs",
	"bonecrusher_cin_rotf":        "bonec_c",
	"cyclonus_gs_uw06":            "cyclon_gs",
	"grindor_cin_rotf":            "grind_c_rotf",
	"kickback_gs_kabam":           "kickb_gs",
	"megatron_cin_rotf":           "megat_c",
	"megatron_gs_leader2015":      "megat_gs",
	"megatronus_gs_kabam":         "megatro_gs",
	"mixmaster_cin_rotf":          "mixma_c_rotf",
	"motormaster_gs_voyager2015":  "motor_gs",
	"necrotronus_gs_kabam":        "necro_gs",
	"nemesisprime_gs_voyager2015": "nemesis_gs",
	"ramjet_gs_kabam":             "ramj_gs",
	"scorponok_gs_voyager":        "scorp_gs",
	"sharkticon_gs_brawler":       "shark_braw_gs",
	"sharkticon_gs_demolition":    "shark_demo_gs",
	"sharkticon_gs_scout":         "shark_scou_gs",
	"sharkticon_gs_tactician":     "shark_tact_gs",
	"sharkticon_gs_tech":          "shark_tech_gs",
	"sharkticon_gs_warrior":       "shark_warr_gs",
	"shockwave_gs":                "shock_gs",
	"skywarp_gs_leader2015":       "skyw_gs",
	"soundwave_gs":                "soundw_gs",
	"starscream_gs":               "stars_gs",
	"tantrum_gs_kabam":            "tantr_gs",
	"thundercracker_gs_kabam":     "thunderc_gs",
	"waspinator_bw_deluxe2014":    "waspin_bw",
	"arcee_gs_deluxe2014":         "arcee_gs",
	"bumblebee_cin_tlk":           "bumbl_c_tlk",
	"cheetor_bw_mp34":             "cheetor_bw",
	"chromia_gs_kabam":            "chromia_gs",
	"deadend_gs_deluxe2015":       "deadend_gs",
	"galvatron_gs_voyager2016":    "galva_gs",
	"jazz_gs_deluxe2011":          "jazz_gs",
	"jetfire_gs_kabam":            "jetfire_gs",
	"megatron_bw_mp43":            "megat_bw",
	"optimusprime_gs_mp10":        "optimus_gs",
	"prowl_gs_mp17":               "prowl_gs",
	"slipstream_gs_kabam":         "slipstream_gs",
	"tronus_gs_kabam":             "tronus_gs",
}

func ArtBase(bid string) string {
	canonical := BaseBID(bid)
	if v, ok := artOverrides[canonical]; ok {
		return v
	}
	parts := strings.Split(canonical, "_")
	if len(parts) >= 2 {
		return parts[0] + "_" + parts[1]
	}
	return canonical
}

func ModelID(bid string) string {
	canonical := BaseBID(bid)
	if canonical == "fte_optimus_gs_t3" {
		return "optimusprime_gs_mp10"
	}
	if canonical == "fte_stars_gs_t3" {
		return "starscream_gs"
	}
	return canonical
}

func (e *Engine) BaseStats(bid string, rank, level int) Stats {
	entry := e.LookupRoster(bid)
	if e.IsMuseum {
		return e.StatAt(bid, entry.Star, 6, 60, 100)
	}
	if bid == "nemesisprime_gs_voyager2015" {
		if level >= 61 {
			return Stats{HP: 10500, Atk: 800}
		}
		r := maxInt(1, rank)
		l := maxInt(1, level)
		factor := (1.0 + 0.35*float64(r-1)) * (1.0 + 0.025*float64(l-1))
		return Stats{HP: int(10500.0 * factor), Atk: int(800.0 * factor)}
	}
	return e.StatAt(bid, entry.Star, rank, level, 0)
}

func (e *Engine) ChallengeHPMultiplier() float64 {
	if !e.IsMuseum {
		return 1.0
	}
	raw, err := os.ReadFile(filepath.Join(e.WorkDir, "launcher_settings.json"))
	if err != nil {
		return 10.0
	}
	var doc map[string]any
	if json.Unmarshal(raw, &doc) != nil {
		return 10.0
	}
	v := jsonFloat(doc["challenge_hp_multiplier"], 10.0)
	if v < 1.0 {
		return 1.0
	}
	return v
}

func (e *Engine) BuildBaseHeroDetailsScaled(reqHeroes []any, isChallenge bool) []any {
	out := make([]any, 0, len(reqHeroes))
	for _, raw := range reqHeroes {
		h, _ := raw.(map[string]any)
		if h == nil {
			h = map[string]any{}
		}
		bid, _ := h["bid"].(string)
		rank := jsonInt(h["rank"], 1)
		level := jsonInt(h["level"], 1)
		defaultSig := 0
		if bid == "SIG_TEST_DISABLED" {
			defaultSig = 1
		} else if e.IsMuseum {
			defaultSig = 100
		}
		sigLvl := defaultSig
		if sv, ok := h["sig_lvl"]; ok && sv != nil {
			sigLvl = jsonInt(sv, defaultSig)
		}

		stats := e.BaseStats(bid, rank, level)
		if isChallenge && e.IsMuseum && rank == 1 {
			mult := e.ChallengeHPMultiplier()
			atkMult := 1.0
			if mult <= 1.5 {
				atkMult = 0.8
			} else if mult >= 9.0 {
				atkMult = 1.25
			}
			stats = Stats{
				HP:  int(math.Ceil(float64(stats.HP) * mult)),
				Atk: int(math.Ceil(float64(stats.Atk) * atkMult)),
			}
		}

		cc, cr, cdBonus := e.CritStats(bid)
		rp := CalcRatingParts(stats.HP, stats.Atk, sigLvl)
		art := ArtBase(bid)
		mdl := ModelID(bid)
		defaultFlvl := 0
		if e.IsMuseum {
			defaultFlvl = 100
		}
		flvl := defaultFlvl
		if fv, ok := h["flvl"]; ok && fv != nil {
			flvl = jsonInt(fv, defaultFlvl)
		}
		cpw := ClassPowerForForge(e.LookupRoster(bid).Star, flvl)
		sigMods := []any{}
		if bid == "SIG_TEST_DISABLED" {
			sigMods = []any{"my_test_mod"}
		}
		detail := map[string]any{
			"bid":                  bid,
			"rank":                 rank,
			"level":                level,
			"sig_lvl":              sigLvl,
			"i":                    art,
			"img":                  art,
			"m":                    mdl,
			"mdl":                  mdl,
			"rating":               rp.Rating,
			"rating_hp":            rp.RHp,
			"max_hp":               stats.HP,
			"rating_attack":        rp.RAtk,
			"attack":               stats.Atk,
			"rating_hp_base":       rp.BaseHp,
			"rating_attack_base":   rp.BaseAtk,
			"health":               stats.HP,
			"armor":                0.0,
			"crit_chance":          cc,
			"crit_rate":            cr,
			"crit_damage":          cdBonus,
			"crit_dmg":             cdBonus,
			"block_proficiency":    0.5,
			"block_prof":           0.5,
			"perfect_block_chance": 0.0,
			"perfect_block":        0.0,
			"sig_ability":        sigLvl,
			"max_sig":            99,
			"res_crit_rate":      0.0,
			"res_crit_dmg":       0.0,
			"special_bonus":      0.0,
			"proj_bonus":         0.0,
			"cpw":                cpw,
			"class_power":        cpw,
			"armor_pen":          0.0,
			"block_pen":          0.0,
			"buff_type":          "none",
			"sbuff_type":         "none",
			"sig_mods":           sigMods,
			"stat_mods":          e.BotAbilities(bid),
			"buff_mods":          []any{},
			"special_attacks":    3,
			"user_owned":         true,
			"mana_gain":          1.0,
			"mana_start":         e.DiagMana,
			"synergyBonuses":     []any{},
			"pvpb":               map[string]any{},
		}
		out = append(out, detail)
	}
	return out
}

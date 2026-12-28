package gamedata

// Valid 3.1.0 AIPersonality names defined in Tuning/NewTuningAI.
const (
	AIPersonalityMeleeTank = "MeleeTank"
	AIPersonalityMelee     = "Melee"
	AIPersonalityBalanced  = "Balanced"
	AIPersonalityRanged    = "Ranged"
)

// botAIPersonalityMap assigns each of the 96 combat bots to one of the four
// native 3.1.0 AIPersonalities according to docs/AI_PERSONALITY_AND_TUNING_PLAN.md:
//   - MeleeTank: 22 bots
//   - Melee:     24 bots
//   - Balanced:  38 bots
//   - Ranged:    12 bots
var botAIPersonalityMap = map[string]string{
	// === A. MeleeTank (22) ===
	"motormaster_gs_voyager2015": AIPersonalityMeleeTank,
	"grimlock_gs_mp08":           AIPersonalityMeleeTank,
	"grindor_cin_rotf":           AIPersonalityMeleeTank,
	"ironhide_gs_kabam":          AIPersonalityMeleeTank,
	"optimusprimal_bw_mp32":      AIPersonalityMeleeTank,
	"optimusprime_cin_tf":        AIPersonalityMeleeTank,
	"optimusprime_sg_voyager2015": AIPersonalityMeleeTank,
	"tantrum_gs_kabam":           AIPersonalityMeleeTank,
	"thundercracker_gs_leader2015": AIPersonalityMeleeTank,
	"bugbite_gs_kabam":           AIPersonalityMeleeTank,
	"wildrider_gs_deluxe2016":    AIPersonalityMeleeTank,
	"brawl_gs":                   AIPersonalityMeleeTank,
	"hotlink_gs_leader2015":      AIPersonalityMeleeTank,
	"tarn_gs":                    AIPersonalityMeleeTank,
	"bonecrusher_cin_rotf":       AIPersonalityMeleeTank,
	"dinobot_bw_kabam":           AIPersonalityMeleeTank,
	"megatron_cin_rotf":          AIPersonalityMeleeTank,
	"megatronus_gs_kabam":        AIPersonalityMeleeTank,
	"ramjet_gs_deluxe2008":       AIPersonalityMeleeTank,
	"ultramagnus_sg_leader":      AIPersonalityMeleeTank,
	"strongarm_gs":               AIPersonalityMeleeTank,
	"sharkticon_gs_brawler":      AIPersonalityMeleeTank,

	// === B. Melee (24) ===
	"bludgeon_gs_rd20":          AIPersonalityMelee,
	"drift_cin_aoe":             AIPersonalityMelee,
	"windblade_gs":              AIPersonalityMelee,
	"cheetor_bw_transmetal":     AIPersonalityMelee,
	"sideswipe_cin_rotf":        AIPersonalityMelee,
	"sideswipe_gs":              AIPersonalityMelee,
	"barricade_cin_dotm":        AIPersonalityMelee,
	"bumblebee_gs_kabam":        AIPersonalityMelee,
	"bumblebee_cin_dotm":        AIPersonalityMelee,
	"breakdown_gs":              AIPersonalityMelee,
	"kickback_gs_kabam":         AIPersonalityMelee,
	"jazz_gs_twm05":             AIPersonalityMelee,
	"elita_one_gs":              AIPersonalityMelee,
	"dirge_gs_deluxe2008":       AIPersonalityMelee,
	"necrotronus_gs_kabam":      AIPersonalityMelee,
	"scorponok_bw_kabam":        AIPersonalityMelee,
	"sunstreaker_gs_deluxe2008": AIPersonalityMelee,
	"rodimusprime_gs_mp09":      AIPersonalityMelee,
	"deadend_gs_deluxe2015":     AIPersonalityMelee,
	"blackout_cin_tf":           AIPersonalityMelee,
	"novastorm_gs_leader2015":   AIPersonalityMelee,
	"thrust_gs_deluxe2008":      AIPersonalityMelee,
	"starscream_ghost_gs":       AIPersonalityMelee,
	"sharkticon_gs_warrior":     AIPersonalityMelee,

	// === C. Balanced (38) ===
	"fte_optimus_gs_t3":           AIPersonalityBalanced,
	"fte_stars_gs_t3":             AIPersonalityBalanced,
	"megatron_gs_leader2015":      AIPersonalityBalanced,
	"ultramagnus_gs_leader":       AIPersonalityBalanced,
	"blitzwing_gs":                AIPersonalityBalanced,
	"nautica_gs":                  AIPersonalityBalanced,
	"starsaber_gs_leader2014":     AIPersonalityBalanced,
	"solus_gs":                    AIPersonalityBalanced,
	"cyclonus_gs_uw06":            AIPersonalityBalanced,
	"chromia_gs_kabam":            AIPersonalityBalanced,
	"hotrod_cin_tlk":              AIPersonalityBalanced,
	"dragstrip_gs_deluxe2016":     AIPersonalityBalanced,
	"rhinox_gs_voyager2014":       AIPersonalityBalanced,
	"mirage_gs_deluxe2016":        AIPersonalityBalanced,
	"jetfire_gs_leader2014":       AIPersonalityBalanced,
	"lifeline_gs_deluxe2014":      AIPersonalityBalanced,
	"nemesisprime_gs_voyager2015": AIPersonalityBalanced,
	"soundblaster_gs_mp13b":       AIPersonalityBalanced,
	"slipstream_gs":               AIPersonalityBalanced,
	"swindle_gs":                  AIPersonalityBalanced,
	"ionstorm_gs_leader2015":      AIPersonalityBalanced,
	"sunstorm_gs_leader2015":      AIPersonalityBalanced,
	"blastoff_gs":                 AIPersonalityBalanced,
	"bitstream_gs_leader2015":     AIPersonalityBalanced,
	"wheeljack_gs_mp20":           AIPersonalityBalanced,
	"novastar_gs":                 AIPersonalityBalanced,
	"shadowstriker_gs":            AIPersonalityBalanced,
	"springer_gs":                 AIPersonalityBalanced,
	"swoop_gs_deluxe2008":         AIPersonalityBalanced,
	"vortex_gs":                   AIPersonalityBalanced,
	"prowl_gs_deluxe2016":         AIPersonalityBalanced,
	"arcee_gs_deluxe2014":         AIPersonalityBalanced,
	"ratchet_gs_kabam":            AIPersonalityBalanced,
	"sharkticon_gs_tactician":     AIPersonalityBalanced,
	"sharkticon_gs_kabam":         AIPersonalityBalanced,
	"sharkticon_gs_scout":         AIPersonalityBalanced,
	"sharkticon_gs_tech":          AIPersonalityBalanced,
	"sharkticon_gs_demolition":    AIPersonalityBalanced,

	// === D. Ranged (12) ===
	"hound_cin_tlk":            AIPersonalityRanged,
	"ironhide_cin_rotf":        AIPersonalityRanged,
	"galvatron_gs_voyager2016": AIPersonalityRanged,
	"blaster_gs_leader2016":    AIPersonalityRanged,
	"shockwave_gs":             AIPersonalityRanged,
	"soundwave_gs":             AIPersonalityRanged,
	"cliffjumper_gs_kabam":     AIPersonalityRanged,
	"mixmaster_cin_rotf":       AIPersonalityRanged,
	"waspinator_gs_deluxe":     AIPersonalityRanged,
	"skywarp_gs_leader2015":    AIPersonalityRanged,
	"acidstorm_gs_leader2015":  AIPersonalityRanged,
	"onslaught_gs":             AIPersonalityRanged,
}

// botAIPersonalityAliases maps legacy/alternate character IDs that occasionally
// appear in story boards or older payloads to their canonical personality.
var botAIPersonalityAliases = map[string]string{
	"optimusprime_gs_mp10":     AIPersonalityBalanced,
	"starscream_gs":            AIPersonalityBalanced,
	"waspinator_bw_deluxe2014": AIPersonalityRanged,
	"ramjet_gs_kabam":          AIPersonalityMeleeTank,
	"thundercracker_gs_kabam":  AIPersonalityMeleeTank,
	"jetfire_gs_kabam":         AIPersonalityBalanced,
	"prowl_gs_mp17":            AIPersonalityBalanced,
	"jazz_gs_deluxe2011":       AIPersonalityMelee,
	"slipstream_gs_kabam":      AIPersonalityBalanced,
	"bumblebee_cin_tlk":        AIPersonalityMelee,
	"cheetor_bw_mp34":          AIPersonalityMelee,
}

// BotAIPersonality returns the 3.1.0 AIPersonality name for a bot ID (with or
// without progression star suffixes like _1s.._5s). Unknown bots default to Balanced.
func BotAIPersonality(bid string) string {
	canonical := BaseBID(bid)
	if p, ok := botAIPersonalityMap[canonical]; ok {
		return p
	}
	if p, ok := botAIPersonalityAliases[canonical]; ok {
		return p
	}
	return AIPersonalityBalanced
}

// applyBoardAIPersonalities replaces baked default/"Ranged" aiPer overrides on
// story board enemies with each bot's assigned AIPersonality.
func applyBoardAIPersonalities(board *StoryBoard) {
	if board == nil {
		return
	}
	for _, col := range board.Grid {
		for _, tile := range col {
			if tile == nil {
				continue
			}
			ents, ok := tile["entities"].(map[string]any)
			if !ok {
				continue
			}
			for entKey, rawEnt := range ents {
				ent, ok := rawEnt.(map[string]any)
				if !ok {
					continue
				}
				charID, _ := ent["character"].(string)
				if charID == "" {
					charID, _ = ent["key"].(string)
				}
				if charID == "" {
					charID = entKey
				}
				if charID == "" {
					continue
				}
				cur, _ := ent["aiPer"].(string)
				if cur == "" || cur == "default" || cur == "Default" || cur == AIPersonalityRanged {
					ent["aiPer"] = BotAIPersonality(charID)
				}
			}
		}
	}
}

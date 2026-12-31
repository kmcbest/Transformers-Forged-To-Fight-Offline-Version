package gamedata

import (
	"encoding/json"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"

	"tftf-server/internal/store"
)

type RosterEntry struct {
	BID     string
	Faction string
	Klass   string
	Star    int
}

type Stats struct {
	HP  int
	Atk int
}

type BotCombatStats struct {
	CC float64 `json:"cc"`
	CD float64 `json:"cd"`
}

// CritRatingConstantA matches 3.1.0 TuningGameplay.Instance.CritRatingConstant_A (default 111f).
const CritRatingConstantA = 111.0

type RatingParts struct {
	Rating  int
	RHp     int
	RAtk    int
	BaseHp  int
	BaseAtk int
}

type UIProfile struct {
	Sig []string `json:"sig"`
	UI  []string `json:"ui"`
}

type ModuleCatalogItem struct {
	ID          string `json:"id"`
	DefaultStar int    `json:"default_star"`
}

type SparkRecipeItem struct {
	K string `json:"k"`
	T int    `json:"t"`
	N int    `json:"n"`
}

type UpgradeCurves struct {
	XP           map[string]map[string][]int               `json:"xp"`
	RankupSparks map[string]map[string][]SparkRecipeItem   `json:"rankup_sparks"`
}

type CustomStoriesIndex struct {
	ImportedQIDs     []string                     `json:"importedQids"`
	ProgressionOrder []string                     `json:"progressionOrder"`
	UnlockAll        bool                         `json:"unlockAll"`
	QuestRewards     map[string]QuestRewardConfig `json:"questRewards"`
}

type QuestRewardConfig struct {
	OreTierMax      int            `json:"oreTierMax"`
	OreCount        int            `json:"oreCount"`
	SparkTier       int            `json:"sparkTier"`
	SparkCount      int            `json:"sparkCount"`
	XPWin           int            `json:"xpWin"`
	XPBoss          int            `json:"xpBoss"`
	RepairCount     int            `json:"repairCount"`
	TeamRepairCount int            `json:"teamRepairCount"`
	ReviveCount     int            `json:"reviveCount"`
	FirstSparks     map[string]int `json:"firstSparks"`
	MasterySparks   map[string]int `json:"masterySparks"`
	FirstCrystals   map[string]int `json:"firstCrystals"`
	MasteryCrystals map[string]int `json:"masteryCrystals"`
	FirstPrograms   map[string]int `json:"firstPrograms"`
	MasteryPrograms map[string]int `json:"masteryPrograms"`
}

type CampaignConfig struct {
	Active string `json:"active"`
	Bot    string `json:"bot"`
}

type Engine struct {
	WorkDir     string
	Edition     string
	IsMuseum    bool
	DiagMana    int
	RosterList  []RosterEntry
	RosterMap   map[string]RosterEntry
	ExactStats  map[string]Stats
	CombatStats map[string]BotCombatStats
	Curves      UpgradeCurves
	UIProfiles  map[string]UIProfile
	Modules     []ModuleCatalogItem
	StoryIndex  CustomStoriesIndex
	Campaign    CampaignConfig
	ProbeKeys   []string
	EvoItemIDs  []string

	// Stage 1B preloaded quest tables
	CompiledStories  map[string]*CompiledStory
	arrivalMu        sync.RWMutex
	arrivalRand      *rand.Rand
	daily            *dailyCache
	QuestTerrain     QuestTerrainTable
	StoryScenery     map[string][]SceneryPiece
	EventProgression any
	QuestListBytes   []byte

	// Stage 2A preloaded forge tables
	ForgeTables map[string][]int

	// Stage 3 preloaded base tables
	BaseActiveDefault     []byte
	BaseActiveTemplate    string
	BaseDefaultPlacements map[string]any
	BaseSockets           map[string]BaseSocket
	BaseRelics            map[string]BaseRelicInfo

	// Masteries catalog (Server/data/masteries_catalog.json)
	Masteries *MasteryCatalog

	// System announcement / patch-note mails (Server/data/system_mails.json)
	SystemMails []SystemMail
}

func Load(workDir, edition string) *Engine {
	isMuseum := edition == "museum"
	e := &Engine{
		WorkDir:    workDir,
		Edition:    edition,
		IsMuseum:   isMuseum,
		DiagMana:   parseDiagManaStart(),
		RosterMap:   make(map[string]RosterEntry),
		ExactStats:  exactBotStatsTable(),
		CombatStats: make(map[string]BotCombatStats),
		UIProfiles:  make(map[string]UIProfile),
	}

	serverDir := filepath.Join(workDir, "Server")
	dataDir := filepath.Join(serverDir, "data")

	// Filter hard-coded roster by Server/data/bot_stats.json when present so release builds
	// that strip beta-only bots (e.g. novastar_gs / springer_gs / shadowstriker_gs) from JSON
	// never emit orphan userHero entries without matching loginData blueprints.
	var allowedBots map[string]json.RawMessage
	if err := readJSONFile(filepath.Join(dataDir, "bot_stats.json"), &allowedBots); err != nil {
		allowedBots = nil
	} else {
		for bid, raw := range allowedBots {
			var cs BotCombatStats
			if json.Unmarshal(raw, &cs) == nil && (cs.CC > 0 || cs.CD > 0) {
				e.CombatStats[bid] = cs
			}
		}
	}

	rawRoster := buildRoster(isMuseum)
	e.RosterList = make([]RosterEntry, 0, len(rawRoster))
	for _, r := range rawRoster {
		if len(allowedBots) > 0 {
			if _, ok := allowedBots[r.BID]; !ok {
				continue
			}
		}
		e.RosterList = append(e.RosterList, r)
		e.RosterMap[r.BID] = r
	}
	e.EvoItemIDs = buildEvoItemIDs()

	_ = readJSONFile(filepath.Join(dataDir, "upgrade_curves.json"), &e.Curves)
	_ = readJSONFile(filepath.Join(dataDir, "ui_profiles.json"), &e.UIProfiles)
	_ = readJSONFile(filepath.Join(serverDir, "mods_catalog.json"), &e.Modules)
	_ = readJSONFile(filepath.Join(dataDir, "custom_stories_index.json"), &e.StoryIndex)
	_ = readJSONFile(filepath.Join(dataDir, "campaign.json"), &e.Campaign)

	if e.Campaign.Active != "" {
		var batches map[string]struct {
			Rows map[string]json.RawMessage `json:"rows"`
		}
		if err := readJSONFile(filepath.Join(dataDir, "campaign_batches.json"), &batches); err == nil {
			if b, ok := batches[e.Campaign.Active]; ok {
				for k := range b.Rows {
					e.ProbeKeys = append(e.ProbeKeys, k)
				}
			}
		}
	}

	e.loadQuestData(serverDir, dataDir)
	e.loadForgeData(dataDir)
	e.loadSystemMails(dataDir)
	e.loadBaseData()
	e.loadMasteryData(dataDir)
	return e
}

func readJSONFile(path string, dst any) error {
	raw, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return json.Unmarshal(raw, dst)
}

func parseDiagManaStart() int {
	v, err := strconv.Atoi(strings.TrimSpace(os.Getenv("TFTF_DIAG_MANA_START")))
	if err != nil || v <= 0 {
		return 0
	}
	if v > 1 {
		return 1
	}
	return v
}

func BaseBID(bid string) string {
	if len(bid) > 3 && (strings.HasSuffix(bid, "_1s") || strings.HasSuffix(bid, "_2s") || strings.HasSuffix(bid, "_3s") || strings.HasSuffix(bid, "_4s") || strings.HasSuffix(bid, "_5s")) {
		return bid[:len(bid)-3]
	}
	return bid
}

func BIDStar(bid string) int {
	switch {
	case strings.HasSuffix(bid, "_1s"):
		return 1
	case strings.HasSuffix(bid, "_2s"):
		return 2
	case strings.HasSuffix(bid, "_3s"):
		return 3
	case strings.HasSuffix(bid, "_4s"):
		return 4
	default:
		return 5
	}
}

func MaxRankForStar(star int) int {
	switch {
	case star <= 1:
		return 2
	case star == 2:
		return 3
	case star == 3:
		return 4
	case star == 4:
		return 5
	default:
		return 6
	}
}

func ProgressionStarterBots() []string {
	return []string{
		"fte_optimus_gs_t3_1s",
		"fte_optimus_gs_t3_2s",
		"ratchet_gs_kabam_1s",
		"ratchet_gs_kabam_2s",
		"ironhide_cin_rotf_1s",
		"ironhide_cin_rotf_2s",
	}
}

func (e *Engine) DefaultTeam() []string {
	if e.IsMuseum {
		return []string{"optimusprime_cin_tf", "optimusprimal_bw_mp32", "megatron_gs_leader2015"}
	}
	return []string{"fte_optimus_gs_t3_2s", "ratchet_gs_kabam_2s", "ironhide_cin_rotf_2s"}
}

func (e *Engine) RosterHasBID(bid string) bool {
	_, ok := e.RosterMap[BaseBID(bid)]
	return ok
}

func (e *Engine) ResolveTeam(team []string) []string {
	if len(team) == 0 || len(team) > 5 {
		return e.DefaultTeam()
	}
	for _, bid := range team {
		if !e.RosterHasBID(bid) {
			return e.DefaultTeam()
		}
	}
	return team
}

func (e *Engine) LookupRoster(bid string) RosterEntry {
	canonical := BaseBID(bid)
	star := BIDStar(bid)
	if r, ok := e.RosterMap[canonical]; ok {
		s := star
		if canonical == bid {
			s = r.Star
		}
		return RosterEntry{BID: bid, Faction: r.Faction, Klass: r.Klass, Star: s}
	}
	return RosterEntry{BID: bid, Faction: "decepticon", Klass: "tact", Star: star}
}

func (e *Engine) OwnedBots(st *store.Store) []string {
	if e.IsMuseum {
		out := make([]string, 0, len(e.RosterList))
		for _, r := range e.RosterList {
			if r.BID != "fte_marissa_t1" {
				out = append(out, r.BID)
			}
		}
		return out
	}
	return st.LoadOwnedBots(ProgressionStarterBots())
}

func roundPos(v float64) int {
	return int(v + 0.5)
}

func ceilPos(v float64) int {
	i := int(v)
	if float64(i) < v {
		return i + 1
	}
	return i
}

func lnPosInt(n int) float64 {
	if n <= 1 {
		return 0.0
	}
	x := float64(n)
	k := 0
	for x >= 2.0 {
		x /= 2.0
		k++
	}
	t := (x - 1.0) / (x + 1.0)
	t2 := t * t
	t3 := t * t2
	t5 := t3 * t2
	t7 := t5 * t2
	t9 := t7 * t2
	return float64(k)*0.6931471805599453 + 2.0*(t+t3/3.0+t5/5.0+t7/7.0+t9/9.0)
}

func roundSig4(n int) int {
	switch {
	case n <= 9999:
		return n
	case n <= 99999:
		return ((n + 5) / 10) * 10
	case n <= 999999:
		return ((n + 50) / 100) * 100
	default:
		return ((n + 500) / 1000) * 1000
	}
}

func CalcRatingParts(hp, atk, sigLvl int) RatingParts {
	baseHP := ceilPos(float64(hp) * 0.075)
	baseAtk := atk
	sigBonus := 0.0
	if sigLvl > 0 {
		sigBonus = 0.035 * lnPosInt(sigLvl)
	}
	rHP := baseHP
	rAtk := baseAtk
	if sigLvl > 0 {
		rHP += ceilPos(float64(baseHP) * sigBonus)
		rAtk += ceilPos(float64(baseAtk) * sigBonus)
	}
	return RatingParts{
		Rating:  roundSig4(rHP + rAtk),
		RHp:     rHP,
		RAtk:    rAtk,
		BaseHp:  baseHP,
		BaseAtk: baseAtk,
	}
}

func starHPRatio(star int) float64 {
	switch {
	case star <= 1:
		return 0.0625
	case star == 2:
		return 0.125
	case star == 3:
		return 0.25
	case star == 4:
		return 0.5
	default:
		return 1.0
	}
}

func starAtkRatio(star int) float64 {
	switch {
	case star <= 1:
		return 1.0 / 12.0
	case star == 2:
		return 1.0 / 6.0
	case star == 3:
		return 1.0 / 3.0
	case star == 4:
		return 2.0 / 3.0
	default:
		return 1.0
	}
}

func rankLevelStartMult(rank int) float64 {
	switch {
	case rank <= 1:
		return 1.0
	case rank == 2:
		return 1.63
	case rank == 3:
		return 2.33
	case rank == 4:
		return 3.03
	case rank == 5:
		return 3.73
	default:
		return 4.43
	}
}

func rankLevelEndMult(rank int) float64 {
	switch {
	case rank <= 1:
		return 1.63
	case rank == 2:
		return 2.33
	case rank == 3:
		return 3.03
	case rank == 4:
		return 3.73
	case rank == 5:
		return 4.43
	default:
		return 5.20
	}
}

func LevelMult(rank, level int) float64 {
	r := clampInt(rank, 1, 6)
	lmax := 10 * r
	l := clampInt(level, 1, lmax)
	ms := rankLevelStartMult(r)
	me := rankLevelEndMult(r)
	return ms + (float64(l-1)/float64(lmax-1))*(me-ms)
}

func starHP(star int) int {
	switch star {
	case 2:
		return 1800
	case 3:
		return 2700
	case 4:
		return 4100
	case 5:
		return 42000
	default:
		return 1150
	}
}

func starAtk(star int) int {
	switch star {
	case 2:
		return 300
	case 3:
		return 430
	case 4:
		return 610
	case 5:
		return 2300
	default:
		return 210
	}
}

func classHPMult(klass string) float64 {
	switch klass {
	case "braw":
		return 1.25
	case "scou":
		return 0.85
	case "demo":
		return 1.1
	case "warr":
		return 0.95
	case "tech":
		return 1.05
	default:
		return 1.0
	}
}

func classAtkMult(klass string) float64 {
	switch klass {
	case "braw":
		return 0.9
	case "scou":
		return 1.15
	case "demo":
		return 1.05
	case "warr":
		return 1.2
	case "tech":
		return 0.95
	default:
		return 1.0
	}
}

func (e *Engine) StatAt(bid string, star, rank, level, flvl int) Stats {
	s := clampInt(star, 1, 5)
	r := clampInt(rank, 1, 6)
	f := clampInt(flvl, 0, 100)
	if exact, ok := e.ExactStats[BaseBID(bid)]; ok && exact.HP > 0 && exact.Atk > 0 {
		if s == 5 && r == 6 && level >= 60 && f == 100 {
			return exact
		}
		baseHP5 := float64(roundPos(float64(exact.HP) / 6.76))
		baseAtk5 := float64(roundPos(float64(exact.Atk) / 6.76))
		scale := LevelMult(r, level) * (1.0 + 0.003*float64(f))
		return Stats{
			HP:  roundPos(baseHP5 * starHPRatio(s) * scale),
			Atk: roundPos(baseAtk5 * starAtkRatio(s) * scale),
		}
	}
	entry := e.LookupRoster(bid)
	scale := LevelMult(r, level) * (1.0 + 0.003*float64(f))
	return Stats{
		HP:  roundPos(float64(starHP(s)) * classHPMult(entry.Klass) * scale),
		Atk: roundPos(float64(starAtk(s)) * classAtkMult(entry.Klass) * scale),
	}
}

func (e *Engine) HeroXPToNext(star, rank, level int) int {
	capLvl := 10 * maxInt(1, rank)
	if level >= capLvl {
		return 0
	}
	stKey := strconv.Itoa(clampInt(star, 1, 5))
	rkKey := strconv.Itoa(clampInt(rank, 1, MaxRankForStar(star)))
	items := e.Curves.XP[stKey][rkKey]
	if len(items) == 0 {
		return 0
	}
	idx := clampInt(level, 1, len(items)-1)
	return items[idx]
}

func (e *Engine) BotAbilities(bid string) []string {
	canonical := BaseBID(bid)
	if e.Campaign.Active != "" {
		if canonical == e.Campaign.Bot {
			out := make([]string, len(e.ProbeKeys))
			copy(out, e.ProbeKeys)
			return out
		}
		return []string{}
	}
	switch canonical {
	case "arcee_gs_deluxe2014":
		return []string{"arcee_headshot_direct", "arcee_headshot_dot", "arcee_headshot_rush", "arcee_sp1_trick_shot", "arcee_s2_bleed", "arcee_sp3_snipe_direct", "arcee_sp3_snipe_bleed", "gp_evade_callout"}
	case "motormaster_gs_voyager2015":
		return []string{"motormaster_dash_unstoppable", "motormaster_dash_unstoppable_vfx", "motormaster_sp2_unstoppable", "motormaster_sp2_unstoppable_vfx", "motormaster_heavy_atk_debuff", "motormaster_heavy_armor_break", "motormaster_heavy_power_debuff", "motormaster_sp1_power_burn", "motormaster_sp3_atk_debuff", "motormaster_sp3_ram_armor", "motormaster_sp3_power_debuff"}
	case "ironhide_cin_rotf":
		return []string{"ironhide_missile_burn", "ironhide_missile_burn_stack", "ironhide_missile_crit", "ironhide_struck_crit_dmg", "ironhide_sp1_stun", "ironhide_s2_crit_dmg", "ironhide_s3_burn"}
	default:
		return []string{}
	}
}

// CritStats returns the 3.1.0 PlayerAttributes crit values for a bot:
//   - critChance: base crit chance in [0, 1] (e.g. 0.16, 0.24, 0.08)
//   - critRate:   critChance * CritRatingConstantA (111f), consumed by TFBCGAttributeData ("crit_rate"/"cr")
//   - critDamageBonus: max(0, cd - 1.0), because 3.1.0 PlayerAttributes.GetCritDamageMultiplier
//     computes 1f + max(0, CritDamage - oppCritDamageResist) (so 0.50 -> 1.50x total crit damage).
func (e *Engine) CritStats(bid string) (critChance, critRate, critDamageBonus float64) {
	canonical := BaseBID(bid)
	cc := 0.0
	cd := 0.0
	if cs, ok := e.CombatStats[canonical]; ok {
		cc = cs.CC
		cd = cs.CD
	}
	if cc <= 0 || cd <= 0 {
		klass := e.LookupRoster(canonical).Klass
		switch klass {
		case "scou":
			if cc <= 0 {
				cc = 0.24
			}
			if cd <= 0 {
				cd = 1.50
			}
		case "braw":
			if cc <= 0 {
				cc = 0.08
			}
			if cd <= 0 {
				cd = 1.30
			}
		default:
			if cc <= 0 {
				cc = 0.16
			}
			if cd <= 0 {
				cd = 1.50
			}
		}
	}
	critChance = math.Round(cc*10000) / 10000
	critRate = math.Round(cc*CritRatingConstantA*100) / 100
	critDamageBonus = math.Max(0.0, math.Round((cd-1.0)*10000)/10000)
	return critChance, critRate, critDamageBonus
}

// ClassPowerForForge computes the authoritative Forge-scaled class power multiplier.
// Fandom TFTF formula:
//   - 1-star: cannot forge (fixed 1.0)
//   - 2-star: 0.75 (FLv 0) -> 1.10 (FLv 75) -> 1.25 (FLv 100, dupe-unlocked)
//   - 3..5-star: 1.00 (FLv 0) -> 1.50 (FLv 75) -> 1.6667 (~167% at FLv 100)
func ClassPowerForForge(star, flvl int) float64 {
	if star <= 1 {
		return 1.0
	}
	f := clampInt(flvl, 0, 100)
	if star == 2 {
		if f <= 75 {
			return 0.75 + (float64(f)/75.0)*0.35
		}
		return 1.10 + (float64(f-75)/25.0)*0.15
	}
	return 1.0 + float64(f)/150.0
}

func (e *Engine) buildHeroEntryFullXP(bid string, star, rank, level, xp, xpNext, sigLvl, flvl, mfl int) map[string]any {
	stats := e.StatAt(bid, star, rank, level, flvl)
	cc, cr, cdBonus := e.CritStats(bid)
	rp := CalcRatingParts(stats.HP, stats.Atk, sigLvl)
	reqXP := 0
	if xpNext > 0 {
		reqXP = maxInt(0, xpNext-xp)
	}
	reqFxp := 0
	if flvl < mfl {
		reqFxp = 100
	}
	return map[string]any{
		"entity_type":          "bot",
		"bid":                  bid,
		"rank":                 rank,
		"level":                level,
		"sig_lvl":              sigLvl,
		"required_xp":          reqXP,
		"max_xp":               xpNext,
		"stamina":              100,
		"stamina_ts":           0,
		"stamina_full_ts":      0,
		"stt":                  "",
		"max_hp":               stats.HP,
		"attack":               stats.Atk,
		"armor":                0.0,
		"crit_chance":          cc,
		"crit_rate":            cr,
		"crit_damage":          cdBonus,
		"block_proficiency":    0.5,
		"perfect_block_chance": 0.0,
		"rating":               rp.Rating,
		"rating_attack":        rp.RAtk,
		"rating_hp":            rp.RHp,
		"rating_attack_base":   rp.BaseAtk,
		"rating_hp_base":       rp.BaseHp,
		"special_attacks":      3,
		"stat_mods":            e.BotAbilities(bid),
		"sig_mods":             []string{},
		"buff_mods":            []string{},
		"pvpb":                 map[string]any{},
		"exc":                  map[string]any{},
		"mana_gain":            1.0,
		"mana_start":           e.DiagMana,
		"cpw":                  ClassPowerForForge(star, flvl),
		"class_power":          ClassPowerForForge(star, flvl),
		"flvl":                 flvl,
		"req_fxp":              reqFxp,
		"max_fxp":              100,
		"mfl":                  mfl,
	}
}

func (e *Engine) BuildSavedHeroEntry(bid string, allProg map[string]store.HeroProgress) map[string]any {
	if e.IsMuseum {
		return e.buildHeroEntryFullXP(bid, 5, 6, 60, 0, 0, 100, 100, 100)
	}
	prog, ok := allProg[bid]
	if !ok {
		prog = store.HeroProgress{Rank: 1, Level: 1, XP: 0, SigLvl: 0}
	}
	entry := e.LookupRoster(bid)
	xpNext := e.HeroXPToNext(entry.Star, prog.Rank, prog.Level)
	return e.buildHeroEntryFullXP(bid, entry.Star, prog.Rank, prog.Level, prog.XP, xpNext, prog.SigLvl, 0, 75)
}

func (e *Engine) AttachUIProfile(hero map[string]any) {
	bid, _ := hero["bid"].(string)
	prof, ok := e.UIProfiles[BaseBID(bid)]
	if !ok {
		return
	}
	sig := prof.Sig
	if sig == nil {
		sig = []string{}
	}
	hero["sig_mods"] = sig
	existing, _ := hero["stat_mods"].([]string)
	merged := make([]string, 0, len(existing)+len(prof.UI))
	merged = append(merged, existing...)
	merged = append(merged, prof.UI...)
	hero["stat_mods"] = merged
}

func (e *Engine) moduleUserEntry(mod ModuleCatalogItem) map[string]any {
	star := mod.DefaultStar
	if star < 1 {
		star = 5
	}
	// Maxed & fully forged module baseline for Museum Edition (rank 5 / level 50 / sig 100 / forge 100).
	hp := 18500
	atk := 1450
	if star <= 4 {
		hp = 14000
		atk = 1100
	}
	rating := CalcRatingParts(hp, atk, 100).Rating
	return map[string]any{
		"entity_type":        "tower",
		"bid":                mod.ID,
		"rank":               5,
		"level":              50,
		"sig_lvl":            100,
		"required_xp":        0,
		"max_xp":             100,
		"stamina":            100,
		"stamina_ts":         0,
		"stamina_full_ts":    0,
		"stt":                "",
		"max_hp":             hp,
		"attack":             atk,
		"rating":             rating,
		"rating_attack":      atk / 2,
		"rating_hp":          hp / 2,
		"rating_attack_base": atk / 2,
		"rating_hp_base":     hp / 2,
		"special_attacks":    0,
		"pvpb":               map[string]any{},
		"exc":                map[string]any{},
		"mana_gain":          1.0,
		"mana_start":         0,
		"flvl":               100,
		"req_fxp":            0,
		"max_fxp":            100,
		"mfl":                100,
	}
}

func (e *Engine) BuildHeroEntryWithForge(st *store.Store, bid string, allProg map[string]store.HeroProgress) map[string]any {
	if e.IsMuseum {
		return e.BuildSavedHeroEntry(bid, allProg)
	}
	prog, ok := allProg[bid]
	if !ok {
		prog = store.HeroProgress{Rank: 1, Level: 1, XP: 0, SigLvl: 0}
	}
	entry := e.LookupRoster(bid)
	xpNext := e.HeroXPToNext(entry.Star, prog.Rank, prog.Level)
	fst := st.ReadForgeState(bid)
	h := e.buildHeroEntryFullXP(bid, entry.Star, prog.Rank, prog.Level, prog.XP, xpNext, prog.SigLvl, fst.Flvl, fst.Mfl)
	need := e.forgePtsAt(entry.Star, fst.Flvl)
	if need <= 0 {
		need = 100
	}
	h["max_fxp"] = need
	if fst.Flvl >= fst.Mfl {
		h["req_fxp"] = 0
	} else {
		h["req_fxp"] = maxInt(0, need-fst.Fxp)
	}
	return h
}

func (e *Engine) BuildUserData(st *store.Store) map[string]any {
	allProg := st.LoadAllHeroProgress()
	heroHPs := st.LoadQuestHeroHPs()

	team := e.ResolveTeam(st.GetSavedQuestTeam())
	raidTeam := e.ResolveTeam(st.GetSavedRaidTeam(e.DefaultTeam()))
	ownedBids := e.OwnedBots(st)

	heroes := make([]map[string]any, 0, len(ownedBids)+len(e.Modules))
	for _, bid := range ownedBids {
		h := e.BuildHeroEntryWithForge(st, bid, allProg)
		e.AttachUIProfile(h)
		heroes = append(heroes, h)
	}
	if e.IsMuseum {
		for _, mod := range e.Modules {
			heroes = append(heroes, e.moduleUserEntry(mod))
		}
	}

	buildSavedTeam := func(sid string, bids []string) map[string]any {
		entries := make([]map[string]any, 0, len(bids))
		for _, bid := range bids {
			entries = append(entries, e.BuildHeroEntryWithForge(st, bid, allProg))
		}
		return map[string]any{"sid": sid, "heroes": entries}
	}

	buildActiveTeam := func(aid string, bids []string) map[string]any {
		hMap := make(map[string]any, len(bids))
		for _, bid := range bids {
			h := e.BuildHeroEntryWithForge(st, bid, allProg)
			if !e.IsMuseum {
				hp := 1.0
				if savedHP, ok := heroHPs[bid]; ok {
					hp = savedHP
				}
				h["hp"] = hp
			}
			hMap[bid] = h
		}
		return map[string]any{
			"aid":    aid,
			"type":   "pve",
			"modes":  []string{"PvE"},
			"heroes": hMap,
			"expire": 0,
		}
	}

	activeTeams := make([]map[string]any, 0, len(e.StoryIndex.ImportedQIDs)+12)
	if e.IsMuseum {
		activeQIDs := []string{"1.1.1", "2.1.1", "2.2.1", "2.3.1", "2.3.2", "2.4.1", "1.1.2"}
		for _, iq := range e.StoryIndex.ImportedQIDs {
			if iq != "" {
				activeQIDs = append(activeQIDs, iq)
			}
		}
		for _, qid := range activeQIDs {
			activeTeams = append(activeTeams, buildActiveTeam(qid+"-0", team))
		}
		for _, mq := range []string{"1.1.3", "1.1.4", "1.1.6", "1.1.7"} {
			activeTeams = append(activeTeams, buildActiveTeam(mq+"-0", team))
		}
		activeTeams = append(activeTeams, buildActiveTeam("1.1.5-0", []string{"rodimusprime_gs_mp09"}))
		activeTeams = append(activeTeams, buildActiveTeam("custom_arena", team))
	} else {
		stState := st.LoadState()
		if stState.ActiveQID != "" {
			inProgress := false
			for _, pos := range stState.Positions {
				if pos.QID == stState.ActiveQID && !e.IsQuestFinalBossCompleted(pos) {
					inProgress = true
					break
				}
			}
			if inProgress {
				activeTeams = append(activeTeams, buildActiveTeam(stState.ActiveQID+"-0", team))
			}
		}
	}

	// Include any currently active Away Mission team and Base Defender team so hero locks survive restarts.
	activeTeams = append(activeTeams, e.AwayActiveTeams(st, time.Now().Unix())...)
	if baseTeam := e.BaseDefenderActiveTeam(st); baseTeam != nil {
		activeTeams = append(activeTeams, baseTeam)
	}

	savedEvos, hasEvos := st.LoadEvoCounts()
	bp := make(map[string]int, len(e.EvoItemIDs))
	for _, id := range e.EvoItemIDs {
		if hasEvos {
			bp[id] = savedEvos[id]
		} else {
			bp[id] = startingEvoCount(id)
		}
	}

	return map[string]any{
		"userData": map[string]any{
			"blueprintsMax": 500,
			"teamSizeMax":   5,
			"teamCountMax":  5,
		},
		"updates": map[string]any{
			"heroes":      heroes,
			"savedTeams":  []map[string]any{buildSavedTeam("0", team), buildSavedTeam("ava-attack", raidTeam)},
			"activeTeams": activeTeams,
			"inventory":   map[string]any{"bp": bp},
		},
		"deletes": map[string]any{},
	}
}

func buildEvoItemIDs() []string {
	ids := make([]string, 0, 75)
	for tier := 1; tier <= 5; tier++ {
		ts := strconv.Itoa(tier)
		ids = append(ids, "ore_generic_t"+ts, "spark_generic_t"+ts, "spark_alpha_t"+ts)
	}
	for _, name := range []string{"brawler", "tactician", "scout", "demolitions", "warrior", "tech"} {
		for tier := 1; tier <= 5; tier++ {
			ts := strconv.Itoa(tier)
			ids = append(ids, "ore_"+name+"_t"+ts, "spark_"+name+"_t"+ts)
		}
	}
	return ids
}

func startingEvoCount(id string) int {
	generic := []int{30, 15, 8, 3, 1}
	basicSparks := []int{18, 4, 2, 1, 0}
	alphaSparks := []int{2, 0, 0, 0, 0}
	classOre := []int{10, 5, 0, 0, 0}
	classSparks := []int{6, 4, 2, 2, 0}
	for tier := 1; tier <= 5; tier++ {
		ts := strconv.Itoa(tier)
		if id == "ore_generic_t"+ts {
			return generic[tier-1]
		}
		if id == "spark_generic_t"+ts {
			return basicSparks[tier-1]
		}
		if id == "spark_alpha_t"+ts {
			return alphaSparks[tier-1]
		}
		for _, name := range []string{"brawler", "tactician", "scout", "demolitions", "warrior", "tech"} {
			if id == "ore_"+name+"_t"+ts {
				return classOre[tier-1]
			}
			if id == "spark_"+name+"_t"+ts {
				return classSparks[tier-1]
			}
		}
	}
	return 0
}

func clampInt(v, lo, hi int) int {
	if v < lo {
		return lo
	}
	if v > hi {
		return hi
	}
	return v
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

var _ = math.Abs

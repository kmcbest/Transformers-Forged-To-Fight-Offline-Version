package gamedata

import (
	"fmt"
	"math"
	"math/rand"
	"sort"
	"strings"
	"time"

	"tftf-server/internal/store"
)

const awaySetTTL int64 = 14400 // 4 hours auto-rotation window

type awayClassSpec struct {
	ClientClass string // matches CharacterMetaData.Class enum name
	SparkWord   string // matches spark_<word>_t{1,2,3}
	ZhName      string
}

var awayClassSpecs = []awayClassSpec{
	{ClientClass: "braw", SparkWord: "brawler", ZhName: "斗士"},
	{ClientClass: "demo", SparkWord: "demolitions", ZhName: "爆破"},
	{ClientClass: "scou", SparkWord: "scout", ZhName: "侦查"},
	{ClientClass: "tact", SparkWord: "tactician", ZhName: "战术"},
	{ClientClass: "tech", SparkWord: "tech", ZhName: "科技"},
	{ClientClass: "warr", SparkWord: "warrior", ZhName: "战士"},
}

func normalizeAwayClassCode(s string) string {
	switch strings.ToLower(strings.TrimSpace(s)) {
	case "braw", "brawler":
		return "braw"
	case "demo", "demolitions", "demolition":
		return "demo"
	case "scou", "scout":
		return "scou"
	case "tact", "tactician":
		return "tact"
	case "tech":
		return "tech"
	case "warr", "warrior":
		return "warr"
	default:
		return ""
	}
}

// AwayBuildingLevel returns the Away Team building visual tier (1..3) for a given XP.
// Client GameboardBuilder resolves z_bldg_away_team_{lvlB1:00}, where only 00..03 prefabs exist.
func AwayBuildingLevel(xp int) int {
	if xp < 0 {
		xp = 0
	}
	lvl := 1 + xp/500
	if lvl > 3 {
		lvl = 3
	}
	return lvl
}

// AwayBuildingXP returns the player's persisted Away Team building XP.
func (e *Engine) AwayBuildingXP(st *store.Store) int {
	if e.IsMuseum {
		return 5000
	}
	return st.LoadAwayState().BuildingXP
}

// computePlayerTopAvgPI computes the average PI of the player's top 3 bots (floor 300).
func (e *Engine) computePlayerTopAvgPI(st *store.Store) int {
	owned := e.OwnedBots(st)
	if len(owned) == 0 {
		return 300
	}
	allProg := st.LoadAllHeroProgress()
	pis := make([]int, 0, len(owned))
	for _, bid := range owned {
		h := e.BuildHeroEntryWithForge(st, bid, allProg)
		pi := heroEntryPI(h)
		if pi > 0 {
			pis = append(pis, pi)
		}
	}
	if len(pis) == 0 {
		return 300
	}
	sort.Sort(sort.Reverse(sort.IntSlice(pis)))
	n := len(pis)
	if n > 3 {
		n = 3
	}
	sum := 0
	for i := 0; i < n; i++ {
		sum += pis[i]
	}
	avg := sum / n
	if avg < 300 {
		avg = 300
	}
	return avg
}

func heroEntryPI(h map[string]any) int {
	if h == nil {
		return 0
	}
	for _, key := range []string{"rating", "hr"} {
		if v, ok := h[key].(int); ok && v > 0 {
			return v
		}
		if v, ok := h[key].(float64); ok && v > 0 {
			return int(v)
		}
	}
	return 0
}

// awayBuildingBonuses returns (durationMult, currencyMult) for Away Team building level (1..3):
//   Lv1: 1.00x duration, 1.00x gold & bot chips
//   Lv2: 0.85x duration (-15%), 1.15x gold & bot chips (+15%), higher Epic/Legendary odds
//   Lv3: 0.70x duration (-30%), 1.30x gold & bot chips (+30%), guaranteed >=1 Epic/Legendary slot
func awayBuildingBonuses(lvl int) (durMult, curMult float64) {
	switch {
	case lvl >= 3:
		return 0.70, 1.30
	case lvl == 2:
		return 0.85, 1.15
	default:
		return 1.00, 1.00
	}
}

func scaleAwayDuration(baseSec int, durMult float64) int {
	if durMult >= 0.999 {
		return baseSec
	}
	scaled := int(math.Round(float64(baseSec)*durMult/30.0)) * 30
	if scaled < 60 {
		scaled = 60
	}
	return scaled
}

func scaleAwayCurrencyRewards(in []store.AwayRedeemer, curMult float64) []store.AwayRedeemer {
	if curMult <= 1.001 {
		return in
	}
	out := make([]store.AwayRedeemer, len(in))
	for i, r := range in {
		if r.T == "res" && (r.N == "sc" || r.N == "generic_bot_chip") && r.Q > 0 {
			r.Q = int(math.Round(float64(r.Q)*curMult/10.0)) * 10
		}
		out[i] = r
	}
	return out
}

func (e *Engine) generateAwayMission(seq int, rarity string, avgTopPI, bldgLvl int, rng *rand.Rand) store.AwayMissionRecord {
	cls := awayClassSpecs[rng.Intn(len(awayClassSpecs))]
	cls2 := awayClassSpecs[(rng.Intn(len(awayClassSpecs)-1)+1)%len(awayClassSpecs)]
	if cls2.ClientClass == cls.ClientClass {
		cls2 = awayClassSpecs[(0+1)%len(awayClassSpecs)]
	}

	var (
		name       string
		durSec     int
		botsReq    int
		minMult    float64
		maxMult    float64
		syn        []string
		br         []store.AwayRedeemer
		sr         []store.AwayRedeemer
		buildingXP int
	)

	switch rarity {
	case "Common":
		durSec = 5 * 60
		botsReq = 1 + rng.Intn(2) // 1..2
		minMult, maxMult = 0.45, 0.85
		syn = []string{cls.ClientClass}
		buildingXP = 50
		br = []store.AwayRedeemer{
			{T: "res", N: "sc", Q: 1500},
			{T: "res", N: "generic_bot_chip", Q: 120},
		}
		if rng.Intn(2) == 0 {
			name = "基础补给巡逻"
			sr = []store.AwayRedeemer{
				{T: "hevl", N: "spark_generic_t1", Q: 1},
				{T: "gs", N: "crystal_premium_bot", Q: 1},
			}
		} else {
			name = cls.ZhName + "火种侦察"
			sr = []store.AwayRedeemer{
				{T: "hevl", N: "spark_" + cls.SparkWord + "_t1", Q: 1},
				{T: "res", N: "generic_bot_chip", Q: 160},
			}
		}

	case "Uncommon":
		durSec = 15 * 60
		botsReq = 2
		minMult, maxMult = 0.60, 1.00
		syn = []string{cls.ClientClass}
		buildingXP = 100
		br = []store.AwayRedeemer{
			{T: "res", N: "sc", Q: 3000},
			{T: "res", N: "generic_bot_chip", Q: 240},
		}
		if rng.Intn(2) == 0 {
			name = cls.ZhName + "火种回收"
			sr = []store.AwayRedeemer{
				{T: "hevl", N: "spark_generic_t1", Q: 2},
				{T: "hevl", N: "spark_" + cls.SparkWord + "_t1", Q: 1},
				{T: "gs", N: "crystal_premium_bot", Q: 1},
			}
		} else {
			name = "3星碎片搜寻"
			sr = []store.AwayRedeemer{
				{T: "gf", N: "crystal_3star_bot", Q: 250},
				{T: "res", N: "generic_bot_chip", Q: 300},
				{T: "hevl", N: "spark_generic_t2", Q: 1},
			}
		}

	case "Rare":
		durSec = 30 * 60
		botsReq = 2 + rng.Intn(2) // 2..3
		minMult, maxMult = 0.75, 1.15
		syn = []string{cls.ClientClass, cls2.ClientClass}
		buildingXP = 180
		br = []store.AwayRedeemer{
			{T: "res", N: "sc", Q: 6000},
			{T: "res", N: "generic_bot_chip", Q: 440},
		}
		switch rng.Intn(3) {
		case 0:
			name = "进阶火种远征"
			sr = []store.AwayRedeemer{
				{T: "hevl", N: "spark_generic_t2", Q: 1},
				{T: "hevl", N: "spark_" + cls.SparkWord + "_t2", Q: 1},
				{T: "hevl", N: "spark_alpha_t1", Q: 1},
			}
		case 1:
			name = "3星战力强化"
			sr = []store.AwayRedeemer{
				{T: "gf", N: "crystal_3star_bot", Q: 450},
				{T: "inv", N: "generic_sig_3s", Q: 1},
				{T: "res", N: "generic_bot_chip", Q: 400},
			}
		default:
			name = "4星残片探索"
			sr = []store.AwayRedeemer{
				{T: "gf", N: "crystal_4star_bot", Q: 180},
				{T: "hevl", N: "spark_" + cls.SparkWord + "_t2", Q: 1},
				{T: "gs", N: "crystal_premium_bot", Q: 1},
			}
		}

	case "Epic":
		durSec = 60 * 60
		botsReq = 3
		minMult, maxMult = 0.90, 1.35
		syn = []string{cls.ClientClass, cls2.ClientClass}
		buildingXP = 280
		br = []store.AwayRedeemer{
			{T: "res", N: "sc", Q: 12000},
			{T: "res", N: "generic_bot_chip", Q: 760},
		}
		switch rng.Intn(3) {
		case 0:
			name = "高阶火种护航"
			sr = []store.AwayRedeemer{
				{T: "hevl", N: "spark_generic_t3", Q: 1},
				{T: "hevl", N: "spark_" + cls.SparkWord + "_t2", Q: 2},
				{T: "hevl", N: "spark_alpha_t1", Q: 1},
				{T: "res", N: "generic_bot_chip", Q: 600},
			}
		case 1:
			name = "3星觉醒行动"
			sr = []store.AwayRedeemer{
				{T: "inv", N: "generic_awaken_3s", Q: 1},
				{T: "inv", N: "generic_sig_3s", Q: 2},
				{T: "gf", N: "crystal_3star_bot", Q: 600},
				{T: "res", N: "generic_bot_chip", Q: 600},
			}
		default:
			name = "4星核心奇袭"
			sr = []store.AwayRedeemer{
				{T: "gf", N: "crystal_4star_bot", Q: 350},
				{T: "inv", N: "generic_sig_4s", Q: 1},
				{T: "hevl", N: "spark_alpha_t2", Q: 1},
				{T: "res", N: "generic_bot_chip", Q: 600},
			}
		}

	default: // Legendary
		rarity = "Legendary"
		durSec = 2 * 60 * 60
		botsReq = 3
		minMult, maxMult = 1.05, 1.55
		syn = []string{cls.ClientClass, cls2.ClientClass}
		buildingXP = 400
		br = []store.AwayRedeemer{
			{T: "res", N: "sc", Q: 25000},
			{T: "res", N: "generic_bot_chip", Q: 1200},
		}
		switch rng.Intn(3) {
		case 0:
			name = "终极火种远征"
			sr = []store.AwayRedeemer{
				{T: "hevl", N: "spark_generic_t3", Q: 1},
				{T: "hevl", N: "spark_" + cls.SparkWord + "_t3", Q: 1},
				{T: "hevl", N: "spark_alpha_t2", Q: 1},
				{T: "gf", N: "crystal_4star_bot", Q: 400},
			}
		case 1:
			name = "4星觉醒特派"
			sr = []store.AwayRedeemer{
				{T: "inv", N: "generic_awaken_4s", Q: 1},
				{T: "inv", N: "generic_sig_4s", Q: 2},
				{T: "gf", N: "crystal_5star_bot", Q: 150},
			}
		default:
			name = "5星密令远征"
			sr = []store.AwayRedeemer{
				{T: "gf", N: "crystal_5star_bot", Q: 250},
				{T: "gf", N: "crystal_4star_bot", Q: 500},
				{T: "hevl", N: "spark_alpha_t2", Q: 1},
				{T: "res", N: "generic_bot_chip", Q: 1000},
			}
		}
	}

	durMult, curMult := awayBuildingBonuses(bldgLvl)
	durSec = scaleAwayDuration(durSec, durMult)
	br = scaleAwayCurrencyRewards(br, curMult)
	sr = scaleAwayCurrencyRewards(sr, curMult)

	basePI := float64(avgTopPI * botsReq)
	minPI := int(math.Round(basePI*minMult/10.0)) * 10
	maxPI := int(math.Round(basePI*maxMult/10.0)) * 10
	if minPI < 100 {
		minPI = 100
	}
	if maxPI <= minPI+100 {
		maxPI = minPI + 200
	}

	return store.AwayMissionRecord{
		ID:             fmt.Sprintf("away_m_%d", seq),
		Name:           name,
		Rarity:         rarity,
		DurationSec:    durSec,
		CompletionTime: 0,
		Status:         "INACTIVE",
		BotsRequired:   botsReq,
		MinPI:          minPI,
		MaxPI:          maxPI,
		SynergyClasses: syn,
		BaseRewards:    br,
		SuccessRewards: sr,
		BuildingXP:     buildingXP,
	}
}

func pickAwayRarities(count, bldgLvl int, rng *rand.Rand) []string {
	// Scale rarity spread by Away Building tier (1..3):
	//   Lv1: balanced Common..Legendary
	//   Lv2: higher Epic/Legendary probability
	//   Lv3: higher tiers overall + guaranteed >=1 Epic/Legendary in a 4-mission set
	slots := make([]string, 0, count)
	hasHigh := false
	for i := 0; i < count; i++ {
		var rar string
		switch i {
		case 0:
			if bldgLvl >= 3 {
				if rng.Intn(3) == 0 {
					rar = "Common"
				} else {
					rar = "Uncommon"
				}
			} else if rng.Intn(2) == 0 {
				rar = "Common"
			} else {
				rar = "Uncommon"
			}
		case 1:
			if bldgLvl >= 2 && rng.Intn(4) > 0 {
				rar = "Rare"
			} else if rng.Intn(3) == 0 {
				rar = "Uncommon"
			} else {
				rar = "Rare"
			}
		case 2:
			r := rng.Intn(100)
			epicCut := 55
			if bldgLvl == 2 {
				epicCut = 70
			} else if bldgLvl >= 3 {
				epicCut = 80
			}
			if r < epicCut {
				rar = "Epic"
			} else {
				rar = "Rare"
			}
		default:
			r := rng.Intn(100)
			legCut := 60
			if bldgLvl == 2 {
				legCut = 70
			} else if bldgLvl >= 3 {
				legCut = 80
			}
			if r < legCut {
				rar = "Legendary"
			} else {
				rar = "Epic"
			}
		}
		if rar == "Epic" || rar == "Legendary" {
			hasHigh = true
		}
		slots = append(slots, rar)
	}
	if bldgLvl >= 3 && count > 0 && !hasHigh {
		slots[count-1] = "Epic"
	}
	return slots
}

// EnsureAwayState loads or generates the current Away Mission set (4 missions).
func (e *Engine) EnsureAwayState(st *store.Store, now int64, forceRefresh bool) store.AwayState {
	cur := st.LoadAwayState()
	needsGen := forceRefresh || cur.SetID == "" || len(cur.Missions) == 0 || cur.Expiry <= now
	if !needsGen {
		// Also auto-regenerate if every single mission in the set is already completed.
		allDone := true
		for _, m := range cur.Missions {
			if m.Status == "INACTIVE" || m.Status == "ACTIVE" {
				allDone = false
				break
			}
		}
		if allDone {
			needsGen = true
		}
	}
	if !needsGen {
		return cur
	}

	rng := rand.New(rand.NewSource(time.Now().UnixNano() + int64(cur.Seq)*7919))
	avgTopPI := e.computePlayerTopAvgPI(st)

	// Keep any currently ACTIVE mission intact; replace all non-active slots.
	kept := make([]store.AwayMissionRecord, 0, 4)
	for _, m := range cur.Missions {
		if m.Status == "ACTIVE" {
			kept = append(kept, m)
		}
	}
	need := 4 - len(kept)
	if need < 0 {
		need = 0
	}
	bldgLvl := AwayBuildingLevel(cur.BuildingXP)
	if e.IsMuseum {
		bldgLvl = 3
	}
	rarities := pickAwayRarities(need, bldgLvl, rng)
	seq := cur.Seq
	for _, rar := range rarities {
		seq++
		kept = append(kept, e.generateAwayMission(seq, rar, avgTopPI, bldgLvl, rng))
	}

	cur.Seq = seq
	cur.SetID = fmt.Sprintf("away_set_%d_%d", now, seq)
	cur.TTL = awaySetTTL
	cur.Expiry = now + awaySetTTL
	cur.Missions = kept
	_ = st.SaveAwayState(cur)
	return cur
}

func normalizeAwayItemName(name string) string {
	// Self-heal legacy persisted saves that wrote spark_demolition_t* (missing 's').
	if strings.HasPrefix(name, "spark_demolition_t") {
		return "spark_demolitions_t" + strings.TrimPrefix(name, "spark_demolition_t")
	}
	return name
}

func awayRedeemerList(in []store.AwayRedeemer) []map[string]any {
	out := make([]map[string]any, 0, len(in))
	for _, r := range in {
		rt := r.T
		if rt == "itm" {
			rt = "inv"
		}
		m := map[string]any{"t": rt, "q": r.Q}
		if r.N != "" {
			m["n"] = normalizeAwayItemName(r.N)
		}
		out = append(out, m)
	}
	return out
}

func awayMissionToWire(m store.AwayMissionRecord) map[string]any {
	syn := make([]string, 0, len(m.SynergyClasses))
	for _, raw := range m.SynergyClasses {
		if code := normalizeAwayClassCode(raw); code != "" {
			syn = append(syn, code)
		}
	}
	botsReq := m.BotsRequired
	if botsReq < 1 {
		botsReq = 1
	}
	var rewardExpiry int64
	if m.CompletionTime > 0 {
		rewardExpiry = m.CompletionTime + 3*86400
	}
	return map[string]any{
		"id":      m.ID,
		"n":       m.Name,
		"rar":     m.Rarity,
		"t":       m.DurationSec,
		"ts":      m.CompletionTime,
		"expiry":  rewardExpiry,
		"status":  m.Status,
		"min_pi":  m.MinPI,
		"max_pi":  m.MaxPI,
		"syn":     syn,
		"erq":     []map[string]any{{"t": "tl", "q": botsReq}},
		"srq":     []any{},
		"sc":      []any{},
		"br":      awayRedeemerList(m.BaseRewards),
		"sr":      awayRedeemerList(m.SuccessRewards),
		"rewards": awayRedeemerList(m.AwardedRewards),
	}
}

// AwayObjectivesPayload builds the "objectives" payload expected by ObjectivesManager.OnData.
func (e *Engine) AwayObjectivesPayload(st *store.Store, now int64) map[string]any {
	cur := e.EnsureAwayState(st, now, false)
	objs := make([]map[string]any, 0, len(cur.Missions))
	for _, m := range cur.Missions {
		objs = append(objs, awayMissionToWire(m))
	}
	// Client ObjectiveTypeCollection.IsValid requires Upcoming.Count > 0.
	upcomingSet := map[string]any{
		"id":         cur.SetID + "_next",
		"expiry":     cur.Expiry + cur.TTL,
		"ttl":        cur.TTL,
		"objectives": []any{},
	}
	return map[string]any{
		"away": map[string]any{
			"current": map[string]any{
				"id":         cur.SetID,
				"expiry":     cur.Expiry,
				"ttl":        cur.TTL,
				"objectives": objs,
			},
			"upcoming": []any{upcomingSet},
		},
	}
}

// AwayActiveTeams builds BCGUserActiveTeam entries for any currently ACTIVE Away Mission.
func (e *Engine) AwayActiveTeams(st *store.Store, now int64) []map[string]any {
	cur := st.LoadAwayState()
	allProg := st.LoadAllHeroProgress()
	out := make([]map[string]any, 0, 1)
	for _, m := range cur.Missions {
		if m.Status != "ACTIVE" || len(m.HeroIDs) == 0 {
			continue
		}
		hMap := make(map[string]any, len(m.HeroIDs))
		for _, bid := range m.HeroIDs {
			hMap[bid] = e.BuildHeroEntryWithForge(st, bid, allProg)
		}
		exp := m.CompletionTime
		if exp < now+86400 {
			exp = now + 86400
		}
		out = append(out, map[string]any{
			"aid":    "away_" + m.ID,
			"type":   "away",
			"modes":  []string{"Away"},
			"heroes": hMap,
			"expire": exp,
		})
	}
	return out
}

func (e *Engine) calcAwayTeamPI(st *store.Store, heroIDs []string, synClasses []string) int {
	synSet := make(map[string]bool, len(synClasses))
	for _, c := range synClasses {
		if code := normalizeAwayClassCode(c); code != "" {
			synSet[code] = true
		}
	}
	allProg := st.LoadAllHeroProgress()
	total := 0
	for _, bid := range heroIDs {
		h := e.BuildHeroEntryWithForge(st, bid, allProg)
		pi := heroEntryPI(h)
		if pi <= 0 {
			pi = 200
		}
		clsCode := normalizeAwayClassCode(e.LookupRoster(bid).Klass)
		if clsCode != "" && synSet[clsCode] {
			pi += int(float64(pi) * 0.50)
		}
		total += pi
	}
	return total
}

func objectivesRefreshAsync() map[string]any {
	return map[string]any{
		"component": "ObjectivesManager",
		"channel":   "",
		"message":   "refresh",
		"payload":   map[string]any{"immediate": true},
	}
}

// ActivateAwayMission starts an Away Mission, locking the selected heroes.
func (e *Engine) ActivateAwayMission(st *store.Store, missionID string, heroIDs []string, now int64) map[string]any {
	cur := e.EnsureAwayState(st, now, false)

	// Enforce single concurrent Away Mission.
	for _, m := range cur.Missions {
		if m.Status == "ACTIVE" {
			return map[string]any{"error": "away_already_active", "result": nil}
		}
	}

	idx := -1
	for i := range cur.Missions {
		if cur.Missions[i].ID == missionID {
			idx = i
			break
		}
	}
	if idx < 0 {
		return map[string]any{"error": "invalid_mission", "result": nil}
	}
	m := &cur.Missions[idx]
	if m.Status != "INACTIVE" {
		return map[string]any{"error": "mission_not_inactive", "result": nil}
	}
	if len(heroIDs) != m.BotsRequired {
		return map[string]any{"error": "ID_OBJECTIVES_INVALID_ACTIVATE_DATA", "result": nil}
	}
	if !e.IsMuseum {
		baseDefs := e.BaseDefenderBIDs(st)
		for _, hid := range heroIDs {
			if baseDefs[hid] {
				return map[string]any{"error": "hero_on_base", "result": nil}
			}
		}
	}

	teamPI := e.calcAwayTeamPI(st, heroIDs, m.SynergyClasses)
	pct := 0.0
	if teamPI >= m.MaxPI {
		pct = 1.0
	} else if teamPI > m.MinPI && m.MaxPI > m.MinPI {
		pct = float64(teamPI-m.MinPI) / float64(m.MaxPI-m.MinPI)
	}
	if pct <= 0 {
		// Allow activation if client already passed its own PI check (e.g. slight synergy/mastery diff).
		pct = 0.25
	}

	m.Status = "ACTIVE"
	m.CompletionTime = now + int64(m.DurationSec)
	m.HeroIDs = append([]string(nil), heroIDs...)
	m.SuccessPct = pct
	_ = st.SaveAwayState(cur)

	activeTeams := e.AwayActiveTeams(st, now)
	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"id":     m.ID,
			"status": m.Status,
			"ts":     m.CompletionTime,
		},
		"async": []map[string]any{
			{
				"component": "BCGManager",
				"channel":   "",
				"message":   "heroes-updated",
				"payload": map[string]any{
					"result": map[string]any{
						"updates": map[string]any{
							"activeTeams": activeTeams,
						},
					},
				},
			},
			objectivesRefreshAsync(),
		},
	}
}

// CancelAwayMission aborts an active Away Mission and immediately unlocks its heroes.
func (e *Engine) CancelAwayMission(st *store.Store, missionID string, now int64) map[string]any {
	cur := e.EnsureAwayState(st, now, false)
	idx := -1
	for i := range cur.Missions {
		if cur.Missions[i].ID == missionID {
			idx = i
			break
		}
	}
	if idx < 0 {
		return map[string]any{"error": "invalid_mission", "result": nil}
	}
	m := &cur.Missions[idx]
	aid := "away_" + m.ID
	m.Status = "INACTIVE"
	m.CompletionTime = 0
	m.HeroIDs = nil
	m.SuccessPct = 0
	_ = st.SaveAwayState(cur)

	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"success": false,
			"rewards": []any{},
		},
		"async": []map[string]any{
			{
				"component": "BCGManager",
				"channel":   "",
				"message":   "heroes-updated",
				"payload": map[string]any{
					"result": map[string]any{
						"deletes": map[string]any{
							"activeTeams": []map[string]any{{"aid": aid}},
						},
					},
				},
			},
			objectivesRefreshAsync(),
		},
	}
}

// CompleteAwayMission claims a finished Away Mission, grants rewards, and unlocks heroes.
func (e *Engine) CompleteAwayMission(st *store.Store, missionID string, now int64) map[string]any {
	cur := e.EnsureAwayState(st, now, false)
	idx := -1
	for i := range cur.Missions {
		if cur.Missions[i].ID == missionID {
			idx = i
			break
		}
	}
	if idx < 0 {
		return map[string]any{"error": "invalid_mission", "result": nil}
	}
	m := &cur.Missions[idx]
	if m.Status == "SUCCESS" || m.Status == "FAILED" {
		// Idempotent replay: return settled result without double-granting rewards so double-taps never flash "FAILED".
		return map[string]any{
			"error": nil,
			"result": map[string]any{
				"success": m.Status == "SUCCESS",
				"rewards": awayRedeemerList(m.AwardedRewards),
			},
		}
	}
	if m.Status != "ACTIVE" {
		return map[string]any{"error": "mission_not_active", "result": nil}
	}
	if now+2 < m.CompletionTime {
		return map[string]any{"error": "mission_not_complete", "result": nil}
	}

	rng := rand.New(rand.NewSource(time.Now().UnixNano()))
	success := m.SuccessPct >= 0.999 || rng.Float64() <= m.SuccessPct

	awarded := make([]store.AwayRedeemer, 0, len(m.BaseRewards)+len(m.SuccessRewards))
	awarded = append(awarded, m.BaseRewards...)
	if success {
		awarded = append(awarded, m.SuccessRewards...)
	}

	// Grant all awarded redeemers and collect async updates.
	goldGain := 0
	chipsGain := 0
	evoGain := map[string]int{}
	tokenGain := map[string]int{}
	fragGain := map[string]int{}
	invGain := map[string]int{}

	for _, r := range awarded {
		switch r.T {
		case "res":
			switch r.N {
			case "sc":
				goldGain += r.Q
			case "generic_bot_chip":
				chipsGain += r.Q
			}
		case "hevl", "ebp":
			if n := normalizeAwayItemName(r.N); n != "" && r.Q > 0 {
				evoGain[n] += r.Q
			}
		case "gs":
			if r.N != "" && r.Q > 0 {
				tokenGain[r.N] += r.Q
			}
		case "gf":
			if r.N != "" && r.Q > 0 {
				fragGain[r.N] += r.Q
			}
		case "inv", "itm":
			if r.N != "" && r.Q > 0 {
				invGain[r.N] += r.Q
			}
		}
	}

	aid := "away_" + m.ID
	if success {
		m.Status = "SUCCESS"
	} else {
		m.Status = "FAILED"
	}
	m.AwardedRewards = awarded
	m.HeroIDs = nil
	if m.BuildingXP > 0 {
		cur.BuildingXP += m.BuildingXP
	}
	_ = st.SaveAwayState(cur)

	async := make([]map[string]any, 0, 8)
	resPayload := make([]map[string]any, 0, 5)
	invPayload := make([]map[string]any, 0, 5)

	if goldGain > 0 {
		afterGold := st.AddPlayerGold(e.IsMuseum, goldGain)
		resPayload = append(resPayload, map[string]any{"resource": "sc", "balance": afterGold, "max": 999999999})
	}
	if chipsGain > 0 {
		afterChips := st.AddPvPCur(e.IsMuseum, chipsGain)
		resPayload = append(resPayload,
			map[string]any{"resource": "generic_bot_chip", "balance": afterChips, "max": 999999999},
			map[string]any{"resource": "pvp-cur", "balance": afterChips, "max": 999999999},
		)
		invPayload = append(invPayload, map[string]any{"item": "generic_bot_chip", "quantity": afterChips})
	}
	if m.BuildingXP > 0 {
		resPayload = append(resPayload,
			map[string]any{"resource": "xpB1", "balance": cur.BuildingXP, "max": 999999999},
			map[string]any{"resource": "lvlB1", "balance": AwayBuildingLevel(cur.BuildingXP), "max": 3},
		)
	}
	if len(resPayload) > 0 {
		async = append(async, map[string]any{
			"component": "ResourcesManager",
			"channel":   "",
			"message":   "update",
			"payload":   resPayload,
		})
	}

	for item, q := range invGain {
		_ = st.UpdateInventoryCount(item, q)
		invPayload = append(invPayload, map[string]any{"item": item, "quantity": st.InventoryCount(item)})
	}
	if len(invPayload) > 0 {
		async = append(async, map[string]any{
			"component": "InventoryManager",
			"channel":   "",
			"message":   "update",
			"payload":   invPayload,
		})
	}

	if len(tokenGain) > 0 {
		tokChanges := make([]map[string]any, 0, len(tokenGain))
		for tok, q := range tokenGain {
			next := e.TokenCount(st, tok) + q
			e.SetTokenCount(st, tok, next)
			tokChanges = append(tokChanges, map[string]any{"token": tok, "count": next})
		}
		async = append(async, gachaAsync("token", tokChanges))
	}

	if len(fragGain) > 0 {
		fragChanges := make([]map[string]any, 0, len(fragGain))
		for tok, q := range fragGain {
			next := e.AddFragmentCount(st, tok, q)
			fragChanges = append(fragChanges, map[string]any{"token": tok, "count": next})
		}
		async = append(async, gachaAsync("fragment", fragChanges))
	}

	bcgResult := map[string]any{
		"deletes": map[string]any{
			"activeTeams": []map[string]any{{"aid": aid}},
		},
	}
	if len(evoGain) > 0 {
		evos, wins := e.CurrentEvoCounts(st)
		evoUpdates := map[string]int{}
		for id, q := range evoGain {
			evos[id] += q
			evoUpdates[id] = evos[id]
		}
		_ = st.SaveEvoCounts(e.EvoItemIDs, evos, wins)
		bcgResult["updates"] = map[string]any{
			"inventory": map[string]any{"bp": evoUpdates},
		}
	}
	async = append(async, map[string]any{
		"component": "BCGManager",
		"channel":   "",
		"message":   "heroes-updated",
		"payload":   map[string]any{"result": bcgResult},
	})
	async = append(async, objectivesRefreshAsync())

	return map[string]any{
		"error": nil,
		"result": map[string]any{
			"success": success,
			"rewards": awayRedeemerList(awarded),
		},
		"async": async,
	}
}

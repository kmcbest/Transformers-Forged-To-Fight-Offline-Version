package gamedata

import (
	"fmt"
	"hash/fnv"
	"math/rand"
	"sort"
	"strings"
	"time"

	"tftf-server/internal/store"
)

// DailyClassSchedule defines the 7-day rotation for Rust Sea Scavenge:
// Mon-Sat: 6 adjacent overlapping class pairs on the official advantage wheel
//   (tact -> braw -> warr -> scou -> tech -> demo -> tact).
// Sun: All-Classes free day (generic sparks + alpha spark + generic ores, no class gate).
type DailyClassSchedule struct {
	Weekday      time.Weekday
	IsAllClasses bool
	Class1       string // 4-letter code (braw/warr/scou/tech/demo/tact) or "" on Sunday
	Class2       string // 4-letter code or "" on Sunday
	GateClass    string // Upper counter class (beats Class1) for right-branch gate; "" on Sunday
	TitleZh      string
	TitleEn      string
}

func DailyScheduleFor(wd time.Weekday) DailyClassSchedule {
	switch wd {
	case time.Monday:
		return DailyClassSchedule{wd, false, "braw", "warr", "tact", "斗士 / 战士", "Brawler / Warrior"}
	case time.Tuesday:
		return DailyClassSchedule{wd, false, "warr", "scou", "braw", "战士 / 侦查", "Warrior / Scout"}
	case time.Wednesday:
		return DailyClassSchedule{wd, false, "scou", "tech", "warr", "侦查 / 科技", "Scout / Tech"}
	case time.Thursday:
		return DailyClassSchedule{wd, false, "tech", "demo", "scou", "科技 / 爆破", "Tech / Demolitions"}
	case time.Friday:
		return DailyClassSchedule{wd, false, "demo", "tact", "tech", "爆破 / 战术", "Demolitions / Tactician"}
	case time.Saturday:
		return DailyClassSchedule{wd, false, "tact", "braw", "demo", "战术 / 斗士", "Tactician / Brawler"}
	default: // Sunday
		return DailyClassSchedule{wd, true, "", "", "", "全职业通用", "All Classes"}
	}
}

// DailyRewardSpec defines one-time-per-day completion & exploration rewards for a daily mission.
type DailyRewardSpec struct {
	SetID          string
	Difficulty     string // "easy", "normal", "hard", "expert"
	GateClass      string // "" if no class gate
	Theme          string // "primordial", "ruinedcity", "unicron"
	TodIndex       int
	RecommendedPI  int
	FriendlyNameEn string
	DescriptionEn  string
	CompGold       int
	CompChips     int
	CompEvos      map[string]int
	CompFrags     map[string]int
	CompProgs     map[string]int
	ExplGold      int
	ExplChips     int
	ExplEvos      map[string]int
	ExplFrags     map[string]int
	ExplProgs     map[string]int
	ExplTokens    map[string]int
}

type dailyCache struct {
	DateKey    string
	ProfileDir string
	Expiry     int64
	Sets       []map[string]any
	Stories    map[string]*CompiledStory
	Rewards    map[string]DailyRewardSpec
	Barriers   map[string]map[string]any // qid -> barriers map for quest-detail/list
	Order      []string
}

func IsDailyQuestID(qid string) bool {
	return strings.HasPrefix(qid, "daily_")
}

// DailyLocation returns Asia/Shanghai (UTC+8) fixed zone so Android CGO_ENABLED=0 builds
// reset daily missions at Beijing midnight instead of falling back to UTC.
func DailyLocation() *time.Location {
	return time.FixedZone("CST", 8*3600)
}

func localMidnightExpiry(now time.Time) int64 {
	locNow := now.In(DailyLocation())
	y, m, d := locNow.Date()
	next := time.Date(y, m, d+1, 0, 0, 0, 0, DailyLocation())
	return next.Unix()
}

func dailySeedFor(profileDir, dateKey string) int64 {
	h := fnv.New64a()
	_, _ = h.Write([]byte(profileDir + "|" + dateKey + "|tftf_daily_v1"))
	v := int64(h.Sum64() & 0x7fffffffffffffff)
	if v == 0 {
		v = 1337
	}
	return v
}

// ComputeTop5AvgPI calculates the average rating (PI) of the player's top 5 owned bots.
func (e *Engine) ComputeTop5AvgPI(st *store.Store) int {
	owned := e.OwnedBots(st)
	allProg := st.LoadAllHeroProgress()
	pis := make([]int, 0, len(owned))
	for _, bid := range owned {
		if bid == "fte_marissa_t1" {
			continue
		}
		h := e.BuildHeroEntryWithForge(st, bid, allProg)
		if r, ok := h["rating"].(int); ok && r > 0 {
			pis = append(pis, r)
		} else if rf, ok := h["rating"].(float64); ok && rf > 0 {
			pis = append(pis, int(rf))
		}
	}
	if len(pis) == 0 {
		return 450
	}
	sort.Slice(pis, func(i, j int) bool { return pis[i] > pis[j] })
	n := len(pis)
	if n > 5 {
		n = 5
	}
	sum := 0
	for i := 0; i < n; i++ {
		sum += pis[i]
	}
	avg := sum / n
	if avg < 250 {
		avg = 250
	}
	return avg
}

type scaledEnemySpec struct {
	Star   int
	Rank   int
	Level  int
	SigLvl int
	FLvl   int
}

// scaleSpecForPI maps a target PI to a canonical (star, rank, level, sig, forge) tuple.
func scaleSpecForPI(targetPI int, isBoss bool) scaledEnemySpec {
	if targetPI < 250 {
		targetPI = 250
	}
	sig := 20
	if isBoss {
		sig = 40
	}
	switch {
	case targetPI < 500:
		lvl := clampInt(10+(targetPI-250)/25, 10, 20)
		return scaledEnemySpec{Star: 1, Rank: 2, Level: lvl, SigLvl: 10, FLvl: 0}
	case targetPI < 1200:
		rank := 2
		lvl := 20
		if targetPI >= 800 {
			rank = 3
			lvl = clampInt(20+(targetPI-800)/40, 20, 30)
		}
		return scaledEnemySpec{Star: 2, Rank: rank, Level: lvl, SigLvl: sig, FLvl: 0}
	case targetPI < 2800:
		rank := 3
		lvl := 30
		if targetPI >= 1900 {
			rank = 4
			lvl = clampInt(30+(targetPI-1900)/90, 30, 40)
		}
		return scaledEnemySpec{Star: 3, Rank: rank, Level: lvl, SigLvl: sig, FLvl: 0}
	case targetPI < 5500:
		rank := 4
		lvl := 40
		if targetPI >= 4000 {
			rank = 5
			lvl = clampInt(40+(targetPI-4000)/150, 40, 50)
		}
		flvl := 0
		if targetPI >= 4800 {
			flvl = clampInt((targetPI-4800)/15, 0, 50)
		}
		return scaledEnemySpec{Star: 4, Rank: rank, Level: lvl, SigLvl: sig + 20, FLvl: flvl}
	default:
		flvl := clampInt((targetPI-5500)/30, 20, 100)
		return scaledEnemySpec{Star: 4, Rank: 5, Level: 50, SigLvl: 80, FLvl: flvl}
	}
}

// scaleSpecForRealPI picks the (star, rank, level, sig, forge) tuple whose actual computed rating
// via Engine.StatAt + CalcRatingParts is closest to targetPI for the given bot blueprint.
func (e *Engine) scaleSpecForRealPI(bid string, targetPI int, isBoss bool) scaledEnemySpec {
	if targetPI < 150 {
		targetPI = 150
	}
	sig := 20
	if isBoss {
		sig = 40
	}
	best := scaleSpecForPI(targetPI, isBoss)
	bestDiff := 1 << 30
	// Candidate progression checkpoints across 1★..5★.
	maxRank := [6]int{0, 2, 3, 4, 5, 5}
	for star := 1; star <= 5; star++ {
		for rank := 1; rank <= maxRank[star]; rank++ {
			maxLvl := rank * 10
			minLvl := (rank-1)*10 + 1
			if minLvl < 1 {
				minLvl = 1
			}
			for _, lvl := range []int{minLvl, (minLvl + maxLvl) / 2, maxLvl} {
				stats := e.StatAt(bid, star, rank, lvl, 0)
				pi := CalcRatingParts(stats.HP, stats.Atk, 100).Rating
				diff := pi - targetPI
				if diff < 0 {
					diff = -diff
				}
				if diff < bestDiff {
					bestDiff = diff
					best = scaledEnemySpec{Star: star, Rank: rank, Level: lvl, SigLvl: sig, FLvl: 0}
				}
			}
		}
	}
	// If targetPI exceeds un-forged 5★ R5 L50, scale forge level upward to match.
	maxBase := e.StatAt(bid, 5, 5, 50, 0)
	if CalcRatingParts(maxBase.HP, maxBase.Atk, 100).Rating < targetPI {
		for flvl := 10; flvl <= 100; flvl += 10 {
			stats := e.StatAt(bid, 5, 5, 50, flvl)
			pi := CalcRatingParts(stats.HP, stats.Atk, 100).Rating
			diff := pi - targetPI
			if diff < 0 {
				diff = -diff
			}
			if diff < bestDiff {
				bestDiff = diff
				best = scaledEnemySpec{Star: 5, Rank: 5, Level: 50, SigLvl: 80, FLvl: flvl}
			}
		}
	}
	return best
}

func (e *Engine) dailyBotPool(wantClass string) []string {
	out := make([]string, 0, 32)
	seen := map[string]bool{}
	for _, r := range e.RosterList {
		if r.BID == "" || r.BID == "fte_marissa_t1" || strings.HasPrefix(r.BID, "sharkticon_") {
			continue
		}
		base := BaseBID(r.BID)
		if seen[base] {
			continue
		}
		if wantClass != "" && r.Klass != wantClass {
			continue
		}
		seen[base] = true
		out = append(out, base)
	}
	sort.Strings(out)
	return out
}

func pickDistinct(rng *rand.Rand, pool []string, count int, used map[string]bool) []string {
	cands := make([]string, 0, len(pool))
	for _, b := range pool {
		if !used[b] {
			cands = append(cands, b)
		}
	}
	if len(cands) == 0 {
		cands = append(cands, pool...)
	}
	rng.Shuffle(len(cands), func(i, j int) { cands[i], cands[j] = cands[j], cands[i] })
	out := make([]string, 0, count)
	for i := 0; i < count && len(cands) > 0; i++ {
		pick := cands[i%len(cands)]
		out = append(out, pick)
		used[pick] = true
	}
	return out
}

func buildDailyEnemyEntity(baseBID string, spec scaledEnemySpec, isBoss bool, aiString string, arenaMap string) map[string]any {
	starBID := StarBID(baseBID, spec.Star)
	return map[string]any{
		"key":              starBID,
		"character":        starBID,
		"entityType":       "boss",
		"parentEntityType": "boss",
		"isFinalBoss":      isBoss,
		"characters":       []string{starBID},
		"rank":             spec.Rank,
		"level":            spec.Level,
		"sig_lvl":          spec.SigLvl,
		"flvl":             spec.FLvl,
		"aiType":           0,
		"aiString":         aiString,
		"aiPer":            BotAIPersonality(starBID),
		"mapOverride":      SanitizeArenaMap(arenaMap, len(starBID)),
		"todIndex":         1,
	}
}

type dailyBoardNode struct {
	X, Y     int
	Start    bool
	Links    [][2]int
	Barrier  string
	Item     string
	EncKey   string
	EncEnt   map[string]any
	EncBoss  bool
	EncLabel string
}

type dailyScenerySpec struct {
	ID  string
	X   int
	Y   int
	Rot int
	W   int
	L   int
}

func applyDailyScenery(grid [][]map[string]any, dim int, theme string) {
	// Verified prefab footprints from tools/gen_story_scenery.py (9.2 SlotDefinitions).
	// Camera looks from -Y toward +Y: keep front (y<=1) low, flank sides & behind Boss with landmarks.
	var specs []dailyScenerySpec
	switch theme {
	case "ruinedcity":
		// 13x13 Hot Spot Survey (ruinedcity, todIndex=2)
		specs = []dailyScenerySpec{
			// Rear skyline landmarks behind Boss (y=11)
			{ID: "qb_landmass_3x9_02", X: 2, Y: 12, Rot: 180, W: 3, L: 9},
			{ID: "qb_landmass_4x4_01", X: 12, Y: 12, Rot: 180, W: 4, L: 4},
			// Center courtyard low ruins & energon harvesters (between left x<=5 and right x>=7)
			{ID: "qb_landmass_3x3_01", X: 5, Y: 4, Rot: 0, W: 3, L: 3},
			{ID: "qb_energonharvester_1x1_01", X: 6, Y: 3, Rot: 0, W: 1, L: 1},
			{ID: "qb_energonharvester_1x1_01", X: 6, Y: 8, Rot: 0, W: 1, L: 1},
			{ID: "qb_energonharvester_1x1_01", X: 5, Y: 7, Rot: 0, W: 1, L: 1},
			{ID: "qb_energonharvester_1x1_01", X: 7, Y: 7, Rot: 0, W: 1, L: 1},
			// Outer flank buildings & ruins
			{ID: "qb_landmass_3x5_01", X: 0, Y: 1, Rot: 0, W: 3, L: 5},
			{ID: "qb_landmass_3x4_01", X: 10, Y: 8, Rot: 0, W: 3, L: 4},
			{ID: "qb_landmass_3x7_02", X: 0, Y: 8, Rot: 0, W: 3, L: 7},
			{ID: "qb_landmass_3x3_01", X: 9, Y: 0, Rot: 0, W: 3, L: 3},
			{ID: "qb_landmass_3x3_01", X: 1, Y: 0, Rot: 0, W: 3, L: 3},
		}
	case "unicron":
		// 13x13 Blacksmith's Forge (unicron, todIndex=6)
		specs = []dailyScenerySpec{
			// Rear colossal hero statue & sensor tower behind Boss (y=11)
			{ID: "qb_una_her_7x7_03", X: 3, Y: 12, Rot: 180, W: 7, L: 7},
			{ID: "qb_unm_her_5x5_01", X: 12, Y: 12, Rot: 180, W: 5, L: 5},
			// Center courtyard low cliff, bot debris & antennas
			{ID: "qb_una_gen_3x3_04", X: 5, Y: 4, Rot: 0, W: 3, L: 3},
			{ID: "qb_un_gen_1x1_02", X: 6, Y: 3, Rot: 0, W: 1, L: 1},
			{ID: "qb_un_gen_1x1_02", X: 6, Y: 8, Rot: 0, W: 1, L: 1},
			{ID: "qb_un_gen_1x1_01", X: 5, Y: 7, Rot: 0, W: 1, L: 1},
			{ID: "qb_un_gen_1x1_01", X: 7, Y: 7, Rot: 0, W: 1, L: 1},
			// Outer flank temples, arches & debris
			{ID: "qb_una_gen_3x5_01", X: 0, Y: 7, Rot: 0, W: 3, L: 5},
			{ID: "qb_una_gen_3x3_02", X: 10, Y: 8, Rot: 0, W: 3, L: 3},
			{ID: "qb_un_gen_2x2_01", X: 0, Y: 1, Rot: 0, W: 2, L: 2},
			{ID: "qb_un_gen_2x2_01", X: 11, Y: 1, Rot: 0, W: 2, L: 2},
			{ID: "qb_un_gen_1x1_01", X: 3, Y: 0, Rot: 0, W: 1, L: 1},
			{ID: "qb_un_gen_1x1_01", X: 9, Y: 0, Rot: 0, W: 1, L: 1},
		}
	default:
		// 11x11 Rust Sea Scavenge (primordial, todIndex=1)
		specs = []dailyScenerySpec{
			// Rear Prime obelisk & Quintesson outpost behind Boss (y=8)
			{ID: "qb_landmark_6x6_01", X: 2, Y: 10, Rot: 180, W: 6, L: 6},
			{ID: "qb_landmark_5x4_01", X: 10, Y: 10, Rot: 180, W: 5, L: 4},
			// Center courtyard low rocks, crystals & energon harvesters (x=4..6, y=2..5)
			{ID: "qb_landmass_2x2_01", X: 4, Y: 3, Rot: 0, W: 2, L: 2},
			{ID: "qb_energonharvester_1x1_01", X: 5, Y: 2, Rot: 0, W: 1, L: 1},
			{ID: "qb_energonharvester_1x1_02", X: 6, Y: 4, Rot: 0, W: 1, L: 1},
			{ID: "qb_energonharvester_1x1_Boss", X: 5, Y: 9, Rot: 0, W: 1, L: 1},
			{ID: "qb_landmass_1x1_01", X: 5, Y: 5, Rot: 0, W: 1, L: 1},
			// Outer flank crashed ship, crystal clusters, rocks & ruins
			{ID: "qb_landmass_5x5_02", X: 0, Y: 6, Rot: 0, W: 5, L: 5},
			{ID: "qb_landmass_4x4_01", X: 7, Y: 7, Rot: 0, W: 4, L: 4},
			{ID: "qb_landmass_2x2_01", X: 0, Y: 1, Rot: 0, W: 2, L: 2},
			{ID: "qb_landmass_2x2_01", X: 9, Y: 1, Rot: 0, W: 2, L: 2},
			{ID: "qb_landmass_1x1_01", X: 2, Y: 0, Rot: 0, W: 1, L: 1},
			{ID: "qb_landmass_1x1_02", X: 8, Y: 0, Rot: 0, W: 1, L: 1},
			{ID: "qb_landmass_1x1_03", X: 0, Y: 4, Rot: 0, W: 1, L: 1},
			{ID: "qb_landmass_1x1_01", X: 10, Y: 4, Rot: 0, W: 1, L: 1},
		}
	}

	taken := make(map[string]bool)
	for x := 0; x < dim; x++ {
		for y := 0; y < dim; y++ {
			if w, _ := grid[x][y]["walkable"].(bool); w {
				taken[fmt.Sprintf("%d,%d", x, y)] = true
			}
		}
	}
	for _, p := range specs {
		if p.X < 0 || p.Y < 0 || p.X >= dim || p.Y >= dim {
			continue
		}
		if p.Rot == 0 && (p.X+p.W > dim || p.Y+p.L > dim) {
			continue
		}
		step := 1
		if p.Rot == 180 {
			step = -1
		}
		fits := true
		cells := make([]string, 0, p.W*p.L)
		for i := 0; i < p.W && fits; i++ {
			for j := 0; j < p.L; j++ {
				cx := p.X + i*step
				cy := p.Y + j*step
				if cx >= 0 && cy >= 0 && cx < dim && cy < dim {
					k := fmt.Sprintf("%d,%d", cx, cy)
					if taken[k] {
						fits = false
						break
					}
					cells = append(cells, k)
				}
			}
		}
		if !fits {
			continue
		}
		for _, c := range cells {
			taken[c] = true
		}
		grid[p.X][p.Y]["renderTemplate"] = map[string]any{"id": p.ID, "rot": p.Rot}
	}
}

func compileDailyBoard(qid, setID, name, desc, portrait, theme string, act, chapter, mission, dim int, nodes []dailyBoardNode) *CompiledStory {
	grid := make([][]map[string]any, dim)
	for x := 0; x < dim; x++ {
		col := make([]map[string]any, dim)
		for y := 0; y < dim; y++ {
			col[y] = map[string]any{"walkable": false, "hidden": true}
		}
		grid[x] = col
	}
	var startX, startY int
	revealed := make([]map[string]int, 0, len(nodes))
	encounters := map[string]StoryEncounterMeta{}
	path := make([]map[string]int, 0, len(nodes))

	for _, n := range nodes {
		links := make([]any, 0, len(n.Links))
		for _, lk := range n.Links {
			links = append(links, map[string]any{"x": float64(lk[0]), "y": float64(lk[1])})
		}
		tile := map[string]any{
			"walkable":     true,
			"hidden":       false,
			"start":        n.Start,
			"links":        links,
			"visibleLinks": links,
		}
		if n.Barrier != "" {
			tile["barrier"] = n.Barrier
		}
		if n.Item != "" {
			tile["item"] = n.Item
		}
		if n.EncEnt != nil {
			entKey, _ := n.EncEnt["key"].(string)
			if entKey == "" {
				entKey = n.EncKey
			}
			tile["final"] = n.EncBoss
			tile["boss"] = entKey
			tile["entities"] = map[string]any{entKey: n.EncEnt}
			if n.EncLabel != "" {
				tile["lab"] = n.EncLabel
			}
			encounters[fmt.Sprintf("%d,%d", n.X, n.Y)] = StoryEncounterMeta{
				Key:       entKey,
				FinalBoss: n.EncBoss,
				Label:     n.EncLabel,
			}
		}
		grid[n.X][n.Y] = tile
		if n.Start {
			startX, startY = n.X, n.Y
		}
		revealed = append(revealed, map[string]int{"x": n.X, "y": n.Y})
		path = append(path, map[string]int{"x": n.X, "y": n.Y})
	}
	applyDailyScenery(grid, dim, theme)

	return &CompiledStory{
		Meta: StoryMeta{
			QID:           qid,
			Act:           act,
			Chapter:       chapter,
			ChapterSlot:   chapter,
			Mission:       mission,
			FriendlyName:  name,
			Description:   desc,
			PortraitImage: portrait,
			Dim:           dim,
			StartX:        startX,
			StartY:        startY,
			WalkableCount: len(nodes),
			Revealed:      revealed,
			Encounters:    encounters,
		},
		Board: StoryBoard{
			Dim:           dim,
			WalkableCount: len(nodes),
			Grid:          grid,
			Path:          path,
		},
		Dialogue: map[string]any{},
	}
}

// buildRustSeaNodes constructs a spacious 11x11 diamond board with immediate start fork:
// Left branch (3 fights incl. boss, no gate): Start(5,0) -> (4,1) -> [Mob1](3,2) -> [Chest](2,3) -> (2,4) -> [Mob2](3,5) -> [Chest](4,6) -> (5,7) -> [Boss](5,8)
// Right branch (2 fights incl. boss, class-gated at (6,1) on Mon-Sat): Start(5,0) -> [Gate](6,1) -> [Chest](7,2) -> (8,3) -> [UpperElite](8,4) -> [Chest](7,5) -> (6,6) -> (5,7) -> [Boss](5,8)
func buildRustSeaNodes(mob1, mob2, upperMob, boss map[string]any, gateBarrierID string) []dailyBoardNode {
	return []dailyBoardNode{
		{X: 5, Y: 0, Start: true, Links: [][2]int{{4, 1}, {6, 1}}},
		// Left branch
		{X: 4, Y: 1, Links: [][2]int{{3, 2}}},
		{X: 3, Y: 2, Links: [][2]int{{2, 3}}, EncKey: "enc_l1", EncEnt: mob1, EncLabel: "左路巡逻"},
		{X: 2, Y: 3, Links: [][2]int{{2, 4}}, Item: "daily_supply_chest"},
		{X: 2, Y: 4, Links: [][2]int{{3, 5}}},
		{X: 3, Y: 5, Links: [][2]int{{4, 6}}, EncKey: "enc_l2", EncEnt: mob2, EncLabel: "左路精英"},
		{X: 4, Y: 6, Links: [][2]int{{5, 7}}, Item: "daily_supply_chest"},
		// Right branch (gated right at fork entry (6,1) so the holographic class gate is immediately visible)
		{X: 6, Y: 1, Links: [][2]int{{7, 2}}, Barrier: gateBarrierID},
		{X: 7, Y: 2, Links: [][2]int{{8, 3}}, Item: "daily_supply_chest"},
		{X: 8, Y: 3, Links: [][2]int{{8, 4}}},
		{X: 8, Y: 4, Links: [][2]int{{7, 5}}, EncKey: "enc_r1", EncEnt: upperMob, EncLabel: "右路克制精英"},
		{X: 7, Y: 5, Links: [][2]int{{6, 6}}, Item: "daily_supply_chest"},
		{X: 6, Y: 6, Links: [][2]int{{5, 7}}},
		// Merge & Final Boss
		{X: 5, Y: 7, Links: [][2]int{{5, 8}}},
		{X: 5, Y: 8, Links: nil, EncKey: "enc_boss", EncEnt: boss, EncBoss: true, EncLabel: "关底首领"},
	}
}

// buildTwoBranchFiveFightNodes constructs a spacious 13x13 diamond board with immediate start fork:
// 2 branches, 4 mobs per branch + shared Boss = 5 fights per branch (9 total fights) + 4 supply chests.
func buildTwoBranchFiveFightNodes(leftMobs, rightMobs []map[string]any, boss map[string]any) []dailyBoardNode {
	return []dailyBoardNode{
		{X: 6, Y: 0, Start: true, Links: [][2]int{{5, 1}, {7, 1}}},
		// Left branch (4 mobs + 2 chests)
		{X: 5, Y: 1, Links: [][2]int{{4, 2}}},
		{X: 4, Y: 2, Links: [][2]int{{3, 3}}, EncKey: "enc_l1", EncEnt: leftMobs[0], EncLabel: "左路先遣"},
		{X: 3, Y: 3, Links: [][2]int{{2, 4}}, Item: "daily_supply_chest"},
		{X: 2, Y: 4, Links: [][2]int{{2, 5}}, EncKey: "enc_l2", EncEnt: leftMobs[1], EncLabel: "左路哨兵"},
		{X: 2, Y: 5, Links: [][2]int{{2, 6}}},
		{X: 2, Y: 6, Links: [][2]int{{3, 7}}, EncKey: "enc_l3", EncEnt: leftMobs[2], EncLabel: "左路强袭"},
		{X: 3, Y: 7, Links: [][2]int{{4, 8}}, Item: "daily_supply_chest"},
		{X: 4, Y: 8, Links: [][2]int{{5, 9}}, EncKey: "enc_l4", EncEnt: leftMobs[3], EncLabel: "左路守卫"},
		{X: 5, Y: 9, Links: [][2]int{{6, 10}}},
		// Right branch (4 mobs + 2 chests)
		{X: 7, Y: 1, Links: [][2]int{{8, 2}}},
		{X: 8, Y: 2, Links: [][2]int{{9, 3}}, EncKey: "enc_r1", EncEnt: rightMobs[0], EncLabel: "右路先遣"},
		{X: 9, Y: 3, Links: [][2]int{{10, 4}}, Item: "daily_supply_chest"},
		{X: 10, Y: 4, Links: [][2]int{{10, 5}}, EncKey: "enc_r2", EncEnt: rightMobs[1], EncLabel: "右路哨兵"},
		{X: 10, Y: 5, Links: [][2]int{{10, 6}}},
		{X: 10, Y: 6, Links: [][2]int{{9, 7}}, EncKey: "enc_r3", EncEnt: rightMobs[2], EncLabel: "右路强袭"},
		{X: 9, Y: 7, Links: [][2]int{{8, 8}}, Item: "daily_supply_chest"},
		{X: 8, Y: 8, Links: [][2]int{{7, 9}}, EncKey: "enc_r4", EncEnt: rightMobs[3], EncLabel: "右路守卫"},
		{X: 7, Y: 9, Links: [][2]int{{6, 10}}},
		// Merge & Final Boss
		{X: 6, Y: 10, Links: [][2]int{{6, 11}}},
		{X: 6, Y: 11, Links: nil, EncKey: "enc_boss", EncEnt: boss, EncBoss: true, EncLabel: "关底首领"},
	}
}

func (e *Engine) buildDailyCompletionRewardsUI(spec DailyRewardSpec) map[string]any {
	comp := []map[string]any{}
	if spec.CompGold > 0 {
		comp = append(comp, map[string]any{"t": "res", "n": "sc", "q": spec.CompGold})
	}
	if spec.CompChips > 0 {
		comp = append(comp, map[string]any{"t": "res", "n": "generic_bot_chip", "q": spec.CompChips})
	}
	for k, q := range spec.CompEvos {
		if q > 0 {
			comp = append(comp, map[string]any{"t": "ebp", "n": k, "q": q})
		}
	}
	for k, q := range spec.CompFrags {
		if q > 0 {
			comp = append(comp, map[string]any{"t": "gf", "n": k, "q": q})
		}
	}
	for k, q := range spec.CompProgs {
		if q > 0 {
			comp = append(comp, map[string]any{"t": "itm", "n": k, "q": q})
		}
	}

	expl := []map[string]any{}
	if spec.ExplGold > 0 {
		expl = append(expl, map[string]any{"t": "res", "n": "sc", "q": spec.ExplGold})
	}
	if spec.ExplChips > 0 {
		expl = append(expl, map[string]any{"t": "res", "n": "generic_bot_chip", "q": spec.ExplChips})
	}
	for k, q := range spec.ExplEvos {
		if q > 0 {
			rt := "ebp"
			if strings.HasPrefix(k, "spark_") {
				rt = "hevl"
			}
			expl = append(expl, map[string]any{"t": rt, "n": k, "q": q})
		}
	}
	for k, q := range spec.ExplFrags {
		if q > 0 {
			expl = append(expl, map[string]any{"t": "gf", "n": k, "q": q})
		}
	}
	for k, q := range spec.ExplProgs {
		if q > 0 {
			expl = append(expl, map[string]any{"t": "itm", "n": k, "q": q})
		}
	}
	for k, q := range spec.ExplTokens {
		if q > 0 {
			expl = append(expl, map[string]any{"t": "gs", "n": k, "q": q})
		}
	}

	potential := make([]map[string]any, 0, len(comp)+len(expl))
	seenPot := map[string]bool{}
	for _, r := range append(append([]map[string]any{}, expl...), comp...) {
		tStr, _ := r["t"].(string)
		nStr, _ := r["n"].(string)
		key := tStr + ":" + nStr
		if seenPot[key] || (tStr == "res" && nStr == "sc") {
			continue
		}
		seenPot[key] = true
		potential = append(potential, r)
	}
	if len(potential) == 0 && (spec.CompGold > 0 || spec.ExplGold > 0) {
		potential = append(potential, map[string]any{"t": "res", "n": "sc", "q": spec.CompGold + spec.ExplGold})
	}

	return map[string]any{
		"_firstItemAwards":     []map[string]any{{"redeems": comp}},
		"firstGold":            spec.CompGold,
		"_masteryItemAwards":   []map[string]any{{"redeems": expl}},
		"masteryGold":          spec.ExplGold,
		"_potentialItemAwards": []map[string]any{{"redeems": potential}},
		"first":                []map[string]any{{"redeems": comp}},
		"mastery":              []map[string]any{{"redeems": expl}},
		"replay":               []map[string]any{},
	}
}

// EnsureDailyQuests generates (or returns cached) Progression Edition daily missions for `now`.
// In Museum Edition, returns nil.
func (e *Engine) EnsureDailyQuests(st *store.Store, now time.Time) *dailyCache {
	if e.IsMuseum || st == nil {
		return nil
	}
	locNow := now.In(DailyLocation())
	dateKey := locNow.Format("2006-01-02")

	e.arrivalMu.RLock()
	if e.daily != nil && e.daily.DateKey == dateKey && e.daily.ProfileDir == st.Dir {
		dc := e.daily
		e.arrivalMu.RUnlock()
		return dc
	}
	e.arrivalMu.RUnlock()

	ds, reset := st.LoadDailyState(dateKey)
	if reset || ds.Seed == 0 {
		ds.DateKey = dateKey
		ds.Seed = dailySeedFor(st.Dir, dateKey)
		ds.AvgTop5PI = e.ComputeTop5AvgPI(st)
		_ = st.SaveDailyState(ds)
		st.ClearDailyQuestPositions()
	}
	if ds.AvgTop5PI <= 0 {
		ds.AvgTop5PI = e.ComputeTop5AvgPI(st)
		_ = st.SaveDailyState(ds)
	}

	rng := rand.New(rand.NewSource(ds.Seed))
	sched := DailyScheduleFor(locNow.Weekday())
	expiry := localMidnightExpiry(locNow)

	dc := &dailyCache{
		DateKey:    dateKey,
		ProfileDir: st.Dir,
		Expiry:     expiry,
		Sets:       make([]map[string]any, 0, 3),
		Stories:    make(map[string]*CompiledStory, 7),
		Rewards:    make(map[string]DailyRewardSpec, 7),
		Barriers:   make(map[string]map[string]any, 7),
		Order:      make([]string, 0, 7),
	}

	allPool := e.dailyBotPool("")
	arenas := []string{"rust", "chicago", "hongkong", "karnak", "mine"}

	// =========================================================================
	// Chapter 1: 锈海拾荒 (Rust Sea Scavenge) — 3 difficulties, shared daily roster
	// =========================================================================
	rustUsed := map[string]bool{}
	var rustMob1Base, rustMob2Base, rustUpperBase, rustBossBase string
	if sched.IsAllClasses {
		picks := pickDistinct(rng, allPool, 4, rustUsed)
		rustMob1Base, rustMob2Base, rustUpperBase, rustBossBase = picks[0], picks[1], picks[2], picks[3]
	} else {
		p1 := e.dailyBotPool(sched.Class1)
		p2 := e.dailyBotPool(sched.Class2)
		pUp := e.dailyBotPool(sched.GateClass)
		rustMob1Base = pickDistinct(rng, p1, 1, rustUsed)[0]
		rustMob2Base = pickDistinct(rng, p2, 1, rustUsed)[0]
		rustUpperBase = pickDistinct(rng, pUp, 1, rustUsed)[0]
		bossPool := append(append([]string{}, p1...), p2...)
		rustBossBase = pickDistinct(rng, bossPool, 1, rustUsed)[0]
	}

	rustTag := "braw_warr_scou_tech_demo_tact"
	gateBarrierID := ""
	var gateBarriers map[string]any
	if !sched.IsAllClasses {
		rustTag = sched.Class1 + "_" + sched.Class2
		gateBarrierID = "gate_class_" + sched.GateClass
		gateBarriers = map[string]any{
			gateBarrierID: map[string]any{
				"id":          gateBarrierID,
				"barrierType": "hasClass",
				"class":       sched.GateClass,
			},
		}
	}

	type rustDiffDef struct {
		Key        string
		LabelZh    string
		LabelEn    string
		Difficulty string
		AI         string
		Spec       scaledEnemySpec
		RecPI      int
		OreLow     int
		OreHigh    int
		SparkTier  int
		Gold       int
	}
	rustDiffs := []rustDiffDef{
		{"easy", "简单", "Easy", "easy", "Easy", scaledEnemySpec{Star: 2, Rank: 3, Level: 30, SigLvl: 20, FLvl: 0}, 2200, 1, 2, 1, 1500},
		{"hard", "困难", "Hard", "hard", "Medium", scaledEnemySpec{Star: 3, Rank: 4, Level: 40, SigLvl: 40, FLvl: 0}, 5800, 2, 3, 2, 4000},
		{"expert", "专家", "Expert", "expert", "Hard", scaledEnemySpec{Star: 4, Rank: 5, Level: 50, SigLvl: 60, FLvl: 0}, 14500, 3, 4, 3, 10000},
	}

	rustQuests := make([]map[string]any, 0, 3)
	for i, d := range rustDiffs {
		qid := fmt.Sprintf("daily_rust_%s_%s", rustTag, d.Key)
		arena := arenas[i%len(arenas)]
		m1 := buildDailyEnemyEntity(rustMob1Base, d.Spec, false, d.AI, arena)
		m2 := buildDailyEnemyEntity(rustMob2Base, d.Spec, false, d.AI, arena)
		up := buildDailyEnemyEntity(rustUpperBase, d.Spec, false, d.AI, arena)
		bs := buildDailyEnemyEntity(rustBossBase, d.Spec, true, d.AI, arena)

		mName := d.LabelZh
		mDesc := fmt.Sprintf("左路 3 战无门锁，右路需携带克制职业开启门锁仅 2 战。完成掉落彩色矿石，100%% 探索掉落火种。")
		mDescEn := "Left path: 3 fights (no gate). Right path: 2 fights (requires counter Class gate). Complete for Class Ores; 100% Explore for Sparks."
		if sched.IsAllClasses {
			mDesc = "周日全职业自由日（无职业门锁）。完成掉落通用矿石，100% 探索掉落通用基础火种与 Alpha 火种。"
			mDescEn = "Sunday All-Classes Free Day (no class gate). Complete for Generic Ores; 100% Explore for Basic & Alpha Sparks."
		}
		nodes := buildRustSeaNodes(m1, m2, up, bs, gateBarrierID)
		cs := compileDailyBoard(qid, "daily_rust_sea", mName, mDesc, rustBossBase, "primordial", 1, 1, i+1, 11, nodes)
		dc.Stories[qid] = cs
		dc.Order = append(dc.Order, qid)
		if len(gateBarriers) > 0 {
			dc.Barriers[qid] = gateBarriers
		}

		compEvos := map[string]int{}
		explEvos := map[string]int{}
		explTokens := map[string]int{}
		if sched.IsAllClasses {
			switch d.Key {
			case "easy":
				compEvos["ore_generic_t2"] = 4
				explEvos["spark_generic_t1"] = 2
			case "hard":
				compEvos["ore_generic_t3"] = 4
				explEvos["spark_generic_t2"] = 2
				explEvos["spark_alpha_t1"] = 1
				explTokens["free_holiday_crystal"] = 1
			default:
				compEvos["ore_generic_t4"] = 3
				explEvos["spark_generic_t3"] = 1
				explEvos["spark_alpha_t1"] = 1
				explTokens["free_holiday_crystal"] = 2
			}
		} else {
			c1Name := e.EvoClassName(sched.Class1)
			c2Name := e.EvoClassName(sched.Class2)
			compEvos[fmt.Sprintf("ore_%s_t%d", c1Name, d.OreLow)] = 2
			compEvos[fmt.Sprintf("ore_%s_t%d", c2Name, d.OreLow)] = 2
			compEvos[fmt.Sprintf("ore_%s_t%d", c1Name, d.OreHigh)] = 1
			compEvos[fmt.Sprintf("ore_%s_t%d", c2Name, d.OreHigh)] = 1
			explEvos[fmt.Sprintf("spark_%s_t%d", c1Name, d.SparkTier)] = 1
			explEvos[fmt.Sprintf("spark_%s_t%d", c2Name, d.SparkTier)] = 1
			// Also include basic generic sparks Mon-Sat so players aren't starved of T1B/T2B,
			// and 1x T1 Alpha Spark + Spark Crystals on Hard/Expert exploration to ease bottlenecks.
			switch d.Key {
			case "easy":
				explEvos["spark_generic_t1"] = 2
			case "hard":
				explEvos["spark_generic_t2"] = 2
				explEvos["spark_alpha_t1"] = 1
				explTokens["free_holiday_crystal"] = 1
			default:
				explEvos["spark_generic_t3"] = 1
				explEvos["spark_alpha_t1"] = 1
				explTokens["free_holiday_crystal"] = 2
			}
		}
		rSpec := DailyRewardSpec{
			SetID:          "daily_rust_sea",
			Difficulty:     d.Difficulty,
			GateClass:      sched.GateClass,
			Theme:          "primordial",
			TodIndex:       1,
			RecommendedPI:  d.RecPI,
			FriendlyNameEn: d.LabelEn,
			DescriptionEn:  mDescEn,
			CompGold:       d.Gold,
			CompEvos:       compEvos,
			ExplEvos:       explEvos,
			ExplTokens:     explTokens,
		}
		dc.Rewards[qid] = rSpec
		rustQuests = append(rustQuests, e.buildDailyQuestSummaryObj(cs, rSpec, gateBarriers, expiry))
	}
	dc.Sets = append(dc.Sets, buildDailySetObj(
		"daily_rust_sea",
		fmt.Sprintf("锈海拾荒（%s）", sched.TitleZh),
		fmt.Sprintf("Rust Sea Scavenge (%s)", sched.TitleEn),
		fmt.Sprintf("今日职业：%s。完成得矿石，探索得火种，每日 0 点刷新。", sched.TitleZh),
		fmt.Sprintf("Today's Classes: %s. Complete for Ores, Explore for Sparks. Resets daily at 00:00.", sched.TitleEn),
		"fightlanding/DailyRustSea",
		"normal", "DAILY", expiry, rustQuests,
	))

	// =========================================================================
	// Chapter 2: 热点勘探 (Hot Spot Survey) — 1 dynamic map scaled to Top-5 PI
	// =========================================================================
	hsUsed := map[string]bool{}
	hsPicks := pickDistinct(rng, allPool, 9, hsUsed)
	hsLeft := make([]map[string]any, 4)
	hsRight := make([]map[string]any, 4)
	mobMults := []float64{0.85, 0.92, 0.98, 1.05}
	for i := 0; i < 4; i++ {
		spL := e.scaleSpecForRealPI(hsPicks[i], int(float64(ds.AvgTop5PI)*mobMults[i]), false)
		spR := e.scaleSpecForRealPI(hsPicks[4+i], int(float64(ds.AvgTop5PI)*mobMults[i]), false)
		hsLeft[i] = buildDailyEnemyEntity(hsPicks[i], spL, false, "Medium", arenas[i%len(arenas)])
		hsRight[i] = buildDailyEnemyEntity(hsPicks[4+i], spR, false, "Medium", arenas[(i+1)%len(arenas)])
	}
	bossSpec := e.scaleSpecForRealPI(hsPicks[8], int(float64(ds.AvgTop5PI)*1.35), true)
	hsBoss := buildDailyEnemyEntity(hsPicks[8], bossSpec, true, "Hard", "chicago")

	hsQID := "daily_hotspot_survey"
	hsDesc := fmt.Sprintf("动态难度（按主力前 5 机均战力 %d 匹配），双路各 5 战。完成掉落机器人货币，探索掉落 3/4 星水晶碎片。", ds.AvgTop5PI)
	hsDescEn := fmt.Sprintf("Dynamic difficulty (scaled to your Top-5 average PI: %d), 2 paths of 5 fights. Complete for Bot Chips; Explore for 3★/4★ Crystal Shards.", ds.AvgTop5PI)
	hsNodes := buildTwoBranchFiveFightNodes(hsLeft, hsRight, hsBoss)
	hsCS := compileDailyBoard(hsQID, "daily_hot_spot", "热点勘探", hsDesc, hsPicks[8], "ruinedcity", 1, 1, 1, 13, hsNodes)
	hsRecPI := ds.AvgTop5PI * 5
	if hsRecPI < 1500 {
		hsRecPI = 1500
	}
	hsSpec := DailyRewardSpec{
		SetID:          "daily_hot_spot",
		Difficulty:     "normal",
		Theme:          "ruinedcity",
		TodIndex:       2,
		RecommendedPI:  hsRecPI,
		FriendlyNameEn: "Hot Spot Survey",
		DescriptionEn:  hsDescEn,
		CompGold:       3000,
		CompChips:      750,
		ExplChips:      500,
		ExplFrags: map[string]int{
			"crystal_3star_bot": 200,
			"crystal_4star_bot": 75,
		},
	}
	dc.Stories[hsQID] = hsCS
	dc.Rewards[hsQID] = hsSpec
	dc.Order = append(dc.Order, hsQID)
	dc.Sets = append(dc.Sets, buildDailySetObj(
		"daily_hot_spot",
		"热点勘探",
		"Hot Spot Survey",
		"随主力战力自适应的每日勘探任务。完成得机器人货币，探索得 3/4 星水晶碎片。",
		"Daily survey scaled to your Top-5 Bots. Complete for Bot Chips; Explore for 3★/4★ Crystal Shards.",
		"fightlanding/DailyHotSpot",
		"normal", "SURVEY", expiry,
		[]map[string]any{e.buildDailyQuestSummaryObj(hsCS, hsSpec, nil, expiry)},
	))

	// =========================================================================
	// Chapter 3: 铁匠工坊 (Blacksmith's Forge) — 3 high-difficulty maps (Max Lv/Forge/Sig100)
	// =========================================================================
	fgUsed := map[string]bool{}
	fgPicks := pickDistinct(rng, allPool, 9, fgUsed)
	type forgeDiffDef struct {
		Key        string
		LabelZh    string
		LabelEn    string
		Difficulty string
		Spec       scaledEnemySpec
		RecPI      int
		SharkTok   string
		SigProg    string
		AwkProg    string
		ExplGold   int
	}
	forgeDiffs := []forgeDiffDef{
		{"easy", "简单", "Easy", "easy", scaledEnemySpec{Star: 2, Rank: 3, Level: 30, SigLvl: 100, FLvl: 100}, 4500, "crystal_2star_shark", "generic_sig_2s", "generic_awaken_2s", 3000},
		{"hard", "困难", "Hard", "hard", scaledEnemySpec{Star: 3, Rank: 4, Level: 40, SigLvl: 100, FLvl: 100}, 11000, "crystal_3star_shark", "generic_sig_3s", "generic_awaken_3s", 8000},
		{"expert", "专家", "Expert", "expert", scaledEnemySpec{Star: 4, Rank: 5, Level: 50, SigLvl: 100, FLvl: 100}, 24000, "crystal_4star_shark", "generic_sig_4s", "generic_awaken_4s", 20000},
	}

	forgeQuests := make([]map[string]any, 0, 3)
	for i, d := range forgeDiffs {
		qid := "daily_forge_" + d.Key
		fLeft := make([]map[string]any, 4)
		fRight := make([]map[string]any, 4)
		for k := 0; k < 4; k++ {
			fLeft[k] = buildDailyEnemyEntity(fgPicks[k], d.Spec, false, "Hard", arenas[(i+k)%len(arenas)])
			fRight[k] = buildDailyEnemyEntity(fgPicks[4+k], d.Spec, false, "Hard", arenas[(i+k+1)%len(arenas)])
		}
		fBoss := buildDailyEnemyEntity(fgPicks[8], d.Spec, true, "Hard", "hongkong")
		mName := d.LabelZh
		mDesc := fmt.Sprintf("高难锻造试炼（%d星满级满锻 100 觉醒），双路各 5 战。完成掉落 1,000 饿鲨水晶碎片与招牌升级程序，探索掉落觉醒程序。", d.Spec.Star)
		mDescEn := fmt.Sprintf("High-difficulty forge trial (%d-Star Max Lv / Forge 100 / Sig 100), 2 paths of 5 fights. Complete for 1,000 Sharkticon Shards & Signature Program; Explore for Awakening Program.", d.Spec.Star)
		nodes := buildTwoBranchFiveFightNodes(fLeft, fRight, fBoss)
		cs := compileDailyBoard(qid, "daily_forge", mName, mDesc, fgPicks[8], "unicron", 1, 1, i+1, 13, nodes)
		rSpec := DailyRewardSpec{
			SetID:          "daily_forge",
			Difficulty:     d.Difficulty,
			Theme:          "unicron",
			TodIndex:       6,
			RecommendedPI:  d.RecPI,
			FriendlyNameEn: d.LabelEn,
			DescriptionEn:  mDescEn,
			CompFrags:      map[string]int{d.SharkTok: 1000},
			CompProgs:      map[string]int{d.SigProg: 1},
			ExplProgs:      map[string]int{d.AwkProg: 1},
			ExplGold:       d.ExplGold,
		}
		dc.Stories[qid] = cs
		dc.Rewards[qid] = rSpec
		dc.Order = append(dc.Order, qid)
		forgeQuests = append(forgeQuests, e.buildDailyQuestSummaryObj(cs, rSpec, nil, expiry))
	}
	dc.Sets = append(dc.Sets, buildDailySetObj(
		"daily_forge",
		"铁匠工坊",
		"Blacksmith's Forge",
		"高难满锻试炼。完成得饿鲨水晶碎片（2,000 合成）与招牌程序，探索得觉醒程序。",
		"High-difficulty max-forge trial. Complete for Sharkticon Shards & Signature Programs; Explore for Awakening Programs.",
		"fightlanding/DailyForge",
		"hard", "FORGE", expiry, forgeQuests,
	))

	e.arrivalMu.Lock()
	e.daily = dc
	e.arrivalMu.Unlock()
	return dc
}

func dailyLocMap(en, zh string) map[string]any {
	if en == "" {
		en = zh
	}
	return map[string]any{"en": en, "zh-CN": zh}
}

func buildDailySetObj(setID, name, nameEn, desc, descEn, imagePath, difficulty, diffLabel string, expiry int64, quests []map[string]any) map[string]any {
	if imagePath == "" {
		imagePath = "fightlanding/FightEventImgLrg"
	}
	nameLoc := dailyLocMap(nameEn, name)
	descLoc := dailyLocMap(descEn, desc)
	return map[string]any{
		"hash":              "h_" + setID + "_" + fmt.Sprintf("%d", expiry),
		"setId":             setID,
		"setName":           name,
		"expiry":            expiry,
		"timeLimit":         86400,
		"timeLimitGrace":    0,
		"showUI":            true,
		"group":             "daily",
		"difficulty":        difficulty,
		"difficulty_label":  diffLabel,
		"minLevel":          0,
		"recommendMinLevel": 0,
		"cdn":               "",
		"use_ui_color":      false,
		"hasProgression":    true,
		"category":          "Daily",
		"tags":              []any{},
		"actCount":          1,
		"chapterCount":      []int{1, 1},
		"acts": []map[string]any{
			{"name": name, "friendlyName": name, "friendlyName_loc": nameLoc, "description": desc, "description_loc": descLoc, "index": 0, "image": imagePath, "act": 0},
			{"name": name, "friendlyName": name, "friendlyName_loc": nameLoc, "description": desc, "description_loc": descLoc, "index": 1, "image": imagePath, "act": 1},
		},
		"chapters": []map[string]any{
			{"name": name, "friendlyName": name, "friendlyName_loc": nameLoc, "index": 0, "actIndex": 0},
			{"name": name, "friendlyName": name, "friendlyName_loc": nameLoc, "index": 1, "actIndex": 1},
		},
		"availableQuests": quests,
	}
}

func (e *Engine) buildDailyQuestSummaryObj(cs *CompiledStory, spec DailyRewardSpec, barriers map[string]any, expiry int64) map[string]any {
	bossTable := map[string]any{}
	for _, col := range cs.Board.Grid {
		for _, tile := range col {
			if tile == nil {
				continue
			}
			if ents, ok := tile["entities"].(map[string]any); ok {
				for ek, rawEnt := range ents {
					if ent, ok := rawEnt.(map[string]any); ok {
						if fb, _ := ent["isFinalBoss"].(bool); fb {
							bossTable[ek] = ent
							break
						}
					}
				}
			}
			if len(bossTable) > 0 {
				break
			}
		}
		if len(bossTable) > 0 {
			break
		}
	}
	theme := spec.Theme
	if theme == "" {
		theme = "primordial"
	}
	recPI := spec.RecommendedPI
	if recPI <= 0 {
		recPI = 2000
	}
	obj := map[string]any{
		"id":                   cs.Meta.QID,
		"setId":                spec.SetID,
		"hash":                 "daily-h-" + cs.Meta.QID,
		"act":                  cs.Meta.Act,
		"chapter":              cs.Meta.Chapter,
		"mission":              cs.Meta.Mission,
		"missionIndex":         cs.Meta.Mission,
		"index":                cs.Meta.Mission,
		"teamSizeMax":          5,
		"friendlyName":         cs.Meta.FriendlyName,
		"friendlyName_loc":     dailyLocMap(spec.FriendlyNameEn, cs.Meta.FriendlyName),
		"description":          cs.Meta.Description,
		"description_loc":      dailyLocMap(spec.DescriptionEn, cs.Meta.Description),
		"category":             "Daily",
		"difficulty":           spec.Difficulty,
		"recommendedPartyPI":   recPI,
		"recommendedMasteryPI": recPI,
		"energyPerTile":        0,
		"minXpPerTile":         2,
		"maxXpPerTile":         4,
		"minHealthPerTile":     100,
		"maxHealthPerTile":     100,
		"image":                cs.Meta.PortraitImage,
		"theme":                theme,
		"todIndex":             spec.TodIndex,
		"isLeisure":            true,
		"expiry":               expiry,
		"bossTable":            bossTable,
		"chestTable": map[string]any{
			"daily_supply_chest": map[string]any{
				"id":    "daily_supply_chest",
				"asset": "qb_chest",
			},
		},
		"completionRewards":    e.buildDailyCompletionRewardsUI(spec),
		"dialogueTable":        map[string]any{},
		"walkableCount":        cs.Board.WalkableCount,
		"visibleWalkableCount": cs.Board.WalkableCount,
	}
	if len(barriers) > 0 {
		obj["barrierTable"] = barriers
	}
	return obj
}

// DailyRewardSpecFor returns the DailyRewardSpec for a daily quest ID.
func (e *Engine) DailyRewardSpecFor(st *store.Store, qid string, now time.Time) (DailyRewardSpec, bool) {
	dc := e.EnsureDailyQuests(st, now)
	if dc == nil {
		return DailyRewardSpec{}, false
	}
	spec, ok := dc.Rewards[qid]
	return spec, ok
}

// DailySummaryFor returns the quest-detail summary map for a daily quest ID.
func (e *Engine) DailySummaryFor(st *store.Store, qid string, now time.Time) (map[string]any, bool) {
	dc := e.EnsureDailyQuests(st, now)
	if dc == nil {
		return nil, false
	}
	cs, ok := dc.Stories[qid]
	if !ok {
		return nil, false
	}
	spec := dc.Rewards[qid]
	return e.buildDailyQuestSummaryObj(cs, spec, dc.Barriers[qid], dc.Expiry), true
}

// BuildDailyQuestProgression returns the "Daily" progression map for /quests/quest-progression.
func (e *Engine) BuildDailyQuestProgression(st *store.Store, now time.Time) map[string]any {
	dc := e.EnsureDailyQuests(st, now)
	if dc == nil {
		return map[string]any{}
	}
	ds, _ := st.LoadDailyState(dc.DateKey)
	out := make(map[string]any, len(dc.Order))
	for _, qid := range dc.Order {
		cs := dc.Stories[qid]
		wc := 1
		if cs != nil && cs.Board.WalkableCount > 0 {
			wc = cs.Board.WalkableCount
		}
		completed := ds.Completed[qid]
		mastered := ds.Mastered[qid]
		explPts := ds.Explored[qid]
		visCleared := len(explPts)
		if mastered {
			visCleared = wc
		} else if visCleared > wc {
			visCleared = wc
		}
		out[qid] = map[string]any{
			"unlocked":             true,
			"completed":            completed,
			"mastered":             mastered,
			"cleared":              clearedPointsJSON(explPts),
			"visibleClearedCount":  visCleared,
			"walkableCount":        wc,
			"visibleWalkableCount": wc,
		}
	}
	return out
}

// TeamSatisfiesGate returns true if at least one bot in team has the required 4-letter class.
func (e *Engine) TeamSatisfiesGate(team []string, wantClass string) bool {
	if wantClass == "" {
		return true
	}
	for _, bid := range team {
		if e.LookupRoster(bid).Klass == wantClass {
			return true
		}
	}
	return false
}
